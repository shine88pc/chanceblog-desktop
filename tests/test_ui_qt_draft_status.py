"""초안 완성도 한 줄 점검·레퍼런스 반영 상태 한 줄의 Qt(offscreen) 시험(결정 D-1205) — PySide6 가 있을 때만 돈다(창을 띄우지 않는다).

지키는 것:
  1) ① 단계 레퍼런스 카드의 반영 상태 한 줄 — 처음엔 `레퍼런스 없음`, 참고 URL 을 적으면 `미연결 … 초안을 만들면 들어가요`, 초안을 만들면 `반영 중`.
     그 어느 문장에도 주소(URL)가 들어가지 않는다(개수만).
  2) ② 초안 작성 화면의 초안 완성도 한 줄 — 처음엔 빠진 것(사진)을 말하고, 제목을 지우면 그 자리에서 문장이 바뀌며, 사진을 넣고 확인해 자리를 넣으면 완료 한 줄이 된다.
  3) ② 화면의 레퍼런스 반영 상태 한 줄이 참고 URL 을 적을 때 그 자리에서 바뀐다.
"""
import datetime
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from test_ui_drafts_core import APPLIANCE, GENERIC, OTHER_CHANNEL, SOFTWARE, STOPPED  # noqa: E402

from chanceblog_desktop.ui.core import candidates as cd, services, text  # noqa: E402
from chanceblog_desktop.ui.core.clock import FixedClock  # noqa: E402

T = text.T
HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen  # noqa: E402
    ui_offscreen.prepare_environment()
    from PySide6.QtWidgets import QAbstractButton, QPlainTextEdit  # noqa: E402
    from chanceblog_desktop.ui.qt import app as qapp  # noqa: E402
    from chanceblog_desktop.ui.qt import shell as shell_module  # noqa: E402

NOW = datetime.datetime(2026, 11, 6, 20, 10)
URL_ONE = "https://example.com/ref-one"


def candidates_with(*extra):
    provider = cd.FakeCandidatesProvider()
    provider.candidates = [*provider.candidates, *extra]
    return provider


def photo_path(number):
    return f"C:/Users/UNIQ-USERDIR-d5k/Pictures/UNIQ-FILE-d5k-{number:02d}.jpg"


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
        self.opened = []

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def make(self, size=(1366, 768)):
        window = shell_module.AppShell(services.FakeHomeProvider(), candidates=candidates_with(GENERIC, SOFTWARE, APPLIANCE, STOPPED, OTHER_CHANNEL), autoload=False,
                                       clock=FixedClock(NOW), clipboard=lambda value: True, url_opener=lambda url: self.opened.append(url) or True)
        window.resize(*size)
        window.show()
        self.addCleanup(lambda: (window.state.drafts.leave(), window.close()))
        self.settle()
        window.go("drafts")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        return window

    def buttons(self, window):
        return {button.property("focus_key"): button for button in window.screen_widget.findChildren(QAbstractButton) if button.property("focus_key")}

    def url_field(self, window):
        found = [edit for edit in window.screen_widget.findChildren(QPlainTextEdit) if edit.property("focus_key") == "drf-field:urls"]
        self.assertEqual(len(found), 1, "참고 URL 칸이 하나 보인다")
        return found[0]

    def to_draft(self, window):
        row = window.state.candidates.rows()[0]
        window.cand_open(row.candidate.candidate_id)
        self.settle(3)
        button = self.buttons(window)["write:make-draft"]
        self.assertTrue(button.isEnabled())
        button.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.drafts.state == "normal" and not window.state.drafts.busy, 15))
        self.settle(4)


