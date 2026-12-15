"""'내 블로그 가져오기' 서비스 흐름(`service/blogger_blogs.py`) 시험 — INPUTS-2 A(운영자 확인 073 ①, 결정 D-1125·D-1126).

진짜 보관소·진짜 항목·진짜 한도 장부·진짜 접속 틀을 쓰되 구글은 **요청 모양을 엄격히 검사하는 가짜**(`blogger_blogs_support.BlogsGoogle`)다 — 소켓은 루프백 말고는 열리지 않는다(`Tripwire` 가 센다, 0 이어야 한다).
지키는 것:
  1) 스위치가 꺼져 있으면 슬롯을 찾기도 전에 멈추고, 접속·보관소 읽기·어댑터 만들기가 0건이다(첫 문장이 관문).
  2) 로그인 전(갱신용 값이 없음·항목이 없음)에는 접속이 0건이다 — 접속은 로그인이 끝난 슬롯만 한다.
  3) 슬롯의 항목·클라이언트·토큰만 쓰고 다른 슬롯으로 넘기지 않는다(영문·한글은 다른 블로그다).
  4) 요청은 한도 관리를 지나고, 접근 토큰이 없거나 만료됐으면 갱신 한 번이 앞서며, 서버가 401 이면 토큰을 한 번 갱신해 같은 읽기를 한 번 다시 보낸다(세 번째는 없다).
  5) 읽기가 실패해도 항목의 연결 확인 표시·보관소의 값은 그대로다(연결 확인이 아니다) — 성공해도 마찬가지다.
  6) 결과·오류 어디에도 토큰·클라이언트 값이 없다 — 오류의 연쇄(`__cause__`·`__context__`·메모·속성)까지 따라가며 본다(A-fix3).
"""
import ast
import sys
import traceback
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import blogger_blogs_support as bgs  # noqa: E402
import blogger_flow_support as fs  # noqa: E402
import blogger_support as bs  # noqa: E402
import key_leak_support as kls  # noqa: E402

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.net import loopback  # noqa: E402
from chanceblog_desktop.net.errors import NetError  # noqa: E402
from chanceblog_desktop.publish import blogger_blogs as blogs_api  # noqa: E402
from chanceblog_desktop.service import blogger_blogs as svc  # noqa: E402
from chanceblog_desktop.service import blogger_flow as flow  # noqa: E402

SRC = ROOT / "src" / "chanceblog_desktop"
LIST_GET = "GET www.googleapis.com/blogger/v3/users/self/blogs"
TOKEN_POST = "POST oauth2.googleapis.com/token"
EXPECTED = {"slot": "blogger_en", "blogs": [{"blog_id": bs.BLOG_EN, "name": "영문 블로그", "host": "english.example.test"}, {"blog_id": bs.BLOG_KO, "name": "한글 블로그", "host": "korean.example.test"}], "more": False}  # 의도적 갱신(UXREG-A, D-1153): 응답 `url` 의 정규화한 호스트 한 칸이 더해졌다 — 원래 주소·길·질의는 없다


class BlogsCase(fs.FlowCase):
    """`FlowCase` 의 세계에서 가짜 구글만 일곱째 모양을 아는 것으로 바꾼다."""

    def setUp(self):
        with mock.patch.object(bs, "FakeGoogle", bgs.BlogsGoogle):
            super().setUp()
        self.assertIsInstance(self.google, bgs.BlogsGoogle)

    def listed(self, slot="blogger_en", **kwargs):
        return svc.list_blogs(self.ctx, slot, **kwargs)

    def secrets_of(self, slot):
        found = self.store.get(self.entry(slot).ref)
        return {name: found.reveal(name) for name in ("client_id", "client_secret", "refresh_token") if name in found}

    def tree_names(self):
        return sorted(path.relative_to(self.tmp).as_posix() for path in self.tmp.rglob("*"))


