"""AI 글 보완 직접 호출 공급자(Gemini) — AI-2b, 결정 D-1202.

`assist/provider.py` 의 `AssistProvider` 규약(`ask(request, cancel)`)을 따르는 **실제 호출 공급자**다. 화면 어댑터(`ui/assist_adapter.py` 의
`ServiceAssistProvider`)는 이 객체의 `available` 이 참일 때만 직접 길로 가고, 요청서 만들기·보내기 직전 점검(`request.recheck`)·답 읽기·관문은
`ask_once` 와 `assist/reply.py` 가 그대로 맡는다(이 모듈은 요청서를 만들지 않고, 받은 답을 해석하지도 않는다 — 보낸 글과 받은 답만 옮긴다).

안전 경계:
  · **스위치 두 겹, 기본 꺼짐** — 이 객체는 `capabilities.AI_ASK_DIRECT` 가 참일 때만 만들어진다(소스 상수, 기본 False — 설정·환경·명령줄에 켜는 길이 없다).
    네트워크 요청은 접속 틀(`net/client.py`)의 관문 `require_net("ai_assist", …)` 를 다시 지나므로 `NET_AI_ASSIST`(연결 시험용, D-1179)도 참이어야 나간다.
    스위치가 꺼져 있으면 이 모듈은 아무것도 부르지 않는다.
  · **한 번의 부탁 = 바깥 호출 한 번** — 재시도 0, 다른 키로 바뀌지 않는다(제공자 `no_retry`·`ROTATION_NEVER`, D-1111). 부르기 전에 `QuotaGuard` 에서 몫을 잡고
    (`critical` — 사용자가 단추를 눌러 부르는 호출), 결과를 그대로 알린다(장부·한도 창).
  · **키는 보관소에서 꺼낸 자리에서만 쓴다** — 접속 표가 정한 키 머리글 한 곳에만 실리고, 반환 값·예외 문장·`repr`·기록에 없다.
    키가 없거나 인증이 거절되면 빈 `code` 만 담은 거절 값(`no_key`·`auth_failed`)을 돌려준다.
  · **실패는 종류만** — `ask_once` 가 이 값(`code`·`degraded`·`retry_at` 모양)을 `Failure` 로 바꾸고, 화면 문장은 `assist/messages.py` 가 정한다.
    `no_key`/`auth_failed` → 키 없음, `rate_limited`/`exhausted` → 한도 초과(429), `busy` → 바쁨, `offline` → 인터넷 없음, `disabled` → 연결 꺼짐(복사 길).
  · **응답은 키 모양 글이 섞였는지 본다** — `security.scan.has_secret` 이 참이면 답을 쓰지 않는다(빈 결과로 닫는다).
"""
from __future__ import annotations

import dataclasses
import json

from .. import capabilities
from ..errors import AppError
from ..security import scan
from . import connections, external, quota
from .context import make_context

