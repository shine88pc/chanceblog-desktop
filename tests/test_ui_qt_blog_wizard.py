"""블로그 추가 단계 화면(UXREG-B)의 PySide6 시험 — 창을 띄우지 않고(offscreen) 가짜 공급자로 단계 흐름을 끝까지 본다.

지키는 것: 뷰모델 표본 34개 전수 그리기 · 종류→API 카드→로그인→주소→채움→저장·연결→완료 흐름 · 다시 하기·뒤로 · 주소 오류 표시 ·
목록 선택 · 고급 번호 접힘 · 작업 중 취소 · exit(write·blogs) 이동 · 메뉴 재진입 restart · 기존 방식(fallback) · 칸 편집 중 글·커서 유지.
**PySide6 가 없으면 통째로 건너뛴다.** 실제 파일·보관소·접속은 건드리지 않는다(가짜 공급자·가짜 선택기·가짜 열기).
"""
import importlib.util
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from chanceblog_desktop.ui.core import blog_wizard_fake as fake  # noqa: E402
from chanceblog_desktop.ui.core import blogs, services, text  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobCancelled  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QAbstractButton, QApplication
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import shell as shell_module
    from chanceblog_desktop.ui.qt.blog_wizard_screen import BlogWizardPanel

T = text.T


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class PanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def test_every_sample_view_renders(self):
        panels = []
        views = fake.SAMPLE_VIEWS
        self.assertEqual(len(views), 34)
        for name, view in views.items():
            with self.subTest(name=name):
                panel = BlogWizardPanel(view, on_fallback=lambda: None, on_leave=lambda: None)
                panels.append(panel)
                panel.resize(720, 900)
                panel.show()
                self.app.processEvents()
                self.assertEqual(len(panel.step_rows), len(view["steps"]))
                self.assertEqual(panel.headline.plain_text(), view["headline"])
                self.assertEqual(len(panel.buttons), len(view["actions"]))
                for action, button in zip(view["actions"], panel.buttons):
                    self.assertEqual(button.isEnabled(), bool(action["enabled"]))
                    self.assertTrue(button.accessibleName())
                if view["notice"]:
                    self.assertIsNotNone(panel.notice_bar)
                    self.assertEqual(panel.notice_bar.text.plain_text(), view["notice"]["text"])
                if view["working"]:
                    self.assertEqual(panel.working_label.plain_text(), view["working_text"])
                self.assertEqual(bool(panel.confirm_box), bool(view["confirm"]))
                self.assertEqual(bool(panel.done_box), bool(view["done"]))
                panel.hide()

    def test_address_error_keeps_typed_text(self):
        view = fake.SAMPLE_VIEWS["address_problem"]
        panel = BlogWizardPanel(view)
        panel.resize(720, 900)
        panel.show()
        self.app.processEvents()
        self.assertEqual(panel.fields["address"].text(), view["fields"]["address"]["text"])
        self.assertEqual(panel.notice_bar.level, "error")
        panel.hide()

    def test_number_is_in_advanced_fold(self):
        view = fake.SAMPLE_VIEWS["fill_found"]
        panel = BlogWizardPanel(view)
        panel.resize(720, 900)
        panel.show()
        self.app.processEvents()
        self.assertFalse(panel.fields["number"].isVisibleTo(panel))          # 처음에는 접혀 있다
        fold = next(widget for widget in panel.findChildren(type(panel.fallback_button or panel.buttons[0]))
                    if widget.property("focus_key") == "blogwiz:fold:number")
        fold.click()
        self.app.processEvents()
        self.assertTrue(panel.fields["number"].isVisibleTo(panel))
        self.assertEqual(panel.fields["number"].text(), view["fields"]["number"]["text"])
        panel.hide()


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ShellFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def setUp(self):
        self.errors = []
        self._hook = sys.excepthook
        sys.excepthook = lambda kind, value, trace: self.errors.append(f"{kind.__name__}: {value}")
        self.opened = []
        self.picked = []

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def make(self, wizard=None, provider=None):
        window = shell_module.AppShell(
            services.FakeHomeProvider(), blogs=provider or blogs.FakeBlogsProvider(),
            blog_wizard=wizard or fake.FakeWizardProvider(keys=("blogger_en",)),
            file_picker=lambda parent, title, filters: self.picked.append(title) or "C:/예시/client.json",
            url_opener=lambda url: self.opened.append(url) or True, autoload=False)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(self.close_window, window)
        self.settle()
        window.activateWindow()
        window.go("blogs")
        ui_offscreen.wait_until(self.app, lambda: window.state.blogs.state != "loading" and not window.state.blogs.loading, 10)
        self.settle()
        return window

    def close_window(self, window):
        window._close_confirmed = True
        window.close()

    def panel(self, window):
        return window.screen_widget.blogs_ui.wizard_panel

    def wait_step(self, window, step):
        arrived = ui_offscreen.wait_until(self.app, lambda: window.blog_wizard_open and self.panel(window) is not None
                                and window.blog_wizard_view()["current"] == step
                                and not window.blog_wizard_view()["working"]
                                and self.panel(window).view["current"] == step
                                and not self.panel(window).view["working"], 10)
        self.assertTrue(arrived, f"단계 {step} 에 닿지 못했다(지금 {window.blog_wizard_view()['current']})")
        self.settle()
        return self.panel(window)

    def dialog_button(self, window, label):
        return next(button for button in window.dialog.findChildren(QAbstractButton) if button.text() == label)

    def dialog_texts(self, window):
        return {label.plain_text() for label in window.dialog.findChildren(UI.Label)}

    def click(self, panel, focus_key):
        button = panel.action_buttons[focus_key]
        self.assertTrue(button.isEnabled(), focus_key)
        button.click()
        self.settle()

    def open_wizard(self, window):
        window.screen_widget.blogs_ui.add_card.activated.emit()
        return self.wait_step(window, "kind")

    def to_fill(self, window, address=fake.SAMPLE_ADDRESS):
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:blogger")
        panel = self.wait_step(window, "key")
        self.click(panel, "blogwiz:act:choose_key_card:blogger_en")
        panel = self.wait_step(window, "login")
        self.click(panel, "blogwiz:act:login")
        panel = self.wait_step(window, "address")
        panel.fields["address"].setText(address)
        self.click(panel, "blogwiz:act:submit_address")
        return self.wait_step(window, "fill")

    def test_add_card_opens_steps_and_full_blogger_flow_to_write(self):
        window = self.make()
        panel = self.to_fill(window)
        self.assertEqual(panel.fields["name"].text(), "예시 블로그")          # 주소로 목록에서 찾아 이름·번호를 채웠다
        self.assertEqual(panel.fields["number"].text(), "1234567890")
        self.assertEqual(len(self.picked), 0)                                # 키 단계는 카드 고르기만 한다 — 파일 고르기는 없다
        self.assertEqual(window.state.blog_wizard_provider.calls.count("login"), 1)   # 로그인은 공급자 위임(열기 함수는 요청에 실린다)
        self.click(panel, "blogwiz:act:register")
        panel = self.wait_step(window, "save")
        self.assertIsNotNone(panel.confirm_box)                              # 저장 뒤 연결 확인 상자
        self.click(panel, "blogwiz:act:confirm_blog")
        panel = self.wait_step(window, "done")
        self.assertIsNotNone(panel.done_box)
        self.click(panel, "blogwiz:act:go_write")
        self.settle()
        self.assertEqual(window.state.page, "drafts")                        # exit write 이동
        self.assertFalse(window.blog_wizard_open)

    def test_back_and_redo(self):
        window = self.make()
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:github")
        panel = self.wait_step(window, "address")
        self.click(panel, "blogwiz:act:back")
        panel = self.wait_step(window, "kind")
        self.click(panel, "blogwiz:act:choose_kind:naver")
        panel = self.wait_step(window, "address")
        self.assertIn("kind", panel.redo_buttons)
        panel.redo_buttons["kind"].click()
        self.wait_step(window, "kind")

    def test_address_problem_shows_error_and_keeps_text(self):
        window = self.make(wizard=fake.FakeWizardProvider(keys=("blogger_ko",), logins=("blogger_ko",)))
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:blogger")
        panel = self.wait_step(window, "address")
        panel.fields["address"].setText("https://user:pass@example-one.blogspot.com/")
        self.click(panel, "blogwiz:act:submit_address")
        panel = self.wait_step(window, "address")
        self.assertIsNotNone(panel.notice_bar)
        self.assertEqual(panel.notice_bar.level, "error")
        self.assertIn("user:pass", panel.fields["address"].text())

    def test_not_found_address_offers_list_pick(self):
        window = self.make(wizard=fake.FakeWizardProvider(keys=("blogger_ko",), logins=("blogger_ko",)))
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:blogger")
        panel = self.wait_step(window, "address")
        panel.fields["address"].setText(fake.NOT_FOUND_ADDRESS)
        self.click(panel, "blogwiz:act:submit_address")
        panel = self.wait_step(window, "fill")
        self.assertEqual(len(panel.choice_buttons), 2)
        panel.choice_buttons[1].click()
        self.settle()
        panel = self.panel(window)
        self.assertEqual(panel.fields["name"].text(), "예시 블로그 둘")

    def test_advanced_number_edit_and_name_typing_keeps_cursor(self):
        window = self.make()
        panel = self.to_fill(window)
        name = panel.fields["name"]
        name.setFocus(Qt.OtherFocusReason)
        name.setText("예시 블로그 고침")
        name.setCursorPosition(3)
        self.settle()
        self.assertIs(self.panel(window).fields["name"], name)               # 칸 편집은 화면을 통째로 다시 그리지 않는다
        self.assertEqual(name.cursorPosition(), 3)
        fold = next(widget for widget in panel.findChildren(type(panel.buttons[0]))
                    if widget.property("focus_key") == "blogwiz:fold:number")
        fold.click()
        self.settle()
        panel.fields["number"].setText("12ab")
        self.settle()
        self.assertTrue(panel.field_errors["number"].isVisibleTo(panel))
        self.assertFalse(panel.action_buttons["blogwiz:act:register"].isEnabled())

    def test_cancel_while_working(self):
        class HangingLogin(fake.FakeWizardProvider):
            def login(self, request, progress, cancelled):
                self.calls.append("login")
                for _ in range(600):
                    if cancelled():
                        raise JobCancelled()
                    threading.Event().wait(0.05)
                raise AssertionError("취소가 닿지 않았다")

        window = self.make(wizard=HangingLogin(keys=("blogger_ko",)))
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:blogger")
        panel = self.wait_step(window, "login")
        self.click(panel, "blogwiz:act:login")
        ui_offscreen.wait_until(self.app, lambda: window.blog_wizard_view()["working"] == "login", 10)
        self.settle()
        panel = self.panel(window)
        self.assertTrue(panel.working_label.plain_text())
        self.click(panel, "blogwiz:act:cancel")
        self.wait_step(window, "login")                                      # 취소하면 로그인 단계로 돌아온다

    def test_menu_reentry_restarts_and_fallback_stays(self):
        window = self.make()
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:github")
        self.wait_step(window, "address")
        window.go("home")
        self.settle()
        window.go("blogs")
        ui_offscreen.wait_until(self.app, lambda: window.state.blogs.state != "loading", 10)
        panel = self.wait_step(window, "kind")                               # 메뉴 재진입은 첫 단계부터
        self.assertEqual(window.blog_wizard_view()["kind"], "")
        self.assertEqual(panel.fields, {})
        self.assertIn("blogwiz:act:choose_kind:github", panel.action_buttons)
        panel.fallback_button.click()                                        # 기존 방식 — 종류 고르기가 그대로 있다
        self.settle()
        self.assertFalse(window.blog_wizard_open)
        self.assertTrue(window.state.blogs.picker_shown())
        self.assertTrue(window.screen_widget.blogs_ui.kind_cards)

    def test_reselecting_from_list_syncs_name_and_number_fields(self):
        window = self.make(wizard=fake.FakeWizardProvider(keys=("blogger_ko",), logins=("blogger_ko",)))
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:blogger")
        panel = self.wait_step(window, "address")
        panel.fields["address"].setText(fake.NOT_FOUND_ADDRESS)
        self.click(panel, "blogwiz:act:submit_address")
        panel = self.wait_step(window, "fill")
        panel.choice_buttons[1].click()
        self.settle()
        panel = self.panel(window)
        panel.fields["name"].setText("내가 쓴 이름")
        panel.fields["number"].setText("12ab")
        self.settle()
        self.assertFalse(panel.action_buttons["blogwiz:act:register"].isEnabled())
        panel.choice_buttons[0].click()                                      # 목록 재선택 — 화면 글도 상태 값으로 갈아 끼워진다
        self.settle()
        panel = self.panel(window)
        self.assertEqual(panel.fields["name"].text(), "예시 블로그")
        self.assertEqual(panel.fields["number"].text(), "1234567890")
        self.assertTrue(panel.action_buttons["blogwiz:act:register"].isEnabled())

    def test_typed_address_survives_back_redo_and_a_full_render(self):
        """제출 전 주소 글은 상태에 있어(결정 D-1161) 뒤로 갔다 복귀·다시 하기·화면 통째 다시 그리기에도 남는다."""
        window = self.make()
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:github")
        panel = self.wait_step(window, "address")
        panel.fields["address"].setText("https://example.github.io/")
        self.settle()
        self.assertEqual(window.blog_wizard.state.address_text, "https://example.github.io/")
        window.render()                                                                          # 화면을 통째로 다시 그려도 친 글이 남는다
        self.settle()
        panel = self.panel(window)
        self.assertEqual(panel.fields["address"].text(), "https://example.github.io/")
        self.click(panel, "blogwiz:act:back")                                                    # 뒤로 갔다가 같은 종류로 복귀해도 남는다
        panel = self.wait_step(window, "kind")
        self.click(panel, "blogwiz:act:choose_kind:github")
        panel = self.wait_step(window, "address")
        self.assertEqual(panel.fields["address"].text(), "https://example.github.io/")
        self.click(panel, "blogwiz:act:submit_address")                                          # 제출 뒤 동작은 기존과 같다
        panel = self.wait_step(window, "fill")
        panel.redo_buttons["address"].click()                                                    # 다시 하기로 돌아와도 남는다
        panel = self.wait_step(window, "address")
        self.assertEqual(panel.fields["address"].text(), "https://example.github.io/")

    def test_unsubmitted_address_asks_before_leaving(self):
        window = self.make()
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:github")
        panel = self.wait_step(window, "address")
        panel.fields["address"].setText("https://example.github.io/")
        self.settle()
        window.go("home")                                                    # 제출 전 주소 글이 사라지면 확인창이 먼저다
        self.settle()
        self.assertEqual(window.state.page, "blogs")
        self.assertTrue(window.dialog.is_open)
        self.assertIn(T["blogwiz_leave_dirty"], self.dialog_texts(window))
        self.dialog_button(window, T["blogwiz_leave_stay"]).click()
        self.settle()
        self.assertEqual(window.state.page, "blogs")
        window.go("home")
        self.settle()
        self.dialog_button(window, T["blogwiz_leave_ok"]).click()
        self.settle()
        self.assertEqual(window.state.page, "home")

    def test_close_confirmation_is_not_reused_after_later_cancel(self):
        window = self.make()
        window.state.blogs.edit("display_name", "고친 이름")                  # 블로그 폼의 저장 안 한 입력도 함께 있다
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:github")
        panel = self.wait_step(window, "address")
        panel.fields["address"].setText("https://example.github.io/")
        self.settle()
        window.close()                                                       # 단계 확인이 먼저다
        self.settle()
        self.assertTrue(window.isVisible())
        self.assertIn(T["blogwiz_leave_dirty"], self.dialog_texts(window))
        self.dialog_button(window, T["blogwiz_close_ok"]).click()            # 단계 확인 통과 → 블로그 확인에서 취소
        self.settle()
        self.assertTrue(window.dialog.is_open)
        self.dialog_button(window, T["blogs_close_cancel"]).click()
        self.settle()
        self.assertTrue(window.isVisible())
        window.close()                                                       # 다시 닫으면 단계 확인부터 다시 묻는다
        self.settle()
        self.assertTrue(window.dialog.is_open)
        self.assertIn(T["blogwiz_leave_dirty"], self.dialog_texts(window))
        self.dialog_button(window, T["blogwiz_leave_stay"]).click()
        self.settle()

    def test_done_step_can_leave_to_blog_management(self):
        window = self.make(wizard=fake.FakeWizardProvider(keys=("blogger_ko",), logins=("blogger_ko",)))
        panel = self.open_wizard(window)
        self.click(panel, "blogwiz:act:choose_kind:blogger")
        panel = self.wait_step(window, "address")
        panel.fields["address"].setText(fake.SAMPLE_ADDRESS)
        self.click(panel, "blogwiz:act:submit_address")
        panel = self.wait_step(window, "fill")
        self.click(panel, "blogwiz:act:register")
        panel = self.wait_step(window, "save")
        self.click(panel, "blogwiz:act:later_check")
        panel = self.wait_step(window, "done")
        self.assertIsNotNone(panel.leave_button)
        panel.leave_button.click()
        self.settle()
        self.assertFalse(window.blog_wizard_open)
        self.assertEqual(window.state.page, "blogs")

    def test_empty_blogs_auto_open_steps_and_exit_to_blogs(self):
        window = self.make(provider=blogs.FakeBlogsProvider("empty"),
                           wizard=fake.FakeWizardProvider(keys=("blogger_ko",), logins=("blogger_ko",)))
        self.wait_step(window, "kind")                                       # 등록한 블로그가 없으면 단계 판이 처음 화면
        panel = self.panel(window)
        self.click(panel, "blogwiz:act:choose_kind:blogger")
        panel = self.wait_step(window, "address")
        panel.fields["address"].setText(fake.SAMPLE_ADDRESS)
        self.click(panel, "blogwiz:act:submit_address")
        panel = self.wait_step(window, "fill")
        self.click(panel, "blogwiz:act:register")
        panel = self.wait_step(window, "save")
        self.click(panel, "blogwiz:act:later_check")
        panel = self.wait_step(window, "done")
        self.click(panel, "blogwiz:act:add_another")
        self.wait_step(window, "kind")                                       # 하나 더 추가는 첫 단계부터


if __name__ == "__main__":
    unittest.main()
