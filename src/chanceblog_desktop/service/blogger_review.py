"""Blogger 영문·한글 글의 검토 → 승인 → 승인 취소 — 초안 저장(`blogger_flow.save_draft`) 앞에 빠져 있던 조각(BLOGGERREVIEW, 결정 D-930에서 D-932, 변경 등급 T2).

사람이 보낼 글을 읽고 '이대로 Blogger 초안으로 보내도 좋다' 고 **직접** 말하는 단계다(AGENTS.md 규칙 7·9). 공용 `review.py` 는 GitHub Pages·네이버 A·B 만 다루고(`SUPPORTED`) 화면 표(`ui/core/posts.PLATFORMS`)가
그것과 같아야 하므로, Blogger 는 이 새 모듈이 맡는다 — 공용 표는 건드리지 않는다.

  request_review    보낼 글을 지금 원고로 만들어(`render_blogger_post`) **보내기 직전과 같은 검사**(`blogger_flow.check_post` — 키 모양 두 눈·제목·원고 표기·이 PC 경로)를 건 뒤, 글의 **요약**(제목·라벨·지문·크기)을
                    그 슬롯의 '렌더링' 으로 현재 판에 기록하고 '검토 중(REVIEW_REQUIRED)' 으로 보낸다. 승인된 글을 다시 만들면 먼저 검토 중으로 되돌린다. 이 PC 의 사진이 든 글은 여기서 멈춘다(`BLOGGER_IMAGE_UNSUPPORTED`).
  grant_approval    사람이 승인한다. 저장된 요약을 믿지 않고 **지금 원고로 다시 만들어** 같은 요약인지 본다(관문을 한 번 더 건다 — 다르면 `STATUS_TRANSITION_INVALID`, 승인하지 않는다). 검토 중일 때만이다.
  revoke_approval   승인을 거둔다(승인 → 검토 중만 — 이미 초안으로 보낸 글은 되돌리지 않는다).
  read_review       저장된 요약을 **읽기만** 한다(`ctx.reading_only()` 로 부를 수 있다 — 아무것도 바꾸지 않는다). 화면 카드가 부른다.
  preview_blogger   아무것도 저장하지 않는 미리 보기 — 검토와 같은 글 만들기·같은 검사를 하고 요약만 돌려준다(걸리면 검토와 같은 오류).

**접속이 없다**: 이 모듈은 `capabilities.require_net`·`require_external_write` 를 부르지 않는다 — 스위치가 모두 꺼진 빌드에서도 승인까지는 된다(초안 저장은 `save_draft` 의 두 관문이 계속 막는다).
접속 부품(`ssl`·`http.client`·`net.client`·`net.loopback`·`blogger_flow`)은 **맨 위에서 가져오지 않는다** — `blogger_flow` 는 맨 위에서 `net.loopback`(→ `socket`)을 가져오므로 `slot_key`·`SLOT_LANG`·`check_post` 는
함수 안에서 늦게 가져온다(`_flow()` — 명령줄의 `_blogger_flow()` 와 같은 방식, 시험이 깨끗한 인터프리터에서 확인한다).

**요약에 글 본문은 없다**(`BloggerSummary`): 제목·라벨·본문 HTML 의 SHA-256 지문과 글자 수·변환 중의 알림뿐이다 — 최대 50만 바이트의 본문을 글 저장소에 한 번 더 두지 않는다. 승인 때는 저장된 요약을 믿지 않고 지금 원고로
다시 만든 요약과 **통째로** 견준다(지문이 달라진 글은 승인하지 않는다). 한계: 저장 때 다시 만든 글의 지문을 승인한 지문과 견주는 일은 `blogger_flow._save` 의 몫이라 여기서 하지 않는다 — 지금은 판(revision)으로만
'승인한 글 = 보내는 글' 이 지켜지고, 보낼 때 라벨(`--tags`)을 검토 때와 다르게 주면 다른 라벨의 글이 나갈 수 있다(D-931).

**잠금**: 같은 글·같은 슬롯의 `save_draft` 가 진행 중일 때 상태가 바뀌지 않게, 검토·승인·승인 취소는 `blogger_flow._slot_lock` 과 같은 열쇠(`publish/blogger/<글번호>-<슬롯>.lock`)의 잠금 안에서 상태를 바꾼다
(못 잡으면 아무것도 바꾸지 않고 `PUBLISH_IN_PROGRESS`). 글 만들기·검사에서 걸리는 거절은 잠금·파일을 만들기 전에 끝낸다 — 거절당한 글이 저장소에도 잠금 파일에도 흔적을 남기지 않는다.
읽기·미리 보기는 잠그지 않는다(아무것도 쓰지 않는다는 약속이 먼저다).
글 저장소는 글 하나를 통째로 쓰고 잠금은 같은 슬롯끼리만 막으므로, 무거운 계산(글 만들기·검사·지문)은 읽기와 쓰기 사이에 두지 않는다 — 잠금 안에서 다시 읽어 판·그 슬롯의 상태·렌더링 칸이 그대로일 때만 앞에서 계산한 요약을 쓰고 달라졌으면 다시 계산한다(`_moved`, D-931).

오류 코드는 기존 것만 쓴다: `CONTENT_INVALID`·`CONTENT_NOT_FOUND`·`STATUS_TRANSITION_INVALID`·`CHECK_FAILED`·`SECRET_SHAPE_FOUND`·`SECRET_IN_TEXT_BLOCKED`·`BLOGGER_IMAGE_UNSUPPORTED`·`PUBLISH_IN_PROGRESS`.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
from dataclasses import dataclass, field

from ..content import status as st
from ..errors import AppError
from ..render import blogger as render
from ..security.refuse import refuse_secret_shapes, text_of
from .lock import PublishLock
from .projects import resolve_id

SUMMARY_SCHEMA = 1
LOCK_FOLDER = "blogger"                                          # `blogger_flow.JOURNAL_FOLDER` 와 같은 값 — 같은 열쇠의 잠금이어야 save_draft 와 겹치지 않는다(시험이 같음을 지킨다)
SENT_STATES = (st.DRAFT_SAVED, st.PUBLISHED_MANUAL)              # 이미 Blogger 로 간 글 — 다시 검토하지 않는다(원고를 고쳐 판을 올리면 '렌더링 만듦' 으로 돌아간다)
READABLE_STATES = (st.REVIEW_REQUIRED, st.APPROVED, st.DRAFT_SAVED)      # `read_review` 가 요약을 읽어 주는 상태
MAX_NOTES = 50
MAX_NOTE = 300
_SHA = re.compile(r"[0-9a-f]{64}")
_SUMMARY_KEYS = frozenset({"schema", "lang", "title", "labels", "html_sha256", "html_chars", "notes"})


# ---- 값 ----------------------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class BloggerSummary:
    """보낼 글의 요약 — 글 저장소의 그 슬롯 '렌더링' 칸에 JSON 한 줄로 들어가는 값. 본문(HTML)은 없고 지문과 크기만 있다."""
    lang: str
    title: str = field(repr=False)
    labels: tuple = field(repr=False)
    html_sha256: str = ""
    html_chars: int = 0
    notes: tuple = ()

    @property
    def tags(self):
        """보낼 때(`blogger save-draft --tags`) 같은 라벨을 주려면 이 값을 다시 준다 — 라벨은 이미 정리된 값이라 같은 라벨이 된다."""
        return self.labels

    def to_dict(self):
        return {"lang": self.lang, "title": self.title, "labels": list(self.labels), "html_sha256": self.html_sha256, "html_chars": self.html_chars, "notes": list(self.notes)}


@dataclass(frozen=True)
class BloggerReviewResult:
    """검토(또는 저장된 요약 읽기)의 결과 — 글번호·슬롯·상태와 보낼 글의 요약. `revision` 은 이 요약을 만든 원고의 판이다."""
    project_id: str
    slot: str
    status: str
    summary: BloggerSummary
    revision: int

    @property
    def title(self):
        return self.summary.title

    @property
    def labels(self):
        return self.summary.labels

    @property
    def tags(self):
        return self.summary.labels

    @property
    def label_count(self):
        return len(self.summary.labels)

    @property
    def html_chars(self):
        return self.summary.html_chars

    @property
    def notes(self):
        return self.summary.notes

    def to_dict(self):
        return {"project_id": self.project_id, "slot": self.slot, "status": self.status, "revision": self.revision, "summary": self.summary.to_dict()}


@dataclass(frozen=True)
class BloggerApprovalResult:
    """승인·승인 취소의 결과. 승인에서는 승인한 요약이 따라오고 승인 취소에서는 없다(`summary` 가 None)."""
    project_id: str
    slot: str
    status: str
    summary: object = None

    def to_dict(self):
        return {"project_id": self.project_id, "slot": self.slot, "status": self.status, "summary": self.summary.to_dict() if self.summary is not None else None}


@dataclass(frozen=True)
class BloggerPreview:
    """저장하지 않는 미리 보기 — 이 슬롯의 지금 상태와 지금 원고로 만들 글의 요약."""
    project_id: str
    slot: str
    status: str
    summary: BloggerSummary

    def to_dict(self):
        return {"project_id": self.project_id, "slot": self.slot, "status": self.status, "summary": self.summary.to_dict()}


# ---- 요약 ⇄ JSON -------------------------------------------------------------------------------------------------------------------------
def dump_summary(summary):
    """요약 → 글 저장소에 넣을 JSON 한 줄(칸 순서·공백이 늘 같다)."""
    return json.dumps({"schema": SUMMARY_SCHEMA, "lang": summary.lang, "title": summary.title, "labels": list(summary.labels), "html_sha256": summary.html_sha256,
                       "html_chars": summary.html_chars, "notes": list(summary.notes)}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_summary(text):
    """저장된 렌더링 글 → `BloggerSummary`. 이 모듈이 만든 모양(칸 이름과 종류·한도가 정확히 같을 때)이 아니면 None — 손으로 고쳤거나 다른 길이 쓴 글을 요약으로 믿지 않는다."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(data, dict) or set(data) != _SUMMARY_KEYS or isinstance(data["schema"], bool) or data["schema"] != SUMMARY_SCHEMA:
        return None
    title, labels, notes, digest, chars = data["title"], data["labels"], data["notes"], data["html_sha256"], data["html_chars"]
    if data["lang"] not in render.LANGS or not isinstance(title, str) or not title or len(title) > render.MAX_TITLE:
        return None
    if not isinstance(labels, list) or len(labels) > render.MAX_LABELS or not all(isinstance(item, str) and 0 < len(item) <= render.MAX_LABEL for item in labels):
        return None
    if not isinstance(notes, list) or len(notes) > MAX_NOTES or not all(isinstance(item, str) and len(item) <= MAX_NOTE for item in notes):
        return None
    if not isinstance(digest, str) or _SHA.fullmatch(digest) is None or isinstance(chars, bool) or not isinstance(chars, int) or not 0 < chars <= render.MAX_HTML_BYTES:
        return None
    return BloggerSummary(data["lang"], title, tuple(labels), digest, chars, tuple(notes))


