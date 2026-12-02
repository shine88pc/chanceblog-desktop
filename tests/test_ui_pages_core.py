"""'GitHub 에 글 올리기'(Pages) 화면의 순수 층 — 규칙·컨트롤러·문구·가짜 공급자(UI1C-PAGES B1, 결정 D-920–D-929, 설계서 UI1C 6-3 의 `PagesRulesCoreTest`·`PagesButtonTableTest`·`PagesConfirmGateCoreTest`·`PagesConcurrencyCoreTest`·
`PagesControllerReadsOnlyCoreTest`·`PagesTextCoreTest`·`PagesFailureCoreTest`·`PagesCancellableCoreTest`). PySide6·진짜 서비스·접속 없이 돈다(가짜 공급자 + 진짜 `JobRunner` 작업 스레드).

지키는 것: ① 단추 켜짐 규칙(상태 × 열림 × 연결 × 쓰는 중 × 복원 중)이 서비스의 전이표와 한 줄씩 맞다 ② 확인창을 **보였다는 표식** 없이는 올리기·병합 안 함·연결 끊기·기록 되돌리기가 시작하지 않는다
③ 열린 스위치가 없으면 공급자를 한 번도 부르지 않는다 ④ 쓰기는 글 흐름과 같은 작업 열쇠 하나라 겹치지 않고 복원 중에는 시작하지 않는다 ⑤ 공개 확인의 `중단` 뒤에는 문장을 추측하지 않고 상태를 다시 읽는다
⑥ 문구는 약속·영어 코드·명령줄 이름·물결표·웹 주소가 없고 모든 종류의 실패에 고정 문장이 있다 ⑦ 병합 기다리는 글 띠는 목록 행의 제목·상태·개수만 센다.
"""
import ast
import re
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.service import pages_flow  # noqa: E402
from chanceblog_desktop.ui.core import pages_fake, pages_rules as pr, pages_text, posts_view, text  # noqa: E402
from chanceblog_desktop.ui.core.app_state import AppState  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobCancelled, JobFailure, JobRunner  # noqa: E402
from chanceblog_desktop.ui.core.open_state import OpenState  # noqa: E402
from chanceblog_desktop.ui.core.pages import (CONNECTION_STATES, KINDS_OF_FAILURE, Connection, PagesFailure, PagesOutcome, PagesProvider, PlanInfo)  # noqa: E402
from chanceblog_desktop.ui.core.pages_fake import FAKE_BRANCH, FAKE_FOLDER, FAKE_LINK, FakePagesProvider  # noqa: E402
from chanceblog_desktop.ui.core.pages_view import LOAD_KEY, PLAN_KEY, WRITE_KEY, PagesController  # noqa: E402
from chanceblog_desktop.ui.core.post_fake import FakePostsProvider  # noqa: E402
from chanceblog_desktop.ui.core.posts import PAGES, PlatformStatus, PostDetail, PostPreview, PostRow, PreviewBlock  # noqa: E402
from chanceblog_desktop.ui.core.posts_view import PostsController  # noqa: E402

T = text.T
UI = ROOT / "src" / "chanceblog_desktop" / "ui"
OPEN_ALL = OpenState(pages_push=True, pages_site=True)
OPEN_NONE = OpenState()
OPEN_PUSH_ONLY = OpenState(pages_push=True)
KEY_SHAPE = "AI" + "za" + "A" * 35                                          # 구글 API 키 모양의 가짜 값(복사 가드 시험용 — 저장소에는 키 문자열이 없다)
CANARY = "CANARY_" + "폴더이름" + "_PG"                                      # 오류·알림 어디에도 나오면 안 되는 가짜 값


def detail_of(status, project_id="p1", revision=3, url="", title="글 제목", paragraphs=("첫 문단입니다.", "둘째 문단입니다.", "셋째 문단입니다.")):
    blocks = tuple(PreviewBlock("paragraph", item) for item in paragraphs)
    return PostDetail(project_id, title, revision, "2026-11-01T00:00:00Z", "2026-11-02T00:00:00Z", (PlatformStatus(PAGES, status, revision, True, "", url, ""),), PostPreview(blocks, len(blocks), 30, 0, 0, False))


def rows_of(*pairs):
    """(글 번호, Pages 상태) 쌍들로 목록 행을 만든다."""
    return [PostRow(project_id, f"제목 {project_id}", 1, "2026-11-02T00:00:00Z", ((PAGES, status), ("naver_a", st.NOT_STARTED), ("naver_b", st.NOT_STARTED))) for project_id, status in pairs]


def make(connected=True, opened=OPEN_ALL, provider=None, runner=None):
    provider = provider or FakePagesProvider(connected=connected)
    controller = PagesController(provider, runner or JobRunner())
    controller.read_open = lambda: opened
    return provider, controller


def run(starter):
    """`start_*` 를 돌리고 작업이 끝나기를 기다려 결과(`ok`·`failed`·`cancelled`)를 돌려준다."""
    results = {}
    started = starter(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure), on_cancel=lambda _payload: results.setdefault("cancelled", True))
    status, job = started if isinstance(started, tuple) else ("started" if started is not None else "busy", started)      # 읽기(`start_load`)는 작업만, 쓰기·계획은 (상태, 작업)
    results["status"] = status
    if job is not None:
        job.join(10)
    return results


def loaded(controller):
    """연결 정보를 읽어 받아 둔다."""
    results = run(controller.start_load)
    controller.apply_loaded(results["ok"])
    return results


def planned(controller, detail, purpose="publish"):
    results = run(lambda **cb: controller.start_plan(detail, purpose, **cb))
    assert results["status"] == "started", results
    assert controller.apply_plan(results["ok"])
    return results["ok"]


class PagesRulesCoreTest(unittest.TestCase):
    def test_pending_rows_count_only_merge_pending_pages_rows_and_skip_unreadable_rows(self):
        rows = rows_of(("a", st.MERGE_PENDING), ("b", st.APPROVED), ("c", st.MERGE_PENDING), ("d", st.PUBLISHED))
        rows.append(PostRow("e", "읽지 못한 글", 1, "", (), "STORE_CORRUPT"))
        self.assertEqual([row.project_id for row in pr.pending_rows(rows)], ["a", "c"])
        self.assertEqual((pr.pending_count(rows), pr.pending_count(()), pr.pending_count(None)), (2, 0, 0))

    def test_the_merge_limit_is_the_one_the_service_enforces(self):
        self.assertEqual(pr.MERGE_LIMIT, pages_flow.MERGE_PENDING_LIMIT)
        self.assertEqual(pr.MERGE_LIMIT, 3)

    def test_the_branch_name_shape_is_the_one_the_service_stores_before_the_at_sign(self):
        self.assertEqual(pr.BRANCH_SHAPE, st.MERGE_REMOTE_ID.pattern.split("@")[0])
        self.assertTrue(pr.BRANCH.fullmatch(FAKE_BRANCH))
        self.assertEqual(pr.branch_stamp(FAKE_BRANCH), "2026-11-02 10:30:12")
        for odd in ("", "main", "desktop/post-1", FAKE_BRANCH + "x", None):
            self.assertEqual(pr.branch_stamp(odd), "", odd)

    def test_small_helpers_read_the_file_name_the_size_and_the_language(self):
        self.assertEqual(pr.file_tail("_posts/경제·일/2026-11-02-KR-103012.md"), "2026-11-02-KR-103012.md")
        self.assertEqual(pr.file_tail("a\\b\\c.md"), "c.md")
        self.assertEqual((pr.kb_of(0), pr.kb_of(1), pr.kb_of(4096), pr.kb_of("x")), (1, 1, 4, 1))
        self.assertEqual((pr.lang_name("ko"), pr.lang_name("en")), (T["post_lang_ko"], T["post_lang_en"]))

    def test_the_confirmation_has_the_nine_lines_and_four_fixed_sentences_and_no_service_sentence(self):
        plan = PlanInfo("p1", "글 제목", st.APPROVED, "branch", "경제·일", "ko", 4096, "2026-11-02-KR-103012.md", FAKE_BRANCH, "https://example.invalid/x/", FAKE_LINK)
        lines = pr.confirm_lines(plan, detail_of(st.APPROVED), 1)
        self.assertEqual(len(lines), 9)
        self.assertEqual(lines[0], "글: 「글 제목」")
        self.assertIn("경제·일", lines[1])
        self.assertIn("4 KB", lines[2])
        self.assertIn("2026-11-02-KR-103012.md", lines[3])
        self.assertIn(FAKE_BRANCH, lines[4])
        self.assertIn("main 에는 올리지 않아요", lines[5])
        self.assertIn("https://example.invalid/x/", lines[6])
        self.assertEqual(lines[7], "병합 기다리는 글: 지금 1개 → 올리면 2개(최대 3개)")
        self.assertEqual(lines[8], "본문 앞부분: 첫 문단입니다.\n둘째 문단입니다.", "처음 두 문단만 — 셋째는 없다")
        self.assertEqual(len(pr.confirm_notes()), 4)
        for line in lines + pr.confirm_notes():
            for word in ("merge-check", "check-deploy", "abandon", "--yes"):
                self.assertNotIn(word, line)

    def test_a_long_title_and_a_key_shaped_title_are_masked_and_shortened_in_the_confirmation(self):
        plan = PlanInfo("p1", KEY_SHAPE + " 긴 제목" * 100, st.APPROVED, "branch", "분야", "en", 10, "f.md", FAKE_BRANCH)
        line = pr.confirm_lines(plan, detail_of(st.APPROVED), 0)[0]
        self.assertNotIn(KEY_SHAPE, line)
        self.assertLessEqual(len(line), 120)

    def test_the_copy_guard_blocks_key_shapes_and_empty_text_and_lets_an_ordinary_link_through(self):
        self.assertEqual(pr.copy_text(FAKE_LINK), (FAKE_LINK, ""))
        self.assertEqual(pr.copy_text(KEY_SHAPE), (None, "pg_copy_blocked"))
        self.assertEqual(pr.copy_text("https://example.invalid/?k=" + KEY_SHAPE), (None, "pg_copy_blocked"))
        for empty in ("", "   ", None, 7):
            self.assertEqual(pr.copy_text(empty), (None, "pg_copy_none"))

    def test_the_preview_text_takes_paragraphs_only_and_never_reads_a_new_source(self):
        detail = detail_of(st.APPROVED, paragraphs=())
        self.assertEqual(pr.preview_text(detail), "")
        self.assertEqual(pr.preview_text(None), "")
        mixed = PostDetail("p", "t", 1, "", "", (), PostPreview((PreviewBlock("heading", "제목"), PreviewBlock("paragraph", "본문 하나"), PreviewBlock("list", "- 목록"), PreviewBlock("paragraph", "본문 둘"), PreviewBlock("paragraph", "본문 셋"))))
        self.assertEqual(pr.preview_text(mixed), "본문 하나\n본문 둘")


