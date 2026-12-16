"""'내 블로그 가져오기'의 화면 어댑터(`ui/blogger_adapter.py` 의 `ServiceBloggerProvider.list_blogs`)를 **진짜 서비스**와 가짜 구글(요청 모양을 엄격히 검사하는 `BlogsGoogle`)로 끝까지 돌려 보는 시험(INPUTS-2 B, 운영자 확인 073 ①, 결정 D-1129).
세계는 서비스 시험(`test_service_blogger_blogs.BlogsCase`)과 같다 — 스위치는 시험 안에서만 임시로 켜고 소켓은 루프백 말고는 열리지 않는다. 지키는 것:
  1) 로그인한 슬롯은 구글에 **읽기 한 번**만 보내고 화면 모양(`BlogList`·`BlogChoice`)으로 돌려준다 — 이름·번호는 결과에만 있고 `repr` 에는 이름이 없다. 연결 확인 표시·보관소는 그대로다.
  2) 로그인 전·스위치 꺼짐은 접속 0건이고 쉬운 고정 문장이다. 목록을 읽는 일에 맞지 않는 글 쓰기 문장("이 블로그에 글을 쓸 수 없어요")은 나가지 않는다.
  3) 실패는 쉬운 고정 문장이고 이름·번호·토큰·클라이언트 값이 없다.
  4) 슬롯이 Blogger 가 아니면 서비스를 부르지 않고, 취소는 읽기 전에도 후에도 결과를 내놓지 않는다.
  5) 가짜 공급자는 진짜와 같은 모양으로 돌려주고 같은 문장으로 실패한다(가짜가 거짓말하지 않는다).
"""
import dataclasses
import inspect
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import blogger_blogs_support as bgs  # noqa: E402
import blogger_flow_support as fs  # noqa: E402
import blogger_support as bs  # noqa: E402
from test_service_blogger_blogs import EXPECTED, LIST_GET, BlogsCase  # noqa: E402,I001

from chanceblog_desktop.service import blogger_blogs as svc  # noqa: E402
from chanceblog_desktop.ui import blogger_adapter  # noqa: E402
from chanceblog_desktop.ui.core import blogger, blogger_fake  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobCancelled  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

EN, KO = "blogger_en", "blogger_ko"
PROGRESS, NEVER = (lambda *args, **kwargs: None), (lambda: False)
CANARY_PARTS = (bs.CLIENT_ID, bs.CLIENT_SECRET, bs.REFRESH, bs.CODE, fs.CLIENT_ID_KO, fs.CLIENT_SECRET_KO)
BLOG_NAMES = tuple(item["name"] for item in EXPECTED["blogs"])


class AdapterCase(BlogsCase):
    def setUp(self):
        super().setUp()
        self.adapter = blogger_adapter.ServiceBloggerProvider(context_factory=lambda data_dir=None: self.ctx)

    def listed(self, slot=EN, cancelled=NEVER):
        return self.adapter.list_blogs(blogger.ListBlogsRequest(slot), PROGRESS, cancelled)

    def failure(self, slot=EN):
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.listed(slot)
        return caught.exception

    def state_of(self, slot=EN):
        return {item.slot: item for item in self.adapter.load_state(PROGRESS, NEVER).slots}[slot]

    def assertNoSecretOrName(self, value):
        text = repr(value) + str(value)
        for canary in CANARY_PARTS + BLOG_NAMES:
            self.assertNotIn(canary, text)