# ---- 성공 ----------------------------------------------------------------------------------------------------------------------------------
class SuccessTest(BlogsCase):
    def test_one_read_with_the_login_token_and_nothing_else(self):
        self.login()
        self.google.requests.clear()
        found = self.listed()
        self.assertEqual(found.to_dict(), EXPECTED)
        self.assertEqual(self.google.summaries(), [LIST_GET], "접근 토큰은 로그인 때 받은 것을 그대로 쓴다")
        request = self.google.requests[0]
        self.assertEqual((request.query_pairs, request.body), ([], b""))
        self.assertEqual(self.google.access_tokens[request.bearer], self.secrets_of("blogger_en")["refresh_token"], "영문 항목의 로그인에서 나온 토큰이다")
        self.assertClean()

    def test_the_slot_may_be_named_in_any_of_the_accepted_ways(self):
        self.login()
        for text in ("영문", "en", "blogger_en", " 영문 "):
            with self.subTest(slot=text):
                self.assertEqual(self.listed(text).slot, "blogger_en")
        self.assertClean()

    def test_with_no_access_token_in_memory_one_refresh_comes_first(self):
        self.login()
        flow.forget()
        self.google.requests.clear()
        self.listed()
        self.assertEqual(self.google.summaries(), [TOKEN_POST, LIST_GET])
        self.assertClean()

    def test_a_cached_token_is_used_for_fifty_five_minutes_and_replaced_before_the_read_after_that(self):
        self.login()
        self.advance(minutes=54)
        self.google.requests.clear()
        self.listed()
        self.assertEqual(self.google.summaries(), [LIST_GET], "55분 안이라 갱신하지 않는다")
        self.advance(minutes=2)
        self.google.requests.clear()
        self.listed()
        self.assertEqual(self.google.summaries(), [TOKEN_POST, LIST_GET], "만료된 토큰은 요청 전에 새로 받는다")
        self.assertClean()

    def test_a_401_refreshes_once_and_asks_once_more_and_never_a_third_time(self):
        self.login()
        self.google.access_tokens.clear()                                    # 서버가 토큰을 무효로 만들었다(취소·만료)
        self.google.requests.clear()
        self.assertEqual(self.listed().to_dict(), EXPECTED)
        self.assertEqual(self.google.summaries(), [LIST_GET, TOKEN_POST, LIST_GET])
        self.google.requests.clear()
        self.advance(minutes=2)                                              # 1분 창(앱이 스스로 두는 한도)을 다시 비운다
        self.google.push(bgs.MINE, bs.google_error(401), bs.google_error(401))
        self.cool()
        with self.assertRaises(NetError) as caught:
            self.listed()
        self.assertEqual(caught.exception.code, "BLOGGER_AUTH_EXPIRED")
        self.assertEqual(len([item for item in self.google.requests if item.method == "GET"]), 2, "읽기도 두 번에서 멈춘다")

    def test_a_refresh_token_the_server_refused_means_login_again_and_nothing_logs_in_by_itself(self):
        self.login()
        flow.forget()
        self.google.refresh_tokens.clear()
        self.google.requests.clear()
        opened = []
        with mock.patch.object(loopback, "open_listener", side_effect=lambda: opened.append(1)), self.assertRaises(NetError) as caught:
            self.listed()
        self.assertEqual((caught.exception.code, opened), ("BLOGGER_AUTH_EXPIRED", []))
        self.assertEqual(self.google.summaries(), [TOKEN_POST], "갱신이 거절되면 읽기는 보내지 않는다")
        self.assertEqual(self.entry("blogger_en").check_result, "", "읽기 실패는 연결 확인 표시를 바꾸지 않는다")


class LoginSwitchAloneTest(BlogsCase):
    switches = bs.LOGIN_SWITCHES

    def test_the_read_needs_no_write_switch(self):
        """읽기는 로그인 스위치 하나로 열린다 — 초안 저장·외부 쓰기 스위치는 필요 없다(`blogger_read` 의 관문)."""
        self.login()
        self.google.requests.clear()
        self.assertEqual(self.listed().to_dict(), EXPECTED)
        self.assertEqual(self.google.summaries(), [LIST_GET])
        self.assertClean()


