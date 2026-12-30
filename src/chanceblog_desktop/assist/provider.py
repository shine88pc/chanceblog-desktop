"""공급자 틀 — 요청서를 받아 답 글을 돌려주는 쪽의 **규약**과 두 가지 기본 구현(`NullAssistant`·`FakeAssistant`)(결정 D-1100·D-1105, 구현 갈래 AI-1b).

복사→붙여넣기 길은 공급자가 아니다 — '요청서 글 → (사용자가 복사) → 붙인 답 → `reply.read_answer`' 이라 공급자 없이도 한 바퀴가 돈다. 공급자는 **앱이 직접 부르는 길**(별도 확인 072)을 위한 틀이고,
그 길을 만드는 AI-2b 가 `assist/gemini.py` 로 같은 규약을 구현한다. 이 파일에는 접속이 없다(소켓·HTTP·스레드·시계 0). 가져오는 것만으로는 아무 일도 일어나지 않는다.

규약(`AssistProvider`) — 이것을 지켜야 어떤 공급자든 같은 화면 코드로 쓴다:
  · `ask(request, cancel=None)` 한 번 = 바깥 호출 **한 번**. 재시도 0 — 실패해도 알아서 다시 부르지 않는다(다시 부르는 것은 사람이 `보완하기` 를 다시 누르는 일이다).
  · `request` 는 `build_request` 가 만든 `Request`(점검을 마친 것)뿐이다. 다른 형은 받지 않는다.
  · `cancel` 은 인자 없는 함수(참을 돌려주면 취소)나 None 이다. 호출 전·후에 `ask_once` 가 확인하고, 오래 걸리는 구현은 기다리는 동안에도 확인해 일찍 멈춘다.
  · 돌려주는 것은 `Answer`(답 글)나 `Failure`(실패 종류)다. `service.quota.Denied` 와 닮은 것(`code`·`degraded`·`retry_at` 를 가진 값)도 `ask_once` 가 `Failure` 로 바꿔 준다.
  · 요청서·답·키의 원문을 로그·예외 문장·`repr` 에 넣지 않는다(종류·횟수만).
화면 코드는 `ask_once` 로만 공급자를 부른다 — 예외를 내지 않고 늘 `Answer` 나 `Failure` 를 돌려주며, 보내기 직전에 요청서를 한 번 더 점검한다(`recheck`).
"""
from __future__ import annotations

import dataclasses
import re

from . import request as req

# ---- 실패 종류(`Failure.kind`) ----------------------------------------------------------------------------------------------------------
FAIL_UNAVAILABLE = "unavailable"     # 쓰는 AI 가 없다(연결 꺼짐 — `NullAssistant`)
FAIL_NO_KEY = "no_key"               # 키가 없다·키가 맞지 않다
FAIL_QUOTA = "quota"                 # 횟수·한도를 다 썼다·절약 모드
FAIL_BUSY = "busy"                   # 지금 바쁘다(429 · 일시 오류 · 이미 부르는 중)
FAIL_TIMEOUT = "timeout"             # 시간 안에 답이 오지 않았다
FAIL_OFFLINE = "offline"             # 인터넷에 연결되지 않았다
FAIL_EMPTY = "empty"                 # 답이 비었거나 안전 판정으로 막혔다
FAIL_CANCELLED = "cancelled"         # 사람이 취소했다
FAIL_PRECHECK = "precheck"           # 보내기 직전 점검에 걸렸다(`Failure.number` = 걸린 곳 수)
FAIL_ERROR = "error"                 # 그 밖의 오류(예외·모르는 반환)
FAILURE_KINDS = (FAIL_UNAVAILABLE, FAIL_NO_KEY, FAIL_QUOTA, FAIL_BUSY, FAIL_TIMEOUT, FAIL_OFFLINE, FAIL_EMPTY, FAIL_CANCELLED, FAIL_PRECHECK, FAIL_ERROR)

