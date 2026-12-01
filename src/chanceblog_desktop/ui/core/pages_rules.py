"""'GitHub 에 글 올리기'(Pages) 화면의 **규칙** — 순수 함수(PySide6·서비스·파일을 모른다). 단추가 켜지는 조건·올리기 확인창의 줄·병합 기다리는 글 세기·가지 이름의 시각 읽기·비교 링크 복사 가드를 한 곳에 둔다
(UI1C-PAGES B1, 결정 D-925·D-926, 설계서 UI1C 3-1-3·3-1-4·3-1-6). 컨트롤러(`pages_view.py`)와 가짜 공급자(`pages_fake.py`)가 같은 함수를 쓴다.

단추 규칙은 서비스의 전이표(`content/status.py` 의 `FLOWS[PAGES]`)와 한 줄씩 맞춘다(`BUTTON_FLOW` — 시험 `PagesButtonTableTest` 가 표의 모든 전이가 서비스에 있는 전이임을 견준다):
`GitHub 에 올리기` 는 승인됨에서만 · `병합했는지 확인`·`병합하지 않기로 했어요` 는 병합 기다리는 중에서만 · `공개 주소 확인` 은 올림에서만 · `이 PC 의 기록만 되돌리기` 는 이 PC 에 기록함에서만 ·
어느 단추도 쓰는 중·복원 중에는 꺼진다. 열림(스위치) 판정은 `open_state` 의 값만 받는다 — 이 파일은 스위치를 읽지 않는다.
"""
from __future__ import annotations

import re

from ...content import status as st
from . import post_rules as rules
from .text import T

MERGE_LIMIT = 3                                              # 같은 저장소에 병합을 기다리는 글이 이만큼이면 새 글을 올리지 않는다(서비스 `MERGE_PENDING_LIMIT` 와 같다 — 시험이 견준다)
BAND_ROWS = 3                                                # 병합 기다리는 글 띠에 보이는 최대 줄 수
BRANCH_SHAPE = r"desktop/post-[0-9]{8}-[0-9]{6}-[0-9a-f]{8}"   # 올리는 가지 이름의 모양 — `content/status.py` 의 `MERGE_REMOTE_ID` 의 `@` 앞부분과 같은 글자여야 한다(시험이 견준다)
BRANCH = re.compile(BRANCH_SHAPE)
_STAMP = re.compile(r"desktop/post-([0-9]{4})([0-9]{2})([0-9]{2})-([0-9]{2})([0-9]{2})([0-9]{2})-[0-9a-f]{8}")
PREVIEW_PARAGRAPHS = 2                                       # 확인창이 보이는 본문 앞부분의 문단 수

# 이 화면의 단추가 일으키는 서비스 전이 — (시작 상태, 끝 상태). 서비스 전이표에 있는 전이여야 하고(시험), 다른 단추(검토 시작·승인·승인 취소)는 글 흐름(1a)이 맡는다.
BUTTON_FLOW = {"publish": (st.APPROVED, st.MERGE_PENDING), "merge_check": (st.MERGE_PENDING, st.PUSHED), "abandon": (st.MERGE_PENDING, st.PUBLISH_FAILED), "deploy": (st.PUSHED, st.PUBLISHED),
               "legacy": (st.COMMITTED, st.PUBLISH_FAILED)}
AREA_STATUSES = (st.APPROVED, st.MERGE_PENDING, st.PUSHED, st.PUBLISHED, st.COMMITTED)      # 글 상세에 Pages 구역이 보이는 상태 — 그 밖의 상태는 구역이 없다(검토 카드가 말한다)


def pending_rows(rows):
    """목록 행 가운데 Pages 상태가 '병합 기다리는 중' 인 것들 — 읽지 못한 행(`error`)은 세지 않는다(그 글의 문제는 그 글이 알린다). 가지 이름·올린 시각·링크는 행에 없다(D5)."""
    found = []
    for row in rows or ():
        if getattr(row, "error", ""):
            continue
        if dict(getattr(row, "statuses", ())).get("github_pages") == st.MERGE_PENDING:
            found.append(row)
    return found


def pending_count(rows):
    return len(pending_rows(rows))


def file_tail(path):
    """글 파일 경로의 마지막 한 토막(시각이 든 이름)."""
    return str(path or "").replace("\\", "/").rsplit("/", 1)[-1]


def kb_of(size_bytes):
    """글 크기(KB) — 1 KB 미만도 1 로 보인다."""
    try:
        return max(1, round(int(size_bytes) / 1024))
    except (TypeError, ValueError):
        return 1


def branch_stamp(branch):
    """가지 이름에 든 올린 시각 → `2026-11-25 12:34:56`(한국 시각). 이름이 약속한 모양이 아니면 ''. 가지 이름은 사용자 글에서 온 글자가 없는 정해진 모양이다."""
    found = _STAMP.fullmatch(str(branch or ""))
    if found is None:
        return ""
    year, month, day, hour, minute, second = found.groups()
    return f"{year}-{month}-{day} {hour}:{minute}:{second}"


