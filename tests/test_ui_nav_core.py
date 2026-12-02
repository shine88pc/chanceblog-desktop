"""공통 이동 규칙(NAV, 결정 D-1050 이후)의 순수 층 시험 — PySide6 없이 돈다(CI 와 같은 조건). 가짜 공급자의 메모리 값만 쓰고 파일·네트워크를 쓰지 않는다.

운영자 실사용 지적(2026-12-02): 사이드바에서 지금 보는 메뉴를 다시 누르면 반응이 없고 선택 표시까지 꺼졌다. 이 시험이 못박는 것:
  1) 메뉴마다 첫 화면 규칙이 하나씩 있다(`nav_root.RESETS` 열쇠 = `app_state.NAV` 열쇠, 같은 순서) — 새 메뉴를 더하고 첫 화면을 안 정하면 빨개진다.
  2) 같은 메뉴를 다시 누르면(`AppState.to_root`) 여덟 메뉴가 각자의 첫 화면으로 돌아간다: 열린 하위 상태(홈 서랍·고른 후보·열린 글·펼친 로그·Seed 서랍·블로그 종류 고르기와 폼·초안)는 닫히고,
     거르기·정렬·알림처럼 사용자가 고른 것은 남는다. `nav` 의 약속(옮겼나 — 같은 메뉴는 False)은 그대로다.
  3) 가면 사라지는 입력(고친 초안·열린 Seed 서랍·열린 블로그 폼)이 있으면 확인 없이는 가지 않고(`root_guard`·`to_root`), 확인창은 세 갈래(저장 / 저장 안 하고 나가기 / 계속 쓰기, 처음 포커스는 계속 쓰기)이며,
     `force`(저장 안 하고 나가기)로 가면 눈앞의 입력만 버린다. 다른 메뉴로 가는 질문(`leave_guard`)은 예전 그대로다(Seed·블로그 입력은 묻지 않는다).
  4) 글 검토를 다른 메뉴로 떠나면 열린 글은 따로 두고(`resume` — 검토 결과·플랫폼 포함) 돌아오면 목록부터 보이며, 목록 위 한 줄(`resume_view`)로 이어서 본다.
  5) (소스) 새 파일은 화면 이동 호출·쓰기 호출이 없고, 셸의 `go`·`escape`·사이드바 단추·글 검토 빌더가 이 규칙을 거친다 — CI 에는 Qt 가 없어 이 읽기가 유일한 방어선이다.
"""
import ast
import contextlib
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ui_drafts_core import CATALOG, GENERIC, target_of  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.ui.core import app_state, drafts, nav_root, nav_text, post_fake, services, text  # noqa: E402
from chanceblog_desktop.ui.core.posts import ReviewReport  # noqa: E402

UI_DIR = ROOT / "src" / "chanceblog_desktop" / "ui"
QT_DIR = UI_DIR / "qt"
T = text.T
SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
MENUS = [key for key, _label, _icon in app_state.NAV]
SWITCHES = tuple(capabilities.SWITCH_NAMES)
OPEN_WORLD = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT")      # 켜기 묶음(D-950)이 켜는 여섯 — 켠 세계


@contextlib.contextmanager
def world(*names):
    """합성 판 — 스위치 아홉을 모두 패치해 `names` 만 켠다(출하 값이 무엇이든 같은 모양). 꺼진 세계는 `world()`, 켠 세계는 `world(*OPEN_WORLD)`."""
    with contextlib.ExitStack() as stack:
        for name in SWITCHES:
            stack.enter_context(mock.patch.object(capabilities, name, name in names))
        yield


