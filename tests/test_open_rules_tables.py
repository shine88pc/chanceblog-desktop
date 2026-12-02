"""켜기 묶음(OPEN C1, D-950에서 D-952) 4-d — UI1C-BLOGGER 시험 렌즈(`ui1cblogger/verify_q.md` Q-1·Q-2·Q-4·Q-5)가 찾은 **시험 틈**을 켜기 직전에 메운다. 코드는 맞고(뒤의 가드가 받치고 있어 사용자에게 닿는 결함은 없다) 시험이 못 잡던 곳이다:
  Q-1) 규칙 층(`blogger_rules.py`)의 켜짐 조건이 **조건별로** 시험되지 않았다 — 다른 조건은 모두 참이고 하나만 거짓인 표로 규칙 함수마다 이유 열쇠를 못박는다(여러 조건이 거짓이면 앞의 조건이 이긴다).
  Q-2) 확인 표식이 지금의 (글·칸·판)·(슬롯·블로그 번호)와 같은지 비교하는 줄 — 표식이 다른 글·칸·판의 것이면 시작하지 않는다.
  Q-4) 저장 결과 낱말 `adopted`·`unverified`·`notes` — Blogger 가 초안을 확인하지 못했는데 화면이 보통 성공으로 말하는 회귀를 막는다.
  Q-5) 낡은 글 모습을 버리는 두 곳 — 늦게 닿은 읽기·쓰기 결과가 지금 보는 글 카드를 덮지 않는다.
이 표는 스위치 상수를 `capability_support.only_open` 으로 패치한 합성 판에서 돈다(출하 값과 무관). 약화가 아니라 없던 단언을 더하는 시험이다. PySide6·서비스·접속 없이 돈다.
"""
import itertools
import sys
import unittest
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import capability_support as cs  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import blogger, blogger_fake, blogger_rules as br, blogger_view, jobs  # noqa: E402
from chanceblog_desktop.ui.core.draft_rules import HealthReview  # noqa: E402
from chanceblog_desktop.ui.core.post_rules import HEALTH_STOP  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

EN, KO = "blogger_en", "blogger_ko"
BLOGGER_ALL = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT")


def slot_post(status=st.REVIEW_REQUIRED, revision=3, summary=True):
    return blogger.SlotPost(EN, status, revision, "", blogger.ReviewSummary("글", ("가",), 1200, 0) if summary else None)


def post_of(revision=3, *, health="general", spots=()):
    return blogger.BloggerPost("p1", "글", revision, (slot_post(), blogger.SlotPost(KO)), HealthReview(health), tuple(spots), 0, 100)


def slot_state(*, state=blogger.STATE_CONNECTED, has_entry=True, logged_in=True, blog_id_ok=True, store_ok=True):
    return blogger.SlotState(EN, state, has_entry, logged_in, blog_id_ok, store_ok)


