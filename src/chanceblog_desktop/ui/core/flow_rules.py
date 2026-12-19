"""글 검토의 진행 안내(FLOW 갈래, 결정 D-1080 이후)의 **표 한 곳** — PySide6 도 파일도 서비스도 시계도 모른다. 화면(글 상세 위의 고정 줄·글 목록 카드·검토 카드의 고정 안내)은 이 표가 만든 값만 그린다.

표는 서비스의 상태 기계(`content/status.py` 의 `FLOWS` — Pages·Blogger·네이버 세 가족)를 **그대로** 따른다. 가족마다 모든 상태에 줄이 하나씩 있고(`ROWS` — 새 상태가 생기면 시험이 빨개진다):
  · `ROWS`      (가족, 상태) → 끝낸 단계 수·어조·목록 카드의 '다음 할 일' 구절 열쇠 — 단계는 `STAGES`(Pages 여섯: 가져옴→검토→승인→올림→병합→공개, Blogger 다섯: 가져옴→검토→승인→초안 저장→(앱 밖) 공개,
                  네이버 다섯: 가져옴→검토→승인→복사→(앱 밖) 발행)이다.
  · `STEP_OF`   (가족, 상태) → 그 상태에서 말할 수 있는 '다음 할 일' 갈래들(검토 결과가 있나·연결됐나·스위치가 열렸나에 따라 갈린다) — `step_for` 가 하나를 고른다.
  · `STEPS`     갈래 → (문장 열쇠, 단추 이름) — 단추가 없으면 빈 글. 단추 이름은 `ACTIONS` 로 풀린다.
  · `ACTIONS`   단추 이름 → 그 일을 하는 **이미 있는 단추**(검토 카드·Pages 구역·복사 패키지 카드·Blogger 카드 안)를 가리키는 값과 부르는 법(`call`: 셸의 같은 메서드를 부른다 / `goto`: 그 단추로 데려간다).
                  새 쓰기 길은 없다 — 글자·켜짐·이유는 모두 그 단추의 값 그대로다(시험이 견준다).
  · `claim_ok`  문장이 **어느 상태에서 참인가**(`CLAIMS`) — 알림·구역 안내가 지금 상태와 어긋나면 그 문장은 내지 않는다. 상태 × 문장 시험이 이 표로 '동시에 어긋나는 문장 0' 을 못박는다.
`after_text` 는 검토 카드가 더 바꾸지 않는 상태의 카드 안 고정 안내(낡은 '이 단계의 글은 이 앱이 더 바꾸지 않아요 — 다음 일은 다음 단계에서 열려요' 를 상태별 참인 문장으로 바꾼다).
"""
from __future__ import annotations

import re
from collections import namedtuple

from ...content import status as st
from .text import T

PAGES, BLOGGER, NAVER = st.PAGES, st.BLOGGER, st.NAVER

# ---- 단계 ------------------------------------------------------------------------------------------------------------------------------
STAGES = {
    PAGES: ("imported", "review", "approve", "upload", "merge", "public"),
    BLOGGER: ("imported", "review", "approve", "draft", "public_out"),
    NAVER: ("imported", "review", "approve", "copy", "published_out"),
}
STAGE_TEXT = {"imported": "flow_stage_imported", "review": "flow_stage_review", "approve": "flow_stage_approve", "upload": "flow_stage_upload", "merge": "flow_stage_merge", "public": "flow_stage_public",
              "draft": "flow_stage_draft", "public_out": "flow_stage_public_out", "copy": "flow_stage_copy", "published_out": "flow_stage_published_out"}
OUTSIDE = frozenset({"public_out", "published_out"})                  # 앱 밖에서 사람이 하는 단계 — 진행 줄에 '(앱 밖)' 으로 보이고 이 앱의 단추가 없다
TONES = ("info", "warn", "ok")                                        # 줄의 어조 — 진행 중 / 막히거나 되돌아간 상태 / 모두 끝남

