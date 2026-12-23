"""설정 텔레그램 카드 안 '운영 구역'(단계 1, 표시 전용)의 순수 시험 — 화면 도구 없이 토큰 등록 여부 넷·숫자 둘·깨진 상태 오류·꺼짐 안내·원문 비노출·작업 스레드·되풀이 방지를 지킨다."""
import json
import re
import threading
import unittest

from chanceblog_desktop.ui.core import jobs, services, telegram_fake, telegram_view
from chanceblog_desktop.ui.core.text import T


def conn(key_found="none-entry"):
    if key_found == "none-entry":
        entries = ()
    else:
        entries = (services.EntryInfo(name="봇", key_found=key_found),)
    return services.ConnectionsData(purposes=(services.PurposeInfo(key="telegram", label="텔레그램", entries=entries),))


class Case(unittest.TestCase):
    def controller(self, provider=None):
        return telegram_view.TelegramController(provider or telegram_fake.FakeTelegramProvider(), jobs.JobRunner())

    def loaded(self, provider=None):
        ctl = self.controller(provider)
        job = ctl.start_load_state(on_done=lambda data, _p: ctl.apply_loaded(data))
        self.assertIsNotNone(job)
        job.join(10)
        return ctl


class TokenLineTest(Case):
    def test_no_entry_means_not_registered(self):
        self.assertIn(T["tg_token_missing"], self.controller().connection_view(conn())["lines"])

    def test_key_found_true_means_registered(self):
        self.assertIn(T["tg_token_registered"], self.controller().connection_view(conn(True))["lines"])

    def test_key_found_false_means_entry_only(self):
        self.assertIn(T["tg_token_entry_only"], self.controller().connection_view(conn(False))["lines"])

    def test_key_found_none_means_unknown(self):
        lines = self.controller().connection_view(conn(None))["lines"]
        self.assertIn(T["tg_token_unknown"], lines)
        self.assertNotIn(T["tg_token_missing"], lines)


class CountsTest(Case):
    def test_zero_counts(self):
        lines = self.loaded().connection_view(conn(True))["lines"]
        self.assertIn(T["tg_allowed_none"], lines)
        self.assertIn(T["tg_pending_none"], lines)

    def test_many_counts(self):
        lines = self.loaded(telegram_fake.FakeTelegramProvider(allowed_count=3, pending_count=2)).connection_view(conn(True))["lines"]
        self.assertIn(T["tg_allowed_count"].format(n=3), lines)
        self.assertIn(T["tg_pending_count"].format(n=2), lines)

    def test_broken_state_is_error_without_numbers(self):
        provider = telegram_fake.FakeTelegramProvider(allowed_count=3, pending_count=2)
        provider.fail_next = telegram_fake.broken_state_failure()
        ctl = self.controller(provider)
        job = ctl.start_load_state(on_error=lambda failure, _p: ctl.apply_load_failed(failure))
        job.join(10)
        view = ctl.connection_view(conn(True))
        self.assertEqual(view["state"], "error")
        self.assertIn(T["tg_load_failed"], view["lines"])
        self.assertNotIn(T["tg_allowed_count"].format(n=3), view["lines"])


class OffAndPrivacyTest(Case):
    def test_off_notices_always_shown(self):
        lines = self.loaded().connection_view(conn(True))["lines"]
        for key in ("tg_polling_off", "tg_nlp_off", "tg_auto_publish_off"):
            self.assertIn(T[key], lines)

    def test_view_has_no_raw_values_or_english_states(self):
        view = self.loaded(telegram_fake.FakeTelegramProvider(allowed_count=1, pending_count=1)).connection_view(conn(True))
        blob = json.dumps(view, ensure_ascii=False)
        for raw in ("123456789", "TELEGRAM_STATE_INVALID", "allowed_chat_ids", "pending_count"):
            self.assertNotIn(raw, blob)
        for line in view["lines"]:
            self.assertIsNone(re.search(r"[A-Za-z]{4,}", line.replace("텔레그램", "")), line)


class WorkerTest(Case):
    def test_provider_runs_on_worker_and_not_twice(self):
        provider = telegram_fake.FakeTelegramProvider()
        ctl = self.controller(provider)
        self.assertTrue(ctl.wants_state())
        job = ctl.start_load_state()
        self.assertIsNotNone(job)
        self.assertIsNone(ctl.start_load_state())
        job.join(10)
        self.assertFalse(ctl.wants_state())
        self.assertEqual(provider.calls, ["load_state"])
        self.assertNotEqual(provider.threads["load_state"], threading.current_thread().name)


if __name__ == "__main__":
    unittest.main()
