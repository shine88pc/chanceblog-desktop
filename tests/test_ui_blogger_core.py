"""설정의 'Blogger 연결 구역'과 글 상세의 'Blogger 초안' 카드의 순수 층 시험(UI1C-BLOGGER B2, 결정 D-935에서 D-940, 설계서 6-2·6-3) — 창도 서비스도 없이 돈다(CI 에서도 돈다).
가짜 공급자(`blogger_fake`)와 기록하는 공급자로 컨트롤러의 규칙을 본다: 꺼진 판은 호출 0 · 단추 켜짐 = 서비스 전이표 · 확인창을 보이지 않으면 시작하지 않음 · 쓰기 열쇠 공유·복원 중 막기 · 24시간은 서비스가 준 상태만 ·
영문·한글 짝 · 연결 확인의 두 읽기 · 연결 끊기 두 단계 · 로그인 취소 뒤 상태 다시 읽기 · 한 단추 확인창 · 문구 규칙.
"""
import re
import string
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.render import blogger as render_blogger  # noqa: E402
from chanceblog_desktop.service import blogger_flow as flow  # noqa: E402
from chanceblog_desktop.service import blogger_review as review_service  # noqa: E402
from chanceblog_desktop.ui.core import blog_import, blogger, blogger_fake, blogger_rules as br, blogger_text, blogger_view, jobs, open_state, posts_view, save_gate  # noqa: E402
from chanceblog_desktop.ui.core.text import FORBIDDEN, T  # noqa: E402

CORE = ROOT / "src" / "chanceblog_desktop" / "ui" / "core"
EN, KO = "blogger_en", "blogger_ko"
ALL_OPEN = open_state.OpenState(blogger_input=True, blogger_login=True, blogger_draft=True)
LOGIN_ONLY = open_state.OpenState(blogger_input=True, blogger_login=True, blogger_draft=False)
INPUT_ONLY = open_state.OpenState(blogger_input=True)
ALL_CLOSED = open_state.OpenState()
CANARY = "CANARY_" + "BLOGGER_" + "NAME_" + "zyxwvu"


def opened(state=ALL_OPEN):
    """`open_state.read_open_state` 를 임시로 바꿔 스위치 조합을 만든다(스위치 상수는 건드리지 않는다)."""
    return mock.patch.object(open_state, "read_open_state", return_value=state)


def run(starter, *args, **kwargs):
    """컨트롤러의 시작 함수를 돌려 (상태, 결과 딕셔너리) 로 돌려준다 — 작업이 끝날 때까지 기다린다. `start_*` 가 작업만 돌려주면 상태는 'started'."""
    results = {}
    out = starter(*args, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure), on_cancel=lambda _payload: results.setdefault("cancelled", True), **kwargs)
    status, job = out if isinstance(out, tuple) else ("started" if out is not None else "none", out)
    if job is not None:
        job.join(10)
    return status, results


class Case(unittest.TestCase):
    """컨트롤러 한 벌 — 가짜 공급자·진짜 `JobRunner`. 스위치는 시험마다 `opened(...)` 로 임시로 만든다."""

    def setUp(self):
        self.provider = blogger_fake.FakeBloggerProvider()
        self.runner = jobs.JobRunner()
        self.ctl = blogger_view.BloggerController(self.provider, self.runner)
        self.ctl.open_url = lambda url: True
        patcher = opened()
        patcher.start()
        self.addCleanup(patcher.stop)

    def load(self):
        status, results = run(self.ctl.start_load_state)
        self.assertEqual(status, "started")
        self.assertTrue(self.ctl.apply_loaded(results["ok"]))

    def load_post(self, project_id, revision=1):
        status, results = run(lambda **callbacks: self.ctl.start_load_post(project_id, revision, **callbacks))
        self.assertEqual(status, "started")
        self.assertTrue(self.ctl.apply_post(results["ok"]))

    def write(self, starter, *args, **kwargs):
        """쓰기를 끝까지 돌려 결과를 컨트롤러에 넘긴다 → (상태, 셸이 할 일)."""
        status, results = run(starter, *args, **kwargs)
        if status != "started":
            return status, results
        if "ok" in results:
            return status, self.ctl.apply_write_ok(results["ok"])
        if "failed" in results:
            return status, self.ctl.apply_write_failed(results["failed"])
        return status, self.ctl.apply_write_cancelled()

    def log_in(self, slot=EN):
        self.assertIsNotNone(self.ctl.login_dialog(slot))
        self.assertEqual(self.write(lambda **callbacks: self.ctl.start_login(slot, **callbacks))[0], "started")

    def connect(self, slot=EN):
        """로그인 → 연결 확인(두 읽기) 까지."""
        self.load()
        self.log_in(slot)
        status, actions = self.write(lambda **callbacks: self.ctl.start_check(slot, **callbacks))
        self.assertEqual((status, actions), ("started", {"check_dialog": True}))
        self.assertIsNotNone(self.ctl.check_dialog())
        self.assertEqual(self.write(self.ctl.start_check_confirm)[0], "started")

    def approved_post(self, slot=EN, **post_options):
        project_id = self.provider.add_post(**post_options)
        self.load_post(project_id)
        self.ctl.select_slot(slot)
        self.assertEqual(self.write(self.ctl.start_review, "")[0], "started")
        self.assertIsNotNone(self.ctl.approve_dialog())
        self.assertEqual(self.write(self.ctl.start_approve)[0], "started")
        return project_id


class BloggerRulesCoreTest(unittest.TestCase):
    def test_labels_are_split_cleaned_and_limited_like_the_service(self):
        self.assertEqual(br.split_labels(""), ((), ""))
        self.assertEqual(br.split_labels("   "), ((), ""))
        self.assertEqual(br.split_labels(" 생활 , 건강,생활 "), (("생활", "건강"), ""))
        self.assertEqual(br.split_labels("가，나"), (("가", "나"), ""))
        self.assertEqual(br.split_labels("a,,b"), ((), "empty"))
        self.assertEqual(br.split_labels("a,"), ((), "empty"))
        self.assertEqual(br.split_labels(",".join(f"라벨{n}" for n in range(11))), ((), "many"))
        self.assertEqual(br.split_labels(",".join(f"라벨{n}" for n in range(10)))[1], "")
        self.assertEqual(br.split_labels("가" * 41), ((), "long"))
        self.assertEqual(br.split_labels("가" * 40)[1], "")
        self.assertEqual((br.MAX_LABELS, br.MAX_LABEL), (render_blogger.MAX_LABELS, render_blogger.MAX_LABEL), "서비스의 라벨 한도와 같아야 한다")

    def test_a_label_that_looks_like_a_key_is_refused_before_any_service_call(self):
        fake_key = "AIza" + "SyCANARY" + "0123456789abcdefghijklmnopqrs"
        labels, problem = br.split_labels(f"생활, {fake_key}")
        self.assertEqual((labels, problem), ((), "secret"))

    def test_the_language_guess_needs_enough_letters_and_never_blocks(self):
        self.assertEqual(br.hangul_share("짧은 글"), -1)
        self.assertEqual(br.hangul_share("가나다라마바사아자차카타파하" * 3), 100)
        self.assertEqual(br.hangul_share("abcdefghijklmnopqrstuvwxyz"), 0)
        self.assertEqual(br.language_mismatch(EN, 100), "bg_save_lang_ko")
        self.assertEqual(br.language_mismatch(EN, 29), "")
        self.assertEqual(br.language_mismatch(KO, 0), "bg_save_lang_en")
        self.assertEqual(br.language_mismatch(KO, 80), "")
        self.assertEqual(br.language_mismatch(KO, -1), "", "글자가 모자라면 짐작하지 않는다")
        self.assertEqual(br.language_mismatch(EN, None), "")

    def test_the_shared_constants_equal_the_service_ones(self):
        self.assertEqual(blogger.SLOTS, tuple(flow.SLOTS))
        self.assertEqual(blogger.SLOT_NAMES, flow.SLOT_NAME)
        self.assertEqual(blogger.STATES, (flow.STATE_NOT_CONNECTED, flow.STATE_LOGIN_NEEDED, flow.STATE_NEEDS_CHECK, flow.STATE_CONNECTED))
        self.assertEqual(br.SUMMARY_STATES, set(review_service.READABLE_STATES))
        from chanceblog_desktop.net import loopback
        self.assertEqual(blogger_view.LOGIN_SECONDS, loopback.TOTAL_SECONDS)

    def test_the_state_words_are_the_service_words(self):
        for state, text in flow.STATE_TEXT.items():
            with self.subTest(state=state):
                self.assertEqual(T["bg_state_" + state], text)
                self.assertEqual(br.state_text(state), text)

    def test_the_rules_never_read_a_clock(self):
        """24시간은 서비스가 준 상태만 믿는다 — 규칙·컨트롤러 소스는 시각 모듈을 가져오지 않고 시각을 만들지 않는다(DQ-41)."""
        for name in ("blogger_rules.py", "blogger_view.py", "blogger.py", "blogger_fake.py"):
            with self.subTest(file=name):
                source = (CORE / name).read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"^\s*(import|from)\s+(datetime|time)\b", source, re.MULTILINE), name)
                self.assertNotIn("datetime.", source)
                self.assertNotIn("utcnow", source)
                self.assertNotIn("timedelta", source)


