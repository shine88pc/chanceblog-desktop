"""새 어댑터 `ui/pages_adapter.py` 를 **진짜 서비스**(로컬 bare 저장소 + 진짜 git + 가짜 요청기·가짜 시계)로 돌린다(UI1C-PAGES B1, 결정 D-923·D-924·D-925·D-927, 설계서 UI1C 6-4 의 `PagesAdapterRealServiceTest`·`PagesAdapterFailureTest`·`PagesDeployCancelTest`·
`PagesFakeMatchesRealTest`·`PagesProductionWiringTest`). 스위치는 시험에서만 임시로 열고(`setUpModule`) 네트워크·진짜 GitHub 는 한 번도 쓰지 않는다.

지키는 것: ① 올리기는 원격 `main` 을 한 바이트도 움직이지 않고 새 가지 하나만 올린다 — 어떤 열기 함수도 불리지 않는다 ② 확인이 글자 그대로 `True` 가 아니면 서비스를 부르지 않는다(원격·글 상태 불변)
③ 병합 확인·병합 안 함·공개 확인의 결과는 서비스의 **구조 값**만 읽고 서비스가 쓴 문장(`notes`·`next_steps`)은 화면에 나가지 않는다 ④ 공개 확인은 **취소할 수 있는 sleep** 으로 돌고 취소하면 상태·잠금이 그대로다(요청 모양 회전이 살아 있다)
⑤ 모든 서비스 오류는 종류별 고정 문장이 되고 입력한 글·경로는 새지 않는다 ⑥ 가짜 공급자가 같은 장면에서 같은 화면을 낸다 ⑦ 진짜 앱에 가짜 공급자가 붙지 않는다.
"""
import ast
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import capability_support as cs  # noqa: E402
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402
from test_service_pages_git import GitBase  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import pages_connect, pages_flow  # noqa: E402
from chanceblog_desktop.service.context import make_context  # noqa: E402
from chanceblog_desktop.ui import pages_adapter  # noqa: E402
from chanceblog_desktop.ui.adapters import ServiceHomeProvider  # noqa: E402
from chanceblog_desktop.ui.core import pages_fake, pages_rules as pr, text  # noqa: E402
from chanceblog_desktop.ui.core.app_state import AppState  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobCancelled, JobRunner  # noqa: E402
from chanceblog_desktop.ui.core.open_state import OpenState  # noqa: E402
from chanceblog_desktop.ui.core.pages import (AbandonRequest, ConnectRequest, DeployRequest, DisconnectRequest, LegacyCancelRequest, MergeCheckRequest, PagesFailure, PlanRequest, PublishRequest)  # noqa: E402
from chanceblog_desktop.ui.core.pages_fake import FakePagesProvider  # noqa: E402
from chanceblog_desktop.ui.core.pages_view import PagesController  # noqa: E402
from chanceblog_desktop.ui.core.posts import PAGES, PlatformStatus, PostDetail, PostPreview, PreviewBlock  # noqa: E402
from chanceblog_desktop.ui.pages_adapter import ServicePagesProvider  # noqa: E402

T = text.T
UI = ROOT / "src" / "chanceblog_desktop" / "ui"
PROGRESS = lambda *args: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
CANARY = "CANARY_" + "문장" + "_PG"
BS = chr(92)


def setUpModule():
    ss.external_write_on()


def tearDownModule():
    ss.external_write_off()


class RealBase(GitBase):
    """로컬 bare 저장소 위의 진짜 서비스 — 어댑터는 시험의 컨텍스트(진짜 git 을 spy 로 감싼 것)를 그대로 받는다."""

    def setUp(self):
        super().setUp()
        self.ctx.workspace.ensure()
        self.pieces, self.wait_hook = [], None
        self.provider = ServicePagesProvider(str(self.ctx.workspace.root), context_factory=self.factory)
        patcher = mock.patch.object(pages_adapter._IDLE, "wait", self.fake_wait)
        patcher.start()
        self.addCleanup(patcher.stop)

    def factory(self, data_dir=None, **extra):
        """어댑터가 컨텍스트를 만들 때 부르는 공장 — 공개 확인이 넣는 sleep(`sleep=`)은 백엔드의 기다림 함수가 된다(`make_context(sleep=…)` 와 같은 길)."""
        if "sleep" in extra:
            self.backend.sleep = extra["sleep"]
        return self.ctx

    def fake_wait(self, piece):
        """1초 조각을 진짜로 자지 않고 가짜 시계만 앞으로 간다 — 몇 번째 조각인지 적고 시험이 걸어 둔 갈고리(취소)를 부른다."""
        self.pieces.append(piece)
        self.world.now += piece
        if self.wait_hook is not None:
            self.wait_hook(len(self.pieces))

    def network_calls(self):
        return [call for call in self.spy.calls if call[0] in ("fetch", "push", "ls-remote", "pull", "clone")]

    def merged_post(self):
        pid = self.approved()
        pages_flow.run_pages_publish(self.ctx, pid, confirmed=True)
        self.merge_into_main(pid)
        pages_flow.merge_check_pages(self.ctx, pid)
        return pid

    def status(self, project_id):
        return ss.status_of(self.ctx, project_id)


