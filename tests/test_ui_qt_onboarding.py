"""첫 실행 연결 마법사(D-1204)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 확인한다. **PySide6 가 없으면 통째로 건너뛴다.**

지키는 것:
  1) 아직 마치지 않았으면 앱을 처음 켰을 때 저절로 열린다 — 마쳤거나 진짜 공급자가 아니면(예시·시험) 열리지 않는다.
  2) 한 화면에서 단계를 순서대로 본다 — 진행(1/4)·설명·단계 목록(✓ ● ○)·이전/다음·바로 갈 화면·건너뛰기·마치기.
  3) 건너뛰기·Esc 는 저장하지 않고 닫으며, 마치기는 마지막 단계에서만 공급자에 적는다(`onboarding.json` 은 시험하지 않는다 — 순수 시험이 따로 본다).
  4) 바로 갈 화면 단추는 기존 화면(블로그 관리·설정)으로만 옮기고 마법사를 닫는다.
  5) 설정 화면의 `연결 마법사 다시 열기` 는 마친 뒤에도 다시 연다.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from chanceblog_desktop.ui.core import services, text  # noqa: E402

T = text.T
HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QLabel
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module


class _OnboardingHome(services.FakeHomeProvider):
    """진짜 앱처럼 `onboarding_done`·`mark_onboarding_done` 을 가진 가짜 공급자 — 파일은 건드리지 않는다."""

    def __init__(self, done=False, mark_result=True):
        super().__init__()
        self.done, self.mark_result, self.marked = done, mark_result, 0

    def onboarding_done(self):
        return self.done

    def mark_onboarding_done(self):
        self.marked += 1
        if self.mark_result:
            self.done = True
        return self.mark_result


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class OnboardingQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def make(self, home, autoload=True, size=(1366, 768)):
        window = shell_module.AppShell(home, connections=services.FakeConnectionsProvider(), autoload=autoload, clipboard=lambda value: True)
        window.resize(*size)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        return window

    @staticmethod
    def labels(widget):
        return [label.plain_text() if isinstance(label, UI.Label) else label.text() for label in widget.findChildren(QLabel)]

    @staticmethod
    def buttons(widget):
        return {button.property("focus_key"): button for button in widget.findChildren(QAbstractButton) if button.property("focus_key")}

    def test_first_run_opens_the_wizard_by_itself_with_the_first_step_and_four_buttons(self):
        home = _OnboardingHome(done=False)
        window = self.make(home)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.dialog.is_open, 10), "첫 실행에는 마법사가 저절로 열린다")
        self.settle(4)
        labels = self.labels(window.dialog)
        self.assertIn(T["onb_title"], labels)
        body = "\n".join(labels)
        self.assertIn("1/4단계 · 블로그 준비", body)
        self.assertIn(T["onb_step_blog_desc"], body)
        self.assertIn("● 1. " + T["onb_step_blog_title"], body)
        self.assertIn("○ 4. " + T["onb_step_telegram_title"], body)
        buttons = self.buttons(window.dialog)
        self.assertEqual(sorted(buttons), ["dialog-action", "dialog-next", "dialog-skip"], "첫 단계에는 이전이 없다")
        self.assertEqual(buttons["dialog-next"].text(), T["onb_next"])
        self.assertEqual(buttons["dialog-skip"].text(), T["onb_skip"])
        self.assertEqual(buttons["dialog-action"].text(), T["onb_action_blogs"])
        self.assertEqual(home.marked, 0)

    def test_a_finished_user_or_the_example_screen_never_gets_the_wizard_opened(self):
        done = _OnboardingHome(done=True)
        window = self.make(done)
        self.settle(10)
        self.assertFalse(window.dialog.is_open, "이미 마친 사람에게는 저절로 열지 않는다")
        self.assertFalse(window.onboarding_needed())
        sample = self.make(services.FakeHomeProvider())                                  # onbording_done 이 없는 공급자 — 예시 화면·시험
        self.settle(10)
        self.assertFalse(sample.dialog.is_open, "예시 화면·가짜 공급자에는 마법사가 없다")
        self.assertFalse(sample.onboarding_needed())

    def test_next_and_prev_walk_the_steps_and_finish_only_closes_and_saves_once(self):
        home = _OnboardingHome(done=False)
        window = self.make(home)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.dialog.is_open, 10))
        self.settle(4)
        QTest.mouseClick(self.buttons(window.dialog)["dialog-next"], Qt.LeftButton)
        self.settle(4)
        body = "\n".join(self.labels(window.dialog))
        self.assertIn("2/4단계 · 구글 AI 키 (선택)", body)
        self.assertIn(T["onb_step_ai_desc"], body)
        self.assertIn("✓ 1. " + T["onb_step_blog_title"], body)
        self.assertIn("dialog-prev", self.buttons(window.dialog))
        self.assertEqual(self.buttons(window.dialog)["dialog-action"].text(), T["onb_action_settings"])
        QTest.mouseClick(self.buttons(window.dialog)["dialog-prev"], Qt.LeftButton)
        self.settle(4)
        self.assertIn("1/4단계 · 블로그 준비", "\n".join(self.labels(window.dialog)))
        for expected in ("2/4단계", "3/4단계", "4/4단계"):
            QTest.mouseClick(self.buttons(window.dialog)["dialog-next"], Qt.LeftButton)
            self.settle(4)
            self.assertIn(expected, "\n".join(self.labels(window.dialog)), expected)
        buttons = self.buttons(window.dialog)
        self.assertIn("dialog-finish", buttons)
        self.assertEqual(buttons["dialog-finish"].text(), T["onb_finish"])
        self.assertNotIn("dialog-next", buttons)
        QTest.mouseClick(buttons["dialog-finish"], Qt.LeftButton)
        self.settle(6)
        self.assertFalse(window.dialog.is_open)
        self.assertEqual(home.marked, 1, "마치기는 공급자에 한 번만 적는다")
        self.assertTrue(home.done)
        self.assertFalse(window.onboarding_needed())

    def test_skipping_or_escape_closes_without_saving_and_next_launch_shows_it_again(self):
        home = _OnboardingHome(done=False)
        window = self.make(home)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.dialog.is_open, 10))
        self.settle(4)
        QTest.mouseClick(self.buttons(window.dialog)["dialog-skip"], Qt.LeftButton)
        self.settle(6)
        self.assertFalse(window.dialog.is_open)
        self.assertEqual(home.marked, 0, "건너뛰기는 저장하지 않는다")
        self.assertFalse(home.done)
        self.assertTrue(window.onboarding_needed(), "다음에 앱을 열면 다시 보인다")
        window.show_onboarding()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        window.escape()
        self.settle(4)
        self.assertFalse(window.dialog.is_open)
        self.assertEqual(home.marked, 0, "Esc 도 저장하지 않는다")

    def test_the_action_button_closes_the_wizard_and_goes_to_the_existing_screen_only(self):
        home = _OnboardingHome(done=False)
        window = self.make(home)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.dialog.is_open, 10))
        self.settle(4)
        QTest.mouseClick(self.buttons(window.dialog)["dialog-action"], Qt.LeftButton)
        self.settle(8)
        self.assertFalse(window.dialog.is_open)
        self.assertEqual(window.state.page, "blogs", "블로그 준비 단계는 블로그 관리로 간다")
        self.assertEqual(home.marked, 0)
        other = self.make(_OnboardingHome(done=False))
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: other.dialog.is_open, 10))
        self.settle(4)
        QTest.mouseClick(self.buttons(other.dialog)["dialog-next"], Qt.LeftButton)
        self.settle(4)
        QTest.mouseClick(self.buttons(other.dialog)["dialog-action"], Qt.LeftButton)
        self.settle(8)
        self.assertFalse(other.dialog.is_open)
        self.assertEqual(other.state.page, "settings", "AI 키 단계는 설정으로 간다")
        self.assertEqual(other.state.settings_tab, "basic")

    def test_a_failed_save_says_so_in_one_line(self):
        home = _OnboardingHome(done=False, mark_result=False)
        window = self.make(home)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.dialog.is_open, 10))
        self.settle(4)
        for _ in range(3):
            QTest.mouseClick(self.buttons(window.dialog)["dialog-next"], Qt.LeftButton)
            self.settle(4)
        QTest.mouseClick(self.buttons(window.dialog)["dialog-finish"], Qt.LeftButton)
        self.settle(6)
        self.assertFalse(window.dialog.is_open)
        self.assertEqual(window.toast.text(), T["onb_save_failed"])

    def test_settings_has_the_reopen_card_and_it_opens_the_wizard_even_after_finishing(self):
        home = _OnboardingHome(done=True)
        window = self.make(home)
        self.settle(10)
        window.go("settings")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.conn_state != "loading", 10))
        self.settle(4)
        reopen = [button for button in window.screen_widget.findChildren(QAbstractButton) if button.property("focus_key") == "onboarding-open"]
        self.assertEqual(len(reopen), 1, "설정 화면에 다시 열기 단추가 하나 있다")
        self.assertEqual(reopen[0].text(), T["onb_entry_open"])
        self.assertEqual(reopen[0].accessibleName(), T["onb_entry_open_a11y"])
        QTest.mouseClick(reopen[0], Qt.LeftButton)
        self.settle(6)
        self.assertTrue(window.dialog.is_open, "마친 뒤에도 설정에서 다시 연다")
        self.assertIn("1/4단계 · 블로그 준비", "\n".join(self.labels(window.dialog)))
        self.assertEqual(home.marked, 0, "다시 여는 것은 파일 값을 바꾸지 않는다")
        self.assertEqual([label for label in self.labels(window.screen_widget) if label == T["onb_entry_title"]][:1], [T["onb_entry_title"]])


if __name__ == "__main__":
    unittest.main()
