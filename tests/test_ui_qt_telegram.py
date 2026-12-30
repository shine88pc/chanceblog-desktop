"""설정 텔레그램 카드 안 '텔레그램 연결 상태' 한눈 카드(단계 1, 표시 전용)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 가짜 공급자로 요약 줄·배지·동작 스위치·안내 한 줄·한 번 읽기·깨진 상태 오류를 본다.
**PySide6가 없으면 통째로 건너뛴다**(CI에는 PySide6가 없다 — 안전에 중요한 성질은 `test_ui_telegram`·`test_ui_telegram_card`가 지킨다). 사용자의 보관소·데이터 폴더는 건드리지 않는다.
의도적 갱신(D-1208, 묶음 ⑦): 카드가 `lines` 목록에서 이름표·배지 줄과 스위치 줄·안내 줄로 나뉘었다 — 글자 수·단추 없음·한 번 읽기는 그대로다.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import jobs, services, telegram_fake, telegram_view  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtWidgets import QApplication, QLabel, QPushButton
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt.telegram_card import telegram_section


class FakeShell:
    def __init__(self, ctl):
        self.ctl = ctl
        self.wanted = 0

    def telegram_state_wanted(self):
        self.wanted += 1
        if self.ctl.wants_state():
            job = self.ctl.start_load_state(on_done=lambda data, _p: self.ctl.apply_loaded(data), on_error=lambda failure, _p: self.ctl.apply_load_failed(failure))
            if job is not None:
                job.join(10)


@unittest.skipUnless(HAVE, "PySide6 없음")
class TelegramSectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def texts(self, widget):
        return [label.plain_text() if isinstance(label, UI.Label) else label.text() for label in widget.findChildren(QLabel)]

    def conn(self, can_test=False):
        return services.ConnectionsData(purposes=(services.PurposeInfo(key="telegram", label="텔레그램", entries=(services.EntryInfo(name="봇", key_found=True),), can_test=can_test),))

    def test_section_shows_summary_rows_switches_and_notes_without_buttons_and_reads_once(self):
        provider = telegram_fake.FakeTelegramProvider(allowed_count=2, pending_count=1, state_file=True)
        ctl = telegram_view.TelegramController(provider, jobs.JobRunner())
        shell = FakeShell(ctl)
        widget = telegram_section(ctl.connection_view(self.conn(can_test=True)), shell)
        self.assertEqual(widget.accessibleName(), T["tg_a11y"])
        self.assertEqual(widget.findChildren(QPushButton), [])
        widget = telegram_section(ctl.connection_view(self.conn(can_test=True)), shell)
        texts = self.texts(widget)
        for expected in (T["tg_title"], T["tg_row_file"], T["tg_file_yes"], T["tg_row_token"], T["tg_token_set"], T["tg_row_allowed"], T["tg_allowed_count"].format(n=2),
                         T["tg_row_pending"], T["tg_pending_count"].format(n=1), T["tg_row_test"], T["tg_test_none"], T["tg_sw_switch"], T["tg_sw_polling"], T["tg_off"],
                         T["tg_pc017_wiring"], T["tg_pc017_wait"], T["tg_test_guide"], T["tg_test_meaning"]):
            self.assertIn(expected, texts)
        self.assertEqual(provider.calls, ["load_state"])

    def test_broken_state_shows_error_note_without_numbers(self):
        provider = telegram_fake.FakeTelegramProvider(allowed_count=2)
        provider.fail_next = telegram_fake.broken_state_failure()
        ctl = telegram_view.TelegramController(provider, jobs.JobRunner())
        shell = FakeShell(ctl)
        telegram_section(ctl.connection_view(self.conn()), shell)
        widget = telegram_section(ctl.connection_view(self.conn()), shell)
        texts = self.texts(widget)
        self.assertIn(T["tg_load_failed"], texts)
        self.assertNotIn(T["tg_allowed_count"].format(n=2), texts)


if __name__ == "__main__":
    unittest.main()