ERROR_CODE_UNAVAILABLE = "ASSIST_UNAVAILABLE"           # `errors/catalog.py` 의 카드 코드 — 나머지 기능은 그대로 된다는 안내로 이어진다
_DENIED_KINDS = {                                        # `service.quota.Denied.code` → 실패 종류
    "no_key": FAIL_NO_KEY, "auth_failed": FAIL_NO_KEY,
    "saving_mode": FAIL_QUOTA, "exhausted": FAIL_QUOTA,
    "blocked": FAIL_BUSY, "busy": FAIL_BUSY, "closed": FAIL_BUSY, "no_more_keys": FAIL_BUSY, "unavailable": FAIL_BUSY,
    "legacy": FAIL_UNAVAILABLE, "unverifiable": FAIL_UNAVAILABLE, "clock": FAIL_UNAVAILABLE, "auth_unclear": FAIL_UNAVAILABLE,
    # 직접 호출 공급자(D-1202)가 돌려주는 거절 코드 — 429 는 '한도 초과', 연결 꺼짐은 '쓰는 AI 없음', 인터넷 없음은 '오프라인' 안내로 간다
    "rate_limited": FAIL_QUOTA, "disabled": FAIL_UNAVAILABLE, "offline": FAIL_OFFLINE,
}
_CODE = re.compile(r"[a-z][a-z0-9_]{0,39}")
_ERROR_CODE = re.compile(r"[A-Z][A-Z0-9_]{0,39}")
MAX_ANSWER_TEXT = 200_000                                # 공급자가 준 답 글의 상한 — 넘으면 오류로 닫는다(읽기 전 상한이 따로 있다: `reply.MAX_ANSWER_CHARS`)


# ---- 결과 값 ----------------------------------------------------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True, repr=False)
class Answer:
    """공급자가 준 답 글 — 글은 `repr` 에 없다(글자 수뿐)."""
    text: str

    def __repr__(self):
        return f"Answer(chars={len(self.text)})"


@dataclasses.dataclass(frozen=True)
class Failure:
    """공급자가 답을 주지 못한 이유 — 종류(`FAILURE_KINDS`)·짧은 이유 코드(소문자 영문, 공급자 것)·카드 코드(`errors` 카탈로그, 없으면 빈 글)·다시 해 볼 수 있는 시각(UTC, 없으면 None)·
    `degraded`(참이면 호출하는 쪽이 AI 없이 계속한다 — 오류가 아니다)·`number`(점검에 걸린 곳 수 같은 숫자). 글·값은 담지 않는다."""
    kind: str
    code: str = ""
    error_code: str = ""
    retry_at: object = None
    degraded: bool = True
    number: int = 0

    def __post_init__(self):
        if self.kind not in FAILURE_KINDS:
            raise ValueError("실패 종류가 올바르지 않다")


def from_denied(denied):
    """`service.quota.Denied` 처럼 `code`·`degraded`·`retry_at` 를 가진 값을 `Failure` 로 — 모르는 `code` 는 `busy`(잠시 뒤 다시)로 본다. 쉬운 말 문구(`reason`)는 옮기지 않는다(문장은 `messages.py` 가 정한다)."""
    code = getattr(denied, "code", "")
    code = code if isinstance(code, str) else ""
    kind = _DENIED_KINDS.get(code, FAIL_BUSY)
    return Failure(kind, code if _CODE.fullmatch(code) else "", "", getattr(denied, "retry_at", None), bool(getattr(denied, "degraded", True)))


def _looks_denied(value):
    return isinstance(getattr(value, "code", None), str) and hasattr(value, "degraded")


def normalize(value):
    """공급자가 돌려준 것을 `Answer` 나 `Failure` 로 — `Answer`/`Failure` 는 그대로, 글은 `Answer`(비면 `empty`), `None` 은 `empty`, `Denied` 같은 것은 `from_denied`, 그 밖은 `error`."""
    if type(value) is Answer:
        if type(value.text) is not str or not value.text.strip():
            return Failure(FAIL_EMPTY)
        if len(value.text) > MAX_ANSWER_TEXT:
            return Failure(FAIL_ERROR, "too_long")
        return value
    if type(value) is Failure:
        return value
    if value is None:
        return Failure(FAIL_EMPTY)
    if type(value) is str:
        return normalize(Answer(value))
    if _looks_denied(value):
        return from_denied(value)
    return Failure(FAIL_ERROR)


class AssistProvider:
    """공급자 규약 — 위 파일 설명을 지킨다. 하위 클래스는 `ask` 를 구현한다(요청서 글을 로그·예외에 넣지 않는다)."""
    name = "base"
    available = True

    def ask(self, request, cancel=None):
        raise NotImplementedError("공급자는 ask 를 구현해야 한다")

    def __repr__(self):
        return f"{type(self).__name__}()"


def _cancelled(cancel):
    if cancel is None:
        return False
    try:
        return bool(cancel())
    except Exception:
        return True                                          # 취소 신호를 못 읽으면 멈추는 쪽으로


