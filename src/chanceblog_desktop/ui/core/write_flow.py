"""글쓰기 단일 스텝 흐름(① 주제·레퍼런스 → ② 초안 작성 → ③ 검토·수정 → ④ 발행)의 순수 규칙 — 화면 도구·서비스·파일을 모른다.

`AppState.write_step` 이 지금 단계(1~4)를 들고, `ui/qt/draft_screen.py`(글쓰기 화면)가 이 모듈이 만든 뷰모델로 단계 막대와 각 단계 안내를 그린다.
다른 탭으로 옮기지 않고 같은 화면 안에서 단계가 바뀐다 — 이동 규칙(`nav_root`)과 다른, 한 화면 안의 단계 규칙이다.

  · 단계 막대(`step_items`): 지난 단계 ✓ · 지금 단계 ● · 아직 단계 ○ — 색만이 아니라 글자 모양과 읽기용 이름으로도 말한다.
  · 참고 URL 즉시 반영(`valid_urls`·`apply_reference_urls`): 참고 URL 칸에 적은 공개 주소를 `다시 만들기` 없이
    본문 끝의 `참고한 자료` 절에 그 자리에서 넣고 뺀다. 주소 검사는 초안 서비스와 같은 규칙(`content.draft_options`)이다.
  · 발행 단계로 넘어가는 때(`publish_ready`): 고른 플랫폼이 승인되어 복사 준비·복사함·직접 발행함이 되면 4단계다.
  · 빈 상태 안내(`empty_hint`): 각 단계에서 다음에 할 일이 막히지 않게 한 줄로 알린다.
"""
from __future__ import annotations

from ...content import status as st
from . import reference_links as link_rules
from .text import T

STEPS = (1, 2, 3, 4)
STEP_TEXT = {1: "drf_wf_step_topics", 2: "drf_wf_step_draft", 3: "drf_wf_step_review", 4: "drf_wf_step_publish"}
STEP_DESC = {1: "drf_wf_step_topics_desc", 2: "drf_wf_step_draft_desc", 3: "drf_wf_step_review_desc", 4: "drf_wf_step_publish_desc"}
STEP_HINT = {1: "drf_wf_hint_topics", 2: "drf_wf_hint_draft", 3: "drf_wf_hint_review", 4: "drf_wf_hint_publish"}
REFERENCES_HEADING = "참고한 자료"                                  # `content/draft_body.REFERENCES_HEADING` 과 같은 글자(시험이 견준다)
PUBLISH_READY = frozenset({st.READY_TO_COPY, st.COPY_COMPLETED, st.PUBLISHED_MANUAL})
MARKS = {("done", 1): "✓", ("now", 1): "●", ("todo", 1): "○"}


def step_title(step):
    """단계 번호(1~4) → 화면에 보이는 이름. 모르는 번호면 빈 글."""
    key = STEP_TEXT.get(step)
    return T[key] if key else ""


def step_desc(step):
    key = STEP_DESC.get(step)
    return T[key] if key else ""


def step_hint(step):
    key = STEP_HINT.get(step)
    return T[key] if key else ""


def step_state(step, current):
    """단계 하나의 상태 — `done`(지난 단계) · `now`(지금 단계) · `todo`(아직)."""
    if step < current:
        return "done"
    return "now" if step == current else "todo"


def step_items(current, available):
    """단계 막대 — 단계마다 `{"index", "key", "text", "state", "mark", "enabled", "a11y"}`. `available` 은 지금 누를 수 있는 단계 번호들이다."""
    allowed = {int(number) for number in (available or ())}
    items = []
    for number in STEPS:
        state = step_state(number, current)
        mark = {"done": "✓", "now": "●", "todo": "○"}[state]
        text = step_title(number)
        enabled = number in allowed or number == current
        spoken = T["drf_wf_step_a11y"].format(n=number, text=text, state=T["drf_wf_step_state_" + state])
        items.append({"index": number, "key": f"write-step-{number}", "text": text, "state": state, "mark": mark, "enabled": enabled, "a11y": spoken})
    return items


def current_hint(current):
    """지금 단계에서 다음에 할 일 — 단계 막대 아래 한 줄 안내."""
    return step_hint(current)


# ---- 참고 URL → 본문 `참고한 자료` 절 즉시 반영 ---------------------------------------------------------------------------------------------
def valid_urls(text):
    """참고 URL 칸의 글 → 초안에 넣을 수 있는 공개 주소 목록(초안 서비스와 같은 규칙으로 한 줄씩 검사한다).
    맞지 않는 줄은 넣지 않는다(입력 칸에는 그대로 남아 사용자가 고칠 수 있다). 겹치는 주소와 10개를 넘는 줄은 뺀다."""
    from ...content import draft_options                                              # 늦게 가져온다 — 앱이 열릴 때 정규식을 한꺼번에 만들지 않게
    from ...errors import AppError
    found = []
    for line in link_rules.url_lines(text):
        if len(found) >= link_rules.MAX_URLS:
            break
        try:
            url = draft_options.check_url(line)
        except AppError:
            continue
        if not url or any(link_rules.same_url(url, seen) for seen in found):
            continue
        found.append(url)
    return tuple(found)


