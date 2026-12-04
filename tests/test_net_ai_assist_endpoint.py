"""AI 보조 접속 길(`ai_assist`, AI-2a·결정 D-1110) 시험 — 가짜 전송기(소켓 모양, 소켓은 한 번도 열리지 않는다)로 새 용도의 표·요청 바이트·크기·시간·이동·재시도·쿨다운·스위치·키 새기를 못박는다.

지키는 것:
  A) 표: 호스트 한 곳·길 하나(POST `/v1beta/models/<표에 든 모델>:generateContent`)·키 머리글 `x-goog-api-key` 하나·본문 64 KiB·답 256 KiB·총 90초·이동 0·기본 `uncounted_statuses` 가 손으로 적은 값과 같다.
     모델 이름 표는 공식 문서(읽은 날 2026-12-03)의 무료 단계 글 생성 모델 가운데 안정 표시가 있는 넷과 표시는 없지만 무료·미리보기 아님·폐기 아님인 `gemini-2.5-flash-lite`, 다섯뿐이다(D-1110).
  B) 요청 바이트: 모델마다 머리글 순서·값·본문까지 손으로 적은 바이트와 같고, 키는 `x-goog-api-key` 한 곳에만 나간다(`Authorization`·주소·본문에는 없다). 키가 없으면 키 머리글도 없다.
  C) 접속 전 거절: 표에 없는 모델·방법·길·질의(`?key=`)·호스트·키 모양·본문 크기·읽기 상한·압축 요청은 소켓을 열기 **전에** 프로그램 오류로 끝난다(접속 0·기록 0).
  D) 크기·시간·이동: 본문·답은 정확히 한도까지 되고 한 바이트 넘으면 거절, 총 시간은 90초(30초가 아니다), POST 는 어떤 이동도 따라가지 않으며 키를 두 번 보내지 않는다.
  E) 재시도 0·쿨다운: 접속 틀은 어떤 실패에도 스스로 다시 보내지 않는다(호출 횟수 단언). 429·400·422 는 연속 실패에 세지 않고 5xx 3번이면 쉬며 쉬는 동안 접속하지 않는다. `Retry-After` 정수 초만 읽는다.
  F) 스위치: `NET_AI_ASSIST` 가 꺼져 있으면(다른 스위치가 모두 켜져 있어도) 어떤 연결 함수도 부르지 않고 `NETWORK_DISABLED` 다. 이 스위치 하나만으로 열리고 `EXTERNAL_WRITE` 는 요구하지 않는다.
  G) 새기: 키(카나리)가 오류 문장·세부·'진단 정보 복사' 글·진단 기록·접속 기록·응답 객체·요청 계획 글에 없다 — 서버가 키를 되돌려 보내거나 예외 문장에 키를 실어도 마찬가지다.
네트워크 없이 돈다(`Tripwire` 가 바깥 호출을 막는 안에서 돈다).
"""
import dataclasses
import sys
import traceback
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import net_support as ns  # noqa: E402
import outgoing_support as og  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.net import client, endpoints, errors, usage  # noqa: E402
from chanceblog_desktop.ui.core import diagnostics  # noqa: E402

HOST = "generativelanguage.googleapis.com"                                              # 손으로 적은 값 — 코드의 상수와 따로
MODELS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite")      # 공식 문서(가격·모델 쪽, 읽은 날 2026-12-03)의 무료 단계 글 생성 모델 — 안정 표시가 있는 넷과 표시는 없지만 무료·미리보기 아님·폐기 아님인 gemini-2.5-flash-lite(D-1110)
KIB = 1024
KEY = "CANARY_" + "AI" + "_KEY_" + "01" + "Z" * 24                                       # 조립한 가짜 키 — 토큰 모양(영문·숫자·밑줄)이고 저장소에는 키 모양 글이 없다
SW = ns.USE_SWITCHES["ai_assist"]
JSON = [("Content-Type", "application/json")]
BODY = b'{"contents": [{"parts": [{"text": "hello"}]}]}'
OK = ns.http_response(200, headers=JSON, body=b'{"candidates": []}')


def url(model="gemini-3.6-flash"):
    return f"https://{HOST}/v1beta/models/{model}:generateContent"


def run(test, response=OK, *, model="gemini-3.6-flash", body=BODY, bearer=KEY, harness=None, **kwargs):
    """가짜 전송기로 요청 하나 — (환경, 응답). 접속 차단 장치 안에서 돈다(소켓이 한 번이라도 열리면 빨개진다)."""
    env = harness or ns.Harness(test, response, switches=SW)
    with env, og.Tripwire() as wire:
        result = env.client.request("ai_assist", "POST", url(model), body=body, bearer=bearer, **kwargs)
    test.assertEqual(wire.calls, [], "진짜 바깥 호출이 일어났다")
    return env, result


def raised(test, response=OK, *, model="gemini-3.6-flash", target=None, method="POST", body=BODY, bearer=KEY, harness=None, **kwargs):
    """요청이 `NetError` 로 끝나야 하는 경우 — (환경, 오류)."""
    env = harness or ns.Harness(test, response, switches=SW)
    with env, og.Tripwire() as wire:
        with test.assertRaises(errors.NetError) as caught:
            env.client.request("ai_assist", method, url(model) if target is None else target, body=body, bearer=bearer, **kwargs)
    test.assertEqual(wire.calls, [])
    return env, caught.exception


