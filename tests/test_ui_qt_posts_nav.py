"""글 고치기(POSTEDIT)와 공통 이동 규칙(NAV)이 **만나는 곳**의 PySide6 시험(결정 D-1065·D-1069 ③) — 창을 화면에 띄우지 않는다(offscreen). **PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 —
순수 규칙은 `test_ui_posts_nav_core`). 가짜 공급자의 메모리 값과 임시 폴더만 쓰고 사용자의 클립보드·데이터 폴더·설정 파일·네트워크는 건드리지 않는다. 모든 시험을 스위치가 모두 꺼진 세계와 켜기 묶음 여섯이 켜진 세계에서 차례로 돌린다.

운영자 요구: 글을 고치는 중에 사이드바 어느 길로 나가든(다른 메뉴·같은 메뉴를 다시 누름·Esc) 저장하지 않은 고침이 조용히 사라지면 안 된다. 이 시험이 **실제 화면에서** 못박는 것:
  1) 고친 곳이 있으면 어느 메뉴를 눌러도 세 갈래 확인창(`저장` 처음 포커스 / `저장 안 하고 나가기` / `계속 고치기`)이 **한 번만** 뜨고, 그동안 화면·칸의 글·사이드바 선택 표시는 그대로다.
  2) `계속 고치기` 는 아무것도 바꾸지 않는다. `저장 안 하고 나가기` 는 고침을 버리고(서비스에 아무것도 쓰이지 않는다) 다른 메뉴면 글을 **읽기 모양**으로 따로 두며(`이어서 보기` → 상세, 편집 카드 아님·버린 글 되살아남 0),
     같은 메뉴면 목록으로 가고 `이어서 보기` 줄을 두지 않는다. `저장` 은 저장이 끝난 뒤에 간다 — 새 판이고 승인은 풀린 채다.
  3) 저장이 실패하면 움직이지 않고 이유가 카드 안에 남으며, 그 뒤의 평범한 저장이 옛 '나가려던 일' 을 이어 하지 않는다. 저장이 도는 중에는 어느 메뉴를 눌러도 확인창 없이 안내만 하고, Ctrl+S 를 또 눌러도 저장 확인창이 다시 뜨지 않는다.
  4) 고친 곳이 없던 편집 모드는 묻지 않고 함께 닫힌다. Esc: 고치는 중이면 `취소` 와 같고(고친 곳이 있으면 세 갈래), 고치지 않는 글 상세는 목록으로 간다 — 서로 부딪치지 않는다.
  5) **운영자 경로를 화면으로 끝까지**(실제 서비스): 주제 후보·초안 작성을 둘러본 뒤 글 가져오기 → 검토 시작 → 막힘 → 이 글 고치기 → 저장 안 한 채 다른 메뉴·같은 메뉴 → 확인 → 계속 고치기 / 버리기 / 저장 → 이어서 보기 → 다시 검토 → 승인할 수 있다.
  6) **NAV 의 '쓰기가 끝난 뒤' 규칙과 만나는 곳**(`PostEditNavLeaveQtTest` 의 마지막 둘): Seed 확인창 `저장` 이 시작한 쓰기가 글을 고치는 동안 끝나도 고치는 카드를 끌어내지 않는다 · 떠난 사이 끝난 검토의 두 문장이 고치는 카드 위에 남지 않는다.
"""
import importlib.util
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import service_support as support  # noqa: E402
from test_ui_nav_core import MENUS, world  # noqa: E402
from test_ui_posts_nav_core import OTHERS, WORLDS, both_worlds, in_both_worlds  # noqa: E402,F401
from test_ui_qt_posts_edit import LONG, NL, OPERATOR_BODY, RAW_FIELDS, SHORT, Base as EditBase  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import app_state, post_fake, posts, seeds, text  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QTextCursor
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QWidget
    from chanceblog_desktop.ui.qt import blog_parts
    from chanceblog_desktop.ui.qt import components as UI

T = text.T


