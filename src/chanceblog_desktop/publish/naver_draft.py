"""네이버 **초안 임시저장** 요청·응답 모양과 안전 가드 — 순수 규칙(네트워크·파일·브라우저 없음).

운영자 지시(2027-01-03, `#진행현황 ts: 1798902857.701749`)로 테스트 단계에서 유지해 온 **네이버 임시저장 금지(D-1215)** 를 풀었다.
다만 **실제 발행은 운영자 확인 규칙을 그대로 지킨다** — 이 모듈이 만들 수 있는 요청은 `draft_save` 하나뿐이고,
응답이 초안(`DRAFT`)이 아니면(공개·예약·알 수 없음) 성공으로 받지 않고 `NAVER_DRAFT_BLOCKED` 로 멈춘다.

  · **요청은 한 모양뿐** — `action` 은 늘 `draft_save` 다. 발행(`publish`)·발행하며 저장 같은 다른 동작 이름을 넣을 길이 없다.
    모르는 동작 이름은 `guard_action` 이 `NAVER_DRAFT_BLOCKED` 로 거절한다.
  · **로그인·쿠키·브라우저 자동화는 이 모듈에 없다** — 실제로 네이버에 닿는 일은 부르는 쪽이 주입하는 연결 수단(PC 실기 어댑터)이 한다.
    연결 수단이 없으면 서비스 층이 `NAVER_DRAFT_UNAVAILABLE` 로 명확히 실패한다(가짜 성공 없음).
  · **응답 검사** — 응답은 `state`·`draft_id`(와 선택 `url`)만 있는 사전이어야 하고, `state` 는 글자 그대로 `DRAFT`(대소문자 무시)여야 한다.
    공개 상태(`LIVE`·`PUBLISHED`·`OPEN`·`PUBLIC`)거나 그 밖의 값이면 `NAVER_DRAFT_BLOCKED` 다. 주소는 https 공개 주소일 때만 담는다.
  · 요청·응답 값은 `repr` 에 나오지 않는다(제목·본문·주소).
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from ..content import draft_options
from ..content import reference_links as link_rules
from ..errors import AppError
from ..security import scan
from ..render.naver import NaverPackage

ACTION_DRAFT_SAVE = "draft_save"
ALLOWED_ACTIONS = (ACTION_DRAFT_SAVE,)
DRAFT_STATE = "DRAFT"
PUBLISHED_STATES = frozenset({"LIVE", "PUBLISHED", "PUBLISH", "OPEN", "PUBLIC", "SCHEDULED"})
REQUEST_KEYS = frozenset({"action", "blog_key", "title", "body_html", "body_text", "tags", "category"})
RECEIPT_REQUIRED = frozenset({"state", "draft_id"})
RECEIPT_KEYS = RECEIPT_REQUIRED | {"url"}
BLOG_KEYS = ("naver_a", "naver_b")
MAX_TITLE = 500
MAX_BODY = 1024 * 1024
MAX_CATEGORY = 200
MAX_TAGS = 100
MAX_URL = 500
_DRAFT_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_WHERE = "네이버 초안 임시저장"


def _blocked(detail=""):
    return AppError("NAVER_DRAFT_BLOCKED", {"작업": _WHERE}, detail=detail or _WHERE)


def _invalid():
    return AppError("CONTENT_INVALID", {"항목": _WHERE})


def guard_action(action):
    """동작 이름이 초안 임시저장 하나인지 본다 — 아니면 `NAVER_DRAFT_BLOCKED`. 발행으로 이어지는 이름은 언제나 거절한다."""
    if not isinstance(action, str) or action not in ALLOWED_ACTIONS:
        raise _blocked("초안 임시저장 외의 동작은 허용하지 않는다")
    return ACTION_DRAFT_SAVE


@dataclass(frozen=True)
class DraftRequest:
    """네이버 초안 임시저장 요청 하나 — 블로그 구분(`naver_a`·`naver_b`)·제목·서식 본문·평문 본문·태그·카테고리.
    동작 이름은 칸에 없다(`to_mapping` 이 늘 `draft_save` 로 만든다). 제목·본문은 `repr` 에 나오지 않는다."""
    blog_key: str
    title: str = field(repr=False)
    body_html: str = field(repr=False)
    body_text: str = field(repr=False)
    tags: tuple = ()
    category: str = field(repr=False, default="")

    def __post_init__(self):
        def put(name, value):
            object.__setattr__(self, name, value)

        if self.blog_key not in BLOG_KEYS:
            raise _invalid()
        for name, high in (("title", MAX_TITLE), ("body_html", MAX_BODY), ("body_text", MAX_BODY), ("category", MAX_CATEGORY)):
            value = getattr(self, name)
            if not isinstance(value, str) or len(value) > high:
                raise _invalid()
        if not self.title.strip() or not self.body_html.strip() or not self.body_text.strip():
            raise _invalid()
        if isinstance(self.tags, str) or not isinstance(self.tags, (tuple, list)) or len(self.tags) > MAX_TAGS or not all(isinstance(tag, str) for tag in self.tags):
            raise _invalid()
        put("tags", tuple(self.tags))

    def to_mapping(self):
        """연결 수단에 넘기는 사전 — 동작은 늘 `draft_save` 다(발행 플래그 같은 칸은 없다)."""
        return {"action": guard_action(ACTION_DRAFT_SAVE), "blog_key": self.blog_key, "title": self.title, "body_html": self.body_html,
                "body_text": self.body_text, "tags": self.tags, "category": self.category}


@dataclass(frozen=True)
class DraftReceipt:
    """네이버가 돌려준 초안 저장 확인 — 상태는 늘 `DRAFT`, 초안 번호와 안전한 주소(없으면 빈 글)."""
    draft_id: str
    url: str = field(repr=False, default="")
    state: str = DRAFT_STATE

    def to_dict(self):
        return {"state": self.state, "draft_id": self.draft_id, "url": self.url}


def from_package(package):
    """네이버 복사용 패키지(`render.naver.NaverPackage`) → 초안 임시저장 요청. 키·토큰 모양 글이 있으면 `DRAFT_SECRET_FOUND` 로 보내지 않는다."""
    if not isinstance(package, NaverPackage):
        raise _invalid()
    findings = scan.scan_fields({"제목": package.title, "본문": package.body_text})
    if findings:
        first = findings[0]
        raise AppError("DRAFT_SECRET_FOUND", {"위치": f"{first.where} {first.line}번째 줄"})
    return DraftRequest(package.profile_key, package.title, package.body_html, package.body_text, tuple(package.tags), package.category)


def _safe_url(value):
    """응답의 주소 → 보여 줄 수 있는 https 공개 주소(아니면 빈 글 — 성공 여부는 상태로만 판단한다)."""
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_URL:
        return ""
    text = value.strip()
    try:
        clean = draft_options.check_url(text)
    except AppError:
        return ""
    if not clean or link_rules.url_reason(clean) is not None:
        return ""
    return clean


def validate_receipt(raw):
    """네이버 응답 사전 → `DraftReceipt`. 초안(`DRAFT`)이 아니거나 모양이 틀리면 성공으로 받지 않고 `NAVER_DRAFT_BLOCKED`."""
    if not isinstance(raw, Mapping):
        raise _blocked("응답이 사전이 아니다")
    keys = set(raw)
    if not RECEIPT_REQUIRED <= keys or not keys <= RECEIPT_KEYS:
        raise _blocked("응답 칸 모양이 다르다")
    state = raw.get("state")
    if not isinstance(state, str):
        raise _blocked("상태가 글자가 아니다")
    normalized = state.strip().upper()
    if normalized in PUBLISHED_STATES:
        raise _blocked("초안이 아닌 공개 상태다")
    if normalized != DRAFT_STATE:
        raise _blocked("초안 상태를 확인하지 못했다")
    draft_id = raw.get("draft_id")
    if not isinstance(draft_id, str) or _DRAFT_ID.fullmatch(draft_id) is None:
        raise _blocked("초안 번호 모양이 다르다")
    url = _safe_url(raw.get("url", ""))
    return DraftReceipt(draft_id, url, DRAFT_STATE)


__all__ = ["ACTION_DRAFT_SAVE", "ALLOWED_ACTIONS", "BLOG_KEYS", "DRAFT_STATE", "DraftReceipt", "DraftRequest", "MAX_BODY", "MAX_TITLE", "PUBLISHED_STATES",
           "RECEIPT_KEYS", "RECEIPT_REQUIRED", "REQUEST_KEYS", "from_package", "guard_action", "validate_receipt"]
