"""텔레그램 1단계 상태 기계 — 접속·파일·시계 없이 값만으로 돈다(결정 D-1174, 설계 docs/TELEGRAM_NLP.md §1·§4·§6·§8).

지키는 것:
  · 허용 목록(chat id, 1:1 채팅만) 밖 메시지는 답장 없이 조용히 무시한다. 허용 확인이 다른 모든 처리보다 먼저다.
  · 승인/반려는 단추로만 받는다. 단추는 명령마다 다른 `command_id` 를 품고 한 번 쓰면 만료된다(다시 눌러도 두 번 실행되지 않는다).
  · 확인 대기는 24시간이 지나면 만료되고, 오래된(24시간 넘은) 메시지는 실행하지 않는다.
  · 규칙 명령(`/상태`·`/도움`·`/취소`)은 AI 없이 동작한다. 그 밖의 글은 자연어 해석이 아직 꺼져 있음을 알리고 규칙 명령으로 안내한다(2단계 전 fallback).
  · 메시지 원문·토큰을 상태에 남기지 않는다. 남는 것은 chat id·확인 대기 요약(호출하는 쪽이 가린 글)·시각·결정된 command_id 뿐이다.
"""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field

CONFIRM_TTL_SECONDS = 24 * 60 * 60          # 확인 대기 만료(설계 §6 시작값 24시간)
OLD_MESSAGE_SECONDS = 24 * 60 * 60          # 이보다 오래된 메시지는 실행하지 않는다(설계 §1)
MAX_SUMMARY_CHARS = 1000                    # 확인 메시지에 싣는 요약 상한
MAX_PENDING = 20                            # 확인 대기 상한 — 넘으면 새 확인을 만들지 않는다
MAX_DECIDED_KEPT = 200                      # 결정된 command_id 를 기억하는 상한(중복 단추 방어)
COMMAND_ID = re.compile(r"[0-9a-f]{16}")
_KIND = re.compile(r"[a-z][a-z0-9_]{0,39}")

HELP_TEXT = ("쓸 수 있는 명령이에요.\n"
             "/상태 — 지금 상태와 확인 대기 중인 일을 알려 드려요.\n"
             "/도움 — 이 안내를 다시 보여 드려요.\n"
             "/취소 — 확인 대기 중인 일을 모두 취소해요.\n"
             "승인·반려는 확인 메시지의 단추로만 해 주세요.")
FALLBACK_TEXT = ("아직 자연어 해석은 꺼져 있어요. 지금은 규칙 명령만 받아요.\n" + HELP_TEXT)
OLD_TEXT = "오래된 요청이라 건너뛰었어요. 필요하면 다시 보내 주세요."
EXPIRED_TEXT = "확인 시간이 지나 만료됐어요. 실행하지 않았어요."
DONE_TEXT = "이미 처리된 확인이에요. 다시 실행하지 않았어요."


@dataclass(frozen=True)
class Pending:
    """확인 대기 하나 — 단추가 품는 `command_id` 와 만료 시각(초, 벽시계)."""
    command_id: str
    kind: str
    summary: str
    chat_ids: tuple
    created_at: float
    expires_at: float
    payload: tuple = ()                     # 승인 시 실행할 구조화 명령 (key, value) 쌍 — 원문은 넣지 않는다


@dataclass(frozen=True)
class Decision:
    """운영자가 단추로 정한 결과 — 실행은 호출하는 쪽 몫이고, 여기서는 한 번만 나온다."""
    command_id: str
    kind: str
    summary: str
    approved: bool
    payload: tuple = ()


@dataclass(frozen=True)
class Action:
    """텔레그램으로 보낼 것 하나 — `send`(메시지, 단추 선택) 또는 `answer`(단추 눌림 응답)."""
    kind: str
    chat_id: int = 0
    text: str = ""
    command_id: str = ""                    # 비어 있지 않으면 승인/반려 단추를 붙인다
    callback_id: str = ""


@dataclass(frozen=True)
class Update:
    """텔레그램 업데이트 하나를 좁게 읽은 값 — 모르는 칸은 버린다."""
    update_id: int
    chat_id: int
    chat_type: str
    text: str = ""
    callback_id: str = ""
    callback_data: str = ""
    date: float = 0.0


@dataclass
class State:
    """폴링 상태 — 허용 목록·다음 offset·확인 대기·결정된 command_id. 파일 저장은 서비스가 한다."""
    allowed_chat_ids: tuple = ()
    offset: int = 0
    pending: dict = field(default_factory=dict)
    decided: tuple = ()
    registration_until: float = 0.0         # chat id 등록 대기 마감(0 이면 등록 중 아님)
    candidate_chat_id: int = 0              # 등록 대기 중 받은 첫 1:1 chat id(운영자 확인 전에는 허용 목록이 아니다)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def parse_update(raw):
    """Bot API 업데이트(dict) → `Update` 또는 None(모양이 틀리면 버린다 — 서버 글은 데이터다)."""
    if not isinstance(raw, dict) or not _is_int(raw.get("update_id")):
        return None
    message = raw.get("message")
    callback = raw.get("callback_query")
    if isinstance(callback, dict):
        message = callback.get("message")
        data = callback.get("data")
        callback_id = callback.get("id")
        if not isinstance(data, str) or not isinstance(callback_id, str) or not callback_id:
            return None
    else:
        data, callback_id = "", ""
    if not isinstance(message, dict):
        return None
    chat = message.get("chat")
    if not isinstance(chat, dict) or not _is_int(chat.get("id")) or not isinstance(chat.get("type"), str):
        return None
    text = message.get("text")
    date = message.get("date")
    return Update(update_id=raw["update_id"], chat_id=chat["id"], chat_type=chat["type"],
                  text=text if isinstance(text, str) else "", callback_id=callback_id, callback_data=data,
                  date=float(date) if _is_int(date) else 0.0)


