"""공통 이동 규칙(NAV, 결정 D-1050 이후)의 순수 층 시험 — PySide6 없이 돈다(CI 와 같은 조건). 가짜 공급자의 메모리 값만 쓰고 파일·네트워크를 쓰지 않는다.

운영자 실사용 지적(2026-12-02): 사이드바에서 지금 보는 메뉴를 다시 누르면 반응이 없고 선택 표시까지 꺼졌다. 이 시험이 못박는 것:
  1) 메뉴마다 첫 화면 규칙이 하나씩 있다(`nav_root.RESETS` 열쇠 = `app_state.NAV` 열쇠, 같은 순서) — 새 메뉴를 더하고 첫 화면을 안 정하면 빨개진다.
  2) 같은 메뉴를 다시 누르면(`AppState.to_root`) 여덟 메뉴가 각자의 첫 화면으로 돌아간다: 열린 하위 상태(홈 서랍·고른 후보·열린 글·펼친 로그·Seed 서랍·블로그 종류 고르기와 폼·초안)는 닫히고,
     거르기·정렬·알림처럼 사용자가 고른 것은 남는다. `nav` 의 약속(옮겼나 — 같은 메뉴는 False)은 그대로다.
  3) 가면 사라지는 입력(고친 초안·열린 Seed 서랍·열린 블로그 폼)이 있으면 확인 없이는 가지 않고(`root_guard`·`to_root`), 확인창은 세 갈래(저장 / 저장 안 하고 나가기 / 계속 쓰기, 처음 포커스는 계속 쓰기)이며,
     `force`(저장 안 하고 나가기)로 가면 눈앞의 입력만 버린다. 다른 메뉴로 가는 질문(`leave_guard`)은 예전 그대로다(Seed·블로그 입력은 묻지 않는다).
  4) 글 검토를 다른 메뉴로 떠나면 열린 글은 따로 두고(`resume` — 검토 결과·플랫폼 포함) 돌아오면 목록부터 보이며, 목록 위 한 줄(`resume_view`)로 이어서 본다.
  5) (소스) 새 파일은 화면 이동 호출·쓰기 호출이 없고, 셸의 `go`·`escape`·사이드바 단추·글 검토 빌더가 이 규칙을 거친다 — CI 에는 Qt 가 없어 이 읽기가 유일한 방어선이다.
     `go` 에는 그리다 예외가 나도 선택 표시를 지금 화면에 맞추는 덮개가 씌워져 있다(검증 S F5).
  6) (검증 S F1·F2·F3) 이어서 보기가 옛 검토 결과로 막힌 글의 승인을 열지 않는다 — 받아 둔 결과는 그 사이 끝난 쓰기가 하나도 없을 때만(`posts.epoch` 가 같을 때만) 되돌리고, 열린 글이 없을 때 도착한 결과는 받아 두지 않고,
     글 상세를 일부러 닫으면 낡은 한 줄을 거둔다. 시험은 진짜 흐름대로 만든다(검토를 시작하고·떠나고·끝나고·돌아와 누른다 — 검토 결과를 직접 대입하지 않는다).
  7) (검증 S F4) 초안을 만드는 중에 같은 메뉴를 다시 눌러도 만들기를 끊지 않는다(`저장 안 하고 나가기`·다른 메뉴로 가는 길은 예전 그대로).
  8) (검증 Q) 변이가 살아남던 틈을 메운다: 주제 후보 첫 화면이 거르기 넷을 그대로 두고 · 새 Seed 를 버리면 시도·문제 표시도 비우고 · 이어서 보기는 글 번호로 열고 읽을 수 없는 글엔 줄이 없고 일부만 읽힘·오프라인에도 줄이 있고
     읽는 중에 눌러도 따로 둔 글을 버리지 않고 · 다른 글을 일부러 열었다 닫으면 처음 글의 줄도 거두며(참-3) · 확인창 `저장` 의 이어서 할 일은 내 쓰기가 끝난 뒤에야 놓는다(권-4, 소스 읽기 — CI 에는 Qt 가 없다).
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
from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import app_state, backups, candidate_rules as crules, drafts, nav_root, nav_text, post_fake, services, text  # noqa: E402
from chanceblog_desktop.ui.core.pages import PagesOutcome  # noqa: E402
from chanceblog_desktop.ui.core.posts import PAGES, ReviewReport  # noqa: E402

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


RAW_A = {"category": "생활", "lang": "ko", "image_url": "https://example.com/a.png", "tags": "절약, 습관", "description": "에너지 절약 팁을 모았어요"}
RAW_B = {**RAW_A, "description": "이 방법으로 당뇨가 완치됩니다"}                                # 건강 효과 단정 — 검토는 끝나지만 승인은 막힌다


def start_review(state, raw):
    """Pages 검토를 시작한다(쓰기 — 가짜 공급자의 메모리) → (작업, 결과 칸). 결과를 컨트롤러에 넘기는 일(화면이 하던 일)은 `finish` 가 한다 — 떠난 사이에 끝나게 하려고 둘로 가른다."""
    results = {}
    status, job = state.posts.start_review(PAGES, raw, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    assert status == "started", status
    return job, results


def finish(state, job, results):
    """돌던 쓰기가 끝나기를 기다려 결과를 컨트롤러에 넘긴다(화면이 `_show_posts_written` 에서 하는 일)."""
    job.join(10)
    assert "ok" in results, results
    return state.posts.apply_write_ok(results["ok"])


def review_now(state, raw):
    return finish(state, *start_review(state, raw))


def press_resume(state):
    """목록 위 `이어서 보기` 를 눌러 글을 읽는 데까지(읽기) 마친다 → 상태."""
    results = {}
    status, job = state.resume_open(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    if job is not None:
        job.join(10)
        state.posts.apply_detail(results["ok"])
    return status


BACKUP_NAME = backups.sample_rows()[0].name                                      # 가짜 공급자의 첫 백업 — 복원할 수 있는 줄


def run_backup(state, starter):
    """설정의 백업 쓰기 하나(`starter` 는 컨트롤러의 `start_create`·`start_restore`·`start_revert` 를 부르는 함수)를 진짜 작업 스레드에서 돌려 끝난 결과를 컨트롤러에 넘긴다(화면이 시그널로 하는 일) → `("ok", 결과)` 또는 `("err", 실패)`."""
    results = []
    status, job = starter(on_done=lambda result, _payload: results.append(("ok", result)), on_error=lambda failure, _payload: results.append(("err", failure)))
    assert status == "started", status
    job.join(10)
    kind, value = results[0]
    (state.backups.apply_write_ok if kind == "ok" else state.backups.apply_write_failed)(value)
    return kind, value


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

    def test_topics_keeps_all_four_filter_chips_and_the_search_when_it_goes_to_the_first_screen(self):
        """검증 Q 권-1(C1) — 위 시험은 찾기와 더 보기만 본다. 거르기 넷(채널·상태·구간·묶음)도 사용자가 고른 것이라 첫 화면으로 가도 그대로여야 한다."""
        state = loaded_state()
        at(state, "topics")
        candidates = state.candidates
        done = [candidates.set_status(next(key for key in crules.STATUS_KEYS if key != "all")), candidates.set_band(crules.BAND_KEYS[0])]
        channels = [item.key for item in candidates._channels_shown()]
        if channels:
            done.append(candidates.set_channel(channels[0]))
        clusters = [key for key in crules.cluster_keys(candidates.rows()) if key != "all"]
        if clusters:
            done.append(candidates.set_cluster(clusters[0]))
        self.assertTrue(all(done), done)
        candidates.set_query("검색어")
        candidates.select(candidates.rows()[0].candidate.candidate_id)
        before = (candidates.channel, candidates.status, candidates.band, candidates.cluster, candidates.query)
        self.assertNotEqual(before[:3], ("all", "all", "all"), "거르기를 실제로 바꿔 둔 뒤여야 시험이 의미가 있다")
        self.assertTrue(state.to_root("topics"))
        self.assertEqual((candidates.channel, candidates.status, candidates.band, candidates.cluster, candidates.query), before, "거르기 넷과 찾기는 사용자가 고른 것이라 그대로여야 한다")
        self.assertIsNone(candidates.selected)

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

    def test_discarding_a_new_seed_form_also_clears_the_attempt_and_problem_marks(self):
        """검증 Q 권-1(C4) — 위 시험은 입력값이 비는 것만 본다. 저장을 시도했던 표시(만진 칸·시도·칸별 문제)도 함께 비워져야 다음에 새 Seed 를 열 때 지난 시도의 오류가 되살아나지 않는다."""
        state = loaded_state()
        at(state, "seed")
        seeds = state.seeds
        seeds.open_new()
        seeds.edit("keyword", "새 낱말")
        status, _problems = seeds.start_create()
        self.assertEqual(status, "invalid", "필수 칸이 비어 있어 등록은 시작되지 않고 시도 표시가 남는다")
        seeds.new_problems = {"keyword": "시험용 문제"}                    # 서비스가 거절했을 때 남는 칸별 문제(실제로는 쓰기 실패 뒤에 채워진다) — 버릴 때 함께 비워져야 한다
        self.assertTrue(seeds.new_submitted and seeds.new_touched and seeds.new_problems, (seeds.new_submitted, seeds.new_touched, seeds.new_problems))
        self.assertTrue(state.to_root("seed", force=True))
        self.assertEqual((seeds.drawer, seeds.new_values, seeds.new_touched, seeds.new_submitted, seeds.new_problems), (None, None, set(), False, {}), "버렸으면 다음에 새 Seed 를 열 때 지난 시도의 오류 표시가 되살아나면 안 된다")
        seeds.open_new()
        self.assertEqual((seeds.new_submitted, seeds.new_touched, seeds.new_problems), (False, set(), {}))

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

    def blog_save_in_the_gap(self, conflict=False):
        """블로그 저장을 시작해 작업은 끝났지만 결과는 아직 화면 상태에 넣지 않은 틈(화면 슬롯이 돌기 전)을 만든다 → (화면 상태, 결과 칸)."""
        state = loaded_state()
        at(state, "blogs")
        state.blogs.edit("intro", "저장 전 소개")
        if conflict:
            state.blogs.provider.revision += 1                               # 다른 곳에서 먼저 바뀐 것처럼 — 저장이 거절된다
        results = {}
        status, job = state.blogs.start_save(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        job.join(10)
        self.assertEqual((state.blogs.busy, state.blogs.pending is not None), (False, True), "작업은 끝났고 결과는 아직 화면 상태에 없다")
        return state, results

    def test_the_gap_after_a_blog_save_ended_and_before_its_result_is_applied_counts_as_still_saving(self):
        """검증 S F15 — 그 틈에 같은 메뉴를 다시 누르면 입력이 남은 것으로 보여 확인창이 떴고, 결과가 들어와도(저장했어요) 열린 확인창이 '저장하지 않은 블로그 정보가 있어요' 로 남았다(입력 손실은 없었다).
        틈은 쓰는 중과 같게 본다 — 묻지도 가지도 않고, 결과가 들어온 뒤에는 버릴 입력이 없으니 묻지 않고 간다."""
        state, results = self.blog_save_in_the_gap()
        self.assertTrue(state.blogs.is_dirty("naver_a"), "결과가 아직 안 들어와 입력은 저장 전 모습이다")
        self.assertFalse(state.blogs.surface_unsaved())
        self.assertIsNone(state.root_guard("blogs"), "틈에는 확인창이 없다")
        self.assertFalse(state.blogs.to_root(), "결과가 들어오기를 기다린다 — 폼을 건드리지 않는다")
        state.to_root("blogs")                                               # 화면 틀이 부르는 길도 같다
        self.assertTrue(state.blogs.is_dirty("naver_a"), "입력도 그대로다")
        state.blogs.apply_write_ok(results["ok"])                            # 화면 슬롯이 결과를 넣었다
        self.assertEqual((state.blogs.pending, state.blogs.notice[0], state.blogs.has_unsaved()), (None, "ok", False))
        self.assertIsNone(state.root_guard("blogs"), "저장됐으니 버릴 입력이 없다")
        self.assertTrue(state.to_root("blogs"))

    def test_when_the_blog_save_in_the_gap_fails_the_input_is_still_there_and_the_confirm_comes_back_with_a_true_sentence(self):
        state, results = self.blog_save_in_the_gap(conflict=True)
        self.assertIsNone(state.root_guard("blogs"), "틈에는 확인창이 없다")
        self.assertFalse(state.blogs.to_root())
        state.to_root("blogs")
        self.assertTrue(state.blogs.is_dirty("naver_a"), "틈에 눌러도 입력은 그대로다")
        state.blogs.apply_write_failed(results["failed"])                    # 저장이 거절됐다 — 입력은 그대로 남는다
        self.assertEqual((state.blogs.pending, state.blogs.has_unsaved(), state.blogs.surface_unsaved()), (None, True, True))
        dialog = state.root_guard("blogs")
        self.assertIsNotNone(dialog, "이제는 정말 저장하지 못한 입력이 있다 — 다시 누르면 묻는다")
        self.assertEqual(dialog["title"], T["navroot_blogs_title"])
        self.assertFalse(state.to_root("blogs"))
        self.assertTrue(state.blogs.is_dirty("naver_a"), "입력은 그대로다")

    def test_the_same_gap_after_a_seed_save_ended_counts_as_still_saving_and_the_input_is_never_lost(self):
        state = loaded_state()
        at(state, "seed")
        state.seeds.open_detail("EX001")
        state.seeds.edit("reason", "고친 이유")
        results = {}
        status, job = state.seeds.start_save(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        job.join(10)
        self.assertEqual((state.seeds.busy, state.seeds.pending is not None), (False, True), "작업은 끝났고 결과는 아직 화면 상태에 없다")
        self.assertTrue(state.seeds.is_dirty("EX001"))
        self.assertFalse(state.seeds.surface_unsaved())
        self.assertIsNone(state.root_guard("seed"), "틈에는 확인창이 없다")
        state.seeds.apply_write_ok(results["ok"])                            # 화면 슬롯이 결과를 넣었다
        self.assertEqual((state.seeds.pending, state.seeds.has_unsaved()), (None, False), "저장됐다")
        self.assertIsNone(state.root_guard("seed"), "버릴 입력이 없다")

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
        source = "".join(path.read_text(encoding="utf-8") for path in (UI_DIR / "core" / "nav_root.py", UI_DIR / "core" / "posts_view.py", QT_DIR / "nav_flow.py", QT_DIR / "nav_parts.py"))      # `navroot_review_away` 는 글 검토 컨트롤러가 쓴다(검증 S F2)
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
        self.assertEqual(state.resume, nav_root.ResumePost(project_id, "naver_a", review, state.posts.epoch))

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

    def test_the_resume_press_opens_the_parked_post_by_its_number_even_when_two_posts_share_a_title(self):
        """검증 Q 권-1(C3) — 이어서 보기가 글 번호가 아니라 제목으로 글을 찾으면 같은 제목의 다른 글이 열린다."""
        provider = post_fake.FakePostsProvider("empty")
        ids = [provider.add_post("같은 제목", post_fake.sample_text()), provider.add_post("같은 제목", post_fake.sample_text())]
        self.assertEqual(len(set(ids)), 2)
        for parked in ids:
            with self.subTest(parked=parked):
                state = loaded_state(posts=provider)
                at(state, "posts")
                self.assertEqual(open_post(state.posts, parked), "ok")
                state.nav("home")
                state.nav("posts")
                self.assertEqual(state.resume_view()["id"], parked)
                results = {}
                status, job = state.resume_open(on_done=lambda result, _payload: results.setdefault("ok", result))
                self.assertEqual(status, "started")
                job.join(10)
                self.assertEqual(state.posts.open_id, parked, "따로 둔 글 번호로 열어야 한다 — 같은 제목의 다른 글이 열리면 안 된다")
                self.assertTrue(state.posts.apply_detail(results["ok"]))
                self.assertEqual(state.posts.detail.project_id, parked)

    def test_no_resume_line_for_a_post_whose_row_became_unreadable(self):
        """검증 Q 권-1(C5) — 읽을 수 없는 글(줄에 오류가 있다)은 열 수 없으니 이어서 보기 줄도 없다."""
        state = loaded_state(posts=post_fake.FakePostsProvider("partial"))
        at(state, "posts")
        self.assertEqual(state.posts.state, "partial")
        self.assertTrue(state.posts.row("exmbroken").error)
        state.resume = nav_root.ResumePost("exmbroken", "github_pages", None)
        self.assertIsNone(state.resume_view(), "읽을 수 없는 글은 열 수 없으니 이어서 보기 줄도 없다")

    def test_the_resume_line_still_shows_when_the_list_is_only_partly_read_or_offline(self):
        """검증 Q 권-1(C6) — 읽을 수 있는 글이 있는 목록이면 일부만 읽혔거나(partial) 오프라인이어도 줄이 있다(둘 다 `LIST_STATES_WITH_ROWS` 에 든다)."""
        for scenario in ("partial", "offline"):
            with self.subTest(scenario=scenario):
                state = loaded_state(posts=post_fake.FakePostsProvider(scenario))
                at(state, "posts")
                self.assertEqual(state.posts.state, scenario)
                project_id = next(row.project_id for row in state.posts.data.rows if not row.error)
                self.assertEqual(open_post(state.posts, project_id), "ok")
                state.nav("home")
                state.nav("posts")
                line = state.resume_view()
                self.assertIsNotNone(line, "읽을 수 있는 글이 있는 목록이면 상태가 일부만 읽힘·오프라인이어도 줄이 있다")
                self.assertEqual(line["id"], project_id)

    def test_a_resume_press_while_another_post_is_being_read_keeps_the_parked_post_for_the_next_try(self):
        """검증 Q 권-1(C13) — 읽는 중(busy)이라 못 연 것이지 글이 사라진 것이 아니다. 따로 둔 글을 버리면 줄이 말없이 사라진다."""
        provider = post_fake.FakePostsProvider("normal")
        state = loaded_state(posts=provider)
        at(state, "posts")
        first, second = (row.project_id for row in state.posts.data.rows[:2])
        self.assertEqual(open_post(state.posts, first), "ok")
        state.nav("home")
        state.nav("posts")
        parked = state.resume
        self.assertIsNotNone(parked)
        provider.delay = 1.5
        status, job = state.posts.start_open(second)                         # 다른 글을 읽는 중이다
        self.assertEqual(status, "started")
        self.assertEqual(state.resume_open(), ("busy", None))
        self.assertIs(state.resume, parked, "읽는 중이라 못 연 것이다 — 따로 둔 글은 그대로여야 한다")
        job.join(10)

    def test_opening_another_post_yourself_and_coming_back_to_the_list_takes_the_first_posts_line_away_too(self):
        """검증 Q 참-3 — 마지막으로 보던 글을 '이어서 보기' 로 되돌아가는 길이 아니라 목록 줄로 다른 글을 일부러 열었다 닫으면, 처음 따로 둔 글의 줄도 거둔다(어느 글이든 상세를 일부러 닫으면 낡은 한 줄을 거둔다 — D-1054 ④).
        목록만 보고 떠난 것(열린 글이 없다)은 먼저 따로 둔 글이 그대로다(바로 위 시험)."""
        state = self.posts_state()
        first, second = (row.project_id for row in state.posts.data.rows[:2])
        self.assertEqual(open_post(state.posts, first), "ok")
        state.nav("home")
        state.nav("posts")
        self.assertEqual(state.resume_view()["id"], first, "돌아오면 첫 글의 줄이 있다")
        self.assertEqual(open_post(state.posts, second), "ok")               # 줄을 누르지 않고 목록 줄로 다른 글을 일부러 연다
        self.assertIsNone(state.resume_view(), "상세가 열려 있는 동안은 목록 위 줄이 없다")
        self.assertEqual(state.posts.close_post(), second)                   # `목록으로` 단추와 Esc 가 부르는 같은 길
        self.assertEqual((state.resume, state.resume_view()), (None, None), "일부러 다른 글을 열었다 닫았다 — 처음 글의 줄도 더 이상 없다")
        state.nav("home")
        state.nav("posts")
        self.assertIsNone(state.resume_view(), "목록만 보고 떠나도 되살아나지 않는다")

    def test_other_menus_never_park_anything(self):
        state = loaded_state()
        for key in ("topics", "drafts", "history", "seed", "blogs", "settings", "home"):
            at(state, key)
        self.assertIsNone(state.resume)


class ResumeStaleTest(unittest.TestCase):
    """검증 S F1(필수) — `이어서 보기` 가 옛 검토 결과를 되살려 막힌 글을 승인하게 두지 않는다. 받아 둔 결과는 **그 사이 끝난 쓰기가 하나도 없을 때만**(세대 번호 `posts.epoch` 가 같을 때만) 되돌리고,
    열린 글이 없을 때 도착한 결과는 받아 두지 않으며(F2), 글 상세를 일부러 닫으면 낡은 한 줄을 거둔다. 시험은 진짜 흐름대로 만든다 — 검토를 시작하고, 떠나고, 끝나고, 돌아와 누른다(검토 결과를 직접 대입하지 않는다: F3)."""

    def setUp(self):
        self.provider = post_fake.FakePostsProvider()
        self.fresh()

    def fresh(self):
        self.state = loaded_state(posts=self.provider, backups=backups.FakeBackupsProvider("interrupted"))      # 설정의 백업 컨트롤러가 있고 멈춘 복원 장면이라 복원도 되돌리기도 할 수 있다
        at(self.state, "posts")
        self.pid = first_post_id(self.state)
        self.assertEqual(open_post(self.state.posts, self.pid), "ok")

    def approvable(self):
        return self.state.posts.approval()[0]

    def away_and_back(self):
        self.assertTrue(self.state.nav("home"))
        at(self.state, "posts")

    def test_a_review_that_ends_while_you_are_away_never_lets_the_old_result_come_back(self):
        """R3 — 다시 검토(B, 건강 효과 단정)가 도는 중에 떠났다 오면 옛 결과(A)가 B 를 덮어 막힌 글을 승인할 수 있었다."""
        review_now(self.state, RAW_A)
        self.assertTrue(self.approvable(), "처음 검토(A)는 승인할 수 있다")
        self.provider.delay = 0.4
        job, results = start_review(self.state, RAW_B)                      # 다시 검토(B)가 도는 중에
        self.assertTrue(self.state.nav("home"))                             # 떠난다 — 열린 글(과 그때의 결과 A)은 따로 두고 상세는 닫힌다
        self.assertEqual((self.state.posts.open_id, self.state.resume.project_id), (None, self.pid))
        finish(self.state, job, results)                                    # 떠난 사이 B 가 끝난다
        self.provider.delay = 0.0
        posts = self.state.posts
        self.assertIsNone(posts.review, "열린 글이 없을 때 도착한 결과는 받아 두지 않는다")
        self.assertEqual(posts.notice, ("info", T["navroot_review_away"]), "결과를 볼 수 없는데 '결과를 읽은 뒤 승인할 수 있어요' 라고 하지 않는다")
        at(self.state, "posts")
        self.assertIsNotNone(self.state.resume_view())
        self.assertEqual(press_resume(self.state), "started")
        self.assertEqual((posts.open_id, posts.review), (self.pid, None), "옛 결과(A)로 막힌 검토(B)를 덮지 않는다")
        self.assertFalse(self.approvable(), "다시 검토해야 승인할 수 있다")
        self.assertIsNone(posts.approve_dialog(), "승인 확인창도 뜨지 않는다")
        self.assertEqual(posts.start_approve()[0], "refused")
        self.assertEqual(posts.notice, ("info", T["navroot_resume_changed"]), "왜 결과를 가져오지 않았는지 한 줄로 말한다")
        self.assertNotEqual(self.provider.projects[self.pid].variants[PAGES].status, st.APPROVED)

    def test_a_result_that_arrives_when_its_post_is_not_open_is_dropped_and_the_note_does_not_lie(self):
        """F2 — 보던 글을 떠난 사이(메뉴를 떠남·목록으로 옴·다른 글을 엶) 검사가 끝나면 결과를 받아 두지 않고, '검사를 마쳤어요. 결과를 읽은 뒤 승인할 수 있어요' 라고 하지 않는다."""
        for how in ("menu", "list", "other"):
            with self.subTest(how=how):
                self.fresh()
                other = self.state.posts.data.rows[1].project_id
                job, results = start_review(self.state, RAW_A)
                if how == "menu":
                    self.assertTrue(self.state.nav("home"))
                else:
                    self.state.posts.close_post()
                    if how == "other":
                        self.assertEqual(open_post(self.state.posts, other), "ok")
                posts, before = self.state.posts, self.state.posts.epoch
                finish(self.state, job, results)
                self.assertEqual(posts.epoch, before + 1, "쓰기가 끝났으니 세대 번호는 오른다")
                self.assertIsNone(posts.review)
                self.assertEqual(posts.notice, ("info", T["navroot_review_away"]))
                self.assertNotEqual(posts.notice[1], T["post_done_review"])
                if how == "other":
                    self.assertEqual(posts.open_id, other)
                    self.assertNotEqual(posts.view()["detail"]["review"]["panel"]["result"]["state"], "ready", "다른 글의 화면에 이 글의 결과가 보이지 않는다")

    def test_a_result_for_the_post_that_is_still_open_is_received_and_announced_as_before(self):
        job, results = start_review(self.state, RAW_A)
        finish(self.state, job, results)
        posts = self.state.posts
        self.assertEqual((posts.review.project_id, posts.notice), (self.pid, ("ok", T["post_done_review"])))
        self.assertTrue(self.approvable())

    def test_the_line_is_gone_once_you_open_and_close_the_post_yourself(self):
        """R9 — 줄을 누르지 않고 목록 줄로 그 글을 그냥 열어 새로 검토(B, 막힘)한 뒤 `목록으로`(또는 Esc — 같은 길)로 오면 낡은 한 줄이 다시 보이고 누르면 A 가 되살아났다."""
        review_now(self.state, RAW_A)
        self.away_and_back()
        old_note = self.state.resume
        self.assertIsNotNone(self.state.resume_view(), "떠났다 오면 한 줄이 있다")
        self.assertEqual(open_post(self.state.posts, self.pid), "ok")        # 줄을 누르지 않고 목록 줄로 그 글을 그냥 연다
        review_now(self.state, RAW_B)                                        # 새 검토 — 막힘
        self.assertFalse(self.approvable())
        self.state.posts.close_post()                                        # `목록으로` 단추와 Esc 가 부르는 같은 길
        self.assertIsNone(self.state.resume, "일부러 열고 닫았다 — 낡은 한 줄이 다시 보이지 않는다")
        self.assertIsNone(self.state.resume_view())
        self.state.resume = old_note                                         # 줄이 어떻게든 남아 있어도 옛 결과는 되살아나지 않는다(세대 번호가 막는다)
        self.assertIsNotNone(self.state.resume_view())
        self.assertEqual(press_resume(self.state), "started")
        self.assertIsNone(self.state.posts.review)
        self.assertFalse(self.approvable())

    def test_a_pages_write_that_ends_while_you_are_away_also_keeps_the_old_result_from_coming_back(self):
        review_now(self.state, RAW_A)
        self.away_and_back()
        before = self.state.posts.epoch
        self.state.pages.posts_changed()                                     # 'GitHub 에 글 올리기' 쓰기가 끝났을 때 `AppState` 가 이어 둔 길
        self.assertEqual(self.state.posts.epoch, before + 1)
        self.assertEqual(press_resume(self.state), "started")
        self.assertIsNone(self.state.posts.review)
        self.assertFalse(self.approvable())
        self.assertEqual(self.state.posts.notice, ("info", T["navroot_resume_changed"]))

    def test_the_write_counter_rises_with_every_finished_write_and_never_with_a_read(self):
        """이 세대 번호의 뜻 — 모든 쓰기 끝남(성공·실패·예상 못한 오류)과 Pages 쓰기 끝남에 오르고 읽기(목록·글 읽기)에는 오르지 않는다. 새로 더하는 쓰기(글 고치기 저장 포함)도 끝날 때 같은 번호를 올려야 한다 — 이 시험이 그 약속을 못박는다."""
        posts = self.state.posts
        start = posts.epoch
        listed = {}
        posts.start_load(on_done=lambda result, _payload: listed.setdefault("ok", result)).join(10)
        self.assertTrue(posts.apply_loaded(listed["ok"]))
        detail = {}
        posts.reload_detail(on_done=lambda result, _payload: detail.setdefault("ok", result)).join(10)
        self.assertTrue(posts.apply_detail(detail["ok"]))
        self.assertEqual(posts.epoch, start, "읽기에는 오르지 않는다")
        review_now(self.state, RAW_A)
        self.assertEqual(posts.epoch, start + 1, "쓰기 성공")
        posts.apply_write_failed(None)
        self.assertEqual(posts.epoch, start + 2, "쓰기 실패")
        posts.apply_write_unexpected(RuntimeError("예상 못한 오류"))
        self.assertEqual(posts.epoch, start + 3, "화면 슬롯의 예상 못한 오류")
        self.state.pages.posts_changed()
        self.assertEqual(posts.epoch, start + 4, "Pages 쓰기 끝남")
        controller = self.state.backups
        controller.apply_loaded(controller.provider.load_backups(SAFE, NEVER))
        self.assertEqual(run_backup(self.state, controller.start_create)[0], "ok")
        self.assertEqual(posts.epoch, start + 4, "지금 백업(만들기)은 글 보관함을 바꾸지 않는다 — 읽기처럼 오르지 않는다")
        self.assertEqual(run_backup(self.state, lambda **callbacks: controller.start_revert(confirmed=True, **callbacks))[0], "ok")
        self.assertEqual(posts.epoch, start + 5, "멈춘 복원 되돌리기 끝남(고침 라운드 2 — 백업 복원은 이 앱 안의 쓰기다)")
        self.assertEqual(run_backup(self.state, lambda **callbacks: controller.start_restore(BACKUP_NAME, confirmed=True, **callbacks))[0], "ok")
        self.assertEqual(posts.epoch, start + 6, "복원 끝남")

    def test_a_restore_or_a_revert_that_ends_while_you_are_away_also_keeps_the_old_result_from_coming_back(self):
        """고침 라운드 2 F13 — 떠난 사이 설정에서 백업을 복원(또는 멈춘 복원을 되돌리기)하면 글 보관함이 통째로 바뀐다. 돌아와 `이어서 보기` 를 눌러도 옛 검토 결과는 되살아나지 않고 승인도 열리지 않는다."""
        for label, start in (("복원", lambda controller, **callbacks: controller.start_restore(BACKUP_NAME, confirmed=True, **callbacks)),
                             ("멈춘 복원 되돌리기", lambda controller, **callbacks: controller.start_revert(confirmed=True, **callbacks))):
            with self.subTest(end=label):
                self.fresh()
                review_now(self.state, RAW_A)
                self.assertTrue(self.approvable(), "처음 검토(A)는 승인할 수 있다")
                self.assertTrue(self.state.nav("home"))                          # 떠난다 — 열린 글과 그때의 결과는 따로 둔다
                controller = self.state.backups
                controller.apply_loaded(controller.provider.load_backups(SAFE, NEVER))
                before = self.state.posts.epoch
                self.assertEqual(run_backup(self.state, lambda **callbacks: start(controller, **callbacks))[0], "ok")
                self.assertEqual(self.state.posts.epoch, before + 1)
                at(self.state, "posts")
                self.assertIsNotNone(self.state.resume_view())
                self.assertEqual(press_resume(self.state), "started")
                posts = self.state.posts
                self.assertIsNone(posts.review, "옛 결과(A)를 되돌리지 않는다")
                self.assertEqual(posts.approval(), (False, "post_res_lost"))
                self.assertIsNone(posts.approve_dialog(), "승인 확인창도 뜨지 않는다")
                self.assertEqual(posts.start_approve()[0], "refused")
                self.assertEqual(posts.notice, ("info", T["navroot_resume_changed"]), "왜 결과를 가져오지 않았는지 한 줄로 말한다")

    def test_a_restore_that_fails_or_stops_also_raises_the_write_counter_but_a_backup_that_fails_does_not(self):
        """복원이 실패·취소·예상 못 한 오류로 끝나도 일부 파일은 이미 바뀌었을 수 있어 세대 번호가 오른다. 지금 백업(만들기)은 어느 길로 끝나도 글 보관함을 바꾸지 않아 오르지 않는다. 연결은 `AppState` 가 한다(Pages 와 같은 모양)."""
        posts, controller = self.state.posts, self.state.backups
        self.assertEqual(controller.posts_changed.__func__, app_state.AppState._posts_epoch_up)
        controller.apply_loaded(controller.provider.load_backups(SAFE, NEVER))
        controller.provider.restore_failure = "restore"
        start = posts.epoch
        kind, failure = run_backup(self.state, lambda **callbacks: controller.start_restore(BACKUP_NAME, confirmed=True, **callbacks))
        self.assertEqual((kind, failure.kind), ("err", "restore"))
        self.assertEqual(posts.epoch, start + 1, "복원 실패")
        controller.pending = {"kind": "restore", "name": BACKUP_NAME}
        controller.apply_write_failed(None)                                      # 취소 — 셸이 `_show_backups_write_failed(None)` 로 넘기는 길
        self.assertEqual(posts.epoch, start + 2, "복원 취소")
        controller.pending = {"kind": "restore", "name": BACKUP_NAME}
        controller.apply_unexpected(RuntimeError("예상 못 한 오류"))
        self.assertEqual(posts.epoch, start + 3, "복원 슬롯의 예상 못 한 오류")
        for label, end in (("만들기 실패·취소", lambda: controller.apply_write_failed(None)), ("만들기 슬롯의 예상 못 한 오류", lambda: controller.apply_unexpected(RuntimeError("예상 못 한 오류")))):
            controller.pending = {"kind": "create", "name": ""}
            end()
            self.assertEqual(posts.epoch, start + 3, label)

    def test_every_way_a_pages_write_can_end_raises_the_write_counter_by_one(self):
        """Q F13 — 'GitHub 에 글 올리기'(Pages) 쓰기가 성공·실패·취소·예상 못 한 오류 어느 길로 끝나도 세대 번호가 하나 오른다(`PagesController._finish()` 한 곳이 네 길을 지나며 `AppState` 가 이어 둔 후크를 부른다).
        앞의 시험은 후크를 직접 불렀다 — 이 시험은 컨트롤러의 끝내는 길을 지난다."""
        pages = self.state.pages
        ends = (("성공", lambda: pages.apply_write_ok(PagesOutcome("access_ok"))), ("실패", lambda: pages.apply_write_failed(None)),
                ("취소", pages.apply_write_cancelled), ("예상 못 한 오류", lambda: pages.apply_write_unexpected(RuntimeError("예상 못 한 오류"))))
        for label, end in ends:
            with self.subTest(end=label):
                pages.pending = {"kind": "connect"}                              # 쓰기가 도는 중이었다
                before = self.state.posts.epoch
                end()
                self.assertEqual(self.state.posts.epoch, before + 1)

    def test_the_comeback_with_no_write_in_between_still_brings_the_result_back_even_after_reads(self):
        """R1 — 의도한 이어 보기는 그대로다: 그 사이 쓰기가 없으면(읽기뿐) 받아 둔 결과가 그대로 돌아와 승인할 수 있다."""
        review_now(self.state, RAW_A)
        review = self.state.posts.review
        self.away_and_back()
        listed = {}
        self.state.posts.start_load(on_done=lambda result, _payload: listed.setdefault("ok", result)).join(10)      # 글 검토 화면을 열 때 화면이 하는 읽기
        self.assertTrue(self.state.posts.apply_loaded(listed["ok"]))
        self.assertEqual(press_resume(self.state), "started")
        posts = self.state.posts
        self.assertIs(posts.review, review)
        self.assertTrue(self.approvable())
        self.assertIsNone(posts.notice, "되돌렸으니 덧붙일 안내가 없다")

    def test_the_one_line_note_is_only_for_a_result_that_could_not_be_brought_back(self):
        self.away_and_back()                                                 # 검토 전에 떠났다 — 되돌릴 결과가 없었다
        self.state.pages.posts_changed()
        self.assertEqual(press_resume(self.state), "started")
        self.assertIsNone(self.state.posts.notice, "되돌릴 결과가 없었으면 쓰기가 끝났어도 덧붙일 말이 없다")

    def test_parking_remembers_the_write_counter_it_happened_at(self):
        review_now(self.state, RAW_A)
        epoch = self.state.posts.epoch
        self.assertGreater(epoch, 0)
        self.assertTrue(self.state.nav("home"))
        self.assertEqual(self.state.resume.epoch, epoch)


class DraftMakingTest(unittest.TestCase):
    """검증 S F4 — 초안을 **만드는 중**에 같은 메뉴를 다시 눌러도 만들기를 끊지 않는다(기준 나무는 재클릭이 무반응이라 만들기가 이어졌다). 다른 메뉴로 가는 길과 `저장 안 하고 나가기` 는 예전 그대로다."""

    def making(self, delay=0.5, again=False):
        provider = drafts.FakeDraftsProvider(lambda: CATALOG, delay=0.0)
        state = loaded_state(drafts=provider)
        at(state, "drafts")
        state.drafts.open_target(target_of(GENERIC))
        if again:
            self.assertEqual(drive_draft(state.drafts), "started")           # 처음 초안은 이미 있다 — 다시 만드는 중을 만든다
        provider.delay = delay
        results = {}
        status, job = state.drafts.start_make(on_done=lambda result, _payload: results.setdefault("ok", result))
        self.assertEqual(status, "started")
        return state, job, results

    def test_pressing_the_drafts_menu_again_while_the_draft_is_being_made_changes_nothing(self):
        state, job, results = self.making()
        self.assertEqual((state.drafts.state, state.drafts.busy), ("loading", True))
        self.assertIsNone(state.root_guard("drafts"))
        self.assertFalse(state.to_root("drafts"), "만드는 중에는 첫 화면으로 가지 않는다")
        self.assertEqual((state.drafts.state, state.drafts.busy, state.drafts.target is not None), ("loading", True, True), "만들기가 이어진다")
        job.join(10)                                                         # 일은 끝났지만 화면이 결과를 아직 받기 전 — 이때 눌러도 결과가 버려지지 않는다
        self.assertFalse(state.drafts.busy)
        self.assertFalse(state.to_root("drafts"), "결과를 받기 전에도 끊지 않는다")
        self.assertTrue(state.drafts.apply_made(results["ok"]))
        self.assertEqual(state.drafts.state, "normal", "끊기지 않고 끝났다")
        self.assertTrue(state.to_root("drafts"), "다 만든 뒤에는 첫 화면으로 간다")

    def test_the_same_goes_for_making_it_again(self):
        state, job, results = self.making(again=True)
        self.assertTrue(state.drafts.busy and state.drafts.result is not None)
        self.assertFalse(state.to_root("drafts"))
        job.join(10)
        self.assertTrue(state.drafts.apply_made(results["ok"]))

    def test_only_the_press_of_the_same_menu_is_ignored_the_other_ways_out_stay_as_they_were(self):
        state, job, _results = self.making()
        self.assertTrue(state.to_root("drafts", force=True), "`저장 안 하고 나가기` 를 고른 사람의 뜻은 그대로 따른다")
        self.assertEqual(state.drafts.state, "empty")
        job.join(10)
        state, job, _results = self.making()
        self.assertTrue(state.nav("topics"), "다른 메뉴로 가는 길은 예전 그대로다 — 만들기를 끊고 간다")
        job.join(10)
        self.assertEqual(state.drafts.state, "empty")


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
        shell_tree = self.tree(QT_DIR / "shell.py")
        go = self.method(shell_tree, "AppShell", "go")
        self.assertEqual([ast.unparse(item) for item in go.decorator_list], ["_marks_follow_screen"], "그리다 예외가 나도 선택 표시를 지금 화면에 맞추는 덮개가 `go` 에 씌워져 있다(검증 S F5)")
        cover = [node for node in shell_tree.body if isinstance(node, ast.FunctionDef) and node.name == "_marks_follow_screen"]
        self.assertEqual(len(cover), 1)
        tries = [node for node in ast.walk(cover[0]) if isinstance(node, ast.Try)]
        self.assertEqual(len(tries), 1)
        self.assertEqual(([ast.unparse(node) for node in tries[0].finalbody], tries[0].handlers), (["self._sync_nav_checks()"], []), "끝에서 늘 선택 표시를 맞추고 예외는 삼키지 않는다")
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

    def test_the_dialog_save_follow_up_lets_go_only_after_its_own_write_is_done(self):
        """검증 Q 권-4 — Seed·블로그 쓰기 다리는 같은 끝 신호 함수에 걸려 있다. 다른 다리의 신호가 먼저 와도 내 쓰기가 아직 돌고 있으면 이어서 할 일을 쥔 채 기다려야 한다(쓰는 중에는 `surface_unsaved` 가 False 라 그 가드는 막지 못한다).
        CI 에는 Qt 가 없어 실행 시험(`test_ui_qt_nav` 의 권-4 시험)은 건너뛰어진다 — 이 읽기가 CI 의 방어선이다."""
        nav_flow = self.tree(QT_DIR / "nav_flow.py")
        connected = ast.unparse(self.method(nav_flow, "NavFlowMixin", "_init_nav"))
        self.assertIn("self.seeds_write_bridge", connected)
        self.assertIn("self.blogs_write_bridge", connected)                   # 두 쓰기 다리가 모두 같은 끝 신호 함수로 들어온다 — 그래서 아래 기다림이 필요하다
        source = self.code_of(self.method(nav_flow, "NavFlowMixin", "_nav_continue"))
        self.assertIn("self.state.seeds", source)
        self.assertIn("self.state.blogs", source)
        self.assertIn(".busy", source, "대기 중인 쓰기의 컨트롤러가 아직 쓰는 중이면 돌아간다")
        self.assertLess(source.index(".busy"), source.index("self._nav_after = None"), "쓰는 중이면 이어서 할 일을 비우기 전에 돌아가야 한다(비운 뒤에는 끝 신호가 와도 이을 것이 없다)")
        self.assertLess(source.index("self._nav_after = None"), source.index("then()"), "이어서 할 일은 부르기 전에 비운다(두 번 불리지 않는다)")


if __name__ == "__main__":
    unittest.main()