Row = namedtuple("Row", "done tone phrase")
_REVIEW, _APPROVE = "flow_row_review", "flow_row_approve"
ROWS = {
    (PAGES, st.NOT_STARTED): Row(1, "info", _REVIEW), (PAGES, st.DRAFT_GENERATED): Row(1, "info", _REVIEW), (PAGES, st.REVIEW_REQUIRED): Row(1, "info", _APPROVE),
    (PAGES, st.APPROVED): Row(3, "info", "flow_row_publish"), (PAGES, st.COMMITTED): Row(3, "warn", "flow_row_legacy"), (PAGES, st.MERGE_PENDING): Row(4, "info", "flow_row_merge"),
    (PAGES, st.PUSHED): Row(5, "info", "flow_row_deploy"), (PAGES, st.PUBLISHED): Row(6, "ok", "flow_row_done"), (PAGES, st.PUBLISH_FAILED): Row(1, "warn", "flow_row_failed"),
    (NAVER, st.NOT_STARTED): Row(1, "info", _REVIEW), (NAVER, st.DRAFT_GENERATED): Row(1, "info", _REVIEW), (NAVER, st.REVIEW_REQUIRED): Row(1, "info", _APPROVE),
    (NAVER, st.READY_TO_COPY): Row(3, "info", "flow_row_copy"), (NAVER, st.COPY_COMPLETED): Row(4, "info", "flow_row_record"), (NAVER, st.PUBLISHED_MANUAL): Row(5, "ok", "flow_row_done"),
    (NAVER, st.PUBLISH_FAILED): Row(1, "warn", "flow_row_failed"),
    (BLOGGER, st.NOT_STARTED): Row(1, "info", ""), (BLOGGER, st.DRAFT_GENERATED): Row(1, "info", ""), (BLOGGER, st.REVIEW_REQUIRED): Row(1, "info", ""),     # Blogger 는 목록 카드에 없다(목록 줄의 상태는 칩 셋뿐) — 구절이 없다
    (BLOGGER, st.APPROVED): Row(3, "info", ""), (BLOGGER, st.DRAFT_SAVED): Row(4, "info", ""), (BLOGGER, st.PUBLISHED_MANUAL): Row(5, "ok", ""), (BLOGGER, st.PUBLISH_FAILED): Row(1, "warn", ""),
}
LISTED = (PAGES, NAVER)                                                # 글 목록 카드에 상태가 보이는 가족 — 구절이 꼭 있어야 한다
FINISHED = {PAGES: st.PUBLISHED, NAVER: st.PUBLISHED_MANUAL, BLOGGER: st.PUBLISHED_MANUAL}


def family_of(platform):
    """플랫폼 열쇠(`github_pages`·`naver_a`·`naver_b`·`blogger_en`·`blogger_ko`) → 가족. 모르는 열쇠는 None."""
    return st.PLATFORM_FAMILY.get(platform)


def row_of(family, status):
    """(가족, 상태) 의 줄 — 표에 없는 조합이면 None(화면은 그 줄을 만들지 않는다)."""
    return ROWS.get((family, status))


def stage_items(family, status):
    """진행 줄에 그릴 단계들 → [{key, text, state: done·now·todo, outside, a11y}] 와 지금 단계의 이름(모두 끝났으면 '모두 끝남'). 표에 없는 조합이면 ([], '')."""
    row = ROWS.get((family, status))
    if row is None:
        return [], ""
    items, now_text = [], T["flow_stage_all_done"]
    for index, key in enumerate(STAGES[family]):
        text = T[STAGE_TEXT[key]]
        state = "done" if index < row.done else "now" if index == row.done else "todo"
        outside = key in OUTSIDE
        a11y = T["flow_stage_done_a11y"] if state == "done" else T["flow_stage_out_a11y"] if outside else T["flow_stage_now_a11y"] if state == "now" else T["flow_stage_todo_a11y"]
        mark = T["flow_mark_done"] if state == "done" else T["flow_mark_now"] if state == "now" else T["flow_mark_todo"]
        items.append({"key": key, "text": text, "state": state, "mark": mark, "outside": outside, "a11y": a11y.format(stage=text)})
        if state == "now":
            now_text = text
    return items, now_text


