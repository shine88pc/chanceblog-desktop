"""'GitHub 에 글 올리기'(Pages) 화면(UI1C-PAGES B1, 결정 D-923)의 실제 공급자 — 서비스를 화면이 아는 모양(`ui/core/pages.py`)으로 맞추는 얇은 어댑터다. **화면 층이 Pages 서비스를 부르는 곳은 이 파일 한 곳뿐**이다.

부르는 서비스 함수는 **정확히 열**이다(시험이 소스를 훑어 이 목록과 같음을 못박는다):
  · 연결 넷 — `pages_connect.read_connection`(파일만 읽는다)·`connect_folder`·`disconnect_folder`·`check_access`(`push --dry-run`, 실제로는 올리지 않는다)
  · 올리기 여섯 — `pages_flow.plan_pages_publish`(읽기뿐)·`run_pages_publish`·`merge_check_pages`·`abandon_pages_publish`·`check_pages_deploy`(최대 12분 — 취소할 수 있는 sleep 을 넣는다)·`cancel_pages_publish`(옛 기록 되돌리기)
컨텍스트는 `self._context(…)` 한 모양으로만 만들고 쓰는 컨텍스트 사슬은 `ctx.reading_only` 하나뿐이다(연결 폴더는 `pages_connect` 가 한다). 서비스 모듈은 **쓰는 함수 안에서** 가져온다(맨 위가 아니다 — 앱 시작이 접속 부품을 불러오지 않는다).
스위치는 읽지 않는다 — 서비스 관문이 막으면 오류 코드(`EXTERNAL_WRITE_DISABLED`·`NETWORK_DISABLED`)로 '꺼짐' 한 줄 안내가 나갈 뿐이다(화면은 단추를 만들지 않아 보통 여기까지 오지 않는다). 이 파일은 링크를 열지도 브라우저·하위 프로세스를 부르지도 않는다.
서비스 오류(`AppError`)는 **종류**로만 나눠 고정 문장으로 알린다 — 오류의 세부·경로·입력한 글·서비스가 쓴 문장(`notes`·`steps`·`next_steps`)은 화면에 나가지 않는다(오류 코드는 접힌 진단 정보에만). 올리기·되돌리기·연결 끊기는 요청의 `confirmed` 가
글자 그대로 `True` 일 때만 서비스를 부른다. 키·자격 증명은 읽지도 쓰지도 않는다. 이 모듈은 PySide6 를 모른다.
"""
from __future__ import annotations

import threading
import time

from ..content import status as st
from ..errors import AppError
from ..service.context import make_context
from .adapters import is_folder
from .core import pages_rules as pr
from .core import post_rules as rules
from .core.jobs import JobCancelled
from .core.pages import Connection, PagesFailure, PagesOutcome, PagesProvider, PlanInfo
from .core.text import T