class PagesAdapterRealServiceTest(RealBase):
    def test_1_the_connection_reads_as_connected_and_the_plan_has_the_fields_the_confirmation_shows(self):
        pid = self.approved()
        found = self.provider.load_connection(PROGRESS, NEVER)
        self.assertEqual((found.state, found.branch, found.by_environment), ("connected", "main", False))
        self.assertIn(self.work.name, found.folder)
        self.spy.calls.clear()
        plan = self.provider.plan_publish(PlanRequest(pid), PROGRESS, NEVER)
        self.assertEqual((plan.project_id, plan.stage, plan.category, plan.lang, plan.file_name), (pid, "branch", "경제·일", "ko", "2026-11-02-KR-103012.md"))
        self.assertTrue(pr.BRANCH.fullmatch(plan.branch))
        self.assertEqual(plan.expected_url, ss.KO_URL)
        self.assertTrue(plan.link and plan.size_bytes > 1000)
        self.assertEqual(self.network_calls(), [], "계획은 원격에 닿지 않는다 — 이 PC 의 git 읽기뿐이다")
        lines = pr.confirm_lines(plan, detail_of(st.APPROVED, pid), 0)
        self.assertEqual(len(lines), 9)
        self.assertEqual(lines[4], f"새 가지: {plan.branch}")

    def test_2_a_confirmed_publish_moves_the_remote_main_not_a_byte_and_opens_nothing(self):
        pid = self.approved()
        self.spy.calls.clear()
        with og.Tripwire(allow=("subprocess",)) as wire:
            outcome = self.provider.publish(PublishRequest(pid, True), PROGRESS, NEVER)
        self.assertEqual(wire.calls, [], "소켓·웹 클라이언트·브라우저 열기·운영체제 실행이 하나도 없다")
        self.assertEqual((outcome.kind, outcome.status), ("published", st.MERGE_PENDING))
        self.assertEqual(self.status(pid), st.MERGE_PENDING)
        self.assertEqual(self.remote_main(), self.main0, "원격 main 은 한 바이트도 움직이지 않았다")
        branch, _commit = self.branch_of(pid)
        self.assertEqual(sorted(self.remote_branches()), sorted(["main", branch]))
        self.assertEqual(outcome.plan.branch, branch)
        self.assertTrue(outcome.plan.link.startswith("https://github.com/") or outcome.plan.link, "비교 주소가 글자로 있다")
        pushes = [call for call in self.spy.calls if call[0] == "push"]
        self.assertEqual(len(pushes), 1)
        self.assertFalse([part for part in pushes[0] if part in ("--force", "-f", "main") or part.endswith(":main") or part.endswith("/main")], "main 으로 올리는 인자가 없다")

    def test_3_a_request_that_is_not_literally_confirmed_never_reaches_the_service(self):
        pid = self.approved()
        self.spy.calls.clear()
        for value in (False, 1, "yes", "True", None, [True], 1.0):
            for method, request in (("publish", PublishRequest(pid, value)), ("abandon", AbandonRequest(pid, value)), ("cancel_legacy", LegacyCancelRequest(pid, value)), ("disconnect", DisconnectRequest(value))):
                with self.subTest(value=value, method=method):
                    with self.assertRaises(PagesFailure) as caught:
                        getattr(self.provider, method)(request, PROGRESS, NEVER)
                    self.assertEqual((caught.exception.code, caught.exception.kind), ("CONFIRMATION_REQUIRED", "internal"))
        self.assertEqual(self.spy.calls, [])
        self.assertEqual((self.status(pid), self.remote_main(), self.remote_branches()), (st.APPROVED, self.main0, ["main"]))
        self.assertTrue(pages_connect.read_connection(self.ctx).folder, "연결도 그대로다")

    def test_4_the_merge_check_says_not_yet_then_merged_and_the_same_for_a_post_that_was_already_checked(self):
        pid = self.approved()
        pages_flow.run_pages_publish(self.ctx, pid, confirmed=True)
        first = self.provider.merge_check(MergeCheckRequest(pid), PROGRESS, NEVER)
        self.assertEqual((first.kind, self.status(pid)), ("not_merged", st.MERGE_PENDING))
        self.merge_into_main(pid)
        second = self.provider.merge_check(MergeCheckRequest(pid), PROGRESS, NEVER)
        self.assertEqual((second.kind, self.status(pid)), ("merged", st.PUSHED))
        third = self.provider.merge_check(MergeCheckRequest(pid), PROGRESS, NEVER)
        self.assertEqual((third.kind, self.status(pid)), ("merged", st.PUSHED), "이미 올림인 글에 눌러도 같은 화면(I-1)")

    def test_4b_a_different_merged_content_is_an_operator_failure_and_the_post_stays_pending(self):
        pid = self.approved()
        pages_flow.run_pages_publish(self.ctx, pid, confirmed=True)
        with mock.patch.object(pages_flow, "merge_check_pages", side_effect=AppError("PAGES_MERGE_DIFFERENT", {"파일": ss.KO_PATH})):
            with self.assertRaises(PagesFailure) as caught:
                self.provider.merge_check(MergeCheckRequest(pid), PROGRESS, NEVER)
        self.assertEqual((caught.exception.code, caught.exception.kind), ("PAGES_MERGE_DIFFERENT", "operator"))
        self.assertEqual(caught.exception.user_message, T["pg_fail_merge_different"])
        self.assertEqual(self.status(pid), st.MERGE_PENDING)

    def test_5_giving_up_marks_the_post_failed_and_leaves_the_pushed_branch_and_main_alone(self):
        pid = self.approved()
        pages_flow.run_pages_publish(self.ctx, pid, confirmed=True)
        branch, commit = self.branch_of(pid)
        outcome = self.provider.abandon(AbandonRequest(pid, True), PROGRESS, NEVER)
        self.assertEqual((outcome.kind, outcome.status, self.status(pid)), ("abandoned", st.PUBLISH_FAILED, st.PUBLISH_FAILED))
        self.assertEqual(ss.git(self.origin, "rev-parse", branch), commit, "올려 둔 가지는 그대로 남는다")
        self.assertEqual(self.remote_main(), self.main0)

    def test_6_the_deploy_check_opens_the_post_and_a_closed_site_waits_with_the_state_kept(self):
        pid = self.merged_post()
        self.world.open_after = 1
        done = self.provider.check_deploy(DeployRequest(pid), PROGRESS, NEVER)
        self.assertEqual((done.kind, done.status, self.status(pid)), ("deployed", st.PUBLISHED, st.PUBLISHED))
        self.assertEqual(done.url, ss.KO_URL)
        pid2 = self.approved(title="다른 제목의 글", text=ss.ko_text(2000, "다른 글"))
        self.use(ss.Spy(), ss.FakeWorld(open_after=10 ** 6))
        self.provider = ServicePagesProvider(str(self.ctx.workspace.root), context_factory=self.factory)
        pages_flow.run_pages_publish(self.ctx, pid2, confirmed=True)
        self.merge_into_main(pid2)
        pages_flow.merge_check_pages(self.ctx, pid2)
        waiting = self.provider.check_deploy(DeployRequest(pid2), PROGRESS, NEVER)
        self.assertEqual((waiting.kind, self.status(pid2)), ("deploy_waiting", st.PUSHED))
        self.assertTrue(self.pieces and max(self.pieces) <= 1.0, "기다림은 1초 조각으로 나뉘어 있다")
        self.assertGreater(sum(self.pieces), 600, "열두 번째 분 가까이까지 기다렸다(가짜 시계)")

    def test_8_the_legacy_cancel_and_the_abandon_say_state_when_the_post_is_not_in_the_right_state(self):
        pid = self.approved()
        for method, request in (("cancel_legacy", LegacyCancelRequest(pid, True)), ("abandon", AbandonRequest(pid, True))):
            with self.subTest(method=method):
                with self.assertRaises(PagesFailure) as caught:
                    getattr(self.provider, method)(request, PROGRESS, NEVER)
                self.assertEqual(caught.exception.kind, "state")
        with self.assertRaises(PagesFailure) as caught:
            self.provider.cancel_legacy(LegacyCancelRequest("ffffffff", True), PROGRESS, NEVER)
        self.assertEqual(caught.exception.kind, "state")
        self.assertEqual(self.status(pid), st.APPROVED)

    def test_9_wrong_input_gets_a_fixed_sentence_and_no_exception_leaks(self):
        pid = self.approved()
        with self.assertRaises(PagesFailure) as caught:
            self.provider.plan_publish(PlanRequest("ffffffff"), PROGRESS, NEVER)
        self.assertEqual(caught.exception.kind, "state")
        self.ctx.settings.clear_repo_path()
        for call in (lambda: self.provider.plan_publish(PlanRequest(pid), PROGRESS, NEVER), lambda: self.provider.check_access(PROGRESS, NEVER), lambda: self.provider.publish(PublishRequest(pid, True), PROGRESS, NEVER)):
            with self.assertRaises(PagesFailure) as caught:
                call()
            self.assertEqual((caught.exception.kind, caught.exception.user_message), ("fix_setup", T["pg_fail_repo_invalid"]))
        self.assertEqual(self.provider.load_connection(PROGRESS, NEVER).state, "none")
        with mock.patch.object(pages_flow, "plan_pages_publish", side_effect=AppError("PAGES_MERGE_LIMIT")):
            with self.assertRaises(PagesFailure) as caught:
                self.provider.plan_publish(PlanRequest(pid), PROGRESS, NEVER)
        self.assertEqual((caught.exception.kind, caught.exception.user_message), ("operator", T["pg_fail_merge_limit"]))

    def test_connect_check_access_and_disconnect_work_through_the_adapter(self):
        self.ctx.settings.clear_repo_path()
        self.assertEqual(self.provider.load_connection(PROGRESS, NEVER).state, "none")
        connected = self.provider.connect(ConnectRequest(str(self.work)), PROGRESS, NEVER)
        self.assertEqual((connected.kind, connected.connection.state, connected.connection.branch), ("connected", "connected", "main"))
        before = (self.remote_main(), self.remote_branches())
        self.assertEqual(self.provider.check_access(PROGRESS, NEVER).kind, "access_ok")
        self.assertEqual((self.remote_main(), self.remote_branches()), before)
        gone = self.provider.disconnect(DisconnectRequest(True), PROGRESS, NEVER)
        self.assertEqual((gone.kind, gone.status), ("disconnected", "cleared"))
        again = self.provider.disconnect(DisconnectRequest(True), PROGRESS, NEVER)
        self.assertEqual(again.status, "none")

    def test_a_settings_text_that_is_not_an_ordinary_folder_reads_as_the_folder_check_state_without_opening_it(self):
        for text_in, problem in ((BS * 2 + "서버" + BS + "공유", "shape"), ("https://서버/x", "shape")):
            with self.subTest(text=text_in):
                self.ctx.settings.save_repo_path(text_in)
                with mock.patch.object(pages_connect.external, "inspect_folder", side_effect=AssertionError("폴더를 열었다")):
                    found = self.provider.load_connection(PROGRESS, NEVER)
                self.assertEqual((found.state, found.problem), ("invalid", problem))
        self.ctx.settings.save_repo_path(str(self.tmp / "없는 폴더"))
        self.assertEqual(self.provider.load_connection(PROGRESS, NEVER).problem, "repo")
        self.ctx.settings.save_repo_path(str(self.work))
        ss.git(self.work, "checkout", "-q", "-b", "other")
        found = self.provider.load_connection(PROGRESS, NEVER)
        self.assertEqual((found.problem, found.branch), ("not_main", "other"))

    def test_loading_the_connection_and_the_plan_do_not_write_anything_in_the_data_folder(self):
        pid = self.approved()
        before = ss.tree_snapshot(self.ctx.workspace.root)
        self.provider.load_connection(PROGRESS, NEVER)
        self.provider.plan_publish(PlanRequest(pid), PROGRESS, NEVER)
        self.assertEqual(ss.tree_snapshot(self.ctx.workspace.root), before)