def ask_once(provider, request, cancel=None, *, local_paths=()):
    """공급자를 **한 번만** 부르고 `Answer` 나 `Failure` 를 돌려준다 — 예외를 내지 않는다.
    순서: 취소 확인 → 요청서 형 확인 → 보내기 직전 점검(`request.recheck` — 걸리면 부르지 않고 `precheck`) → `provider.ask` 한 번(예외는 `error`) → 반환 정리(`normalize`) → 취소 확인(취소됐으면 답을 버린다).
    재시도 0 — 어떤 실패도 다시 부르지 않는다. `provider` 가 `AssistProvider` 가 아니거나 `ask` 가 없으면 `unavailable`."""
    if _cancelled(cancel):
        return Failure(FAIL_CANCELLED)
    if type(request) is not req.Request:
        return Failure(FAIL_ERROR, "bad_request")
    refusal = req.recheck(request, local_paths=local_paths)
    if refusal is not None:
        return Failure(FAIL_PRECHECK, number=len(refusal.problems))
    ask = getattr(provider, "ask", None)
    if not callable(ask):
        return Failure(FAIL_UNAVAILABLE, "no_provider", ERROR_CODE_UNAVAILABLE)
    try:
        result = ask(request, cancel)
    except Exception:
        return Failure(FAIL_ERROR)
    outcome = normalize(result)
    if _cancelled(cancel):
        return Failure(FAIL_CANCELLED)
    return outcome


class NullAssistant(AssistProvider):
    """쓰는 AI 가 없을 때의 공급자 — 접속 0, 언제나 '쓸 수 없음'(`unavailable`)을 돌려주고 `ASSIST_UNAVAILABLE` 카드 코드로 이어진다. 나머지 기능은 AI 없이 그대로 된다."""
    name = "null"
    available = False

    def ask(self, request, cancel=None):
        return Failure(FAIL_UNAVAILABLE, "no_provider", ERROR_CODE_UNAVAILABLE)


class _FakeDenied:
    """`service.quota.Denied` 를 흉내 내는 시험용 값(가져오지 않고 모양만 같다)."""

    def __init__(self, code, retry_at=None, degraded=True):
        self.code, self.retry_at, self.degraded = code, retry_at, degraded


FAKE_MODES = ("ok", "truncated", "blocked", "malformed", "empty", "raise", "quota", "timeout", "busy", "offline", "no_key", "denied")
_OK_PARAGRAPHS = (                                     # 서로 다른 문단 열둘(요청서 항목 최대 6개 × 소제목 2개) — 같은 문장이 되풀이돼 관문이 '확인 권장' 으로 보지 않게. 숫자·경험담·인사·금지 말이 없다
    "이 부분은 읽는 분이 알아 두면 좋은 일반적인 안내를 차분하게 정리한 문단이에요. 상황에 따라 다를 수 있으니 필요한 만큼만 참고하시면 충분해요.",
    "처음 고를 때는 사용하는 공간과 계절을 먼저 떠올려 보면 선택이 한결 쉬워져요. 식구마다 편안하게 느끼는 정도가 달라서 천천히 비교해 보는 것이 좋아요.",
    "관리할 때는 제품에 붙은 안내 문구를 먼저 확인하는 습관이 도움이 돼요. 세탁이나 건조는 제품마다 방법이 다르니 안내를 따르는 쪽이 안전해요.",
    "보관하는 곳은 통풍이 잘 되고 습기가 적은 곳이 무난해요. 오래 두었던 것은 꺼내서 한 번 털어 주고 환기시키면 훨씬 산뜻해져요.",
    "소재마다 촉감과 무게감이 달라서 취향에 맞는 쪽을 고르면 만족하기 쉬워요. 가볍게 덮는 것을 좋아하는 분도 있고 묵직한 느낌을 좋아하는 분도 있어요.",
    "계절이 바뀔 때는 두께를 조절할 수 있는 구성을 생각해 보는 것도 방법이에요. 한 가지로 모든 계절을 나기보다 나누어 쓰면 관리가 편해요.",
    "오래 쓰려면 사용하기 전후로 가볍게 털고 바람을 쐬어 주는 정도의 관리가 알맞아요. 너무 자주 빨면 오히려 모양이 변할 수 있으니 필요할 때만 하세요.",
    "침대나 바닥의 크기를 한 번 더 살펴보고 고르면 남거나 모자라는 일이 줄어요. 함께 쓰는 사람이 있다면 그분의 습관도 같이 떠올려 보세요.",
    "처음에는 낯설어도 며칠 지내다 보면 몸에 맞는지 알게 되는 경우가 많아요. 다만 몸이 불편하게 느껴진다면 다른 쪽을 알아보는 것이 마음 편해요.",
    "비슷해 보이는 제품이라도 안쪽 구성과 마감이 다를 수 있어요. 안내에 적힌 구성 설명을 차분히 읽고 비교하면 선택의 폭이 좁혀져요.",
    "정리해 두는 방법도 생각해 보면 좋아요. 쓰지 않는 철에는 통풍이 되는 주머니에 넣어 두면 냄새가 덜 배고 모양도 오래 유지돼요.",
    "마지막으로 자신의 생활 습관에 맞는지 천천히 돌아보면 후회가 줄어들어요. 남들이 좋다고 해도 나에게 맞는지는 따로 살펴볼 일이에요.",
)
_OK_TITLES = ("차근차근 알아보는 선택 기준", "처음이라면 이것부터 살펴보세요")
_OK_HEADINGS = ("먼저 알아 둘 점", "고를 때 살펴볼 부분", "마무리 정리")


