"""초안 → 글 검토 다리와 앱 안 연습용 글(BRIDGE, 결정 D-1070 이후)의 실제 공급자(`ui/posts_adapter.py`) 시험 — **진짜 서비스**를 임시 데이터 폴더에서 돌린다(네트워크·git·실제 키 없음, PySide6 없이 돈다).

지키는 것:
  1) 연습용 글은 **진짜 검토 길을 지난다**: 실제 가져오기 → Pages 검토(관문 막힘 없음) → 승인할 수 있다. 번호는 실제 목록으로 센다. 만든 글은 어떤 곳에도 올라가지 않았다(서비스 호출 0·바깥 접속 0).
  2) 같은 제목+같은 본문 검사(`ImportRequest.check_same`)는 실제 저장소에서 **읽기만** 한다(데이터 폴더가 한 바이트도 안 바뀐다). 줄 끝·앞뒤 빈 줄·제목 공백만 다른 글은 같은 글로 보고, 본문이나 제목이 다르면 새 글이다.
     검사가 걸려도 **막지 않는다**: 읽다가 오류가 나도(목록·본문) 가져오기는 이어 가고, 같은 제목이 아주 많아도 가장 최근 `SAME_CHECK_MAX` 편까지만 읽으며, 취소하면 아무것도 만들지 않는다. 처음 쓰는 빈 데이터 폴더에서도 가져온다.
  3) 관문(비밀 모양·NUL·빈 글·한도)은 `check_same` 이 켜져 있어도 같은 고정 문장으로 막는다(검사가 관문을 우회하는 길이 아니다).
  4) 가짜 공급자와 실제 공급자가 같은 일에 같은 결과를 낸다(가짜가 실제와 다르게 굴지 않는다).
  5) 컨트롤러를 실제 공급자와 이어 운영자가 누르는 순서 그대로: 다리로 보냄 → 가져옴 → 새 글 상세 → 검토 → 승인할 수 있다. 같은 글을 또 보내면 확인 줄 → `그 글 열기`/`그래도 새 글로`.
가짜 비밀은 조립한 문자열이고 실제 글·블로그 이름은 어디에도 없다.
"""
import ast
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_support as ss  # noqa: E402
import test_ui_posts_core as pc  # noqa: E402
from test_ui_posts_edit_adapter import tree_stats  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import own_posts, projects  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import jobs, post_fake, post_practice, post_rules as rules, posts, posts_view, text  # noqa: E402

T = text.T
SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
ALWAYS = lambda: True  # noqa: E731
KEY = ss.KEY
PAGES = posts.PAGES
VALUES = posts.PagesValues("생활정보", "ko", "https://images.example.invalid/a.jpg", ("에너지", "생활"), "")
PAGES_FORM = {"category": "생활정보", "lang": "ko", "image_url": "https://images.example.invalid/a.jpg", "tags": "", "description": ""}
TITLE = "에너지 절약 습관"
BODY = ss.ko_text(1700)                                                                # 읽는 글자가 1,000자를 넘는다 — 검토 관문(`LEN_BODY`)을 지난다


def request(title=TITLE, body=BODY, *, check_same=True, kind="markdown"):
    return posts.ImportRequest(kind, title, body, check_same=check_same)


def service_error(code="CONTENT_NOT_FOUND"):
    return AppError(code, detail="시험용 읽기 오류")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = ss.make_ctx(self.tmp.name, repo="")
        ss.naver_profiles(self.ctx)
        self.provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: self.ctx)
        self.root = Path(self.tmp.name)

    def add(self, title=TITLE, body=BODY, minutes=1):
        """글 하나를 가져온다(시계를 흘려 갱신 시각이 서로 다르게) → 글 번호."""
        self.ctx.clock.advance(minutes=minutes)
        return projects.new_project(self.ctx, title, body).project_id

    def count(self):
        return len(projects.list_projects(self.ctx))

    def failure_of(self, call, *args, **kwargs):
        with self.assertRaises(posts.PostFailure) as raised:
            call(*args, **kwargs)
        return raised.exception

    def controller(self):
        controller = posts_view.PostsController(self.provider, jobs.JobRunner())
        controller.apply_loaded(self.provider.load_posts(SAFE, NEVER))
        return controller


