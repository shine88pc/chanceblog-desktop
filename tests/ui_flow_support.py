"""글 검토 진행 안내(FLOW 갈래, 결정 D-1080 이후)의 시험이 같이 쓰는 도구 — 시험 파일이 아니다(이름이 `test` 로 시작하지 않아 시험으로 찾아 돌리지 않는다).

가짜 공급자 셋(글·Pages·Blogger)으로 **진짜 컨트롤러 셋**(`AppState`)을 세우고, 셸이 하던 일(읽기 결과 받기·쓰기 결과 받기·다시 읽기)을 Qt 없이 같은 차례로 한다 — 그래서 아래 시험은
'운영자가 누르는 길' 그대로 컨트롤러의 상태를 만들고(결과를 직접 대입하지 않는다), 그때 화면이 그릴 값(`AppState.posts_view` 의 고정 줄·알림 + Pages 구역 + Blogger 카드)을 한꺼번에 본다.
이 파일은 파일·네트워크·하위 프로세스를 쓰지 않는다(가짜 공급자의 메모리 값뿐).
"""
import contextlib
import dataclasses
import random
import re
import sys
import threading
from collections import deque, namedtuple
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import app_state, blogger_fake, flow_rules as fr, pages_fake, pages_rules as pr, post_fake, services  # noqa: E402
from chanceblog_desktop.ui.core.pages import PagesFailure  # noqa: E402
from chanceblog_desktop.ui.core.pages_fake import FakePagesProvider  # noqa: E402
from chanceblog_desktop.ui.core.posts import NAVER_PLATFORMS, PAGES  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

PAGES_KEY, NAVER_A, NAVER_B, BLOG_EN, BLOG_KO = "github_pages", "naver_a", "naver_b", "blogger_en", "blogger_ko"
SWITCHES = tuple(capabilities.SWITCH_NAMES)
WAIT_LIMIT = 120                                                        # 작업 스레드가 끝나기를 기다리는 상한(초) — 끝나면 곧바로 돌아온다
OPEN_WORLD = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT")      # 켜기 묶음이 켜는 여섯 — 켠 세계
# 진행 안내가 보는 월드 — (올리기, 공개 확인, Blogger 초안 저장) 열림의 모든 갈림. 이름은 `capabilities` 의 스위치 상수(시험 파일에서만 쓴다).
WORLDS = {
    "closed": (),
    "push": ("EXTERNAL_WRITE", "PAGES_BRANCH_PUSH"),
    "site": ("EXTERNAL_WRITE", "NET_PAGES_SITE"),
    "open": OPEN_WORLD,
    "login": ("NET_BLOGGER_OAUTH",),
    "draft": ("EXTERNAL_WRITE", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT"),
}
RAW_OK = {"category": "생활", "lang": "ko", "image_url": "https://example.com/a.png", "tags": "절약, 습관", "description": "에너지 절약 팁을 모았어요"}
RAW_BLOCK = {**RAW_OK, "description": "이 방법으로 당뇨가 완치됩니다"}          # 건강 효과 단정 — 검토는 끝나지만 승인은 막힌다
NAVER_URL = "https://blog.naver.com/exampleid/100000000001"
REMOTE_ID = pages_fake.FAKE_BRANCH + "@" + "c" * 40


@contextlib.contextmanager
def world(*names):
    """합성 판 — 스위치를 모두 패치해 `names` 만 켠다(출하 값이 무엇이든 같은 모양)."""
    with contextlib.ExitStack() as stack:
        for name in SWITCHES:
            stack.enter_context(mock.patch.object(capabilities, name, name in names))
        yield


def begin(starter, *args, **kwargs):
    """컨트롤러의 시작 함수를 돌려 `(상태, 작업, 결과 칸)` 을 돌려준다 — 작업이 끝나기를 기다리지 않는다(일이 도는 중의 화면을 볼 때). `start_*` 가 작업만 돌려주면 상태는 'started'."""
    results = {}
    out = starter(*args, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure),
                  on_cancel=lambda _payload: results.setdefault("cancelled", True), **kwargs)
    status, job = out if isinstance(out, tuple) else ("started" if out is not None else "none", out)
    return status, job, results


def run(starter, *args, **kwargs):
    """`begin` 하고 작업이 끝나기를 기다려 `(상태, 결과 칸)` 으로 돌려준다."""
    status, job, results = begin(starter, *args, **kwargs)
    if job is not None:
        job.join(WAIT_LIMIT)
    return status, results


@contextlib.contextmanager
def held(provider, name):
    """가짜 공급자의 메서드 `name` 이 불리면 `release()` 가 올 때까지 멈추게 한다 — 일이 도는 중인 화면을 결정적으로 볼 수 있다. `(들어옴 신호, 풀기)` 를 돌려준다(풀기는 안 불러도 나갈 때 푼다)."""
    gate, entered = threading.Event(), threading.Event()
    original = getattr(provider, name)

    def waiting(*args, **kwargs):
        entered.set()
        gate.wait(WAIT_LIMIT)
        return original(*args, **kwargs)

    try:
        with mock.patch.object(provider, name, waiting):
            yield entered, gate.set
    finally:
        gate.set()