# ---- 다음 할 일 ------------------------------------------------------------------------------------------------------------------------
# 갈래 → (문장 열쇠, 단추 이름). 단추 이름이 빈 글이면 이 줄에는 단추가 없다(앱이 할 일이 없거나 다른 곳이 해야 한다).
STEPS = {
    "review_start": ("flow_next_review_start", "review"), "review_running": ("flow_next_review_running", ""), "review_lost": ("flow_next_review_lost", "review"), "review_stale": ("flow_next_review_stale", "review"),
    "approve": ("flow_next_approve", "approve"), "similarity": ("flow_next_similarity", "approve_similarity"), "blocked_fix": ("flow_next_blocked_fix", "edit"), "blocked": ("flow_next_blocked", ""),
    "profile": ("flow_next_profile", "review"), "failed": ("flow_next_failed", "review"), "editing": ("flow_next_editing", ""),   # `editing` 은 글 고치기 중에 표가 아니라 화면이 고른다(`EDITING`)
    "publish": ("flow_next_publish", "publish"), "publish_off": ("flow_next_publish_off", ""), "connect": ("flow_next_connect", "settings"), "reading": ("flow_next_reading", ""), "limit": ("flow_next_limit", ""),
    "merge": ("flow_next_merge", "merge_check"), "merge_off": ("flow_next_merge_off", ""), "deploy": ("flow_next_deploy", "deploy"), "deploy_off": ("flow_next_deploy_off", ""), "published": ("flow_next_published", ""),
    "legacy": ("flow_next_legacy", "legacy"), "legacy_off": ("flow_next_legacy_off", ""),
    "copy": ("flow_next_copy", "copy_all"), "copy_missing": ("flow_next_copy_missing", ""), "record": ("flow_next_record", "record"), "naver_done": ("flow_next_naver_done", ""),
    "bg_review": ("flow_next_bg_review", "bg_review"), "bg_stale": ("flow_next_bg_stale", "bg_review"), "bg_lost": ("flow_next_bg_lost", "bg_review"), "bg_approve": ("flow_next_bg_approve", "bg_approve"),
    "bg_blocked": ("flow_next_bg_blocked", "bg_review"), "bg_save": ("flow_next_bg_save", "bg_save"), "bg_save_off": ("flow_next_bg_save_off", ""), "bg_save_blog_id": ("flow_next_bg_save_blog_id", "blogs"), "bg_save_check": ("flow_next_bg_save_check", ""),
    "bg_saved": ("flow_next_bg_saved", ""), "bg_done": ("flow_next_bg_done", ""), "bg_failed": ("flow_next_bg_failed", "bg_review"),
}
EDITING = "editing"                                                    # 글을 고치는 동안의 갈래 — 어느 상태에서든 이것 하나(단추 없음)
_FIRST, _CHECKED = ("review_start",), ("review_running", "review_lost", "review_stale", "approve", "blocked_fix", "blocked")
STEP_OF = {
    (PAGES, st.NOT_STARTED): _FIRST, (PAGES, st.DRAFT_GENERATED): _FIRST, (PAGES, st.REVIEW_REQUIRED): _CHECKED,
    (PAGES, st.APPROVED): ("publish_off", "reading", "connect", "limit", "publish"), (PAGES, st.COMMITTED): ("legacy_off", "legacy"), (PAGES, st.MERGE_PENDING): ("merge_off", "reading", "connect", "merge"),
    (PAGES, st.PUSHED): ("deploy_off", "reading", "connect", "deploy"), (PAGES, st.PUBLISHED): ("published",), (PAGES, st.PUBLISH_FAILED): ("failed",),
    (NAVER, st.NOT_STARTED): ("profile",) + _FIRST, (NAVER, st.DRAFT_GENERATED): ("profile",) + _FIRST, (NAVER, st.REVIEW_REQUIRED): ("profile", "similarity") + _CHECKED,
    (NAVER, st.READY_TO_COPY): ("copy", "copy_missing"), (NAVER, st.COPY_COMPLETED): ("record", "copy_missing"), (NAVER, st.PUBLISHED_MANUAL): ("naver_done",), (NAVER, st.PUBLISH_FAILED): ("profile", "failed"),
    (BLOGGER, st.NOT_STARTED): ("bg_review",), (BLOGGER, st.DRAFT_GENERATED): ("bg_review",), (BLOGGER, st.REVIEW_REQUIRED): ("review_running", "bg_stale", "bg_lost", "bg_approve", "bg_blocked"),
    (BLOGGER, st.APPROVED): ("bg_save_off", "bg_save_blog_id", "bg_save_check", "bg_save"), (BLOGGER, st.DRAFT_SAVED): ("bg_saved",), (BLOGGER, st.PUBLISHED_MANUAL): ("bg_done",), (BLOGGER, st.PUBLISH_FAILED): ("bg_failed",),
}

