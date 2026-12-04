"""공급자 틀 시험(AI-1b — 결정 D-1100·D-1105·D-1118) — 네트워크·시크릿·Qt 없이 돈다. 실제 기다림·소켓·스레드·파일 쓰기가 한 번도 없다.

지키는 것:
  1) `NullAssistant` — 접속 0, 언제나 `unavailable`(카드 코드 `ASSIST_UNAVAILABLE`)이고 소켓·스레드·파일·시계·하위 프로세스를 건드리지 않는다.
  2) `FakeAssistant` — 모드마다 정해진 결과를 즉시 돌려준다(대기 없음). 불러진 횟수와 받은 요청서를 남긴다.
  3) `ask_once` — 공급자를 **한 번만** 부르고(재시도 0) 예외를 내지 않는다. 취소(호출 전·후)·요청서가 아닌 값·보내기 직전 점검 실패·이상한 반환·`Denied` 모양은 모두 `Failure` 로 닫힌다.
  4) 실패·답 값의 `repr`·예외 문장·진단에 요청서·답의 원문이 없다(종류·횟수만).
  5) 만들거나 가져오는 것만으로는 요청서를 준비하지도 부르지도 않는다(설계서 K-5 — 단추를 눌렀을 때만).
"""
import dataclasses
import io
import socket
import subprocess
import sys
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import provider as P  # noqa: E402
from chanceblog_desktop.assist import reply as RP  # noqa: E402
from chanceblog_desktop.assist import request as R  # noqa: E402
from chanceblog_desktop.errors import CATALOG  # noqa: E402
from chanceblog_desktop.service import quota  # noqa: E402

GOOGLE_KEY = "AIza" + "Xy" * 18
HEADINGS = ("고르는 기준", "관리 방법")
CANARY = "CANARY요청서원문표지"                                     # 요청서에 일부러 넣고 어디에도 새지 않는지 보는 표지(사용자가 적은 글 칸)


def make_info():
    return R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불", "극세사"), sub_keywords=("보관", "세탁"), blog="네이버 블로그", audience="30대 직장인", tone="친근한 존댓말", post_type="정보형")


def make_request(*, facts="", ask="", items=None):
    items = items or (R.Improvement(R.IMP_INTRO, metric="intro_keyword"), R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=1420, target_low=1880, target_high=2600, add=460, paragraph_max=300, headings=HEADINGS))
    pieces = [make_info(), R.Structure(HEADINGS), R.Improvements(tuple(items))]
    if facts:
        pieces.append(R.UserFacts(facts))
    if ask:
        pieces.append(R.UserAsk(ask))
    result = R.build_request(pieces)
    assert isinstance(result, R.Request), getattr(result, "problems", None)
    return result


class CountingProvider(P.AssistProvider):
    """부른 횟수와 받은 인자를 세고 정해 둔 값을 돌려주거나 예외를 낸다."""
    name = "counting"

    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls, self.seen = result, error, 0, []

    def ask(self, request, cancel=None):
        self.calls += 1
        self.seen.append((request, cancel))
        if self.error is not None:
            raise self.error
        return self.result


class NothingMayHappen:
    """부르면 시험이 실패하는 장치들을 한꺼번에 덮어쓴다 — 접속·스레드·하위 프로세스·시계 기다림·파일 열기."""

    def __enter__(self):
        def boom(*args, **kwargs):
            raise AssertionError("공급자 틀 코드가 바깥을 건드렸다")

        self.patches = [mock.patch.object(socket, "socket", boom), mock.patch.object(socket, "create_connection", boom), mock.patch.object(socket, "getaddrinfo", boom),
                        mock.patch.object(threading.Thread, "start", boom), mock.patch.object(threading, "Timer", boom), mock.patch.object(subprocess, "Popen", boom),
                        mock.patch.object(time, "sleep", boom), mock.patch("builtins.open", boom)]
        for patch in self.patches:
            patch.start()
        return self

    def __exit__(self, *exc):
        for patch in reversed(self.patches):
            patch.stop()
        return False


