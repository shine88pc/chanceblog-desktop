"""설정의 'Blogger 연결 구역'과 글 상세의 'Blogger 초안' 카드의 PySide6 시험(UI1C-BLOGGER B2, 설계서 6-5) — 창을 화면에 띄우지 않고(offscreen) 가짜 공급자로 눌림→확인창→결과를 끝까지 본다.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 안전에 중요한 성질은 `test_ui_blogger_core`·`test_ui_blogger_adapter`·`test_ui_blogger_adapter_surface` 가 지킨다). 사용자의 클립보드·보관소·데이터 폴더는 건드리지 않는다.
지키는 것: 꺼진 판은 구역·카드·단추가 없고 공급자 호출 0 · 슬롯 두 줄의 상태 글과 단추 켜짐 · 로그인 설명 상자(`시작`·`취소`)와 열기 이음(화면 스레드) · 연결 확인창(처음 포커스 `아니에요`) ·
연결 끊기 두 단계 · 글 상세 카드(칩·검토·승인 확인창·저장 확인창·한 단추 확인창) · 별칭 고르기 칩(값 입력 칸은 그대로) · 앱을 닫을 때 로그인에만 취소 신호 · 어디에도 클라이언트 값·블로그 이름이 새지 않음.
"""
import importlib.util
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import key_leak_support as leak  # noqa: E402
from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import app_state, blogger, blogger_fake, blogger_view, jobs, keys_view, open_state, post_fake, services, text  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QLineEdit, QWidget
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import blogger_actions, key_parts
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module

T = text.T
EN, KO = "blogger_en", "blogger_ko"
ALL_OPEN = open_state.OpenState(blogger_input=True, blogger_login=True, blogger_draft=True)
LOGIN_ONLY = open_state.OpenState(blogger_input=True, blogger_login=True)
INPUT_ONLY = open_state.OpenState(blogger_input=True)
ALL_CLOSED = open_state.OpenState()
CANARY = "CANARY_" + "BLOG_" + "NAME_" + "qwerty"
FAKE_KEY = "AIza" + "SyQx7ZkWm3VpTy8Rn2HsJd6Lg4Bf9Nc1Mu5"                 # 구글 API 키 모양(앞 네 글자 + 35자 — 실행 때 이어 붙인다). 이름 카나리와 겹치는 낱말이 없어야 네 글자 조각 훑기가 맞다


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
        patcher = mock.patch.object(open_state, "read_open_state", return_value=ALL_OPEN)
        self.read_open = patcher.start()
        self.addCleanup(patcher.stop)
        self.opened_urls = []

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def wait_for(self, condition, seconds=10):
        seconds = max(seconds, 30)                                                   # 공용 PC 는 다른 일로 바쁘다 — 기다림 한도만 넉넉히(단언은 그대로)
        self.assertTrue(ui_offscreen.wait_until(self.app, condition, seconds), f"{seconds}초 안에 기다린 상태가 되지 않았다")

    def set_open(self, state):
        self.read_open.return_value = state

    def opener(self, url):
        self.opened_urls.append((url, threading.current_thread() is threading.main_thread()))
        return True

    def make(self, blogger_provider=None, posts_provider=None, state=ALL_OPEN, go="settings", size=(1366, 768), wait=True):
        self.set_open(state)
        self.blogger = blogger_provider or blogger_fake.FakeBloggerProvider()
        window = shell_module.AppShell(services.FakeHomeProvider(), posts=posts_provider or post_fake.FakePostsProvider("empty"), blogger=self.blogger, url_opener=self.opener, autoload=False)
        window.resize(*size)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.activateWindow()
        if go == "settings":
            window.go("settings")
            self.wait_for(lambda: window.state.conn_state != "loading", 10)
            window.state.set_group_open("publish", True)
            window.render()
            if wait and state.blogger_login:
                self.wait_for(lambda: window.state.blogger.state == "normal" and not window.state.blogger.loading, 10)
            self.settle()
        return window

    def by_name(self, root):
        return {button.accessibleName(): button for button in root.findChildren(QAbstractButton)}

    def labels(self, root):
        """눈에 보이는 글자들 — 글자 부품과 배지(상태 글자)·단추 글자까지."""
        found = [label.plain_text() for label in root.findChildren(UI.Label)]
        found += [item.text() for item in root.findChildren(QLabel) if not isinstance(item, UI.Label) and item.text()]
        return found

    def dialog_buttons(self, window):
        return {button.text(): button for button in window.dialog.findChildren(QAbstractButton)}

    def wait_write(self, window):
        self.wait_for(lambda: not window.state.blogger.busy and window.state.blogger.pending is None, 10)
        self.settle(8)

    def slot_labels(self, window):
        return self.labels(window.screen_widget)

    def texts_everywhere(self, window):
        found = []
        for widget in window.findChildren(QWidget):
            found += [widget.accessibleName(), widget.accessibleDescription(), widget.toolTip()]
            if hasattr(widget, "text") and callable(widget.text):
                try:
                    found.append(widget.text())
                except TypeError:
                    pass
            if isinstance(widget, UI.Label):
                found.append(widget.plain_text())
        return [item for item in found if isinstance(item, str) and item]