def drive_draft(controller):
    results = {}
    status, job = controller.start_make(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    if job is not None:
        job.join(30)
    if "ok" in results:
        controller.apply_made(results["ok"])
    return status


def open_post(controller, project_id):
    results = {}
    status, job = controller.start_open(project_id, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    if status != "started":
        return status
    job.join(10)
    if "ok" in results:
        controller.apply_detail(results["ok"])
        return "ok"
    return "failed"


def loaded_state(**kwargs):
    """가짜 공급자로 만들고 읽는 것을 모두 읽어 둔 화면 상태(홈 제외 — 후보·Seed·블로그·글·발행 기록)."""
    kwargs.setdefault("drafts", drafts.FakeDraftsProvider(lambda: CATALOG))                       # 초안은 이 시험의 가짜 후보(`CATALOG`)로 만든다
    state = app_state.AppState(services.FakeHomeProvider(), **kwargs)
    state.candidates.apply_loaded(state.candidates.provider.load_candidates(SAFE, NEVER))
    state.seeds.apply_loaded(state.seeds.provider.load_seeds(SAFE, NEVER))
    state.blogs.apply_loaded(state.blogs.provider.load_blogs(SAFE, NEVER))
    state.posts.apply_loaded(state.posts.provider.load_posts(SAFE, NEVER))
    state.history.apply_loaded(state.history.provider.load_history(SAFE, NEVER))
    return state


def at(state, key, **kwargs):
    assert state.nav(key, **kwargs), key
    return state


def first_post_id(state):
    return state.posts.data.rows[0].project_id


class RootRuleTableTest(unittest.TestCase):
    def test_every_menu_has_exactly_one_first_screen_rule_in_menu_order(self):
        self.assertEqual(list(nav_root.RESETS), MENUS, "새 메뉴를 더하고 첫 화면 규칙을 안 정했거나, 규칙만 있는 메뉴가 있다")
        self.assertEqual(len(MENUS), 8)
        for key, rule in nav_root.RESETS.items():
            self.assertTrue(callable(rule), key)

    def test_nav_kind_tells_same_move_and_unknown_and_changes_nothing(self):
        state = loaded_state()
        before = (state.page, state.drawer_id)
        for key in MENUS:
            self.assertEqual(state.nav_kind(key), "same" if key == "home" else "move", key)
        for key in ("draft", "nope", "", None, 5):
            self.assertEqual(state.nav_kind(key), "unknown", repr(key))
        self.assertEqual((state.page, state.drawer_id), before, "묻기만 하고 아무것도 바꾸지 않는다")
        at(state, "seed")
        self.assertEqual([state.nav_kind(key) for key in ("home", "seed")], ["move", "same"])

    def test_nav_keeps_its_old_promise_and_the_same_menu_is_still_not_a_move(self):
        state = loaded_state()
        self.assertFalse(state.nav("home"), "같은 메뉴는 옮기지 않는다(False) — 호출자 서른일곱 곳이 이 약속에 기댄다")
        self.assertTrue(state.nav("seed"))
        self.assertFalse(state.nav("seed"))
        self.assertEqual(state.page, "seed")

    def test_to_root_goes_nowhere_for_a_menu_that_is_not_the_current_one_or_does_not_exist(self):
        state = loaded_state()
        at(state, "topics")
        state.candidates.select(state.candidates.rows()[0].candidate.candidate_id)
        for key in ("home", "seed", "없는 메뉴"):
            self.assertFalse(state.to_root(key), key)
        self.assertIsNotNone(state.candidates.selected, "다른 메뉴의 첫 화면 규칙은 이 메뉴에 닿지 않는다")
        self.assertTrue(state.to_root(), "인자를 안 주면 지금 메뉴")
        self.assertEqual(state.page, "topics")

    def test_with_nothing_open_every_menu_goes_to_its_first_screen_without_asking(self):
        for key in MENUS:
            with self.subTest(menu=key):
                state = loaded_state()
                if key != "home":
                    at(state, key)
                self.assertIsNone(state.root_guard(key))
                self.assertTrue(state.to_root(key))
                self.assertEqual(state.page, key)


class FirstScreenTest(unittest.TestCase):
    def test_home_closes_the_drawer(self):
        state = loaded_state()
        state.drawer_id = "임시"
        self.assertTrue(state.to_root("home"))
        self.assertIsNone(state.drawer_id)

    def test_topics_clears_the_chosen_candidate_but_keeps_the_filters(self):
        state = loaded_state()
        at(state, "topics")
        candidates = state.candidates
        candidates.set_query("검색어")
        candidates.select(candidates.rows()[0].candidate.candidate_id)
        candidates.limit = 99
        self.assertIsNotNone(candidates.selected)
        self.assertTrue(state.to_root("topics"))
        self.assertEqual((candidates.selected, candidates.opened), (None, False))
        self.assertEqual((candidates.query, candidates.limit), ("검색어", 99), "거르기·찾기·더 보기는 그대로 — 사용자가 고른 것이다")
        self.assertIsNone(state.candidates_drawer_view())

    def test_drafts_clears_a_clean_draft_back_to_the_saved_list_state(self):
        state = loaded_state()
        at(state, "drafts")
        state.drafts.open_target(target_of(GENERIC))
        drive_draft(state.drafts)
        self.assertEqual(state.drafts.state, "normal")
        self.assertIsNone(state.root_guard("drafts"), "고친 곳이 없으면 묻지 않는다")
        self.assertTrue(state.to_root("drafts"))
        self.assertEqual((state.drafts.state, state.drafts.result, state.drafts.target, state.drafts.has_unsaved()), ("empty", None, None, False))

    def test_posts_closes_the_open_post_and_does_not_leave_a_resume_line_for_it(self):
        state = loaded_state()
        at(state, "posts")
        self.assertEqual(open_post(state.posts, first_post_id(state)), "ok")
        self.assertEqual(state.posts.view()["mode"], "detail")
        self.assertTrue(state.to_root("posts"))
        self.assertEqual((state.posts.open_id, state.posts.view()["mode"], state.resume), (None, "list", None), "일부러 목록으로 왔다 — 방금 그 글을 이어서 보라는 줄을 또 두지 않는다")
        self.assertIsNone(state.resume_view())

    def test_history_folds_the_log_and_goes_back_to_the_first_page_but_keeps_the_order(self):
        state = loaded_state()
        at(state, "history")
        history = state.history
        history.toggle_order()
        history.show_more()
        history.set_log_open(True)
        history.apply_log(history.provider.load_work_log(SAFE, NEVER))
        order, log_state = history.order, history.log_state
        self.assertTrue(history.log_open)
        self.assertTrue(state.to_root("history"))
        self.assertEqual((history.log_open, history.limit), (False, nav_root.rules.PAGE))
        self.assertEqual((history.order, history.log_state), (order, log_state), "정렬은 사용자가 고른 것이고 읽은 로그는 다시 펼칠 때 다시 읽지 않게 그대로다")

    def test_seed_closes_the_drawer_and_keeps_the_filters_and_the_checks(self):
        state = loaded_state()
        at(state, "seed")
        seeds = state.seeds
        seeds.set_status("proposed")
        seeds.toggle_check("EX001")
        seeds.open_detail("EX002")
        self.assertIsNotNone(state.seeds_drawer_view())
        self.assertTrue(state.to_root("seed"))
        self.assertEqual((seeds.drawer, seeds.status, seeds.checked), (None, "proposed", {"EX001"}))
        self.assertIsNone(state.seeds_drawer_view())

    def test_blogs_closes_the_kind_picker_and_opens_the_first_card(self):
        state = loaded_state()
        at(state, "blogs")
        blogs = state.blogs
        blogs.select("blogger_ko")
        blogs.open_picker()
        self.assertTrue(blogs.picker_shown())
        self.assertTrue(state.to_root("blogs"))
        self.assertEqual((blogs.picking, blogs.picker_shown(), blogs.selected), (False, False, blogs.listed_keys()[0]))
        self.assertEqual(blogs.selected, "naver_a")

    def test_blogs_with_no_card_at_all_stays_on_the_picker(self):
        state = loaded_state()
        at(state, "blogs")
        with mock.patch.object(type(state.blogs), "listed_keys", lambda self: ()):
            self.assertTrue(state.to_root("blogs"))
            self.assertIsNone(state.blogs.selected)
            self.assertTrue(state.blogs.picker_shown(), "카드가 하나도 없으면 종류 고르기가 첫 화면이다")

    def test_settings_has_nothing_to_reset_and_still_counts_as_gone_to_the_first_screen(self):
        state = loaded_state()
        at(state, "settings")
        before = (state.conn_open, state.page)
        self.assertTrue(state.to_root("settings"))
        self.assertEqual((state.conn_open, state.page), before)

    def test_to_root_never_touches_another_menus_state(self):
        state = loaded_state()
        at(state, "seed")
        state.seeds.open_detail("EX001")
        state.seeds.edit("reason", "고친 이유")
        state.candidates.select(state.candidates.rows()[0].candidate.candidate_id)
        state.history.set_log_open(True)
        state.posts.open_id = "그대로"
        state.to_root("seed", force=True)
        self.assertIsNotNone(state.candidates.selected)
        self.assertTrue(state.history.log_open)
        self.assertEqual(state.posts.open_id, "그대로")
        state.posts.open_id = None


class ProtectionTest(unittest.TestCase):
    """가면 사라지는 입력 — 눈앞의 초안·열린 Seed 서랍·열린 블로그 폼 하나만 본다."""

    def drafting(self, saving=False):
        provider = drafts.FakeDraftsProvider(lambda: CATALOG, saving=saving)
        state = loaded_state(drafts=provider)
        at(state, "drafts")
        state.drafts.open_target(target_of(GENERIC))
        drive_draft(state.drafts)
        state.drafts.set_body(state.drafts.body + "\n\n내가 고친 문단")
        return state

    def test_an_edited_draft_asks_before_the_first_screen_with_the_same_dialog_as_leaving(self):
        state = self.drafting()
        dialog = state.root_guard("drafts")
        self.assertIsNotNone(dialog)
        self.assertEqual((dialog["title"], dialog["ok"]), (T["drf_leave_title"], T["drf_leave_ok"]), "저장 기능이 없는 판은 두 갈래(그래도 이동·취소)다")
        self.assertNotIn("root", dialog)
        self.assertFalse(state.to_root("drafts"), "확인 없이는 가지 않는다")
        self.assertEqual((state.drafts.state, state.drafts.has_unsaved()), ("normal", True), "입력은 그대로다")
        self.assertTrue(state.to_root("drafts", force=True))
        self.assertEqual((state.drafts.state, state.drafts.has_unsaved(), state.drafts.body), ("empty", False, ""))

    def test_an_edited_draft_with_saving_gets_three_choices_and_save_first(self):
        state = self.drafting(saving=True)
        dialog = state.root_guard("drafts")
        self.assertEqual([choice["key"] for choice in dialog["choices"]], ["save", "discard", "stay"])
        self.assertEqual(dialog["first"], "save", "초안 작성의 기존 확인창 그대로 — 처음 포커스는 저장")
        self.assertEqual(dialog["title"], T["drf_leave3_title"])

    def test_the_asking_never_runs_for_a_move_to_another_menu_through_root_guard(self):
        state = self.drafting()
        self.assertIsNone(state.root_guard("topics"), "다른 메뉴로 가는 질문은 `leave_guard` 몫이다")
        self.assertIsNotNone(state.leave_guard("topics"))
        self.assertIsNone(state.root_guard("없는 메뉴"))

    def open_seed_with_input(self, new=False):
        state = loaded_state()
        at(state, "seed")
        if new:
            state.seeds.open_new()
            state.seeds.edit("keyword", "새 낱말")
        else:
            state.seeds.open_detail("EX001")
            state.seeds.edit("reason", "고친 이유")
        return state

    def test_an_open_seed_drawer_with_input_gets_the_three_choices_with_stay_first(self):
        state = self.open_seed_with_input()
        self.assertTrue(state.seeds.surface_unsaved())
        dialog = state.root_guard("seed")
        self.assertEqual(dialog["root"], "seed")
        self.assertEqual([(choice["key"], choice["text"], choice["kind"]) for choice in dialog["choices"]],
                         [("save", "저장", "primary"), ("discard", "저장 안 하고 나가기", "danger"), ("stay", "계속 쓰기", "secondary")])
        self.assertEqual((dialog["first"], dialog["title"], dialog["body"]), ("stay", T["navroot_seed_title"], T["navroot_seed_body"]), "처음 포커스는 아무것도 바꾸지 않는 쪽")
        self.assertEqual((dialog["ok"], dialog["cancel"]), ("저장", "계속 쓰기"))
        self.assertFalse(state.to_root("seed"))
        self.assertEqual((state.seeds.drawer, state.seeds.is_dirty("EX001")), (("seed", "EX001"), True), "묻는 동안 서랍도 입력도 그대로다")

    def test_choosing_not_to_save_throws_away_only_the_drawer_input_and_closes_the_drawer(self):
        state = self.open_seed_with_input()
        state.seeds.open_detail("EX002")
        state.seeds.edit("reason", "다른 씨앗의 고친 이유")
        state.seeds.open_detail("EX001")
        self.assertTrue(state.to_root("seed", force=True))
        self.assertIsNone(state.seeds.drawer)
        self.assertFalse(state.seeds.is_dirty("EX001"), "저장 안 하고 나간 입력은 사라진다 — 나중에 앱을 닫을 때 또 묻지 않는다")
        self.assertTrue(state.seeds.is_dirty("EX002"), "눈앞에 없던 다른 씨앗의 고친 값은 그대로다")

    def test_an_open_new_seed_form_with_input_asks_and_is_thrown_away_on_discard(self):
        state = self.open_seed_with_input(new=True)
        self.assertTrue(state.seeds.surface_unsaved())
        self.assertEqual(state.root_guard("seed")["root"], "seed")
        self.assertFalse(state.to_root("seed"))
        self.assertTrue(state.to_root("seed", force=True))
        self.assertEqual((state.seeds.drawer, state.seeds.new_values, state.seeds.new_dirty()), (None, None, False))

    def test_a_drawer_without_input_or_a_closed_drawer_with_a_stash_or_a_busy_write_never_asks(self):
        state = loaded_state()
        at(state, "seed")
        state.seeds.open_detail("EX001")
        self.assertFalse(state.seeds.surface_unsaved())
        self.assertIsNone(state.root_guard("seed"))
        state.seeds.open_new()
        self.assertFalse(state.seeds.surface_unsaved(), "처음 값 그대로인 새 Seed 폼은 입력이 아니다")
        state.seeds.edit("keyword", "쓰던 낱말")
        state.seeds.close_drawer()
        self.assertTrue(state.seeds.has_unsaved(), "앱 닫기 질문은 닫힌 서랍의 입력도 센다")
        self.assertFalse(state.seeds.surface_unsaved(), "눈앞에 서랍이 없으면 첫 화면으로 가며 버릴 것도 없다")
        self.assertTrue(state.to_root("seed"))
        self.assertEqual(state.seeds.new_values["keyword"], "쓰던 낱말", "묻지 않고 간 길은 아무 입력도 버리지 않는다")
        state.seeds.open_new()
        with mock.patch.object(type(state.seeds), "busy", new_callable=mock.PropertyMock, return_value=True):
            self.assertFalse(state.seeds.surface_unsaved(), "저장하는 중이면 그 일이 끝나기를 기다린다")
            self.assertFalse(state.seeds.discard_surface())

    def test_discarding_when_there_is_nothing_to_discard_keeps_the_notice(self):
        state = loaded_state()
        at(state, "seed")
        state.seeds.open_detail("EX001")
        state.seeds.notice = ("ok", "저장했어요")
        state.to_root("seed", force=True)
        self.assertEqual(state.seeds.notice, ("ok", "저장했어요"), "방금 저장하고 첫 화면으로 갈 때 저장했다는 알림이 지워지면 안 된다")

    def test_an_edited_blog_form_gets_the_three_choices_and_is_thrown_away_on_discard(self):
        state = loaded_state()
        at(state, "blogs")
        state.blogs.edit("intro", "저장 전 소개")
        self.assertTrue(state.blogs.surface_unsaved())
        dialog = state.root_guard("blogs")
        self.assertEqual((dialog["root"], dialog["first"], dialog["title"], dialog["body"]), ("blogs", "stay", T["navroot_blogs_title"], T["navroot_blogs_body"]))
        self.assertEqual([choice["key"] for choice in dialog["choices"]], ["save", "discard", "stay"])
        self.assertFalse(state.to_root("blogs"))
        self.assertTrue(state.blogs.is_dirty("naver_a"))
        self.assertTrue(state.to_root("blogs", force=True))
        self.assertEqual((state.blogs.is_dirty("naver_a"), state.blogs.selected, state.blogs.has_unsaved()), (False, "naver_a", False))

    def test_a_new_blog_form_with_only_the_suggested_alias_does_not_ask_and_is_cancelled_while_typed_input_asks(self):
        state = loaded_state()
        at(state, "blogs")
        state.blogs.open_picker()
        key = state.blogs.start_adding("blogger")
        self.assertEqual(key, "blogger_en")
        self.assertFalse(state.blogs.surface_unsaved(), "미리 넣어 둔 제안 별명은 사용자가 친 것이 아니다")
        self.assertIsNone(state.root_guard("blogs"))
        self.assertTrue(state.to_root("blogs"))
        self.assertNotIn("blogger_en", state.blogs.listed_keys(), "새로 연결하던 블로그는 취소된다")
        state.blogs.open_picker()
        state.blogs.start_adding("blogger")
        state.blogs.edit("display_name", "새 블로그 이름")
        self.assertTrue(state.blogs.surface_unsaved())
        self.assertFalse(state.to_root("blogs"))
        self.assertIn("blogger_en", state.blogs.listed_keys())
        self.assertTrue(state.to_root("blogs", force=True))
        self.assertEqual((state.blogs.selected, "blogger_en" in state.blogs.listed_keys(), state.blogs.adding), ("naver_a", False, set()))

    def test_a_hidden_dirty_form_behind_the_kind_picker_or_a_busy_write_never_asks_and_keeps_the_input(self):
        state = loaded_state()
        at(state, "blogs")
        state.blogs.edit("intro", "저장 전 소개")
        state.blogs.open_picker()
        self.assertFalse(state.blogs.surface_unsaved(), "종류 고르기가 폼을 가리고 있다 — 눈앞에 입력이 없다")
        self.assertTrue(state.to_root("blogs"))
        self.assertTrue(state.blogs.is_dirty("naver_a"), "가려진 폼의 입력은 버리지 않는다")
        with mock.patch.object(type(state.blogs), "busy", new_callable=mock.PropertyMock, return_value=True):
            self.assertFalse(state.blogs.surface_unsaved())
            self.assertFalse(state.blogs.to_root(), "저장하는 중에는 아무것도 하지 않는다")

    def test_the_blog_first_screen_keeps_a_save_notice_when_nothing_was_thrown_away(self):
        state = loaded_state()
        at(state, "blogs")
        state.blogs.select("blogger_ko")
        state.blogs.notice = ("ok", "저장했어요")
        self.assertTrue(state.to_root("blogs"))
        self.assertEqual((state.blogs.selected, state.blogs.notice), ("naver_a", ("ok", "저장했어요")))
        state.blogs.edit("intro", "버릴 입력")
        state.blogs.notice = ("error", "저장하지 못했어요")
        self.assertTrue(state.to_root("blogs", force=True))
        self.assertIsNone(state.blogs.notice, "입력을 버렸으면 입력에 걸려 있던 낡은 알림도 함께 거둔다")

    def test_moving_to_another_menu_still_asks_only_about_the_draft_and_keeps_the_seed_and_blog_input(self):
        state = loaded_state()
        at(state, "seed")
        state.seeds.open_detail("EX001")
        state.seeds.edit("reason", "고친 이유")
        self.assertIsNone(state.leave_guard("home"), "Seed 입력은 다른 메뉴로 가면 컨트롤러에 남는다 — 묻지 않는다(예전 그대로)")
        self.assertTrue(state.nav("blogs"))
        state.blogs.edit("intro", "저장 전 소개")
        self.assertIsNone(state.leave_guard("home"))
        self.assertTrue(state.nav("home"))
        self.assertTrue(state.seeds.is_dirty("EX001") and state.blogs.is_dirty("naver_a"))

    def test_the_dialog_texts_are_plain_and_every_navroot_text_is_used(self):
        for key, value in nav_text.NAV_T.items():
            self.assertTrue(key.startswith("navroot_"), key)
            self.assertIn(key, T)
            for bad in text.FORBIDDEN + ("~", "http", "{{", "}}"):
                self.assertNotIn(bad, value, (key, bad))
            self.assertNotRegex(value, r"[A-Za-z_]{4,}\(|\['|\bNone\b", key)
        source = "".join(path.read_text(encoding="utf-8") for path in (UI_DIR / "core" / "nav_root.py", QT_DIR / "nav_flow.py", QT_DIR / "nav_parts.py"))
        used = set(re.findall(r"""["'](navroot_[a-z0-9_]+)["']""", source)) | {f"navroot_{key}_{part}" for key in nav_root.ROOT_DIALOG_KEYS for part in ("title", "body")}
        self.assertEqual(sorted(set(nav_text.NAV_T) - used), [], "쓰이지 않는 문구가 있다")


class ResumeTest(unittest.TestCase):
    def posts_state(self):
        state = loaded_state()
        at(state, "posts")
        return state

    def test_leaving_the_posts_menu_parks_the_open_post_and_closes_the_detail(self):
        state = self.posts_state()
        project_id = first_post_id(state)
        self.assertEqual(open_post(state.posts, project_id), "ok")
        state.posts.platform = "naver_a"
        review = ReviewReport(project_id, "naver_a", 1, "REVIEW_REQUIRED")
        state.posts.review = review
        self.assertTrue(state.nav("home"))
        self.assertEqual((state.posts.open_id, state.posts.detail_state, state.posts.review), (None, "none", None))
        self.assertEqual(state.resume, nav_root.ResumePost(project_id, "naver_a", review))

    def test_coming_back_shows_the_list_first_and_a_single_resume_line_for_the_post(self):
        state = self.posts_state()
        project_id = first_post_id(state)
        open_post(state.posts, project_id)
        state.nav("home")
        state.nav("posts")
        view = state.posts_view()
        self.assertEqual((view["mode"], view["detail"]), ("list", None), "지난 글 상세를 저절로 되살리지 않는다")
        title = state.posts.row(project_id).title
        line = state.resume_view()
        self.assertEqual(line["id"], project_id)
        self.assertEqual(line["text"], T["navroot_resume"].format(title=title))
        self.assertEqual(line["a11y"], T["navroot_resume_a11y"].format(title=title))
        self.assertNotIn("resume", view, "글 검토 뷰모델의 키 집합은 그대로다 — 한 줄은 따로 만든다")

    def test_the_resume_line_is_only_for_a_visible_list_with_that_post_in_it(self):
        state = self.posts_state()
        project_id = first_post_id(state)
        self.assertIsNone(state.resume_view(), "방금 보던 글이 없으면 줄도 없다")
        open_post(state.posts, project_id)
        state.nav("home")
        self.assertIsNotNone(state.resume_view())
        state.posts.state = "loading"
        self.assertIsNone(state.resume_view(), "목록이 아직 안 읽혔으면 줄을 두지 않는다")
        state.posts.state = "normal"
        data = state.posts.data
        state.posts.data = type(data)(rows=tuple(row for row in data.rows if row.project_id != project_id), profiles=data.profiles, sample=data.sample)
        self.assertIsNone(state.resume_view(), "그 글이 목록에서 사라졌으면 줄도 없다")
        state.posts.data = data
        state.posts.open_id = project_id
        self.assertIsNone(state.resume_view(), "상세가 열려 있으면 목록 위 줄이 아니다")
        state.posts.open_id = None

    def test_the_resume_line_masks_a_key_shaped_title(self):
        state = self.posts_state()
        key = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
        project_id = state.posts.provider.add_post("제목 " + key, post_fake.sample_text())
        state.posts.apply_loaded(state.posts.provider.load_posts(SAFE, NEVER))
        open_post(state.posts, project_id)
        state.nav("home")
        line = state.resume_view()
        for piece in (key, key[:12], key[-12:]):
            self.assertNotIn(piece, line["text"] + line["a11y"])

    def test_pressing_the_line_opens_the_post_again_with_its_platform_and_review(self):
        state = self.posts_state()
        project_id = first_post_id(state)
        open_post(state.posts, project_id)
        state.posts.platform = "naver_b"
        review = ReviewReport(project_id, "naver_b", 1, "REVIEW_REQUIRED")
        state.posts.review = review
        state.nav("home")
        state.nav("posts")
        results = {}
        status, job = state.resume_open(on_done=lambda result, _payload: results.setdefault("ok", result))
        self.assertEqual(status, "started")
        job.join(10)
        self.assertTrue(state.posts.apply_detail(results["ok"]))
        self.assertEqual((state.posts.open_id, state.posts.platform, state.posts.review, state.resume), (project_id, "naver_b", review, None))
        self.assertEqual(state.posts.view()["mode"], "detail")

    def test_the_resume_press_with_nothing_parked_or_a_post_that_is_gone_does_nothing_harmful(self):
        state = self.posts_state()
        self.assertEqual(state.resume_open(), ("none", None))
        state.resume = nav_root.ResumePost("없는글", "github_pages", None)
        self.assertEqual(state.resume_open(), ("unknown", None))
        self.assertIsNone(state.resume, "목록에 없는 글이면 따로 둔 것을 버린다")
        self.assertIsNone(state.posts.open_id)

    def test_leaving_again_without_opening_anything_keeps_the_parked_post_and_a_newer_one_replaces_it(self):
        state = self.posts_state()
        first, second = (row.project_id for row in state.posts.data.rows[:2])
        open_post(state.posts, first)
        state.nav("home")
        state.nav("posts")
        state.nav("settings")
        self.assertEqual(state.resume.project_id, first, "목록만 보고 떠났으면 먼저 따로 둔 글이 그대로다")
        state.nav("posts")
        open_post(state.posts, second)
        state.nav("home")
        self.assertEqual(state.resume.project_id, second)

    def test_the_first_screen_in_the_list_keeps_the_line_but_from_the_detail_drops_it(self):
        state = self.posts_state()
        project_id = first_post_id(state)
        open_post(state.posts, project_id)
        state.nav("home")
        state.nav("posts")
        self.assertTrue(state.to_root("posts"))
        self.assertIsNotNone(state.resume_view(), "목록을 보는 중에 다시 눌렀을 뿐이다 — 한 줄은 그대로")
        open_post(state.posts, project_id)
        self.assertTrue(state.to_root("posts"))
        self.assertIsNone(state.resume, "상세에서 일부러 목록으로 왔다")

    def test_other_menus_never_park_anything(self):
        state = loaded_state()
        for key in ("topics", "drafts", "history", "seed", "blogs", "settings", "home"):
            at(state, key)
        self.assertIsNone(state.resume)


class WorldsTest(unittest.TestCase):
    """스위치를 켠 세계와 꺼진 세계 — 이동 규칙은 어느 세계에서도 같다(Pages·Blogger 구역의 유무는 화면이 정하고 이 순수 층의 규칙에는 닿지 않는다)."""

    def check_world(self):
        state = loaded_state()
        for key in MENUS:
            if key != "home":
                at(state, key)
            self.assertEqual(state.nav_kind(key), "same")
            self.assertTrue(state.to_root(key), key)
        at(state, "posts")
        open_post(state.posts, first_post_id(state))
        state.nav("home")
        state.nav("posts")
        self.assertEqual(state.posts_view()["mode"], "list")
        self.assertIsNotNone(state.resume_view())
        return state

    def test_the_first_screen_rules_are_the_same_in_the_closed_world(self):
        with world():
            self.check_world()

    def test_the_first_screen_rules_are_the_same_in_the_open_world(self):
        with world(*OPEN_WORLD):
            self.check_world()


class SourceRulesTest(unittest.TestCase):
    """CI 에는 PySide6 가 없어 Qt 소스를 읽는 이 시험이 유일한 방어선이다 — 규칙을 거치는 길이 소스에 있다."""

    @staticmethod
    def tree(path):
        return ast.parse(path.read_text(encoding="utf-8"))

    @staticmethod
    def method(tree, class_name, name):
        found = [node for cls in ast.walk(tree) if isinstance(cls, ast.ClassDef) and cls.name == class_name for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name]
        assert len(found) == 1, (class_name, name, len(found))
        return found[0]

    @staticmethod
    def calls(function):
        return [(node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")) for node in ast.walk(function) if isinstance(node, ast.Call)]

    @staticmethod
    def code_of(function):
        """함수 몸의 소스 글(머리말 글은 뺀다 — 머리말에 적힌 이름이 순서 검사에 끼지 않게)."""
        body = function.body[1:] if function.body and isinstance(function.body[0], ast.Expr) and isinstance(function.body[0].value, ast.Constant) else function.body
        return ast.unparse(ast.Module(body=body, type_ignores=[]))

    def test_the_new_files_never_ask_for_a_screen_and_never_write_or_reach_out(self):
        for path in (UI_DIR / "core" / "nav_root.py", QT_DIR / "nav_flow.py", QT_DIR / "nav_parts.py", UI_DIR / "core" / "nav_text.py"):
            tree = self.tree(path)
            called = set(self.calls(tree))
            self.assertFalse(called & {"go", "nav", "navigate"}, f"{path.name}: 화면 이동을 요청하는 호출은 사이드바와 셸뿐이다")
            self.assertFalse(called & {"open", "write", "write_text", "write_bytes", "mkdir", "unlink", "rename", "system", "Popen", "connect_ex", "urlopen", "print"}, path.name)
            imported = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names} | {(node.module or "").split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
            self.assertFalse(imported & {"subprocess", "socket", "urllib", "http", "sqlite3", "shutil", "os", "pathlib", "requests"}, f"{path.name}: {imported}")

    def test_the_shell_goes_through_the_guards_then_the_first_screen_and_syncs_the_selection_at_the_end(self):
        go = self.method(self.tree(QT_DIR / "shell.py"), "AppShell", "go")
        text_of_go = self.code_of(go)
        order = [text_of_go.index(part) for part in ("leave_guard", "root_guard", "nav_kind", "_go_root", ".nav(")]
        self.assertEqual(order, sorted(order), "다른 메뉴 질문 → 같은 메뉴 질문 → 같은 메뉴인가 → 첫 화면 → 옮기기 순서다")
        self.assertIn("_show_root_choices", text_of_go)
        self.assertIn("safe_focus=True", text_of_go, "초안 작성의 두 갈래 확인창은 그대로")
        last = go.body[-1]
        self.assertEqual(ast.unparse(last), "self._sync_nav_checks()", "어느 길로 끝나든 선택 표시는 지금 화면과 같다")
        same_branch = [node for node in go.body if isinstance(node, ast.If) and "nav_kind" in ast.unparse(node.test)]
        self.assertEqual(len(same_branch), 1)
        self.assertEqual([ast.unparse(statement) for statement in same_branch[0].body], ["self._go_root(key, force=force)", "self._sync_nav_checks()", "return"])

    def test_escape_asks_the_page_for_one_step_up_only_when_no_dialog_or_drawer_is_open(self):
        escape = self.method(self.tree(QT_DIR / "shell.py"), "AppShell", "escape")
        source = self.code_of(escape)
        self.assertIn("self.drawer.is_open or not self._escape_page()", source)
        self.assertLess(source.index("self.close_dialog()"), source.index("_escape_page"), "대화·확인창이 먼저고 화면의 한 단계 위는 그 다음이다")
        page = self.method(self.tree(QT_DIR / "nav_flow.py"), "NavFlowMixin", "_escape_page")
        page_source = ast.unparse(page)
        self.assertIn("state.posts.open_id is not None", page_source)
        self.assertIn("self.post_close()", page_source)
        self.assertIn("state.blogs.picking", page_source)
        self.assertIn("self.blog_add_close()", page_source)
        self.assertNotIn("Backspace", ast.unparse(self.tree(QT_DIR / "nav_flow.py")), "Backspace 는 입력 칸과 부딪쳐 더하지 않는다")

    def test_the_sidebar_button_never_flips_its_own_check_and_the_posts_builder_adds_the_resume_line(self):
        components = self.tree(QT_DIR / "components.py")
        button_class = [node for node in components.body if isinstance(node, ast.ClassDef) and node.name == "_NavQtButton"]
        self.assertEqual(len(button_class), 1)
        flip = [node for node in button_class[0].body if isinstance(node, ast.FunctionDef) and node.name == "nextCheckState"]
        self.assertEqual(len(flip), 1, "눌림 단추가 누를 때마다 눌림을 뒤집지 않게 한다")
        self.assertEqual([type(node).__name__ for node in flip[0].body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))], ["Pass"])
        nav_button = [node for node in components.body if isinstance(node, ast.FunctionDef) and node.name == "NavButton"][0]
        self.assertIn("_NavQtButton(", ast.unparse(nav_button))
        self.assertIn("setCheckable(True)", ast.unparse(nav_button), "눌림 표시를 그리는 단추라는 점은 그대로다")
        builder = [node for node in self.tree(QT_DIR / "screens.py").body if isinstance(node, ast.FunctionDef) and node.name == "_posts_builder"][0]
        self.assertIn("add_resume_row(shell, posts_screen(shell, shell.state.posts_view()))", ast.unparse(builder))

    def test_every_write_start_the_confirm_dialog_save_uses_reports_its_status(self):
        shell = self.tree(QT_DIR / "shell.py")
        for name in ("seed_save", "seed_create", "blog_save"):
            function = self.method(shell, "AppShell", name)
            self.assertEqual(ast.unparse(function.body[-1]), "return status", f"{name}: `저장` 확인창이 쓰기가 시작됐는지 알아야 한다")


if __name__ == "__main__":
    unittest.main()