class PagesButtonTableTest(unittest.TestCase):
    """단추 규칙은 서비스의 전이표와 한 줄씩 맞는다 — 전이를 하나 더하면 빨개진다(설계서 3-1-6)."""

    ALL = {"pages_push": True, "pages_site": True}
    FLOW = {(a, b) for a, nexts in st.FLOWS[st.PAGES].items() for b in nexts}
    PAGES_AREA = {(st.APPROVED, st.MERGE_PENDING), (st.MERGE_PENDING, st.PUSHED), (st.MERGE_PENDING, st.PUBLISH_FAILED), (st.PUSHED, st.PUBLISHED), (st.COMMITTED, st.PUBLISH_FAILED)}
    POSTS_FLOW = {(st.NOT_STARTED, st.DRAFT_GENERATED), (st.DRAFT_GENERATED, st.REVIEW_REQUIRED), (st.REVIEW_REQUIRED, st.APPROVED), (st.REVIEW_REQUIRED, st.DRAFT_GENERATED), (st.APPROVED, st.REVIEW_REQUIRED),
                  (st.PUBLISH_FAILED, st.REVIEW_REQUIRED), (st.PUBLISH_FAILED, st.DRAFT_GENERATED)}
    NO_BUTTON = {(st.APPROVED, st.COMMITTED), (st.APPROVED, st.PUBLISH_FAILED), (st.COMMITTED, st.PUSHED), (st.PUSHED, st.PUBLISH_FAILED)}

    def rules(self, status, **overrides):
        base = dict(opened=self.ALL, connected=True, reading=False, busy=False, restoring=False, pending_now=0)
        base.update(overrides)
        return pr.button_rules(status, **base)

    def test_every_button_flow_is_a_transition_the_service_table_has(self):
        self.assertEqual(set(pr.BUTTON_FLOW.values()), self.PAGES_AREA)
        self.assertLessEqual(set(pr.BUTTON_FLOW.values()), self.FLOW)

    def test_every_transition_of_the_service_table_has_a_button_here_or_in_the_review_card_or_is_one_nobody_presses(self):
        self.assertEqual(self.PAGES_AREA | self.POSTS_FLOW | self.NO_BUTTON, self.FLOW, "서비스 전이표에 전이가 늘거나 줄었다 — 단추 규칙을 맞춘다")
        self.assertFalse(self.PAGES_AREA & self.NO_BUTTON)
        self.assertFalse(self.PAGES_AREA & self.POSTS_FLOW)

    def test_a_button_is_visible_only_in_the_one_state_it_belongs_to(self):
        expected = {st.APPROVED: {"publish"}, st.MERGE_PENDING: {"details", "merge_check", "abandon"}, st.PUSHED: {"deploy"}, st.COMMITTED: {"legacy"}}
        for status in st.FLOWS[st.PAGES]:
            with self.subTest(status=status):
                visible = {name for name, row in self.rules(status).items() if row["visible"]}
                self.assertEqual(visible, expected.get(status, set()))

    def test_nothing_is_enabled_while_writing_or_restoring_and_the_stop_button_is_the_only_extra(self):
        for flag in ("busy", "restoring"):
            for status in expected_statuses():
                with self.subTest(flag=flag, status=status):
                    table = self.rules(status, **{flag: True})
                    self.assertEqual([name for name, row in table.items() if row["enabled"]], [])

    def test_publish_needs_a_connected_folder_a_free_screen_and_fewer_than_three_waiting_posts(self):
        self.assertTrue(self.rules(st.APPROVED)["publish"]["enabled"])
        self.assertFalse(self.rules(st.APPROVED, connected=False)["publish"]["enabled"])
        self.assertEqual(self.rules(st.APPROVED, connected=False)["publish"]["why"], "pg_need_connect")
        self.assertEqual(self.rules(st.APPROVED, connected=False, reading=True)["publish"]["why"], "pg_need_reading")
        for count in (0, 1, 2):
            self.assertTrue(self.rules(st.APPROVED, pending_now=count)["publish"]["enabled"], count)
        for count in (3, 4):
            row = self.rules(st.APPROVED, pending_now=count)["publish"]
            self.assertEqual((row["enabled"], row["why"]), (False, "pg_limit_note"))
        self.assertFalse(self.rules(st.APPROVED, planning=True)["publish"]["enabled"])

    def test_the_deploy_button_follows_the_site_switch_and_the_others_follow_the_push_switch(self):
        self.assertTrue(self.rules(st.PUSHED, opened={"pages_push": True, "pages_site": True})["deploy"]["enabled"])
        self.assertFalse(self.rules(st.PUSHED, opened={"pages_push": True, "pages_site": False})["deploy"]["visible"])
        self.assertTrue(self.rules(st.PUSHED, opened={"pages_push": False, "pages_site": True})["deploy"]["visible"])
        for status in (st.APPROVED, st.MERGE_PENDING, st.COMMITTED):
            for name, row in self.rules(status, opened={"pages_push": False, "pages_site": True}).items():
                self.assertFalse(row["visible"], (status, name))

    def test_a_closed_build_shows_no_button_in_any_state(self):
        for status in st.FLOWS[st.PAGES]:
            table = self.rules(status, opened={"pages_push": False, "pages_site": False})
            self.assertEqual([name for name, row in table.items() if row["visible"]], [], status)

    def test_the_stop_button_exists_only_while_a_deploy_check_runs(self):
        self.assertFalse(self.rules(st.PUSHED)["stop"]["visible"])
        self.assertTrue(self.rules(st.PUSHED, deploying=True)["stop"]["visible"])

    def test_the_flow_table_the_screen_reads_has_not_changed_under_us(self):
        self.assertEqual(st.FLOWS[st.PAGES][st.MERGE_PENDING], (st.PUSHED, st.PUBLISH_FAILED), "병합 기다리는 중에서 승인 취소로 가는 길은 없다")
        self.assertNotIn(st.REVIEW_REQUIRED, st.FLOWS[st.PAGES][st.MERGE_PENDING])
        self.assertEqual(st.FLOWS[st.PAGES][st.PUBLISHED], ())


def expected_statuses():
    return (st.APPROVED, st.MERGE_PENDING, st.PUSHED, st.COMMITTED)