class BloggerButtonTableTest(unittest.TestCase):
    """단추 규칙 = 서비스의 Blogger 전이표(`FLOWS[BLOGGER]`) — 전이를 하나 더하면 빨갛다."""

    FLOW = st.FLOWS[st.BLOGGER]

    def test_each_button_set_is_read_from_the_service_transition_table(self):
        self.assertEqual(br.APPROVABLE, {state for state, nexts in self.FLOW.items() if st.APPROVED in nexts})
        self.assertEqual(br.SAVEABLE, {state for state, nexts in self.FLOW.items() if st.DRAFT_SAVED in nexts})
        self.assertEqual(br.APPROVED_NOW, {st.APPROVED})
        self.assertIn(st.REVIEW_REQUIRED, self.FLOW[st.APPROVED], "승인 취소는 표에 있는 전이여야 한다")
        self.assertEqual(br.REVIEWABLE, set(self.FLOW) - set(review_service.SENT_STATES), "이미 Blogger 로 간 글은 서비스가 다시 검토를 거절한다")

    def test_there_is_no_button_for_the_direct_publish_step(self):
        """초안 저장됨 → 직접 공개함 전이는 표에 있지만 이 앱이 일으키지 않는다(서비스에 그 전이를 적는 함수가 없다, DQ-16) — 어떤 단추도 그 상태를 목표로 하지 않는다."""
        self.assertIn(st.PUBLISHED_MANUAL, self.FLOW[st.DRAFT_SAVED])
        self.assertFalse({st.DRAFT_SAVED, st.PUBLISHED_MANUAL} & (br.REVIEWABLE | br.APPROVABLE | br.APPROVED_NOW), "초안 저장됨·직접 공개함에서 시작하는 검토·승인 단추는 없다")
        fake = blogger_fake.FakeBloggerProvider()
        with opened():
            ctl = blogger_view.BloggerController(fake, jobs.JobRunner())
            project_id = fake.add_post()
            for status in (st.DRAFT_SAVED, st.PUBLISHED_MANUAL):
                fake.set_slot_status(project_id, EN, status)
                ctl.close_post()
                self.assertTrue(ctl.apply_post(fake.load_post_state(project_id, None, None)))
                ctl.select_slot(EN)
                panel = ctl.post_card_view(project_id, 1)["panel"]
                with self.subTest(status=status):
                    self.assertEqual([name for name in ("review", "approve", "revoke", "save") if panel[name]["visible"]], [])
        self.assertIn("bg_p_direct", blogger_text.BLOGGER_T)

    def test_no_text_or_name_in_the_card_speaks_of_publishing(self):
        """Blogger 쪽 화면에는 공개·삭제를 뜻하는 단추 낱말이 없다(소스 시험이 이름을 훑고 여기서는 뷰모델의 칸을 본다)."""
        fake = blogger_fake.FakeBloggerProvider()
        with opened():
            ctl = blogger_view.BloggerController(fake, jobs.JobRunner())
            project_id = fake.add_post()
            fake.set_slot_status(project_id, EN, st.APPROVED)
            self.assertTrue(ctl.apply_post(fake.load_post_state(project_id, None, None)))
            ctl.select_slot(EN)
            panel = ctl.post_card_view(project_id, 1)["panel"]
        self.assertEqual({name for name, value in panel.items() if isinstance(value, dict) and "enabled" in value}, {"review", "approve", "revoke", "save"})
        for name in ("review", "approve", "revoke", "save"):
            self.assertNotIn("공개하기", panel[name]["text"])

    def test_buttons_follow_the_slot_status(self):
        fake = blogger_fake.FakeBloggerProvider(connected=(EN,))
        with opened():
            ctl = blogger_view.BloggerController(fake, jobs.JobRunner())
            ctl.apply_loaded(fake.load_state(None, None))
            project_id = fake.add_post()
            expect = {st.NOT_STARTED: ("review",), st.DRAFT_GENERATED: ("review",), st.REVIEW_REQUIRED: ("review", "approve"), st.APPROVED: ("review", "revoke", "save"), st.PUBLISH_FAILED: ("review",),
                      st.DRAFT_SAVED: (), st.PUBLISHED_MANUAL: ()}
            for status, visible in expect.items():
                fake.set_slot_status(project_id, EN, status)
                ctl.close_post()
                ctl.apply_post(fake.load_post_state(project_id, None, None))
                ctl.select_slot(EN)
                panel = ctl.post_card_view(project_id, 1)["panel"]
                with self.subTest(status=status):
                    self.assertEqual(tuple(name for name in ("review", "approve", "revoke", "save") if panel[name]["visible"]), visible)


class BloggerOffCoreTest(Case):
    """꺼진 판에서는 토글 구역만 보이고 로그인·저장 단추는 만들지 않으며 공급자를 한 번도 부르지 않는다(DQ-5, D-1176)."""

    def test_with_every_switch_closed_only_the_switch_section_is_drawn_and_nothing_is_called(self):
        with opened(ALL_CLOSED):
            self.assertIsNone(self.ctl.start_load_state())
            self.assertIsNone(self.ctl.start_load_post("x", 1))
            self.assertFalse(self.ctl.wants_state())
            self.assertFalse(self.ctl.needs_post("x", 1))
            self.assertEqual(self.ctl.start_login(EN), ("off", None))
            self.assertEqual(self.ctl.start_check(EN), ("off", None))
            self.assertEqual(self.ctl.start_disconnect(EN), ("off", None))
            self.assertEqual(self.ctl.start_review(""), ("off", None))
            self.assertIsNone(self.ctl.login_dialog(EN))
            self.assertIsNone(self.ctl.disconnect_dialog(EN))
            self.assertIsNone(self.ctl.post_card_view("x", 1))
            self.provider.sample = False  # 실제 공급자 모양 — 예시 화면에서는 토글 단추가 꺼져 있다(D-1176)
            view = self.ctl.connection_view()
            self.assertTrue(view["visible"], "켜는 길이 보여야 한다(D-1176)")
            self.assertEqual(view["slots"], [], "로그인 칸은 만들지 않는다")
            self.assertFalse(view["switch"]["on"])
            self.assertTrue(view["switch"]["button"]["enabled"])
            self.assertEqual(view["switch"]["button"]["text"], T["bg_switch_on"])
        self.assertEqual(self.provider.calls, [])

    def test_with_only_the_input_switch_open_the_section_says_login_is_off_and_has_no_button(self):
        with opened(INPUT_ONLY):
            view = self.ctl.connection_view()
            self.assertTrue(view["visible"])
            self.assertEqual(view["off"], T["bg_off_login"])
            self.assertEqual(view["slots"], [])
            self.assertIsNone(self.ctl.start_load_state())
            self.assertIsNone(self.ctl.post_card_view("x", 1))
        self.assertEqual(self.provider.calls, [])

    def test_with_login_open_but_draft_closed_review_and_approval_work_and_saving_is_off(self):
        with opened(LOGIN_ONLY):
            project_id = self.provider.add_post()
            self.load_post(project_id)
            self.ctl.select_slot(EN)
            self.assertEqual(self.write(self.ctl.start_review, "")[0], "started")
            self.assertIsNotNone(self.ctl.approve_dialog())
            self.assertEqual(self.write(self.ctl.start_approve)[0], "started")
            panel = self.ctl.post_card_view(project_id, 1)["panel"]
            self.assertFalse(panel["save"]["visible"])
            self.assertEqual(panel["save_off"], T["bg_save_off"])
            self.assertIsNone(self.ctl.save_dialog())
            self.assertEqual(self.ctl.start_save()[0], "refused")
        self.assertNotIn("save_draft", [call[0] for call in self.provider.calls])

    def test_the_provider_is_not_touched_by_building_the_controller_or_the_views(self):
        with opened(ALL_CLOSED):
            self.ctl.connection_view()
        with opened(ALL_OPEN):
            self.ctl.connection_view()
            self.ctl.post_card_view("x", 1)
        self.assertEqual(self.provider.calls, [], "화면을 그리는 것만으로는 공급자를 부르지 않는다")