class DraftStatusQtTest(Base):
    def test_step_one_reference_card_shows_none_then_waiting_without_the_url(self):
        window = self.make()
        ui = window.screen_widget.write_ui
        self.assertIsNotNone(ui.reference_status)
        self.assertTrue(ui.reference_status.isVisibleTo(window.screen_widget))
        self.assertEqual(ui.reference_status.plain_text(), T["drf_refstat_none"])
        self.url_field(window).setPlainText(URL_ONE)
        self.settle(3)
        self.assertEqual(window.state.drafts.fields.get("urls"), URL_ONE)
        self.assertEqual(ui.reference_status.plain_text(), T["drf_refstat_waiting"].format(n=1))
        self.assertNotIn("example.com", ui.reference_status.plain_text())
        self.assertNotIn(URL_ONE, ui.reference_status.accessibleName())

    def test_step_two_has_the_completeness_line_and_the_reference_status_line(self):
        window = self.make()
        self.url_field(window).setPlainText(URL_ONE)
        self.settle(3)
        self.to_draft(window)
        ui = window.screen_widget.drf_ui
        controller = window.state.drafts
        self.assertIsNotNone(ui.completeness)
        self.assertTrue(ui.completeness.isVisibleTo(window.screen_widget))
        self.assertEqual(ui.completeness.plain_text(), controller.completeness_vm()["text"])
        self.assertEqual(ui.completeness.plain_text(), T["drf_check_todo"].format(n=1, parts=T["drf_check_photos_none"]), "사진을 넣지 않은 초안은 사진이 빠졌다고 말한다")
        self.assertEqual(ui.completeness.accessibleName(), controller.completeness_vm()["a11y"])
        self.assertTrue(ui.reference_status.isVisibleTo(window.screen_widget))
        self.assertEqual(ui.reference_status.plain_text(), T["drf_refstat_applied"].format(n=1))
        self.assertNotIn("example.com", ui.reference_status.plain_text())
        self.assertNotIn("example.com", ui.completeness.plain_text())

    def test_clearing_the_title_updates_the_completeness_line_in_place(self):
        window = self.make()
        self.to_draft(window)
        ui = window.screen_widget.drf_ui
        ui.title.setText("")
        window.drf_title_edited("")
        self.settle(2)
        self.assertEqual(window.state.drafts.title, "")
        expected = window.state.drafts.completeness_vm()
        self.assertEqual(expected["missing"], ("title", "photos"))
        self.assertEqual(ui.completeness.plain_text(), expected["text"])
        self.assertIn(T["drf_check_title_missing"], ui.completeness.plain_text())

    def test_adding_and_placing_photos_then_editing_the_body_updates_the_line_to_ok(self):
        window = self.make()
        self.to_draft(window)
        ui = window.screen_widget.drf_ui
        controller = window.state.drafts
        added, rejected = controller.photos.add_paths([photo_path(1)])
        self.assertEqual((added, rejected), (1, 0))
        self.assertEqual(controller.photos.confirm("p001", True), "ok")
        window.photos_card_refresh()
        self.settle(3)
        self.assertIn(T["drf_check_photos_missing"].format(numbers="1"), ui.completeness.plain_text())
        ui.editor.setPlainText("{{사진 1}}\n\n내가 직접 확인한 본문이에요.")
        self.settle(3)
        vm = controller.completeness_vm()
        self.assertEqual((vm["state"], vm["missing"]), ("ok", ()))
        self.assertEqual(ui.completeness.plain_text(), vm["text"])
        self.assertIn("사진 1장(자리 1개)", ui.completeness.plain_text())
        self.assertNotIn("UNIQ-", ui.completeness.plain_text())
        self.assertNotIn("C:/", ui.completeness.plain_text())

    def test_typing_a_url_in_step_two_updates_the_reference_status_at_once(self):
        window = self.make()
        self.to_draft(window)
        ui = window.screen_widget.drf_ui
        self.assertEqual(ui.reference_status.plain_text(), T["drf_refstat_none"])
        window.drf_option_edited("urls", URL_ONE)
        self.settle(3)
        self.assertEqual(ui.reference_status.plain_text(), T["drf_refstat_applied"].format(n=1))
        self.assertNotIn("example.com", ui.reference_status.plain_text())
        window.drf_option_edited("urls", "")
        self.settle(3)
        self.assertEqual(ui.reference_status.plain_text(), T["drf_refstat_none"])


if __name__ == "__main__":
    unittest.main()