class Base(EditBase):
    """글 고치기 시험의 부품(`test_ui_qt_posts_edit.Base`)에 이동 규칙을 누르는 도구를 더한 것 — 창을 만들면 시험이 끝날 때 고치던 글을 먼저 버려 창 닫기가 다시 묻지 않게 한다."""

    def make(self, provider, size=(1366, 768), **shell_kwargs):
        window = super().make(provider, size, **shell_kwargs)
        self.addCleanup(lambda: (window.state.posts.edit_discard(), window.state.drafts.leave()))        # 나중에 등록한 것이 먼저 돈다 — 창 닫기(`window.close`)보다 앞이다
        return window

    def hold_function(self, provider, name):
        """공급자의 함수 `name` 을 시험이 쥔 문(`gate`)을 열어 줄 때까지 붙잡아 '도는 중' 을 만든다 — 이동 규칙(NAV)의 Qt 시험 `hold` 와 같다(Seed 가짜 공급자에는 글 공급자의 `hold_calls` 가 붙잡는 `_enter` 가 없다).
        시간(`delay`)이 아니라 문이라 PC 부하와 상관없고, 문을 안 열어도 40초 뒤에는 스스로 풀려 일꾼이 남지 않는다. 시험이 끝날 때는(실패해도) 문을 열고 원래 함수를 되돌린다 — 이 등록이 창 닫기보다 나중이라 먼저 돈다."""
        gate = threading.Event()
        original = getattr(provider, name)

        def held(*args, **kwargs):
            gate.wait(40)
            return original(*args, **kwargs)
        setattr(provider, name, held)
        self.addCleanup(lambda: (gate.set(), setattr(provider, name, original)))
        return gate

    def notices(self, window):
        """화면에 보이는 안내 띠(`NoticeBar`)의 글 — 글 목록 위·글 상세 위에 같은 띠가 쓰인다."""
        return [bar.text.plain_text() for bar in window.screen_widget.findChildren(blog_parts.NoticeBar)]

    def idle(self, window, seconds=15):
        state = window.state
        self.wait_for(lambda: not (state.posts.loading or state.posts.busy or state.candidates.loading or state.seeds.loading or state.seeds.busy or state.blogs.loading or state.blogs.busy
                                   or state.history.loading or state.drafts.busy or state.drafts.store_busy), seconds)
        self.settle(6)

    def approved(self, window):
        """열린 글을 검토해 승인까지 마친 상태로 만든다(Pages 검토 시작 → 승인 → 확인) — 글 고치기 시험의 `PostEditWorldsTest.approved` 와 같은 길."""
        self.pages_review(window)
        self.buttons(window.screen_widget)[T["post_approve"]].click()
        self.settle(4)
        self.dialog_buttons(window)[T["post_confirm_ok"]].click()
        self.wait_write(window)
        self.assertEqual(window.state.posts.detail.platform(posts.PAGES).status, st.APPROVED)

    def tab_button(self, window, focus_key):
        return next(button for button in window.scroll.widget().findChildren(QAbstractButton) if button.property("focus_key") == focus_key)

    def visit(self, window, key):
        """그 화면으로 실제 단추를 눌러 가고(묻는 것이 없는 이동) 읽기가 끝나기를 기다린다(D-1186) — 메뉴의 첫 화면이면 사이드바 단추, 오늘 할 일의 다른 화면이면 단계 탭, 설정 하위(seed·blogs)면 설정 > 고급 탭의 열기 단추."""
        screen = app_state.screen_for(key)
        menu = app_state.menu_for_screen(screen)
        if screen == "settings":
            window.nav_buttons["settings"].click()
        elif menu == "settings" and screen in ("seed", "blogs"):
            window.nav_buttons["settings"].click()
            self.idle(window)
            if window.state.page == "settings":
                if window.state.settings_tab != "advanced":
                    self.tab_button(window, "tab:advanced").click()
                    self.settle(4)
                self.tab_button(window, "settings-adv-" + screen).click()
        elif screen in ("topics", "posts"):
            if app_state.menu_for_screen(window.state.page) != "today":
                window.nav_buttons["today"].click()
                self.settle(4)
            self.tab_button(window, "tab:" + screen).click()
        elif screen == "home":
            if app_state.menu_for_screen(window.state.page) == "today" and window.state.page != "home":
                self.tab_button(window, "tab:home").click()
            else:
                window.nav_buttons["today"].click()
        elif screen == "drafts":
            window.nav_buttons["write"].click()
        else:
            window.nav_buttons[menu].click()
        self.idle(window)
        self.assertEqual((window.state.page, window.dialog.is_open), (screen, False))

    def press(self, window, key, mouse=False):
        """그 화면의 메뉴 단추(또는 탭)를 누른다 — 확인창이 뜨는지 보려고 기다리되 이동은 기다리지 않는다(D-1186)."""
        screen = app_state.screen_for(key)
        menu = app_state.menu_for_screen(screen)
        if screen in ("seed", "blogs"):                                                    # 관심 주제·블로그 관리는 탭이 없다 — 같은 화면을 다시 부른다(`shell.go(screen)` → 첫 화면 규칙, 사라지는 입력이 있으면 세 갈래 확인창)
            window.go(screen)
            self.settle(5)
            return
        if screen in ("topics", "posts"):
            button = self.tab_button(window, "tab:" + screen)                             # 오늘 할 일의 단계 탭(지금 탭)을 누른다
        elif screen == "home" and app_state.menu_for_screen(window.state.page) == "today" and window.state.page != "home":
            button = self.tab_button(window, "tab:home")
        elif screen == "drafts":
            button = window.nav_buttons["write"]
        else:
            button = window.nav_buttons[menu]
        if mouse:
            QTest.mouseClick(button, Qt.LeftButton)
        else:
            button.click()
        self.settle(5)

    def marks(self, window):
        return [key for key, button in window.nav_buttons.items() if button.isChecked()]

    def spy(self, window):
        """확인창을 띄우는 두 길(`show_choice_dialog`·`show_dialog`)을 세는 장부 — 한 번의 누름에 확인창이 몇 번 요청되나."""
        asked = []

        def wrap(name):
            original = getattr(window, name)

            def counted(*args, **kwargs):
                asked.append(name)
                return original(*args, **kwargs)
            setattr(window, name, counted)
        for name in ("show_choice_dialog", "show_dialog"):
            wrap(name)
        return asked

    def choices(self, window):
        self.assertTrue(window.dialog.is_open, "확인창이 열려 있어야 한다")
        return [button.text() for button in window.dialog.findChildren(QAbstractButton) if str(button.property("focus_key") or "").startswith("dialog-")]

    def check_three_ways(self, window):
        self.assertEqual(self.choices(window), [T["post_edit_choice_save"], T["post_edit_choice_leave"], T["post_edit_choice_stay"]])
        self.assertTrue(self.dialog_key(window, "save").hasFocus() or window.dialog_default is self.dialog_key(window, "save"), "처음 포커스는 저장")
        self.assertEqual((self.dialog_key(window, "discard").property("kind"), self.dialog_key(window, "save").property("kind")), ("danger", "primary"))

    def type_more(self, window, more="고친 글. "):
        card = window._post_edit_card()
        card.body_input.insertPlainText(more)
        self.settle(3)
        return card

    def dirty(self, markdown=SHORT, title="원래 제목", **kwargs):
        window, provider, project_id = self.with_post(markdown, title=title, **kwargs)
        self.start_edit(window)
        self.type_more(window)
        self.assertTrue(window.state.posts.edit_dirty)
        return window, provider, project_id

    def resume_line(self, window):
        return getattr(window.screen_widget.posts_ui, "resume", None)

    def press_resume_line(self, window):
        line = self.resume_line(window)
        self.assertIsNotNone(line, "목록 위에 `이어서 보기` 줄이 있어야 한다")
        line.activated.emit()
        self.wait_for(lambda: window.state.posts.detail_state == "normal")
        self.settle(8)

    def check_read_form(self, window, project_id, revision):
        """읽기 모양의 상세다 — 편집 카드도 편집 상태도 없고 `글 고치기` 단추가 있다."""
        posts_ = window.state.posts
        self.assertEqual((window.state.page, posts_.open_id, posts_.edit_mode, posts_.edit_dirty, posts_.approve_asked), ("posts", project_id, "", False, None))
        self.assertEqual(posts_.detail.revision, revision)
        ui = self.ui(window)
        self.assertIsNone(ui.editor)
        self.assertIsNotNone(ui.preview)
        self.assertIsNotNone(ui.edit_button)
        self.assertFalse(window.dialog.is_open)