# ---- 상태·비밀 ------------------------------------------------------------------------------------------------------------------------------
class StateTest(BlogsCase):
    def test_reading_the_list_never_changes_the_connection_mark_or_the_stored_values(self):
        self.login()
        before = (self.entry("blogger_en"), self.secrets_of("blogger_en"))
        self.assertEqual((before[0].check_result, before[0].last_ok_at), ("", ""))
        self.listed()
        after = (self.entry("blogger_en"), self.secrets_of("blogger_en"))
        self.assertEqual((after[0].check_result, after[0].last_ok_at, after[1]), ("", "", before[1]), "성공해도 '연결됨' 을 적지 않는다")
        flow.check(self.ctx, "blogger_en", confirmed=True)
        marked = self.entry("blogger_en")
        self.assertEqual((marked.check_result, bool(marked.last_ok_at)), ("ok", True))
        self.listed()
        again = self.entry("blogger_en")
        self.assertEqual((again.check_result, again.last_ok_at), ("ok", marked.last_ok_at), "이미 연결됨이면 그대로")
        self.google.mode[bgs.MINE] = "status:403:forbidden"
        self.cool()
        self.advance(minutes=2)
        with self.assertRaises(NetError) as caught:
            self.listed()
        self.assertEqual(caught.exception.code, "BLOGGER_PERMISSION_DENIED")
        failed = self.entry("blogger_en")
        self.assertEqual((failed.check_result, failed.last_ok_at), ("ok", marked.last_ok_at), "읽기 실패는 연결 확인 표시를 '오류' 로 바꾸지 않는다(연결 확인이 아니다)")
        self.assertEqual(self.secrets_of("blogger_en"), before[1])
        self.assertEqual(flow.status(self.ctx, "blogger_en").state, "connected")

    def test_the_failure_of_a_new_account_without_a_mark_leaves_it_unmarked(self):
        self.login()
        self.google.mode[bgs.MINE] = "status:500"
        with self.assertRaises(NetError):
            self.listed()
        self.assertEqual(self.entry("blogger_en").check_result, "")

    def test_neither_the_result_nor_any_error_carries_a_token_or_a_client_value(self):
        self.login()
        values = self.secrets_of("blogger_en")
        access = [token for token in self.google.access_tokens]
        probes = [values["client_id"], values["client_secret"], values["refresh_token"], *access] + kls.needles(values["client_secret"], values["refresh_token"])   # 클라이언트 번호는 조각으로 찾지 않는다(블로그 번호 같은 숫자와 겹친다)
        found = self.listed()
        self.assertEqual(kls.graph_hits(found, probes), [], "결과 객체 어디에도 없다")
        for text in (repr(found), str(found), repr(found.to_dict()), repr(found.blogs)):
            self.assertEqual(kls.text_hits(text, probes), [])
        for mode in ("status:401", "status:403:forbidden", "status:403:rateLimitExceeded", "status:404:notFound", "status:500"):
            self.google.mode[bgs.MINE] = mode
            self.cool()
            self.advance(minutes=2)
            with self.subTest(mode=mode), self.assertRaises(NetError) as caught:
                self.listed()
            self.assertEqual([hit for text in kls.error_texts(caught.exception) for hit in kls.text_hits(text, probes)], [], mode)
        self.assertEqual(self.google.violations, [])