MODEL = "gemini-3.5-flash-lite"                    # 접속 표의 다섯 모델 가운데 무료 경량 모델(연결 시험과 같은 모델)
HOST = "generativelanguage.googleapis.com"
MAX_OUTPUT_TOKENS = 8192
TEMPERATURE = 0.4
CALL_KIND = "assist_draft"
SAFETY_FINISH = frozenset({"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "IMAGE_SAFETY", "RECITATION"})
MAX_TOKENS = 1_000_000_000


@dataclasses.dataclass(frozen=True, repr=False)
class Refused:
    """바깥 호출 없이 끝냈거나 호출이 실패한 이유 — `assist.provider.normalize` 가 읽는 모양(`code`·`degraded`·`retry_at`)만 가진다. 글·키는 없다."""
    code: str
    degraded: bool = True
    retry_at: object = None

    def __repr__(self):
        return f"Refused(code={self.code!r})"


def url_for(model=MODEL):
    """요청 주소 — 접속 표(`net/endpoints.py`)의 `ai_assist` 길(모델 이름표 다섯 밖은 접속 틀이 거절한다)."""
    return f"https://{HOST}/v1beta/models/{model}:generateContent"


def _field_value(fields, name):
    """보관소 값 묶음(사전 또는 `to_dict` 를 가진 값)에서 한 칸만 꺼낸다 — 없거나 이상하면 빈 글."""
    try:
        values = dict(fields.to_dict()) if hasattr(fields, "to_dict") else dict(fields)
    except Exception:
        return ""
    value = values.get(name) if isinstance(values, dict) else ""
    return value if isinstance(value, str) else ""


def _cancelled(cancel):
    if cancel is None:
        return False
    try:
        return bool(cancel())
    except Exception:
        return True


def _answer_of(payload):
    """응답 JSON → (답 글, 안전 차단인가, 토큰 합계 또는 None). 응답의 다른 칸(모델 말·안전 사유 글)은 읽지 않는다."""
    if not isinstance(payload, dict):
        return "", True, None
    feedback = payload.get("promptFeedback")
    blocked = isinstance(feedback, dict) and bool(feedback.get("blockReason"))
    candidates = payload.get("candidates")
    parts = []
    if isinstance(candidates, list):
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            reason = candidate.get("finishReason")
            if isinstance(reason, str) and reason in SAFETY_FINISH:
                blocked = True
            content = candidate.get("content")
            if isinstance(content, dict) and isinstance(content.get("parts"), list):
                for part in content["parts"]:
                    if isinstance(part, dict) and isinstance(part.get("text"), str):
                        parts.append(part["text"])
    usage = payload.get("usageMetadata")
    tokens = usage.get("totalTokenCount") if isinstance(usage, dict) else None
    tokens = tokens if type(tokens) is int and 0 <= tokens <= MAX_TOKENS else None
    return "".join(parts), blocked, tokens


def _auth_problem(response):
    """400·403 응답이 '키가 맞지 않다' 인가 — 제공처 오류 이름(`status`)과 `reason` 만 본다(응답 글은 어디에도 옮기지 않는다)."""
    try:
        data = response.json()
    except Exception:
        return False
    if not isinstance(data, dict):
        return False
    error = data.get("error")
    if not isinstance(error, dict):
        return False
    if error.get("status") in ("UNAUTHENTICATED", "PERMISSION_DENIED"):
        return True
    details = error.get("details")
    if isinstance(details, list) and any(isinstance(item, dict) and item.get("reason") == "API_KEY_INVALID" for item in details):
        return True
    return False


class GeminiAssistant:
    """Gemini 직접 호출 공급자 — `assist.provider.AssistProvider` 규약 모양(`name`·`available`·`ask`). `repr` 에 요청서·키가 없다."""
    name = "gemini"
    available = True

    def __init__(self, *, data_dir=None, context_factory=None, model=MODEL, client=None, guard=None):
        self._data_dir = data_dir
        self._factory = context_factory or make_context
        self._model = model if isinstance(model, str) and model else MODEL
        self._client = client              # 시험용 주입 — 없으면 접속 틀 공장(`external.ai_assist_adapter`)에서 만든다
        self._guard = guard                # 시험용 주입 — 없으면 `QuotaGuard(ctx)`

    def __repr__(self):
        return f"GeminiAssistant(model={self._model!r}, available={self.available})"

    def ask(self, request, cancel=None):
        """요청서 글을 Gemini 에 **한 번** 보내고 답 글(`str`) 또는 거절 값(`Refused`)을 돌려준다 — 예외를 내지 않는다."""
        if not capabilities.ai_ask_direct_enabled():
            return Refused("disabled")
        if _cancelled(cancel):
            return Refused("cancelled")
        text = getattr(request, "text", None)
        if not isinstance(text, str) or not text.strip():
            return ""
        if self._client is None and not capabilities.net_ai_assist_enabled():
            return Refused("disabled")
        try:
            ctx = self._factory(data_dir=self._data_dir)
        except Exception:
            return Refused("busy")
        try:
            data = connections.load(ctx)
            entry = connections.primary_entry(data, connections.AI_ASSIST_PURPOSE)
            if entry is None:
                return Refused("no_key")
            fields = ctx.get_keystore().get(entry.ref)
            key = _field_value(fields, "key")
        except Exception:
            return Refused("no_key")
        if not key:
            return Refused("no_key")
        try:
            client = self._client if self._client is not None else external.ai_assist_adapter()
        except AppError:
            return Refused("disabled")
        guard = self._guard if self._guard is not None else quota.QuotaGuard(ctx)
        try:
            lease = guard.acquire(connections.AI_ASSIST_PURPOSE, calls=1, priority=quota.CRITICAL, kind=CALL_KIND, condition={"model": self._model})
        except AppError:
            return Refused("busy")
        if not isinstance(lease, quota.Lease):
            code = getattr(lease, "code", "")
            code = code if isinstance(code, str) and code.isascii() and code.islower() and 1 <= len(code) <= 40 and all(ch.isalnum() or ch == "_" for ch in code) else "busy"
            return Refused(code, retry_at=getattr(lease, "retry_at", None))
        body = json.dumps({"contents": [{"role": "user", "parts": [{"text": text}]}],
                           "generationConfig": {"maxOutputTokens": MAX_OUTPUT_TOKENS, "temperature": TEMPERATURE}},
                          ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            response = client.request("ai_assist", "POST", url_for(self._model), body=body, bearer=key)
        except AppError as error:
            code = getattr(error, "code", "")
            if code == "NETWORK_TIMEOUT":
                self._report(guard, lease, quota.TIMEOUT)
                return Refused("busy")
            if code == "NETWORK_OFFLINE":
                self._report(guard, lease, quota.TRANSIENT)
                return Refused("offline")
            self._report(guard, lease, quota.OTHER_ERROR)
            return Refused("disabled" if code == "NETWORK_DISABLED" else "busy")
        except Exception:
            self._report(guard, lease, quota.OTHER_ERROR)
            return Refused("busy")
        status = getattr(response, "status", 0)
        status = status if type(status) is int else 0
        headers = getattr(response, "headers", None)
        outcome = quota.classify_http(status, headers)
        tokens, used, answer = None, None, ""
        if outcome == quota.OK:
            try:
                answer, blocked, tokens = _answer_of(response.json())
            except Exception:
                answer, blocked, tokens = "", True, None
            if blocked:
                outcome, used, answer = quota.CONTENT_BLOCKED, False, ""
            elif scan.has_secret(answer):
                outcome, used, answer = quota.POLICY_BLOCKED, False, ""
            elif not answer.strip():
                used = False
        elif outcome in (quota.BAD_REQUEST, quota.AUTH_FAILED) and _auth_problem(response):
            outcome = quota.AUTH_FAILED
        result = self._report(guard, lease, outcome, headers=headers, status=status, used_response=used, tokens=tokens)
        if outcome == quota.OK:
            return answer
        if outcome in (quota.CONTENT_BLOCKED, quota.POLICY_BLOCKED):
            return ""
        if outcome == quota.AUTH_FAILED:
            return Refused("auth_failed")
        if outcome in (quota.RATE_LIMITED, quota.QUOTA_EXHAUSTED):
            return Refused("rate_limited", retry_at=getattr(result, "blocked_until", None))
        return Refused("busy")

    @staticmethod
    def _report(guard, lease, outcome, **kwargs):
        try:
            return guard.report(lease, outcome, **kwargs)
        except Exception:
            return None