class PostEditNavAskQtTest(Base):
    """누르면 먼저 묻고(한 번만) 계속 고치기는 아무것도 바꾸지 않는다 — 고친 곳이 없던 편집 모드는 묻지 않는다."""

    def test_every_other_menu_asks_the_three_ways_once_and_stay_changes_nothing(self):
        window, provider, project_id = self.dirty()
        card = window._post_edit_card()
        written = card.body_text()
        for key in OTHERS:
            with self.subTest(menu=key):
                asked = self.spy(window)
                self.press(window, key)
                self.check_three_ways(window)
                self.assertEqual(asked, ["show_choice_dialog"], "한 번의 누름에 확인창은 한 번만 요청된다")
                self.assertEqual((window.state.page, window.state.posts.edit_mode, window.state.posts.edit_ask, self.marks(window)), ("posts", "editing", True, ["today"]), "막힌 이동에서 누른 메뉴가 눌린 채 남지 않는다")
                self.dialog_key(window, "stay").click()
                self.settle(4)
                self.assertEqual((window.dialog.is_open, window.state.page, window.state.posts.edit_mode, window.state.posts.edit_ask, self.marks(window)), (False, "posts", "editing", False, ["today"]))
                self.assertIs(window._post_edit_card(), card, "화면을 다시 그리지 않았다 — 칸의 커서·되돌리기 기록이 그대로다")
                self.assertEqual(card.body_text(), written)
                self.assertEqual((provider.projects[project_id].revision, provider.projects[project_id].source_content), (1, SHORT), "아무것도 저장되지 않았다")

    def test_the_same_menu_pressed_again_asks_the_same_three_ways_once_and_stay_changes_nothing(self):
        window, provider, project_id = self.dirty()
        card = window._post_edit_card()
        written = card.body_text()
        for mouse in (True, False, True):
            asked = self.spy(window)
            self.press(window, "posts", mouse=mouse)
            self.check_three_ways(window)
            self.assertEqual(asked, ["show_choice_dialog"], "같은 메뉴를 눌러도 한 번만 묻는다")
            self.assertEqual((window.state.page, window.state.posts.edit_mode, self.marks(window)), ("posts", "editing", ["today"]), "선택 표시는 꺼지지 않고 화면은 그대로다")
            self.dialog_key(window, "stay").click()
            self.settle(4)
            self.assertEqual((window.dialog.is_open, window.state.posts.edit_mode, window.state.posts.edit_ask, self.marks(window)), (False, "editing", False, ["today"]))
            self.assertIs(window._post_edit_card(), card)
            self.assertEqual(card.body_text(), written)
        self.assertIsNone(window.state.resume)

    def test_the_two_questions_share_one_dialog_text(self):
        window, _provider, _project_id = self.dirty()
        self.press(window, "home")
        other = [label.plain_text() for label in window.dialog.findChildren(UI.Label)] + [window.dialog.findChild(UI.DialogBody).plain_text()]
        self.dialog_key(window, "stay").click()
        self.settle(3)
        self.press(window, "posts")
        same = [label.plain_text() for label in window.dialog.findChildren(UI.Label)] + [window.dialog.findChild(UI.DialogBody).plain_text()]
        self.assertEqual(other, same, "다른 메뉴로 가도 같은 메뉴를 다시 눌러도 같은 한 가지 확인이다")
        self.assertIn(T["post_edit_leave_body"], same)
        self.dialog_key(window, "stay").click()
        self.settle(3)

    def test_a_clean_edit_mode_goes_without_asking_on_both_routes_and_the_post_is_parked_in_read_form(self):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        self.start_edit(window)
        asked = self.spy(window)
        self.tab_button(window, "tab:home").click()                                                  # 오늘 할 일의 홈 탭으로 옮긴다(D-1186: 사이드바 오늘 할 일은 지금 탭을 다시 누르면 그 화면에 머문다)
        self.idle(window)
        self.assertEqual((window.state.page, window.dialog.is_open, window.state.posts.edit_mode, asked), ("home", False, "", []), "고친 곳이 없으면 묻지 않는다")
        self.assertEqual((window.state.resume.project_id, window.state.resume.review), (project_id, None))
        self.visit(window, "posts")
        self.assertEqual(window.state.posts_view()["mode"], "list")
        self.press_resume_line(window)
        self.check_read_form(window, project_id, 1)
        card = self.start_edit(window)
        self.assertEqual(card.body_text(), SHORT)
        self.press(window, "posts", mouse=True)
        self.idle(window)
        self.assertEqual((window.dialog.is_open, window.state.posts.open_id, window.state.posts.edit_mode, window.state.resume, asked), (False, None, "", None, []), "같은 메뉴도 묻지 않고 목록으로 간다")
        self.assertEqual(self.marks(window), ["today"])
        self.assertIsNone(self.resume_line(window))