class FakeAssistant(AssistProvider):
    """시험용 공급자 — 실제 대기·소켓·스레드 없이 정상·예외·빈 결과·형식 불량·한도 소진·시간 초과를 즉시 흉내 낸다. 불러진 횟수(`calls`)와 마지막으로 받은 요청서(`last_request` — 같은 객체)를 남긴다.
    `ok` 는 요청서의 항목마다 표지와 라벨을 지킨 글을 결정적으로 만든다(숫자·경험담·인사가 없어 관문을 통과한다).
    `truncated` 는 마지막 덩어리의 끝 표지가 없고, `blocked` 는 첫 덩어리에 '직접 써 본' 말이 있다(관문에 걸린다), `malformed` 는 표지가 없는 글이다."""
    name = "fake"

    def __init__(self, mode="ok"):
        if mode not in FAKE_MODES:
            raise ValueError("시험용 공급자의 모드가 올바르지 않다")
        self.mode = mode
        self.calls = 0
        self.last_request = None

    def ask(self, request, cancel=None):
        self.calls += 1
        self.last_request = request
        mode = self.mode
        if mode == "raise":
            raise RuntimeError("fake provider failure")
        if mode == "empty":
            return Answer("")
        if mode == "malformed":
            return Answer("알겠습니다. 요청하신 내용을 정리해 드릴게요. 위 재료를 바탕으로 쓰면 됩니다.")
        if mode == "quota":
            return Failure(FAIL_QUOTA, "exhausted")
        if mode == "timeout":
            return Failure(FAIL_TIMEOUT)
        if mode == "busy":
            return Failure(FAIL_BUSY, "busy")
        if mode == "offline":
            return Failure(FAIL_OFFLINE)
        if mode == "no_key":
            return Failure(FAIL_NO_KEY, "no_key")
        if mode == "denied":
            return _FakeDenied("exhausted")
        return Answer(_canned(request, mode))


def _canned(request, mode):
    lines = []
    used = 0

    def paragraph():                                         # 문단은 차례대로 하나씩 — 같은 문장이 한 답에 두 번 나오지 않는다(항목 6개 × 2 = 12 개까지)
        nonlocal used
        used += 1
        return "문단: " + _OK_PARAGRAPHS[(used - 1) % len(_OK_PARAGRAPHS)]

    for index, spec in enumerate(request.items):
        lines.append(f"[[보완 {spec.number}]]")
        if spec.kind == req.IMP_TITLE:
            lines += [f"목록: {title}" for title in _OK_TITLES]
        elif spec.kind in req.FRONT_KINDS:
            lines += ["소제목: " + req.NO_HEADING_TEXT, paragraph()]
        elif spec.kind == req.IMP_STRUCTURE:
            for heading in _OK_HEADINGS[:2]:
                lines += [f"소제목: {heading}", paragraph()]
        elif spec.headings:
            for heading in spec.headings[:2]:
                lines += [f"소제목: {heading}", paragraph()]
        else:
            lines += ["소제목: " + req.NO_HEADING_TEXT, paragraph()]
        if mode == "blocked" and index == 0 and spec.kind != req.IMP_TITLE:
            lines.append("문단: 직접 써 보니 정말 만족스러웠어요.")
        if not (mode == "truncated" and index == len(request.items) - 1):
            lines.append(f"[[끝 {spec.number}]]")
    return "\n".join(lines)


__all__ = [
    "Answer", "AssistProvider", "ERROR_CODE_UNAVAILABLE", "FAILURE_KINDS", "FAKE_MODES", "FAIL_BUSY", "FAIL_CANCELLED", "FAIL_EMPTY", "FAIL_ERROR", "FAIL_NO_KEY", "FAIL_OFFLINE", "FAIL_PRECHECK",
    "FAIL_QUOTA", "FAIL_TIMEOUT", "FAIL_UNAVAILABLE", "FakeAssistant", "Failure", "NullAssistant", "ask_once", "from_denied", "normalize",
]