class PracticeRealTest(Base):
    def make_practice(self, number=1):
        return self.provider.import_post(posts.ImportRequest("markdown", post_practice.title_for(number), post_practice.BODY), SAFE, NEVER)

    def test_the_practice_post_goes_through_the_real_review_without_a_block_and_can_be_approved(self):
        outcome = self.make_practice()
        self.assertEqual((outcome.kind, outcome.detail.title), ("imported", "[시험] 연습용 글 1"))
        project_id = outcome.detail.project_id
        reviewed = self.provider.review_post(posts.ReviewRequest(project_id, PAGES, VALUES), SAFE, NEVER)
        report = reviewed.review
        self.assertEqual((report.gate_ok, report.gate_codes, report.gate_details), (True, (), ()), "서비스 관문이 막은 것이 없다 — 분량·언어·비밀 모양·경로·AI 흔적")
        self.assertEqual(report.spots, (), "비밀 모양이 없다")
        self.assertNotEqual(report.health.stage, rules.HEALTH_STOP, "글 점검(건강 효과 단정·확인이 필요한 주장)에 걸리지 않는다")
        approved = self.provider.approve_post(posts.ApproveRequest(project_id, PAGES, report.revision, False, report.pages), SAFE, NEVER)
        self.assertEqual(approved.detail.platform(PAGES).status, st.APPROVED, "연습의 목적 — 검토 시작에서 승인까지 막힘 없이 따라 할 수 있다")

    def test_the_practice_post_is_only_stored_and_nothing_is_uploaded_or_approved(self):
        git_calls = []
        self.ctx.git = lambda *args, **kwargs: git_calls.append(args)

        def refuse(*args, **kwargs):
            raise AssertionError("바깥과 닿는 호출이 불렸다")

        outside_before = {path: data for path, data in ss.tree_snapshot(self.root).items() if not path.startswith("data/")}
        with mock.patch.object(socket.socket, "connect", refuse), mock.patch.object(subprocess, "Popen", refuse):
            outcome = self.make_practice()
        self.assertEqual([(item.platform, item.status) for item in outcome.detail.platforms], [(PAGES, st.NOT_STARTED), (posts.NAVER_A, st.NOT_STARTED), (posts.NAVER_B, st.NOT_STARTED)])
        self.assertEqual(git_calls, [])
        self.assertEqual([name for name in self.ctx.backend.calls if name[0] not in ("inspect", "expected_url")], [])
        self.assertEqual({path: data for path, data in ss.tree_snapshot(self.root).items() if not path.startswith("data/")}, outside_before, "쓰기는 데이터 폴더 안뿐이다")

    def test_the_number_comes_from_the_real_list_and_a_normal_post_does_not_count(self):
        self.add("보통 글")
        rows = self.provider.load_posts(SAFE, NEVER).rows
        self.assertEqual(post_practice.next_number(rows), 1)
        self.make_practice(1)
        self.make_practice(2)
        rows = self.provider.load_posts(SAFE, NEVER).rows
        self.assertEqual(sorted(row.title for row in rows if rules.is_try_title(row.title)), ["[시험] 연습용 글 1", "[시험] 연습용 글 2"])
        self.assertEqual(post_practice.next_number(rows), 3)

    def test_the_controller_with_the_real_provider_makes_one_numbered_post_per_press_and_opens_it(self):
        controller = self.controller()
        self.assertEqual(pc.drive(controller, controller.start_practice)[:2], ("started", "ok"))
        self.assertEqual((self.count(), controller.detail.title, controller.detail_state), (1, "[시험] 연습용 글 1", "normal"))
        self.assertEqual(controller.open_id, controller.detail.project_id)
        controller.apply_loaded(self.provider.load_posts(SAFE, NEVER))
        self.assertEqual(pc.drive(controller, controller.start_practice)[:2], ("started", "ok"))
        self.assertEqual((self.count(), controller.detail.title), (2, "[시험] 연습용 글 2"), "누를 때마다 번호가 하나씩 는다")
        self.assertEqual(len({row.title for row in projects.list_projects(self.ctx)}), 2)

    def test_a_fast_double_press_with_the_real_provider_makes_exactly_one_post(self):
        controller = self.controller()
        results = {}
        callbacks = {"on_done": lambda result, _payload: results.setdefault("ok", result), "on_error": lambda failure, _payload: results.setdefault("failed", failure)}
        status, job = controller.start_practice(**callbacks)
        self.assertEqual(status, "started")
        statuses = [controller.start_practice(**callbacks)[0] for _ in range(5)]
        job.join(20)
        statuses.append(controller.start_practice(**callbacks)[0])                       # 작업은 끝났지만 결과를 아직 받지 않은 틈
        controller.apply_write_ok(results["ok"])
        self.assertEqual(statuses, ["busy"] * 6)
        self.assertEqual((self.count(), controller.detail.title), (1, "[시험] 연습용 글 1"))

    def test_the_practice_post_opened_from_the_controller_reviews_and_approves_like_any_post(self):
        controller = self.controller()
        pc.drive(controller, controller.start_practice)
        self.assertEqual(pc.drive(controller, lambda **cb: controller.start_review(PAGES, PAGES_FORM, **cb))[:2], ("started", "ok"))
        self.assertEqual(controller.view()["detail"]["review"]["panel"]["result"]["state"], "ready", "막힘 없는 검토 결과")
        self.assertEqual(controller.approval(), (True, ""))