class PostEditNavLeaveQtTest(Base):
    """묻고 난 뒤 — 버리고 가기·저장하고 가기·저장 실패·저장 중. 그리고 NAV(297cb9d)의 '쓰기가 끝난 뒤' 규칙과 만나는 둘: 확인창 `저장` 으로 시작한 Seed 쓰기의 이어서 할 일이 고치는 카드를 끌어내지 않는다 ·
    떠난 사이 끝난 검토의 두 문장(`navroot_review_away`·`navroot_resume_changed`)이 고치는 카드 위에 남지 않고 저장이 승인을 열지 않는다."""

    def test_discarding_through_another_menu_parks_the_post_in_read_form_and_nothing_of_the_edit_comes_back(self):
        for key in ("home", "topics", "history", "settings"):
            with self.subTest(menu=key):
                window, provider, project_id = self.dirty()
                asked = self.spy(window)
                self.press(window, key)
                self.dialog_key(window, "discard").click()
                self.idle(window)
                self.assertEqual((window.state.page, window.dialog.is_open, window.state.posts.edit_mode, self.marks(window), asked), (key, False, "", [app_state.menu_for_screen(key)], ["show_choice_dialog"]), "확인창은 한 번뿐이고 그 뒤에는 묻지 않는다")
                self.assertEqual((provider.projects[project_id].revision, provider.projects[project_id].source_content), (1, SHORT), "버린 고침은 어디에도 쓰이지 않았다")
                note = window.state.resume
                self.assertEqual((note.project_id, note.review), (project_id, None))
                self.visit(window, "posts")
                self.assertEqual(window.state.posts_view()["mode"], "list", "돌아오면 목록부터")
                self.press_resume_line(window)
                self.check_read_form(window, project_id, 1)
                self.assertIn("원래 제목", self.labels(window.screen_widget))
                card = self.start_edit(window)
                self.assertEqual((card.title_text(), card.body_text()), ("원래 제목", SHORT), "버린 글이 되살아나지 않는다 — 다시 고치면 읽은 그대로에서 시작한다")

    def test_discarding_through_the_same_menu_goes_to_the_list_with_no_resume_line(self):
        window, provider, project_id = self.dirty()
        asked = self.spy(window)
        self.press(window, "posts", mouse=True)
        self.check_three_ways(window)
        self.dialog_key(window, "discard").click()
        self.idle(window)
        self.assertEqual((window.state.page, window.dialog.is_open, window.state.posts.open_id, window.state.posts.edit_mode, window.state.resume, self.marks(window), asked),
                         ("posts", False, None, "", None, ["today"], ["show_choice_dialog"]))
        self.assertIsNotNone(self.ui(window).list_card)
        self.assertIsNone(self.resume_line(window), "일부러 목록으로 왔다 — 이어서 보기 줄을 두지 않는다")
        self.assertEqual((provider.projects[project_id].revision, provider.projects[project_id].source_content), (1, SHORT))

    def test_saving_through_another_menu_saves_first_then_goes_and_the_approval_stays_released(self):
        window, provider, project_id = self.with_post(LONG)
        self.approved(window)
        self.start_edit(window)
        self.type_more(window, "한 줄 더. ")
        asked = self.spy(window)
        self.press(window, "history")
        self.check_three_ways(window)
        shown = [label.plain_text() for label in window.dialog.findChildren(UI.Label)] + [window.dialog.findChild(UI.DialogBody).plain_text()]
        self.assertTrue([item for item in shown if "GitHub Pages · 승인됨" in item], shown)
        self.assertEqual(provider.projects[project_id].revision, 1, "누르기만으로는 저장되지 않는다")
        self.dialog_key(window, "save").click()
        self.wait_write(window)
        self.idle(window)
        self.assertEqual((window.state.page, window.dialog.is_open, window.state.posts.edit_mode, asked), ("history", False, "", ["show_choice_dialog"]), "저장 뒤에 한 번 더 묻지 않는다(되돌아갈 플랫폼은 확인창 글에 적혀 있었다)")
        stored = provider.projects[project_id]
        self.assertEqual((stored.revision, stored.variants[posts.PAGES].status), (2, st.DRAFT_GENERATED))
        self.assertTrue(stored.source_content.startswith("한 줄 더. "), "칸에 친 글이 저장됐다(커서는 본문 맨 앞에 있었다)")
        self.assertEqual((window.state.resume.project_id, window.state.resume.review), (project_id, None), "옛 검토 결과는 따로 두지 않는다")
        self.visit(window, "posts")
        self.press_resume_line(window)
        self.check_read_form(window, project_id, 2)
        self.assertEqual((window.state.posts.review, window.state.posts.detail.platform(posts.PAGES).status), (None, st.DRAFT_GENERATED))
        self.assertEqual(window.state.posts.approval(), (False, "post_approve_why_none"))
        self.assertNotIn(T["post_approve"], self.buttons(window.screen_widget), "승인하기 단추가 되살아나지 않았다")

    def test_saving_through_the_same_menu_saves_first_then_goes_to_the_list(self):
        window, provider, project_id = self.dirty()
        asked = self.spy(window)
        self.press(window, "posts", mouse=True)
        self.dialog_key(window, "save").click()
        self.wait_write(window)
        self.idle(window)
        self.assertEqual((window.state.page, window.dialog.is_open, window.state.posts.open_id, window.state.posts.edit_mode, window.state.resume, asked), ("posts", False, None, "", None, ["show_choice_dialog"]))
        self.assertEqual((provider.projects[project_id].revision, provider.projects[project_id].source_content.startswith("고친 글. ")), (2, True))
        self.assertIsNotNone(self.ui(window).list_card)
        self.assertEqual(self.marks(window), ["today"])

    def test_a_failed_save_stays_with_the_reason_on_both_routes_and_a_later_plain_save_does_not_leave(self):
        failure = posts.PostFailure(T["post_fail_locked"], code="STORE_LOCKED", kind="locked")
        window, provider, project_id = self.dirty(fail={"edit_post": failure})
        card = window._post_edit_card()
        written = card.body_text()
        for key, mouse in (("home", False), ("posts", True)):
            with self.subTest(route=key):
                self.press(window, key, mouse=mouse)
                self.dialog_key(window, "save").click()
                self.wait_write(window)
                self.assertEqual((window.state.page, window.dialog.is_open, window.state.posts.edit_mode, self.marks(window)), ("posts", False, "editing", ["today"]), "저장하지 못했으면 움직이지 않는다")
                self.assertIn(T["post_fail_locked"], self.labels(window.screen_widget), "이유가 편집 카드 안에 보인다")
                self.assertEqual(window._post_edit_card().body_text(), written, "칸의 글이 그대로다")
                self.assertIsNone(window._post_edit_after, "나가려던 일은 그만두었다")
                self.assertEqual(provider.projects[project_id].revision, 1)
        provider.fail.pop("edit_post")                                                               # 원인이 풀렸다 — 이제 평범하게 저장한다(Ctrl+S)
        self.assertTrue(window.post_edit_shortcut())
        self.wait_write(window)
        self.idle(window)
        self.assertEqual((provider.projects[project_id].revision, window.state.page, window.state.posts.open_id, window.state.posts.edit_mode), (2, "posts", project_id, ""), "옛 '나가려던 일' 을 이어 하지 않는다 — 글 상세에 그대로 있다")
        self.assertIsNotNone(self.ui(window).preview)

    def test_a_press_while_saving_is_refused_with_a_notice_and_asks_nothing(self):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        card = self.start_edit(window)
        self.type_more(window)
        asked = self.spy(window)
        release, started = self.hold_calls(provider, "edit_post")                                    # 저장이 도는 동안을 신호로 붙잡는다 — 시간(`delay`)이 아니라 신호라 PC 부하와 상관없다
        card.save_button.click()
        self.wait_for(lambda: window.state.posts.pending_edit())
        self.wait_for(started.is_set)
        for key, mouse in (("home", False), ("posts", True), ("settings", False)):
            with self.subTest(route=key):
                window.toast._expire()                                                               # 같은 글이 이미 떠 있으면 새로 보이지 않고 시간만 늘어난다 — 누를 때마다 처음 상태에서 시작한다
                self.assertTrue(window.state.posts.pending_edit(), "저장이 아직 도는 중이어야 이 시험이 뜻을 가진다")
                self.press(window, key, mouse=mouse)
                self.assertEqual((window.state.page, window.dialog.is_open, window.state.posts.edit_mode, self.marks(window)), ("posts", False, "editing", ["today"]), "저장이 도는 동안은 아무 메뉴도 옮기지 않는다")
                self.assertEqual((window.toast.isVisible(), window.toast.text()), (True, T["post_busy"]))
        self.assertEqual(asked, [], "저장 중에는 확인창도 띄우지 않는다 — `저장 안 하고 나가기` 가 쓰는 도중의 글을 버리는 길이 없다")
        release.set()
        self.wait_write(window)
        self.assertEqual((provider.projects[project_id].revision, window.state.posts.edit_mode, window.state.page), (2, "", "posts"), "저장은 끝까지 끝난다")

    def test_a_seed_dialog_save_that_ends_while_the_edit_card_is_open_never_pulls_you_back_to_seed_or_throws_the_edit_away(self):
        """NAV(297cb9d)의 접점 — Seed 서랍의 세 갈래 확인창 `저장` 은 쓰기가 끝나면 '이어서 할 일'(`_nav_continue`)로 그 메뉴의 첫 화면으로 간다. 쓰기가 도는 동안 글 검토로 가서 글을 고치는 중이라면 끝났다고 끌려가면 안 된다:
        끌려가는 이동은 `go(…, force=True)` 라 고친 글을 묻지 않고 버린다. 가드는 '이어서 할 일의 메뉴가 지금 보는 화면일 때만' 이고, 고치는 카드가 그 화면을 대신해도(글 검토 화면의 다른 입력) 지켜져야 한다 — 이동 규칙의 시험은 초안 작성만 본다."""
        seed_provider = seeds.FakeSeedsProvider()
        provider = post_fake.FakePostsProvider("empty")
        project_id = provider.add_post("고칠 글", LONG)
        window = self.make(provider, seeds=seed_provider)
        gate = self.hold_function(seed_provider, "edit_seed")                                       # Seed 쓰기가 도는 동안을 문으로 붙잡는다 — 시간이 아니라 문이라 PC 부하와 상관없다
        try:
            self.visit(window, "seed")
            window.seed_open("EX001")
            self.settle(6)
            window.seed_edit("reason", "고친 이유 시험")
            self.settle(4)
            self.assertTrue(window.state.seeds.surface_unsaved(), "서랍에 저장하지 않은 입력이 있다")
            self.press(window, "seed", mouse=True)                                                  # 같은 메뉴를 다시 눌렀다 — 입력이 사라지니 세 갈래 확인창이 먼저다
            self.assertEqual(self.choices(window), [T["navroot_choice_save"], T["navroot_choice_discard"], T["navroot_choice_stay"]])
            self.dialog_key(window, "save").click()
            self.settle(4)
            self.wait_for(lambda: window.state.seeds.busy)
            self.assertIsNotNone(window._nav_after, "확인창 `저장` 이 끝난 뒤에 할 일을 쥐고 있다")
            window.go("posts")                                                                         # 쓰기가 도는 동안 글 검토로 간다(묻는 것이 없는 이동 — 화면 열쇠로 바로)
            self.wait_for(lambda: window.state.page == "posts" and window.state.posts.state != "loading" and not window.state.posts.loading)
            self.settle(6)
            self.assertTrue(window.state.seeds.busy, "Seed 쓰기는 아직 돌고 있다")
            self.open_post(window, project_id)
            card = self.start_edit(window)
            self.type_more(window)
            typed = card.body_text()
            self.assertTrue(window.state.posts.edit_dirty)
            gate.set()                                                                              # 이제 Seed 쓰기가 끝난다
            self.wait_for(lambda: not window.state.seeds.busy and window.state.seeds.pending is None, 20)
            self.wait_for(lambda: window._nav_after is None, 20)                                    # 이어서 할 일이 한 번 돌았다(한 차례 미룬 호출까지) — 가든 안 가든 쥐고 있던 것은 놓는다
            self.settle(10)
            posts_ = window.state.posts
            self.assertEqual((window.state.page, posts_.open_id, posts_.edit_mode, posts_.edit_dirty, window.dialog.is_open, self.marks(window)), ("posts", project_id, "editing", True, False, ["today"]),
                             "(화면, 글, 고치는 중, 고친 곳이 있나, 확인창, 선택 표시) — 쓰기가 끝났다고 Seed 관리로 끌려가거나 고친 글이 확인 없이 버려지면 안 된다")
            self.assertIs(window._post_edit_card(), card, "화면을 다시 그리지 않았다 — 칸의 커서·되돌리기 기록이 그대로다")
            self.assertEqual(card.body_text(), typed)
            self.assertEqual(provider.projects[project_id].revision, 1, "고치던 글은 저장되지 않았고 버려지지도 않았다")
            self.assertIn("edit", " ".join(seed_provider.calls), "Seed 저장은 그대로 끝났다")
            self.assertEqual((window.state.seeds.is_dirty("EX001"), window.state.seeds.notice), (False, ("ok", T["seeds_saved"])))
            self.assertTrue(window.post_edit_shortcut(), "고치던 카드는 그 뒤에도 평범하게 저장된다")
            self.wait_write(window)
            self.assertEqual((provider.projects[project_id].revision, window.state.page, window.state.posts.edit_mode), (2, "posts", ""))
        finally:
            gate.set()
            self.wait_for(lambda: not window.state.seeds.busy, 20)

    def test_the_resume_sentence_after_a_result_that_ended_while_away_does_not_stay_over_the_edit_card_and_the_save_never_opens_the_approval(self):
        """NAV(297cb9d)가 더한 두 문장과 글 고치기가 만나는 곳을 화면으로 — 다시 검토가 도는 중에 떠났다 오면 그 결과는 받지 않고(`navroot_review_away`) `이어서 보기` 는 옛 결과를 되돌리지 않은 이유를 한 줄로 말한다(`navroot_resume_changed`).
        그 글을 바로 고치면 한 줄은 카드 위에 남지 않고, 저장해도 승인은 열리지 않는다 — 승인하려면 다시 검토한다. (순수 시험 `PostEditNavArrivalTest` 의 첫 시험과 같은 길을 실제 창으로 간다.)"""
        window, provider, project_id = self.with_post(LONG, title="검토 뒤 고칠 글")
        self.pages_review(window)                                                                    # 처음 검토 — 승인할 수 있다
        self.assertTrue(window.state.posts.approval()[0])
        buttons = self.buttons(window.screen_widget)
        buttons[T["post_review_again"] if T["post_review_again"] in buttons else T["post_review_start"]].click()          # 다시 검토 — 값 대화에서 시작하되 도는 동안을 신호로 붙잡는다
        self.settle()
        form = window.post_pages_form
        self.assertIsNotNone(form)
        for name, value in RAW_FIELDS.items():
            form.inputs[name].setText(value)
        release, started = self.hold_calls(provider, "review_post")
        form.start_button.click()
        self.wait_for(lambda: window.state.posts.busy)
        self.wait_for(started.is_set)
        self.tab_button(window, "tab:home").click()                                                  # 검토가 도는 중에 홈 탭으로 떠난다 — 글과 그때의 결과는 따로 둔다
        self.settle(6)
        self.assertEqual((window.state.page, window.state.resume.project_id, window.state.posts.busy), ("home", project_id, True))
        release.set()                                                                               # 떠난 사이 검토가 끝난다
        self.wait_write(window)
        self.assertEqual((window.state.posts.review, window.state.posts.notice), (None, ("info", T["navroot_review_away"])), "열린 글이 없을 때 도착한 결과는 받아 두지 않고 한 줄로 알린다")
        self.visit(window, "posts")
        self.assertIn(T["navroot_review_away"], self.notices(window), "목록에서 왜 결과가 없는지 한 줄로 알린다")
        self.press_resume_line(window)
        self.check_read_form(window, project_id, 1)
        self.assertIn(T["navroot_resume_changed"], self.notices(window), "왜 옛 결과를 가져오지 않았는지 한 줄로 말한다")
        approve = self.buttons(window.screen_widget).get(T["post_approve"])
        self.assertTrue(approve is None or not approve.isEnabled(), "옛 결과로 승인을 열지 않는다")
        self.assertEqual(window.state.posts.approval(), (False, "post_res_lost"))
        card = self.start_edit(window)
        self.assertEqual(card.body_text(), LONG)
        self.assertEqual([item for item in (T["navroot_resume_changed"], T["navroot_review_away"]) if item in self.notices(window)], [], "고치기를 시작하면 지난 안내는 거둔다 — 카드 위에 남지 않는다")
        self.type_more(window, "한 줄 더. ")
        card.save_button.click()
        self.settle(6)
        self.assertTrue(window.dialog.is_open, "검토 중이던 Pages 가 되돌아가므로 저장 확인창이 먼저다")
        self.dialog_buttons(window)[T["post_edit_save_ok"]].click()
        self.wait_write(window)
        posts_ = window.state.posts
        self.assertEqual((posts_.detail.revision, posts_.review, posts_.approve_asked, posts_.detail.platform(posts.PAGES).status), (2, None, None, st.DRAFT_GENERATED))
        self.assertEqual(posts_.approval(), (False, "post_approve_why_none"))
        self.assertNotIn(T["post_approve"], self.buttons(window.screen_widget), "승인하기 단추가 되살아나지 않았다")
        self.assertNotIn("approve_post", provider.calls, "승인은 한 번도 시작되지 않았다")
        self.assertEqual(self.marks(window), ["today"])