def _split_tail(body):
    """본문 끝의 `참고한 자료` 절을 가른다 → `(앞부분, 주소 줄들 또는 None)`. 끝 절이 고정 소제목과 주소 줄들로만 되어 있을 때만 뺀다(사용자가 쓴 다른 글은 건드리지 않는다 — 맨 끝에서 찾고, 소제목 뒤가 모두 주소 모양일 때만)."""
    text = str(body or "")
    marker = "\n\n" + REFERENCES_HEADING
    index = text.rfind(marker)
    if index < 0:
        return text, None
    tail = text[index + 2:]
    pieces = tail.split("\n\n")
    if pieces and pieces[0] == REFERENCES_HEADING and all(piece.startswith(("http://", "https://")) for piece in pieces[1:]):
        return text[:index], tuple(pieces[1:])
    return text, None


def split_references(body):
    """본문 끝의 `참고한 자료` 절을 가른다 → `(앞부분, 그 절이 있었나)`. 끝 절이 고정 소제목과 주소 줄들로만 되어 있을 때만 뺀다
    (사용자가 쓴 다른 글은 건드리지 않는다 — 맨 끝에서 찾고, 소제목 뒤가 모두 주소 모양일 때만)."""
    base, urls = _split_tail(body)
    return base, urls is not None


def reference_urls(body):
    """본문 끝 `참고한 자료` 절에 적힌 공개 주소들 — 초안 참고 URL 칸과 같은 규칙(`content.draft_options.check_url`)으로 검사해 정리한 것만 돌려준다(맞지 않는 줄·겹치는 주소는 뺀다 — `valid_urls` 와 같은 셈). 절이 없거나 넣을 주소가 없으면 빈 튜플.
    검토 글이 이 주소들을 `출처`(`references`)로 들고 있어야 ③ 미리보기의 `출처 N개` 가 본문 끝에 적힌 자료 수와 같아진다."""
    from ...content import draft_options
    from ...errors import AppError
    _base, lines = _split_tail(body)
    if not lines:
        return ()
    found = []
    for line in lines:
        if len(found) >= link_rules.MAX_URLS:
            break
        try:
            url = draft_options.check_url(line)
        except AppError:
            continue
        if not url or any(link_rules.same_url(url, seen) for seen in found):
            continue
        found.append(url)
    return tuple(found)


def apply_reference_urls(body, urls):
    """본문 끝의 `참고한 자료` 절을 지금 주소 목록으로 바꾼 글 — 주소가 없으면 그 절을 뺀다. 나머지 본문은 글자 그대로다."""
    base, _had = split_references(body)
    base = base.rstrip()
    urls = [str(url) for url in (urls or ()) if str(url).strip()]
    if not urls:
        return base
    block = REFERENCES_HEADING + "\n\n" + "\n\n".join(urls)
    return (base + "\n\n" + block) if base else block


# ---- 단계 안내 ---------------------------------------------------------------------------------------------------------------------------------
def publish_ready(platform_status):
    """이 상태면 발행 단계(④)가 열린다 — 승인되어 복사 준비·복사함·직접 발행함이 된 때."""
    return platform_status in PUBLISH_READY


def step_after_write(outcome_kind, platform_status):
    """글 검토 쓰기 결과 뒤에 있어야 할 단계 — 승인·복사·기록되면 4(발행), 승인이 풀리면 3(검토·수정), 그 밖에는 그대로 3."""
    if outcome_kind in ("approved", "copied", "recorded") and publish_ready(platform_status):
        return 4
    if outcome_kind == "revoked":
        return 3
    return 3


def empty_hint(step, *, has_draft, has_post):
    """그 단계에 보일 내용이 없을 때의 안내 한 줄 — 막다른 빈 화면 대신 다음에 할 일을 말한다."""
    if step == 1:
        return T["drf_wf_empty_topics"]
    if step == 2 and not has_draft:
        return T["drf_wf_empty_draft"]
    if step == 3 and not has_post:
        return T["drf_wf_empty_review"]
    if step == 4 and not has_post:
        return T["drf_wf_empty_publish"]
    return ""


__all__ = ["PUBLISH_READY", "REFERENCES_HEADING", "STEPS", "apply_reference_urls", "current_hint", "empty_hint", "publish_ready", "split_references",
           "step_after_write", "step_desc", "step_hint", "step_items", "step_state", "step_title", "valid_urls"]
