"""글감 레퍼런스 후보 제안(서비스) — 글감(주제·키워드)에 맞는 참고 글·고정 레퍼런스 링크를 **읽기만** 골라 보여 준다.

규칙:
  · **읽기만 한다** — 참고 글 보관함(`service/references.py`)과 고정 레퍼런스 파일(`service/reference_links.py`)을 읽을 뿐
    파일을 만들거나 고치거나 지우지 않는다. 네트워크·하위 프로세스·AI·시계·무작위 0.
  · **보조 기능이다** — 보관함 폴더·파일이 깨져 읽을 수 없어도 그 종류만 빼고 나머지로 이어 간다(안내 한 줄을 `notes` 에 남긴다).
    저장하지 않으므로 깨진 파일을 고치거나 덮어쓰지 않는다.
  · **주소는 글자로만** — 고정 레퍼런스 주소 가운데 초안 `참고 URL` 칸에 넣을 수 있는 공개 https 주소만 `urls` 에 담는다
    (`content/draft_options.check_url` 과 같은 규칙). 앱은 그 주소를 열거나 가져오지 않는다.
  · 후보의 글(본문)은 돌려주지 않는다 — 번호·종류·제목(별칭)·맞는 주소·점수·이유뿐이다.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

from ..content import draft_options
from ..content import reference_candidates as rules
from ..content import reference_links as link_rules
from ..errors import AppError
from . import reference_links, references

MAX_TOPIC_CHARS = 200
MAX_KEYWORDS = 20


@dataclass(frozen=True)
class Suggestion:
    """제안 결과 — 고른 후보들, 초안 `참고 URL` 에 넣을 수 있는 주소들, 읽은 참고 글·링크 수, 안내."""
    candidates: tuple = ()
    urls: tuple = field(repr=False, default=())
    reference_count: int = 0
    link_count: int = 0
    notes: tuple = ()

    def to_dict(self):
        return {"candidates": [item.to_dict() for item in self.candidates], "urls": list(self.urls), "reference_count": self.reference_count,
                "link_count": self.link_count, "notes": list(self.notes)}


@dataclass(frozen=True)
class Inputs:
    """글감 레퍼런스 후보와 거기서 초안 참고 URL 을 채운 선택 입력 한 쌍."""
    suggestion: Suggestion
    options: object = field(repr=False)


def _topic(topic):
    if not isinstance(topic, str):
        raise AppError("CONTENT_INVALID", {"항목": "글감 주제"})
    text = topic.strip()
    if not text or len(text) > MAX_TOPIC_CHARS:
        raise AppError("CONTENT_INVALID", {"항목": "글감 주제"})
    return text


def _keywords(keywords):
    if keywords is None:
        return ()
    if isinstance(keywords, str):
        keywords = (keywords,)
    try:
        items = tuple(keywords)
    except TypeError:
        raise AppError("CONTENT_INVALID", {"항목": "핵심 키워드"}) from None
    if len(items) > MAX_KEYWORDS or not all(isinstance(item, str) for item in items):
        raise AppError("CONTENT_INVALID", {"항목": "핵심 키워드"})
    return items


def _read_references(ctx):
    """보관한 참고 글을 읽어 후보 견줌 자료로 → `(목록, 읽은 수, 목록이 건너뛴 파일 수, 안내 또는 '')`."""
    try:
        listing = references.list_references(ctx)
    except AppError:
        return (), 0, 0, "참고 글 보관함을 읽지 못해 참고 글 후보는 빠졌어요."
    items, unreadable = [], 0
    for entry in listing.entries:
        try:
            ref = references.open_reference(ctx, entry.ref_id)
        except AppError:
            unreadable += 1
            continue
        items.append(rules.ReferenceText(ref.ref_id, ref.title, ref.body))
    note = f"읽을 수 없는 참고 글 {unreadable}편은 건너뛰었어요." if unreadable else ""
    return tuple(items), len(items), listing.skipped, note


def _read_links(ctx):
    """고정 레퍼런스 링크를 읽어 후보 견줌 자료로 → `(목록, 안내 또는 '')`."""
    try:
        listing = reference_links.list_links(ctx)
    except AppError:
        return (), "고정 레퍼런스를 읽지 못해 링크 후보는 빠졌어요."
    return tuple(rules.ReferenceLink(item.link_id, item.alias, item.url) for item in listing.links), ""


def suggest(ctx, topic, keywords=(), *, limit=5):
    """글감에 맞는 레퍼런스 후보를 고른다 → `Suggestion`. 읽기만 하고 아무것도 저장하지 않는다."""
    text = _topic(topic)
    words = _keywords(keywords)
    notes = []
    refs, ref_count, skipped, ref_note = _read_references(ctx)
    links, link_note = _read_links(ctx)
    for note in (ref_note, link_note):
        if note:
            notes.append(note)
    if skipped:
        notes.append(f"읽을 수 없는 참고 글 파일 {skipped}개는 건너뛰었어요.")
    chosen = rules.suggest(text, words, refs, links, limit=limit)
    urls = _applyable_urls(rules.urls_of(chosen, limit=draft_options.MAX_URLS))
    if not refs and not links and not notes:
        notes.append("등록된 레퍼런스가 아직 없어요. 참고 글 보관함이나 고정 레퍼런스에 더하면 후보가 보여요.")
    return Suggestion(chosen, urls, ref_count, len(links), tuple(notes))


def _applyable_urls(urls):
    """초안 `참고 URL` 규칙(공개 https 주소)을 통과하는 주소만, 겹치지 않게."""
    found, seen = [], set()
    for url in urls:
        try:
            clean = draft_options.check_url(url)
        except AppError:
            continue
        if not clean:
            continue
        key = link_rules.url_key(clean)
        if key in seen:
            continue
        seen.add(key)
        found.append(clean)
        if len(found) >= draft_options.MAX_URLS:
            break
    return tuple(found)


def apply_to_options(options, suggestion):
    """이번 글의 선택 입력(`DraftOptions`)에 제안 주소를 더한다 — 이미 적은 주소를 먼저 두고, 겹치지 않게 `참고 URL` 상한까지. 새 객체를 돌려주고 원래 값을 바꾸지 않는다."""
    if not isinstance(options, draft_options.DraftOptions) or not isinstance(suggestion, Suggestion):
        raise AppError("CONTENT_INVALID", {"항목": "초안 선택 입력"})
    merged, seen = [], set()
    for url in (*options.urls, *suggestion.urls):
        try:
            clean = draft_options.check_url(url)
        except AppError:
            continue
        if not clean:
            continue
        key = link_rules.url_key(clean)
        if key in seen:
            continue
        seen.add(key)
        merged.append(clean)
        if len(merged) >= draft_options.MAX_URLS:
            break
    return dataclasses.replace(options, urls=tuple(merged))


def suggest_for_draft(ctx, topic, keywords=(), *, options=None, limit=5):
    """글감 레퍼런스 후보 → 그 주소를 채운 초안 선택 입력을 한 번에 → `Inputs(suggestion, options)`. 저장하지 않는다."""
    chosen = suggest(ctx, topic, keywords, limit=limit)
    base = draft_options.DraftOptions() if options is None else options
    return Inputs(chosen, apply_to_options(base, chosen))


__all__ = ["Inputs", "MAX_KEYWORDS", "MAX_TOPIC_CHARS", "Suggestion", "apply_to_options", "suggest", "suggest_for_draft"]