class NullAssistantTest(unittest.TestCase):
    def test_it_always_says_unavailable_with_the_catalog_code(self):
        request = make_request()
        provider = P.NullAssistant()
        self.assertEqual((provider.name, provider.available), ("null", False))
        failure = provider.ask(request)
        self.assertEqual(failure, P.Failure(P.FAIL_UNAVAILABLE, "no_provider", "ASSIST_UNAVAILABLE"))
        self.assertTrue(failure.degraded)
        self.assertIn("ASSIST_UNAVAILABLE", CATALOG)
        self.assertEqual(P.ask_once(provider, request), failure)
        self.assertEqual(P.ERROR_CODE_UNAVAILABLE, "ASSIST_UNAVAILABLE")

    def test_it_touches_nothing_outside_no_socket_thread_process_clock_or_file(self):
        request = make_request()
        out, err = io.StringIO(), io.StringIO()
        with NothingMayHappen(), redirect_stdout(out), redirect_stderr(err), self.assertNoLogs(level="DEBUG"):
            provider = P.NullAssistant()
            for _ in range(3):
                provider.ask(request)
                provider.ask(request, cancel=lambda: False)
                P.ask_once(provider, request)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))

    def test_the_null_provider_ignores_the_request_text_in_its_answer_and_repr(self):
        request = make_request(facts=CANARY)
        provider = P.NullAssistant()
        failure = provider.ask(request)
        for shown in (repr(failure), str(failure), repr(provider), str(dataclasses.asdict(failure))):
            self.assertNotIn(CANARY, shown)


class FakeAssistantTest(unittest.TestCase):
    def test_the_mode_list_is_pinned_and_a_bad_mode_is_a_value_error(self):
        self.assertEqual(P.FAKE_MODES, ("ok", "truncated", "blocked", "malformed", "empty", "raise", "quota", "timeout", "busy", "offline", "no_key", "denied"))
        for bad in ("", "OK", "fast", None, 5):
            with self.assertRaises(ValueError):
                P.FakeAssistant(bad)

    def test_creating_one_prepares_and_calls_nothing(self):
        for mode in P.FAKE_MODES:
            provider = P.FakeAssistant(mode)
            self.assertEqual((provider.calls, provider.last_request, provider.mode), (0, None, mode))

    def test_each_failure_mode_gives_its_kind_at_once(self):
        request = make_request()
        expected = {"quota": (P.FAIL_QUOTA, "exhausted"), "timeout": (P.FAIL_TIMEOUT, ""), "busy": (P.FAIL_BUSY, "busy"), "offline": (P.FAIL_OFFLINE, ""), "no_key": (P.FAIL_NO_KEY, "no_key")}
        with NothingMayHappen():
            for mode, (kind, code) in expected.items():
                provider = P.FakeAssistant(mode)
                outcome = P.ask_once(provider, request)
                self.assertEqual((type(outcome), outcome.kind, outcome.code), (P.Failure, kind, code), mode)
                self.assertEqual((provider.calls, provider.last_request), (1, request), mode)

    def test_the_denied_mode_goes_through_the_quota_shape(self):
        outcome = P.ask_once(P.FakeAssistant("denied"), make_request())
        self.assertEqual((outcome.kind, outcome.code, outcome.degraded), (P.FAIL_QUOTA, "exhausted", True))

    def test_empty_gives_an_empty_failure_and_raise_gives_an_error_without_the_exception_text(self):
        request = make_request(facts=CANARY)
        self.assertEqual(P.ask_once(P.FakeAssistant("empty"), request).kind, P.FAIL_EMPTY)
        outcome = P.ask_once(P.FakeAssistant("raise"), request)
        self.assertEqual((outcome.kind, outcome.code), (P.FAIL_ERROR, ""))
        self.assertNotIn("fake provider failure", repr(outcome))

    def test_ok_gives_marked_blocks_for_every_item_and_is_deterministic(self):
        request = make_request(ask="마무리를 짧게")
        first = P.FakeAssistant("ok").ask(request)
        self.assertIsInstance(first, P.Answer)
        self.assertEqual(first, P.FakeAssistant("ok").ask(request))
        for spec in request.items:
            self.assertIn(f"[[보완 {spec.number}]]", first.text)
            self.assertIn(f"[[끝 {spec.number}]]", first.text)
        other = make_request(items=(R.Improvement(R.IMP_INTRO, metric="intro_keyword"),))
        self.assertNotEqual(P.FakeAssistant("ok").ask(other).text, first.text)

    def test_truncated_blocked_and_malformed_modes_read_as_designed(self):
        request = make_request(ask="마무리를 짧게")
        count = len(request.items)
        truncated = P.FakeAssistant("truncated").ask(request).text
        self.assertIn(f"[[보완 {count}]]", truncated)
        self.assertNotIn(f"[[끝 {count}]]", truncated)
        reading = RP.read_answer(truncated, request)
        self.assertEqual(reading.counts.truncated, 1)
        self.assertEqual(reading.counts.selectable, count - 1)
        blocked = RP.read_answer(P.FakeAssistant("blocked").ask(request).text, request)
        self.assertEqual(blocked.counts.blocked, 1)
        self.assertEqual(blocked.counts.selectable, count - 1)
        self.assertTrue(blocked.block_codes)
        malformed = RP.read_answer(P.FakeAssistant("malformed").ask(request).text, request)
        self.assertEqual((malformed.status, malformed.proposals), (RP.STATUS_UNREADABLE, ()))

    def test_the_fake_never_waits_or_touches_the_outside_in_any_mode(self):
        request = make_request()
        out, err = io.StringIO(), io.StringIO()
        with NothingMayHappen(), redirect_stdout(out), redirect_stderr(err), self.assertNoLogs(level="DEBUG"):
            for mode in P.FAKE_MODES:
                P.ask_once(P.FakeAssistant(mode), request)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))

    def test_the_fake_remembers_the_same_request_object(self):
        request = make_request()
        provider = P.FakeAssistant("ok")
        P.ask_once(provider, request)
        P.ask_once(provider, request)
        self.assertIs(provider.last_request, request)
        self.assertEqual(provider.calls, 2)


