"""글 검토 화면(글 흐름 1a, 결정 D-620 이후)의 실제 공급자 — 서비스를 화면이 아는 모양(`ui/core/posts.py`)으로 맞추는 얇은 어댑터다. **화면 층이 글 서비스를 부르는 곳은 이 파일 한 곳뿐**이다(D-622).

부르는 서비스 함수는 정확히 열여덟이다(시험이 소스를 훑어 이 목록과 같음을 못박는다 — 글 흐름 1a 에서는 아홉이었고 1b 가 여섯을 더했고(D-647) 글 고치기(POSTEDIT)가 둘을 더했고(D-1060) Pages 분야 칩(UXREG-D1-5, D-1167)이 읽기 하나를 더했다):
  · 읽기 열 — `projects.list_projects`·`projects.show_project`(읽기 전용 컨텍스트 — 파일도 폴더도 만들지 않는다)·`own_posts.read_own_files`(고른 파일 읽기)·`own_posts.check_pasted_text`(붙여 넣은 글의 한도 검사)
    · 1b: `review.read_naver_package`(저장된 복사용 패키지 읽기 — 상태를 바꾸지 않는다)·`history.list_history`(발행 기록)·`worklog.read_work_log`(작업 로그)·`naver_profiles.profile_keys`(검토할 수 있는 네이버 블로그)
    · 분야 칩: `blog_profiles.pages_categories`(GitHub Pages 블로그 프로필에 적어 둔 분류 이름만 — 블로그 관리가 읽는 같은 로컬 파일의 읽기 전용 조회이고 새 접속·쓰기가 없다)
    · 글 고치기: `gate.readable_chars`(분량 줄 — **순수 계산** 하나다. 서비스 관문이 본문 분량(`LEN_BODY`)을 세는 바로 그 함수를 불러 화면 층이 규칙을 복제하지 않는다. 관문 자체(`run_gates`·`require_gates`)는 여전히 부르지 않는다)
  · 쓰기 여덟 — `projects.new_project`·`projects.import_html`(가져오기)·`review.request_review`(검토 시작)·`review.grant_approval`(승인)·`review.revoke_approval`(승인 취소) — 모두 글 저장소(데이터 폴더의 `chanceblog.db`)에 한 트랜잭션으로 쓰는 기존 함수이고
    · 1b: `review.mark_naver_copied`(복사했어요·복사 표시 취소)·`review.record_naver_published`(발행 주소 기록 — 복사함에서만) — 사용자가 단추를 눌렀을 때만 불린다.
    · 글 고치기: `projects.edit_project`(제목·본문 고쳐 저장 — 서비스 규칙 그대로 판이 오르고 검토·승인한 플랫폼은 '글 만듦' 으로 돌아간다. 이미 밖으로 나간 글은 이 어댑터가 서비스를 부르기 전에 거절한다)
  **외부로 쓰는 길은 하나도 없다**: Pages 올리기·공개 확인(`pages_flow`·`check_pages_deploy`)·`issue_naver_package`(검토 중이면 승인까지 해 버리는 기존 함수 — 이 어댑터는 읽기 전용 `read_naver_package` 만 쓴다)·`naver_flow`·git·네트워크·`capabilities`·`external` 은 가져오지도 않는다.
서비스 오류(`AppError`)는 **종류**로만 나눠 고정 문장으로 알린다 — 오류의 세부·경로·입력한 글은 화면에 나가지 않는다(오류 코드는 접힌 진단 정보에만). 승인 직전에는 글의 판·상태를 다시 읽어 낡았으면 승인하지 않는다(서비스도 승인 순간에 관문을 다시 검사한다).
키·자격 증명은 읽지도 쓰지도 않는다. 이 모듈은 PySide6 를 모른다.
"""
from __future__ import annotations

from dataclasses import replace