class LinkedPages(FakePagesProvider):
    """가짜 Pages 공급자가 가짜 글 공급자의 글 상태를 **실제로 옮기게** 이은 짝 — 화면이 쓰기 뒤 글을 다시 읽으면 바뀐 상태가 보인다(서비스의 전이표와 같은 방향)."""

    def __init__(self, posts, **kwargs):
        super().__init__(**kwargs)
        self.posts = posts

    def _sync(self, project_id):
        project = self.posts.projects.get(project_id)
        if project is not None:
            self.statuses[project_id] = project.variant(PAGES).status

    def _move(self, project_id, status, **fields):
        self.posts.projects[project_id].transition(PAGES, status, now=self.posts._next_stamp(), **fields)
        self.statuses[project_id] = status

    def plan_publish(self, request, progress, cancelled):
        self._sync(request.project_id)
        return super().plan_publish(request, progress, cancelled)

    def publish(self, request, progress, cancelled):
        self._sync(request.project_id)
        outcome = super().publish(request, progress, cancelled)
        self.statuses[request.project_id] = st.APPROVED
        self._move(request.project_id, st.MERGE_PENDING, remote_id=REMOTE_ID)
        return outcome

    def merge_check(self, request, progress, cancelled):
        self._sync(request.project_id)
        outcome = super().merge_check(request, progress, cancelled)
        if outcome.kind == "merged" and self.posts.projects[request.project_id].variant(PAGES).status == st.MERGE_PENDING:
            self.statuses[request.project_id] = st.MERGE_PENDING
            self._move(request.project_id, st.PUSHED)
        return outcome

    def abandon(self, request, progress, cancelled):
        self._sync(request.project_id)
        outcome = super().abandon(request, progress, cancelled)
        self.statuses[request.project_id] = st.MERGE_PENDING
        self._move(request.project_id, st.PUBLISH_FAILED, error_code="PAGES_MERGE_ABANDONED")
        return outcome

    def cancel_legacy(self, request, progress, cancelled):
        self._sync(request.project_id)
        outcome = super().cancel_legacy(request, progress, cancelled)
        self.statuses[request.project_id] = st.COMMITTED
        self._move(request.project_id, st.PUBLISH_FAILED, error_code="PAGES_MERGE_ABANDONED")
        return outcome

    def check_deploy(self, request, progress, cancelled):
        self._sync(request.project_id)
        outcome = super().check_deploy(request, progress, cancelled)
        if outcome.kind == "deployed":
            self.statuses[request.project_id] = st.PUSHED
            self._move(request.project_id, st.PUBLISHED, published_url=pages_fake.FAKE_URL)
        return outcome


def reach(project, platform, target, stamp):
    """글(`ContentProject`)의 한 플랫폼을 서비스의 전이표를 따라 한 걸음씩 `target` 상태로 보낸다(가장 짧은 길) — 시험이 상태를 대입하지 않고 규칙대로 만든다. `stamp` 는 가짜 공급자의 시각 만들기."""
    family = st.family(platform)
    if target == st.NOT_STARTED:
        return
    project.set_rendered(platform, f"{platform} 용 글", now=stamp())                      # 시작 전 → 글 만듦
    flow, queue, seen = st.FLOWS[family], deque([(st.DRAFT_GENERATED, [])]), {st.DRAFT_GENERATED}
    while queue:
        status, path = queue.popleft()
        if status == target:
            break
        for nxt in flow[status]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, path + [nxt]))
    else:
        raise AssertionError((platform, target))
    for step in path:
        fields = {"remote_id": REMOTE_ID} if step == st.MERGE_PENDING else {"published_url": pages_fake.FAKE_URL if family == st.PAGES else NAVER_URL} if st.is_published(platform, step) else \
                 {"error_code": "PAGES_MERGE_ABANDONED"} if step == st.PUBLISH_FAILED else {}
        project.transition(platform, step, now=stamp(), **fields)


Seen = namedtuple("Seen", "view area card detail")