class SameContentRealTest(Base):
    def setUp(self):
        super().setUp()
        self.existing = self.add()

    def import_(self, title=TITLE, body=BODY, **kwargs):
        return self.provider.import_post(request(title, body, **kwargs), SAFE, NEVER)

    def test_the_same_title_and_body_gives_a_same_outcome_creates_nothing_and_changes_no_byte(self):
        before = tree_stats(self.root)
        outcome = self.import_()
        self.assertEqual((outcome.kind, outcome.detail, outcome.same.project_id, outcome.same.title), ("same", None, self.existing, TITLE))
        self.assertEqual(self.count(), 1)
        self.assertEqual(tree_stats(self.root), before, "읽기만 했다 — 파일·폴더·수정 시각 모두 그대로")

    def test_only_line_ends_edges_and_title_spacing_differ_is_still_the_same_post(self):
        for name, title, body in (("줄 끝", TITLE, BODY.replace(chr(10), chr(13) + chr(10))), ("끝 줄바꿈", TITLE, BODY + chr(13) + chr(10) * 3), ("앞 빈 줄", TITLE, chr(10) * 2 + BODY),
                                  ("제목 공백", "  에너지   절약  습관 ", BODY)):
            with self.subTest(case=name):
                outcome = self.import_(title, body)
                self.assertEqual((outcome.kind, outcome.same.project_id), ("same", self.existing))
        self.assertEqual(self.count(), 1)

    def test_a_different_body_or_a_different_title_is_imported_as_a_new_post(self):
        self.assertEqual(self.import_(body=BODY + "\n\n덧붙인 문단이에요.").kind, "imported")
        self.assertEqual(self.import_("다른 제목").kind, "imported")
        self.assertEqual(self.import_(body=BODY.replace("에너지", "전기", 1)).kind, "imported", "낱말 하나만 달라도 새 글이다")
        self.assertEqual(self.count(), 4)

    def test_without_the_check_the_same_text_is_imported_again_as_before(self):
        outcome = self.import_(check_same=False)
        self.assertEqual((outcome.kind, self.count()), ("imported", 2), "붙여 넣기·복제·파일은 같은 글이어도 새 글을 만들고 알림만 보인다(예전 그대로)")
        self.assertEqual(posts.ImportRequest("markdown", TITLE, BODY).check_same, False)

    def test_the_html_kind_never_uses_the_check(self):
        outcome = self.provider.import_post(posts.ImportRequest("html", TITLE, "<p>" + BODY + "</p>", check_same=True), SAFE, NEVER)
        self.assertEqual((outcome.kind, self.count()), ("imported", 2))

    def test_the_check_only_looks_at_the_same_title_and_never_opens_other_posts(self):
        self.add("전혀 다른 제목")
        opened = []
        real = projects.show_project

        def spy(ctx, project_id, *args, **kwargs):
            opened.append(project_id)
            return real(ctx, project_id, *args, **kwargs)

        with mock.patch.object(posts_adapter.project_service, "show_project", spy):
            self.assertEqual(self.import_().kind, "same")
        self.assertEqual(opened, [self.existing], "제목이 같은 글의 본문만 읽는다")

    def test_the_newest_same_title_posts_are_read_first_and_only_up_to_the_cap(self):
        self.add(TITLE, BODY + "\n\n둘째 글", minutes=1)
        self.add(TITLE, BODY + "\n\n셋째 글", minutes=1)
        with mock.patch.object(posts_adapter, "SAME_CHECK_MAX", 2):
            self.assertEqual(self.import_().kind, "imported", "가장 오래된 같은 글은 최근 둘 밖이라 읽지 않는다 — 막지 않고 새 글")
        self.assertEqual(self.count(), 4)
        self.assertEqual(self.import_().kind, "same", "한도 안(기본 스무 편)이면 찾는다")
        self.assertEqual(posts_adapter.SAME_CHECK_MAX, 20)

    def test_a_read_error_in_the_list_or_in_one_post_never_blocks_the_import(self):
        real_list = projects.list_projects

        def flaky_list(ctx, *args, **kwargs):
            if ctx.read_only_store:
                raise service_error()
            return real_list(ctx, *args, **kwargs)

        with mock.patch.object(posts_adapter.project_service, "list_projects", flaky_list):
            outcome = self.import_()
        self.assertEqual((outcome.kind, self.count()), ("imported", 2), "목록을 못 읽으면 같은 글이 없는 것으로 보고 가져온다")
        newest = self.add(TITLE, BODY + "\n\n최근 글")
        real_show = projects.show_project

        def flaky_show(ctx, project_id, *args, **kwargs):
            if ctx.read_only_store and project_id == newest:
                raise service_error()
            return real_show(ctx, project_id, *args, **kwargs)

        with mock.patch.object(posts_adapter.project_service, "show_project", flaky_show):
            self.assertEqual(self.import_().kind, "same", "한 글을 못 읽어도 다음 글을 계속 본다")

    def test_a_first_import_into_an_empty_data_folder_still_works(self):
        with tempfile.TemporaryDirectory() as fresh:
            ctx = ss.make_ctx(fresh, repo="")
            provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: ctx)
            outcome = provider.import_post(request(), SAFE, NEVER)
            self.assertEqual(outcome.kind, "imported")
            self.assertEqual(len(projects.list_projects(ctx)), 1)

    def test_a_cancel_creates_nothing_with_or_without_a_match(self):
        for title in (TITLE, "겹치지 않는 제목"):
            with self.subTest(title=title):
                before = self.count()
                with self.assertRaises(jobs.JobCancelled):
                    self.provider.import_post(request(title), SAFE, ALWAYS)
                self.assertEqual(self.count(), before)

    def test_the_gates_say_the_same_sentence_with_or_without_the_check(self):
        cases = {"비밀 모양": BODY + "\n\n" + KEY, "NUL": BODY + chr(0) + "끝", "빈 본문": "  \n ", "한도 넘김": "가" * (own_posts.MAX_TEXT_CHARS + 1)}
        for name, body in cases.items():
            with self.subTest(case=name):
                plain = self.failure_of(self.provider.import_post, request(TITLE + " 둘", body, check_same=False), SAFE, NEVER)
                checked = self.failure_of(self.provider.import_post, request(TITLE + " 둘", body, check_same=True), SAFE, NEVER)
                self.assertEqual((checked.user_message, checked.code, checked.kind), (plain.user_message, plain.code, plain.kind), "검사가 관문 문장을 바꾸거나 우회하지 않는다")
                self.assertNotIn(KEY, checked.user_message)
        self.assertEqual(self.count(), 1)

    def test_a_blank_title_is_never_matched_and_the_service_refuses_it_as_before(self):
        plain = self.failure_of(self.provider.import_post, request(" ", BODY, check_same=False), SAFE, NEVER)
        checked = self.failure_of(self.provider.import_post, request(" ", BODY, check_same=True), SAFE, NEVER)
        self.assertEqual((checked.user_message, checked.code), (plain.user_message, plain.code))

    def test_the_check_makes_no_outgoing_call(self):
        git_calls = []
        self.ctx.git = lambda *args, **kwargs: git_calls.append(args)

        def refuse(*args, **kwargs):
            raise AssertionError("바깥과 닿는 호출이 불렸다")

        with mock.patch.object(socket.socket, "connect", refuse), mock.patch.object(subprocess, "Popen", refuse):
            self.assertEqual(self.import_().kind, "same")
            self.assertEqual(self.import_("다른 제목").kind, "imported")
        self.assertEqual(git_calls, [])
        self.assertEqual([name for name in self.ctx.backend.calls if name[0] not in ("inspect", "expected_url")], [])


