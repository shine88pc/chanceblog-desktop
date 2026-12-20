"""공통 이동 규칙(NAV, 결정 D-1050 이후)의 PySide6 시험 — 창을 화면에 띄우지 않는다(offscreen). **PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 순수 규칙은 `test_ui_nav_core`).
가짜 공급자의 메모리 값만 쓰고 사용자의 클립보드·데이터 폴더·설정 파일·네트워크는 건드리지 않는다.

운영자 실사용 지적(2026-12-02): '작성 중 동일한 사이드 메뉴를 클릭하면 반응이 없이 현 화면 유지가 되고, 목록으로 버튼만이 첫 화면으로 가는 통로다' — 점검에서 여덟 메뉴 모두 같았고 사이드바 선택 표시까지 꺼졌다.
이 시험이 **실제 화면에서** 못박는 것(모두 켠 세계와 꺼진 세계 둘 다):
  1) 여덟 메뉴를 다시 누르면 각자의 첫 화면으로 간다(화면을 다시 그리고 맨 위로) — 열린 하위 상태(홈 서랍·고른 후보·열린 글·펼친 로그·Seed 서랍·블로그 종류 고르기)가 닫힌다. 선택 표시는 마우스·키보드·여러 번 눌러도 지금 화면 하나에만 켜져 있다.
  2) 가면 사라지는 입력(고친 초안·Seed 서랍·블로그 폼)이 있으면 확인창이 먼저다 — 세 갈래(저장 / 저장 안 하고 나가기 / 계속 쓰기)가 실제로 뜨고 각 갈래가 약속대로 한다(저장은 저장된 뒤에만 첫 화면으로, 실패하면 그 자리).
  3) Esc: 글 상세는 목록으로, 블로그 종류 고르기는 닫기. 대화·서랍·확인창이 열려 있으면 그것이 먼저다. Backspace·Alt+←는 더하지 않았다(입력 칸과 부딪친다).
  4) 글 검토는 돌아오면 목록부터 보이고 방금 보던 글이 있으면 목록 위 `이어서 보기` 한 줄만 있다(누르면 그 상세 — 검토 결과·고른 플랫폼 그대로).
  5) 모든 하위 화면에는 눈에 보이는 돌아갈 길이 있고 입력 칸이 없는 곳은 Esc 로도 간다(점검표).
  6) (검증 S F1·F2·F3) 이어서 보기가 옛 검토 결과로 막힌 글의 승인을 열지 않는다 — 진짜 흐름으로(검토를 시작하고·떠나고·끝나고·돌아와 누른다): 떠난 사이 끝난 검사(R3)·글 상세를 일부러 열고 닫은 뒤(`목록으로` 단추·Esc 키, R9) 모두
     '다시 검토해야 승인' 이고 왜 그런지 한 줄이 보이며, 쓰기가 없었던 평범한 이어서 보기(R1)는 그대로 승인까지 이어진다.
  7) (검증 S F4) 초안을 만드는 중에 같은 메뉴를 다시 눌러도 만들기가 끊기지 않는다.  8) (검증 S F5) 그리다 예외가 나도 사이드바 선택 표시는 지금 화면과 같다.
  9) (검증 Q) 변이가 살아남던 틈을 메운다: Esc 가 가려진 폼의 입력을 비우지 않고(필-1) · `저장` 으로 시작한 쓰기가 끝났을 때 다른 화면에 가 있던 사용자를 끌어오거나 초안을 버리지 않고(필-2) · 다른 쓰기 다리의 끝 신호가 이어서 할 일을 일찍 깨우지 않으며(권-4) ·
     초안을 지운 뒤 저장한 목록을 다시 읽고·이어서 보기 줄이 머리 바로 아래에 놓이고·사라진 글의 줄은 치우고·새 Seed 는 등록으로 저장되며(권-2) · 카드 없는 첫 화면의 Esc 는 아무 일도 안 한다(권-3).
"""
import functools
import importlib.util
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from test_ui_drafts_core import CATALOG, GENERIC, target_of  # noqa: E402
from test_ui_nav_core import MENUS, OPEN_WORLD, world  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import app_state, blogs, clock as clock_rules, drafts, post_fake, seeds, services, text  # noqa: E402
from chanceblog_desktop.ui.core.posts import PAGES, ReviewReport  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QWidget
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import blog_parts, nav_parts
    from chanceblog_desktop.ui.qt import shell as shell_module

import datetime  # noqa: E402

T = text.T
NOW = datetime.datetime(2026, 12, 2, 21, 40, 0)
WORLDS = {"꺼진 세계": (), "켠 세계": OPEN_WORLD}


def both_worlds(test):
    """시험 하나를 스위치가 모두 꺼진 세계와 켠 세계(켜기 묶음 여섯)에서 차례로 돌린다 — 출하 값이 무엇이든 두 장면이 모두 시험된다. 시험이 이미 두 세계를 직접 돌면 `worlds_done` 표시를 달아 겹치지 않게 한다."""
    @functools.wraps(test)
    def run(self):
        for name, switches in WORLDS.items():
            with self.subTest(world=name), world(*switches):
                test(self)
    return run


