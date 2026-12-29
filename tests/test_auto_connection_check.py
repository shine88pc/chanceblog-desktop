"""앱 시작 시 만료된 연결 자동 시험 시험 — 실제 서비스·어댑터·임시 데이터 폴더·가짜 보관소(`MemoryStore`)로 돈다. 네트워크·실제 키 없음.

지키는 것:
  1) 만료(24시간 지남)·미시험 항목만 자동 시험 후보가 된다 — 아직 `연결됨` 이면 다시 시험하지 않고, 인증 거절·꺼짐·키 없음·준비 중 용도는 부르지 않는다.
  2) 앱을 열면 후보를 **한 번**·작업 스레드에서 시험한다(중복 실행 없음). 시험 성공이면 조용히 `연결됨` 으로 갱신되고 경고 문구가 없다.
  3) 시험이 실제로 실패했을 때만 경고 글이 남고 화면(홈 연결 줄·설정)이 경고 상태가 된다. 실패 뒤 cooldown(60분) 안에는 다시 열어도 자동으로 부르지 않는다.
  4) 만료 판정·자동 시험 모두 읽기만 하던 `load_connections` 의 결과(`auto_check`)로 값을 고르고 시험은 `test_entry` 한 길로만 쓴다.
"""
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import key_leak_support as leak  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.service import connections as cn  # noqa: E402
from chanceblog_desktop.ui import keys_adapter  # noqa: E402
from chanceblog_desktop.ui.core import app_state, jobs, keys, services  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

KEY = leak.make_key("a")
OTHER = leak.make_key("b")
NOOP = lambda *_: None  # noqa: E731
FALSE = lambda: False  # noqa: E731


def box_of(purpose, key=KEY):
    box = keys.SecretBox()
    for name, _label, _min in services._FIELD_TABLE[purpose]:
        box.put(name, key)
    return box


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ctx = ss.make_ctx(tmp.name, clock=ss.Clock())
        self.store = self.ctx.keystore
        self.provider = self.make_provider()
        self.runner = jobs.JobRunner()
        self.state = app_state.AppState(services.FakeHomeProvider(), connections=self.provider, runner=self.runner)

    def make_provider(self, tester=None, **kwargs):
        provider = keys_adapter.ServiceKeysProvider(None, context_factory=lambda data_dir=None: self.ctx, **kwargs)
        if tester is not None:
            provider._tester = tester
        return provider

    def add(self, purpose, name="가", key=KEY, provider="", provider_obj=None):
        target = provider_obj or self.provider
        chosen = provider or services._PROVIDER_TABLE[purpose][0][0]
        target.add_key(purpose, chosen, name, box_of(purpose, key), False, NOOP, FALSE)

    def load(self, provider_obj=None):
        return (provider_obj or self.provider).load_connections(NOOP, FALSE)

    def info(self, purpose, provider_obj=None):
        return next(item for item in self.load(provider_obj).purposes if item.key == purpose)

    def ref(self, purpose, provider_obj=None):
        return self.info(purpose, provider_obj).entries[0].ref

    def expire(self, purpose, ref=None):
        """항목을 지금 성공으로 두고 24시간을 넘긴다 — '연결 확인 필요' 로 만료된 상태."""
        old = self.provider._tester
        self.provider._tester = lambda *_args: cn.ProviderResult("ok")
        try:
            self.provider.test_key(purpose, ref or self.ref(purpose), NOOP, FALSE)
        finally:
            self.provider._tester = old
        self.ctx.clock.advance(hours=25)

    def run_auto(self, state=None):
        """앱 시작이 부르는 것과 같은 한 번 — 결과와 콜백 기록을 돌려준다."""
        state = state or self.state
        results = []
        job = state.start_auto_conn_check(on_done=lambda result, _payload: results.append(("ok", result)),
                                          on_error=lambda failure, _payload: results.append(("err", failure)),
                                          on_cancel=lambda _payload: results.append(("cancel", None)))
        self.assertIsNotNone(job)
        job.join(10)
        self.assertEqual(len(results), 1)
        return results[0]