class BridgeRealRoadTest(Base):
    """초안 화면에서 보낸 글을 컨트롤러(실제 공급자)가 받아 끝까지 — 다시 붙여 넣지 않고 새 글 상세·검토·승인 가능까지."""

    def test_a_sent_draft_becomes_a_new_post_whose_detail_opens_and_whose_review_has_no_block(self):
        controller = self.controller()
        self.assertTrue(controller.open_bridge())
        status, ended, todo = pc.drive(controller, lambda **cb: controller.start_import("초안에서 보낸 글", BODY, **cb))
        self.assertEqual((status, ended, todo), ("started", "ok", {"reload_list": True}))
        self.assertEqual((self.count(), controller.detail.title, controller.import_open), (1, "초안에서 보낸 글", False))
        self.assertEqual(controller.open_id, controller.detail.project_id, "새 글의 상세가 곧바로 열린다")
        self.assertEqual(pc.drive(controller, lambda **cb: controller.start_review(PAGES, PAGES_FORM, **cb))[:2], ("started", "ok"))
        self.assertEqual(controller.view()["detail"]["review"]["panel"]["result"]["state"], "ready")
        self.assertEqual(controller.approval(), (True, ""))

    def test_sending_the_same_draft_twice_asks_first_and_open_or_again_do_what_they_say(self):
        controller = self.controller()
        controller.open_bridge()
        pc.drive(controller, lambda **cb: controller.start_import("초안에서 보낸 글", BODY, **cb))
        first = controller.detail.project_id
        controller.apply_loaded(self.provider.load_posts(SAFE, NEVER))
        # 두 번째 보내기 — 줄 끝만 다른 같은 글
        self.assertTrue(controller.open_bridge())
        status, ended, todo = pc.drive(controller, lambda **cb: controller.start_import("초안에서 보낸 글", BODY.replace(chr(10), chr(13) + chr(10)), **cb))
        self.assertEqual((status, ended, todo, self.count()), ("started", "ok", {}, 1), "새 글을 만들지 않고 확인 줄을 보인다")
        view = controller.import_view(5, 5000, "초안에서 보낸 글")
        self.assertEqual(view["same"]["note"], rules.same_title_note("초안에서 보낸 글", controller.data.rows))
        self.assertEqual(controller.open_same_post(), first, "`그 글 열기` — 이미 있는 글")
        self.assertEqual(self.count(), 1)
        # 다시 보내고 `그래도 새 글로`
        controller.open_bridge()
        pc.drive(controller, lambda **cb: controller.start_import("초안에서 보낸 글", BODY, **cb))
        self.assertTrue(controller.again_import())
        status, ended, todo = pc.drive(controller, lambda **cb: controller.start_import("초안에서 보낸 글", BODY, **cb))
        self.assertEqual((ended, self.count()), ("ok", 2), "막지 않는다 — 일부러 하나 더")
        self.assertNotEqual(controller.detail.project_id, first)

    def test_a_pasted_import_is_not_asked_even_for_the_same_text(self):
        controller = self.controller()
        self.add("붙여 넣은 글", BODY)
        controller.apply_loaded(self.provider.load_posts(SAFE, NEVER))
        controller.open_import()
        self.assertEqual(pc.drive(controller, lambda **cb: controller.start_import("붙여 넣은 글", BODY, **cb))[:2], ("started", "ok"))
        self.assertEqual(self.count(), 2)


