"""발행 경로(텔레그램 3단계, 결정 D-1177, 설계 docs/TELEGRAM_NLP.md §5·§8 3단계) — 승인 payload를 기존 발행 흐름으로 잇는다.

기존 경로는 그대로 재사용하고 새 접속·새 호스트·새 스위치는 만들지 않는다:
  · 네이버(`naver_a`·`naver_b`)는 반자동만 — 복사용 패키지를 내어 주고(채우기/복사 준비) 발행 버튼은 운영자가 직접 누른다.
    텔레그램 승인이 있어도, payload가 `approve_then_publish`라고 적혀 있어도 자동 게재로 바꾸지 않는다.
  · Blogger(`blogger_en`·`blogger_ko`)는 승인 뒤에도 초안 저장까지만 — 공개 발행 요청 자체가 없다(앱 토글 D-1176·관문 그대로).
  · GitHub Pages(`github_pages`)는 승인 뒤에도 새 가지 올리기까지만 — main 병합은 사람이 하고, 외부 쓰기 스위치가 꺼져 있으면 막힌다.
승인 전에는 아무것도 실행하지 않는다: `plan_publish`·`request_publish_approval`은 계획·확인 요청만 만들고,
실행은 승인 단추 결정(`approved is True`)을 받은 `execute_decision`만 한다. 반려·다른 종류의 결정은 실행하지 않는다.
payload는 실행 직전에 다시 계획으로 정규화하므로, 저장된 payload가 발행 방식을 부풀려 적어도 위 상한을 넘지 못한다.
결과 알림 글(`result_text`)에는 본문·복사용 글·비밀 값을 넣지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..content import status as st
from ..errors import AppError

NAVER_TARGETS = ("naver_a", "naver_b")
BLOGGER_TARGETS = ("blogger_en", "blogger_ko")
PAGES_TARGET = "github_pages"
TARGETS = NAVER_TARGETS + BLOGGER_TARGETS + (PAGES_TARGET,)
MODES = ("draft_only", "semi_auto", "approve_then_publish")
_DRAFT_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")

_NEXT_STEP = {
    "naver": "복사용 글을 네이버 글쓰기 화면에 붙여 넣고 발행 버튼은 직접 눌러 주세요. 발행 뒤에는 글 주소를 기록해 주세요.",
    "blogger": "Blogger 초안함에 저장됐는지 확인하고, 공개는 Blogger에서 직접 해 주세요.",
    "pages": "새 가지가 올라가면 GitHub에서 내용을 보고 직접 병합해 주세요. 병합 전에는 공개되지 않아요.",
}
_SUMMARY = {
    "naver": "네이버 반자동으로 준비할까요? 복사용 글까지만 만들고 발행 버튼은 직접 누르셔야 해요.",
    "blogger": "Blogger에 초안으로만 저장할까요? 공개 발행은 하지 않아요.",
    "pages": "GitHub Pages 새 가지에만 올릴까요? main 병합은 직접 하셔야 하고 병합 전에는 공개되지 않아요.",
}


def family_of(target_blog):
    if target_blog in NAVER_TARGETS:
        return "naver"
    if target_blog in BLOGGER_TARGETS:
        return "blogger"
    if target_blog == PAGES_TARGET:
        return "pages"
    return ""


@dataclass(frozen=True)
class PublishPlan:
    """발행 계획 — 실행이 아니라 확인 메시지와 payload의 재료다."""

    draft_id: str
    target_blog: str
    family: str
    publish_mode: str               # 정규화된 방식: 네이버 semi_auto, Blogger·Pages draft_only
    downgraded: bool = False        # 요청 방식이 상한을 넘어 낮춰졌는가

    @property
    def summary(self):
        lines = [_SUMMARY[self.family], f"대상 블로그: {self.target_blog}", f"글 번호: {self.draft_id}"]
        if self.downgraded:
            lines.append("자동·공개 발행은 꺼져 있어 요청한 방식을 낮췄어요.")
        return "\n".join(lines)

    @property
    def next_step(self):
        return _NEXT_STEP[self.family]

    @property
    def payload(self):
        return (("intent", "publish_prepare"), ("draft_id", self.draft_id),
                ("publish_mode", self.publish_mode), ("target_blog", self.target_blog))


@dataclass(frozen=True)
class PublishResult:
    """승인 결정 하나의 실행 결과 — 복사용 글은 화면 전달용으로만 담고 알림 글에는 넣지 않는다."""

    executed: bool
    target_blog: str = ""
    publish_mode: str = ""
    status: str = ""
    next_step: str = ""
    link: str = ""
    copy_text: str = field(default="", repr=False)


def plan_publish(draft_id, target_blog, publish_mode=""):
    """계획만 만든다 — 파일·접속·상태 변경 없음. 대상·방식이 틀리면 CONTENT_INVALID로 거절한다(fail closed)."""
    if not isinstance(draft_id, str) or _DRAFT_ID.fullmatch(draft_id.strip()) is None:
        raise AppError("CONTENT_INVALID", {"항목": "글 번호"})
    family = family_of(target_blog)
    if not family:
        raise AppError("CONTENT_INVALID", {"항목": "대상 블로그"}, detail=str(target_blog)[:40])
    mode = publish_mode.strip() if isinstance(publish_mode, str) else ""
    if mode and mode not in MODES:
        raise AppError("CONTENT_INVALID", {"항목": "발행 방식"}, detail=mode[:40])
    allowed = "semi_auto" if family == "naver" else "draft_only"
    return PublishPlan(draft_id.strip(), target_blog, family, allowed, downgraded=bool(mode) and mode != allowed)


def request_publish_approval(ctx, draft_id, target_blog, publish_mode="", *, bot=None, net=None, keystore=None, now=None):
    """텔레그램 확인 메시지(요약 + 승인/반려 단추)를 보내고 command_id를 돌려준다 — 실행은 하지 않는다.

    텔레그램 스위치가 꺼져 있으면 기존 관문이 먼저 막는다(확인 대기조차 만들지 않는다).
    """
    plan = plan_publish(draft_id, target_blog, publish_mode)
    from . import telegram
    return telegram.request_approval(ctx, kind="publish_prepare", summary=plan.summary, payload=plan.payload,
                                     bot=bot, net=net, keystore=keystore, now=now)


def _default_handler(ctx, plan):
    """기존 흐름 재사용 — 각 흐름의 관문·확인이 그대로 마지막 문이다."""
    if plan.family == "naver":
        from . import review
        issue = review.issue_naver_package(ctx, plan.draft_id, plan.target_blog)
        return PublishResult(True, plan.target_blog, plan.publish_mode, issue.status, plan.next_step, "", issue.copy_text)
    if plan.family == "blogger":
        from . import blogger_flow
        saved = blogger_flow.save_blogger_draft(ctx, plan.draft_id, plan.target_blog, confirmed=True)
        return PublishResult(True, plan.target_blog, plan.publish_mode, st.DRAFT_SAVED, plan.next_step, saved.url or "")
    from . import pages_flow
    report = pages_flow.run_pages_publish(ctx, plan.draft_id, confirmed=True, wait=False)
    return PublishResult(True, plan.target_blog, plan.publish_mode, report.status, plan.next_step, report.link or "")


def execute_decision(ctx, decision, *, handlers=None):
    """승인 단추 결정 하나를 실행한다 — 반려·승인 아님·발행 준비가 아닌 결정은 아무것도 실행하지 않는다.

    `handlers`는 시험용 가짜 어댑터 자리다(대상 블로그 → `fn(ctx, plan) -> PublishResult`).
    """
    payload = dict(getattr(decision, "payload", ()) or ())
    if getattr(decision, "approved", False) is not True:
        return PublishResult(False, payload.get("target_blog", ""), payload.get("publish_mode", ""), "rejected",
                             "반려되어 실행하지 않았어요.")
    if getattr(decision, "kind", "") != "publish_prepare" and payload.get("intent") != "publish_prepare":
        return PublishResult(False, payload.get("target_blog", ""), payload.get("publish_mode", ""), "skipped",
                             "발행 준비 결정이 아니라 실행하지 않았어요.")
    plan = plan_publish(payload.get("draft_id", ""), payload.get("target_blog", ""), payload.get("publish_mode", ""))
    handler = (handlers or {}).get(plan.target_blog)
    if handler is not None:
        return handler(ctx, plan)
    return _default_handler(ctx, plan)


def execute_decisions(ctx, decisions, *, handlers=None):
    """폴링이 돌려준 결정 목록에서 발행 준비만 골라 실행한다 → 결과 목록(반려 포함, 다른 종류는 건너뜀)."""
    results = []
    for decision in decisions or ():
        payload = dict(getattr(decision, "payload", ()) or ())
        if getattr(decision, "kind", "") == "publish_prepare" or payload.get("intent") == "publish_prepare":
            results.append(execute_decision(ctx, decision, handlers=handlers))
    return tuple(results)


def result_text(result):
    """텔레그램 결과 알림 글 — 본문·복사용 글·비밀 값은 넣지 않는다."""
    if not result.executed:
        return result.next_step or "실행하지 않았어요."
    lines = [f"발행 준비를 마쳤어요. 대상: {result.target_blog} · 방식: {result.publish_mode} · 상태: {result.status}"]
    if result.link:
        lines.append(result.link)
    if result.next_step:
        lines.append(result.next_step)
    return "\n".join(lines)


__all__ = ["MODES", "PublishPlan", "PublishResult", "execute_decision", "execute_decisions", "family_of",
           "plan_publish", "request_publish_approval", "result_text"]