# ---- 안쪽 도우미 -------------------------------------------------------------------------------------------------------------------------
def _flow():
    from . import blogger_flow                       # 늦게 가져온다 — 맨 위 import 가 `net.loopback`(→ socket) 같은 접속 부품을 시작 때 불러오지 않게(D-930 ④, 시험이 깨끗한 인터프리터에서 지킨다)
    return blogger_flow


def _labels(tags):
    """입력 칸(태그)을 **저장소를 열기 전에** 거른다 — 키·토큰 모양이면 아무것도 쓰지 않고 위치·유형만 알린다(`review.request_review` 첫 줄과 같은 방식). 통과하면 정리된 라벨 튜플."""
    refuse_secret_shapes({"태그": text_of(tags)}, "저장")
    return render.clean_labels(tags)


def _load(ctx, text_id):
    with ctx.store() as store:
        return store.load(resolve_id(store, text_id))


def _build(ctx, project, slot, labels):
    """보낼 글을 **지금 원고로** 만들고 보내기 직전과 같은 검사를 건다 — 순수(아무것도 쓰지 않는다) → 요약. 이 PC 의 사진이 든 글은 `BLOGGER_IMAGE_UNSUPPORTED`, 키 모양·원고 표기·이 PC 경로는 `check_post` 의 오류."""
    flow = _flow()
    lang = flow.SLOT_LANG[slot]
    post = render.render_blogger_post(project, lang, tags=labels)
    flow.check_post(post, project, ctx.local_paths())                      # 변환기가 만든 HTML·제목·라벨과 원고를 모두 관문에 건넨다(저장 직전과 같은 함수)
    return BloggerSummary(lang, post.title, tuple(post.labels), hashlib.sha256(post.html.encode("utf-8")).hexdigest(), len(post.html), tuple(post.notes))