class BloggerConnectionCoreTest(Case):
    def test_the_state_is_read_once_and_the_slots_show_the_service_words(self):
        self.assertTrue(self.ctl.wants_state())
        self.load()
        self.assertFalse(self.ctl.wants_state(), "한 번 읽은 뒤에는 자동으로 되풀이하지 않는다")
        view = self.ctl.connection_view()
        self.assertEqual([item["name"] for item in view["slots"]], ["영문", "한글"])
        self.assertEqual({item["state_text"] for item in view["slots"]}, {"로그인 필요"})
        self.assertEqual(view["slots"][0]["pair"], T["bg_pair_en"])
        self.assertEqual(view["slots"][1]["pair"], T["bg_pair_ko"])
        self.assertEqual([call[0] for call in self.provider.calls], ["load_state"])

    def test_the_buttons_follow_login_state_and_the_four_state_words_are_shown(self):
        provider = blogger_fake.FakeBloggerProvider(logged_in=(EN,), connected=(KO,), entries=(EN, KO))
        provider.slots[EN]["blog_id_ok"] = False
        ctl = blogger_view.BloggerController(provider, jobs.JobRunner())
        ctl.apply_loaded(provider.load_state(None, None))
        slots = {item["slot"]: item for item in ctl.connection_view()["slots"]}
        self.assertEqual(slots[EN]["state_text"], "연결 확인 필요")
        self.assertEqual(slots[KO]["state_text"], "연결됨")
        self.assertEqual(slots[KO]["note"], T["bg_connected_note"])
        self.assertEqual(slots[EN]["blog_missing"], T["bg_blog_missing"], "블로그 번호가 없으면 블로그 관리의 실제 칸 이름으로 알린다")
        self.assertIn("「블로그 번호」", slots[EN]["blog_missing"])                                        # 의도적 갱신(INPUTS-1, D-1093): Blogger 블로그의 칸 이름표가 '블로그 번호' 가 되어 안내 글도 같은 이름으로 가리킨다
        self.assertTrue(slots[EN]["login"]["enabled"])
        self.assertEqual(slots[EN]["login"]["text"], "다시 로그인")
        self.assertFalse(slots[EN]["check"]["enabled"], "블로그 번호가 없으면 연결 확인이 꺼진다")
        self.assertTrue(slots[KO]["check"]["enabled"])
        self.assertTrue(slots[KO]["disconnect"]["enabled"])
        empty = blogger_fake.FakeBloggerProvider(entries=())
        ctl2 = blogger_view.BloggerController(empty, jobs.JobRunner())
        ctl2.apply_loaded(empty.load_state(None, None))
        rows = {item["slot"]: item for item in ctl2.connection_view()["slots"]}
        self.assertEqual(rows[EN]["state_text"], "연결 안 됨")
        self.assertFalse(rows[EN]["login"]["enabled"])
        self.assertEqual(rows[EN]["login"]["why"], T["bg_why_no_entry"])
        self.assertEqual(rows[EN]["note"], T["bg_state_not_connected_why"])

    def test_an_unreadable_keystore_turns_the_buttons_off_with_a_reason(self):
        provider = blogger_fake.FakeBloggerProvider(logged_in=(EN,))
        provider.slots[EN]["store_ok"] = False
        ctl = blogger_view.BloggerController(provider, jobs.JobRunner())
        ctl.apply_loaded(provider.load_state(None, None))
        row = {item["slot"]: item for item in ctl.connection_view()["slots"]}[EN]
        self.assertEqual(row["store"], T["bg_store_closed"])
        self.assertFalse(row["login"]["enabled"])
        self.assertEqual(row["login"]["why"], T["bg_why_store"])

    def test_a_failed_read_keeps_the_page_and_shows_the_fixed_sentence(self):
        self.provider.fail_next["load_state"] = blogger.BloggerFailure(T["bg_load_failed"], "KEY_STORE_UNAVAILABLE", kind="fix_setup")
        status, results = run(self.ctl.start_load_state)
        self.assertIn("failed", results)
        self.ctl.apply_load_failed(results["failed"])
        view = self.ctl.connection_view()
        self.assertEqual(view["state"], "error")
        self.assertEqual(view["error"]["text"], T["bg_load_failed"])
        self.assertTrue(view["reload"]["enabled"])

    def test_a_read_that_finished_before_a_write_is_dropped_as_stale(self):
        self.load()
        epoch = self.ctl.epoch
        self.ctl.login_asked = EN
        self.write(lambda **callbacks: self.ctl.start_login(EN, **callbacks))
        self.assertGreater(self.ctl.epoch, epoch)
        old = blogger.BloggerData((), epoch=epoch)
        self.assertFalse(self.ctl.apply_loaded(old))
        self.assertTrue(self.ctl.apply_loaded(blogger.BloggerData((), epoch=self.ctl.epoch)))


class BloggerLoginCoreTest(Case):
    def test_the_explanation_box_comes_first_and_the_marker_is_used_once(self):
        self.load()
        self.assertEqual(self.ctl.start_login(EN), ("unconfirmed", None))
        dialog = self.ctl.login_dialog(EN)
        self.assertEqual(dialog["ok"], "시작")
        self.assertEqual(dialog["cancel"], "취소")
        self.assertIn("구글 비밀번호를 받지 않아요", dialog["body"])
        self.assertEqual(self.ctl.start_login(KO), ("unconfirmed", None), "다른 칸의 설명 상자를 본 것으로는 시작하지 않는다")
        status, results = run(lambda **callbacks: self.ctl.start_login(EN, **callbacks))
        self.assertEqual(status, "started")
        self.assertEqual(self.ctl.start_login(EN), ("unconfirmed", None), "표식은 한 번 쓰면 사라진다")
        self.assertEqual([call[0] for call in self.provider.calls], ["load_state", "login"])

    def test_closing_the_explanation_box_clears_the_marker(self):
        self.load()
        self.ctl.login_dialog(EN)
        self.ctl.discard_login()
        self.assertEqual(self.ctl.start_login(EN), ("unconfirmed", None))
        self.assertEqual(self.provider.calls, [("load_state",)])

    def test_the_browser_opener_travels_in_the_request_and_has_no_default(self):
        self.load()
        self.ctl.open_url = None
        self.ctl.login_dialog(EN)
        status, actions = self.write(lambda **callbacks: self.ctl.start_login(EN, **callbacks))
        self.assertEqual(status, "started")
        self.assertEqual(self.provider.opened, [False], "열기 함수가 없으면 요청의 칸도 비어 있다 — 기본 열기 함수를 지어내지 않는다")
        self.assertEqual(self.ctl.notice[0], "error")
        self.assertIn("브라우저 로그인 창을 열지 못했어요", self.ctl.notice[1])
        self.assertTrue(actions.get("reload_state"))
        opener = lambda url: True  # noqa: E731
        self.ctl.open_url = opener
        self.ctl.login_dialog(EN)
        self.write(lambda **callbacks: self.ctl.start_login(EN, **callbacks))
        self.assertEqual(self.provider.opened, [False, True])

    def test_login_success_updates_the_slot_and_points_to_the_next_step(self):
        self.load()
        self.log_in(EN)
        row = {item["slot"]: item for item in self.ctl.connection_view()["slots"]}[EN]
        self.assertEqual(row["state_text"], "연결 확인 필요")
        self.assertEqual(self.ctl.notice[0], "ok")
        self.assertIn("갱신용 값은 자격 증명 관리자에만 보관했어요", self.ctl.notice[1])
        self.assertTrue(row["check"]["primary"], "다음 걸음 `연결 확인` 을 강조한다")
        self.assertEqual(row["login"]["text"], "다시 로그인")

    def test_the_wait_line_counts_down_from_the_adapter_progress_without_a_timer(self):
        self.load()
        self.ctl.pending = {"kind": "login", "slot": EN}
        with mock.patch.object(self.runner, "running", return_value=True):
            self.ctl.apply_progress(0.0)
            self.assertIn("3분 00초", self.ctl.login_wait_text())
            self.ctl.apply_progress(0.5)
            self.assertIn("1분 30초", self.ctl.login_wait_text())
            self.ctl.apply_progress(5)
            self.assertIn("0분 00초", self.ctl.login_wait_text())
            self.ctl.apply_progress("x")
            self.assertEqual(self.ctl.login_fraction, 1.0, "이상한 값은 마지막 값을 그대로 둔다")
            wait = {item["slot"]: item for item in self.ctl.connection_view()["slots"]}[EN]["wait"]
            self.assertTrue(wait["visible"])
            self.assertTrue(wait["cancel"]["enabled"])

    def test_a_cancel_that_arrives_late_never_claims_that_nothing_was_saved(self):
        """작업 틀은 취소 신호가 켜져 있으면 끝난 일의 결과도 버리고 '취소' 로 알린다 — 그래서 문장은 고정이고 슬롯 상태를 다시 읽는다(DQ-42)."""
        self.load()
        self.ctl.login_dialog(EN)
        gate = threading.Event()
        original = self.provider.login

        def slow_login(request, progress, cancelled):
            outcome = original(request, progress, cancelled)         # 서비스가 값을 이미 저장했다
            gate.wait(5)                                              # 그 뒤에 취소 신호가 닿는다
            return outcome

        self.provider.login = slow_login
        status, job = self.ctl.start_login(EN, on_done=lambda *a: None, on_error=lambda *a: None, on_cancel=lambda *a: None)
        self.assertEqual(status, "started")
        self.assertTrue(self.ctl.cancellable_running)
        self.assertTrue(self.ctl.cancel_login())
        self.assertFalse(self.ctl.cancel_login(), "취소는 한 번만 보낸다")
        gate.set()
        job.join(10)
        self.assertEqual(job.state, jobs.Job.CANCELLED, "취소 신호가 켜져 있으면 끝난 결과도 버려진다 — 작업 틀의 의도된 동작")
        actions = self.ctl.apply_write_cancelled()
        self.assertEqual(actions, {"reload_state": True})
        self.assertEqual(self.ctl.notice, ("info", T["bg_login_cancel_sent"]))
        self.assertNotIn("저장하지 않았어요", self.ctl.notice[1])
        self.assertFalse(self.ctl.cancellable_running)
        status, results = run(self.ctl.start_load_state)
        self.ctl.apply_loaded(results["ok"])
        row = {item["slot"]: item for item in self.ctl.connection_view()["slots"]}[EN]
        self.assertEqual(row["state_text"], "연결 확인 필요", "저장된 값이 있으면 다시 읽은 상태가 그것을 보인다")

    def test_only_the_login_is_cancellable_and_other_writes_never_receive_a_cancel(self):
        self.connect(EN)
        self.ctl.disconnect_dialog(EN)
        gate = threading.Event()
        original = self.provider.disconnect

        def slow(request, progress, cancelled):
            gate.wait(5)
            return original(request, progress, cancelled)

        self.provider.disconnect = slow
        status, job = self.ctl.start_disconnect(EN, on_done=lambda *a: None, on_error=lambda *a: None, on_cancel=lambda *a: None)
        self.assertEqual(status, "started")
        self.assertFalse(self.ctl.cancellable_running, "끊기는 취소 신호를 받지 않는다 — 끝난 일이 '취소' 로 바뀌지 않게")
        self.assertFalse(self.ctl.cancel_login())
        gate.set()
        job.join(10)

    def test_a_failed_login_shows_the_fixed_sentence_and_rereads_the_state(self):
        self.load()
        self.provider.fail_next["login"] = blogger.BloggerFailure(T["bg_login_fail"].format(reason=T["bg_reason_denied"]), "BLOGGER_LOGIN_FAILED", kind="fix_setup")
        self.ctl.login_dialog(EN)
        status, actions = self.write(lambda **callbacks: self.ctl.start_login(EN, **callbacks))
        self.assertEqual(actions, {"reload_state": True})
        self.assertEqual(self.ctl.notice[0], "error")
        self.assertIn("로그인을 허용하지 않았어요", self.ctl.notice[1])
        self.assertIn("아무것도 저장하지 않았어요", self.ctl.notice[1], "서비스가 스스로 낸 로그인 실패에서는 이 문장이 맞다")


