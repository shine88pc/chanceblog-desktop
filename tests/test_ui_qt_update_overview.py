"""버전·업데이트 한눈 카드(D-1203)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 설정 화면 맨 위 카드와 `릴리스 페이지 열기` 를 확인한다.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다). 사용자의 브라우저·데이터 폴더·보관소는 건드리지 않는다(가짜 공급자·임시 폴더·가짜 열기 함수).

지키는 것:
  1) 스위치가 꺼진 기본 출하에서도 카드가 첫 화면에 보이고 지금 버전·최신 릴리스 안내·이 버전에 들어 있는 기능(기본 꺼짐 포함)·해시·서명 확인 상태·`릴리스 페이지 열기` 가 함께 보인다.
  2) `릴리스 페이지 열기` 는 공개 릴리스 페이지 주소 하나만 가짜 열기 함수에 넘기고, 못 열면 한 줄로 알린다.
  3) `NET_UPDATE_CHECK`·`UPDATE_APPLY`·`AI_ASK_DIRECT` 는 화면을 그린 뒤에도 꺼져 있다 — 화면 어디에도 스위치를 켜는 길이 없다.
  4) 마지막 확인 기록이 있으면 최신 릴리스 줄이 그 결과를 보여 준다.
  5) 가장 좁은 창(900×560)과 보통 창에서도 카드 글·단추가 잘리지 않는다.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.ui.core import open_state, open_url, services, text  # noqa: E402
from chanceblog_desktop.ui.core import version as app_version  # noqa: E402
from chanceblog_desktop.update.state import LastCheck  # noqa: E402

T = text.T
COMMIT7 = "abcdef0"
VERSION = app_version.VersionInfo("v1.4.2", "file", COMMIT7, app_version.PACKAGE_NOTICE)
LAST = LastCheck("2026-12-31T03:04:05Z", "AVAILABLE", "1.5.0", "")

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module


class _StatusHome(services.FakeHomeProvider):
    def __init__(self, last_check=None):
        super().__init__()
        self._last_check = last_check

    def update_status(self):
        from chanceblog_desktop.update.state import State
        return State(last_check=self._last_check)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class UpdateOverviewQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def make(self, home=None, size=(1440, 900), opener=None):
        self.opened = []
        if opener is None:
            def opener(url):
                self.opened.append(url)
                return True
        window = shell_module.AppShell(home or services.FakeHomeProvider(), connections=services.FakeConnectionsProvider(), version_info=VERSION, url_opener=opener)
        window.resize(*size)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.go("settings")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.conn_state != "loading", 10))
        self.settle()
        return window

    @staticmethod
    def labels(window):
        return [label.plain_text() if isinstance(label, UI.Label) else label.text() for label in window.screen_widget.findChildren(QLabel)]

    def release_button(self, window):
        return next((w for w in window.screen_widget.findChildren(QAbstractButton) if w.property("focus_key") == "about-release"), None)

    def test_the_card_shows_the_version_latest_features_verify_and_the_release_button_with_the_switches_off(self):
        window = self.make()
        labels = self.labels(window)
        self.assertIn(T["upd_overview_title"], labels)
        self.assertIn(f"v1.4.2 · 커밋 {COMMIT7}", labels)
        self.assertIn(T["upd_overview_latest"], labels)
        self.assertIn(T["upd_overview_latest_never_off"], labels)
        self.assertIn(T["upd_overview_features"], labels)
        for name in (T["upd_feat_single_step"], T["upd_feat_picture_draft"], T["upd_feat_image_request"], T["upd_feat_shorts_send"]):
            self.assertIn(f"{name} · {T['upd_feat_included']}", labels)
        for name in (T["upd_feat_ai_direct"], T["upd_feat_update_check"], T["upd_feat_update_apply"]):
            self.assertIn(f"{name} · {T['upd_feat_off_default']}", labels)
        self.assertIn(T["upd_overview_verify"], labels)
        self.assertIn(T["upd_verify_package_ok"].format(commit=COMMIT7), labels)
        self.assertIn(app_version.PACKAGE_NOTICE, labels)
        self.assertIn(T["upd_verify_update_rule"], labels)
        button = self.release_button(window)
        self.assertIsNotNone(button)
        self.assertEqual(button.text(), T["upd_open_release"])
        self.assertEqual(button.accessibleName(), T["upd_overview_release_a11y"])
        self.assertTrue(button.isVisible())
        self.assertIs(capabilities.NET_UPDATE_CHECK, False)
        self.assertIs(capabilities.UPDATE_APPLY, False)
        self.assertIs(capabilities.AI_ASK_DIRECT, False)

    def test_clicking_the_release_button_opens_only_the_public_release_page(self):
        window = self.make()
        button = self.release_button(window)
        QTest.mouseClick(button, Qt.LeftButton)
        self.settle()
        self.assertEqual(self.opened, [open_url.release_page_url()])
        self.assertEqual(open_url.check_open_url(self.opened[0]), open_url.KIND_RELEASE)
        self.assertEqual(window.toast.text(), "")                                     # 성공하면 토스트 없음

    def test_a_failed_open_says_so_in_one_line(self):
        window = self.make(opener=lambda url: False)
        QTest.mouseClick(self.release_button(window), Qt.LeftButton)
        self.settle()
        self.assertEqual(window.toast.text(), T["upd_overview_release_failed"])

    def test_a_last_check_result_is_shown_in_the_latest_line(self):
        window = self.make(home=_StatusHome(LAST))
        labels = self.labels(window)
        self.assertIn(T["upd_overview_latest_available"].format(version="v1.5.0"), labels)
        self.assertIn(T["upd_overview_last_checked"].format(when="2026-12-31 03:04:05 (UTC)"), labels)

    def test_the_card_is_visible_while_the_connection_data_is_loading_and_in_error_state(self):
        slow = services.FakeConnectionsProvider(delay=2)
        window = shell_module.AppShell(services.FakeHomeProvider(), connections=slow, version_info=VERSION, url_opener=lambda url: True)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.go("settings")
        self.assertEqual(window.state.conn_state, "loading")
        self.assertIn(T["upd_overview_title"], self.labels(window))
        self.assertIn(f"v1.4.2 · 커밋 {COMMIT7}", self.labels(window))
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.conn_state != "loading", 10))
        self.settle()
        self.assertIn(T["upd_overview_title"], self.labels(window))

    def test_no_clipping_and_no_horizontal_scroll_at_the_smallest_and_usual_window(self):
        for size in ((900, 560), (1366, 768)):
            window = self.make(size=size)
            self.settle()
            self.assertEqual(window.scroll.horizontalScrollBar().maximum(), 0, size)
            self.assertEqual(ui_offscreen.find_clipping(window), [], size)

    def test_the_card_has_an_accessible_name_and_the_reading_text_has_no_switch_names(self):
        window = self.make()
        expected = f"{T['upd_overview_a11y']}, {T['upd_overview_version']} v1.4.2 · 커밋 {COMMIT7}, {T['upd_overview_latest']} {T['upd_overview_latest_never_off']}"
        card_names = [w.accessibleName() for w in window.screen_widget.findChildren(QWidget) if w.accessibleName() == expected]
        self.assertEqual(len(card_names), 1)
        visible = " ".join(label.plain_text() if isinstance(label, UI.Label) else label.text() for label in window.screen_widget.findChildren(QLabel) if label.isVisible())
        for switch in capabilities.SWITCH_NAMES:
            self.assertNotIn(switch, visible)
        heard = " ".join(w.accessibleName() for w in window.screen_widget.findChildren(QWidget))
        self.assertIn(T["upd_overview_release_a11y"], heard)


if __name__ == "__main__":
    unittest.main()