def _not_allowed(variant, requested, detail=""):
    return AppError("STATUS_TRANSITION_INVALID", {"현재 상태": variant.status, "요청 상태": requested}, detail=detail)


def _require_approved(variant):
    """승인 취소는 **승인**에서만 된다 — 모델의 이동표는 초안 저장됨 → 검토 중도 허용하지만 이미 Blogger 로 간 글은 이 길이 되돌리지 않는다(`STATUS_TRANSITION_INVALID`)."""
    if variant.status != st.APPROVED:
        raise _not_allowed(variant, st.REVIEW_REQUIRED)


def _review_summary(ctx, project, slot, labels):
    """검토를 만들 수 있는 상태인지 보고(이미 Blogger 로 간 글은 거절) 요약을 만든다. 아무것도 쓰지 않는다."""
    variant = project.variant(slot)
    if variant.status in SENT_STATES:
        raise _not_allowed(variant, st.REVIEW_REQUIRED, "이미 Blogger 로 보낸 글이다 — 다시 검토하려면 원고를 고쳐 판을 올린다")
    return _build(ctx, project, slot, labels)


def _approval_summary(ctx, project, slot):
    """승인해도 되는지 모두 본다 — 검토 중이고 렌더링이 현재 판이며 저장된 요약이 읽히고 **지금 원고로 다시 만든 요약과 같을 때만** 저장된 요약을 돌려준다. 아무것도 쓰지 않는다."""
    variant = project.variant(slot)
    if not st.can_transition(slot, variant.status, st.APPROVED):
        raise _not_allowed(variant, st.APPROVED)
    if not variant.rendered or variant.rendered_revision != project.revision:
        raise _not_allowed(variant, st.APPROVED, "렌더링이 현재 원고의 판과 다르다 — 다시 검토를 요청한다")
    stored = load_summary(variant.rendered)
    if stored is None:
        raise AppError("CONTENT_INVALID", {"항목": "Blogger 검토 요약"}, detail="저장된 검토 요약을 읽을 수 없다 — 다시 검토를 요청한다")
    if _build(ctx, project, slot, stored.labels) != stored:
        raise _not_allowed(variant, st.APPROVED, "렌더링이 낡았다 — 승인할 글이 지금 원고로 만든 글과 다르다. 다시 검토를 요청한다")
    return stored