SHAPE_REASONS = ("length", "control", "network", "url")                         # 서비스 `FolderRejected.reason` 의 고정 낱말들
CONFIG_REASON = "config"                                                       # 서비스 `PAGES_LOCAL_REPO_INVALID` 의 `사유` — 폴더 안 Git 설정에 위험할 수 있는 줄이 있다(GITCFG 의 거절, `설정` 칸에 **고정 이름들**만 담긴다)
CONFIG_NAMES_LIMIT = 160                                                       # 연결 카드에 말하는 설정 이름들의 글자 수 상한
CONFIG_FAILURE_NAMES_LIMIT = 80                                                # 실패 알림에 말하는 이름들의 상한 — 알림 한 장은 화면 글 상한(200자) 안에 문장 전체가 들어가야 한다(고치는 방법이 끝에서 잘리면 안 된다)
FAILURES = {"PAGES_LOCAL_REPO_INVALID": ("fix_setup", "pg_fail_repo_invalid"), "PAGES_LOCAL_REPO_DIRTY": ("fix_setup", "pg_fail_repo_dirty"), "PAGES_LOCAL_REPO_NOT_MAIN": ("fix_setup", "pg_fail_not_main"),
            "PAGES_LOCAL_REPO_DIVERGED": ("operator", "pg_fail_diverged"), "PAGES_LOCAL_FILE_IN_THE_WAY": ("internal", "pg_fail_other"), "PAGES_PUSH_REFUSED": ("internal", "pg_fail_push_refused"),
            "PAGES_MERGE_DIFFERENT": ("operator", "pg_fail_merge_different"), "PAGES_MERGE_LIMIT": ("operator", "pg_fail_merge_limit"), "GIT_NOT_INSTALLED": ("fix_setup", "pg_fail_git_missing"),
            "GIT_PUSH_AUTH": ("fix_setup", "pg_fail_push_auth"), "GIT_PUSH_NETWORK": ("retry", "pg_fail_push_network"), "GIT_IDENTITY_MISSING": ("fix_setup", "pg_fail_identity"),
            "GIT_PUSH_REJECTED": ("operator", "pg_fail_push_rejected"), "PUBLISH_IN_PROGRESS": ("retry", "pg_fail_in_progress"), "PUBLISH_REPO_BUSY": ("retry", "pg_fail_repo_busy"),
            "PUBLISH_CONTENT_CHANGED": ("fix_post", "pg_fail_content_changed"), "PUBLISH_ALREADY_PUSHED": ("info", "pg_fail_already_pushed"), "DUPLICATE_SLUG": ("retry", "pg_fail_duplicate_slug"),
            "DUPLICATE_CONTENT": ("operator", "pg_fail_duplicate_content"), "CHECK_FAILED": ("fix_post", "pg_fail_check_failed"), "SECRET_SHAPE_FOUND": ("fix_post", "pg_fail_secret"),
            "SECRET_IN_TEXT_BLOCKED": ("fix_post", "pg_fail_secret"), "STATUS_TRANSITION_INVALID": ("state", "pg_fail_state"), "CONFIRMATION_REQUIRED": ("internal", "pg_fail_unconfirmed"),
            "EXTERNAL_WRITE_DISABLED": ("off", "pg_fail_off"), "NETWORK_DISABLED": ("off", "pg_fail_off"), "NETWORK_OFFLINE": ("retry", "pg_fail_offline"), "NETWORK_TIMEOUT": ("retry", "pg_fail_offline"),
            "API_RATE_LIMITED": ("wait", "pg_fail_cooldown"), "NET_COOLDOWN": ("wait", "pg_fail_cooldown"), "NET_TLS_FAILED": ("fix_setup", "pg_fail_tls"), "NET_RESPONSE_INVALID": ("retry", "pg_fail_response"),
            "SETTINGS_INVALID": ("operator", "pg_fail_settings"), "CONTENT_NOT_FOUND": ("state", "post_fail_notfound"), "STORE_LOCKED": ("retry", "post_fail_locked"), "STORE_CONFLICT": ("state", "post_fail_stale"),
            "DISK_FULL": ("fix_setup", "post_fail_disk"), "FILE_WRITE_FAILED": ("fix_setup", "post_fail_io"), "FILE_IN_USE": ("fix_setup", "post_fail_io"), "FILE_PATH_TOO_LONG": ("fix_setup", "post_fail_io"),
            "DATA_DIR_UNSAFE": ("fix_setup", "post_fail_io"), "STORE_RECOVERY_PENDING": ("fix_setup", "post_fail_io"), "MIGRATION_BLOCKED": ("fix_setup", "post_fail_io"), "MIGRATION_FAILED": ("fix_setup", "post_fail_io"),
            "STORE_CORRUPT": ("operator", "post_fail_corrupt"), "STORE_VERSION_UNSUPPORTED": ("operator", "post_fail_newer")}      # 서비스 오류 코드 → (화면이 다르게 다룰 종류, 고정 문장 열쇠) — 나머지는 일반 문장
CONTENT_ITEMS = {"_config.yml 의 url": ("operator", "pg_fail_custom_domain"), "공개 설정": ("fix_post", "pg_fail_unpublishable")}      # `CONTENT_INVALID` 는 어느 항목이냐에 따라 문장이 다르다(항목 이름은 고정 낱말)
DEPLOY_SECONDS = 720                                                           # 공개 확인을 기다리는 최대 시간(초) — 진행 막대의 분모일 뿐이다(서비스의 마감은 서비스가 정한다)
_IDLE = threading.Event()                                                      # 켜지 않는 사건 — 기다림 조각을 취소 신호를 보며 쪼개 쓰려고 `wait(조각)` 만 부른다


