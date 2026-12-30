"""AI 글 보완 직접 호출(Gemini) 공급자 시험 — AI-2b, 결정 D-1202.

진짜 `assist/` 요청서·`ServiceAssistProvider`·`QuotaGuard`·접속 틀(`net/`)을 가짜 전송기(`net_support.Harness`)와 임시 데이터 폴더·메모리 보관소로 돌린다.
진짜 구글·진짜 자격 증명 관리자·진짜 키는 쓰지 않는다(키 값은 조각으로 이어 붙인 가짜).
지키는 것:
  1) 스위치 `AI_ASK_DIRECT` 기본값은 꺼짐(False)이고 출하 표·열린 스위치 목록에 없다 — 꺼져 있으면 직접 호출 공급자를 만들지 않고(복사 길) 아무것도 부르지 않는다.
  2) 스위치를 켜면 `assist_provider()` 가 `GeminiAssistant` 를 붙이고(`available` 참), `보완하기` 한 번 = 바깥 호출 한 번이다
     (URL·POST·본문에 요청서 글·키 머리글 `x-goog-api-key` 한 곳, 재시도 0).
  3) 실패는 종류별로 다른 쉬운 말 한 줄로 안내한다 — 키 없음·인증 거절 / 한도 초과(429) / 바쁨(5xx·시간 초과) / 전송 차단(비밀 모양) / 인터넷 없음.
  4) API 키 값은 결과·메시지·`repr` 어디에도 나오지 않고, 보내기 전 비밀 점검(`request.recheck`)이 보내기 전에 막는다.
  5) 키가 없거나 스위치가 꺼져 있어도 요청서 복사 길(`prepare`·`recheck`·`read`)은 그대로다.
"""
import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import net_support as ns  # noqa: E402
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.assist import messages as M  # noqa: E402
from chanceblog_desktop.assist import provider as AP  # noqa: E402
from chanceblog_desktop.assist import request as R  # noqa: E402
from chanceblog_desktop.service import connections as cn  # noqa: E402
from chanceblog_desktop.service import gemini_assist as ga  # noqa: E402
from chanceblog_desktop.ui import adapters  # noqa: E402
from chanceblog_desktop.ui import assist_adapter as aa  # noqa: E402

KEY = "CANARY_" + "AI" + "_DIRECT_" + "01" + "Q" * 24           # 조각으로 이어 붙인 가짜 키(저장소에 키 모양 글 없음)
SECRET_IN_REQUEST = "AI" + "za" + "Xy" * 18                     # 요청서에 섞이면 보내기 전 점검에 걸리는 비밀 모양(조각으로 만든 가짜)
SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
HEADINGS = ("고르는 기준", "관리 방법")
URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"


def make_request(*, text=None):
    items = (R.Improvement(R.IMP_INTRO, metric="intro_keyword"), R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=1420, target_low=1880, target_high=2600, add=460, paragraph_max=300, headings=HEADINGS))
    info = R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불", "극세사"), sub_keywords=("보관", "세탁"), blog="네이버 블로그", audience="30대 직장인", tone="친근한 존댓말", post_type="정보형")
    built = R.build_request([info, R.Structure(HEADINGS), R.Improvements(items)])
    assert isinstance(built, R.Request), getattr(built, "problems", None)
    return dataclasses.replace(built, text=text) if text is not None else built


def handle_of(request):
    return aa.RequestHandle(request, 1, "auto", "naver", 40, None, HEADINGS)


def reply(text, *, tokens=321, finish="STOP", extra=None):
    body = {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}], "usageMetadata": {"totalTokenCount": tokens}}
    body.update(extra or {})
    return ns.http_response(200, headers=[("Content-Type", "application/json")], body=json.dumps(body, ensure_ascii=False).encode("utf-8"))