class Walker:
    """한 벌의 앱 상태와 셸이 하던 일. `Walker()` 는 월드(`world(...)`) 안에서 만든다."""

    def __init__(self, *, connected=True, signed_in=True, profiles=NAVER_PLATFORMS, read_pages=True):
        self.posts_provider = post_fake.FakePostsProvider("empty", profiles=profiles)
        self.pages_provider = LinkedPages(self.posts_provider, connected=connected)
        self.blogger_provider = blogger_fake.FakeBloggerProvider(logged_in=(BLOG_EN, BLOG_KO) if signed_in else (), connected=(BLOG_EN, BLOG_KO) if signed_in else ())
        self.state = app_state.AppState(services.FakeHomeProvider(), posts=self.posts_provider, pages=self.pages_provider, blogger=self.blogger_provider)
        self.project_id = None
        self.read_pages = read_pages                                      # 거짓이면 Pages 연결 정보를 읽지 않는다 — '읽는 중' 모습(처음 읽기 전)을 만든다

    # ---- 만들기·고르기 ---------------------------------------------------------------------------------------------------------------
    def add_post(self, title="올릴 글", body=None, **blogger_options):
        """글 하나를 만들어 두 가짜 공급자에 올리고 글 번호를 돌려준다(아무 것도 열지 않는다). `blogger_options` 는 가짜 Blogger 글의 값(`health`·`spots`·`images` …)."""
        project_id = self.posts_provider.add_post(title, body or post_fake.sample_text())
        self.blogger_provider.add_post(title, project_id=project_id, **blogger_options)
        return project_id

    def project(self, project_id=None):
        return self.posts_provider.projects[project_id or self.project_id]

    def put(self, platform, target, project_id=None):
        """글의 한 플랫폼을 `target` 상태로 만든다 — 글·Pages·네이버는 서비스 전이표대로, Blogger 는 가짜 Blogger 공급자의 칸 상태로."""
        project_id = project_id or self.project_id
        if platform in (BLOG_EN, BLOG_KO):
            self.blogger_provider.set_slot_status(project_id, platform, target)
        else:
            reach(self.project(project_id), platform, target, self.posts_provider._next_stamp)

    def open(self, project_id=None, *, platform=None):
        """글 검토 화면에서 글 줄을 눌러 상세를 연다(목록·글·연결·Blogger 모습을 읽는다). `platform` 을 주면 그 칩을 누른다."""
        self.project_id = project_id or self.project_id
        self.read_list()
        status, got = run(self.state.posts.start_open, self.project_id)
        assert status == "started", status
        assert self.state.posts.apply_detail(got["ok"])
        self.read_reads()
        if platform is not None:
            self.state.posts.select_platform(platform)
        return self

    # ---- 읽기(셸의 `_posts_opened`·`_pages_opened`·`blogger_post_wanted` 와 같은 일) ---------------------------------------------------
    def read_list(self):
        status, got = run(self.state.posts.start_load)
        if status == "started" and "ok" in got:
            self.state.posts.apply_loaded(got["ok"])

    def reload_detail(self):
        status, got = run(lambda **callbacks: self.state.posts.reload_detail(keep_notice=True, **callbacks))
        if status == "started" and "ok" in got:
            self.state.posts.apply_detail(got["ok"])

    def read_reads(self):
        """연결 정보(Pages)·Blogger 연결 상태·이 글의 Blogger 모습 — 스위치가 닫혀 있으면 컨트롤러가 시작하지 않는다(공급자 호출 0)."""
        pages, blogger = self.state.pages, self.state.blogger
        if self.read_pages:
            status, got = run(pages.start_load)
            if status == "started" and "ok" in got:
                pages.apply_loaded(got["ok"])
        if blogger.wants_state():
            status, got = run(blogger.start_load_state)
            if status == "started" and "ok" in got:
                blogger.apply_loaded(got["ok"])
        self.read_blogger_post()

    def read_blogger_post(self, force=False):
        blogger, detail = self.state.blogger, self.state.posts.detail
        if force:
            blogger.reload_post_wanted()
        if detail is not None and blogger.needs_post(detail.project_id, detail.revision):
            status, got = run(blogger.start_load_post, detail.project_id, detail.revision)
            if status == "started" and "ok" in got:
                blogger.apply_post(got["ok"])

    # ---- 글 검토 쓰기(셸의 `_show_posts_written`·`_show_posts_write_failed`) -------------------------------------------------------------
    def posts_write(self, starter, *args, **kwargs):
        status, got = run(starter, *args, **kwargs)
        if status != "started":
            return status
        posts = self.state.posts
        if "ok" in got:
            todo = posts.apply_write_ok(got["ok"])
            if todo.get("reload_list"):
                self.read_list()
        else:
            todo = posts.apply_write_failed(got.get("failed"))
            if todo.get("reload"):
                self.read_list()
                self.reload_detail()
        self.read_blogger_post()
        return status

    def import_post(self, title="가져온 글", body=None):
        posts = self.state.posts
        assert posts.open_import()
        status = self.posts_write(posts.start_import, title, body or post_fake.sample_text())
        self.project_id = posts.open_id
        if self.project_id is not None and self.project_id not in self.blogger_provider.posts:
            self.blogger_provider.add_post(title, project_id=self.project_id)
        self.read_reads()
        return status

    def review(self, platform=PAGES_KEY, raw=None):
        """`검토 시작`·`다시 검토` — Pages 는 값 대화를 거친 값(`raw`)으로, 네이버는 바로."""
        posts = self.state.posts
        if platform == PAGES_KEY:
            posts.open_pages()
        return self.posts_write(posts.start_review, platform, raw if raw is not None else (RAW_OK if platform == PAGES_KEY else None))

    def approve(self, similarity=False):
        posts = self.state.posts
        dialog = posts.similarity_dialog() if similarity else posts.approve_dialog()
        if dialog is None:
            return "refused"
        return self.posts_write(posts.start_approve, similarity=similarity)

    def revoke(self):
        return self.posts_write(self.state.posts.start_revoke)

    def copied(self, copied=True):
        return self.posts_write(self.state.posts.start_copied, copied)

    def record(self, url=NAVER_URL):
        posts = self.state.posts
        assert posts.open_record()
        return self.posts_write(posts.start_record, url)

    # ---- 글 고치기(셸의 `post_edit_open`·저장·취소) ---------------------------------------------------------------------------------------
    def edit_open(self, focus="body_start"):
        posts = self.state.posts
        status, got = run(posts.start_edit, focus)
        if status == "started" and "ok" in got:
            posts.apply_source(got["ok"])
        return status

    def edit_cancel(self):
        return self.state.posts.request_cancel_edit()

    def edit_save(self, title=None, body=None):
        posts = self.state.posts
        title = posts.edit_title if title is None else title
        body = posts.edit_body + " 한 줄을 더 붙였어요." if body is None else body
        posts.edit_text_changed(title, body)
        posts.edit_save_dialog()
        return self.posts_write(posts.start_edit_save, title, body)

    # ---- Pages 쓰기(셸의 `pages_actions` 와 같은 차례: 계획 읽기 → 확인창 → 쓰기 → 결과 받기 → 다시 읽기) ---------------------------------------
    def pages_write(self, starter, *args):
        status, got = run(starter, *args)
        if status != "started":
            return status
        pages = self.state.pages
        if "ok" in got:
            todo = pages.apply_write_ok(got["ok"])
        elif "failed" in got:
            todo = pages.apply_write_failed(got["failed"])
        else:
            todo = pages.apply_write_cancelled()
        if todo.get("reload_connection"):
            self.read_reads()
        if todo.get("reload_list") or todo.get("reload_detail") or todo.get("reload"):
            self.read_list()
            self.reload_detail()
        self.read_blogger_post()
        return status

    def pages_plan(self, purpose):
        pages, detail = self.state.pages, self.state.posts.detail
        status, got = run(pages.start_plan, detail, purpose)
        if status == "started":
            if "ok" in got:
                pages.apply_plan(got["ok"])
            elif "failed" in got:
                todo = pages.apply_plan_failed(got["failed"])
                if todo.get("reload"):
                    self.read_list()
                    self.reload_detail()
        return status

    def pages_publish(self):
        pages, posts = self.state.pages, self.state.posts
        status = self.pages_plan("publish")
        if status != "started":
            return status
        dialog = pages.publish_dialog(posts.detail, posts.data.rows if posts.data is not None else ())
        if dialog is None:
            return "refused"
        return self.pages_write(pages.start_publish, posts.detail)

    def pages_merge_check(self):
        return self.pages_write(self.state.pages.start_merge_check, self.state.posts.detail)

    def pages_details(self):
        return self.pages_plan("details")

    def pages_abandon(self):
        pages, detail = self.state.pages, self.state.posts.detail
        if pages.abandon_dialog(detail) is None:
            return "refused"
        return self.pages_write(pages.start_abandon, detail)

    def pages_deploy(self):
        return self.pages_write(self.state.pages.start_deploy, self.state.posts.detail)

    def pages_legacy(self):
        pages, detail = self.state.pages, self.state.posts.detail
        if pages.legacy_dialog(detail) is None:
            return "refused"
        return self.pages_write(pages.start_legacy, detail)

    # ---- Blogger 쓰기(셸의 `blogger_actions`) -----------------------------------------------------------------------------------------
    def blogger_write(self, starter, *args, **kwargs):
        status, got = run(starter, *args, **kwargs)
        if status != "started":
            return status
        blogger = self.state.blogger
        if "ok" in got:
            actions = blogger.apply_write_ok(got["ok"])
        elif "failed" in got:
            actions = blogger.apply_write_failed(got["failed"])
        else:
            actions = blogger.apply_write_cancelled()
        if actions.get("reload_state"):
            self.read_reads()
        if actions.get("reload_post"):
            blogger.reload_post_wanted()
            self.read_blogger_post()
        return status

    def bg_slot(self, slot):
        return self.state.blogger.select_slot(slot)

    def bg_review(self, labels=""):
        return self.blogger_write(self.state.blogger.start_review, labels)

    def bg_approve(self):
        blogger = self.state.blogger
        if blogger.approve_dialog() is None:
            return "refused"
        return self.blogger_write(blogger.start_approve)

    def bg_revoke(self):
        return self.blogger_write(self.state.blogger.start_revoke)

    def bg_save(self):
        blogger = self.state.blogger
        if blogger.save_dialog() is None:
            return "refused"
        return self.blogger_write(blogger.start_save)

    # ---- 화면이 그릴 값 ---------------------------------------------------------------------------------------------------------------
    def see(self):
        """화면이 지금 그릴 값 — 고정 줄·윗 알림(`AppState.posts_view`)과, 글 상세 아래의 Pages 구역(Pages 칩일 때만)·Blogger 카드(글을 고치는 중에는 둘 다 없다)."""
        state = self.state
        view = state.posts_view()
        detail, area, card = state.posts.detail, None, None
        if view["mode"] == "detail" and detail is not None and view["detail"]["state"] == "normal" and not state.posts.edit_mode:
            rows = state.posts.data.rows if state.posts.data is not None else ()
            if view["detail"]["review"]["panel"]["platform"] == PAGES_KEY:
                area = state.pages.area_view(detail, rows)
            card = state.blogger.post_card_view(detail.project_id, detail.revision)
        return Seen(view, area, card, detail)

    def world(self):
        return self.state.flow.world()