class BloggerCheckConfirmTest(Case):
    def test_the_first_read_shows_the_blog_and_nothing_is_marked_connected_until_the_person_agrees(self):
        self.load()
        self.log_in(EN)
        status, actions = self.write(lambda **callbacks: self.ctl.start_check(EN, **callbacks))
        self.assertEqual(actions, {"check_dialog": True})
        self.assertEqual(self.provider.slots[EN]["connected"], False, "첫 읽기는 연결됨으로 적지 않는다")
        dialog = self.ctl.check_dialog()
        self.assertEqual(dialog["title"], "이 블로그가 맞나요?")
        self.assertEqual((dialog["ok"], dialog["cancel"]), ("맞아요", "아니에요"))
        for needle in ("영문 칸", "예시 블로그", blogger_fake.SAMPLE_BLOG["url"], blogger_fake.SAMPLE_BLOG["blog_id"], "서로 다른 블로그"):
            self.assertIn(needle, dialog["body"])

    def test_the_second_read_only_starts_after_the_dialog_was_shown(self):
        self.load()
        self.log_in(EN)
        self.write(lambda **callbacks: self.ctl.start_check(EN, **callbacks))
        self.assertEqual(self.ctl.start_check_confirm(), ("unconfirmed", None))
        self.assertEqual([call for call in self.provider.calls if call[0] == "check_blog"], [("check_blog", EN, False)])
        self.ctl.check_dialog()
        status, actions = self.write(self.ctl.start_check_confirm)
        self.assertEqual(status, "started")
        self.assertEqual([call for call in self.provider.calls if call[0] == "check_blog"], [("check_blog", EN, False), ("check_blog", EN, True)])
        self.assertEqual(self.ctl.notice, ("ok", T["bg_check_done"]))
        self.assertEqual(self.ctl.start_check_confirm(), ("unconfirmed", None), "표식은 한 번 쓰면 사라진다")

    def test_saying_no_clears_the_marker_and_the_read_blog(self):
        self.load()
        self.log_in(EN)
        self.write(lambda **callbacks: self.ctl.start_check(EN, **callbacks))
        self.ctl.check_dialog()
        self.ctl.discard_check()
        self.assertEqual(self.ctl.start_check_confirm(), ("unconfirmed", None))
        self.assertIsNone(self.ctl.check_dialog())
        self.assertEqual(self.provider.slots[EN]["connected"], False)

    def test_connected_is_shown_only_when_both_reads_agree(self):
        self.load()
        self.log_in(EN)
        self.write(lambda **callbacks: self.ctl.start_check(EN, **callbacks))
        self.ctl.check_dialog()
        original = self.provider.check_blog

        def changed(request, progress, cancelled):
            outcome = original(request, progress, cancelled)
            if request.confirmed:
                return blogger.BloggerOutcome("checked", request.slot, state=outcome.state, blog=blogger.BlogInfo(request.slot, outcome.blog.blog_id, "다른 이름", outcome.blog.url, True))
            return outcome

        self.provider.check_blog = changed
        self.write(self.ctl.start_check_confirm)
        self.assertEqual(self.ctl.notice, ("warning", T["bg_check_changed"]), "두 읽기가 다르면 표시를 거절하고 안내한다(서비스의 기록은 이미 연결됨 — 알려진 한계)")

    def test_the_blog_name_and_address_are_masked_before_they_are_shown(self):
        fake_key = "AIza" + "SyCANARY" + "0123456789abcdefghijklmnopqrs"
        self.ctl.check_info = blogger.BlogInfo(EN, "123", name="이름 " + fake_key, url="example.invalid/" + fake_key)
        body = self.ctl.check_dialog()["body"]
        self.assertNotIn(fake_key, body)
        self.assertNotIn(fake_key[:20], body)

    def test_a_blog_without_a_number_cannot_be_checked(self):
        provider = blogger_fake.FakeBloggerProvider(logged_in=(EN,), blog_ids=())
        ctl = blogger_view.BloggerController(provider, jobs.JobRunner())
        ctl.apply_loaded(provider.load_state(None, None))
        self.assertEqual(ctl.start_check(EN), ("busy", None))
        self.assertEqual(provider.calls, [("load_state",)], "블로그 번호가 없으면 서비스를 부르지 않는다 — 처음 상태 읽기뿐이다")


