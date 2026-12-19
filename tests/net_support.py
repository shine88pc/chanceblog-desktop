"""접속 틀(`net/`) 시험 도우미(시험이 아니다 — NET 설계서 6.1 '시험이 실제 외부에 접속하지 않는 방법').

가짜 전송기: `net.client` 안의 연결 함수(`_dial`·`_secure`·`_make_context`·`_clock`)를 `mock.patch.object` 로 바꿔 소켓이 한 번도 열리지 않게 한다. `FakeSocket` 은 보낸 바이트를 그대로 기록하고
정해 둔 응답 바이트를 돌려준다(진짜 `http.client` 가 그 바이트를 읽고 쓴다 — 그래서 '보낸 바이트가 고정 모양과 같다' 를 바이트 단위로 확인할 수 있다). `FakeClock` 은 느린 서버를 흉내 내려고 시간을 앞으로 보낸다
(진짜로 기다리지 않는다).
"""
import contextlib
import os
import ssl
import sys
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.net import client, usage  # noqa: E402

ORIGINAL_MAKE_CONTEXT = client._make_context                   # 시험이 `_make_context` 를 바꿔도 진짜 것은 여기서 부른다
CANARY = "CANARY_" + "NET" + "_" + "KEY" + "0123456789"        # 조립한 가짜 비밀 — 저장소에는 키 모양 글이 없다
VERSION = "1.2.3"
_CONTEXT = []


TRUST_ENV = client._TRUST_ENV                                   # 접속 틀이 있으면 접속하지 않는 환경 변수(설계 C5 — 지금은 `SSL_CERT_FILE`·`SSL_CERT_DIR`). 생산 목록을 그대로 써서 변수가 늘어도 도우미가 함께 비운다


def neutral_environment(stack):
    """신뢰 저장소를 바꾸는 환경 변수 둘을 비운 환경을 `stack` 에 더한다(독립 검증 Q 재검증 필수-2) — 사내 보안 프로그램·콘다·일부 러너·컨테이너가 이 변수를 걸어 두면 접속 틀이 접속을 거절해
    정상 연결을 기대하는 시험이 한꺼번에 빨개진다. 시험 도우미(`Harness`·`test_net_tls.TlsBase`)가 쓰고 `stack` 이 닫히면 원래 값으로 되돌린다(변수를 직접 설정하는 NT-45 는 영향이 없다)."""
    stack.enter_context(mock.patch.dict(os.environ))
    for name in TRUST_ENV:
        os.environ.pop(name, None)


def shared_context():
    """진짜 `ssl` 보안 환경 하나(만드는 데 시간이 걸려서 한 번만) — 가짜 전송기 시험이 `_make_context` 대신 돌려준다."""
    if not _CONTEXT:
        _CONTEXT.append(ORIGINAL_MAKE_CONTEXT())
    return _CONTEXT[0]


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def http_response(status=200, reason="OK", headers=(), body=b"", *, chunked=False, length=True):
    """HTTP/1.1 응답 바이트 — 기본은 `Content-Length` 가 있는 응답."""
    lines = [f"HTTP/1.1 {status} {reason}"]
    for name, value in headers:
        lines.append(f"{name}: {value}")
    if chunked:
        lines.append("Transfer-Encoding: chunked")
    elif length:
        lines.append(f"Content-Length: {len(body)}")
    head = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")
    if chunked:
        parts = [body[i:i + 5] for i in range(0, len(body), 5)] or []
        return head + b"".join(f"{len(part):x}\r\n".encode() + part + b"\r\n" for part in parts) + b"0\r\n\r\n"
    return head + body


class FakeSocket:
    """`_dial` 이 돌려주는 가짜 소켓. 읽을 것은 세 가지 중 하나로 정한다 — `data`(한 덩어리 바이트, `chunk` 바이트씩), `pieces`(읽을 때마다 한 조각씩 — 진짜 보안 연결이 레코드 하나씩 돌려주는 모양),
    `stream`(조각을 끝없이 돌려주는 반복자 — 홍수 시험).

    **닫은 소켓은 진짜 소켓처럼 실패한다**(`strict`, 기본 켬) — 닫은 뒤에 읽거나 보내면 `OSError`. 예전에는 닫은 뒤에도 계속 읽혀서, 응답이 `Connection: close` 일 때 `http.client` 가 본문을 읽기 전에
    연결을 닫아 버리는 결함(D-738)을 시험이 못 잡았다."""

    def __init__(self, data=b"", *, clock=None, delay=0.0, chunk=1 << 16, read_error=None, send_error=None, pieces=None, stream=None, strict=True, runaway=64 << 20):
        self.sent = bytearray()
        self.send_calls = []
        self.data = bytes(data)
        self.offset = 0
        self.clock = clock
        self.delay = delay
        self.chunk = chunk
        self.read_error = read_error
        self.send_error = send_error
        self.pieces = [bytes(piece) for piece in pieces] if pieces is not None else None
        self.stream = iter(stream) if stream is not None else None
        self.carry = b""
        self.strict = strict
        self.timeout = None
        self.timeouts = []
        self.closed = False
        self.reads = 0
        self.served = 0                                             # 지금까지 읽어 간 바이트 수(홍수 시험이 '상한에서 끊겼는가' 를 본다)
        self.runaway = runaway                                      # 이만큼 읽어 가도록 아무도 끊지 않으면 시험이 영원히 돌지 않게 `RuntimeError`(끊는 코드가 없는 틀린 코드에서도 시험이 끝난다)

    def settimeout(self, value):
        self.timeout = value
        self.timeouts.append(value)

    def gettimeout(self):
        return self.timeout

    def sendall(self, data):
        if self.closed and self.strict:
            raise OSError(9, "Bad file descriptor")
        if self.send_error is not None:
            raise self.send_error
        self.send_calls.append(bytes(data))
        self.sent.extend(data)

    def _next(self, buffer):
        """한 번 읽을 때 돌려줄 바이트(`buffer` 에 채우고 개수를 돌려준다)."""
        if self.pieces is not None:
            if not self.pieces:
                return 0
            piece = self.pieces[0]
            count = min(len(buffer), len(piece))
            buffer[:count] = piece[:count]
            if count == len(piece):
                self.pieces.pop(0)
            else:
                self.pieces[0] = piece[count:]
            return count
        if self.stream is not None:
            if not self.carry:
                self.carry = next(self.stream, b"")
            count = min(len(buffer), len(self.carry))
            buffer[:count] = self.carry[:count]
            self.carry = self.carry[count:]
            return count
        count = min(len(buffer), self.chunk, len(self.data) - self.offset)
        buffer[:count] = self.data[self.offset:self.offset + count]
        self.offset += count
        return count

    def recv_into(self, buffer):
        self.reads += 1
        if self.closed and self.strict:
            raise OSError(9, "Bad file descriptor")                 # 닫은 소켓을 읽으면 진짜 소켓처럼 실패한다
        if self.read_error is not None:
            raise self.read_error
        if self.delay and self.clock is not None:
            if self.timeout is not None and self.delay > self.timeout:
                self.clock.advance(self.timeout)
                raise TimeoutError("timed out")                     # 소켓 제한 안에 오지 않았다
            self.clock.advance(self.delay)
        count = self._next(buffer)
        self.served += count
        if self.served > self.runaway:
            raise RuntimeError("가짜 소켓: 끝없는 흐름을 아무도 끊지 않았다")
        return count

    def close(self):
        self.closed = True