class PostEditNavPressQtTest(Base):
    """고침 라운드 1(R7·R8) — 독립 검증 Q 가 변이로 놓친 접점과, 그가 확인창이 겹치는 길로 보아 문제가 없다고 한 모양을 시험으로 못박는다(창 위젯·진짜 셸)."""

    def test_a_second_ctrl_s_while_the_save_confirm_is_open_saves_nothing_and_the_dialog_stays(self):
        """R7(변이 QM20: 확인창이 떠 있어도 Ctrl+S 가 저장을 시작한다) — 승인한 글을 고쳐 Ctrl+S 하면 '승인이 풀려요' 확인창이 뜬다. 그 창이 떠 있는 채 Ctrl+S 를 또 눌러도 저장은 시작되지 않고 판은 그대로며 확인창은 그대로 떠 있다.
        막는 장치가 둘이다(`post_edit_shortcut` 의 확인창 보호막과 `post_edit_save` 안의 둘째 방어) — 하나만 빠지면 사용자가 보는 일은 같아서 이 시험은 **둘 다 빠진 모양**에서 빨개진다. 보호막 하나씩은
        순수 시험(`test_ui_posts_edit_core.PostEditShellRoutesTest`)이 따로 본다."""
        window, provider, project_id = self.with_post(LONG, title="승인된 글")
        self.approved(window)
        card = self.start_edit(window)
        card.body_input.insertPlainText("더. ")
        self.settle(3)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.settle(4)
        self.assertTrue(window.dialog.is_open, "승인한 글을 고치면 저장 전에 먼저 묻는다")
        self.assertEqual(provider.projects[project_id].revision, 1)
        asked = self.spy(window)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)                                  # 확인창이 떠 있는 채 한 번 더
        self.settle(6)
        self.assertEqual((provider.projects[project_id].revision, window.state.posts.pending_edit(), window.dialog.is_open, asked), (1, False, True, []), "확인창이 떠 있는 동안 Ctrl+S 는 아무것도 하지 않는다")
        self.dialog_buttons(window)[T["post_edit_save_cancel"]].click()
        self.settle(4)
        self.assertEqual((provider.projects[project_id].revision, window.state.posts.edit_mode, window.dialog.is_open), (1, "editing", False), "계속 고치기 — 아무것도 저장되지 않았다")

    def test_a_second_ctrl_s_while_a_reviewed_post_is_saving_opens_no_second_confirm_and_leaves_no_stale_one_behind(self):
        """S2-1(변이 QX11: `post_edit_save` 의 '저장이 도는 중' 막이 없다) — 검토한 글을 고쳐 Ctrl+S → '검토가 처음으로 돌아가요' 확인창 → `저장`. 저장이 도는 중에 Ctrl+S 를 또 눌러도 확인창이 다시 뜨지 않고(안내만) 저장은 한 번이며,
        저장이 끝난 뒤에도 남은 확인창이 없다(둘째 확인창이 남으면 그 낡은 창의 `저장` 이 '고치던 글이 화면에 보이지 않아서' 문장을 엉뚱하게 말했다). 막 둘의 낱낱은 순수 시험(`test_ui_posts_edit_core.PostEditShellRoutesTest`)이 본다."""
        window, provider, project_id = self.with_post(SHORT, title="검토한 글")
        self.pages_review(window)
        self.assertEqual(window.state.posts.detail.platform(posts.PAGES).status, st.REVIEW_REQUIRED)
        card = self.start_edit(window, "body_end")
        card.body_input.insertPlainText(" 더 쓴 글이에요.")
        self.settle(3)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.settle(4)
        self.assertTrue(window.dialog.is_open, "검토한 글을 고치면 저장 전에 먼저 묻는다")
        release, started = self.hold_calls(provider, "edit_post")                              # 저장이 도는 동안을 신호로 붙잡는다(시간이 아니라 신호 — 둘째 누름은 늘 저장이 도는 중에 일어난다)
        self.dialog_buttons(window)[T["post_edit_save_ok"]].click()
        self.wait_for(lambda: window.state.posts.pending_edit())
        self.wait_for(started.is_set)
        self.assertFalse(window.dialog.is_open, "`저장` 을 누르면 확인창은 닫힌다")
        asked = self.spy(window)
        window.toast._expire()
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)                                  # 저장이 도는 중에 한 번 더
        self.settle(6)
        shown = window.toast.text() if window.toast.isVisible() else ""
        self.assertEqual((window.dialog.is_open, asked, window.state.posts.pending_edit(), provider.calls.count("edit_post"), shown), (False, [], True, 0, T["post_busy"]), "확인창은 다시 뜨지 않고 '다른 일을 하는 중' 안내뿐이다")
        release.set()
        self.wait_write(window)
        self.settle(8)
        self.assertEqual((provider.projects[project_id].revision, provider.calls.count("edit_post"), window.dialog.is_open, window.state.posts.edit_mode), (2, 1, False, ""), "저장은 한 번이고 낡은 확인창이 남지 않았다")

    def test_a_menu_press_while_a_review_is_running_goes_there_and_is_not_refused_by_the_edit_guard(self):
        """R8(변이 QM31: 셸 `go()` 의 '저장 중이면 안내만' 문턱이 글 쓰기 전반으로 넓어진다) — 문턱은 **글 고치기 저장이 도는 중**에만 메뉴를 막는다. 검토 같은 다른 쓰기가 도는 중에는 이동 규칙(NAV)의 옛 약속대로
        메뉴가 그냥 가고 안내도 없다(위의 `a_press_while_saving_is_refused` 와 한 쌍 — 저장 중에는 막고 검토 중에는 막지 않는다)."""
        window, provider, project_id = self.with_post(LONG, title="검토가 도는 중에 메뉴")
        self.buttons(window.screen_widget)[T["post_review_start"]].click()
        self.settle()
        form = window.post_pages_form
        self.assertIsNotNone(form)
        for name, value in RAW_FIELDS.items():
            form.inputs[name].setText(value)
        release, started = self.hold_calls(provider, "review_post")                                  # 검토가 도는 동안을 신호로 붙잡는다(시간이 아니라 신호 — PC 부하와 상관없다)
        form.start_button.click()
        self.wait_for(lambda: window.state.posts.busy)
        self.wait_for(started.is_set)
        self.assertFalse(window.state.posts.pending_edit(), "도는 쓰기는 검토다 — 고치기 저장이 아니다")
        window.toast._expire()
        window.nav_buttons["history"].click()
        self.settle(6)
        shown = window.toast.text() if window.toast.isVisible() else ""
        self.assertEqual((window.state.page, shown == T["post_busy"]), ("history", False), "검토가 도는 중에는 메뉴가 그냥 간다 — 고치기 저장처럼 안내로 막지 않는다")
        release.set()
        self.wait_for(lambda: not window.state.posts.busy)
        self.settle(8)

    def test_a_window_close_while_the_menu_dialog_is_open_keeps_the_text_and_turns_the_dialog_into_the_close_shape(self):
        """확인창(세 갈래)이 이미 떠 있는 채 창 닫기(X·Alt+F4)가 겹쳐도 고친 글은 조용히 사라지지 않는다 — 창은 그대로 있고 확인창은 '앱 닫기' 모양(`저장 안 하고 닫기`)으로 바뀌며 `계속 고치기` 는 아무것도 바꾸지 않는다.
        그 뒤 다시 닫기 → `저장` 을 고르면 저장하고 닫힌다."""
        window, provider, project_id = self.dirty(LONG, title="겹침 A")
        typed = window._post_edit_card().body_text()
        self.press(window, "history")
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(self.choices(window), [T["post_edit_choice_save"], T["post_edit_choice_leave"], T["post_edit_choice_stay"]])
        window.close()
        self.settle(8)
        self.assertTrue(window.isVisible(), "확인창이 떠 있어도 창 닫기는 고친 글을 버리고 닫히지 않는다")
        self.assertTrue(window.state.posts.edit_dirty)
        self.assertEqual(self.choices(window), [T["post_edit_choice_save"], T["post_edit_choice_close"], T["post_edit_choice_stay"]], "앱 닫기 모양의 세 갈래(`저장 안 하고 닫기`)")
        self.dialog_key(window, "stay").click()
        self.settle(6)
        card = window._post_edit_card()
        self.assertEqual((window.dialog.is_open, card.body_text() == typed, window.state.page, window.state.posts.edit_mode), (False, True, "posts", "editing"), "계속 고치기 — 아무것도 바뀌지 않았다")
        window.close()
        self.settle(8)
        self.assertTrue(window.dialog.is_open)
        self.dialog_key(window, "save").click()
        self.wait_write(window)
        self.settle(8)
        self.assertEqual(provider.projects[project_id].revision, 2)
        self.assertFalse(window.isVisible(), "저장이 끝난 뒤 닫는다")

    def test_a_window_close_while_the_approval_confirm_is_open_keeps_the_text_and_the_save_choice_saves_once(self):
        """승인한 글을 고쳐 Ctrl+S → '승인이 풀려요' 확인창이 떠 있을 때 창 닫기: 같은 약속(글이 남는다)이고 `저장` 을 고르면 **확인창을 또 띄우지 않고** 저장한 뒤 닫히며 승인이 풀린다."""
        window, provider, project_id = self.with_post(LONG, title="겹침 B")
        self.approved(window)
        self.start_edit(window)
        self.type_more(window)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.settle(6)
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(sorted(self.dialog_buttons(window)), sorted([T["post_edit_save_cancel"], T["post_edit_save_ok"]]), "승인 확인창의 단추는 둘뿐이다")
        asked = self.spy(window)
        window.close()
        self.settle(8)
        self.assertTrue(window.isVisible())
        self.assertEqual(provider.projects[project_id].revision, 1, "아직 아무것도 저장되지 않았다")
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(self.choices(window), [T["post_edit_choice_save"], T["post_edit_choice_close"], T["post_edit_choice_stay"]])
        self.dialog_key(window, "save").click()
        self.wait_write(window)
        self.settle(8)
        stored = provider.projects[project_id]
        self.assertEqual((stored.revision, stored.variants[posts.PAGES].status, asked.count("show_dialog")), (2, st.DRAFT_GENERATED, 0), "저장하고 닫혔고 승인이 풀렸으며 확인창은 한 번 더 뜨지 않았다")

    def test_escape_on_the_close_shaped_dialog_is_keep_editing(self):
        window, provider, project_id = self.dirty(LONG, title="겹침 C")
        typed = window._post_edit_card().body_text()
        window.close()
        self.settle(8)
        self.assertTrue(window.dialog.is_open)
        QTest.keyClick(window, Qt.Key_Escape)
        self.settle(6)
        card = window._post_edit_card()
        self.assertEqual((window.dialog.is_open, window.isVisible(), card is not None and card.body_text() == typed, window.state.posts.edit_mode), (False, True, True, "editing"), "앱 닫기 모양의 확인창에서도 Esc 는 계속 고치기다")
        self.assertEqual(provider.projects[project_id].revision, 1)


