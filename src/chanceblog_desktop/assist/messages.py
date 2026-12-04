"""실패·빈 결과·한도·키 없음 문장과 다음 행동 단추 이름 — 설계서 C 절 표와 `docs/AI_REQUEST.md` 9절 표를 코드로 옮긴 것이다(구현 갈래 AI-1b).

모든 문장에서 **글은 바뀌지 않고**, 직접 고치기·검토·승인·올리기는 그대로 간다. 문장은 쉬운 말('-요' 문체)이고 개발 말투가 없다. `프롬프트` 는 화면의 칸 이름이라 그대로 쓴다(D-1109).
화면 배치는 AI-1c 의 몫이다 — 이 파일은 (코드, 문장, 단추 이름들)만 정한다. 문장에 들어가는 값(`n` 같은 숫자·이유 이름)은 칸마다 형이 정해져 있고(`message` 가 검사한다), 걸린 글의 값은 어디에도 들어가지 않는다.
문구가 계획(9절)이라 AI-1c 가 다듬을 수 있지만 뜻(글은 그대로이고 다음 행동은 이것)은 바꾸지 않는다. 순수 계산이다 — 가져오는 것만으로는 아무 일도 일어나지 않는다.
"""
from __future__ import annotations

import dataclasses
import re

from ..content import quality_rules as rules
from . import provider, reply, request as req, session

# ---- 단추 이름 --------------------------------------------------------------------------------------------------------------------------
ACT_COPY = "복사"
ACT_EDIT = "직접 고치기"
ACT_SETTINGS = "설정으로"
ACT_GO_TO_PLACE = "위치로 이동"
ACT_WRITE_PROMPT = "프롬프트에 적기"
ACT_KEEP = "그대로 두기"
ACT_SHORTEN = "줄여 쓰기"
ACT_TRY_LATER = "나중에 다시 보완하기"
ACT_PASTE = "답을 붙여 넣기"
ACT_RECOPY = "요청서 다시 복사"
ACT_VIEW_ONLY = "참고용으로만 보기"
ACT_EXTRA = session.LABEL_EXTRA
ACT_UNDO = "되돌리기"
ACT_SAVE = "저장"
ACT_LEAVE = "저장 안 하고 나가기"
ACT_CONTINUE = "계속 쓰기"
ACT_PRESS_AGAIN = "다시 누르기"
ACT_ASK_AGAIN = "다시 부탁"
ACTIONS = frozenset({ACT_COPY, ACT_EDIT, ACT_SETTINGS, ACT_GO_TO_PLACE, ACT_WRITE_PROMPT, ACT_KEEP, ACT_SHORTEN, ACT_TRY_LATER, ACT_PASTE, ACT_RECOPY, ACT_VIEW_ONLY, ACT_EXTRA, ACT_UNDO,
                     ACT_SAVE, ACT_LEAVE, ACT_CONTINUE, ACT_PRESS_AGAIN, ACT_ASK_AGAIN})

# ---- 상황 코드 --------------------------------------------------------------------------------------------------------------------------
NO_CONNECTION = "no_connection"
NO_KEY = "no_key"
PRECHECK_BLOCKED = "precheck_blocked"
SEND_BLOCKED = "send_blocked"
PRECHECK_HIDDEN = "precheck_hidden"
PRECHECK_SAFETY = "precheck_safety"
PRECHECK_TOO_LONG = "precheck_too_long"
PRECHECK_MISSING = "precheck_missing"
ASK_TOO_LONG = "ask_too_long"
NOTHING_TO_IMPROVE = "nothing_to_improve"
QUOTA_EXHAUSTED = "quota_exhausted"
BUSY = "busy"
OFFLINE = "offline"
EMPTY_RESULT = "empty_result"
CANCELLED = "cancelled"
EMPTY_PASTE = "empty_paste"
NO_ANSWER_FROM_AI = "no_answer_from_ai"
FORMAT_UNREADABLE = "format_unreadable"
PASTE_TOO_LONG = "paste_too_long"
GATE_BLOCKED = "gate_blocked"
ROUNDS_EXHAUSTED = "rounds_exhausted"
MERGE_BLOCKED = "merge_blocked"
SAVE_CONFIRM = "save_confirm"