class BloggerDisconnectTwoStepTest(Case):
    def test_the_first_try_sends_only_the_confirmation_and_the_google_revoke_comes_first(self):
        self.connect(EN)
        self.assertEqual(self.ctl.start_disconnect(EN), ("unconfirmed", None))
        dialog = self.ctl.disconnect_dialog(EN)
        self.assertIn("클라이언트 정보(ID·시크릿)는 남아요", dialog["body"])
        status, actions = self.write(lambda **callbacks: self.ctl.start_disconnect(EN, **callbacks))
        self.assertEqual(status, "started")
        self.assertEqual(self.provider.calls[-1], ("disconnect", EN, False, False), "첫 호출은 이 PC 의 값만 지우기도 이해했음도 보내지 않는다")
        self.assertEqual(self.ctl.notice, ("ok", T["bg_disc_done"]))
        row = {item["slot"]: item for item in self.ctl.connection_view()["slots"]}[EN]
        self.assertEqual(row["state_text"], "로그인 필요")

    def test_when_google_cannot_be_reached_nothing_is_cleared_and_two_buttons_appear(self):
        self.connect(EN)
        self.provider.offline = True
        self.ctl.disconnect_dialog(EN)
        status, actions = self.write(lambda **callbacks: self.ctl.start_disconnect(EN, **callbacks))
        self.assertEqual(self.ctl.notice[0], "error")
        self.assertTrue(self.provider.slots[EN]["logged_in"], "구글 취소가 안 되면 아무것도 지우지 않는다")
        row = {item["slot"]: item for item in self.ctl.connection_view()["slots"]}[EN]
        self.assertTrue(row["retry"]["visible"])
        self.assertEqual((row["retry"]["again"]["text"], row["retry"]["local"]["text"]), ("다시 시도", "이 PC 의 값만 지우기"))

    def test_the_local_only_path_needs_its_own_strong_dialog_and_sends_both_confirmations_together(self):
        self.connect(EN)
        self.provider.offline = True
        self.ctl.disconnect_dialog(EN)
        self.write(lambda **callbacks: self.ctl.start_disconnect(EN, **callbacks))
        self.assertIsNone(self.ctl.local_dialog(KO), "실패한 칸이 아니면 센 확인창이 없다")
        self.assertEqual(self.ctl.start_disconnect(EN, local=True), ("unconfirmed", None), "센 확인창을 보이기 전에는 시작하지 않는다")
        self.assertEqual(self.ctl.start_disconnect(EN), ("unconfirmed", None), "첫 확인창을 보이지 않았으면 다시 시도도 시작하지 않는다")
        dialog = self.ctl.local_dialog(EN)
        self.assertIn("구글 쪽에는 로그인 값이 그대로 남아요", dialog["body"])
        self.assertEqual(self.ctl.start_disconnect(EN), ("unconfirmed", None), "센 확인창의 표식으로는 일반 끊기를 시작하지 않는다")
        status, actions = self.write(lambda **callbacks: self.ctl.start_disconnect(EN, local=True, **callbacks))
        self.assertEqual(status, "started")
        self.assertEqual(self.provider.calls[-1], ("disconnect", EN, True, True))
        self.assertEqual(self.ctl.notice, ("ok", T["bg_disc_done_local"]))
        self.assertIn("보안 설정", self.ctl.notice[1])
        self.assertFalse(self.provider.slots[EN]["logged_in"])

    def test_the_strong_dialog_marker_is_cleared_when_the_dialog_is_dismissed(self):
        self.connect(EN)
        self.provider.offline = True
        self.ctl.disconnect_dialog(EN)
        self.write(lambda **callbacks: self.ctl.start_disconnect(EN, **callbacks))
        self.ctl.local_dialog(EN)
        self.ctl.discard_disconnect()
        self.assertEqual(self.ctl.start_disconnect(EN, local=True), ("unconfirmed", None))

    def test_retry_goes_through_the_first_dialog_again(self):
        self.connect(EN)
        self.provider.offline = True
        self.ctl.disconnect_dialog(EN)
        self.write(lambda **callbacks: self.ctl.start_disconnect(EN, **callbacks))
        self.provider.offline = False
        self.assertIsNotNone(self.ctl.disconnect_dialog(EN))
        self.assertEqual(self.write(lambda **callbacks: self.ctl.start_disconnect(EN, **callbacks))[0], "started")
        self.assertIsNone(self.ctl.disconnect_failed)


class BloggerConfirmGateCoreTest(Case):
    def test_approval_and_saving_never_start_without_their_dialog(self):
        self.connect(EN)
        project_id = self.provider.add_post()
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        self.write(self.ctl.start_review, "")
        self.assertEqual(self.ctl.start_approve(), ("unconfirmed", None))
        self.assertEqual([call[0] for call in self.provider.calls].count("approve"), 0)
        self.assertIsNotNone(self.ctl.approve_dialog())
        self.assertEqual(self.write(self.ctl.start_approve)[0], "started")
        self.assertEqual(self.ctl.start_save(), ("unconfirmed", None))
        self.assertEqual([call[0] for call in self.provider.calls].count("save_draft"), 0)
        self.assertIsNotNone(self.ctl.save_dialog())
        self.assertEqual(self.write(self.ctl.start_save)[0], "started")
        self.assertEqual(self.ctl.start_save()[0], "refused", "저장된 글은 다시 저장하지 않는다")

    def test_a_marker_is_used_once_and_belongs_to_one_slot_and_one_revision(self):
        self.connect(EN)
        project_id = self.provider.add_post()
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        self.write(self.ctl.start_review, "")
        self.ctl.approve_dialog()
        self.ctl.select_slot(KO)
        self.assertEqual(self.ctl.start_approve()[0], "refused", "다른 칸으로 옮기면 표식도 거둔다")
        self.ctl.select_slot(EN)
        self.assertEqual(self.ctl.start_approve(), ("unconfirmed", None))
        self.ctl.approve_dialog()
        self.ctl.discard_approve()
        self.assertEqual(self.ctl.start_approve(), ("unconfirmed", None))

    def test_the_approve_and_save_requests_carry_the_revision_the_person_saw(self):
        self.connect(EN)
        project_id = self.approved_post(EN)
        self.ctl.save_dialog()
        self.write(self.ctl.start_save)
        approve = next(call for call in self.provider.calls if call[0] == "approve")
        save = next(call for call in self.provider.calls if call[0] == "save_draft")
        self.assertEqual(approve[3], 1)
        self.assertEqual(save[3], 1)

    def test_nothing_starts_while_a_restore_is_running(self):
        self.load()
        self.ctl.save_gate = lambda: True
        self.assertEqual(self.ctl.start_login(EN), (save_gate.RESTORING, None))
        self.assertEqual(self.ctl.start_check(EN), (save_gate.RESTORING, None))
        self.assertEqual(self.ctl.start_disconnect(EN), (save_gate.RESTORING, None))
        self.assertEqual(self.ctl.start_review(""), (save_gate.RESTORING, None))
        self.assertEqual(self.ctl.start_approve(), (save_gate.RESTORING, None))
        self.assertEqual(self.ctl.start_revoke(), (save_gate.RESTORING, None))
        self.assertEqual(self.ctl.start_save(), (save_gate.RESTORING, None))
        self.assertIsNone(self.ctl.login_dialog(EN), "복원 중에는 설명 상자도 열지 않는다")
        row = {item["slot"]: item for item in self.ctl.connection_view()["slots"]}[EN]
        self.assertFalse(row["login"]["enabled"])
        self.assertEqual(row["login"]["why"], T["bg_why_restoring"])
        self.assertEqual([call[0] for call in self.provider.calls], ["load_state"])


class BloggerConcurrencyCoreTest(Case):
    def test_it_shares_the_write_key_with_the_post_flow_so_only_one_write_runs(self):
        self.assertEqual(blogger_view.WRITE_KEY, posts_view.WRITE_KEY)
        self.load()
        block = threading.Event()
        started = threading.Event()

        def hold(progress, cancelled):
            started.set()
            block.wait(5)

        job = self.runner.start(posts_view.WRITE_KEY, hold)
        self.assertTrue(started.wait(5))
        self.assertTrue(self.ctl.busy)
        self.assertIsNone(self.ctl.login_dialog(EN), "다른 쓰기가 도는 동안은 설명 상자도 열지 않는다")
        self.assertEqual(self.ctl.start_check(EN), ("busy", None))
        self.assertFalse(self.ctl.wants_state())
        block.set()
        job.join(5)
        self.assertFalse(self.ctl.busy)

    def test_the_app_state_gives_the_blogger_controller_the_same_runner_as_the_post_flow(self):
        """작업 열쇠가 같아도 작업 틀(`JobRunner`)이 다르면 서로를 막지 못한다 — `AppState` 는 모든 컨트롤러에 같은 틀을 준다(A4 검증의 사실 1: 영문·한글·다른 쓰기가 겹치지 않으려면 한 틀의 한 열쇠여야 한다)."""
        from chanceblog_desktop.ui.core import app_state
        state = app_state.AppState()
        self.assertIs(state.blogger.runner, state.runner)
        self.assertIs(state.posts.runner, state.runner)
        self.assertEqual(blogger_view.WRITE_KEY, posts_view.WRITE_KEY)
        block, started = threading.Event(), threading.Event()

        def hold(progress, cancelled):
            started.set()
            block.wait(5)

        job = state.runner.start(posts_view.WRITE_KEY, hold)
        self.assertTrue(started.wait(5))
        self.assertTrue(state.blogger.busy, "글 흐름의 쓰기가 도는 동안 Blogger 컨트롤러도 바쁘다")
        block.set()
        job.join(5)
        self.assertFalse(state.blogger.busy)

    def test_a_second_blogger_write_while_one_runs_is_refused(self):
        self.load()
        self.ctl.login_dialog(EN)
        gate = threading.Event()
        original = self.provider.login
        self.provider.login = lambda request, progress, cancelled: (gate.wait(5), original(request, progress, cancelled))[1]
        status, job = self.ctl.start_login(EN, on_done=lambda *a: None, on_error=lambda *a: None, on_cancel=lambda *a: None)
        self.assertEqual(status, "started")
        self.assertIsNone(self.ctl.login_dialog(KO))
        self.assertEqual(self.ctl.start_login(KO), ("unconfirmed", None))
        self.assertTrue(self.ctl.busy)
        gate.set()
        job.join(10)