class RulesOneConditionAtATimeTest(unittest.TestCase):
    """Q-1 — 규칙 함수마다 '다른 조건은 모두 참, 하나만 거짓' 표. 옛 시험은 막는 사유를 하나만 만들어 보고 나머지는 뒤 가드 덕에 우연히 통과했다."""

    def test_review_state(self):
        good = dict(busy=False, restoring=False)
        self.assertEqual(br.review_state(slot_post(st.NOT_STARTED, None, False), **good), (True, ""))
        for status in br.REVIEWABLE:
            self.assertEqual(br.review_state(slot_post(status), **good), (True, ""), status)
        self.assertEqual(br.review_state(slot_post(), busy=False, restoring=True), (False, "bg_approve_why_restoring"))
        self.assertEqual(br.review_state(slot_post(), busy=True, restoring=False), (False, "bg_approve_why_busy"))
        self.assertEqual(br.review_state(None, **good), (False, "bg_approve_why_state"))
        for status in (st.DRAFT_SAVED, st.PUBLISHED_MANUAL):
            self.assertEqual(br.review_state(slot_post(status), **good), (False, "bg_approve_why_state"), status)
        self.assertEqual(br.review_state(None, busy=True, restoring=True), (False, "bg_approve_why_restoring"), "여러 조건이 거짓이면 앞의 조건(복원 중)이 이긴다")

    def test_approval_state(self):
        post, good = post_of(), dict(busy=False, restoring=False)
        self.assertEqual(br.approval_state(post, slot_post(), **good), (True, ""))
        self.assertEqual(br.approval_state(post, slot_post(), busy=False, restoring=True), (False, "bg_approve_why_restoring"))
        self.assertEqual(br.approval_state(post, slot_post(), busy=True, restoring=False), (False, "bg_approve_why_busy"))
        self.assertEqual(br.approval_state(None, slot_post(), **good), (False, "bg_approve_why_state"), "글 모습이 없으면 이유는 '상태'(칸이 승인 가능한 상태여도) — 지금 코드의 말 그대로를 못박는다")
        self.assertEqual(br.approval_state(None, None, **good), (False, "bg_approve_why_none"))
        self.assertEqual(br.approval_state(post, None, **good), (False, "bg_approve_why_none"))
        self.assertEqual(br.approval_state(post, slot_post(st.NOT_STARTED, None, False), **good), (False, "bg_approve_why_none"))
        self.assertEqual(br.approval_state(post, slot_post(st.PUBLISH_FAILED), **good), (False, "bg_approve_why_none"))
        for status in (st.APPROVED, st.DRAFT_SAVED, st.PUBLISHED_MANUAL):
            self.assertEqual(br.approval_state(post, slot_post(status), **good), (False, "bg_approve_why_state"), status)
        self.assertEqual(br.approval_state(post, slot_post(summary=False), **good), (False, "bg_approve_why_none"))
        self.assertEqual(br.approval_state(post, slot_post(revision=2), **good), (False, "bg_approve_why_stale"))
        self.assertEqual(br.approval_state(post_of(health=HEALTH_STOP), slot_post(), **good), (False, "bg_approve_why_blocked"))
        self.assertEqual(br.approval_state(post_of(spots=(("본문", 1, "키"),)), slot_post(), **good), (False, "bg_approve_why_blocked"))
        self.assertEqual(br.approval_state(post_of(revision=4), slot_post(revision=3), busy=True, restoring=True), (False, "bg_approve_why_restoring"), "복원 중이 맨 앞이다")

    def test_revoke_state(self):
        good = dict(busy=False, restoring=False)
        self.assertEqual(br.revoke_state(slot_post(st.APPROVED), **good), (True, ""))
        self.assertEqual(br.revoke_state(slot_post(st.APPROVED), busy=False, restoring=True), (False, "bg_approve_why_restoring"))
        self.assertEqual(br.revoke_state(slot_post(st.APPROVED), busy=True, restoring=False), (False, "bg_approve_why_busy"))
        self.assertEqual(br.revoke_state(None, **good), (False, "bg_approve_why_state"))
        for status in (st.NOT_STARTED, st.REVIEW_REQUIRED, st.DRAFT_SAVED, st.PUBLISHED_MANUAL, st.PUBLISH_FAILED):
            self.assertEqual(br.revoke_state(slot_post(status), **good), (False, "bg_approve_why_state"), status)

    def test_save_state(self):
        post, good = post_of(), dict(busy=False, restoring=False, draft_open=True)
        approved = slot_post(st.APPROVED)
        self.assertEqual(br.save_state(post, approved, slot_state(), **good), (True, ""))
        self.assertEqual(br.save_state(post, approved, slot_state(), **{**good, "restoring": True}), (False, "bg_approve_why_restoring"))
        self.assertEqual(br.save_state(post, approved, slot_state(), **{**good, "busy": True}), (False, "bg_approve_why_busy"))
        self.assertEqual(br.save_state(post, None, slot_state(), **good), (False, "bg_approve_why_state"))
        for status in (st.NOT_STARTED, st.REVIEW_REQUIRED, st.DRAFT_SAVED, st.PUBLISHED_MANUAL, st.PUBLISH_FAILED):
            self.assertEqual(br.save_state(post, slot_post(status), slot_state(), **good), (False, "bg_approve_why_state"), status)
        self.assertEqual(br.save_state(None, approved, slot_state(), **good), (False, "bg_approve_why_stale"))
        self.assertEqual(br.save_state(post, slot_post(st.APPROVED, summary=False), slot_state(), **good), (False, "bg_approve_why_stale"))
        self.assertEqual(br.save_state(post, slot_post(st.APPROVED, revision=2), slot_state(), **good), (False, "bg_approve_why_stale"))
        self.assertEqual(br.save_state(post, approved, slot_state(), **{**good, "draft_open": False}), (False, "bg_save_off"), "초안 스위치가 닫힌 판은 다른 조건이 모두 참이어도 저장을 켜지 않는다(꺼진 판에서 호출 0)")
        self.assertEqual(br.save_state(post, approved, None, **good), (False, "bg_save_need_check"))
        for state in (blogger.STATE_NOT_CONNECTED, blogger.STATE_LOGIN_NEEDED, blogger.STATE_NEEDS_CHECK):
            self.assertEqual(br.save_state(post, approved, slot_state(state=state), **good), (False, "bg_save_need_check"), state)
        self.assertEqual(br.save_state(post, approved, slot_state(blog_id_ok=False), **good), (False, "bg_why_no_blog_id"))
        self.assertEqual(br.save_state(post, approved, slot_state(), **{**good, "draft_open": False, "busy": True}), (False, "bg_approve_why_busy"), "바쁨이 스위치보다 앞이다")

    def test_connection_buttons(self):
        good = dict(busy=False, restoring=False, login_open=True)
        self.assertEqual(br.connection_buttons(slot_state(), **good), {"login": (True, ""), "check": (True, ""), "disconnect": (True, "")})
        everything = lambda why: {"login": (False, why), "check": (False, why), "disconnect": (False, why)}  # noqa: E731
        self.assertEqual(br.connection_buttons(slot_state(), **{**good, "login_open": False}), everything("bg_off_login"), "로그인 스위치가 닫힌 판은 단추 셋이 모두 꺼진다")
        self.assertEqual(br.connection_buttons(slot_state(), **{**good, "restoring": True}), everything("bg_why_restoring"))
        self.assertEqual(br.connection_buttons(slot_state(), **{**good, "busy": True}), everything("bg_why_busy"))
        self.assertEqual(br.connection_buttons(None, **good), everything("bg_why_no_entry"))
        self.assertEqual(br.connection_buttons(slot_state(has_entry=False), **good), everything("bg_why_no_entry"))
        self.assertEqual(br.connection_buttons(slot_state(store_ok=False), **good), everything("bg_why_store"))
        self.assertEqual(br.connection_buttons(slot_state(logged_in=False), **good), {"login": (True, ""), "check": (False, "bg_why_no_login"), "disconnect": (False, "bg_why_no_login")})
        self.assertEqual(br.connection_buttons(slot_state(blog_id_ok=False), **good), {"login": (True, ""), "check": (False, "bg_why_no_blog_id"), "disconnect": (True, "")})
        self.assertEqual(br.connection_buttons(None, busy=True, restoring=True, login_open=False), everything("bg_off_login"), "스위치가 맨 앞이다")