# 단추 이름 → 이미 있는 단추. `source` 는 화면 값에서 그 단추를 찾는 길(`panel`: 검토 카드 · `area`: Pages 구역 단추 이름 · `package`: 복사 패키지 카드 · `card`: Blogger 카드 · `fix`: 막힘 줄 아래 `이 글 고치기` · `nav`: 메뉴 이동 — 블로그 관리로 가기, 결정 D-1162),
# `mode` 는 `call`(셸의 `target` 메서드를 같은 값으로 부른다) 또는 `goto`(`target` 은 단추의 포커스 열쇠 — 그 단추로 스크롤해 데려간다), `args` 의 `@…` 는 화면이 채우는 값이다.
Action = namedtuple("Action", "source name mode target args")
ACTIONS = {
    "review": Action("panel", "review", "call", "post_review", ("@platform",)), "approve": Action("panel", "approve", "call", "post_approve", ()),
    "approve_similarity": Action("panel", "approve_similarity", "call", "post_approve_similarity", ()), "edit": Action("fix", "", "call", "post_edit_open", ("@focus",)),
    "publish": Action("area", "publish", "call", "pages_publish", ()), "merge_check": Action("area", "merge_check", "call", "pages_merge_check", ()), "deploy": Action("area", "deploy", "call", "pages_deploy", ()),
    "legacy": Action("area", "legacy", "call", "pages_legacy", ()), "settings": Action("area", "settings", "call", "pages_go_settings", ()),
    "blogs": Action("nav", "blogs", "call", "post_go_blogs", ()),
    "copy_all": Action("package", "all", "call", "post_copy", ("all",)), "record": Action("package", "record", "call", "post_record", ()),
    "bg_review": Action("card", "review", "goto", "bg:review", ()), "bg_approve": Action("card", "approve", "goto", "bg:approve", ()), "bg_save": Action("card", "save", "goto", "bg:save", ()),
}
CALL_TARGETS = frozenset(action.target for action in ACTIONS.values() if action.mode == "call")      # 고정 줄 단추가 부를 수 있는 셸 메서드 이름 — 화면 층은 이 목록 밖의 이름을 부르지 않는다(확정·시작 쪽 메서드는 하나도 없다)
GOTO_KEYS = frozenset(action.target for action in ACTIONS.values() if action.mode == "goto")         # 고정 줄 단추가 데려갈 수 있는 단추의 포커스 열쇠(Blogger 카드 안의 `bg:*`)

Ctx = namedtuple("Ctx", "review blocks fix profile push site connected reading limit package draft blog_id", defaults=[True])
CTX_REVIEW = ("none", "lost", "stale", "running", "ready")           # 검토 결과의 모습(검토 카드의 `result.state` 와 같은 낱말) — Blogger 카드는 `running`·`stale`·`none`·`ready` 로 줄여 쓴다
# 맥락의 뜻: `review`=검토 결과의 모습 · `blocks`=결과가 있을 때의 막힘 이유들 · `fix`=막힘 줄 아래 `이 글 고치기` 가 실제로 있나 · `profile`=네이버 프로필이 없다 · `push`·`site`=올리기·공개 확인 스위치가 열렸나
# `connected`=저장소(Pages)·연결 확인(Blogger)이 되어 있나 · `reading`=연결 정보를 읽는 중 · `limit`=병합 기다리는 글이 가득 · `package`=복사 패키지(`ok`·`missing`) · `draft`=Blogger 초안 저장 스위치가 열렸나 · `blog_id`=Blogger 블로그 번호가 있나(없으면 블로그 관리로 가는 단추, D1-3)


