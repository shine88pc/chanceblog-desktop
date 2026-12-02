"""1c 화면(Pages·Blogger)의 접속 0·몰래 하는 일 0·새는 값 0 시험(UI1C-PAGES B1 몫 — Pages 장면; Blogger 장면은 UI1C-BLOGGER 가 같은 파일에 덧붙인다, 설계서 UI1C 3-3-7·6-7·UT-03·UT-05·UT-09).

① `PagesBloggerZeroTest` — **스위치가 꺼진 채**(1.0.0 이 그렇다) 어댑터의 모든 공개 메서드를 올바른 입력·틀린 입력으로 한 번씩 부르면 바깥으로 나가는 호출(소켓·웹·하위 프로세스·브라우저)이 0 이고 예외가 새지 않으며 쓰기 메서드의 결과가 '꺼짐' 종류다.
② `SwitchesOnWithFakeWorldTest` — 켠 채(임시)로도 화면을 여는 읽기는 하위 프로세스·접속 0 이고 눌러야 하는 메서드만 가짜 세계(로컬 저장소)에 닿는다.
③ `NoSecretStartupWorkTest` — 컨트롤러를 만들고 화면을 읽기만 하면 공급자가 읽기 메서드만 불린다(시작 때·주기·화면을 열 때 서비스 호출 0).
④ `HistoryShowsPagesBloggerStatesTest` — 새 상태(병합 기다리는 중·올림·공개됨)가 발행 기록·글 목록에서 '알 수 없음' 으로 떨어지지 않는다. ⑤ `PagesBloggerLeakTest` — 카나리(폴더 이름·글 제목)가 오류 문장·진단 복사·작업 로그에 새지 않는다.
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

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import format as service_format, pages_connect  # noqa: E402
from chanceblog_desktop.service import history as history_service  # noqa: E402
from chanceblog_desktop.service.context import make_context  # noqa: E402
from chanceblog_desktop.ui.adapters import ServiceHomeProvider  # noqa: E402
from chanceblog_desktop.ui.core import post_rules as rules, text  # noqa: E402
from chanceblog_desktop.ui.core.app_state import AppState  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobRunner  # noqa: E402
from chanceblog_desktop.ui.core.open_state import OpenState  # noqa: E402
from chanceblog_desktop.ui.core.pages import (AbandonRequest, ConnectRequest, DeployRequest, DisconnectRequest, LegacyCancelRequest, MergeCheckRequest, PagesFailure, PlanRequest, PublishRequest)  # noqa: E402
from chanceblog_desktop.ui.core.pages_fake import FakePagesProvider  # noqa: E402
from chanceblog_desktop.ui.core.pages_view import PagesController  # noqa: E402
from chanceblog_desktop.ui.core.post_fake import FakePostsProvider  # noqa: E402
from chanceblog_desktop.ui.core.posts import PAGES, PlatformStatus, PostDetail, PostPreview, PreviewBlock, PostRow  # noqa: E402
from chanceblog_desktop.ui.pages_adapter import ServicePagesProvider  # noqa: E402

T = text.T
PROGRESS = lambda *args: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
CANARY = "CANARY_" + "폴더" + "_ZZ"
BS = chr(92)
ALL_OPEN = OpenState(pages_push=True, pages_site=True)
OFF_KINDS = {"off", "fix_setup", "state", "folder_shape", "internal"}


def closed_provider(tmp):
    data = Path(tmp) / "data"
    data.mkdir()
    factory = lambda data_dir=None, **extra: make_context(data_dir=data_dir, env={}, clock=ss.Clock(), **extra)       # noqa: E731 — 환경 변수의 저장소 설정이 새어 들지 않게
    return ServicePagesProvider(str(data), context_factory=factory), factory(data_dir=str(data))


class PagesBloggerZeroTest(unittest.TestCase):
    def setUp(self):
        cs.use_world(self)                                                          # 합성 닫힌 판(1.0.0 처럼) — 켜기 묶음(D-950)이 출하 판의 Pages 를 열어도 '닫힌 판은 호출 0' 약속을 그대로 시험한다

    def test_every_public_method_with_good_and_bad_input_makes_no_outgoing_call_and_leaks_no_exception_while_closed(self):
        self.assertFalse(capabilities.external_write_enabled(), "이 시험은 1.0.0 처럼 꺼진 채여야 한다")
        with tempfile.TemporaryDirectory() as tmp:
            provider, ctx = closed_provider(tmp)
            pid = ss.make_approved(ctx)
            plain = Path(tmp) / "일반 폴더"
            plain.mkdir()
            calls = [("load_connection", lambda: provider.load_connection(PROGRESS, NEVER)), ("plan", lambda: provider.plan_publish(PlanRequest(pid), PROGRESS, NEVER)), ("plan-missing", lambda: provider.plan_publish(PlanRequest("ffffffff"), PROGRESS, NEVER)),
                     ("connect-plain", lambda: provider.connect(ConnectRequest(str(plain)), PROGRESS, NEVER)), ("connect-unc", lambda: provider.connect(ConnectRequest(BS * 2 + "서버" + BS + "공유"), PROGRESS, NEVER)),
                     ("connect-empty", lambda: provider.connect(ConnectRequest(""), PROGRESS, NEVER)), ("disconnect", lambda: provider.disconnect(DisconnectRequest(True), PROGRESS, NEVER)),
                     ("disconnect-loose", lambda: provider.disconnect(DisconnectRequest("yes"), PROGRESS, NEVER)), ("access", lambda: provider.check_access(PROGRESS, NEVER)),
                     ("publish", lambda: provider.publish(PublishRequest(pid, True), PROGRESS, NEVER)), ("publish-loose", lambda: provider.publish(PublishRequest(pid, 1), PROGRESS, NEVER)),
                     ("merge", lambda: provider.merge_check(MergeCheckRequest(pid), PROGRESS, NEVER)), ("abandon", lambda: provider.abandon(AbandonRequest(pid, True), PROGRESS, NEVER)),
                     ("deploy", lambda: provider.check_deploy(DeployRequest(pid), PROGRESS, NEVER)), ("legacy", lambda: provider.cancel_legacy(LegacyCancelRequest(pid, True), PROGRESS, NEVER))]
            kinds = {}
            with og.Tripwire() as wire:
                for label, call in calls:
                    try:
                        kinds[label] = call().__class__.__name__
                    except PagesFailure as failure:
                        kinds[label] = failure.kind
                        self.assertIn(failure.kind, OFF_KINDS, label)
                    except og.OutgoingBlocked:
                        self.fail(f"{label}: 바깥 호출이 막혔다")
            self.assertEqual(wire.calls, [], f"바깥으로 나가는 호출이 일어났다(종류 {wire.kinds()})")
            self.assertEqual(len(kinds), len(calls))
            for label in ("plan", "access", "publish", "merge", "abandon", "deploy", "legacy"):
                self.assertEqual(kinds[label], "off", label)
            self.assertEqual(kinds["load_connection"], "Connection")
            self.assertEqual(kinds["disconnect"], "PagesOutcome")

    def test_the_gated_writes_say_off_with_the_fixed_closed_sentence_and_change_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider, ctx = closed_provider(tmp)
            pid = ss.make_approved(ctx)
            before = ss.tree_snapshot(Path(tmp) / "data")
            for label, call in (("publish", lambda: provider.publish(PublishRequest(pid, True), PROGRESS, NEVER)), ("merge", lambda: provider.merge_check(MergeCheckRequest(pid), PROGRESS, NEVER)),
                                ("abandon", lambda: provider.abandon(AbandonRequest(pid, True), PROGRESS, NEVER)), ("access", lambda: provider.check_access(PROGRESS, NEVER)),
                                ("deploy", lambda: provider.check_deploy(DeployRequest(pid), PROGRESS, NEVER))):
                with self.subTest(call=label), self.assertRaises(PagesFailure) as caught:
                    call()
                self.assertEqual((caught.exception.kind, caught.exception.user_message), ("off", T["pg_fail_off"]))
            self.assertEqual(ss.tree_snapshot(Path(tmp) / "data"), before)
            self.assertEqual(ss.status_of(ctx, pid), st.APPROVED)

    def test_the_whole_screen_state_of_a_real_closed_app_makes_no_outgoing_call_and_shows_only_the_off_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            data.mkdir()
            home = ServiceHomeProvider(str(data))
            with og.Tripwire() as wire:
                state = AppState(home)
                self.assertIsNone(state.pages.start_load())
                self.assertIsNone(state.pages.connection_view())
                for status in st.FLOWS[st.PAGES]:
                    view = state.pages.area_view(self.detail(status), [])
                    self.assertTrue(view is None or view["buttons"] == [], status)
                self.assertEqual(state.pages.start_connect("C:" + BS + "x"), ("off", None))
                self.assertEqual(state.pages.start_publish(self.detail(st.APPROVED)), ("off", None))
            self.assertEqual(wire.calls, [])
            self.assertEqual(state.pages.load_count, 0)

    @staticmethod
    def detail(status):
        return PostDetail("p1", "글", 1, "", "", (PlatformStatus(PAGES, status, 1, True),), PostPreview((PreviewBlock("paragraph", "본문"),), 1, 2, 0, 0, False))


class SwitchesOnWithFakeWorldTest(GitBase):
    """스위치를 임시로 켠 채 — 화면을 여는 읽기는 하위 프로세스·접속 0 이고 올리기만 가짜 세계(로컬 저장소)에 닿는다."""

    @classmethod
    def setUpClass(cls):
        ss.external_write_on()
        cls.addClassCleanup(ss.external_write_off)
        super().setUpClass()

    def test_opening_the_screen_reads_files_only_even_with_every_switch_on(self):
        self.ctx.workspace.ensure()
        provider = ServicePagesProvider(str(self.ctx.workspace.root), context_factory=lambda data_dir=None, **extra: self.ctx)
        self.spy.calls.clear()
        with og.Tripwire() as wire:
            found = provider.load_connection(PROGRESS, NEVER)
        self.assertEqual((found.state, wire.calls, self.spy.calls), ("connected", [], []))

    def test_only_the_press_of_a_button_reaches_the_local_remote_and_the_remote_main_never_moves(self):
        self.ctx.workspace.ensure()
        provider = ServicePagesProvider(str(self.ctx.workspace.root), context_factory=lambda data_dir=None, **extra: self.ctx)
        pid = self.approved()
        before = self.spy.calls[:]
        provider.plan_publish(PlanRequest(pid), PROGRESS, NEVER)
        self.assertEqual([call for call in self.spy.calls if call[0] in ("fetch", "push", "ls-remote", "pull", "clone")], [], "누르기 전(계획까지)은 원격에 닿지 않는다")
        provider.publish(PublishRequest(pid, True), PROGRESS, NEVER)
        self.assertTrue([call for call in self.spy.calls if call[0] == "push"])
        self.assertEqual(self.remote_main(), self.main0)
        self.assertNotEqual(before, self.spy.calls)


class NoSecretStartupWorkTest(unittest.TestCase):
    """컨트롤러를 만들고 화면을 읽기만 하면 공급자가 읽기 메서드만 불린다 — 시작 때·주기·화면을 열 때 서비스 호출 0(UT-05)."""

    READS = {"load_connection", "plan_publish"}

    def test_building_the_app_state_and_every_view_calls_no_provider_method_at_all(self):
        provider = FakePagesProvider()
        state = AppState(pages=provider, posts=FakePostsProvider("normal"))
        state.pages.read_open = lambda: ALL_OPEN
        rows = [PostRow("a", "제목", 1, "", ((PAGES, st.MERGE_PENDING),))]
        for status in st.FLOWS[st.PAGES]:
            state.pages.area_view(PagesBloggerZeroTest.detail(status), rows)
        state.pages.connection_view()
        state.pages.band_view(rows)
        self.assertEqual(provider.calls, [])

    def test_the_only_things_that_start_without_a_press_are_the_two_reads_and_never_a_write(self):
        provider = FakePagesProvider()
        controller = PagesController(provider, JobRunner())
        controller.read_open = lambda: ALL_OPEN
        controller.start_load().join(10)
        self.assertEqual({name for name, _t in provider.calls}, {"load_connection"})
        self.assertFalse({name for name, _t in provider.calls} - self.READS)

    def test_the_controller_and_the_screen_files_have_no_timer_no_repeat_and_no_start_up_call(self):
        for rel in ("core/pages_view.py", "qt/pages_actions.py", "qt/pages_card.py"):
            tree = ast.parse((ROOT / "src" / "chanceblog_desktop" / "ui" / rel).read_text(encoding="utf-8"))
            names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
            self.assertFalse(names & {"QTimer", "Timer", "singleShot", "sched"}, rel)
            self.assertFalse([node for node in ast.walk(tree) if isinstance(node, ast.While) and isinstance(node.test, ast.Constant)], rel)

    def test_the_app_shell_start_up_reads_the_connection_only_when_the_settings_or_posts_screen_opens(self):
        source = (ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / "shell.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        callers = sorted({function.name for function in ast.walk(tree) if isinstance(function, ast.FunctionDef) for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_pages_opened"})
        self.assertEqual(callers, ["go"], "연결 정보를 읽는 길은 화면을 옮길 때(`go`) 하나뿐이다 — 시작 때 읽지 않는다")


class HistoryShowsPagesBloggerStatesTest(unittest.TestCase):
    def test_the_new_pages_states_are_named_and_never_fall_to_unknown(self):
        for status in (st.MERGE_PENDING, st.PUSHED, st.PUBLISHED):
            with self.subTest(status=status):
                self.assertEqual(rules.status_text(status), service_format.STATUS_KO[status])
                self.assertNotEqual(rules.status_text(status), T["post_status_unknown"])
        self.assertEqual(rules.status_text("NO_SUCH_STATE"), T["post_status_unknown"])

    def test_the_history_service_lists_a_merge_pending_post(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = ss.make_ctx(tmp, repo=None)
            pid = ss.make_approved(ctx)
            with ctx.store() as store:
                project = store.load(pid)
                project.transition(PAGES, st.MERGE_PENDING, remote_id="desktop/post-20261102-103012-0a1b2c3d@" + "c" * 40, now=ctx.stamp())
                store.save(project)
            rows = history_service.list_history(ctx.reading_only()).rows
            self.assertEqual([(row.platform, row.status) for row in rows], [(PAGES, st.MERGE_PENDING)])


class PagesBloggerLeakTest(unittest.TestCase):
    """카나리(폴더 이름·글 제목)가 오류 문장·진단 복사·작업 로그에 새지 않는다 — 폴더는 연결 카드에만 가린 뒤 줄여 보인다."""

    def test_the_diagnostic_copy_and_the_error_sentences_never_hold_the_folder_name_or_the_title(self):
        provider = FakePagesProvider(folder="C:" + BS + CANARY + BS + "chanceblog")
        provider.titles["p1"] = "제목 " + CANARY
        state = AppState(pages=provider, posts=FakePostsProvider("normal"))
        state.pages.read_open = lambda: ALL_OPEN
        state.pages.start_load().join(10)
        state.pages.apply_loaded(provider.load_connection(PROGRESS, NEVER))
        provider.fail["check_access"] = PagesFailure(T["pg_fail_push_auth"], code="GIT_PUSH_AUTH", kind="fix_setup")
        results = {}
        status, job = state.pages.start_check_access(on_error=lambda failure, _p: results.setdefault("failed", failure))
        job.join(10)
        state.pages.apply_write_failed(results["failed"])
        self.assertEqual(state.pages.conn_notice, ("error", T["pg_fail_push_auth"]))
        report = state.diagnostic_report(22631, 125)
        for place in (report, repr(state.pages.conn_notice), repr(state.pages.conn_failure), repr(state.pages.plan), repr(state.pages.notice), repr(vars(state.pages).get("pending"))):
            self.assertNotIn(CANARY, place)
        card = state.pages.connection_view()
        self.assertIn("chanceblog", " ".join(card["lines"]), "폴더는 연결 카드에만 보인다")

    def test_a_failed_read_keeps_only_the_code_in_the_state_the_diagnostics_use(self):
        provider = FakePagesProvider()
        state = AppState(pages=provider, posts=FakePostsProvider("normal"))
        state.pages.read_open = lambda: ALL_OPEN
        failure = PagesFailure(T["pg_fail_other"], code="SETTINGS_INVALID", kind="operator")
        failure.detail = CANARY
        state.pages.apply_load_failed(failure)
        self.assertEqual(state.pages.conn_failure.code, "SETTINGS_INVALID")
        self.assertNotIn(CANARY, repr(state.pages.conn_failure) + state.diagnostic_report(None, None))
        self.assertEqual(state.last_error_code(), "SETTINGS_INVALID")

    def test_a_service_error_that_carries_the_folder_name_never_reaches_the_sentence_the_card_or_the_diagnostics(self):
        """진짜 어댑터(MU-17): 서비스 오류의 슬롯·세부에 입력한 폴더 이름(카나리)이 들어 있어도 화면 문장·연결 카드·진단 복사에는 고정 문장과 코드만 남는다."""
        folder = "C:" + BS + CANARY + BS + "chanceblog"
        error = AppError("PAGES_LOCAL_REPO_INVALID", {"경로": folder, "사유": "repo"}, detail=folder)
        with tempfile.TemporaryDirectory() as tmp:
            provider = ServicePagesProvider(tmp, context_factory=lambda data_dir=None, **extra: mock.Mock())
            with mock.patch.object(pages_connect, "connect_folder", side_effect=error), self.assertRaises(PagesFailure) as caught:
                provider.connect(ConnectRequest(folder), PROGRESS, NEVER)
        failure = caught.exception
        self.assertEqual((failure.kind, failure.user_message, failure.code), ("fix_setup", T["pg_fail_repo_invalid"], "PAGES_LOCAL_REPO_INVALID"))
        state = AppState(pages=FakePagesProvider(), posts=FakePostsProvider("normal"))
        state.pages.read_open = lambda: ALL_OPEN
        state.pages.pending = {"kind": "connect"}
        state.pages.apply_write_failed(failure)
        self.assertEqual(state.pages.conn_notice, ("error", T["pg_fail_repo_invalid"]))
        for place in (failure.user_message, repr(failure), str(failure), repr(vars(failure)), repr(state.pages.conn_notice), state.diagnostic_report(22631, 125)):
            self.assertNotIn(CANARY, place)


if __name__ == "__main__":
    unittest.main()