# 코드 → (문장 틀, 단추들, 카드 코드). 틀의 `{n}` 은 숫자, `{reasons}`·`{reason}` 은 이유 이름, `{limit}` 은 상한이다.
_TABLE = {
    NO_CONNECTION: ("AI 연결 없이도 쓸 수 있어요. 요청서를 복사해서 쓰는 AI 에 붙여 넣으세요. AI 를 안 써도 아래 '직접 고치기' 로 계속할 수 있어요.", (ACT_COPY, ACT_EDIT), provider.ERROR_CODE_UNAVAILABLE),
    NO_KEY: ("앱이 직접 부르려면 키가 필요해요. 설정에서 키를 등록하거나 요청서를 복사해서 쓰세요.", (ACT_SETTINGS, ACT_COPY), ""),
    PRECHECK_BLOCKED: ("요청서에 비밀번호·키·번호처럼 보이는 글이 {n}곳 있어서 요청서를 만들지 않았어요(종류와 위치만 알려 드려요). 그 부분을 고친 뒤 다시 해 주세요.", (ACT_GO_TO_PLACE, ACT_EDIT), ""),
    SEND_BLOCKED: ("보낼 내용에 비밀번호·키·번호처럼 보이는 글이 {n}곳 있어서 보내지 않았어요(종류와 위치만 알려 드려요). 그 부분을 고친 뒤 다시 눌러 주세요.", (ACT_GO_TO_PLACE, ACT_EDIT), ""),       # 설계서 C 표(앱이 직접 보내는 길)의 문장 그대로
    PRECHECK_HIDDEN: ("프롬프트나 적어 둔 사실에 눈에 보이지 않는 글자나 답 표시 모양이 {n}곳 있어서 요청서를 만들지 않았어요. 그 부분을 지운 뒤 다시 해 주세요.", (ACT_GO_TO_PLACE, ACT_EDIT), ""),
    PRECHECK_SAFETY: ("이 글감은 안전 점검에서 멈춘 주제라 AI 요청서를 만들지 않았어요. 글은 그대로예요.", (ACT_EDIT,), ""),
    PRECHECK_TOO_LONG: ("요청서가 너무 길어서 만들지 않았어요({limit}자까지 쓸 수 있어요). 적어 둔 사실이나 프롬프트를 줄여 주세요.", (ACT_SHORTEN, ACT_EDIT), ""),
    PRECHECK_MISSING: ("요청서를 만들 재료가 모자라요. 주제와 핵심 키워드가 있는지 확인해 주세요. 글은 그대로예요.", (ACT_EDIT,), ""),
    ASK_TOO_LONG: ("프롬프트는 {limit}자까지 쓸 수 있어요(지금 {n}자).", (ACT_SHORTEN,), ""),                    # 설계: '프롬프트는 300자까지 쓸 수 있어요(지금 N자).' — 300 은 `request.MAX_ASK_CHARS` 에서 온다
    NOTHING_TO_IMPROVE: ("지금은 보완할 곳이 눈에 띄지 않아요. 부탁할 말을 프롬프트에 적으면 그 말로 요청서를 만들어요.", (ACT_WRITE_PROMPT, ACT_KEEP), ""),
    QUOTA_EXHAUSTED: ("오늘 AI 에 부탁할 수 있는 횟수를 다 썼어요. 내일 다시 열려요. 지금은 요청서를 복사해 쓰시거나 직접 고쳐 주세요.", (ACT_COPY, ACT_EDIT), ""),
    BUSY: ("AI 가 지금 바빠요. 글은 그대로예요. 잠시 뒤 다시 누르거나 직접 고쳐 주세요.", (ACT_PRESS_AGAIN, ACT_EDIT), ""),
    OFFLINE: ("인터넷에 연결되지 않아 보내지 못했어요. 글은 그대로예요.", (ACT_COPY, ACT_EDIT), ""),
    EMPTY_RESULT: ("AI 가 답을 주지 않았어요. 글은 바뀌지 않았어요.", (ACT_ASK_AGAIN, ACT_EDIT), ""),
    CANCELLED: ("취소했어요. 글은 바뀌지 않았어요.", (ACT_ASK_AGAIN, ACT_EDIT), ""),
    EMPTY_PASTE: ("붙여 넣은 글이 비어 있어요. 글은 바뀌지 않았어요.", (ACT_PASTE, ACT_EDIT), ""),
    NO_ANSWER_FROM_AI: ("AI 에서 답을 받지 못했다면 글은 그대로예요. 칸을 비워 두고 직접 고치거나 나중에 다시 해 보세요.", (ACT_EDIT, ACT_TRY_LATER), ""),
    FORMAT_UNREADABLE: ("AI 의 답에서 보완 내용을 찾지 못했어요. 요청서 끝의 '형식' 대로 쓰라고 AI 에게 다시 부탁해 보세요.", (ACT_RECOPY, ACT_VIEW_ONLY), ""),
    PASTE_TOO_LONG: ("붙여 넣은 글이 너무 길어서 읽지 못했어요. 요청서 끝의 '형식' 안의 글만 쓰라고 AI 에게 다시 부탁해 보세요.", (ACT_RECOPY, ACT_VIEW_ONLY), ""),
    GATE_BLOCKED: ("이 제안은 글에 넣을 수 없어요: {reasons}.", (ACT_EXTRA, ACT_UNDO), ""),
    ROUNDS_EXHAUSTED: ("이 글은 추가 보완을 세 번 모두 썼어요. 직접 고치거나 '되돌리기' 로 돌아갈 수 있어요.", (ACT_EDIT, ACT_UNDO), ""),
    MERGE_BLOCKED: ("합쳐 보니 '{reason}' 때문에 다음 단계로 갈 수 없어요.", (ACT_EDIT, ACT_UNDO), ""),
    SAVE_CONFIRM: ("저장하면 AI 반영 전으로 되돌릴 수 없어요.", (ACT_SAVE, ACT_LEAVE, ACT_CONTINUE), ""),
}
CODES = tuple(_TABLE)
_SLOT_NAMES = {"n": "number", "limit": "number", "reasons": "text", "reason": "text"}
_FIXED_SLOTS = {ASK_TOO_LONG: {"limit": req.MAX_ASK_CHARS}, PRECHECK_TOO_LONG: {"limit": req.MAX_REQUEST_CHARS}}      # 부르는 쪽이 못 바꾸는 빈칸 — 상수에서 온다(문장과 실제 한도가 어긋나지 않게)
_REASONS_TEXT = re.compile(r"[0-9A-Za-z가-힣 ·,()]{1,300}")
_REASON_TEXT = re.compile(r"[0-9A-Za-z가-힣][0-9A-Za-z가-힣 ·,()/\-]{0,39}")
_REASON_FALLBACK = "확인할 것"