def in_both_worlds(*classes):
    """클래스의 모든 시험 메서드를 `both_worlds` 로 감싼다(이미 두 세계를 도는 시험은 건너뛴다)."""
    for cls in classes:
        for name in [name for name in dir(cls) if name.startswith("test_")]:
            method = getattr(cls, name)
            if not getattr(method, "worlds_done", False):
                setattr(cls, name, both_worlds(method))
    return classes


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def setUp(self):
        self.errors = []
        self._hook = sys.excepthook
        sys.excepthook = lambda kind, value, trace: self.errors.append(f"{kind.__name__}: {value}")

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def wait_for(self, condition, seconds=10):
        return ui_offscreen.wait_until(self.app, condition, seconds)

    def activate(self, window):
        window.activateWindow()
        ui_offscreen.wait_until(self.app, window.isActiveWindow, 2)

    def make(self, size=(1366, 768), posts=None, seeds_provider=None, blogs_provider=None, drafts_provider=None, start="home", **kwargs):
        window = shell_module.AppShell(services.FakeHomeProvider(), posts=posts if posts is not None else post_fake.FakePostsProvider(), seeds=seeds_provider, blogs=blogs_provider, drafts=drafts_provider,
                                       autoload=False, clock=clock_rules.FixedClock(NOW), clipboard=lambda _t: True, file_picker=lambda parent, title, filters: "C:/예시/내 글.md", **kwargs)
        window.resize(*size)
        window.show()
        self.addCleanup(lambda: (window.state.drafts.leave(), window.close()))                  # 고친 내용이 있으면 닫기가 막히므로 먼저 지운다
        self.settle()
        self.activate(window)
        window.reload()
        self.wait_for(lambda: window.state.list_state != "loading", 10)
        self.idle(window)
        if start != "home":
            self.go(window, start)
        return window

    def idle(self, window, seconds=10):
        state = window.state
        self.wait_for(lambda: not (state.posts.loading or state.posts.busy or state.candidates.loading or state.seeds.loading or state.seeds.busy or state.blogs.loading or state.blogs.busy
                                   or state.history.loading or state.drafts.busy or state.drafts.store_busy or state.runner.running(app_state.CONN_KEY) or state.runner.running(app_state.LOAD_KEY)), seconds)
        self.settle(6)

    def tabs(self, window):
        """지금 화면 위의 메뉴 탭 단추 — 초점 열쇠 `tab:<탭 열쇠>` 로 찾는다(D-1186)."""
        return {button.property("focus_key"): button for button in window.scroll.widget().findChildren(QAbstractButton) if button.property("tab")}

    def by_focus(self, window, key):
        return next(button for button in window.scroll.widget().findChildren(QAbstractButton) if button.property("focus_key") == key)

    def go(self, window, key):
        """그 화면으로 실제 단추를 눌러 가고 읽기가 끝나기를 기다린다 — 메뉴 열쇠·화면 열쇠 둘 다 받는다(D-1186).
        사이드바에는 일상 메뉴 넷만 있다: 홈·주제 후보·글 검토는 오늘 할 일의 탭(홈은 그 메뉴의 첫 화면), 초안 작성은 글쓰기, 발행 기록은 발행 기록, 설정은 설정,
        관심 주제(seed)·블로그 관리(blogs)는 설정 화면의 고급 탭 → 열기 단추로 간다."""
        screen = app_state.screen_for(key)
        menu = app_state.menu_for_screen(screen)
        if screen == "settings":
            window.nav_buttons["settings"].click()
        elif screen in ("topics", "posts"):
            if app_state.menu_for_screen(window.state.page) != "today":          # 다른 메뉴에 있으면 오늘 할 일의 단계 탭이 보이도록 먼저 옮긴다
                window.nav_buttons["today"].click()
                self.settle(4)
            self.tabs(window)["tab:" + screen].click()
        elif screen == "home":
            if app_state.menu_for_screen(window.state.page) == "today" and window.state.page != "home":
                self.tabs(window)["tab:home"].click()                            # 오늘 할 일의 다른 탭에 있으면 홈 탭으로
            else:
                window.nav_buttons["today"].click()
        elif screen in ("seed", "blogs"):
            window.nav_buttons["settings"].click()
            self.idle(window)
            if window.state.page == "settings" and window.state.settings_tab != "advanced":
                self.tabs(window)["tab:advanced"].click()
                self.settle(4)
            self.by_focus(window, "settings-adv-" + screen).click()
        else:                                                                     # 글쓰기(초안 작성)·발행 기록
            window.nav_buttons[menu].click()
        self.idle(window)
        self.assertEqual(window.state.page, screen)

    def press(self, window, key):
        """그 화면을 다시 누른다 — 같은 화면이면 첫 화면으로 돌아간다(D-1050·D-1186).
        홈·초안 작성·발행 기록·설정은 사이드바 단추, 주제 후보·글 검토는 그 단계 탭(지금 탭)을 마우스로 누른다. 관심 주제(seed)·블로그 관리(blogs)는 탭이 없어(D-1186)
        화면 열쇠로 같은 화면을 다시 부른다(`shell.go(screen)` — `nav_kind == same` 이면 그 화면의 첫 화면 규칙으로 가고 사라지는 입력이 있으면 세 갈래 확인창이 먼저다)."""
        screen = app_state.screen_for(key)
        menu = app_state.menu_for_screen(screen)
        if screen in ("topics", "posts"):
            button = self.tabs(window)["tab:" + screen]
        elif screen in ("seed", "blogs"):
            window.go(screen)
            self.idle(window)
            return
        else:
            button = window.nav_buttons[menu] if menu else window.nav_buttons["today"]
            if screen == "home":
                button = window.nav_buttons["today"]
            elif screen == "drafts":
                button = window.nav_buttons["write"]
        QTest.mouseClick(button, Qt.LeftButton)
        self.idle(window)

    def marks(self, window):
        return [key for key, button in window.nav_buttons.items() if button.isChecked()]

    def dialog_buttons(self, window):
        self.assertTrue(window.dialog.is_open, "확인창이 열려 있어야 한다(닫힌 창에 남은 단추를 누르지 않는다)")
        return {button.text(): button for button in window.dialog.findChildren(QAbstractButton) if button.isVisibleTo(window.dialog)}

    def screen_buttons(self, window):
        return {(button.text() or button.accessibleName()): button for button in window.screen_widget.findChildren(QAbstractButton) if button.isVisibleTo(window)}

    def rows(self, window):
        return {row.post_id: row for row in window.screen_widget.findChildren(QWidget) if hasattr(row, "post_id") and row.isVisibleTo(window)}

    def open_post(self, window, project_id):
        window.post_open(project_id)
        self.wait_for(lambda: window.state.posts.detail_state == "normal", 10)
        self.settle(6)

    def hold(self, provider, name):
        """공급자의 함수 `name`(쓰는·검토하는·만드는 쪽)을 시험이 문 `gate` 를 열어 줄 때까지 붙잡아 '도는 중' 을 만든다(문과 되돌릴 원래 함수를 돌려준다).
        시간(`delay`)으로 붙잡으면 PC 가 바쁠 때 '도는 중' 이 먼저 끝나 시험이 흔들린다(2026-12-03 다른 갈래의 Qt 일괄이 PC 를 꽉 채웠을 때 실제로 빨강이 났다). 문을 안 열고 끝나도 워커가 남지 않게 40초 뒤에는 스스로 풀린다."""
        gate = threading.Event()
        original = getattr(provider, name)

        def held(*args, **kwargs):
            gate.wait(40)
            return original(*args, **kwargs)
        setattr(provider, name, held)
        return gate, original


def drafting_window(case, saving=False, size=(1600, 960)):
    """초안 하나를 만들어 둔 창 — 초안은 이 시험의 가짜 후보로 만든다."""
    provider = drafts.FakeDraftsProvider(lambda: CATALOG, saving=saving)
    window = case.make(size=size, drafts_provider=provider)
    window.state.drafts.open_target(target_of(GENERIC))
    window.go("drafts")
    window._start_draft()
    case.wait_for(lambda: window.state.drafts.state == "normal" and not window.state.drafts.busy, 15)
    case.settle()
    return window


# ---- 1) 여덟 메뉴를 다시 누르면 첫 화면으로 ------------------------------------------------------------------------------------------------------------
class ReclickEveryMenuTest(Base):
    def run_in_worlds(self, check):
        for name, switches in WORLDS.items():
            with self.subTest(world=name), world(*switches):
                check()

    def test_every_menu_pressed_again_redraws_its_first_screen_at_the_top_and_keeps_its_mark(self):
        def check():
            window = self.make(size=(1000, 600))
            scrolled = 0
            for key in MENUS:
                with self.subTest(menu=key):
                    self.go(window, key)
                    before = window.screen_widget
                    bar = window.scroll.verticalScrollBar()
                    bar.setValue(bar.maximum())
                    scrolled += 1 if bar.maximum() > 0 else 0
                    self.press(window, key)
                    self.assertEqual((window.state.page, self.marks(window)), (app_state.screen_for(key), [key]), "선택 표시가 켜진 채다")
                    self.assertIsNot(window.screen_widget, before, "반응이 있다 — 그 메뉴의 첫 화면을 다시 그렸다")
                    self.assertEqual(window.scroll.verticalScrollBar().value(), 0, "맨 위다")
                    self.assertFalse(window.dialog.is_open)
            self.assertGreaterEqual(scrolled, 3, "스크롤이 생기는 화면이 있어야 '맨 위로' 를 본 것이다")
        self.run_in_worlds(check)
    test_every_menu_pressed_again_redraws_its_first_screen_at_the_top_and_keeps_its_mark.worlds_done = True

    def test_the_mark_stays_on_the_screen_with_mouse_space_key_and_repeated_presses(self):
        window = self.make()
        for key in MENUS:
            with self.subTest(menu=key):
                self.go(window, key)
                button = window.nav_buttons[key]
                self.assertTrue(button.isCheckable() and button.isChecked())
                for _ in range(3):
                    button.click()
                    self.idle(window)
                    self.assertEqual(self.marks(window), [key], "눌러도 눌림이 뒤집히지 않는다")
                self.activate(window)
                button.setFocus(Qt.TabFocusReason)
                QTest.keyClick(button, Qt.Key_Space)
                self.idle(window)
                self.assertEqual((window.state.page, self.marks(window)), (app_state.screen_for(key), [key]), "키보드로 눌러도 같다")

    def test_the_press_never_flips_a_mark_even_for_a_moment(self):
        window = self.make()
        flips = []
        for key, button in window.nav_buttons.items():
            button.toggled.connect(lambda checked, key=key: flips.append((key, checked)))
        for key in MENUS:
            self.go(window, key)
            flips.clear()
            window.nav_buttons[key].click()
            self.idle(window)
            self.assertEqual(flips, [], f"{key}: 같은 메뉴를 다시 눌러도 눌림이 꺼졌다 켜지지 않는다 — 켜 둔 채 그대로다")

    def test_a_press_of_another_menu_moves_the_mark_with_the_screen(self):
        window = self.make()
        for key in MENUS:
            self.go(window, key)
            self.assertEqual(self.marks(window), [key])

    def test_a_blocked_move_leaves_the_mark_on_the_screen_that_stays(self):
        window = drafting_window(self)
        window.drf_body_edited(window.state.drafts.body + "\n\n내가 고친 문단")
        window.nav_buttons["history"].click()
        self.settle()
        self.assertTrue(window.dialog.is_open, "고친 초안이 사라지는 이동이라 확인창이 먼저다")
        self.assertEqual((window.state.page, self.marks(window)), ("drafts", ["write"]))
        window.escape()
        self.settle()
        self.assertEqual(self.marks(window), ["write"])

    def test_the_sidebar_button_text_and_names_are_unchanged(self):
        window = self.make()
        self.assertEqual(list(window.nav_buttons), MENUS)
        for key, button in window.nav_buttons.items():
            self.assertEqual(button.accessibleName(), f"{T['nav_' + key]} 메뉴로 이동")