class CandidateTest(Base):
    def test_an_unchecked_or_expired_entry_is_a_candidate(self):
        self.add("ai_assist", "가")
        data = self.load()
        self.assertEqual(data.auto_check, (("ai_assist", self.ref("ai_assist")),))
        self.expire("ai_assist")
        self.assertEqual(self.info("ai_assist").status, "needs_check")
        self.assertEqual(self.load().auto_check, (("ai_assist", self.ref("ai_assist")),))

    def test_a_connected_entry_inside_24_hours_is_not_a_candidate(self):
        self.add("ai_assist", "가")
        ref = self.ref("ai_assist")
        self.provider._tester = lambda *_args: cn.ProviderResult("ok")
        self.provider.test_key("ai_assist", ref, NOOP, FALSE)
        start = self.ctx.clock.now
        data = self.load()
        self.assertEqual(self.info("ai_assist").status, "connected")
        self.assertEqual(data.auto_check, ())
        self.ctx.clock.advance(hours=24, seconds=1)                          # 24시간 창을 넘기면 만료다
        self.assertNotEqual(self.ctx.clock.now, start)
        self.assertEqual(self.info("ai_assist").status, "needs_check")
        self.assertTrue(self.load().auto_check)

    def test_auth_failed_entries_are_never_auto_retried(self):
        self.add("telegram", "봇")
        self.provider._tester = lambda *_args: cn.ProviderResult("auth_failed")
        result = self.provider.test_key("telegram", self.ref("telegram"), NOOP, FALSE)
        self.assertEqual(result.result, "auth_failed")
        self.assertEqual(self.info("telegram").status, "auth_error")
        self.ctx.clock.advance(hours=25)
        self.assertEqual(self.load().auto_check, ())

    def test_off_standby_missing_key_and_not_implemented_are_not_candidates(self):
        self.add("ai_assist", "가")
        self.provider.set_key_state("ai_assist", self.ref("ai_assist"), "off", NOOP, FALSE)
        self.add("telegram", "봇")
        self.provider.set_key_state("telegram", self.ref("telegram"), "standby", NOOP, FALSE)
        self.add("naver_apihub", "허브", key="".join(ch for ch in OTHER if ch.isalnum()))
        self.store.delete("naver_apihub:" + self.ref("naver_apihub"))
        self.add("image_provider", "언스", provider="unsplash")             # 호출 코드가 없는 용도
        self.assertEqual(self.load().auto_check, ())

    def test_a_failed_check_waits_out_the_cooldown_before_it_is_retried(self):
        self.assertEqual((cn.CHECK_VALID_HOURS, cn.AUTO_CHECK_COOLDOWN), (24, 3600))
        self.add("telegram", "봇")
        self.provider._tester = lambda *_args: cn.ProviderResult("error")
        self.provider.test_key("telegram", self.ref("telegram"), NOOP, FALSE)
        self.assertEqual(self.info("telegram").status, "needs_check")
        self.assertEqual(self.load().auto_check, (), "방금 실패한 키는 cooldown 안에 다시 부르지 않는다")
        self.ctx.clock.advance(minutes=59)
        self.assertEqual(self.load().auto_check, ())
        self.ctx.clock.advance(minutes=2)
        self.assertEqual(self.load().auto_check, (("telegram", self.ref("telegram")),), "cooldown 이 지나면 다시 후보가 된다")