class SuccessTest(AdapterCase):
    def test_after_login_one_read_gives_the_screen_shaped_list(self):
        self.login()
        self.google.requests.clear()
        found = self.listed()
        self.assertEqual(found, blogger.BlogList(EN, tuple(blogger.BlogChoice(item["blog_id"], item["name"], item["host"]) for item in EXPECTED["blogs"]), False))
        self.assertEqual(self.google.summaries(), [LIST_GET], "구글에는 읽기 하나뿐이다")
        self.assertNotIn(BLOG_NAMES[0], repr(found), "이름은 `repr` 에 나오지 않는다(구글이 보낸 글)")
        self.assertClean()

    def test_each_slot_reads_its_own_account(self):
        self.login(EN)
        self.login(KO)
        self.google.requests.clear()
        self.assertEqual((self.listed(EN).slot, self.listed(KO).slot), (EN, KO))
        bearers = [request.bearer for request in self.google.requests]
        self.assertEqual(len(bearers), 2)
        self.assertEqual([self.google.access_tokens[item] for item in bearers], [self.secrets_of(EN)["refresh_token"], self.secrets_of(KO)["refresh_token"]], "슬롯마다 그 슬롯의 로그인으로 읽는다")
        self.assertClean()

    def test_the_read_changes_neither_the_connection_mark_nor_the_stored_values(self):
        self.login()
        before = (self.state_of(EN), self.entry(EN).check_result, self.secrets_of(EN))
        names = self.tree_names()
        self.listed()
        self.assertEqual((self.state_of(EN), self.entry(EN).check_result, self.secrets_of(EN)), before)
        self.assertEqual(self.tree_names(), names, "파일도 만들지 않았다")
        self.assertEqual(self.entry(EN).check_result, "", "목록을 읽은 것은 연결 확인이 아니다")


class ErrorTest(AdapterCase):
    CASES = (("status:403:forbidden", "BLOGGER_PERMISSION_DENIED", "bgi_fail_denied", "fix_setup"),
             ("status:404:notFound", "BLOGGER_NOT_FOUND", "bgi_fail_not_found", "fix_setup"),
             ("status:500", "BLOGGER_SERVER_ERROR", "bgi_fail_server", "retry"),
             ("status:403:accessNotConfigured", "BLOGGER_API_NOT_ENABLED", "bg_fail_api_not_enabled", "operator"),
             ("status:400:badRequest", "REQUEST_INVALID", "bg_fail_other", "internal"))

    def test_each_failure_is_one_fixed_easy_sentence_with_its_code_and_one_read(self):
        self.login()
        for mode, code, text_key, kind in self.CASES:
            self.cool()
            self.advance(minutes=2)
            self.google.requests.clear()
            self.google.mode[bgs.MINE] = mode
            with self.subTest(mode=mode):
                failure = self.failure()
                self.assertEqual((failure.code, failure.user_message, failure.kind), (code, T[text_key], kind))
                self.assertEqual(len(self.google.requests), 1, "읽기는 한 번만 간다")
                self.assertNoSecretOrName(failure)
                self.assertEqual((failure.__cause__, failure.__suppress_context__), (None, True), "서비스 오류를 사슬로 달고 나가지 않는다(`from None`) — 추적 글에 서비스 쪽 오류가 따라 나가지 않는다(검증 Q QP11)")
        self.assertEqual(self.entry(EN).check_result, "", "실패해도 연결 확인 표시는 그대로다")

    def test_the_list_sentences_never_say_the_blog_cannot_be_written_to(self):
        """글 쓰기 문장("이 블로그에 글을 쓸 수 없어요")이 목록 읽기에 나가지 않는다 — 허용·없음·서버 문장은 목록을 읽는 일에 맞는 것이다."""
        for key in ("bgi_fail_denied", "bgi_fail_not_found", "bgi_fail_server", "bgi_login_needed"):
            for other in ("bg_fail_permission_denied", "bg_fail_not_found", "bg_fail_server_error", "bg_fail_not_connected"):
                self.assertNotEqual(T[key], T[other], (key, other))
        self.assertEqual(blogger_adapter.IMPORT_TEXT_OF_CODE, {"BLOGGER_NOT_CONNECTED": "bgi_login_needed", "BLOGGER_PERMISSION_DENIED": "bgi_fail_denied", "BLOGGER_NOT_FOUND": "bgi_fail_not_found", "BLOGGER_SERVER_ERROR": "bgi_fail_server"})

    def test_other_actions_keep_their_own_sentences(self):
        """같은 코드라도 글 쓰기·연결 확인의 문장은 그대로다 — 목록 읽기만 문장이 다르다."""
        from chanceblog_desktop.errors import AppError
        for code, key in (("BLOGGER_PERMISSION_DENIED", "bg_fail_permission_denied"), ("BLOGGER_NOT_FOUND", "bg_fail_not_found"), ("BLOGGER_SERVER_ERROR", "bg_fail_server_error"), ("BLOGGER_NOT_CONNECTED", "bg_fail_not_connected")):
            with self.subTest(code=code):
                for action in ("read", "write"):
                    self.assertEqual(blogger_adapter.failure_of(AppError(code), action=action).user_message, T[key])
                self.assertEqual(blogger_adapter.failure_of(AppError(code)).user_message, T[key])
                self.assertEqual(blogger_adapter.failure_of(AppError(code), action="import").user_message, T[blogger_adapter.IMPORT_TEXT_OF_CODE[code]])