class PagesDeployCancelTest(RealBase):
    """공개 확인의 취소 — 한 번의 긴 호출 안에서 대기를 쪼개 취소를 본다(짧은 마감을 되풀이하지 않는다 — 요청 모양 회전이 살아 있다)."""

    def setUp(self):
        super().setUp()
        self.pid = self.merged_post()
        self.use(self.spy, ss.FakeWorld(open_after=10 ** 6))
        self.provider = ServicePagesProvider(str(self.ctx.workspace.root), context_factory=self.factory)

    def test_a_cancel_at_the_third_piece_ends_the_call_with_the_state_and_the_lock_untouched(self):
        flag = {"on": False}
        self.wait_hook = lambda count: flag.update(on=count >= 25)
        with self.assertRaises(JobCancelled):
            self.provider.check_deploy(DeployRequest(self.pid), PROGRESS, lambda: flag["on"])
        self.assertEqual(self.status(self.pid), st.PUSHED, "상태는 올림 그대로")
        self.assertEqual(len(self.pieces), 25)
        self.assertTrue(max(self.pieces) <= 1.0)
        self.world.open_after = 1
        self.wait_hook = None
        done = self.provider.check_deploy(DeployRequest(self.pid), PROGRESS, NEVER)
        self.assertEqual((done.kind, self.status(self.pid)), ("deployed", st.PUBLISHED), "잠금이 풀려 같은 단추로 이어 마친다(PUBLISH_IN_PROGRESS 가 아니다)")

    def test_the_request_shape_rotates_between_attempts_so_the_cache_hiding_trick_is_alive(self):
        flag = {"on": False}
        self.wait_hook = lambda count: flag.update(on=count >= 80)
        with self.assertRaises(JobCancelled):
            self.provider.check_deploy(DeployRequest(self.pid), PROGRESS, lambda: flag["on"])
        mine = [url for url in self.world.requests if "KR-103012" in url]
        self.assertGreaterEqual(len(mine), 3, "한 호출 안에서 여러 번 시도했다")
        self.assertGreaterEqual(len(set(mine)), 2, "시도마다 요청 모양이 돌아간다 — 짧은 마감을 되풀이하면 첫 모양만 되풀이된다")

    def test_the_progress_line_counts_the_waits_and_the_seconds_and_stays_inside_the_twelve_minutes(self):
        seen = []
        flag = {"on": False}
        self.wait_hook = lambda count: flag.update(on=count >= 30)
        with self.assertRaises(JobCancelled):
            self.provider.check_deploy(DeployRequest(self.pid), lambda fraction, line: seen.append((fraction, line)), lambda: flag["on"])
        self.assertTrue(seen)
        self.assertTrue(all(0 <= fraction <= 0.95 for fraction, _line in seen))
        self.assertIn("1번째 기다림", seen[0][1])
        self.assertTrue(all("최대 12분" in line for _fraction, line in seen))

    def test_cancelling_before_the_first_wait_ends_without_a_wait(self):
        with self.assertRaises(JobCancelled):
            pages_adapter.cancellable_sleep(PROGRESS, lambda: True)(10)

    def test_the_sleeper_cuts_the_wait_in_one_second_pieces_and_the_last_piece_may_be_shorter(self):
        waited = []
        pages_adapter.cancellable_sleep(PROGRESS, NEVER, wait=waited.append)(2.5)
        self.assertEqual(waited, [1.0, 1.0, 0.5])
        waited.clear()
        pages_adapter.cancellable_sleep(PROGRESS, NEVER, wait=waited.append, step=0.5)(1)
        self.assertEqual(waited, [0.5, 0.5])

    def test_a_cancel_that_arrives_after_the_last_piece_is_still_seen_before_the_service_goes_on(self):
        flag = {"on": False}

        def wait(piece):
            flag["on"] = True
        with self.assertRaises(JobCancelled):
            pages_adapter.cancellable_sleep(PROGRESS, lambda: flag["on"], wait=wait)(1)


