"""AI 보조(Gemini) 한도·장부 틀(AI-2a, 결정 D-1111·D-1112) 시험 — `service/connections.py`·`service/quota.py` 의 새 제공자 모양을 손으로 적은 숫자로 못박고, 접속 틀(`net/`)과 맞물려 돌려 본다.
시계·보관소·데이터 폴더·서버 응답은 모두 가짜(고정 시각·메모리 보관소·가짜 전송기)이고 진짜 구글·진짜 자격 증명 관리자·진짜 키는 쓰지 않는다. 키 값은 모두 `CANARY_` 로 시작하는 가짜다.

지키는 것:
  A) 표: 제공자 한 줄(키 1개·돌려쓰기 없음·재시도 0·장부·실패 닫힘)과 창 둘(1분 2회·최근 1,440분 20회)이 손으로 적은 값과 같고, 시작값은 상수 한 곳에만 있다.
  B) 관문: 키가 없으면 `no_key`, 연결 시험 성공 기록이 없거나 24시간이 지났으면 `auth_unclear`(고정 문구·상태 파일 안 씀), 성공한 실제 호출은 그 24시간을 이어 준다, 인증 실패는 멈춘다.
  C) 창: 분 창과 하루 창은 **미끄럼**이다 — 시도는 호출 **전에** 세고 한 분의 묶음이 2분 뒤에, 하루의 묶음이 24시간 1분 뒤에 빠진다(달력 날짜·자정에 초기화되지 않는다). 우선순위 몫(`critical` 만 끝까지).
  D) 429·한도 소진·재시도 0: `Retry-After`(또는 5·10·20초 물러나기)만큼 이 키를 쉬고 다른 키로 넘어가지 않는다, 기간 한도 소진은 24시간(서버가 48시간 안의 시각을 주면 그 시각), 5xx·시간 초과는 같은 키로도 다시 보내지 않는다.
  E) 장부: 실패한 호출도 시도로 세고, 기록은 비밀·본문 없이 정해진 칸뿐이며 응답이 알려 준 토큰 합계만 선택 칸으로 남는다. 안전 차단·키 모양 응답·빈 결과는 성공이든 실패든 응답을 쓰지 않았다고 적는다.
  F) 옛 파일: 키가 셋 들어 있는 옛 파일은 첫 항목만 쓰고 어떤 실패에도 둘째·셋째로 넘어가지 않는다.
  G) 파일: 판 2, 키·글 없음, 깨진 파일은 고치지 않고 멈춤, 시계가 5분 넘게 되돌아가면 멈춤.
  H) 접속 틀과 맞물림: 호출 횟수(재시도 0)·막힌 호출은 접속 0·키 새기 0.
"""
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import net_support as ns  # noqa: E402
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.net import errors  # noqa: E402
from chanceblog_desktop.security import scan  # noqa: E402
from chanceblog_desktop.service import connections as cn  # noqa: E402
from chanceblog_desktop.service import quota as q  # noqa: E402

UTC = timezone.utc
NOW = ss.NOW                                                                 # 2026-11-02 01:30:12 UTC = 한국 시각 10:30:12
PURPOSE = "ai_assist"
MODEL = "gemini-3.6-flash"
HOST = "generativelanguage.googleapis.com"
FIXED = "AI 보조(Gemini)를 지금은 쓸 수 없습니다. 요청서를 복사해 붙이는 방식과 앱의 기본 규칙으로 계속합니다."
SWITCH = ns.USE_SWITCHES["ai_assist"]


def stamp(moment):
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def key_value(number=1):
    return "CANARY_" + "AI" + "_LEDGER_" + f"{number:02d}" + "Q" * 24


def key_fields(number=1):
    return {"key": key_value(number)}


def reply(text="안녕하세요", *, tokens=321, extra=None):
    body = {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}], "usageMetadata": {"totalTokenCount": tokens}}
    body.update(extra or {})
    return ns.http_response(200, headers=[("Content-Type", "application/json")], body=json.dumps(body, ensure_ascii=False).encode("utf-8"))


