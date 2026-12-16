"""설정 API 카드와 블로그 추가 키 단계 카드 고르기(확인 요청 079 ①)의 PySide6 시험 — 창을 띄우지 않고(offscreen) 가짜 공급자로 본다.

지키는 것: 설정 맨 위 카드 구역 · 제공처 고르기 → 같은 입력 창 · 직접 붙여넣기 저장 뒤 카드 표시(값은 점으로만) ·
카드별 별칭 바꾸기·지우기(뒤 포커스는 API 카드 구역으로) · 단계 안에서 카드 만들기(구글 JSON 파일은 칸만 채우고 저장은 '저장' 을 눌러야 한다) · 취소하면 단계 유지 ·
연결 정보를 읽는 동안 뒤로 가면(종류를 다시 골라 같은 슬롯 키 단계로 돌아와도) 읽기가 끝나도 입력 창이 뒤늦게 열리지 않는다 ·
입력 창 열기가 예외로 실패하면 안내와 단계 연결 표시를 거둔다.
**PySide6 가 없으면 통째로 건너뛴다.** 실제 보관소·접속은 건드리지 않는다(가짜 공급자·임시 파일).
"""
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import capability_support  # noqa: E402
from chanceblog_desktop.ui.core import blog_wizard_fake as fake  # noqa: E402
from chanceblog_desktop.ui.core import blogs, keys, services, text  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module
    from chanceblog_desktop.ui.qt.api_card_parts import ApiCard, ProviderChooser

T = text.T
FAKE_KEY = "AIza" + "Xy" * 17 + "X"                                          # 조합 방식 — 실제 키 모양 문자열을 소스에 두지 않는다
CLIENT_ID = "1234567890-" + "a" * 32 + ".apps.googleusercontent.com"
CLIENT_SECRET = "GOCSPX" + "-example-secret-value-1234567890"