class FakeMatchesRealTest(Base):
    """가짜 공급자와 실제 공급자가 같은 요청에 같은 결과를 낸다 — 가짜가 실제와 다르게 굴지 않게."""

    def pair(self, title=TITLE, body=BODY):
        fake = post_fake.FakePostsProvider("empty")
        fake.add_post(title, body)
        self.add(title, body)
        return fake

    @staticmethod
    def outcome(provider, ask):
        try:
            result = provider.import_post(ask, SAFE, NEVER)
        except posts.PostFailure as failure:
            return ("refused", failure.kind, failure.code)
        return (result.kind, result.same.title if result.same is not None else result.detail.title, result.same.revision if result.same is not None else 0)

    def test_the_same_request_gets_the_same_answer_for_every_shape_of_resend(self):
        asks = {
            "같은 글": request(),
            "줄 끝만 다름": request(body=BODY.replace(chr(10), chr(13) + chr(10))),
            "앞뒤 빈 줄": request(body=chr(10) + BODY + chr(10) * 2),
            "제목 공백": request(title=" 에너지   절약 습관 "),
            "본문이 다름": request(body=BODY + "\n\n덧붙임"),
            "제목이 다름": request(title="다른 제목"),
            "검사 없음": request(check_same=False),
            "html": request(body="<p>" + BODY + "</p>", kind="html"),
            "빈 제목": request(title=" "),
            "빈 본문": request(body=" "),
            "키 모양": request(body=BODY + "\n\n" + KEY),
        }
        for name, ask in asks.items():
            with self.subTest(request=name):
                fake = self.pair()
                self.assertEqual(self.outcome(fake, ask), self.outcome(self.provider, ask))

    def test_the_fake_and_the_real_one_leave_the_same_number_of_posts(self):
        for check_same in (True, False):
            with self.subTest(check_same=check_same):
                fake = self.pair()
                before_real = self.count()
                before_fake = len(fake.projects)
                self.outcome(fake, request(check_same=check_same))
                self.outcome(self.provider, request(check_same=check_same))
                self.assertEqual(len(fake.projects) - before_fake, self.count() - before_real)


