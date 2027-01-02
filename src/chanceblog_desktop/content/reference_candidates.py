"""글감 레퍼런스 후보 고르기 — 순수 규칙(파일·네트워크·시계·무작위·화면 없음).

글감(주제·핵심 키워드)이 주어지면 보관한 참고 글(`references`)과 고정 레퍼런스 링크(`reference_links`) 가운데
그 글감에 **맞는 것**을 점수로 골라 앞의 몇 개만 돌려준다. 앱이 주소를 열거나 가져오지 않는다 — 글자만 견준다.

  · **맞춤** — 호환 문자를 풀고(NFKC) 소문자로 하고 공백을 정리한 글끼리 견준다. 낱말은 공백·구두점으로 나누고
    두 글자 이상만 본다(한 글자 낱말은 너무 넓게 걸린다). 주제 문구 전체(`에너지 절약`)와 그 낱말(`에너지`·`절약`)을
    모두 견준다.
  · **점수** — 참고 글: 제목에 있으면 +5, 본문에 있으면 나온 횟수만큼(최대 5). 링크: 별칭에 있으면 +5,
    주소의 사이트 이름·경로에 있으면 +2. 점수가 0이면 후보가 아니다.
  · **순서** — 점수가 높은 것부터, 같으면 참고 글이 링크보다 먼저, 같으면 번호 순. 같은 입력은 늘 같은 결과다.
  · **글은 돌려주지 않는다** — 후보에는 번호·종류·제목(별칭)·맞는 주소(링크만)·점수·맞은 낱말·이유만 담고
    본문(`body`)은 담지 않는다(`repr` 에도 글·주소가 없다).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

from . import reference_links as link_rules

KIND_REFERENCE = "reference"
KIND_LINK = "link"
KIND_ORDER = {KIND_REFERENCE: 0, KIND_LINK: 1}
MAX_TERMS = 12                       # 견줄 낱말 상한
MIN_TERM_CHARS = 2                   # 두 글자 이상만 낱말로 본다
MAX_LIMIT = 10                       # 후보 상한(그보다 크게 청해도 이만큼)
TITLE_SCORE = 5
BODY_SCORE_CAP = 5
ALIAS_SCORE = 5
URL_SCORE = 2
_TERM_SPLIT = re.compile(r"[^0-9A-Za-z가-힣]+")

REASON_TITLE = "제목 일치"
REASON_BODY = "본문 일치"
REASON_ALIAS = "별칭 일치"
REASON_URL = "주소 일치"


@dataclass(frozen=True)
class ReferenceText:
    """후보로 견줄 참고 글 하나 — 번호·제목·본문. 제목과 본문은 `repr` 에 나오지 않는다."""
    ref_id: str
    title: str = field(repr=False)
    body: str = field(repr=False)


@dataclass(frozen=True)
class ReferenceLink:
    """후보로 견줄 고정 레퍼런스 링크 하나 — 번호·별칭·주소. 별칭과 주소는 `repr` 에 나오지 않는다."""
    link_id: str
    alias: str = field(repr=False)
    url: str = field(repr=False)


@dataclass(frozen=True)
class Candidate:
    """고른 후보 하나 — 종류(`reference`·`link`)·번호·제목(별칭)·맞는 주소(링크만)·점수·맞은 낱말·이유."""
    kind: str
    item_id: str
    title: str = field(repr=False)
    url: str = field(repr=False)
    score: int
    matched: tuple = field(repr=False)
    reasons: tuple

    def to_dict(self):
        return {"kind": self.kind, "id": self.item_id, "title": self.title, "url": self.url, "score": self.score, "reasons": list(self.reasons)}


def normalize(text):
    """견주는 모양 — 호환 문자를 풀고(NFKC) 공백을 하나로 접고 소문자로 한다. 글이 아니면 빈 글."""
    if not isinstance(text, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def terms_of(topic, keywords=()):
    """주제·키워드 → 견줄 낱말 목록(중복 없이, 나온 순서대로, 최대 `MAX_TERMS`개). 두 글자 이상만 본다."""
    parts = [topic]
    if isinstance(keywords, str):
        keywords = (keywords,)
    try:
        parts.extend(keywords)
    except TypeError:
        pass
    found, seen = [], set()
    for part in parts:
        if not isinstance(part, str):
            continue
        whole = normalize(part)
        pieces = [whole, *_TERM_SPLIT.split(whole)]
        for piece in pieces:
            term = piece.strip()
            if len(term) < MIN_TERM_CHARS or term in seen:
                continue
            seen.add(term)
            found.append(term)
            if len(found) >= MAX_TERMS:
                return tuple(found)
    return tuple(found)


def _count(haystack, term, cap):
    hits = haystack.count(term)
    return min(hits, cap)


def _link_haystack(url):
    """주소에서 견줄 글자 — 사이트 이름과 퍼센트를 푼 경로만(질의·조각은 보지 않는다)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    path = unquote(parts.path or "")
    return normalize(f"{parts.hostname or ''} {path}")


