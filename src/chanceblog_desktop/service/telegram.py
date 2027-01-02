"""텔레그램 1단계 서비스 — 알림·승인 단추·규칙 명령의 폴링 한 바퀴(결정 D-1174, 설계 docs/TELEGRAM_NLP.md §8 1단계).

공개 함수(`poll_once`·`notify`·`request_approval`)의 첫 문장은 관문(`require_net("telegram", …)`)이다 —
스위치가 꺼져 있으면 보관소·상태 파일을 건드리기 전에 멈추고 아무것도 보내지 않는다.
봇 토큰은 기존 키 카드 용도(`telegram`)로 자격 증명 관리자에만 두고, 이 모듈은 쓸 때만 꺼내 짧게 쓴다.
상태(허용 목록·offset·확인 대기)는 데이터 폴더의 `telegram.json` 에 남겨 재시작 뒤에도 이어진다.
chat id 등록은 운영자가 화면에서 시작(`begin_registration`)하고, 그 뒤 받은 첫 1:1 메시지의 chat id를
운영자가 확인(`confirm_registration`)해야 허용 목록에 오른다 — 남이 먼저 보내도 등록되지 않는다.
자연어 AI 해석·자동 발행은 이 단계에 없다(규칙 명령 fallback까지만).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .. import capabilities
from ..errors import AppError
from ..security.mask import mask
from ..telegram import core, nlp
from . import connections, external, telegram_identity
from .context import expected_telegram_bot, write_json

PURPOSE = "telegram"
FILE_NAME = "telegram.json"
SCHEMA = 1
REGISTRATION_SECONDS = 10 * 60              # chat id 등록 대기 시간
STATUS_TEXT = "텔레그램 연결이 켜져 있어요. 자동 발행은 꺼져 있어요."
_TOKEN_SHAPE = re.compile(r"[0-9]{5,16}:[A-Za-z0-9_-]{20,64}")   # 봇 토큰 모양 — 알림·요약에 섞여도 보내기 전에 가린다


def _clean(text):
    return _TOKEN_SHAPE.sub("[가려짐]", mask(str(text)))


@dataclass(frozen=True)
class PollResult:
    """폴링 한 바퀴 결과 — 결정(승인/반려)은 호출하는 쪽이 실행하고, 여기서는 한 번만 나온다."""
    decisions: tuple = ()
    handled: int = 0                        # 허용 목록 안에서 처리한 업데이트 수
    ignored: int = 0                        # 허용 목록 밖·모양이 틀려 무시한 수(답장 없음)
    offset: int = 0


def _path(ctx):
    return Path(ctx.workspace.root) / FILE_NAME


def _invalid(why):
    return AppError("TELEGRAM_STATE_INVALID", detail=why)


def load_state(ctx):
    """상태 파일 읽기 — 없으면 빈 상태, 깨졌으면 고치거나 지우지 않고 TELEGRAM_STATE_INVALID."""
    path = _path(ctx)
    if not path.exists():
        return core.State()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise _invalid(f"상태 파일을 읽지 못했다({type(error).__name__})") from None
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise _invalid("상태 파일의 구조 버전이 다르다")
    allowed = raw.get("allowed_chat_ids")
    offset = raw.get("offset")
    pending_raw = raw.get("pending")
    decided = raw.get("decided")
    if (not isinstance(allowed, list) or not all(isinstance(item, int) and not isinstance(item, bool) and item > 0 for item in allowed)
            or not isinstance(offset, int) or isinstance(offset, bool) or offset < 0
            or not isinstance(pending_raw, list) or not isinstance(decided, list)
            or not all(isinstance(item, str) and core.COMMAND_ID.fullmatch(item) for item in decided)):
        raise _invalid("상태 파일의 칸 모양이 틀리다")
    pending = {}
    for item in pending_raw:
        if not isinstance(item, dict):
            raise _invalid("확인 대기 칸의 모양이 틀리다")
        command_id, kind, summary = item.get("command_id"), item.get("kind"), item.get("summary")
        chat_ids, created, expires = item.get("chat_ids"), item.get("created_at"), item.get("expires_at")
        if (not isinstance(command_id, str) or core.COMMAND_ID.fullmatch(command_id) is None or command_id in pending
                or not isinstance(kind, str) or not isinstance(summary, str) or not summary
                or not isinstance(chat_ids, list) or not chat_ids
                or not all(isinstance(chat, int) and not isinstance(chat, bool) and chat > 0 for chat in chat_ids)
                or not isinstance(created, (int, float)) or not isinstance(expires, (int, float))):
            raise _invalid("확인 대기 칸의 모양이 틀리다")
        payload_raw = item.get("payload", [])
        if (not isinstance(payload_raw, list)
                or not all(isinstance(pair, list) and len(pair) == 2 and all(isinstance(v, str) for v in pair) for pair in payload_raw)):
            raise _invalid("확인 대기 payload 칸의 모양이 틀리다")
        pending[command_id] = core.Pending(command_id, kind, summary[:core.MAX_SUMMARY_CHARS], tuple(chat_ids),
                                           float(created), float(expires), tuple(tuple(pair) for pair in payload_raw))
    registration_until = raw.get("registration_until", 0)
    candidate = raw.get("candidate_chat_id", 0)
    if not isinstance(registration_until, (int, float)) or not isinstance(candidate, int) or isinstance(candidate, bool):
        raise _invalid("등록 대기 칸의 모양이 틀리다")
    return core.State(allowed_chat_ids=tuple(dict.fromkeys(allowed)), offset=offset, pending=pending,
                      decided=tuple(decided[-core.MAX_DECIDED_KEPT:]), registration_until=float(registration_until),
                      candidate_chat_id=candidate)


def state_file_exists(ctx):
    """상태 파일 `telegram.json` 이 있는지만 본다 — 없으면 만들지 않고 거짓(읽기 전용)."""
    return _path(ctx).is_file()


def save_state(ctx, state):
    """상태 파일 쓰기 — 토큰·메시지 원문은 넣지 않는다."""
    write_json(_path(ctx), {
        "schema": SCHEMA,
        "allowed_chat_ids": list(state.allowed_chat_ids),
        "offset": state.offset,
        "pending": [{"command_id": item.command_id, "kind": item.kind, "summary": item.summary,
                     "chat_ids": list(item.chat_ids), "created_at": item.created_at, "expires_at": item.expires_at,
                     "payload": [list(pair) for pair in item.payload]}
                    for item in sorted(state.pending.values(), key=lambda pending: pending.created_at)],
        "decided": list(state.decided),
        "registration_until": state.registration_until,
        "candidate_chat_id": state.candidate_chat_id,
    })


# ---- chat id 등록(운영자 확인) ----------------------------------------------------------------------------------------------------
def begin_registration(ctx, *, now=None):
    """등록 대기 시작 — 이 뒤 10분 안에 받은 첫 1:1 메시지의 chat id가 후보가 된다(허용 목록 등록은 확인 뒤)."""
    state = load_state(ctx)
    state.registration_until = (ctx.now().timestamp() if now is None else float(now)) + REGISTRATION_SECONDS
    state.candidate_chat_id = 0
    save_state(ctx, state)
    return state.registration_until


def confirm_registration(ctx, chat_id):
    """후보 chat id를 운영자가 확인해 허용 목록에 올린다 — 후보와 다르면 거절한다."""
    state = load_state(ctx)
    if not state.candidate_chat_id or chat_id != state.candidate_chat_id:
        raise AppError("TELEGRAM_NOT_CONNECTED", detail="확인할 chat id 후보가 없거나 다르다")
    if chat_id not in state.allowed_chat_ids:
        state.allowed_chat_ids = state.allowed_chat_ids + (chat_id,)
    state.registration_until = 0.0
    state.candidate_chat_id = 0
    save_state(ctx, state)
    return state.allowed_chat_ids


def register_chat_id(ctx, chat_id):
    """운영자가 직접 확인한 chat id를 허용 목록에 올린다(1:1 채팅의 양수 id만)."""
    if not isinstance(chat_id, int) or isinstance(chat_id, bool) or chat_id <= 0:
        raise AppError("TELEGRAM_NOT_CONNECTED", detail="chat id는 1:1 채팅의 양수 번호여야 한다")
    state = load_state(ctx)
    if chat_id not in state.allowed_chat_ids:
        state.allowed_chat_ids = state.allowed_chat_ids + (chat_id,)
        save_state(ctx, state)
    return state.allowed_chat_ids


# ---- 봇 만들기 --------------------------------------------------------------------------------------------------------------------
def _token(ctx, keystore=None):
    store = keystore if keystore is not None else ctx.get_keystore()
    entry = connections.primary_entry(connections.load(ctx), PURPOSE)
    if entry is None:
        raise AppError("TELEGRAM_NOT_CONNECTED", detail="텔레그램 봇 토큰 항목이 없다")
    fields = store.get(entry.ref)
    if fields is None or "bot_token" not in fields:
        raise AppError("TELEGRAM_NOT_CONNECTED", detail="보관소에 봇 토큰이 없다")
    return fields.to_dict()["bot_token"]


def make_bot(ctx, *, net=None, keystore=None):
    """Bot API 어댑터 — 관문이 첫 문장이다. `net` 을 주지 않으면 꽂힌 어댑터 공장을 쓴다(꺼진 빌드는 꽂힌 것이 없다).
    기대 봇 이름(`CHANCEBLOG_TELEGRAM_BOT_USERNAME`)이 설정돼 있으면 **보내기 전에** `getMe` 로 봇 이름을 확인한다 — 다르면 `TELEGRAM_NOT_CONNECTED` 로 막고 아무것도 보내지 않는다(같은 봇 값은 지문으로 기억해 다시 부르지 않는다 — `telegram_identity.py`)."""
    capabilities.require_net("telegram", "텔레그램 연결")
    from ..telegram.client import BotApi
    client = net if net is not None else external.telegram_adapter()
    value = _token(ctx, keystore)
    bot = BotApi(client, value)
    telegram_identity.verify(bot, value, expected_telegram_bot(ctx.env))        # 설정된 경우에만 getMe 한 번(발송 전 확인)
    return bot


def _send_actions(bot, actions):
    for action in actions:
        if action.kind == "send":
            bot.send_message(action.chat_id, action.text, command_id=action.command_id)
        elif action.kind == "answer":
            bot.answer_callback(action.callback_id, action.text)


def _handle(ctx, state, update, moment, interpreter, blog_ids, naver_blog_ids):
    """규칙 명령·단추는 1단계 그대로. 자연어는 해석기가 꽂혔을 때만 해석한다 — 해석기는 AI 직접 호출 스위치가 켜진 경우에만 호출하는 쪽이 꽂는다."""
    natural = (core.allowed(state, update) and not update.callback_id and update.text.strip()
               and not core.is_rule_command(update.text)
               and not (update.date and moment - update.date > core.OLD_MESSAGE_SECONDS))
    if not natural or interpreter is None:
        return core.handle_update(state, update, now=moment, status_text=STATUS_TEXT)
    try:
        raw = interpreter(nlp.build_prompt(update.text, blog_ids=blog_ids))
    except Exception:
        return [core.Action("send", chat_id=update.chat_id, text="해석에 실패했어요.\n" + core.HELP_TEXT)], []
    result = nlp.parse_command(raw, blog_ids=blog_ids, naver_blog_ids=naver_blog_ids)
    if isinstance(result, nlp.Rejected):
        return [core.Action("send", chat_id=update.chat_id, text=result.reason)], []
    if result.intent == "unknown":
        return [core.Action("send", chat_id=update.chat_id, text=nlp.UNKNOWN_TEXT)], []
    if result.missing:
        ask = nlp.MISSING_ASK.get(result.missing[0], "조금 더 알려 주세요.")
        return [core.Action("send", chat_id=update.chat_id, text=ask)], []
    if result.read_only:
        text = STATUS_TEXT if result.intent == "status_query" else core.HELP_TEXT
        return [core.Action("send", chat_id=update.chat_id, text=text)], []
    if result.intent == "cancel":
        return core.handle_update(state, core.Update(update.update_id, update.chat_id, update.chat_type,
                                                     text="/취소", date=update.date), now=moment, status_text=STATUS_TEXT)
    # 쓰기 의도 — 승인/반려 단추를 거치기 전에는 실행하지 않는다.
    payload = (("intent", result.intent),) + result.params
    summary = nlp.confirm_text(result)
    if result.intent == "publish_prepare":
        # 발행 경로는 계획으로 정규화한다(D-1177): 네이버 반자동, Blogger·Pages 초안/새 가지까지만.
        from . import publish_path
        try:
            plan = publish_path.plan_publish(result.param("draft_id"), result.param("target_blog"),
                                             result.param("publish_mode"))
        except AppError:
            return [core.Action("send", chat_id=update.chat_id,
                                text="발행 대상을 확인하지 못했어요. 글 번호와 블로그를 다시 알려 주세요.")], []
        payload, summary = plan.payload, plan.summary
    try:
        pending = core.new_pending(state, kind=result.intent, summary=_clean(summary),
                                   now=moment, payload=payload)
    except ValueError as error:
        return [core.Action("send", chat_id=update.chat_id, text=str(error))], []
    text = f"확인해 주세요:\n{pending.summary}\n24시간 안에 단추를 눌러 주세요. 시간이 지나면 실행하지 않아요."
    return [core.Action("send", chat_id=update.chat_id, text=text, command_id=pending.command_id)], []


# ---- 공개 함수 --------------------------------------------------------------------------------------------------------------------
def poll_once(ctx, *, bot=None, net=None, keystore=None, now=None, interpreter=None, blog_ids=(), naver_blog_ids=()):
    """긴 폴링 한 바퀴 — 받은 업데이트를 순서대로 처리하고 결정을 돌려준다. 중복 업데이트는 offset으로 건너뛴다."""
    capabilities.require_net("telegram", "텔레그램 연결")
    bot = bot if bot is not None else make_bot(ctx, net=net, keystore=keystore)
    state = load_state(ctx)
    moment = ctx.now().timestamp() if now is None else float(now)
    decisions, handled, ignored = [], 0, 0
    for raw in bot.get_updates(state.offset):
        update = core.parse_update(raw)
        if update is None:
            ignored += 1
            continue
        if update.update_id < state.offset:
            ignored += 1                    # 이미 처리한 업데이트 — 다시 실행하지 않는다
            continue
        state.offset = update.update_id + 1
        if (state.registration_until and moment <= state.registration_until and not state.candidate_chat_id
                and update.chat_type == "private" and not update.callback_id):
            state.candidate_chat_id = update.chat_id   # 후보로만 적는다 — 운영자 확인 전에는 허용 목록이 아니다
            ignored += 1
            save_state(ctx, state)
            continue
        actions, found = _handle(ctx, state, update, moment, interpreter, blog_ids, naver_blog_ids)
        if core.allowed(state, update):
            handled += 1
        else:
            ignored += 1
        _send_actions(bot, actions)
        decisions.extend(found)
        save_state(ctx, state)              # 업데이트마다 남겨 같은 결정이 두 번 나오지 않게 한다
    core.prune(state, moment)
    save_state(ctx, state)
    return PollResult(tuple(decisions), handled, ignored, state.offset)


def notify(ctx, text, *, bot=None, net=None, keystore=None):
    """허용 목록의 채팅으로 알림 하나 — 보낸 채팅 수를 돌려준다. 비밀 모양은 가리고 보낸다."""
    capabilities.require_net("telegram", "텔레그램 알림")
    bot = bot if bot is not None else make_bot(ctx, net=net, keystore=keystore)
    state = load_state(ctx)
    if not state.allowed_chat_ids:
        raise AppError("TELEGRAM_NOT_CONNECTED", detail="허용 목록이 비어 있어 알림을 보낼 곳이 없다")
    shown = _clean(str(text).strip())
    if not shown:
        raise AppError("TELEGRAM_NOT_CONNECTED", detail="알림 글이 비어 있다")
    for chat_id in state.allowed_chat_ids:
        bot.send_message(chat_id, shown)
    return len(state.allowed_chat_ids)


def request_approval(ctx, *, kind, summary, payload=(), bot=None, net=None, keystore=None, now=None):
    """확인 메시지(요약 + 승인/반려 단추)를 보내고 확인 대기를 남긴다 → command_id. 실행은 단추 결정 뒤 호출하는 쪽 몫이다."""
    capabilities.require_net("telegram", "텔레그램 승인 요청")
    bot = bot if bot is not None else make_bot(ctx, net=net, keystore=keystore)
    state = load_state(ctx)
    moment = ctx.now().timestamp() if now is None else float(now)
    try:
        pending = core.new_pending(state, kind=kind, summary=_clean(str(summary)), now=moment, payload=tuple(payload))
    except ValueError as error:
        raise AppError("TELEGRAM_NOT_CONNECTED", detail=str(error)) from None
    save_state(ctx, state)
    text = f"확인해 주세요: {pending.summary}\n24시간 안에 단추를 눌러 주세요. 시간이 지나면 실행하지 않아요."
    for chat_id in pending.chat_ids:
        bot.send_message(chat_id, text, command_id=pending.command_id)
    return pending.command_id