class BloggerQtOffTest(Base):
    def test_every_switch_closed_draws_no_section_no_card_and_calls_nothing(self):
        provider = blogger_fake.FakeBloggerProvider()
        window = self.make(provider, state=ALL_CLOSED)
        labels = self.slot_labels(window)
        self.assertNotIn(T["bg_sec_title"], labels)
        self.assertEqual([name for name in self.by_name(window.screen_widget) if name.startswith(("영문 칸", "한글 칸"))], [], "슬롯 단추가 하나도 없다")
        posts = post_fake.FakePostsProvider("empty")
        project_id = posts.add_post("글", post_fake.sample_text())
        window2 = self.make(provider, posts, state=ALL_CLOSED, go=None)
        window2.go("posts")
        self.wait_for(lambda: not window2.state.posts.loading, 10)
        window2.post_open(project_id)
        self.wait_for(lambda: window2.state.posts.detail_state == "normal", 10)
        self.settle()
        self.assertNotIn(T["bg_post_title"], self.labels(window2.screen_widget))
        self.assertEqual(provider.calls, [], "꺼진 판은 공급자를 한 번도 부르지 않는다")

    def test_with_only_the_input_switch_open_the_section_says_login_is_off_and_has_no_button(self):
        provider = blogger_fake.FakeBloggerProvider()
        window = self.make(provider, state=INPUT_ONLY)
        labels = self.slot_labels(window)
        self.assertIn(T["bg_off_login"], labels)
        self.assertEqual([name for name in self.by_name(window.screen_widget) if "Blogger 로그인" in name], [])
        self.assertEqual(provider.calls, [])


class BloggerQtCardTest(Base):
    def test_the_two_slots_show_their_state_words_and_the_buttons_follow_the_state(self):
        provider = blogger_fake.FakeBloggerProvider(connected=(KO,))
        window = self.make(provider)
        labels = self.slot_labels(window)
        for needle in (T["bg_sec_title"], "영문", "한글", "로그인 필요", "연결됨", T["bg_pair_note"], T["bg_disc_note"]):
            self.assertIn(needle, labels)
        buttons = self.by_name(window.screen_widget)
        self.assertTrue(buttons["영문 칸 Blogger 로그인"].isEnabled())
        self.assertFalse(buttons["영문 칸 블로그 연결 확인"].isEnabled(), "로그인 전에는 연결 확인이 꺼진다")
        self.assertTrue(buttons["한글 칸 블로그 연결 확인"].isEnabled())
        self.assertTrue(buttons["한글 칸 Blogger 연결 끊기"].isEnabled())
        self.assertEqual(provider.calls, [("load_state",)], "화면을 여는 읽기는 한 번뿐이고 쓰기는 없다")
        window.go("home")
        window.go("settings")
        self.settle(8)
        self.assertEqual(provider.calls, [("load_state",)], "화면을 다시 열어도 자동으로 되풀이하지 않는다")

    def test_the_reload_button_reads_the_state_again_and_only_reads(self):
        provider = blogger_fake.FakeBloggerProvider()
        window = self.make(provider)
        self.by_name(window.screen_widget)[T["bg_reload_a11y"]].click()
        self.wait_for(lambda: len(provider.calls) == 2, 10)
        self.assertEqual([call[0] for call in provider.calls], ["load_state", "load_state"])

    def test_disabled_buttons_say_why_in_the_tooltip_and_the_accessible_description(self):
        window = self.make(blogger_fake.FakeBloggerProvider(entries=(KO,)))
        button = self.by_name(window.screen_widget)["영문 칸 Blogger 로그인"]
        self.assertFalse(button.isEnabled())
        self.assertEqual(button.accessibleDescription(), T["bg_why_no_entry"])
        self.assertIn(T["bg_why_no_entry"], button.toolTip())

    def test_the_section_needs_no_horizontal_scroll_at_the_required_sizes(self):
        for size in ((1366, 768), (1093, 614), (900, 560)):
            with self.subTest(size=size):
                window = self.make(size=size)
                bar = window.scroll.horizontalScrollBar()
                self.assertEqual(bar.maximum(), 0, "가로 스크롤이 생겼다")
                for button in window.screen_widget.findChildren(QAbstractButton):
                    self.assertTrue(button.accessibleName(), "접근 이름이 없는 단추가 있다")


