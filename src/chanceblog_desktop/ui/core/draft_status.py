"""초안 완성도 한 줄 점검과 레퍼런스 반영 상태 한 줄 — 순수 규칙(화면 도구·파일·서비스를 모른다).

글쓰기 화면(② 초안 작성)의 복사 전에 한눈에 보려는 두 줄이다.
  · **초안 완성도 한 줄**(`completeness`) — 제목·사진 배치(본문 `{{사진 N}}` 자리표시자와 사진 정리의 사진 수·확인)·해시태그가 다 있는지 한 줄로 말한다.
    문제가 없으면 완료 한 줄, 빠진 것이 있으면 무엇이 빠졌는지 적는다(사진은 없는 자리·확인하지 않은 사진·목록에 없는 자리 번호까지).
    사진 자리 판정은 복사 전 관문과 같은 `photo_manifest.placeholder_report` 를 쓴다(본문은 고치지 않는다).
  · **레퍼런스 반영 상태 한 줄**(`reference_status`) — `참고 URL` 칸과 본문 끝 `참고한 자료` 절만 본다. 반영 중인지(주소 몇 개)·미연결인지·없는지 한 줄로 말한다.
    **주소(URL)는 어떤 값에도 담지 않는다** — 개수만 센다.
이 파일은 파일·네트워크·시계를 쓰지 않는다. 문구는 `draft_text.py`(`drf_check_*`·`drf_refstat_*`)에 있다.
"""
from __future__ import annotations

from . import reference_links as link_rules
from .text import T


def _numbers(values):
    """번호 목록 → `2, 5` 꼴 글."""
    return ", ".join(str(number) for number in values)


def completeness(title, body, tags, manifest):
    """초안 완성도 한 줄 점검 — 제목·사진 배치(자리표시자·첨부 수)·해시태그.

    → `{"state": "ok"|"todo", "tone": "green"|"orange", "text": 한 줄, "a11y": 읽기용, "items": [{"key","label","ok","text"}], "missing": (...) }`
    `items` 는 늘 셋(`title`·`photos`·`tags`)이고 빠진 항목만 `ok` 가 거짓이다. 글자·번호만 들어가고 사진 경로·파일 이름은 없다.
    """
    from ...content import photo_manifest as pm

    title_text = str(title or "").strip()
    tag_items = [str(item).strip() for item in (tags or ()) if str(item).strip()]
    photos = tuple(getattr(manifest, "photos", ()) or ())
    text = str(body or "")
    report = pm.placeholder_report(manifest, text)
    attached = len(photos)
    confirmed = sum(1 for photo in photos if photo.confirmed_by_user)
    places = len(report.found)

    if attached == 0 and places == 0:
        photo_ok, photo_text = False, T["drf_check_photos_none"]
    elif report.dangling:
        photo_ok, photo_text = False, T["drf_check_photos_dangling"].format(numbers=_numbers(report.dangling))
    elif report.missing:
        photo_ok, photo_text = False, T["drf_check_photos_missing"].format(numbers=_numbers(report.missing))
    elif report.unconfirmed:
        photo_ok, photo_text = False, T["drf_check_photos_unconfirmed"].format(numbers=_numbers(report.unconfirmed))
    elif report.repeated:
        photo_ok, photo_text = False, T["drf_check_photos_repeated"].format(numbers=_numbers(report.repeated))
    elif report.order_differs or report.stray:
        photo_ok, photo_text = False, T["drf_check_photos_mismatch"]
    elif attached and not confirmed:
        photo_ok, photo_text = False, T["drf_check_photos_unconfirmed_all"].format(n=attached)
    else:
        photo_ok, photo_text = True, T["drf_check_photos_ok"].format(n=attached, m=places)

    items = [
        {"key": "title", "label": T["drf_check_title_label"], "ok": bool(title_text), "text": T["drf_check_title_ok"] if title_text else T["drf_check_title_missing"]},
        {"key": "photos", "label": T["drf_check_photos_label"], "ok": photo_ok, "text": photo_text},
        {"key": "tags", "label": T["drf_check_tags_label"], "ok": bool(tag_items), "text": T["drf_check_tags_ok"].format(n=len(tag_items)) if tag_items else T["drf_check_tags_missing"]},
    ]
    missing = tuple(item["key"] for item in items if not item["ok"])
    if missing:
        line = T["drf_check_todo"].format(n=len(missing), parts=" · ".join(item["text"] for item in items if not item["ok"]))
        state, tone = "todo", "orange"
    else:
        line = T["drf_check_ok"].format(photos=attached, places=places, tags=len(tag_items))
        state, tone = "ok", "green"
    return {"state": state, "tone": tone, "text": line, "a11y": line, "items": items, "missing": missing}