# ---- 2) 열린 하위 상태는 첫 화면에서 닫힌다 --------------------------------------------------------------------------------------------------------------
class FirstScreenTest(Base):
    def test_home_closes_the_open_drawer(self):
        window = self.make()
        topic_id = window.state.data.topics[0].id
        window.open_drawer(topic_id)
        self.settle()
        self.assertTrue(window.drawer.is_open)
        self.press(window, "home")
        self.assertEqual((window.drawer.is_open, window.state.drawer_id, self.marks(window)), (False, None, ["today"]))

    def test_topics_drops_the_chosen_card_in_both_the_fixed_pane_and_the_drawer_layout(self):
        for size, name in (((1600, 900), "고정 상세 창"), ((1200, 800), "서랍")):
            with self.subTest(layout=name):
                window = self.make(size=size, start="topics")
                window.state.candidates.set_query("")
                candidate_id = window.state.candidates.rows()[0].candidate.candidate_id
                window.cand_open(candidate_id)
                self.settle(6)
                self.assertEqual(window.state.candidates.selected, candidate_id)
                self.assertEqual(window.drawer.is_open, name == "서랍")
                self.press(window, "topics")
                self.assertEqual((window.state.candidates.selected, window.drawer.is_open, self.marks(window)), (None, False, ["today"]))

    def test_topics_keeps_the_filter_the_user_chose(self):
        window = self.make(start="topics")
        window.cand_status("all")
        window.state.candidates.set_query("검색")
        window.cand_open(window.state.candidates.rows()[0].candidate.candidate_id)
        self.press(window, "topics")
        self.assertEqual((window.state.candidates.query, window.state.candidates.selected), ("검색", None))

    def test_posts_detail_goes_back_to_the_list_and_history_folds_its_log(self):
        window = self.make(start="posts")
        project_id = next(iter(self.rows(window)))
        self.open_post(window, project_id)
        self.assertEqual(window.state.posts.open_id, project_id)
        self.press(window, "posts")
        self.assertEqual((window.state.posts.open_id, window.state.posts.view()["mode"], self.marks(window)), (None, "list", ["today"]))
        self.assertIsNone(getattr(window.screen_widget.posts_ui, "resume", None), "일부러 목록으로 왔다 — 이어서 보기 줄이 없다")
        self.go(window, "history")
        window.history_toggle_log()
        self.idle(window)
        self.assertTrue(window.state.history.log_open)
        self.press(window, "history")
        self.assertEqual((window.state.history.log_open, self.marks(window)), (False, ["history"]))

    def test_seed_closes_a_drawer_that_has_no_input_without_asking(self):
        window = self.make(start="seed")
        window.seed_open("EX001")
        self.settle(6)
        self.assertTrue(window.drawer.is_open)
        self.press(window, "seed")
        self.assertEqual((window.drawer.is_open, window.dialog.is_open, window.state.seeds.drawer, self.marks(window)), (False, False, None, ["settings"]))

    def test_blogs_closes_the_kind_picker_and_shows_the_first_card_form(self):
        window = self.make(start="blogs")
        window.blog_select("blogger_ko")
        window.blog_add_open()
        self.settle(6)
        self.assertTrue(window.state.blogs.picker_shown())
        self.press(window, "blogs")
        self.assertEqual((window.state.blogs.picker_shown(), window.state.blogs.selected, window.dialog.is_open, self.marks(window)), (False, "naver_a", False, ["settings"]))

    def test_drafts_shows_the_saved_list_again_after_clearing_a_clean_draft(self):
        window = drafting_window(self)
        self.assertEqual(window.state.drafts.state, "normal")
        self.press(window, "drafts")
        self.assertEqual((window.state.drafts.state, window.state.drafts.result, window.dialog.is_open, self.marks(window)), ("empty", None, False, ["write"]))

    def test_drafts_reads_the_saved_list_again_when_a_clean_draft_is_cleared(self):
        """검증 Q 권-2(Q4) — 위 시험의 공급자는 저장 기능이 없어 목록을 다시 읽어도 읽지 않아도 같아 보인다. 저장 기능이 있는 공급자에서 초안을 지운 뒤 첫 화면은 저장한 초안 목록이라 그 목록을 다시 읽는다(읽기만)."""
        window = drafting_window(self, saving=True)
        with mock.patch.object(window, "_start_saved_list", wraps=window._start_saved_list) as spy:
            self.press(window, "drafts")
        self.assertEqual((window.state.drafts.state, window.dialog.is_open), ("empty", False))
        self.assertTrue(spy.called, "초안을 지웠으니 저장한 초안 목록을 다시 읽어 첫 화면에 보인다")

    def test_settings_goes_back_to_the_top(self):
        window = self.make(size=(1000, 560), start="settings")
        bar = window.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.assertGreater(bar.value(), 0)
        before = window.screen_widget
        self.press(window, "settings")
        self.assertEqual((window.scroll.verticalScrollBar().value(), window.screen_widget is not before, self.marks(window)), (0, True, ["settings"]))