def refused_before_connecting(test, detail, **kwargs):
    """접속하기 전에 프로그램 오류(`UNEXPECTED_ERROR`, 세부 `ai_assist:<이름>`)로 끝나야 한다 — 접속 0·접속 기록 0."""
    env, error = raised(test, **kwargs)
    test.assertEqual((error.code, error.detail, env.dials, env.usage.records()), ("UNEXPECTED_ERROR", detail, [], ()), kwargs.get("target") or kwargs)
    return error


class TableTest(unittest.TestCase):
    def test_the_row_is_exactly_the_pinned_one(self):
        row = endpoints.ENDPOINTS["ai_assist"]
        self.assertEqual((row.use, row.host, row.accept, row.max_response, row.label, row.max_redirects, row.redirect_hosts, row.send_version, row.cache_control, row.accept_encodings),
                         ("ai_assist", HOST, "application/json", 256 * KIB, "AI 보조", 0, (), True, "", ("identity",)))
        self.assertEqual((row.total_timeout, row.download_timeout, row.max_download, row.keep_headers, row.uncounted_statuses), (90.0, 0.0, 0, (), (400, 422, 429)))
        self.assertEqual(len(row.routes), 1)
        route = row.routes[0]
        self.assertEqual((route.method, route.shown, route.query, route.bearer, route.content_type, route.max_body, route.download, route.key_header),
                         ("POST", "/v1beta/models/<모델>:generateContent", (), True, "application/json; charset=UTF-8", 64 * KIB, False, "x-goog-api-key"))
        self.assertEqual(endpoints.KEY_HEADER_NAMES, ("x-goog-api-key",))
        self.assertEqual((endpoints.AI_ASSIST_HOST, endpoints.MAX_AI_REQUEST, endpoints.MAX_AI_RESPONSE, endpoints.AI_ASSIST_TIMEOUT), (HOST, 65536, 262144, 90.0))
        self.assertEqual(endpoints.TOTAL_TIMEOUT, 30.0, "다른 용도의 기본 총 시간은 그대로 30초다(AI 보조만 90초)")

    def test_the_model_table_is_the_five_models_of_the_docs_read_on_2026_12_03(self):
        """모델 이름 표 — 무료 단계에서 글을 만드는 안정 모델만(미리보기·별칭·안정 표시가 없는 모델·무료가 아닌 모델은 뺐다). 표가 낡으면 거절되는 쪽(안전한 쪽)으로 어긋난다."""
        self.assertEqual(endpoints.AI_ASSIST_MODELS, MODELS)
        route = endpoints.ENDPOINTS["ai_assist"].routes[0]
        for model in MODELS:
            self.assertTrue(route.matches(f"/v1beta/models/{model}:generateContent"), model)
        for left_out in ("gemini-3-flash-preview", "gemini-4-hydrogen", "gemini-flash-latest", "gemini-pro-latest", "gemini-3.8-flash-preview"):
            self.assertNotIn(left_out, endpoints.AI_ASSIST_MODELS)
            self.assertFalse(route.matches(f"/v1beta/models/{left_out}:generateContent"), left_out)

    def test_the_table_passes_its_own_rules_and_the_key_header_rule_is_enforced(self):
        self.assertEqual(endpoints.table_problems(), [])
        base = endpoints.ENDPOINTS["ai_assist"]
        route = base.routes[0]
        for label, changes in (("허용 목록 밖 이름", {"key_header": "authorization"}), ("대문자 이름", {"key_header": "X-Goog-Api-Key"}), ("다른 이름", {"key_header": "x-api-key"}),
                               ("토큰을 안 붙이는 길", {"bearer": False})):
            with self.subTest(label=label):
                table = {"ai_assist": dataclasses.replace(base, routes=(dataclasses.replace(route, **changes),))}
                self.assertNotEqual(endpoints.table_problems(table), [])
        other = endpoints.ENDPOINTS["blogger_read"]
        table = {"blogger_read": dataclasses.replace(other, routes=(dataclasses.replace(other.routes[0], key_header="x-goog-api-key"),) + other.routes[1:])}
        self.assertNotEqual(endpoints.table_problems(table), [], "허용 목록의 이름이어도 AI 보조 호스트 밖의 길에는 쓸 수 없다")

    def test_the_route_matches_only_the_five_generate_content_paths(self):
        route = endpoints.ENDPOINTS["ai_assist"].routes[0]
        for model in ("gemini-9.9-flash", "gemini-3.8-flash-preview", "GEMINI-3.8-FLASH", "gemini-3.8-flash2", "xgemini-3.8-flash", "gemini-3.8-flas", "models/gemini-3.8-flash", "gemini-3.8-flash/../gemini-3.6-flash",
                      "gemini-3.8-flash%3AgenerateContent", "", "gemini-3.8-flash:generateContent"):
            self.assertFalse(route.matches(f"/v1beta/models/{model}:generateContent"), model)
        for path in ("/v1beta/models/gemini-3.6-flash:streamGenerateContent", "/v1beta/models/gemini-3.6-flash:countTokens", "/v1beta/models/gemini-3.6-flash:embedContent", "/v1beta/models/gemini-3.6-flash:generateContent/",
                     "/v1beta/models/gemini-3.6-flash:generateContent/../x", "/v1/models/gemini-3.6-flash:generateContent", "/v1beta/models/gemini-3.6-flash", "/v1beta/tunedModels/x:generateContent",
                     "/v1beta/files", "/upload/v1beta/files", "/v1beta/models", "/", ""):
            self.assertFalse(route.matches(path), path)


