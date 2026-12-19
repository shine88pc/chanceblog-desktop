"""텔레그램 Bot API 어댑터 — 접속은 접속 틀(`net/client.py`)의 `telegram` 용도 한 길로만 나간다(결정 D-1174).

봇 토큰은 Bot API 규칙상 주소 길(`/bot<토큰>/<메서드>`)에 들어간다. 그래서:
  · 토큰은 이 객체의 `repr` 에 없고, 오류 문구·세부에도 넣지 않는다(상태 코드만 적는다).
  · 접속 기록에는 표의 길 이름(`/bot<토큰>/getUpdates` 같은 자리표시)만 남는다 — 실제 길은 기록되지 않는다.
  · 메서드는 넷뿐이다: `getUpdates`(긴 폴링)·`sendMessage`(알림·확인 단추)·`answerCallbackQuery`(단추 응답)·`getMe`(연결 시험, D-1179).
스위치가 꺼져 있으면 접속 틀 관문(`require_net`)이 접속 전에 거절한다. 재시도는 하지 않는다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from ..errors import AppError
from ..net.endpoints import TELEGRAM_HOST
from .core import MAX_SUMMARY_CHARS

TOKEN_SHAPE = re.compile(r"[0-9]{5,16}:[A-Za-z0-9_-]{20,64}")
POLL_TIMEOUT_SECONDS = 25                   # 긴 폴링 대기 — 접속 틀 총 시간(40초)보다 짧다
MAX_TEXT_CHARS = 3500                       # 텔레그램 메시지 상한(4096자)보다 짧게 자른다
_METHODS = ("getUpdates", "sendMessage", "answerCallbackQuery", "getMe")


@dataclass(repr=False)
class BotApi:
    """Bot API 한 벌 — `net` 은 `NetClient`(시험은 가짜), `token` 은 보관소에서 꺼낸 봇 토큰(짧게 쓰고 버린다)."""
    net: object
    token: str = field(repr=False)

    def __post_init__(self):
        if not isinstance(self.token, str) or TOKEN_SHAPE.fullmatch(self.token) is None:
            raise AppError("TELEGRAM_NOT_CONNECTED", detail="봇 토큰의 모양이 올바르지 않다")

    def __repr__(self):
        return "BotApi(토큰 가려짐)"

    def _call(self, method, payload):
        if method not in _METHODS:
            raise ValueError("허용하지 않는 Bot API 메서드")
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        url = f"https://{TELEGRAM_HOST}/bot{self.token}/{method}"
        response = self.net.request("telegram", "POST", url, body=body)
        try:
            data = response.json()
        except AppError:
            raise AppError("TELEGRAM_API_FAILED", {"상태": str(response.status)}, detail=f"{method}:답 모양이 틀리다") from None
        if response.status != 200 or not isinstance(data, dict) or data.get("ok") is not True or "result" not in data:
            # 서버가 보낸 설명 글은 옮기지 않는다(토큰·개인정보가 섞일 수 있다) — 상태 코드만 적는다
            raise AppError("TELEGRAM_API_FAILED", {"상태": str(response.status)}, detail=f"{method}:ok 아님")
        return data["result"]

    def get_me(self):
        """연결 시험 한 번 — 봇 정보 dict 를 돌려준다(호출하는 쪽은 성공 여부만 쓰고 내용은 버린다)."""
        result = self._call("getMe", {})
        if not isinstance(result, dict):
            raise AppError("TELEGRAM_API_FAILED", {"상태": "200"}, detail="getMe:객체가 아니다")
        return result

    def get_updates(self, offset):
        """긴 폴링 한 번 → 업데이트 목록(원본 dict 목록, 읽기는 `core.parse_update`)."""
        result = self._call("getUpdates", {"offset": int(offset), "timeout": POLL_TIMEOUT_SECONDS,
                                           "allowed_updates": ["message", "callback_query"]})
        if not isinstance(result, list):
            raise AppError("TELEGRAM_API_FAILED", {"상태": "200"}, detail="getUpdates:목록이 아니다")
        return result

    def send_message(self, chat_id, text, *, command_id=""):
        """메시지 하나 — `command_id` 가 있으면 승인/반려 단추를 붙인다."""
        payload = {"chat_id": int(chat_id), "text": str(text)[:MAX_TEXT_CHARS]}
        if command_id:
            payload["reply_markup"] = {"inline_keyboard": [[
                {"text": "승인", "callback_data": f"tg1:approve:{command_id}"},
                {"text": "반려", "callback_data": f"tg1:reject:{command_id}"},
            ]]}
        return self._call("sendMessage", payload)

    def answer_callback(self, callback_id, text=""):
        """단추 눌림 응답 — 짧은 안내만 싣는다."""
        return self._call("answerCallbackQuery", {"callback_query_id": str(callback_id),
                                                  "text": str(text)[:MAX_SUMMARY_CHARS]})


__all__ = ["BotApi", "MAX_TEXT_CHARS", "POLL_TIMEOUT_SECONDS", "TOKEN_SHAPE"]