def step_for(family, status, ctx):
    """지금 상태·검토 결과·열림·연결에서 말할 '다음 할 일' 갈래 하나(`STEP_OF` 안의 이름). 아는 가족·상태가 아니면 None.
    검토 결과(`ctx.review`·`ctx.blocks`)는 검토 중일 때만 본다 — 막힘이 없으면 승인, 유사도 하나뿐이면(네이버만) `그래도 승인하기`, 그 밖에는 고친 뒤 다시 검토다.
    Pages 는 스위치(`push`·`site`)가 닫혀 있으면 단추 없이 꺼짐 문장이고, 열려 있어도 연결 정보를 읽는 중이거나 연결이 없거나 병합 기다리는 글이 가득이면 그 이유 문장이다(Pages 구역 단추의 `why` 와 같은 차례)."""
    if (family, status) not in ROWS:
        return None
    if family == BLOGGER:
        return _blogger_step(status, ctx)
    if status in (st.NOT_STARTED, st.DRAFT_GENERATED):
        return "profile" if (family == NAVER and ctx.profile) else "review_start"
    if status == st.REVIEW_REQUIRED:
        if family == NAVER and ctx.profile:
            return "profile"
        if ctx.review == "running":
            return "review_running"
        if ctx.review in ("none", "lost"):
            return "review_lost"
        if ctx.review == "stale":
            return "review_stale"
        if not ctx.blocks:
            return "approve"
        if family == NAVER and tuple(ctx.blocks) == ("similarity",):
            return "similarity"
        return "blocked_fix" if ctx.fix else "blocked"
    if status == st.PUBLISH_FAILED:
        return "profile" if (family == NAVER and ctx.profile) else "failed"
    if family == NAVER:
        if status == st.PUBLISHED_MANUAL:
            return "naver_done"
        return "copy_missing" if ctx.package == "missing" else "copy" if status == st.READY_TO_COPY else "record"
    if status == st.PUBLISHED:
        return "published"
    if status == st.COMMITTED:
        return "legacy" if ctx.push else "legacy_off"
    gate = ctx.site if status == st.PUSHED else ctx.push
    off = {st.APPROVED: "publish_off", st.MERGE_PENDING: "merge_off", st.PUSHED: "deploy_off"}[status]
    if not gate:
        return off
    if ctx.reading:
        return "reading"
    if not ctx.connected:
        return "connect"
    if status == st.APPROVED:
        return "limit" if ctx.limit else "publish"
    return "merge" if status == st.MERGE_PENDING else "deploy"


def _blogger_step(status, ctx):
    if status in (st.NOT_STARTED, st.DRAFT_GENERATED):
        return "bg_review"
    if status == st.REVIEW_REQUIRED:
        if ctx.review == "running":
            return "review_running"
        if ctx.review == "stale":
            return "bg_stale"
        if ctx.review in ("none", "lost"):
            return "bg_lost"
        return "bg_blocked" if ctx.blocks else "bg_approve"
    if status == st.APPROVED:
        return "bg_save_off" if not ctx.draft else "bg_save_blog_id" if not ctx.blog_id else "bg_save" if ctx.connected else "bg_save_check"
    return {st.DRAFT_SAVED: "bg_saved", st.PUBLISHED_MANUAL: "bg_done", st.PUBLISH_FAILED: "bg_failed"}[status]


def step_text(step):
    """갈래 → 문장(고정 문장 — 값을 끼우지 않는다)."""
    return T[STEPS[step][0]]


# ---- 글 목록 카드의 '다음 할 일' 구절 ------------------------------------------------------------------------------------------------------
_ROW_GATES = {(PAGES, st.APPROVED): "pages_push", (PAGES, st.COMMITTED): "pages_push", (PAGES, st.MERGE_PENDING): "pages_push", (PAGES, st.PUSHED): "pages_site"}      # 그 일을 하는 스위치 — 닫혀 있으면 구절은 '꺼짐'(목록 카드가 없는 단추를 약속하지 않는다)


def row_phrase(statuses, opened=None):
    """목록 줄의 ((플랫폼, 상태), …) → 카드에 보일 한 줄(`다음 할 일: 병합 확인`) 또는 ''. `opened` 는 열림 값(`pages_push`·`pages_site` 속성) — 주면 그 일의 스위치가 닫힌 플랫폼은 할 일로 세지 않고 '꺼짐' 이라고 말한다.
    상태가 시작 전이 아닌 플랫폼만 센다(모두 시작 전이면 '검토 시작'). 먼저 나온 일이 있는 플랫폼의 구절을 보이고, 그 밖에도 할 일이 남은 플랫폼이 있으면 `외 n곳` 을 붙인다. 모두 끝났으면 '할 일 없음'."""
    entries = []
    for platform, status in statuses or ():
        family = family_of(platform)
        row = ROWS.get((family, status))
        if row is not None and row.phrase and family in LISTED:
            gate = _ROW_GATES.get((family, status))
            closed = opened is not None and gate is not None and not getattr(opened, gate, False)
            entries.append((status, "flow_row_off" if closed else row.phrase))
    if not entries:
        return ""
    started = [item for item in entries if item[0] != st.NOT_STARTED] or entries[:1]
    pending = [phrase for _status, phrase in started if phrase not in ("flow_row_done", "flow_row_off")]
    if not pending:
        quiet = "flow_row_off" if any(phrase == "flow_row_off" for _status, phrase in started) else "flow_row_done"
        return T["flow_row_next"].format(phrase=T[quiet])
    first = T[pending[0]]
    return T["flow_row_next_more"].format(phrase=first, n=len(pending) - 1) if len(pending) > 1 else T["flow_row_next"].format(phrase=first)