# ---- 슬롯 ----------------------------------------------------------------------------------------------------------------------------------
class SlotTest(BlogsCase):
    def test_each_slot_uses_only_its_own_entry_client_and_token(self):
        self.login_both()
        for slot in ("blogger_ko", "blogger_en"):
            self.google.requests.clear()
            self.assertEqual(self.listed(slot).slot, slot)
            self.assertEqual(self.google.summaries(), [LIST_GET])
            owner = self.google.access_tokens[self.google.requests[0].bearer]
            self.assertEqual(owner, self.secrets_of(slot)["refresh_token"])
            other = "blogger_en" if slot == "blogger_ko" else "blogger_ko"
            self.assertNotEqual(owner, self.secrets_of(other)["refresh_token"], "다른 슬롯의 로그인 값으로 읽지 않았다")
        flow.forget()
        self.google.requests.clear()
        self.listed("blogger_ko")
        refresh = next(item for item in self.google.requests if item.path == "/token")
        self.assertEqual(refresh.form()["client_id"], fs.CLIENT_ID_KO, "갱신은 그 슬롯의 클라이언트로 한다")
        self.assertClean()

    def test_a_slot_without_a_login_never_borrows_the_other_slots_login(self):
        self.login("blogger_en")
        self.google.requests.clear()
        dials = len(self.env.dials)
        with self.assertRaises(AppError) as caught:
            self.listed("blogger_ko")
        self.assertEqual(caught.exception.code, "BLOGGER_NOT_CONNECTED")
        self.assertEqual((self.google.requests, len(self.env.dials)), ([], dials), "로그인한 영문으로 한글 블로그를 읽지 않았다")

    def test_when_one_slot_is_blocked_by_the_day_limit_the_other_slots_blogs_are_never_used_instead(self):
        self.login_both()
        self.exhaust_the_day(self.entry("blogger_en"))
        with self.assertRaises(AppError) as caught:
            self.listed("blogger_en")
        self.assertEqual(caught.exception.code, "API_RATE_LIMITED")
        self.assertEqual(self.google.requests, [], "영문이 한도로 막혀도 한글 쪽으로도 영문 쪽으로도 한 건도 나가지 않았다")
        self.assertEqual(self.listed("blogger_ko").slot, "blogger_ko", "한글 항목은 따로 센다")

    def test_the_per_minute_limit_stops_a_burst(self):
        from chanceblog_desktop.service import quota
        self.login()
        self.advance(minutes=2)
        guard = quota.QuotaGuard(self.ctx)
        entry = self.entry("blogger_en")
        for _ in range(fs.cn.BLOGGER_MINUTE_LIMIT):
            self.assertTrue(hasattr(guard.acquire_entry(entry, calls=1, priority=quota.CRITICAL, kind="blogger_fill"), "entry_id"))
        self.google.requests.clear()
        with self.assertRaises(AppError) as caught:
            self.listed()
        self.assertEqual((caught.exception.code, self.google.requests), ("API_RATE_LIMITED", []))
        self.advance(minutes=2)
        self.assertEqual(self.listed().slot, "blogger_en")

    def exhaust_the_day(self, entry):
        """항목의 하루 한도를 다 쓴다(1분 창에 걸리지 않게 다섯 번마다 시계를 앞으로 보낸다)."""
        from chanceblog_desktop.service import quota
        guard = quota.QuotaGuard(self.ctx)
        used = 0
        while True:
            if used % 5 == 0:
                self.advance(minutes=2)
            if not hasattr(guard.acquire_entry(entry, calls=1, priority=quota.CRITICAL, kind="blogger_fill"), "entry_id"):
                self.assertLessEqual(used, fs.cn.BLOGGER_DAY_LIMIT)
                self.google.requests.clear()
                return used
            used += 1
            self.assertLessEqual(used, fs.cn.BLOGGER_DAY_LIMIT)

    def test_an_unknown_slot_name_is_a_content_error_before_any_connection(self):
        self.login()
        self.google.requests.clear()
        for bad in ("", "x", "영어", "blogger_fr", None, 5):
            with self.subTest(slot=bad), self.assertRaises(AppError) as caught:
                self.listed(bad)
            self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        self.assertEqual(self.google.requests, [])


# ---- 목록 크기·한도 장부의 이름 ------------------------------------------------------------------------------------------------------------
class ListSizeTest(BlogsCase):
    def test_the_fifty_blog_limit_and_the_more_mark_pass_through_the_service_unchanged(self):
        """(A-fix2, 시험 Q 검증자 Q61·Q75s) 서비스가 '더 있음' 표시를 거짓으로 고정해도 앞의 시험은 몰랐다(50개 이하 목록만 읽었다) — 51개 이상을 답하게 해 표시와 개수가 그대로 나오는지 센다."""
        self.login()
        for count, shown, more in ((2, 2, False), (50, 50, False), (51, 50, True), (80, 50, True)):
            with self.subTest(count=count):
                self.advance(minutes=2)                                      # 1분 창(앱이 스스로 두는 한도)을 비운다
                self.google.push(bgs.MINE, bs.Reply(200, bgs.blog_list(*[bgs.blog_item(str(3000 + number), f"블로그 {number}") for number in range(count)])))
                found = self.listed()
                self.assertEqual((len(found.blogs), found.more), (shown, more))
                as_dict = found.to_dict()
                self.assertEqual((len(as_dict["blogs"]), as_dict["more"]), (shown, more))
                self.assertEqual([item["blog_id"] for item in as_dict["blogs"]], [str(3000 + number) for number in range(shown)], "서버가 준 차례 그대로 앞에서부터")
        self.assertClean()