class AskOnceTest(unittest.TestCase):
    def test_one_call_per_ask_even_when_it_fails_so_there_is_no_retry(self):
        request = make_request()
        cases = [CountingProvider(P.Failure(P.FAIL_BUSY, "busy")), CountingProvider(P.Failure(P.FAIL_TIMEOUT)), CountingProvider(P.Failure(P.FAIL_QUOTA, "exhausted")), CountingProvider(error=RuntimeError("x")),
                 CountingProvider(None), CountingProvider(P.Answer("")), CountingProvider(5), CountingProvider(P.Answer("보완 글"))]
        for provider in cases:
            P.ask_once(provider, request)
            self.assertEqual(provider.calls, 1)

    def test_the_provider_gets_exactly_the_request_and_the_cancel_function(self):
        request = make_request()
        provider = CountingProvider(P.Answer("보완 글"))
        cancel = lambda: False  # noqa: E731
        outcome = P.ask_once(provider, request, cancel)
        self.assertEqual(outcome, P.Answer("보완 글"))
        self.assertIs(provider.seen[0][0], request)
        self.assertIs(provider.seen[0][1], cancel)

    def test_cancel_before_the_call_never_calls_the_provider(self):
        provider = CountingProvider(P.Answer("보완 글"))
        outcome = P.ask_once(provider, make_request(), cancel=lambda: True)
        self.assertEqual(outcome, P.Failure(P.FAIL_CANCELLED))
        self.assertEqual(provider.calls, 0)

    def test_cancel_after_the_call_drops_the_answer(self):
        states = iter([False, True])
        provider = CountingProvider(P.Answer("보완 글"))
        outcome = P.ask_once(provider, make_request(), cancel=lambda: next(states))
        self.assertEqual((outcome, provider.calls), (P.Failure(P.FAIL_CANCELLED), 1))

    def test_a_cancel_function_that_raises_counts_as_cancelled(self):
        def broken():
            raise RuntimeError("signal lost")

        provider = CountingProvider(P.Answer("보완 글"))
        self.assertEqual(P.ask_once(provider, make_request(), cancel=broken), P.Failure(P.FAIL_CANCELLED))
        self.assertEqual(provider.calls, 0)

    def test_anything_but_a_built_request_is_refused_before_the_provider_is_called(self):
        class Lookalike:
            text = "요청서처럼 보이는 글"
            items = ()

        for odd in ("요청서 글", None, 5, {"text": "x"}, Lookalike(), object(), R.Refusal((R.Problem(R.KIND_NOTHING, "x"),))):
            provider = CountingProvider(P.Answer("보완 글"))
            self.assertEqual(P.ask_once(provider, odd), P.Failure(P.FAIL_ERROR, "bad_request"), type(odd).__name__)
            self.assertEqual(provider.calls, 0)

    def test_a_request_that_fails_the_last_check_is_not_sent_and_counts_the_places(self):
        request = make_request()
        forged = dataclasses.replace(request, text=request.text + "\n메모: " + GOOGLE_KEY + "\n문의 010-1234-5678")
        refusal = R.recheck(forged)
        self.assertIsNotNone(refusal)
        provider = CountingProvider(P.Answer("보완 글"))
        outcome = P.ask_once(provider, forged)
        self.assertEqual((outcome.kind, outcome.number, provider.calls), (P.FAIL_PRECHECK, len(refusal.problems), 0))
        self.assertGreaterEqual(outcome.number, 2)
        for shown in (repr(outcome), str(dataclasses.asdict(outcome))):
            self.assertNotIn(GOOGLE_KEY, shown)
            self.assertNotIn("010-1234", shown)

    def test_this_pcs_folders_given_as_local_paths_are_checked_at_send_time_too(self):
        folder = "D:" + chr(92) + "ChanceData" + chr(92) + "blog" + chr(92) + "secret_dir"
        request = make_request()
        forged = dataclasses.replace(request, text=request.text + "\n참고 " + folder)
        provider = CountingProvider(P.Answer("보완 글"))
        self.assertEqual(P.ask_once(provider, forged, local_paths=[folder]).kind, P.FAIL_PRECHECK)
        self.assertEqual(provider.calls, 0)
        self.assertEqual(P.ask_once(provider, request, local_paths=[folder]), P.Answer("보완 글"))

    def test_a_provider_without_ask_or_not_callable_is_unavailable(self):
        request = make_request()
        for provider in (None, object(), 5, "provider"):
            self.assertEqual(P.ask_once(provider, request), P.Failure(P.FAIL_UNAVAILABLE, "no_provider", "ASSIST_UNAVAILABLE"))

        class NoCall:
            ask = "not callable"

        self.assertEqual(P.ask_once(NoCall(), request).kind, P.FAIL_UNAVAILABLE)

    def test_odd_returns_become_answers_or_failures(self):
        request = make_request()
        cases = [(None, P.FAIL_EMPTY), ("", P.FAIL_EMPTY), ("   \n", P.FAIL_EMPTY), (P.Answer("   "), P.FAIL_EMPTY), (5, P.FAIL_ERROR), (object(), P.FAIL_ERROR), ([1], P.FAIL_ERROR), (b"bytes", P.FAIL_ERROR),
                 (P.Answer("가" * (P.MAX_ANSWER_TEXT + 1)), P.FAIL_ERROR)]
        for value, kind in cases:
            outcome = P.ask_once(CountingProvider(value), request)
            self.assertEqual((type(outcome), outcome.kind), (P.Failure, kind), repr(value)[:30])
        self.assertEqual(P.ask_once(CountingProvider("보완 글"), request), P.Answer("보완 글"))
        for failure in (P.Failure(P.FAIL_QUOTA, "exhausted"), P.Failure(P.FAIL_NO_KEY, "no_key", retry_at="2026-12-04T00:00:00Z", degraded=False)):
            self.assertIs(P.ask_once(CountingProvider(failure), request), failure)

    def test_an_answer_subclass_or_text_subclass_is_not_trusted(self):
        class Sneaky(P.Answer):
            pass

        class SneakyText(str):
            pass

        request = make_request()
        self.assertEqual(P.ask_once(CountingProvider(Sneaky("보완 글")), request).kind, P.FAIL_ERROR)
        self.assertEqual(P.ask_once(CountingProvider(P.Answer(SneakyText("보완 글"))), request).kind, P.FAIL_EMPTY)

    def test_every_kind_of_provider_exception_becomes_an_error_failure_without_its_text(self):
        request = make_request(facts=CANARY)
        for error in (RuntimeError(CANARY), ValueError(request.text), OSError(13, CANARY), KeyError(CANARY), TypeError(GOOGLE_KEY), AttributeError(CANARY), ZeroDivisionError(), UnicodeError(CANARY)):
            outcome = P.ask_once(CountingProvider(error=error), request)
            self.assertEqual((outcome.kind, outcome.code, outcome.error_code), (P.FAIL_ERROR, "", ""), type(error).__name__)
            for shown in (repr(outcome), str(outcome), str(dataclasses.asdict(outcome))):
                self.assertNotIn(CANARY, shown)
                self.assertNotIn(GOOGLE_KEY, shown)

    def test_a_keyboard_interrupt_is_not_swallowed(self):
        with self.assertRaises(KeyboardInterrupt):
            P.ask_once(CountingProvider(error=KeyboardInterrupt()), make_request())

    def test_the_abstract_base_class_has_no_default_ask(self):
        with self.assertRaises(NotImplementedError):
            P.AssistProvider().ask(make_request())
        self.assertEqual(P.ask_once(P.AssistProvider(), make_request()), P.Failure(P.FAIL_ERROR))

    def test_nothing_is_printed_logged_or_written_by_a_whole_lap(self):
        request = make_request(facts=CANARY, ask="도입부를 부드럽게")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), self.assertNoLogs(level="DEBUG"):
            for mode in P.FAKE_MODES:
                outcome = P.ask_once(P.FakeAssistant(mode), request)
                if isinstance(outcome, P.Answer):
                    RP.read_answer(outcome.text, request)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))


