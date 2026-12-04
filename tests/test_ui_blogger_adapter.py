"""Blogger 어댑터(`ui/blogger_adapter.py`)를 **진짜 서비스**와 가짜 세계(가짜 구글·임시 보관소·가짜 브라우저·루프백만 허용하는 감시)로 끝까지 돌려 보는 시험(UI1C-BLOGGER B2, 결정 D-935에서 D-940, 설계서 6-4).
세계는 `tests/blogger_flow_support.py` 의 `FlowCase` 를 그대로 쓴다(서비스 시험과 같은 세계 — 스위치는 시험 안에서만 임시로 켠다). 지키는 것:
  · 읽기는 접속하지 않고 값을 꺼내 쓰지 않는다 · 로그인은 열기 함수가 없거나 거짓·예외면 곧바로 끝난다 · 확인(`confirmed is True`)이 없으면 서비스를 한 번도 부르지 않는다 · 연결 확인의 두 읽기
  · 연결 끊기(구글 취소가 먼저·실패하면 아무것도 지우지 않음·이 PC 의 값만은 두 확인 인자 둘 다) · 검토→승인→저장이 끝까지 돌고 라벨은 검토 때 그대로이며 대표 사진은 주지 않는다 · 사진 글은 검토에서 멈춘다
  · 24시간: 서비스가 준 상태가 '연결 확인 필요' 로 돌아가면 저장 직전 재읽기가 서비스를 안 부른다 · 취소(교환 전·교환 뒤) · 오류 문장은 고정이고 입력한 글이 없다 · 가짜가 거짓말하지 않는다 · 진짜 앱 배선.
"""
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import blogger_flow_support as bfs  # noqa: E402
import blogger_support as bs  # noqa: E402
import capability_support as cs  # noqa: E402
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.content.model import Asset  # noqa: E402
from chanceblog_desktop.publish import blogger as api  # noqa: E402
from chanceblog_desktop.service import blogger_flow as flow  # noqa: E402
from chanceblog_desktop.service import blogger_review as review_service  # noqa: E402
from chanceblog_desktop.service import projects  # noqa: E402
from chanceblog_desktop.ui import blogger_adapter  # noqa: E402
from chanceblog_desktop.ui.adapters import ServiceHomeProvider  # noqa: E402
from chanceblog_desktop.ui.core import app_state, blogger, blogger_fake, blogger_view, jobs, open_state  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

EN, KO = "blogger_en", "blogger_ko"
PROGRESS, NEVER = (lambda *args, **kwargs: None), (lambda: False)
REFUSED = ("busy", "unconfirmed", "state", "refused")                            # 컨트롤러의 시작 함수가 서비스를 부르지 않고 돌려주는 거절 상태들(`started` 가 아니다)
CANARY_PARTS = (bs.CLIENT_ID, bs.CLIENT_SECRET, bs.REFRESH, bs.CODE, bfs.CLIENT_ID_KO, bfs.CLIENT_SECRET_KO)


def mock_text_blocks(found):
    return mock.patch.object(blogger_adapter.rules, "text_blocks", return_value=found)


def opener_of(browser):
    """가짜 브라우저를 열기 함수 모양(주소를 받아 열었는지 돌려줌)으로 — 진짜 셸의 열기 함수는 열었으면 참을 돌려준다."""
    return lambda url: (browser(url), True)[1]


class AdapterCase(bfs.FlowCase):
    def setUp(self):
        super().setUp()
        self.adapter = blogger_adapter.ServiceBloggerProvider(context_factory=lambda data_dir=None: self.ctx)

    def new_post(self, title=bfs.TITLE, markdown=bfs.BODY_MARKDOWN, **kwargs):
        return projects.new_project(self.ctx, title, markdown, **kwargs).project_id

    def log_in(self, slot=EN, mode="allow"):
        browser = bfs.FakeBrowser(self.google, mode)
        outcome = self.adapter.login(blogger.LoginRequest(slot, opener_of(browser), True), PROGRESS, NEVER)
        browser.join()
        return outcome

    def check(self, slot=EN, confirmed=True):
        return self.adapter.check_blog(blogger.CheckRequest(slot, confirmed), PROGRESS, NEVER)

    def connect(self, slot=EN):
        self.log_in(slot)
        self.check(slot, False)
        return self.check(slot, True)

    def reviewed(self, project_id, slot=EN, tags=()):
        return self.adapter.review(blogger.ReviewRequest(project_id, slot, tuple(tags)), PROGRESS, NEVER)

    def approved(self, project_id, slot=EN, revision=1):
        return self.adapter.approve(blogger.ApproveRequest(project_id, slot, revision, True), PROGRESS, NEVER)

    def saved(self, project_id, slot=EN, revision=1, confirmed=True):
        return self.adapter.save_draft(blogger.SaveRequest(project_id, slot, revision, confirmed), PROGRESS, NEVER)

    def state_of(self, slot=EN):
        return {item.slot: item for item in self.adapter.load_state(PROGRESS, NEVER).slots}[slot]

    def assertNoSecret(self, value):
        text = repr(value)
        for canary in CANARY_PARTS:
            self.assertNotIn(canary, text)