def detail_of(status, project_id="p1", revision=1, url=""):
    blocks = (PreviewBlock("paragraph", "첫 문단"), PreviewBlock("paragraph", "둘째 문단"))
    return PostDetail(project_id, "글", revision, "", "", (PlatformStatus(PAGES, status, revision, True, "", url, ""),), PostPreview(blocks, 2, 10, 0, 0, False))


class PagesAdapterFailureTest(unittest.TestCase):
    """서비스 오류 → 종류별 고정 문장 — 입력한 글·경로·서비스가 쓴 문장은 화면에 나가지 않는다."""

    def provider(self, **kwargs):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return ServicePagesProvider(tmp.name, context_factory=lambda data_dir=None, **extra: mock.Mock(reading_only=lambda: mock.Mock()))

    def test_every_known_code_gets_its_kind_and_its_fixed_sentence_and_the_unknown_gets_the_general_one(self):
        for code, (kind, key) in pages_adapter.FAILURES.items():
            with self.subTest(code=code):
                failure = pages_adapter.failure_of(AppError(code, {"브랜치": CANARY}, detail=CANARY), action="read")
                self.assertEqual((failure.kind, failure.user_message, failure.code), (kind, T[key], AppError(code).code))
                self.assertNotIn(CANARY, failure.user_message)
        unknown = pages_adapter.failure_of(AppError("NO_SUCH_CODE_EVER", detail=CANARY))
        self.assertEqual((unknown.kind, unknown.user_message), ("internal", T["pg_fail_other"]))

    def test_the_content_invalid_code_is_told_apart_by_its_item_name_only(self):
        domain = pages_adapter.failure_of(AppError("CONTENT_INVALID", {"항목": "_config.yml 의 url"}, detail=CANARY))
        hidden = pages_adapter.failure_of(AppError("CONTENT_INVALID", {"항목": "공개 설정"}, detail=CANARY))
        other = pages_adapter.failure_of(AppError("CONTENT_INVALID", {"항목": CANARY}, detail=CANARY))
        self.assertEqual([(item.kind, item.user_message) for item in (domain, hidden, other)], [("operator", T["pg_fail_custom_domain"]), ("fix_post", T["pg_fail_unpublishable"]), ("internal", T["pg_fail_other"])])
        self.assertNotIn(CANARY, " ".join(item.user_message for item in (domain, hidden, other)))

    def test_a_folder_rejected_for_its_shape_is_its_own_kind(self):
        for reason in ("length", "control", "network", "url"):
            failure = pages_adapter.failure_of(pages_connect.FolderRejected(reason))
            self.assertEqual((failure.kind, failure.user_message), ("folder_shape", T["pg_fail_shape"]), reason)
        plain = pages_adapter.failure_of(AppError("PAGES_LOCAL_REPO_INVALID"))
        self.assertEqual((plain.kind, plain.user_message), ("fix_setup", T["pg_fail_repo_invalid"]))

    def test_every_sentence_is_in_the_screen_table_and_none_has_a_command_name_or_a_code(self):
        for _code, (kind, key) in pages_adapter.FAILURES.items():
            self.assertIn(key, T)
            self.assertNotRegex(T[key], r"[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+|merge-check|check-deploy|--yes|abandon ")

    def test_the_service_sentences_notes_and_next_steps_never_reach_the_outcome(self):
        """서비스가 돌려준 보고서의 `notes`·`steps`·`next_steps` 에 카나리 문장을 심어도 화면 값에는 없다."""
        report = mock.Mock(status=st.MERGE_PENDING, project_id="p", steps=(CANARY,), notes=(CANARY,), next_steps=(CANARY,), verified=False, pending_verification=True, url="https://example.invalid/a/", link="https://example.invalid/c", branch="desktop/post-20261102-103012-0a1b2c3d")
        report.plan = mock.Mock(title="제목", category="분야", lang="ko", size_bytes=10, path="a/b.md", stage="branch", branch="desktop/post-20261102-103012-0a1b2c3d", link="https://example.invalid/c")
        provider = ServicePagesProvider(tempfile.gettempdir(), context_factory=lambda data_dir=None, **extra: mock.Mock())
        with mock.patch.object(pages_flow, "run_pages_publish", return_value=report), mock.patch.object(pages_flow, "merge_check_pages", return_value=report), mock.patch.object(pages_flow, "check_pages_deploy", return_value=report):
            outcomes = [provider.publish(PublishRequest("p", True), PROGRESS, NEVER), provider.merge_check(MergeCheckRequest("p"), PROGRESS, NEVER), provider.check_deploy(DeployRequest("p"), PROGRESS, NEVER)]
        for outcome in outcomes:
            self.assertNotIn(CANARY, repr(vars(outcome)) + repr(vars(outcome.plan) if outcome.plan else ""))
        self.assertEqual([item.kind for item in outcomes], ["published", "not_merged", "deploy_waiting"])

    def test_a_missing_or_file_data_folder_gives_the_data_folder_sentence_before_any_service_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocked = Path(tmp) / "파일"
            blocked.write_text("x", encoding="utf-8")
            for place in (str(Path(tmp) / "없는 폴더"), str(blocked)):
                provider = ServicePagesProvider(place, context_factory=lambda **kwargs: self.fail("서비스 컨텍스트를 만들었다"))
                with self.assertRaises(PagesFailure) as caught:
                    provider.load_connection(PROGRESS, NEVER)
                self.assertEqual((caught.exception.code, caught.exception.user_message), ("DATA_DIR_NOT_FOUND", T["pg_fail_data_dir"]))

    def test_a_service_error_when_the_context_is_made_becomes_a_fixed_sentence(self):
        def broken(**kwargs):
            raise AppError("DATA_DIR_UNSAFE", detail=CANARY)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(PagesFailure) as caught:
                ServicePagesProvider(tmp, context_factory=broken).load_connection(PROGRESS, NEVER)
        self.assertEqual((caught.exception.kind, caught.exception.user_message), ("fix_setup", T["post_fail_io"]))
        self.assertNotIn(CANARY, caught.exception.user_message)