@dataclasses.dataclass(frozen=True)
class Message:
    """사용자가 보는 문장 하나 — `code`(상황)·`text`(문장)·`actions`(다음 행동 단추 이름들 — 위에서부터)·`catalog_code`(오류 카드 코드, 없으면 빈 글)."""
    code: str
    text: str
    actions: tuple
    catalog_code: str = ""


def message(code, **slots):
    """상황 코드 하나의 `Message` — 틀의 빈칸을 `slots` 로 채운다. 모르는 코드·모르는 빈칸·모자라는 빈칸·형이 틀린 값(숫자 칸에 숫자가 아닌 것, 이유 칸에 글이 아닌 것)은 `ValueError`.
    이유 칸의 글이 허용 글자(한글·숫자·공백·`·,()`)를 벗어나거나 너무 길면 일반 문구로 바꿔 넣는다(걸린 값이 문장에 들어가지 않게)."""
    if code not in _TABLE:
        raise ValueError("모르는 상황 코드")
    template, actions, catalog_code = _TABLE[code]
    fixed = _FIXED_SLOTS.get(code, {})
    needed = set(re.findall(r"\{(\w+)\}", template)) - set(fixed)
    if set(slots) != needed:
        raise ValueError("문장에 넣을 값이 맞지 않는다")
    values = {name: f"{value:,}" for name, value in fixed.items()}
    for name, value in slots.items():
        if _SLOT_NAMES[name] == "number":
            if type(value) is not int or not 0 <= value <= 10 ** 9:
                raise ValueError("숫자 칸에는 0 이상의 정수가 와야 한다")
            values[name] = f"{value:,}"
        else:
            if type(value) is not str:
                raise ValueError("이유 칸에는 글이 와야 한다")
            ok = (_REASONS_TEXT if name == "reasons" else _REASON_TEXT).fullmatch(value)
            values[name] = value if ok else _REASON_FALLBACK
    return Message(code, template.format(**values), actions, catalog_code)