# ---- 검토 카드 안의 상태별 고정 안내 -----------------------------------------------------------------------------------------------------
# (가족, 상태) → (스위치가 열렸을 때의 문장 열쇠, 닫혔을 때의 열쇠, 필요한 스위치 이름 '' 이면 늘 같다) — 검토 카드가 더 바꾸지 않는 상태에서만 카드 안에 보인다. 빈 열쇠는 안내를 두지 않는다(다음 일은 다른 카드가 말한다).
_AFTER = {
    (PAGES, st.COMMITTED): ("flow_after_committed", "flow_after_off", "pages_push"), (PAGES, st.MERGE_PENDING): ("flow_after_merge_pending", "flow_after_off", "pages_push"),
    (PAGES, st.PUSHED): ("flow_after_pushed", "flow_after_pushed_off", "pages_site"), (PAGES, st.PUBLISHED): ("flow_after_published", "flow_after_published", ""),
    (PAGES, st.PUBLISH_FAILED): ("flow_after_failed", "flow_after_failed", ""), (NAVER, st.PUBLISH_FAILED): ("flow_after_failed", "flow_after_failed", ""),
    (NAVER, st.COPY_COMPLETED): ("", "", ""),                                        # 복사함 다음 일(발행 주소 기록)은 복사 패키지 카드가 말한다
    (NAVER, st.PUBLISHED_MANUAL): ("post_review_after_done", "post_review_after_done", ""),
}
_EDITABLE = frozenset({st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.APPROVED, st.READY_TO_COPY})      # 검토 카드가 아직 바꿀 수 있는 상태 — 안내가 없다


def after_text(family, status, opened):
    """검토 카드 안의 고정 안내 문장('' 이면 없다). `opened` 는 열림 값(`pages_push`·`pages_site` 속성을 가진 값). 이 앱의 단추가 있는 상태에서만 단추를 가리키고, 스위치가 닫혀 있으면 꺼져 있다고 말한다 — 어느 상태에서든 그 상태에서 참인 문장 하나다.
    표에 없는 조합(예: 네이버 글인데 Pages 상태)은 사실만 말하는 문장이다."""
    if status in _EDITABLE and (family, status) not in _AFTER:
        return ""
    found = _AFTER.get((family, status))
    if found is None:
        return T["flow_after_other"]
    on, off, switch = found
    key = on if (not switch or getattr(opened, switch, False)) else off
    return T[key] if key else ""


# ---- 문장이 어느 상태에서 참인가 --------------------------------------------------------------------------------------------------------
def _in(family, *statuses, needs=(), forbids=()):
    def check(f, s, w):
        return f == family and s in statuses and all(getattr(w, name, False) for name in needs) and not any(getattr(w, name, False) for name in forbids)
    return check


def _any(*checks):
    return lambda f, s, w: any(check(f, s, w) for check in checks)


_R, _AP, _CO, _MP, _PU, _PB, _FA, _RC, _CC, _PM, _DS = (st.REVIEW_REQUIRED, st.APPROVED, st.COMMITTED, st.MERGE_PENDING, st.PUSHED, st.PUBLISHED, st.PUBLISH_FAILED, st.READY_TO_COPY, st.COPY_COMPLETED,
                                                         st.PUBLISHED_MANUAL, st.DRAFT_SAVED)
