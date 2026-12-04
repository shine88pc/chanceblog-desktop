"""블로그 관리 Blogger 폼의 '내 블로그 가져오기'(INPUTS-2 B, 운영자 확인 073 ①, 결정 D-1129)와 새 GitHub Pages 폼의 공개 주소 미리 채움(D-1128)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen)
가짜 공급자로 눌림→읽기→칩→칸 채우기를 끝까지 본다. **PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 순수 부분은 `test_blog_import`·`test_ui_blog_import_adapter`·`test_ui_blogs_prefill`).
사용자의 클립보드·보관소·데이터 폴더·설정 파일은 건드리지 않는다(가짜 공급자만 — 진짜 네트워크·파일 선택창 없음).

지키는 것:
  1) 로그인 스위치가 닫힌 판은 상자도 단추도 없고 공급자 호출 0 · 로그인 전에는 단추 없이 이유 한 줄뿐(가짜 단추 없음) · 로그인한 슬롯에서만 단추가 있고 **누르기 전에는 읽기 0**.
  2) 한 번 누르면 읽기 하나(구글에 한 번 묻기)와 '읽는 중' 모습, 도착하면 칩 목록과 한 줄. 칩을 고르면 번호 칸(과 비었거나 앱 제안인 이름 칸)만 채우고 **저장하지 않는다**(저장 전 표시가 켜진다). 사용자가 쓴 이름은 덮지 않는다.
  3) 같은 칩을 두 번 눌러도 안전 · 번호 칸을 고치면 '고른 블로그' 표시를 거두되 치던 글·포커스는 그대로 · 상자는 그 자리에서만 바뀌고(화면 전체를 다시 그리지 않는다) 다른 칸의 입력·포커스를 건드리지 않는다.
  4) 실패는 쉬운 문장 한 줄(기술 글·예외 글이 새지 않는다)이고 폼은 그대로 · 복원 중이거나 다른 일이 도는 중이면 시작하지 않고 한 줄로만 알린다 · 연결 상태가 폼보다 늦게 도착하면 그때 상자가 생긴다.
  5) 칩은 접근 이름·키보드(Space)가 있고 고른 뒤 포커스가 같은 칩으로 돌아온다 · 긴 이름은 줄이고 툴팁에 전체 이름 · 여섯 크기에서 글자 잘림·눌림·가로 스크롤이 없다.
  6) 새 GitHub Pages 폼은 저장소 연결의 주소 제안이 있으면 공개 주소 칸에 미리 채우고(저장 전 표시 없음) 없으면 비워 둔다.
"""
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from chanceblog_desktop.ui.core import blog_form as bf  # noqa: E402
from chanceblog_desktop.ui.core import blog_import as bi  # noqa: E402
from chanceblog_desktop.ui.core import blogger_fake, blogs, jobs, open_state, services, text  # noqa: E402

from test_ui_qt_blogs import HAVE, PICKED, SIZES, Base  # noqa: E402,I001

if HAVE:
    import ui_offscreen
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QWidget
    from chanceblog_desktop.ui.qt import blog_import as qt_import
    from chanceblog_desktop.ui.qt import blog_parts
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module

T = text.T
EN, KO = "blogger_en", "blogger_ko"
ALL_OPEN = open_state.OpenState(blogger_input=True, blogger_login=True, blogger_draft=True)
LOGIN_ONLY = open_state.OpenState(blogger_input=True, blogger_login=True)
INPUT_ONLY = open_state.OpenState(blogger_input=True)
CLOSED = open_state.OpenState()
ADDRESS = "https://example-owner.github.io/example-repo/"                      # 예시 주소(실제 이름 아님)
CANARY = "CANARY_" + "LIST_" + "ERROR_" + "zxcvb"