class BeforeLoginAndSwitchTest(AdapterCase):
    def test_before_a_login_the_failure_is_the_login_sentence_and_nothing_connects(self):
        made = []
        with mock.patch.object(svc.external, "blogger_adapter", side_effect=lambda: made.append(1)):
            for slot in (EN, KO):
                with self.subTest(slot=slot):
                    failure = self.failure(slot)
                    self.assertEqual((failure.user_message, failure.code, failure.kind), (T["bgi_login_needed"], "BLOGGER_NOT_CONNECTED", "fix_setup"))
        self.assertEqual((made, self.env.dials, self.google.requests, self.wire.calls), ([], [], [], []))

class NoEntryTest(AdapterCase):
    clients = (EN,)                                                  # 한글 항목은 아예 만들지 않는다

    def test_a_slot_with_no_entry_at_all_is_the_same_sentence(self):
        self.login(EN)
        self.google.requests.clear()
        failure = self.failure(KO)
        self.assertEqual((failure.user_message, failure.code, failure.kind), (T["bgi_login_needed"], "BLOGGER_NOT_CONNECTED", "fix_setup"))
        self.assertEqual(self.google.requests, [], "항목이 없는 슬롯은 접속하지 않는다")
        self.assertEqual(self.listed(EN).slot, EN, "있는 슬롯은 그대로 읽힌다")


class SwitchOffTest(AdapterCase):
    switches = ()

    def test_with_every_switch_off_the_gate_stops_it_before_any_connection(self):
        made = []
        names = self.tree_names()
        with mock.patch.object(svc.external, "blogger_adapter", side_effect=lambda: made.append(1)):
            failure = self.failure(EN)
        self.assertEqual((failure.code, failure.user_message, failure.kind), ("NETWORK_DISABLED", T["bg_fail_off"], "off"))
        self.assertEqual((made, self.env.dials, self.google.requests, self.wire.calls), ([], [], [], []))
        self.assertEqual(self.tree_names(), names)