class PagesAdapterOffTest(unittest.TestCase):
    """스위치를 모두 끈 채(1.0.0 이 그렇다) 어댑터의 모든 공개 메서드를 진짜 서비스로 부른다(설계서 6-4) — 서비스 관문이 둘째 방어로 막고 어댑터가 '꺼짐' 종류의 고정 문장으로 바꾼다. 바깥으로 나가는 호출 0·예외가 새지 않고 데이터 폴더는 그대로다."""

    @classmethod
    def setUpClass(cls):
        manager = cs.closed_world()                                                 # 합성 닫힌 판 — 아홉 상수가 모두 False(켜기 묶음 D-950 이 출하 판을 열어도 1.0.0 의 모양으로 시험한다)
        manager.__enter__()
        cls.addClassCleanup(manager.__exit__, None, None, None)                     # 이 파일의 나머지 시험은 켠 채로 돈다(`setUpModule`)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "data"
        self.data.mkdir()
        self.factory = lambda data_dir=None, **extra: make_context(data_dir=data_dir, env={}, clock=ss.Clock(), **extra)       # 환경 변수의 저장소 설정이 새어 들지 않게
        self.provider = ServicePagesProvider(str(self.data), context_factory=self.factory)
        self.pid = ss.make_approved(self.factory(data_dir=str(self.data)))

    def test_every_gated_method_says_off_with_the_fixed_sentence_and_nothing_changes_or_goes_out(self):
        before = ss.tree_snapshot(self.data)
        calls = {"plan_publish": lambda: self.provider.plan_publish(PlanRequest(self.pid), PROGRESS, NEVER), "check_access": lambda: self.provider.check_access(PROGRESS, NEVER),
                 "publish": lambda: self.provider.publish(PublishRequest(self.pid, True), PROGRESS, NEVER), "merge_check": lambda: self.provider.merge_check(MergeCheckRequest(self.pid), PROGRESS, NEVER),
                 "abandon": lambda: self.provider.abandon(AbandonRequest(self.pid, True), PROGRESS, NEVER), "check_deploy": lambda: self.provider.check_deploy(DeployRequest(self.pid), PROGRESS, NEVER),
                 "cancel_legacy": lambda: self.provider.cancel_legacy(LegacyCancelRequest(self.pid, True), PROGRESS, NEVER)}
        with og.Tripwire() as wire:
            for name, call in calls.items():
                with self.subTest(method=name), self.assertRaises(PagesFailure) as caught:
                    call()
                self.assertEqual((caught.exception.kind, caught.exception.user_message, caught.exception.code in ("EXTERNAL_WRITE_DISABLED", "NETWORK_DISABLED")), ("off", T["pg_fail_off"], True), name)
        self.assertEqual(wire.calls, [])
        self.assertEqual(ss.tree_snapshot(self.data), before)
        self.assertEqual(ss.status_of(self.factory(data_dir=str(self.data)), self.pid), st.APPROVED)

    def test_the_three_methods_that_the_gate_does_not_guard_answer_from_files_only_and_make_no_outgoing_call(self):
        plain = Path(self.data).parent / "일반 폴더"
        plain.mkdir()
        with og.Tripwire() as wire:
            found = self.provider.load_connection(PROGRESS, NEVER)
            gone = self.provider.disconnect(DisconnectRequest(True), PROGRESS, NEVER)
            with self.assertRaises(PagesFailure) as caught:
                self.provider.connect(ConnectRequest(str(plain)), PROGRESS, NEVER)
        self.assertEqual(wire.calls, [])
        self.assertEqual((found.state, gone.kind, gone.status), ("none", "disconnected", "none"))
        self.assertEqual((caught.exception.kind, caught.exception.user_message), ("fix_setup", T["pg_fail_repo_invalid"]), "chanceblog 저장소가 아닌 평범한 폴더는 거절한다 — 설정은 바뀌지 않는다")
        self.assertEqual(self.provider.load_connection(PROGRESS, NEVER).state, "none")

    def test_loose_confirmations_are_refused_before_the_gate_even_while_closed(self):
        for value in (1, "yes", None):
            with self.subTest(value=value), self.assertRaises(PagesFailure) as caught:
                self.provider.publish(PublishRequest(self.pid, value), PROGRESS, NEVER)
            self.assertEqual((caught.exception.kind, caught.exception.code), ("internal", "CONFIRMATION_REQUIRED"))


