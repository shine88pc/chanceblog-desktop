"""관심 주제 선택사항 전환(D-1210)의 PySide6 시험 — 창을 띄우지 않고(offscreen) 확인한다. **PySide6 가 없으면 통째로 건너뛴다.**

지키는 것:
  1) 관심 주제(승인한 Seed)가 없어 `후보 만들기` 미리 보기가 `no_seed` 로 멈추면, 준비 안내 카드에 **직접 주제 입력 칸**과 `이 주제로 후보 만들기` 단추가 보인다.
  2) 빈 낱말로 누르면 확인창 없이 알림만 남기고, 낱말을 적어 누르면 확인창이 먼저 뜬다(처음 포커스는 취소). 취소하면 아무것도 쓰지 않고, 확인을 눌러야만 공급자의 직접 주제 만들기가 한 번 불린다.
  3) 만들고 나면 목록을 다시 읽어 새 후보 카드가 보이고 준비 안내는 사라진다.
  4) 글쓰기 ① 단계(초안 작성 시작)에서도 같은 준비 안내 카드와 직접 주제 입력이 보인다 — 관심 주제 없이도 후보를 만들어 초안을 시작할 수 있다.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from chanceblog_desktop.ui.core import candidates as cd, services, text  # noqa: E402

T = text.T
HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ManualTopicQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    @staticmethod
    def texts(widget):
        return [label.plain_text() if isinstance(label, UI.Label) else label.text() for label in widget.findChildren(QLabel)]

    @staticmethod
    def button(root, key):
        found = [button for button in root.findChildren(QAbstractButton) if button.property("focus_key") == key]
        return found[0] if len(found) == 1 else None

    def make_topics(self, provider):
        window = shell_module.AppShell(services.FakeHomeProvider(), candidates=provider, autoload=False, clipboard=lambda value: True)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.go("topics")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        return window

    def open_prep(self, window):
        QTest.mouseClick(self.button(window.screen_widget, "cand-make"), Qt.LeftButton)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.preview is not None and not window.state.candidates.busy, 10))
        self.settle()
        self.assertTrue(hasattr(window.screen_widget, "prep_card"), "관심 주제가 없으면 준비 안내 카드가 뜬다")
        return window.screen_widget.prep_card

    def dialog_button(self, window, label):
        found = [button for button in window.dialog.findChildren(QAbstractButton) if button.text() == label]
        self.assertEqual(len(found), 1, label)
        return found[0]

    def test_a_direct_topic_from_the_candidates_screen_confirms_first_and_then_adds_the_candidate(self):
        provider = cd.FakeCandidatesProvider("lacking")
        window = self.make_topics(provider)
        card = self.open_prep(window)
        labels = self.texts(card)
        self.assertIn("· " + T["cand_prep_no_seed"], labels)
        self.assertEqual((card.manual_edit.placeholderText(), card.manual_edit.accessibleName()), (T["cand_manual_placeholder"], T["cand_manual_a11y"]))
        self.assertEqual((card.manual_button.text(), card.manual_button.isEnabled()), (T["cand_manual_button"], True))
        self.assertEqual(self.texts(card).count(T["cand_manual_hint"]), 1)
        self.assertEqual([b.text() for b in card.buttons], ["관심 주제 관리 열기", "블로그 관리 열기", "닫기"], "기존 이동 단추는 그대로")
        QTest.mouseClick(card.manual_button, Qt.LeftButton)
        self.settle(4)
        self.assertFalse(window.dialog.is_open, "빈 낱말은 확인창을 열지 않는다")
        self.assertEqual(window.state.candidates.notice, ("error", T["cand_manual_empty"]))
        card.manual_edit.setText("  예시 주제   낱말 ")
        QTest.mouseClick(card.manual_button, Qt.LeftButton)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.dialog.is_open, 10), "낱말을 적으면 확인창이 먼저 뜬다")
        self.assertIn(T["cand_manual_title"].format(topic="예시 주제 낱말"), self.texts(window.dialog))
        self.settle(4)
        self.assertEqual(self.dialog_button(window, T["cand_manual_cancel"]).hasFocus(), True, "처음 포커스는 취소")
        QTest.mouseClick(self.dialog_button(window, T["cand_manual_cancel"]), Qt.LeftButton)
        self.settle(6)
        self.assertFalse(window.dialog.is_open)
        self.assertNotIn("manual", provider.calls, "취소하면 아무것도 쓰지 않는다")
        self.assertIsNone(window.state.candidates.manual_asked)
        self.assertIn("· " + T["cand_prep_no_seed"], self.texts(window.screen_widget.prep_card))
        window.screen_widget.prep_card.manual_edit.setText("예시 주제 낱말")
        QTest.mouseClick(window.screen_widget.prep_card.manual_button, Qt.LeftButton)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.dialog.is_open, 10))
        self.settle(4)
        QTest.mouseClick(self.dialog_button(window, T["cand_manual_ok"]), Qt.LeftButton)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: "manual" in provider.calls, 10))
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: not window.state.candidates.busy and window.state.candidates.preview is None, 10))
        self.settle(8)
        self.assertEqual(provider.calls.count("manual"), 1)
        self.assertEqual(provider.topic, "예시 주제 낱말")
        self.assertFalse(hasattr(window.screen_widget, "prep_card"), "만든 뒤에는 준비 안내가 사라진다")
        self.assertIn("예시 주제 낱말", self.texts(window.screen_widget), "만든 후보 카드가 목록에 보인다")
        self.assertEqual(window.state.candidates.notice, ("ok", T["cand_made"].format(n=1)))

    def test_a_direct_topic_is_offered_when_seeds_exist_but_nothing_new_is_left(self):
        """관심 주제가 있어도 지금 새로 만들 후보가 없으면(`none`) 직접 주제 입력 칸이 보이고, 그 낱말로 후보를 더한다(D-1212 — v1.4.4 실기 버그)."""
        provider = cd.FakeCandidatesProvider("lacking", lacks=("none",))
        window = self.make_topics(provider)
        card = self.open_prep(window)
        labels = self.texts(card)
        self.assertIn("· " + T["cand_prep_none"], labels)
        self.assertNotIn("· " + T["cand_prep_no_seed"], labels)
        self.assertEqual((card.manual_edit.placeholderText(), card.manual_edit.accessibleName()), (T["cand_manual_placeholder"], T["cand_manual_a11y"]))
        self.assertEqual((card.manual_button.text(), card.manual_button.isEnabled()), (T["cand_manual_button"], True))
        card.manual_edit.setText("겨울 가습기")
        QTest.mouseClick(card.manual_button, Qt.LeftButton)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.dialog.is_open, 10), "낱말을 적으면 확인창이 먼저 뜬다")
        self.settle(4)
        self.assertEqual(self.dialog_button(window, T["cand_manual_cancel"]).hasFocus(), True, "처음 포커스는 취소")
        QTest.mouseClick(self.dialog_button(window, T["cand_manual_ok"]), Qt.LeftButton)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: "manual" in provider.calls, 10))
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: not window.state.candidates.busy and window.state.candidates.preview is None, 10))
        self.settle(8)
        self.assertEqual(provider.calls.count("manual"), 1)
        self.assertEqual(provider.topic, "겨울 가습기")
        self.assertFalse(hasattr(window.screen_widget, "prep_card"), "만든 뒤에는 준비 안내가 사라진다")
        self.assertIn("겨울 가습기", self.texts(window.screen_widget), "만든 후보 카드가 목록에 보인다")
        self.assertEqual(window.state.candidates.notice, ("ok", T["cand_made"].format(n=1)))

    def test_the_write_step_one_offers_the_direct_topic_field_when_nothing_new_is_left(self):
        provider = cd.FakeCandidatesProvider("lacking", lacks=("none",))
        window = shell_module.AppShell(services.FakeHomeProvider(), candidates=provider, autoload=False, clipboard=lambda value: True)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.go("drafts")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        self.assertEqual(window.state.write_step, 1)
        make = self.button(window.screen_widget, "cand-empty-make")
        self.assertIsNotNone(make)
        QTest.mouseClick(make, Qt.LeftButton)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.preview is not None and not window.state.candidates.busy, 10))
        self.settle()
        edits = [edit for edit in window.screen_widget.findChildren(QLineEdit) if edit.accessibleName() == T["cand_manual_a11y"]]
        self.assertEqual(len(edits), 1, "글쓰기 ① 에서도 직접 주제 입력 칸이 보인다")
        self.assertIsNotNone(self.button(window.screen_widget, "cand-manual:make"))
        self.assertIn("· " + T["cand_prep_none"], self.texts(window.screen_widget))

    def test_the_write_step_one_shows_the_same_direct_topic_prep_card(self):
        provider = cd.FakeCandidatesProvider("lacking")
        window = shell_module.AppShell(services.FakeHomeProvider(), candidates=provider, autoload=False, clipboard=lambda value: True)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.go("drafts")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        self.assertEqual(window.state.write_step, 1)
        make = self.button(window.screen_widget, "cand-empty-make")
        self.assertIsNotNone(make, "후보가 없으면 빈 안내 카드의 후보 만들기 단추가 있다")
        QTest.mouseClick(make, Qt.LeftButton)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.preview is not None and not window.state.candidates.busy, 10))
        self.settle()
        edits = [edit for edit in window.screen_widget.findChildren(QLineEdit) if edit.accessibleName() == T["cand_manual_a11y"]]
        self.assertEqual(len(edits), 1, "글쓰기 ① 에서도 직접 주제 입력 칸이 보인다")
        self.assertIsNotNone(self.button(window.screen_widget, "cand-manual:make"))
        self.assertIn("· " + T["cand_prep_no_seed"], self.texts(window.screen_widget))
        self.assertNotIn(T["cand_prep_no_channel"], " ".join(self.texts(window.screen_widget)))


if __name__ == "__main__":
    unittest.main()