class BloggerAdapterRealServiceTest(AdapterCase):
    def test_the_state_read_shows_the_four_words_and_never_calls_google(self):
        data = self.adapter.load_state(PROGRESS, NEVER)
        self.assertEqual([item.slot for item in data.slots], [EN, KO])
        self.assertEqual({item.state for item in data.slots}, {blogger.STATE_LOGIN_NEEDED})
        self.assertTrue(all(item.has_entry and item.blog_id_ok and item.store_ok and not item.logged_in for item in data.slots))
        self.log_in(EN)
        self.assertEqual(self.state_of(EN).state, blogger.STATE_NEEDS_CHECK)
        self.assertEqual(self.state_of(KO).state, blogger.STATE_LOGIN_NEEDED)
        self.check(EN, False)
        self.assertEqual(self.state_of(EN).state, blogger.STATE_NEEDS_CHECK, "첫 읽기는 연결됨으로 적지 않는다")
        self.check(EN, True)
        self.assertEqual(self.state_of(EN).state, blogger.STATE_CONNECTED)
        self.assertEqual(self.wire.calls, [])
        again = len(self.google.summaries())
        self.adapter.load_state(PROGRESS, NEVER)
        self.assertEqual(len(self.google.summaries()), again, "상태 읽기는 구글을 부르지 않는다")
        self.assertNoSecret(data)

    def test_a_slot_whose_entry_was_removed_reads_as_not_connected(self):
        from chanceblog_desktop.service import connections as cn
        cn.remove_entry(self.ctx, self.entry(KO).entry_id, confirmed=True, keystore=self.store)
        found = {item.slot: item for item in self.adapter.load_state(PROGRESS, NEVER).slots}
        self.assertEqual((found[KO].state, found[KO].has_entry), (blogger.STATE_NOT_CONNECTED, False))
        self.assertEqual(found[EN].state, blogger.STATE_LOGIN_NEEDED)

    def test_login_stores_the_value_only_in_the_keystore_and_the_outcome_holds_no_secret(self):
        outcome = self.log_in(EN)
        self.assertEqual((outcome.kind, outcome.slot), ("logged_in", EN))
        self.assertEqual(outcome.state.state, blogger.STATE_NEEDS_CHECK)
        self.assertTrue(outcome.state.logged_in)
        self.assertNoSecret(outcome)
        self.assertEqual(self.wire.calls, [], "루프백 밖으로 나가는 연결이 없다")
        replaced = self.log_in(EN)
        self.assertEqual(replaced.flags, ("replaced",), "이미 로그인돼 있던 것을 새로 받으면 고정 낱말로만 알린다")

    def test_a_browser_that_is_missing_false_or_broken_ends_the_login_at_once_with_the_screen_reason(self):
        """F-23·DQ-40 — 열기 함수가 없거나(None) 열지 못했거나(거짓) 예외를 내면 3분을 기다리지 않고 '브라우저 로그인 창을 열지 못했어요' 로 끝나고 아무것도 저장하지 않는다."""
        for label, opener in (("없음", None), ("거짓", lambda url: False), ("예외", lambda url: (_ for _ in ()).throw(RuntimeError("CANARY_OPENER_ERROR")))):
            with self.subTest(opener=label):
                began = time.monotonic()
                with self.assertRaises(blogger.BloggerFailure) as caught:
                    self.adapter.login(blogger.LoginRequest(EN, opener, True), PROGRESS, NEVER)
                self.assertLess(time.monotonic() - began, 10, "3분을 헛되이 기다리지 않는다")
                self.assertEqual(caught.exception.code, "BLOGGER_LOGIN_FAILED")
                self.assertEqual(caught.exception.kind, "fix_setup")
                self.assertIn(T["bg_reason_no_window"], caught.exception.user_message)
                self.assertNotIn("CANARY_OPENER_ERROR", caught.exception.user_message)
                self.assertNotIn("창구", caught.exception.user_message)
                self.assertFalse(self.state_of(EN).logged_in)
        self.assertEqual(self.google.requests, [])

    def test_without_a_true_confirmation_the_service_is_never_called(self):
        """둘째 겹 — 컨트롤러가 확인창을 본 뒤에만 `confirmed=True` 를 만든다. 어댑터는 `is True` 가 아니면(1·"yes"·None 포함) 서비스를 부르지 않는다(MU-02)."""
        pid = self.new_post()
        self.reviewed(pid)
        self.approved(pid)
        self.connect(EN)
        self.google.requests.clear()
        wire_before = list(self.wire.calls)
        for value in (False, None, 1, "yes"):
            for label, call in (("login", lambda: self.adapter.login(blogger.LoginRequest(EN, lambda url: True, value), PROGRESS, NEVER)),
                                ("disconnect", lambda: self.adapter.disconnect(blogger.DisconnectRequest(EN, False, False, value), PROGRESS, NEVER)),
                                ("approve", lambda: self.adapter.approve(blogger.ApproveRequest(pid, EN, 1, value), PROGRESS, NEVER)),
                                ("save", lambda: self.adapter.save_draft(blogger.SaveRequest(pid, EN, 1, value), PROGRESS, NEVER))):
                with self.subTest(call=label, value=value), self.assertRaises(blogger.BloggerFailure) as caught:
                    call()
                self.assertEqual(caught.exception.code, "CONFIRMATION_REQUIRED")
        self.assertEqual(self.google.requests, [], "가짜 구글이 한 건도 받지 않았다")
        self.assertEqual(self.wire.calls, wire_before)
        self.assertTrue(self.state_of(EN).logged_in)
        self.assertEqual(self.variant(pid).status, st.APPROVED)

    def test_check_has_two_reads_and_only_the_second_marks_the_slot(self):
        self.log_in(EN)
        first = self.check(EN, False)
        self.assertEqual((first.blog.confirmed, first.state.state), (False, blogger.STATE_NEEDS_CHECK))
        self.assertEqual(first.blog.blog_id, bs.BLOG_EN)
        self.assertIn("블로그", first.blog.name)
        for loose in (1, "yes", None):
            self.assertEqual(self.check(EN, loose).blog.confirmed, False, "`confirmed is True` 가 아니면 사람이 확인한 것이 아니다")
            self.assertEqual(self.state_of(EN).state, blogger.STATE_NEEDS_CHECK)
        second = self.check(EN, True)
        self.assertEqual((second.blog.confirmed, second.state.state), (True, blogger.STATE_CONNECTED))
        self.assertNoSecret(second)
        self.assertEqual(self.state_of(KO).state, blogger.STATE_LOGIN_NEEDED, "영문 확인이 한글 칸으로 번지지 않는다")

    def test_the_slot_chips_use_the_matching_service_slot_and_blog_number(self):
        """MU-35 — `영문` 이 `blogger_en` 항목(영문 블로그 번호)을, `한글` 이 `blogger_ko` 항목을 쓴다."""
        for slot, blog in ((EN, bs.BLOG_EN), (KO, bs.BLOG_KO)):
            self.cool()
            self.log_in(slot)
            self.assertEqual(self.check(slot, False).blog.blog_id, blog)
        reads = [item for item in self.google.requests if item.method == "GET" and "/blogs/" in item.path]
        self.assertEqual([item.path.split("/")[4] for item in reads], [bs.BLOG_EN, bs.BLOG_KO])

    def test_disconnect_revokes_first_and_a_failure_clears_nothing(self):
        self.connect(EN)
        self.google.push("revoke", bs.DISCONNECT)
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.adapter.disconnect(blogger.DisconnectRequest(EN, False, False, True), PROGRESS, NEVER)
        self.assertEqual((caught.exception.code, caught.exception.kind), ("NETWORK_OFFLINE", "retry"))
        self.assertTrue(self.state_of(EN).logged_in, "구글 취소가 안 되면 아무것도 지우지 않는다(MU-15)")
        self.cool()
        self.advance(minutes=2)
        done = self.adapter.disconnect(blogger.DisconnectRequest(EN, False, False, True), PROGRESS, NEVER)
        self.assertEqual((done.kind, done.state.state, done.flags), ("disconnected", blogger.STATE_LOGIN_NEEDED, ("revoked",)))
        self.assertIn("revoke", " ".join(self.google.summaries()))

    def test_this_pc_only_without_the_understood_flag_stops_and_nothing_is_cleared(self):
        """MU-16 — '이 PC 의 값만 지우기' 는 센 확인창 뒤의 '이해했음' 까지 있어야 한다. 하나만 오면 일반 끊기로 낮추지 않고 멈춘다."""
        self.connect(EN)
        self.google.requests.clear()
        for understood in (False, None, 1, "yes"):
            with self.subTest(understood=understood), self.assertRaises(blogger.BloggerFailure) as caught:
                self.adapter.disconnect(blogger.DisconnectRequest(EN, True, understood, True), PROGRESS, NEVER)
            self.assertEqual(caught.exception.code, "CONFIRMATION_REQUIRED")
        self.assertEqual(self.google.requests, [])
        self.assertTrue(self.state_of(EN).logged_in)

    def test_the_understood_flag_alone_does_not_make_it_local_only(self):
        self.connect(EN)
        self.google.requests.clear()
        result = self.adapter.disconnect(blogger.DisconnectRequest(EN, False, True, True), PROGRESS, NEVER)
        self.assertEqual(self.google.count("revoke"), 1, "이 PC 의 값만이 아니므로 구글 취소가 먼저 불렸다")
        self.assertEqual(result.flags, ("revoked",))

    def test_this_pc_only_with_both_flags_clears_the_local_value_without_a_google_request(self):
        self.connect(EN)
        self.google.requests.clear()
        result = self.adapter.disconnect(blogger.DisconnectRequest(EN, True, True, True), PROGRESS, NEVER)
        self.assertEqual((result.state.state, result.flags), (blogger.STATE_LOGIN_NEEDED, ()))
        self.assertEqual(self.google.requests, [], "구글에는 접속하지 않았다(그래서 센 확인을 한 번 더 받는다)")

    def test_review_approve_save_runs_end_to_end_with_the_review_labels_and_no_hero(self):
        pid = self.new_post()
        self.connect(EN)
        outcome = self.reviewed(pid, EN, ("생활", "건강"))
        slot = outcome.post.slot(EN)
        self.assertEqual((outcome.kind, slot.status), ("reviewed", st.REVIEW_REQUIRED))
        self.assertEqual(slot.summary.labels, ("생활", "건강"))
        self.assertGreater(slot.summary.html_chars, 0)
        self.assertEqual(outcome.post.slot(KO).status, st.NOT_STARTED, "영문 검토가 한글 칸으로 번지지 않는다")
        self.assertIsNotNone(outcome.post.health, "검토 중이면 글 검토와 같은 함수의 두 점검이 따라온다")
        approved = self.approved(pid, EN, outcome.post.revision)
        self.assertEqual(approved.post.slot(EN).status, st.APPROVED)
        result = self.saved(pid, EN, outcome.post.revision)
        self.assertEqual((result.kind, result.post.slot(EN).status), ("saved", st.DRAFT_SAVED))
        inserts = self.inserts()
        self.assertEqual(len(inserts), 1)
        self.assertEqual(inserts[0].query.get("isDraft"), "true", "초안으로만 저장한다")
        self.assertEqual(inserts[0].json()["labels"], ["생활", "건강"], "저장 때 라벨은 검토 때 라벨 그대로다")
        self.assertEqual(self.google.violations, [])
        self.assertNotIn("DELETE", " ".join(self.google.summaries()))
        self.assertNotIn("PUT", " ".join(self.google.summaries()))

    def test_an_image_post_stops_in_review_without_any_google_request_or_store_change(self):
        pid = self.new_post("사진 글", assets=(Asset("CANARY_photo_name.png"),))
        revision_before = self.variant(pid).rendered_revision
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.reviewed(pid, EN)
        self.assertEqual((caught.exception.code, caught.exception.kind), ("BLOGGER_IMAGE_UNSUPPORTED", "image"))
        self.assertIn("1장", caught.exception.user_message)
        self.assertNotIn("CANARY_photo_name", caught.exception.user_message)
        self.assertEqual(self.google.requests, [])
        self.assertEqual((self.variant(pid).status, self.variant(pid).rendered_revision), (st.NOT_STARTED, revision_before))

    def test_a_stale_approval_request_is_refused_and_an_edited_post_cannot_be_approved(self):
        pid = self.new_post()
        outcome = self.reviewed(pid, EN)
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.approved(pid, EN, outcome.post.revision + 1)
        self.assertEqual(caught.exception.kind, "state")
        self.assertEqual(self.variant(pid).status, st.REVIEW_REQUIRED)
        with self.ctx.store() as store:
            project = store.load(pid)
            project.edit(source_content=bfs.BODY_MARKDOWN + "\n\n고친 문단입니다.\n")
            store.save(project)
        with self.assertRaises(blogger.BloggerFailure):
            self.approved(pid, EN, outcome.post.revision)
        self.assertNotEqual(self.variant(pid).status, st.APPROVED)

    def test_a_save_for_another_revision_than_the_reviewed_one_is_refused_before_any_google_request(self):
        """저장 요청의 판이 승인한(검토 때 저장된 요약의) 판과 다르면 서비스를 부르지 않는다 — 확인창을 본 판과 나가는 글이 어긋나지 않게 하는 마지막 비교(변이 MU-S6 이 처음 살아남아 더한 시험)."""
        pid = self.new_post()
        self.connect(EN)
        self.reviewed(pid, EN, ("생활",))
        self.approved(pid, EN)
        before = list(self.google.requests)
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.saved(pid, EN, revision=2)
        self.assertEqual((caught.exception.code, caught.exception.kind), ("STATUS_TRANSITION_INVALID", "state"))
        self.assertEqual(list(self.google.requests), before, "구글에 한 번도 가지 않았다")
        self.assertEqual(self.inserts(), [])
        self.assertEqual(self.variant(pid).status, st.APPROVED)
        self.assertEqual(self.saved(pid, EN, revision=1).kind, "saved", "같은 판이면 저장된다")

    def test_a_post_with_a_health_claim_or_a_key_shape_cannot_be_approved_through_the_adapter(self):
        fake_key = "AIza" + "SyCANARY" + "0123456789abcdefghijklmnopqrs"
        with self.assertRaises(Exception) as caught:
            self.new_post("키 글", bfs.BODY_MARKDOWN + "\n\n" + fake_key + "\n")
        self.assertIn("SECRET", getattr(caught.exception, "code", ""))
        pid = self.new_post()
        self.reviewed(pid, EN)
        with mock_text_blocks(("secret",)):
            with self.assertRaises(blogger.BloggerFailure) as stopped:
                self.approved(pid, EN, 1)
        self.assertEqual((stopped.exception.code, stopped.exception.kind), ("REVIEW_BLOCKED", "fix_post"))
        self.assertEqual(self.variant(pid).status, st.REVIEW_REQUIRED)

    def test_saving_rereads_the_slot_and_never_calls_the_service_when_it_is_not_connected(self):
        pid = self.new_post()
        self.reviewed(pid, EN)
        self.approved(pid, EN)
        self.log_in(EN)
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.saved(pid, EN)
        self.assertEqual((caught.exception.kind, caught.exception.code), ("needs_check", "BLOGGER_NOT_CONNECTED"))
        self.assertEqual(self.inserts(), [])
        self.assertEqual(self.variant(pid).status, st.APPROVED)

    def test_not_draft_gives_the_blocking_failure_and_the_post_becomes_failed(self):
        pid = self.new_post()
        self.connect(EN)
        self.reviewed(pid, EN)
        self.approved(pid, EN)
        self.google.mode["insert"] = "ignore_draft"
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.saved(pid, EN)
        failure = caught.exception
        self.assertEqual((failure.code, failure.kind, failure.blocking), ("BLOGGER_NOT_DRAFT", "operator", True))
        self.assertEqual(self.variant(pid).status, st.PUBLISH_FAILED)
        self.assertEqual(len(self.inserts()), 1, "같은 글을 다시 보내지 않았다")

    def test_an_unknown_result_gives_the_other_blocking_failure_and_is_not_resent(self):
        pid = self.new_post()
        self.connect(EN)
        self.reviewed(pid, EN)
        self.approved(pid, EN)
        self.google.push("insert", bs.DISCONNECT)
        self.google.push("list", bs.Reply(200, {"items": []}))
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.saved(pid, EN)
        self.assertEqual((caught.exception.code, caught.exception.blocking), ("BLOGGER_DRAFT_UNKNOWN", True))
        self.assertEqual(self.variant(pid).status, st.APPROVED)

    def test_the_load_post_state_reads_two_layers_images_and_the_language_share_without_writing(self):
        pid = self.new_post()
        self.reviewed(pid, EN)
        files_before = sorted(path.name for path in Path(self.ctx.workspace.root).rglob("*") if path.is_file())
        post = self.adapter.load_post_state(pid, PROGRESS, NEVER)
        self.assertEqual(post.project_id, pid)
        self.assertEqual([item.slot for item in post.slots], [EN, KO])
        self.assertEqual(post.slot(EN).status, st.REVIEW_REQUIRED)
        self.assertIsNotNone(post.slot(EN).summary)
        self.assertIsNone(post.slot(KO).summary)
        self.assertIsNotNone(post.health)
        self.assertEqual(post.spots, ())
        self.assertGreaterEqual(post.hangul, 30, "예시 글은 한글이 많다")
        self.assertEqual(sorted(path.name for path in Path(self.ctx.workspace.root).rglob("*") if path.is_file()), files_before, "읽기는 파일을 만들지도 바꾸지도 않는다")

    def test_a_missing_post_is_a_fixed_not_found_sentence_without_the_typed_text(self):
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.adapter.load_post_state("ffffffff" + "ffffffff", PROGRESS, NEVER)
        self.assertEqual(caught.exception.kind, "notfound")
        self.assertNotIn("ffffffff", caught.exception.user_message)