def config_names(error, limit=CONFIG_NAMES_LIMIT):
    """`사유 == config` 인 거절 오류의 `설정` 칸 — 위험한 설정 줄의 **고정 이름들**이다(값·명령 글·부분 이름은 서비스가 담지 않는다). 그래도 화면 글이 지나가는 한 지점(`rules.shown`)으로 비밀 모양을 가린 한 줄로 줄이고, 비었으면 '이름을 알 수 없어요' 로 둔다. 오류의 세부(`detail`)는 읽지 않는다."""
    names = rules.shown(error.slots.get("설정", ""), limit)
    return names or T["pg_config_unnamed"]


def failure_of(error, *, action="read"):
    """서비스 오류 → 화면용 실패(종류 + 고정 문장 + 진단 코드). `action` 은 어디서 났나(`read`·`plan`·`connect`·`disconnect`·`access`·`publish`·`merge`·`abandon`·`deploy`·`legacy`) — 지금은 문장을 가르지 않는다.
    문장에 들어가는 값은 **고정 이름**뿐이고 입력한 글·경로·주소·계정은 없다."""
    code = error.code
    if code == "PAGES_LOCAL_REPO_INVALID" and error.slots.get("사유") in SHAPE_REASONS:
        return PagesFailure(T["pg_fail_shape"], code=code, kind="folder_shape")
    if code == "PAGES_LOCAL_REPO_INVALID" and error.slots.get("사유") == CONFIG_REASON:
        return PagesFailure(T["pg_fail_config"].format(names=config_names(error, CONFIG_FAILURE_NAMES_LIMIT)), code=code, kind="fix_setup")
    if code == "CONTENT_INVALID":
        kind, key = CONTENT_ITEMS.get(str(error.slots.get("항목", "")), ("internal", "pg_fail_other"))
    else:
        kind, key = FAILURES.get(code, ("internal", "pg_fail_other"))
    return PagesFailure(T[key], code=code, kind=kind)


def plan_info(plan):
    """서비스의 올리기 계획 → 화면의 계획 값. 서비스가 쓴 문장(`actions`)은 가져가지 않는다(명령줄 이름이 섞여 있다) — 구조 값만."""
    return PlanInfo(plan.project_id, rules.shown(plan.title, 120), plan.status, plan.stage, rules.shown(plan.category, 60), plan.lang, int(plan.size_bytes or 0), pr.file_tail(plan.path), plan.branch, rules.shown(plan.expected_url, 300), plan.link)


def cancellable_sleep(progress, cancelled, *, step=1.0, wait=None, clock=None):
    """공개 확인이 기다릴 때마다 부르는 sleep — 대기를 `step`(1초) 조각으로 나눠 조각마다 취소 신호를 보고, 취소됐으면 `JobCancelled` 를 낸다(서비스 안의 `except AppError` 에 걸리지 않고 글 잠금·임시 폴더 정리를 거쳐 나온다).
    기다릴 때마다 `progress(비율, 글)` 로 '몇 번째 기다림·경과 몇 초' 를 알린다. 지금 하고 있는 요청 한 건(총 30초 한도)은 끝까지 가므로 취소가 먹기까지 그만큼 걸릴 수 있다. 시험은 `wait`·`clock` 으로 시간을 대신한다."""
    waiter, now = wait or _IDLE.wait, clock or time.monotonic
    started, count = now(), [0]

    def sleep(seconds):
        if cancelled():
            raise JobCancelled()
        count[0] += 1
        elapsed = max(0, int(now() - started))
        progress(min(0.95, elapsed / DEPLOY_SECONDS), T["pg_deploy_progress"].format(n=count[0], sec=elapsed))
        remaining = float(seconds)
        while remaining > 0:
            if cancelled():
                raise JobCancelled()
            piece = min(float(step), remaining)
            waiter(piece)
            remaining -= piece
        if cancelled():
            raise JobCancelled()
    return sleep