def _reference_candidate(item, terms):
    title = normalize(item.title)
    body = normalize(item.body)
    matched, reasons, score = [], [], 0
    for term in terms:
        in_title, body_hits = term in title, _count(body, term, BODY_SCORE_CAP)
        if not in_title and not body_hits:
            continue
        matched.append(term)
        if in_title:
            score += TITLE_SCORE
            if REASON_TITLE not in reasons:
                reasons.append(REASON_TITLE)
        if body_hits:
            score += body_hits
            if REASON_BODY not in reasons:
                reasons.append(REASON_BODY)
    if not score:
        return None
    return Candidate(KIND_REFERENCE, item.ref_id, item.title, "", score, tuple(matched), tuple(reasons))


def _link_candidate(item, terms):
    if link_rules.url_reason(item.url) is not None:
        return None
    alias = normalize(item.alias)
    where = _link_haystack(item.url)
    matched, reasons, score = [], [], 0
    for term in terms:
        in_alias, in_url = term in alias, term in where
        if not in_alias and not in_url:
            continue
        matched.append(term)
        if in_alias:
            score += ALIAS_SCORE
            if REASON_ALIAS not in reasons:
                reasons.append(REASON_ALIAS)
        if in_url:
            score += URL_SCORE
            if REASON_URL not in reasons:
                reasons.append(REASON_URL)
    if not score:
        return None
    return Candidate(KIND_LINK, item.link_id, item.alias, item.url, score, tuple(matched), tuple(reasons))


def suggest(topic, keywords=(), references=(), links=(), *, limit=5):
    """글감에 맞는 레퍼런스 후보 → `tuple[Candidate, ...]`(점수 높은 순, 최대 `limit`개). 같은 입력은 같은 결과다."""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("limit must be a positive integer")
    limit = min(limit, MAX_LIMIT)
    terms = terms_of(topic, keywords)
    if not terms:
        return ()
    found = []
    for item in references or ():
        if isinstance(item, ReferenceText):
            candidate = _reference_candidate(item, terms)
            if candidate is not None:
                found.append(candidate)
    for item in links or ():
        if isinstance(item, ReferenceLink):
            candidate = _link_candidate(item, terms)
            if candidate is not None:
                found.append(candidate)
    found.sort(key=lambda item: (-item.score, KIND_ORDER.get(item.kind, 9), item.item_id))
    return tuple(found[:limit])


def urls_of(candidates, *, limit=None):
    """후보 가운데 링크의 주소만(나온 순서대로, 겹치지 않게) — 공개 https 주소인 것만 돌려준다."""
    found, seen = [], set()
    for item in candidates or ():
        if item.kind != KIND_LINK or not item.url:
            continue
        if not item.url.casefold().startswith("https://") or link_rules.url_reason(item.url) is not None:
            continue
        key = link_rules.url_key(item.url)
        if key in seen:
            continue
        seen.add(key)
        found.append(item.url)
        if limit is not None and len(found) >= limit:
            break
    return tuple(found)


__all__ = ["ALIAS_SCORE", "BODY_SCORE_CAP", "Candidate", "KIND_LINK", "KIND_REFERENCE", "MAX_LIMIT", "MAX_TERMS", "MIN_TERM_CHARS", "REASON_ALIAS", "REASON_BODY",
           "REASON_TITLE", "REASON_URL", "ReferenceLink", "ReferenceText", "TITLE_SCORE", "URL_SCORE", "normalize", "suggest", "terms_of", "urls_of"]