class BloggerOpenUrlWrapTest(AdapterCase):
    def test_a_browser_that_opens_is_called_with_the_login_address_and_the_login_completes(self):
        seen = []
        browser = bfs.FakeBrowser(self.google, "allow")

        def opener(url):
            seen.append(url)
            browser(url)
            return True

        outcome = self.adapter.login(blogger.LoginRequest(EN, opener, True), PROGRESS, NEVER)
        browser.join()
        self.assertEqual(outcome.kind, "logged_in")
        self.assertEqual(len(seen), 1)
        self.assertTrue(seen[0].startswith("https://accounts.google.com/"))


class BloggerLoginCancelTest(AdapterCase):
    """취소(DQ-42) — 컨트롤러와 진짜 작업 틀·진짜 어댑터·진짜 서비스를 이어서 본다."""

    def setUp(self):
        super().setUp()
        self.runner = jobs.JobRunner()
        self.ctl = blogger_view.BloggerController(self.adapter, self.runner)
        patcher = mock.patch.object(open_state, "read_open_state", return_value=open_state.OpenState(blogger_login=True, blogger_draft=True, blogger_input=True))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.started = []

    def start_login(self, opener):
        self.ctl.open_url = opener
        self.ctl.apply_loaded(self.adapter.load_state(PROGRESS, NEVER))
        self.assertIsNotNone(self.ctl.login_dialog(EN))
        progress = []
        status, job = self.ctl.start_login(EN, on_progress=lambda fraction, text: progress.append(fraction), on_done=lambda *a: None, on_error=lambda *a: None, on_cancel=lambda *a: None)
        self.assertEqual(status, "started")
        return job, progress

    def test_a_cancel_before_the_code_arrives_ends_as_cancelled_and_stores_nothing(self):
        browser = bfs.FakeBrowser(self.google, "never")
        job, progress = self.start_login(opener_of(browser))
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not progress:
            time.sleep(0.05)
        self.assertTrue(progress, "서비스가 취소를 확인할 때마다 경과가 온다")
        self.assertTrue(self.ctl.cancel_login())
        job.join(15)
        self.assertEqual(job.state, jobs.Job.CANCELLED)
        self.assertEqual(self.ctl.apply_write_cancelled(), {"reload_state": True})
        self.assertEqual(self.ctl.notice, ("info", T["bg_login_cancel_sent"]))
        self.assertFalse(self.state_of(EN).logged_in)
        self.assertEqual(progress, sorted(progress), "경과는 줄지 않는다")
        self.assertLessEqual(max(progress), 1.0)
        self.assertEqual(self.google.count("token"), 0)

    def test_a_cancel_that_arrives_after_the_exchange_leaves_the_value_saved_and_the_sentence_fixed(self):
        """W-7 '교환 뒤 취소' — 서비스는 토큰 교환 뒤의 취소를 보지 않아 갱신용 값을 저장하고 끝나는데 작업 틀은 취소로 알린다. 문장은 '아무것도 저장하지 않았어요' 가 아니고 다시 읽은 상태가 '연결 확인 필요' 다."""
        original = api.BloggerAdapter.exchange
        runner = self.runner

        def exchange(adapter_self, *args, **kwargs):
            runner.cancel(blogger_view.WRITE_KEY)                                   # 코드는 이미 받았다 — 이제 취소 신호가 켜진다
            return original(adapter_self, *args, **kwargs)

        browser = bfs.FakeBrowser(self.google, "allow")
        with mock.patch.object(api.BloggerAdapter, "exchange", exchange):
            job, progress = self.start_login(opener_of(browser))
            job.join(20)
        browser.join()
        self.assertEqual(job.state, jobs.Job.CANCELLED, "취소 신호가 켜져 있으면 끝난 결과도 버려진다")
        actions = self.ctl.apply_write_cancelled()
        self.assertEqual(actions, {"reload_state": True})
        self.assertNotIn("저장하지 않았어요", self.ctl.notice[1])
        self.assertEqual(self.ctl.notice[1], T["bg_login_cancel_sent"])
        self.assertTrue(self.state_of(EN).logged_in, "서비스는 값을 저장했다 — 다시 읽은 상태가 그것을 보인다")
        self.assertEqual(self.state_of(EN).state, blogger.STATE_NEEDS_CHECK)