class BloggerPostCardCoreTest(Case):
    def test_the_card_asks_for_one_read_per_post_and_revision(self):
        project_id = self.provider.add_post()
        self.assertTrue(self.ctl.needs_post(project_id, 1))
        status, results = run(lambda **callbacks: self.ctl.start_load_post(project_id, 1, **callbacks))
        self.assertTrue(self.ctl.apply_post(results["ok"]))
        self.assertFalse(self.ctl.needs_post(project_id, 1), "같은 글·판은 한 번만 읽는다(되풀이해서 화면을 다시 그리는 고리를 만들지 않는다)")
        self.assertTrue(self.ctl.needs_post(project_id, 2))
        self.assertEqual(self.ctl.post_card_view(project_id, 1)["state"], "normal")

    def test_a_failed_read_is_not_retried_by_itself(self):
        project_id = self.provider.add_post()
        self.provider.fail_next["load_post_state"] = blogger.BloggerFailure(T["post_fail_notfound"], "CONTENT_NOT_FOUND", kind="notfound")
        status, results = run(lambda **callbacks: self.ctl.start_load_post(project_id, 1, **callbacks))
        self.ctl.apply_post_failed(results["failed"])
        card = self.ctl.post_card_view(project_id, 1)
        self.assertEqual(card["state"], "error")
        self.assertFalse(card["wanted"])
        self.ctl.reload_post_wanted()
        self.assertTrue(self.ctl.post_card_view(project_id, 1)["wanted"])

    def test_labels_travel_with_the_review_and_a_bad_label_never_reaches_the_service(self):
        project_id = self.provider.add_post()
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        status, problem = self.ctl.start_review(",".join(f"라벨{n}" for n in range(11)))
        self.assertEqual((status, problem), ("invalid", "many"))
        self.assertEqual(self.ctl.post_card_view(project_id, 1)["panel"]["labels"]["problem"], T["bg_label_p_many"])
        self.assertNotIn("review", [call[0] for call in self.provider.calls])
        self.write(self.ctl.start_review, "생활, 건강")
        self.assertEqual(self.provider.calls[-1], ("review", project_id, EN, ("생활", "건강")))
        self.assertEqual(self.ctl.post_card_view(project_id, 1)["panel"]["labels"]["problem"], "", "성공하면 문제 문장이 사라진다")
        self.assertEqual(self.ctl.post_card_view(project_id, 1)["panel"]["labels"]["initial"], "생활, 건강", "다시 검토할 때 칸에 검토 때의 라벨이 채워진다")

    def test_the_labels_text_is_not_kept_by_the_controller(self):
        project_id = self.provider.add_post()
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        marker = "CANARY_" + "LABEL_" + "ZETA"
        self.ctl.start_review(marker + ",,x")
        self.assertNotIn(marker, repr(vars(self.ctl)))
        self.assertNotIn(marker, repr(self.ctl.post_card_view(project_id, 1)))

    def test_an_image_post_stops_in_review_with_a_fixed_sentence(self):
        project_id = self.provider.add_post(images=2)
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        status, actions = self.write(self.ctl.start_review, "")
        self.assertEqual(self.ctl.post_notice[0], "error")
        self.assertIn("2장", self.ctl.post_notice[1])
        self.assertIn("이 PC 의 사진", self.ctl.post_notice[1])
        self.assertEqual(self.ctl.post.slot(EN).status, st.NOT_STARTED)

    def test_blocks_from_health_and_secret_shapes_turn_approval_off(self):
        for options, why in (({"health": "stop"}, "bg_approve_why_blocked"), ({"spots": (("본문", 3, "구글 키"),)}, "bg_approve_why_blocked")):
            with self.subTest(options=options):
                project_id = self.provider.add_post(**options)
                self.load_post(project_id)
                self.ctl.select_slot(EN)
                self.write(self.ctl.start_review, "")
                panel = self.ctl.post_card_view(project_id, 1)["panel"]
                self.assertFalse(panel["approve"]["enabled"])
                self.assertEqual(panel["approve"]["why"], T[why])
                self.assertIsNone(self.ctl.approve_dialog())
                self.assertEqual(self.ctl.start_approve()[0], "refused")
        self.assertEqual([call[0] for call in self.provider.calls].count("approve"), 0)

    def test_the_two_layers_show_text_badges_never_colour_alone(self):
        project_id = self.provider.add_post(health="evidence")
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        self.write(self.ctl.start_review, "")
        layers = {item["key"]: item for item in self.ctl.post_card_view(project_id, 1)["panel"]["layers"]}
        self.assertEqual(layers["health"]["badge_text"], T["post_badge_check"])
        self.assertEqual(layers["secret"]["badge_text"], T["post_badge_pass"])
        for item in layers.values():
            self.assertTrue(item["a11y"])

    def test_a_stale_summary_keeps_approval_off(self):
        project_id = self.provider.add_post()
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        self.write(self.ctl.start_review, "")
        self.provider.posts[project_id]["revision"] = 2
        status, results = run(lambda **callbacks: self.ctl.start_load_post(project_id, 2, **callbacks))
        self.ctl.apply_post(results["ok"])
        panel = self.ctl.post_card_view(project_id, 2)["panel"]
        self.assertFalse(panel["approve"]["enabled"])
        self.assertEqual(panel["approve"]["why"], T["bg_approve_why_stale"])

    def test_revoke_goes_back_to_review_without_a_dialog(self):
        project_id = self.approved_post(EN)
        self.assertEqual(self.write(self.ctl.start_revoke)[0], "started")
        self.assertEqual(self.ctl.post.slot(EN).status, st.REVIEW_REQUIRED)
        self.assertEqual(self.ctl.post_notice, ("ok", T["bg_revoke_done"]))
        self.assertEqual(self.ctl.start_revoke(), ("state", None))

    def test_after_a_revoke_the_card_says_cancelled_only_when_the_reread_state_shows_it(self):
        """A4 독립 검증의 사실 1 — 영문·한글 쓰기가 부딪치면 승인 취소가 되살아날 수 있다(안전하지 않은 방향). 화면은 취소 직후 **다시 읽은** 상태를 그리고, 취소했다는 문장은 그 상태가 '승인 아님' 일 때만 낸다."""
        project_id = self.approved_post(EN)
        self.provider.resurrect_after_revoke = True
        self.assertEqual(self.write(self.ctl.start_revoke)[0], "started")
        self.assertEqual(self.ctl.post.slot(EN).status, st.APPROVED, "다시 읽은 상태가 승인이면 승인 상태로 그린다")
        self.assertEqual(self.ctl.post_notice, ("warning", T["bg_revoke_still"]))
        self.assertNotEqual(self.ctl.post_notice[1], T["bg_revoke_done"])
        panel = self.ctl.post_card_view(project_id, 1)["panel"]
        self.assertTrue(panel["revoke"]["visible"] and panel["revoke"]["enabled"], "승인이 남았으면 승인 취소 단추가 다시 눌린다")
        self.assertEqual(self.write(self.ctl.start_revoke)[0], "started", "다시 눌러 취소할 수 있다")
        self.provider.resurrect_after_revoke = False
        self.assertEqual(self.write(self.ctl.start_revoke)[0], "started")
        self.assertEqual((self.ctl.post.slot(EN).status, self.ctl.post_notice), (st.REVIEW_REQUIRED, ("ok", T["bg_revoke_done"])))

    def test_a_revoke_without_a_reread_state_says_nothing_and_asks_for_a_reread(self):
        """다시 읽은 모습이 없으면(공급자가 주지 않았다) 취소했다는 말을 하지 않고 글 상태를 다시 읽게 한다."""
        self.approved_post(EN)
        actions = self.ctl.apply_write_ok(blogger.BloggerOutcome("revoked", EN, post=None))
        self.assertEqual(actions, {"reload_post": True})
        self.assertNotEqual(self.ctl.post_notice, ("ok", T["bg_revoke_done"]))

    def test_the_save_request_carries_no_label_and_no_hero_and_the_start_function_takes_none(self):
        """A4 보고 ⑥-1·⑦ — 저장 때 사용자가 라벨을 바꿔 보내거나 대표 사진을 주는 길이 구조에 없다(라벨은 어댑터가 검토 때 저장된 값을 읽어 넘긴다)."""
        import dataclasses
        import inspect
        self.assertEqual([field.name for field in dataclasses.fields(blogger.SaveRequest)], ["project_id", "slot", "revision", "confirmed"])
        parameters = set(inspect.signature(self.ctl.start_save).parameters)
        self.assertFalse(parameters & {"labels", "labels_text", "tags", "hero", "image", "images"}, parameters)

    def test_the_chip_picks_the_first_started_slot_and_changing_the_chip_clears_markers(self):
        project_id = self.provider.add_post()
        self.provider.set_slot_status(project_id, EN, st.REVIEW_REQUIRED)
        self.load_post(project_id)
        self.assertEqual(self.ctl.slot, EN)
        chips = self.ctl.post_card_view(project_id, 1)["chips"]
        self.assertEqual([item["name"] for item in chips], ["영문", "한글"])
        self.assertEqual(chips[0]["text"], "영문 · 검토 중")
        self.assertEqual(chips[1]["text"], "한글 · 시작 전")
        self.assertTrue(chips[0]["selected"])
        self.assertFalse(self.ctl.select_slot("naver_a"))

    def test_saving_needs_a_connected_slot_per_the_service_state_only(self):
        project_id = self.approved_post(EN)
        panel = self.ctl.post_card_view(project_id, 1)["panel"]
        self.assertFalse(panel["save"]["enabled"], "연결 상태를 읽기 전에는 저장하지 않는다")
        self.assertEqual(panel["save"]["why"], T["bg_save_need_check"])
        self.load()
        self.assertEqual(self.ctl.post_card_view(project_id, 1)["panel"]["save"]["why"], T["bg_save_need_check"])
        self.log_in(EN)
        self.assertFalse(self.ctl.post_card_view(project_id, 1)["panel"]["save"]["enabled"], "로그인만으로는 저장을 켜지 않는다 — 연결 확인이 먼저다")
        self.write(lambda **callbacks: self.ctl.start_check(EN, **callbacks))
        self.ctl.check_dialog()
        self.write(self.ctl.start_check_confirm)
        self.assertTrue(self.ctl.post_card_view(project_id, 1)["panel"]["save"]["enabled"])
        self.provider.slots[EN]["connected"] = False                  # 24시간이 지나 서비스가 '연결 확인 필요' 로 돌려준다
        self.load()
        status, results = run(self.ctl.start_load_state)
        self.ctl.apply_loaded(results["ok"])
        panel = self.ctl.post_card_view(project_id, 1)["panel"]
        self.assertFalse(panel["save"]["enabled"])
        self.assertEqual(panel["save"]["why"], T["bg_save_need_check"])
        self.assertIsNone(self.ctl.save_dialog())

    def test_the_save_dialog_lists_the_slot_the_fixed_sentences_and_the_language_warning(self):
        self.connect(EN)
        project_id = self.approved_post(EN, hangul=100, title="예시 제목")
        dialog = self.ctl.save_dialog()
        self.assertEqual(dialog["title"], "Blogger 에 초안으로 저장할까요?")
        self.assertEqual((dialog["ok"], dialog["cancel"]), ("초안으로 저장", "취소"))
        for needle in ("영문 칸", "예시 제목", "공개는 하지 않아요", "고치거나 지우지 않아요", "이 PC 의 사진은 보내지 않아요"):
            self.assertIn(needle, dialog["body"])
        self.assertEqual(dialog["warning"], T["bg_save_lang_ko"])
        self.assertIn("영문 블로그가 맞나요", dialog["warning"])
        self.ctl.discard_save()
        other = self.approved_post(EN, hangul=0)
        self.assertEqual(self.ctl.save_dialog()["warning"], "")