def preview_text(detail):
    """확인창의 '본문 앞부분' — 글 상세가 이미 읽어 둔 미리보기 블록의 처음 두 문단(가린 뒤 줄임). 없으면 ''(새 글 읽기 길을 만들지 않는다)."""
    preview = getattr(detail, "preview", None)
    blocks = [block for block in getattr(preview, "blocks", ()) if block.kind == "paragraph"][:PREVIEW_PARAGRAPHS]
    return "\n".join(rules.shown(block.text, 200) for block in blocks)


def lang_name(lang):
    return T.get("post_lang_" + str(lang), rules.shown(lang, 20))


def confirm_lines(plan, detail, pending_now):
    """올리기 확인창의 줄 아홉(제목·분야·언어·크기·글 파일·새 가지·올라가는 곳·합친 뒤 공개 주소·병합 기다리는 글 개수·본문 앞부분) — 서비스가 만든 문장(`actions`)은 쓰지 않고 구조 값과 고정 문장으로 만든다."""
    preview = preview_text(detail) or T["pg_pub_preview_none"]
    return [T["pg_pub_line_title"].format(title=rules.shown(plan.title, 80)),
            T["pg_pub_line_kind"].format(category=rules.shown(plan.category, 60), lang=lang_name(plan.lang)),
            T["pg_pub_line_size"].format(kb=kb_of(plan.size_bytes)),
            T["pg_pub_line_file"].format(file=rules.shown(plan.file_name, 80)),
            T["pg_pub_line_branch"].format(branch=rules.shown(plan.branch, 80)),
            T["pg_pub_line_where"],
            T["pg_pub_line_url"].format(url=rules.shown(plan.expected_url, 200)),
            T["pg_pub_line_count"].format(now=pending_now, after=pending_now + 1),
            T["pg_pub_line_preview"].format(preview=preview)]


def confirm_notes():
    """올리기 확인창의 고정 문장 넷."""
    return [T["pg_pub_note_merge"], T["pg_pub_note_keep"], T["pg_pub_note_time"], T["pg_pub_note_wait"]]


def copy_text(value):
    """비교 링크·공개 주소를 복사할 글 → (글, 이유 열쇠). 키·토큰 모양이 든 글은 복사하지 않는다(`post_rules.copy_blocked` — 복사 전 검사). 비었으면 (None, 이유)."""
    if not isinstance(value, str) or not value.strip():
        return None, "pg_copy_none"
    if rules.copy_blocked(value):
        return None, "pg_copy_blocked"
    return value, ""


def status_of(detail):
    """글 상세의 Pages 상태 낱말 — 없으면 '시작 전'."""
    state = detail.platform("github_pages") if detail is not None else None
    return state.status if state is not None else st.NOT_STARTED


def button_rules(status, *, opened, connected, reading, busy, restoring, pending_now, deploying=False, planning=False):
    """글 상세 Pages 구역의 단추 규칙 → `{이름: {"visible", "enabled", "why"}}`. `opened` 는 `open_state` 의 값(`pages_push`·`pages_site`)을 담은 사전이다.
    · 열린 스위치가 없으면 단추를 **만들지 않는다**(`visible` 거짓 — 꺼짐 안내 한 줄은 컨트롤러가 말한다) · `연결됨` 이 아니면 올리기·병합 확인·공개 확인·자세히 보기는 꺼진다(이유 문장)
    · 쓰는 중·복원 중에는 모두 꺼진다 · 병합 기다리는 글이 이미 셋이면 올리기가 꺼진다(서비스가 `PAGES_MERGE_LIMIT` 로 한 번 더 막는다)."""
    free = not busy and not restoring
    push, site = bool(opened.get("pages_push")), bool(opened.get("pages_site"))
    need = "pg_need_reading" if reading else "" if connected else "pg_need_connect"
    plain = {name: {"visible": False, "enabled": False, "why": ""} for name in ("publish", "details", "merge_check", "abandon", "deploy", "legacy", "stop")}
    plain["publish"] = {"visible": push and status == st.APPROVED, "enabled": push and free and connected and pending_now < MERGE_LIMIT and not planning, "why": need or ("pg_limit_note" if pending_now >= MERGE_LIMIT else "")}
    plain["details"] = {"visible": push and status == st.MERGE_PENDING, "enabled": push and free and connected and not planning, "why": need}
    plain["merge_check"] = {"visible": push and status == st.MERGE_PENDING, "enabled": push and free and connected, "why": need}
    plain["abandon"] = {"visible": push and status == st.MERGE_PENDING, "enabled": push and free, "why": ""}
    plain["deploy"] = {"visible": site and status == st.PUSHED, "enabled": site and free and connected, "why": need}
    plain["legacy"] = {"visible": push and status == st.COMMITTED, "enabled": push and free, "why": ""}
    plain["stop"] = {"visible": bool(deploying), "enabled": bool(deploying), "why": ""}
    return plain


__all__ = ["AREA_STATUSES", "BAND_ROWS", "BRANCH", "BRANCH_SHAPE", "BUTTON_FLOW", "MERGE_LIMIT", "branch_stamp", "button_rules", "confirm_lines", "confirm_notes", "copy_text", "file_tail", "kb_of", "lang_name", "pending_count",
           "pending_rows", "preview_text", "status_of"]