class CountingClient:
    """접속 틀 클라이언트를 감싸 부른 횟수만 센다 — 부를 때마다 `env.dials` 가 늘지 않는 자리(보내기 전 차단·거절)를 본다."""

    def __init__(self, inner):
        self.inner, self.calls = inner, []

    def request(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.inner.request(*args, **kwargs)


class World(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.clock = ss.Clock()
        self.ctx = ss.make_ctx(self.tmp.name, clock=self.clock)

    def gemini(self, *, key=KEY, ok=True):
        if key is None:
            return None
        entry = cn.add_entry(self.ctx, "ai_assist", name="제미나이", fields={"key": key}, provider="gemini").entry
        if ok:
            cn.mark_check(self.ctx, entry.entry_id, "ok")
        return entry

    def provider(self, client):
        assistant = ga.GeminiAssistant(data_dir=None, context_factory=lambda data_dir=None: self.ctx, client=client)
        return assistant, aa.ServiceAssistProvider(context_factory=lambda data_dir=None: self.ctx, assistant=assistant)

    def ledger(self):
        path = self.ctx.workspace.quota_path
        if not path.is_file():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = []
        for bucket in data.get("buckets", {}).values():
            rows.extend((bucket.get("audit") or {}).get("ledger", []))
        return rows


class SwitchTest(unittest.TestCase):
    def test_the_direct_call_switch_ships_off_and_is_registered_as_a_source_constant(self):
        self.assertIs(capabilities.AI_ASK_DIRECT, False)
        self.assertIs(capabilities.ai_ask_direct_enabled(), False)
        self.assertIn("AI_ASK_DIRECT", capabilities.SWITCH_NAMES)
        self.assertNotIn("AI_ASK_DIRECT", capabilities.open_switch_names())
        with mock.patch.object(capabilities, "AI_ASK_DIRECT", "yes"):
            self.assertIs(capabilities.ai_ask_direct_enabled(), False, "참 비슷한 값으로는 켜지지 않는다")
        with mock.patch.object(capabilities, "AI_ASK_DIRECT", True):
            self.assertIs(capabilities.ai_ask_direct_enabled(), True)
            self.assertIn("AI_ASK_DIRECT", capabilities.open_switch_names())

    def test_the_shipped_assist_provider_is_the_copy_path_and_the_switch_on_binds_the_gemini_assistant(self):
        setup = ss.make_ctx(tempfile.mkdtemp(prefix="gemini-direct-"))
        home = adapters.ServiceHomeProvider(context_factory=lambda data_dir=None: setup)
        shipped = home.assist_provider()
        self.assertIs(shipped.available, False)
        self.assertIs(type(shipped._assistant), AP.NullAssistant)
        with mock.patch.object(capabilities, "AI_ASK_DIRECT", True):
            paired = home.assist_provider()
        self.assertIs(paired.available, True)
        self.assertIs(type(paired._assistant), ga.GeminiAssistant)
        self.assertNotIn(KEY, repr(paired._assistant))

    def test_when_the_switch_is_off_the_assistant_returns_disabled_without_calling_anything(self):
        class Boom:
            calls = 0

            def request(self, *args, **kwargs):
                Boom.calls += 1
                raise AssertionError("스위치가 꺼져 있는데 접속했다")

        self.assertIs(capabilities.AI_ASK_DIRECT, False)
        assistant = ga.GeminiAssistant(context_factory=lambda data_dir=None: ss.make_ctx(tempfile.mkdtemp(prefix="gemini-off-")), client=Boom())
        outcome = assistant.ask(make_request())
        self.assertEqual((type(outcome), outcome.code), (ga.Refused, "disabled"))
        self.assertEqual(Boom.calls, 0)


class DirectCallTest(World):
    def test_switch_on_sends_the_request_once_and_reads_the_answer_through_the_existing_gate(self):
        self.gemini()
        request = make_request()
        answer = AP.FakeAssistant("ok").ask(request).text
        counting = CountingClient(None)
        with ns.Harness(self, reply(answer), switches=ns.USE_SWITCHES["ai_assist"]) as env, og.Tripwire() as wire:
            counting.inner = env.client
            assistant, provider = self.provider(counting)
            with mock.patch.object(capabilities, "AI_ASK_DIRECT", True):
                result = provider.ask({"request": handle_of(request)}, SAFE, NEVER)
        self.assertEqual(wire.calls, [], "진짜 바깥 호출이 일어났다")
        self.assertEqual(len(counting.calls), 1, "보완하기 한 번 = 접속 한 번(재시도 0)")
        args, kwargs = counting.calls[0]
        self.assertEqual((args[0], args[1], args[2]), ("ai_assist", "POST", URL))
        self.assertEqual(kwargs["bearer"], KEY)
        sent = bytes(env.last_socket.sent)
        self.assertIn(("x-goog-api-key: " + KEY).encode("ascii"), sent)
        self.assertNotIn(b"Authorization", sent)
        self.assertNotIn(KEY.encode("ascii"), URL.encode("ascii"))
        sent_body = json.loads(sent.split(b"\r\n\r\n", 1)[1].decode("utf-8"))
        self.assertEqual(sent_body["contents"][0]["parts"][0]["text"], request.text, "요청서 글이 본문에 그대로 실린다")
        self.assertIn("reading", result, result)
        self.assertTrue(result["reading"]["pieces"])
        rows = self.ledger()
        self.assertEqual([(row["ok"], row["status"], row["outcome"], row["retries"]) for row in rows], [(True, 200, "ok", 0)])
        dumped = json.dumps(result, ensure_ascii=False, default=str)
        self.assertNotIn(KEY, dumped)
        self.assertNotIn(KEY, repr(assistant))
        self.assertNotIn(KEY, repr(provider))

    def _failure(self, response=b"", *, key=KEY, setup_entry=True, dial_error=None, read_error=None, text=None):
        if setup_entry:
            self.gemini(key=key)
        request = make_request(text=text)
        counting = CountingClient(None)
        with ns.Harness(self, response, switches=ns.USE_SWITCHES["ai_assist"], dial_error=dial_error, read_error=read_error) as env, og.Tripwire() as wire:
            counting.inner = env.client
            assistant, provider = self.provider(counting)
            with mock.patch.object(capabilities, "AI_ASK_DIRECT", True):
                result = provider.ask({"request": handle_of(request)}, SAFE, NEVER)
        self.assertEqual(wire.calls, [])
        dumped = json.dumps(result, ensure_ascii=False, default=str)
        self.assertNotIn(KEY, dumped)
        self.assertNotIn(KEY, str(result))
        self.assertNotIn(KEY, repr(assistant))
        return result, counting, env

    def test_no_key_gives_the_key_missing_sentence_and_sends_nothing(self):
        result, counting, env = self._failure(setup_entry=False)
        message = result["message"]
        self.assertEqual(message["code"], M.NO_KEY)
        self.assertEqual(message["text"], M.message(M.NO_KEY).text)
        self.assertEqual((counting.calls, env.dials), ([], []))

    def test_a_rejected_key_gives_the_same_key_missing_sentence_without_showing_the_key(self):
        body = json.dumps({"error": {"status": "UNAUTHENTICATED", "message": "API key not valid"}}).encode("utf-8")
        result, counting, env = self._failure(ns.http_response(401, "Unauthorized", headers=[("Content-Type", "application/json")], body=body))
        self.assertEqual(result["message"]["code"], M.NO_KEY)
        self.assertEqual(result["message"]["text"], M.message(M.NO_KEY).text)
        self.assertEqual(len(counting.calls), 1)
        self.assertEqual([row["outcome"] for row in self.ledger()], ["auth_failed"])

    def test_429_gives_the_quota_sentence_distinct_from_busy(self):
        body = json.dumps({"error": {"status": "RESOURCE_EXHAUSTED"}}).encode("utf-8")
        response = ns.http_response(429, "Too Many Requests", headers=[("Retry-After", "30"), ("Content-Type", "application/json")], body=body)
        result, counting, env = self._failure(response)
        self.assertEqual(result["message"]["code"], M.QUOTA_EXHAUSTED)
        self.assertEqual(result["message"]["text"], M.message(M.QUOTA_EXHAUSTED).text)
        self.assertNotEqual(result["message"]["text"], M.message(M.BUSY).text)
        self.assertEqual(len(counting.calls), 1, "429 도 스스로 다시 보내지 않는다")
        self.assertEqual([row["outcome"] for row in self.ledger()], ["rate_limited"])

    def test_5xx_gives_the_busy_sentence(self):
        result, counting, env = self._failure(ns.http_response(503, "Service Unavailable", body=b"{}"))
        self.assertEqual(result["message"]["code"], M.BUSY)
        self.assertEqual(result["message"]["text"], M.message(M.BUSY).text)
        self.assertEqual(len(counting.calls), 1)
        self.assertEqual([row["outcome"] for row in self.ledger()], ["transient_error"])

    def test_a_timeout_gives_the_busy_sentence(self):
        result, counting, env = self._failure(b"", read_error=TimeoutError("x"))
        self.assertEqual(result["message"]["code"], M.BUSY)
        self.assertEqual(result["message"]["text"], M.message(M.BUSY).text)
        self.assertEqual([row["outcome"] for row in self.ledger()], ["timeout"])

    def test_no_internet_gives_the_offline_sentence(self):
        result, counting, env = self._failure(dial_error=OSError("no route"))
        self.assertEqual(result["message"]["code"], M.OFFLINE)
        self.assertEqual(result["message"]["text"], M.message(M.OFFLINE).text)
        self.assertEqual([row["outcome"] for row in self.ledger()], ["transient_error"])

    def test_a_secret_shaped_request_is_blocked_before_sending_with_the_distinct_send_blocked_sentence(self):
        self.gemini()
        original = make_request()
        tampered = dataclasses.replace(original, text=original.text + "\n" + SECRET_IN_REQUEST)
        counting = CountingClient(None)
        with ns.Harness(self, reply("x"), switches=ns.USE_SWITCHES["ai_assist"]) as env, og.Tripwire() as wire:
            counting.inner = env.client
            assistant, provider = self.provider(counting)
            with mock.patch.object(capabilities, "AI_ASK_DIRECT", True):
                result = provider.ask({"request": handle_of(tampered)}, SAFE, NEVER)
        self.assertEqual(wire.calls, [])
        self.assertEqual((counting.calls, env.dials), ([], []), "비밀 모양 글이 든 요청서는 보내지 않는다")
        message = result["message"]
        self.assertEqual(message["code"], M.SEND_BLOCKED)
        self.assertEqual(message["text"], M.message(M.SEND_BLOCKED, n=1).text)
        self.assertNotEqual(message["text"], M.message(M.NO_KEY).text)
        self.assertEqual(self.ledger(), [], "보내지 않은 부탁은 한도에도 세지 않는다")
        self.assertNotIn(SECRET_IN_REQUEST, json.dumps(result, ensure_ascii=False, default=str))
        self.assertNotIn(KEY, json.dumps(result, ensure_ascii=False, default=str))

    def test_the_copy_path_still_prepares_and_rechecks_the_request_with_the_switch_off(self):
        self.assertIs(capabilities.AI_ASK_DIRECT, False)
        # 직접 호출 스위치가 꺼진 기본 판의 짝: NullAssistant → available 거짓, 그래도 복사 길(재점검·답 읽기)은 그대로 돈다
        setup = ss.make_ctx(self.tmp.name, clock=self.clock)
        home = adapters.ServiceHomeProvider(context_factory=lambda data_dir=None: setup)
        shipped = home.assist_provider()
        self.assertIs(shipped.available, False)
        request = make_request()
        handle = handle_of(request)
        self.assertEqual(shipped.recheck({"request": handle}, SAFE, NEVER), {"ok": True, "text": request.text})
        answer = AP.FakeAssistant("ok").ask(request).text
        reading = shipped.read({"request": handle, "text": answer}, SAFE, NEVER)
        self.assertIn("reading", reading)
        self.assertTrue(reading["reading"]["pieces"])


if __name__ == "__main__":
    unittest.main()