def _moved(before, now, slot):
    """잠금을 기다리는 사이 이 글이 바뀌었는가 — 판·이 슬롯의 상태·렌더링 칸 어느 하나라도 달라졌으면 앞에서 만든(검증한) 요약을 믿지 않는다. 승인은 검증한 바로 그 렌더링에만 줄 수 있다."""
    old, new = before.variant(slot), now.variant(slot)
    return (before.revision, old.status, old.rendered, old.rendered_revision) != (now.revision, new.status, new.rendered, new.rendered_revision)


@contextlib.contextmanager
def _slot_lock(ctx, project_id, slot):
    """`blogger_flow.save_draft` 와 같은 글·슬롯 열쇠의 잠금 — 저장이 진행 중이면 `PUBLISH_IN_PROGRESS` 로 아무것도 바꾸지 않고 물러난다."""
    lock = PublishLock(ctx.workspace.journal_dir / LOCK_FOLDER, f"{project_id}-{slot}", now=ctx.now)
    lock.acquire()
    try:
        yield lock
    finally:
        lock.release()


# ---- 공개 함수 ---------------------------------------------------------------------------------------------------------------------------
def request_review(ctx, text_id, slot, *, tags=()):
    """보낼 글을 만들어 검토 중으로 보낸다(요약이 그 슬롯의 렌더링으로 현재 판에 기록된다). `tags` 는 Blogger 라벨 — 검토 때 정한 라벨로 승인하고, 보낼 때도 같은 값을 준다."""
    labels = _labels(tags)                                                  # 저장소를 열기 전에 — 키 모양이면 아무것도 쓰지 않는다
    slot = _flow().slot_key(slot)
    read = _load(ctx, text_id)
    summary = _review_summary(ctx, read, slot, labels)                      # 무거운 계산(글 만들기·검사)은 읽은 뒤 쓰기 앞에서 끝낸다 — 거절(이 PC 사진·키 모양·검사 탈락·이미 보낸 글)도 여기서 나와 잠금·파일을 만들지 않는다
    with _slot_lock(ctx, read.project_id, slot):
        with ctx.store() as store:
            project = store.load(read.project_id)                           # 잠금 안에서는 다시 읽은 가장 새 글로 확인한다 — 읽기와 쓰기 사이에는 무거운 계산을 두지 않는다(글 하나를 통째로 쓰므로 다른 슬롯의 바뀜을 덮을 틈을 줄인다)
            if _moved(read, project, slot):                                 # 그 사이 판·이 슬롯의 상태가 바뀌었으면(드문 길) 가장 새 글로 다시 만든다
                summary = _review_summary(ctx, project, slot, labels)
            variant = project.variant(slot)
            now = ctx.stamp()
            if variant.status == st.APPROVED:                               # 승인은 새 글에 따라가지 않는다 — 되돌리지 않으면 `set_rendered` 가 승인에서 '렌더링 만듦' 으로 갈 수 없다
                project.transition(slot, st.REVIEW_REQUIRED, now=now)
            project.set_rendered(slot, dump_summary(summary), now=now)      # 검토 중·실패였다면 '렌더링 만듦' 으로 돌아가 현재 판으로 기록한다
            project.transition(slot, st.REVIEW_REQUIRED, now=now)
            store.save(project)
            return BloggerReviewResult(project.project_id, slot, project.variant(slot).status, summary, project.revision)