class PostEditNavEscapeQtTest(Base):
    """Esc — 고치는 중이면 글 고치기의 규칙(`취소` 와 같다), 고치지 않는 글 상세는 이동 규칙(목록으로) — 서로 부딪치지 않는다."""

    def escape(self, window):
        QTest.keyClick(window, Qt.Key_Escape)
        self.settle(5)

    def test_escape_follows_the_edit_rules_inside_the_editor_and_the_list_rule_outside_it(self):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        self.escape(window)
        self.assertEqual((window.state.posts.open_id, window.state.posts.edit_mode, window.dialog.is_open), (None, "", False), "고치지 않는 글 상세에서 Esc 는 목록으로 간다")
        self.open_post(window, project_id)
        self.start_edit(window)
        self.escape(window)
        self.assertEqual((window.state.posts.open_id, window.state.posts.edit_mode, window.dialog.is_open), (project_id, "", False), "고친 곳이 없는 편집 모드의 Esc 는 편집 모드만 닫는다 — 목록으로 가지 않는다")
        self.assertIsNotNone(self.ui(window).edit_button)
        self.escape(window)
        self.assertEqual((window.state.posts.open_id, window.dialog.is_open), (None, False), "한 번 더 누르면 그때 목록으로 간다")
        self.open_post(window, project_id)
        self.start_edit(window)
        self.type_more(window)
        self.escape(window)
        self.check_three_ways(window)
        self.assertEqual((window.state.posts.open_id, window.state.posts.edit_mode), (project_id, "editing"), "고친 곳이 있으면 세 갈래가 먼저고 아무것도 닫히지 않는다")
        self.escape(window)
        self.assertEqual((window.dialog.is_open, window.state.posts.edit_mode, window.state.posts.edit_ask, window._post_edit_card().body_text().startswith("고친 글.")), (False, "editing", False, True), "확인창이 떠 있을 때의 Esc 는 계속 고치기")
        self.escape(window)
        self.dialog_key(window, "discard").click()
        self.settle(6)
        self.assertEqual((window.state.posts.open_id, window.state.posts.edit_mode, window.dialog.is_open, provider.projects[project_id].revision), (project_id, "", False, 1), "Esc 에서 버리면 편집만 끝나고 글 상세는 그대로다")
        self.escape(window)
        self.assertEqual(window.state.posts.open_id, None, "그 다음 Esc 는 목록으로")

    def test_escape_while_the_original_is_still_being_read_gives_up_the_reading_and_a_late_result_is_ignored(self):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        release, started = self.hold_calls(provider, "load_source")                                  # 원고 읽기를 신호로 붙잡는다(시간이 아니라 신호 — PC 부하와 상관없다)
        self.ui(window).edit_button.click()
        self.wait_for(lambda: window.state.posts.edit_mode == "reading")
        self.wait_for(started.is_set)
        self.escape(window)
        self.assertEqual((window.state.posts.edit_mode, window.state.posts.open_id, window.dialog.is_open), ("", project_id, False), "읽는 중의 Esc 는 읽기를 그만둔다 — 확인창도 목록 이동도 없다")
        release.set()                                                                                # 읽기가 이제야 끝난다(취소되지 않았다면 늦게 온 원고다)
        self.wait_for(lambda: not window.state.runner.running("posts-source"))
        self.settle(8)
        self.assertEqual((window.state.posts.edit_mode, self.ui(window).editor), ("", None), "늦게 온 원고가 편집 카드를 다시 열지 않는다")

    def test_escape_leaves_a_menu_dialog_alone_it_is_the_dialogs_own_stay(self):
        window, provider, project_id = self.dirty()
        self.press(window, "home")
        self.check_three_ways(window)
        self.escape(window)
        self.assertEqual((window.dialog.is_open, window.state.page, window.state.posts.edit_mode, window.state.posts.edit_ask, self.marks(window)), (False, "posts", "editing", False, ["today"]), "메뉴를 눌러 뜬 확인창의 Esc 도 계속 고치기다")
        self.assertTrue(window._post_edit_card().body_text().startswith("고친 글."))