from ..content import status as st
from ..errors import AppError
from ..service import blog_profiles as blog_profile_service
from ..service import history as history_service
from ..service import naver_profiles as profile_service
from ..service import gate as gate_service
from ..service import own_posts
from ..service import projects as project_service
from ..service import review as review_service
from ..service import worklog as worklog_service
from ..service.context import make_context
from ..service.previews import PagesParams
from .adapters import is_folder
from .core import post_rules as rules
from .core.jobs import JobCancelled
from .core.post_history import HistoryData, HistoryEntry, LogEntry, WorkLogData
from .core.posts import (NAVER_PLATFORMS, PAGES, PLATFORMS, BodyMeasure, EditResult, ImportFile, NaverPackageInfo, PlatformStatus, PostDetail, PostFailure, PostOutcome, PostRow, PostSource, PostsData, PostsProvider, ReviewReport,
                         SimilarityInfo)
from .core.text import T

SAME_CHECK_MAX = 20                                                            # 같은 글 검사(`_same_post`)가 본문까지 읽어 견주는 같은 제목 글의 최대 편수(가장 최근 것부터) — 같은 제목이 아주 많아도 한 번의 가져오기가 느려지지 않게
KIND_OF_CODE = {"CONTENT_INVALID": "input", "CONFIRMATION_REQUIRED": "input", "CHECK_FAILED": "check", "SECRET_SHAPE_FOUND": "secret", "CONTENT_NOT_FOUND": "notfound", "STATUS_TRANSITION_INVALID": "state",
                "NAVER_SIMILARITY_HIGH": "similarity", "NAVER_PROFILE_MISSING": "profile", "STORE_LOCKED": "locked", "STORE_CONFLICT": "stale", "DISK_FULL": "disk", "FILE_WRITE_FAILED": "io", "FILE_IN_USE": "io",
                "FILE_PATH_TOO_LONG": "io", "DATA_DIR_UNSAFE": "io", "STORE_RECOVERY_PENDING": "io", "MIGRATION_BLOCKED": "io", "MIGRATION_FAILED": "io", "STORE_CORRUPT": "corrupt", "SETTINGS_INVALID": "corrupt",
                "STORE_VERSION_UNSUPPORTED": "newer", "NAVER_PACKAGE_INCOMPLETE": "package", "NAVER_PUBLISH_URL_INVALID": "address", "PUBLISHED_URL_REQUIRED": "address",
                "PUBLISHED_URL_INVALID": "address"}                   # 서비스 오류 코드 → 화면이 다르게 다룰 종류(나머지는 `other`)
SENTENCE_OF_KIND = {"stale": "post_fail_stale", "notfound": "post_fail_notfound", "state": "post_fail_state", "gate": "post_fail_gate", "similarity": "post_fail_similarity", "profile": "post_fail_profile",
                    "locked": "post_fail_locked", "disk": "post_fail_disk", "io": "post_fail_io", "corrupt": "post_fail_corrupt", "newer": "post_fail_newer", "other": "post_fail_other",
                    "package": "post_fail_package", "address": "post_fail_address"}


def failure_of(error, *, action="read"):
    """서비스 오류 → 화면용 실패(종류 + 고정 문장 + 진단 코드). `action` 은 어디서 났나(`read`·`import`·`review`·`approve`·`revoke`) — 같은 코드도 어디서 났느냐에 따라 문장이 다르다.
    문장에 들어가는 값은 **고정 이름**(칸 이름·위치·유형)뿐이고 입력한 글은 없다."""
    kind = KIND_OF_CODE.get(error.code, "other")
    if kind == "check" and action in ("approve", "revoke"):
        kind = "gate"
    if action == "read" and kind in ("input", "check", "state", "similarity", "profile", "stale"):
        kind = "corrupt" if kind == "input" else "other"
    if kind == "secret":
        where, kinds = error.slots.get("위치"), error.slots.get("유형")
        text = T["post_fail_secret"].format(where=rules.shown(where, 80), kinds=rules.shown(kinds, 80)) if where and kinds else T["post_fail_secret_plain"]
    elif kind == "input":
        field = rules.shown(error.slots.get("항목"), 80)
        text = T["post_fail_input"].format(field=field) if field else T["post_fail_input_plain"]
    elif kind == "package":
        field = rules.shown(error.slots.get("항목"), 40)                          # 빠진 항목의 고정 이름(`태그` 등) — 입력한 글이 아니다
        text = T["post_fail_package"].format(field=field) if field else T["post_fail_package_plain"]
    elif kind == "check":
        text = T["post_fail_check"] if action in ("import", "edit") else T["post_gate_header_value"]            # 제목에 쓸 수 없는 글 — 가져올 때와 고칠 때의 제목 검사다(검토 값의 문장이 아니다)
    elif kind == "stale" and action == "edit":
        text = T["post_fail_edit_stale"]                                          # 고치는 동안 다른 곳에서 글을 썼다 — 검토부터 다시 하라는 문장이 아니라 '고친 글은 칸에 그대로' 문장이다
    elif kind in ("io", "disk") and action == "read":
        text = T["post_fail_io_read"]                                              # 읽다가 난 문제에 '파일에 쓰지 못했어요' 라고 하지 않는다
    else:
        text = T[SENTENCE_OF_KIND[kind]]
    return PostFailure(text, code=error.code, kind=kind)


