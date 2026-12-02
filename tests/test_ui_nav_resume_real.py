"""공통 이동 규칙(NAV, 결정 D-1050 이후)의 이어서 보기 — 진짜 어댑터(`ServicePostsProvider`)와 진짜 서비스를 임시 데이터 폴더에서 돌려 보는 시험(네트워크·git·실제 키 없음, PySide6 없이 돈다).

배경(검증 S F1): 승인 요청에는 화면이 쥔 검토 결과의 Pages 값이 실려 가고 서비스는 승인 순간 그 값으로 건강 효과 문구를 다시 검사한다. 그래서 옛 결과(A)가 되살아난 채 승인하면
저장된 렌더링(B)의 단정이 통과했다. 화면 쪽은 쓰기 세대 번호(`posts.epoch`)가 달라졌으면 받아 둔 결과를 되돌리지 않는 것으로 막고(D-1054), 서비스 쪽의 대조는 아직 하지 않는다(D-1056).
이 시험이 진짜 서비스로 못박는 것(스위치를 모두 끈 세계와 켠 세계 둘 다):
  1) R3 — 다시 검토(B)를 시작하고 떠난 사이 끝나면 돌아와 이어서 보기를 눌러도 옛 결과(A)가 돌아오지 않고, 화면 상태로는 승인 확인창도 승인 시작도 안 되며 서비스에는 승인 요청이 가지 않는다(저장 상태는 검토 중 그대로).
  2) R9 — 줄을 누르지 않고 그 글을 그냥 열어 새로 검토(B)한 뒤 `목록으로` 로 오면 낡은 한 줄이 없고, 어떻게든 남아 있어도 옛 결과는 돌아오지 않는다.
  3) R1 — 그 사이 쓰기가 없었으면 받아 둔 결과가 그대로 돌아와 승인까지 이어진다.
  4) 서비스의 정직한 길 — B 의 값으로 승인을 요청하면 거절된다(`REVIEW_BLOCKED`). 되돌아온 사람은 '다시 검토' 로 막힌 문구를 고쳐 승인한다.
  5) (알려진 한계 D-1056) 서비스만 보면 요청에 실린 값으로 재검사한다 — 이 시험이 빨개지면 서비스가 렌더링 신원을 대조하게 됐다는 뜻이니 D-1056 을 '했다' 로 고친다(화면 쪽 방어는 그대로 둔다).
가짜 비밀·실제 글은 없고, 글은 서비스 시험 도우미가 만든 한글 원고다.
"""
import functools
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_support as ss  # noqa: E402
from test_ui_nav_core import OPEN_WORLD, SAFE, NEVER, at, open_post, press_resume, review_now, start_review, finish, world  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import app_state, posts, services, text  # noqa: E402

T = text.T
WORLDS = {"꺼진 세계": (), "켠 세계": OPEN_WORLD}
IMAGE = "https://images.example.invalid/a.jpg"
RAW_A = {"category": "생활", "lang": "ko", "image_url": IMAGE, "tags": "절약, 습관", "description": "에너지 절약 팁을 모았어요"}
RAW_B = {**RAW_A, "description": "이 방법으로 당뇨가 완치됩니다"}                                 # 건강 효과 단정 — 검토는 끝나지만 승인은 막힌다
RAW_C = {**RAW_A, "description": "에너지 절약 팁을 쉽게 정리했어요"}                              # B 의 막힌 문구를 고친 값
CLAIM = "당뇨가 완치"


def values_of(raw):
    return posts.PagesValues(raw["category"], raw["lang"], raw["image_url"], tuple(part.strip() for part in raw["tags"].split(",")), raw["description"])


def in_worlds(test):
    """시험 하나를 스위치가 모두 꺼진 세계와 켠 세계에서 차례로 돌린다 — 세계마다 새 임시 폴더·새 서비스·새 화면 상태로 시작한다."""
    @functools.wraps(test)
    def run(self):
        for name, switches in WORLDS.items():
            with self.subTest(world=name), world(*switches):
                self.fresh()
                test(self)
    return run