CLAIMS = {
    # 글 검토(알림·검토 카드)
    "post_done_review": _any(_in(PAGES, _R), _in(NAVER, _R)), "flow_notice_review_blocked": _any(_in(PAGES, _R), _in(NAVER, _R)),
    "post_done_approved": _any(_in(PAGES, _AP, forbids=("pages_push",)), _in(NAVER, _RC)),
    "post_done_approved_open": _in(PAGES, _AP, needs=("pages_push",)),
    "post_done_approved_similarity": _in(NAVER, _RC),
    "post_done_revoked": _any(_in(PAGES, _R), _in(NAVER, _R)),
    "post_done_copied": _in(NAVER, _CC), "post_done_uncopied": _in(NAVER, _RC), "post_done_recorded": _in(NAVER, _PM),
    "post_review_again_note": _any(_in(PAGES, _AP), _in(NAVER, _RC)),
    "post_review_after_note": lambda f, s, w: False,                                 # 낡은 문장 — 어느 상태에서도 화면에 내지 않는다(`RETIRED`)
    # Pages 구역(안내·알림·결과 카드·진행 줄)
    "pg_area_off": _in(PAGES, _AP, _MP, _CO, forbids=("pages_push",)), "pg_deploy_off": _in(PAGES, _PU, forbids=("pages_site",)),
    "pg_area_approved": _in(PAGES, _AP, needs=("pages_push",)), "pg_limit_note": _in(PAGES, _AP, needs=("pages_push",)), "pg_restore_note": _in(PAGES, _AP, needs=("pages_push",)),
    "pg_merge_status": _in(PAGES, _MP, needs=("pages_push",)), "pg_merge_check_note": _in(PAGES, _MP, needs=("pages_push",)), "pg_result_text": _in(PAGES, _MP, needs=("pages_push",)),
    "pg_deploy_note": _in(PAGES, _PU, needs=("pages_site",)), "pg_published_line": _in(PAGES, _PB), "pg_legacy_note": _in(PAGES, _CO, needs=("pages_push",)),
    "pg_merge_done": _in(PAGES, _PU, needs=("pages_site",)), "flow_notice_merge_done_off": _in(PAGES, _PU, forbids=("pages_site",)),
    "pg_merge_not_yet": _in(PAGES, _MP), "pg_merge_published": _in(PAGES, _PB), "pg_deploy_done": _in(PAGES, _PB), "pg_deploy_waiting": _in(PAGES, _PU, needs=("pages_site",)),
    "pg_done_abandoned": _in(PAGES, _FA), "pg_done_legacy": _in(PAGES, _FA), "pg_deploy_stopped": _in(PAGES, _PU, _PB),
    "pg_plan_working": _in(PAGES, _AP), "pg_pub_working": _in(PAGES, _AP), "pg_merge_working": _in(PAGES, _MP), "pg_details_working": _in(PAGES, _MP), "pg_deploy_start": _in(PAGES, _PU),
    "flow_working_abandon": _in(PAGES, _MP), "flow_working_legacy": _in(PAGES, _CO),
    # 검토 카드의 고정 안내(`_AFTER`) — 상태·월드마다 그 상태에서 참인 문장 하나
    "flow_after_committed": _in(PAGES, _CO, needs=("pages_push",)), "flow_after_merge_pending": _in(PAGES, _MP, needs=("pages_push",)), "flow_after_pushed": _in(PAGES, _PU, needs=("pages_site",)),
    "flow_after_off": _in(PAGES, _CO, _MP, forbids=("pages_push",)), "flow_after_pushed_off": _in(PAGES, _PU, forbids=("pages_site",)), "flow_after_published": _in(PAGES, _PB),
    "flow_after_failed": _any(_in(PAGES, _FA), _in(NAVER, _FA)), "post_review_after_done": _in(NAVER, _PM),
    # Blogger 카드
    "bg_p_none": _in(BLOGGER, st.NOT_STARTED, st.DRAFT_GENERATED), "bg_p_review": _in(BLOGGER, _R), "bg_p_approved": _in(BLOGGER, _AP), "bg_p_saved": _in(BLOGGER, _DS), "bg_p_failed": _in(BLOGGER, _FA), "bg_p_direct": _in(BLOGGER, _PM),
    "bg_review_done": _in(BLOGGER, _R), "bg_approve_done": _in(BLOGGER, _AP), "bg_revoke_done": _in(BLOGGER, _R), "bg_revoke_still": _in(BLOGGER, _AP), "bg_saved_done": _in(BLOGGER, _DS),
}
RETIRED = ("post_review_after_note",)                                                  # 상태별 문장으로 바뀌어 더는 화면에 쓰지 않는 글 — 시험이 어느 상태·월드에서도 보이지 않음을 확인한다
REWRITE = {"pg_merge_done": ("pages_site", "flow_notice_merge_done_off")}              # (알림 열쇠) → (필요한 스위치, 닫혔을 때 대신 낼 열쇠) — 단추를 부르는 문장은 그 단추가 없는 월드에서 다른 문장이 된다
EXTENSIONS = {"bg_saved_done": ("bg_saved_adopted", "bg_saved_unverified", "bg_saved_notes")}   # 컨트롤러가 뒤에 문장을 이어 붙이는 표의 글(`blogger_view.apply_write_ok` — 이 순서, 사이는 빈칸 하나) — 덧붙임을 받는 유일한 문장
SLOT_SHAPE = {"n": r"\d+", "url": r"\S+"}                                                          # 끼우는 자리의 모양 — 정해 둔 모양만 맞고 나머지는 한 줄 안의 아무 글
_MATCHERS = None