class Harness:
    """가짜 전송기를 끼운 채 요청을 돌리는 환경 — `with Harness(test, response=...) as h:` 안에서 `h.client.request(...)`."""

    def __init__(self, test, response=b"", *, clock=None, delay=0.0, chunk=1 << 16, read_error=None, send_error=None, dial_error=None, sockets=None, switches=()):
        self.test = test
        self.clock = clock or FakeClock()
        self.usage = usage.Usage(clock=self.clock, wall=lambda: 1_700_000_000.0)
        self.sockets = list(sockets) if sockets is not None else []
        self.template = dict(data=response, clock=self.clock, delay=delay, chunk=chunk, read_error=read_error, send_error=send_error)
        self.dial_error = dial_error
        self.dials = []
        self.switches = tuple(switches)
        self.client = client.NetClient(version=VERSION, usage=self.usage)

    def _dial(self, connection, address):
        self.dials.append((connection.host, address))
        if self.dial_error is not None:
            raise self.dial_error
        sock = self.sockets.pop(0) if self.sockets else FakeSocket(**self.template)
        self.last_socket = sock
        return sock

    def __enter__(self):
        self.stack = contextlib.ExitStack()
        neutral_environment(self.stack)                                                              # 신뢰 저장소 환경 변수가 걸린 PC·러너에서도 시험이 흔들리지 않게(Q 재검증 필수-2)
        for name in dict.fromkeys(ALL_NET_SWITCHES + self.switches):
            self.stack.enter_context(mock.patch.object(capabilities, name, name in self.switches))   # 출하 값과 무관하게 이 시험이 정한 스위치만 켠다(D-1179). 접속 스위치 표 밖(`UPDATE_APPLY` 등)을 정한 시험도 그대로 켠다
        self.stack.enter_context(mock.patch.object(client, "_dial", self._dial))
        self.stack.enter_context(mock.patch.object(client, "_secure", lambda connection, raw: raw))
        self.stack.enter_context(mock.patch.object(client, "_make_context", shared_context))
        self.stack.enter_context(mock.patch.object(client, "_clock", self.clock))
        self.stack.enter_context(mock.patch.object(client, "SESSION", self.usage))                  # 이 안에서 `usage=` 없이 만들어진 클라이언트(생산 경로)의 기록이 전역 세션에 새지 않고 이 환경의 것에 남는다
        self.stack.enter_context(mock.patch.object(usage, "SESSION", self.usage))                   # `doctor` 가 읽는 세션도 같은 것
        return self

    def __exit__(self, *exc):
        self.stack.close()
        return False


USE_SWITCHES = {
    "update_check": ("NET_UPDATE_CHECK",),
    "pages_site": ("EXTERNAL_WRITE", "NET_PAGES_SITE"),
    "blogger_oauth": ("NET_BLOGGER_OAUTH",),
    "blogger_read": ("NET_BLOGGER_OAUTH",),
    "blogger_draft": ("EXTERNAL_WRITE", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT"),
    "ai_assist": ("NET_AI_ASSIST",),                                # AI-2a — 바깥 상태를 바꾸지 않는 접속이라 `EXTERNAL_WRITE` 는 요구하지 않는다
    "telegram": ("NET_TELEGRAM",),
    "naver_apihub": ("NET_NAVER_APIHUB",),
}
ALL_NET_SWITCHES = ("EXTERNAL_WRITE", "NET_UPDATE_CHECK", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "NET_AI_ASSIST", "NET_TELEGRAM", "NET_NAVER_APIHUB")


def verify_context_is_real(test):
    """가짜 전송기 시험이 쓰는 보안 환경이 진짜 `ssl` 의 것(검증 필수)인지 확인한다."""
    context = shared_context()
    test.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
    test.assertTrue(context.check_hostname)