class ServicePagesProvider(PagesProvider):
    sample = False

    def __init__(self, data_dir=None, *, context_factory=None):
        self._data_dir, self._factory = data_dir, context_factory or make_context

    def _context(self, action, **extra):
        """서비스 컨텍스트 — 직접 정한 데이터 폴더가 없거나 파일이면 빈 화면이 아니라 쉬운 안내(홈·설정·글 검토와 같다). 공개 확인만 `sleep=` 을 더 준다."""
        if self._data_dir is not None and not is_folder(self._data_dir):
            raise PagesFailure(T["pg_fail_data_dir"], code="DATA_DIR_NOT_FOUND", kind="fix_setup")
        try:
            return self._factory(data_dir=self._data_dir, **extra)
        except AppError as error:
            raise failure_of(error, action=action) from None

    @staticmethod
    def _invalid(error):
        """읽을 때 나는 설정 문제 셋(저장소가 아님·main 이 아님·설정 파일이 깨짐·폴더 모양)은 오류가 아니라 '폴더를 확인해 주세요' 연결 상태다 — 다른 읽기 실패는 None."""
        code = error.code
        if code == "PAGES_LOCAL_REPO_INVALID":
            if error.slots.get("사유") == CONFIG_REASON:
                return Connection("invalid", problem="config", code=code, names=config_names(error))
            return Connection("invalid", problem="shape" if error.slots.get("사유") in SHAPE_REASONS else "repo", code=code)
        if code == "PAGES_LOCAL_REPO_NOT_MAIN":
            return Connection("invalid", problem="not_main", branch=rules.shown(error.slots.get("브랜치"), 40), code=code)
        if code == "SETTINGS_INVALID":
            return Connection("invalid", problem="settings", code=code)
        return None

    @staticmethod
    def _connected(found):
        return Connection("connected", rules.shown(found.folder, 120), rules.shown(found.branch, 40), bool(found.by_environment))

    # ---- 서비스 부르기 — 서비스 모듈은 쓸 때, 모듈마다 한 곳에서만 가져온다(앱 시작이 서비스 모듈을 불러오지 않는다) ----
    @staticmethod
    def _connection_call(which, ctx, folder=""):
        """연결 서비스(`pages_connect`) 넷."""
        from ..service import pages_connect
        if which == "read":
            return pages_connect.read_connection(ctx.reading_only())
        if which == "connect":
            return pages_connect.connect_folder(ctx, folder)
        if which == "disconnect":
            return pages_connect.disconnect_folder(ctx)
        return pages_connect.check_access(ctx)

    @staticmethod
    def _flow_call(which, ctx, project_id):
        """올리기 서비스(`pages_flow`) 여섯 — 확인(`confirmed`)이 필요한 셋은 부르는 쪽(공개 메서드)이 글자 그대로 `True` 임을 먼저 보았다."""
        from ..service import pages_flow
        if which == "plan":
            return pages_flow.plan_pages_publish(ctx.reading_only(), project_id)
        if which == "publish":
            return pages_flow.run_pages_publish(ctx, project_id, confirmed=True, wait=False)
        if which == "merge":
            return pages_flow.merge_check_pages(ctx, project_id)
        if which == "abandon":
            return pages_flow.abandon_pages_publish(ctx, project_id, confirmed=True)
        if which == "deploy":
            return pages_flow.check_pages_deploy(ctx, project_id)
        return pages_flow.cancel_pages_publish(ctx, project_id, confirmed=True)

    # ---- 읽기(하위 프로세스·접속이 없다) ----
    def load_connection(self, progress, cancelled):
        """연결 정보를 **파일만 읽어** 알려 준다(폴더 글의 모양을 먼저 보고 열기 전에 거절한다)."""
        ctx = self._context("read")
        try:
            found = self._connection_call("read", ctx)
        except AppError as error:
            invalid = self._invalid(error)
            if invalid is not None:
                return invalid
            raise failure_of(error, action="read") from None
        if cancelled():
            raise JobCancelled()
        return Connection("none") if found is None else self._connected(found)

    def plan_publish(self, request, progress, cancelled):
        """올리기 전 점검(아무것도 쓰지 않는다 — 이 PC 의 git 읽기뿐) → 계획의 구조 값."""
        ctx = self._context("plan")
        try:
            plan = self._flow_call("plan", ctx, request.project_id)
        except AppError as error:
            raise failure_of(error, action="plan") from None
        if cancelled():
            raise JobCancelled()
        return plan_info(plan)

    # ---- 쓰기(사용자가 눌렀을 때만) ----
    @staticmethod
    def _require_confirmed(request):
        if request.confirmed is not True:                                       # 1·"yes"·None 같은 느슨한 값은 서비스를 부르지 않는다 — 어댑터가 둘째 겹이다(서비스의 `require_confirmation` 이 셋째)
            raise PagesFailure(T["pg_fail_unconfirmed"], code="CONFIRMATION_REQUIRED", kind="internal")

    def connect(self, request, progress, cancelled):
        ctx = self._context("connect")
        try:
            found = self._connection_call("connect", ctx, request.folder)
        except AppError as error:
            raise failure_of(error, action="connect") from None
        return PagesOutcome("connected", self._connected(found))

    def disconnect(self, request, progress, cancelled):
        self._require_confirmed(request)
        ctx = self._context("disconnect")
        try:
            result = self._connection_call("disconnect", ctx)
        except AppError as error:
            raise failure_of(error, action="disconnect") from None
        return PagesOutcome("disconnected", status="cleared" if result.cleared else "none", by_environment=bool(result.by_environment))

    def check_access(self, progress, cancelled):
        ctx = self._context("access")
        try:
            self._connection_call("access", ctx)
        except AppError as error:
            raise failure_of(error, action="access") from None
        return PagesOutcome("access_ok")

    def publish(self, request, progress, cancelled):
        self._require_confirmed(request)
        ctx = self._context("publish")
        try:
            report = self._flow_call("publish", ctx, request.project_id)
        except AppError as error:
            raise failure_of(error, action="publish") from None
        if report.status == st.PUBLISHED:
            return PagesOutcome("already_published", status=report.status)
        if report.status == st.PUSHED:
            return PagesOutcome("merged", status=report.status)
        plan = PlanInfo(report.project_id, rules.shown(report.plan.title, 120), report.status, report.plan.stage, rules.shown(report.plan.category, 60), report.plan.lang, int(report.plan.size_bytes or 0),
                        pr.file_tail(report.plan.path), report.branch or report.plan.branch, rules.shown(report.url, 300), report.link or report.plan.link)
        return PagesOutcome("published", plan=plan, status=report.status)

    def merge_check(self, request, progress, cancelled):
        """병합 확인 — 결과는 서비스가 돌려준 **구조 값**(`status`)만 읽는다: 올림이면 병합됨(이미 확인한 글도 같다), 공개됨이면 이미 공개됨, 그 밖은 아직."""
        ctx = self._context("merge")
        try:
            report = self._flow_call("merge", ctx, request.project_id)
        except AppError as error:
            raise failure_of(error, action="merge") from None
        kind = "merged" if report.status == st.PUSHED else "already_published" if report.status == st.PUBLISHED else "not_merged"
        return PagesOutcome(kind, status=report.status)

    def abandon(self, request, progress, cancelled):
        self._require_confirmed(request)
        ctx = self._context("abandon")
        try:
            report = self._flow_call("abandon", ctx, request.project_id)
        except AppError as error:
            raise failure_of(error, action="abandon") from None
        return PagesOutcome("abandoned", status=report.status)

    def check_deploy(self, request, progress, cancelled):
        """공개 주소 확인(최대 12분) — **취소할 수 있는 sleep** 을 컨텍스트에 넣는다(`make_context(sleep=…)`). 취소하면 `JobCancelled` 가 이 함수 밖으로 나가고 서비스의 상태는 그대로다."""
        ctx = self._context("deploy", sleep=cancellable_sleep(progress, cancelled))
        try:
            report = self._flow_call("deploy", ctx, request.project_id)
        except AppError as error:
            raise failure_of(error, action="deploy") from None
        if report.status == st.PUBLISHED and report.verified:
            return PagesOutcome("deployed", status=report.status, url=rules.shown(report.url, 300))
        return PagesOutcome("deploy_waiting", status=report.status)

    def cancel_legacy(self, request, progress, cancelled):
        self._require_confirmed(request)
        ctx = self._context("legacy")
        try:
            report = self._flow_call("legacy", ctx, request.project_id)
        except AppError as error:
            raise failure_of(error, action="legacy") from None
        return PagesOutcome("legacy_cancelled", status=report.status)


__all__ = ["ServicePagesProvider", "cancellable_sleep", "failure_of", "plan_info"]