class GuardTest(AdapterCase):
    def test_a_slot_that_is_not_blogger_never_reaches_the_service(self):
        with mock.patch.object(blogger_adapter, "_blogs") as service:
            for slot in ("naver_a", "github_pages", "blogger", "", None, "BLOGGER_EN"):
                with self.subTest(slot=slot):
                    failure = self.failure(slot)
                    self.assertEqual((failure.user_message, failure.code), (T["bg_fail_other"], "CONTENT_INVALID"))
        service.assert_not_called()

    def test_a_cancel_before_the_read_never_calls_the_service(self):
        with mock.patch.object(blogger_adapter, "_blogs") as service:
            with self.assertRaises(JobCancelled):
                self.listed(EN, cancelled=lambda: True)
        service.assert_not_called()

    def test_a_cancel_after_the_read_drops_the_result(self):
        answers = iter([False, True])
        result = types.SimpleNamespace(blogs=(types.SimpleNamespace(blog_id="123", name="예시"),), more=False)
        with mock.patch.object(blogger_adapter, "_blogs", return_value=result) as service:
            with self.assertRaises(JobCancelled):
                self.listed(EN, cancelled=lambda: next(answers))
        self.assertEqual(service.call_count, 1)

    def test_the_provider_method_has_the_job_signature_and_is_the_only_new_public_one(self):
        parameters = list(inspect.signature(blogger_adapter.ServiceBloggerProvider.list_blogs).parameters)
        self.assertEqual(parameters, ["self", "request", "progress", "cancelled"])
        self.assertEqual(blogger.ListBlogsRequest.__dataclass_fields__.keys(), {"slot"}, "요청은 슬롯 하나뿐이다 — 확인 표식도 값도 없다")

    def test_the_numbers_and_names_come_through_as_text(self):
        result = types.SimpleNamespace(blogs=(types.SimpleNamespace(blog_id=123, name=456, host=None),), more=1)
        with mock.patch.object(blogger_adapter, "_blogs", return_value=result):
            found = self.listed(EN)
        self.assertEqual(found, blogger.BlogList(EN, (blogger.BlogChoice("123", "456"),), True))

    def test_a_host_that_is_not_a_bare_host_becomes_none(self):
        # 경계 재검증(UXREG-A 독립 검증 권고): 맨 호스트 모양이 아니면 화면 모양에 실리지 않는다
        for host in (123, "https://user:pw@example-one.blogspot.com/path?x=1", "EXAMPLE-ONE.BLOGSPOT.COM", "example-one.blogspot.com/path"):
            result = types.SimpleNamespace(blogs=(types.SimpleNamespace(blog_id="1", name="x", host=host),), more=False)
            with mock.patch.object(blogger_adapter, "_blogs", return_value=result):
                found = self.listed(EN)
            self.assertIsNone(found.blogs[0].url, host)


class FakeMatchesRealTest(AdapterCase):
    def test_before_login_the_fake_fails_with_the_same_sentence_code_and_kind(self):
        fake = blogger_fake.FakeBloggerProvider(logged_in=())
        with self.assertRaises(blogger.BloggerFailure) as caught:
            fake.list_blogs(blogger.ListBlogsRequest(EN), PROGRESS, NEVER)
        real = self.failure(EN)
        self.assertEqual((caught.exception.user_message, caught.exception.code, caught.exception.kind), (real.user_message, real.code, real.kind))

    def test_after_login_the_fake_has_the_same_shape(self):
        self.login()
        real = self.listed(EN)
        fake = blogger_fake.FakeBloggerProvider(logged_in=(EN,)).list_blogs(blogger.ListBlogsRequest(EN), PROGRESS, NEVER)
        for found in (real, fake):
            self.assertIsInstance(found, blogger.BlogList)
            self.assertEqual([field.name for field in dataclasses.fields(found)], ["slot", "blogs", "more"])
            self.assertIs(type(found.more), bool)
            for item in found.blogs:
                self.assertIsInstance(item, blogger.BlogChoice)
                self.assertTrue(isinstance(item.blog_id, str) and item.blog_id.isdigit() and isinstance(item.name, str) and item.name)
                self.assertTrue(item.url is None or (isinstance(item.url, str) and item.url == item.url.lower() and "/" not in item.url and ":" not in item.url))      # `url` 은 정규화한 호스트 글 또는 None
        # 의도적 갱신(UXREG-A 2-2, D-1153): `BlogChoice` 에 `url`(정규화한 호스트 글 또는 None)이 더해졌다 — 블로그 추가 단계가 '붙여 넣은 주소와 같은 블로그' 를 찾는 데만 쓰고, 이름·번호 칸과 가져오기 흐름은 그대로다.
        self.assertEqual([field.name for field in dataclasses.fields(blogger.BlogChoice)], ["blog_id", "name", "url"])

    def test_the_fake_never_offers_a_list_to_a_slot_that_has_not_logged_in(self):
        fake = blogger_fake.FakeBloggerProvider(logged_in=(KO,), entries=(KO,))
        for slot in (EN, KO):
            with self.subTest(slot=slot):
                try:
                    found = fake.list_blogs(blogger.ListBlogsRequest(slot), PROGRESS, NEVER)
                except blogger.BloggerFailure as failure:
                    self.assertEqual((slot, failure.code), (EN, "BLOGGER_NOT_CONNECTED"))
                else:
                    self.assertEqual((slot, found.slot), (KO, KO))


if __name__ == "__main__":
    unittest.main()