# ---- 3) 가면 사라지는 입력은 확인창이 먼저다 -------------------------------------------------------------------------------------------------------------
class ProtectionTest(Base):
    def test_an_edited_draft_without_saving_asks_two_ways_and_each_way_does_what_it_says(self):
        window = drafting_window(self)
        window.drf_body_edited(window.state.drafts.body + "\n\n내가 고친 문단")
        edited = window.state.drafts.body
        self.press(window, "drafts")
        self.assertTrue(window.dialog.is_open)
        buttons = self.dialog_buttons(window)
        self.assertEqual(sorted(buttons), ["그래도 이동", "취소"])
        self.assertEqual((window.state.page, window.state.drafts.state, self.marks(window)), ("drafts", "normal", ["write"]), "묻는 동안 아무것도 바뀌지 않았다")
        self.assertEqual(window.dialog_default.text(), "취소", "처음 포커스는 취소")
        buttons["취소"].click()
        self.settle()
        self.assertEqual((window.dialog.is_open, window.state.drafts.body, self.marks(window)), (False, edited, ["write"]), "취소 — 입력이 그대로다")
        self.press(window, "drafts")
        self.dialog_buttons(window)["그래도 이동"].click()
        self.idle(window)
        self.assertEqual((window.state.drafts.state, window.state.drafts.result, window.dialog.is_open, self.marks(window)), ("empty", None, False, ["write"]), "그래도 이동 — 초안을 지우고 첫 화면")

    def test_an_edited_draft_with_saving_asks_three_ways_and_save_comes_back_to_the_first_screen_after_saving(self):
        window = drafting_window(self, saving=True)
        window.drf_body_edited(window.state.drafts.body + "\n\n내가 고친 문단")
        self.press(window, "drafts")
        buttons = self.dialog_buttons(window)
        self.assertEqual(sorted(buttons), ["계속 고치기", "저장", "저장 안 하고 나가기"])
        self.assertEqual(window.dialog_default.text(), "저장")
        buttons["계속 고치기"].click()
        self.settle()
        self.assertEqual((window.state.drafts.state, self.marks(window)), ("normal", ["write"]))
        self.press(window, "drafts")
        self.dialog_buttons(window)["저장"].click()
        self.wait_for(lambda: window.state.drafts.state == "empty", 10)
        self.idle(window)
        self.assertEqual((window.state.drafts.state, len(window.state.drafts.provider.saved), self.marks(window)), ("empty", 1, ["write"]), "저장한 뒤 첫 화면으로 갔다")

    def test_an_edited_draft_asks_the_same_when_the_blocked_move_goes_to_another_menu(self):
        window = drafting_window(self, saving=True)
        window.drf_body_edited(window.state.drafts.body + "\n\n내가 고친 문단")
        window.nav_buttons["today"].click()
        self.settle()
        self.assertTrue(window.dialog.is_open and window.state.page == "drafts", "다른 메뉴로 가는 길의 확인창은 예전 그대로다")
        window.escape()
        self.settle()

    def seed_window(self, **kwargs):
        window = self.make(start="seed", **kwargs)
        window.seed_open("EX001")
        self.settle(6)
        window.seed_edit("reason", "고친 이유 시험")
        self.settle(4)
        self.assertTrue(window.state.seeds.surface_unsaved())
        return window

    def test_a_seed_drawer_with_input_asks_three_ways_with_stay_first_and_stay_changes_nothing(self):
        window = self.seed_window()
        self.press(window, "seed")
        self.assertTrue(window.dialog.is_open)
        buttons = self.dialog_buttons(window)
        self.assertEqual(sorted(buttons), ["계속 쓰기", "저장", "저장 안 하고 나가기"])
        self.assertEqual((window.dialog_default.text(), self.marks(window), window.drawer.is_open), ("계속 쓰기", ["settings"], True), "처음 포커스는 아무것도 안 바꾸는 쪽이고 서랍은 그대로 열려 있다")
        buttons["계속 쓰기"].click()
        self.settle()
        self.assertEqual((window.dialog.is_open, window.drawer.is_open, window.state.seeds.is_dirty("EX001"), self.marks(window)), (False, True, True, ["settings"]))
        self.press(window, "seed")
        window.escape()
        self.settle()
        self.assertEqual((window.dialog.is_open, window.drawer.is_open, window.state.seeds.is_dirty("EX001")), (False, True, True), "Esc 도 계속 쓰기와 같다")

    def test_a_seed_drawer_discard_throws_away_the_input_and_goes_to_the_first_screen(self):
        window = self.seed_window()
        self.press(window, "seed")
        self.dialog_buttons(window)["저장 안 하고 나가기"].click()
        self.idle(window)
        self.assertEqual((window.drawer.is_open, window.dialog.is_open, window.state.seeds.drawer, window.state.seeds.is_dirty("EX001"), self.marks(window)), (False, False, None, False, ["settings"]))
        self.assertFalse(window.state.seeds.has_unsaved(), "앱을 닫을 때 또 묻지 않는다")

    def test_a_seed_drawer_save_saves_first_and_goes_to_the_first_screen_only_after_it_was_saved(self):
        provider = seeds.FakeSeedsProvider()
        window = self.seed_window(seeds_provider=provider)
        self.press(window, "seed")
        self.dialog_buttons(window)["저장"].click()
        self.wait_for(lambda: window.state.seeds.drawer is None and not window.state.seeds.busy, 10)
        self.idle(window)
        self.assertEqual((window.state.seeds.drawer, window.state.seeds.is_dirty("EX001"), window.drawer.is_open, self.marks(window)), (None, False, False, ["settings"]))
        self.assertIn("edit", " ".join(provider.calls), "저장 길이 실제로 불렸다")
        self.assertEqual(window.state.seeds.notice, ("ok", T["seeds_saved"]), "저장했다는 알림은 첫 화면에서도 남는다")

    def test_a_seed_drawer_save_that_fails_stays_in_the_drawer_with_the_input(self):
        provider = seeds.FakeSeedsProvider()
        window = self.seed_window(seeds_provider=provider)
        original = provider.edit_seed

        def refuse(*args, **kwargs):
            raise seeds.SeedFailure(T["seeds_fail_disk"], code="DISK_FULL", kind="disk")
        provider.edit_seed = refuse
        self.press(window, "seed")
        self.dialog_buttons(window)["저장"].click()
        self.wait_for(lambda: not window.state.seeds.busy and window.state.seeds.pending is None, 10)
        self.idle(window)
        self.assertEqual((window.state.seeds.drawer, window.state.seeds.is_dirty("EX001"), window.drawer.is_open, self.marks(window)), (("seed", "EX001"), True, True, ["settings"]), "실패하면 그 자리에서 이유를 본다")
        self.assertIsNone(window._nav_after, "이어서 할 일은 남지 않는다")
        provider.edit_seed = original

    def test_a_new_seed_form_that_cannot_be_saved_stays_open_and_a_valid_one_registers_then_goes(self):
        window = self.make(start="seed")
        window.seed_open_new()
        self.settle(6)
        window.seed_edit("keyword", "쓰던 낱말")
        self.settle(3)
        self.assertTrue(window.state.seeds.surface_unsaved())
        self.press(window, "seed")
        self.assertEqual(sorted(self.dialog_buttons(window)), ["계속 쓰기", "저장", "저장 안 하고 나가기"])
        self.dialog_buttons(window)["저장"].click()
        self.idle(window)
        self.assertEqual((window.state.seeds.drawer, window.drawer.is_open, window._nav_after), (("new", None), True, None), "채울 칸이 남아 저장을 시작하지 못했다 — 그 자리에서 칸의 이유를 본다")
        self.press(window, "seed")
        self.dialog_buttons(window)["저장 안 하고 나가기"].click()
        self.idle(window)
        self.assertEqual((window.state.seeds.drawer, window.state.seeds.new_values, window.drawer.is_open), (None, None, False))

    def blogs_window(self, **kwargs):
        window = self.make(start="blogs", **kwargs)
        window.blog_edit("intro", "저장 전 소개")
        self.settle(4)
        self.assertTrue(window.state.blogs.surface_unsaved())
        return window

    def test_a_blog_form_with_input_asks_three_ways_and_each_way_does_what_it_says(self):
        provider = blogs.FakeBlogsProvider()
        window = self.blogs_window(blogs_provider=provider)
        self.press(window, "blogs")
        buttons = self.dialog_buttons(window)
        self.assertEqual(sorted(buttons), ["계속 쓰기", "저장", "저장 안 하고 나가기"])
        self.assertEqual((window.dialog_default.text(), self.marks(window)), ("계속 쓰기", ["settings"]))
        buttons["계속 쓰기"].click()
        self.settle()
        self.assertEqual((window.state.blogs.is_dirty("naver_a"), window.dialog.is_open), (True, False))
        self.press(window, "blogs")
        self.dialog_buttons(window)["저장 안 하고 나가기"].click()
        self.idle(window)
        self.assertEqual((window.state.blogs.is_dirty("naver_a"), window.state.blogs.has_unsaved(), window.dialog.is_open, self.marks(window)), (False, False, False, ["settings"]))
        self.assertNotIn("save", provider.calls)
        window.blog_edit("intro", "저장할 소개")
        self.settle(4)
        self.press(window, "blogs")
        self.dialog_buttons(window)["저장"].click()
        self.wait_for(lambda: not window.state.blogs.busy and window.state.blogs.pending is None, 10)
        self.idle(window)
        self.assertEqual((provider.slots["naver_a"].intro, window.state.blogs.is_dirty("naver_a"), window.state.blogs.selected, self.marks(window)), ("저장할 소개", False, "naver_a", ["settings"]))
        self.assertEqual(window.state.blogs.notice, ("ok", T["blogs_saved"]), "저장했다는 알림은 첫 화면에서도 남는다")

    def test_a_blog_form_save_with_a_field_problem_stays_on_the_form(self):
        window = self.blogs_window()
        window.blog_edit("display_name", "")
        self.settle(3)
        self.press(window, "blogs")
        self.dialog_buttons(window)["저장"].click()
        self.idle(window)
        self.assertEqual((window.state.blogs.is_dirty("naver_a"), window._nav_after, window.dialog.is_open, self.marks(window)), (True, None, False, ["settings"]), "칸 문제가 있으면 저장이 시작되지 않고 그 자리에 남는다")

    def test_the_kind_picker_open_over_a_dirty_form_closes_without_asking_and_keeps_the_hidden_input(self):
        window = self.blogs_window()
        window.blog_add_open()
        self.settle(4)
        self.press(window, "blogs")
        self.assertEqual((window.dialog.is_open, window.state.blogs.picker_shown(), window.state.blogs.is_dirty("naver_a")), (False, False, True))

    def test_a_dialog_save_that_ends_after_you_went_elsewhere_never_pulls_you_back_or_throws_away_a_draft(self):
        """검증 Q 필-2(Q3b) — `저장` 으로 Seed 쓰기를 시작한 뒤 쓰기가 도는 동안 초안 작성으로 가서 초안을 고쳤다. 쓰기가 끝났다고 사용자를 Seed 관리로 끌고 가면 안 되고(`go(..., force=True)` 가 초안을 확인 없이 버린다) 고치던 초안은 그대로여야 한다."""
        seed_provider = seeds.FakeSeedsProvider()
        window = self.seed_window(seeds_provider=seed_provider, drafts_provider=drafts.FakeDraftsProvider(lambda: CATALOG, saving=True))
        gate, original = self.hold(seed_provider, "edit_seed")
        try:
            self.press(window, "seed")
            self.dialog_buttons(window)["저장"].click()
            self.settle(6)
            self.assertTrue(window.state.seeds.busy, "Seed 쓰기가 아직 돌고 있다")
            window.state.drafts.open_target(target_of(GENERIC))
            window.go("drafts")
            self.settle(6)
            window._start_draft()
            self.assertTrue(self.wait_for(lambda: window.state.drafts.state == "normal" and not window.state.drafts.busy, 15))
            window.state.drafts.set_body(window.state.drafts.body + "\n\n내가 고친 문단")
            self.settle(4)
            self.assertTrue(window.state.drafts.has_unsaved(), "초안에 저장하지 않은 고침이 있다")
            gate.set()
            self.assertTrue(self.wait_for(lambda: not window.state.seeds.busy and window.state.seeds.pending is None, 20), "Seed 쓰기가 끝났다")
            self.idle(window)
            self.settle(8)
            seen = (window.state.page, window.state.drafts.has_unsaved(), "내가 고친 문단" in window.state.drafts.body)
            self.assertEqual(seen, ("drafts", True, True), "(화면, 저장 안 한 고침이 남아 있나, 고친 문단이 남아 있나) — 쓰기가 끝났다고 사용자를 Seed 관리로 끌고 가거나 다른 화면에서 고치던 초안을 확인 없이 버리면 안 된다")
            self.assertEqual(self.marks(window), ["write"])
            self.assertIn("edit", " ".join(seed_provider.calls), "Seed 저장은 그대로 끝났다")
        finally:
            gate.set()
            seed_provider.edit_seed = original
            self.wait_for(lambda: not window.state.seeds.busy, 20)

    def test_the_end_of_another_write_never_wakes_the_dialog_save_follow_up_before_its_own_write_is_done(self):
        """검증 Q 권-4 — Seed·블로그 쓰기 다리는 같은 끝 신호 함수에 걸려 있다. 다른 다리의 신호(여기서는 함수를 직접 불러 흉내)가 먼저 와도 내 Seed 쓰기가 아직 돌면 서랍을 닫고 첫 화면으로 가지 않는다 —
        이어서 할 일은 쥔 채 내 끝 신호를 기다렸다가 쓰기가 끝나면 예전처럼 첫 화면으로 간다."""
        provider = seeds.FakeSeedsProvider()
        window = self.seed_window(seeds_provider=provider)
        gate, original = self.hold(provider, "edit_seed")
        try:
            self.press(window, "seed")
            self.dialog_buttons(window)["저장"].click()
            self.settle(6)
            self.assertTrue(window.state.seeds.busy, "Seed 쓰기가 아직 돌고 있다")
            self.assertIsNotNone(window._nav_after, "이어서 할 일이 쥐어져 있다")
            window._nav_write_ended()                                                                       # 블로그 쓰기 다리의 끝 신호가 같은 연결로 들어온 것을 흉내(두 다리 모두 이 함수에 걸려 있다)
            self.settle(8)
            seen = (window.state.seeds.busy, window.state.seeds.drawer is not None, window.drawer.is_open)
            self.assertEqual(seen, (True, True, True), "(쓰는 중인가, 서랍 상태가 열려 있나, 서랍 위젯이 열려 있나) — 내 쓰기가 끝나기 전에는 서랍을 닫고 첫 화면으로 가지 않는다")
            self.assertIsNotNone(window._nav_after, "이어서 할 일은 그대로 쥐고 있다")
            gate.set()
            self.assertTrue(self.wait_for(lambda: not window.state.seeds.busy and window.state.seeds.pending is None, 20), "Seed 쓰기가 끝났다")
            self.idle(window)
            self.settle(8)
            self.assertEqual((window.state.seeds.drawer, window.drawer.is_open, window._nav_after, self.marks(window)), (None, False, None, ["settings"]), "내 쓰기가 끝나서야 첫 화면으로 간다")
            self.assertEqual((window.state.seeds.is_dirty("EX001"), window.state.seeds.notice), (False, ("ok", T["seeds_saved"])), "입력은 저장됐고 알림도 남는다")
            self.assertIn("edit", " ".join(provider.calls))
        finally:
            gate.set()
            provider.edit_seed = original
            self.wait_for(lambda: not window.state.seeds.busy, 20)

    def test_the_dialog_save_registers_a_valid_new_seed_and_then_goes_to_the_first_screen(self):
        """검증 Q 권-2(Q15) — 새 Seed 서랍의 확인창 `저장` 은 고치기 저장(`seed_save`)이 아니라 등록(`seed_create`)을 불러야 한다. 위 새 Seed 시험은 채울 칸이 남은 경우만 보았다."""
        provider = seeds.FakeSeedsProvider()
        window = self.make(start="seed", seeds_provider=provider)
        window.seed_open_new()
        self.settle(8)
        for name, value in dict(keyword="예시 새 낱말", major="예시 대분류", minor="예시 중분류", target_type="product", scope="naver_a").items():
            window.seed_edit(name, value)
        self.settle(4)
        self.assertTrue(window.state.seeds.surface_unsaved())
        before = len(provider.seeds)
        self.press(window, "seed")
        self.dialog_buttons(window)["저장"].click()
        self.assertTrue(self.wait_for(lambda: not window.state.seeds.busy and window.state.seeds.pending is None, 10))
        self.idle(window)
        self.settle(8)
        self.assertEqual(len(provider.seeds), before + 1, "새 Seed 가 실제로 등록됐다")
        made = next(seed for seed in provider.seeds if seed.keyword == "예시 새 낱말")
        self.assertEqual(made.state, "proposed")
        self.assertEqual((window.state.seeds.drawer, window.drawer.is_open, self.marks(window)), (None, False, ["settings"]), "등록이 끝난 뒤에만 첫 화면으로 간다")


