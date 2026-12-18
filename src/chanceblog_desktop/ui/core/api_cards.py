"""설정 'API 카드' 화면의 뷰모델(확인 요청 079 ①) — 순수 파이썬(화면 도구·서비스 층·보관소를 모른다).

카드 하나가 키 하나다. 이미 넣어 둔 키는 옮기거나 지우지 않고 그대로 카드로 보인다 — 이 모듈은 공급자가 준 값(`ConnectionsData`)을
카드 모양으로 바꿀 뿐이고 키를 읽지도 쓰지도 않는다. 값은 어느 칸에도 없다: 제공처별 칸은 이름과 고정된 점(`••••••••`)만 보이고
원문·일부 글자·길이는 보이지 않는다(점 개수는 값 길이와 상관없는 고정값이다).

제공처는 지금 있는 여섯 가지뿐이다(`PROVIDERS` — 구글 블로그 연결·구글 Gemini·네이버 API HUB·네이버 검색광고·이미지 제공처·텔레그램 봇).
옛 용도(`naver_openapi`)와 키를 받지 않는 용도(GitHub)는 카드가 되지 않고 기존 용도 카드(fallback)에 그대로 남는다.
이 빌드가 키 입력을 받지 않는 제공처(구글 블로그 연결 — 입력 스위치가 꺼진 빌드)는 이미 있는 카드만 보이고 만들기·지우기·별칭 바꾸기 단추가 없다
(기존 키 등록 화면과 같은 규칙 — 카드가 스위치를 우회하지 않는다). Gemini 카드는 키 보관만 하고 AI 직접 호출을 켜지 않는다.
만들기·지우기·별칭 바꾸기는 기존 키 길(`KeysController`)이 그대로 맡는다 — 이 모듈은 단추를 켤지와 까닭만 정한다.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .services import _FIELD_TABLE
from .text import T, display_text

PROVIDERS = ("blogger", "ai_assist", "naver_apihub", "naver_searchad", "image_provider", "telegram")      # 승인 범위(확인 079)의 다섯에 텔레그램 봇(D-1174)을 더한 여섯 제공처 — 이 밖의 용도는 카드가 되지 않는다
GROUP_KEY = "api_cards"
KST = timezone(timedelta(hours=9), "KST")
CHECK_TEXT = {"ok": "keys_check_ok", "auth_failed": "keys_check_auth", "error": "keys_check_error"}
STATE_TONE = {"active": "ok", "standby": "info", "off": "muted"}


def _shown(value, limit=40):
    return display_text(value, limit)                                          # 화면에 나가는 사용자 글은 가린 뒤에 줄인다(별칭에 키를 잘못 붙인 경우까지)


def _when(stamp):
    """UTC `YYYY-MM-DDTHH:MM:SSZ` → 한국 시간 `YYYY-MM-DD HH:MM`. 모르거나 모양이 틀리면 ''."""
    try:
        return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(KST).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return ""


def provider_name(purpose):
    return T.get("apicard_provider_" + purpose, "")


def _info_of(data, purpose):
    return next((item for item in data.purposes if item.key == purpose), None) if data is not None else None


def _room(info):
    """그 제공처에 카드를 하나 더 만들 자리가 있나 — 제공자별 상한과 용도 천장을 모두 본다(기존 키 등록과 같은 규칙)."""
    if info is None or not info.takes_keys or info.legacy or not info.providers:
        return False
    return len(info.entries) < info.max_entries and any(
        len([item for item in info.entries if item.provider == provider.key]) < provider.cap for provider in info.providers)


def _choice_reason(info, keys):
    """제공처 고르기에서 이 제공처를 못 고르는 까닭(고를 수 있으면 '')."""
    if keys is None or not keys.writable:
        return T["apicard_reason_readonly"]
    if keys.busy:
        return T["apicard_reason_busy"]
    if not keys.store_ready():
        return T["apicard_reason_store"]
    if info is None or not info.takes_keys:
        return T["apicard_reason_off"]
    if not _room(info):
        return T["apicard_reason_full"]
    return ""


def choices_vm(data, keys=None):
    """'새 API 카드 만들기' 의 제공처 고르기 — 여섯 제공처를 승인 순서대로, 못 고르는 것은 까닭과 함께 꺼 둔다."""
    out = []
    for purpose in PROVIDERS:
        reason = _choice_reason(_info_of(data, purpose), keys)
        out.append({"key": purpose, "label": provider_name(purpose), "enabled": not reason, "reason": reason,
                    "note": T["apicard_gemini_note"] if purpose == "ai_assist" else ""})
    return out


def _state_of(info, entry):
    """카드에 보이는 사용 상태 — 전환할 키가 없는 용도의 '예비' 는 '꺼짐' 으로 보인다(기존 카드와 같다)."""
    state = entry.state if entry.state in STATE_TONE else "off"
    if state == "standby" and (info.max_entries == 1 or info.rotation == "never"):
        return "off"
    return state


def _provider_label(info, entry):
    """카드의 제공처 이름 — 이미지 제공처는 어느 서비스인지(Unsplash 등)까지 붙인다."""
    name = provider_name(info.key)
    sub = next((item.label for item in info.providers if item.key == entry.provider), "")
    if info.key == "image_provider" and sub:
        return T["apicard_provider_with"].format(provider=name, sub=_shown(sub, 40))
    return name


def _fields_of(info):
    """제공처가 쓰는 칸 이름들 — 값은 없고 점만 보인다. 이 빌드가 키 입력을 받지 않는 제공처는 칸 이름도 보이지 않는다(기존 카드와 같은 규칙 — 입력 스위치를 우회하지 않는다)."""
    if not info.takes_keys:
        return []
    labels = [item.label for item in info.fields] or [label for _name, label, _min in _FIELD_TABLE.get(info.key, ())]
    return [{"label": _shown(label, 30), "masked": T["apicard_masked"],
             "text": T["apicard_field"].format(field=_shown(label, 30), masked=T["apicard_masked"])} for label in labels]


def _actions_of(info, entry, keys):
    """카드의 단추 — 별칭 바꾸기·지우기 둘뿐이다(기존 키 길 그대로). 쓰는 공급자가 아니거나 입력을 받지 않는 제공처면 단추가 없다."""
    if keys is None or not keys.writable or not info.takes_keys or info.legacy:
        return []
    return [keys.action(info, entry, "rename"), keys.action(info, entry, "delete")]


def card_vm(info, entry, keys=None, sample=False):
    alias = _shown(entry.name, 40) or T["apicard_unnamed"]
    provider = _provider_label(info, entry)
    state = _state_of(info, entry)
    when = _when(getattr(entry, "created", ""))
    lines = [T["apicard_provider"].format(name=provider),
             T["apicard_registered"].format(when=when) if when else T["apicard_registered_unknown"]]
    if entry.key_found is False:
        lines.append(T["keys_row_missing"])
    elif entry.check in CHECK_TEXT:
        lines.append(T[CHECK_TEXT[entry.check]])
    return {"key": info.key, "ref": entry.ref, "alias": alias, "provider": provider,
            "state": {"text": T["keys_state_badge_" + state], "tone": STATE_TONE[state]},
            "status_line": T["apicard_status"].format(state=T["keys_state_badge_" + state]),
            "fields": _fields_of(info), "lines": lines, "actions": _actions_of(info, entry, keys), "sample": sample,
            "a11y": T["apicard_card_a11y"].format(alias=alias, provider=provider, state=T["keys_state_badge_" + state])}


def cards_of(data, keys=None):
    """이미 있는 키 전부를 카드로 — 제공처 순서대로, 제공처 안에서는 저장된 순서대로. 키를 옮기거나 지우지 않는다(읽기만 한다)."""
    if data is None:
        return []
    sample = bool(getattr(data, "sample", False))
    out = []
    for purpose in PROVIDERS:
        info = _info_of(data, purpose)
        if info is None:
            continue
        out.extend(card_vm(info, entry, keys, sample) for entry in info.entries)
    return out


def section_vm(data, keys=None, opened=True):
    """설정 화면 맨 위 'API 카드' 구역 하나의 뷰모델. 데이터가 없으면 None(구역을 그리지 않는다)."""
    if data is None:
        return None
    cards = cards_of(data, keys)
    choices = choices_vm(data, keys)
    writable = bool(keys is not None and keys.writable)
    reasons = [item["reason"] for item in choices if item["reason"]]
    create_reason = "" if any(item["enabled"] for item in choices) else next(
        (text for text in (T["apicard_reason_readonly"], T["apicard_reason_busy"], T["apicard_reason_store"], T["apicard_reason_off"], T["apicard_reason_full"]) if text in reasons),
        reasons[0] if reasons else T["apicard_reason_none"])
    title = T["apicard_title"]
    summary = T["apicard_count"].format(n=len(cards)) if cards else ""
    state = T["conn_group_open"] if opened else T["conn_group_closed"]
    return {"key": GROUP_KEY, "title": title, "desc": T["apicard_desc"], "open": opened, "summary": summary, "chips": [],
            "cards": cards, "empty": "" if cards else T["apicard_empty"], "choices": choices,
            "create": {"text": T["apicard_create"], "a11y": T["apicard_create_a11y"], "enabled": not create_reason, "reason": create_reason} if writable else None,
            "fallback": T["apicard_fallback"], "gemini_note": T["apicard_gemini_note"],
            "a11y": ", ".join(part for part in (title, summary, state) if part)}


__all__ = ["GROUP_KEY", "PROVIDERS", "card_vm", "cards_of", "choices_vm", "provider_name", "section_vm"]
