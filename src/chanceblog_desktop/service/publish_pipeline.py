"""자동 발행 파이프라인 — 채널 어댑터 계약과 순서 실행(운영자 목표 2, 2027-01-03; 결정 D-1221).

한 글(승인해 둔 글 번호)을 여러 채널에 차례로 보내되, **채널마다 넘지 못하는 상한**을 계약으로 못박는다.
실제 일은 기존 흐름이 하고(`pages_flow`·`blogger_flow`·`naver_draft`), 이 모듈은 그 흐름을 같은 모양으로 불러 결과를 모은다:

  · `github_pages` → `branch_only`: `pages_flow.run_pages_publish(..., wait=False)` — 새 가지에만 올리고 병합은 사람이 한다(공개 발행 없음).
  · `blogger_en`·`blogger_ko` → `draft_only`: `blogger_flow.save_blogger_draft` — Blogger 초안까지만(공개 발행 없음).
  · `naver_a`·`naver_b` → `draft_only`: `naver_draft.save_draft` — 네이버 **임시저장**까지만. 발행은 하지 않는다(운영자 확인 규칙 유지).

규칙:
  · **확인 없이는 아무것도 보내지 않는다** — `confirmed is True` 가 아니면 `CONFIRMATION_REQUIRED`.
  · **대상 검사는 실행 전에** — 모르는 대상·빈 목록은 `CONTENT_INVALID`, 겹친 대상은 하나로 줄인다.
  · **채널 어댑터 계약** — 어댑터는 `fn(ctx, PublishRequest) -> ChannelResult` 이고, 결과의 대상·가족·방식은 요청과 같아야 한다.
    방식을 부풀린 결과(예: `draft_only` 대상에 `publish`)는 계약 위반으로 `CONTENT_INVALID` 다(성공으로 세지 않는다).
  · **한 채널의 실패가 다음 채널을 막지 않는다** — `AppError` 는 그 채널의 실패 결과(코드·문구)로 남기고 다음 대상을 이어 간다.
    다른 예외(코드 버그)는 숨기지 않고 그대로 올린다.
  · **중복 발행 방지 키(2027-01-03 밤샘 00:52, 안건 4)** — 발행 이력 원장(`publish_ledger.py`, 데이터 폴더의 `publish/publish_ledger.json`)에 `글 번호 + 채널` 조합의 결과를 남긴다.
    이미 성공한 채널은 다시 실행해도 보내지 않고 상태 `SKIPPED_ALREADY_PUBLISHED` 로 건너뛰며, 실패한 채널만 다시 시도한다.
    성공 기록이 있는 채널을 일부러 다시 보내려면 `force is True` 를 이름 붙은 인자로 넘겨야 한다(기본은 중복 방지 — 다른 참 같은 값은 무시한다).
    실패는 원장에 오류 코드·시각·한 줄 안내로 남기되 성공 키(`status: published`)로 적지 않는다. 원장이 깨졌거나 모양이 틀리면 아무것도 보내지 않고 `SETTINGS_INVALID` 로 멈춘다.
  · 결과에는 본문·복사용 글·비밀 값을 넣지 않는다 — 상태·주소·한 줄 안내·오류 코드뿐이다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..content import status as st
from ..errors import AppError
from . import publish_ledger as ledger_rules
from .projects import require_confirmation

TARGETS = ("github_pages", "blogger_en", "blogger_ko", "naver_a", "naver_b")
CHANNEL_FAMILY = {"github_pages": "github", "blogger_en": "blogger", "blogger_ko": "blogger", "naver_a": "naver", "naver_b": "naver"}
CHANNEL_MODE = {"github_pages": "branch_only", "blogger_en": "draft_only", "blogger_ko": "draft_only", "naver_a": "draft_only", "naver_b": "draft_only"}
CHANNEL_LABEL = {"github_pages": "GitHub Pages", "blogger_en": "Blogger(영문)", "blogger_ko": "Blogger(한글)", "naver_a": "네이버 A", "naver_b": "네이버 B"}
MAX_DRAFT_ID = 100
STATUS_SKIPPED = "SKIPPED_ALREADY_PUBLISHED"              # 이미 성공한 채널 — 다시 보내지 않았다
SKIPPED_MESSAGE = "이미 성공한 채널이라 다시 보내지 않았어요."


@dataclass(frozen=True)
class PublishRequest:
    """채널 어댑터 하나에 넘기는 요청 — 글 번호·대상·가족·넘지 못하는 방식(상한)."""
    draft_id: str = field(repr=False)
    target: str
    family: str
    mode: str


@dataclass(frozen=True)
class ChannelResult:
    """채널 하나의 결과 — 성공 여부·상태·안전한 주소·한 줄 안내·오류 코드. 본문은 담지 않는다."""
    target: str
    family: str
    mode: str
    ok: bool
    status: str
    link: str = field(repr=False, default="")
    message: str = ""
    error_code: str = ""

    @property
    def skipped(self):
        """이미 성공한 채널이라 건너뛰었나 — 성공 키가 있으면 그 채널은 보내지 않는다."""
        return self.ok is True and self.status == STATUS_SKIPPED

    def to_dict(self):
        return {"target": self.target, "family": self.family, "mode": self.mode, "ok": self.ok, "status": self.status, "link": self.link,
                "message": self.message, "error_code": self.error_code, "skipped": self.skipped}


@dataclass(frozen=True)
class PipelineReport:
    """파이프라인 한 번의 결과 모음 — 대상 순서 그대로다."""
    draft_id: str = field(repr=False)
    results: tuple = ()

    @property
    def ok(self):
        return bool(self.results) and all(item.ok for item in self.results)

    @property
    def skipped(self):
        """이미 성공한 채널이라 건너뛴 결과 수 — 성공·실패와 따로 센다."""
        return sum(1 for item in self.results if item.skipped)

    @property
    def succeeded(self):
        return sum(1 for item in self.results if item.ok and not item.skipped)

    @property
    def failed(self):
        return sum(1 for item in self.results if not item.ok)

    def to_dict(self):
        return {"draft_id": self.draft_id, "ok": self.ok, "succeeded": self.succeeded, "failed": self.failed, "skipped": self.skipped,
                "results": [item.to_dict() for item in self.results]}

    @property
    def summary_text(self):
        """사람이 읽는 요약 한 덩어리 — 본문·복사용 글·비밀 값은 없다."""
        lines = []
        for item in self.results:
            if item.skipped:
                head = f"{CHANNEL_LABEL.get(item.target, item.target)} — 건너뜀 · 상태 {item.status}"
            else:
                head = f"{CHANNEL_LABEL.get(item.target, item.target)} — {'성공' if item.ok else '실패'} · 상태 {item.status or '알 수 없음'}"
            if not item.ok and item.error_code:
                head += f" ({item.error_code})"
            if item.message:
                head += f" · {item.message}"
            lines.append(head)
        lines.append(f"성공 {self.succeeded}개 · 실패 {self.failed}개" + (f" · 건너뜀 {self.skipped}개" if self.skipped else ""))
        return "\n".join(lines)


def _targets(targets):
    """대상 목록 검사 → 겹치지 않는 순서 목록. 문자열 하나·빈 목록·모르는 대상은 `CONTENT_INVALID`."""
    if isinstance(targets, (str, bytes)) or targets is None:
        raise AppError("CONTENT_INVALID", {"항목": "발행 대상"})
    try:
        items = list(targets)
    except TypeError:
        raise AppError("CONTENT_INVALID", {"항목": "발행 대상"}) from None
    if not items:
        raise AppError("CONTENT_INVALID", {"항목": "발행 대상"})
    ordered = []
    for target in items:
        if not isinstance(target, str) or target not in TARGETS:
            raise AppError("CONTENT_INVALID", {"항목": "발행 대상"})
        if target not in ordered:
            ordered.append(target)
    return tuple(ordered)


def _custom_adapters(adapters):
    if adapters is None:
        return {}
    if not isinstance(adapters, dict):
        raise AppError("CONTENT_INVALID", {"항목": "발행 채널 어댑터"})
    for target, fn in adapters.items():
        if target not in TARGETS or not callable(fn):
            raise AppError("CONTENT_INVALID", {"항목": "발행 채널 어댑터"})
    return dict(adapters)


def _failed(request, error):
    rendered = error.rendered()
    return ChannelResult(request.target, request.family, request.mode, False, "FAILED", "", rendered.message, error.code)


def _default_adapter(ctx, request, naver_transport):
    """기존 흐름 재사용 — 각 흐름의 관문·확인이 그대로 마지막 문이다. 없는 연결 수단은 그 흐름이 실패로 알린다."""
    if request.family == "github":
        from . import pages_flow
        report = pages_flow.run_pages_publish(ctx, request.draft_id, confirmed=True, wait=False)
        return ChannelResult(request.target, request.family, request.mode, True, report.status, report.link or report.url or "",
                             "GitHub 새 가지에 올렸어요. 공개는 GitHub에서 직접 병합해 주세요.")
    if request.family == "blogger":
        from . import blogger_flow
        saved = blogger_flow.save_blogger_draft(ctx, request.draft_id, request.target, confirmed=True)
        return ChannelResult(request.target, request.family, request.mode, True, st.DRAFT_SAVED, saved.url or "",
                             "Blogger 초안으로 저장했어요. 공개는 Blogger에서 직접 해 주세요.")
    from . import naver_draft
    saved = naver_draft.save_draft(ctx, request.draft_id, request.target, confirmed=True, transport=naver_transport)
    return ChannelResult(request.target, request.family, request.mode, True, saved.state, saved.url or "",
                         "네이버에 초안으로만 저장했어요. 발행 버튼은 누르지 않았어요.")


def _contract_ok(request, result):
    """어댑터 결과가 계약과 같은가 — 결과 모양·대상·가족·방식이 요청과 같고, 성공이면 상태가 있어야 한다."""
    return (isinstance(result, ChannelResult) and result.target == request.target and result.family == request.family
            and result.mode == request.mode and isinstance(result.ok, bool) and isinstance(result.status, str)
            and isinstance(result.link, str) and isinstance(result.message, str) and isinstance(result.error_code, str)
            and (result.ok is False or bool(result.status.strip())))


def run_pipeline(ctx, draft_id, targets, *, confirmed=False, adapters=None, naver_transport=None, force=False):
    """승인해 둔 글 하나를 여러 채널로 보낸다 → `PipelineReport`. 확인이 없으면 아무것도 하지 않는다.
    `adapters` 는 시험용 가짜 어댑터 자리다(대상 → `fn(ctx, PublishRequest) -> ChannelResult`).
    발행 이력 원장(`publish_ledger.py`)을 먼저 읽어 **이미 성공한 `글 번호 + 채널` 은 건너뛰고**(`SKIPPED_ALREADY_PUBLISHED`), 실패했거나 처음 보는 채널만 보낸다.
    이름 붙은 인자 `force` 가 정확히 `True` 일 때만 성공한 채널도 다시 보낸다(기본 `False` — 중복 방지). 성공·실패는 채널 하나마다 원장에 바로 적는다."""
    require_confirmation(confirmed, "자동 발행 파이프라인 실행 — 채널마다 초안·새 가지만 만들고 공개 발행은 하지 않아요")
    if not isinstance(draft_id, str) or not draft_id.strip() or len(draft_id.strip()) > MAX_DRAFT_ID:
        raise AppError("CONTENT_INVALID", {"항목": "글 번호"})
    ordered = _targets(targets)
    custom = _custom_adapters(adapters)
    draft = draft_id.strip()
    ledger = ledger_rules.PublishLedger(ledger_rules.ledger_path(ctx))
    data = ledger.load()                                        # 깨진 원장이면 아무것도 보내기 전에 SETTINGS_INVALID 로 멈춘다
    results = []
    for target in ordered:
        request = PublishRequest(draft, target, CHANNEL_FAMILY[target], CHANNEL_MODE[target])
        published = ledger.published(data, draft, target)
        if published is not None and force is not True:       # 성공 키 — 같은 글·같은 채널은 다시 보내지 않는다
            results.append(ChannelResult(target, request.family, request.mode, True, STATUS_SKIPPED, published.get("link", ""), SKIPPED_MESSAGE))
            continue
        adapter = custom.get(target)
        try:
            result = adapter(ctx, request) if adapter is not None else _default_adapter(ctx, request, naver_transport)
        except AppError as error:
            failed = _failed(request, error)
            ledger.record_failure(data, draft, target, failed.error_code, failed.message, ctx.stamp())       # 실패 이력 — 성공 키가 아니다
            ledger.save(data)
            results.append(failed)
            continue
        if not _contract_ok(request, result):
            raise AppError("CONTENT_INVALID", {"항목": "발행 채널 어댑터 결과"}, detail=f"{target} 어댑터가 계약과 다른 결과를 냈다")
        if result.ok:
            ledger.record_success(data, draft, target, result.status, result.link, ctx.stamp())
        else:
            ledger.record_failure(data, draft, target, result.error_code, result.message, ctx.stamp())
        ledger.save(data)
        results.append(result)
    return PipelineReport(draft, tuple(results))


__all__ = ["CHANNEL_FAMILY", "CHANNEL_LABEL", "CHANNEL_MODE", "ChannelResult", "MAX_DRAFT_ID", "PipelineReport", "PublishRequest", "SKIPPED_MESSAGE", "STATUS_SKIPPED", "TARGETS", "run_pipeline"]
