"""가짜 Blogger 공급자 — 메모리에서만 일하고 같은 규칙 함수(`blogger_rules`)를 쓴다(예시 화면·시험). 서비스·파일·네트워크·브라우저를 모른다(UI1C-BLOGGER, 결정 D-935에서 D-940).

진짜 어댑터(`ui/blogger_adapter.py`)와 **같은 일을 한다**는 것은 시험(`BloggerFakeMatchesRealTest`)이 같은 장면을 둘에 돌려 견준다 — 가짜가 거짓말하지 않는다는 증거다.
시험을 돕는 칸: `calls`(부른 메서드와 요청의 모양 — 값은 없다)·`fail_next`(다음 호출을 일부러 실패시킴)·`offline`(구글 취소가 안 되는 상황)·`add_post`(글을 만든다)·`threads`(부른 스레드).
"""
from __future__ import annotations

import threading

from ...content import status as st
from . import blogger_rules as br
from .blogger import (SLOTS, BlogChoice, BlogInfo, BlogList, BloggerData, BloggerFailure, BloggerOutcome, BloggerPost, BloggerProvider, ReviewSummary, SlotPost, SlotState, STATE_CONNECTED, STATE_LOGIN_NEEDED, STATE_NEEDS_CHECK,
                      STATE_NOT_CONNECTED)
from .draft_rules import HealthReview
from .jobs import JobCancelled
from .text import T

SAMPLE_BLOG = {"blog_id": "1234567890", "name": "예시 블로그", "url": "example.invalid/blog"}        # 가짜 블로그 — 실제 이름·주소가 아니다
SAMPLE_BLOGS = (("1234567890", "예시 블로그"), ("2345678901", "예시 블로그 둘"))                      # '내 블로그 가져오기' 가짜 목록 — 가짜 이름뿐이다


def _failure(key, code, kind, **values):
    return BloggerFailure(T[key].format(**values) if values else T[key], code, kind=kind)