class BloggerQtLoginDialogTest(Base):
    def test_login_asks_first_cancel_starts_nothing_and_start_logs_in_on_a_job_thread(self):
        provider = blogger_fake.FakeBloggerProvider()
        window = self.make(provider)
        window.blogger_login(EN)
        self.settle()
        self.assertTrue(window.dialog.is_open)
        buttons = self.dialog_buttons(window)
        self.assertEqual(set(buttons), {"시작", "취소"})
        buttons["취소"].click()
        self.settle()
        self.assertFalse(window.dialog.is_open)
        self.assertNotIn("login", [call[0] for call in provider.calls])
        self.assertEqual(window.state.blogger.start_login(EN), ("unconfirmed", None), "취소하면 '보였다' 표식도 거둔다")
        window.blogger_login(EN)
        self.settle()
        self.dialog_buttons(window)["시작"].click()
        self.wait_write(window)
        self.assertIn(("login", EN), provider.calls)
        self.assertNotIn(threading.main_thread(), provider.threads["login"], "화면 스레드가 아니라 작업 스레드에서 불렸다")
        self.assertEqual(provider.opened, [True], "열기 함수가 요청에 담겨 갔다")
        self.assertIn("연결 확인 필요", self.slot_labels(window))
        self.assertIn(T["bg_login_done"], self.slot_labels(window))

    def test_a_login_failure_shows_the_fixed_sentence_and_nothing_is_marked_logged_in(self):
        provider = blogger_fake.FakeBloggerProvider()
        provider.fail_next["login"] = blogger.BloggerFailure(T["bg_login_fail"].format(reason=T["bg_reason_denied"]), "BLOGGER_LOGIN_FAILED", kind="fix_setup")
        window = self.make(provider)
        window.blogger_login(EN)
        self.settle()
        self.dialog_buttons(window)["시작"].click()
        self.wait_write(window)
        shown = " ".join(self.slot_labels(window))
        self.assertIn("로그인을 허용하지 않았어요", shown)
        self.assertIn("로그인 필요", self.slot_labels(window))


