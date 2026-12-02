"""'GitHub 에 글 올리기'(Pages) 화면의 가짜 공급자 — `--sample`·시험·사진이 쓴다. **메모리에서만** 일한다: 파일·보관소·서비스·git·네트워크를 부르지 않으므로 올리기·병합 확인·공개 확인을 눌러도 아무 곳에도 가지 않는다
(UI1C-PAGES B1, 결정 D-924 — 이 가짜는 시험과 `app_state.py` 의 기본값에서만 만들어지고 진짜 앱에서는 `ServicePagesProvider` 가 대신한다).

진짜 어댑터와 **같은 값 객체·같은 규칙**을 쓴다(`FakeMatchesRealTest` 가 같은 장면에서 두 공급자가 컨트롤러 뷰모델에 같은 것을 내는지 견준다 — 가짜가 거짓말하지 않는다는 증거). 글 상태는 시험이 `statuses` 에 넣어 두고
쓰기 메서드가 서비스의 전이표와 같은 방향으로만 옮긴다(승인됨 → 병합 기다리는 중 → 올림 → 공개됨). 확인 인자(`confirmed`)가 글자 그대로 `True` 가 아니면 아무것도 하지 않는다.
"""
from __future__ import annotations

from ...content import status as st
from .jobs import JobCancelled
from .pages import Connection, PagesFailure, PagesOutcome, PagesProvider, PlanInfo
from .text import T

FAKE_BRANCH = "desktop/post-20261102-103012-0a1b2c3d"
FAKE_FILE = "2026-11-02-KR-103012.md"
FAKE_LINK = "https://example.invalid/compare/main..." + FAKE_BRANCH + "?expand=1"
FAKE_URL = "https://example.invalid/chanceblog/posts/2026/11/02/KR-103012/"
FAKE_FOLDER = "C:\\예시\\chanceblog"


def _shape_bad(text):
    """이 PC 의 보통 폴더 모양이 아닌 글(네트워크 경로·주소·장치) — 서비스의 모양 검사의 작은 흉내다(가짜는 서비스를 가져올 수 없다)."""
    probe = str(text).replace("/", "\\")
    return probe.startswith("\\\\") or "://" in probe or any(ord(ch) < 32 for ch in probe) or len(probe) > 1024