class RealResumeTest(unittest.TestCase):
    def fresh(self):
        if getattr(self, "tmp", None) is not None:
            self.tmp.cleanup()
        self.tmp = tempfile.TemporaryDirectory()
        self.ctx = ss.make_ctx(self.tmp.name, repo="")
        self.provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: self.ctx)
        self.pid = self.provider.import_post(posts.ImportRequest("markdown", "에너지 절약 습관", ss.ko_text()), SAFE, NEVER).detail.project_id
        self.state = app_state.AppState(services.FakeHomeProvider(), posts=self.provider)
        self.state.posts.apply_loaded(self.provider.load_posts(SAFE, NEVER))
        at(self.state, "posts")
        self.assertEqual(open_post(self.state.posts, self.pid), "ok")

    def setUp(self):
        self.tmp = None
        self.addCleanup(lambda: self.tmp.cleanup() if self.tmp is not None else None)

    # ---- 도우미 ----
    def status(self):
        return ss.status_of(self.ctx, self.pid)

    def rendering(self):
        with self.ctx.store() as store:
            return store.load(self.pid).variant(posts.PAGES).rendered or ""

    def away_and_back(self):
        self.assertTrue(self.state.nav("home"))
        at(self.state, "posts")

    def away_and_back_with(self, job, results):
        """떠났다가(도는 검사는 떠난 사이 끝난다) 돌아온다."""
        self.assertTrue(self.state.nav("home"))
        finish(self.state, job, results)
        at(self.state, "posts")

    def approve_now(self):
        """승인 확인창을 보이고 `승인` 을 눌러 서비스까지 돌린다 → 결과가 컨트롤러에 들어갔다."""
        self.assertIsNotNone(self.state.posts.approve_dialog())
        results = {}
        status, job = self.state.posts.start_approve(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        job.join(10)
        self.assertIn("ok", results, results)
        return self.state.posts.apply_write_ok(results["ok"])

    def assert_no_approval_goes_out(self):
        """화면 상태로는 승인을 시작할 수 없고 서비스에는 승인 요청이 가지 않는다."""
        posts_state = self.state.posts
        self.assertIsNone(posts_state.review)
        self.assertFalse(posts_state.approval()[0])
        self.assertIsNone(posts_state.approve_dialog())
        with mock.patch.object(self.provider, "approve_post", wraps=self.provider.approve_post) as spy:
            self.assertEqual(posts_state.start_approve()[0], "refused")
            spy.assert_not_called()
        self.assertEqual(self.status(), st.REVIEW_REQUIRED)

    def refused_by_the_service(self, raw):
        """그 값으로 승인 요청을 서비스에 직접 보낸다 → 거절 사유(코드)."""
        revision = self.state.posts.detail.revision
        with self.assertRaises(posts.PostFailure) as raised:
            self.provider.approve_post(posts.ApproveRequest(self.pid, posts.PAGES, revision, pages=values_of(raw)), SAFE, NEVER)
        return raised.exception.code

    # ---- 시험 ----
    @in_worlds
    def test_r3_a_review_that_ends_while_you_are_away_never_brings_the_old_result_back_and_no_approval_request_goes_out(self):
        review_now(self.state, RAW_A)
        self.assertTrue(self.state.posts.approval()[0], "처음 검토(A)는 승인할 수 있다")
        job, results = start_review(self.state, RAW_B)                      # 다시 검토(B) — 진짜 서비스가 글을 B 값으로 다시 만든다
        self.assertTrue(self.state.nav("home"))                             # 도는 중에 떠난다
        finish(self.state, job, results)                                    # 떠난 사이 B 가 끝난다
        self.assertIn(CLAIM, self.rendering(), "서비스에는 B 의 렌더링이 저장돼 있다")
        self.assertEqual(self.state.posts.notice, ("info", T["navroot_review_away"]))
        at(self.state, "posts")
        self.assertIsNotNone(self.state.resume_view())
        self.assertEqual(press_resume(self.state), "started")
        self.assertEqual(self.state.posts.notice, ("info", T["navroot_resume_changed"]))
        self.assert_no_approval_goes_out()
        self.assertEqual(self.refused_by_the_service(RAW_B), "REVIEW_BLOCKED", "서비스도 B 의 값으로는 승인하지 않는다")
        self.assertEqual(self.status(), st.REVIEW_REQUIRED)

    @in_worlds
    def test_the_way_back_is_to_review_again_and_fix_the_blocked_wording_then_the_approval_goes_through(self):
        review_now(self.state, RAW_A)
        job, results = start_review(self.state, RAW_B)
        self.away_and_back_with(job, results)
        self.assertEqual(press_resume(self.state), "started")
        self.assert_no_approval_goes_out()
        review_now(self.state, RAW_B)                                       # 다시 검토 — 막힘이 보인다
        self.assertFalse(self.state.posts.approval()[0])
        self.assertEqual(self.state.posts.approval()[1], "post_approve_why_blocked")
        review_now(self.state, RAW_C)                                       # 막힌 문구를 고쳐 다시 검토
        self.assertTrue(self.state.posts.approval()[0])
        self.approve_now()
        self.assertEqual(self.status(), st.APPROVED)
        self.assertNotIn(CLAIM, self.rendering(), "승인된 저장 렌더링에는 막힌 문구가 없다")

    @in_worlds
    def test_r9_the_line_is_gone_after_you_open_and_close_the_post_yourself_and_a_surviving_note_cannot_bring_the_old_result_back(self):
        review_now(self.state, RAW_A)
        self.away_and_back()
        old_note = self.state.resume
        self.assertIsNotNone(self.state.resume_view(), "떠났다 오면 한 줄이 있다")
        self.assertEqual(open_post(self.state.posts, self.pid), "ok")        # 줄을 누르지 않고 그 글을 그냥 연다
        review_now(self.state, RAW_B)                                        # 새 검토 — 막힘
        self.assertFalse(self.state.posts.approval()[0])
        self.state.posts.close_post()                                        # `목록으로`·Esc 가 부르는 같은 길
        self.assertIsNone(self.state.resume, "낡은 한 줄이 없다")
        self.assertIsNone(self.state.resume_view())
        self.state.resume = old_note                                         # 줄이 어떻게든 남아 있어도
        self.assertEqual(press_resume(self.state), "started")
        self.assert_no_approval_goes_out()

    @in_worlds
    def test_r1_with_no_write_in_between_the_result_comes_back_and_the_approval_goes_through(self):
        review_now(self.state, RAW_A)
        review = self.state.posts.review
        self.away_and_back()
        self.assertEqual(press_resume(self.state), "started")
        self.assertIs(self.state.posts.review, review)
        self.assertTrue(self.state.posts.approval()[0])
        self.assertIsNone(self.state.posts.notice)
        self.approve_now()
        self.assertEqual(self.status(), st.APPROVED)

    @in_worlds
    def test_known_limit_d1056_the_service_alone_still_rechecks_with_the_values_it_is_given(self):
        """서비스는 승인 요청에 실린 Pages 값으로 건강 효과 문구를 다시 검사한다 — 저장된 렌더링(B)과 대조하지 않는다. 화면 쪽 방어(쓰기 세대 번호)가 옛 값을 싣지 못하게 막는다(D-1054).
        이 시험이 빨개지면 서비스가 렌더링 신원(해시·검토 번호)을 대조하게 됐다는 뜻이다 — D-1056 을 '했다' 로 고친다."""
        review_now(self.state, RAW_A)
        review_now(self.state, RAW_B)
        self.assertIn(CLAIM, self.rendering())
        revision = self.state.posts.detail.revision
        outcome = self.provider.approve_post(posts.ApproveRequest(self.pid, posts.PAGES, revision, pages=values_of(RAW_A)), SAFE, NEVER)
        self.assertEqual((outcome.kind, self.status()), ("approved", st.APPROVED))
        self.assertIn(CLAIM, self.rendering(), "승인된 저장 렌더링에 B 의 단정이 남는다 — 이것이 서비스 쪽에 아직 없는 대조다")


if __name__ == "__main__":
    unittest.main()