def open_world_adapter_cleanup(case):
    """켠 세계가 꽂을 수 있는 `pages_git` 어댑터 공장이 다른 시험으로 새지 않게 시험이 끝날 때 거둔다(`capability_support.external_write_off` 와 같은 일)."""
    from chanceblog_desktop.service import external
    case.addCleanup(external.unregister, external.KIND_PAGES_GIT)


class PostEditNavOperatorPathQtTest(Base):
    """운영자 경로를 화면으로 끝까지 — 실제 서비스(임시 폴더·가짜 백엔드), 꺼진 세계와 켠 세계 둘 다. 점검자가 짚은 순서 그대로 누른다."""

    def test_topics_and_drafts_then_import_review_blocked_edit_and_every_way_out_with_every_answer_then_review_again(self):
        for name, switches in WORLDS.items():
            with self.subTest(world=name), world(*switches):
                if switches:
                    open_world_adapter_cleanup(self)
                self.run_path()

    def run_path(self):
        from chanceblog_desktop.service import projects
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx = support.make_ctx(tmp.name, repo="")
        provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: ctx)
        window = self.make(provider)
        asked = self.spy(window)
        # ⓪ 주제 후보와 초안 작성을 둘러본다 — 글을 고치기 전이라 묻는 것이 없다
        self.visit(window, "topics")
        self.visit(window, "drafts")
        self.visit(window, "posts")
        self.assertEqual(asked, [])
        # ① 글 가져오기 — 본문 264자 · ② 검토 시작 — 분량이 모자라 막힌다
        window.post_import()
        self.settle(6)
        form = window.post_import_form
        form.title_input.setText("시험 글 하나")
        form.body_input.setPlainText(OPERATOR_BODY)
        form.start_button.click()
        self.wait_write(window)
        self.assertEqual((len(OPERATOR_BODY), len(projects.list_projects(ctx))), (264, 1))
        self.pages_review(window, category="생활정보")
        gates = [frame for frame in window.screen_widget.findChildren(QWidget) if frame.property("post_part") == "section:gates"][0]
        self.assertEqual(gates.badge.text(), T["post_badge_block"])
        self.assertFalse(self.ui(window).review.buttons["approve"].isEnabled())
        project_id = window.state.posts.open_id
        # ③ 이 글 고치기 → 본문을 늘린다(저장은 아직 안 했다)
        gates.fix_button.click()
        self.wait_for(lambda: window.state.posts.edit_mode == "editing")
        self.settle(10)
        card = window._post_edit_card()
        self.assertEqual(card.body_text(), OPERATOR_BODY)
        card.body_input.moveCursor(QTextCursor.End)
        card.body_input.insertPlainText(NL * 2 + support.ko_text(1100))
        self.settle(4)
        longer = card.body_text()
        self.assertTrue(card.amount.plain_text().endswith("1,000자 기준을 채웠어요"), card.amount.plain_text())
        # ④ 저장 안 한 채 다른 메뉴(주제 후보)를 눌렀다 → 확인 → 계속 고치기 — 아무것도 바뀌지 않는다
        self.press(window, "topics")
        self.check_three_ways(window)
        self.assertEqual((window.state.page, self.marks(window)), ("posts", ["today"]))
        self.dialog_key(window, "stay").click()
        self.settle(4)
        self.assertEqual((window.state.page, window.state.posts.edit_mode, window._post_edit_card().body_text()), ("posts", "editing", longer))
        # ⑤ 같은 메뉴(글 검토)를 다시 눌렀다 → 확인 → 저장 안 하고 나가기 — 목록으로 간다, 서비스에는 아무것도 안 쓰였다
        self.press(window, "posts", mouse=True)
        self.check_three_ways(window)
        self.dialog_key(window, "discard").click()
        self.idle(window)
        self.assertEqual((window.state.page, window.state.posts.open_id, window.state.posts.edit_mode, window.state.resume, self.marks(window)), ("posts", None, "", None, ["today"]))
        self.assertIsNone(self.resume_line(window))
        self.assertEqual((projects.show_project(ctx, project_id).revision, len(provider.load_source(project_id, lambda *a: None, lambda: False).body)), (1, 264), "버린 고침은 서비스에 닿지 않았다")
        # ⑥ 글을 다시 열어 `글 고치기` → 또 늘린다 → 이번에는 다른 메뉴(홈) → 확인 → 저장 안 하고 나가기 → 돌아와 `이어서 보기` 는 읽기 모양
        self.open_post(window, project_id)
        card = self.start_edit(window)
        self.assertEqual(card.body_text(), OPERATOR_BODY, "버린 글이 되살아나지 않았다")
        self.type_more(window, NL * 2 + support.ko_text(1100))
        self.press(window, "home")
        self.check_three_ways(window)
        self.dialog_key(window, "discard").click()
        self.idle(window)
        self.assertEqual((window.state.page, window.state.posts.edit_mode, self.marks(window)), ("home", "", ["today"]))
        self.visit(window, "posts")
        self.press_resume_line(window)
        self.check_read_form(window, project_id, 1)
        # ⑦ 다시 `글 고치기` → 본문을 늘린다 → 다른 메뉴(발행 기록) → 확인 → 저장 — 저장된 뒤에 간다(검토 중이던 Pages 는 '글 만듦' 으로 돌아간다)
        card = self.start_edit(window)
        self.assertEqual(card.body_text(), OPERATOR_BODY)
        card.body_input.moveCursor(QTextCursor.End)
        card.body_input.insertPlainText(NL * 2 + support.ko_text(1100))
        self.settle(4)
        self.press(window, "history")
        self.check_three_ways(window)
        self.assertTrue([label for label in [item.plain_text() for item in window.dialog.findChildren(UI.Label)] + [window.dialog.findChild(UI.DialogBody).plain_text()] if "GitHub Pages · 검토 중" in label])
        self.dialog_key(window, "save").click()
        self.wait_write(window)
        self.idle(window)
        self.assertEqual((window.state.page, window.dialog.is_open, window.state.posts.edit_mode, self.marks(window)), ("history", False, "", ["history"]))
        self.assertEqual((projects.show_project(ctx, project_id).revision, support.status_of(ctx, project_id)), (2, st.DRAFT_GENERATED))
        self.assertEqual(asked.count("show_dialog"), 0, "저장 확인창이 따로 한 번 더 뜨지 않았다 — 되돌아갈 플랫폼은 세 갈래 확인창 글에 이미 있었다")
        # ⑧ 돌아와 `이어서 보기` → 새 판·승인 상태 없음 → 다시 검토 → 막힘 없음 → 승인할 수 있다
        self.visit(window, "posts")
        self.press_resume_line(window)
        self.check_read_form(window, project_id, 2)
        self.assertEqual((window.state.posts.review, window.state.posts.approval()), (None, (False, "post_approve_why_none")))
        buttons = self.buttons(window.screen_widget)
        buttons[T["post_review_again"] if T["post_review_again"] in buttons else T["post_review_start"]].click()
        self.settle(6)
        form = window.post_pages_form
        self.assertEqual(form.inputs["category"].text(), "생활정보", "지난번에 쓴 값이 채워져 있다")
        form.inputs["image_url"].setText(RAW_FIELDS["image_url"])
        form.start_button.click()
        self.wait_write(window)
        review = self.ui(window).review
        self.assertTrue(review.buttons["approve"].isEnabled(), "다시 검토하면 승인할 수 있다")
        self.assertEqual(len(projects.list_projects(ctx)), 1, "같은 제목으로 다시 가져오지 않았다")
        self.assertEqual(asked.count("show_choice_dialog"), 4, "세 갈래 확인창은 누른 만큼만 — ④ ⑤ ⑥ ⑦ 에 한 번씩이고 그 밖에는 한 번도 뜨지 않았다")


in_both_worlds(PostEditNavAskQtTest, PostEditNavLeaveQtTest, PostEditNavPressQtTest, PostEditNavEscapeQtTest)


if __name__ == "__main__":
    unittest.main()
