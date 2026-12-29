"""설정 기본 탭의 `연결 상태` 한 줄 목록 뷰모델 — 순수 파이썬(화면 도구·서비스를 모른다).

`api_cards`(카드 하나가 키 하나)의 뷰모델을 바탕으로, 한 줄에 `상태 점 · 서비스명(별칭) · 한 단어 상태`만 보이는 균일한 목록을 만든다.
키 마스킹·등록 시각·별칭 바꾸기·지우기·사용량은 줄마다의 `detail`(펼침) 안으로 들어간다.
상태 어휘는 하나로: `연결됨`(초록) · `확인 필요`/`요청 한도 도달`(주황) · `인증 오류`(빨강) · `꺼짐`/`키 없음`/`연결 안 됨`/`준비 중`(회색).
색만으로 알리지 않는다 — 한 단어 상태 글이 늘 함께 있다(`dot` 은 색 점의 계열만 고른다: ok · warning · danger · muted).
"""
from __future__ import annotations

from . import api_cards
from . import settings_view as sv
from .text import T

DOT_BY_TONE = {"ok": "ok", "warning": "warning", "danger": "danger", "muted": "muted", "info": "muted"}
STATUS_WORD = {
    "connected": ("apistatus_state_connected", "ok"),
    "needs_check": ("apistatus_state_check", "warning"),
    "auth_error": ("apistatus_state_auth", "danger"),
    "rate_limited": ("apistatus_state_limited", "warning"),
    "not_connected": ("apistatus_state_not_connected", "muted"),
}


def _state_word(info, entry):
    """키 항목 하나의 한 단어 상태 → `(문구표 열쇠, 색 계열)`. 항목의 마지막 확인 결과가 먼저이고, 없으면 용도의 연결 상태를 쓴다."""
    if entry.state == "off":
        return "apistatus_state_off", "muted"
    if entry.key_found is False:
        return "apistatus_state_nokey", "muted"
    if getattr(entry, "check", "") == "auth_failed":
        return "apistatus_state_auth", "danger"
    if getattr(entry, "check", "") == "error":
        return "apistatus_state_check", "warning"
    if getattr(entry, "check", "") == "ok":
        return "apistatus_state_connected", "ok"
    effective = sv.effective_status(info)
    if not info.implemented and info.takes_keys and effective == "needs_check":
        return "apistatus_state_prep", "muted"
    return STATUS_WORD.get(effective, ("apistatus_state_not_connected", "muted"))


def _purpose_of(data, purpose):
    return next((item for item in data.purposes if item.key == purpose), None) if data is not None else None


def rows_vm(data, keys=None):
    """연결 상태 목록 전체의 뷰모델 → `{title, desc, summary, rows, empty, create, a11y}`. 데이터가 없으면 None.

    줄은 `api_cards.cards_of` 와 같은 순서(제공처 순서 → 저장 순서)이고, 줄마다:
      `key`(용도 열쇠)·`ref`(항목 번호)·`name`(별칭, 없으면 제공처 이름)·`provider`(제공처 이름)·`status`(`text`·`tone`·`dot`)
      `detail` = 그 키의 펼침 안 내용(제공처·등록 시각·가린 칸·행동 단추·사용 상태·사용량)·`usage`."""
    if data is None:
        return None
    sample = bool(getattr(data, "sample", False))
    writable = bool(keys is not None and keys.writable)
    cards = api_cards.cards_of(data, keys)
    rows = []
    for card in cards:
        info = _purpose_of(data, card["key"])
        entry = next((item for item in (info.entries if info is not None else ()) if getattr(item, "ref", "") == card["ref"]), None)
        if info is None or entry is None:
            continue
        key, tone = _state_word(info, entry)
        status = {"text": T[key], "tone": tone, "dot": DOT_BY_TONE.get(tone, "muted")}
        name = card["alias"] or card["provider"]
        rows.append({"key": card["key"], "ref": card["ref"], "name": name, "provider": card["provider"], "alias": card["alias"],
                     "status": status, "sample": sample, "usage": sv.usage_vm(info, sample),
                     "detail": {"lines": card["lines"], "fields": card["fields"], "actions": card["actions"], "state": card["state"], "a11y": card["a11y"]},
                     "a11y": T["apistatus_row_a11y"].format(name=name, provider=card["provider"], state=status["text"])})
    connected = sum(1 for row in rows if row["status"]["tone"] == "ok")
    check = len(rows) - connected
    summary = T["apistatus_summary"].format(connected=connected, check=check) if rows else ""
    section = api_cards.section_vm(data, keys)
    create = section["create"] if section is not None else None
    title = T["apistatus_title"]
    return {"title": title, "desc": T["apistatus_desc"], "summary": summary, "rows": rows, "empty": T["apistatus_none"] if not rows else "",
            "create": create, "gemini_note": T["apicard_gemini_note"], "a11y": ", ".join(part for part in (title, summary) if part), "writable": writable}


__all__ = ["DOT_BY_TONE", "rows_vm"]