class PagesSleeperTest(unittest.TestCase):
    """취소할 수 있는 sleep(`cancellable_sleep`) 하나만 — 진짜 서비스·git 이 없다(가짜 기다림·가짜 시계). 취소 확인이 **들어갈 때·조각 사이·마지막 조각 뒤** 모두 필요함을 본다(변이 MU-33·33b·33c — 셋 다 빼면 취소가 안 먹고 하나만 빼면 그 자리의 취소가 늦거나 놓친다)."""

    def make(self, cancel_after=None):
        pieces = []
        sleeper = pages_adapter.cancellable_sleep(PROGRESS, lambda: cancel_after is not None and len(pieces) >= cancel_after, step=1.0, wait=pieces.append, clock=lambda: 0.0)
        return sleeper, pieces

    def test_without_a_cancel_it_waits_in_one_second_pieces_and_the_last_piece_may_be_shorter(self):
        sleeper, pieces = self.make()
        sleeper(2.5)
        self.assertEqual(pieces, [1.0, 1.0, 0.5])

    def test_a_cancel_set_before_the_call_ends_it_without_any_wait(self):
        pieces = []
        sleeper = pages_adapter.cancellable_sleep(PROGRESS, lambda: True, wait=pieces.append, clock=lambda: 0.0)
        with self.assertRaises(JobCancelled):
            sleeper(10)
        self.assertEqual(pieces, [])

    def test_a_cancel_that_arrives_during_a_piece_in_the_middle_is_seen_before_the_next_piece(self):
        sleeper, pieces = self.make(cancel_after=3)
        with self.assertRaises(JobCancelled):
            sleeper(10)
        self.assertEqual(len(pieces), 3, "세 번째 조각 뒤에 바로 멈춘다 — 남은 일곱 조각을 다 기다리지 않는다")

    def test_a_cancel_that_arrives_during_the_last_piece_is_still_seen_before_the_service_goes_on(self):
        sleeper, pieces = self.make(cancel_after=4)
        with self.assertRaises(JobCancelled):
            sleeper(4)
        self.assertEqual(len(pieces), 4)