class BloggerWriteSerializationTest(AdapterCase):
    """A4 독립 검증의 사실 1·2(총괄 전달) — 영문·한글 검토·승인·승인 취소는 서비스에서 `<글번호>-<슬롯>` 열쇠로 따로 잠겨 서로를 막지 않고 각자 글 하나를 통째로 읽고 쓴다(진짜 스레드 150번 중 9–15% 에서 한쪽
    변경이 덮였다 — 승인 취소가 되살아나는 쪽은 안전하지 않은 방향). 그래서 화면은 한 글의 두 칸(과 다른 쓰기)을 **한 작업 열쇠**로 한 번에 하나씩만 돌린다: 첫 일이 서비스 안에 있는 동안 다른 칸의 단추를 눌러도 서비스는
    겹쳐 불리지 않고 뒤에 누른 것은 줄 서지 않고 거절된다. 또 저장은 승인한 글과 보내는 글이 같은지 서비스가 강제하지 않으므로 화면이 대표 사진(`hero`)을 주지 않고 검토 때 라벨을 그대로 넘긴다."""

    def setUp(self):
        super().setUp()
        self.runner = jobs.JobRunner()
        self.ctl = blogger_view.BloggerController(self.adapter, self.runner)
        patcher = mock.patch.object(open_state, "read_open_state", return_value=open_state.OpenState(blogger_login=True, blogger_draft=True, blogger_input=True))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.lock, self.active, self.peak, self.entered = threading.Lock(), 0, 0, []
        self.gate, self.inside = threading.Event(), threading.Event()
        self.addCleanup(self.gate.set)

    def watch(self, module, name):
        """서비스 함수를 감싼다 — 안에 든 동안 숫자를 세고(겹침 최댓값) 문이 열릴 때까지 기다린다."""
        real = getattr(module, name)

        def wrapper(*args, **kwargs):
            with self.lock:
                self.active += 1
                self.peak = max(self.peak, self.active)
                self.entered.append((name, args[2]))
            self.inside.set()
            try:
                self.gate.wait(10)
                return real(*args, **kwargs)
            finally:
                with self.lock:
                    self.active -= 1

        patcher = mock.patch.object(module, name, wrapper)
        patcher.start()
        self.addCleanup(patcher.stop)

    def load_post(self, project_id, revision=1):
        results = {}
        job = self.ctl.start_load_post(project_id, revision, on_done=lambda result, _p: results.setdefault("ok", result))
        job.join(20)
        self.assertTrue(self.ctl.apply_post(results["ok"]))

    def write(self, starter, *args):
        results = {}
        status, job = starter(*args, on_done=lambda result, _p: results.setdefault("ok", result), on_error=lambda failure, _p: results.setdefault("failed", failure), on_cancel=lambda _p: results.setdefault("cancelled", True))
        if job is not None:
            job.join(20)
        if "ok" in results:
            self.ctl.apply_write_ok(results["ok"])
        elif "failed" in results:
            self.ctl.apply_write_failed(results["failed"])
        return status, results

    def two_reviewed(self):
        pid = self.new_post()
        self.reviewed(pid, EN)
        self.reviewed(pid, KO)
        return pid

    def test_while_one_slot_is_inside_the_service_every_other_write_is_refused_and_the_service_is_entered_once(self):
        pid = self.two_reviewed()
        self.watch(review_service, "grant_approval")
        self.watch(review_service, "revoke_approval")
        self.watch(review_service, "request_review")
        self.watch(flow, "save_draft")
        self.load_post(pid)
        self.ctl.select_slot(EN)
        self.assertIsNotNone(self.ctl.approve_dialog())
        status, first = self.ctl.start_approve(on_done=lambda *a: None, on_error=lambda *a: None, on_cancel=lambda *a: None)
        self.assertEqual(status, "started")
        self.assertTrue(self.inside.wait(10), "첫 일이 서비스 안에 있다")
        self.assertTrue(self.ctl.busy)
        self.ctl.select_slot(KO)
        self.assertIsNone(self.ctl.approve_dialog(), "다른 쓰기가 도는 동안은 확인창도 열지 않는다")
        self.assertIsNone(self.ctl.save_dialog())
        attempts = {"approve": self.ctl.start_approve, "revoke": self.ctl.start_revoke, "save": self.ctl.start_save, "review": lambda: self.ctl.start_review("")}
        for name, attempt in attempts.items():
            with self.subTest(attempt=name):
                status, job = attempt()
                self.assertIn(status, REFUSED)
                self.assertNotIsInstance(job, jobs.Job, "거절은 작업을 만들지 않는다(둘째 값은 이유 글자일 수 있다)")
        self.ctl.select_slot(EN)
        self.assertIn(self.ctl.start_revoke()[0], REFUSED, "같은 칸의 취소도 같은 열쇠가 막는다")
        self.gate.set()
        first.join(20)
        self.assertEqual(self.entered, [("grant_approval", EN)], "서비스는 한 번, 영문 칸으로만 불렸다")
        self.assertEqual(self.peak, 1, "서비스 함수가 겹쳐 불리지 않았다")
        self.assertEqual(self.variant(pid, EN).status, st.APPROVED)
        self.assertEqual(self.variant(pid, KO).status, st.REVIEW_REQUIRED, "뒤에 누른 한글 칸은 건드리지 않았다(줄 서지도 않았다)")
        self.assertFalse(self.ctl.busy)

    def test_a_connection_write_and_a_post_write_share_the_same_key_so_they_never_overlap_either(self):
        pid = self.two_reviewed()
        self.watch(review_service, "grant_approval")
        self.load_post(pid)
        self.ctl.apply_loaded(self.adapter.load_state(PROGRESS, NEVER))
        self.ctl.select_slot(EN)
        self.assertIsNotNone(self.ctl.approve_dialog())
        status, first = self.ctl.start_approve(on_done=lambda *a: None, on_error=lambda *a: None, on_cancel=lambda *a: None)
        self.assertEqual(status, "started")
        self.assertTrue(self.inside.wait(10))
        self.assertIsNone(self.ctl.login_dialog(KO), "승인이 서비스 안에 있는 동안은 로그인 설명 상자도 열지 않는다")
        self.assertIn(self.ctl.start_check(KO)[0], REFUSED)
        self.assertIn(self.ctl.start_disconnect(KO)[0], REFUSED)
        self.assertIn(self.ctl.start_login(KO)[0], REFUSED)
        self.assertEqual(self.google.requests, [], "거절된 연결 쓰기는 구글에 한 번도 가지 않았다")
        self.gate.set()
        first.join(20)
        self.assertEqual((self.peak, len(self.entered)), (1, 1))

    def test_a_revoke_is_followed_by_a_read_review_and_a_resurrected_approval_is_drawn_as_it_is(self):
        pid = self.new_post()
        self.connect(EN)
        self.reviewed(pid, EN)
        self.approved(pid, EN)
        self.load_post(pid)
        self.ctl.select_slot(EN)
        calls = []
        real_revoke, real_read, real_grant = review_service.revoke_approval, review_service.read_review, review_service.grant_approval

        def revoke(*args, **kwargs):
            calls.append("revoke")
            result = real_revoke(*args, **kwargs)
            real_grant(args[0], args[1], args[2])                                 # 다른 쓰기가 낡은 사본으로 덮어 승인이 되살아난 것과 같다(영문·한글 쓰기가 부딪친 경우)
            calls.append("regrant")
            return result

        def read(*args, **kwargs):
            calls.append("read")
            return real_read(*args, **kwargs)

        with mock.patch.object(review_service, "revoke_approval", revoke), mock.patch.object(review_service, "read_review", read):
            status, results = self.write(self.ctl.start_revoke)
        self.assertEqual(status, "started")
        self.assertEqual(calls[:2], ["revoke", "regrant"])
        self.assertIn("read", calls[2:], "승인 취소 뒤에는 read_review 로 상태를 다시 읽는다")
        self.assertEqual(self.ctl.post.slot(EN).status, st.APPROVED, "다시 읽은 상태를 그대로 그린다")
        self.assertEqual(self.ctl.post_notice, ("warning", T["bg_revoke_still"]), "취소했다고 단정하지 않는다")
        self.assertEqual(self.write(self.ctl.start_revoke)[0], "started")
        self.assertEqual((self.ctl.post.slot(EN).status, self.ctl.post_notice), (st.REVIEW_REQUIRED, ("ok", T["bg_revoke_done"])))

    def test_the_service_gets_exactly_the_review_labels_and_never_a_hero(self):
        pid = self.new_post()
        self.connect(EN)
        self.reviewed(pid, EN, ("생활", "건강"))
        self.approved(pid, EN)
        seen = []
        real = flow.save_draft

        def spy(*args, **kwargs):
            seen.append((args, dict(kwargs)))
            return real(*args, **kwargs)

        with mock.patch.object(flow, "save_draft", spy):
            self.saved(pid, EN)
        self.assertEqual(len(seen), 1)
        args, kwargs = seen[0]
        self.assertEqual(args[1:], (pid, EN))
        self.assertEqual(set(kwargs), {"confirmed", "tags"}, "대표 사진(`hero`)도 그 밖의 인자도 주지 않는다")
        self.assertIs(kwargs["confirmed"], True)
        self.assertEqual(tuple(kwargs["tags"]), ("생활", "건강"), "라벨은 `read_review` 가 돌려준 검토 때 값 그대로다")
        self.assertEqual(self.inserts()[0].json()["labels"], ["생활", "건강"])