# ---- 4) Esc ------------------------------------------------------------------------------------------------------------------------------------------
class EscapeTest(Base):
    def test_escape_in_the_post_detail_goes_back_to_the_list_with_the_row_focused(self):
        window = self.make(start="posts")
        project_id = next(iter(self.rows(window)))
        self.open_post(window, project_id)
        window.escape()
        self.settle(6)
        self.assertEqual((window.state.posts.open_id, window.state.posts.view()["mode"]), (None, "list"))
        self.assertEqual(window.focusWidget().property("focus_key"), "post:row:" + project_id, "목록으로 단추와 같다 — 그 글 줄로 포커스가 돌아온다")
        window.escape()                                                                                                  # 목록에서 또 눌러도 아무 일이 없다
        self.settle()
        self.assertEqual(window.state.page, "posts")

    def test_the_real_escape_key_is_wired_to_the_same_way_back(self):
        window = self.make(start="posts")
        self.open_post(window, next(iter(self.rows(window))))
        self.activate(window)
        QTest.keyClick(window, Qt.Key_Escape)
        self.settle(6)
        self.assertIsNone(window.state.posts.open_id)

    def test_escape_closes_the_blog_kind_picker_and_does_nothing_when_there_is_no_card_to_go_back_to(self):
        window = self.make(start="blogs")
        window.blog_add_open()
        self.settle(4)
        self.assertTrue(window.state.blogs.picker_shown())
        window.escape()
        self.settle(4)
        self.assertEqual((window.state.blogs.picker_shown(), window.state.blogs.selected), (False, "naver_a"))
        window.state.blogs.picking = False
        window.escape()                                                                                                  # 이미 닫혀 있다 — 아무 일 없음
        self.settle(2)
        self.assertEqual(window.state.page, "blogs")
        window = self.make(start="blogs", blogs_provider=blogs.FakeBlogsProvider("empty"))                              # 카드가 하나도 없는 진짜 첫 화면(검증 Q 권-3) — 종류 고르기가 처음 화면이라 닫고 돌아갈 곳이 없다
        self.assertEqual((window.state.blogs.picker_shown(), tuple(window.state.blogs.listed_keys())), (True, ()), "카드가 없으면 종류 고르기가 처음 화면이다")
        window.escape()
        self.settle(4)
        self.assertEqual((window.state.page, window.state.blogs.picker_shown(), window.dialog.is_open), ("blogs", True, False), "카드가 없는 첫 화면에서 Esc 는 아무 일도 하지 않는다")
        window.blog_add_open()                                                                                           # 고르기가 열렸다는 표시(`picking`)만 켠다 — 카드가 없으니 닫고 돌아갈 곳이 없다
        self.settle(4)
        self.assertTrue(window.state.blogs.picking)
        window.escape()
        self.settle(4)
        self.assertEqual((window.state.page, window.state.blogs.picking, window.state.blogs.picker_shown(), window.dialog.is_open), ("blogs", True, True, False), "카드가 없으면 Esc 는 열림 표시도 건드리지 않는다(닫고 돌아갈 곳이 없다)")

    def test_escape_over_the_kind_picker_closes_only_the_picker_and_keeps_the_hidden_dirty_form(self):
        """검증 Q 필-1(Q2) — 종류 고르기가 고친 폼을 가리고 있을 때 Esc 는 고르기만 닫는다. 가려져 있던 폼의 입력은 그대로 남아야 한다(비우면 사용자가 친 글이 말없이 사라진다)."""
        window = self.make(start="blogs")
        window.blog_edit("intro", "저장 전 소개")
        self.settle(4)
        self.assertTrue(window.state.blogs.surface_unsaved())
        window.blog_add_open()
        self.settle(4)
        self.assertTrue(window.state.blogs.picker_shown())
        window.escape()
        self.settle(4)
        self.assertEqual((window.state.blogs.picker_shown(), window.state.blogs.is_dirty("naver_a"), window.dialog.is_open), (False, True, False), "Esc 는 종류 고르기만 닫는다 — 가려져 있던 폼의 입력은 그대로다")

    def test_a_dialog_or_a_drawer_goes_before_the_screens_one_step_up(self):
        window = self.make(start="posts")
        self.open_post(window, next(iter(self.rows(window))))
        window.show_dialog("확인", "아무 글", ok="확인", cancel="취소")
        window.escape()
        self.settle(4)
        self.assertEqual((window.dialog.is_open, window.state.posts.open_id is not None), (False, True), "Esc 한 번은 대화만 닫고 글 상세는 그대로")
        window.escape()
        self.settle(4)
        self.assertIsNone(window.state.posts.open_id)
        window = self.make(start="seed")
        window.seed_open("EX001")
        self.settle(6)
        window.escape()
        self.settle(4)
        self.assertEqual((window.drawer.is_open, window.state.page), (False, "seed"))

    def test_an_import_dialog_with_input_keeps_its_own_confirm_line_before_anything_else_closes(self):
        window = self.make(start="posts")
        self.open_post(window, next(iter(self.rows(window))))
        window.post_import()
        self.settle(4)
        form = window.post_import_form
        form.title_input.setText("쓰던 제목")
        self.settle(3)
        window.escape()
        self.settle(3)
        self.assertEqual((window.dialog.is_open, window.state.posts.import_ask, window.state.posts.open_id is not None), (True, True, True), "입력이 있는 대화는 기존 확인 줄 규칙 그대로다")
        window.post_import_discard_yes()
        self.settle(3)

    def test_backspace_and_alt_left_still_do_nothing_because_they_would_fight_the_input_boxes(self):
        window = self.make(start="posts")
        self.open_post(window, next(iter(self.rows(window))))
        self.activate(window)
        QTest.keyClick(window, Qt.Key_Backspace)
        QTest.keyClick(window, Qt.Key_Left, Qt.AltModifier)
        self.settle(4)
        self.assertIsNotNone(window.state.posts.open_id)

    def test_escape_in_the_draft_editor_never_throws_the_draft_away(self):
        window = drafting_window(self)
        window.escape()
        self.settle(4)
        self.assertEqual((window.state.drafts.state, window.state.page), ("normal", "drafts"))