class DeniedShapeTest(unittest.TestCase):
    """`service.quota.Denied` 를 가져오지 않고도 같은 모양(`code`·`degraded`·`retry_at`)이면 `Failure` 로 바뀐다 — 진짜 `Denied` 의 모든 코드가 종류를 갖는다."""

    EXPECTED = {"no_key": P.FAIL_NO_KEY, "auth_failed": P.FAIL_NO_KEY, "saving_mode": P.FAIL_QUOTA, "exhausted": P.FAIL_QUOTA, "blocked": P.FAIL_BUSY, "busy": P.FAIL_BUSY, "closed": P.FAIL_BUSY,
                "no_more_keys": P.FAIL_BUSY, "unavailable": P.FAIL_BUSY, "legacy": P.FAIL_UNAVAILABLE, "unverifiable": P.FAIL_UNAVAILABLE, "clock": P.FAIL_UNAVAILABLE, "auth_unclear": P.FAIL_UNAVAILABLE}

    def test_every_code_of_the_real_denied_maps_to_the_listed_kind(self):
        for code, kind in self.EXPECTED.items():
            denied = quota.Denied("assist", code, "쉬운 문구 — 옮기지 않는다", retry_at="2026-12-04T00:00:00Z", degraded=False)
            failure = P.from_denied(denied)
            self.assertEqual((failure.kind, failure.code, failure.retry_at, failure.degraded), (kind, code, "2026-12-04T00:00:00Z", False), code)
            self.assertNotIn("쉬운 문구", repr(failure))
            self.assertEqual(P.normalize(denied), failure)

    def test_the_map_covers_every_code_the_quota_module_documents(self):
        documented = {"no_key", "auth_failed", "saving_mode", "exhausted", "blocked", "busy", "closed", "no_more_keys", "unavailable", "legacy", "unverifiable", "clock", "auth_unclear"}
        self.assertEqual(set(self.EXPECTED), documented)
        source = (ROOT / "src" / "chanceblog_desktop" / "service" / "quota.py").read_text(encoding="utf-8")
        for code in ("no_key", "auth_failed", "saving_mode", "exhausted", "blocked", "busy", "closed", "no_more_keys", "unavailable", "legacy"):
            self.assertIn(f'"{code}"', source, code)

    def test_an_unknown_or_odd_code_is_busy_and_an_odd_code_text_is_not_carried(self):
        class Odd:
            def __init__(self, code):
                self.code, self.degraded, self.retry_at = code, True, None

        for code in ("surprise", "", "UPPER", "bad code!", "a" * 80, "한글코드"):
            failure = P.from_denied(Odd(code))
            self.assertEqual(failure.kind, P.FAIL_BUSY, code)
            self.assertEqual(failure.code, "" if code in ("", "UPPER", "bad code!", "a" * 80, "한글코드") else "surprise")
        self.assertEqual(P.from_denied(object()), P.Failure(P.FAIL_BUSY, "", "", None, True))
        self.assertEqual(P.from_denied(Odd(5)).kind, P.FAIL_BUSY)


