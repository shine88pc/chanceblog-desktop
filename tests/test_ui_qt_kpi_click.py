"""홈 KPI 카드 클릭 이동의 Qt 시험(offscreen) — 2026-12-29 운영자 요청(총괄 경유).

홈 상단 KPI 카드 4개(추천 주제·작성 완료·발행 완료·저장된 아이디어)를 마우스로 누르거나 키보드(Enter·Space)로 눌렀을 때
의도한 탭/메뉴로 옮겨 가는지 실제 화면 틀(`AppShell`)에서 확인한다. **PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 순수 규칙은 `test_ui_kpi_click_core`).
  · 추천 주제 → 주제 후보 탭(`topics`) · 작성 완료 → 글 검토 탭(`posts`) · 발행 완료 → 발행 기록(`history`) · 저장된 아이디어 → 주제 후보의 `보류` 거르기
  · 포커스(StrongFocus)·손가락 커서·가리킴 강조(QSS `QFrame[kpi="true"]:hover`)·읽기용 설명(`hint`)이 있다.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from chanceblog_desktop.content import candidates as legacy  # noqa: E402
from chanceblog_desktop.ui.core import services, text, tokens  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import board as board_module
    from chanceblog_desktop.ui.qt import shell as shell_module
    from chanceblog_desktop.ui.qt import theme

COLORS = tokens.palette()


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class QtBase(unittest.TestCase):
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

    def make(self, provider=None, size=(1366, 768)):
        window = shell_module.AppShell(provider or services.FakeHomeProvider(), autoload=False, clipboard=lambda _t: True)
        window.resize(*size)
        window.show()
        self.addCleanup(window.close)
        window.reload()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.list_state != "loading", 10))
        self.settle()
        focus = QApplication.focusWidget()
        if focus is not None:
            focus.clearFocus()
        self.settle(3)
        return window

    def cards(self, window):
        return window.screen_widget.findChildren(board_module.KpiCard)

    def card(self, window, key):
        return next(card for card in self.cards(window) if card.kpi["key"] == key)

    def focus(self, widget):
        window = widget.window()
        window.activateWindow()
        ui_offscreen.wait_until(self.app, window.isActiveWindow, 2)
        widget.setFocus(Qt.TabFocusReason)
        self.settle(2)
        self.assertIs(QApplication.focusWidget(), widget)

    def wait_topics(self, window):
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state in ("normal", "empty", "error"), 10))
        self.settle()


class KpiMouseClickTest(QtBase):
    def test_clicking_each_card_opens_the_screen_its_label_names(self):
        for key, screen, menu in (("topics", "topics", "today"), ("done", "posts", "today"), ("pub", "history", "history")):
            window = self.make()
            self.assertEqual(window.state.page, "home", key)
            QTest.mouseClick(self.card(window, key), Qt.LeftButton)
            self.settle()
            self.assertEqual(window.state.page, screen, key)
            self.assertEqual((window.state.menu_key(), window.nav_buttons[menu].isChecked()), (menu, True), key)
            window.close()

    def test_the_saved_ideas_card_shows_only_hold_candidates_in_the_topics_tab(self):
        window = self.make()
        QTest.mouseClick(self.card(window, "ideas"), Qt.LeftButton)
        self.settle()
        self.wait_topics(window)
        self.assertEqual((window.state.page, window.state.menu_key()), ("topics", "today"))
        self.assertEqual(window.state.candidates.status, legacy.HOLD)
        filters = window.state.candidates_view()["filters"]
        self.assertEqual([chip["key"] for chip in filters["status"] if chip["active"]], [legacy.HOLD])
        self.assertTrue(all(row.candidate.work_status == legacy.HOLD for row in window.state.candidates.found()))
        self.assertTrue(window.screen_widget.findChildren(board_module.KpiCard) == [])             # 홈이 아니라 주제 후보 화면이다
        window.close()

    def test_the_recommended_topics_card_clears_a_filter_left_on_the_topics_tab(self):
        window = self.make()
        window.state.candidates.status, window.state.candidates.query, window.state.candidates.channel = legacy.HOLD, "예시", "naver_a"
        QTest.mouseClick(self.card(window, "topics"), Qt.LeftButton)
        self.settle()
        self.wait_topics(window)
        self.assertEqual(window.state.page, "topics")
        self.assertEqual((window.state.candidates.channel, window.state.candidates.status, window.state.candidates.query), ("all", "all", ""))
        filters = window.state.candidates_view()["filters"]
        self.assertFalse(filters["active"])
        window.close()


class KpiKeyboardTest(QtBase):
    def test_enter_and_space_on_the_focused_card_move_to_the_same_screens(self):
        for key, screen in (("done", "posts"), ("pub", "history"), ("topics", "topics")):
            window = self.make()
            card = self.card(window, key)
            self.focus(card)
            QTest.keyClick(card, Qt.Key_Return)
            self.settle()
            self.assertEqual(window.state.page, screen, key)
            window.close()
        window = self.make()
        card = self.card(window, "ideas")
        self.focus(card)
        QTest.keyClick(card, Qt.Key_Space)
        self.settle()
        self.wait_topics(window)
        self.assertEqual((window.state.page, window.state.candidates.status), ("topics", legacy.HOLD))
        window.close()

    def test_the_rendered_card_has_the_hint_and_pointer_cursor(self):
        window = self.make()
        expected = {"topics": text.T["kpi_hint_topics"], "done": text.T["kpi_hint_done"], "pub": text.T["kpi_hint_pub"], "ideas": text.T["kpi_hint_ideas"]}
        for key, hint in expected.items():
            card = self.card(window, key)
            self.assertEqual((card.accessibleName(), card.accessibleDescription()), (card.kpi["a11y"], hint), key)
            self.assertEqual(card.cursor().shape(), Qt.PointingHandCursor, key)
            self.assertEqual(card.focusPolicy(), Qt.StrongFocus, key)
            self.assertEqual(card.property("focus_key"), "kpi:" + key, key)
            self.assertTrue(card.testAttribute(Qt.WA_Hover), key)
        window.close()


class KpiHoverStyleTest(unittest.TestCase):
    @unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
    def test_the_card_has_hover_and_focus_rules_and_focus_wins_over_hover(self):
        qss = theme.build_qss(COLORS)
        hover = f'QFrame[kpi="true"]:hover {{ background: {COLORS["surface_hover"]}; border-color: {COLORS["border_hover"]}; }}'
        focus = f'QFrame[kpi="true"]:focus, QFrame[kpi="true"]:hover:focus {{ border: {tokens.FOCUS_RING_PX}px solid {COLORS["border_focus"]}; }}'
        self.assertEqual(qss.count(hover), 1)
        self.assertEqual(qss.count(focus), 1)
        self.assertGreater(qss.index(focus), qss.index(hover))                                       # 가리키면서 포커스를 받으면 포커스 테두리(2px)가 이긴다


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class KpiHoverPixelTest(QtBase):
    def test_hover_changes_the_border_and_background_and_focus_shows_the_two_pixel_ring(self):
        window = self.make()
        card = self.cards(window)[0]
        focus = QApplication.focusWidget()
        if focus is not None:
            focus.clearFocus()
        self.settle(3)

        def colours():
            image = card.grab().toImage()
            middle = image.width() // 2
            return {"top0": image.pixelColor(middle, 0).name().upper(), "top1": image.pixelColor(middle, 1).name().upper(), "inside": image.pixelColor(2, image.height() // 2).name().upper()}

        self.assertEqual(colours()["top0"], COLORS["border"].upper())                                    # 기본 테두리 1px
        self.assertNotEqual(colours()["top1"], COLORS["border"].upper())
        card.setAttribute(Qt.WA_UnderMouse, True)
        card.update()
        self.settle(3)
        self.assertEqual((colours()["top0"], colours()["inside"]), (COLORS["border_hover"].upper(), COLORS["surface_hover"].upper()))    # 가리키면 진한 테두리와 밝은 바탕
        card.setAttribute(Qt.WA_UnderMouse, False)
        window.activateWindow()
        ui_offscreen.wait_until(self.app, window.isActiveWindow, 2)
        card.setFocus(Qt.TabFocusReason)
        self.settle(3)
        self.assertIs(QApplication.focusWidget(), card)
        self.assertEqual((colours()["top0"], colours()["top1"]), (COLORS["border_focus"].upper(),) * 2)                # 윗변 두 줄이 포커스 색(2px)
        card.setAttribute(Qt.WA_UnderMouse, True)
        card.update()
        self.settle(3)
        self.assertEqual((colours()["top0"], colours()["top1"]), (COLORS["border_focus"].upper(),) * 2)                 # 가리키면서 포커스를 받아도 포커스 테두리가 이긴다
        window.close()


if __name__ == "__main__":
    unittest.main()
