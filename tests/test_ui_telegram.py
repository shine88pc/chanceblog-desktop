"""설정 텔레그램 카드 안 '텔레그램 연결 상태' 한눈 카드(단계 1, 표시 전용)의 순수 시험 — 화면 도구 없이 토큰 등록 여부 넷·숫자 둘·상태 파일 존재·깨진 상태 오류·꺼짐 안내·원문 비노출·작업 스레드·되풀이 방지를 지킨다.
의도적 갱신(D-1208, 묶음 ⑦): 카드가 `lines` 목록에서 이름표·배지 줄(`rows`)과 동작 스위치(`switches`)·안내 줄(`notes`)로 나뉘었다 — 같은 사실을 더 한눈에 보이도록 옮긴 것이라 단언은 약해지지 않았다.
"""
import json
import re
import threading
import unittest

from chanceblog_desktop.ui.core import jobs, services, telegram_fake, telegram_view
from chanceblog_desktop.ui.core.text import T


def conn(key_found="none-entry", *, can_test=False):
    if key_found == "none-entry":
        entries = ()
    else:
        entries = (services.EntryInfo(name="봇", key_found=key_found),)
    return services.ConnectionsData(purposes=(services.PurposeInfo(key="telegram", label="텔레그램", entries=entries, can_test=can_test),))


def rows_of(view):
    return {row["key"]: row for row in view["rows"]}


def switches_of(view):
    return {row["key"]: row for row in view["switches"]}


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
        self.assertEqual(rows_of(self.controller().connection_view(conn()))["token"]["text"], T["tg_token_unset"])

    def test_key_found_true_means_registered(self):
        self.assertEqual(rows_of(self.controller().connection_view(conn(True)))["token"]["text"], T["tg_token_set"])

    def test_key_found_false_means_entry_only(self):
        self.assertEqual(rows_of(self.controller().connection_view(conn(False)))["token"]["text"], T["tg_token_entry_only"])

    def test_key_found_none_means_unknown(self):
        row = rows_of(self.controller().connection_view(conn(None)))["token"]
        self.assertEqual(row["text"], T["tg_token_unknown"])
        self.assertNotEqual(row["text"], T["tg_token_unset"])


class CountsTest(Case):
    def test_zero_counts(self):
        view = self.loaded().connection_view(conn(True))
        rows = rows_of(view)
        self.assertEqual(rows["allowed"]["text"], T["tg_allowed_none"])
        self.assertEqual(rows["pending"]["text"], T["tg_pending_none"])

    def test_many_counts(self):
        rows = rows_of(self.loaded(telegram_fake.FakeTelegramProvider(allowed_count=3, pending_count=2)).connection_view(conn(True)))
        self.assertEqual(rows["allowed"]["text"], T["tg_allowed_count"].format(n=3))
        self.assertEqual(rows["pending"]["text"], T["tg_pending_count"].format(n=2))

    def test_state_file_presence_is_shown(self):
        self.assertEqual(rows_of(self.loaded(telegram_fake.FakeTelegramProvider(state_file=True)).connection_view(conn(True)))["file"]["text"], T["tg_file_yes"])
        self.assertEqual(rows_of(self.loaded(telegram_fake.FakeTelegramProvider(state_file=False)).connection_view(conn(True)))["file"]["text"], T["tg_file_no"])

    def test_broken_state_is_error_without_numbers(self):
        provider = telegram_fake.FakeTelegramProvider(allowed_count=3, pending_count=2)
        provider.fail_next = telegram_fake.broken_state_failure()
        ctl = self.controller(provider)
        job = ctl.start_load_state(on_error=lambda failure, _p: ctl.apply_load_failed(failure))
        job.join(10)
        view = ctl.connection_view(conn(True))
        self.assertEqual(view["state"], "error")
        self.assertIn(T["tg_load_failed"], view["notes"])
        rows = rows_of(view)
        self.assertNotIn("allowed", rows)
        self.assertNotIn("pending", rows)
        self.assertNotIn("file", rows)
        self.assertNotIn(T["tg_allowed_count"].format(n=3), json.dumps(view, ensure_ascii=False))


class OffAndPrivacyTest(Case):
    def test_switches_show_real_constants_and_defaults_are_off(self):
        from chanceblog_desktop import capabilities
        from chanceblog_desktop.ui.core.telegram import RUNTIME_SWITCHES
        self.assertEqual(dict(RUNTIME_SWITCHES), {"polling": False, "nlp": False, "auto_publish": False})
        self.assertTrue(capabilities.net_telegram_enabled(), "D-1179 로 켜진 텔레그램 접속 스위치는 그대로다")
        self.assertFalse(capabilities.ai_ask_direct_enabled(), "AI 직접 호출은 기본 꺼짐 그대로다")
        switches = switches_of(self.loaded().connection_view(conn(True)))
        self.assertEqual(switches["switch"]["text"], T["tg_sw_switch_on"] if capabilities.net_telegram_enabled() else T["tg_sw_switch_off"])
        for key in ("polling", "nlp", "auto_publish"):
            self.assertEqual(switches[key]["text"], T["tg_off"], key)

    def test_guide_lines_appear_only_when_the_connection_test_exists(self):
        plain = self.loaded().connection_view(conn(True, can_test=False))
        self.assertNotIn(T["tg_test_guide"], plain["notes"])
        with_test = self.loaded().connection_view(conn(True, can_test=True))
        self.assertIn(T["tg_test_guide"], with_test["notes"])
        self.assertIn(T["tg_test_meaning"], with_test["notes"])

    def test_pc017_notice_is_always_shown(self):
        notes = self.loaded().connection_view(conn(True))["notes"]
        self.assertIn(T["tg_pc017_wiring"], notes)
        self.assertIn(T["tg_pc017_wait"], notes)

    def test_view_has_no_raw_values_or_english_states(self):
        view = self.loaded(telegram_fake.FakeTelegramProvider(allowed_count=1, pending_count=1)).connection_view(conn(True))
        blob = json.dumps(view, ensure_ascii=False)
        for raw in ("123456789", "TELEGRAM_STATE_INVALID", "allowed_chat_ids", "pending_count"):
            self.assertNotIn(raw, blob)
        shown = [row["label"] for row in view["rows"] + view["switches"]] + [row["text"] for row in view["rows"] + view["switches"]] + view["notes"] + [view["title"], view["desc"]]
        for line in shown:
            self.assertIsNone(re.search(r"[A-Za-z]{4,}", line.replace("텔레그램", "").replace("telegram.json", "")), line)      # 파일 이름 telegram.json 만 영문이다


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