def _count_kinds(refusal, kinds):
    return sum(1 for item in refusal.problems if item.kind in kinds)


_PRIVATE = (req.KIND_SECRET, req.KIND_LOCAL_PATH, req.KIND_PERSONAL_NUMBER, req.KIND_CONTACT)       # '비밀번호·키·번호처럼 보이는 글' 문장이 세는 종류(P1–P4)
_HIDDEN = (req.KIND_INVISIBLE, req.KIND_MARKER)
_LONG = (req.KIND_TOO_LONG, req.KIND_TEXT_TOO_LONG)
_LACKING = (req.KIND_MISSING, req.KIND_MATERIAL, req.KIND_ITEM)        # 재료가 모자라거나 맞지 않는 종류 — '보완할 곳 없음' 보다 먼저 말한다


def for_refusal(refusal):
    """`request.Refusal`(요청서를 만들지 않은 결과)에 맞는 문장 — 안전 중지 > 프롬프트 길이 > 비밀·경로·번호·연락처(P1–P4, N곳) > 보이지 않는 글자·답 표시 모양 > 너무 긴 글 > 보완할 곳 없음(다른 문제 없이 이것뿐일 때) > 그 밖(재료 모자람) 차례로 하나를 고른다.
    재료가 모자란데 보완할 곳도 없으면 '재료가 모자라요' 가 먼저다(없는 글 정보를 두고 '보완할 곳이 없다' 고 하지 않는다). `Refusal` 이 아니면 `TypeError`."""
    if type(refusal) is not req.Refusal:
        raise TypeError("거절 결과가 아니다")
    kinds = refusal.kinds
    if req.KIND_SAFETY_STOP in kinds:
        return message(PRECHECK_SAFETY)
    if req.KIND_ASK_TOO_LONG in kinds:
        return message(ASK_TOO_LONG, n=refusal.of(req.KIND_ASK_TOO_LONG)[0].number)
    if any(kind in kinds for kind in _PRIVATE):
        return message(PRECHECK_BLOCKED, n=_count_kinds(refusal, _PRIVATE))
    if any(kind in kinds for kind in _HIDDEN):
        return message(PRECHECK_HIDDEN, n=_count_kinds(refusal, _HIDDEN))
    if any(kind in kinds for kind in _LONG):
        return message(PRECHECK_TOO_LONG)
    if req.KIND_NOTHING in kinds and not any(kind in kinds for kind in _LACKING):
        return message(NOTHING_TO_IMPROVE)
    return message(PRECHECK_MISSING)