class RequestBytesTest(unittest.TestCase):
    def expected(self, model, body, key=KEY):
        head = (f"POST /v1beta/models/{model}:generateContent HTTP/1.1\r\nHost: {HOST}\r\nUser-Agent: ChanceBlogDesktop/{ns.VERSION}\r\nAccept: application/json\r\nAccept-Encoding: identity\r\n"
                f"Connection: close\r\nContent-Type: application/json; charset=UTF-8\r\nContent-Length: {len(body)}\r\n" + (f"x-goog-api-key: {key}\r\n" if key else "") + "\r\n")
        return head.encode("ascii") + body

    def test_each_model_goes_out_in_exactly_the_pinned_bytes_with_the_key_in_the_key_header_only(self):
        for model in MODELS:
            with self.subTest(model=model):
                env, response = run(self, model=model)
                sent = bytes(env.last_socket.sent)
                self.assertEqual(sent, self.expected(model, BODY))
                self.assertEqual((response.status, response.use, response.host, [host for host, _address in env.dials]), (200, "ai_assist", HOST, [HOST]))
                for forbidden in (b"Authorization", b"Bearer", b"?key="):
                    self.assertNotIn(forbidden, sent)
                self.assertEqual(sent.count(KEY.encode("ascii")), 1, "키는 키 머리글 한 곳에만 나온다")

    def test_without_a_key_no_key_header_goes_out_and_nothing_stands_in_for_it(self):
        """이 층은 키가 없는 요청을 막지 않는다(막는 것은 한도 틀의 `no_key` 거절이다) — 다만 키가 없으면 빈 키 머리글이나 `Authorization` 이 대신 나가지 않는다."""
        for empty in (None, ""):
            with self.subTest(bearer=repr(empty)):
                env, _response = run(self, bearer=empty)
                self.assertEqual(bytes(env.last_socket.sent), self.expected("gemini-3.6-flash", BODY, key=""))

    def test_the_longest_allowed_key_and_the_documented_token_characters_go_out_unchanged(self):
        for key in ("a" * 4096, "AbC-_.~+/=09zZ"):
            with self.subTest(length=len(key)):
                env, _response = run(self, bearer=key)
                self.assertEqual(bytes(env.last_socket.sent), self.expected("gemini-3.6-flash", BODY, key=key))

    def test_the_user_agent_carries_only_the_product_name_and_the_version(self):
        env, _response = run(self)
        head = bytes(env.last_socket.sent).split(b"\r\n\r\n")[0].decode("ascii")
        self.assertIn(f"\r\nUser-Agent: ChanceBlogDesktop/{ns.VERSION}\r\n", head)