class LedgerKindTest(BlogsCase):
    def test_the_read_is_booked_under_its_own_call_kind_and_the_one_retry_under_the_again_kind(self):
        """(A-fix2, 시험 Q 검증자 Q60) 한도 장부에 적히는 호출 종류 이름이 바뀌어도 앞의 시험은 몰랐다 — 장부에 건네는 이름을 지켜본다(다른 호출과 섞이지 않는 이 읽기만의 이름)."""
        from chanceblog_desktop.service import quota
        self.login()
        booked = []
        real = quota.QuotaGuard.acquire_entry

        def spy(guard, entry, *args, **kwargs):
            booked.append(kwargs.get("kind"))
            return real(guard, entry, *args, **kwargs)

        with mock.patch.object(quota.QuotaGuard, "acquire_entry", spy):
            self.assertEqual(self.listed().to_dict(), EXPECTED)
            self.assertEqual(booked, ["blogger_blogs"], "접근 토큰이 살아 있으면 장부에는 이 읽기 하나가 이 이름으로 적힌다")
            booked.clear()
            self.google.access_tokens.clear()                                # 서버가 토큰을 무효로 만들었다 — 401 뒤 한 번 다시
            self.advance(minutes=2)
            self.assertEqual(self.listed().to_dict(), EXPECTED)
        self.assertEqual([kind for kind in booked if kind.startswith("blogger_blogs")], ["blogger_blogs", "blogger_blogs_again"], "다시 보낸 읽기는 '_again' 이름으로 따로 적힌다")


# ---- 오류 ----------------------------------------------------------------------------------------------------------------------------------
class ErrorTest(BlogsCase):
    def test_each_failure_becomes_its_catalog_code_with_one_read(self):
        self.login()
        cases = (("status:403:forbidden", "BLOGGER_PERMISSION_DENIED"), ("status:403:rateLimitExceeded", "API_RATE_LIMITED"), ("status:403:accessNotConfigured", "BLOGGER_API_NOT_ENABLED"),
                 ("status:404:notFound", "BLOGGER_NOT_FOUND"), ("status:400:badRequest", "REQUEST_INVALID"), ("status:500", "BLOGGER_SERVER_ERROR"))
        for mode, code in cases:
            self.cool()
            self.advance(minutes=2)
            self.google.requests.clear()
            self.google.mode[bgs.MINE] = mode
            with self.subTest(mode=mode), self.assertRaises(NetError) as caught:
                self.listed()
            self.assertEqual((caught.exception.code, len(self.google.requests)), (code, 1), mode)
        self.google.mode[bgs.MINE] = "ok"
        self.cool()
        self.advance(minutes=2)
        self.google.push(bgs.MINE, bs.Reply(200, bgs.blog_list({"id": "abc", "name": "x"})))
        with self.assertRaises(NetError) as caught:
            self.listed()
        self.assertEqual(caught.exception.code, "NET_RESPONSE_INVALID")
        self.assertEqual(self.entry("blogger_en").check_result, "")
        self.assertClean()