def reference_status(field_text, body, has_draft=True):
    """레퍼런스 반영 상태 한 줄 — `참고 URL` 칸의 공개 주소와 본문 끝 `참고한 자료` 절의 주소만 센다(주소는 담지 않는다).

    상태 — `applied`(본문 끝 절에 반영됨) · `partial`(칸에 적은 주소 가운데 일부만 본문 끝 절에 있음) · `pending`(칸에 적었지만 초안 본문에 아직 없음) · `none`(반영할 주소 없음).
    `has_draft` 가 거짓이면(① 단계처럼 초안이 아직 없으면) `pending` 문장이 '초안을 만들면 들어간다' 로 달라진다.
    → `{"state", "tone", "count", "text", "a11y"}` — `count` 는 본문 끝 절에 들어 있는 주소 수다.
    """
    from . import write_flow

    raw = str(field_text or "").strip()
    field_urls = write_flow.valid_urls(raw) if raw else ()
    body_urls = write_flow.reference_urls(body or "")
    matched = sum(1 for url in field_urls if any(link_rules.same_url(url, seen) for seen in body_urls))

    if body_urls and matched == len(field_urls):
        count = len(body_urls)
        line = T["drf_refstat_applied"].format(n=count)
        return {"state": "applied", "tone": "green", "count": count, "text": line, "a11y": line}
    if field_urls and body_urls:
        line = T["drf_refstat_partial"].format(field=len(field_urls), body=matched)
        return {"state": "partial", "tone": "orange", "count": matched, "text": line, "a11y": line}
    if field_urls:
        line = T["drf_refstat_pending" if has_draft else "drf_refstat_waiting"].format(n=len(field_urls))
        return {"state": "pending", "tone": "orange", "count": 0, "text": line, "a11y": line}
    line = T["drf_refstat_no_valid"] if raw else T["drf_refstat_none"]
    return {"state": "none", "tone": "slate", "count": 0, "text": line, "a11y": line}


def style_check(draft_text, profile, photo_count=None):
    """레퍼런스 문체 점검 — 초안 본문을 레퍼런스 문체 프로필(`content/style_profile.StyleProfile` 또는 그 저장 모양)과 견준다(결정 D-1216).

    → `{"state": "ok"|"todo", "tone": "green"|"orange", "text": 한 줄, "a11y": 읽기용, "warnings": (경고 문장…), "advice": (보완 항목 1~3줄), "detail": 화면에 보일 여러 줄 글, "count": 경고 수}`.
    프로필이 없으면(`None`) 점검을 하지 않고 `None` 을 돌려준다. 저장·미리보기를 막지 않는 참고 정보다. 문장에는 초안의 글·경로·파일 이름이 담기지 않는다(숫자와 고정 문장뿐).
    """
    if profile is None:
        return None
    from ...content import style_profile as sp

    if isinstance(profile, dict):
        try:
            profile = sp.StyleProfile.from_dict(profile)
        except ValueError:
            return None
    if not isinstance(profile, sp.StyleProfile):
        return None
    check = sp.check_draft_style(draft_text if isinstance(draft_text, str) else "", profile, photo_count=photo_count)
    warnings = tuple(item.text for item in check.warnings)
    advice = tuple(check.advice)
    if warnings:
        line, state, tone = T["drf_style_todo"].format(n=len(warnings)), "todo", "orange"
    else:
        line, state, tone = T["drf_style_ok"], "ok", "green"
    a11y = T["drf_style_a11y"].format(text=line, warnings=" ".join(warnings) or T["drf_style_none"], advice=" ".join(advice))
    detail = "\n".join((T["drf_style_warn_label"] + ": " + (" / ".join(warnings) if warnings else T["drf_style_none"]),
                          T["drf_style_advice_label"] + ": " + " / ".join(advice)))
    return {"state": state, "tone": tone, "text": line, "a11y": a11y, "warnings": warnings, "advice": advice, "detail": detail, "count": len(warnings)}


__all__ = ["completeness", "reference_status", "style_check"]