class PagesFakeMatchesRealTest(RealBase):
    """같은 장면을 가짜 공급자와 진짜 어댑터에 돌려 컨트롤러 뷰모델이 같다 — 가짜가 거짓말하지 않는다는 증거."""

    OPEN = OpenState(pages_push=True, pages_site=True)

    def controller(self, provider):
        controller = PagesController(provider, JobRunner())
        controller.read_open = lambda: self.OPEN
        return controller

    @staticmethod
    def drive(controller, starter):
        results = {}
        started = starter(on_done=lambda result, _p: results.setdefault("ok", result), on_error=lambda failure, _p: results.setdefault("failed", failure), on_cancel=lambda _p: results.setdefault("cancelled", True))
        status, job = started if isinstance(started, tuple) else ("started" if started is not None else "off", started)          # 읽기 시작(`start_load`)은 작업만, 쓰기·계획 시작은 (상태, 작업) 을 돌려준다
        if job is not None:
            job.join(300)                                                                        # 진짜 git 은 붐비는 PC 에서 몇 십 초 걸린다
        results["status"] = status
        if "ok" not in results:                                                                  # 이 장면의 모든 걸음은 성공해야 한다 — 왜 아니었는지 시험 메시지에 남긴다
            raise AssertionError(f"작업이 성공하지 않았다: 상태 {status}, 실패 {results.get('failed') and (results['failed'].kind, results['failed'].code, results['failed'].user_message)}, 취소 {results.get('cancelled')}")
        return results

    @staticmethod
    def signature(view):
        if view is None:
            return None
        return {"state": view.get("state"), "buttons": [(item["name"], item["text"], item["enabled"]) for item in view.get("buttons", ())], "notice": view.get("notice"), "lines": len(view.get("lines", ())),
                "result": bool(view.get("result")), "details": bool(view.get("details")), "working": view.get("working", "")}

    def scene(self, controller, provider, status_of, make_post, merge):
        trace = []
        loaded = self.drive(controller, controller.start_load)
        controller.apply_loaded(loaded["ok"])
        trace.append(("연결", self.signature(controller.connection_view())))
        pid = make_post()
        detail = lambda: detail_of(status_of(pid), pid)       # noqa: E731
        trace.append(("승인됨", self.signature(controller.area_view(detail(), []))))
        planned = self.drive(controller, lambda **cb: controller.start_plan(detail(), "publish", **cb))
        controller.apply_plan(planned["ok"])
        dialog = controller.publish_dialog(detail(), [])
        trace.append(("확인창", [line.split(":")[0] for line in dialog["lines"]] + [dialog["title"], dialog["ok"], dialog["cancel"]]))
        done = self.drive(controller, lambda **cb: controller.start_publish(detail(), **cb))
        controller.apply_write_ok(done["ok"])
        trace.append(("올림", self.signature(controller.area_view(detail(), []))))
        first = self.drive(controller, lambda **cb: controller.start_merge_check(detail(), **cb))
        controller.apply_write_ok(first["ok"])
        trace.append(("아직", self.signature(controller.area_view(detail(), []))))
        merge(pid)
        second = self.drive(controller, lambda **cb: controller.start_merge_check(detail(), **cb))
        controller.apply_write_ok(second["ok"])
        trace.append(("병합됨", self.signature(controller.area_view(detail(), []))))
        deployed = self.drive(controller, lambda **cb: controller.start_deploy(detail(), **cb))
        controller.apply_write_ok(deployed["ok"])
        trace.append(("공개됨", controller.notice[:2], controller.area_view(detail_of(status_of(pid), pid, url=ss.KO_URL), [])["status"]))
        return trace

    def test_the_same_scene_gives_the_same_views_and_sentences_from_the_fake_and_the_real_adapter(self):
        fake = FakePagesProvider()
        fake_controller = self.controller(fake)

        def fake_post():
            fake.statuses["p1"] = st.APPROVED
            return "p1"
        fake_trace = self.scene(fake_controller, fake, lambda pid: fake.statuses[pid], fake_post, lambda pid: fake.merged.add(pid))
        real_controller = self.controller(self.provider)
        real_trace = self.scene(real_controller, self.provider, lambda pid: self.status(pid), self.approved, self.merge_into_main)
        self.assertEqual(len(fake_trace), len(real_trace))
        for fake_step, real_step in zip(fake_trace, real_trace):
            with self.subTest(step=fake_step[0]):
                self.assertEqual(fake_step, real_step)


