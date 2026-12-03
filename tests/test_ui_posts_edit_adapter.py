"""글 고치기(POSTEDIT, 결정 D-1060 이후)의 실제 공급자(`ui/posts_adapter.py`) 시험 — **진짜 서비스**를 임시 데이터 폴더에서 돌린다(네트워크·git·실제 키 없음, PySide6 없이 돈다).

지키는 것:
  1) **운영자 경로 재현**(2026-12-02 실사용 지적): 글 가져오기(본문 264자) → 검토 시작 → 분량 모자람으로 막힘 → 원고를 읽어 본문을 늘림 → 분량 줄이 '채웠어요' → 저장 → 판이 오르고 승인이 풀림 → 다시 검토 → 막힘 없음 → 승인까지. 실제 서비스로 끝까지.
  2) 분량 줄의 숫자는 서비스 관문(`LEN_BODY`)이 말하는 숫자와 **같다**(여러 모양의 글로 견준다) — 화면 층에 계산이 없다.
  3) 고친 결과(판·되돌아간 플랫폼·상태)는 서비스 규칙 그대로이고, 이미 밖으로 나간 글은 서비스를 부르기 전에 거절하며, 읽은 판이 달라졌으면 덮어쓰지 않는다. 거절은 입력한 글을 되풀이하지 않는 고정 문장이다.
  4) 읽기(원고·분량)는 데이터 폴더를 한 바이트도 바꾸지 않는다. 쓰기는 바깥으로 나가는 호출이 0 이다.
  5) 가짜 공급자와 실제 공급자가 같은 일에 같은 결과(상태·실패 종류·되돌아간 플랫폼)를 낸다(가짜가 실제와 다르게 굴지 않는다).
가짜 비밀은 조립한 문자열이고 실제 글·블로그 이름은 어디에도 없다.
"""
import ast
import hashlib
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

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import gate, own_posts, projects  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import jobs, post_fake, post_rules as rules, posts, posts_view, text  # noqa: E402

T = text.T
SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
KEY = ss.KEY
PAGES, A, B = posts.PAGES, posts.NAVER_A, posts.NAVER_B
VALUES = posts.PagesValues("생활정보", "ko", "https://images.example.invalid/a.jpg", ("에너지", "생활"), "")
SHORT = "에너지 절약은 작은 습관에서 시작돼요. " * 12                    # 운영자 경로의 본문 — 264자(공백 포함), 읽는 글자 204자
MERGE_ID = "desktop/post-20261102-103012-0a1b2c3d@" + "c" * 40


def tree_stats(root):
    """폴더 안 모든 파일의 (크기, 수정 시각, 내용 지문) — 읽기가 아무것도 안 바꿨음을 본다."""
    root = Path(root)
    return {path.relative_to(root).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest()) for path in sorted(root.rglob("*")) if path.is_file()}


def force_status(ctx, project_id, platform, status):
    """저장소의 글 한 플랫폼을 그 상태로 직접 놓는다(서비스의 전이 규칙을 건너뛴다 — '이런 상태의 글이 있을 때' 를 만드는 시험 장치). 상태가 요구하는 값(렌더링 판·발행 주소·가지 식별자·오류 코드)도 함께 채운다."""
    with ctx.store() as store:
        project = store.load(project_id)
        variant = project.variants[platform]
        variant.status = status
        if status in st.APPROVED_STATES:
            variant.rendered, variant.rendered_revision = "렌더링", project.revision
        if status == st.MERGE_PENDING:
            variant.remote_id = MERGE_ID
        if status in (st.PUBLISHED, st.PUBLISHED_MANUAL):
            variant.published_url = "https://blog.naver.com/exampleid/100000000001" if st.family(platform) == st.NAVER else "https://example.invalid/posts/1/"
            variant.published_at = "2026-11-02T01:30:12Z"
        if status == st.PUBLISH_FAILED:
            variant.error_code = "CHECK_FAILED"
        store.save(project)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = ss.make_ctx(self.tmp.name, repo="")
        ss.naver_profiles(self.ctx)
        self.provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: self.ctx)
        self.root = Path(self.tmp.name)

    def new_post(self, title="에너지 절약 습관", body=None):
        return self.provider.import_post(posts.ImportRequest("markdown", title, body if body is not None else ss.ko_text()), SAFE, NEVER).detail.project_id

    def edit(self, project_id, title="고친 제목", body=None, revision=None):
        revision = projects.show_project(self.ctx, project_id).revision if revision is None else revision
        return self.provider.edit_post(posts.EditRequest(project_id, revision, title, ss.ko_text() + "\n\n더 쓴 글" if body is None else body), SAFE, NEVER)

    def review(self, project_id, platform=PAGES):
        return self.provider.review_post(posts.ReviewRequest(project_id, platform, VALUES if platform == PAGES else None), SAFE, NEVER)

    def failure_of(self, call, *args, **kwargs):
        with self.assertRaises(posts.PostFailure) as raised:
            call(*args, **kwargs)
        return raised.exception

    def status(self, project_id, platform=PAGES):
        return ss.status_of(self.ctx, project_id, platform)