def _pattern(text):
    """표의 글 → 정규식 조각: 글자는 그대로, `{이름}` 자리는 그 모양(`SLOT_SHAPE`)."""
    parts = re.split(r"\{([a-z_]+)\}", text)
    return "".join(re.escape(part) if index % 2 == 0 else SLOT_SHAPE.get(part, r"[^\n]+?") for index, part in enumerate(parts))


def _matchers():
    global _MATCHERS
    if _MATCHERS is None:
        ordered = sorted((key for key in CLAIMS if key in T), key=lambda key: key not in EXTENSIONS)            # 덧붙임을 받는 열쇠를 먼저 — 글이 같은 짝이 있어도 같은 글은 늘 같은 열쇠로 분류된다
        _MATCHERS = [(re.compile(_pattern(T[key]) + "".join(f"(?: {_pattern(T[extra])})?" for extra in EXTENSIONS.get(key, ()))), key) for key in ordered]
    return _MATCHERS


def claim_key(text):
    """알림·안내 글 → 표에 있는 문장 열쇠(없으면 None). **글 전체**가 표의 글과 같을 때만 그 열쇠다 — 끼우는 자리(`{n}`·`{url}`)는 그 모양대로, 뒤에 덧붙는 글은 `EXTENSIONS` 의 것만.
    표의 글로 '시작' 만 하는 다른 글은 그 문장으로 오해받지 않는다(총괄 점검 — 접두어 일치는 참인 실패·거절 알림을 상태 문장으로 분류해 가릴 수 있었다: 병합 한도 실패가 '병합을 기다리는 글이 이미 …' 안내로 읽혔다)."""
    if not isinstance(text, str) or not text:
        return None
    for matcher, key in _matchers():
        if matcher.fullmatch(text):
            return key
    return None


def claim_ok(text, family, status, opened):
    """이 글(알림·안내)이 지금 (가족, 상태)·열림에서 참인가. 표에 없는 글은 상태를 말하지 않는 글이라 참이다. `opened` 는 `pages_push`·`pages_site`·`blogger_draft` 속성을 가진 열림 값."""
    key = claim_key(text)
    return True if key is None else bool(CLAIMS[key](family, status, opened))


def notice_text(text, opened):
    """알림 글을 월드에 맞게 바꾼다 — 단추를 부르는 문장은 그 단추가 없는 월드에서 다른 문장이 된다(`REWRITE`). 아니면 그대로."""
    key = claim_key(text)
    rule = REWRITE.get(key) if key is not None and text == T[key] else None
    if rule is not None and not getattr(opened, rule[0], False):
        return T[rule[1]]
    return text


__all__ = ["ACTIONS", "CLAIMS", "CTX_REVIEW", "Ctx", "FINISHED", "LISTED", "NAVER", "OUTSIDE", "PAGES", "BLOGGER", "EXTENSIONS", "REWRITE", "RETIRED", "ROWS", "SLOT_SHAPE", "STAGES", "STAGE_TEXT", "STEPS", "STEP_OF", "TONES", "after_text", "claim_key",
           "claim_ok", "family_of", "notice_text", "row_of", "row_phrase", "stage_items", "step_for", "step_text"]