_FAILURES = {
    provider.FAIL_UNAVAILABLE: NO_CONNECTION, provider.FAIL_NO_KEY: NO_KEY, provider.FAIL_QUOTA: QUOTA_EXHAUSTED, provider.FAIL_BUSY: BUSY, provider.FAIL_TIMEOUT: BUSY, provider.FAIL_ERROR: BUSY,
    provider.FAIL_OFFLINE: OFFLINE, provider.FAIL_EMPTY: EMPTY_RESULT, provider.FAIL_CANCELLED: CANCELLED,
}


def for_failure(failure):
    """`provider.Failure` 에 맞는 문장 — 시간 초과·429·일시 오류·모르는 오류는 '지금 바빠요', 보내기 직전 점검에 걸린 것은 '보내지 않았어요'(`number` 곳). `Failure` 가 아니면 `TypeError`."""
    if type(failure) is not provider.Failure:
        raise TypeError("실패 결과가 아니다")
    if failure.kind == provider.FAIL_PRECHECK:
        return message(SEND_BLOCKED, n=max(1, failure.number if type(failure.number) is int and failure.number >= 0 else 1))
    text = message(_FAILURES[failure.kind])
    return dataclasses.replace(text, catalog_code=failure.error_code) if failure.error_code == provider.ERROR_CODE_UNAVAILABLE else text


def for_reading(reading):
    """`reply.Reading` 이 '못 읽음' 일 때의 문장(붙인 글이 비었거나 글이 아니면 '비어 있어요', 너무 길면 '너무 길어요', 표지를 못 찾으면 '보완 내용을 찾지 못했어요'). 읽었으면 None."""
    if type(reading) is not reply.Reading:
        raise TypeError("읽기 결과가 아니다")
    if reading.status in (reply.STATUS_EMPTY, reply.STATUS_NOT_TEXT):
        return message(EMPTY_PASTE)
    if reading.status == reply.STATUS_TOO_LONG:
        return message(PASTE_TOO_LONG)
    if reading.status == reply.STATUS_UNREADABLE:
        return message(FORMAT_UNREADABLE)
    return None


def for_proposal(proposal):
    """관문에 막힌 제안의 문장 — '이 제안은 글에 넣을 수 없어요: 직접 써 본 것처럼 쓴 문장 1곳(문장 보기).' 막힘이 없으면 None. 이유 이름은 `request.REASON_NAMES` 이고 걸린 글은 들어가지 않는다."""
    if type(proposal) is not reply.Proposal:
        raise TypeError("제안이 아니다")
    blocked = [item for item in proposal.verdict.findings if item.level == rules.VERDICT_BLOCK]
    if not blocked:
        return None
    reasons = []
    for code in dict.fromkeys(item.code for item in blocked):
        count = sum(1 for item in blocked if item.code == code)
        reasons.append(f"{req.REASON_NAMES.get(code, '확인이 필요한 말')} {count}곳(문장 보기)")
    return message(GATE_BLOCKED, reasons=", ".join(reasons))


def for_rounds(rounds):
    """`추가 보완` 을 세 번 모두 썼으면 그 문장, 아니면 None."""
    if type(rounds) is not session.Rounds:
        raise TypeError("라운드 값이 아니다")
    return message(ROUNDS_EXHAUSTED) if rounds.exhausted else None