def grant_approval(ctx, text_id, slot):
    """사람이 승인한다(APPROVED). 저장된 요약을 지금 원고로 다시 만든 요약과 견주고 관문을 한 번 더 건다 — 다르거나 걸리면 승인하지 않는다. 승인은 자동으로 이어지지 않는다(검토만 해서는 승인이 되지 않는다)."""
    slot = _flow().slot_key(slot)
    read = _load(ctx, text_id)
    stored = _approval_summary(ctx, read, slot)                             # 무거운 계산(다시 만들기·견주기·검사)은 읽은 뒤 쓰기 앞에서 끝낸다 — 거절도 여기서 나온다
    with _slot_lock(ctx, read.project_id, slot):
        with ctx.store() as store:
            project = store.load(read.project_id)                           # 잠금 안에서 다시 읽는다 — 판·상태·렌더링 칸이 그대로면 앞에서 검증한 요약이 바로 이 렌더링이다
            if _moved(read, project, slot):                                 # 그 사이 바뀌었으면(드문 길) 가장 새 글과 렌더링으로 다시 검증한다
                stored = _approval_summary(ctx, project, slot)
            project.transition(slot, st.APPROVED, now=ctx.stamp())
            store.save(project)
            return BloggerApprovalResult(project.project_id, slot, project.variant(slot).status, stored)


def revoke_approval(ctx, text_id, slot):
    """승인을 거둬 검토 중으로 되돌린다. 승인에서만 된다(`_require_approved`) — 이미 Blogger 로 간 글은 되돌리지 않는다(`STATUS_TRANSITION_INVALID`)."""
    slot = _flow().slot_key(slot)
    project = _load(ctx, text_id)
    _require_approved(project.variant(slot))                                # 거절은 잠금 앞에서
    with _slot_lock(ctx, project.project_id, slot):
        with ctx.store() as store:
            project = store.load(project.project_id)
            _require_approved(project.variant(slot))
            project.transition(slot, st.REVIEW_REQUIRED, now=ctx.stamp())
            store.save(project)
            return BloggerApprovalResult(project.project_id, slot, project.variant(slot).status)


def read_review(ctx, text_id, slot):
    """저장된 요약을 **읽기만** 한다(검토 중·승인·초안 저장됨일 때) — 아무 상태도 바꾸지 않고 글 저장소에 쓰지 않으며 잠그지 않는다(`ctx.reading_only()` 로 부를 수 있다). 접속하지 않는다.
    그 밖의 상태, 렌더링이 현재 판이 아닌 것은 `STATUS_TRANSITION_INVALID`, 요약이 이 모듈이 만든 모양이 아니면 `CONTENT_INVALID`."""
    slot = _flow().slot_key(slot)
    project = _load(ctx, text_id)
    variant = project.variant(slot)
    if variant.status not in READABLE_STATES:
        raise _not_allowed(variant, st.REVIEW_REQUIRED, "읽을 검토 요약이 없다")
    if not variant.rendered or variant.rendered_revision != project.revision:
        raise _not_allowed(variant, st.REVIEW_REQUIRED, "렌더링이 현재 원고의 판과 다르다")
    summary = load_summary(variant.rendered)
    if summary is None:
        raise AppError("CONTENT_INVALID", {"항목": "Blogger 검토 요약"}, detail="저장된 검토 요약을 읽을 수 없다 — 다시 검토를 요청한다")
    return BloggerReviewResult(project.project_id, slot, variant.status, summary, variant.rendered_revision)


def preview_blogger(ctx, text_id, slot, *, tags=()):
    """아무것도 저장하지 않는 미리 보기 — 검토와 같은 글 만들기·같은 검사를 하고 요약만 돌려준다(걸리면 검토와 같은 오류가 난다). 상태·파일·잠금을 건드리지 않는다."""
    labels = _labels(tags)
    slot = _flow().slot_key(slot)
    project = _load(ctx, text_id)
    return BloggerPreview(project.project_id, slot, project.variant(slot).status, _build(ctx, project, slot, labels))


__all__ = ["BloggerApprovalResult", "BloggerPreview", "BloggerReviewResult", "BloggerSummary", "dump_summary", "grant_approval", "load_summary", "preview_blogger", "read_review", "request_review", "revoke_approval"]