def _row(row):
    statuses = () if row.error else tuple((key, row.statuses.get(key, st.NOT_STARTED)) for key in PLATFORMS)
    return PostRow(row.project_id, row.title, row.revision, row.updated_at, statuses, row.error or "")


def detail_of(view):
    """서비스의 글 모습 → 화면의 글 모습(미리보기는 여기서 만든다 — 작업 스레드다)."""
    platforms = tuple(PlatformStatus(item.platform, item.status, item.rendered_revision, bool(item.has_rendering), item.error_code or "", item.published_url or "", item.published_at or "")
                      for key in PLATFORMS for item in (view.variant(key),))
    return PostDetail(view.project_id, view.title, view.revision, view.created_at, view.updated_at, platforms,
                      rules.build_preview(view.source_content, refs=len(view.references), assets=len(view.assets)), False, other_statuses=_others(view))


def _others(view):
    """칩 셋 밖의 플랫폼(Blogger 영문·한글)의 상태 — 글 고치기가 '이미 밖으로 나간 글인가' 를 볼 때 함께 본다."""
    return tuple((item.platform, item.status) for item in view.variants if item.platform not in PLATFORMS)


def light_detail(view):
    """미리보기를 만들지 않은 가벼운 글 모습 — 상태만 필요한 검사(글 고치기가 고칠 수 있는 글인가)가 쓴다."""
    platforms = tuple(PlatformStatus(item.platform, item.status) for key in PLATFORMS for item in (view.variant(key),))
    return PostDetail(view.project_id, view.title, view.revision, view.created_at, view.updated_at, platforms, other_statuses=_others(view))


def package_info(issue):
    """서비스가 내어 준 저장된 패키지(`NaverIssue`) → 화면의 패키지 값. 복사할 글(제목·본문·태그·전체)은 **여기서(작업 스레드) 키·토큰 모양을 미리 검사**해 걸린 것은 `blocked` 에 열쇠를 담는다 —
    화면은 그 복사를 하지 않는다. 화면에 그리는 글(경고·체크리스트)은 가린 뒤 줄여 담는다."""
    package = issue.package
    texts = {"title": package.title, "body": package.body_text, "tags": package.tags_text, "all": issue.copy_text}
    blocked = tuple(kind for kind, value in texts.items() if rules.copy_blocked(value))
    return NaverPackageInfo(issue.platform, texts["title"], texts["body"], texts["tags"], texts["all"], package.chars, package.paragraphs, len(package.images), package.category,
                            tuple(rules.shown(item, 300) for item in package.warnings), tuple(rules.shown(item, 300) for item in package.checklist), blocked, False)