class AutoCheckRunTest(Base):
    def test_startup_auto_check_runs_once_on_a_worker_thread_and_updates_to_connected_silently(self):
        self.add("ai_assist", "가")
        self.add("telegram", "봇")
        self.expire("ai_assist")
        self.expire("telegram")
        calls, threads = [], []
        release = threading.Event()

        def tester(spec, entry, fields):
            threads.append(threading.current_thread())
            calls.append((spec.key, entry.entry_id))
            release.wait(5)
            return cn.ProviderResult("ok")
        self.provider._tester = tester
        data = self.load()
        self.assertEqual({purpose for purpose, _ref in data.auto_check}, {"ai_assist", "telegram"})
        self.assertTrue(self.state.auto_check_wanted(data))
        results = []
        job = self.state.start_auto_conn_check(on_done=lambda result, _payload: results.append(result))
        self.assertIsNotNone(job)
        self.assertIsNone(self.state.start_auto_conn_check(on_done=lambda *_: None), "이미 시작했으면 두 번째는 시작하지 않는다(중복 실행 없음)")
        self.assertTrue(self.state.conn_loading)                              # 작업 스레드에서 도는 동안 화면은 막지 않는다 — 읽는 중 표시
        self.assertEqual(self.state.conn_data, None)                           # 결과를 받기 전에는 경고 상태를 보여 주지 않는다
        self.assertEqual(self.state.home_view()["board"]["connection"]["state"], "loading")
        self.assertTrue(job.join(0.05) is False or release.is_set())
        release.set()
        job.join(10)
        self.assertEqual(len(results), 1)
        summary = results[0]
        self.assertEqual((summary.ok, summary.failed, len(summary.tested)), (2, 0, 2))
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(thread is not threading.main_thread() for thread in threads), "작업 스레드에서 돈다")
        self.assertEqual(self.state.apply_auto_check(summary), "")             # 성공이면 경고 글이 없다
        self.assertEqual(self.state.conn_auto_notice, "")
        fresh = self.load()
        self.assertEqual(fresh.auto_check, (), "이제 만료 전이라 다시 시험할 후보가 없다")
        self.state.apply_connections(fresh)
        self.assertEqual({item.key: item.status for item in fresh.purposes if item.key in ("ai_assist", "telegram")},
                         {"ai_assist": "connected", "telegram": "connected"})
        line = self.state.home_view()["board"]["connection"]
        self.assertEqual(line["tone"], "ok")
        self.assertIn("연결됨", line["text"])
        self.assertNotIn("연결 확인 필요", line["text"])
        self.assertEqual(self.state.home_view()["board"]["connection"]["text"], line["text"])
        self.assertFalse(self.state.auto_check_wanted(fresh))
        self.assertIsNone(self.state.start_auto_conn_check(on_done=lambda *_: None), "한 번 시작한 뒤에는 다시 시작하지 않는다")
        # 같은 세션에서 다시 시험해도 후보가 없다 — 시험 함수를 부르지 않는다
        calls.clear()
        again = self.provider.auto_check_connections(NOOP, FALSE)
        self.assertEqual((again.tested, calls), ((), []))

    def test_a_failed_auto_check_shows_the_warning_and_holds_off_until_cooldown(self):
        self.add("telegram", "봇")
        calls = []

        def tester(spec, entry, fields):
            calls.append(entry.entry_id)
            return cn.ProviderResult("error")
        self.provider._tester = tester
        data = self.load()
        self.assertTrue(data.auto_check)
        kind, summary = self.run_auto()
        self.assertEqual(kind, "ok")
        self.assertEqual((summary.ok, summary.failed), (0, 1))
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.state.apply_auto_check(summary), T["conn_auto_warn"])      # 실제 시험 실패일 때만 경고 글
        self.assertEqual(self.state.conn_auto_notice, T["conn_auto_warn"])
        fresh = self.load()
        info = next(item for item in fresh.purposes if item.key == "telegram")
        self.assertEqual((info.status, info.entries[0].check), ("needs_check", "error"))
        self.assertEqual(fresh.auto_check, (), "실패한 키는 cooldown 안에 다시 후보가 되지 않는다")
        self.state.apply_connections(fresh)
        line = self.state.home_view()["board"]["connection"]
        self.assertEqual(line["tone"], "warning")
        self.assertIn("연결 확인 필요", line["text"])
        settings = self.state.settings_view()
        blob = str(settings)
        self.assertIn(T["status_needs_check"], blob)

        # 앱을 바로 다시 열어도(같은 시각) 자동으로 다시 부르지 않는다
        later = self.make_provider(tester=lambda *_args: calls.append("again") or cn.ProviderResult("ok"))
        self.assertEqual(later.load_connections(NOOP, FALSE).auto_check, ())
        self.assertEqual(later.auto_check_connections(NOOP, FALSE).tested, ())
        self.assertEqual(len(calls), 1)
        # cooldown 이 지나면 다시 후보가 된다
        self.ctx.clock.advance(minutes=61)
        self.assertTrue(later.load_connections(NOOP, FALSE).auto_check)

    def test_an_auth_failure_during_auto_check_marks_the_entry_and_stops_retrying(self):
        self.add("ai_assist", "가")
        self.provider._tester = lambda *_args: cn.ProviderResult("auth_failed")
        kind, summary = self.run_auto()
        self.assertEqual((kind, summary.ok, summary.failed), ("ok", 0, 1))
        self.assertEqual(self.state.apply_auto_check(summary), T["conn_auto_warn"])
        fresh = self.load()
        info = next(item for item in fresh.purposes if item.key == "ai_assist")
        self.assertEqual((info.status, info.entries[0].check), ("auth_error", "auth_failed"))
        self.assertEqual(fresh.auto_check, ())
        self.ctx.clock.advance(hours=30)
        self.assertEqual(self.load().auto_check, (), "인증 거절은 사람이 키를 고칠 때까지 다시 부르지 않는다")

    def test_a_connected_entry_is_not_rechecked_at_startup(self):
        self.add("ai_assist", "가")
        self.provider._tester = lambda *_args: cn.ProviderResult("ok")
        self.provider.test_key("ai_assist", self.ref("ai_assist"), NOOP, FALSE)
        calls = []
        self.provider._tester = lambda *_args: calls.append(1) or cn.ProviderResult("ok")
        data = self.load()
        self.assertEqual(data.auto_check, ())
        self.assertFalse(self.state.auto_check_wanted(data))
        summary = self.provider.auto_check_connections(NOOP, FALSE)
        self.assertEqual((summary.results, calls), ((), []))
        self.assertEqual(self.info("ai_assist").status, "connected")

    def test_a_skipped_test_leaves_the_entry_as_it_was_and_shows_no_warning(self):
        """후보였는데 그사이 시험을 할 수 없게 됐으면(too_soon 등) 경고를 만들지 않는다 — 실패한 시험만 경고다."""
        self.add("telegram", "봇")
        self.provider._tester = lambda *_args: cn.ProviderResult("ok")
        summary = keys.AutoCheckSummary((keys.AutoChecked("telegram", self.ref("telegram"), "too_soon"),))
        self.assertEqual((summary.tested, summary.ok, summary.failed), ((), 0, 0))
        self.assertEqual(self.state.apply_auto_check(summary), "")
        self.assertEqual(self.state.conn_auto_notice, "")


if __name__ == "__main__":
    unittest.main()