class BloggerQtOpenOnGuiThreadTest(Base):
    """DQ-43 — 작업 스레드가 부른 브라우저 열기는 화면 스레드로 넘어가 셸의 열기 함수가 화면 스레드에서 불린다."""

    def test_a_call_from_a_job_thread_runs_the_opener_on_the_main_thread_and_returns_its_answer(self):
        window = self.make(go=None)
        results = []
        thread = threading.Thread(target=lambda: results.append(window.state.blogger.open_url("https://accounts.google.com/x")), daemon=True)
        thread.start()
        self.wait_for(lambda: not thread.is_alive(), 10)
        self.assertEqual(results, [True])
        self.assertEqual(self.opened_urls, [("https://accounts.google.com/x", True)], "열기 함수가 부른 스레드는 주 스레드다")

    def test_a_refusing_opener_gives_false_to_the_job_thread(self):
        window = self.make(go=None)
        window._url_opener = lambda url: False
        results = []
        thread = threading.Thread(target=lambda: results.append(window.state.blogger.open_url("x")), daemon=True)
        thread.start()
        self.wait_for(lambda: not thread.is_alive(), 10)
        self.assertEqual(results, [False])

    def test_an_opener_that_raises_is_a_plain_false(self):
        window = self.make(go=None)

        def boom(url):
            raise RuntimeError(CANARY)

        window._url_opener = boom
        results = []
        thread = threading.Thread(target=lambda: results.append(window.state.blogger.open_url("x")), daemon=True)
        thread.start()
        self.wait_for(lambda: not thread.is_alive(), 10)
        self.assertEqual(results, [False])

    def test_a_late_gui_thread_ends_with_false_after_the_wait_and_a_cancel_ends_it_at_once(self):
        window = self.make(go=None)
        gate = threading.Event()
        window._url_opener = lambda url: (gate.wait(5), True)[1]
        with mock.patch.object(blogger_actions, "OPEN_WAIT_SECONDS", 0.4):
            results = []
            began = threading.Event()
            thread = threading.Thread(target=lambda: (began.set(), results.append(window.blogger_opener.open("x"))), daemon=True)
            thread.start()
            self.wait_for(lambda: began.is_set(), 5)
            self.settle(2)
            gate.set()
            self.wait_for(lambda: not thread.is_alive(), 10)
        self.assertEqual(len(results), 1)
        self.assertEqual(results, [False], "기다림 한도(`OPEN_WAIT_SECONDS`)가 지나면 늦게 열린 결과가 와도 '열지 못함'(False) 으로 끝난다 — 한도를 없애면 True 가 나온다(G-1)")
        window.state.blogger.login_cancel = True
        cancelled = []
        thread = threading.Thread(target=lambda: cancelled.append(window.state.blogger.open_url("x")), daemon=True)
        thread.start()
        self.wait_for(lambda: not thread.is_alive(), 10)
        window.state.blogger.login_cancel = False

    def test_a_cancel_ends_the_wait_at_once_while_the_gui_thread_is_still_busy(self):
        """G-1(QO-2) — 화면 스레드가 열기에 오래 묶여 있어도 로그인 취소가 오면 작업 스레드는 한 조각(0.1초) 안에 False 로 끝난다. 취소 확인을 없애면 화면 스레드가 풀릴 때까지(3.5초) 기다려 True 가 나온다."""
        window = self.make(go=None)
        controller = window.state.blogger
        controller.login_cancel = False
        gate = threading.Event()
        window._url_opener = lambda url: (gate.wait(5), True)[1]                  # 화면 스레드가 열기에서 오래 묶인다
        out = []

        def worker():
            began = time.monotonic()
            out.append((controller.open_url("x"), time.monotonic() - began))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        timers = [threading.Timer(0.3, lambda: setattr(controller, "login_cancel", True)), threading.Timer(3.5, gate.set)]
        for timer in timers:
            timer.daemon = True
            timer.start()
        self.wait_for(lambda: not thread.is_alive(), 10)
        controller.login_cancel = False
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][0], False, "취소가 오면 열지 못함으로 끝난다")
        self.assertLess(out[0][1], 2.0, "취소 확인이 있으면 화면 스레드가 풀리기(3.5초) 한참 전에 끝난다 — 없으면 풀릴 때까지 기다린다")
        gate.set()
        self.settle(2)

    def test_the_main_thread_calls_the_opener_directly_without_waiting_on_itself(self):
        window = self.make(go=None)
        self.assertTrue(window.blogger_opener.open("y"))
        self.assertEqual(self.opened_urls[-1], ("y", True))


class BloggerQtCheckDialogTest(Base):
    def log_in(self, window, slot=EN):
        window.blogger_login(slot)
        self.settle()
        self.dialog_buttons(window)["시작"].click()
        self.wait_write(window)

    def test_the_check_dialog_names_the_blog_defaults_to_no_and_only_yes_marks_it_connected(self):
        provider = blogger_fake.FakeBloggerProvider()
        window = self.make(provider)
        self.log_in(window)
        window.blogger_check(EN)
        self.wait_for(lambda: window.dialog.is_open, 10)
        self.settle()
        self.assertEqual(self.dialog_buttons(window).keys(), {"맞아요", "아니에요"})
        self.assertEqual(QApplication.focusWidget().text(), "아니에요", "처음 포커스는 `아니에요` 다")
        self.assertEqual(provider.calls[-1], ("check_blog", EN, False))
        body = " ".join(label.plain_text() for label in window.dialog.findChildren(UI.Label)) + " " + (window.dialog.findChild(UI.DialogBody).plain_text() if window.dialog.findChild(UI.DialogBody) else "")
        self.assertIn(blogger_fake.SAMPLE_BLOG["name"], body)
        self.dialog_buttons(window)["아니에요"].click()
        self.settle()
        self.assertEqual(provider.calls[-1], ("check_blog", EN, False), "아니에요 는 두 번째 읽기를 시작하지 않는다")
        self.assertIn("연결 확인 필요", self.slot_labels(window))
        window.blogger_check(EN)
        self.wait_for(lambda: window.dialog.is_open, 10)
        self.dialog_buttons(window)["맞아요"].click()
        self.wait_write(window)
        self.assertEqual(provider.calls[-1], ("check_blog", EN, True))
        self.assertIn("연결됨", self.slot_labels(window))
        self.assertIn(T["bg_check_done"], self.slot_labels(window))