class BloggerAdapterFailureTest(unittest.TestCase):
    def test_every_code_has_a_kind_a_fixed_sentence_and_no_code_name_in_it(self):
        from chanceblog_desktop.errors import AppError
        for code in sorted(set(blogger_adapter.KIND_OF_CODE) | set(blogger_adapter.TEXT_OF_CODE)):
            with self.subTest(code=code):
                failure = blogger_adapter.failure_of(AppError(code, {"위치": "본문 3번째 줄", "유형": "구글 키", "재시도 가능 시각": "10:30", "사진 수": "2", "이유": "시간이 지났거나 취소했어요"}))
                self.assertIn(failure.kind, blogger.KINDS_OF_FAILURE)
                self.assertTrue(failure.user_message.strip())
                self.assertNotIn(code, failure.user_message)
                self.assertEqual(failure.code, code)
        unknown = blogger_adapter.failure_of(AppError("UNKNOWN_CODE_FOR_TEST"))
        self.assertEqual((unknown.kind, unknown.code), ("internal", "UNEXPECTED_ERROR"), "모르는 코드는 서비스가 UNEXPECTED_ERROR 로 바꾸고 화면은 일반 문장이다")
        self.assertEqual(unknown.user_message, T["bg_fail_other"])

    def test_the_kinds_follow_the_design_table(self):
        from chanceblog_desktop.errors import AppError
        expected = {"BLOGGER_NOT_CONNECTED": "fix_setup", "BLOGGER_LOGIN_FAILED": "fix_setup", "BLOGGER_AUTH_EXPIRED": "fix_setup", "BLOGGER_PERMISSION_DENIED": "fix_setup", "BLOGGER_NOT_FOUND": "fix_setup",
                    "BLOGGER_SERVER_ERROR": "retry", "BLOGGER_API_NOT_ENABLED": "operator", "BLOGGER_NOT_DRAFT": "operator", "BLOGGER_DRAFT_UNKNOWN": "operator", "BLOGGER_IMAGE_UNSUPPORTED": "image",
                    "CHECK_FAILED": "check", "SECRET_SHAPE_FOUND": "secret", "STATUS_TRANSITION_INVALID": "state", "KEY_STORE_UNAVAILABLE": "fix_setup", "PUBLISH_IN_PROGRESS": "retry", "API_RATE_LIMITED": "wait",
                    "NETWORK_OFFLINE": "retry", "EXTERNAL_WRITE_DISABLED": "off", "NETWORK_DISABLED": "off"}
        for code, kind in expected.items():
            with self.subTest(code=code):
                self.assertEqual(blogger_adapter.failure_of(AppError(code)).kind, kind)

    def test_the_blog_number_problem_is_a_setup_sentence_that_names_the_real_field(self):
        from chanceblog_desktop.errors import AppError
        failure = blogger_adapter.failure_of(AppError("CONTENT_INVALID", {"항목": "블로그 번호(숫자)"}))
        self.assertEqual(failure.kind, "fix_setup")
        self.assertIn("「블로그 번호」", failure.user_message)                                          # 의도적 갱신(INPUTS-1, D-1093): Blogger 블로그의 칸 이름표가 '블로그 번호' 가 되어 안내 글도 같은 이름으로 가리킨다
        other = blogger_adapter.failure_of(AppError("CONTENT_INVALID", {"항목": "Blogger 구분(영문 또는 한글)"}))
        self.assertEqual(other.kind, "internal")

    def test_an_error_slot_value_that_looks_like_a_key_is_masked(self):
        from chanceblog_desktop.errors import AppError
        fake_key = "AIza" + "SyCANARY" + "0123456789abcdefghijklmnopqrs"
        failure = blogger_adapter.failure_of(AppError("SECRET_SHAPE_FOUND", {"위치": "본문 " + fake_key, "유형": fake_key}))
        self.assertNotIn(fake_key, failure.user_message)
        rate = blogger_adapter.failure_of(AppError("API_RATE_LIMITED", {"재시도 가능 시각": fake_key}))
        self.assertNotIn(fake_key, rate.user_message)

    def test_every_blogger_code_of_the_trouble_table_is_covered(self):
        """문서(`docs/TROUBLESHOOTING.md`)의 `BLOGGER_*` 행 코드가 모두 이 표에 있다 — 새 코드가 생기면 빨갛다."""
        import re
        text = (ROOT / "docs" / "TROUBLESHOOTING.md").read_text(encoding="utf-8")
        codes = set(re.findall(r"`(BLOGGER_[A-Z_]+)`", text))
        self.assertTrue(codes)
        missing = {code for code in codes if code not in blogger_adapter.KIND_OF_CODE}
        self.assertEqual(missing, set())

    def test_the_login_reason_table_has_exactly_the_service_reasons(self):
        from chanceblog_desktop.publish import blogger_auth as auth
        self.assertEqual(set(blogger_adapter.LOGIN_REASON_KEY), set(auth.REASONS))
        for word, key in blogger_adapter.LOGIN_REASON_KEY.items():
            with self.subTest(reason=word):
                self.assertIn(key, T)
                self.assertNotIn("창구", T[key])
        self.assertEqual(len(set(blogger_adapter.LOGIN_REASON_KEY.values())), len(auth.REASONS))
        from chanceblog_desktop.errors import AppError
        for word in auth.REASONS:
            self.assertIn(T[blogger_adapter.LOGIN_REASON_KEY[word]], blogger_adapter.failure_of(AppError("BLOGGER_LOGIN_FAILED", {"이유": word})).user_message)