# ---- 읽기 알림·모양 문제·정리·칸 이름 ------------------------------------------------------------------------------------------------------
_NOTE_TEXTS = {
    reply.NOTE_UNEXPECTED: "요청서에 없는 번호({n})의 보완은 쓰지 않았어요.",
    reply.NOTE_DUPLICATE: "보완 {n} 이 여러 번 나와서 어느 것인지 알 수 없어 쓰지 않았어요.",
    reply.NOTE_TRUNCATED: "보완 {n} 은 끝 표시가 없어 참고용으로만 보여 드려요(글에 넣을 수 없어요).",
    reply.NOTE_STRAY_END: "짝이 없는 끝 표시는 무시했어요.",
    reply.NOTE_MISMATCH_END: "번호가 맞지 않는 끝 표시는 무시했어요.",
    reply.NOTE_ECHO: "보완 {n} 은 형식 예시를 되풀이한 것이라 읽지 않았어요.",
    reply.NOTE_EMPTY_BLOCK: "보완 {n} 은 내용이 비어 있어 읽지 않았어요.",
}
_SHAPE_TEXTS = {
    reply.SHAPE_NO_CONTENT: "쓸 글이 없어요.",
    reply.SHAPE_HEADING_MISSING: "어느 소제목 아래에 더할지 알 수 없어요.",
    reply.SHAPE_FRONT_NOT_ALLOWED: "맨 앞에 더할 수 없는 보완이에요.",
    reply.SHAPE_HEADING_UNKNOWN: "요청서에 없던 소제목이에요.",
    reply.SHAPE_HEADING_UNEXPECTED: "소제목을 달 수 없는 보완이에요.",
    reply.SHAPE_EXTRA_BLOCK: "한 덩어리만 쓸 수 있는 보완이에요.",
    reply.SHAPE_LIST_NOT_ALLOWED: "목록을 쓸 수 없는 보완이에요.",
    reply.SHAPE_LABEL_NOT_ALLOWED: "제목 후보에는 제목만 쓸 수 있어요.",
}
_WHERE_NAMES = {
    "topic": "주제", "keyword": "핵심 키워드", "keywords": "핵심 키워드", "sub_keyword": "보조 키워드", "heading": "소제목", "blog": "블로그", "audience": "대상 독자", "tone": "말투",
    "post_type": "글 종류", "taboo": "금지 표현", "excluded": "다루지 않을 주제", "timing": "시기 신호", "user_facts": "내가 적은 사실", "user_ask": "프롬프트", "request": "요청서",
    "improvement": "보완할 부분", "improvements": "보완할 부분", "post_info": "글 정보", "blocked": "관문에 걸린 이유", "blocked_kinds": "관문에 걸린 이유", "structure": "소제목 이름", "material": "재료",
    "materials": "재료",
}


def note_text(note):
    """읽는 중 알아챈 일(`reply.Note`)의 문장 — 번호만 들어간다."""
    if type(note) is not reply.Note:
        raise TypeError("알림이 아니다")
    return _NOTE_TEXTS[note.kind].format(n=note.number if type(note.number) is int and note.number >= 0 else 0)


def missing_text(number):
    """요청서에는 있는데 답에 없는 보완 번호의 문장."""
    if type(number) is not int or number < 0:
        raise ValueError("번호는 0 이상의 정수여야 한다")
    return f"보완 {number} 은 답에 없었어요."


def issue_text(issue):
    """제안을 글에 넣을 수 없게 만든 모양 문제(`reply.ShapeIssue`)의 문장."""
    if type(issue) is not reply.ShapeIssue:
        raise TypeError("모양 문제가 아니다")
    return _SHAPE_TEXTS[issue.kind]


def cleaned_text(cleaned):
    """'정리한 것: 코드 블록 표시 1, 굵은 표시 3' — 걷은 것이 없으면 빈 글."""
    if type(cleaned) is not reply.Cleaned:
        raise TypeError("정리 결과가 아니다")
    parts = [f"{label} {count}" for label, count in cleaned.labels()]
    return "정리한 것: " + ", ".join(parts) if parts else ""


def where_label(where):
    """`request.Problem.where` 의 쉬운 이름('keyword:2' → '핵심 키워드') — 모르는 이름은 '요청서'. 칸 번호는 붙이지 않는다."""
    head = where.split(":", 1)[0] if type(where) is str else ""
    return _WHERE_NAMES.get(head, "요청서")


__all__ = [
    "ACTIONS", "CODES", "Message", "cleaned_text", "for_failure", "for_proposal", "for_reading", "for_refusal", "for_rounds", "issue_text", "message", "missing_text", "note_text", "where_label",
]