class AdapterShapeTest(unittest.TestCase):
    """같은 글 검사가 정해진 자리에서 정해진 순서로만 있는지 소스를 읽어 못박는다(시험 코드이지 실행 때의 방어가 아니다)."""
    PATH = ROOT / "src" / "chanceblog_desktop" / "ui" / "posts_adapter.py"

    def setUp(self):
        self.tree = ast.parse(self.PATH.read_text(encoding="utf-8"))
        self.parents = {child: parent for parent in ast.walk(self.tree) for child in ast.iter_child_nodes(parent)}

    def method(self, name):
        found = [node for node in ast.walk(self.tree) if isinstance(node, ast.FunctionDef) and node.name == name]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def test_the_same_check_is_called_only_from_the_import_and_only_under_the_ask_of_the_request(self):
        callers = sorted(self.function_of(node) for node in ast.walk(self.tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_same_post")
        self.assertEqual(callers, ["import_post"])
        source = ast.unparse(self.method("import_post"))
        self.assertIn("if request.check_same and request.kind != 'html':", source)
        self.assertLess(source.index("check_pasted_text"), source.index("_same_post"), "관문(한도·NUL·빈 글)이 먼저다")
        self.assertLess(source.index("_same_post"), source.index("new_project"), "찾은 뒤에 만든다")
        self.assertLess(source.index("cancelled()"), source.index("PostOutcome('same'"), "취소를 먼저 본다")

    def function_of(self, node):
        while node is not None and not isinstance(node, ast.FunctionDef):
            node = self.parents.get(node)
        return node.name if node is not None else ""

    def test_the_check_reads_with_the_read_only_context_and_writes_nothing(self):
        method = self.method("_same_post")
        calls = [ast.unparse(node.func) for node in ast.walk(method) if isinstance(node, ast.Call)]
        self.assertEqual(sorted({name for name in calls if name.startswith("project_service.")}), ["project_service.list_projects", "project_service.show_project"])
        self.assertIn("ctx.reading_only", calls)
        self.assertFalse([name for name in calls if name.rsplit(".", 1)[-1] in ("new_project", "import_html", "edit_project", "save", "store", "write_text", "mkdir", "open")])
        reading = ast.unparse(method)
        self.assertIn("project_service.list_projects(reading)", reading)
        self.assertIn("project_service.show_project(reading, row.project_id)", reading)
        self.assertNotIn("project_service.list_projects(ctx)", reading)

    def test_the_adapter_uses_no_new_project_service_function(self):
        """어댑터가 쓰는 서비스 함수 열일곱 개의 정확한 목록은 `test_ui_posts_core` 가 못박는다 — 여기서는 BRIDGE 가 `project_service` 쪽에 새 이름을 더하지 않았음을 따로 본다."""
        used = sorted({node.attr for node in ast.walk(self.tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "project_service"})
        self.assertEqual(used, ["edit_project", "import_html", "list_projects", "new_project", "show_project"])


if __name__ == "__main__":
    unittest.main()