def allowed(state, update):
    """허용 목록 안의 1:1 채팅인가 — 그룹 채팅은 허용 목록에 있어도 받지 않는다(설계 §2)."""
    return update.chat_type == "private" and update.chat_id in state.allowed_chat_ids


def new_pending(state, *, kind, summary, now, command_id=None, payload=()):
    """확인 대기 하나를 만들어 상태에 넣는다 → `Pending`. 허용 목록이 비었거나 대기가 가득 차면 ValueError."""
    if not state.allowed_chat_ids:
        raise ValueError("허용 목록이 비어 있어 확인을 보낼 곳이 없다")
    if not isinstance(kind, str) or _KIND.fullmatch(kind) is None:
        raise ValueError("확인 종류의 모양이 올바르지 않다")
    prune(state, now)
    if len(state.pending) >= MAX_PENDING:
        raise ValueError("확인 대기가 가득 찼다")
    command_id = command_id or secrets.token_hex(8)
    if COMMAND_ID.fullmatch(command_id) is None or command_id in state.pending or command_id in state.decided:
        raise ValueError("command_id 의 모양이 틀리거나 이미 썼다")
    text = str(summary).strip()[:MAX_SUMMARY_CHARS]
    if not text:
        raise ValueError("확인 요약이 비어 있다")
    pending = Pending(command_id, kind, text, tuple(state.allowed_chat_ids), float(now), float(now) + CONFIRM_TTL_SECONDS, tuple(payload))
    state.pending[command_id] = pending
    return pending


def prune(state, now):
    """만료된 확인 대기를 지운다 → 지운 command_id 목록."""
    gone = [key for key, item in state.pending.items() if now >= item.expires_at]
    for key in gone:
        del state.pending[key]
    return gone


def _remember_decided(state, command_id):
    state.decided = (state.decided + (command_id,))[-MAX_DECIDED_KEPT:]


def _handle_callback(state, update, now):
    parts = update.callback_data.split(":")
    if len(parts) != 3 or parts[0] != "tg1" or parts[1] not in ("approve", "reject") or COMMAND_ID.fullmatch(parts[2]) is None:
        return [Action("answer", callback_id=update.callback_id, text="알 수 없는 단추예요.")], []
    command_id = parts[2]
    pending = state.pending.get(command_id)
    if pending is None:
        text = DONE_TEXT if command_id in state.decided else EXPIRED_TEXT
        return [Action("answer", callback_id=update.callback_id, text=text)], []
    if update.chat_id not in pending.chat_ids:
        return [], []                       # 확인을 보낸 채팅이 아니면 조용히 무시한다
    del state.pending[command_id]
    _remember_decided(state, command_id)
    if now >= pending.expires_at:
        return [Action("answer", callback_id=update.callback_id, text=EXPIRED_TEXT)], []
    approved = parts[1] == "approve"
    word = "승인" if approved else "반려"
    actions = [Action("answer", callback_id=update.callback_id, text=f"{word}했어요."),
               Action("send", chat_id=update.chat_id, text=f"{word}했어요: {pending.summary}")]
    return actions, [Decision(command_id, pending.kind, pending.summary, approved, pending.payload)]


RULE_COMMANDS = ("/상태", "/status", "/도움", "/help", "/start", "/취소", "/cancel")


def is_rule_command(text):
    stripped = str(text).strip()
    if not stripped:
        return False
    return stripped.split()[0].split("@", 1)[0] in RULE_COMMANDS


def handle_update(state, update, *, now, status_text=""):
    """업데이트 하나 처리 → (보낼 것 목록, 결정 목록). 허용 목록 밖·그룹 채팅은 빈 목록(조용히 무시)."""
    if not allowed(state, update):
        return [], []
    if update.callback_id:
        return _handle_callback(state, update, now)
    if update.date and now - update.date > OLD_MESSAGE_SECONDS:
        return [Action("send", chat_id=update.chat_id, text=OLD_TEXT)], []
    command = update.text.strip().split()[0] if update.text.strip() else ""
    command = command.split("@", 1)[0]
    if command in ("/상태", "/status"):
        prune(state, now)
        lines = [status_text.strip()] if status_text.strip() else []
        lines.append(f"확인 대기 중인 일: {len(state.pending)}건")
        for item in sorted(state.pending.values(), key=lambda pending: pending.created_at):
            lines.append(f"- {item.summary}")
        return [Action("send", chat_id=update.chat_id, text="\n".join(lines))], []
    if command in ("/도움", "/help", "/start"):
        return [Action("send", chat_id=update.chat_id, text=HELP_TEXT)], []
    if command in ("/취소", "/cancel"):
        count = len(state.pending)
        for command_id in list(state.pending):
            _remember_decided(state, command_id)
        state.pending.clear()
        text = f"확인 대기 중인 일 {count}건을 취소했어요." if count else "취소할 확인 대기 중인 일이 없어요."
        return [Action("send", chat_id=update.chat_id, text=text)], []
    return [Action("send", chat_id=update.chat_id, text=FALLBACK_TEXT)], []


__all__ = ["Action", "CONFIRM_TTL_SECONDS", "Decision", "FALLBACK_TEXT", "HELP_TEXT", "MAX_DECIDED_KEPT", "MAX_PENDING",
           "MAX_SUMMARY_CHARS", "OLD_MESSAGE_SECONDS", "Pending", "RULE_COMMANDS", "State", "Update", "allowed", "handle_update", "is_rule_command",
           "new_pending", "parse_update", "prune"]
