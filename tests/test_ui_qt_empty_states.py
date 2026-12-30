"""빈 화면 정리(D-1204)의 PySide6 시험 — 창을 띄우지 않고(offscreen) 확인한다. **PySide6 가 없으면 통째로 건너뛴다.**

지키는 것:
  1) 주제 후보 빈 화면에 왜 0개인지 한 줄과 바로 할 일 보조 단추(`후보 만들기`)가 보이고, 누르면 미리 보기 확인창이 뜬다(주요 단추는 머리의 하나뿐).
  2) 모두 점수 불일치로 빠진 경우 알림 줄과 빈 안내 카드가 같은 말을 두 번 하지 않는다 — 카드 한 번뿐이고 `블로그 관리 열기` 가 있다.
  3) 홈 추천 구역이 비었을 때 까닭 한 줄과 `주제 후보 보기` 단추가 보이고, 누르면 주제 후보 화면으로 간다 — 꺼짐이면 `블로그 관리 열기` 로 간다.
  4) 글쓰기 ① 단계의 후보가 0개일 때 안내 문장이 한 번만 나온다(위 안내·고르기 안내를 겹쳐 보이지 않는다).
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
    from PySide6.QtWidgets import QAbstractButton, QLabel
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module
    from chanceblog_desktop.ui.core.services import BoardData, ChannelRead, ListRead


class _SkippedProvider(cd.FakeCandidatesProvider):
    def _data(self):
        return cd.CandidatesData((), "ready", cd._sample_channels(), (), 3, 3, False)


class _OffBoardHome(services.FakeHomeProvider):
    def __init__(self):
        super().__init__(scenario="empty")
        channels = tuple(ChannelRead(key, f"블로그 {key}", False, "ok", "", ()) for key in services.HOME_CHANNELS)
        self.board = BoardData(channels, ListRead("ok", ()), ListRead("ok", ()), True)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class EmptyStatesQtTest(unittest.TestCase):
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

    def test_the_no_store_empty_card_shows_the_reason_and_a_make_action_that_starts_the_preview_dialog(self):
        window = self.make_topics(cd.FakeCandidatesProvider("no_store"))
        page = window.screen_widget
        labels = self.texts(page)
        self.assertIn(T["cand_empty_nostore_title"], labels)
        self.assertIn(T["cand_empty_nostore_desc"], labels)
        self.assertNotIn(T["board_rec_empty_desc"], labels)
        action = self.button(page, "cand-empty-make")
        self.assertIsNotNone(action)
        self.assertEqual(action.text(), T["cand_make"])
        self.assertEqual(action.accessibleName(), T["cand_empty_make_a11y"])
        self.assertEqual([b.text() for b in page.findChildren(QAbstractButton) if b.isVisible() and b.property("kind") == "primary"], [T["cand_make"]], "주요 단추는 머리의 하나뿐")
        QTest.mouseClick(action, Qt.LeftButton)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.dialog.is_open, 10), "바로 할 일 단추가 미리 보기 확인창을 연다")
        self.assertIn(T["cand_make_ok"], [button.text() for button in window.dialog.findChildren(QAbstractButton)])

    def test_all_skipped_is_said_once_in_the_card_with_the_blog_screen_action_and_no_warning_banner(self):
        window = self.make_topics(_SkippedProvider())
        page = window.screen_widget
        labels = self.texts(page)
        self.assertIn(T["cand_empty_skipped_title"], labels)
        self.assertIn(T["cand_empty_skipped_desc"], labels)
        self.assertNotIn(T["cand_skipped_note"].format(n=3), " ".join(label for label in labels), "알림 줄로 같은 말을 되풀이하지 않는다")
        action = self.button(page, "cand-empty-blogs")
        self.assertIsNotNone(action)
        self.assertEqual(action.text(), T["cand_prep_blogs"])

    def test_home_empty_recommend_shows_the_reason_and_a_button_to_the_topics_screen(self):
        window = shell_module.AppShell(services.FakeHomeProvider("empty"), connections=services.FakeConnectionsProvider(), autoload=False, clipboard=lambda value: True)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.reload()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.list_state != "loading", 10))
        self.settle()
        labels = self.texts(window.screen_widget)
        self.assertIn(T["board_rec_empty_desc"], labels)
        button = self.button(window.screen_widget, "home-rec:A")
        self.assertIsNotNone(button)
        self.assertEqual(button.text(), T["board_rec_action_topics"])
        self.assertEqual(button.accessibleName(), T["board_rec_action_topics_a11y"])
        QTest.mouseClick(button, Qt.LeftButton)
        self.settle(8)
        self.assertEqual(window.state.page, "topics")

    def test_home_off_channel_shows_the_reason_and_points_to_blog_management(self):
        window = shell_module.AppShell(_OffBoardHome(), connections=services.FakeConnectionsProvider(), autoload=False, clipboard=lambda value: True)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.reload()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.list_state != "loading", 10))
        self.settle()
        labels = self.texts(window.screen_widget)
        self.assertIn(T["board_rec_off"], labels)
        self.assertIn(T["board_rec_off_desc"], labels)
        button = self.button(window.screen_widget, "home-rec:A")
        self.assertEqual(button.text(), T["board_rec_action_blogs"])
        QTest.mouseClick(button, Qt.LeftButton)
        self.settle(8)
        self.assertEqual(window.state.page, "blogs")

    def test_the_write_step_one_with_zero_candidates_does_not_repeat_its_guidance(self):
        window = shell_module.AppShell(services.FakeHomeProvider(), candidates=cd.FakeCandidatesProvider("empty"), autoload=False, clipboard=lambda value: True)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.go("drafts")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        labels = self.texts(window.screen_widget)
        self.assertIn(T["cand_empty_none_desc"], labels, "왜 0개인지 한 줄이 보인다")
        self.assertNotIn(T["drf_wf_topics_note"], labels, "빈 안내 카드가 이미 말했으면 위 안내를 겹쳐 두지 않는다")
        self.assertNotIn(T["drf_wf_topics_none_picked"], labels, "고를 목록이 없는데 고르라고 하지 않는다")
        self.assertIsNotNone(self.button(window.screen_widget, "cand-empty-make"))


if __name__ == "__main__":
    unittest.main()