# ---- 화면에 한꺼번에 보이는 글 -------------------------------------------------------------------------------------------------------
def shown_texts(seen):
    """화면의 `(자리, 글)` — 상태를 말할 수 있는 글(윗 알림·고정 줄·검토 카드의 고정 안내·Pages 구역 글·Blogger 카드 글)."""
    out, view = [], seen.view
    if view["notice"]:
        out.append(("top", view["notice"]["text"]))
    flow = view["flow"]
    if flow and flow["mode"] == "full":
        out.append(("bar", flow["next"]))
    detail = view["detail"]
    if detail and detail["state"] == "normal" and detail["editor"] is None:                 # 글을 고치는 동안 검토 카드는 칩과 안내만 그린다(`post_parts.review_card` 의 `editing` 갈래) — 고정 안내·결과는 없다
        panel = detail["review"]["panel"]
        out += [("card.after", panel["after"]), ("card.note", panel["review"]["note"])]
        if panel["result"]:
            out.append(("card.result", panel["result"]["text"]))
    area = seen.area
    if area:
        out += [("area.lines", text) for text in area["lines"]] + [("area.notes", text) for text in area["notes"]]
        if area["notice"]:
            out.append(("area.notice", area["notice"]["text"]))
        out.append(("area.working", area["working"]))
        if area["result"]:
            out.append(("area.result", area["result"]["text"]))
        if area["deploy"]:
            out.append(("area.deploy", area["deploy"]["text"]))
    card = seen.card
    if card and card["state"] == "normal":
        panel = card["panel"]
        out += [("bg.info", panel["info"]), ("bg.save_off", panel["save_off"]), ("bg.stale", panel["stale"]), ("bg.working", panel["working"])]
        if card["notice"]:
            out.append(("bg.notice", card["notice"]["text"]))
    return [(place, text) for place, text in out if text]


def channels(seen):
    """화면에 있는 채널들의 `(가족, 상태)` — 고른 칩의 것·Pages 변형의 것·보이는 Blogger 칸의 것."""
    view, found = seen.view, {}
    detail = view["detail"]
    if not detail or detail["state"] != "normal":
        return found
    panel = detail["review"]["panel"]
    found["selected"] = (fr.family_of(panel["platform"]), panel["status"])
    found["pages"] = (st.PAGES, pr.status_of(seen.detail))                                  # Pages 칩이 아니어도 윗 알림은 Pages 쪽 알림일 수 있다
    if seen.card is not None and seen.card["state"] == "normal":
        found["blogger"] = (st.BLOGGER, seen.card["panel"]["status"])
    return found


def contradictions(seen, opened):
    """표의 글(`claim_key` 가 있는 글) 가운데 **자기 채널의 지금 상태·월드에서 참이 아닌 것** 목록 `[(자리, 열쇠)]` — 비어 있어야 한다. 윗 알림은 어느 채널의 것이든 되므로 하나라도 참이면 된다."""
    flow, found, bad = seen.view["flow"], channels(seen), []
    own = {"card.after": ["selected"], "card.note": ["selected"], "card.result": ["selected"], "area.lines": ["pages"], "area.notes": ["pages"], "area.notice": ["pages"], "area.working": ["pages"],
           "area.result": ["pages"], "area.deploy": ["pages"], "bg.info": ["blogger"], "bg.save_off": ["blogger"], "bg.stale": ["blogger"], "bg.working": ["blogger"], "bg.notice": ["blogger"],
           "top": ["selected", "pages", "blogger"]}
    for place, text in shown_texts(seen):
        key = fr.claim_key(text)
        if key is None:
            continue
        options = [(flow["family"], flow["status"])] if place == "bar" else [found[name] for name in own[place] if found.get(name)]
        if not any(fr.claim_ok(text, family, status, opened) for family, status in options):
            bad.append((place, key))
    return bad