class BloggerAdapterOffTest(unittest.TestCase):
    """스위치가 모두 꺼진 채(기본) 어댑터의 모든 공개 메서드는 접속·소켓·하위 프로세스 없이 끝나고 쓰기는 '꺼짐' 종류로 막힌다."""

    def test_every_public_method_makes_no_outgoing_call_and_never_leaks_an_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = ss.make_ctx(Path(tmp), repo=None, clock=ss.Clock())
            adapter = blogger_adapter.ServiceBloggerProvider(context_factory=lambda data_dir=None: ctx)
            calls = [("load_state", lambda: adapter.load_state(PROGRESS, NEVER)), ("load_post_state", lambda: adapter.load_post_state("0" * 8, PROGRESS, NEVER)),
                     ("login", lambda: adapter.login(blogger.LoginRequest(EN, lambda url: True, True), PROGRESS, NEVER)), ("check_blog", lambda: adapter.check_blog(blogger.CheckRequest(EN, True), PROGRESS, NEVER)),
                     ("disconnect", lambda: adapter.disconnect(blogger.DisconnectRequest(EN, False, False, True), PROGRESS, NEVER)), ("review", lambda: adapter.review(blogger.ReviewRequest("0" * 8, EN, ()), PROGRESS, NEVER)),
                     ("approve", lambda: adapter.approve(blogger.ApproveRequest("0" * 8, EN, 1, True), PROGRESS, NEVER)), ("revoke", lambda: adapter.revoke(blogger.RevokeRequest("0" * 8, EN), PROGRESS, NEVER)),
                     ("save_draft", lambda: adapter.save_draft(blogger.SaveRequest("0" * 8, EN, 1, True), PROGRESS, NEVER))]
            results = {}
            with og.Tripwire() as wire:
                for label, call in calls:
                    try:
                        results[label] = call()
                    except blogger.BloggerFailure as failure:
                        results[label] = failure
            self.assertEqual(wire.calls, [])
        self.assertEqual(set(results), {label for label, _call in calls})
        for label in ("login", "check_blog", "disconnect", "save_draft"):
            self.assertIsInstance(results[label], blogger.BloggerFailure, label)
            self.assertIn(results[label].kind, ("off", "needs_check", "fix_setup"), label)
        self.assertEqual(results["load_state"].slots[0].state, blogger.STATE_NOT_CONNECTED)

    def test_a_data_folder_that_is_missing_or_a_file_gives_an_easy_sentence_not_an_empty_screen(self):
        with tempfile.TemporaryDirectory() as tmp:
            for target in (str(Path(tmp) / "없는 폴더"), str(Path(tmp) / "파일.txt")):
                if target.endswith("파일.txt"):
                    Path(target).write_text("x", encoding="utf-8")
                adapter = blogger_adapter.ServiceBloggerProvider(target)
                with self.subTest(target=Path(target).name), self.assertRaises(blogger.BloggerFailure) as caught:
                    adapter.load_state(PROGRESS, NEVER)
                self.assertEqual(caught.exception.code, "DATA_DIR_NOT_FOUND")
                self.assertNotIn(tmp, caught.exception.user_message)