class ErrorChainTest(BlogsCase):
    """오류 연쇄(A-fix3, 안전 S 검증자 R-6·변이 T13) — 서비스 흐름이 내는 오류(HTTP 실패·모양 거절·끊김·갱신 거절·다른 슬롯·슬롯 이름 틀림)에서 연쇄(`__cause__`·`__context__` — `from None` 으로 가린 것까지)·`__notes__`·오류 속성을 따라가며
    토큰·클라이언트 값·갱신용 값·서버 글(`CANARY` 로 시작하는 조립한 글)이 없고 앞선 오류를 달고 있지 않음을 본다. 앞의 시험(`StateTest.test_neither_the_result_nor_any_error_carries_a_token_or_a_client_value`)은 오류의 글만 봐서,
    오류의 `__cause__` 에 토큰을 실어도 초록이었다. 훑는 도구 자신은 `test_publish_blogger_blogs.ChainWalkerTest` 가 점검한다."""

    def setUp(self):
        super().setUp()
        self.seen = set()                                                    # 이 시험 동안 서버가 내준 접근 토큰 전부(무효가 된 것도) — 연쇄 어디에도 없어야 한다

    def check(self, error, label, slot="blogger_en"):
        self.seen |= set(self.google.access_tokens)
        values = self.secrets_of(slot)
        secrets = [values["client_id"], values["client_secret"], values["refresh_token"], *self.seen]
        self.assertIsNone(error.__cause__, f"{label}: __cause__ 가 달려 있다")
        printed = "".join(traceback.format_exception(type(error), error, error.__traceback__))        # 파이썬이 이 오류를 찍을 때 나가는 글 그대로(연쇄 포함 — 로그·화면에 그대로 나갈 수 있는 글)
        for needle in (*secrets, "CANARY"):
            self.assertNotIn(needle, printed, f"{label}: 파이썬이 찍는 트레이스백(연쇄 포함)에 비밀이나 서버 글이 있다")
        self.assertEqual(bgs.visible_chain(error), [error], f"{label}: 트레이스백에 앞선 오류가 함께 찍힌다")
        hidden = {type(item).__name__ for item in bgs.reachable_chain(error)} - {type(error).__name__}
        self.assertLessEqual(hidden, bgs.HIDDEN_BODY_OK, f"{label}: 연쇄에 해석 오류 말고 다른 오류가 숨어 있다")
        self.assertEqual(bgs.chain_problems(error, secrets, ("CANARY",)), [], f"{label}: 연쇄 어딘가에 비밀이나 서버 글이 있다")

    def fails(self, label, expect=NetError):
        self.cool()
        self.advance(minutes=2)
        with self.subTest(label), self.assertRaises(expect) as caught:
            self.listed()
        self.seen |= set(self.google.access_tokens)
        return caught.exception

    def test_every_failure_of_the_read_stands_alone_with_nothing_secret_in_its_chain(self):
        self.login()
        for mode in ("status:403:forbidden", "status:403:rateLimitExceeded", "status:403:accessNotConfigured", "status:404:notFound", "status:400:badRequest", "status:500", "status:503"):
            self.google.mode[bgs.MINE] = mode
            self.check(self.fails(mode), mode)
        self.google.mode[bgs.MINE] = "ok"
        self.google.push(bgs.MINE, bs.google_error(401), bs.google_error(401))             # 갱신 한 번 뒤 다시 보내도 401 — 거기서 멈춘다
        self.check(self.fails("401 두 번"), "401 두 번")
        replies = (("목록이 아닌 본문", bgs.raw_reply(b'["CANARY_BODY_TEXT"]')), ("깨진 본문", bgs.raw_reply(b'{"items": [CANARY_BODY_TEXT')), ("번호가 글자", bs.Reply(200, bgs.blog_list({"id": "CANARY_BODY_TEXT", "name": "x"}))),
                   ("같은 번호", bs.Reply(200, bgs.blog_list({"id": "1", "name": "CANARY_BODY_TEXT"}, {"id": "1", "name": "y"}))), ("끊김", bs.DISCONNECT),
                   ("이동 안내", bs.Reply(302, headers=(("Location", "https://evil.example.test/steal"),))))
        for label, reply in replies:
            self.google.push(bgs.MINE, reply)
            self.check(self.fails(label), label)
        self.assertClean()

    def test_a_refused_refresh_a_missing_login_and_a_bad_slot_stand_alone_too(self):
        self.login()
        flow.forget()
        self.google.refresh_tokens.clear()                                                  # 서버가 갱신용 값을 거절한다(서버 글이 `CANARY_SERVER_DESCRIPTION` 으로 온다)
        refused = self.fails("갱신 거절")
        self.assertEqual(refused.code, "BLOGGER_AUTH_EXPIRED")
        self.check(refused, "갱신 거절")
        self.cool()
        self.advance(minutes=2)
        with self.assertRaises(AppError) as caught:
            self.listed("blogger_ko")                                                       # 로그인하지 않은 슬롯 — 영문의 값을 빌려 쓰지 않는다
        self.assertEqual(caught.exception.code, "BLOGGER_NOT_CONNECTED")
        self.check(caught.exception, "로그인 전", slot="blogger_en")
        for bad in ("", "x", "blogger_fr", None, 5):
            with self.subTest(slot=bad), self.assertRaises(AppError) as caught:
                self.listed(bad)
            self.assertEqual(caught.exception.code, "CONTENT_INVALID")
            self.check(caught.exception, f"슬롯 {bad!r}")