# ---- 화면에 보이는 단추·글이 부르는 이름 ------------------------------------------------------------------------------------------------
def _put(found, vm):
    """단추 값 하나(`text`·`enabled`·`visible`)를 모은다 — 같은 글의 단추가 둘이면 켜진 쪽."""
    if isinstance(vm, dict) and vm.get("visible", True) and vm.get("text"):
        found[vm["text"]] = found.get(vm["text"], False) or bool(vm.get("enabled", True))


def visible_buttons(seen):
    """화면에 그려지는 단추의 `{글: 켜짐}` — 제목 줄(글 고치기·복제)·검토 카드·막힘 줄 아래 `이 글 고치기`·복사 패키지 카드·Pages 구역·Blogger 카드. 글을 고치는 중이면 카드는 칩과 안내만 남는다."""
    found, detail = {}, seen.view["detail"]
    if not detail or detail["state"] != "normal" or detail["editor"] is not None:
        return found
    _put(found, detail["edit_row"]["edit"])
    _put(found, detail["edit_row"]["copy"])
    panel = detail["review"]["panel"]
    for name in ("review", "approve", "revoke", "approve_similarity"):
        _put(found, panel[name])
    for section in (panel["result"]["sections"] if panel["result"] else ()):
        _put(found, section.get("fix"))
    package = panel["package"]
    if package:
        for item in package.get("copies", ()):
            _put(found, item)
        for name in ("copied", "uncopy", "record", "reread", "copy_url"):
            _put(found, package.get(name))
    area = seen.area
    if area:
        for item in area["buttons"]:
            _put(found, item)
        for part in (area.get("result"), area.get("details"), area.get("published")):
            if part:
                _put(found, part.get("copy"))
        if area.get("deploy"):
            _put(found, area["deploy"]["stop"])
    card = seen.card
    if card and card["state"] == "normal":
        for name in ("review", "approve", "revoke", "save"):
            _put(found, card["panel"][name])
    return found


QUOTED = re.compile(r"'([^']{1,40})'|‘([^’]{1,40})’")


def quoted_names(text):
    """글에서 따옴표('…' 또는 ‘…’)로 부른 이름들."""
    return [plain or curly for plain, curly in QUOTED.findall(text)]


def exemptions(seen):
    """따옴표로 부르지만 **지금 화면에 그려지는 단추가 아닌 까닭이 글에 적혀 있는** 이름 `{(자리, 이름)}` — 아래 넷뿐이다(늘리려면 까닭을 적는다)."""
    flow, panel, out = seen.view["flow"], None, set()
    detail = seen.view["detail"]
    if detail and detail["state"] == "normal":
        panel = detail["review"]["panel"]
    step = flow["step"] if flow else None
    if step == "limit":                                                           # '병합을 기다리는 글이 이미 3개예요 … ‘병합하지 않기로 했어요’ 로 정리' — 이 글이 아니라 기다리는 다른 글들의 단추를 부른다
        out |= {(place, T["pg_btn_abandon"]) for place in ("bar", "area.lines", "area.notes")}
    if step == "bg_save_check":                                                   # '먼저 설정의 Blogger 카드에서 ‘연결 확인’' — 설정 화면의 단추
        out.add(("bar", T["bg_check"]))
    if step in ("legacy", "legacy_off"):                                          # '기록만 되돌린 뒤 ‘다시 검토’ 로 …' — 정리가 끝난 뒤에 생기는 단추를 미리 부른다
        out |= {("area.lines", T["post_review_again"]), ("area.notes", T["post_review_again"])}
    if panel and panel["profile_missing"]:                                        # 네이버 블로그가 등록되지 않아 검토 단추가 꺼져 있다 — 같은 카드의 한 줄이 그 까닭을 적고, 고정 줄도 '먼저 등록' 을 말한다
        out |= {(place, T[key]) for place in ("card.after", "card.result") for key in ("post_review_start", "post_review_again")}
    return out


def dead_references(seen, exempt=None):
    """상태를 말하는 글이 따옴표로 부른 이름이 **화면에 그려지는 단추도 카드 제목도 아니거나, 꺼진 단추**인 것 `[(자리, 이름, 까닭)]`(비어 있어야 한다). 다른 일이 도는 중이면 꺼진 단추도 허용한다. `exempt` 는 `{(자리, 이름)}`(기본 `exemptions(seen)`)."""
    exempt = exemptions(seen) if exempt is None else exempt
    buttons = visible_buttons(seen)
    titles = {T[key] for key in ("pg_area_title", "bg_post_title", "bg_post_head", "post_review_title", "post_pkg_title", "post_preview_title")}
    busy = bool(seen.view["flow"] and seen.view["flow"].get("busy"))
    bad = []
    for place, text in shown_texts(seen):
        for name in quoted_names(text):
            if (place, name) in exempt or name in titles:
                continue
            if name not in buttons:
                bad.append((place, name, "화면에 없다"))
            elif not buttons[name] and not busy:
                bad.append((place, name, "꺼져 있다"))
    return bad


# ---- 모든 칸의 장면(상태 × 검토 결과 × 연결) ----------------------------------------------------------------------------------------------
Flags = namedtuple("Flags", "push site draft login")
Scenario = namedtuple("Scenario", "name chip family build expect walker")


def flags_of(names):
    """월드(스위치 이름들) → 진행 안내가 보는 열림 — `ui/core/open_state.py` 의 설명서(올리기=외부 쓰기∧가지 올리기 …)를 손으로 옮긴 것."""
    names = set(names)
    external = "EXTERNAL_WRITE" in names
    login = "NET_BLOGGER_OAUTH" in names
    return Flags(external and "PAGES_BRANCH_PUSH" in names, external and "NET_PAGES_SITE" in names, external and login and "NET_BLOGGER_DRAFT" in names, login)


def _pages_gate(status_step, off, gate, connected, limit=False):
    """Pages 의 올리기·병합 확인·공개 확인 칸 — 문이 닫혀 있으면 꺼짐 갈래, 열려 있으면 연결이 없을 때 `connect`, 있으면 단추 갈래(올리기는 가득이면 `limit`)."""
    return off if not gate else "connect" if not connected else "limit" if limit else status_step