class BloggerTwentyFourHourTest(AdapterCase):
    """DQ-41 — 24시간 판정은 서비스가 준 슬롯 상태만 믿는다. 가짜 시계로 경계를 넘긴다(서비스 기록은 UTC 글, 화면 시계는 지역 시각)."""

    def test_the_service_state_flips_at_the_24_hour_edge_and_the_adapter_follows_it(self):
        self.connect(EN)
        self.advance(hours=23, minutes=59)
        self.assertEqual(self.state_of(EN).state, blogger.STATE_CONNECTED)
        self.advance(minutes=2)
        self.assertEqual(self.state_of(EN).state, blogger.STATE_NEEDS_CHECK)
        self.assertTrue(self.state_of(EN).logged_in)

    def test_saving_after_the_edge_is_refused_before_any_google_call_and_after_a_new_check_it_works(self):
        pid = self.new_post()
        self.connect(EN)
        outcome = self.reviewed(pid, EN)
        self.approved(pid, EN, outcome.post.revision)
        self.advance(hours=24, minutes=1)
        self.google.requests.clear()
        with self.assertRaises(blogger.BloggerFailure) as caught:
            self.saved(pid, EN, outcome.post.revision)
        self.assertEqual(caught.exception.kind, "needs_check")
        self.assertEqual(self.google.requests, [], "저장 직전 재읽기가 서비스를 부르지 않았다")
        self.cool()
        self.check(EN, False)
        self.check(EN, True)
        self.assertEqual(self.saved(pid, EN, outcome.post.revision).kind, "saved")

    def test_the_other_slot_does_not_share_the_window(self):
        self.connect(EN)
        self.advance(hours=12)
        self.cool()
        self.connect(KO)
        self.advance(hours=13)
        self.assertEqual((self.state_of(EN).state, self.state_of(KO).state), (blogger.STATE_NEEDS_CHECK, blogger.STATE_CONNECTED))


