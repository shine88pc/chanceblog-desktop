"""설정 텔레그램 카드 안 '운영 구역'(단계 1, 표시 전용)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 가짜 공급자로 구역 표시·숫자·한 번 읽기·깨진 상태 오류를 본다.
**PySide6가 없으면 통째로 건너뛴다**(CI에는 PySide6가 없다 — 안전에 중요한 성질은 `test_ui_telegram`이 지킨다). 사용자의 보관소·데이터 폴더는 건드리지 않는다.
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
        return [label.text() for label in widget.findChildren(QLabel)]

    def conn(self):
        return services.ConnectionsData(purposes=(services.PurposeInfo(key="telegram", label="텔레그램", entries=(services.EntryInfo(name="봇", key_found=True),)),))

    def test_section_shows_numbers_without_buttons_and_reads_once(self):
        provider = telegram_fake.FakeTelegramProvider(allowed_count=2, pending_count=1)
        ctl = telegram_view.TelegramController(provider, jobs.JobRunner())
        shell = FakeShell(ctl)
        widget = telegram_section(ctl.connection_view(self.conn()), shell)
        self.assertEqual(widget.accessibleName(), T["tg_a11y"])
        self.assertEqual(widget.findChildren(QPushButton), [])
        widget = telegram_section(ctl.connection_view(self.conn()), shell)
        texts = self.texts(widget)
        self.assertIn(T["tg_allowed_count"].format(n=2), texts)
        self.assertIn(T["tg_pending_count"].format(n=1), texts)
        self.assertEqual(provider.calls, ["load_state"])

    def test_broken_state_shows_error(self):
        provider = telegram_fake.FakeTelegramProvider()
        provider.fail_next = telegram_fake.broken_state_failure()
        ctl = telegram_view.TelegramController(provider, jobs.JobRunner())
        shell = FakeShell(ctl)
        telegram_section(ctl.connection_view(self.conn()), shell)
        widget = telegram_section(ctl.connection_view(self.conn()), shell)
        self.assertIn(T["tg_load_failed"], self.texts(widget))


if __name__ == "__main__":
    unittest.main()