def make(*names):
    provider = blogger_fake.FakeBloggerProvider(connected=(EN,))
    controller = blogger_view.BloggerController(provider, jobs.JobRunner())
    controller.open_url = lambda url: True
    return provider, controller


def read_post(controller, provider, project_id):
    controller.apply_post(provider.load_post_state(project_id, lambda *a: None, lambda: False))
    provider.calls.clear()


class MarksAndStaleResultsTest(unittest.TestCase):
    """Q-2·Q-5 — 확인 표식이 다른 글·칸·판의 것이면 거절하고, 늦게 닿은 결과가 지금 보는 글을 덮지 않는다."""

    def setUp(self):
        manager = cs.only_open(*BLOGGER_ALL)
        manager.__enter__()
        self.addCleanup(manager.__exit__, None, None, None)
        self.provider, self.ctl = make()
        self.ctl.apply_loaded(self.provider.load_state(lambda *a: None, lambda: False))
        self.project = self.provider.add_post(revision=3)
        self.provider.set_slot_status(self.project, EN, st.REVIEW_REQUIRED)
        read_post(self.ctl, self.provider, self.project)
        self.ctl.select_slot(EN)

    def test_an_approval_mark_of_another_post_slot_or_revision_never_starts_the_approval(self):
        self.assertIsNotNone(self.ctl.approve_dialog())
        good = self.ctl.approve_asked
        self.assertEqual(good, (self.project, EN, 3))
        for label, mark in (("다른 글", ("other", EN, 3)), ("다른 칸", (self.project, KO, 3)), ("다른 판", (self.project, EN, 2)), ("표식 없음", None)):
            with self.subTest(mark=label):
                self.ctl.approve_asked = mark
                self.assertEqual(self.ctl.start_approve(), ("unconfirmed", None))
                self.assertEqual(self.provider.calls, [], "표식이 지금의 (글·칸·판)과 다르면 공급자를 부르지 않는다")
        self.ctl.approve_asked = good
        status, job = self.ctl.start_approve()
        self.assertEqual(status, "started")
        job.join(10)
        self.assertEqual([call[0] for call in self.provider.calls], ["approve"])

    def test_a_save_mark_of_another_post_slot_or_revision_never_starts_the_save(self):
        self.provider.set_slot_status(self.project, EN, st.APPROVED)
        read_post(self.ctl, self.provider, self.project)
        self.assertIsNotNone(self.ctl.save_dialog())
        good = self.ctl.save_asked
        self.assertEqual(good, (self.project, EN, 3))
        for label, mark in (("다른 글", ("other", EN, 3)), ("다른 칸", (self.project, KO, 3)), ("다른 판", (self.project, EN, 2)), ("표식 없음", None)):
            with self.subTest(mark=label):
                self.ctl.save_asked = mark
                self.assertEqual(self.ctl.start_save(), ("unconfirmed", None))
                self.assertEqual(self.provider.calls, [])
        self.ctl.save_asked = good
        status, job = self.ctl.start_save()
        self.assertEqual(status, "started")
        job.join(10)
        self.assertEqual([call[0] for call in self.provider.calls], ["save_draft"])

    def test_a_check_confirmation_mark_of_another_blog_or_slot_never_starts_the_second_read(self):
        self.ctl.check_info = blogger.BlogInfo(EN, "1234567890", "이름", "주소", False)
        for label, mark in (("다른 슬롯", (KO, "1234567890")), ("다른 블로그 번호", (EN, "9999999999")), ("표식 없음", None)):
            with self.subTest(mark=label):
                self.ctl.check_asked = mark
                self.assertEqual(self.ctl.start_check_confirm(), ("unconfirmed", None))
        self.assertEqual(self.provider.calls, [])
        self.assertIsNotNone(self.ctl.check_dialog())
        status, job = self.ctl.start_check_confirm()
        self.assertEqual(status, "started")
        job.join(10)
        self.assertEqual([call[0] for call in self.provider.calls], ["check_blog"])

    def test_the_saved_result_words_adopted_unverified_and_notes_are_said_and_an_unverified_save_is_not_a_plain_success(self):
        """Q-4 — Blogger 가 초안임을 확인하지 못했는데(`unverified`) 보통 성공 문장만 보이면 안 된다. 낱말마다 고정 문장이 한 번씩 붙고 `unverified` 만 경고다."""
        post = self.ctl.post
        table = (((), "ok", [T["bg_saved_done"]]), (("adopted",), "ok", [T["bg_saved_done"], T["bg_saved_adopted"]]), (("unverified",), "warning", [T["bg_saved_done"], T["bg_saved_unverified"]]),
                 (("notes",), "ok", [T["bg_saved_done"], T["bg_saved_notes"]]), (("adopted", "unverified", "notes"), "warning", [T["bg_saved_done"], T["bg_saved_adopted"], T["bg_saved_unverified"], T["bg_saved_notes"]]))
        for flags, level, parts in table:
            with self.subTest(flags=flags):
                self.ctl.pending = {"kind": "save", "project": self.project, "slot": EN}
                self.ctl.apply_write_ok(blogger.BloggerOutcome("saved", EN, post=post, flags=flags))
                self.assertEqual(self.ctl.post_notice, (level, " ".join(parts)))
        for key in ("bg_saved_adopted", "bg_saved_unverified", "bg_saved_notes"):
            self.assertTrue(T[key] and T[key] != T["bg_saved_done"], key)

    def test_a_late_read_or_write_result_of_another_post_never_replaces_the_post_being_viewed(self):
        """Q-5 — `apply_post` 는 다른 글을 읽으려는 중이면 낡은 읽기를 버리고, `apply_write_ok` 는 다른 글의 모습으로 지금 글 카드를 덮지 않는다."""
        mine = self.ctl.post
        other_id = self.provider.add_post(revision=1)
        other = self.provider.load_post_state(other_id, lambda *a: None, lambda: False)
        self.ctl.post_requested = (self.project, 3)
        self.assertFalse(self.ctl.apply_post(other), "다른 글의 늦은 읽기는 받지 않는다")
        self.assertIs(self.ctl.post, mine)
        self.ctl.pending = {"kind": "review", "project": self.project, "slot": EN}
        self.ctl.apply_write_ok(blogger.BloggerOutcome("reviewed", EN, post=other))
        self.assertIs(self.ctl.post, mine, "다른 글의 쓰기 결과 모습이 지금 보는 글을 덮지 않는다")
        newer = replace(mine, revision=4)
        self.ctl.pending = {"kind": "review", "project": self.project, "slot": EN}
        self.ctl.apply_write_ok(blogger.BloggerOutcome("reviewed", EN, post=newer))
        self.assertIs(self.ctl.post, newer, "대조 — 같은 글의 새 모습은 받는다")

    def test_the_stale_epoch_of_a_read_started_before_a_write_is_dropped(self):
        stale = replace(self.ctl.post, epoch=self.ctl.epoch - 1)
        self.assertFalse(self.ctl.apply_post(stale))
        fresh = replace(self.ctl.post, epoch=self.ctl.epoch)
        self.assertTrue(self.ctl.apply_post(fresh))


if __name__ == "__main__":
    unittest.main()