# ---- 5) 글 검토는 목록부터 + 이어서 보기 --------------------------------------------------------------------------------------------------------------
class ResumeTest(Base):
    def leave_and_return(self, window, via="home"):
        self.go(window, via)
        self.go(window, "posts")

    def test_coming_back_to_posts_shows_the_list_and_only_one_resume_line_that_opens_the_detail(self):
        def check():
            window = self.make(start="posts")
            project_id = next(iter(self.rows(window)))
            self.open_post(window, project_id)
            window.post_platform("naver_a")
            window.state.posts.review = ReviewReport(project_id, "naver_a", 1, "REVIEW_REQUIRED")
            self.leave_and_return(window)
            self.assertEqual((window.state.posts.view()["mode"], window.state.posts.open_id), ("list", None), "지난 상세를 되살리지 않는다")
            line = window.screen_widget.posts_ui.resume
            self.assertIsInstance(line, nav_parts.ResumeRow)
            self.assertTrue(line.isVisibleTo(window))
            title = window.state.posts.row(project_id).title
            self.assertEqual((line.text.text(), line.accessibleName()), (T["navroot_resume"].format(title=title), T["navroot_resume_a11y"].format(title=title)))
            self.assertEqual(sum(1 for item in window.screen_widget.findChildren(nav_parts.ResumeRow)), 1, "한 줄뿐이다")
            self.assertLess(line.geometry().top(), window.screen_widget.posts_ui.list_card.geometry().top(), "목록 위에 있다")
            line.activated.emit()
            self.assertEqual(window.focusWidget().property("focus_key"), "post:back", "상세로 가면 포커스는 `목록으로` 단추에 있다(글 줄을 눌러 열 때와 같다)")
            self.wait_for(lambda: window.state.posts.detail_state == "normal", 10)
            self.settle(8)
            posts = window.state.posts
            self.assertEqual((posts.open_id, posts.platform, posts.review.project_id, window.state.resume), (project_id, "naver_a", project_id, None), "검토 결과·고른 플랫폼 그대로 상세로 간다")
            self.assertIsNone(getattr(window.screen_widget.posts_ui, "resume", None))
        for name, switches in WORLDS.items():
            with self.subTest(world=name), world(*switches):
                check()
    test_coming_back_to_posts_shows_the_list_and_only_one_resume_line_that_opens_the_detail.worlds_done = True

    def test_the_line_works_with_the_keyboard_and_has_a_visible_focus_target(self):
        window = self.make(start="posts")
        project_id = next(iter(self.rows(window)))
        self.open_post(window, project_id)
        self.leave_and_return(window, via="settings")
        line = window.screen_widget.posts_ui.resume
        self.assertNotEqual(line.focusPolicy(), Qt.NoFocus)
        self.assertEqual(line.property("focus_key"), "post:resume")
        self.activate(window)
        line.setFocus(Qt.TabFocusReason)
        QTest.keyClick(line, Qt.Key_Return)
        self.wait_for(lambda: window.state.posts.open_id == project_id and window.state.posts.detail_state == "normal", 10)
        self.assertEqual(window.state.posts.open_id, project_id)

    def test_the_line_is_not_there_without_a_post_to_resume_and_goes_away_when_the_post_is_gone(self):
        window = self.make(start="posts")
        self.assertIsNone(getattr(window.screen_widget.posts_ui, "resume", None))
        project_id = next(iter(self.rows(window)))
        self.open_post(window, project_id)
        self.leave_and_return(window)
        self.assertIsNotNone(window.screen_widget.posts_ui.resume)
        window.state.posts.data = type(window.state.posts.data)(rows=tuple(row for row in window.state.posts.data.rows if row.project_id != project_id), profiles=window.state.posts.data.profiles, sample=True)
        window.render()
        self.settle(4)
        self.assertIsNone(getattr(window.screen_widget.posts_ui, "resume", None), "그 글이 목록에 없다 — 줄도 없다")

    def test_leaving_twice_without_opening_keeps_the_line_and_a_new_detail_replaces_it(self):
        window = self.make(start="posts")
        first, second = list(self.rows(window))[:2]
        self.open_post(window, first)
        self.leave_and_return(window)
        self.go(window, "settings")
        self.go(window, "posts")
        self.assertEqual(window.state.resume.project_id, first)
        window.post_open(second)
        self.wait_for(lambda: window.state.posts.detail_state == "normal", 10)
        self.leave_and_return(window)
        self.assertEqual(window.state.resume.project_id, second)

    def test_a_key_shaped_title_never_reaches_the_line(self):
        key = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
        provider = post_fake.FakePostsProvider("empty")
        project_id = provider.add_post("제목 " + key, post_fake.sample_text())
        window = self.make(posts=provider, start="posts")
        self.open_post(window, project_id)
        self.leave_and_return(window)
        line = window.screen_widget.posts_ui.resume
        names = [line.text.text(), line.accessibleName(), line.toolTip(), line.text.toolTip()]
        for piece in (key, key[:12], key[-12:]):
            self.assertFalse([item for item in names if piece in item])

    def test_the_resume_line_sits_right_under_the_page_head_not_above_it(self):
        """검증 Q 권-2(Q7) — 위 시험은 줄이 목록 카드보다 위인지만 본다. 줄은 머리(제목·설명·단추) 바로 아래, 화면의 둘째 칸이다."""
        window = self.make(start="posts")
        project_id = next(iter(self.rows(window)))
        self.open_post(window, project_id)
        self.leave_and_return(window)
        page = window.screen_widget
        line = page.posts_ui.resume
        layout = page.layout()
        head = layout.itemAt(0)                                                                  # 머리(제목·설명·단추)는 위젯이 아니라 줄(레이아웃) 한 칸이다
        self.assertIsNone(head.widget())
        self.assertIsNotNone(head.layout(), "맨 위 칸은 머리다")
        self.assertEqual(layout.indexOf(line), 1, "그 바로 아래(둘째 칸)가 이어서 보기 한 줄이다")
        self.assertLess(head.geometry().top(), line.geometry().top(), "화면에서도 머리가 위, 한 줄이 아래다")

    def test_pressing_a_line_whose_post_vanished_redraws_the_list_without_the_line(self):
        """검증 Q 권-2(Q10) — 줄을 누르는 사이 그 글이 목록에서 사라졌다(화면은 다시 그리지 않은 채). 따로 둔 것을 버리고 줄 없는 목록으로 다시 그린다 — 남은 줄을 또 누르게 두지 않는다."""
        window = self.make(start="posts")
        project_id = next(iter(self.rows(window)))
        self.open_post(window, project_id)
        self.leave_and_return(window)
        line = window.screen_widget.posts_ui.resume
        data = window.state.posts.data
        window.state.posts.data = type(data)(rows=tuple(row for row in data.rows if row.project_id != project_id), profiles=data.profiles, sample=True)       # 화면은 다시 그리지 않은 채 목록에서 글이 사라졌다
        line.activated.emit()
        self.settle(6)
        self.assertIsNone(getattr(window.screen_widget.posts_ui, "resume", None), "눌렀는데 글이 없다 — 남은 줄을 치우고 다시 그린다")
        self.assertIsNone(window.state.resume)
        self.assertIsNone(window.state.posts.open_id)