class SyncedWizard(fake.FakeWizardProvider):
    """카드 입력 창에서 저장한 Blogger 카드를 다시 읽을 때 보는 가짜 — 실제 공급자가 보관소를 다시 읽는 모습을 흉내 낸다."""

    def __init__(self, connections):
        super().__init__()
        self.connections = connections

    def reread_state(self, request, progress, cancelled):
        entries = self.connections._entries or {}
        names = {item.name for item in entries.get("blogger", ())}
        self.keys = {"blogger_ko" if name == "한글" else "blogger_en" for name in names if name in ("한글", "영문")}
        return super().reread_state(request, progress, cancelled)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ApiCardQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def setUp(self):
        capability_support.blogger_input_on()                                # 열린 빌드(Blogger 키 입력이 있는 판) — 시험 안에서만 연다
        self.addCleanup(capability_support.blogger_input_off)
        self.errors = []
        self._hook = sys.excepthook
        sys.excepthook = lambda kind, value, trace: self.errors.append(f"{kind.__name__}: {value}")
        self.picked = ""

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def make(self, page="settings"):
        provider = keys.FakeKeysProvider("not_connected")
        window = shell_module.AppShell(
            services.FakeHomeProvider(), connections=provider, blogs=blogs.FakeBlogsProvider(),
            blog_wizard=SyncedWizard(provider),
            file_picker=lambda parent, title, filters: self.picked,
            url_opener=lambda url: True, autoload=False)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(self.close_window, window)
        self.settle()
        window.activateWindow()
        window.go(page)
        ui_offscreen.wait_until(self.app, lambda: window.state.conn_state != "loading"
                                and window.state.blogs.state != "loading", 10)
        self.settle()
        return window, provider

    def close_window(self, window):
        window._close_confirmed = True
        window.close()

    def cards(self, window):
        return window.screen_widget.findChildren(ApiCard)

    def button(self, root, focus_key):
        return next(widget for widget in root.findChildren(QAbstractButton)
                    if widget.property("focus_key") == focus_key)

    def focus_key(self):
        widget = QApplication.focusWidget()
        return widget.property("focus_key") if widget is not None else None

    def click(self, button):
        self.assertTrue(button.isEnabled(), button.accessibleName())
        button.click()
        self.settle(3)

    def wait_write(self, window):
        ui_offscreen.wait_until(self.app, lambda: not window.state.keys.busy
                                and window.state.keys.pending is None
                                and window.state.conn_state != "loading"
                                and not window.state.conn_loading, 10)
        self.settle()

    def all_texts(self, window):
        texts = [label.plain_text() for label in window.findChildren(UI.Label)]
        texts += [label.text() for label in window.findChildren(QLabel)]
        texts += [button.text() + " " + button.accessibleName() + " " + button.toolTip()
                  for button in window.findChildren(QAbstractButton)]
        return "\n".join(texts)

    def create_gemini_card(self, window):
        self.click(self.button(window.screen_widget, "apicard:create"))
        chooser = window.dialog.findChild(ProviderChooser)
        self.assertIsNotNone(chooser)
        self.assertEqual(list(chooser.buttons),
                         ["blogger", "ai_assist", "naver_apihub", "naver_searchad", "image_provider"])
        self.click(chooser.buttons["ai_assist"])
        form = window.key_form
        self.assertIsNotNone(form)
        form.alias_edit.setText("보조 카드")
        form.secret_edits["key"].setText(FAKE_KEY)
        self.click(form.next_button)
        self.click(form.save_button)
        self.wait_write(window)

    def test_create_card_by_pasting_shows_masked_card_only(self):
        window, provider = self.make()
        self.assertEqual(self.cards(window), [])
        self.create_gemini_card(window)
        self.assertEqual(provider.writes, ["add"])
        self.assertEqual(self.focus_key(), "apicard:create")                 # 만들기 뒤 포커스는 fallback 이 아니라 API 카드 구역으로 돌아간다
        cards = self.cards(window)
        self.assertEqual(len(cards), 1)
        shown = self.all_texts(window)
        self.assertIn("보조 카드", shown)
        self.assertIn("제공처: 구글 Gemini", shown)
        self.assertIn(T["apicard_masked"], shown)
        self.assertIn("등록 시각:", shown)
        for size in (6, 10):
            for index in range(len(FAKE_KEY) - size + 1):
                self.assertNotIn(FAKE_KEY[index:index + size], shown)

    def test_rename_and_delete_the_card(self):
        window, provider = self.make()
        self.create_gemini_card(window)
        card = self.cards(window)[0]
        ref = card.ref
        self.click(card.buttons["rename"])
        form = window.key_rename_form
        form.edit.setText("바꾼 별칭")
        self.click(form.ok_button)
        self.wait_write(window)
        self.assertEqual(self.focus_key(), f"apicard:ai_assist:{ref}:rename")   # 별칭 바꾸기 뒤 포커스는 그 카드의 단추로 돌아간다
        self.assertIn("바꾼 별칭", self.all_texts(window))
        card = self.cards(window)[0]
        self.click(card.buttons["delete"])
        ok = next(button for button in window.dialog.findChildren(QAbstractButton)
                  if button.text() == "지우기" and button.isVisible())
        self.click(ok)
        self.wait_write(window)
        self.assertEqual(self.focus_key(), "apicard:create")                 # 지우기 뒤 포커스는 API 카드 구역의 만들기 단추로 돌아간다
        self.assertEqual(self.cards(window), [])
        self.assertEqual(provider.writes, ["add", "rename", "remove"])

    def wizard_panel(self, window):
        return window.screen_widget.blogs_ui.wizard_panel

    def wait_step(self, window, step):
        arrived = ui_offscreen.wait_until(
            self.app, lambda: window.blog_wizard_open and self.wizard_panel(window) is not None
            and window.blog_wizard_view()["current"] == step
            and not window.blog_wizard_view()["working"]
            and self.wizard_panel(window).view["current"] == step, 10)
        self.assertTrue(arrived, f"단계 {step} 에 닿지 못했다(지금 {window.blog_wizard_view()['current']})")
        self.settle()
        return self.wizard_panel(window)

    def open_key_step(self, window):
        window.screen_widget.blogs_ui.add_card.activated.emit()
        panel = self.wait_step(window, "kind")
        self.click(panel.action_buttons["blogwiz:act:choose_kind:blogger"])
        return self.wait_step(window, "key")

    def test_wizard_make_card_from_google_json_saves_only_on_save(self):
        window, provider = self.make(page="blogs")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "client.json"
        path.write_text(json.dumps({"installed": {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET}}),
                        encoding="utf-8")
        self.picked = str(path)
        panel = self.open_key_step(window)
        self.assertIn("blogwiz:act:make_key_card", panel.action_buttons)
        self.click(panel.action_buttons["blogwiz:act:make_key_card"])
        ui_offscreen.wait_until(self.app, lambda: window.key_form is not None and window.dialog.is_open, 10)
        self.settle()
        form = window.key_form
        self.assertIsNotNone(form.file_button)                               # 같은 카드 입력 창(구글 JSON 파일로 채우기 포함)
        self.click(form.file_button)
        self.assertEqual(provider.writes, [])                                # 파일은 칸만 채운다 — 아직 저장하지 않았다
        self.click(form.next_button)
        self.click(form.save_button)
        self.wait_write(window)
        self.assertEqual(provider.writes, ["add"])
        self.wait_step(window, "login")                                      # 저장 뒤 단계가 다시 읽어 다음 단계로 간다
        window.go("settings")
        ui_offscreen.wait_until(self.app, lambda: window.state.conn_state != "loading", 10)
        self.settle()
        self.assertEqual([card.purpose for card in self.cards(window)], ["blogger"])   # 설정 목록에도 카드가 있다
        shown = self.all_texts(window)
        self.assertNotIn(CLIENT_SECRET, shown)
        self.assertNotIn(CLIENT_ID, shown)

    def test_wizard_cancel_making_a_card_stays_on_the_key_step(self):
        window, provider = self.make(page="blogs")
        panel = self.open_key_step(window)
        self.click(panel.action_buttons["blogwiz:act:make_key_card"])
        ui_offscreen.wait_until(self.app, lambda: window.key_form is not None and window.dialog.is_open, 10)
        self.settle()
        self.click(window.key_form.cancel_button)
        self.assertEqual(provider.writes, [])
        self.wait_step(window, "key")

    def test_wizard_back_while_reading_connections_does_not_open_the_card_dialog_late(self):
        # 연결 정보를 새로 읽는 동안 뒤로 가면, 읽기가 끝나는 순간 취소한 줄 알았던 입력 창이 다른 단계 위에 열리지 않는다
        window, provider = self.make(page="blogs")
        panel = self.open_key_step(window)
        gate, entered = threading.Event(), threading.Event()
        self.addCleanup(gate.set)
        original = provider.load_connections

        def gated(progress, cancelled):
            entered.set()
            gate.wait(10)
            return original(progress, cancelled)

        provider.load_connections = gated
        self.click(panel.action_buttons["blogwiz:act:make_key_card"])
        self.assertTrue(entered.wait(10), "연결 읽기가 시작되지 않았다")
        self.assertFalse(window.dialog.is_open)                              # 아직 읽는 중이다 — 창은 읽기 뒤에 열린다
        panel = self.wizard_panel(window)
        self.click(panel.action_buttons["blogwiz:act:back"])                 # 읽는 동안 뒤로 간다
        self.wait_step(window, "kind")
        gate.set()                                                           # 이제 읽기가 끝난다
        ui_offscreen.wait_until(self.app, lambda: not window.state.conn_loading, 10)
        self.settle(10)
        self.assertFalse(window.dialog.is_open)                              # 뒤늦게 열리지 않는다
        self.assertIsNone(getattr(window, "key_form", None))
        self.assertEqual(window.blog_wizard_view()["current"], "kind")
        self.assertNotIn(T["blogwiz_key_card_open"], self.all_texts(window))
        self.assertEqual(provider.writes, [])

    def test_wizard_back_and_choose_kind_again_while_reading_does_not_open_the_card_dialog_late(self):
        # 읽는 동안 뒤로 가서 종류를 다시 고르면 같은 슬롯의 키 단계로 돌아온다 — 단계·슬롯만으로는 취소한 요청과 구별이 안 돼도,
        # 안내(key_card_open)가 이미 지워졌으므로 읽기가 끝나도 취소한 줄 알았던 입력 창이 뒤늦게 열리지 않는다
        window, provider = self.make(page="blogs")
        panel = self.open_key_step(window)
        slot = window.blog_wizard.state.slot
        self.assertTrue(slot)
        gate, entered = threading.Event(), threading.Event()
        self.addCleanup(gate.set)
        original = provider.load_connections

        def gated(progress, cancelled):
            entered.set()
            gate.wait(10)
            return original(progress, cancelled)

        provider.load_connections = gated
        self.click(panel.action_buttons["blogwiz:act:make_key_card"])
        self.assertTrue(entered.wait(10), "연결 읽기가 시작되지 않았다")
        self.assertFalse(window.dialog.is_open)                              # 아직 읽는 중이다 — 창은 읽기 뒤에 열린다
        panel = self.wizard_panel(window)
        self.click(panel.action_buttons["blogwiz:act:back"])                 # 읽는 동안 뒤로 간다
        panel = self.wait_step(window, "kind")
        self.click(panel.action_buttons["blogwiz:act:choose_kind:blogger"])  # 종류를 다시 골라 같은 슬롯 키 단계로 돌아온다
        self.wait_step(window, "key")
        self.assertEqual(window.blog_wizard.state.slot, slot)                # 같은 슬롯이다 — 단계·슬롯 검사만으로는 통과해 버리는 자리
        self.assertEqual(window.blog_wizard.state.note, "")                  # 뒤로 가기·종류 다시 고르기가 '입력 창을 열었어요' 안내를 지웠다
        gate.set()                                                           # 이제 읽기가 끝난다
        ui_offscreen.wait_until(self.app, lambda: not window.state.conn_loading, 10)
        self.settle(10)
        self.assertFalse(window.dialog.is_open)                              # 뒤늦게 열리지 않는다
        self.assertIsNone(getattr(window, "key_form", None))
        self.assertFalse(window._api_card_wizard_open)
        self.assertEqual(window.blog_wizard_view()["current"], "key")
        self.assertNotIn(T["blogwiz_key_card_open"], self.all_texts(window))
        self.assertEqual(provider.writes, [])

    def test_wizard_card_dialog_open_raising_withdraws_the_note_and_the_wizard_link(self):
        # 입력 창 열기(key_register)가 None 이 아니라 예외로 실패하면, 슬롯은 이미 소비돼 읽기 예외 복구의 abandon 이 닿지 않는다 —
        # 그래도 '입력 창을 열었어요' 안내와 단계 연결 표시(_api_card_wizard_open)를 거둬 다음 키 쓰기 성공 때 엉뚱한 다시 읽기가 가지 않게 한다
        window, provider = self.make(page="blogs")
        panel = self.open_key_step(window)
        calls = []

        def raising(purpose, alias=None):
            calls.append(purpose)
            raise RuntimeError("가짜 열기 실패")

        window.key_register = raising
        self.addCleanup(lambda: window.__dict__.pop("key_register", None))
        self.click(panel.action_buttons["blogwiz:act:make_key_card"])
        ui_offscreen.wait_until(self.app, lambda: calls and not window.state.conn_loading, 10)
        self.settle(10)
        self.assertEqual(calls, ["blogger"])                                 # 열기를 한 번 시도했다
        self.assertFalse(window.dialog.is_open)
        self.assertFalse(window._api_card_wizard_open)                       # 단계 연결 표시가 남지 않는다
        self.assertEqual(window._api_card_wizard_slot, "")
        self.assertEqual(window.blog_wizard.state.note, "")                  # 안내도 거뒀다
        self.assertNotIn(T["blogwiz_key_card_open"], self.all_texts(window))
        self.assertEqual(window.blog_wizard_view()["current"], "key")        # 단계에 그대로 남는다
        self.assertEqual(provider.writes, [])
        del window.key_register                                              # 진짜 열기로 되돌리면 다시 눌러 창을 열 수 있다(갇히지 않는다)
        panel = self.wizard_panel(window)
        self.click(panel.action_buttons["blogwiz:act:make_key_card"])
        ui_offscreen.wait_until(self.app, lambda: window.key_form is not None and window.dialog.is_open, 10)
        self.settle()
        self.click(window.key_form.cancel_button)
        self.assertEqual(provider.writes, [])
        self.wait_step(window, "key")


if __name__ == "__main__":
    unittest.main()