def scenarios():
    """상태 기계의 모든 칸 + 검토 결과의 모습(없음·읽음·막힘·낡음·유사도)·연결의 모습(안 됨·읽는 중)·가득·네이버 프로필 없음·복사 패키지 없음·Blogger 의 검토 중 모습(요약 없음·낡음·막힘)·초안 저장의 연결 —
    각 장면은 `(이름, 칩, 가족, 만드는 함수, 월드에서 기대 갈래를 알려 주는 함수, Walker 값)` 이다. 기대 갈래는 `docs/UI_POST_FLOW.md` 의 설명과 손으로 적은 판정이다(`step_for` 를 부르지 않는다)."""
    out = []

    def add(name, chip, family, build, expect, **walker):
        out.append(Scenario(name, chip, family, build, expect, walker))

    def pages_put(status, others=()):
        def build(w):
            project_id = w.add_post()
            w.put(PAGES_KEY, status, project_id)
            for index, other in enumerate(others):
                w.put(PAGES_KEY, other, w.add_post(f"다른 글 {index}"))
            w.open(project_id)
        return build

    def reviewed(platform, raw, body=None, tweak=None, second=None):
        def build(w):
            project_id = w.add_post(body=body)
            w.open(project_id, platform=platform)
            if second is not None:                                               # 다른 네이버 블로그를 먼저 검토해 둔다(두 글이 같으면 많이 비슷함)
                w.state.posts.select_platform(second)
                w.review(second)
                w.state.posts.select_platform(platform)
            w.review(platform, raw)
            if tweak is not None:
                tweak(w)
        return build

    def stale(w):
        posts = w.state.posts
        posts.review = dataclasses.replace(posts.review, revision=posts.review.revision + 5)

    claim = post_fake.sample_text() + " 이 방법으로 당뇨가 완치됩니다."
    # ---- Pages ----
    for status in (st.NOT_STARTED, st.DRAFT_GENERATED):
        add(f"pages {status}", PAGES_KEY, st.PAGES, pages_put(status), lambda f: "review_start")
    add("pages REVIEW_REQUIRED 결과 없음", PAGES_KEY, st.PAGES, pages_put(st.REVIEW_REQUIRED), lambda f: "review_lost")
    add("pages REVIEW_REQUIRED 읽음·통과", PAGES_KEY, st.PAGES, reviewed(PAGES_KEY, RAW_OK), lambda f: "approve")
    add("pages REVIEW_REQUIRED 읽음·막힘", PAGES_KEY, st.PAGES, reviewed(PAGES_KEY, RAW_BLOCK), lambda f: "blocked_fix")
    add("pages REVIEW_REQUIRED 읽음·낡음", PAGES_KEY, st.PAGES, reviewed(PAGES_KEY, RAW_OK, tweak=stale), lambda f: "review_stale")
    add("pages APPROVED 연결됨", PAGES_KEY, st.PAGES, pages_put(st.APPROVED), lambda f: _pages_gate("publish", "publish_off", f.push, True))
    add("pages APPROVED 연결 안 됨", PAGES_KEY, st.PAGES, pages_put(st.APPROVED), lambda f: _pages_gate("publish", "publish_off", f.push, False), connected=False)
    add("pages APPROVED 읽는 중", PAGES_KEY, st.PAGES, pages_put(st.APPROVED), lambda f: "reading" if f.push else "publish_off", read_pages=False)
    add("pages APPROVED 가득", PAGES_KEY, st.PAGES, pages_put(st.APPROVED, (st.MERGE_PENDING,) * 3), lambda f: _pages_gate("publish", "publish_off", f.push, True, limit=True))
    add("pages COMMITTED", PAGES_KEY, st.PAGES, pages_put(st.COMMITTED), lambda f: "legacy" if f.push else "legacy_off")
    add("pages MERGE_PENDING 연결됨", PAGES_KEY, st.PAGES, pages_put(st.MERGE_PENDING), lambda f: _pages_gate("merge", "merge_off", f.push, True))
    add("pages MERGE_PENDING 연결 안 됨", PAGES_KEY, st.PAGES, pages_put(st.MERGE_PENDING), lambda f: _pages_gate("merge", "merge_off", f.push, False), connected=False)
    def pushed(connected):
        """공개 확인 칸 — 연결 정보는 '올리기' 문이 열려야 읽는다(`PagesController.start_load`). 공개 확인 문만 열린 월드에서는 연결 정보를 읽지 못해 '읽는 중' 에 머문다(구역도 같은 모습 — 이전부터)."""
        return lambda f: "reading" if f.site and not f.push else _pages_gate("deploy", "deploy_off", f.site, connected)

    add("pages PUSHED 연결됨", PAGES_KEY, st.PAGES, pages_put(st.PUSHED), pushed(True))
    add("pages PUSHED 연결 안 됨", PAGES_KEY, st.PAGES, pages_put(st.PUSHED), pushed(False), connected=False)
    add("pages PUBLISHED", PAGES_KEY, st.PAGES, pages_put(st.PUBLISHED), lambda f: "published")
    add("pages PUBLISH_FAILED", PAGES_KEY, st.PAGES, pages_put(st.PUBLISH_FAILED), lambda f: "failed")
    # ---- 네이버 ----
    def naver_put(status):
        def build(w):
            project_id = w.add_post()
            w.put(NAVER_A, status, project_id)
            w.open(project_id, platform=NAVER_A)
        return build

    for status in (st.NOT_STARTED, st.DRAFT_GENERATED):
        add(f"naver {status}", NAVER_A, st.NAVER, naver_put(status), lambda f: "review_start")
        add(f"naver {status} 프로필 없음", NAVER_A, st.NAVER, naver_put(status), lambda f: "profile", profiles=())
    add("naver REVIEW_REQUIRED 결과 없음", NAVER_A, st.NAVER, naver_put(st.REVIEW_REQUIRED), lambda f: "review_lost")
    add("naver REVIEW_REQUIRED 결과 없음·프로필 없음", NAVER_A, st.NAVER, naver_put(st.REVIEW_REQUIRED), lambda f: "profile", profiles=())
    add("naver REVIEW_REQUIRED 읽음·통과", NAVER_A, st.NAVER, reviewed(NAVER_A, None), lambda f: "approve")
    add("naver REVIEW_REQUIRED 읽음·막힘", NAVER_A, st.NAVER, reviewed(NAVER_A, None, body=claim), lambda f: "blocked_fix")
    add("naver REVIEW_REQUIRED 읽음·낡음", NAVER_A, st.NAVER, reviewed(NAVER_A, None, tweak=stale), lambda f: "review_stale")
    add("naver REVIEW_REQUIRED 읽음·유사도", NAVER_A, st.NAVER, reviewed(NAVER_A, None, second=NAVER_B), lambda f: "similarity")
    def blocked_locked(w):                                                                  # 이미 올라간 글이라 고칠 수 없는데 다른 플랫폼의 검토가 막힌 모습 — 막힘 줄 아래 '이 글 고치기' 가 없다
        project_id = w.add_post(body=claim)
        w.put(PAGES_KEY, st.MERGE_PENDING, project_id)
        w.open(project_id, platform=NAVER_A)
        w.review(NAVER_A)

    add("naver REVIEW_REQUIRED 읽음·막힘·고칠 수 없음", NAVER_A, st.NAVER, blocked_locked, lambda f: "blocked")

    def package_missing(status):
        def build(w):
            naver_put(status)(w)
            posts = w.state.posts
            posts.detail = dataclasses.replace(posts.detail, packages=())                    # 복사용 패키지를 읽지 못한 모습
        return build

    add("naver READY_TO_COPY", NAVER_A, st.NAVER, naver_put(st.READY_TO_COPY), lambda f: "copy")
    add("naver COPY_COMPLETED", NAVER_A, st.NAVER, naver_put(st.COPY_COMPLETED), lambda f: "record")
    add("naver READY_TO_COPY 패키지 없음", NAVER_A, st.NAVER, package_missing(st.READY_TO_COPY), lambda f: "copy_missing")
    add("naver COPY_COMPLETED 패키지 없음", NAVER_A, st.NAVER, package_missing(st.COPY_COMPLETED), lambda f: "copy_missing")
    add("naver PUBLISHED_MANUAL", NAVER_A, st.NAVER, naver_put(st.PUBLISHED_MANUAL), lambda f: "naver_done")
    add("naver PUBLISH_FAILED", NAVER_A, st.NAVER, naver_put(st.PUBLISH_FAILED), lambda f: "failed")
    add("naver PUBLISH_FAILED 프로필 없음", NAVER_A, st.NAVER, naver_put(st.PUBLISH_FAILED), lambda f: "profile", profiles=())
    # ---- Blogger(고정 줄이 Blogger 칸을 따라간다 — 로그인 문이 닫힌 월드에서는 카드가 없어 고른 칩을 따라간다) ----
    def blogger_put(status, *, summary=True, health="general", bump=False):
        def build(w):
            project_id = w.add_post(health=health)
            w.blogger_provider.set_slot_status(project_id, BLOG_EN, status, summary=summary)
            if not summary:                                                       # 검토한 글자 수 요약은 없고 '이 글의 이 판을 검토했다' 는 기록만 있는 모습(앱을 다시 연 뒤)
                w.blogger_provider.posts[project_id]["slots"][BLOG_EN]["rendered_revision"] = w.blogger_provider.posts[project_id]["revision"]
            if bump:
                w.blogger_provider.posts[project_id]["revision"] += 1
            w.open(project_id)
            w.bg_slot(BLOG_EN)
        return build

    def blogger(expect_when_card, pages_fallback="review_start"):
        return lambda f: expect_when_card(f) if f.login else pages_fallback

    for status in (st.NOT_STARTED, st.DRAFT_GENERATED):
        add(f"blogger {status}", PAGES_KEY, st.BLOGGER, blogger_put(status), blogger(lambda f: "bg_review"))
    add("blogger REVIEW_REQUIRED 읽음·통과", PAGES_KEY, st.BLOGGER, blogger_put(st.REVIEW_REQUIRED), blogger(lambda f: "bg_approve"))
    add("blogger REVIEW_REQUIRED 요약 없음", PAGES_KEY, st.BLOGGER, blogger_put(st.REVIEW_REQUIRED, summary=False), blogger(lambda f: "bg_lost"))
    add("blogger REVIEW_REQUIRED 낡음", PAGES_KEY, st.BLOGGER, blogger_put(st.REVIEW_REQUIRED, bump=True), blogger(lambda f: "bg_stale"))
    add("blogger REVIEW_REQUIRED 막힘", PAGES_KEY, st.BLOGGER, blogger_put(st.REVIEW_REQUIRED, health="stop"), blogger(lambda f: "bg_blocked"))
    add("blogger APPROVED 연결됨", PAGES_KEY, st.BLOGGER, blogger_put(st.APPROVED), blogger(lambda f: "bg_save" if f.draft else "bg_save_off"))
    add("blogger APPROVED 연결 확인 필요", PAGES_KEY, st.BLOGGER, blogger_put(st.APPROVED), blogger(lambda f: "bg_save_check" if f.draft else "bg_save_off"), signed_in=False)
    add("blogger DRAFT_SAVED", PAGES_KEY, st.BLOGGER, blogger_put(st.DRAFT_SAVED), blogger(lambda f: "bg_saved"))
    add("blogger PUBLISHED_MANUAL", PAGES_KEY, st.BLOGGER, blogger_put(st.PUBLISHED_MANUAL), blogger(lambda f: "bg_done"))
    add("blogger PUBLISH_FAILED", PAGES_KEY, st.BLOGGER, blogger_put(st.PUBLISH_FAILED), blogger(lambda f: "bg_failed"))
    return out