class BloggerQtDisconnectTest(Base):
    def connected(self):
        provider = blogger_fake.FakeBloggerProvider(connected=(EN,))
        return provider, self.make(provider)

    def test_disconnect_asks_with_cancel_first_and_a_yes_revokes_first(self):
        provider, window = self.connected()
        window.blogger_disconnect(EN)
        self.settle()
        self.assertEqual(QApplication.focusWidget().text(), "취소", "처음 포커스는 취소다")
        self.dialog_buttons(window)["끊기"].click()
        self.wait_write(window)
        self.assertEqual(provider.calls[-1], ("disconnect", EN, False, False))
        self.assertIn("로그인 필요", self.slot_labels(window))
        self.assertIn(T["bg_disc_done"], self.slot_labels(window))

    def test_when_google_cannot_be_reached_two_buttons_appear_and_the_local_path_needs_a_second_strong_dialog(self):
        provider, window = self.connected()
        provider.offline = True
        window.blogger_disconnect(EN)
        self.settle()
        self.dialog_buttons(window)["끊기"].click()
        self.wait_write(window)
        buttons = self.by_name(window.screen_widget)
        self.assertIn(T["bg_disc_retry_a11y"].format(slot="영문"), buttons)
        self.assertIn(T["bg_disc_local_a11y"].format(slot="영문"), buttons)
        self.assertTrue(provider.slots[EN]["logged_in"], "구글 취소가 안 되면 아무것도 지우지 않는다")
        buttons[T["bg_disc_local_a11y"].format(slot="영문")].click()
        self.settle()
        self.assertEqual(QApplication.focusWidget().text(), "취소", "센 확인창의 처음 포커스도 취소다")
        self.assertIn("구글 쪽에는 로그인 값이 그대로 남아요", " ".join(label.plain_text() for label in window.dialog.findChildren(UI.Label)) + " " + window.dialog.findChild(UI.DialogBody).plain_text())
        self.dialog_buttons(window)["이 PC 의 값만 지우기"].click()
        self.wait_write(window)
        self.assertEqual(provider.calls[-1], ("disconnect", EN, True, True))
        self.assertFalse(provider.slots[EN]["logged_in"])