class FakeBloggerProvider(BloggerProvider):
    sample = True

    def __init__(self, *, logged_in=(), connected=(), entries=SLOTS, blog_ids=SLOTS):
        self.slots = {key: {"has_entry": key in entries, "logged_in": key in logged_in or key in connected, "connected": key in connected, "blog_id_ok": key in blog_ids, "store_ok": True} for key in SLOTS}
        self.posts = {}
        self.calls = []
        self.threads = {}
        self.fail_next = {}                                  # 메서드 이름 → 다음 호출이 낼 실패
        self.offline = False                                 # 참이면 구글 쪽 취소(연결 끊기)가 실패한다
        self.resurrect_after_revoke = False                  # 참이면 승인 취소 직후 다른 쓰기가 낡은 사본으로 덮어 승인이 되살아난다(영문·한글 쓰기가 부딪친 경우 — A4 검증의 사실 1)
        self.opened = []                                     # 로그인 요청이 열기 함수를 담고 왔나(True·False 만 적는다 — 주소는 없다)
        self.counter = 0
        self.blogs = {key: SAMPLE_BLOGS for key in SLOTS}    # 슬롯 → ((번호, 이름), …) — '내 블로그 가져오기' 가 돌려줄 목록(시험이 바꾼다)
        self.blogs_more = False                              # 참이면 목록 끝에 '더 있음' 표시가 붙는다
        self.switch_on = False                               # 앱 토글(D-1176) 예시 값 — 실제 스위치와 무관하다

    # ---- 시험용 도우미 ----
    def add_post(self, title="예시 글", *, images=0, hangul=100, health="general", spots=(), revision=1, project_id=None):
        self.counter += 1
        project_id = project_id or f"fake-post-{self.counter:04d}"          # 글 검토 가짜와 같은 글을 보이려면 그쪽 글 번호를 준다
        self.posts[project_id] = {"title": title, "revision": revision, "images": images, "hangul": hangul, "health": health, "spots": tuple(spots),
                                  "slots": {key: {"status": st.NOT_STARTED, "rendered_revision": None, "summary": None, "error": ""} for key in SLOTS}}
        return project_id

    def set_slot_status(self, project_id, slot, status, *, summary=True):
        item = self.posts[project_id]
        row = item["slots"][slot]
        row["status"] = status
        if status in br.SUMMARY_STATES and summary:
            row["rendered_revision"] = item["revision"]
            row["summary"] = ReviewSummary(item["title"], (), 1200, 0)
        return row

    def _record(self, method, *details):
        self.calls.append((method, *details))
        self.threads.setdefault(method, []).append(threading.current_thread())
        failure = self.fail_next.pop(method, None)
        if failure is not None:
            raise failure

    def _state(self, key):
        row = self.slots[key]
        if not row["has_entry"]:
            state = STATE_NOT_CONNECTED
        elif not row["logged_in"]:
            state = STATE_LOGIN_NEEDED
        else:
            state = STATE_CONNECTED if row["connected"] else STATE_NEEDS_CHECK
        return SlotState(key, state, row["has_entry"], row["logged_in"], row["blog_id_ok"], row["store_ok"])

    # ---- 읽기 ----
    def load_state(self, progress, cancelled):
        self._record("load_state")
        return BloggerData(tuple(self._state(key) for key in SLOTS), sample=True)

    def _post_of(self, project_id):
        item = self.posts.get(project_id)
        if item is None:
            raise _failure("post_fail_notfound", "CONTENT_NOT_FOUND", "notfound")
        slots = tuple(SlotPost(key, row["status"], row["rendered_revision"], row["error"], row["summary"]) for key, row in ((key, item["slots"][key]) for key in SLOTS))
        reviewing = any(row.status in (st.REVIEW_REQUIRED, st.APPROVED) for row in slots)
        return BloggerPost(project_id, item["title"], item["revision"], slots, HealthReview(item["health"]) if reviewing else None, item["spots"] if reviewing else (), item["images"], item["hangul"])

    def load_post_state(self, project_id, progress, cancelled):
        self._record("load_post_state", project_id)
        return self._post_of(project_id)

    def list_blogs(self, request, progress, cancelled):
        """내 블로그 가져오기 — 로그인한 슬롯에서만 목록을 준다(진짜 어댑터와 같다: 항목이 없거나 로그인 전이면 접속 없이 같은 쉬운 문장으로 멈춘다). 아무것도 바꾸지 않는다."""
        self._record("list_blogs", request.slot)
        if cancelled():
            raise JobCancelled()
        row = self.slots[request.slot]
        if not row["has_entry"] or not row["logged_in"]:
            raise _failure("bgi_login_needed", "BLOGGER_NOT_CONNECTED", "fix_setup")
        return BlogList(request.slot, tuple(BlogChoice(blog_id, name) for blog_id, name in self.blogs[request.slot]), bool(self.blogs_more))

    # ---- 연결 쓰기 ----
    def _require_slot(self, key):
        if not self.slots[key]["has_entry"]:
            raise _failure("bg_fail_not_connected", "BLOGGER_NOT_CONNECTED", "fix_setup")
        return self.slots[key]

    def login(self, request, progress, cancelled):
        self._record("login", request.slot)
        self.opened.append(request.open_url is not None)
        if cancelled():
            raise JobCancelled()
        row = self._require_slot(request.slot)
        if request.open_url is None:
            raise _failure("bg_fail_open", "BLOGGER_LOGIN_FAILED", "fix_setup")
        replaced = row["logged_in"]
        row.update(logged_in=True, connected=False)
        return BloggerOutcome("logged_in", request.slot, state=self._state(request.slot), flags=("replaced",) if replaced else ())

    def check_blog(self, request, progress, cancelled):
        self._record("check_blog", request.slot, request.confirmed)
        row = self._require_slot(request.slot)
        if not row["logged_in"]:
            raise _failure("bg_fail_not_connected", "BLOGGER_NOT_CONNECTED", "fix_setup")
        if not row["blog_id_ok"]:
            raise _failure("bg_fail_blog_number", "CONTENT_INVALID", "fix_setup")
        if request.confirmed:
            row["connected"] = True
        return BloggerOutcome("checked", request.slot, state=self._state(request.slot), blog=BlogInfo(request.slot, SAMPLE_BLOG["blog_id"], SAMPLE_BLOG["name"], SAMPLE_BLOG["url"], bool(request.confirmed)))

    def disconnect(self, request, progress, cancelled):
        self._record("disconnect", request.slot, request.this_pc_only, request.understood)
        row = self._require_slot(request.slot)
        if request.this_pc_only and not request.understood:
            raise _failure("bg_fail_unconfirmed", "CONFIRMATION_REQUIRED", "internal")
        if self.offline and not request.this_pc_only:
            raise _failure("bg_fail_offline", "NETWORK_OFFLINE", "retry")
        row.update(logged_in=False, connected=False)
        return BloggerOutcome("disconnected", request.slot, state=self._state(request.slot))

    def set_switch(self, request, progress, cancelled):
        """예시 화면의 토글 — 메모리 값만 바꾸고 실제 스위치는 건드리지 않는다(화면 단추는 예시에서 꺼져 있어 보통 불리지 않는다)."""
        self._record("set_switch", request.on, request.confirmed)
        if request.confirmed is not True or type(request.on) is not bool:
            raise _failure("bg_fail_unconfirmed", "CONFIRMATION_REQUIRED", "internal")
        self.switch_on = request.on
        return BloggerOutcome("switched", "", flags=(("on",) if request.on else ()))

    # ---- 글 쓰기 ----
    def _row(self, project_id, slot):
        post = self._post_of(project_id)
        return self.posts[project_id], post.slot(slot)

    def review(self, request, progress, cancelled):
        self._record("review", request.project_id, request.slot, tuple(request.tags))
        item, slot_post = self._row(request.project_id, request.slot)
        if slot_post.status not in br.REVIEWABLE:
            raise _failure("bg_fail_state", "STATUS_TRANSITION_INVALID", "state")
        if item["images"]:
            raise _failure("bg_fail_image", "BLOGGER_IMAGE_UNSUPPORTED", "image", n=item["images"])
        row = item["slots"][request.slot]
        row["status"], row["rendered_revision"] = st.REVIEW_REQUIRED, item["revision"]
        row["summary"] = ReviewSummary(item["title"], tuple(request.tags), 1200, 0)
        return BloggerOutcome("reviewed", request.slot, post=self._post_of(request.project_id))

    def approve(self, request, progress, cancelled):
        self._record("approve", request.project_id, request.slot, request.revision)
        item, slot_post = self._row(request.project_id, request.slot)
        if slot_post.status != st.REVIEW_REQUIRED or request.revision != item["revision"]:
            raise _failure("bg_fail_state", "STATUS_TRANSITION_INVALID", "state")
        item["slots"][request.slot]["status"] = st.APPROVED
        return BloggerOutcome("approved", request.slot, post=self._post_of(request.project_id))

    def revoke(self, request, progress, cancelled):
        self._record("revoke", request.project_id, request.slot)
        item, slot_post = self._row(request.project_id, request.slot)
        if slot_post.status != st.APPROVED:
            raise _failure("bg_fail_state", "STATUS_TRANSITION_INVALID", "state")
        item["slots"][request.slot]["status"] = st.APPROVED if self.resurrect_after_revoke else st.REVIEW_REQUIRED
        return BloggerOutcome("revoked", request.slot, post=self._post_of(request.project_id))

    def save_draft(self, request, progress, cancelled):
        self._record("save_draft", request.project_id, request.slot, request.revision)
        item, slot_post = self._row(request.project_id, request.slot)
        if slot_post.status != st.APPROVED or request.revision != item["revision"]:
            raise _failure("bg_fail_state", "STATUS_TRANSITION_INVALID", "state")
        if self._state(request.slot).state != STATE_CONNECTED:
            raise _failure("bg_fail_needs_check", "BLOGGER_NOT_CONNECTED", "needs_check")
        item["slots"][request.slot]["status"] = st.DRAFT_SAVED
        return BloggerOutcome("saved", request.slot, post=self._post_of(request.project_id))


__all__ = ["FakeBloggerProvider", "SAMPLE_BLOG", "SAMPLE_BLOGS"]