class FailureValueTest(unittest.TestCase):
    def test_kinds_are_pinned_and_a_bad_kind_is_a_value_error(self):
        self.assertEqual(P.FAILURE_KINDS, ("unavailable", "no_key", "quota", "busy", "timeout", "offline", "empty", "cancelled", "precheck", "error"))
        for bad in ("", "oops", None, 3):
            with self.assertRaises(ValueError):
                P.Failure(bad)
        for kind in P.FAILURE_KINDS:
            self.assertEqual(P.Failure(kind).kind, kind)

    def test_defaults_degrade_to_no_ai_and_values_are_frozen(self):
        failure = P.Failure(P.FAIL_BUSY)
        self.assertEqual((failure.code, failure.error_code, failure.retry_at, failure.degraded, failure.number), ("", "", None, True, 0))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            failure.kind = P.FAIL_QUOTA

    def test_an_answer_repr_has_the_length_only(self):
        answer = P.Answer(CANARY + " 보완 글")
        self.assertEqual(repr(answer), f"Answer(chars={len(answer.text)})")
        self.assertNotIn(CANARY, str(answer))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            answer.text = "x"

    def test_normalize_keeps_a_good_answer_and_closes_everything_else(self):
        good = P.Answer("보완 글")
        self.assertIs(P.normalize(good), good)
        self.assertEqual(P.normalize("본문"), P.Answer("본문"))
        self.assertEqual(P.normalize(None), P.Failure(P.FAIL_EMPTY))
        self.assertEqual(P.normalize(3.5), P.Failure(P.FAIL_ERROR))
        self.assertEqual(P.normalize(P.Answer("가" * (P.MAX_ANSWER_TEXT + 1))), P.Failure(P.FAIL_ERROR, "too_long"))
        self.assertEqual(P.normalize(P.Answer("가" * P.MAX_ANSWER_TEXT)).text, "가" * P.MAX_ANSWER_TEXT)

    def test_the_provider_answer_cap_is_pinned_and_is_above_what_the_reader_will_read(self):
        """공급자가 준 답의 상한은 읽는 쪽 상한(72,000)보다 커야 한다 — 그래야 너무 긴 답이 읽기 단계에서 '너무 길어요' 로 닫힌다. 다른 단언은 상수 이름으로 견주므로 값 자체는 여기서 못박는다."""
        self.assertEqual(P.MAX_ANSWER_TEXT, 200_000)
        self.assertGreater(P.MAX_ANSWER_TEXT, RP.MAX_ANSWER_CHARS)