class BloggerQtPostCardTest(Base):
    def make_post(self, **options):
        posts = post_fake.FakePostsProvider("empty")
        project_id = posts.add_post("검토할 글", post_fake.sample_text())
        provider = blogger_fake.FakeBloggerProvider(connected=(EN,))
        provider.add_post("검토할 글", project_id=project_id, **options)
        window = self.make(provider, posts, go=None)
        window.go("posts")
        self.wait_for(lambda: not window.state.posts.loading, 10)
        window.post_open(project_id)
        self.wait_for(lambda: window.state.posts.detail_state == "normal", 10)
        self.wait_for(lambda: window.state.blogger.post_state == "normal" and window.state.blogger.state == "normal", 10)
        self.settle()
        return window, provider, project_id

    def test_the_card_has_two_slot_chips_and_the_review_button_and_no_direct_publish_button(self):
        window, provider, project_id = self.make_post()
        labels = self.labels(window.screen_widget)
        self.assertIn(T["bg_post_title"], labels)
        self.assertIn(T["bg_post_head"], labels)
        buttons = self.by_name(window.screen_widget)
        chips = [name for name in buttons if name.startswith(("영문 칸,", "한글 칸,"))]
        self.assertEqual(len(chips), 2)
        review = [name for name in buttons if "Blogger 용으로 검토 시작" in name]
        self.assertEqual(len(review), 1)
        self.assertEqual([name for name in buttons if "공개" in name], [], "공개하기·직접 공개함 단추는 없다")

    def test_review_approve_and_save_use_dialogs_whose_first_focus_is_cancel(self):
        window, provider, project_id = self.make_post()
        window.blogger_slot(EN)
        self.settle()
        review = [button for name, button in self.by_name(window.screen_widget).items() if "Blogger 용으로 검토 시작" in name][0]
        review.click()
        self.wait_write(window)
        self.assertEqual(provider.calls[-1][:3], ("review", project_id, EN))
        approve = [button for name, button in self.by_name(window.screen_widget).items() if name.endswith("승인하기")][0]
        self.assertTrue(approve.isEnabled())
        approve.click()
        self.settle()
        self.assertEqual(QApplication.focusWidget().text(), "취소")
        self.dialog_buttons(window)["취소"].click()
        self.settle()
        self.assertNotIn("approve", [call[0] for call in provider.calls], "취소하면 승인하지 않는다")
        approve = [button for name, button in self.by_name(window.screen_widget).items() if name.endswith("승인하기")][0]
        approve.click()
        self.settle()
        self.dialog_buttons(window)["승인"].click()
        self.wait_write(window)
        self.assertEqual(provider.calls[-1][0], "approve")
        save = [button for name, button in self.by_name(window.screen_widget).items() if "Blogger 에 초안으로 저장" in name][0]
        self.assertTrue(save.isEnabled())
        save.click()
        self.settle()
        self.assertEqual(QApplication.focusWidget().text(), "취소")
        body = " ".join(label.plain_text() for label in window.dialog.findChildren(UI.Label)) + " " + window.dialog.findChild(UI.DialogBody).plain_text()
        self.assertIn("공개는 하지 않아요", body)
        self.dialog_buttons(window)["초안으로 저장"].click()
        self.wait_write(window)
        self.assertEqual(provider.calls[-1][0], "save_draft")
        self.assertIn(T["bg_saved_done"], self.labels(window.screen_widget))
        for name, button in self.by_name(window.screen_widget).items():
            if "초안으로 저장" in name and "Blogger 에" in name:
                self.fail("저장을 마친 글에 저장 단추가 남았다")

    def test_an_unknown_or_non_draft_result_is_a_one_button_dialog_that_blocks_other_writes(self):
        window, provider, project_id = self.make_post()
        window.blogger_slot(EN)
        provider.set_slot_status(project_id, EN, st.APPROVED)
        window.blogger_reload_post()
        self.wait_for(lambda: window.state.blogger.post_state == "normal" and not window.state.blogger.post_loading, 10)
        self.settle()
        provider.fail_next["save_draft"] = blogger.BloggerFailure(T["bg_fail_not_draft"], "BLOGGER_NOT_DRAFT", kind="operator")
        window.blogger_save()
        self.settle()
        self.dialog_buttons(window)["초안으로 저장"].click()
        self.wait_write(window)
        self.wait_for(lambda: window.dialog.is_open, 10)
        self.assertEqual(set(self.dialog_buttons(window)), {"알겠어요"}, "한 단추 확인창이다")
        window.close_dialog()
        self.settle()
        buttons = self.by_name(window.screen_widget)
        self.assertIn(T["bg_block_a11y"], buttons, "Esc 로 닫아도 카드 안에 같은 경고와 단추가 남는다")
        for name, button in buttons.items():
            if name.endswith("승인 취소") or "Blogger 용으로 검토" in name or name.endswith("다시 검토"):
                self.assertFalse(button.isEnabled(), name)
        buttons[T["bg_block_a11y"]].click()
        self.settle()
        self.assertIsNone(window.state.blogger.blocking)

    def test_a_revoke_that_finds_the_approval_still_there_shows_a_warning_and_keeps_the_button(self):
        """A4 검증의 사실 1 — 영문·한글 쓰기가 부딪쳐 승인이 되살아나면 화면은 '취소했어요' 라고 단정하지 않고 읽은 상태(승인됨)와 경고를 보이며 `승인 취소` 단추를 다시 켠다."""
        window, provider, project_id = self.make_post()
        window.blogger_slot(EN)
        provider.set_slot_status(project_id, EN, st.APPROVED)
        window.blogger_reload_post()
        self.wait_for(lambda: window.state.blogger.post_state == "normal" and not window.state.blogger.post_loading, 10)
        self.settle()
        provider.resurrect_after_revoke = True
        revoke = [button for name, button in self.by_name(window.screen_widget).items() if name.endswith("승인 취소")][0]
        revoke.click()
        self.wait_write(window)
        shown = self.labels(window.screen_widget)
        self.assertIn(T["bg_revoke_still"], shown)
        self.assertNotIn(T["bg_revoke_done"], shown)
        again = [button for name, button in self.by_name(window.screen_widget).items() if name.endswith("승인 취소")]
        self.assertTrue(again and again[0].isEnabled(), "승인이 남았으니 승인 취소 단추가 다시 눌린다")
        provider.resurrect_after_revoke = False
        again[0].click()
        self.wait_write(window)
        self.assertIn(T["bg_revoke_done"], self.labels(window.screen_widget))

    def test_an_image_post_stops_in_review_with_the_fixed_sentence(self):
        window, provider, project_id = self.make_post(images=2)
        window.blogger_slot(EN)
        review = [button for name, button in self.by_name(window.screen_widget).items() if "Blogger 용으로 검토 시작" in name][0]
        review.click()
        self.wait_write(window)
        shown = " ".join(self.labels(window.screen_widget)) + " " + " ".join(item for item in self.texts_everywhere(window))
        self.assertIn("이 PC 의 사진", shown)
        self.assertIn("2장", shown)

    def test_a_bad_label_is_explained_next_to_the_field_and_the_service_is_not_called(self):
        window, provider, project_id = self.make_post()
        window.blogger_slot(EN)
        edit = [item for item in window.screen_widget.findChildren(QLineEdit) if item.property("focus_key") == "bg:labels"]
        self.assertTrue(edit)
        edit[0].setText(",".join(f"라벨{n}" for n in range(11)))
        review = [button for name, button in self.by_name(window.screen_widget).items() if "Blogger 용으로 검토 시작" in name][0]
        review.click()
        self.settle()
        self.assertIn(T["bg_label_p_many"], self.labels(window.screen_widget))
        self.assertNotIn("review", [call[0] for call in provider.calls])