class FakePagesProvider(PagesProvider):
    sample = True

    def __init__(self, *, connected=True, folder=FAKE_FOLDER):
        self.folder = folder if connected else ""
        self.problem = ""                                     # 시험이 '폴더를 확인해 주세요' 를 흉내 낼 때 `repo`·`not_main`·`settings`·`shape`·`config`
        self.statuses = {}                                    # 글 번호 → Pages 상태(시험이 넣는다)
        self.titles = {}
        self.calls = []                                       # (메서드 이름, 부른 스레드 이름)
        self.fail = {}                                        # 메서드 이름 → 일부러 낼 `PagesFailure`
        self.merged = set()                                   # GitHub 에서 병합했다고 시험이 표시한 글
        self.open_after = 1                                   # 공개 주소가 이 번째 확인부터 열린다
        self.deploy_tries = {}
        self.by_environment = False

    def _note(self, name):
        import threading
        self.calls.append((name, threading.current_thread().name))
        failure = self.fail.get(name)
        if failure is not None:
            raise failure

    def _connected(self):
        return bool(self.folder) and not self.problem

    def _title(self, project_id):
        return self.titles.get(project_id, "예시 글")

    def _plan(self, project_id, stage):
        return PlanInfo(project_id, self._title(project_id), self.statuses.get(project_id, ""), stage, "경제·일", "ko", 4096, FAKE_FILE, FAKE_BRANCH, FAKE_URL, FAKE_LINK if stage in ("branch", "merge_check") else "", sample=True)

    # ---- 읽기 ----
    def load_connection(self, progress, cancelled):
        self._note("load_connection")
        if self.problem:
            return Connection("invalid", problem=self.problem, branch="other" if self.problem == "not_main" else "", code="PAGES_LOCAL_REPO_INVALID", sample=True, names="core.fsmonitor, credential.helper" if self.problem == "config" else "")
        if not self.folder:
            return Connection("none", sample=True)
        return Connection("connected", self.folder, "main", self.by_environment, sample=True)

    def plan_publish(self, request, progress, cancelled):
        self._note("plan_publish")
        if not self._connected():
            raise PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")
        status = self.statuses.get(request.project_id)
        if status == st.APPROVED:
            return self._plan(request.project_id, "branch")
        if status == st.MERGE_PENDING:
            return self._plan(request.project_id, "merge_check")
        raise PagesFailure(T["pg_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")

    # ---- 쓰기 ----
    def connect(self, request, progress, cancelled):
        self._note("connect")
        if not isinstance(request.folder, str) or not request.folder.strip() or _shape_bad(request.folder):
            raise PagesFailure(T["pg_fail_shape"], code="PAGES_LOCAL_REPO_INVALID", kind="folder_shape")
        self.folder, self.problem = request.folder, ""
        return PagesOutcome("connected", Connection("connected", request.folder, "main", self.by_environment, sample=True))

    def disconnect(self, request, progress, cancelled):
        self._note("disconnect")
        if request.confirmed is not True:
            raise PagesFailure(T["pg_fail_unconfirmed"], code="CONFIRMATION_REQUIRED", kind="internal")
        cleared = bool(self.folder)
        self.folder, self.problem = "", ""
        return PagesOutcome("disconnected", status="cleared" if cleared else "none", by_environment=self.by_environment)

    def check_access(self, progress, cancelled):
        self._note("check_access")
        if not self._connected():
            raise PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")
        return PagesOutcome("access_ok")

    def publish(self, request, progress, cancelled):
        self._note("publish")
        if request.confirmed is not True:
            raise PagesFailure(T["pg_fail_unconfirmed"], code="CONFIRMATION_REQUIRED", kind="internal")
        if not self._connected():
            raise PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")
        if self.statuses.get(request.project_id) != st.APPROVED:
            raise PagesFailure(T["pg_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        pending = sum(1 for status in self.statuses.values() if status == st.MERGE_PENDING)
        if pending >= 3:
            raise PagesFailure(T["pg_fail_merge_limit"], code="PAGES_MERGE_LIMIT", kind="operator")
        self.statuses[request.project_id] = st.MERGE_PENDING
        return PagesOutcome("published", plan=self._plan(request.project_id, "merge_check"), status=st.MERGE_PENDING)

    def merge_check(self, request, progress, cancelled):
        self._note("merge_check")
        if not self._connected():
            raise PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")
        status = self.statuses.get(request.project_id)
        if status == st.PUBLISHED:
            return PagesOutcome("already_published", status=st.PUBLISHED)
        if status == st.PUSHED:
            return PagesOutcome("merged", status=st.PUSHED)                        # 이미 병합을 확인한 글 — 병합됨과 같은 한 문장(`PUSHED` 한 값으로 판정한다)
        if status != st.MERGE_PENDING:
            raise PagesFailure(T["pg_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        if request.project_id in self.merged:
            self.statuses[request.project_id] = st.PUSHED
            return PagesOutcome("merged", status=st.PUSHED)
        return PagesOutcome("not_merged", status=st.MERGE_PENDING)

    def abandon(self, request, progress, cancelled):
        self._note("abandon")
        if request.confirmed is not True:
            raise PagesFailure(T["pg_fail_unconfirmed"], code="CONFIRMATION_REQUIRED", kind="internal")
        if self.statuses.get(request.project_id) != st.MERGE_PENDING:
            raise PagesFailure(T["pg_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        self.statuses[request.project_id] = st.PUBLISH_FAILED
        return PagesOutcome("abandoned", status=st.PUBLISH_FAILED)

    def check_deploy(self, request, progress, cancelled):
        self._note("check_deploy")
        if not self._connected():
            raise PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")
        if self.statuses.get(request.project_id) != st.PUSHED:
            raise PagesFailure(T["pg_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        tries = self.deploy_tries[request.project_id] = self.deploy_tries.get(request.project_id, 0) + 1
        progress(0.1, T["pg_deploy_progress"].format(n=1, sec=10))
        if cancelled():
            raise JobCancelled()
        if tries >= self.open_after:
            self.statuses[request.project_id] = st.PUBLISHED
            return PagesOutcome("deployed", status=st.PUBLISHED, url=FAKE_URL)
        return PagesOutcome("deploy_waiting", status=st.PUSHED)

    def cancel_legacy(self, request, progress, cancelled):
        self._note("cancel_legacy")
        if request.confirmed is not True:
            raise PagesFailure(T["pg_fail_unconfirmed"], code="CONFIRMATION_REQUIRED", kind="internal")
        if self.statuses.get(request.project_id) != st.COMMITTED:
            raise PagesFailure(T["pg_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        self.statuses[request.project_id] = st.PUBLISH_FAILED
        return PagesOutcome("legacy_cancelled", status=st.PUBLISH_FAILED)


__all__ = ["FAKE_BRANCH", "FAKE_FILE", "FAKE_FOLDER", "FAKE_LINK", "FAKE_URL", "FakePagesProvider"]