class NothingHappensOnCreationTest(unittest.TestCase):
    """설계서 K-5 — 만들거나 가져오는 것만으로는 요청서를 준비하지도 공급자를 부르지도 않는다(단추를 눌렀을 때만)."""

    def test_creating_providers_builds_no_request_and_calls_no_check(self):
        with mock.patch.object(R, "build_request", side_effect=AssertionError("요청서를 만들었다")), mock.patch.object(R, "recheck", side_effect=AssertionError("점검을 불렀다")), \
                mock.patch.object(R, "assemble_prompt", side_effect=AssertionError("조립을 불렀다")), NothingMayHappen():
            for factory in (P.NullAssistant, P.AssistProvider, lambda: P.FakeAssistant("ok"), lambda: P.FakeAssistant("raise")):
                factory()
            P.Answer("글")
            P.Failure(P.FAIL_BUSY)

    def test_sending_a_built_request_does_not_rebuild_it(self):
        request = make_request()
        provider = CountingProvider(P.Answer("보완 글"))
        with mock.patch.object(R, "build_request", side_effect=AssertionError("다시 만들었다")):
            self.assertEqual(P.ask_once(provider, request), P.Answer("보완 글"))
        self.assertEqual(provider.calls, 1)


if __name__ == "__main__":
    unittest.main()