class BloggerFailureCoreTest(Case):
    def block_with(self, code):
        self.connect(EN)
        self.approved_post(EN)
        self.ctl.save_dialog()
        key = "bg_fail_not_draft" if code == "BLOGGER_NOT_DRAFT" else "bg_fail_draft_unknown"
        self.provider.fail_next["save_draft"] = blogger.BloggerFailure(T[key], code, kind="operator")
        return self.write(self.ctl.start_save)

    def test_not_draft_is_a_one_button_dialog_and_blocks_other_writes_until_it_is_acknowledged(self):
        status, actions = self.block_with("BLOGGER_NOT_DRAFT")
        self.assertIsNotNone(self.ctl.blocking)
        card = self.ctl.post_card_view(self.ctl.post.project_id, 1)
        self.assertEqual(card["blocking"]["title"], "지금 바로 Blogger 에서 확인해 주세요")
        self.assertEqual(card["blocking"]["ok"], "알겠어요")
        self.assertIn("공개돼 있으면", card["blocking"]["body"])
        panel = card["panel"]
        self.assertFalse(panel["review"]["enabled"])
        self.assertEqual(self.ctl.start_review("")[0], "busy")
        self.assertEqual(self.ctl.start_revoke()[0], "state" if panel["revoke"]["enabled"] is False and self.ctl.blocking is None else "busy")
        self.assertTrue(self.ctl.ack_blocking())
        self.assertIsNone(self.ctl.blocking)
        self.assertFalse(self.ctl.ack_blocking())

    def test_an_unknown_save_result_is_also_a_one_button_dialog(self):
        self.block_with("BLOGGER_DRAFT_UNKNOWN")
        card = self.ctl.post_card_view(self.ctl.post.project_id, 1)
        self.assertEqual(card["blocking"]["title"], "저장됐는지 알 수 없어요")
        self.assertIn("같은 제목의 글이 있는지 먼저 확인", card["blocking"]["body"])
        self.assertIn("확인 없이 같은 글을 다시 보내지 않아요", card["blocking"]["body"])

    def test_a_state_failure_asks_the_shell_to_reread_the_post(self):
        project_id = self.provider.add_post()
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        self.provider.fail_next["review"] = blogger.BloggerFailure(T["bg_fail_state"], "STATUS_TRANSITION_INVALID", kind="state")
        status, actions = self.write(self.ctl.start_review, "")
        self.assertEqual(actions, {"reload_post": True})
        self.assertEqual(self.ctl.post_notice[0], "error")

    def test_a_failed_revoke_never_says_cancelled_and_always_asks_for_a_reread(self):
        """서비스가 취소를 했는데 다시 읽기만 실패했을 수도 있다 — 실패 종류와 상관없이 글 상태를 다시 읽게 하고(읽은 상태가 말한다) 취소했다는 문장은 내지 않는다."""
        self.approved_post(EN)
        for kind in ("retry", "locked", "io", "internal"):
            with self.subTest(kind=kind):
                self.provider.fail_next["revoke"] = blogger.BloggerFailure(T["bg_fail_other"], "SOME_CODE", kind=kind)
                status, actions = self.write(self.ctl.start_revoke)
                self.assertEqual((status, actions), ("started", {"reload_post": True}))
                self.assertEqual(self.ctl.post_notice[0], "error")
                self.assertNotEqual(self.ctl.post_notice[1], T["bg_revoke_done"])

    def test_failure_sentences_are_masked_before_they_are_shown(self):
        fake_key = "AIza" + "SyCANARY" + "0123456789abcdefghijklmnopqrs"
        project_id = self.provider.add_post()
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        self.provider.fail_next["review"] = blogger.BloggerFailure("문제: " + fake_key, "X", kind="internal")
        self.write(self.ctl.start_review, "")
        self.assertNotIn(fake_key, self.ctl.post_notice[1])

    def test_a_cancelled_post_write_asks_for_a_reread_and_says_nothing_untrue(self):
        project_id = self.provider.add_post()
        self.load_post(project_id)
        self.ctl.select_slot(EN)
        self.ctl.pending = {"kind": "review", "project": project_id, "slot": EN}
        self.assertEqual(self.ctl.apply_write_cancelled(), {"reload_post": True})
        self.assertNotIn("저장하지 않았어요", self.ctl.post_notice[1])