class PagesControllerReadsOnlyCoreTest(unittest.TestCase):
    def test_building_the_view_models_calls_the_provider_zero_times_even_with_every_switch_open(self):
        provider, controller = make()
        for status in st.FLOWS[st.PAGES]:
            controller.connection_view()
            controller.area_view(detail_of(status), rows_of(("p1", status)))
            controller.band_view(rows_of(("p1", st.MERGE_PENDING)))
        self.assertEqual(provider.calls, [])
        self.assertEqual(controller.load_count, 0)

    def test_loading_the_connection_calls_only_the_read_method_and_on_a_job_thread(self):
        provider, controller = make()
        results = run(controller.start_load)
        self.assertEqual(results["status"], "started")
        self.assertEqual([name for name, _thread in provider.calls], ["load_connection"])
        self.assertTrue(all(thread.startswith("job-") for _name, thread in provider.calls))
        self.assertTrue(controller.apply_loaded(results["ok"]))
        self.assertEqual(controller.connection.state, "connected")

    def test_a_closed_build_never_calls_the_provider_and_every_start_says_off(self):
        provider, controller = make(opened=OPEN_NONE)
        detail = detail_of(st.APPROVED)
        self.assertIsNone(controller.start_load())
        self.assertEqual(controller.start_plan(detail, "publish"), ("off", None))
        self.assertEqual(controller.start_connect("C:\\x"), ("off", None))
        self.assertEqual(controller.start_check_access(), ("off", None))
        self.assertEqual(controller.start_disconnect(), ("off", None))
        self.assertEqual(controller.start_publish(detail), ("off", None))
        self.assertEqual(controller.start_merge_check(detail_of(st.MERGE_PENDING)), ("off", None))
        self.assertEqual(controller.start_abandon(detail_of(st.MERGE_PENDING)), ("off", None))
        self.assertEqual(controller.start_deploy(detail_of(st.PUSHED)), ("off", None))
        self.assertEqual(controller.start_legacy(detail_of(st.COMMITTED)), ("off", None))
        self.assertEqual(provider.calls, [])
        self.assertIsNone(controller.connection_view())
        self.assertIsNone(controller.disconnect_dialog())
        self.assertIsNone(controller.publish_dialog(detail, []))

    def test_the_closed_build_shows_only_one_line_and_no_button(self):
        _provider, controller = make(opened=OPEN_NONE)
        for status in (st.APPROVED, st.MERGE_PENDING, st.COMMITTED):
            view = controller.area_view(detail_of(status), [])
            self.assertEqual((view["lines"], view["buttons"]), ([T["pg_area_off"]], []), status)
        self.assertEqual(controller.area_view(detail_of(st.PUSHED), [])["lines"], [T["pg_deploy_off"]])
        self.assertIsNone(controller.area_view(detail_of(st.PUBLISHED, url="https://example.invalid/x"), []))
        self.assertIsNone(controller.area_view(detail_of(st.REVIEW_REQUIRED), []))
        self.assertEqual(controller.band_view(rows_of(("a", st.MERGE_PENDING)))["rows"], [])
        self.assertEqual(controller.band_view(rows_of(("a", st.MERGE_PENDING)))["title"], T["pg_band_off"])
        self.assertIsNone(controller.band_view(rows_of(("a", st.APPROVED))))

    def test_there_is_no_timer_and_no_automatic_repeat_in_the_controller_source(self):
        source = (UI / "core" / "pages_view.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertFalse(names & {"QTimer", "Timer", "sched", "sleep", "singleShot"})
        self.assertFalse([node for node in ast.walk(tree) if isinstance(node, ast.While)])


class PagesConnectionViewTest(unittest.TestCase):
    def test_every_connection_state_has_its_view_and_exactly_one_primary_button(self):
        cases = {"none": FakePagesProvider(connected=False), "connected": FakePagesProvider(connected=True)}
        for problem in ("repo", "not_main", "settings", "shape"):
            provider = FakePagesProvider(connected=True)
            provider.problem = problem
            cases["invalid-" + problem] = provider
        for name, provider in cases.items():
            with self.subTest(case=name):
                _provider, controller = make(provider=provider)
                self.assertEqual(controller.connection_view()["state"], "loading")
                loaded(controller)
                view = controller.connection_view()
                self.assertEqual(view["state"], name.split("-")[0])
                self.assertEqual(sum(1 for item in view["buttons"] if item["primary"]), 1)
                self.assertTrue(all(item["enabled"] for item in view["buttons"]))

    def test_the_connected_card_says_the_two_fixed_notes_and_the_environment_note_only_when_it_applies(self):
        provider, controller = make()
        loaded(controller)
        lines = controller.connection_view()["lines"]
        self.assertEqual(lines[0], "chanceblog 저장소가 맞아요 — main 가지")
        self.assertIn(T["pg_conn_note_main"], lines)
        self.assertIn(T["pg_conn_note_login"], lines)
        self.assertNotIn(T["pg_conn_note_env"], lines)
        provider.by_environment = True
        loaded(controller)
        self.assertIn(T["pg_conn_note_env"], controller.connection_view()["lines"])
        self.assertEqual([item["name"] for item in controller.connection_view()["buttons"]], ["access", "change", "disconnect"])

    def test_a_folder_that_is_not_ordinary_is_named_in_its_own_fixed_sentence_without_the_folder_text(self):
        provider, controller = make()
        provider.problem = "shape"
        loaded(controller)
        view = controller.connection_view()
        self.assertEqual(view["lines"][0], T["pg_conn_bad_title"])
        self.assertEqual(view["lines"][1], T["pg_conn_bad_shape"])
        self.assertEqual([item["name"] for item in view["buttons"]], ["change", "disconnect"])
        provider.problem = "not_main"
        loaded(controller)
        self.assertIn("「other」", controller.connection_view()["lines"][1])

    def test_a_read_failure_shows_the_retry_button_and_keeps_the_failure_for_the_diagnostics(self):
        provider, controller = make()
        provider.fail["load_connection"] = PagesFailure(T["pg_fail_other"], code="UNEXPECTED_ERROR", kind="internal")
        results = run(controller.start_load)
        controller.apply_load_failed(results["failed"])
        view = controller.connection_view()
        self.assertEqual((view["state"], [item["name"] for item in view["buttons"]]), ("error", ["retry"]))
        self.assertEqual(controller.conn_failure.code, "UNEXPECTED_ERROR")

    def test_a_stale_read_after_a_write_is_dropped(self):
        provider, controller = make()
        results = run(controller.start_load)
        controller.epoch += 1
        self.assertFalse(controller.apply_loaded(results["ok"]))

    def test_the_connect_flow_remembers_nothing_about_the_folder_text_in_the_controller(self):
        provider, controller = make(connected=False)
        loaded(controller)
        results = run(lambda **cb: controller.start_connect(FAKE_FOLDER, **cb))
        self.assertEqual(results["status"], "started")
        todo = controller.apply_write_ok(results["ok"])
        self.assertTrue(todo["reload_connection"])
        self.assertEqual(controller.conn_notice, ("ok", T["pg_done_connected"]))
        self.assertNotIn(FAKE_FOLDER, repr(vars(controller)), "폴더 위치는 값 객체의 repr 에 나오지 않는다")
        for bad in ("", "  ", None, 3):
            self.assertEqual(controller.start_connect(bad), ("invalid", None))

    def test_a_dangerous_folder_text_is_refused_by_the_provider_and_the_card_says_the_shape_sentence(self):
        provider, controller = make(connected=False)
        results = run(lambda **cb: controller.start_connect("\\\\서버\\공유", **cb))
        todo = controller.apply_write_failed(results["failed"])
        self.assertEqual(controller.conn_notice, ("error", T["pg_fail_shape"]))
        self.assertTrue(todo["reload_connection"])

    def test_the_access_check_needs_a_connection_and_ends_in_one_fixed_sentence(self):
        provider, controller = make(connected=False)
        loaded(controller)
        self.assertEqual(controller.start_check_access(), ("state", None))
        provider.folder = FAKE_FOLDER
        loaded(controller)
        results = run(controller.start_check_access)
        controller.apply_write_ok(results["ok"])
        self.assertEqual(controller.conn_notice, ("ok", "새 가지를 올릴 수 있어요. 실제로는 올리지 않았어요."))
        self.assertEqual([name for name, _t in provider.calls if name == "check_access"], ["check_access"])

    def test_the_disconnect_dialog_is_the_fixed_sentence_and_it_ends_the_connection_view(self):
        provider, controller = make()
        loaded(controller)
        dialog = controller.disconnect_dialog()
        self.assertEqual((dialog["title"], dialog["ok"], dialog["cancel"]), ("연결을 끊을까요?", "끊기", "취소"))
        self.assertIn("폴더 위치만 지워요", dialog["body"])
        self.assertIn("Git 로그인은 앱이 지우지 못해요", dialog["body"])
        results = run(controller.start_disconnect)
        controller.apply_write_ok(results["ok"])
        self.assertEqual(controller.conn_notice, ("ok", T["pg_done_disconnected"]))
        self.assertEqual(controller.connection_view()["state"], "none")


class PagesConfirmGateCoreTest(unittest.TestCase):
    """확인창을 보였다는 표식이 없으면 시작하지 않는다(UT-01·UT-26 — 컨트롤러가 첫째 겹)."""

    def setUp(self):
        self.provider, self.controller = make()
        loaded(self.controller)
        self.provider.statuses = {"p1": st.APPROVED}

    def ready_to_publish(self, detail=None):
        detail = detail or detail_of(st.APPROVED)
        planned(self.controller, detail)
        return detail

    def test_publishing_without_the_dialog_is_unconfirmed_and_never_reaches_the_provider(self):
        detail = self.ready_to_publish()
        self.provider.calls.clear()
        self.assertEqual(self.controller.start_publish(detail), ("unconfirmed", None))
        self.assertEqual(self.provider.calls, [])

    def test_the_dialog_leaves_a_mark_that_is_used_exactly_once(self):
        detail = self.ready_to_publish()
        dialog = self.controller.publish_dialog(detail, [])
        self.assertEqual((dialog["title"], dialog["ok"], dialog["cancel"]), ("이 글을 GitHub 의 새 가지에 올릴까요?", "올리기", "취소"))
        self.assertEqual(len(dialog["lines"]), 9)
        self.assertEqual(len(dialog["notes"]), 4)
        results = run(lambda **cb: self.controller.start_publish(detail, **cb))
        self.assertEqual(results["status"], "started")
        self.controller.apply_write_ok(results["ok"])
        self.assertEqual(self.controller.start_publish(detail), ("unconfirmed", None), "표식은 한 번 쓰면 사라진다 — 두 번째 누름은 새 확인창이다")
        self.assertEqual([name for name, _t in self.provider.calls].count("publish"), 1)

    def test_a_mark_for_another_post_or_another_revision_or_another_branch_does_not_count(self):
        detail = self.ready_to_publish()
        self.controller.publish_dialog(detail, [])
        self.assertEqual(self.controller.start_publish(detail_of(st.APPROVED, project_id="p2")), ("unconfirmed", None))
        self.assertEqual(self.controller.start_publish(detail_of(st.APPROVED, revision=4)), ("unconfirmed", None))
        self.controller.publish_dialog(detail, [])
        self.controller.plan = PlanInfo("p1", "t", st.APPROVED, "branch", "c", "ko", 1, "f", "desktop/post-20261103-000000-ffffffff")
        self.assertEqual(self.controller.start_publish(detail), ("unconfirmed", None))

    def test_discarding_the_dialog_takes_the_mark_back(self):
        detail = self.ready_to_publish()
        self.controller.publish_dialog(detail, [])
        self.controller.discard_publish()
        self.assertEqual(self.controller.start_publish(detail), ("unconfirmed", None))

    def test_the_dialog_exists_only_for_an_approved_post_with_a_read_plan_a_connected_folder_and_room(self):
        detail = self.ready_to_publish()
        self.assertIsNotNone(self.controller.publish_dialog(detail, []))
        self.assertIsNone(self.controller.publish_dialog(detail, rows_of(("a", st.MERGE_PENDING), ("b", st.MERGE_PENDING), ("c", st.MERGE_PENDING))), "병합 기다리는 글이 셋이면 확인창도 없다")
        self.assertIsNone(self.controller.publish_dialog(detail_of(st.REVIEW_REQUIRED), []))
        self.assertIsNone(self.controller.publish_dialog(detail_of(st.APPROVED, project_id="other"), []), "다른 글의 계획으로는 열리지 않는다")
        self.controller.plan = None
        self.assertIsNone(self.controller.publish_dialog(detail, []))

    def test_abandon_legacy_and_disconnect_need_their_own_dialog_first(self):
        merge = detail_of(st.MERGE_PENDING)
        self.provider.statuses["p1"] = st.MERGE_PENDING
        self.assertEqual(self.controller.start_abandon(merge), ("unconfirmed", None))
        self.assertIsNotNone(self.controller.abandon_dialog(merge))
        self.assertEqual(self.controller.start_abandon(detail_of(st.MERGE_PENDING, revision=9)), ("unconfirmed", None))
        self.controller.abandon_dialog(merge)
        results = run(lambda **cb: self.controller.start_abandon(merge, **cb))
        self.assertEqual(results["status"], "started")
        self.assertEqual(self.controller.start_abandon(merge), ("unconfirmed", None))
        legacy = detail_of(st.COMMITTED)
        self.provider.statuses["p1"] = st.COMMITTED
        self.assertEqual(self.controller.start_legacy(legacy), ("unconfirmed", None))
        self.assertIsNotNone(self.controller.legacy_dialog(legacy))
        self.assertEqual(run(lambda **cb: self.controller.start_legacy(legacy, **cb))["status"], "started")
        self.assertEqual(self.controller.start_disconnect(), ("unconfirmed", None))
        self.assertIsNotNone(self.controller.disconnect_dialog())
        self.assertEqual(run(self.controller.start_disconnect)["status"], "started")

    def test_a_dialog_for_the_wrong_status_does_not_exist_and_leaves_no_mark(self):
        self.assertIsNone(self.controller.abandon_dialog(detail_of(st.APPROVED)))
        self.assertIsNone(self.controller.legacy_dialog(detail_of(st.MERGE_PENDING)))
        self.assertEqual(self.controller.start_abandon(detail_of(st.APPROVED)), ("unconfirmed", None))

    def test_the_provider_methods_refuse_a_request_that_is_not_literally_true(self):
        for value in (False, 1, "yes", None, [True]):
            request = pages_request_with(value)
            for method in ("publish", "abandon", "cancel_legacy"):
                with self.subTest(method=method, value=value):
                    with self.assertRaises(PagesFailure):
                        getattr(self.provider, method)(request["any"], lambda *a: None, lambda: False)
            with self.assertRaises(PagesFailure):
                self.provider.disconnect(request["disconnect"], lambda *a: None, lambda: False)


def pages_request_with(value):
    from chanceblog_desktop.ui.core.pages import AbandonRequest, DisconnectRequest, LegacyCancelRequest, PublishRequest
    return {"any": type("Any", (), {"project_id": "p1", "confirmed": value})(), "disconnect": DisconnectRequest(value), "publish": PublishRequest("p1", value), "abandon": AbandonRequest("p1", value), "legacy": LegacyCancelRequest("p1", value)}


class PagesConcurrencyCoreTest(unittest.TestCase):
    def test_the_pages_writes_share_the_posts_write_key_so_they_cannot_overlap_the_posts_writes(self):
        self.assertEqual(WRITE_KEY, posts_view.WRITE_KEY)
        gate = threading.Event()

        class Slow(FakePagesProvider):
            def publish(self, request, progress, cancelled):
                gate.wait(10)
                return super().publish(request, progress, cancelled)

        provider = Slow()
        provider.statuses = {"p1": st.APPROVED}
        runner = JobRunner()
        _p, controller = make(provider=provider, runner=runner)
        posts = PostsController(FakePostsProvider("normal"), runner)
        loaded(controller)
        detail = detail_of(st.APPROVED)
        planned(controller, detail)
        controller.publish_dialog(detail, [])
        status, job = controller.start_publish(detail)
        try:
            self.assertEqual(status, "started")
            self.assertTrue(controller.busy and posts.busy)
            self.assertEqual(posts.start_revoke(), ("busy", None))
            self.assertEqual(controller.start_publish(detail), ("unconfirmed", None))
            self.assertIsNone(controller.publish_dialog(detail, []), "쓰는 동안은 확인창도 없다")
            controller.publish_asked = (detail.project_id, detail.revision, controller.plan.branch)          # 표식이 있어도 같은 열쇠의 두 번째 작업은 거절된다
            self.assertEqual(controller.start_publish(detail)[0], "busy")
            self.assertEqual(controller.start_check_access()[0], "busy")
            self.assertFalse(all(item["enabled"] for item in controller.connection_view()["buttons"]))
        finally:
            gate.set()
            job.join(10)

    def test_every_start_method_is_blocked_while_a_restore_runs(self):
        provider, controller = make()
        loaded(controller)
        controller.save_gate = lambda: True
        provider.calls.clear()
        details = {"p": detail_of(st.APPROVED), "m": detail_of(st.MERGE_PENDING), "u": detail_of(st.PUSHED), "c": detail_of(st.COMMITTED)}
        for label, call in {"connect": lambda: controller.start_connect("C:\\x"), "access": controller.start_check_access, "disconnect": controller.start_disconnect, "publish": lambda: controller.start_publish(details["p"]),
                            "merge": lambda: controller.start_merge_check(details["m"]), "abandon": lambda: controller.start_abandon(details["m"]), "deploy": lambda: controller.start_deploy(details["u"]),
                            "legacy": lambda: controller.start_legacy(details["c"])}.items():
            with self.subTest(call=label):
                self.assertEqual(call(), ("restoring", None))
        self.assertEqual(provider.calls, [])
        self.assertIsNone(controller.disconnect_dialog())
        self.assertIsNone(controller.abandon_dialog(details["m"]))
        self.assertTrue(all(not item["enabled"] for item in controller.connection_view()["buttons"]))

    def test_the_app_state_wires_the_gate_the_busy_check_the_epoch_and_a_fake_by_default(self):
        state = AppState(posts=FakePostsProvider("normal"))
        self.assertIsInstance(state.pages_provider, FakePagesProvider)
        self.assertEqual(state.pages.save_gate.__func__, AppState.save_blocked)
        self.assertEqual(state.pages.posts_changed.__func__, AppState._posts_epoch_up)
        self.assertFalse(state.writers_busy())
        before = state.posts.epoch
        state.pages.pending = {"kind": "connect"}
        state.pages.apply_write_ok(PagesOutcome("access_ok"))
        self.assertEqual(state.posts.epoch, before + 1, "Pages 쓰기가 끝나면 그 전에 시작한 글 읽기는 낡은 것이 된다")
        gate = threading.Event()

        class Slow(FakePagesProvider):
            def check_access(self, progress, cancelled):
                gate.wait(10)
                return super().check_access(progress, cancelled)

        busy_state = AppState(pages=Slow(), posts=FakePostsProvider("normal"))
        busy_state.pages.read_open = lambda: OPEN_ALL
        busy_state.pages.connection = Connection("connected", "x", "main")
        status, job = busy_state.pages.start_check_access()
        try:
            self.assertEqual(status, "started")
            self.assertTrue(busy_state.writers_busy(), "Pages 쓰기가 도는 동안은 복원이 시작하지 않는다")
        finally:
            gate.set()
            job.join(10)

    def test_a_late_read_result_is_dropped_after_a_write_ends(self):
        provider, controller = make()
        provider.statuses = {"p1": st.APPROVED}
        loaded(controller)
        detail = detail_of(st.APPROVED)
        results = run(lambda **cb: controller.start_plan(detail, "publish", **cb))
        self.assertEqual(results["status"], "started")
        controller.epoch += 1
        self.assertFalse(controller.apply_plan(results["ok"]))


class PagesCancellableCoreTest(unittest.TestCase):
    def test_only_a_running_deploy_check_is_cancellable_and_the_stop_sets_the_signal(self):
        gate, seen = threading.Event(), []

        class Slow(FakePagesProvider):
            def check_deploy(self, request, progress, cancelled):
                progress(0.1, "공개 주소를 확인하는 중이에요 — 1번째 기다림 · 경과 3초 · 최대 12분")
                gate.wait(10)
                seen.append(cancelled())
                if cancelled():
                    raise JobCancelled()
                return super().check_deploy(request, progress, cancelled)

        provider = Slow()
        provider.statuses = {"p1": st.PUSHED}
        _p, controller = make(provider=provider)
        loaded(controller)
        detail = detail_of(st.PUSHED)
        self.assertFalse(controller.cancellable_running)
        self.assertFalse(controller.cancel_deploy())
        results = {}
        status, job = controller.start_deploy(detail, on_progress=controller.apply_progress, on_cancel=lambda _p: results.setdefault("cancelled", True), on_done=lambda r, _p: results.setdefault("ok", r))
        try:
            self.assertEqual(status, "started")
            self.assertTrue(controller.cancellable_running)
            view = controller.area_view(detail, [])
            self.assertEqual(view["deploy"]["stop"]["text"], "중단")
            self.assertTrue(controller.cancel_deploy())
            self.assertTrue(controller.stopping)
            self.assertEqual(controller.area_view(detail, [])["deploy"]["text"], T["pg_deploy_stopped"])
        finally:
            gate.set()
            job.join(10)
        self.assertEqual(seen, [True])
        self.assertTrue(results.get("cancelled"))
        todo = controller.apply_write_cancelled()
        self.assertEqual(todo, {"reload": True}, "취소 뒤에는 글 상태를 다시 읽는다")
        self.assertEqual(controller.notice, ("info", "중단 신호를 보냈어요. 글의 지금 상태는 아래에서 확인해 주세요.", "p1"))
        self.assertFalse(controller.cancellable_running)
        self.assertEqual(controller.progress_text, "")

    def test_the_stop_does_nothing_while_another_write_runs(self):
        gate = threading.Event()

        class Slow(FakePagesProvider):
            def check_access(self, progress, cancelled):
                gate.wait(10)
                return super().check_access(progress, cancelled)

        _p, controller = make(provider=Slow())
        loaded(controller)
        status, job = controller.start_check_access()
        try:
            self.assertEqual(status, "started")
            self.assertFalse(controller.cancellable_running)
            self.assertFalse(controller.cancel_deploy())
            self.assertFalse(controller.runner.job(WRITE_KEY).cancel_requested)
        finally:
            gate.set()
            job.join(10)

    def test_a_late_cancel_shows_only_the_fixed_sentence_and_never_a_guess_about_the_result(self):
        provider, controller = make()
        provider.statuses = {"p1": st.PUSHED}
        loaded(controller)
        detail = detail_of(st.PUSHED)
        results = run(lambda **cb: controller.start_deploy(detail, **cb))
        self.assertEqual(results["status"], "started")
        self.assertEqual(provider.statuses["p1"], st.PUBLISHED, "신호가 늦게 닿기 전에 서비스는 이미 공개됨을 적었다")
        todo = controller.apply_write_cancelled()              # 작업 틀는 취소 신호가 켜져 있으면 끝난 일도 '취소' 로 알린다
        self.assertEqual(todo, {"reload": True})
        self.assertEqual(controller.notice, ("info", T["pg_deploy_stopped"], "p1"))
        self.assertNotIn("저장하지 않았어요", controller.notice[1])
        view = controller.area_view(detail_of(st.PUBLISHED, url="https://example.invalid/x"), [])
        self.assertEqual((view["status"], view["notice"]), (st.PUBLISHED, {"level": "info", "text": T["pg_deploy_stopped"]}), "다시 읽은 상태(공개됨)가 보이고 문장은 고정 문장뿐이다")

    def test_the_progress_text_is_shown_only_while_deploying_and_not_after_the_stop(self):
        provider, controller = make()
        loaded(controller)
        controller.apply_progress(0.5, "아무 글")
        self.assertEqual(controller.progress_text, "")
        controller.pending = {"kind": "deploy", "id": "p1"}
        controller.apply_progress(0.5, "공개 주소를 확인하는 중이에요 — 2번째 기다림 · 경과 20초 · 최대 12분")
        self.assertIn("2번째", controller.progress_text)
        controller.stopping = True
        controller.apply_progress(0.7, "다른 글")
        self.assertIn("2번째", controller.progress_text)


class PagesAreaViewTest(unittest.TestCase):
    def setUp(self):
        self.provider, self.controller = make()
        loaded(self.controller)

    def names(self, view):
        return [item["name"] for item in view["buttons"]]

    def test_an_approved_post_shows_one_primary_publish_button_the_two_notes_and_no_other_button(self):
        view = self.controller.area_view(detail_of(st.APPROVED), [])
        self.assertEqual(self.names(view), ["publish"])
        self.assertTrue(view["buttons"][0]["primary"] and view["buttons"][0]["enabled"])
        self.assertEqual(view["buttons"][0]["text"], "GitHub 에 올리기")
        self.assertIn(T["pg_restore_note"], view["notes"])
        self.assertIn("합치기 요청(PR)", view["lines"][0])

    def test_without_a_connection_publish_is_off_with_the_reason_and_a_settings_button(self):
        provider, controller = make(connected=False)
        loaded(controller)
        view = controller.area_view(detail_of(st.APPROVED), [])
        self.assertEqual(self.names(view), ["publish", "settings"])
        self.assertEqual((view["buttons"][0]["enabled"], view["buttons"][0]["why"]), (False, "먼저 설정에서 폴더를 연결해 주세요."))
        self.assertEqual(view["buttons"][1]["text"], "설정으로 가기")

    def test_three_waiting_posts_turn_publish_off_with_the_limit_sentence(self):
        rows = rows_of(("a", st.MERGE_PENDING), ("b", st.MERGE_PENDING), ("c", st.MERGE_PENDING))
        view = self.controller.area_view(detail_of(st.APPROVED), rows)
        self.assertFalse(view["buttons"][0]["enabled"])
        self.assertIn("3개", view["lines"][1])
        self.assertEqual(view["buttons"][0]["why"], T["pg_limit_note"].format(n=3))

    def test_a_merge_pending_post_shows_check_details_and_give_up_with_one_primary(self):
        view = self.controller.area_view(detail_of(st.MERGE_PENDING), [])
        self.assertEqual(self.names(view), ["merge_check", "details", "abandon"])
        self.assertEqual([item["text"] for item in view["buttons"]], ["병합했는지 확인", "자세히 보기", "병합하지 않기로 했어요"])
        self.assertEqual(sum(1 for item in view["buttons"] if item["primary"]), 1)
        self.assertEqual(view["lines"], ["병합 기다리는 중 — GitHub 에서 합쳐 주세요. 앱은 합치지 않아요."])
        self.assertNotIn("승인 취소", " ".join(item["text"] for item in view["buttons"]))

    def test_the_details_show_the_branch_and_the_link_as_letters_with_a_copy_button_only(self):
        self.provider.statuses = {"p1": st.MERGE_PENDING}
        detail = detail_of(st.MERGE_PENDING)
        planned(self.controller, detail, "details")
        view = self.controller.area_view(detail, [])
        self.assertIn(FAKE_BRANCH, view["details"]["lines"][0])
        self.assertIn("2026-11-02 10:30:12", view["details"]["lines"][1])
        self.assertIn(FAKE_LINK[:60], view["details"]["lines"][-1])
        self.assertEqual((view["details"]["copy"]["text"], view["details"]["copy"]["kind"]), ("주소 복사", "link"))
        self.assertEqual(self.controller.copy_payload("link", detail), (FAKE_LINK, ""))
        self.assertIsNone(self.controller.area_view(detail_of(st.MERGE_PENDING, project_id="other"), [])["details"])

    def test_the_result_card_appears_after_publishing_for_that_post_only_and_says_the_four_steps(self):
        self.provider.statuses = {"p1": st.APPROVED}
        detail = detail_of(st.APPROVED)
        planned(self.controller, detail)
        self.controller.publish_dialog(detail, [])
        results = run(lambda **cb: self.controller.start_publish(detail, **cb))
        todo = self.controller.apply_write_ok(results["ok"])
        self.assertTrue(todo["reload_list"] and todo["reload_detail"])
        view = self.controller.area_view(detail_of(st.MERGE_PENDING), [])
        card = view["result"]
        self.assertEqual(card["text"], "올렸어요. 지금은 병합을 기다리는 중이고 아직 공개되지 않았어요.")
        self.assertEqual(len(card["steps"]), 4)
        self.assertIn(FAKE_BRANCH, card["lines"][0])
        self.assertEqual(card["copy"]["text"], "주소 복사")
        self.assertIsNone(self.controller.area_view(detail_of(st.MERGE_PENDING, project_id="other"), [])["result"])

    def test_a_pushed_post_shows_the_deploy_button_and_a_closed_site_switch_shows_the_off_line_instead(self):
        view = self.controller.area_view(detail_of(st.PUSHED), [])
        self.assertEqual((self.names(view), view["buttons"][0]["text"]), (["deploy"], "공개 주소 확인"))
        _p, push_only = make(opened=OPEN_PUSH_ONLY)
        loaded(push_only)
        view = push_only.area_view(detail_of(st.PUSHED), [])
        self.assertEqual((view["buttons"], view["lines"]), ([], [T["pg_deploy_off"]]))

    def test_a_published_post_shows_the_address_as_letters_with_the_copy_button(self):
        view = self.controller.area_view(detail_of(st.PUBLISHED, url="https://example.invalid/chanceblog/posts/x/"), [])
        self.assertEqual(view["lines"], ["공개 주소: https://example.invalid/chanceblog/posts/x/"])
        self.assertEqual(view["published"]["copy"]["kind"], "url")
        self.assertEqual(self.controller.copy_payload("url", detail_of(st.PUBLISHED, url="https://example.invalid/y/")), ("https://example.invalid/y/", ""))
        self.assertEqual(self.controller.copy_payload("url", detail_of(st.PUSHED, url="https://example.invalid/y/")), (None, "pg_copy_none"))
        self.assertEqual(self.controller.copy_payload("url", detail_of(st.PUBLISHED, url=KEY_SHAPE)), (None, "pg_copy_blocked"))

    def test_an_old_committed_post_shows_the_legacy_button_with_its_note(self):
        view = self.controller.area_view(detail_of(st.COMMITTED), [])
        self.assertEqual((self.names(view), view["buttons"][0]["text"]), (["legacy"], "이 PC 의 기록만 되돌리기"))
        self.assertEqual(view["lines"], [T["pg_legacy_note"]])

    def test_posts_without_an_area_have_none(self):
        for status in (st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.PUBLISH_FAILED):
            self.assertIsNone(self.controller.area_view(detail_of(status), []), status)
        self.assertIsNone(self.controller.area_view(None, []))

    def test_the_notice_of_one_post_is_not_shown_on_another(self):
        self.controller.notice = ("ok", "한 줄", "p1")
        self.assertEqual(self.controller.area_view(detail_of(st.APPROVED), [])["notice"], {"level": "ok", "text": "한 줄"})
        self.assertIsNone(self.controller.area_view(detail_of(st.APPROVED, project_id="p2"), [])["notice"])

    def test_the_merge_check_results_are_read_from_the_structure_and_say_one_sentence_each(self):
        self.provider.statuses = {"p1": st.MERGE_PENDING}
        detail = detail_of(st.MERGE_PENDING)
        first = run(lambda **cb: self.controller.start_merge_check(detail, **cb))
        self.controller.apply_write_ok(first["ok"])
        self.assertEqual(self.controller.notice[:2], ("warning", T["pg_merge_not_yet"]))
        self.provider.merged.add("p1")
        second = run(lambda **cb: self.controller.start_merge_check(detail, **cb))
        self.controller.apply_write_ok(second["ok"])
        self.assertEqual(self.controller.notice[:2], ("ok", T["pg_merge_done"]))
        again = run(lambda **cb: self.controller.start_merge_check(detail, **cb))                  # 화면은 아직 '병합 기다리는 중' 인데 서비스는 이미 '올림' 이다(다른 창에서 확인했다)
        self.assertEqual(again["status"], "started")
        self.controller.apply_write_ok(again["ok"])
        self.assertEqual(self.controller.notice[:2], ("ok", T["pg_merge_done"]), "이미 병합을 확인한 글도 같은 한 문장이다(I-1)")
        self.assertEqual(self.controller.start_merge_check(detail_of(st.PUSHED)), ("state", None), "올림으로 다시 읽은 화면에는 병합 확인 단추가 없다")
        self.provider.statuses["p1"] = st.PUBLISHED
        last = run(lambda **cb: self.controller.start_merge_check(detail_of(st.PUBLISHED), **cb))
        self.assertEqual(last["status"], "state", "공개된 글은 병합 확인 단추가 없다")

    def test_the_deploy_results_say_open_or_not_yet(self):
        self.provider.statuses = {"p1": st.PUSHED}
        self.provider.open_after = 2
        detail = detail_of(st.PUSHED)
        first = run(lambda **cb: self.controller.start_deploy(detail, **cb))
        self.controller.apply_write_ok(first["ok"])
        self.assertEqual(self.controller.notice[:2], ("warning", T["pg_deploy_waiting"]))
        second = run(lambda **cb: self.controller.start_deploy(detail, **cb))
        self.controller.apply_write_ok(second["ok"])
        self.assertEqual(self.controller.notice[:2], ("ok", T["pg_deploy_done"]))


class PagesBandViewTest(unittest.TestCase):
    def setUp(self):
        self.provider, self.controller = make()

    def test_no_band_without_waiting_posts(self):
        self.assertIsNone(self.controller.band_view(rows_of(("a", st.APPROVED), ("b", st.PUBLISHED))))
        self.assertIsNone(self.controller.band_view([]))

    def test_the_band_lists_at_most_three_rows_with_title_and_status_and_nothing_else(self):
        rows = rows_of(*(((f"p{index}"), st.MERGE_PENDING) for index in range(5)))
        view = self.controller.band_view(rows)
        self.assertEqual(view["title"], "병합을 기다리는 글이 5개예요(한 번에 3개까지).")
        self.assertEqual(len(view["rows"]), 3)
        self.assertEqual(view["rows"][0]["text"], "제목 p0 · 병합 기다리는 중")
        self.assertEqual(view["rows"][0]["open"]["text"], "열기")
        self.assertEqual(view["full"], T["pg_band_full"])
        self.assertEqual(set(view["rows"][0]), {"id", "text", "open"})
        for row in view["rows"]:
            self.assertNotIn("desktop/post", row["text"], "가지 이름은 띠에 없다")

    def test_two_waiting_posts_show_no_full_note(self):
        view = self.controller.band_view(rows_of(("a", st.MERGE_PENDING), ("b", st.MERGE_PENDING)))
        self.assertEqual((view["title"], view["full"]), ("병합을 기다리는 글이 2개예요(한 번에 3개까지).", ""))


class PagesFailureCoreTest(unittest.TestCase):
    def setUp(self):
        self.provider, self.controller = make()
        loaded(self.controller)

    def fail(self, kind, **extra):
        self.controller.pending = {"kind": "publish", "id": "p1"}
        return self.controller.apply_write_failed(PagesFailure(T["pg_fail_other"], code="X", kind=kind, **extra))

    def test_a_failure_kind_that_is_not_known_becomes_internal(self):
        self.assertEqual(PagesFailure("x", kind="nonsense").kind, "internal")
        for kind in KINDS_OF_FAILURE:
            self.assertEqual(PagesFailure("x", kind=kind).kind, kind)

    def test_the_kinds_that_may_have_changed_the_post_ask_the_screen_to_read_it_again(self):
        for kind in ("state", "fix_post", "operator", "wait", "info"):
            self.assertEqual(self.fail(kind), {"reload": True}, kind)
        for kind in ("retry", "fix_setup", "internal", "off"):
            self.assertEqual(self.fail(kind), {}, kind)

    def test_off_and_info_are_notes_and_the_rest_are_errors(self):
        for kind, level in (("off", "info"), ("info", "info"), ("retry", "error"), ("fix_post", "error"), ("operator", "error"), ("state", "error")):
            self.fail(kind)
            self.assertEqual(self.controller.notice[0], level, kind)

    def test_a_connection_write_failure_is_shown_on_the_card_and_not_on_a_post(self):
        self.controller.pending = {"kind": "connect"}
        todo = self.controller.apply_write_failed(PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup"))
        self.assertEqual(self.controller.conn_notice, ("error", T["pg_fail_repo_invalid"]))
        self.assertTrue(todo["reload_connection"])
        self.controller.pending = {"kind": "access"}
        self.assertFalse(self.controller.apply_write_failed(PagesFailure(T["pg_fail_push_auth"], code="GIT_PUSH_AUTH", kind="fix_setup"))["reload_connection"])

    def test_the_canary_in_a_provider_failure_never_reaches_a_sentence_the_screen_shows(self):
        failure = PagesFailure(T["pg_fail_other"], code="UNEXPECTED_ERROR", kind="internal")
        failure.detail = CANARY
        self.controller.pending = {"kind": "publish", "id": "p1"}
        self.controller.apply_write_failed(failure)
        self.assertNotIn(CANARY, repr(self.controller.notice))
        self.assertNotIn(CANARY, repr(self.controller.area_view(detail_of(st.APPROVED), [])))

    def test_an_unexpected_exception_becomes_one_fixed_sentence_and_the_pending_write_ends(self):
        self.controller.pending = {"kind": "merge_check", "id": "p1"}
        self.controller.apply_write_unexpected(RuntimeError(CANARY))
        self.assertIsNone(self.controller.pending)
        self.assertEqual(self.controller.notice, ("error", T["pg_fail_other"], "p1"))
        self.assertNotIn(CANARY, repr(self.controller.notice))

    def test_a_plan_failure_is_a_note_on_the_post_and_asks_for_a_reread_when_the_post_changed(self):
        detail = detail_of(st.APPROVED)
        self.provider.statuses = {}
        results = run(lambda **cb: self.controller.start_plan(detail, "publish", **cb))
        self.assertEqual(results["status"], "started")
        todo = self.controller.apply_plan_failed(results["failed"])
        self.assertEqual(todo, {"reload": True})
        self.assertEqual(self.controller.notice[0], "error")
        self.assertEqual(self.controller.plan_state, "error")

    def test_the_plan_needs_a_connection_and_the_right_status(self):
        provider, controller = make(connected=False)
        loaded(controller)
        self.assertEqual(controller.start_plan(detail_of(st.APPROVED), "publish"), ("state", None))
        self.assertEqual(self.controller.start_plan(detail_of(st.MERGE_PENDING), "publish"), ("state", None))
        self.assertEqual(self.controller.start_plan(detail_of(st.APPROVED), "details"), ("state", None))
        self.assertEqual(self.controller.start_plan(detail_of(st.APPROVED), "nonsense"), ("state", None))


class PagesTextCoreTest(unittest.TestCase):
    KEYS = sorted(pages_text.PAGES_T)
    COMMAND_NAMES = ("merge-check", "check-deploy", "abandon", "publish-pages", "doctor --online", "connect ", "disconnect ")

    def test_every_pages_text_is_merged_into_the_screen_table_and_nothing_is_overwritten(self):
        for key in self.KEYS:
            self.assertIs(T[key], pages_text.PAGES_T[key], key)
        from chanceblog_desktop.ui.core import (backup_text, blog_text, candidate_text, diag_text, draft_text, key_text, photo_text, post_history_text, post_text, references_text, seed_text, style_text, update_text)
        for other in (backup_text.BACKUP_T, blog_text.BLOG_T, candidate_text.CAND_T, diag_text.DIAG_T, draft_text.DRAFT_T, key_text.KEY_T, photo_text.PHOTO_T, post_history_text.HIST_T, post_text.POST_T, references_text.REF_T,
                      seed_text.SEED_T, style_text.STYLE_T, update_text.UPDATE_T):
            self.assertEqual(set(other) & set(pages_text.PAGES_T), set())
        self.assertTrue(all(key.startswith("pg_") for key in self.KEYS))
        self.assertGreaterEqual(len(self.KEYS), 150)

    def test_no_promise_words_no_english_codes_no_tilde_no_address_and_no_command_name_in_any_text(self):
        for key, value in pages_text.PAGES_T.items():
            with self.subTest(key=key):
                for word in text.FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotRegex(value, r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
                self.assertNotRegex(value, r"Traceback|Exception|Error\b|테마|다크|Dark|어두운")
                self.assertNotIn(chr(0x7E), value)
                self.assertNotIn("://", value)
                self.assertNotIn("{{", value)
                self.assertNotRegex(value, r"/pulls|gh pr|graphql|api\.github")
                for name in self.COMMAND_NAMES:
                    self.assertNotIn(name, value)

    def test_no_text_picks_a_particle_by_the_ending_of_a_value(self):
        pattern = re.compile("[}]([’”']?)( ?)(으로|로|은|는|이|가|을|를|과|와|이나|나|이라|라|이에요|예요)(?![가-힣])")
        self.assertEqual([key for key, value in pages_text.PAGES_T.items() if pattern.search(value)], [])

    def test_every_format_slot_of_a_text_is_a_plain_name(self):
        for key, value in pages_text.PAGES_T.items():
            for slot in re.findall(r"\{([^{}]*)\}", value):
                self.assertRegex(slot, r"^[a-z_]+$", key)

    def test_the_button_names_are_the_ones_the_test_paper_calls(self):
        names = ("폴더 연결", "다른 폴더로 바꾸기", "올리기 권한 확인", "연결 끊기", "끊기", "GitHub 에 올리기", "올리기", "취소", "병합했는지 확인", "병합하지 않기로 했어요", "공개 주소 확인", "주소 복사", "중단", "자세히 보기",
                 "설정으로 가기", "이 PC 의 기록만 되돌리기", "다시 시도", "열기")
        real = set(T.values())
        for name in names:
            self.assertIn(name, real, name)

    def test_the_statuses_the_screen_names_are_the_service_words(self):
        from chanceblog_desktop.service import format as service_format
        for status in (st.MERGE_PENDING, st.PUSHED, st.PUBLISHED, st.APPROVED):
            self.assertEqual(T["post_status_" + status], service_format.STATUS_KO[status])

    def test_every_text_the_sources_name_exists_and_every_text_is_used_somewhere(self):
        used_text = "\n".join(path.read_text(encoding="utf-8") for path in UI.rglob("*.py") if path.name != "pages_text.py")
        named = set(re.findall(r'["\'](pg_[a-z0-9_]+)["\']', used_text))
        self.assertEqual(sorted(named - set(self.KEYS)), [], "소스가 부르는데 문구표에 없는 글")
        self.assertEqual([key for key in self.KEYS if key not in named], [], "죽은 글")

    def test_every_failure_sentence_the_adapter_can_pick_exists(self):
        from chanceblog_desktop.ui import pages_adapter
        for code, (kind, key) in pages_adapter.FAILURES.items():
            self.assertIn(kind, KINDS_OF_FAILURE, code)
            self.assertIn(key, T, code)
        for item, (kind, key) in pages_adapter.CONTENT_ITEMS.items():
            self.assertIn(kind, KINDS_OF_FAILURE, item)
            self.assertIn(key, T, item)

    def test_the_connection_states_and_problems_the_provider_can_return_all_have_a_sentence(self):
        self.assertEqual(set(CONNECTION_STATES), {"none", "connected", "invalid", "unreadable"})
        from chanceblog_desktop.ui.core import pages_view
        self.assertEqual(set(pages_view.PROBLEM_TEXT), {"repo", "not_main", "settings", "shape", "config"})
        from chanceblog_desktop.ui.core import pages as pages_values
        self.assertEqual(set(pages_view.PROBLEM_TEXT), set(pages_values.PROBLEMS), "연결 카드가 말하는 문제 종류와 값 객체가 아는 종류가 같다")
        for key in pages_view.PROBLEM_TEXT.values():
            self.assertIn(key, T)
        for key in pages_view.WORKING_TEXT.values():
            self.assertIn(key, T)


class PagesFakeProviderTest(unittest.TestCase):
    def test_the_fake_provider_has_the_whole_interface_and_every_write_is_in_memory_only(self):
        public = sorted(name for name in dir(PagesProvider) if not name.startswith("_") and callable(getattr(PagesProvider, name)))
        for name in public:
            self.assertIn(name, FakePagesProvider.__dict__, name)
        source = (UI / "core" / "pages_fake.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = {alias.name.split(".")[-1] for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names} | {getattr(node, "module", None) or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertFalse(imported & {"service", "subprocess", "socket", "pathlib", "os", "shutil"})

    def test_the_fake_moves_a_post_only_in_the_directions_of_the_service_table(self):
        provider = FakePagesProvider()
        provider.statuses = {"p": st.APPROVED}
        progress, cancelled = (lambda *a: None), (lambda: False)
        from chanceblog_desktop.ui.core.pages import AbandonRequest, DeployRequest, LegacyCancelRequest, MergeCheckRequest, PublishRequest
        with self.assertRaises(PagesFailure):
            provider.merge_check(MergeCheckRequest("p"), progress, cancelled)
        provider.publish(PublishRequest("p", True), progress, cancelled)
        self.assertEqual(provider.statuses["p"], st.MERGE_PENDING)
        with self.assertRaises(PagesFailure):
            provider.publish(PublishRequest("p", True), progress, cancelled)
        provider.merged.add("p")
        provider.merge_check(MergeCheckRequest("p"), progress, cancelled)
        self.assertEqual(provider.statuses["p"], st.PUSHED)
        provider.check_deploy(DeployRequest("p"), progress, cancelled)
        self.assertEqual(provider.statuses["p"], st.PUBLISHED)
        with self.assertRaises(PagesFailure):
            provider.abandon(AbandonRequest("p", True), progress, cancelled)
        provider.statuses["q"] = st.COMMITTED
        provider.cancel_legacy(LegacyCancelRequest("q", True), progress, cancelled)
        self.assertEqual(provider.statuses["q"], st.PUBLISH_FAILED)

    def test_the_fake_refuses_a_fourth_waiting_post_like_the_service(self):
        provider = FakePagesProvider()
        provider.statuses = {"a": st.MERGE_PENDING, "b": st.MERGE_PENDING, "c": st.MERGE_PENDING, "d": st.APPROVED}
        from chanceblog_desktop.ui.core.pages import PublishRequest
        with self.assertRaises(PagesFailure) as caught:
            provider.publish(PublishRequest("d", True), lambda *a: None, lambda: False)
        self.assertEqual(caught.exception.code, "PAGES_MERGE_LIMIT")


class PagesApprovalSentencesCoreTest(unittest.TestCase):
    """F-26(결정 D-928) — '이 앱은 글을 어디에도 올리지 않아요' 세 문장(화면 부제·승인 확인창·승인 뒤 알림)은 **열린 판의 Pages 글에서만** 새 열쇠를 쓰고 닫힌 판과 네이버 글은 옛 문장 그대로다.
    화면(Qt) 시험은 앱 검사(CI)가 건너뛰므로 같은 성질을 순수 시험으로도 지킨다(열림 판정은 `posts_view.read_open_state` 한 곳이라 시험이 그 이름을 바꿔 끼운다)."""

    CASES = ((False, PAGES, "post_sub", "post_confirm_body", "post_done_approved"), (False, "naver_a", "post_sub", "post_confirm_body", "post_done_approved"),
             (True, PAGES, "post_sub_open", "post_confirm_body_open", "post_done_approved_open"), (True, "naver_a", "post_sub", "post_confirm_body", "post_done_approved"))

    def test_the_three_sentences_pick_their_keys_by_the_open_state_and_the_platform_only(self):
        from unittest import mock
        from chanceblog_desktop.ui.core.posts import PostOutcome
        for opened, platform, sub, body, done in self.CASES:
            with self.subTest(opened=opened, platform=platform), mock.patch.object(posts_view, "read_open_state", lambda: OPEN_ALL if opened else OpenState()):
                controller = PostsController(FakePostsProvider("normal"), JobRunner())
                controller.platform = platform
                self.assertEqual(controller.view()["sub"], T[sub])
                controller.detail = detail_of(st.REVIEW_REQUIRED)
                controller.approval = lambda: (True, "")
                self.assertEqual(controller.approve_dialog()["body"], T[body].format(name=posts_view.rules.platform_text(platform), revision=3))
                controller.pending = {"kind": "approve", "platform": platform}
                controller.apply_write_ok(PostOutcome("approved"))
                self.assertEqual(controller.notice, ("ok", T[done]))

    def test_the_new_sentences_do_not_say_the_app_never_uploads_and_the_old_ones_are_untouched(self):
        for key in ("post_sub_open", "post_confirm_body_open", "post_done_approved_open"):
            self.assertNotIn("어디에도 올리지 않아요", T[key], key)
            self.assertIn("올리", T[key] + "올리", key)
        self.assertIn("어디에도 올리지 않아요", T["post_sub"] + T["post_confirm_body"] + T["post_done_approved"])
        self.assertIn("아직 아무 곳에도 올라가지 않았어요", T["post_done_approved_open"])
        self.assertIn("GitHub 에 올리기", T["post_confirm_body_open"] + T["post_sub_open"])


def recording_pages(base):
    """`base` 공급자의 공개 메서드마다 부른 스레드를 적어 두는 하위 클래스(글 흐름의 `ThreadRuleBehaviourTest` 와 같은 방식 — 공급자 틀 `PagesProvider` 의 메서드 열 개)."""
    namespace = {}
    for name in dir(PagesProvider):
        if name.startswith("_") or not callable(getattr(PagesProvider, name)):
            continue

        def make_call(method):
            def call(self, *args, **kwargs):
                self.threads.setdefault(method, []).append(threading.current_thread())
                return getattr(base, method)(self, *args, **kwargs)
            return call
        namespace[name] = make_call(name)
    namespace["threads"] = None
    return type("Recording" + base.__name__, (base,), namespace)


class PagesThreadBehaviourTest(unittest.TestCase):
    """접속 호출(공급자 호출)이 모두 작업 스레드에서만 돈다 — 컨트롤러가 시작할 수 있는 열 메서드 전부(MU-20 의 행동 쪽 시험, 소스 쪽은 `ThreadRuleSourceTest`)."""

    def test_every_one_of_the_ten_provider_methods_runs_on_a_job_thread_and_never_on_the_main_thread(self):
        provider = recording_pages(FakePagesProvider)()
        provider.threads = {}
        provider.statuses = {"a": st.APPROVED, "m": st.MERGE_PENDING, "u": st.PUSHED, "c": st.COMMITTED}
        _p, controller = make(provider=provider)
        loaded(controller)
        detail_a, detail_m, detail_u, detail_c = (detail_of(status, project_id=key) for key, status in (("a", st.APPROVED), ("m", st.MERGE_PENDING), ("u", st.PUSHED), ("c", st.COMMITTED)))
        self.assertEqual(run(lambda **cb: controller.start_check_access(**cb))["status"], "started")
        planned(controller, detail_a)
        self.assertIsNotNone(controller.publish_dialog(detail_a, []))
        self.assertEqual(run(lambda **cb: controller.start_publish(detail_a, **cb))["status"], "started")
        self.assertEqual(run(lambda **cb: controller.start_merge_check(detail_m, **cb))["status"], "started")
        self.assertIsNotNone(controller.abandon_dialog(detail_m))
        self.assertEqual(run(lambda **cb: controller.start_abandon(detail_m, **cb))["status"], "started")
        self.assertEqual(run(lambda **cb: controller.start_deploy(detail_u, **cb))["status"], "started")
        self.assertIsNotNone(controller.legacy_dialog(detail_c))
        self.assertEqual(run(lambda **cb: controller.start_legacy(detail_c, **cb))["status"], "started")
        self.assertIsNotNone(controller.disconnect_dialog())
        self.assertEqual(run(lambda **cb: controller.start_disconnect(**cb))["status"], "started")
        self.assertEqual(run(lambda **cb: controller.start_connect("C:/예시/저장소", **cb))["status"], "started")
        wanted = sorted(name for name in dir(PagesProvider) if not name.startswith("_") and callable(getattr(PagesProvider, name)))
        self.assertEqual(len(wanted), 10)
        self.assertEqual(sorted(provider.threads), wanted, "열 메서드를 모두 불러 보았다 — 시험이 헛돌지 않는다")
        for method, found in provider.threads.items():
            for thread in found:
                with self.subTest(method=method):
                    self.assertIsNot(thread, threading.main_thread(), "화면 스레드에서 공급자를 불렀다")
                    self.assertTrue(thread.name.startswith("job-"), thread.name)
                    self.assertTrue(thread.daemon, "작업 스레드는 데몬이라 앱을 닫아도 막지 않는다")

    def test_a_controller_that_calls_the_provider_on_the_calling_thread_is_caught_by_the_same_recording(self):
        """검사가 헛돌지 않는다 — 화면 스레드에서 곧바로 부르는 합성 컨트롤러는 기록이 메인 스레드를 가리킨다."""
        provider = recording_pages(FakePagesProvider)()
        provider.threads = {}
        provider.load_connection(lambda *a: None, lambda: False)
        self.assertEqual([thread for found in provider.threads.values() for thread in found], [threading.main_thread()])


if __name__ == "__main__":
    unittest.main()