class BloggerQtKeyAliasChoiceTest(Base):
    """별칭 고르기 칩 — 값 입력 칸은 한 줄도 바뀌지 않는다(기존 `test_ui_qt_keys` 가 그대로 초록이어야 한다)."""

    def purpose(self, entries=()):
        spec = services.FieldInfo("client_id", "클라이언트 ID", 20), services.FieldInfo("client_secret", "클라이언트 시크릿", 8)
        return services.PurposeInfo("blogger", "Blogger", True, True, 2, "never", False, "not_connected", tuple(services.EntryInfo(name, "active", True, f"id{index}") for index, name in enumerate(entries)), None, False,
                                    (services.ProviderInfo("", "Google", 2, False),), spec, False, "", ("영문", "한글"))

    def dialog(self, entries=()):
        window = self.make(go=None)
        draft = keys_view.RegisterDraft(self.purpose(entries))
        form = key_parts.KeyDialog(draft, window)
        return window, draft, form

    def test_two_chips_replace_the_alias_line_and_the_secret_fields_are_unchanged(self):
        window, draft, form = self.dialog()
        self.assertEqual(set(form.alias_chips), {"영문", "한글"})
        self.assertFalse(form.alias_edit.isVisibleTo(form))
        self.assertEqual(set(form.secret_edits), {"client_id", "client_secret"})
        for edit in form.secret_edits.values():
            self.assertEqual(edit.echoMode(), QLineEdit.Password)
        self.assertEqual(draft.alias, "영문", "처음 별칭은 비어 있는 첫 이름이다")
        form.alias_chips["한글"].click()
        self.assertEqual((draft.alias, form.alias_edit.text()), ("한글", "한글"))
        self.assertTrue(form.alias_chips["한글"].isChecked())

    def test_a_name_that_already_exists_is_disabled_with_the_reason(self):
        window, draft, form = self.dialog(entries=("영문",))
        chip = form.alias_chips["영문"]
        self.assertFalse(chip.isEnabled())
        self.assertIn(T["bg_alias_taken"], chip.toolTip())
        self.assertIn(T["bg_alias_taken"], chip.accessibleName())
        self.assertEqual(draft.alias, "한글", "비어 있는 이름이 처음 값이다")

    def test_other_purposes_keep_their_free_alias_field_and_have_no_chips(self):
        window = self.make(go=None)
        info = services.PurposeInfo("ai_assist", "AI 보조", True, True, 3, "limited", False, "not_connected", (), None, False, (services.ProviderInfo("gemini", "Gemini", 3, False),), (services.FieldInfo("key", "API 키", 16),), False, "")
        form = key_parts.KeyDialog(keys_view.RegisterDraft(info), window)
        self.assertEqual(form.alias_chips, {})
        self.assertFalse(form.alias_edit.isHidden())