class GeminiCase(unittest.TestCase):
    def setUp(self):
        self.world()

    def world(self):
        """새 세계 — 새 데이터 폴더·새 시계·새 한도 틀(한 시험 안에서 처음부터 다시 시작할 때도 쓴다)."""
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.clock = ss.Clock()
        self.ctx = ss.make_ctx(tmp.name, clock=self.clock)
        self.guard = q.QuotaGuard(self.ctx, lock_wait=0)
        self.entry = None

    # ---- 준비 ----------------------------------------------------------------------------------------------------------------------
    def gemini(self, *, ok=True, number=1):
        """Gemini 항목 하나 — `ok` 면 연결 시험 성공 기록을 남겨 인증 상태가 분명하게 한다."""
        self.entry = cn.add_entry(self.ctx, PURPOSE, name=f"제미나이{number}", fields=key_fields(number), provider="gemini").entry
        if ok:
            cn.mark_check(self.ctx, self.entry.entry_id, "ok")
        return self.entry

    def at(self, moment, *, auth=True):
        """시계를 옮긴다(`auth` 면 그 시각에 연결 시험이 성공한 것으로 다시 적어 24시간 유효 기간 때문에 인증이 흐려지지 않게 한다)."""
        self.clock.now = moment
        if auth and self.entry is not None:
            cn.mark_check(self.ctx, self.entry.entry_id, "ok")

    @property
    def path(self):
        return self.ctx.workspace.quota_path

    def state(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def bucket(self):
        return self.state()["buckets"][q.bucket_key(self.entry)]

    def counted(self, name):
        """미끄럼 창이 지금 파일에 가진 시도 수 — 미끄럼 창은 분 묶음(`minutes`)의 합이 세는 수이고 `used` 칸은 쓰지 않는다."""
        return sum(self.bucket()["windows"][name]["minutes"].values())

    def ledger(self):
        return self.bucket()["audit"]["ledger"]

    def lease(self, **kwargs):
        kwargs.setdefault("priority", q.CRITICAL)
        got = self.guard.acquire(PURPOSE, **kwargs)
        self.assertIsInstance(got, q.Lease, got)
        return got

    def denied(self, **kwargs):
        kwargs.setdefault("priority", q.CRITICAL)
        got = self.guard.acquire(PURPOSE, **kwargs)
        self.assertIsInstance(got, q.Denied, got)
        return got

    def assert_closed(self, got, code, *, cause=""):
        """Fail-Closed 거절 — 호출하지 않았고, 고정 문구를 보이고, 사유는 기술 코드 없는 쉬운 한국어다."""
        self.assertIsInstance(got, q.Denied, got)
        self.assertEqual(got.code, code, got)
        self.assertEqual(got.reason, FIXED)
        self.assertTrue(got.degraded)
        self.assertFalse(got.use_cache)
        self.assertTrue(got.cause)
        self.assertIn(cause, got.cause)
        self.assertNotIn("오류 코드", got.cause)
        self.assertIsNone(re.search(r"[A-Z]{3,}_[A-Z_]+", got.cause), got.cause)

    def stored_entry(self):
        return cn.load(self.ctx, cn.PURPOSES).of_purpose(PURPOSE)[0]

    def everything_on_disk(self):
        """데이터 폴더 아래 모든 파일의 글(키는 메모리 보관소에만 있어야 한다)."""
        return {str(path.relative_to(self.ctx.workspace.root)): path.read_text(encoding="utf-8", errors="replace") for path in self.ctx.workspace.root.rglob("*") if path.is_file()}


class PinsTest(unittest.TestCase):
    def test_the_provider_row_is_exactly_this(self):
        spec = cn.PURPOSES[PURPOSE]
        self.assertEqual([item.key for item in spec.providers], ["gemini"])
        provider = spec.providers[0]
        self.assertEqual((provider.key, provider.label, provider.rotation, provider.ledger, provider.fail_closed, provider.no_retry, provider.max_entries, provider.second_key_needs_terms),
                         ("gemini", "Gemini", "never", True, True, True, 1, True))
        self.assertEqual((provider.stop_text, provider.console_limit, provider.stages, provider.default_tier, provider.tier_names()), (FIXED, 0, (), "default", ("default",)))
        self.assertEqual(provider.windows(), (cn.Window("minute", "sliding", 2, 1), cn.Window("day", "sliding", 20, 1440)))
        self.assertEqual((spec.max_entries, spec.entry_cap("gemini"), spec.fallback_providers), (3, 1, ()), "읽을 때 천장은 3(옛 파일) 그대로이고 더할 때 상한만 1이다")

    def test_the_note_says_the_numbers_the_counting_rules_and_the_free_tier_warning(self):
        note = cn.PURPOSES[PURPOSE].providers[0].note
        for phrase in ("1분 2회", "최근 24시간 20회", "시작값", "확인하지 못했습니다", "실패한 호출도 시도로 세고", "다른 키로 넘어가지 않고", "다시 보내지 않습니다", "결제수단이 연결되지 않은 프로젝트의 키만", "우선순위에 따라 실제로 쓸 수 있는 횟수는 이보다 적을 수 있습니다"):
            self.assertIn(phrase, note)

    def test_the_starting_values_are_in_one_constant_spot_and_everything_else_follows_them(self):
        self.assertEqual((cn.GEMINI_MINUTE_LIMIT, cn.GEMINI_DAY_LIMIT, cn.GEMINI_DAY_MINUTES), (2, 20, 1440))
        with mock.patch.object(cn, "GEMINI_MINUTE_LIMIT", 5), mock.patch.object(cn, "GEMINI_DAY_LIMIT", 7), mock.patch.object(cn, "GEMINI_DAY_MINUTES", 600):
            provider = {item.key: item for item in cn._purposes()}[PURPOSE].providers[0]
        self.assertEqual(provider.windows(), (cn.Window("minute", "sliding", 5, 1), cn.Window("day", "sliding", 7, 600)))
        for phrase in ("1분 5회", "최근 24시간 7회"):
            self.assertIn(phrase, provider.note, "안내 글의 숫자도 같은 상수에서 나온다")

    def test_the_fixed_sentence_and_the_priority_floors_are_what_the_rules_below_assume(self):
        self.assertEqual(cn.GEMINI_STOP_TEXT, FIXED)
        self.assertEqual(q.FLOOR_PERCENT, {"bulk_refresh": 30, "new_candidate": 20, "selected_candidate": 10, "critical": 0})
        self.assertEqual((q.MAX_LEDGER, q.CLOCK_TOLERANCE, q.RETRY_BASE_SECONDS, q.RETRY_UNREADABLE_SECONDS, q.MAX_BLOCK), (200, timedelta(minutes=5), 5, 60, timedelta(hours=48)))
        self.assertEqual(cn.CHECK_VALID_HOURS, 24)


class GateTest(GeminiCase):
    def test_without_a_key_the_answer_is_no_key_and_nothing_is_written(self):
        got = self.guard.acquire(PURPOSE, priority=q.CRITICAL)
        self.assertIsInstance(got, q.Denied)
        self.assertEqual((got.code, got.degraded), ("no_key", True))
        self.assertNotEqual(got.reason, FIXED, "키가 없는 것은 오류가 아니라 그대로 둔 안내다")
        self.assertFalse(self.path.exists())

    def test_a_key_without_a_successful_check_is_auth_unclear_with_the_fixed_sentence_and_no_state_file(self):
        self.gemini(ok=False)
        self.assert_closed(self.denied(), "auth_unclear", cause="연결 시험에 성공한 기록이 있어야 새 호출을 합니다")
        self.assertFalse(self.path.exists(), "거절된 호출은 상태 파일을 만들지 않는다")

    def test_a_checked_key_gets_the_lease_and_the_attempt_and_the_ledger_row_are_written_before_the_call(self):
        self.gemini()
        lease = self.lease(kind="assist_draft", condition={"model": MODEL, "part": 1})
        self.assertEqual((lease.purpose, lease.provider, lease.name, lease.calls, lease.priority, lease.switched, lease.notice, lease.call_id),
                         (PURPOSE, "gemini", "제미나이1", 1, q.CRITICAL, False, "", 1))
        state = self.state()
        self.assertEqual(state["schema"], 2)
        bucket = self.bucket()
        for name in ("minute", "day"):
            held = bucket["windows"][name]
            self.assertEqual((self.counted(name), held["minutes"], held["successes"], held["label"]), (1, {"2026-11-02T01:30": 1}, 0, ""), name)
        self.assertEqual([(row.window, row.used) for row in self.guard.usage(PURPOSE)[0].rows], [("minute", 1), ("day", 1)], "화면이 읽는 수도 같다")
        audit = bucket["audit"]
        self.assertEqual(audit["ledger"], [{"id": 1, "kind": "assist_draft", "started": "2026-11-02T01:30:12Z", "finished": "", "condition": q.condition_hash({"model": MODEL, "part": 1}), "ok": False, "status": 0,
                                           "outcome": "", "retries": 0, "used_response": False, "cache_hit": False, "calls": 1}])
        self.assertEqual((audit["next_id"], audit["last_seen"], audit["hold"]), (2, "2026-11-02T01:30:12Z", ""))
        self.assertRegex(audit["ledger"][0]["condition"], r"^[0-9a-f]{12}$")

    def test_the_check_is_good_for_exactly_24_hours(self):
        """연결 시험 성공 시각에서 24시간 정각까지는 맑고(같거나 작다) 1초가 지나면 흐리다."""
        for label, moment, clear in (("23시간 59분 59초", NOW + timedelta(hours=23, minutes=59, seconds=59), True), ("정확히 24시간", NOW + timedelta(hours=24), True),
                                     ("24시간 1초", NOW + timedelta(hours=24, seconds=1), False)):
            with self.subTest(label=label):
                self.world()
                self.gemini()
                self.at(moment, auth=False)
                if clear:
                    self.lease()
                else:
                    self.assert_closed(self.denied(), "auth_unclear", cause="연결 시험에 성공한 기록이 있어야 새 호출을 합니다")

    def test_a_successful_call_renews_the_24_hours_but_a_failed_one_does_not(self):
        first_call = NOW + timedelta(hours=23, minutes=59, seconds=59)
        for label, outcome, status, renewed in (("성공이 이어 준다", q.OK, 200, True), ("실패는 이어 주지 않는다", q.TRANSIENT, 503, False)):
            with self.subTest(label=label):
                self.world()
                self.gemini()
                self.at(first_call, auth=False)
                self.guard.report(self.lease(), outcome, status=status)
                self.assertEqual(self.stored_entry().last_ok_at, stamp(first_call) if renewed else stamp(NOW))
                self.at(NOW + timedelta(hours=24, seconds=1), auth=False)                                  # 처음 연결 시험에서 24시간 1초
                if renewed:
                    self.lease()                                                                           # 성공한 호출이 시계를 다시 시작시켜 아직 맑다
                    self.at(first_call + timedelta(hours=24, seconds=1), auth=False)
                    self.assert_closed(self.denied(), "auth_unclear")                                      # 이어 준 것도 마지막 성공에서 24시간까지다
                else:
                    self.assert_closed(self.denied(), "auth_unclear", cause="연결 시험에 성공한 기록이 있어야 새 호출을 합니다")

    def test_an_authentication_failure_stops_the_key_and_the_next_call_is_refused_with_the_fixed_sentence(self):
        self.gemini()
        lease = self.lease()
        result = self.guard.report(lease, q.AUTH_FAILED, status=401)
        self.assertEqual((result.action, result.wait_seconds, result.blocked_until), ("stop", 0, None))
        self.assertEqual(cn.auth_state(self.stored_entry(), now=self.clock.now), cn.AUTH_BAD)
        self.assert_closed(self.denied(), "auth_failed", cause="인증 정보 오류로 멈췄습니다")
        self.assert_closed(self.denied(priority=q.NEW), "auth_failed")


class WindowTest(GeminiCase):
    def test_two_calls_in_a_minute_for_critical_and_the_third_waits_for_the_second_minute_after(self):
        self.gemini()
        self.lease()
        self.lease()
        got = self.denied()
        self.assert_closed(got, "exhausted", cause="최근 1분 내부 한도(2회)를 다 썼습니다")
        self.assertEqual((got.retry_at, got.resume_text), (datetime(2026, 11, 2, 1, 32, 0, tzinfo=UTC), "오늘 10:32 이후 자동 재개"))
        self.assertEqual(self.counted("minute"), 2, "거절된 호출은 시도로 세지 않는다")
        self.at(datetime(2026, 11, 2, 1, 31, 59, tzinfo=UTC))
        self.assert_closed(self.denied(), "exhausted")
        self.at(datetime(2026, 11, 2, 1, 32, 0, tzinfo=UTC))                                               # 01:30 묶음은 시작 + 2분에 빠진다
        self.lease()

    def test_calls_in_two_neighbouring_minutes_keep_both_minutes_counted_so_a_third_call_waits_until_the_older_minute_slides_out(self):
        """독립 검증 Q 필수-3(변이 QM31): 호출 A(01:30:50)와 B(01:31:05)는 서로 다른 분 묶음이다 — 분 한도가 2회라 C(01:31:30)는 막혀야 하고 A 의 묶음은 시작 + 2분(01:32:00)에 빠진다.
        쓸 때 낡은 묶음을 지우는 경계가 읽을 때 세는 경계보다 1분 이르면 B 를 적는 순간 A 의 묶음이 사라져 C 가 40초 안에 세 번째로 나간다."""
        self.gemini()
        for moment in (datetime(2026, 11, 2, 1, 30, 50, tzinfo=UTC), datetime(2026, 11, 2, 1, 31, 5, tzinfo=UTC)):
            self.at(moment)
            self.guard.report(self.lease(), q.OK, status=200)
        self.assertEqual(sorted(self.bucket()["windows"]["minute"]["minutes"].values()), [1, 1], "서로 다른 두 분의 묶음이 둘 다 남아 있다")
        self.at(datetime(2026, 11, 2, 1, 31, 30, tzinfo=UTC))
        self.assert_closed(self.denied(), "exhausted", cause="최근 1분 내부 한도(2회)를 다 썼습니다")
        self.assertEqual(self.counted("minute"), 2, "거절된 호출은 시도로 세지 않는다")
        self.at(datetime(2026, 11, 2, 1, 31, 59, tzinfo=UTC))                                              # A 의 01:30 묶음은 시작 + 2분 = 01:32:00 에 빠진다 — 그 1초 전까지는 센다
        self.assert_closed(self.denied(), "exhausted")
        self.at(datetime(2026, 11, 2, 1, 32, 0, tzinfo=UTC))
        self.guard.report(self.lease(), q.OK, status=200)                                                  # 이제 B 의 묶음 하나만 센다 → 하나 더 나간다
        self.assert_closed(self.denied(), "exhausted")                                                     # 그리고 B 와 방금 것, 둘이라 다시 막힌다

    def test_what_the_file_keeps_is_what_the_count_still_uses_through_many_minutes_for_both_window_lengths(self):
        """독립 검증 Q 필수-3 의 성질 시험 — 17초마다 한 번씩(분 묶음의 경계를 이리저리 걸치며) 부른 뒤 매번 두 창이 '지금 세는 시도 수' 가 손으로 센 수와 같다: 호출 시각이 속한 분 묶음은 시작 + 1분 + 창 길이가 지나기 전까지 센다.
        창 길이는 분 창 1분과 한도를 크게 올리고 하루 창을 4분으로 줄인 틀(상수만 바꾼 시험용 표 — 짧은 시간에 두 창의 경계를 모두 지나가게)이다. 쓸 때 지우는 경계가 읽을 때 세는 경계보다 이르면 어느 순간 덜 세어 한도를 넘게 내보낸다."""
        with mock.patch.object(cn, "GEMINI_MINUTE_LIMIT", 100), mock.patch.object(cn, "GEMINI_DAY_LIMIT", 100), mock.patch.object(cn, "GEMINI_DAY_MINUTES", 4):
            registry = {item.key: item for item in cn._purposes()}
        self.guard = q.QuotaGuard(self.ctx, registry=registry, lock_wait=0)
        self.gemini()
        start = datetime(2026, 11, 2, 1, 30, 7, tzinfo=UTC)
        called = []
        for step in range(36):
            moment = start + timedelta(seconds=17 * step)
            self.at(moment)
            self.guard.report(self.lease(), q.OK, status=200)
            called.append(moment)
            rows = {row.window: row.used for row in self.guard.usage(PURPOSE)[0].rows}
            for name, length in (("minute", 1), ("day", 4)):
                wanted = sum(1 for earlier in called if earlier.replace(second=0) + timedelta(minutes=1 + length) > moment)
                self.assertEqual(rows[name], wanted, (name, moment.strftime("%H:%M:%S"), "손으로 센 수", wanted))
        self.assertEqual(len(called), 36)

    def test_the_time_a_denied_call_may_come_back_is_when_the_oldest_minute_alone_has_slid_out(self):
        """독립 검증 Q 권고-1(변이 QM69): 서로 다른 두 분에 한 번씩 부른 뒤 세 번째가 거절되면 다시 열리는 시각은 첫 묶음(필요한 만큼을 혼자 비우는 가장 오래된 묶음)의 시작 + 2분이다 —
        두 번째 묶음까지 기다리게 하는 경계(`>` 와 `>=`)가 어긋나면 안내 시각(`retry_at`·`resume_text`)이 1분 늦어진다."""
        self.gemini()
        for moment in (datetime(2026, 11, 2, 1, 30, 50, tzinfo=UTC), datetime(2026, 11, 2, 1, 31, 5, tzinfo=UTC)):
            self.at(moment)
            self.guard.report(self.lease(), q.OK, status=200)
        self.at(datetime(2026, 11, 2, 1, 31, 30, tzinfo=UTC))
        got = self.denied()
        self.assertEqual((got.retry_at, got.resume_text), (datetime(2026, 11, 2, 1, 32, 0, tzinfo=UTC), "오늘 10:32 이후 자동 재개"), "첫 묶음(01:30) 하나만 비면 열리니 01:32:00 이지 02 분 뒤의 01:33:00 이 아니다")
        self.at(got.retry_at)
        self.lease()                                                                                      # 안내한 시각에 정말 열린다

    def test_in_the_same_minute_only_critical_gets_the_second_call(self):
        for priority in (q.BULK, q.NEW, q.SELECTED):
            with self.subTest(priority=priority):
                self.world()
                self.gemini()
                self.lease(priority=priority)
                self.assert_closed(self.denied(priority=priority), "saving_mode")
        self.world()
        self.gemini()
        self.lease(priority=q.CRITICAL)
        self.lease(priority=q.CRITICAL)

    def count_until_denied(self, priority):
        """2분 간격(분 창이 비는 간격)으로 막힐 때까지 부른다 → (성공한 부탁 수, 막힌 답)."""
        count = 0
        while count < 40:
            got = self.guard.acquire(PURPOSE, priority=priority)
            if not isinstance(got, q.Lease):
                return count, got
            self.guard.report(got, q.OK, status=200)
            count += 1
            self.at(self.clock.now + timedelta(minutes=2))
        self.fail("40번을 넘게 불렀는데도 막히지 않았다")

    def test_the_day_window_lets_each_priority_call_its_share_of_twenty_and_critical_all_of_it(self):
        """하루 20회 — 우선순위 몫(올림): 대량 새로고침 14·새 후보 16·고른 후보 18·긴급 20. 막힌 뒤의 답도 다르다(몫에 닿으면 절약 모드, 긴급은 한도 소진)."""
        for priority, wanted, code in ((q.BULK, 14, "saving_mode"), (q.NEW, 16, "saving_mode"), (q.SELECTED, 18, "saving_mode"), (q.CRITICAL, 20, "exhausted")):
            with self.subTest(priority=priority):
                self.world()
                self.gemini()
                count, got = self.count_until_denied(priority)
                self.assertEqual(count, wanted)
                self.assert_closed(got, code)

    def test_the_day_window_is_the_last_1440_minutes_and_not_the_calendar_day(self):
        self.gemini()
        for pair in range(10):                                                                             # 20회를 2분 간격 짝으로(분 창은 한 분 묶음 + 다음 분 묶음을 센다)
            self.at(NOW + timedelta(minutes=2 * pair))
            self.lease()
            self.lease()
        self.at(NOW + timedelta(minutes=20))
        got = self.denied()
        self.assert_closed(got, "exhausted", cause="최근 24시간 내부 한도(20회)를 다 썼습니다")
        self.assertEqual(got.retry_at, datetime(2026, 11, 3, 1, 31, 0, tzinfo=UTC), "가장 오래된 묶음(01:30)은 시작 + 24시간 1분에 빠진다")
        for moment in (datetime(2026, 11, 2, 15, 0, 1, tzinfo=UTC), datetime(2026, 11, 3, 0, 0, 1, tzinfo=UTC)):          # 한국 자정·UTC 자정이 지나도 초기화되지 않는다
            self.at(moment)
            self.assert_closed(self.denied(), "exhausted", cause="최근 24시간 내부 한도(20회)")
        self.at(datetime(2026, 11, 3, 1, 30, 59, tzinfo=UTC))
        self.assert_closed(self.denied(), "exhausted")
        self.at(datetime(2026, 11, 3, 1, 31, 0, tzinfo=UTC))
        self.lease()                                                                                       # 첫 짝(2회)이 빠졌으니 이제 18회 — 하나가 들어간다
        self.lease()
        self.assert_closed(self.denied(), "exhausted")

    def test_a_state_file_over_the_limit_after_lowering_it_stops_calls_until_the_old_minutes_slide_out(self):
        """상수만 낮추면(예: 분당 2 → 1) 지난 분의 기록이 새 한도보다 많아 '확인할 수 없음' 으로 멈춘다 — 숫자를 믿을 수 없을 때 부르지 않는 쪽(알려진 한계: 기록이 빠질 때까지 잠시 멈춘다)."""
        self.gemini()
        self.lease()
        self.lease()
        with mock.patch.object(cn, "GEMINI_MINUTE_LIMIT", 1):
            registry = {item.key: item for item in cn._purposes()}
        self.assertEqual(registry[PURPOSE].providers[0].windows()[0].limit, 1)
        guard = q.QuotaGuard(self.ctx, registry=registry, lock_wait=0)
        got = guard.acquire(PURPOSE, priority=q.CRITICAL)
        self.assert_closed(got, "unverifiable", cause="맞지 않아")
        self.at(datetime(2026, 11, 2, 1, 32, 0, tzinfo=UTC))
        self.assertIsInstance(guard.acquire(PURPOSE, priority=q.CRITICAL), q.Lease)


class RateLimitTest(GeminiCase):
    def test_a_429_with_retry_after_blocks_this_key_for_those_seconds_and_nothing_else_is_tried(self):
        self.gemini()
        lease = self.lease()
        result = self.guard.report(lease, q.RATE_LIMITED, retry_after=120, status=429)
        self.assertEqual((result.action, result.wait_seconds, result.blocked_until), ("stop", 120, NOW + timedelta(seconds=120)))
        self.assertIn("10:32", result.advice)
        got = self.denied()
        self.assert_closed(got, "blocked", cause="한도 초과 응답을 받아 잠시 쉬는 중입니다")
        self.assertEqual(got.retry_at, NOW + timedelta(seconds=120))
        self.at(NOW + timedelta(seconds=119))
        self.assert_closed(self.denied(), "blocked")
        self.at(NOW + timedelta(seconds=120))
        self.lease()

    def test_how_long_the_key_rests_follows_retry_after_or_the_five_second_backoff(self):
        cases = ((None, None, 5), (3, None, 5), (120, None, 120), (None, {"Retry-After": "30"}, 30), (None, {"retry-after": "Mon, 02 Nov 2026 01:31:12 GMT"}, 60), ("soon", None, 60), (-5, None, 60),
                 (10 ** 9, None, 48 * 3600))
        for retry_after, headers, wait in cases:
            with self.subTest(retry_after=retry_after, headers=headers):
                self.world()
                self.gemini()
                result = self.guard.report(self.lease(), q.RATE_LIMITED, retry_after=retry_after, headers=headers, status=429)
                self.assertEqual((result.action, result.wait_seconds), ("stop", wait))

    def test_without_retry_after_the_rest_doubles_five_ten_twenty_seconds_until_a_success_clears_it(self):
        """429 에 `Retry-After` 가 오는지는 공식 문서에서 확인하지 못했다 — 오지 않아도 5→10→20초로 물러난다(성공하면 처음으로)."""
        self.gemini()
        waits = []
        for moment in (NOW, NOW + timedelta(seconds=5), NOW + timedelta(minutes=2)):                       # 셋째는 분 묶음이 빠진 뒤(분 창 때문에 막히지 않게)
            self.at(moment)
            waits.append(self.guard.report(self.lease(), q.RATE_LIMITED, status=429).wait_seconds)
        self.assertEqual(waits, [5, 10, 20])
        self.assertEqual(self.bucket()["backoff"], 3)
        self.at(NOW + timedelta(minutes=5))
        self.guard.report(self.lease(), q.OK, status=200)
        bucket = self.bucket()
        self.assertEqual((bucket["backoff"], bucket["blocked_until"], bucket["block_kind"]), (0, "", ""))

    def test_the_backoff_without_retry_after_stops_doubling_at_one_hour(self):
        """5·10·20…초로 두 배씩 — 열한 번째부터는 1시간(3,600초)에서 멈춘다(상한이 없으면 하루를 넘게 쉰다)."""
        self.gemini()
        waits = []
        for _ in range(14):
            waits.append(self.guard.report(self.lease(), q.RATE_LIMITED, status=429).wait_seconds)
            self.at(self.clock.now + timedelta(seconds=max(waits[-1] + 1, 121)))                           # 쉬는 시간이 끝나고 분 창도 비는 때까지
        self.assertEqual(waits, [5, 10, 20, 40, 80, 160, 320, 640, 1280, 2560, 3600, 3600, 3600, 3600])

    def test_a_quota_exhausted_answer_blocks_for_24_hours_and_leaves_the_attempt_counts_as_they_were(self):
        self.gemini()
        lease = self.lease()
        result = self.guard.report(lease, q.QUOTA_EXHAUSTED, status=429)
        self.assertEqual((result.action, result.blocked_until), ("stop", NOW + timedelta(minutes=1440)))
        self.assertEqual((self.counted("minute"), self.counted("day")), (1, 1), "시도 수를 한도까지 채워 넣지 않는다 — 쉬는 시각이 막는다")
        self.assert_closed(self.denied(), "blocked", cause="서비스가 기간 한도를 다 썼다고 알려 와 다음 초기화 때까지 쉽니다")
        self.at(NOW + timedelta(minutes=1440) - timedelta(seconds=1))
        self.assert_closed(self.denied(), "blocked")
        self.at(NOW + timedelta(minutes=1440))
        self.lease()

    def test_a_reset_time_within_48_hours_is_used_and_anything_else_falls_back_to_24_hours(self):
        soon = NOW + timedelta(hours=3)
        for label, reset_at, wanted in (("48시간 안", soon, soon), ("정확히 48시간", NOW + timedelta(hours=48), NOW + timedelta(hours=48)), ("48시간 밖", NOW + timedelta(hours=49), NOW + timedelta(hours=24)),
                                        ("이미 지남", NOW - timedelta(hours=1), NOW + timedelta(hours=24)), ("시간대 없음", datetime(2026, 11, 2, 5, 0, 0), NOW + timedelta(hours=24)),
                                        ("글자", "내일", NOW + timedelta(hours=24))):
            with self.subTest(label=label):
                self.world()
                self.gemini()
                result = self.guard.report(self.lease(), q.QUOTA_EXHAUSTED, reset_at=reset_at, status=429)
                self.assertEqual(result.blocked_until, wanted)


class RetryZeroTest(GeminiCase):
    def test_a_server_error_and_a_timeout_stop_the_work_and_never_ask_for_a_retry(self):
        for outcome, status in ((q.TRANSIENT, 503), (q.TRANSIENT, 500), (q.TIMEOUT, None)):
            with self.subTest(outcome=outcome, status=status):
                self.world()
                self.gemini()
                lease = self.lease()
                result = self.guard.report(lease, outcome, status=status)
                self.assertEqual((result.action, result.wait_seconds, result.blocked_until), ("stop", 0, None))
                self.assertTrue(result.advice)
                self.assertEqual((lease.request.closed, lease.request.retried, lease.request.pending_retry), (True, False, ""))
                self.assert_closed(self.guard.acquire(PURPOSE, priority=q.CRITICAL, request=lease.request), "closed")
                self.lease()                                                                               # 사용자가 다시 누른 새 부탁은 막히지 않는다 — 실패한 호출도 시도로 셌다
                self.assertEqual(self.counted("minute"), 2)

    def test_the_same_failure_with_the_old_shape_asks_for_one_retry_so_the_flag_is_what_changes_it(self):
        """대조 — 옛 모양(장부 없는 일반 제공자)에서는 같은 5xx 에 같은 키로 한 번 더(2초 뒤) 보내라고 한다. 새 제공자에서 그것이 사라진 것은 `no_retry` 한 칸 때문이다."""
        self.gemini()
        old = {**cn.PURPOSES, PURPOSE: ss.old_gemini_purpose()}
        guard = q.QuotaGuard(self.ctx, registry=old, lock_wait=0)
        lease = guard.acquire(PURPOSE, priority=q.CRITICAL)
        self.assertIsInstance(lease, q.Lease)
        result = guard.report(lease, q.TRANSIENT, status=503)
        self.assertEqual((result.action, result.wait_seconds), ("retry_same", 2))


class LedgerTest(GeminiCase):
    def test_every_failed_call_counts_as_an_attempt_and_only_the_ok_one_as_a_success(self):
        self.gemini()
        outcomes = ((q.TRANSIENT, 503), (q.TIMEOUT, None), (q.BAD_REQUEST, 400), (q.POLICY_BLOCKED, 200), (q.CONTENT_BLOCKED, 200), (q.OTHER_ERROR, 418), (q.OK, 200))
        for index, (outcome, status) in enumerate(outcomes):
            self.at(NOW + timedelta(minutes=2 * index))
            result = self.guard.report(self.lease(kind="assist_draft"), outcome, status=status)
            self.assertEqual(result.action, "done" if outcome == q.OK else "stop", outcome)
        self.at(NOW + timedelta(minutes=2 * len(outcomes)))
        rows = self.ledger()
        self.assertEqual([(row["outcome"], row["ok"], row["status"], row["calls"], row["kind"]) for row in rows],
                         [("transient_error", False, 503, 1, "assist_draft"), ("timeout", False, 0, 1, "assist_draft"), ("bad_request", False, 400, 1, "assist_draft"),
                          ("policy_blocked", False, 200, 1, "assist_draft"), ("content_blocked", False, 200, 1, "assist_draft"), ("other_error", False, 418, 1, "assist_draft"), ("ok", True, 200, 1, "assist_draft")])
        self.assertEqual([row["id"] for row in rows], [1, 2, 3, 4, 5, 6, 7])
        for row in rows:
            self.assertEqual(set(row), set(q._LEDGER_KEYS), "열두 칸이 정확히 있다(토큰 수를 알려 주지 않았으니 선택 칸은 없다)")
            self.assertRegex(row["finished"], r"^2026-11-02T01:[0-9:]{5}Z$")
        view = self.guard.usage(PURPOSE)[0]
        self.assertEqual((view.ledger.day_attempts, view.ledger.day_successes, view.ledger.month_attempts, view.ledger.month_successes), (7, 1, None, None))        # 의도적 갱신(AI-2a 고침 라운드 1, D-1111): 월 창이 없으니 월 값은 0 이 아니라 없음(None)
        self.assertEqual(view.ledger.last_error, {"at": stamp(NOW + timedelta(minutes=10)), "outcome": "other_error", "status": 418})
        self.assertEqual(view.ledger.last_success, stamp(NOW + timedelta(minutes=12)))
        self.assertEqual(self.counted("day"), 7)

    def test_the_success_count_of_the_sliding_day_follows_the_call_time_and_the_call_count_and_never_passes_the_attempt_count(self):
        """미끄럼 하루 창의 성공 수는 호출을 잡은 때(초 단위)부터 정확히 1,440분 뒤에 빠지고(시도 수는 분 묶음이라 최대 59초 늦게 빠진다) 한 번에 잡은 호출 개수만큼 늘며, 어느 때에도 시도 수를 넘지 않는다."""
        self.gemini()
        lease = self.lease(calls=2)                                                                        # 한 번에 둘을 잡는 호출(틀이 지원하는 모양) — 분 창 한도 2 를 다 쓴다
        self.guard.report(lease, q.OK, status=200)
        moments = ((NOW, 2, 2),                                                                            # (시각, 시도 수, 성공 수)
                   (NOW + timedelta(minutes=1439, seconds=59), 2, 2),                                      # 24시간 1초 전 — 아직 둘 다 그대로
                   (NOW + timedelta(minutes=1440), 2, 0),                                                  # 정확히 24시간 뒤 — 성공은 빠졌고 묶음은 아직 남았다
                   (datetime(2026, 11, 3, 1, 30, 59, tzinfo=UTC), 2, 0),
                   (datetime(2026, 11, 3, 1, 31, 0, tzinfo=UTC), 0, 0))                                    # 묶음(01:30)이 빠진다
        for moment, attempts, successes in moments:
            with self.subTest(moment=stamp(moment)):
                self.at(moment)
                ledger = self.guard.usage(PURPOSE)[0].ledger
                self.assertEqual((ledger.day_attempts, ledger.day_successes), (attempts, successes))
                self.assertLessEqual(ledger.day_successes, ledger.day_attempts)

    def test_the_token_total_is_written_to_the_call_row_only_when_the_reply_gave_a_real_count(self):
        self.gemini()
        cases = ((321, True), (0, True), (10 ** 9, True), (None, False), (-5, False), (True, False), ("12", False), (1.5, False), (10 ** 9 + 1, False))
        for index, (tokens, kept) in enumerate(cases):
            self.at(NOW + timedelta(minutes=2 * index))
            self.guard.report(self.lease(), q.OK, status=200, tokens=tokens)
        rows = self.ledger()
        for (tokens, kept), row in zip(cases, rows):
            with self.subTest(tokens=tokens):
                if kept:
                    self.assertEqual((set(row), row["usage_total"]), (set(q._LEDGER_KEYS) | {"usage_total"}, tokens))
                else:
                    self.assertEqual(set(row), set(q._LEDGER_KEYS))
        self.at(NOW + timedelta(minutes=2 * len(cases)))
        self.lease()                                                                                       # 선택 칸이 든 상태 파일을 다시 읽어도 믿을 수 있는 파일로 본다(깨졌다고 멈추지 않는다)

    def test_a_blocked_reply_can_carry_a_token_total_too_and_the_row_says_the_answer_was_not_used(self):
        self.gemini()
        self.guard.report(self.lease(), q.CONTENT_BLOCKED, status=200, used_response=False, tokens=7)
        row = self.ledger()[0]
        self.assertEqual((row["outcome"], row["ok"], row["used_response"], row["usage_total"], row["status"]), ("content_blocked", False, False, 7, 200))

    def test_a_safety_block_never_blocks_the_key_and_never_moves_to_another_key(self):
        self.gemini()
        result = self.guard.report(self.lease(), q.CONTENT_BLOCKED, status=200, used_response=False)
        self.assertEqual((result.action, result.wait_seconds, result.blocked_until), ("stop", 0, None))
        self.assertTrue(result.advice)
        self.assertEqual(self.bucket()["blocked_until"], "")
        self.lease()                                                                                       # 키 탓이 아니라 글 탓이라 키는 그대로 쓴다

    def test_an_ok_reply_that_could_not_be_used_does_not_renew_the_authentication_window(self):
        for label, used, renewed in (("쓴 응답", True, True), ("빈 결과(쓰지 못함)", False, False)):
            with self.subTest(label=label):
                self.world()
                self.gemini()
                self.at(NOW + timedelta(hours=1), auth=False)
                self.guard.report(self.lease(), q.OK, status=200, used_response=used)
                self.assertEqual(self.stored_entry().last_ok_at, stamp(NOW + timedelta(hours=1)) if renewed else stamp(NOW))
                self.assertEqual(self.ledger()[0]["used_response"], used)
                self.assertTrue(self.ledger()[0]["ok"])

    def test_a_key_shaped_reply_reported_as_policy_blocked_leaves_nothing_of_it_in_any_file(self):
        """응답 글에 키 모양이 있으면 이 층의 몫은 '정책에 걸림' 으로 보고하는 길이다(글은 어디에도 남지 않는다). 키 모양을 알아보는 일은 `security.scan.has_secret` 이 하고 어느 층이 부를지는 AI-2b 의 일이다."""
        shaped = "AI" + "za" + "Q" * 35
        text = "여기 설정 값입니다: " + shaped
        self.assertTrue(scan.has_secret(text), "시험 입력이 키 모양으로 읽힌다")
        self.gemini()
        lease = self.lease()
        result = self.guard.report(lease, q.POLICY_BLOCKED if scan.has_secret(text) else q.OK, status=200, used_response=False)
        self.assertEqual((result.action, result.blocked_until), ("stop", None))
        row = self.ledger()[0]
        self.assertEqual((row["outcome"], row["ok"], row["used_response"], row["status"]), ("policy_blocked", False, False, 200))
        for name, content in self.everything_on_disk().items():
            self.assertNotIn(shaped[:12], content, name)
            self.assertNotIn(key_value(1), content, name)

    def test_the_usage_view_shows_the_two_sliding_rows_and_a_closed_gate_with_the_fixed_sentence(self):
        self.gemini()
        view = self.guard.usage(PURPOSE)[0]
        self.assertEqual((view.purpose, view.entries, view.saving_mode, view.blocked, view.notice), (PURPOSE, 1, False, False, ""))
        self.assertEqual([(row.entry, row.provider, row.window, row.used, row.limit, row.near_limit, row.span, row.successes) for row in view.rows],
                         [("제미나이1", "Gemini", "minute", 0, 2, False, "최근 1분", 0), ("제미나이1", "Gemini", "day", 0, 20, False, "최근 1440분", 0)])
        ledger = view.ledger
        self.assertEqual((ledger.day_attempts, ledger.day_successes, ledger.month_attempts, ledger.month_successes, ledger.day_limit, ledger.month_limit, ledger.console_limit, ledger.day_span),
                         (0, 0, None, None, 20, None, None, "최근 24시간"))        # 의도적 갱신(AI-2a 고침 라운드 1, D-1111): 월 창·콘솔 한도가 없으니 0 이 아니라 없음(None)이고 하루 줄 이름표는 '최근 24시간'이다
        self.assertEqual((ledger.stage, ledger.stopped, ledger.stop_code, ledger.stop_cause, ledger.stop_text, ledger.last_success, ledger.last_error), ("ok", False, "", "", "", "", None))
        self.guard.report(self.lease(), q.OK, status=200)
        view = self.guard.usage(PURPOSE)[0]
        self.assertEqual([(row.used, row.near_limit, row.successes) for row in view.rows], [(1, True, 1), (1, False, 1)])
        self.assertTrue(view.saving_mode)
        self.lease()
        ledger = self.guard.usage(PURPOSE)[0].ledger
        self.assertEqual((ledger.stopped, ledger.stop_code, ledger.stop_cause, ledger.stop_text), (True, "exhausted", "최근 1분 내부 한도(2회)를 다 썼습니다", FIXED))
        self.assertEqual((ledger.day_attempts, ledger.day_successes), (2, 1))

    def test_a_key_that_is_not_checked_shows_a_stopped_card_not_a_half_used_one(self):
        self.gemini(ok=False)
        ledger = self.guard.usage(PURPOSE)[0].ledger
        self.assertEqual((ledger.stopped, ledger.stop_code, ledger.stop_text), (True, "auth_unclear", FIXED))
        self.assertIn("연결 시험에 성공한 기록", ledger.stop_cause)


class OldFileTest(GeminiCase):
    def three_old_entries(self):
        """옛 파일처럼 Gemini 키가 셋 들어 있는 상태 — 옛 모양을 시험 동안만 되살려 넣는다(실제 표는 새 키를 하나까지만 더한다)."""
        with ss.old_gemini():
            first = cn.add_entry(self.ctx, PURPOSE, name="가", fields=key_fields(1), provider="gemini").entry
            second = cn.add_entry(self.ctx, PURPOSE, name="나", fields=key_fields(2), provider="gemini", terms_ack=True).entry
            third = cn.add_entry(self.ctx, PURPOSE, name="다", fields=key_fields(3), provider="gemini", terms_ack=True, state=cn.STANDBY).entry
        for item in (first, second, third):
            cn.mark_check(self.ctx, item.entry_id, "ok")
        self.entry = first
        return first, second, third

    def test_only_the_first_active_entry_of_an_old_three_entry_file_is_used_and_a_failure_never_moves_on(self):
        for outcome, status in ((q.RATE_LIMITED, 429), (q.QUOTA_EXHAUSTED, 429), (q.TRANSIENT, 503), (q.TIMEOUT, None), (q.AUTH_FAILED, 401), (q.BAD_REQUEST, 400)):
            with self.subTest(outcome=outcome):
                self.world()
                first, second, third = self.three_old_entries()
                self.assertEqual(len(cn.load(self.ctx, cn.PURPOSES).of_purpose(PURPOSE)), 3, "옛 파일의 항목 셋은 새 표에서도 읽힌다")
                lease = self.lease()
                self.assertEqual(lease.entry_id, first.entry_id)
                result = self.guard.report(lease, outcome, status=status)
                self.assertEqual(result.action, "stop", "다른 키로 넘어가라는 답이 한 번도 나오지 않는다")
                self.assertNotEqual(result.action, "try_next")
                again = self.guard.acquire(PURPOSE, priority=q.CRITICAL)
                if outcome in (q.RATE_LIMITED, q.QUOTA_EXHAUSTED):
                    self.assert_closed(again, "blocked")
                elif outcome == q.AUTH_FAILED:
                    self.assert_closed(again, "auth_failed")
                else:
                    self.assertIsInstance(again, q.Lease)
                    self.assertEqual(again.entry_id, first.entry_id, "다시 눌러도 같은 키다")
                self.assertEqual(self.guard.usage(PURPOSE)[0].entries, 3)
                self.assertEqual(self.guard.usage(PURPOSE)[0].switches, ())

    def test_the_new_flags_do_not_make_an_old_file_unreadable_or_the_other_two_entries_unusable_by_hand(self):
        first, second, third = self.three_old_entries()
        self.assertEqual([(item.name, item.state) for item in cn.load(self.ctx, cn.PURPOSES).of_purpose(PURPOSE)], [("가", "active"), ("나", "active"), ("다", "standby")])
        self.assertEqual(cn.primary_entry(cn.load(self.ctx, cn.PURPOSES), PURPOSE).entry_id, first.entry_id)
        entry = self.guard.acquire_entry(second, priority=q.CRITICAL)                                      # 연결 시험처럼 항목을 콕 집으면 그 항목으로 부를 수 있다(전환이 아니다)
        self.assertIsInstance(entry, q.Lease)
        self.assertEqual(entry.entry_id, second.entry_id)


class FileTest(GeminiCase):
    def test_the_state_file_is_schema_two_and_nothing_on_disk_holds_a_key_or_a_text(self):
        self.gemini()
        for index in range(3):
            self.at(NOW + timedelta(minutes=2 * index))
            self.guard.report(self.lease(kind="assist_draft", condition={"model": MODEL, "text": "본문은 조건에 들어가도 해시만 남는다"}), q.OK, status=200, tokens=10 + index)
        state = self.state()
        self.assertEqual((state["schema"], sorted(state), state["failovers"]), (2, ["buckets", "failovers", "schema"], []))
        bucket = self.bucket()
        self.assertEqual(sorted(bucket), ["audit", "backoff", "block_kind", "blocked_until", "windows"])
        self.assertEqual(sorted(bucket["windows"]), ["day", "minute"])
        for name, content in self.everything_on_disk().items():
            self.assertNotIn(key_value(1), content, name)
            self.assertNotIn("CANARY_", content, name)
            self.assertNotIn("본문은", content, name)

    def test_a_broken_state_file_closes_the_gate_and_is_neither_repaired_nor_assumed_half_used(self):
        self.gemini()
        self.lease()
        self.path.write_text("{ 깨진 파일", encoding="utf-8")
        got = self.denied()
        self.assert_closed(got, "unverifiable", cause="사용량 기록 파일을 읽을 수 없어")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{ 깨진 파일", "깨진 파일을 스스로 옮기거나 고치지 않는다")
        self.assertEqual(sorted(path.name for path in self.path.parent.glob("quota_state*")), ["quota_state.json"])
        view = self.guard.usage(PURPOSE)[0]
        self.assertEqual(view.notice, q.LOST_NOTICE_CALLS)        # 의도적 갱신(AI-2a 고침 라운드 1, D-1111 ㉢): AI 보조에는 '저장된 정보' 가 없어 NAVER 용 문장('…저장된 정보로 계속합니다')이 아니라 '새 호출을 멈춥니다' 안내다
        self.assertTrue(view.ledger.stopped)

    def test_a_lost_state_file_repaired_by_another_provider_leaves_the_stop_mark_and_only_the_operator_opens_it(self):
        """독립 검증 Q 참고-6(변이 QM53): NAVER API HUB 시험과 같은 모양 — 다른 제공자(이미지)의 호출이 깨진 파일을 옛 방식으로 옮기고 새로 시작해도 Gemini 는 '기록이 사라진 표시(hold)' 때문에
        운영자가 확인(`acknowledge`)하기 전에는 열리지 않고, 확인하면 한도의 절반을 이미 쓴 것으로 두고 다시 센다(같은 공유 코드를 새 제공자도 지킨다)."""
        self.gemini()
        cn.add_entry(self.ctx, "image_provider", name="이미지1", fields={"access_key": "key01" + "Q" * 20}, project="앱1", terms_ack=True)
        self.path.write_text("not json{", encoding="utf-8")
        self.assert_closed(self.denied(), "unverifiable", cause="사용량 기록 파일을 읽을 수 없어")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "not json{", "Gemini 는 깨진 파일을 스스로 옮기거나 고치지 않는다")
        self.assertIsInstance(self.guard.acquire("image_provider"), q.Lease)                                  # 다른 제공자는 지금까지처럼 절반을 쓴 것으로 보고 계속한다
        self.assertEqual(self.path.with_name(self.path.name + ".bak").read_text(encoding="utf-8"), "not json{")
        held = self.state()["buckets"][q.bucket_key(self.entry)]
        self.assertEqual((held["windows"], held["audit"]["hold"]), ({}, "state_lost"), "절반으로 가정하지 않고 '확인 필요' 표시만 남긴다")
        self.assert_closed(self.denied(), "unverifiable", cause="사라진 적이 있어")
        self.assertEqual(self.guard.acquire_entry(self.entry).code, "unverifiable")
        self.assertEqual(self.guard.acknowledge(PURPOSE, confirmed=True), 1)
        self.assertEqual(self.bucket()["audit"]["hold"], "")
        self.assertEqual((self.counted("minute"), self.counted("day")), (1, 10), "한도의 절반(분 창 2회의 1회·하루 창 20회의 10회)을 이미 쓴 것으로 두고 다시 센다")
        self.lease()
        self.assertEqual((self.counted("minute"), self.counted("day")), (2, 11))

    def test_a_call_row_with_a_shape_other_than_the_known_one_makes_the_file_unreadable_and_closes_the_gate(self):
        """호출 기록의 모양은 닫혀 있다 — 열두 칸에 선택 칸 `usage_total`(0 이상 10억 이하 정수) 하나까지만 믿는다. 손으로 고친 파일처럼 합계가 이상하거나 모르는 칸이 있으면 믿을 수 없는 파일로 보고 멈추며, 고치거나 지우지 않는다(모르는 칸에는 글이나 키가 실려 올 수 있다)."""
        self.gemini()
        self.lease()
        original = self.state()
        bucket_name = q.bucket_key(self.entry)

        def with_extra(extra):
            state = json.loads(json.dumps(original))
            state["buckets"][bucket_name]["audit"]["ledger"][0].update(extra)
            return json.dumps(state, ensure_ascii=False)

        wrong = (("합계가 음수", {"usage_total": -1}), ("합계가 참·거짓", {"usage_total": True}), ("합계가 글자", {"usage_total": "12"}), ("합계가 소수", {"usage_total": 1.5}),
                 ("합계가 10억을 넘음", {"usage_total": 10 ** 9 + 1}), ("합계가 비어 있음", {"usage_total": None}), ("모르는 칸 하나", {"memo": "x"}),
                 ("옛 이름의 칸", {"tokens": 5}), ("선택 칸과 모르는 칸이 함께", {"usage_total": 5, "memo": "x"}))
        for label, extra in wrong:
            with self.subTest(label):
                text = with_extra(extra)
                self.path.write_text(text, encoding="utf-8")
                self.assert_closed(self.denied(), "unverifiable", cause="사용량 기록 파일을 읽을 수 없어")
                self.assertEqual(self.path.read_text(encoding="utf-8"), text, "믿을 수 없는 파일도 스스로 고치거나 지우지 않는다")
        self.path.write_text(with_extra({"usage_total": 12}), encoding="utf-8")                        # 같은 손질에서 모양만 맞으면(선택 칸 하나) 그대로 읽는다 — 위 거절이 모양 때문임을 보여 주는 짝
        self.lease()
        self.assertEqual(self.counted("minute"), 2)

    def test_a_clock_that_went_back_more_than_five_minutes_stops_the_calls(self):
        self.gemini()
        self.lease()
        self.at(NOW - timedelta(minutes=6), auth=False)
        self.assert_closed(self.denied(), "clock", cause="시계")
        self.at(NOW - timedelta(minutes=4), auth=False)
        self.lease()
        self.assertEqual(self.bucket()["audit"]["last_seen"], stamp(NOW), "마지막으로 본 시각은 뒤로 돌아가지 않는다")

    def test_a_lock_held_by_another_window_denies_with_the_fixed_sentence_and_counts_nothing(self):
        """다른 창이 사용량을 기록하는 중이면(잠금) 기다리지 않고 건너뛴다 — 호출하지 않고 시도로도 세지 않으며, 잠금이 풀리면 바로 된다."""
        self.gemini()
        with cn.locked(self.ctx, "quota-state"):
            got = self.guard.acquire(PURPOSE, priority=q.CRITICAL)
        self.assert_closed(got, "busy", cause="다른 창이 사용량을 기록하는 중")
        self.assertFalse(self.path.exists())
        self.lease()
        self.assertEqual(self.counted("minute"), 1)

    def test_a_state_file_that_cannot_be_written_denies_the_call_and_counts_nothing(self):
        """기록을 못 남기면 호출하지 않는다(실패 열림 없음) — 시도가 파일에 남지 않았으니 센 것도 없고, 이미 있던 파일은 그대로다."""
        self.gemini()
        with mock.patch.object(q, "write_json", side_effect=AppError("FILE_WRITE_FAILED", {"경로": "x"})):
            got = self.denied()
        self.assertEqual((got.code, got.reason, got.degraded, got.use_cache), ("unavailable", FIXED, True, False))
        self.assertIn("사용량 기록을 읽거나 쓰지 못해 이번 호출은 건너뜁니다", got.cause)
        self.assertFalse(self.path.exists())
        self.lease()
        self.assertEqual(self.counted("minute"), 1)
        before = self.path.read_bytes()
        with mock.patch.object(q, "write_json", side_effect=AppError("DISK_FULL", {"경로": "x"})):
            got = self.denied()
        self.assertEqual((got.code, got.reason), ("unavailable", FIXED))
        self.assertEqual(self.path.read_bytes(), before)

    def test_a_new_guard_over_the_same_files_keeps_counting_as_after_a_restart(self):
        """프로그램을 다시 켜도(같은 파일 위의 새 한도 틀) 세는 곳은 파일 하나다 — 0 에서 다시 시작하지 않고, 틀이 둘이어도 한 개수를 나눠 쓴다."""
        self.gemini()
        self.lease()
        second = q.QuotaGuard(self.ctx, lock_wait=0)
        self.assertIsInstance(second.acquire(PURPOSE, priority=q.CRITICAL), q.Lease)
        self.assert_closed(self.denied(), "exhausted", cause="최근 1분 내부 한도(2회)를 다 썼습니다")
        self.assert_closed(q.QuotaGuard(self.ctx, lock_wait=0).acquire(PURPOSE, priority=q.CRITICAL), "exhausted")
        self.assertEqual(self.counted("minute"), 2)


class FlowTest(GeminiCase):
    """접속 틀(가짜 전송기)과 한도 틀을 맞물려 돌려 본다. `ask` 는 시험용 이음새다 — AI-2b 가 하게 될 일(몫 잡기 → 접속 → 결과 알리기)을 가장 짧게 흉내 낸 것이지 제품 코드가 아니다."""

    SAFETY = ("SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "IMAGE_SAFETY")

    def env(self, response=b"", **kwargs):
        return ns.Harness(self, response, switches=SWITCH, **kwargs)

    def ask(self, env, *, model=MODEL, priority=q.CRITICAL):
        """→ (몫 또는 막힌 답, 보고 결과 또는 None, 응답·오류 또는 None)"""
        got = self.guard.acquire(PURPOSE, priority=priority, kind="assist_draft", condition={"model": model})
        if not isinstance(got, q.Lease):
            return got, None, None
        try:
            response = env.client.request("ai_assist", "POST", f"https://{HOST}/v1beta/models/{model}:generateContent", body=b'{"contents": []}', bearer=key_value(1))
        except errors.NetError as error:
            return got, self.guard.report(got, q.TIMEOUT if error.code == "NETWORK_TIMEOUT" else q.TRANSIENT), error
        outcome = q.classify_http(response.status, response.headers)
        tokens, used = None, None
        if outcome == q.OK:
            data = response.json()
            text = " ".join(part.get("text", "") for item in data.get("candidates", []) for part in item.get("content", {}).get("parts", []))
            tokens = (data.get("usageMetadata") or {}).get("totalTokenCount")
            blocked = bool((data.get("promptFeedback") or {}).get("blockReason")) or any(item.get("finishReason") in self.SAFETY for item in data.get("candidates", []))
            if blocked:
                outcome, used = q.CONTENT_BLOCKED, False
            elif scan.has_secret(text):
                outcome, used = q.POLICY_BLOCKED, False
            elif not text.strip():
                used = False
        return got, self.guard.report(got, outcome, headers=response.headers, status=response.status, used_response=used, tokens=tokens), response

    def run_flow(self, env, steps=1, **kwargs):
        results = []
        with env, og.Tripwire() as wire:
            for _ in range(steps):
                results.append(self.ask(env, **kwargs))
        self.assertEqual(wire.calls, [], "진짜 바깥 호출이 일어났다")
        return results

    def test_a_good_answer_is_counted_with_its_token_total_and_renews_the_check(self):
        self.gemini()
        self.at(NOW + timedelta(hours=2), auth=False)
        env = self.env(reply(tokens=321))
        [(lease, result, response)] = self.run_flow(env)
        self.assertEqual((response.status, result.action, len(env.dials)), (200, "done", 1))
        sent = bytes(env.last_socket.sent)
        self.assertIn(("\r\nx-goog-api-key: " + key_value(1) + "\r\n").encode("ascii"), sent)
        self.assertNotIn(b"Authorization", sent)
        row = self.ledger()[0]
        self.assertEqual((row["ok"], row["status"], row["outcome"], row["used_response"], row["usage_total"], row["retries"]), (True, 200, "ok", True, 321, 0))
        self.assertEqual(self.stored_entry().last_ok_at, stamp(NOW + timedelta(hours=2)))
        ledger = self.guard.usage(PURPOSE)[0].ledger
        self.assertEqual((ledger.day_attempts, ledger.day_successes), (1, 1))

    def test_a_429_with_retry_after_blocks_the_key_and_the_blocked_call_never_connects(self):
        self.gemini()
        env = self.env(ns.http_response(429, "Too Many Requests", headers=[("Retry-After", "45"), ("Content-Type", "application/json")], body=b'{"error": {"status": "RESOURCE_EXHAUSTED"}}'))
        first, second = self.run_flow(env, steps=2)
        self.assertEqual((first[1].action, first[1].blocked_until, len(env.dials)), ("stop", NOW + timedelta(seconds=45), 1))
        self.assert_closed(second[0], "blocked")
        self.assertEqual((second[1], second[2], len(env.dials)), (None, None, 1), "막힌 두 번째 부탁은 접속하지 않는다")
        self.assertFalse(env.usage.resting("ai_assist"), "한도 안내(429)는 접속 틀의 쉬는 계수에 세지 않는다")

    def test_a_server_error_is_one_connection_per_press_and_never_a_retry(self):
        self.gemini()
        env = self.env(ns.http_response(503, "Service Unavailable", body=b"{}"))
        first = self.run_flow(env, steps=1)[0]
        self.assertEqual((first[1].action, first[1].wait_seconds, len(env.dials)), ("stop", 0, 1))
        self.assertEqual((first[0].request.retried, first[0].request.pending_retry), (False, ""))
        self.at(NOW + timedelta(minutes=2))
        env2 = self.env(ns.http_response(503, "Service Unavailable", body=b"{}"))
        self.run_flow(env2, steps=1)
        self.assertEqual(len(env2.dials), 1)
        self.assertEqual([row["outcome"] for row in self.ledger()], ["transient_error", "transient_error"])
        self.assertEqual(self.counted("day"), 2, "누른 횟수만큼만 센다 — 접속 틀도 한도 틀도 스스로 다시 보내지 않았다")

    def test_a_timeout_is_one_connection_and_a_timeout_row(self):
        self.gemini()
        env = self.env(b"", read_error=TimeoutError("x"))
        [(lease, result, error)] = self.run_flow(env)
        self.assertEqual((error.code, result.action, len(env.dials)), ("NETWORK_TIMEOUT", "stop", 1))
        self.assertEqual(self.ledger()[0]["outcome"], "timeout")

    def test_an_empty_result_a_safety_block_and_a_key_shaped_reply_are_all_not_used(self):
        shaped = "AI" + "za" + "Q" * 35
        cases = (("빈 결과", reply(text=""), "ok", True, False), ("안전 차단(입력)", reply(extra={"promptFeedback": {"blockReason": "SAFETY"}}), "content_blocked", False, False),
                 ("안전 차단(출력)", ns.http_response(200, headers=[("Content-Type", "application/json")], body=json.dumps({"candidates": [{"finishReason": "SAFETY"}]}).encode("ascii")), "content_blocked", False, False),
                 ("키 모양 응답", reply(text="설정은 " + shaped), "policy_blocked", False, False))
        for label, response, outcome, ok, used in cases:
            with self.subTest(label=label):
                self.world()
                self.gemini()
                env = self.env(response)
                [(lease, result, got)] = self.run_flow(env)
                row = self.ledger()[0]
                self.assertEqual((row["outcome"], row["ok"], row["used_response"], len(env.dials)), (outcome, ok, used, 1))
                self.assertEqual(result.action, "done" if ok else "stop")
                for name, content in self.everything_on_disk().items():
                    self.assertNotIn(shaped[:12], content, name)
                self.assertNotIn(shaped, repr(got) + repr(result))

    def test_the_minute_limit_and_the_day_limit_stop_the_call_before_any_connection(self):
        self.gemini()
        env = self.env(reply())
        results = self.run_flow(env, steps=3)
        self.assertEqual([isinstance(item[0], q.Lease) for item in results], [True, True, False])
        self.assert_closed(results[2][0], "exhausted", cause="최근 1분 내부 한도(2회)")
        self.assertEqual(len(env.dials), 2, "세 번째 부탁은 접속하지 않았다")
        self.world()
        self.gemini()
        env = self.env(reply())
        with env, og.Tripwire() as wire:
            for pair in range(10):
                self.at(NOW + timedelta(minutes=2 * pair))
                self.assertTrue(all(isinstance(self.ask(env)[0], q.Lease) for _ in range(2)))
            self.at(NOW + timedelta(minutes=20))
            before = len(env.dials)
            blocked = self.ask(env)
        self.assertEqual(wire.calls, [])
        self.assert_closed(blocked[0], "exhausted", cause="최근 24시간 내부 한도(20회)")
        self.assertEqual((before, len(env.dials)), (20, 20), "스무 번 접속한 뒤 스물한 번째는 접속하지 않았다")

    def test_after_every_kind_of_end_the_key_is_in_no_file_no_exception_text_and_no_record(self):
        self.gemini()
        replies = (reply(), ns.http_response(429, "x", headers=[("Retry-After", "5"), ("X-Echo", key_value(1))], body=key_value(1).encode("ascii")), ns.http_response(500, "x", body=key_value(1).encode("ascii")),
                   ns.http_response(302, "x", headers=[("Location", "https://evil.example.test/?k=" + key_value(1))]), b"HTTP/1.1 abc " + key_value(1).encode("ascii") + b"\r\n\r\n")
        shown = []
        for index, response in enumerate(replies):
            self.at(NOW + timedelta(minutes=3 * index))
            env = self.env(response)
            [(lease, result, got)] = self.run_flow(env)
            shown += [repr(lease), repr(result), repr(got), repr(env.usage.records()), repr(env.usage._state)]
            if isinstance(got, errors.NetError):
                shown += [repr(got), str(got), got.detail, repr(got.rendered())]
        for name, content in self.everything_on_disk().items():
            shown.append(content)
        shown += [repr(self.guard.usage(PURPOSE)), repr(self.stored_entry())]
        for text in shown:
            self.assertNotIn(key_value(1), text)
            self.assertNotIn("CANARY_AI", text)


if __name__ == "__main__":
    unittest.main()
