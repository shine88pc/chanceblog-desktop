"""글 검토 화면의 가짜 공급자 — `--sample`·시험·사진이 쓴다. **메모리에서만** 일한다: 파일·보관소·서비스를 부르지 않으므로 가져오기·검토·승인을 해도 이 PC 에 아무것도 남지 않는다. 글·이름은 모두 지어낸 예시다.

글의 상태 규칙은 서비스와 같은 `ContentProject`(`content/model.py` — 순수 자료)가 심판이다(승인은 현재 판의 렌더링에만, 고치면 풀림). 검사 결과의 비밀 모양·건강 효과 단정은 실제 어댑터와 **같은 함수**(`post_rules`)를 쓴다.
발행 전 검사(관문)만은 서비스의 `service/gate.py` 를 가져올 수 없어(화면 층은 서비스를 모른다) 작은 흉내다: 본문 분량·HTML 태그·이 PC 의 폴더 경로 세 가지만 본다. 시험이 이 흉내가 실제 서비스와 같은 코드를 내는지 견준다.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone

from ...content import status as st
from ...content.model import ContentProject
from ...errors import AppError
from ...render.markdown import html_to_markdown
from . import post_rules as rules
from .jobs import JobCancelled
from .post_history import BEFORE_REVIEWED, HistoryData, HistoryEntry, LogEntry, WorkLogData
from .posts import (KINDS, NAVER_PLATFORMS, PAGES, PLATFORMS, BodyMeasure, EditResult, NaverPackageInfo, PlatformStatus, PostDetail, PostFailure, PostOutcome, PostRow, PostSource, PostsData, PostsProvider, ReviewReport,
                    SimilarityInfo)
from .text import T

SCENARIOS = ("normal", "empty", "error", "many", "partial", "offline")
BASE = datetime(2026, 11, 2, 1, 30, 12, tzinfo=timezone.utc)         # 예시의 '처음 시각' — 쓰기마다 1초씩 늦어진다(시계를 읽지 않는다)
LENGTH_MIN = {"ko": 1000, "en": 1500}                               # 서비스 관문의 본문 분량 기준(시험이 같은지 견준다)
MEASURE_LIMIT = 100_000                                             # 고친 글의 글자 수 한도 — 서비스의 붙여 넣은 글 한도(`own_posts.MAX_TEXT_CHARS`)와 같다(시험이 견준다)
OTHER_KEYS = ("blogger_en", "blogger_ko")                           # 이 화면의 칩 셋 밖의 플랫폼 — 글 고치기가 '밖으로 나간 글인가' 를 볼 때 함께 본다
SENTENCE = "에너지 절약은 작은 습관에서 시작되며 매일 조금씩 실천하면 생활비와 환경 모두에 도움이 됩니다. "
_HTML = re.compile(r"<(/?[A-Za-z][A-Za-z0-9-]{0,40})(?=[\s/>])[^<>]{0,2000}>|<[!?]")
_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]+(?:Users|Documents and Settings)[\\/]", re.IGNORECASE)
_SOURCES_HEADING = re.compile(r"(?im)^##\s*(?:출처|참고 자료|sources)\s*$")                    # 아래 네 줄은 서비스 관문의 '읽는 글자' 계산(`service/gate.py` 의 `readable_chars`)을 흉내 낸 것이다 — 시험이 여러 글로 같은 값을 내는지 견준다
_IMAGE = re.compile(r"!\[[^\]\[]{0,2000}\]\([^)\n]{0,300}\)")
_LINK = re.compile(r"\[([^\]\[]{1,2000})\]\([^)\n]{0,300}\)")
_TAG_OR_MARK = re.compile(r"<[^<>]{1,2000}>|[`*_>#|\x7e]")
EXAMPLE_HISTORY = (HistoryEntry("exh00001", "예시 — 겨울 난방비 줄이는 방법", "naver_a", st.PUBLISHED_MANUAL, 2, "2026-10-21T01:00:00Z", "https://blog.naver.com/exampleid/100000000001", "2026-10-21T03:20:00Z"),
                   HistoryEntry("exh00002", "예시 — 장바구니 물가 살펴보기", "naver_b", st.READY_TO_COPY, 1, "2026-11-10T06:40:00Z"),
                   HistoryEntry("exh00003", "예시 — 에너지 절약 습관", "github_pages", st.APPROVED, 3, "2026-11-12T09:15:00Z"))       # 발행 기록 화면의 예시 줄 — 글 검토의 예시 글과 이어져 있지 않다(예시 화면에서 화면이 비어 보이지 않게)
EXAMPLE_LOG = (LogEntry("2026-11-20T04:12:30Z", "slot", "KeyError", ("example_view.py:120", "example_shell.py:45")), LogEntry("2026-11-21T10:03:01Z", "thread", "ValueError", ("example_job.py:88",)),
               LogEntry("2026-11-22T23:59:59Z", "qt", "QtCriticalMsg", ("qt.qpa.example", "example.cpp:7")))                      # 작업 로그 카드의 예시 줄(가짜 이름뿐)


def sample_text(chars=1500):
    """분량 기준을 넘는 예시 본문(소제목·문단·목록 포함)."""
    paragraphs = ["## 작은 습관부터", (SENTENCE * (chars // len(SENTENCE) + 1)).strip(), "- 쓰지 않는 전등 끄기\n- 대기 전력 줄이기", "### 마무리", SENTENCE.strip()]
    return "\n\n".join(paragraphs)


def fake_readable_chars(markdown):
    """서비스 관문이 세는 '읽는 글자' 의 흉내 — 출처 목록 앞의 글에서 이미지·링크 표시·태그·서식 기호를 걷고 눈에 안 보이는 글자와 공백을 뺀 글자 수. 가짜 관문과 분량 줄(`measure_body`)이 같은 이 함수를 쓴다."""
    story = _SOURCES_HEADING.split(markdown, maxsplit=1)[0]
    readable = _IMAGE.sub(" ", story)
    readable = _LINK.sub(r"\1", readable)
    readable = _TAG_OR_MARK.sub(" ", readable)
    return len(re.sub(r"\s+", "", rules.without_invisible(readable)))


def fake_gates(markdown, lang):
    """서비스 관문의 흉내 — 본문 분량(`LEN_BODY`)·HTML 태그(`RAW_HTML`)·이 PC 의 폴더 경로(`LOCAL_PATH`) → (사유 줄들, 참고 줄들). 줄 모양은 서비스와 같은 `[코드] 설명` 이다."""
    reasons = []
    readable = fake_readable_chars(markdown)
    if readable < LENGTH_MIN.get(lang, 1000):
        reasons.append(f"[LEN_BODY] 본문 {readable}자 (최소 {LENGTH_MIN.get(lang, 1000)}자)")
    if _HTML.search(markdown):
        reasons.append("[RAW_HTML] 원고에 HTML 태그가 있다")
    if _PATH.search(markdown):
        reasons.append("[LOCAL_PATH] 글에 이 PC 의 폴더 경로가 들어 있다")
    return tuple(reasons), ()


def _pause(seconds, cancelled):
    end = time.monotonic() + seconds
    while seconds and time.monotonic() < end:
        if cancelled():
            raise JobCancelled()
        time.sleep(min(0.02, max(0.0, end - time.monotonic())))


def _stamp(tick):
    return (BASE + timedelta(seconds=tick)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _newest_first(rows):
    return sorted(rows, key=lambda row: (str(row.updated_at), row.project_id), reverse=True)


class FakePostsProvider(PostsProvider):
    """메모리에서만 일하는 가짜 공급자 — 가져오기·검토·승인·승인 취소도 메모리 안에서만 바뀐다. `fail` 은 이름(메서드)마다 그대로 던질 실패(시험), `profiles` 는 네이버 프로필이 있는 블로그들이다."""
    sample = True

    def __init__(self, scenario="normal", delay=0.0, *, profiles=NAVER_PLATFORMS, fail=None, history_examples=None, pages_categories=None):
        if scenario not in SCENARIOS:
            raise ValueError(scenario)
        self.scenario, self.delay, self.profiles, self.fail = scenario, delay, tuple(profiles), dict(fail or {})
        # Pages 분야 칩 예시(UXREG-D1-5) — 주지 않으면 보통 화면에서만 예시 분류 둘, 빈 묶음을 주면 칩 없는 모습이다
        self.pages_categories = ("예시 분류 1", "예시 분류 2") if pages_categories is None and scenario != "empty" else tuple(pages_categories or ())
        self.history_examples = scenario not in ("empty", "error") if history_examples is None else bool(history_examples)         # 발행 기록·작업 로그의 예시 줄을 더 보이나(글 검토의 예시 글과는 이어져 있지 않다)
        self.calls = []
        self.projects = {}
        self.tick = 0
        self.counter = 0
        self.stored = {}                                                   # (글 번호, 플랫폼) → 검토 때 저장한 렌더링 글(실제 서비스의 `rendered`)
        self._seed()

    # ---- 예시 만들기 ----
    def _next_stamp(self):
        self.tick += 1
        return _stamp(self.tick)

    def _new_id(self):
        self.counter += 1
        return f"exm{self.counter:05d}"

    def add_post(self, title, markdown, *, references=(), assets=()):
        """예시·시험이 글을 하나 더한다(검사 없이 — 키 모양이 든 글도 만들 수 있다). 글 번호를 돌려준다."""
        project = ContentProject.new(title, markdown, tuple(references), tuple(assets), project_id=self._new_id(), now=self._next_stamp())
        self.projects[project.project_id] = project
        return project.project_id

    def _seed(self):
        if self.scenario in ("empty", "error"):
            return
        count = 130 if self.scenario == "many" else 4
        for number in range(count):
            self.add_post(f"예시 글 {number + 1:03d}" if self.scenario == "many" else f"예시 글 {'가나다라'[number]}", sample_text() if number % 4 != 1 else "## 짧은 글\n\n아주 짧은 예시 글이에요.")
        if self.scenario != "many":
            ids = list(self.projects)
            self.projects[ids[0]].set_rendered(PAGES, "예시 글 파일", now=self._next_stamp())
            self.projects[ids[0]].transition(PAGES, st.REVIEW_REQUIRED, now=self._next_stamp())

    def edit(self, project_id, **changes):
        """바깥(명령줄·다른 창)에서 글이 고쳐진 것을 흉내 낸다 — 판이 오르고 승인·검토가 풀린다."""
        project = self.projects[project_id]
        return project.edit(now=self._next_stamp(), **changes)

    # ---- 읽기 ----
    def _enter(self, name, cancelled):
        self.calls.append(name)
        _pause(self.delay, cancelled)
        if name in self.fail:
            raise self.fail[name]

    def _rows(self):
        rows = [PostRow(project.project_id, project.title, project.revision, project.updated_at, tuple((key, project.variants[key].status) for key in PLATFORMS), "") for project in self.projects.values()]
        if self.scenario == "partial":
            rows.append(PostRow("exmbroken", "", 1, "2026-11-01T00:00:00Z", (), "STORE_CORRUPT"))
        return tuple(_newest_first(rows))

    def load_posts(self, progress, cancelled):
        self._enter("load_posts", cancelled)
        if self.scenario == "error":
            raise PostFailure(T["post_error_desc"], code="SAMPLE_POSTS_UNREADABLE", kind="corrupt")
        return PostsData(self._rows(), tuple(self.profiles), "ok", True, self.scenario == "offline",
                         pages_categories=self.pages_categories)

    def _package(self, project, platform):
        """복사 준비됨·복사함인 네이버 블로그의 복사용 패키지 — 실제 서비스(`naver_flow`)와 같은 모양(제목·본문·태그·전체 글)이고 **그 블로그의 것만** 담는다. 키 모양이 든 글이면 그 복사 열쇠가 `blocked` 에 든다."""
        title, body, tags = project.title, project.source_content, "#예시 #" + ("에이" if platform == NAVER_PLATFORMS[0] else "비")          # 블로그마다 태그가 달라 A 와 B 의 패키지가 섞이면 시험이 알아본다
        every = f"[제목]\n{title}\n\n[본문]\n{body}\n\n[태그]\n{tags}\n\n[발행 전 체크리스트]\n- [ ] 미리보기에서 제목과 본문을 처음부터 끝까지 읽습니다\n"
        blocked = tuple(kind for kind, text in (("title", title), ("body", body), ("tags", tags), ("all", every)) if rules.copy_blocked(text))
        return NaverPackageInfo(platform, title, body, tags, every, len("".join(body.split())), body.count("\n\n") + 1, len(project.assets), "", (), ("- [ ] 미리보기에서 제목과 본문을 처음부터 끝까지 읽습니다",), blocked, True)

    def _platforms(self, project):
        variants = project.variants
        return tuple(PlatformStatus(key, variants[key].status, variants[key].rendered_revision, bool(variants[key].rendered), variants[key].error_code or "", variants[key].published_url or "", variants[key].published_at or "")
                     for key in PLATFORMS)

    def _detail(self, project):
        variants = project.variants
        packages = tuple(self._package(project, key) for key in NAVER_PLATFORMS if variants[key].status in rules.COPYABLE)
        return PostDetail(project.project_id, project.title, project.revision, project.created_at, project.updated_at, self._platforms(project),
                          rules.build_preview(project.source_content, refs=len(project.references), assets=len(project.assets)), True, None, packages, tuple((key, variants[key].status) for key in OTHER_KEYS))

    def _project(self, project_id):
        project = self.projects.get(project_id)
        if project is None:
            raise PostFailure(T["post_fail_notfound"], code="CONTENT_NOT_FOUND", kind="notfound")
        return project

    def load_post(self, project_id, progress, cancelled):
        self._enter("load_post", cancelled)
        return self._detail(self._project(project_id))

    def read_import_file(self, path, progress, cancelled):
        """가짜 파일 읽기 — 파일을 열지 않는다. 이름이 `.bad` 로 끝나면 거절, `cp949` 가 들어 있으면 CP949 로 읽은 것처럼 알린다."""
        from .posts import ImportFile
        self._enter("read_import_file", cancelled)
        name = str(path)
        if name.endswith(".bad"):
            raise PostFailure(T["post_fail_file"].format(why="글 파일이 아닌 것 같아요"), code="CONTENT_INVALID", kind="file")
        text = sample_text()
        return PostOutcome("file", file=ImportFile(rules.title_of(name), text, len(text), "cp949" if "cp949" in name else "utf-8"))

    # ---- 쓰기 ----
    def import_post(self, request, progress, cancelled):
        self._enter("import_post", cancelled)
        if request.kind not in KINDS:
            raise PostFailure(T["post_fail_input_plain"], code="CONTENT_INVALID", kind="input")
        title, body = request.title.strip(), request.body
        if not title or not body.strip():
            raise PostFailure(T["post_fail_input"].format(field=T["post_im_title_label"] if not title else T["post_im_body_label"]), code="CONTENT_INVALID", kind="input")
        spots = rules.secret_spots(title, body)
        if spots:
            raise PostFailure(T["post_fail_secret"].format(where=f"{spots[0][0]} {spots[0][1]}번째 줄", kinds=spots[0][2]), code="SECRET_SHAPE_FOUND", kind="secret")
        markdown = html_to_markdown(body) if request.kind == "html" else body
        if not markdown.strip():
            raise PostFailure(T["post_fail_input"].format(field=T["post_im_body_label"]), code="CONTENT_INVALID", kind="input")
        if request.check_same and request.kind != "html":                          # 초안 화면에서 보낸 글만 — 실제 어댑터와 같은 규칙(제목·본문이 모두 같은 글이 있으면 새 글을 만들지 않는다, BRIDGE D-1070)
            same = self._same_post(title, body)
            if same is not None:
                return PostOutcome("same", same=same)
        project_id = self.add_post(title, markdown)
        return PostOutcome("imported", self._detail(self.projects[project_id]))

    def _same_post(self, title, body):
        """제목·본문이 모두 같은 글의 줄(가장 최근 것부터 — `_rows` 가 최근 순이다) 또는 None."""
        for row in self._rows():
            project = None if row.error else self.projects.get(row.project_id)
            if project is not None and rules.same_content(title, body, project.title, project.source_content):
                return row
        return None

    def _guard_platform(self, platform):
        if platform not in PLATFORMS:
            raise PostFailure(T["post_fail_input_plain"], code="CONTENT_INVALID", kind="input")
        if platform in NAVER_PLATFORMS and platform not in self.profiles:
            raise PostFailure(T["post_fail_profile"], code="NAVER_PROFILE_MISSING", kind="profile")

    def review_post(self, request, progress, cancelled):
        self._enter("review_post", cancelled)
        project, platform = self._project(request.project_id), request.platform
        self._guard_platform(platform)
        lang = request.pages.lang if platform == PAGES and request.pages is not None else "ko"
        if platform == PAGES and request.pages is None:
            raise PostFailure(T["post_fail_input_plain"], code="CONTENT_INVALID", kind="input")
        variant = project.variant(platform)
        try:
            now = self._next_stamp()
            if variant.status == st.COPY_COMPLETED:
                project.transition(platform, st.READY_TO_COPY, now=now)
            if variant.status in (st.APPROVED, st.READY_TO_COPY):
                project.transition(platform, st.REVIEW_REQUIRED, now=now)
            rendering = f"{platform}:{project.revision}:{project.source_content}"
            project.set_rendered(platform, rendering, now=now)
            project.transition(platform, st.REVIEW_REQUIRED, now=now)
        except AppError:
            raise PostFailure(T["post_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state") from None
        self.stored[(project.project_id, platform)] = lang
        reasons, warnings = fake_gates(project.source_content, lang) if platform == PAGES else ((), ())
        similarity = self._similarity(project, platform)
        summary = (T["post_summary_pages"].format(category=rules.shown(request.pages.category, 60), lang=T["post_lang_" + lang], kb=max(1, len(project.source_content.encode("utf-8")) // 1024)),) if platform == PAGES             else (T["post_summary_naver"].format(title=rules.shown(project.title, 60), chars=f"{len(project.source_content):,}", paragraphs=project.source_content.count(chr(10) * 2) + 1),)
        pages = request.pages if platform == PAGES else None
        report = ReviewReport(project.project_id, platform, project.revision, project.variants[platform].status, not reasons, rules.unique_codes(reasons), tuple(rules.shown(item, 400) for item in reasons),
                              warnings, summary, similarity, rules.health_of(project.title, project.source_content, rules.pages_health_extra(pages)),
                              rules.secret_spots(project.title, project.source_content, project.references, project.assets), True, pages)
        return PostOutcome("reviewed", self._detail(project), report)

    def _similarity(self, project, platform):
        """네이버 두 블로그에 같은 글이 있으면 '많이 비슷함'(흉내) — 서로 다른 글이면 충분히 다름. 다른 블로그의 검토가 없으면 None."""
        if platform not in NAVER_PLATFORMS:
            return None
        other = NAVER_PLATFORMS[1] if platform == NAVER_PLATFORMS[0] else NAVER_PLATFORMS[0]
        if not project.variants[other].rendered:
            return None
        same = project.variants[other].rendered.split(":", 2)[-1] == project.source_content
        return SimilarityInfo("high" if same else "ok", 1.0 if same else 0.1, ("제목·본문 유사도 100%",) if same else ())

    def approve_post(self, request, progress, cancelled):
        self._enter("approve_post", cancelled)
        project, platform = self._project(request.project_id), request.platform
        self._guard_platform(platform)
        if project.revision != request.revision:
            raise PostFailure(T["post_fail_stale"], code="STALE", kind="stale")
        variant = project.variant(platform)
        if variant.status != st.REVIEW_REQUIRED:
            raise PostFailure(T["post_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        if rules.text_blocks(project.title, project.source_content, project.references, project.assets, rules.pages_health_extra(request.pages) if platform == PAGES else ()):
            raise PostFailure(T["post_fail_blocked"], code="REVIEW_BLOCKED", kind="gate")
        lang = self.stored.get((project.project_id, platform), "ko")
        if platform == PAGES and fake_gates(project.source_content, lang)[0]:
            raise PostFailure(T["post_fail_gate"], code="CHECK_FAILED", kind="gate")
        similarity = self._similarity(project, platform)
        if similarity is not None and similarity.blocks and request.similarity_ack is not True:          # 알고도 승인(센 확인창을 거친 요청)만 유사도 막힘을 넘는다 — 서비스의 `similarity_approved` 와 같다
            raise PostFailure(T["post_fail_similarity"], code="NAVER_SIMILARITY_HIGH", kind="similarity")
        try:
            project.transition(platform, st.APPROVED if platform == PAGES else st.READY_TO_COPY, now=self._next_stamp())
        except AppError:
            raise PostFailure(T["post_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state") from None
        return PostOutcome("approved", self._detail(project))

    def revoke_post(self, request, progress, cancelled):
        self._enter("revoke_post", cancelled)
        project, platform = self._project(request.project_id), request.platform
        self._guard_platform(platform)
        try:
            project.transition(platform, st.REVIEW_REQUIRED, now=self._next_stamp())
        except AppError:
            raise PostFailure(T["post_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state") from None
        return PostOutcome("revoked", self._detail(project))

    # ---- 글 고치기(POSTEDIT, D-1060): 원고 읽기·분량 재기·고쳐 저장 ----
    def load_source(self, project_id, progress, cancelled):
        self._enter("load_source", cancelled)
        project = self._project(project_id)
        return PostSource(project.project_id, project.title, project.source_content, project.revision, True)

    def measure_body(self, markdown):
        """분량 줄의 순수 계산 — 서비스와 같은 값(시험이 견준다). 한도(`MEASURE_LIMIT`)보다 긴 글은 세지 않는다."""
        text = markdown if isinstance(markdown, str) else ""
        return BodyMeasure(None if len(text) > MEASURE_LIMIT else fake_readable_chars(text), tuple(LENGTH_MIN.items()), MEASURE_LIMIT)

    def edit_post(self, request, progress, cancelled):
        """글을 고쳐 저장한다 — 실제 어댑터(`ServicePostsProvider.edit_post`)와 같은 차례로 거절한다: 읽은 판이 달라졌으면(STALE) → 밖으로 나간 글이면(STATUS) → 받을 수 없는 글이면(입력) → 키·토큰 모양이면(SECRET).
        고치는 규칙은 `ContentProject.edit` 이 심판이다(판이 오르고 검토·승인한 플랫폼은 '글 만듦')."""
        self._enter("edit_post", cancelled)
        project = self._project(request.project_id)
        if project.revision != request.revision:
            raise PostFailure(T["post_fail_edit_stale"], code="STALE", kind="stale")
        light = PostDetail(project.project_id, project.title, project.revision, project.created_at, project.updated_at, self._platforms(project), None, True, None, (), tuple((key, project.variants[key].status) for key in OTHER_KEYS))
        if not rules.edit_state(light)["allowed"]:
            raise PostFailure(T["post_fail_edit_locked"], code="STATUS_TRANSITION_INVALID", kind="state")
        title, body = request.title.strip(), request.body
        if not isinstance(body, str) or not body.strip() or chr(0) in body or len(body) > MEASURE_LIMIT:
            raise PostFailure(T["post_fail_edit_text"].format(why=T["post_edit_why_empty"]), code="CONTENT_INVALID", kind="input")
        spots = rules.secret_spots(title, body, project.references, project.assets)
        if spots:
            raise PostFailure(T["post_fail_secret"].format(where=f"{spots[0][0]} {spots[0][1]}번째 줄", kinds=spots[0][2]), code="SECRET_SHAPE_FOUND", kind="secret")
        if not title:
            raise PostFailure(T["post_fail_input"].format(field=T["post_im_title_label"]), code="CONTENT_INVALID", kind="input")
        before = {name: item.status for name, item in project.variants.items()}
        try:
            changed = project.edit(title=title, source_content=body, now=self._next_stamp())
        except AppError:
            raise PostFailure(T["post_fail_input_plain"], code="CONTENT_INVALID", kind="input") from None
        reset = tuple((name, before[name]) for name, item in project.variants.items() if item.status != before[name])
        return PostOutcome("edited", self._detail(project), edit=EditResult(changed, request.revision, project.revision, reset))

    # ---- 글 흐름 1b: 복사 표시·발행 주소 기록·발행 기록·작업 로그 ----
    def _naver_project(self, project_id, platform, wanted):
        """네이버 블로그 하나의 변형이 `wanted` 상태일 때만 글을 돌려준다(아니면 상태 실패) — 서비스의 한 칸 이동 규칙을 흉내 낸다."""
        project = self._project(project_id)
        self._guard_platform(platform)
        if platform not in NAVER_PLATFORMS or project.variants[platform].status != wanted:
            raise PostFailure(T["post_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        return project

    def mark_copied(self, request, progress, cancelled):
        self._enter("mark_copied", cancelled)
        wanted, target = (st.READY_TO_COPY, st.COPY_COMPLETED) if request.copied else (st.COPY_COMPLETED, st.READY_TO_COPY)
        project = self._naver_project(request.project_id, request.platform, wanted)
        project.transition(request.platform, target, now=self._next_stamp())
        return PostOutcome("copied" if request.copied else "uncopied", self._detail(project))

    def record_published(self, request, progress, cancelled):
        self._enter("record_published", cancelled)
        project = self._naver_project(request.project_id, request.platform, st.COPY_COMPLETED)
        refused = rules.address_failure(request.url)                         # 실제 어댑터와 같은 함수 — 서비스를 부르기 전에 화면과 같은 규칙으로 거절한다(재작업 1)
        if refused is not None:
            raise refused
        project.transition(request.platform, st.PUBLISHED_MANUAL, published_url=request.url.strip(), now=self._next_stamp())
        return PostOutcome("recorded", self._detail(project))

    def load_history(self, progress, cancelled):
        self._enter("load_history", cancelled)
        if self.scenario == "error":
            raise PostFailure(T["post_error_desc"], code="SAMPLE_POSTS_UNREADABLE", kind="corrupt")
        rows = [HistoryEntry(project.project_id, project.title, key, variant.status, project.revision, project.updated_at, variant.published_url or "", variant.published_at or "")
                for project in self.projects.values() for key in PLATFORMS for variant in (project.variants[key],) if variant.status not in BEFORE_REVIEWED]
        if self.history_examples:
            rows += list(EXAMPLE_HISTORY)
        unreadable = 1 if self.scenario == "partial" else 0
        return HistoryData(tuple(rows), unreadable, "ok", True, self.scenario == "offline")

    def load_work_log(self, progress, cancelled):
        self._enter("load_work_log", cancelled)
        lines = tuple(reversed(EXAMPLE_LOG)) if self.history_examples else ()
        return WorkLogData(lines, 1 if lines else 0, 0, 0, True)


__all__ = ["FakePostsProvider", "SCENARIOS", "fake_gates", "fake_readable_chars", "sample_text"]