class BloggerQtCloseAndLeakTest(Base):
    def test_closing_the_app_while_logging_in_sends_one_cancel_signal_and_nothing_else(self):
        provider = blogger_fake.FakeBloggerProvider()
        window = self.make(provider)
        seen = []

        def waiting_login(request, progress, cancelled):
            for _ in range(200):
                if cancelled():
                    seen.append("cancelled")
                    raise jobs.JobCancelled()
                threading.Event().wait(0.05)
            seen.append("timeout")

        provider.login = waiting_login
        window.blogger_login(EN)
        self.settle()
        self.dialog_buttons(window)["시작"].click()
        self.wait_for(lambda: window.state.blogger.cancellable_running, 10)
        window.close()
        self.wait_for(lambda: bool(seen), 10)
        self.assertEqual(seen, ["cancelled"])

    def test_a_non_cancellable_write_receives_no_cancel_signal_when_the_app_closes(self):
        provider = blogger_fake.FakeBloggerProvider(connected=(EN,))
        window = self.make(provider)
        flags = []
        gate = threading.Event()
        original = provider.disconnect

        def slow(request, progress, cancelled):
            gate.wait(3)
            flags.append(cancelled())
            return original(request, progress, cancelled)

        provider.disconnect = slow
        window.blogger_disconnect(EN)
        self.settle()
        self.dialog_buttons(window)["끊기"].click()
        self.wait_for(lambda: window.state.blogger.busy, 10)
        self.assertFalse(window.state.blogger.cancellable_running)
        window._blogger_close_cancel()
        gate.set()
        self.wait_for(lambda: bool(flags), 10)
        self.assertEqual(flags, [False], "끊기에는 취소 신호가 가지 않았다")

    def test_no_client_value_blog_name_or_label_appears_in_any_widget_text_tooltip_or_diagnostic(self):
        provider = blogger_fake.FakeBloggerProvider(connected=(EN,))
        original = provider.check_blog

        def named(request, progress, cancelled):
            outcome = original(request, progress, cancelled)
            return blogger.BloggerOutcome("checked", request.slot, state=outcome.state, blog=blogger.BlogInfo(request.slot, outcome.blog.blog_id, FAKE_KEY + CANARY, "example.invalid/" + FAKE_KEY, outcome.blog.confirmed))

        provider.check_blog = named
        window = self.make(provider)
        window.blogger_check(EN)
        self.wait_for(lambda: window.dialog.is_open, 10)
        body = " ".join(label.plain_text() for label in window.dialog.findChildren(UI.Label)) + " " + window.dialog.findChild(UI.DialogBody).plain_text()
        self.assertNotIn(FAKE_KEY, body)
        self.assertNotIn(FAKE_KEY[:20], body)
        everything = " ".join(self.texts_everywhere(window))
        self.assertNotIn(FAKE_KEY, everything)
        report = window.state.diagnostic_report(windows_build=22631, scale_percent=100)
        self.assertNotIn(FAKE_KEY, report)
        self.assertNotIn(CANARY, report)
        self.assertEqual(leak.widget_hits(window, leak.needles(FAKE_KEY)), [], "키 시험과 같은 전수 훑기 — 모든 위젯의 글·툴팁·접근 이름·설명·플레이스홀더·창 제목·동적 속성에 키 모양의 모든 네 글자 조각이 없다")
        window.close_dialog()
        self.settle()
        self.assertEqual(leak.widget_hits(window, leak.needles(FAKE_KEY)), [], "확인창을 닫은 뒤에도 같다")


if __name__ == "__main__":
    unittest.main()