class RefusedBeforeConnectingTest(unittest.TestCase):
    def test_a_model_outside_the_table_is_refused_before_any_connection(self):
        for model in ("gemini-9.9-flash", "gemini-3.8-flash-preview", "gemini-3-flash-preview", "gemini-4-hydrogen", "gemini-flash-latest", "GEMINI-3.8-FLASH", "gemini-3.8-flash2",
                      "xgemini-3.8-flash", "gemini-3.8-flas", "models/gemini-3.8-flash", "gemini-3.8-flash/../gemini-3.6-flash", "gemini-3.8-flash%3AgenerateContent", ""):
            with self.subTest(model=model):
                refused_before_connecting(self, "ai_assist:route", model=model)

    def test_another_method_or_path_is_refused_before_any_connection(self):
        base = f"https://{HOST}"
        for label, target, method in (("스트리밍", base + "/v1beta/models/gemini-3.6-flash:streamGenerateContent", "POST"), ("토큰 세기", base + "/v1beta/models/gemini-3.6-flash:countTokens", "POST"),
                                      ("끝에 빗금", base + "/v1beta/models/gemini-3.6-flash:generateContent/", "POST"), ("다른 판", base + "/v1/models/gemini-3.6-flash:generateContent", "POST"),
                                      ("파일", base + "/v1beta/files", "POST"), ("GET", url(), "GET"), ("PUT", url(), "PUT"), ("DELETE", url(), "DELETE")):
            with self.subTest(label=label):
                refused_before_connecting(self, "ai_assist:route", target=target, method=method)

    def test_a_query_with_the_key_or_anything_else_is_refused_before_any_connection(self):
        for label, target in (("키를 주소에", url() + "?key=" + KEY), ("스트림 질의", url() + "?alt=sse"), ("빈 값 질의", url() + "?key="), ("질의 둘", url() + "?a=1&b=2")):
            with self.subTest(label=label):
                refused_before_connecting(self, "ai_assist:query", target=target)

    def test_another_host_scheme_port_userinfo_or_fragment_is_refused_before_any_connection(self):
        path = "/v1beta/models/gemini-3.6-flash:generateContent"
        for label, target in (("평문", f"http://{HOST}{path}"), ("다른 호스트", f"https://www.googleapis.com{path}"), ("포트", f"https://{HOST}:443{path}"), ("사용자 정보", f"https://user@{HOST}{path}"),
                              ("끝의 점", f"https://{HOST}.{path}"), ("닮은 이름", f"https://{HOST}.evil.example.test{path}"), ("숫자 주소", f"https://142.250.1.1{path}"), ("조각", url() + "#frag")):
            with self.subTest(label=label):
                refused_before_connecting(self, "ai_assist:host", target=target)
        for label, target in (("공백", f"https://{HOST}/v1beta/models/gemini 3.6:generateContent"), ("한글", f"https://{HOST}/v1beta/models/한글:generateContent"), ("빈 글", "")):
            with self.subTest(label=label):
                refused_before_connecting(self, "ai_assist:url", target=target)

    def test_a_key_that_is_not_a_plain_token_shape_is_refused_before_any_connection(self):
        for label, bad in (("공백", "a b"), ("줄바꿈 끼우기", "abc\r\nX-Evil: 1"), ("끝 줄바꿈", "abc\n"), ("탭", "a\tb"), ("한글", "한글키"), ("콜론", "ab:cd"), ("쉼표", "a,b"), ("세미콜론", "a;b"),
                           ("퍼센트", "a%b"), ("따옴표", "'a'"), ("4097자", "a" * 4097), ("바이트", b"abc"), ("숫자", 12345), ("목록", ["a"])):
            with self.subTest(label=label):
                error = refused_before_connecting(self, "ai_assist:bearer", bearer=bad)
                self.assertNotIn("abc", repr(error) + str(error), "오류 문장에 입력한 키 조각이 없다")

    def test_the_key_header_name_is_checked_against_the_allow_list_when_the_request_is_planned(self):
        base = endpoints.ENDPOINTS["ai_assist"]
        for name in ("authorization", "X-Goog-Api-Key", "x-api-key", "cookie"):
            with self.subTest(name=name):
                table = dict(endpoints.ENDPOINTS, ai_assist=dataclasses.replace(base, routes=(dataclasses.replace(base.routes[0], key_header=name),)))
                with mock.patch.object(client, "ENDPOINTS", table):
                    refused_before_connecting(self, "ai_assist:bearer")

    def test_the_body_must_be_bytes_no_larger_than_64_kib_and_must_exist(self):
        env, _response = run(self, body=b"x" * (64 * KIB))
        self.assertIn(f"Content-Length: {64 * KIB}\r\n".encode("ascii"), bytes(env.last_socket.sent))
        self.assertEqual(len(bytes(env.last_socket.sent).split(b"\r\n\r\n", 1)[1]), 64 * KIB)
        for label, body in (("한 바이트 넘음", b"x" * (64 * KIB + 1)), ("본문 없음", None), ("글자", '{"a": 1}'), ("목록", [1])):
            with self.subTest(label=label):
                refused_before_connecting(self, "ai_assist:body", body=body)

    def test_the_read_limit_a_caller_may_ask_for_is_exactly_the_table_maximum_and_compression_is_never_asked(self):
        env, response = run(self, ns.http_response(200, body=b"ok"), limit=256 * KIB)
        self.assertEqual(response.body, b"ok")
        for limit in (256 * KIB + 1, -1, True, 1.5, "10"):
            with self.subTest(limit=limit):
                refused_before_connecting(self, "ai_assist:limit", limit=limit)
        for encoding in ("gzip", "deflate", "br", "identity, gzip", ""):
            with self.subTest(encoding=encoding):
                refused_before_connecting(self, "ai_assist:encoding", accept_encoding=encoding)

    def test_the_use_name_must_be_exact(self):
        env = ns.Harness(self, OK, switches=SW)
        with env, og.Tripwire() as wire, self.assertRaises(AppError) as caught:
            env.client.request("ai_assist ", "POST", url(), body=BODY, bearer=KEY)
        self.assertEqual((caught.exception.code, env.dials, wire.calls), ("NETWORK_DISABLED", [], []))