class PagesProductionWiringTest(unittest.TestCase):
    """진짜 앱에서 가짜 공급자가 보이지 않는다(D-924, 독립 검토 W-2) — 짝 배선이 빠지면 켜진 판에서도 가짜가 '올렸어요' 를 보일 수 있고 Qt 시험은 CI 에서 건너뛴다."""

    def test_an_app_state_made_from_the_real_home_provider_gets_the_real_pages_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = ServiceHomeProvider(tmp)
            self.assertIsInstance(home.pages_provider(), ServicePagesProvider)
            state = AppState(home)
            self.assertIsInstance(state.pages_provider, ServicePagesProvider)
            self.assertNotIsInstance(state.pages_provider, FakePagesProvider)
            self.assertIs(state.pages.provider, state.pages_provider)

    def test_the_example_app_state_uses_the_fake_and_an_injected_provider_wins(self):
        self.assertIsInstance(AppState().pages_provider, FakePagesProvider)
        injected = FakePagesProvider(connected=False)
        self.assertIs(AppState(ServiceHomeProvider("x"), pages=injected).pages_provider, injected)

    def test_the_provider_pair_uses_the_same_data_folder_and_context_factory_as_the_other_pairs(self):
        sentinel = object()
        home = ServiceHomeProvider("데이터", context_factory=sentinel)
        pair = home.pages_provider()
        self.assertEqual((pair._data_dir, pair._factory), ("데이터", sentinel))

    def test_a_fake_pages_provider_is_made_only_by_the_tests_and_by_the_app_state_default(self):
        makers = []
        for path in sorted((ROOT / "src").rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and ((isinstance(node.func, ast.Name) and node.func.id == "FakePagesProvider") or (isinstance(node.func, ast.Attribute) and node.func.attr == "FakePagesProvider")):
                    makers.append(path.relative_to(ROOT / "src" / "chanceblog_desktop").as_posix())
        self.assertEqual(makers, ["ui/core/app_state.py"], "가짜 공급자를 만드는 곳은 `app_state.py` 의 기본값 하나뿐이다(시험은 src 밖이다)")


if __name__ == "__main__":
    unittest.main()