class BloggerFakeMatchesRealTest(AdapterCase):
    """가짜가 거짓말하지 않는다 — 같은 장면을 가짜 공급자와 진짜 어댑터에 돌려 화면이 보는 값(상태 글·단추 켜짐·알림)이 같다."""

    SNAP_PANEL = ("review", "approve", "revoke", "save")

    def snapshot(self, ctl, project_id=None):
        view = ctl.connection_view()
        out = {"slots": [(row["name"], row["state_text"], row["login"]["enabled"], row["check"]["enabled"], row["disconnect"]["enabled"], row["login"]["text"]) for row in view["slots"]], "notice": view["notice"]}
        if project_id is not None:
            card = ctl.post_card_view(project_id, 1)
            panel = card["panel"]
            out["panel"] = (panel["status"], {name: (panel[name]["visible"], panel[name]["enabled"]) for name in self.SNAP_PANEL}, panel["save_off"], panel["stale"], card["notice"])
        return out

    def run_scene(self, ctl, project_id):
        steps = []
        results = {}

        def go(starter, *args, **kwargs):
            out = starter(*args, on_done=lambda result, _p: results.setdefault("ok", result), on_error=lambda failure, _p: results.setdefault("failed", failure), on_cancel=lambda _p: results.setdefault("cancelled", True), **kwargs)
            status, job = out if isinstance(out, tuple) else ("started", out)
            if job is not None:
                job.join(20)
            if status == "started":
                if "ok" in results:
                    ctl.apply_write_ok(results["ok"])
                elif "failed" in results:
                    ctl.apply_write_failed(results["failed"])
            results.clear()
            return status

        def load():
            job = ctl.start_load_state(on_done=lambda result, _p: results.setdefault("ok", result))
            job.join(20)
            ctl.apply_loaded(results.pop("ok"))

        def load_post(revision):
            job = ctl.start_load_post(project_id, revision, on_done=lambda result, _p: results.setdefault("ok", result))
            job.join(20)
            ctl.apply_post(results.pop("ok"))

        load()
        steps.append(self.snapshot(ctl))
        ctl.login_dialog(EN)
        go(lambda **callbacks: ctl.start_login(EN, **callbacks))
        steps.append(self.snapshot(ctl))
        go(lambda **callbacks: ctl.start_check(EN, **callbacks))
        ctl.check_dialog()
        go(ctl.start_check_confirm)
        steps.append(self.snapshot(ctl))
        load_post(1)
        ctl.select_slot(EN)
        steps.append(self.snapshot(ctl, project_id))
        go(ctl.start_review, "생활")
        steps.append(self.snapshot(ctl, project_id))
        ctl.approve_dialog()
        go(ctl.start_approve)
        steps.append(self.snapshot(ctl, project_id))
        ctl.save_dialog()
        go(ctl.start_save)
        steps.append(self.snapshot(ctl, project_id))
        ctl.disconnect_dialog(EN)
        go(lambda **callbacks: ctl.start_disconnect(EN, **callbacks))
        steps.append(self.snapshot(ctl, project_id))
        return steps

    def test_the_fake_and_the_real_adapter_give_the_same_screen_values_for_the_same_scene(self):
        with mock.patch.object(open_state, "read_open_state", return_value=open_state.OpenState(blogger_login=True, blogger_draft=True, blogger_input=True)):
            fake = blogger_fake.FakeBloggerProvider()
            fake_ctl = blogger_view.BloggerController(fake, jobs.JobRunner())
            fake_ctl.open_url = lambda url: True
            fake_steps = self.run_scene(fake_ctl, fake.add_post(hangul=100))
            browser = bfs.FakeBrowser(self.google, "allow")
            real_ctl = blogger_view.BloggerController(self.adapter, jobs.JobRunner())
            real_ctl.open_url = opener_of(browser)
            real_steps = self.run_scene(real_ctl, self.new_post())
            browser.join()
        self.assertEqual(len(fake_steps), len(real_steps))
        for index, (left, right) in enumerate(zip(fake_steps, real_steps)):
            with self.subTest(step=index):
                self.assertEqual(left, right)


class BloggerProductionWiringTest(unittest.TestCase):
    """DQ-39·W-2 — 진짜 `ServiceHomeProvider` 로 만든 `AppState` 의 Blogger 공급자는 서비스 어댑터이고 가짜가 아니다. 짝이 빠지면 켜진 판에서도 가짜가 '로그인했어요' 를 보일 수 있다."""

    def test_a_real_home_provider_pairs_the_service_adapter_and_the_example_state_uses_the_fake(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = ServiceHomeProvider(tmp)
            self.assertIsInstance(home.blogger_provider(), blogger_adapter.ServiceBloggerProvider)
            real = app_state.AppState(home)
            self.assertIsInstance(real.blogger_provider, blogger_adapter.ServiceBloggerProvider)
            self.assertNotIsInstance(real.blogger_provider, blogger_fake.FakeBloggerProvider)
            self.assertIs(real.blogger.provider, real.blogger_provider)
        example = app_state.AppState()
        self.assertIsInstance(example.blogger_provider, blogger_fake.FakeBloggerProvider)
        injected = blogger_fake.FakeBloggerProvider()
        self.assertIs(app_state.AppState(blogger=injected).blogger_provider, injected)

    def test_building_the_state_and_drawing_its_views_calls_nothing_with_the_switches_off(self):
        with tempfile.TemporaryDirectory() as tmp, og.Tripwire() as wire, cs.closed_world():      # 합성 닫힌 판(1.0.0 처럼) — 켜기 묶음(D-950)이 출하 판의 Blogger 로그인을 열어도 닫힌 판의 약속을 그대로 시험한다
            state = app_state.AppState(ServiceHomeProvider(tmp))
            state.settings_view()
            state.blogger.connection_view()
            self.assertEqual(state.blogger.post_card_view("x", 1), None)
            self.assertEqual(sorted(path.name for path in Path(tmp).iterdir()), [], "화면을 만들고 그리는 것만으로는 데이터 폴더에 아무것도 생기지 않는다")
        self.assertEqual(wire.calls, [])

    def test_building_the_state_and_drawing_its_views_calls_nothing_with_every_blogger_switch_open_too(self):
        """열린 판의 짝 — 로그인·초안 스위치가 모두 열려도 상태를 만들고 그리기만 하는 일은 접속·하위 프로세스를 한 번도 부르지 않고 데이터 폴더에 아무것도 만들지 않는다(읽기는 사용자가 화면을 열 때 셸이 시작한다)."""
        with tempfile.TemporaryDirectory() as tmp, og.Tripwire() as wire, cs.only_open("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT"):
            state = app_state.AppState(ServiceHomeProvider(tmp))
            state.settings_view()
            state.blogger.connection_view()
            card = state.blogger.post_card_view("x", 1)
            self.assertEqual(card["state"], "loading", "열린 판의 글 카드는 읽는 중 모습으로 그려질 뿐이다(읽기는 셸이 시작한다)")
            self.assertEqual(sorted(path.name for path in Path(tmp).iterdir()), [], "그리기만으로는 데이터 폴더에 아무것도 생기지 않는다")
        self.assertEqual(wire.calls, [])

    def test_creating_the_real_state_in_a_clean_interpreter_loads_no_connection_part(self):
        watched = ["ssl", "_ssl", "http.client", "chanceblog_desktop.net.client", "chanceblog_desktop.net.site", "chanceblog_desktop.net.loopback", "chanceblog_desktop.service.blogger_flow", "chanceblog_desktop.service.blogger_review"]
        code = ("import json, sys, tempfile\nsys.path.insert(0, %r)\nfrom chanceblog_desktop.ui.adapters import ServiceHomeProvider\nfrom chanceblog_desktop.ui.core.app_state import AppState\n"
                "state = AppState(ServiceHomeProvider(tempfile.mkdtemp()))\nstate.blogger.connection_view()\nprint(json.dumps([name for name in %r if name in sys.modules]))\n") % (str(ROOT / "src"), watched)
        done = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", code], capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT), timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        self.assertEqual(json.loads(done.stdout.strip().splitlines()[-1]), [], "진짜 앱이 시작될 때 접속 부품이 불려 왔다")


if __name__ == "__main__":
    unittest.main()
