"""연결 시험 실제 함수(결정 D-1179) — 가짜 접속 클라이언트로만 시험한다(네트워크·실제 키 없음)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import net_support as ns  # noqa: E402

from chanceblog_desktop import capabilities
from chanceblog_desktop.net.endpoints import AI_ASSIST_MODELS, ENDPOINTS, table_problems
from chanceblog_desktop.service import connection_tests, connections


class FakeResponse:
    def __init__(self, status, body=None):
        self.status = status
        self.headers = {}
        self._body = body if body is not None else {}

    def json(self):
        return self._body


class FakeNet:
    def __init__(self, status=200, body=None):
        self.status = status
        self.body = body
        self.calls = []

    def request(self, use, method, url, *, body=None, bearer=None, key_id=None, **_kw):
        self.calls.append({"use": use, "method": method, "url": url, "body": body, "bearer": bearer, "key_id": key_id})
        if use == "telegram":
            payload = {"ok": self.status == 200, "result": {"id": 1, "is_bot": True}}
            return FakeResponse(self.status, payload)
        return FakeResponse(self.status, self.body)


def spec(key):
    return connections.PURPOSES[key]


class ConnectionTestTest(unittest.TestCase):
    def test_switches_open_and_implemented(self):
        self.assertTrue(capabilities.net_telegram_enabled())
        self.assertTrue(capabilities.net_ai_assist_enabled())
        self.assertTrue(capabilities.net_naver_apihub_enabled())
        for key in ("telegram", "ai_assist", "naver_apihub"):
            self.assertTrue(connections.is_implemented(spec(key)), key)
        self.assertFalse(connections.is_implemented(spec("blogger")))

    def test_endpoint_table_valid(self):
        self.assertEqual(table_problems(), [])
        self.assertIn("naver_apihub", ENDPOINTS)
        paths = [route.shown for route in ENDPOINTS["telegram"].routes]
        self.assertIn("/bot<토큰>/getMe", paths)

    def test_telegram_get_me(self):
        net = FakeNet(200)
        found = connection_tests.test_connection(spec("telegram"), None, {"bot_token": "123456789:" + "A" * 35}, net=net)
        self.assertEqual(found.outcome, "ok")
        self.assertEqual(len(net.calls), 1)
        self.assertTrue(net.calls[0]["url"].endswith("/getMe"))

    def test_telegram_auth_failed(self):
        net = FakeNet(401)
        found = connection_tests.test_connection(spec("telegram"), None, {"bot_token": "123456789:" + "A" * 35}, net=net)
        self.assertEqual(found.outcome, "auth_failed")

    def test_telegram_ok_false_on_200_is_not_success(self):
        class OkFalseNet(FakeNet):
            def request(self, use, method, url, **kw):
                self.calls.append({"use": use, "url": url})
                return FakeResponse(200, {"ok": False, "result": {}})
        found = connection_tests.test_connection(
            spec("telegram"), None, {"bot_token": "123456789:" + "A" * 35}, net=OkFalseNet())
        self.assertEqual(found.outcome, "error")

    def test_gemini_minimal_call_sends_no_user_text(self):
        net = FakeNet(200, {"candidates": []})
        found = connection_tests.test_connection(spec("ai_assist"), None, {"key": "fake-key-value-123456"}, net=net)
        self.assertEqual(found.outcome, "ok")
        body = json.loads(net.calls[0]["body"].decode("utf-8"))
        self.assertEqual(body["generationConfig"]["maxOutputTokens"], 1)
        self.assertIn(connection_tests.GEMINI_TEST_TEXT, json.dumps(body, ensure_ascii=False))

    def test_gemini_uses_new_project_model_and_safe_error_detail(self):
        net = FakeNet(404, {"error": {"code": 404, "message": "secret-looking detail must not show", "status": "NOT_FOUND"}})
        found = connection_tests.test_connection(spec("ai_assist"), None, {"key": "fake-key-value-123456"}, net=net)
        self.assertEqual(found.outcome, "error")
        self.assertEqual(found.detail, "HTTP 404 · NOT_FOUND")
        self.assertNotIn("secret-looking", repr(found))
        self.assertIn(connection_tests.GEMINI_TEST_MODEL, AI_ASSIST_MODELS)
        self.assertIn("/models/gemini-3.5-flash-lite:generateContent", net.calls[0]["url"])
        body = json.loads(net.calls[0]["body"].decode("utf-8"))
        self.assertEqual(body["contents"][0]["role"], "user")

    def test_gemini_rate_limited(self):
        net = FakeNet(429)
        found = connection_tests.test_connection(spec("ai_assist"), None, {"key": "fake-key-value-123456"}, net=net)
        self.assertEqual(found.outcome, "rate_limited")

    def test_naver_minimal_call_discards_body(self):
        net = FakeNet(200, {"results": [{"title": "연결시험", "data": [{"period": "2026-11-01", "ratio": 100.0}]}]})
        found = connection_tests.test_connection(
            spec("naver_apihub"), None, {"client_id": "fakeclientid1", "client_secret": "fake-secret-value"}, net=net)
        self.assertEqual(found.outcome, "ok")
        call = net.calls[0]
        self.assertEqual(call["key_id"], "fakeclientid1")
        self.assertEqual(call["bearer"], "fake-secret-value")
        body = json.loads(call["body"].decode("utf-8"))
        self.assertEqual(len(body["keywordGroups"]), 1)
        self.assertNotIn("ratio", repr(found))

    def test_naver_bad_shape_is_error(self):
        net = FakeNet(200, {"unexpected": True})
        found = connection_tests.test_connection(
            spec("naver_apihub"), None, {"client_id": "fakeclientid1", "client_secret": "fake-secret-value"}, net=net)
        self.assertEqual(found.outcome, "error")

    def test_naver_real_client_sends_both_key_headers(self):
        # 가짜 접속이 아니라 실제 NetClient 경로 — 머리글 둘이 다 나가는지 못박는다(독립 검증 차단 수정)
        body = json.dumps({"results": []}).encode("utf-8")
        env = ns.Harness(self, ns.http_response(200, headers=[("Content-Type", "application/json")], body=body),
                         switches=ns.USE_SWITCHES["naver_apihub"])
        with env:
            found = connection_tests.test_connection(
                spec("naver_apihub"), None,
                {"client_id": "fakeclientid1", "client_secret": "fake-secret-value"}, net=env.client)
        self.assertEqual(found.outcome, "ok")
        sent = bytes(env.last_socket.sent)
        self.assertIn(b"x-ncp-apigw-api-key-id: fakeclientid1\r\n", sent)
        self.assertIn(b"x-ncp-apigw-api-key: fake-secret-value\r\n", sent)

    def test_unknown_purpose_does_not_call(self):
        net = FakeNet(200)
        found = connection_tests.test_connection(spec("image_provider"), None, {"access_key": "x" * 20}, net=net)
        self.assertEqual(found.outcome, "error")
        self.assertEqual(net.calls, [])


if __name__ == "__main__":
    unittest.main()
