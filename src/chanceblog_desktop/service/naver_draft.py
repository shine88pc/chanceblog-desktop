"""네이버 **초안 임시저장** 흐름(서비스) — 승인해 둔 네이버 복사용 패키지를 초안으로만 저장하는 연결 계층.

운영자 지시(2027-01-03)로 테스트 단계의 네이버 임시저장 금지(D-1215)를 풀었지만, **실제 발행은 운영자 확인 규칙을 그대로 지킨다**.
이 모듈은 발행을 할 수 있는 길을 아예 만들지 않는다:

  · 승인된 패키지만 보낸다 — `review.read_naver_package` 로 저장된 패키지를 읽는다(검토 중이면 승인하지 않고 거절, 복사 준비·복사함만).
    사람의 확인(`confirmed=True`)이 없으면 `CONFIRMATION_REQUIRED` 로 아무것도 보내지 않는다.
  · 요청은 `publish.naver_draft` 의 `draft_save` 하나뿐이고, 응답이 `DRAFT` 가 아니면 `NAVER_DRAFT_BLOCKED` 로 멈춘다(공개 상태를 성공으로 받지 않는다).
  · **연결 수단(transport)은 부르는 쪽이 주입한다** — 이 빌드에는 네이버 로그인·쿠키·브라우저 자동화 연결 수단이 없다.
    연결 수단이 없거나 부를 수 없으면 아무것도 보내지 않고 `NAVER_DRAFT_UNAVAILABLE` 로 실패한다(가짜 성공 없음).
    연결 수단이 낸 `AppError` 는 그대로 전하며, 그 밖의 예외는 종류 이름만 세부에 남기고 `NAVER_DRAFT_UNAVAILABLE` 로 바꾼다.
  · 이 흐름은 글 상태를 바꾸지 않는다 — 네이버 임시저장은 운영자가 네이버 화면에서 확인하는 일이고, 복사·발행 기록은 기존 규칙 그대로다.
    파일을 쓰지 않고 네트워크·하위 프로세스도 직접 쓰지 않는다(연결 수단만 예외).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..errors import AppError
from ..publish import naver_draft as contract
from . import review
from .projects import require_confirmation

BLOG_KEYS = ("naver_a", "naver_b")
TRANSPORT_METHOD = "save_draft"
_WHERE = "네이버 초안 임시저장"


@dataclass(frozen=True)
class NaverDraftResult:
    """네이버 초안 임시저장 결과 — 글 번호·블로그·상태(늘 `DRAFT`)·초안 번호·안전한 주소. 주소는 `repr` 에 나오지 않는다."""
    project_id: str
    blog: str
    state: str
    draft_id: str
    url: str = field(repr=False, default="")

    def to_dict(self):
        return {"project_id": self.project_id, "blog": self.blog, "state": self.state, "draft_id": self.draft_id, "url": self.url}


def _callable_transport(transport):
    """주입한 연결 수단에서 부를 수 있는 것 → 호출 함수 또는 None. 부를 수 없으면 아무것도 하지 않는다."""
    if transport is None:
        return None
    if callable(transport):
        return transport
    method = getattr(transport, TRANSPORT_METHOD, None)
    return method if callable(method) else None


def save_draft(ctx, text_id, blog, *, confirmed=False, transport=None):
    """승인된 네이버 패키지를 초안으로만 저장한다 → `NaverDraftResult`. 확인이 없거나 승인 전이면 아무것도 보내지 않는다.
    연결 수단이 없으면 `NAVER_DRAFT_UNAVAILABLE`, 응답이 초안이 아니면 `NAVER_DRAFT_BLOCKED` 다."""
    require_confirmation(confirmed, "네이버 초안 임시저장 — 네이버 글쓰기 화면의 임시저장까지만 하고 발행은 하지 않아요")
    if blog not in BLOG_KEYS:
        raise AppError("CONTENT_INVALID", {"항목": "네이버 블로그 구분"})
    issue = review.read_naver_package(ctx, text_id, blog)                 # 승인(복사 준비·복사함)된 저장 패키지만 — 읽기만 한다
    request = contract.from_package(issue.package)
    sender = _callable_transport(transport)
    if sender is None:
        raise AppError("NAVER_DRAFT_UNAVAILABLE", {"작업": _WHERE}, detail="연결 수단이 주입되지 않았다")
    try:
        raw = sender(request.to_mapping())
    except AppError:
        raise
    except Exception as error:                                           # 연결 수단의 내부 오류 — 값·경로 없이 종류만 남긴다
        raise AppError("NAVER_DRAFT_UNAVAILABLE", {"작업": _WHERE}, detail=f"연결 수단 오류: {type(error).__name__}") from None
    receipt = contract.validate_receipt(raw)
    return NaverDraftResult(issue.project_id, blog, receipt.state, receipt.draft_id, receipt.url)


__all__ = ["BLOG_KEYS", "NaverDraftResult", "TRANSPORT_METHOD", "save_draft"]