class ServicePostsProvider(PostsProvider):
    sample = False

    def __init__(self, data_dir=None, *, context_factory=None):
        self._data_dir, self._factory = data_dir, context_factory or make_context

    def _context(self, action):
        """서비스 컨텍스트 — 직접 정한 데이터 폴더가 없거나 파일이면 빈 화면이 아니라 쉬운 안내(홈·설정·블로그 관리와 같다). 만드는 것은 일할 때다(여는 것만으로는 아무것도 만들지 않는다)."""
        if self._data_dir is not None and not is_folder(self._data_dir):
            raise PostFailure(T["data_dir_missing"], code="DATA_DIR_NOT_FOUND", kind="io")
        try:
            return self._factory(data_dir=self._data_dir)
        except AppError as error:
            raise failure_of(error, action=action) from None

    # ---- 읽기(파일도 폴더도 만들지 않는다) ----
    def _profiles(self, ctx):
        """검토할 수 있는(프로필이 읽히는) 네이버 블로그들 — 설정 파일의 프로필이 먼저이고 없으면 블로그 관리에 등록한 것에서 합쳐 읽는다(`naver_profiles`, D-648). 못 읽으면 없는 것으로 둔다
        (네이버 검토가 꺼지고 안내가 보인다 — 글 목록은 막지 않는다)."""
        try:
            return profile_service.profile_keys(ctx)
        except AppError:
            return ()

    def _pages_categories(self, ctx):
        """Pages 분야 칩 재료 — GitHub Pages 블로그 프로필의 분류 이름들(UXREG-D1-5, D-1167). 블로그 관리가 읽는
        같은 로컬 프로필 파일의 읽기 전용 조회다(새 접속·쓰기 없음). 못 읽으면 칩 없이 직접 입력만 남는다
        (글 목록은 막지 않는다 — `_profiles` 와 같다)."""
        try:
            return blog_profile_service.pages_categories(ctx)
        except AppError:
            return ()

    def _packages(self, ctx, view):
        """복사 준비됨·복사함인 네이버 블로그마다 저장된 패키지를 **읽기 전용으로** 읽는다(`read_naver_package` — 상태를 바꾸지 않는다). 읽지 못한 블로그는 빠지고 화면이 '다시 시도' 를 보인다.
        블로그마다 따로 읽어 A 의 패키지가 B 의 자리에 들어가지 않는다."""
        found = []
        for key in NAVER_PLATFORMS:
            if view.variant(key).status not in rules.COPYABLE:
                continue
            try:
                found.append(package_info(review_service.read_naver_package(ctx.reading_only(), view.project_id, key)))
            except AppError:
                continue
        return tuple(found)

    def _detail(self, ctx, view):
        """서비스의 글 모습 → 화면의 글 모습(복사용 패키지 포함 — 작업 스레드에서 읽는다)."""
        return replace(detail_of(view), packages=self._packages(ctx, view))

    def load_posts(self, progress, cancelled):
        ctx = self._context("read")
        state = "ok"
        try:
            rows = project_service.list_projects(ctx.reading_only())
        except AppError as error:
            if error.code != "CONTENT_NOT_FOUND":
                raise failure_of(error, action="read") from None
            rows, state = [], "missing"                                            # 글 저장소 파일이 아직 없다 — 빈 목록이다(읽기만 하므로 만들지 않는다)
        if cancelled():
            raise JobCancelled()
        ordered = sorted(rows, key=lambda row: (str(row.updated_at), row.project_id), reverse=True)
        return PostsData(tuple(_row(row) for row in ordered), self._profiles(ctx), state, False, False,
                         pages_categories=self._pages_categories(ctx))

    def load_post(self, project_id, progress, cancelled):
        ctx = self._context("read")
        try:
            view = project_service.show_project(ctx.reading_only(), project_id)
        except AppError as error:
            raise failure_of(error, action="read") from None
        if cancelled():
            raise JobCancelled()
        return self._detail(ctx, view)

    def load_source(self, project_id, progress, cancelled):
        """글 고치기와 `복제해서 새 글로 가져오기` 가 쓸 원고(제목·본문)를 **글 그대로** 읽는다 — 읽기뿐이다(읽기 전용 컨텍스트: 파일도 폴더도 만들지 않는다). 칸에 채우는 값이라 가리지 않는다."""
        ctx = self._context("read")
        try:
            view = project_service.show_project(ctx.reading_only(), project_id)
        except AppError as error:
            raise failure_of(error, action="read") from None
        if cancelled():
            raise JobCancelled()
        return PostSource(view.project_id, view.title, view.source_content, view.revision)

    def measure_body(self, markdown):
        """분량 줄 — 서비스 관문(`LEN_BODY`)과 **같은 함수**(`gate.readable_chars`)와 같은 기준표(`gate.LENGTH_MIN`)로 센다. 순수 계산이라 글을 칠 때마다 화면 스레드에서 불러도 된다.
        한도(`own_posts.MAX_TEXT_CHARS` — 붙여 넣은 글과 같은 한도)보다 긴 글은 세지 않는다(느려지지 않게, 저장도 받지 않으니까)."""
        text = markdown if isinstance(markdown, str) else ""
        limit = own_posts.MAX_TEXT_CHARS
        return BodyMeasure(None if len(text) > limit else gate_service.readable_chars(text), tuple(gate_service.LENGTH_MIN.items()), limit)

    def read_import_file(self, path, progress, cancelled):
        """고른 글 파일(.md·.txt)을 서비스의 안전한 읽기로 읽는다 — 읽기뿐이다. 거절은 서비스의 고정 문장(경로·파일 이름·글 없음)이다."""
        try:
            found = own_posts.read_own_files([path])[0]
        except AppError as error:
            raise PostFailure(T["post_fail_file"].format(why=rules.shown(error.detail, 200)), code=error.code, kind="file") from None
        if cancelled():
            raise JobCancelled()
        return PostOutcome("file", file=ImportFile(rules.title_of(path), found.text, found.chars, found.encoding))

    # ---- 쓰기(사용자가 눌렀을 때만 — 모두 글 저장소 한 곳) ----
    def _read_view(self, ctx, project_id, action):
        try:
            return project_service.show_project(ctx, project_id)
        except AppError as error:
            raise failure_of(error, action=action) from None

    def _same_post(self, ctx, title, body):
        """초안 화면에서 보낸 글(`ImportRequest.check_same`)과 **제목·본문이 모두 같은 글**이 이미 있나 → 그 글의 줄(`PostRow`) 또는 None(BRIDGE, D-1070). 읽기 전용 컨텍스트로 제목이 같은 글만(가장 최근 것부터 `SAME_CHECK_MAX` 편까지)
        본문을 읽어 견준다 — 파일도 폴더도 만들지 않고 새 서비스 함수도 부르지 않는다(이미 쓰는 `list_projects`·`show_project`). **막는 검사가 아니다**: 읽다가 오류가 나면 같은 글이 없는 것으로 보고 가져오기를 이어 간다."""
        wanted = rules.title_key(title)
        if not wanted:
            return None
        reading = ctx.reading_only()
        try:
            rows = project_service.list_projects(reading)
        except AppError:
            return None
        found = sorted((row for row in rows if not row.error and rules.title_key(row.title) == wanted), key=lambda row: (str(row.updated_at), row.project_id), reverse=True)
        for row in found[:SAME_CHECK_MAX]:
            try:
                view = project_service.show_project(reading, row.project_id)
            except AppError:
                continue
            if rules.same_content(title, body, view.title, view.source_content):
                return _row(row)
        return None

    def import_post(self, request, progress, cancelled):
        ctx = self._context("import")
        title = request.title.strip()
        try:
            own_posts.check_pasted_text(request.body)                              # 파일과 같은 한도(10만 자·NUL·빈 글) — 같은 고정 문장
            if request.check_same and request.kind != "html":                      # 초안 화면에서 보낸 글만 — 같은 글이 이미 있으면 새 글을 만들지 않고 알린다(고쳐 쓴 글·붙여 넣은 글·복제는 예전 그대로)
                same = self._same_post(ctx, title, request.body)
                if cancelled():
                    raise JobCancelled()
                if same is not None:
                    return PostOutcome("same", same=same)
            view = project_service.import_html(ctx, title, request.body, references=request.references) if request.kind == "html" else project_service.new_project(ctx, title, request.body, references=request.references)
        except AppError as error:
            if str(error.slots.get("항목", "")).startswith(own_posts.SUBJECT):
                raise PostFailure(T["post_fail_paste"].format(why=rules.shown(error.detail, 200)), code=error.code, kind="input") from None
            raise failure_of(error, action="import") from None
        return PostOutcome("imported", self._detail(ctx, view))

    def review_post(self, request, progress, cancelled):
        ctx = self._context("review")
        pages = None
        if request.platform == PAGES and request.pages is not None:
            values = request.pages
            pages = PagesParams(values.category, values.lang, values.image_url, tuple(values.tags), values.description or None)
        try:
            result = review_service.request_review(ctx, request.project_id, request.platform, pages=pages, naver_options=None)
        except AppError as error:
            raise failure_of(error, action="review") from None
        view = self._read_view(ctx, request.project_id, "review")
        return PostOutcome("reviewed", self._detail(ctx, view), self._report(result, view, request.pages if request.platform == PAGES else None))

    def _report(self, result, view, pages=None):
        """검토 요청의 결과 + 글에 건 두 점검(건강 효과 단정·비밀 모양) → `ReviewReport`. 점검은 가짜 공급자와 **같은 함수**(`post_rules`)이고 글 자신(제목·본문·출처)에 걸며,
        Pages 는 검토 값의 한 줄 설명·태그에도 건강 효과 단정 판정을 건다(D-652 — `pages`). 보고서는 그 값을 들고 있어 승인 요청이 같은 값으로 승인 직전에 다시 건다."""
        health = rules.health_of(view.title, view.source_content, rules.pages_health_extra(pages))
        spots = rules.secret_spots(view.title, view.source_content, view.references, view.assets)
        if result.platform == PAGES:
            preview, gates = result.pages, result.pages.gates
            summary = (T["post_summary_pages"].format(category=rules.shown(preview.category, 60), lang=T.get("post_lang_" + preview.lang, preview.lang), kb=max(1, round(preview.size_bytes / 1024))),)
            return ReviewReport(view.project_id, result.platform, view.revision, result.status, bool(gates.ok), rules.unique_codes(gates.reasons), tuple(rules.shown(item, 400) for item in gates.reasons),
                                tuple(rules.shown(item, 300) for item in gates.warnings), summary, None, health, spots, False, pages)
        package = result.naver.package
        similarity = None
        if result.similarity is not None:
            similarity = SimilarityInfo(result.similarity.level, float(result.similarity.overall), tuple(rules.shown(item, 300) for item in result.similarity.reasons))
        summary = (T["post_summary_naver"].format(title=rules.shown(package.title, 60), chars=f"{package.chars:,}", paragraphs=package.paragraphs),)
        return ReviewReport(view.project_id, result.platform, view.revision, result.status, True, (), (), tuple(rules.shown(item, 300) for item in package.warnings), summary, similarity, health, spots, False)

    def approve_post(self, request, progress, cancelled):
        ctx = self._context("approve")
        current = self._read_view(ctx, request.project_id, "approve")
        state = current.variant(request.platform) if request.platform in PLATFORMS else None
        if state is None or current.revision != request.revision:
            raise PostFailure(T["post_fail_stale"], code="STALE", kind="stale")           # 검토 결과를 읽은 뒤 글이 바뀌었다 — 승인하지 않는다
        if state.status != st.REVIEW_REQUIRED:
            raise PostFailure(T["post_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        if state.rendered_revision != current.revision:
            raise PostFailure(T["post_fail_stale"], code="STALE", kind="stale")           # 저장된 렌더링이 지금 판의 것이 아니다
        if rules.text_blocks(current.title, current.source_content, current.references, current.assets, rules.pages_health_extra(request.pages) if request.platform == PAGES else ()):
            raise PostFailure(T["post_fail_blocked"], code="REVIEW_BLOCKED", kind="gate")  # 건강 효과 단정·비밀 모양이 있는 글은 화면 규칙과 별개로 여기서도 승인하지 않는다(Pages 는 검토가 쓴 한 줄 설명·태그까지 — D-652)
        try:
            review_service.grant_approval(ctx, request.project_id, request.platform, similarity_approved=request.similarity_ack is True)       # 서비스가 승인 순간에 관문(Pages)·유사도(네이버)를 다시 검사한다 — 걸리면 승인하지 않는다. 유사도를 알고도 승인하는 값은 센 확인창을 거친 요청에서만 참이다(D-646)
        except AppError as error:
            raise failure_of(error, action="approve") from None
        return PostOutcome("approved", self._detail(ctx, self._read_view(ctx, request.project_id, "approve")))

    def edit_post(self, request, progress, cancelled):
        """`저장`(글 고치기) — 서비스 `edit_project` 가 제목·본문을 고쳐 저장한다(서비스의 검사: NUL·2MB·제목의 위험한 글·키·토큰 모양 거절 — 걸리면 아무것도 저장하지 않고 입력한 글은 문장에 없다).
        서비스를 부르기 **전에** 둘을 거른다: ① 고치기를 시작할 때 읽은 판이 지금과 다르면(그 사이 다른 곳에서 고쳤다) 덮어쓰지 않는다 ② 이미 밖으로 나갔거나 나가는 중인 글(`post_rules.OUTBOUND`)은 고치지 않는다 — 서비스는 올라간 상태를
        '과거의 사실' 로 그대로 두므로(고친 글이 올린 글과 달라진다) 화면이 막는다. 본문은 붙여 넣은 글과 같은 한도(10만 자·NUL·빈 글)로 먼저 본다(고정 문장)."""
        ctx = self._context("edit")
        current = self._read_view(ctx, request.project_id, "edit")
        if current.revision != request.revision:
            raise PostFailure(T["post_fail_edit_stale"], code="STALE", kind="stale")
        if not rules.edit_state(light_detail(current))["allowed"]:
            raise PostFailure(T["post_fail_edit_locked"], code="STATUS_TRANSITION_INVALID", kind="state")
        before = {item.platform: item.status for item in current.variants}
        try:
            own_posts.check_pasted_text(request.body)
            result = project_service.edit_project(ctx, request.project_id, title=request.title.strip(), markdown=request.body)
        except AppError as error:
            if str(error.slots.get("항목", "")).startswith(own_posts.SUBJECT):
                raise PostFailure(T["post_fail_edit_text"].format(why=rules.shown(error.detail, 200)), code=error.code, kind="input") from None
            raise failure_of(error, action="edit") from None
        view = self._read_view(ctx, request.project_id, "edit")
        return PostOutcome("edited", self._detail(ctx, view), edit=EditResult(bool(result.changed), current.revision, result.project.revision, tuple((name, before[name]) for name in result.reset_platforms)))

    def revoke_post(self, request, progress, cancelled):
        ctx = self._context("revoke")
        try:
            review_service.revoke_approval(ctx, request.project_id, request.platform)
        except AppError as error:
            raise failure_of(error, action="revoke") from None
        return PostOutcome("revoked", self._detail(ctx, self._read_view(ctx, request.project_id, "revoke")))

    # ---- 글 흐름 1b: 복사 표시·발행 주소 기록(쓰기 — 글 저장소 한 곳) ----
    def mark_copied(self, request, progress, cancelled):
        """`복사했어요`(복사 준비됨 → 복사함)·`복사 표시 취소`(복사함 → 복사 준비됨) — 한 칸만 옮긴다. 서비스(`mark_naver_copied`)가 상태를 먼저 확인하므로 그 밖의 상태에서는 아무것도 바뀌지 않는다."""
        ctx = self._context("copied")
        if request.platform not in NAVER_PLATFORMS:                                   # 네이버 블로그만 복사 단계가 있다 — Pages 같은 플랫폼에는 이 길이 없다(가짜 공급자와 같은 상태 실패)
            raise PostFailure(T["post_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        try:
            review_service.mark_naver_copied(ctx, request.project_id, request.platform, copied=request.copied)
        except AppError as error:
            raise failure_of(error, action="copied") from None
        return PostOutcome("copied" if request.copied is True else "uncopied", self._detail(ctx, self._read_view(ctx, request.project_id, "copied")))

    def record_published(self, request, progress, cancelled):
        """`발행 주소 기록` — **복사함에서만**(복사했어요를 누르지 않은 글에는 기록하지 않는다 — 서비스는 복사 준비됨에서도 받지만 화면 흐름은 복사 표시를 먼저 요구한다).
        주소는 서비스를 부르기 **전에 화면과 같은 규칙으로 다시 건다**(`rules.address_failure` — 500자·경로·포트·엔진 전용 키 모양·주소 인자의 토큰·눈에 안 보이는 글자 …, 가짜 공급자와 같은 함수): 화면(컨트롤러)을 건너뛰는 호출도
        막고, 거절하면 서비스를 부르지 않으니 상태는 그대로이고 기록은 0 이다. 서비스 자신의 검사는 이보다 좁다 — https·네이버 호스트·계정 정보·저장 검사기 여섯 유형뿐이라 이 다시 걸기 없이는
        포트·경로 없음·500자 초과·엔진 전용 키 모양이 직접 발행함으로 저장됐다(독립 검증 S 필수-1). 화면처럼 앞뒤 공백은 떼어 서비스에 넘긴다. 실패 문장에는 입력한 주소가 없다(고정 문장)."""
        ctx = self._context("record")
        current = self._read_view(ctx, request.project_id, "record")
        state = current.variant(request.platform) if request.platform in NAVER_PLATFORMS else None
        if state is None or state.status != st.COPY_COMPLETED:
            raise PostFailure(T["post_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        refused = rules.address_failure(request.url)
        if refused is not None:
            raise refused
        try:
            review_service.record_naver_published(ctx, request.project_id, request.platform, request.url.strip())
        except AppError as error:
            raise failure_of(error, action="record") from None
        return PostOutcome("recorded", self._detail(ctx, self._read_view(ctx, request.project_id, "record")))

    # ---- 글 흐름 1b: 발행 기록·작업 로그(읽기뿐) ----
    def load_history(self, progress, cancelled):
        """승인 이후 단계의 (글, 플랫폼) 쌍을 글 저장소를 한 번 열어 읽는다(읽기 전용 컨텍스트 — 파일도 폴더도 만들지 않는다). 글 저장소 파일이 없으면 빈 목록이다."""
        ctx = self._context("read")
        try:
            found = history_service.list_history(ctx.reading_only())
        except AppError as error:
            if error.code != "CONTENT_NOT_FOUND":
                raise failure_of(error, action="read") from None
            return HistoryData((), 0, "missing", False, False)
        if cancelled():
            raise JobCancelled()
        rows = tuple(HistoryEntry(row.project_id, row.title, row.platform, row.status, row.revision, row.updated_at, row.published_url, row.published_at) for row in found.rows)
        return HistoryData(rows, found.unreadable, "ok", False, False)

    def load_work_log(self, progress, cancelled):
        """작업 로그(`logs/errors.log`)의 최근 줄을 읽는다 — 서비스가 칸으로 쪼개 글자표·가리기·긴 덩어리 거름을 통과한 줄만 준다(D-93 — 막는 범위는 엔진이 아는 모양과 긴 덩어리까지). 파일이 없으면 빈 결과이고 만들지 않는다."""
        ctx = self._context("read")
        try:
            found = worklog_service.read_work_log(ctx)
        except AppError as error:
            raise failure_of(error, action="read") from None
        if cancelled():
            raise JobCancelled()
        return WorkLogData(tuple(LogEntry(line.at, line.source, line.name, line.places) for line in found.lines), found.files, found.skipped, found.older, False)


__all__ = ["ServicePostsProvider", "detail_of", "failure_of"]