class BloggerTextCoreTest(unittest.TestCase):
    def test_every_key_is_in_the_merged_table_and_starts_with_the_prefix(self):
        self.assertTrue(all(key.startswith("bg_") for key in blogger_text.BLOGGER_T))
        self.assertEqual({key for key in T if key.startswith("bg_")}, set(blogger_text.BLOGGER_T), "`bg_` 열쇠는 이 문구 파일 하나에서만 온다")
        for key, value in blogger_text.BLOGGER_T.items():
            self.assertEqual(T[key], value)

    def test_no_sentence_promises_results_or_shows_codes_wave_marks_or_web_addresses(self):
        for key, value in blogger_text.BLOGGER_T.items():
            with self.subTest(key=key):
                self.assertTrue(value.strip())
                for word in FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotIn("~", value)
                self.assertNotIn("http", value.lower())
                self.assertNotIn("{{", value)
                self.assertIsNone(re.search(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b", value), "영어 오류 코드·스위치 이름이 문장에 있다")
                self.assertNotIn("blogger login", value.lower())
                self.assertNotIn("--", value)

    def test_the_word_window_for_the_login_is_only_in_the_firewall_note(self):
        """서비스의 이유 낱말 '창구' 는 운영자에게 낯설다(검토 I-7) — 로그인 실패 이유에는 없고, 방화벽 안내의 '이 PC 안에서만 쓰는 창구예요' 한 곳뿐이다."""
        self.assertEqual([key for key, value in blogger_text.BLOGGER_T.items() if "창구" in value], ["bg_login_dialog_body"])

    def test_every_placeholder_is_filled_by_the_view_values(self):
        known = {"slot", "state", "status", "revision", "title", "labels", "chars", "n", "when", "m", "s", "name", "url", "blog_id", "reason", "action", "badge", "where", "kinds"}
        for key, value in blogger_text.BLOGGER_T.items():
            with self.subTest(key=key):
                fields = {name for _lit, name, _spec, _conv in string.Formatter().parse(value) if name}
                self.assertLessEqual(fields, known)

    def test_the_screen_words_match_the_test_sheet_names(self):
        for word in ("로그인", "연결 확인", "연결 끊기", "맞아요", "Blogger 용으로 검토 시작", "Blogger 에 초안으로 저장", "초안으로 저장", "Blogger 초안", "한글", "영문", "다시 시도", "이 PC 의 값만 지우기", "승인하기", "승인 취소", "끊기"):
            with self.subTest(word=word):
                self.assertIn(word, set(T.values()), "시험지 10단계가 부르는 화면 낱말이 문구표에 값으로 있어야 한다")

    def test_the_failure_sentences_have_a_fixed_reason_and_a_next_step(self):
        for key in [name for name in blogger_text.BLOGGER_T if name.startswith("bg_fail_")]:
            with self.subTest(key=key):
                self.assertGreater(len(blogger_text.BLOGGER_T[key]), 20)


class BloggerFakeCoreTest(unittest.TestCase):
    def test_the_fake_enforces_the_same_order_as_the_service(self):
        fake = blogger_fake.FakeBloggerProvider(connected=(EN,))
        project_id = fake.add_post()
        for starter, request in ((fake.approve, blogger.ApproveRequest(project_id, EN, 1)), (fake.save_draft, blogger.SaveRequest(project_id, EN, 1)), (fake.revoke, blogger.RevokeRequest(project_id, EN))):
            with self.assertRaises(blogger.BloggerFailure) as caught:
                starter(request, None, None)
            self.assertEqual(caught.exception.code, "STATUS_TRANSITION_INVALID")
        fake.review(blogger.ReviewRequest(project_id, EN, ("a",)), None, None)
        self.assertEqual(fake.posts[project_id]["slots"][EN]["status"], st.REVIEW_REQUIRED)
        fake.approve(blogger.ApproveRequest(project_id, EN, 1), None, None)
        fake.save_draft(blogger.SaveRequest(project_id, EN, 1), None, None)
        self.assertEqual(fake.posts[project_id]["slots"][EN]["status"], st.DRAFT_SAVED)

    def test_the_fake_will_not_save_through_a_slot_that_needs_a_check(self):
        fake = blogger_fake.FakeBloggerProvider(logged_in=(EN,))
        project_id = fake.add_post()
        fake.set_slot_status(project_id, EN, st.APPROVED)
        with self.assertRaises(blogger.BloggerFailure) as caught:
            fake.save_draft(blogger.SaveRequest(project_id, EN, 1), None, None)
        self.assertEqual(caught.exception.kind, "needs_check")

    def test_the_values_never_print_titles_names_labels_or_the_opener(self):
        info = blogger.BlogInfo(EN, "123", name=CANARY, url=CANARY)
        self.assertNotIn(CANARY, repr(info))
        self.assertNotIn(CANARY, repr(blogger.ReviewRequest("p", EN, (CANARY,))))
        self.assertNotIn(CANARY, repr(blogger.ReviewSummary(CANARY, (CANARY,), 1, 0)))
        self.assertNotIn("lambda", repr(blogger.LoginRequest(EN, lambda url: True)))
        self.assertNotIn(CANARY, repr(blogger.BloggerPost("p", CANARY, 1)))


class BloggerThreadRuleCoreTest(Case):
    """접속 호출은 화면 스레드가 아니라 작업 스레드에서만 일어난다(UT-18) — 소스는 `ThreadRuleSourceTest` 가, 동작은 여기서 본다."""

    def test_every_provider_method_is_called_from_a_job_thread_never_the_main_thread(self):
        self.provider.sample = False  # 실제 공급자 모양 — 예시 화면에서는 토글을 시작하지 않는다(D-1176)
        with opened(open_state.OpenState(blogger_input=True, blogger_login=True, blogger_draft=True, blogger_app=True)):  # 앱 토글(D-1176)도 작업 스레드에서만
            self.assertIsNotNone(self.ctl.switch_dialog())
            self.assertEqual(self.write(self.ctl.start_switch)[0], "started")
        self.connect(EN)
        importer = blog_import.BlogImportController(self.provider, self.runner)                                   # 내 블로그 가져오기(INPUTS-2 B) — 같은 공급자의 읽기 하나(`list_blogs`)도 작업 스레드에서만 불린다
        self.assertEqual(run(importer.start, EN, self.ctl)[0], "started")
        project_id = self.approved_post(EN)
        self.ctl.save_dialog()
        self.write(self.ctl.start_save)
        self.approved_post(EN)                                # 승인한 글 하나 더 — 승인 취소(`revoke`)까지 불러 공개 메서드를 모두 거친다
        self.write(self.ctl.start_revoke)
        self.ctl.disconnect_dialog(EN)
        self.write(lambda **callbacks: self.ctl.start_disconnect(EN, **callbacks))
        public = {name for name in dir(blogger.BloggerProvider) if not name.startswith("_") and callable(getattr(blogger.BloggerProvider, name))}
        self.assertEqual(set(self.provider.threads), public, "시나리오가 공급자의 모든 공개 메서드를 불렀다")
        for method, found in self.provider.threads.items():
            for thread in found:
                with self.subTest(method=method):
                    self.assertIsNot(thread, threading.main_thread())
                    self.assertTrue(thread.name.startswith("job-"), thread.name)
                    self.assertTrue(thread.daemon)

    def test_a_controller_that_called_the_provider_on_the_screen_thread_would_be_caught(self):
        fake = blogger_fake.FakeBloggerProvider()
        fake.load_state(None, None)
        self.assertEqual(fake.threads["load_state"], [threading.main_thread()], "기록 방식이 헛돌지 않는다 — 화면 스레드에서 부르면 메인 스레드가 적힌다")


class BloggerSourceShapeCoreTest(unittest.TestCase):
    def test_the_controller_never_stores_a_secret_or_reads_a_gate_and_only_uses_the_open_state_reader(self):
        source = (CORE / "blogger_view.py").read_text(encoding="utf-8")
        for needle in ("capabilities", "require_net", "require_external_write", "SecretBox", ".take(", "reveal(", "keystore"):
            self.assertNotIn(needle, source, needle)
        self.assertIn("open_state.read_open_state()", source)

    def test_the_fake_provider_is_built_only_by_the_state_default_and_tests(self):
        """진짜 앱에 가짜 공급자가 붙지 않게 — `FakeBloggerProvider(` 를 만드는 곳은 `app_state.py` 의 기본값뿐이다(시험 파일은 따로)."""
        found = []
        for path in sorted((ROOT / "src").rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            if "FakeBloggerProvider(" in text and path.name != "blogger_fake.py":
                found.append(path.name)
        self.assertEqual(found, ["app_state.py"])


if __name__ == "__main__":
    unittest.main()