class GateChainTest(BlogsCase):
    switches = ()

    def test_the_gate_refusal_stands_alone_with_nothing_in_its_chain(self):
        with self.assertRaises(AppError) as caught:
            self.listed()
        error = caught.exception
        self.assertEqual(error.code, "NETWORK_DISABLED")
        self.assertIsNone(error.__cause__)
        self.assertEqual(bgs.visible_chain(error), [error])
        self.assertEqual({type(item).__name__ for item in bgs.reachable_chain(error)}, {"AppError"})
        self.assertEqual(bgs.chain_problems(error, [fs.CLIENT_ID, fs.CLIENT_SECRET, bs.REFRESH], ("CANARY",)), [])


# ---- 관문·로그인 전 ------------------------------------------------------------------------------------------------------------------------
class GateTest(BlogsCase):
    switches = ()

    def test_the_gate_is_the_first_statement_of_the_public_function(self):
        tree = ast.parse((SRC / "service" / "blogger_blogs.py").read_text(encoding="utf-8"))
        functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
        body = [ast.unparse(node) for node in functions["list_blogs"].body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]
        self.assertEqual(body[0], "capabilities.require_net('blogger_read', 'Blogger 내 블로그 가져오기')")
        self.assertEqual(body[1], "slot = flow.slot_key(slot)", "관문 다음이 슬롯이다")
        self.assertEqual([name for name in functions if not name.startswith("_")], ["list_blogs"], "공개 함수는 하나다")

    def test_with_every_switch_off_it_refuses_before_the_slot_the_keystore_the_adapter_or_a_connection(self):
        before = self.tree_names()
        touched = []

        class Spy:
            def get(self, ref):
                touched.append(ref)

        with mock.patch.object(svc.external, "blogger_adapter", side_effect=lambda: touched.append("adapter")):
            for slot in ("blogger_en", "blogger_ko", "nonsense", None):
                with self.subTest(slot=slot), self.assertRaises(AppError) as caught:
                    svc.list_blogs(self.ctx, slot, keystore=Spy())
                self.assertEqual(caught.exception.code, "NETWORK_DISABLED", "슬롯이 이상해도 관문이 먼저다")
        self.assertEqual((touched, self.env.dials, self.google.requests, self.wire.calls), ([], [], [], []))
        self.assertEqual(self.tree_names(), before, "파일도 만들지 않았다")
        self.assertEqual(flow.status(self.ctx, "blogger_en").state, "login_needed", "읽기만 하는 상태 보기는 스위치와 상관없이 된다")