class PostEditOperatorPathTest(Base):
    """운영자 경로 재현 — 실제 서비스(임시 폴더·가짜 백엔드)로 끝까지. 점검자 스크립트 `uxaudit_out/c1` 의 같은 길이다."""

    def test_the_whole_road_from_a_too_short_post_to_an_approval_without_importing_again(self):
        self.assertEqual((len(SHORT), len("".join(SHORT.split()))), (264, 204), "운영자 경로의 본문: 264자·읽는 글자 204자")
        project_id = self.new_post("시험 글 하나", SHORT)
        # ① 검토 시작 — 분량이 모자라 막힌다
        blocked = self.review(project_id)
        self.assertEqual((blocked.detail.platform(PAGES).status, blocked.review.gate_ok), (st.REVIEW_REQUIRED, False))
        self.assertEqual(set(blocked.review.gate_codes), {"LEN_SHORT", "LEN_BODY"}, "본문이 너무 짧다는 막힘 둘 — 둘 다 분량 때문이라 글을 늘리면 풀린다")
        self.assertLessEqual(set(blocked.review.gate_codes), rules.LENGTH_CODES)
        # ② 원고를 글 그대로 읽는다 — 단추 `이 글 고치기` 가 하는 일
        source = self.provider.load_source(project_id, SAFE, NEVER)
        self.assertEqual((source.title, source.body, source.revision), ("시험 글 하나", SHORT, 1))
        measure = self.provider.measure_body(source.body)
        self.assertEqual((measure.chars, dict(measure.minimums), measure.limit), (204, {"ko": 1000, "en": 1500}, own_posts.MAX_TEXT_CHARS))
        self.assertEqual(rules.amount_line(measure, PAGES, "ko")["text"], "한글 204자 · 1,000자까지 796자 남았어요")
        # ③ 본문을 늘린다 — 분량 줄이 '채웠어요' 로 바뀐다
        longer = SHORT + "\n\n" + ss.ko_text(1100)
        self.assertEqual(rules.amount_line(self.provider.measure_body(longer), PAGES, "ko")["enough"], True)
        # ④ 저장 — 판이 오르고 검토 중이던 Pages 가 '글 만듦' 으로 돌아간다(승인이 풀린다)
        saved = self.provider.edit_post(posts.EditRequest(project_id, source.revision, "시험 글 하나", longer), SAFE, NEVER)
        self.assertEqual(saved.kind, "edited")
        self.assertEqual((saved.edit.changed, saved.edit.before, saved.edit.after, saved.edit.reset), (True, 1, 2, ((PAGES, st.REVIEW_REQUIRED),)))
        self.assertEqual((saved.detail.revision, saved.detail.platform(PAGES).status), (2, st.DRAFT_GENERATED))
        self.assertEqual(self.status(project_id), st.DRAFT_GENERATED)
        self.assertEqual(projects.show_project(self.ctx, project_id).source_content, longer, "글은 한 글자도 바뀌지 않고 저장됐다")
        # ⑤ 다시 검토 — 막힘이 없다. 승인까지 된다
        again = self.review(project_id)
        self.assertEqual((again.review.gate_ok, again.review.gate_codes, again.review.revision), (True, (), 2))
        approved = self.provider.approve_post(posts.ApproveRequest(project_id, PAGES, 2, False, again.review.pages), SAFE, NEVER)
        self.assertEqual(approved.detail.platform(PAGES).status, st.APPROVED)
        self.assertEqual(len(projects.list_projects(self.ctx)), 1, "같은 제목으로 다시 가져오지 않았다 — 글은 하나뿐이다")

    def test_the_same_road_through_the_controller_with_the_real_provider(self):
        """컨트롤러(순수)까지 실제 공급자로 — 운영자가 누르는 순서 그대로: 열기 → 검토 시작 → `이 글 고치기` → 칸을 늘림 → 확인창 → 저장 → 다시 검토 → 승인할 수 있다."""
        project_id = self.new_post("시험 글 하나", SHORT)
        controller = posts_view.PostsController(self.provider, jobs.JobRunner())
        controller.apply_loaded(self.provider.load_posts(SAFE, NEVER))

        def run(kind, starter):
            results = {}
            status, job = starter(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
            self.assertEqual(status, "started", kind)
            job.join(20)
            return controller.apply_write_ok(results["ok"]) if "ok" in results else controller.apply_write_failed(results["failed"])

        results = {}
        controller.start_open(project_id, on_done=lambda result, _payload: results.setdefault("ok", result))[1].join(20)
        controller.apply_detail(results["ok"])
        run("review", lambda **cb: controller.start_review(PAGES, {"category": "생활정보", "lang": "ko", "image_url": "https://images.example.invalid/a.jpg", "tags": "", "description": ""}, **cb))
        sections = {item["key"]: item for item in controller.view()["detail"]["review"]["panel"]["result"]["sections"]}
        self.assertEqual(sections["gates"]["badge"]["text"], T["post_badge_block"])
        self.assertEqual(sections["gates"]["fix"]["focus"], "body_end", "분량 때문에 막혔으니 `이 글 고치기` 는 편집기 끝으로 바로 간다")
        self.assertTrue(sections["gates"]["lines"][1].endswith(T["post_fix_edit"]))
        self.assertFalse(controller.approval()[0])
        # `이 글 고치기`
        sources = {}
        status, job = controller.start_edit(sections["gates"]["fix"]["focus"], on_done=lambda result, _payload: sources.setdefault("ok", result))
        job.join(20)
        kind, source = controller.apply_source(sources["ok"])
        self.assertEqual((kind, source.body), ("edit", SHORT))
        self.assertEqual(controller.view()["detail"]["editor"]["amount"]["text"], "한글 204자 · 1,000자까지 796자 남았어요")
        controller.edit_text_changed("시험 글 하나", SHORT + "\n\n" + ss.ko_text(1100))
        editor = controller.view()["detail"]["editor"]
        self.assertEqual((editor["amount"]["enough"], editor["save"]["enabled"], editor["dirty"]), (True, True, True))
        self.assertTrue(editor["amount"]["text"].endswith("1,000자 기준을 채웠어요"), editor["amount"]["text"])
        # 저장 — 검토 중이던 Pages 가 되돌아가니 확인창이 먼저다
        dialog = controller.edit_save_dialog()
        self.assertEqual(dialog["title"], T["post_edit_save_title_review"])
        run("edit", lambda **cb: controller.start_edit_save("시험 글 하나", controller.edit_body, **cb))
        self.assertEqual(controller.view()["notice"], {"level": "ok", "text": T["post_edit_done"].format(before=1, after=2) + T["post_edit_done_review"]})
        self.assertEqual((controller.edit_mode, controller.review, controller.approve_asked), ("", None, None))
        self.assertEqual(controller.detail.platform(PAGES).status, st.DRAFT_GENERATED)
        # 다시 검토 → 막힘 없음 → 승인할 수 있다
        run("review", lambda **cb: controller.start_review(PAGES, controller.open_pages(), **cb))
        self.assertEqual(controller.view()["detail"]["review"]["panel"]["result"]["state"], "ready")
        self.assertEqual(controller.approval(), (True, ""))


class PostEditMeasureTest(Base):
    """분량 줄의 숫자는 서비스 관문이 말하는 숫자와 같다 — 여러 모양의 글로 견준다."""
    SAMPLES = {
        "한글 문단": "에너지 절약은 작은 습관에서 시작돼요. " * 12,
        "소제목·목록": "## 작은 습관부터\n\n- 쓰지 않는 전등 끄기\n- 대기 전력 줄이기\n\n### 마무리\n\n한 줄 마무리예요.",
        "이미지·링크": "앞 글 ![설명](https://img.example.invalid/a.png) 뒤 글\n\n[링크 글자](https://example.invalid/page) 입니다.\n\n" + "더 쓴 글이에요. " * 30,
        "굵게·인용·코드": "**굵게** 쓴 글 _기울임_ `코드` 와\n\n> 인용한 글이에요\n\n" + "문단이에요. " * 30,
        "출처 목록": "본문은 이 정도예요. " * 40 + "\n\n## 출처\n\n- [이름](https://example.invalid/s) 출처 목록은 세지 않아요 " * 20,
        "영어": "Saving energy at home starts with small daily habits that add up over time. " * 6,
        "눈에 안 보이는 글자": "가나다​라마⁠바 사ㅤ아자 " * 40,
        "빈 줄 많은 글": "첫 문단이에요.\n\n\n\n\n둘째 문단이에요.\n\n\n   \n셋째 문단이에요.",
    }

    def test_the_amount_is_the_number_the_service_gate_says_in_its_own_sentence(self):
        for name, body in self.SAMPLES.items():
            with self.subTest(sample=name):
                project_id = self.new_post(f"분량 {name}", body)
                counted = self.provider.measure_body(body).chars
                self.assertEqual(counted, gate.readable_chars(body))
                try:
                    report = self.review(project_id).review
                except posts.PostFailure:                                                      # 눈에 안 보이는 글자가 많으면 검토 자체가 파일 모양 검사에서 먼저 거절한다 — 그 글은 숫자 견주기만 한다
                    self.assertEqual(name, "눈에 안 보이는 글자")
                    continue
                said = [line for line in report.gate_details if line.startswith("[LEN_BODY]")]
                if counted < 1000:
                    self.assertTrue(said, f"{name}: 1,000자가 안 되는데 서비스 관문이 분량 막힘을 말하지 않았다")
                    self.assertIn(f" {counted}자 ", said[0], f"{name}: 서비스 관문의 숫자와 분량 줄의 숫자가 다르다")
                else:
                    self.assertFalse(said)

    def test_the_fake_counts_the_same_as_the_real_service_for_every_shape(self):
        fake = post_fake.FakePostsProvider("empty")
        for name, body in self.SAMPLES.items():
            with self.subTest(sample=name):
                self.assertEqual(fake.measure_body(body).chars, self.provider.measure_body(body).chars)
                self.assertEqual(post_fake.fake_readable_chars(body), gate.readable_chars(body))
        for name in ("한글 문단", "소제목·목록"):
            self.assertEqual(fake.measure_body(self.SAMPLES[name]), self.provider.measure_body(self.SAMPLES[name]), "기준표·한도까지 같다")

    def test_the_minimums_and_the_limit_are_the_services_own_values(self):
        measure = self.provider.measure_body("가나다")
        self.assertEqual(dict(measure.minimums), gate.LENGTH_MIN)
        self.assertEqual(measure.limit, own_posts.MAX_TEXT_CHARS)
        fake = post_fake.FakePostsProvider("empty").measure_body("가나다")
        self.assertEqual((dict(fake.minimums), fake.limit), (gate.LENGTH_MIN, own_posts.MAX_TEXT_CHARS), "가짜가 복제해 둔 기준표·한도가 서비스와 같다")
        self.assertEqual(post_fake.LENGTH_MIN, gate.LENGTH_MIN)
        self.assertEqual(post_fake.MEASURE_LIMIT, own_posts.MAX_TEXT_CHARS)

    def test_the_amount_follows_a_changed_service_table(self):
        """분량 기준을 화면에 복제하지 않았다는 증거 — 서비스의 기준표를 바꾸면 분량 줄이 따라 바뀐다."""
        with mock.patch.dict(gate.LENGTH_MIN, {"ko": 300}):
            line = rules.amount_line(self.provider.measure_body(SHORT), PAGES, "ko")
        self.assertEqual(line["text"], "한글 204자 · 300자까지 96자 남았어요")

    def test_a_text_over_the_limit_is_not_counted_and_nothing_throws_on_odd_input(self):
        self.assertIsNone(self.provider.measure_body("가" * (own_posts.MAX_TEXT_CHARS + 1)).chars)
        self.assertEqual(self.provider.measure_body("가" * own_posts.MAX_TEXT_CHARS).chars, own_posts.MAX_TEXT_CHARS)
        for odd in (None, 5, b"x", "", "\x00", "<<<>>>", "[a](" * 3000, "&" * 5000):
            with self.subTest(odd=repr(odd)[:20]):
                self.assertIsInstance(self.provider.measure_body(odd).chars, int)


class PostEditSourceTest(Base):
    def test_the_source_comes_back_exactly_as_saved_with_the_revision(self):
        body = "첫 줄\n\n둘째 **굵은** 줄 <b>태그처럼 보이는 글</b>\n" + "가" * 3000
        project_id = self.new_post("원래 제목", body)
        source = self.provider.load_source(project_id, SAFE, NEVER)
        self.assertEqual((source.project_id, source.title, source.body, source.revision), (project_id, "원래 제목", projects.show_project(self.ctx, project_id).source_content, 1))
        self.assertNotIn("원래 제목", repr(source))
        self.assertNotIn("태그처럼", repr(source))

    def test_reading_the_source_changes_nothing_in_the_data_folder(self):
        project_id = self.new_post()
        before = tree_stats(self.root)
        self.provider.load_source(project_id, SAFE, NEVER)
        self.provider.measure_body(ss.ko_text())
        self.assertEqual(tree_stats(self.root), before)

    def test_a_missing_post_is_a_not_found_sentence_and_a_cancel_is_honoured(self):
        failure = self.failure_of(self.provider.load_source, "없는글", SAFE, NEVER)
        self.assertEqual((failure.kind, failure.user_message), ("notfound", T["post_fail_notfound"]))
        project_id = self.new_post()
        with self.assertRaises(jobs.JobCancelled):
            self.provider.load_source(project_id, SAFE, lambda: True)

    def test_an_unreadable_folder_is_a_sentence_and_not_a_traceback(self):
        provider = posts_adapter.ServicePostsProvider(str(self.root / "없는 폴더"))
        failure = self.failure_of(provider.load_source, "x", SAFE, NEVER)
        self.assertEqual(failure.kind, "io")


class PostEditAdapterSaveTest(Base):
    def test_a_post_that_was_never_reviewed_just_gets_a_new_revision_and_nothing_resets(self):
        project_id = self.new_post("원래 제목", ss.ko_text())
        outcome = self.edit(project_id, "  새 제목  ", ss.ko_text() + "\n\n끝")
        self.assertEqual((outcome.edit.changed, outcome.edit.before, outcome.edit.after, outcome.edit.reset), (True, 1, 2, ()))
        stored = projects.show_project(self.ctx, project_id)
        self.assertEqual((stored.title, stored.source_content, stored.revision), ("새 제목", ss.ko_text() + "\n\n끝", 2), "제목의 앞뒤 공백만 뗀다")
        self.assertEqual((outcome.detail.title, outcome.detail.revision), ("새 제목", 2))

    def test_nothing_changed_means_no_new_revision(self):
        project_id = self.new_post("같은 제목", ss.ko_text())
        outcome = self.provider.edit_post(posts.EditRequest(project_id, 1, "같은 제목", ss.ko_text()), SAFE, NEVER)
        self.assertEqual((outcome.edit.changed, outcome.edit.before, outcome.edit.after, outcome.edit.reset), (False, 1, 1, ()))
        self.assertEqual(projects.show_project(self.ctx, project_id).revision, 1)

    def test_every_state_the_service_resets_is_reset_and_reported_with_its_old_state(self):
        for status in (st.REVIEW_REQUIRED, st.APPROVED, st.PUBLISH_FAILED):
            with self.subTest(pages=status):
                project_id = self.new_post(f"글 {status}")
                self.review(project_id)
                force_status(self.ctx, project_id, PAGES, status)
                outcome = self.edit(project_id)
                self.assertEqual(outcome.edit.reset, ((PAGES, status),))
                self.assertEqual(self.status(project_id), st.DRAFT_GENERATED)
        for status in (st.READY_TO_COPY, st.COPY_COMPLETED):
            with self.subTest(naver=status):
                project_id = self.new_post(f"네이버 글 {status}")
                self.review(project_id, A)
                force_status(self.ctx, project_id, A, status)
                outcome = self.edit(project_id)
                self.assertEqual(outcome.edit.reset, ((A, status),))
                self.assertEqual(self.status(project_id, A), st.DRAFT_GENERATED)

    def test_two_platforms_reset_at_once_and_each_is_named(self):
        project_id = self.new_post("두 곳 글")
        self.review(project_id)
        self.review(project_id, A)
        force_status(self.ctx, project_id, A, st.READY_TO_COPY)
        outcome = self.edit(project_id)
        self.assertEqual(sorted(outcome.edit.reset), sorted(((PAGES, st.REVIEW_REQUIRED), (A, st.READY_TO_COPY))))
        self.assertEqual((self.status(project_id, PAGES), self.status(project_id, A), self.status(project_id, B)), (st.DRAFT_GENERATED, st.DRAFT_GENERATED, st.NOT_STARTED))

    def test_every_state_that_has_gone_outside_is_refused_before_the_service_and_nothing_is_saved(self):
        calls = []
        for platform, status in ((PAGES, st.COMMITTED), (PAGES, st.PUSHED), (PAGES, st.MERGE_PENDING), (PAGES, st.PUBLISHED), (A, st.PUBLISHED_MANUAL), ("blogger_en", st.DRAFT_SAVED), ("blogger_ko", st.PUBLISHED_MANUAL)):
            with self.subTest(platform=platform, status=status):
                project_id = self.new_post(f"글 {platform} {status}")
                force_status(self.ctx, project_id, platform, status)
                before = projects.show_project(self.ctx, project_id)
                with mock.patch.object(posts_adapter.project_service, "edit_project", side_effect=lambda *a, **k: calls.append(a)):
                    failure = self.failure_of(self.provider.edit_post, posts.EditRequest(project_id, 1, "고친 제목", ss.ko_text() + "\n\n더"), SAFE, NEVER)
                self.assertEqual((failure.kind, failure.code, failure.user_message), ("state", "STATUS_TRANSITION_INVALID", T["post_fail_edit_locked"]))
                after = projects.show_project(self.ctx, project_id)
                self.assertEqual((after.title, after.source_content, after.revision), (before.title, before.source_content, before.revision))
        self.assertEqual(calls, [], "밖으로 나간 글은 서비스의 고치기를 부르기 전에 거절한다")

    def test_a_revision_that_changed_since_the_text_was_read_is_never_overwritten(self):
        project_id = self.new_post("원래 제목")
        self.edit(project_id, "다른 곳에서 고친 제목")                                   # 다른 곳(명령줄·다른 창)이 먼저 고쳤다
        failure = self.failure_of(self.provider.edit_post, posts.EditRequest(project_id, 1, "내가 고친 제목", ss.ko_text() + "\n\n내 글"), SAFE, NEVER)
        self.assertEqual((failure.kind, failure.code, failure.user_message), ("stale", "STALE", T["post_fail_edit_stale"]))
        stored = projects.show_project(self.ctx, project_id)
        self.assertEqual((stored.title, stored.revision), ("다른 곳에서 고친 제목", 2))

    def test_refusals_are_fixed_sentences_that_never_repeat_what_was_typed(self):
        project_id = self.new_post()
        cases = {
            "빈 본문": (posts.EditRequest(project_id, 1, "제목", "  \n "), "input"),
            "빈 제목": (posts.EditRequest(project_id, 1, "   ", ss.ko_text() + "\n\n더"), "input"),
            "널 글자": (posts.EditRequest(project_id, 1, "제목", "본문\x00이에요"), "input"),
            "10만 자 초과": (posts.EditRequest(project_id, 1, "제목", "가" * (own_posts.MAX_TEXT_CHARS + 1)), "input"),
            "제목의 위험한 글": (posts.EditRequest(project_id, 1, "<script>제목</script>", ss.ko_text() + "\n\n더"), "check"),
            "제목이 너무 김": (posts.EditRequest(project_id, 1, "가" * 201, ss.ko_text() + "\n\n더"), "input"),
            "본문의 키 모양": (posts.EditRequest(project_id, 1, "제목", ss.ko_text() + "\n\n" + KEY), "secret"),
            "제목의 키 모양": (posts.EditRequest(project_id, 1, "제목 " + KEY, ss.ko_text() + "\n\n더"), "secret"),
        }
        for name, (request, kind) in cases.items():
            with self.subTest(case=name):
                failure = self.failure_of(self.provider.edit_post, request, SAFE, NEVER)
                self.assertEqual(failure.kind, kind)
                self.assertNotIn(KEY, failure.user_message)
                self.assertNotIn(KEY[:12], failure.user_message)
                self.assertNotIn("<script>", failure.user_message)
                self.assertNotIn("널", failure.user_message.replace("널 글자", ""))
                self.assertEqual(projects.show_project(self.ctx, project_id).revision, 1, "아무것도 저장하지 않았다")
        secret = self.failure_of(self.provider.edit_post, cases["본문의 키 모양"][0], SAFE, NEVER)
        self.assertIn("본문", secret.user_message)
        self.assertIn("번째 줄", secret.user_message, "위치(칸·줄)와 유형만 알린다")

    def test_a_title_the_service_refuses_gets_the_title_sentence_and_not_the_review_value_sentence(self):
        project_id = self.new_post()
        failure = self.failure_of(self.provider.edit_post, posts.EditRequest(project_id, 1, "<script>제목</script>", ss.ko_text() + "\n\n더"), SAFE, NEVER)
        self.assertEqual((failure.kind, failure.user_message), ("check", T["post_fail_check"]))

    def test_the_edit_never_touches_references_or_images(self):
        project_id = self.new_post()
        with ctx_store(self.ctx) as store:
            project = store.load(project_id)
            from chanceblog_desktop.content.model import Asset
            project.references = ("https://example.invalid/ref",)
            project.assets = (Asset("a.png", "설명", 1),)
            store.save(project)
        self.edit(project_id)
        stored = projects.show_project(self.ctx, project_id)
        self.assertEqual((stored.references, [asset.filename for asset in stored.assets]), (("https://example.invalid/ref",), ["a.png"]))

    def test_the_save_makes_no_outgoing_call_and_writes_only_inside_the_data_folder(self):
        project_id = self.new_post()
        git_calls = []
        self.ctx.git = lambda *a, **k: git_calls.append(a)
        outside_before = {path: data for path, data in ss.tree_snapshot(self.root).items() if not path.startswith("data/")}

        def refuse(*args, **kwargs):
            raise AssertionError("바깥과 닿는 호출이 불렸다")

        with mock.patch.object(socket.socket, "connect", refuse), mock.patch.object(subprocess, "Popen", refuse):
            self.edit(project_id)
            self.provider.load_source(project_id, SAFE, NEVER)
            self.provider.measure_body("글")
        self.assertEqual(git_calls, [])
        self.assertEqual([name for name in self.ctx.backend.calls if name[0] not in ("inspect", "expected_url")], [])
        self.assertEqual({path: data for path, data in ss.tree_snapshot(self.root).items() if not path.startswith("data/")}, outside_before)


def ctx_store(ctx):
    return ctx.store()


class PostEditBlockedOnStateTest(Base):
    """승인·검토 쪽 규칙은 그대로다 — 고친 뒤에는 새 판의 검토 결과가 있어야 승인하고, 옛 판의 승인 요청은 거절된다."""

    def test_an_approval_asked_for_the_old_revision_is_refused_after_the_edit(self):
        project_id = self.new_post()
        report = self.review(project_id).review
        self.edit(project_id)
        failure = self.failure_of(self.provider.approve_post, posts.ApproveRequest(project_id, PAGES, report.revision, False, report.pages), SAFE, NEVER)
        self.assertIn(failure.kind, ("stale", "state"))
        self.assertEqual(self.status(project_id), st.DRAFT_GENERATED)

    def test_approving_the_new_revision_needs_a_new_review_first(self):
        project_id = self.new_post()
        self.review(project_id)
        self.provider.approve_post(posts.ApproveRequest(project_id, PAGES, 1), SAFE, NEVER)
        self.assertEqual(self.status(project_id), st.APPROVED)
        self.edit(project_id)
        failure = self.failure_of(self.provider.approve_post, posts.ApproveRequest(project_id, PAGES, 2), SAFE, NEVER)
        self.assertEqual(failure.kind, "state")
        self.review(project_id)
        self.assertEqual(self.provider.approve_post(posts.ApproveRequest(project_id, PAGES, 2), SAFE, NEVER).detail.platform(PAGES).status, st.APPROVED)


class PostEditRealServiceRoundTest(Base):
    """고침 라운드 1(R2·R3·R5·R6) — 독립 검증 Q 가 변이로 놓친 곳을 **진짜 서비스**(임시 폴더·가짜 백엔드)로 못박는다. 컨트롤러(순수)가 실제 공급자를 부리는 길 그대로다(위젯 없음)."""

    RAW = {"category": "생활정보", "lang": "ko", "image_url": "https://images.example.invalid/a.jpg", "tags": "", "description": ""}
    BODY = ss.ko_text(1500)

    def opened(self, project_id):
        controller = posts_view.PostsController(self.provider, jobs.JobRunner())
        controller.apply_loaded(self.provider.load_posts(SAFE, NEVER))
        results = {}
        controller.start_open(project_id, on_done=lambda result, _payload: results.setdefault("ok", result))[1].join(30)
        self.assertTrue(controller.apply_detail(results["ok"]))
        return controller

    def begin(self, controller):
        """`글 고치기` — 원고를 읽어 칸에 채운 것으로 친다 → (결과 종류, 원고)."""
        results = {}
        status, job = controller.start_edit("body_start", on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        job.join(30)
        return controller.apply_source(results["ok"])

    def reread(self, controller):
        results = {}
        controller.reload_detail(keep_notice=True, on_done=lambda result, _payload: results.setdefault("ok", result)).join(30)
        self.assertTrue(controller.apply_detail(results["ok"]))

    def drive(self, controller, starter):
        """쓰기를 시작해 끝까지 기다리고 결과를 컨트롤러에 넘긴다 → (시작 상태, 끝, 셸이 할 일)."""
        results = {}
        status, job = starter(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        if job is None:
            return status, "none", None
        job.join(30)
        if "ok" in results:
            return status, "ok", controller.apply_write_ok(results["ok"])
        return status, "failed", controller.apply_write_failed(results["failed"])

    def save(self, controller, title, body):
        controller.edit_text_changed(title, body)
        controller.edit_save_dialog()                                                         # 되돌아갈 플랫폼이 있으면 확인창을 먼저 본 것으로 친다(없으면 아무 일도 없다)
        return self.drive(controller, lambda **cb: controller.start_edit_save(title, body, **cb))

    def stored(self, project_id):
        return projects.show_project(self.ctx, project_id)

    def edit_round(self, controller, project_id, more):
        """`글 고치기` → 글 끝에 한 줄 더함 → 저장 → 저장 전의 서비스 판. 칸의 글을 읽은 판은 그때 서비스의 판이어야 한다."""
        kind, source = self.begin(controller)
        self.assertEqual(kind, "edit")
        before = self.stored(project_id).revision
        self.assertEqual((controller.edit_revision, source.revision), (before, before), "글을 읽은 판은 저장소의 그때 판이다 — 늘 1 이 아니다")
        status, end, _todo = self.save(controller, source.title, controller.edit_body + "\n\n" + more)
        self.assertEqual((status, end), ("started", "ok"), more)
        self.assertEqual(self.stored(project_id).revision, before + 1, more)
        return before

    def test_the_same_post_is_saved_every_time_it_is_edited_again_even_with_a_review_and_an_approval_between(self):
        """R2(변이 QM16: 읽은 원고의 판을 받지 않고 늘 1) — 고쳐 저장한 글을 다시 `글 고치기` 로 열면 **그때 읽은 판**으로 저장한다: 판 1→2→3, 검토·승인을 끼워도(승인한 글은 확인창이 먼저) 4→5 까지 된다.
        읽은 판을 잊으면 두 번째 고침부터 '글이 그 사이에 바뀌었어요' 거절이 영영 되풀이된다."""
        project_id = self.new_post("여러 번 고칠 글", self.BODY)
        controller = self.opened(project_id)
        rounds = [self.edit_round(controller, project_id, "첫 번째로 더한 글."), self.edit_round(controller, project_id, "두 번째로 더한 글.")]
        self.assertEqual(rounds, [1, 2], "연달아 고쳐도 두 번째 저장이 낡음으로 막히지 않는다")
        self.assertEqual(self.drive(controller, lambda **cb: controller.start_review(PAGES, dict(self.RAW), **cb))[:2], ("started", "ok"))
        self.assertEqual(controller.approval(), (True, ""), "막힘 없음")
        self.assertIsNotNone(controller.approve_dialog())
        self.assertEqual(self.drive(controller, lambda **cb: controller.start_approve(**cb))[:2], ("started", "ok"))
        self.assertEqual(self.status(project_id), st.APPROVED)
        rounds += [self.edit_round(controller, project_id, "승인 뒤에 더한 글."), self.edit_round(controller, project_id, "네 번째로 더한 글.")]
        self.assertEqual(rounds, [1, 2, 3, 4])
        stored = self.stored(project_id)
        self.assertEqual(stored.revision, 5)
        for more in ("첫 번째로", "두 번째로", "승인 뒤에", "네 번째로"):
            self.assertIn(more, stored.source_content, "더한 글이 네 번 모두 들어 있다")
        self.assertEqual(self.status(project_id), st.DRAFT_GENERATED, "승인한 글을 고쳐 저장하면 승인이 풀린다")

    def test_a_save_made_from_an_old_read_never_overwrites_an_outside_change_even_after_the_post_is_read_again(self):
        """R3(변이 QM12: 저장 요청이 읽은 판 대신 상세의 판을 싣는다) — 글을 고치는 동안 앱 밖(명령줄과 같은 서비스 길)에서 같은 글이 저장되면 내 저장은 낡음으로 거절되고 칸의 글은 남는다.
        안내대로 글을 다시 읽어도(상세의 판은 새 판이 된다) 칸의 글은 **옛 판에서 읽은 것**이므로 다시 저장해도 낡음이다 — 밖의 글을 덮어쓰는 길이 없다."""
        project_id = self.new_post("원래 제목", self.BODY)
        controller = self.opened(project_id)
        kind, source = self.begin(controller)
        mine = source.body + "\n\n내가 고친 글 " + "가" * 600
        controller.edit_text_changed(source.title, mine)
        outside = self.provider.edit_post(posts.EditRequest(project_id, 1, "밖에서 바꾼 제목", self.BODY + "\n\n밖의 사람이 바꾼 글 " + "나" * 600), SAFE, NEVER)
        self.assertEqual(outside.detail.revision, 2, "앱 밖에서 먼저 저장됐다")
        status, end, todo = self.drive(controller, lambda **cb: controller.start_edit_save(source.title, mine, **cb))
        self.assertEqual((status, end, todo), ("started", "failed", {"reload": True}), "첫 저장은 낡음으로 거절되고 글을 다시 읽으라고 한다")
        self.assertEqual((controller.edit_mode, controller.edit_body, controller.edit_message), ("editing", mine, T["post_fail_edit_stale"]))
        self.reread(controller)
        self.assertEqual((controller.detail.revision, controller.edit_revision), (2, 1), "상세는 새 판이 됐지만 칸의 글은 옛 판에서 읽은 것이다")
        status, end, todo = self.drive(controller, lambda **cb: controller.start_edit_save(source.title, mine, **cb))
        self.assertEqual((status, end, todo), ("started", "failed", {"reload": True}), "다시 읽은 뒤에도 같은 글로는 저장되지 않는다 — 밖의 글을 덮어쓰지 않는다")
        stored = self.stored(project_id)
        self.assertEqual((stored.revision, stored.title), (2, "밖에서 바꾼 제목"))
        self.assertIn("밖의 사람이 바꾼 글", stored.source_content)
        self.assertNotIn("내가 고친 글", stored.source_content)
        self.assertEqual((controller.edit_mode, controller.edit_body), ("editing", mine), "고친 글은 칸에 그대로 있다")

    def test_a_whitespace_only_edit_is_a_new_revision_in_the_body_and_no_change_in_the_title(self):
        """R6(변이 QM02: '고친 곳이 있다' 를 앞뒤 공백을 무시하고 판단한다 — 지금 꼴은 `edit_same` 이 본문도 떼는 것) — 진짜 서비스는 본문에 공백·줄바꿈 하나만 더해도 새 판으로 저장하고, 제목은 앞뒤 공백을 떼고 견주어 같으면 저장하지 않는다.
        화면의 '고친 곳' 도 **같은 견줌**이어야 한다: 본문의 공백 고침이 '고친 곳 없음' 이 되어 저장 못 하면 안 되고, 제목 공백만 고쳤는데 저장 단추가 켜지면 안 된다(저장하면 '바뀐 곳이 없어서' 가 되므로)."""
        cases = (
            ("본문 끝에 공백 하나", lambda title: title, lambda body: body + " ", True),
            ("본문 끝에 줄바꿈 하나", lambda title: title, lambda body: body + "\n", True),
            ("본문 앞에 줄바꿈 하나", lambda title: title, lambda body: "\n" + body, True),
            ("제목 안 공백 둘로", lambda title: title.replace(" ", "  "), lambda body: body, True),
            ("제목 끝에 공백 하나", lambda title: title + " ", lambda body: body, False),
            ("제목 앞뒤 공백", lambda title: "  " + title + "  ", lambda body: body, False),
            ("아무것도 안 고침", lambda title: title, lambda body: body, False),
        )
        for index, (label, retitle, rebody, saved) in enumerate(cases):
            with self.subTest(label):
                project_id = self.new_post(f"원래 제목 {index}", self.BODY)
                controller = self.opened(project_id)
                kind, source = self.begin(controller)
                title, body = retitle(source.title), rebody(source.body)
                controller.edit_text_changed(title, body)
                editor = controller.view()["detail"]["editor"]
                self.assertEqual((controller.edit_dirty, editor["dirty"], editor["save"]["enabled"]), (saved, saved, saved), "저장 단추는 서비스가 새 판으로 볼 고침일 때만 켜진다")
                self.assertEqual(controller.has_unsaved(), saved, "나갈 때 묻는 것도 같은 견줌이다")
                status, end, _todo = self.drive(controller, lambda **cb: controller.start_edit_save(title, body, **cb))
                stored = self.stored(project_id)
                if saved:
                    self.assertEqual((status, end, stored.revision, stored.source_content, stored.title), ("started", "ok", 2, body, title.strip()), "한 글자의 공백도 서비스는 새 판으로 저장한다")
                else:
                    self.assertEqual((status, end, stored.revision, stored.source_content, stored.title), ("unchanged", "none", 1, self.BODY, source.title), "서비스를 부르지도 않았다")

    def test_every_block_that_only_a_changed_text_can_lift_gets_the_edit_button_and_the_how_sentence_in_the_real_review_card(self):
        """R5(변이 QM06·QM07: 고칠 코드 목록에서 `LOCAL_PATH`·`NAMED_SECRET` 이 빠진다) — 진짜 서비스 관문이 글에 대해 내는 막힘마다 실제 검토 카드의 막힘 칸에 `이 글 고치기` 단추와 '어떻게 고치나' 꼬리가 붙는다(빠지면 막다른 길이다).
        각 글이 **정말 그 코드로 막혔는지**(`gate_codes`)도 함께 본다 — 막히지 않은 글로 시험이 헛돌지 않게."""
        secret = "비밀번호: " + "Zx9Qw7Lm" + "2Rt5Vb8N" + "c3Hy4Kp6" + "Jd1Fs0Aa"
        cases = {
            "LOCAL_PATH": self.BODY + "\n\n내 파일은 C:\\Users\\hong\\Desktop\\메모.txt 에 있어요.",
            "NAMED_SECRET": self.BODY + "\n\n" + secret,
            "RAW_HTML": self.BODY + "\n\n<div>태그</div>",
            "LEN_BODY": "에너지 절약은 작은 습관에서 시작돼요. " * 12,
            "INVISIBLE": self.BODY + "\u200b" * 80,
            "LIQUID": self.BODY + "\n\n{{ 값 }}",
            "UNSAFE_URL": self.BODY + "\n\n[링크](javascript:alert(1))",
        }
        for code, body in cases.items():
            with self.subTest(code=code):
                project_id = self.new_post(f"막힘 {code}", body)
                controller = self.opened(project_id)
                self.assertEqual(self.drive(controller, lambda **cb: controller.start_review(PAGES, dict(self.RAW), **cb))[:2], ("started", "ok"))
                self.assertIn(code, controller.review.gate_codes, "이 글이 정말 그 코드로 막혔다")
                gates = {item["key"]: item for item in controller.view()["detail"]["review"]["panel"]["result"]["sections"]}["gates"]
                self.assertEqual((gates["fix"] or {}).get("text"), T["post_edit_fix"], "막힘 칸에 `이 글 고치기` 단추가 있다")
                self.assertGreaterEqual(len(gates["lines"]), 2)
                for line in gates["lines"][1:]:
                    self.assertTrue(line.endswith(T["post_fix_edit"]), f"막힌 항목마다 '어떻게 고치나' 꼬리가 붙는다: {line}")
                self.assertTrue(rules.needs_text_fix(controller.review)["gates"])


class PostEditFakeMatchesRealTest(Base):
    """가짜 공급자와 실제 공급자가 같은 일에 같은 결과를 낸다 — 가짜가 실제와 다르게 굴지 않게."""

    def pair(self, title="원래 제목", body=None):
        body = body if body is not None else ss.ko_text()
        fake = post_fake.FakePostsProvider("empty")
        fake_id = fake.add_post(title, body)
        real_id = self.new_post(title, body)
        return fake, fake_id, real_id

    @staticmethod
    def put(fake, fake_id, platform, status):
        variant = fake.projects[fake_id].variants[platform]
        variant.status = status
        if status in st.APPROVED_STATES:
            variant.rendered, variant.rendered_revision = "렌더링", fake.projects[fake_id].revision

    def outcome(self, provider, project_id, request):
        try:
            result = provider.edit_post(request(project_id), SAFE, NEVER)
        except posts.PostFailure as failure:
            return ("refused", failure.kind, failure.code)
        return ("edited", result.edit.changed, result.edit.before, result.edit.after, tuple(sorted(result.edit.reset)), result.detail.revision, result.detail.title)

    def test_the_same_request_gets_the_same_answer_in_every_state_and_for_every_odd_input(self):
        states = [(PAGES, status) for status in (st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.APPROVED, st.COMMITTED, st.PUSHED, st.MERGE_PENDING, st.PUBLISHED, st.PUBLISH_FAILED)]
        states += [(A, status) for status in (st.REVIEW_REQUIRED, st.READY_TO_COPY, st.COPY_COMPLETED, st.PUBLISHED_MANUAL, st.PUBLISH_FAILED)]
        states += [("blogger_en", st.DRAFT_SAVED), ("blogger_ko", st.PUBLISHED_MANUAL), ("blogger_en", st.REVIEW_REQUIRED)]
        requests = {
            "고침": lambda pid: posts.EditRequest(pid, 1, "고친 제목", ss.ko_text() + "\n\n더"),
            "제목만": lambda pid: posts.EditRequest(pid, 1, "제목만 바뀜", ss.ko_text()),
            "그대로": lambda pid: posts.EditRequest(pid, 1, "원래 제목", ss.ko_text()),
            "낡은 판": lambda pid: posts.EditRequest(pid, 9, "고친 제목", ss.ko_text() + "\n\n더"),
            "빈 본문": lambda pid: posts.EditRequest(pid, 1, "제목", "  "),
            "빈 제목": lambda pid: posts.EditRequest(pid, 1, " ", ss.ko_text() + "\n\n더"),
            "키 모양": lambda pid: posts.EditRequest(pid, 1, "제목", ss.ko_text() + "\n\n" + KEY),
            "없는 글": lambda pid: posts.EditRequest("없는글", 1, "제목", "본문"),
        }
        for platform, status in states:
            for name, request in requests.items():
                with self.subTest(platform=platform, status=status, request=name):
                    fake, fake_id, real_id = self.pair()
                    self.put(fake, fake_id, platform, status)
                    force_status(self.ctx, real_id, platform, status)
                    got_fake = self.outcome(fake, fake_id, request)
                    got_real = self.outcome(self.provider, real_id, request)
                    self.assertEqual(got_fake, got_real)

    def test_the_detail_after_the_edit_has_the_same_statuses_in_the_fake_and_the_real_one(self):
        fake, fake_id, real_id = self.pair()
        self.put(fake, fake_id, PAGES, st.APPROVED)
        self.put(fake, fake_id, A, st.READY_TO_COPY)
        force_status(self.ctx, real_id, PAGES, st.APPROVED)
        force_status(self.ctx, real_id, A, st.READY_TO_COPY)
        fake_detail = fake.edit_post(posts.EditRequest(fake_id, 1, "고친 제목", ss.ko_text() + "\n\n더"), SAFE, NEVER).detail
        real_detail = self.provider.edit_post(posts.EditRequest(real_id, 1, "고친 제목", ss.ko_text() + "\n\n더"), SAFE, NEVER).detail
        self.assertEqual([(item.platform, item.status) for item in fake_detail.platforms], [(item.platform, item.status) for item in real_detail.platforms])
        self.assertEqual(fake_detail.other_statuses, real_detail.other_statuses)
        self.assertEqual(fake_detail.other_statuses, (("blogger_en", st.NOT_STARTED), ("blogger_ko", st.NOT_STARTED)))

    def test_the_source_and_the_edit_state_match_for_every_status(self):
        for status in (st.NOT_STARTED, st.REVIEW_REQUIRED, st.MERGE_PENDING, st.PUBLISHED):
            with self.subTest(status=status):
                fake, fake_id, real_id = self.pair("제목", "본문이에요 " * 50)
                self.put(fake, fake_id, PAGES, status)
                force_status(self.ctx, real_id, PAGES, status)
                fake_source = fake.load_source(fake_id, SAFE, NEVER)
                real_source = self.provider.load_source(real_id, SAFE, NEVER)
                self.assertEqual((fake_source.title, fake_source.body, fake_source.revision), (real_source.title, real_source.body, real_source.revision))
                self.assertEqual(rules.edit_state(fake.load_post(fake_id, SAFE, NEVER)), rules.edit_state(self.provider.load_post(real_id, SAFE, NEVER)))


class PostEditAdapterShapeTest(unittest.TestCase):
    """위험한 서비스 호출이 정해진 함수 안에서 정해진 모양으로만 있는지 소스를 읽어 못박는다(시험 코드이지 실행 때의 방어가 아니다 — 문서 5절·10절)."""
    PATH = ROOT / "src" / "chanceblog_desktop" / "ui" / "posts_adapter.py"

    def setUp(self):
        self.tree = ast.parse(self.PATH.read_text(encoding="utf-8"))
        self.parents = {child: parent for parent in ast.walk(self.tree) for child in ast.iter_child_nodes(parent)}

    def calls(self, owner, name):
        return [node for node in ast.walk(self.tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == name and isinstance(node.func.value, ast.Name) and node.func.value.id == owner]

    def function_of(self, node):
        while node is not None and not isinstance(node, ast.FunctionDef):
            node = self.parents.get(node)
        return node.name if node is not None else ""

    def test_edit_project_is_called_in_exactly_one_method_with_only_the_title_and_the_body(self):
        (call,) = self.calls("project_service", "edit_project")
        self.assertEqual(self.function_of(call), "edit_post")
        self.assertEqual({item.arg: ast.unparse(item.value) for item in call.keywords}, {"title": "request.title.strip()", "markdown": "request.body"}, "출처·이미지는 건드리지 않는다(`None` 이면 그대로)")
        self.assertEqual([ast.unparse(arg) for arg in call.args], ["ctx", "request.project_id"])

    def test_the_locked_check_and_the_stale_check_come_before_the_service_call(self):
        method = next(node for node in ast.walk(self.tree) if isinstance(node, ast.FunctionDef) and node.name == "edit_post")
        method.body = method.body[1:]                                                          # 머리글(docstring)은 뺀다 — 코드의 차례만 본다
        source = ast.unparse(method)
        self.assertLess(source.index("request.revision"), source.index("edit_project"))
        self.assertLess(source.index("edit_state"), source.index("edit_project"))
        self.assertLess(source.index("check_pasted_text"), source.index("edit_project"))

    def test_the_gate_module_is_used_only_for_the_pure_count_and_its_table(self):
        uses = sorted({node.attr for node in ast.walk(self.tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "gate_service"})
        self.assertEqual(uses, ["LENGTH_MIN", "readable_chars"])
        (call,) = self.calls("gate_service", "readable_chars")
        self.assertEqual(self.function_of(call), "measure_body")

    def test_the_source_is_read_with_the_read_only_context(self):
        method = next(node for node in ast.walk(self.tree) if isinstance(node, ast.FunctionDef) and node.name == "load_source")
        self.assertIn("ctx.reading_only()", ast.unparse(method))
        self.assertNotIn("edit_project", ast.unparse(method))

    def test_a_bypass_around_the_new_roads_is_caught_by_the_same_checker(self):
        import test_ui_posts_core as core
        checker = core.PostsSourceRulesTest("service_problems")
        source = self.PATH.read_text(encoding="utf-8")
        self.assertEqual(checker.service_problems(source), [])
        bypasses = {
            "관문을 직접 부르기": "\n\ndef _extra(ctx):\n    gate_service.run_gates('x')\n",
            "관문을 필수로 부르기": "\n\ndef _extra(ctx):\n    gate_service.require_gates('x')\n",
            "지우기를 부르기": "\n\ndef _extra(ctx):\n    project_service.delete_project(ctx, 'x', confirmed=True)\n",
            "관문 모듈을 다른 이름으로": "\nfrom ..service import gate as other_gate\n\n\ndef _extra(ctx):\n    other_gate.run_gates('x')\n",
            "관문 별칭을 담기": "\n\ndef _extra(ctx):\n    alias = gate_service\n    alias.run_gates('x')\n",
            "가져오기 이름 빼기": source.replace("from ..service import gate as gate_service\n", ""),
        }
        for name, change in bypasses.items():
            with self.subTest(way=name):
                changed = change if name == "가져오기 이름 빼기" else source + change
                self.assertNotEqual(changed, source)
                self.assertTrue(checker.service_problems(changed), f"우회가 걸리지 않았다: {name}")


if __name__ == "__main__":
    unittest.main()