# ---- 5b) 이어서 보기가 옛 검토 결과로 막힌 글의 승인을 열지 않는다(검증 S F1·F2·F3) ------------------------------------------------------------------------
FIELDS_A = {"category": "생활", "image_url": "https://img.example.invalid/a.jpg", "tags": "절약, 습관", "description": "에너지 절약 팁을 모았어요"}
FIELDS_B = {**FIELDS_A, "description": "이 방법으로 당뇨가 완치됩니다"}                           # 건강 효과 단정 — 검토는 끝나지만 승인은 막힌다


class ResumeStaleTest(Base):
    """검증 S 가 찾은 두 길(R3·R9)과 평범한 이어서 보기(R1)를 **진짜 흐름대로** 만든다 — 검토 결과를 직접 대입하지 않고, 검토를 시작하고(Pages 값 대화) · 떠나고 · 끝나고 · 돌아와 줄을 누른다."""

    def opened_post(self):
        provider = post_fake.FakePostsProvider("empty")
        project_id = provider.add_post("검토할 글", post_fake.sample_text())
        window = self.make(posts=provider, start="posts")
        self.open_post(window, project_id)
        return window, provider, project_id

    def wait_written(self, window, seconds=15):
        self.assertTrue(self.wait_for(lambda: not window.state.posts.busy and window.state.posts.pending is None, seconds), "쓰기가 끝나지 않았다")
        self.settle(8)

    def pages_review(self, window, **fields):
        """`검토 시작`·`다시 검토` 단추 → Pages 값 대화의 칸 → `검토 시작` — 화면의 진짜 길이다."""
        buttons = self.screen_buttons(window)
        start = buttons.get(T["post_review_again"])
        (start if start is not None else buttons[T["post_review_start"]]).click()
        self.settle()
        form = window.post_pages_form
        self.assertIsNotNone(form)
        for name, value in {**FIELDS_A, **fields}.items():
            form.inputs[name].setText(value)
        form.start_button.click()
        self.wait_written(window)

    def approve_enabled(self, window):
        button = self.screen_buttons(window).get(T["post_approve"])
        return button is not None and button.isEnabled()

    def notices(self, window):
        return [bar.text.plain_text() for bar in window.screen_widget.findChildren(blog_parts.NoticeBar)]

    def leave_and_return(self, window):
        self.go(window, "home")
        self.go(window, "posts")

    def press_resume(self, window):
        line = window.screen_widget.posts_ui.resume
        self.assertIsNotNone(line, "이어서 보기 한 줄이 있어야 누른다")
        line.activated.emit()
        self.assertTrue(self.wait_for(lambda: window.state.posts.detail_state == "normal", 10))
        self.settle(8)

    def test_a_review_that_ends_while_you_are_away_never_lets_the_old_result_open_the_approval(self):
        """R3 — 다시 검토(B, 건강 효과 단정)가 도는 중에 떠났다 오면 옛 결과(A)가 B 를 덮어 막힌 글을 승인할 수 있었다."""
        window, provider, project_id = self.opened_post()
        self.pages_review(window, **FIELDS_A)
        self.assertTrue(self.approve_enabled(window), "처음 검토(A)는 승인할 수 있다")
        gate, original = self.hold(provider, "review_post")                                                 # 검사가 도는 동안을 시간이 아니라 문으로 붙잡는다 — PC 가 아무리 느려도 '도는 중에 떠난다' 가 깨지지 않는다
        try:
            status, _job = window.state.posts.start_review(PAGES, FIELDS_B | {"lang": "ko"}, **window.posts_write_bridge.callbacks())   # 다시 검토(B) — 화면의 쓰기 다리로 시작해 검사가 도는 중에(Pages 값 대화는 마우스를 가려 떠날 수 없으니 대화 없이 시작하는 길과 같다)
            self.assertEqual(status, "started")
            window.render()
            self.settle(2)
            self.assertTrue(window.state.posts.busy)
            self.tabs(window)["tab:home"].click()                                                           # 검사가 도는 중에 홈 탭으로 떠난다(D-1186: 오늘 할 일 메뉴는 지금 탭을 다시 누르면 그 화면에 머문다)
            self.settle(3)
            self.assertEqual((window.state.page, window.state.posts.open_id, window.state.resume.project_id), ("home", None, project_id))
            gate.set()
            self.wait_written(window)                                                                      # 떠난 사이 B 가 끝난다
        finally:
            gate.set()
            provider.review_post = original
        self.idle(window)
        posts = window.state.posts
        self.assertEqual((posts.review, posts.notice), (None, ("info", T["navroot_review_away"])), "열린 글이 없을 때 도착한 결과는 받아 두지 않는다")
        self.go(window, "posts")
        self.assertIn(T["navroot_review_away"], self.notices(window), "목록에서 왜 결과가 없는지 한 줄로 알린다")
        self.press_resume(window)
        self.assertEqual((posts.open_id, posts.review), (project_id, None), "옛 결과(A)로 막힌 검토(B)를 덮지 않는다")
        self.assertFalse(self.approve_enabled(window), "다시 검토해야 승인할 수 있다")
        self.assertIn(T["navroot_resume_changed"], self.notices(window), "왜 결과를 가져오지 않았는지 한 줄로 말한다")
        self.assertIsNone(window.post_approve(), "승인 확인창도 뜨지 않는다")
        self.assertFalse(window.dialog.is_open)
        self.assertEqual(posts.start_approve()[0], "refused")
        self.assertNotEqual(provider.projects[project_id].variants[PAGES].status, st.APPROVED)
        self.assertEqual(self.marks(window), ["today"])

    def test_a_line_that_is_old_never_comes_back_after_you_open_and_close_the_post_yourself(self):
        """R9 — 줄을 누르지 않고 목록 줄로 그 글을 그냥 열어 새로 검토(B, 막힘)한 뒤 `목록으로`(또는 Esc)로 오면 낡은 한 줄이 다시 보이고 누르면 A 가 되살아났다."""
        for how in ("목록으로 단추", "Esc 키"):
            with self.subTest(close=how):
                window, _provider, project_id = self.opened_post()
                self.pages_review(window, **FIELDS_A)
                self.leave_and_return(window)
                self.assertIsNotNone(window.screen_widget.posts_ui.resume, "떠났다 오면 한 줄이 있다")
                self.open_post(window, project_id)                                                          # 줄을 누르지 않고 목록 줄로 그 글을 그냥 연다
                self.pages_review(window, **FIELDS_B)                                                       # 새 검토 — 막힘
                self.assertFalse(self.approve_enabled(window))
                if how == "Esc 키":
                    self.activate(window)
                    QTest.keyClick(window, Qt.Key_Escape)
                else:
                    window.screen_widget.posts_ui.back_button.click()
                self.settle(8)
                posts = window.state.posts
                self.assertEqual((posts.open_id, window.state.resume), (None, None), "일부러 열고 닫았다 — 따로 둔 글이 없다")
                self.assertIsNone(getattr(window.screen_widget.posts_ui, "resume", None), "낡은 한 줄이 다시 보이지 않는다")
                self.assertEqual(window.state.resume_open(), ("none", None), "보조 기술이 직접 불러도 되살릴 것이 없다")
                self.open_post(window, project_id)
                self.assertEqual(posts.review, None)
                self.assertFalse(self.approve_enabled(window), "다시 검토해야 승인할 수 있다")

    def test_the_normal_comeback_after_a_real_review_still_brings_the_result_back_and_the_approval_works(self):
        """R1 — 의도한 이어서 보기는 그대로다: 그 사이 쓰기가 없으면 받아 둔 결과가 돌아오고 승인까지 이어진다(검토 결과를 직접 대입하지 않고 진짜 검토로 만든다)."""
        window, provider, project_id = self.opened_post()
        self.pages_review(window, **FIELDS_A)
        review = window.state.posts.review
        self.assertTrue(self.approve_enabled(window))
        self.leave_and_return(window)
        self.press_resume(window)
        posts = window.state.posts
        self.assertIs(posts.review, review)
        self.assertTrue(self.approve_enabled(window), "그 사이 쓰기가 없었으니 승인을 그대로 열어 둔다")
        self.assertNotIn(T["navroot_resume_changed"], self.notices(window))
        self.assertIsNotNone(window.post_approve())
        self.assertTrue(window.dialog.is_open)
        self.dialog_buttons(window)[T["post_confirm_ok"]].click()
        self.wait_written(window)
        self.assertEqual(provider.projects[project_id].variants[PAGES].status, st.APPROVED)