# ---- 무작위 걸음(퍼즈) ------------------------------------------------------------------------------------------------------------------
PAGES_TARGETS = (st.NOT_STARTED, st.REVIEW_REQUIRED, st.APPROVED, st.COMMITTED, st.MERGE_PENDING, st.PUSHED, st.PUBLISHED, st.PUBLISH_FAILED)
NAVER_TARGETS = (st.NOT_STARTED, st.REVIEW_REQUIRED, st.READY_TO_COPY, st.COPY_COMPLETED, st.PUBLISHED_MANUAL, st.PUBLISH_FAILED)
BLOGGER_TARGETS = (st.NOT_STARTED, st.REVIEW_REQUIRED, st.APPROVED, st.DRAFT_SAVED, st.PUBLISHED_MANUAL, st.PUBLISH_FAILED)
CHIPS = (PAGES_KEY, NAVER_A, NAVER_B)
WORLD_NAMES = tuple(WORLDS)


def random_walk(game, steps):
    """운영자가 누를 수 있는 단추를 무작위로 누른 한 판 — 씨앗은 `1000 + game`(같은 판은 늘 같은 걸음), 월드는 판 번호로 `WORLDS` 여섯을 돌아가며 쓴다(연결 안 됨·Blogger 로그인 안 됨도 판 번호로 섞는다).
    글 둘을 여러 상태로 만들어 두고 칩·검토·승인·복사·발행 주소·글 고치기·Pages 쓰기(가끔 '이미 병합됨'·실패를 끼운다)·Blogger 쓰기·다시 읽기·글 닫고 열기를 고른다. **매 걸음 뒤** 화면을 보고
    `(죽은 지시어 목록, 모순 목록)` 을 돌려준다 — 칸은 `(걸음 번호, 걸음 이름, 내용)`. 둘 다 비어 있어야 한다(윗 알림은 지금 화면에 없는 단추를 부르지 않고 줄·카드·구역과 반대 말을 하지 않는다)."""
    rng = random.Random(1000 + game)
    dead, contra = [], []
    with world(*WORLDS[WORLD_NAMES[game % len(WORLD_NAMES)]]):
        w = Walker(connected=game % 5 != 3, signed_in=game % 7 != 4)
        first, second = w.add_post("글 A", health=rng.choice(("general", "stop"))), w.add_post("글 B")
        for post in (first, second):
            if rng.random() < 0.6:
                w.put(PAGES_KEY, rng.choice(PAGES_TARGETS), post)
            if rng.random() < 0.6:
                w.put(NAVER_A, rng.choice(NAVER_TARGETS), post)
            if rng.random() < 0.4:
                w.put(BLOG_EN, rng.choice(BLOGGER_TARGETS), post)
        w.open(first, platform=rng.choice(CHIPS))
        posts = w.state.posts

        def pages_luck(method):
            if rng.random() < 0.3:
                w.pages_provider.merged.add(w.project_id)                       # 병합 확인이 '합쳐짐' 으로 끝나는 갈래도 만든다
            if rng.random() < 0.2:
                w.pages_provider.fail[method] = PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")

        def record():
            return w.posts_write(posts.start_record, NAVER_URL) if posts.open_record() else "refused"

        def other_post():
            other = second if w.project_id == first else first
            if posts.close_post() is not None or posts.open_id is None:
                w.open(other)

        table = [
            ("칩", lambda: posts.select_platform(rng.choice(CHIPS))),
            ("칩", lambda: posts.select_platform(rng.choice(CHIPS))),
            ("검토", lambda: w.review(rng.choice(CHIPS), RAW_BLOCK if rng.random() < 0.3 else RAW_OK)),
            ("승인", lambda: w.approve(similarity=rng.random() < 0.2)),
            ("승인 취소", w.revoke),
            ("복사함", lambda: w.copied(rng.random() < 0.7)),
            ("발행 주소", record),
            ("글 고치기", w.edit_open),
            ("고치기 저장", lambda: w.edit_save() if posts.edit_mode == "editing" else "skipped"),
            ("고치기 취소", w.edit_cancel),
            ("Pages 올리기", lambda: (pages_luck("publish"), w.pages_publish())[1]),
            ("병합 확인", lambda: (pages_luck("merge_check"), w.pages_merge_check())[1]),
            ("병합 확인", lambda: (pages_luck("merge_check"), w.pages_merge_check())[1]),
            ("공개 확인", lambda: (pages_luck("check_deploy"), w.pages_deploy())[1]),
            ("병합 포기", lambda: (pages_luck("abandon"), w.pages_abandon())[1]),
            ("옛 기록 되돌리기", w.pages_legacy),
            ("Blogger 칸", lambda: w.bg_slot(rng.choice((BLOG_EN, BLOG_KO)))),
            ("Blogger 검토", w.bg_review),
            ("Blogger 승인", w.bg_approve),
            ("Blogger 승인 취소", w.bg_revoke),
            ("Blogger 저장", w.bg_save),
            ("다시 읽기", w.reload_detail),
            ("글 닫고 다시 열기", lambda: (posts.close_post(), w.open() if posts.open_id is None else None)[1]),
            ("다른 글 열기", other_post),
        ]
        for number in range(steps):
            name, act = rng.choice(table)
            if posts.detail is None or posts.open_id is None:
                name, act = "글 열기", w.open
            try:
                act()
            finally:
                for method in ("publish", "merge_check", "check_deploy", "abandon"):
                    w.pages_provider.fail.pop(method, None)
            seen = w.see()
            dead += [(number, name, f"{place}:{quoted}:{why}") for place, quoted, why in dead_references(seen)]
            contra += [(number, name, f"{place}:{key}") for place, key in contradictions(seen, w.world())]
    return dead, contra


__all__ = ["BLOG_EN", "BLOG_KO", "Flags", "LinkedPages", "NAVER_A", "NAVER_B", "NAVER_URL", "OPEN_WORLD", "PAGES_KEY", "RAW_BLOCK", "RAW_OK", "Scenario", "Seen", "WORLDS", "Walker", "begin", "channels", "contradictions",
           "dead_references", "exemptions", "flags_of", "held", "quoted_names", "random_walk", "reach", "run", "scenarios", "shown_texts", "visible_buttons", "world"]