class LimitsTest(unittest.TestCase):
    def test_the_answer_limit_is_exactly_256_kib_by_declared_length_and_by_stream(self):
        limit = 256 * KIB
        env, response = run(self, ns.http_response(200, headers=JSON, body=b"x" * limit))
        self.assertEqual(len(response.body), limit)
        env, response = run(self, ns.http_response(200, headers=JSON, chunked=True, body=b"y" * limit))
        self.assertEqual(len(response.body), limit)
        for label, reply in (("선언된 길이", ns.http_response(200, headers=JSON, body=b"x" * (limit + 1))), ("길이 없이 닫기", ns.http_response(200, headers=JSON, length=False, body=b"x" * (limit + 1))),
                             ("덩어리", ns.http_response(200, headers=JSON, chunked=True, body=b"x" * (limit + 1))),
                             ("거짓 길이", ns.http_response(200, headers=JSON + [("Content-Length", "99999999999")], length=False, body=b""))):
            with self.subTest(label=label):
                env, error = raised(self, reply)
                self.assertEqual((error.code, error.outcome_unknown, len(env.dials)), ("NET_RESPONSE_INVALID", True, 1))
                self.assertIn(errors.REASON_TOO_LARGE, error.rendered().message)
                self.assertNotIn(KEY, repr(error) + error.rendered().message)

    def test_a_short_answer_and_two_lengths_and_a_compressed_answer_are_refused(self):
        env, error = raised(self, b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nabc")
        self.assertEqual((error.code, error.outcome_unknown), ("NET_RESPONSE_INVALID", True))
        self.assertIn(errors.REASON_LENGTH, error.rendered().message)
        env, error = raised(self, b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\nContent-Length: 3\r\n\r\nabc")
        self.assertEqual(error.code, "NET_RESPONSE_INVALID")
        env, error = raised(self, ns.http_response(200, headers=JSON + [("Content-Encoding", "gzip")], body=b"\x1f\x8b\x08"))
        self.assertEqual(error.code, "NET_RESPONSE_INVALID")
        self.assertIn(errors.REASON_ENCODING, error.rendered().message)

    def test_the_total_time_is_90_seconds_and_not_30(self):
        """느린 서버가 한 번에 10초씩 나누어 보내 합쳐서 30초를 넘겨도(다른 용도라면 끊겼을 시간) 90초 안이면 끝까지 받는다. 90초를 넘기면 정확히 90초 안에서 끊는다."""
        clock = ns.FakeClock()
        reply = ns.http_response(200, headers=JSON, body=b"x" * 400)
        env = ns.Harness(self, reply, clock=clock, delay=10.0, chunk=100, switches=SW)
        env, response = run(self, harness=env)
        elapsed = clock.now - 1000.0
        self.assertEqual(len(response.body), 400)
        self.assertGreater(elapsed, 30.0)
        self.assertLessEqual(elapsed, 90.0)
        clock = ns.FakeClock()
        env = ns.Harness(self, ns.http_response(200, headers=JSON, body=b"x" * 4000), clock=clock, delay=10.0, chunk=10, switches=SW)
        env, error = raised(self, harness=env)
        self.assertEqual((error.code, error.outcome_unknown), ("NETWORK_TIMEOUT", True))
        self.assertLessEqual(clock.now - 1000.0, 90.0 + 0.001, "총 시간을 넘겨서까지 읽었다")
        self.assertGreaterEqual(clock.now - 1000.0, 90.0 - 10.001)
        self.assertEqual(env.usage.records()[0].error, "NETWORK_TIMEOUT")

    def test_one_slow_read_beyond_the_socket_limit_is_a_timeout(self):
        clock = ns.FakeClock()
        env = ns.Harness(self, OK, clock=clock, delay=16.0, switches=SW)
        env, error = raised(self, harness=env)
        self.assertEqual(error.code, "NETWORK_TIMEOUT")
        self.assertEqual(env.last_socket.timeouts[0], endpoints.IO_TIMEOUT)


class RedirectTest(unittest.TestCase):
    def test_a_redirect_on_the_post_is_refused_with_one_connection_and_the_key_is_never_sent_twice(self):
        """POST 는 이동을 따라가지 않는다(표의 이동 0 + 쓰기 규칙 이중) — 같은 호스트의 올바른 길·다른 호스트·평문·상대 주소 모두 둘째 연결이 0 이고 키는 한 번만 나간다."""
        locations = (url("gemini-3.8-flash"), "/v1beta/models/gemini-3.6-flash:generateContent", "https://evil.example.test/x?k=" + KEY, f"http://{HOST}/x", "//evil.example.test/x")
        for status in (301, 302, 303, 307, 308):
            for location in locations:
                with self.subTest(status=status, location=location[:40]):
                    first = ns.FakeSocket(ns.http_response(status, "Moved", headers=[("Location", location)]))
                    second = ns.FakeSocket(OK)
                    env = ns.Harness(self, sockets=[first, second], switches=SW)
                    env, error = raised(self, harness=env)
                    self.assertEqual((error.code, len(env.dials), bytes(second.sent)), ("NET_RESPONSE_INVALID", 1, b""))
                    self.assertIn(errors.REASON_REDIRECT, error.rendered().message)
                    self.assertEqual(bytes(first.sent).count(KEY.encode("ascii")), 1)
                    self.assertNotIn("evil.example.test", repr(error) + error.rendered().message, "서버가 알려 준 주소는 오류 글에 없다")

    def test_a_post_is_never_sent_again_even_if_the_table_allowed_redirects(self):
        """겹겹의 장치 가운데 'POST 는 이동을 따라가지 않는다' 한 겹만 따로 못박는다 — 표가 이동을 허용하도록(이동 2번) 바뀌고 같은 길에 GET 길까지 생겨도(그러면 길이 없어서 거절되는 셋째 겹도 사라진다)
        POST 는 어떤 이동도 따라가지 않고 둘째 연결·둘째 키 전송이 없다. 첫째 겹(표의 이동 0)과 셋째 겹(GET 길이 표에 없음)은 `TableTest` 의 '길은 POST 하나·이동 0' 이 못박는다."""
        base = endpoints.ENDPOINTS["ai_assist"]
        post = base.routes[0]
        routes = (post, dataclasses.replace(post, method="GET", content_type="", max_body=0))
        table = dict(endpoints.ENDPOINTS, ai_assist=dataclasses.replace(base, max_redirects=2, routes=routes))
        for status in (301, 302, 303, 307, 308):
            with self.subTest(status=status):
                first = ns.FakeSocket(ns.http_response(status, "Moved", headers=[("Location", url("gemini-3.8-flash"))]))
                second = ns.FakeSocket(OK)
                env = ns.Harness(self, sockets=[first, second], switches=SW)
                with mock.patch.object(client, "ENDPOINTS", table):
                    env, error = raised(self, harness=env)
                self.assertEqual((error.code, len(env.dials), bytes(second.sent)), ("NET_RESPONSE_INVALID", 1, b""))
                self.assertEqual(bytes(first.sent).count(KEY.encode("ascii")), 1)

    def test_a_redirect_without_exactly_one_location_is_refused(self):
        for label, reply in (("주소 없음", ns.http_response(302, "Found")), ("주소 둘", ns.http_response(302, "Found", headers=[("Location", "/a"), ("Location", "/b")]))):
            with self.subTest(label=label):
                env, error = raised(self, reply)
                self.assertEqual((error.code, len(env.dials)), ("NET_RESPONSE_INVALID", 1))


class RetryAndCooldownTest(unittest.TestCase):
    def test_the_connection_layer_never_sends_a_request_twice_after_any_answer(self):
        """재시도 0 — 어떤 상태·실패에도 둘째 요청이 없다(호출 횟수 단언). 다시 보낼지는 호출하는 쪽과 한도 틀이 정한다."""
        for status, reason in ((429, "Too Many Requests"), (500, "Internal Server Error"), (502, "Bad Gateway"), (503, "Service Unavailable"), (504, "Gateway Timeout"), (400, "Bad Request"), (403, "Forbidden"), (404, "Not Found")):
            with self.subTest(status=status):
                first, second = ns.FakeSocket(ns.http_response(status, reason, headers=[("Retry-After", "3")], body=b"{}")), ns.FakeSocket(OK)
                env = ns.Harness(self, sockets=[first, second], switches=SW)
                env, response = run(self, harness=env)
                self.assertEqual((response.status, len(env.dials), len(env.sockets), bytes(second.sent)), (status, 1, 1, b""))

    def test_the_connection_layer_never_sends_a_request_twice_after_a_failure(self):
        for label, bad, code in (("시간 초과", ns.FakeSocket(b"", read_error=TimeoutError("x")), "NETWORK_TIMEOUT"), ("보내다 끊김", ns.FakeSocket(b"", send_error=ConnectionResetError("x")), "NETWORK_OFFLINE"),
                                 ("답 없이 끊김", ns.FakeSocket(b""), "NETWORK_OFFLINE"), ("읽다 끊김", ns.FakeSocket(b"", read_error=ConnectionResetError("x")), "NETWORK_OFFLINE"),
                                 ("엉뚱한 답", ns.FakeSocket(b"HTTP/1.1 abc\r\n\r\n"), "NET_RESPONSE_INVALID")):
            with self.subTest(label=label):
                second = ns.FakeSocket(OK)
                env = ns.Harness(self, sockets=[bad, second], switches=SW)
                env, error = raised(self, harness=env)
                self.assertEqual((error.code, len(env.dials), len(env.sockets), bytes(second.sent)), (code, 1, 1, b""))
        env = ns.Harness(self, OK, dial_error=OSError("x"), switches=SW)
        env, error = raised(self, harness=env)
        self.assertEqual((error.code, len(env.dials), error.outcome_unknown), ("NETWORK_OFFLINE", 1, False))

    def test_a_429_is_an_answer_with_the_retry_after_seconds_and_it_never_makes_the_layer_rest(self):
        reply = ns.http_response(429, "Too Many Requests", headers=JSON + [("Retry-After", "17")], body=b'{"error": {}}')
        env = ns.Harness(self, reply, switches=SW)
        with env, og.Tripwire():
            for _ in range(6):
                response = env.client.request("ai_assist", "POST", url(), body=BODY, bearer=KEY)
                self.assertEqual((response.status, response.ok, response.retry_after, response.headers["retry-after"]), (429, False, 17, "17"))
            self.assertFalse(env.usage.resting("ai_assist"), "한도 안내(429)는 연속 실패에 세지 않는다")
            self.assertEqual(len(env.dials), 6)

    def test_only_a_whole_number_of_seconds_in_retry_after_is_read(self):
        for value, seconds in (("1", 1), ("120", 120), ("86400", 86400), ("0", None), ("86401", None), ("-5", None), ("1.5", None), ("Wed, 21 Oct 2026 07:28:00 GMT", None), ("abc", None), ("1" * 7, None)):
            with self.subTest(value=value):
                env, response = run(self, ns.http_response(429, "Too Many Requests", headers=[("Retry-After", value)]))
                self.assertEqual(response.retry_after, seconds)

    def test_400_and_422_never_count_and_three_server_errors_make_the_layer_rest_without_connecting(self):
        for status in (400, 422, 429):
            with self.subTest(status=status):
                env = ns.Harness(self, ns.http_response(status, "x"), switches=SW)
                with env, og.Tripwire():
                    for _ in range(5):
                        self.assertEqual(env.client.request("ai_assist", "POST", url(), body=BODY, bearer=KEY).status, status)
                    self.assertFalse(env.usage.resting("ai_assist"))
        clock = ns.FakeClock()
        env = ns.Harness(self, ns.http_response(500, "Internal Server Error", body=b"{}"), clock=clock, switches=SW)
        with env, og.Tripwire():
            for _ in range(3):
                self.assertEqual(env.client.request("ai_assist", "POST", url(), body=BODY, bearer=KEY).status, 500)
            self.assertTrue(env.usage.resting("ai_assist"))
            with self.assertRaises(errors.NetError) as caught:
                env.client.request("ai_assist", "POST", url(), body=BODY, bearer=KEY)
            self.assertEqual((caught.exception.code, len(env.dials)), ("NET_COOLDOWN", 3), "쉬는 동안에는 접속하지 않는다")
            self.assertEqual(len(env.usage.records()), 3, "쉬는 중 거절은 접속 기록에 남지 않는다")
            clock.advance(usage.REST_SECONDS[0] + 1)
            env.template["data"] = OK
            self.assertEqual(env.client.request("ai_assist", "POST", url(), body=BODY, bearer=KEY).status, 200)
            self.assertFalse(env.usage.resting("ai_assist"))

    def test_the_cooldown_of_this_use_does_not_stop_the_other_uses(self):
        clock = ns.FakeClock()
        env = ns.Harness(self, ns.http_response(503, "x"), clock=clock, switches=("NET_AI_ASSIST", "NET_UPDATE_CHECK"))
        with env, og.Tripwire():
            for _ in range(3):
                env.client.request("ai_assist", "POST", url(), body=BODY, bearer=KEY)
            self.assertTrue(env.usage.resting("ai_assist"))
            self.assertFalse(env.usage.resting("update_check"))

    def test_the_connection_record_has_only_the_documented_fields_and_never_the_key_or_the_model(self):
        env, _response = run(self, model="gemini-3.8-flash")
        records = env.usage.records()
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual((record.use, record.host, record.method, record.route, record.status, record.error), ("ai_assist", HOST, "POST", "/v1beta/models/<모델>:generateContent", 200, ""))
        shown = repr(records)
        self.assertNotIn(KEY, shown)
        self.assertNotIn("gemini-3.8-flash", shown, "접속 기록에는 요청 값(모델 이름)이 아니라 표의 길 이름만 남는다")


class SwitchTest(unittest.TestCase):
    def test_the_switch_ships_off(self):
        self.assertIs(capabilities.NET_AI_ASSIST, False)
        self.assertIn("ai_assist", capabilities.NET_USES)
        self.assertIn("NET_AI_ASSIST", capabilities.SWITCH_NAMES)

    def test_with_the_switch_off_no_connection_function_of_any_kind_is_called(self):
        """접속 시도 0 — 가짜 전송기를 끼우지 않은 채 진짜 연결 함수(소켓·`http.client`·`urllib`·하위 프로세스)를 막고 세는 장치 안에서 요청한다. 관문이 없어지면 막힌 호출이 `wire.calls` 에 남아 빨개진다."""
        fresh = usage.Usage(clock=ns.FakeClock(), wall=lambda: 1_700_000_000.0)
        with og.Tripwire() as wire:
            for kwargs in ({"body": BODY, "bearer": KEY}, {"body": BODY}, {"body": b"x" * (64 * KIB + 1), "bearer": KEY}):
                with self.assertRaises(AppError) as caught:
                    client.NetClient(version=ns.VERSION, usage=fresh).request("ai_assist", "POST", url(), **kwargs)
                self.assertEqual(caught.exception.code, "NETWORK_DISABLED")
        self.assertEqual((wire.calls, fresh.records(), fresh.resting("ai_assist")), ([], (), False))

    def test_every_other_switch_on_does_not_open_it_and_the_fake_transport_is_never_asked(self):
        others = tuple(name for name in ns.ALL_NET_SWITCHES if name != "NET_AI_ASSIST")
        for label, switches in (("다른 스위치 전부", others), ("윗 스위치만", ("EXTERNAL_WRITE",)), ("Blogger 둘", ("NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT"))):
            with self.subTest(label=label):
                env = ns.Harness(self, OK, switches=switches)
                with env, og.Tripwire() as wire, self.assertRaises(AppError) as caught:
                    env.client.request("ai_assist", "POST", url(), body=BODY, bearer=KEY)
                self.assertEqual((caught.exception.code, env.dials, wire.calls, env.usage.records()), ("NETWORK_DISABLED", [], [], ()))

    def test_a_value_that_is_only_truthy_does_not_open_it(self):
        for value in (1, "yes", "True", [True], object()):
            with self.subTest(value=repr(value)[:12]):
                env = ns.Harness(self, OK, switches=())
                with env, mock.patch.object(capabilities, "NET_AI_ASSIST", value), og.Tripwire() as wire, self.assertRaises(AppError) as caught:
                    env.client.request("ai_assist", "POST", url(), body=BODY, bearer=KEY)
                self.assertEqual((caught.exception.code, env.dials, wire.calls), ("NETWORK_DISABLED", [], []))

    def test_this_switch_alone_opens_it_and_the_outer_write_switch_is_not_needed(self):
        env = ns.Harness(self, OK, switches=("NET_AI_ASSIST",))
        with env, og.Tripwire() as wire:
            outer_write = capabilities.EXTERNAL_WRITE                              # 이 세계(정확히 이 스위치 하나만 열린 합성 판) 안에서 읽는다 — 밖에서 읽으면 소스의 출하 값이라 이 시험의 세계와 상관이 없다
            response = env.client.request("ai_assist", "POST", url(), body=BODY, bearer=KEY)
        self.assertEqual(wire.calls, [], "진짜 바깥 호출이 일어났다")
        self.assertEqual((response.status, len(env.dials), outer_write), (200, 1, False))


class NoLeakTest(unittest.TestCase):
    def collect(self, label, response=OK, *, harness=None, bearer=KEY, **kwargs):
        """요청 하나를 돌려 사람이 볼 수 있는 모든 글(오류 문장·세부·내용물·추적 글·진단 기록·접속 기록·응답 객체)을 모은다 → (이름, 글 목록)."""
        env = harness or ns.Harness(self, response, switches=SW)
        shown = []
        with env, og.Tripwire() as wire:
            try:
                result = env.client.request("ai_assist", "POST", kwargs.pop("target", url()), body=kwargs.pop("body", BODY), bearer=bearer, **kwargs)
            except errors.NetError as error:
                report = diagnostics.build_report(error_code=error.code)                         # '진단 정보 복사' 글 — 마지막 오류 코드 칸만 이 오류에서 온다
                self.assertIn(f"last_error_code: {error.code}", report, label)
                shown += [repr(error), str(error), error.detail, repr(error.slots), repr(error.rendered()), repr(vars(error)), "".join(traceback.format_exception(type(error), error, error.__traceback__)), report]
            else:
                shown += [repr(result), repr(result.headers)]
                self.assertNotIn("x-echo", result.headers, "서버가 돌려 보낸 머리글 가운데 고른 것만 남는다")
        self.assertEqual(wire.calls, [])
        shown += [repr(env.usage.records()), repr(env.usage._state)]
        return label, shown

    def test_the_key_is_in_no_error_text_no_record_and_no_response_object_even_when_the_server_echoes_it(self):
        echo = ns.http_response(200, headers=JSON + [("X-Echo", KEY)], body=('{"echo": "%s"}' % KEY).encode("ascii"))
        too_big = ns.http_response(200, headers=JSON, body=b"x" * (256 * KIB + 1))
        runs = [
            self.collect("정상(키를 되돌려 보내는 서버)", echo),
            self.collect("429", ns.http_response(429, "Too Many Requests", headers=JSON + [("Retry-After", "5"), ("X-Echo", KEY)], body=b"{}")),
            self.collect("500", ns.http_response(500, "Internal Server Error", headers=[("X-Echo", KEY)], body=KEY.encode("ascii"))),
            self.collect("400", ns.http_response(400, "Bad Request", body=KEY.encode("ascii"))),
            self.collect("이동(주소에 키)", ns.http_response(302, "Found", headers=[("Location", "https://evil.example.test/?k=" + KEY)])),
            self.collect("예외 문장에 키(시간 초과)", harness=ns.Harness(self, b"", read_error=TimeoutError(KEY), switches=SW)),
            self.collect("예외 문장에 키(보내다 끊김)", harness=ns.Harness(self, b"", send_error=ConnectionResetError(KEY), switches=SW)),
            self.collect("예외 문장에 키(연결)", harness=ns.Harness(self, OK, dial_error=OSError(KEY), switches=SW)),
            self.collect("엉뚱한 상태 줄에 키", b"HTTP/1.1 abc " + KEY.encode("ascii") + b"\r\n\r\n"),
            self.collect("너무 큰 답", too_big),
            self.collect("표에 없는 모델(키 포함 이름)", target=url("gemini-" + KEY)),
            self.collect("키 모양이 틀림", bearer=KEY + " x"),
            self.collect("주소에 키", target=url() + "?key=" + KEY),
        ]
        self.assertEqual(len(runs), 13)
        for label, shown in runs:
            self.assertGreater(len(shown), 1, label)
            for text in shown:
                with self.subTest(label=label):
                    self.assertNotIn(KEY, text)
                    self.assertNotIn(KEY[:14], text)

    def test_the_request_plan_hides_the_key_in_its_text_form(self):
        """`repr`(오류 문장·진단·추적이 객체를 글로 만들 때 쓰는 것)에 키가 없다 — `_Plan.bearer` 는 `repr=False`."""
        plan = client._plan(endpoints.ENDPOINTS["ai_assist"], "POST", url(), BODY, KEY, "identity", None)
        self.assertEqual(plan.bearer, KEY)
        self.assertNotIn(KEY, repr(plan))
        self.assertNotIn(KEY, str(plan))
        self.assertFalse(next(item for item in dataclasses.fields(client._Plan) if item.name == "bearer").repr)

    def test_the_response_object_does_not_print_its_body(self):
        env, response = run(self, ns.http_response(200, headers=JSON, body=('{"echo": "%s"}' % KEY).encode("ascii")))
        self.assertIn(KEY.encode("ascii"), response.body, "본문은 호출하는 쪽에게 그대로 간다(호출하는 쪽이 글로 찍지 않는다)")
        self.assertNotIn(KEY, repr(response))


if __name__ == "__main__":
    unittest.main()