# ---- 5c) 초안을 만드는 중에 같은 메뉴를 다시 눌러도 끊기지 않는다(검증 S F4) · 그리다 예외가 나도 선택 표시는 지금 화면과 같다(F5) --------------------------------
class DraftMakingTest(Base):
    def test_pressing_the_drafts_menu_again_while_the_draft_is_being_made_does_not_cut_it_off(self):
        provider = drafts.FakeDraftsProvider(lambda: CATALOG)
        window = self.make(size=(1600, 960), drafts_provider=provider)
        window.state.drafts.open_target(target_of(GENERIC))
        window.go("drafts")
        gate, original = self.hold(provider, "make_draft")                                               # 만드는 동안을 시간이 아니라 문으로 붙잡는다 — PC 가 아무리 느려도 '만드는 중에 다시 누른다' 가 깨지지 않는다
        controller = window.state.drafts
        try:
            window._start_draft()
            self.settle(2)
            self.assertEqual((controller.busy, controller.state), (True, "loading"))
            QTest.mouseClick(window.nav_buttons["write"], Qt.LeftButton)                               # 만드는 중에 같은 메뉴를 다시 누른다
            self.settle(3)
            self.assertEqual((controller.busy, controller.target is not None, self.marks(window), window.dialog.is_open), (True, True, ["write"], False), "만들기가 이어진다")
            gate.set()
            self.assertTrue(self.wait_for(lambda: controller.state == "normal" and not controller.busy, 15), "끊기지 않고 끝나야 한다")
        finally:
            gate.set()
            provider.make_draft = original
        self.settle()
        self.assertIsNotNone(controller.result)
        self.assertEqual(self.marks(window), ["write"])


class SelectionMarkTest(Base):
    def test_the_mark_follows_the_screen_even_when_drawing_raises(self):
        window = self.make()
        self.assertEqual(self.marks(window), ["today"])
        with self.subTest(branch="다른 메뉴로 옮기다 그리기가 터진다"):
            with mock.patch.object(shell_module.AppShell, "render", side_effect=RuntimeError("그리다 예외")):
                with self.assertRaises(RuntimeError):
                    window.go("topics")
            self.assertEqual((window.state.page, self.marks(window)), ("topics", ["today"]), "상태는 옮겼는데 표시가 옛 메뉴에 남지 않는다")
        with self.subTest(branch="같은 메뉴를 다시 누르다 그리기가 터진다"):
            window.nav_buttons["today"].setChecked(False)                                              # 표시가 어긋난 채로 시작해, 끝에서 맞춰지는지 본다
            window.nav_buttons["today"].setChecked(True)
            with mock.patch.object(shell_module.AppShell, "render", side_effect=RuntimeError("그리다 예외")):
                with self.assertRaises(RuntimeError):
                    window.go("topics")
            self.assertEqual((window.state.page, self.marks(window)), ("topics", ["today"]))
        window.render()
        self.settle(4)
        self.assertEqual((window.state.page, self.marks(window)), ("topics", ["today"]), "예외 뒤에도 화면은 다시 그려진다")


# ---- 6) 모든 하위 화면에는 돌아갈 길이 있다(점검표) ----------------------------------------------------------------------------------------------------------
class WayBackTest(Base):
    """점검 보고 §1 의 하위 화면마다: 눈에 보이는 돌아갈 길(단추)이 있고, 입력 칸이 없는 곳은 Esc 로도 간다. 초안 편집·새 블로그 폼처럼 입력이 있는 곳은 Esc 가 버리지 않는다(단추로만)."""

    def visible_buttons(self, window):
        return {(button.text() or button.accessibleName()): button for button in window.findChildren(QAbstractButton) if button.isVisibleTo(window)}

    def test_the_home_drawer_the_topics_detail_and_the_seed_drawer_have_a_close_button_and_escape(self):
        window = self.make()
        window.open_drawer(window.state.data.topics[0].id)
        self.settle(6)
        self.assertTrue(window.drawer_close.isVisibleTo(window))
        window.escape()
        self.settle(4)
        self.assertFalse(window.drawer.is_open)
        window = self.make(size=(1600, 900), start="topics")
        window.cand_open(window.state.candidates.rows()[0].candidate.candidate_id)
        self.settle(6)
        self.assertTrue(window.detail_close.isVisibleTo(window))
        window.escape()
        self.settle(4)
        self.assertIsNone(window.state.candidates.selected)
        window = self.make(start="seed")
        window.seed_open("EX001")
        self.settle(6)
        self.assertTrue(window.drawer_close.isVisibleTo(window))
        window.escape()
        self.settle(4)
        self.assertIsNone(window.state.seeds.drawer)

    def test_the_post_detail_has_the_back_to_list_button_and_escape(self):
        window = self.make(start="posts")
        self.open_post(window, next(iter(self.rows(window))))
        back = window.screen_widget.posts_ui.back_button
        self.assertEqual((back.text(), back.isVisibleTo(window)), ("목록으로", True))
        window.escape()
        self.settle(4)
        self.assertIsNone(window.state.posts.open_id)

    def test_the_blog_kind_picker_has_a_close_button_and_escape_and_the_new_blog_form_has_cancel_only(self):
        window = self.make(start="blogs")
        window.blog_add_open()
        self.settle(6)
        self.assertIn("닫기", self.visible_buttons(window))
        window.escape()
        self.settle(4)
        self.assertFalse(window.state.blogs.picker_shown())
        window.blog_add_open()
        window.blog_add_kind("blogger")
        self.settle(6)
        self.assertIn("취소", self.visible_buttons(window), "새 블로그 폼의 돌아갈 길은 눈에 보이는 `취소` 단추다")
        window.escape()
        self.settle(4)
        self.assertEqual((window.state.page, "blogger_en" in window.state.blogs.listed_keys()), ("blogs", True), "입력 칸이 있는 폼은 Esc 로 버리지 않는다")

    def test_the_draft_editor_has_visible_ways_back_to_the_topics_and_the_saved_list(self):
        window = drafting_window(self, saving=True)
        names = self.visible_buttons(window)
        self.assertTrue(any("주제 후보" in name for name in names), sorted(names))
        self.assertIn("저장한 초안", names)


in_both_worlds(ReclickEveryMenuTest, FirstScreenTest, ProtectionTest, EscapeTest, ResumeTest, ResumeStaleTest, DraftMakingTest, SelectionMarkTest, WayBackTest)


if __name__ == "__main__":
    unittest.main()