class BeforeLoginTest(BlogsCase):
    def test_before_a_login_nothing_connects_and_no_connection_part_is_even_made(self):
        """로그인 전(항목은 있으나 갱신용 값이 없음 / 항목 자체가 없음)에는 접속 0건 — 어댑터(접속 클라이언트)도 만들지 않는다."""
        before = self.tree_names()
        empty = fs.ss.make_ctx(self.tmp / "empty", repo=None, clock=fs.ss.Clock())
        made = []
        with mock.patch.object(svc.external, "blogger_adapter", side_effect=lambda: made.append(1)):
            for ctx in (self.ctx, empty):
                for slot in ("blogger_en", "blogger_ko"):
                    with self.subTest(slot=slot, has_entries=ctx is self.ctx), self.assertRaises(AppError) as caught:
                        svc.list_blogs(ctx, slot)
                    self.assertEqual(caught.exception.code, "BLOGGER_NOT_CONNECTED")
        self.assertEqual((made, self.env.dials, self.google.requests, self.wire.calls), ([], [], [], []))
        self.assertEqual([name for name in self.tree_names() if not name.startswith("empty")], before)

    def test_a_stored_login_with_a_missing_value_or_nothing_at_all_also_stops_without_connecting(self):
        from chanceblog_desktop.security.keystore import SecretFields
        self.login()
        self.google.requests.clear()
        dials = len(self.env.dials)
        pieces = {"client_id": fs.CLIENT_ID, "client_secret": fs.CLIENT_SECRET, "refresh_token": "CANARY_ONLY_REFRESH"}
        cases = {"nothing": None, **{f"no {gone}": SecretFields({name: value for name, value in pieces.items() if name != gone}) for gone in pieces}}
        for label, found in cases.items():
            keystore = mock.Mock()
            keystore.get.return_value = found
            with self.subTest(label), self.assertRaises(AppError) as caught:
                svc.list_blogs(self.ctx, "blogger_en", keystore=keystore)
            self.assertEqual(caught.exception.code, "BLOGGER_NOT_CONNECTED")
        self.assertEqual((self.google.requests, len(self.env.dials)), ([], dials))


class DocsFactTest(unittest.TestCase):
    """결정 D-1125 이 말하는 한도 숫자(항목마다 하루 N번·1분 M번)가 소스의 상수와 같다(A-fix2, 안전 S 검증자의 문서 사실 변이) — 상수만 바꾸고 문서를 두거나 문서만 바꾸는 일을 막는다."""

    def test_the_limits_named_in_the_decision_row_are_the_limits_in_the_connection_table(self):
        import re
        from chanceblog_desktop.service import connections
        rows = [line for line in (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8").splitlines() if line.startswith("| D-1125 |")]
        self.assertEqual(len(rows), 1)
        found = re.findall(r"하루 (\d+)번·1분 (\d+)번", rows[0])
        self.assertEqual(found, [(str(connections.BLOGGER_DAY_LIMIT), str(connections.BLOGGER_MINUTE_LIMIT))], "결정 행의 한도 숫자는 하나뿐이고 소스의 상수와 같다")

    def test_the_limits_the_design_doc_gives_are_the_limits_in_the_connection_table(self):
        """설계 문서(`docs/UI_INPUTS.md`)의 한도 숫자도 같다(A-fix2, 시험 Q 검증자의 문서 숫자 변이 Q81)."""
        import re
        from chanceblog_desktop.service import connections
        design = (ROOT / "docs" / "UI_INPUTS.md").read_text(encoding="utf-8")
        found = re.findall(r"한도 관리\(항목마다 하루 (\d+)번·분당 (\d+)번\)", design)
        self.assertEqual(found, [(str(connections.BLOGGER_DAY_LIMIT), str(connections.BLOGGER_MINUTE_LIMIT))], "설계 문서의 한도 숫자는 하나뿐이고 소스의 상수와 같다")


class SourceTest(unittest.TestCase):
    def test_the_module_only_calls_the_read_through_the_flows_meter_and_never_writes(self):
        tree = ast.parse((SRC / "service" / "blogger_blogs.py").read_text(encoding="utf-8"))
        text = ast.unparse(tree)
        self.assertIn("flow._api(ctx, entry, secrets, adapter, meter, KIND, lambda token: blogs_api.list_my_blogs(adapter.client, token))", text, "읽기는 흐름의 한도·401 한 번 다시 길(`_api`)을 지난다")
        called = {node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))}
        self.assertEqual(called & {"mark_check", "put", "set", "save", "delete", "write_text", "write_bytes", "save_slot", "add_entry", "update_entry", "request", "insert_draft", "revoke", "exchange"}, set(), "상태·보관소·쓰기 호출이 없다")
        self.assertEqual(blogs_api.USE, "blogger_read")


if __name__ == "__main__":
    unittest.main()