class GatedBlogger(blogger_fake.FakeBloggerProvider):
    """목록 읽기와 연결 상태 읽기가 **시험이 문을 열어 줄 때까지** 기다리는 가짜 공급자 — 시간에 기대지 않아서 느리거나 바쁜 PC 에서도 '읽는 중' 과 '아직 모름' 을 확실히 본다(문은 처음에 열려 있다)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.gate, self.state_gate = threading.Event(), threading.Event()
        self.gate.set()
        self.state_gate.set()
        self.entered = []                                                          # 목록 읽기에 들어온 슬롯(문 앞에서 적는다 — 기다리는 동안에도 세어진다)

    def list_blogs(self, request, progress, cancelled):
        self.entered.append(request.slot)
        if not self.gate.wait(30):
            raise AssertionError("시험이 목록 읽기의 문을 열어 주지 않았다")
        return super().list_blogs(request, progress, cancelled)

    def load_state(self, progress, cancelled):
        if not self.state_gate.wait(30):
            raise AssertionError("시험이 연결 상태 읽기의 문을 열어 주지 않았다")
        return super().load_state(progress, cancelled)

    def reads(self):
        return [call for call in self.calls if call[0] == "list_blogs"]


def note_text(box):
    """상자의 결과·이유 한 줄(없으면 빈 글)."""
    note = box.note
    if note is None:
        return ""
    return note.text.plain_text() if isinstance(note, blog_parts.NoticeBar) else note.plain_text()


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ImportBase(Base):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(open_state, "read_open_state", return_value=ALL_OPEN)
        self.read_open = patcher.start()
        self.addCleanup(patcher.stop)

    def make_import(self, blogger=None, state=ALL_OPEN, provider=None, size=(1366, 768), wait_state=True):
        self.read_open.return_value = state
        self.blogger = blogger if blogger is not None else GatedBlogger(logged_in=(EN,))
        self.provider = provider or blogs.FakeBlogsProvider()
        window = shell_module.AppShell(services.FakeHomeProvider(), blogs=self.provider, blogger=self.blogger, file_picker=lambda parent, title, filters: PICKED, url_opener=lambda url: True, autoload=False)
        window.resize(*size)
        window.show()
        self.addCleanup(self.close_window, window)
        self.addCleanup(self.blogger.gate.set)                                    # 정리는 거꾸로 돈다 — 창을 닫기 전에 문을 먼저 열어 기다리는 일감이 풀린다
        self.addCleanup(self.blogger.state_gate.set)
        self.settle()
        self.activate(window)
        window.go("blogs")
        ui_offscreen.wait_until(self.app, lambda: window.state.blogs.state != "loading" and not window.state.blogs.loading, 10)
        if wait_state and state.blogger_login:
            self.wait_for(lambda: window.state.blogger.state == "normal" and not window.state.blogger.loading)
        self.settle()
        return window

    def wait_for(self, condition, seconds=10):
        seconds = max(seconds, 30)                                                # 공용 PC 는 다른 일로 바쁘다 — 기다림 한도만 넉넉히(단언은 그대로)
        self.assertTrue(ui_offscreen.wait_until(self.app, condition, seconds), f"{seconds}초 안에 기다린 상태가 되지 않았다")

    def open_blogger_form(self, window):
        return self.add_blog(window, "blogger")                                    # 빈 Blogger 슬롯(영문)의 새 폼 — 셸의 길 그대로

    def press_import(self, window):
        self.ui(window).import_box.button.click()

    def wait_chips(self, window):
        self.wait_for(lambda: bool(self.ui(window).import_box.chips))
        self.settle()
        return self.ui(window).import_box

    def pick_chip(self, window, index):
        self.ui(window).import_box.chips[index].click()                           # 눌러서 상자가 다시 짜지면 옛 칩은 지워진다 — 늘 새로 찾는다
        self.settle()
        return self.ui(window)

    def box_texts(self, window):
        found = []
        for widget in window.findChildren(QWidget):
            found += [widget.accessibleName(), widget.accessibleDescription(), widget.toolTip()]
            if isinstance(widget, QAbstractButton | QLabel):
                found.append(widget.text())
            if isinstance(widget, UI.Label):
                found.append(widget.plain_text())
        return [item for item in found if isinstance(item, str) and item]


class ImportOffAndLoginTest(ImportBase):
    def test_every_switch_closed_or_only_the_input_switch_open_draws_no_box_and_calls_nothing(self):
        for state in (CLOSED, INPUT_ONLY):
            with self.subTest(state=state):
                window = self.make_import(GatedBlogger(logged_in=(EN,)), state=state)
                ui = self.open_blogger_form(window)
                self.assertIsNone(ui.import_slot)
                self.assertEqual(window.screen_widget.findChildren(qt_import.ImportBox), [])
                shown = self.box_texts(window)
                for key in ("bgi_title", "bgi_button", "bgi_box_a11y", "bgi_button_a11y", "bgi_login_needed"):
                    self.assertNotIn(T[key], shown, f"{key}: 스위치가 닫힌 판에 가짜 단추·안내가 없다")
                self.assertEqual(self.blogger.calls, [], "스위치가 닫힌 판은 공급자를 한 번도 부르지 않는다")
                self.assertEqual(window.state.blog_import.started, 0)

    def test_before_login_the_box_has_no_button_only_the_reason_line_and_nothing_is_read(self):
        window = self.make_import(GatedBlogger())                                  # 로그인한 슬롯이 없다
        ui = self.open_blogger_form(window)
        box = ui.import_box
        self.assertEqual((box.mode, box.button, box.chips), (bi.LOGIN, None, []))
        self.assertEqual(note_text(box), T["bgi_login_needed"])
        self.assertEqual(box.findChildren(QAbstractButton), [], "로그인 전에는 눌리는 부품이 하나도 없다")
        self.assertNotIn(T["bgi_button"], [button.text() for button in window.screen_widget.findChildren(QAbstractButton)], "로그인 전에는 가져오기 단추가 어디에도 없다(제목 글은 단추 글과 같은 말이라 단추만 센다)")
        window.blog_import_start()                                               # 누를 단추가 없지만 신호가 어떻게든 오더라도 읽지 않는다
        self.settle(8)
        self.assertEqual((self.blogger.entered, self.blogger.reads(), window.state.blog_import.started), ([], [], 0))

    def test_after_login_the_button_is_there_and_nothing_is_read_until_it_is_pressed(self):
        window = self.make_import()
        ui = self.open_blogger_form(window)
        box = ui.import_box
        self.assertEqual(box.mode, bi.READY)
        self.assertEqual((box.button.text(), box.button.accessibleName(), box.button.isEnabled()), (T["bgi_button"], T["bgi_button_a11y"], True))
        self.assertEqual(box.accessibleName(), T["bgi_box_a11y"])
        self.assertIn(T["bgi_desc"], {label.plain_text() for label in box.findChildren(UI.Label)})
        self.assertGreaterEqual(box.button.height(), 36, "누르는 칸은 36px 이상")
        self.settle(10)
        self.assertEqual((self.blogger.entered, self.blogger.reads(), window.state.blog_import.started), ([], [], 0), "누르기 전에는 읽기가 0 이다")
        self.assertEqual([call[0] for call in self.blogger.calls], ["load_state"], "화면을 열며 한 것은 파일을 읽는 연결 상태 읽기뿐이다")

    def test_the_box_is_only_in_blogger_forms_and_a_slot_that_is_not_logged_in_says_so(self):
        window = self.make_import()
        window.blog_select("naver_a")
        self.settle()
        self.assertIsNone(self.ui(window).import_slot, "네이버 폼에는 없다")
        window.blog_select(KO)                                                     # 등록한 Blogger 한글 — 로그인하지 않았다
        self.settle()
        box = self.ui(window).import_box
        self.assertEqual((box.mode, box.button), (bi.LOGIN, None))
        self.assertEqual(note_text(box), T["bgi_login_needed"])
        self.add_blog(window, "github")
        self.assertIsNone(self.ui(window).import_slot, "GitHub Pages 폼에는 없다")
        self.assertEqual(self.blogger.reads(), [])


class ImportFlowTest(ImportBase):
    def test_pressing_reads_once_shows_the_working_state_then_the_chips_and_changes_only_the_box(self):
        blogger = GatedBlogger(logged_in=(EN,))
        blogger.gate.clear()
        window = self.make_import(blogger)
        ui = self.open_blogger_form(window)
        box, screen = ui.import_box, window.screen_widget
        self.press_import(window)
        self.wait_for(lambda: blogger.entered == [EN])
        self.settle()
        working = self.ui(window).import_box
        self.assertIsNot(working, box, "상자만 새로 짜인다")
        self.assertIs(window.screen_widget, screen, "화면 전체를 다시 그리지 않는다")
        self.assertEqual((working.button.isEnabled(), note_text(working), working.chips), (False, T["bgi_working"], []))
        blogger.gate.set()
        done = self.wait_chips(window)
        self.assertEqual([chip.text() for chip in done.chips], [name for _blog_id, name in blogger_fake.SAMPLE_BLOGS])
        self.assertEqual(note_text(done), T["bgi_found"].format(n=len(blogger_fake.SAMPLE_BLOGS)))
        self.assertEqual((done.button.text(), done.button.isEnabled()), (T["bgi_button_again"], True))
        self.assertIs(window.screen_widget, screen)
        self.assertEqual((blogger.entered, blogger.reads()), ([EN], [("list_blogs", EN)]), "읽기는 정확히 한 번")

    def test_choosing_a_chip_fills_the_number_and_the_suggested_name_and_does_not_save(self):
        window = self.make_import()
        ui = self.open_blogger_form(window)
        self.assertFalse(window.state.blogs.has_unsaved(), "열자마자는 앱 닫기 확인이 세는 입력이 없다(앱이 미리 넣은 제안 이름은 세지 않는다)")
        self.press_import(window)
        self.wait_chips(window)
        write_calls = list(window.state.blogs.provider.calls)
        first_id, first_name = blogger_fake.SAMPLE_BLOGS[0]
        ui = self.pick_chip(window, 0)
        self.assertEqual((ui.fields["blog_ref"].edit.text(), ui.fields["display_name"].edit.text()), (first_id, first_name))
        box = ui.import_box
        self.assertEqual([chip.isChecked() for chip in box.chips], [True, False])
        self.assertEqual((box.note.level, note_text(box)), ("ok", " ".join([T["bgi_chosen"], T["bgi_chosen_name"], T["bgi_chosen_save"]])))
        self.assertTrue(window.state.blogs.has_unsaved(), "고른 값은 저장 전 입력이다(새 폼은 '저장 전' 표지를 따로 달지 않으므로 앱 닫기 확인이 세는 컨트롤러의 상태로 본다)")
        self.assertEqual(window.state.blogs.provider.calls, write_calls, "고르기는 블로그 저장소에 아무것도 쓰지 않는다")
        self.assertNotIn("save", [call[0] for call in window.state.blogs.provider.calls])

    def test_a_name_the_user_typed_is_kept_and_only_the_number_is_filled(self):
        window = self.make_import()
        self.open_blogger_form(window)
        self.type_into(window, "display_name", "내가 정한 이름")
        self.press_import(window)
        self.wait_chips(window)
        ui = self.pick_chip(window, 1)
        self.assertEqual((ui.fields["blog_ref"].edit.text(), ui.fields["display_name"].edit.text()), (blogger_fake.SAMPLE_BLOGS[1][0], "내가 정한 이름"))
        self.assertEqual(note_text(ui.import_box), " ".join([T["bgi_chosen"], T["bgi_chosen_name_kept"], T["bgi_chosen_save"]]))

    def test_pressing_the_same_chip_twice_is_harmless(self):
        window = self.make_import()
        self.open_blogger_form(window)
        self.press_import(window)
        self.wait_chips(window)
        first = self.pick_chip(window, 0)
        before = (first.fields["blog_ref"].edit.text(), first.fields["display_name"].edit.text(), note_text(first.import_box))
        again = self.pick_chip(window, 0)
        self.assertEqual((again.fields["blog_ref"].edit.text(), again.fields["display_name"].edit.text(), note_text(again.import_box)), before)
        self.assertEqual([chip.isChecked() for chip in again.import_box.chips], [True, False], "다시 눌러도 표시가 꺼지지 않는다")
        self.assertEqual(self.blogger.reads(), [("list_blogs", EN)], "다시 눌러도 읽지 않는다")

    def test_editing_the_number_after_choosing_withdraws_the_mark_and_keeps_what_was_typed_and_the_focus(self):
        window = self.make_import()
        self.open_blogger_form(window)
        self.press_import(window)
        self.wait_chips(window)
        self.pick_chip(window, 0)
        screen = window.screen_widget
        self.type_into(window, "blog_ref", "9999999999")
        ui = self.ui(window)
        edit = ui.fields["blog_ref"].edit
        self.assertIs(window.screen_widget, screen)
        self.assertEqual(edit.text(), "9999999999", "친 글이 그대로다")
        self.assertIs(QApplication.focusWidget(), edit, "상자를 바꿔도 포커스는 번호 칸에 있다")
        box = ui.import_box
        self.assertEqual([chip.isChecked() for chip in box.chips], [False, False])
        self.assertEqual(note_text(box), T["bgi_found"].format(n=len(blogger_fake.SAMPLE_BLOGS)))

    def test_the_arrival_of_the_list_keeps_the_typed_text_the_widget_and_the_focus_of_another_field(self):
        blogger = GatedBlogger(logged_in=(EN,))
        blogger.gate.clear()
        window = self.make_import(blogger)
        ui = self.open_blogger_form(window)
        self.type_into(window, "display_name", "치던 이름")
        edit, screen = ui.fields["display_name"].edit, window.screen_widget
        self.focus(edit)
        self.press_import(window)
        self.wait_for(lambda: blogger.entered == [EN])
        blogger.gate.set()
        self.wait_chips(window)
        ui = self.ui(window)
        self.assertIs(ui.fields["display_name"].edit, edit, "칸 부품이 그대로다(화면을 다시 그리지 않았다)")
        self.assertIs(window.screen_widget, screen)
        self.assertEqual(edit.text(), "치던 이름")
        self.assertIs(QApplication.focusWidget(), edit, "목록이 도착해도 치던 칸의 포커스가 그대로다")

    def test_a_failed_read_shows_one_easy_sentence_and_changes_nothing_and_a_retry_works(self):
        window = self.make_import()
        ui = self.open_blogger_form(window)
        before = (ui.fields["blog_ref"].edit.text(), ui.fields["display_name"].edit.text())
        self.blogger.fail_next["list_blogs"] = jobs.JobFailure(T["bgi_fail_server"], "BLOGGER_SERVER")
        self.press_import(window)
        self.wait_for(lambda: note_text(self.ui(window).import_box) == T["bgi_fail_server"])
        box = self.ui(window).import_box
        self.assertEqual((box.note.level, box.chips, box.button.text(), box.button.isEnabled()), ("error", [], T["bgi_button"], True))
        self.assertEqual((self.ui(window).fields["blog_ref"].edit.text(), self.ui(window).fields["display_name"].edit.text()), before)
        self.press_import(window)                                                  # 다시 누르면 지난 실패 글을 거두고 읽는다
        done = self.wait_chips(window)
        self.assertEqual(note_text(done), T["bgi_found"].format(n=len(blogger_fake.SAMPLE_BLOGS)))
        self.assertEqual(len(self.blogger.reads()), 2)

    def test_an_unexpected_error_inside_the_read_shows_the_easy_sentence_and_leaks_no_technical_text(self):
        window = self.make_import()
        self.open_blogger_form(window)
        self.blogger.fail_next["list_blogs"] = RuntimeError(CANARY)
        self.press_import(window)
        self.wait_for(lambda: note_text(self.ui(window).import_box) == T["job_failed"])
        self.assertTrue(all(CANARY not in item for item in self.box_texts(window)), "예외 글이 화면 어디에도 없다")
        self.assertEqual(self.ui(window).import_box.note.level, "error")
        self.assertEqual(window.state.blog_import.working, None)

    def test_restoring_or_another_running_job_refuses_with_one_line_and_reads_nothing(self):
        window = self.make_import()
        self.open_blogger_form(window)
        window.state.blog_import.save_gate = lambda: True                          # 백업을 되돌리는 중
        window._render_blog_import()
        self.settle()
        box = self.ui(window).import_box
        self.assertEqual((box.mode, box.button.isEnabled(), note_text(box)), (bi.BLOCKED, False, T["bgi_why_restoring"]))
        with mock.patch.object(window, "notify") as notify:
            window.blog_import_start()
        notify.assert_called_once_with(T["backup_blocks_save"])
        self.assertEqual((self.blogger.entered, window.state.blog_import.started), ([], 0))

    def test_a_second_press_while_the_first_read_runs_says_busy_and_does_not_start_another(self):
        blogger = GatedBlogger(logged_in=(EN,))
        blogger.gate.clear()
        window = self.make_import(blogger)
        self.open_blogger_form(window)
        self.press_import(window)
        self.wait_for(lambda: blogger.entered == [EN])
        with mock.patch.object(window, "notify") as notify:
            window.blog_import_start()
        notify.assert_called_once_with(T["bg_notice_busy"])
        blogger.gate.set()
        self.wait_chips(window)
        self.assertEqual((blogger.entered, blogger.reads()), ([EN], [("list_blogs", EN)]))


class ImportArrivalAndSlotsTest(ImportBase):
    def test_the_box_appears_when_the_connection_state_arrives_after_the_form_opened_and_the_typed_text_stays(self):
        blogger = GatedBlogger(logged_in=(EN,))
        blogger.state_gate.clear()
        window = self.make_import(blogger, wait_state=False)
        ui = self.open_blogger_form(window)
        self.assertIsNone(ui.import_slot, "연결 상태를 아직 모르면 단추도 이유도 지어내지 않는다")
        self.type_into(window, "display_name", "먼저 쓴 이름")
        blogger.state_gate.set()
        self.wait_for(lambda: self.ui(window).import_slot is not None)
        self.settle()
        ui = self.ui(window)
        self.assertEqual((ui.import_box.mode, ui.fields["display_name"].edit.text()), (bi.READY, "먼저 쓴 이름"))
        self.assertEqual((self.blogger.entered, window.state.blog_import.started), ([], 0))

    def test_the_list_belongs_to_the_slot_it_was_read_for(self):
        window = self.make_import()
        self.open_blogger_form(window)
        self.press_import(window)
        self.wait_chips(window)
        window.blog_select(KO)
        self.settle()
        other = self.ui(window).import_box
        self.assertEqual((other.chips, other.button), ([], None), "다른 슬롯의 폼에 이 슬롯의 목록이 보이지 않는다")
        window.blog_select(EN)
        self.settle()
        back = self.ui(window).import_box
        self.assertEqual(len(back.chips), len(blogger_fake.SAMPLE_BLOGS), "돌아오면 읽어 둔 목록이 그대로다")
        self.assertEqual(self.blogger.reads(), [("list_blogs", EN)])

    def test_a_box_of_another_slot_is_never_put_into_the_place_of_this_slot(self):
        """상자만 그 자리에서 바꾸는 길은 같은 슬롯일 때만이다 — 화면이 아직 옛 폼인 사이에 열린 폼의 슬롯이 바뀐 채 다시 짜라는 일이 오면 자리를 바꾸지 않고 화면 전체를 다시 그린다(다른 슬롯의 칩·단추가 이 슬롯의 자리에 얹히지 않는다)."""
        window = self.make_import(GatedBlogger(logged_in=(EN, KO)))
        self.open_blogger_form(window)
        self.press_import(window)
        self.wait_chips(window)
        holder = self.ui(window).import_slot
        self.assertEqual((holder.slot_key, self.ui(window).import_box.slot), (EN, EN))
        self.assertTrue(window.state.blogs.select(KO))                                  # 컨트롤러만 바꾼다 — 화면은 아직 영문 폼이다
        window._render_blog_import()
        self.settle()
        ui = self.ui(window)
        self.assertEqual((ui.import_slot.slot_key, ui.import_box.slot), (KO, KO), "자리와 상자가 같은 슬롯의 것이다")
        self.assertIsNot(ui.import_slot, holder, "화면 전체를 다시 그렸다")


class ImportViewTest(ImportBase):
    def test_chips_have_names_work_with_space_and_the_focus_comes_back_to_the_chip_after_choosing(self):
        window = self.make_import()
        self.open_blogger_form(window)
        self.press_import(window)
        box = self.wait_chips(window)
        self.assertEqual(box.findChildren(UI.Label)[0].plain_text(), T["bgi_title"])
        for index, chip in enumerate(box.chips):
            blog_id, name = blogger_fake.SAMPLE_BLOGS[index]
            self.assertEqual(chip.accessibleName(), T["bgi_chip_a11y"].format(name=name, blog_id=blog_id))
            self.assertNotEqual(chip.focusPolicy(), Qt.NoFocus)
            self.assertGreaterEqual(chip.height(), 36)
        self.focus(box.chips[1])
        QTest.keyClick(box.chips[1], Qt.Key_Space)
        self.settle(8)
        focused = QApplication.focusWidget()
        self.assertIsNotNone(focused)
        self.assertEqual(focused.property("focus_key"), "blogs:import:chip:1", "고른 뒤 포커스가 같은 칩으로 돌아온다")
        self.assertTrue(focused.isChecked())
        self.assertEqual(self.ui(window).fields["blog_ref"].edit.text(), blogger_fake.SAMPLE_BLOGS[1][0])

    def test_a_rebuilt_box_gives_the_keyboard_focus_back_to_the_same_keyed_part(self):
        """상자가 칩을 고르는 길이 아닌 까닭으로 다시 짜져도(한 줄이 바뀔 때) 상자 안에 있던 키보드 포커스는 같은 열쇠의 새 부품으로 돌아온다 — 칩을 고르는 길은 돌려주기를 한 번 더 하지만 이 길은 상자를 다시 짜는 함수의 돌려주기뿐이다."""
        import dataclasses
        window = self.make_import()
        self.open_blogger_form(window)
        self.press_import(window)
        self.wait_chips(window)
        importer = window.state.blog_import
        for key, part in (("blogs:import", lambda current: current.button), ("blogs:import:chip:1", lambda current: current.chips[1])):
            with self.subTest(key=key):
                before = self.ui(window).import_box
                self.focus(part(before))
                self.assertEqual(QApplication.focusWidget().property("focus_key"), key)
                found = importer.fresh(EN, window.state.blogger)
                importer.results[EN] = (importer.results[EN][0], dataclasses.replace(found, more=not found.more))        # 한 줄이 바뀐다('더 있음' 문장 ↔ 처음 문장) — 고르기도 읽기도 아닌 다시 그리기
                window._render_blog_import()
                self.settle()
                after = self.ui(window).import_box
                self.assertIsNot(after, before, "상자가 새로 짜졌다")
                self.assertIs(QApplication.focusWidget(), part(after), "포커스가 같은 열쇠의 새 부품에 있다")

    def test_long_unnamed_and_more_results_are_cut_named_and_told_without_leaking_the_full_text_into_the_chip(self):
        blogger = GatedBlogger(logged_in=(EN,))
        blogger.blogs[EN] = (("1234567890", "가" * 70), ("2345678901", ""), ("3456789012", "짧은 이름"))
        blogger.blogs_more = True
        window = self.make_import(blogger)
        self.open_blogger_form(window)
        self.press_import(window)
        box = self.wait_chips(window)
        long_chip, unnamed, short = box.chips
        self.assertLessEqual(len(long_chip.text()), bi.NAME_SHOWN)
        self.assertNotEqual(long_chip.text(), "가" * 70)
        self.assertEqual(long_chip.toolTip(), bf.shown("가" * 70, bi.FULL_SHOWN), "툴팁에는 (한도 안의) 전체 이름이 있다")
        self.assertEqual((unnamed.text(), short.text(), short.toolTip()), (T["bgi_unnamed"], "짧은 이름", ""))
        self.assertEqual(note_text(box), T["bgi_found_more"].format(n=3))

    def test_fifty_chips_never_clip_squeeze_or_scroll_sideways_at_any_size_and_the_save_row_stays_in_the_window(self):
        blogger = GatedBlogger(logged_in=(EN,))
        blogger.blogs[EN] = tuple((str(1000000000 + index), ("긴 블로그 이름 " * 5 + str(index)) if index % 3 == 0 else f"블로그 {index}") for index in range(55))
        for size in SIZES:
            with self.subTest(size=size):
                window = self.make_import(blogger, size=size)
                self.open_blogger_form(window)
                self.press_import(window)
                box = self.wait_chips(window)
                self.assertEqual(len(box.chips), bi.MAX_CHIPS, "50개까지만 그린다")
                self.settle(8)
                self.assertEqual(ui_offscreen.find_clipping(window), [], f"{size}: 칩 목록")
                self.assertEqual(ui_offscreen.find_squeezed(window), [], f"{size}: 칩 목록")
                ui = self.pick_chip(window, 3)
                self.settle(6)
                self.assertEqual(ui_offscreen.find_clipping(window), [], f"{size}: 고른 뒤")
                self.assertEqual(ui_offscreen.find_squeezed(window), [], f"{size}: 고른 뒤")
                self.assertEqual((window.scroll.horizontalScrollBar().maximum(), ui.form_scroll.horizontalScrollBar().maximum()), (0, 0), f"{size}: 가로 스크롤이 없다")
                if size != (900, 560):
                    save = self.action(window, "save")
                    self.assertLessEqual(save.mapTo(window, save.rect().bottomLeft()).y(), window.height(), f"{size}: 저장 단추가 창 안에 보인다")
                self.close_window(window)


class PrefillQtTest(ImportBase):
    def test_the_new_pages_form_shows_the_public_address_suggestion_and_is_not_unsaved(self):
        window = self.make_import(provider=blogs.FakeBlogsProvider("normal", site_address=ADDRESS), state=CLOSED)
        ui = self.add_blog(window, "github")
        view = ui.fields["blog_ref"]
        self.assertEqual(view.edit.text(), ADDRESS)
        self.assertFalse(window.state.blogs.has_unsaved(), "앱이 미리 채운 주소는 사용자가 친 입력이 아니다(앱 닫기 확인이 세지 않는다)")
        self.assertIn(T["blogs_ref_prefilled"], {label.plain_text() for label in view.findChildren(UI.Label)})
        self.type_into(window, "blog_ref", ADDRESS + "x/")
        self.assertTrue(window.state.blogs.has_unsaved(), "고치면 저장 전 입력으로 센다")

    def test_without_a_suggestion_the_address_box_stays_empty(self):
        window = self.make_import(state=CLOSED)
        ui = self.add_blog(window, "github")
        self.assertEqual(ui.fields["blog_ref"].edit.text(), "")
        self.assertNotIn(T["blogs_ref_prefilled"], {label.plain_text() for label in ui.fields["blog_ref"].findChildren(UI.Label)})


if __name__ == "__main__":
    unittest.main()
