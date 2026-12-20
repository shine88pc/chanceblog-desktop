"""Track A P3 성능 개선(D-1188)의 PySide6 화면 시험 — 화면 캐시(QStackedWidget), 시작 배경 읽기의 순차 실행, 사진 미리보기 공유 캐시.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 순수 캐시 시험은 `test_ui_photo_preview_cache.py` 가 CI 에서 돈다).

지키는 것:
  · 화면 캐시 — 다른 화면에서 돌아왔을 때 그 화면의 뷰모델이 그대로면 지난 위젯을 QStackedWidget 에서 그대로 쓴다.
  · 바뀐 화면(dirty)·같은 화면의 render() 는 그대로 SCREEN_BUILDERS 로 전부 새로 만든다(전체 재생성 경로 유지).
  · 시작 배경 읽기 셋(홈 불러오기 → 블로그 별명 → 연결 상태)은 첫 화면이 그려진 뒤 하나씩 차례로 시작한다.
  · 앱 창을 닫으면 사진 미리보기 공유 캐시를 비운다.
"""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from chanceblog_desktop.ui.core import photo_preview_cache, services  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen  # noqa: E402
    ui_offscreen.prepare_environment()
    from PySide6.QtWidgets import QStackedWidget  # noqa: E402
    from chanceblog_desktop.ui.qt import app as qapp  # noqa: E402
    from chanceblog_desktop.ui.qt import shell as shell_module  # noqa: E402


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class P3PerfBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def setUp(self):
        photo_preview_cache.clear_shared()
        self.errors = []
        self._hook = sys.excepthook
        sys.excepthook = lambda kind, value, trace: self.errors.append(f"{kind.__name__}: {value}")

    def tearDown(self):
        sys.excepthook = self._hook
        photo_preview_cache.clear_shared()
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=4):
        for _ in range(times):
            self.app.processEvents()

    def idle(self, window, seconds=10):
        state = window.state
        return ui_offscreen.wait_until(self.app, lambda: not (state.list_state == "loading" or state.runner.running("home-load") or state.runner.running("settings-load")
                                                              or state.posts.loading or state.posts.busy or state.candidates.loading or state.seeds.loading or state.blogs.loading
                                                              or state.history.loading or state.drafts.busy or state.drafts.store_busy), seconds)

    def make(self, **kwargs):
        window = shell_module.AppShell(services.FakeHomeProvider(), autoload=False, **kwargs)
        window.resize(1440, 900)
        window.show()
        self.addCleanup(window.close)
        window.reload()
        self.idle(window)
        self.settle()
        return window


class ScreenCacheTest(P3PerfBase):
    def test_the_body_is_a_qstacked_widget_and_an_unchanged_screen_is_reused_on_return(self):
        window = self.make()
        self.assertIsInstance(window.screen_pages, QStackedWidget)
        window.go("drafts")
        self.idle(window)
        self.settle()
        first = window.screen_widget
        self.assertEqual(window.state.page, "drafts")
        window.go("history")
        self.idle(window)
        self.settle()
        self.assertEqual(window.state.page, "history")
        window.go("drafts")                                                       # 바뀐 것 없음 → 지난 위젯을 그대로 쓴다
        self.assertIs(window.screen_widget, first, "뷰모델이 그대로면 화면을 다시 만들지 않는다")
        self.assertIs(window.screen_pages.currentWidget(), window._screen_cache["drafts"]["row"])
        self.assertIn("history", window._screen_cache, "방문한 화면은 스택에 남아 있다")

    def test_a_changed_screen_is_rebuilt_and_same_page_render_still_rebuilds(self):
        window = self.make()
        window.go("topics")
        self.idle(window)
        self.settle()
        first = window.screen_widget
        window.go("history")
        self.idle(window)
        self.settle()
        window.state.candidates.set_query("없는검색어-p3")                           # 돌아와 보니 바뀐 화면(dirty)
        window.go("topics")
        self.assertIsNot(window.screen_widget, first, "바뀐 화면은 새로 만든다")
        self.idle(window)
        self.settle()
        before = window.screen_widget
        window.render()                                                           # 같은 화면의 render() 는 전체 재생성 경로 그대로
        self.assertIsNot(window.screen_widget, before, "render() 는 화면을 전부 다시 만든다")
        self.assertEqual(window.screen_pages.count(), len(window._screen_cache), "스택에 옛 쪽이 쌓이지 않는다")

    def test_the_shown_tab_button_mark_follows_the_screen_on_cache_reuse(self):
        window = self.make()
        window.go("drafts")
        self.idle(window)
        self.settle()
        window.go("home")
        self.idle(window)
        self.settle()
        window.go("drafts")                                                       # 캐시 재사용 길도 사이드바 눌림 표시를 맞춘다
        self.assertEqual(window.state.page, "drafts")
        self.assertTrue(window.nav_buttons["write"].isChecked())
        self.assertFalse(window.nav_buttons["today"].isChecked())


class StartupStagingTest(P3PerfBase):
    def test_the_three_startup_reads_start_one_by_one_after_the_first_paint(self):
        calls = []
        with mock.patch.object(shell_module, "STARTUP_FIRST_PAINT_MS", 20), mock.patch.object(shell_module, "STARTUP_NEXT_READ_MS", 250):
            window = shell_module.AppShell(services.FakeHomeProvider(), autoload=True)
            window.resize(1366, 768)
            window.show()
            self.addCleanup(window.close)
            window.reload = lambda *_: calls.append("home")
            window._load_blog_names = lambda: calls.append("names")
            window.read_connections = lambda: calls.append("connections")
            self.assertEqual(calls, [], "창을 만든 바로 그때는 첫 화면만 그린다 — 배경 읽기는 아직 시작하지 않는다")
            self.assertTrue(ui_offscreen.wait_until(self.app, lambda: len(calls) >= 1, 5))
            self.assertEqual(calls, ["home"], "첫 배경 읽기는 홈 불러오기 하나뿐이다")
            self.assertTrue(ui_offscreen.wait_until(self.app, lambda: len(calls) == 3, 5))
            self.assertEqual(calls, ["home", "names", "connections"], "블로그 별명 → 연결 상태 순서로 하나씩 차례로 시작한다")
        self.assertGreater(shell_module.STARTUP_FIRST_PAINT_MS, 0)

    def test_a_window_without_autoload_never_starts_the_startup_reads(self):
        calls = []
        with mock.patch.object(shell_module, "STARTUP_FIRST_PAINT_MS", 10), mock.patch.object(shell_module, "STARTUP_NEXT_READ_MS", 10):
            window = shell_module.AppShell(services.FakeHomeProvider(), autoload=False)
            window.show()
            self.addCleanup(window.close)
            window.reload = lambda *_: calls.append("home")
            window._load_blog_names = lambda: calls.append("names")
            window.read_connections = lambda: calls.append("connections")
            ui_offscreen.wait_until(self.app, lambda: False, 0.15)
            self.assertEqual(calls, [])


class PreviewCacheCloseTest(P3PerfBase):
    def test_closing_the_app_window_clears_the_shared_preview_cache(self):
        window = self.make()
        shared = photo_preview_cache.shared()
        shared.put("C:/p3-close/photo.jpg", object())
        self.assertEqual(len(shared), 1)
        window.close()
        self.assertEqual(len(shared), 0, "앱 창을 닫으면 공유 미리보기 캐시의 참조를 놓는다")


if __name__ == "__main__":
    unittest.main()
