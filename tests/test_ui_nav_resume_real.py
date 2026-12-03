"""공통 이동 규칙(NAV, 결정 D-1050 이후)의 이어서 보기 — 진짜 어댑터(`ServicePostsProvider`)와 진짜 서비스를 임시 데이터 폴더에서 돌려 보는 시험(네트워크·git·실제 키 없음, PySide6 없이 돈다).

배경(검증 S F1): 승인 요청에는 화면이 쥔 검토 결과의 Pages 값이 실려 가고 서비스는 승인 순간 그 값으로 건강 효과 문구를 다시 검사한다. 그래서 옛 결과(A)가 되살아난 채 승인하면
저장된 렌더링(B)의 단정이 통과했다. 화면 쪽은 쓰기 세대 번호(`posts.epoch`)가 달라졌으면 받아 둔 결과를 되돌리지 않는 것으로 막고(D-1054), 서비스 쪽의 대조는 아직 하지 않는다(D-1056).
이 시험이 진짜 서비스로 못박는 것(스위치를 모두 끈 세계와 켠 세계 둘 다):
  1) R3 — 다시 검토(B)를 시작하고 떠난 사이 끝나면 돌아와 이어서 보기를 눌러도 옛 결과(A)가 돌아오지 않고, 화면 상태로는 승인 확인창도 승인 시작도 안 되며 서비스에는 승인 요청이 가지 않는다(저장 상태는 검토 중 그대로).
  2) R9 — 줄을 누르지 않고 그 글을 그냥 열어 새로 검토(B)한 뒤 `목록으로` 로 오면 낡은 한 줄이 없고, 어떻게든 남아 있어도 옛 결과는 돌아오지 않는다.
  3) R1 — 그 사이 쓰기가 없었으면 받아 둔 결과가 그대로 돌아와 승인까지 이어진다.
  4) 서비스의 정직한 길 — B 의 값으로 승인을 요청하면 거절된다(`REVIEW_BLOCKED`). 되돌아온 사람은 '다시 검토' 로 막힌 문구를 고쳐 승인한다.
  5) (알려진 한계 D-1056) 서비스만 보면 요청에 실린 값으로 재검사한다 — 이 시험이 빨개지면 서비스가 렌더링 신원을 대조하게 됐다는 뜻이니 D-1056 을 '했다' 로 고친다(화면 쪽 방어는 그대로 둔다).
  6) F13(고침 라운드 2) — 떠난 사이 설정에서 백업을 복원하면(컨트롤러 길: 확인 → 작업 스레드 → 결과 적용) 쓰기 세대 번호가 올라 돌아온 `이어서 보기` 가 옛 결과(A)를 되돌리지 않는다. 검증 S 가 재현한 7단계
     (막힌 단정이 든 보관함 B 로 백업 → 고친 값 A 로 다시 검토 → 떠남 → 복원 → 돌아와 이어서 보기 → 승인 시도)를 그대로 옮겼다. 복원이 B 를 되살려도 저장 상태는 검토 중 그대로고 서비스에는 승인 요청이 가지 않는다.
  7) 멈춘 복원을 안전 사본으로 되돌려도(`revert_interrupted`, 같은 action `restored`) 같다 — 어댑터가 돌려주는 결과의 action 이 컨트롤러의 후크와 맞물리는지 못박는다.
  8) 측정(고침 라운드 2, 검증 S 권장) — Blogger 카드 쓰기는 글 검토가 다루는 칸(Pages·네이버)을 바꾸지 않는다(Blogger 칸만 DRAFT_SAVED 로). 그래서 쓰기 세대 번호를 올리지 않아도 따로 둔 결과의 승인은 같은 저장 렌더링에 붙는다.
  9) S3-1(고침 라운드 3, 검증 S 필수급 후보) — 복원이 **도는 동안**·작업은 끝났지만 **결과를 아직 컨트롤러에 넣기 전의 틈**에 `이어서 보기` 를 눌러도 옛 결과(A)가 돌아오지 않는다.
     검증 S 가 재현한 5단계(막힌 단정 B 로 백업 → A 로 다시 검토 → 떠남 → 복원을 시작해 붙잡아 둠 → 도는 중 이어서 보기 → 복원이 끝나 번호가 오름 → 승인 시도)를 컨트롤러 길 그대로 옮겼다.
     예전에는 번호가 끝에서만 올라 이미 돌아온 A 를 버리는 곳이 없어 저장 렌더링에 막힌 단정이 든 채 서비스가 승인했다. 이제 복원은 시작에서도 번호를 올려(원칙: 본문을 바꾸는 쓰기는 시작과 끝에 올린다) 서비스에는 승인 요청이 가지 않고 저장 상태는 검토 중 그대로다.
 10) 분류(고침 라운드 3, 덧붙임 5) — 승인 취소는 글 내용(본문·렌더링)과 판 번호를 바꾸지 않는다. 그래서 도는 중·틈에 되돌려 둔 검토가 끝난 뒤에도 같은 내용의 것이고, 번호를 올려 막지 않는다(막으면 같은 내용의 검토를 버리는 막다른 길이다).
     이 시험이 빨개지면 승인 취소가 글을 바꾸게 됐다는 뜻이다 — 그때 시작·끝에서 번호를 올릴지 의식적으로 정한다.
 11) 분류(고침 라운드 3, 덧붙임 5) — 'GitHub 에 글 올리기' 쓰기 여덟 갈래(연결·연결 해제·권한 점검·올리기·병합 확인·정리·공개 확인·옛 기록 되돌리기)도 글 내용(제목·본문·글 판 번호·Pages 칸의 렌더링과 그 판)을 바꾸지 않고 상태·기록만 옮긴다 —
     진짜 서비스(가짜 git 부품)로 한 줄씩 돌려 서비스가 부품(backend)을 부르는 **순간마다**(쓰는 도중) 그리고 끝난 뒤(결과를 컨트롤러에 넣기 전 틈) 글 내용을 대 본다. 이 시험이 빨개지면 Pages 쓰기가 글을 바꾸게 됐다는 뜻이다 — 그때 시작·끝에서 번호를 올릴지 의식적으로 정한다.
 12) 측정을 시험으로(고침 라운드 3, 검증 S 의 s21·늦은 떠남) — UI 길 순서(설정에서 복원 시작 → 글 화면으로 이동 → 목록에서 글을 직접 열기): 복원이 도는 중에는 새 검토·승인·승인 취소를 시작할 수 없고(`restoring`), 작업은 끝났지만 결과를 못 넣은
     틈에는 새 검토가 시작되지만 이미 바뀐 저장소 위에서 다시 만든 것이라 해가 없다(승인해도 저장 렌더링에 막힌 단정이 없다). 컨트롤러를 직접 불러야만 닿는 '떠남이 시작보다 늦은' 장면(열린 글과 검토가 화면에 남은 채 복원을 시작하고 그 뒤에 떠남)은
     도는 중·틈 모두 이어서 보기가 검토를 되돌리지 않는다(`이어서 보기` 가 복원이 시작해서 결과를 받기 전에는 되돌리지 않는 두 번째 겹).
가짜 비밀·실제 글은 없고, 글은 서비스 시험 도우미가 만든 한글 원고다.
"""
import functools
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import blogger_flow_support as bfs  # noqa: E402
import service_support as ss  # noqa: E402
from test_ui_nav_core import OPEN_WORLD, SAFE, NEVER, WAIT_LIMIT, at, open_post, press_resume, review_now, start_review, finish, world  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.publish.pages import MainCheck  # noqa: E402
from chanceblog_desktop.service import backup_flow as bf, pages_connect, pages_flow  # noqa: E402
from chanceblog_desktop.service.journal import STAGE_COMMITTED, Journal, PublishRecord  # noqa: E402
from chanceblog_desktop.ui import backups_adapter, posts_adapter  # noqa: E402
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
        self.backups = backups_adapter.ServiceBackupsProvider(context_factory=lambda data_dir=None: self.ctx)      # 진짜 백업 어댑터(같은 임시 데이터 폴더) — 설정의 백업 컨트롤러가 쓴다
        self.state = app_state.AppState(services.FakeHomeProvider(), posts=self.provider, backups=self.backups)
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
        job.join(WAIT_LIMIT)
        self.assertIn("ok", results, results)
        return self.state.posts.apply_write_ok(results["ok"])

    def load_backups_now(self):
        """설정 화면이 목록을 읽어 컨트롤러에 넣는 일."""
        self.state.backups.apply_loaded(self.backups.load_backups(SAFE, NEVER))

    def backup_write_now(self, starter):
        """설정의 백업 쓰기(복원·되돌리기)를 컨트롤러 길 그대로 돌린다 — 시작 → 작업 스레드 → 끝난 결과를 컨트롤러에 넣는다(화면이 시그널로 하는 일) → 결과."""
        results = {}
        status, job = starter(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        job.join(WAIT_LIMIT)
        self.assertIn("ok", results, results)
        self.state.backups.apply_write_ok(results["ok"])
        return results["ok"]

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

    @in_worlds
    def test_f13_a_backup_restore_that_ends_while_you_are_away_never_brings_the_old_result_back_and_no_approval_request_goes_out(self):
        """검증 S 가 재현한 7단계 — 복원이 쓰기 세대 번호를 올리지 않던 때는 저장 렌더링에 막힌 단정이 든 채 서비스가 승인했다(기준 main 에도 있던 구멍). 복원은 이 앱 안의 쓰기라 NAV 의 약속(D-1054)에 든다."""
        review_now(self.state, RAW_B)                                       # 1) 막힌 문구가 든 값으로 검토 — 저장된 렌더링은 B
        self.assertIn(CLAIM, self.rendering())
        made = self.backups.create_backup(SAFE, NEVER)                      # 2) 진짜 백업 서비스로 전체 백업(B 가 든 보관함)
        self.assertEqual((made.action, made.status), ("created", "complete"))
        review_now(self.state, RAW_A)                                       # 3) 막힘을 고친 값(A)으로 다시 검토 — 승인할 수 있는 결과, 저장은 A
        self.assertTrue(self.state.posts.approval()[0], "다시 검토한 A 는 승인할 수 있다")
        self.assertNotIn(CLAIM, self.rendering())
        self.assertTrue(self.state.nav("home"))                             # 4) 다른 메뉴로 간다 — 받아 둔 결과를 따로 둔다
        self.load_backups_now()
        before = self.state.posts.epoch
        restored = self.backup_write_now(lambda **callbacks: self.state.backups.start_restore(made.name, confirmed=True, **callbacks))      # 5) 설정의 백업 복원
        self.assertEqual((restored.action, restored.status), ("restored", "complete"))
        self.assertIn(CLAIM, self.rendering(), "복원이 보관함을 B 가 든 때로 되돌렸다")
        self.assertEqual(self.state.posts.epoch, before + 2, "복원이 시작에서 한 번, 끝남에서 한 번 쓰기 세대 번호를 올렸다")
        at(self.state, "posts")                                             # 6) 글 검토로 돌아온다
        self.assertIsNotNone(self.state.resume_view())
        self.assertEqual(press_resume(self.state), "started")
        self.assertEqual(self.state.posts.notice, ("info", T["navroot_resume_changed"]), "왜 결과를 가져오지 않았는지 한 줄로 말한다")
        self.assertEqual(self.state.posts.approval(), (False, "post_res_lost"))          # 7) 승인은 열리지 않고 서비스에도 가지 않는다
        self.assert_no_approval_goes_out()
        self.assertEqual(self.refused_by_the_service(RAW_B), "REVIEW_BLOCKED", "서비스도 B 의 값으로는 승인하지 않는다")

    @in_worlds
    def test_f13_a_revert_of_a_stopped_restore_that_ends_while_you_are_away_also_never_brings_the_old_result_back(self):
        """같은 action `restored` 로 끝나는 두 번째 길 — 복원이 중간에 멈춘 흔적을 안전 사본으로 되돌린다(어댑터 시험이 멈춘 복원을 만드는 방법과 같다). 되돌린 보관함이 따로 둔 결과와 같은 내용일 수도 있지만 앱은 그것을 알 수 없어 다시 검토를 요구한다."""
        review_now(self.state, RAW_B)
        made = self.backups.create_backup(SAFE, NEVER)
        review_now(self.state, RAW_A)
        self.assertTrue(self.state.posts.approval()[0])
        self.assertTrue(self.state.nav("home"))
        self.ctx.clock.advance(seconds=30)
        with mock.patch.object(bf, "_apply", side_effect=KeyboardInterrupt()), mock.patch.object(bf, "_roll_back", return_value=("설정은 돌리지 못했어요",)):
            with self.assertRaises(KeyboardInterrupt):
                bf.restore_full_backup(self.ctx, made.name, confirmed=True)          # 복원이 중간에 멈췄다(되돌리기 흔적이 남는다)
        self.ctx.clock.advance(seconds=30)
        self.load_backups_now()
        self.assertTrue(self.state.backups.can_revert(), "멈춘 복원의 되돌리기를 할 수 있다")
        before = self.state.posts.epoch
        reverted = self.backup_write_now(lambda **callbacks: self.state.backups.start_revert(confirmed=True, **callbacks))
        self.assertEqual(reverted.action, "restored", "되돌리기도 복원과 같은 action 으로 끝난다 — 컨트롤러의 후크가 이 이름에 기댄다")
        self.assertEqual(self.state.posts.epoch, before + 2, "되돌리기가 시작에서 한 번, 끝남에서 한 번 쓰기 세대 번호를 올렸다")
        at(self.state, "posts")
        self.assertIsNotNone(self.state.resume_view())
        self.assertEqual(press_resume(self.state), "started")
        self.assertEqual(self.state.posts.notice, ("info", T["navroot_resume_changed"]))
        self.assertEqual(self.state.posts.approval(), (False, "post_res_lost"))
        self.assert_no_approval_goes_out()

    def prepare_parked_result_over_a_blocked_store(self, page="home"):
        """S3-1 의 1–4단계 — 막힌 단정(B)이 든 보관함으로 진짜 백업 → 고친 값(A)으로 다시 검토(승인할 수 있는 결과, 저장은 A) → 다른 메뉴로 떠남(결과를 따로 둔다) → 설정이 백업 목록을 읽음 → 백업."""
        review_now(self.state, RAW_B)
        self.assertIn(CLAIM, self.rendering())
        made = self.backups.create_backup(SAFE, NEVER)
        review_now(self.state, RAW_A)
        self.assertTrue(self.state.posts.approval()[0], "다시 검토한 A 는 승인할 수 있다")
        self.assertNotIn(CLAIM, self.rendering())
        self.assertTrue(self.state.nav(page))
        self.load_backups_now()
        return made

    def held_restore(self, made, gate):
        """진짜 복원을 문(`gate`)으로 세워 둔다 — `mock.patch` 문맥과 (복원 작업, 결과 칸)을 돌려준다(진짜 백업 서비스의 복원은 문이 열려야 끝난다)."""
        original = self.backups.restore_backup
        self.addCleanup(gate.set)

        def slow(name, progress, cancelled):
            gate.wait(WAIT_LIMIT)
            return original(name, progress, cancelled)

        results = {}
        patch = mock.patch.object(self.backups, "restore_backup", side_effect=slow)
        patch.start()
        self.addCleanup(patch.stop)
        status, job = self.state.backups.start_restore(made.name, confirmed=True, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        return job, results

    @in_worlds
    def test_ui_order_while_a_restore_runs_no_new_review_approval_or_revoke_can_be_started_and_nothing_is_approvable_afterwards(self):
        """(UI 길 순서, flight — 검증 S 의 측정을 시험으로) 설정에서 복원을 시작하고 글 화면으로 가 이어서 보기를 누르지 않고 목록에서 글을 직접 열어도, 복원이 도는 중에는 새 검토·승인·승인 취소가 시작되지 않는다(`restoring`).
        그래서 이 길에는 해가 될 검토가 없다 — 남은 해 길은 낡은 노트로 이어서 보기 하나였고 그것은 시작에서 번호를 올려 닫았다."""
        made = self.prepare_parked_result_over_a_blocked_store("settings")
        gate = threading.Event()
        job, results = self.held_restore(made, gate)
        posts_state = self.state.posts
        self.assertTrue(self.state.backups.restoring)
        self.assertTrue(self.state.nav("posts"))                              # 설정을 떠난 것이라 새 노트는 두지 않는다(열린 글이 없다)
        self.assertEqual(open_post(posts_state, self.pid), "ok")              # 이어서 보기를 누르지 않고 목록에서 그 글을 직접 연다
        self.assertIsNone(posts_state.review)
        self.assertEqual(posts_state.start_review(posts.PAGES, RAW_A), ("restoring", None), "복원이 도는 중에는 새 검토를 시작할 수 없다")
        self.assertEqual(posts_state.start_approve(), ("restoring", None))
        self.assertEqual(posts_state.start_revoke(), ("restoring", None))
        self.assertEqual(posts_state.approval(), (False, "post_approve_why_restoring"))
        gate.set()
        job.join(WAIT_LIMIT)
        self.assertIn("ok", results, results)
        self.state.backups.apply_write_ok(results["ok"])
        self.assertIn(CLAIM, self.rendering(), "복원이 보관함을 B 가 든 때로 되돌렸다")
        self.assert_no_approval_goes_out()
        self.assertEqual(self.refused_by_the_service(RAW_B), "REVIEW_BLOCKED")

    @in_worlds
    def test_ui_order_in_the_gap_a_new_review_can_start_but_it_is_made_on_the_already_restored_store_so_what_is_approved_has_no_blocked_claim(self):
        """(UI 길 순서, gap — 검증 S 의 측정을 시험으로) 작업은 끝났고 결과를 아직 넣지 못한 틈에는 `restoring` 이 거짓이라 새 검토가 시작된다. 그 검토는 이미 B 가 든 때로 바뀐 저장소 위에서 고친 값(A)으로 다시 만든 것이라 승인해도 저장 렌더링에 막힌 단정이 없다.
        결과 넣는 차례가 뒤바뀌어도(새 검토가 먼저 들어오고 복원 결과가 나중에 들어온다) 같다 — 복원이 이미 끝난 저장소를 읽은 결과이기 때문이다."""
        made = self.prepare_parked_result_over_a_blocked_store("settings")
        results = {}
        status, job = self.state.backups.start_restore(made.name, confirmed=True, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        job.join(WAIT_LIMIT)                                                           # 작업은 끝났다 — 결과는 아직 컨트롤러에 넣지 않았다
        self.assertIn("ok", results, results)
        self.assertEqual((self.state.backups.restoring, self.state.backups.busy), (False, False))
        self.assertIsNotNone(self.state.backups.pending)
        self.assertIn(CLAIM, self.rendering(), "저장소는 이미 B 가 든 때로 바뀌었다")
        self.assertTrue(self.state.nav("posts"))
        self.assertEqual(open_post(self.state.posts, self.pid), "ok")
        self.assertIsNone(self.state.posts.review)
        review_now(self.state, RAW_A)                                          # 틈에 시작한 새 검토 — 바뀐 저장소에서 A 값으로 다시 만든다
        self.assertNotIn(CLAIM, self.rendering(), "새 검토가 저장 렌더링을 A 값으로 다시 만들었다")
        self.state.backups.apply_write_ok(results["ok"])                      # 복원 결과가 나중에 들어온다
        self.assertTrue(self.state.posts.approval()[0], "새 검토는 바뀐 저장소 위에서 만든 것이라 승인할 수 있다")
        self.approve_now()
        self.assertEqual(self.status(), st.APPROVED)
        self.assertNotIn(CLAIM, self.rendering(), "승인된 저장 렌더링에 막힌 단정이 없다")

    @in_worlds
    def test_late_leave_a_review_that_stayed_open_when_the_restore_started_is_not_brought_back_while_it_runs_or_in_the_gap_and_no_approval_goes_out(self):
        """('떠남이 시작보다 늦은' 장면, flight·gap — 검증 S) 열린 글과 검토(A)가 화면에 남은 채 컨트롤러가 복원을 시작하고(이 앱의 화면에서는 복원이 설정 화면에서만 시작돼 닿지 않는다) 그 뒤에 떠난다 — 노트의 번호가 시작 뒤의 값이라
        번호만으로는 거절되지 않는다. 이어서 보기가 복원이 시작해서 결과를 받기 전에는 검토를 되돌리지 않아야(두 번째 겹) 복원이 끝난 뒤에도 승인이 열리지 않는다."""
        for timing in ("flight", "gap"):
            with self.subTest(timing=timing):
                self.fresh()
                review_now(self.state, RAW_B)
                made = self.backups.create_backup(SAFE, NEVER)
                review_now(self.state, RAW_A)
                review = self.state.posts.review
                self.assertTrue(self.state.posts.approval()[0], "다시 검토한 A 는 승인할 수 있다")
                self.load_backups_now()                                        # 글 화면에 열린 글과 검토(A)가 그대로 있는 채
                before = self.state.posts.epoch
                gate = threading.Event()
                job, results = self.held_restore(made, gate)
                self.assertEqual(self.state.posts.epoch, before + 1)
                self.assertTrue(self.state.nav("home"))                        # 시작한 뒤에 떠난다 — 노트는 시작 뒤의 번호와 검토(A)를 쥔다
                self.assertEqual((self.state.resume.epoch, self.state.resume.review), (before + 1, review))
                if timing == "gap":
                    gate.set()
                    job.join(WAIT_LIMIT)
                    self.assertFalse(self.state.backups.restoring, "작업은 끝났다 — 틈에서는 `restoring` 도 `busy` 도 거짓이다")
                at(self.state, "posts")
                self.assertIsNotNone(self.state.resume_view())
                self.assertEqual(self.state.posts.epoch, self.state.resume.epoch, "번호는 노트의 번호와 같다 — 번호만으로는 거절되지 않는 장면이다")
                self.assertEqual(press_resume(self.state), "started")
                self.assertIsNone(self.state.posts.review, "옛 검토(A)는 돌아오지 않는다")
                self.assertEqual(self.state.posts.notice, ("info", T["navroot_resume_changed"]))
                gate.set()
                job.join(WAIT_LIMIT)
                self.assertIn("ok", results, results)
                self.state.backups.apply_write_ok(results["ok"])
                self.assertIn(CLAIM, self.rendering(), "복원이 보관함을 B 가 든 때로 되돌렸다")
                self.assertEqual(self.state.posts.approval(), (False, "post_res_lost"), "복원이 끝난 뒤에도 승인은 닫혀 있다")
                self.assert_no_approval_goes_out()
                self.assertEqual(self.refused_by_the_service(RAW_B), "REVIEW_BLOCKED")

    @in_worlds
    def test_s3_1_a_restore_that_is_still_running_when_you_press_resume_never_lets_the_old_result_in_and_no_approval_request_goes_out(self):
        """(flight) 복원을 문으로 세워 두고(진짜 백업 서비스의 복원은 문이 열려야 시작한다) 도는 동안 돌아와 이어서 보기 — 번호는 끝에서만 올라 아직 그대로라 예전에는 A 가 돌아왔고, 복원이 끝나 번호가 올라도 이미 든 A 가 남아 승인이 열렸다."""
        made = self.prepare_parked_result_over_a_blocked_store()
        gate, original = threading.Event(), self.backups.restore_backup
        self.addCleanup(gate.set)

        def slow(name, progress, cancelled):
            gate.wait(WAIT_LIMIT)
            return original(name, progress, cancelled)

        before = self.state.posts.epoch
        with mock.patch.object(self.backups, "restore_backup", side_effect=slow):
            results = {}
            status, job = self.state.backups.start_restore(made.name, confirmed=True, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
            self.assertEqual((status, self.state.backups.restoring, self.state.posts.epoch), ("started", True, before + 1), "2) 복원이 도는 중이고 번호는 시작에서 올랐다")
            at(self.state, "posts")                                           # 3) 복원이 도는 동안 글 검토로 돌아와
            self.assertIsNotNone(self.state.resume_view())
            self.assertEqual(press_resume(self.state), "started")             #    이어서 보기
            self.assertIsNone(self.state.posts.review, "옛 결과(A)가 돌아오지 않는다")
            self.assertEqual(self.state.posts.notice, ("info", T["navroot_resume_changed"]), "왜 결과를 가져오지 않았는지 한 줄로 말한다")
            self.assertEqual(self.state.posts.approval(), (False, "post_approve_why_restoring"))
            gate.set()                                                         # 4) 복원이 끝난다 — 결과를 컨트롤러에 넣는다(끝에서 번호가 한 번 더 오른다)
            job.join(WAIT_LIMIT)
            self.assertIn("ok", results, results)
            self.assertEqual((results["ok"].action, results["ok"].status), ("restored", "complete"))
            self.assertEqual(self.state.posts.epoch, before + 1, "결과를 넣기 전에는 시작에서 오른 그대로다")
            self.state.backups.apply_write_ok(results["ok"])
        self.assertIn(CLAIM, self.rendering(), "복원이 보관함을 B 가 든 때로 되돌렸다")
        self.assertEqual(self.state.posts.epoch, before + 2)
        self.assertEqual(self.state.posts.approval(), (False, "post_res_lost"), "복원이 끝난 뒤에도 승인은 닫혀 있다")
        self.assert_no_approval_goes_out()                                     # 5) 승인은 열리지 않고 서비스에도 가지 않는다 — 저장 상태는 검토 중 그대로
        self.assertEqual(self.refused_by_the_service(RAW_B), "REVIEW_BLOCKED", "서비스도 B 의 값으로는 승인하지 않는다")

    @in_worlds
    def test_s3_1_a_restore_whose_job_has_ended_but_whose_result_is_not_put_in_yet_also_never_lets_the_old_result_in(self):
        """(gap) 진짜 복원 작업은 끝났고(보관함은 이미 B 가 든 때로 바뀌었다) 결과를 아직 컨트롤러에 넣지 못한 틈에 이어서 보기 — `restoring` 은 이미 거짓이고 결과도 못 넣었지만 복원은 끝난 것이 아니다."""
        made = self.prepare_parked_result_over_a_blocked_store()
        before = self.state.posts.epoch
        results = {}
        status, job = self.state.backups.start_restore(made.name, confirmed=True, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        job.join(WAIT_LIMIT)                                                           # 작업은 끝났다 — 화면 슬롯이 결과를 컨트롤러에 넣기 전이다
        self.assertIn("ok", results, results)
        self.assertIn(CLAIM, self.rendering(), "보관함은 이미 B 가 든 때로 바뀌었다")
        self.assertEqual((self.state.backups.restoring, self.state.posts.epoch), (False, before + 1), "작업은 '안 도는 중' 이고 번호는 시작에서 올랐다")
        at(self.state, "posts")
        self.assertIsNotNone(self.state.resume_view())
        self.assertEqual(press_resume(self.state), "started")
        self.assertIsNone(self.state.posts.review, "이 틈에도 옛 결과(A)는 돌아오지 않는다")
        self.assertEqual(self.state.posts.notice, ("info", T["navroot_resume_changed"]))
        self.state.backups.apply_write_ok(results["ok"])                       # 결과가 들어온다 — 끝에서 번호가 한 번 더 오른다
        self.assertEqual(self.state.posts.epoch, before + 2)
        self.assertEqual(self.state.posts.approval(), (False, "post_res_lost"))
        self.assert_no_approval_goes_out()
        self.assertEqual(self.refused_by_the_service(RAW_B), "REVIEW_BLOCKED")

    def content_cells(self):
        """저장소의 이 글이 가진 **내용**(제목·본문·글 판 번호·Pages 칸의 렌더링과 그 판) — 상태는 뺀다."""
        with self.ctx.store() as store:
            project = store.load(self.pid)
        cell = project.variant(posts.PAGES)
        return {"revision": project.revision, "title": project.title, "source": project.source_content, "rendered": cell.rendered, "rendered_revision": cell.rendered_revision}

    @in_worlds
    def test_classification_a_revoke_never_changes_the_post_content_or_revision_so_the_result_that_came_back_while_it_ran_is_still_about_the_same_content(self):
        """분류(덧붙임 5) — 승인 취소는 글 내용(본문·렌더링)과 판 번호를 바꾸지 않고 상태만 되돌린다. 그래서 도는 중(flight)·끝났지만 결과를 못 넣은 틈(gap)에 돌아와 되돌려 둔 검토(A)는 끝난 뒤에도 같은 내용의 결과이고
        다시 승인해도 저장 렌더링은 같다 — 번호를 올려 막지 않는다(막으면 같은 내용의 검토를 버리는 막다른 길). 이 쓰기는 번호를 끝에서만 올리고 시작에서는 올리지 않는다.
        나중에 승인 취소가 글을 바꾸게 되면 이 시험이 빨개진다 — 그때 시작·끝에서 번호를 올릴지 의식적으로 정한다(원칙: 본문을 바꾸는 쓰기는 시작과 끝에 올린다)."""
        for timing in ("flight", "gap"):
            with self.subTest(timing=timing):
                self.fresh()
                review_now(self.state, RAW_A)
                review = self.state.posts.review
                self.approve_now()                                            # 승인까지 마친다
                self.assertEqual(self.status(), st.APPROVED)
                content = self.content_cells()
                gate, original = threading.Event(), self.provider.revoke_post
                self.addCleanup(gate.set)

                def slow(request, progress, cancelled, gate=gate, original=original):
                    gate.wait(WAIT_LIMIT)
                    return original(request, progress, cancelled)

                epoch = self.state.posts.epoch
                with mock.patch.object(self.provider, "revoke_post", side_effect=slow):
                    results = {}
                    status, job = self.state.posts.start_revoke(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
                    self.assertEqual(status, "started")
                    self.assertEqual(self.state.posts.epoch, epoch, "승인 취소는 시작에서 번호를 올리지 않는다")
                    self.assertTrue(self.state.nav("home"))                   # 도는 중에 떠난다 — 결과(A)는 그때의 번호로 따로 둔다
                    if timing == "gap":
                        gate.set()
                        job.join(WAIT_LIMIT)                                          # 작업은 끝났고(저장소는 이미 바뀌었다) 결과는 아직 넣지 못했다
                        self.assertIn("ok", results, results)
                    at(self.state, "posts")
                    self.assertEqual(press_resume(self.state), "started")
                    self.assertIs(self.state.posts.review, review, "내용이 같으니 되돌려 둔 결과가 돌아온다")
                    self.assertIsNone(self.state.posts.notice)
                    gate.set()
                    job.join(WAIT_LIMIT)
                    self.assertIn("ok", results, results)
                    self.state.posts.apply_write_ok(results["ok"])            # 결과가 들어온다 — 끝에서 번호가 오른다
                self.assertEqual(self.state.posts.epoch, epoch + 1)
                self.assertEqual(self.status(), st.REVIEW_REQUIRED)
                self.assertEqual(self.content_cells(), content, "승인 취소는 글 내용·판 번호를 바꾸지 않았다")
                self.assertIs(self.state.posts.review, review)
                self.assertTrue(self.state.posts.approval()[0], "같은 내용의 결과라 다시 승인할 수 있다 — 떠나지 않은 사람과 같다")
                self.approve_now()
                self.assertEqual((self.status(), self.content_cells()), (st.APPROVED, content), "다시 승인해도 저장 렌더링은 그대로다")
                self.assertNotIn(CLAIM, self.rendering())


class PagesWritesKeepTheContentTest(unittest.TestCase):
    """분류(덧붙임 5) — Pages 쓰기 여덟 갈래는 글 내용을 바꾸지 않고 상태·기록(`project.transition` 과 발행 기록)만 옮긴다. 그래서 이 쓰기가 도는 중·끝났지만 결과를 못 넣은 틈에 `이어서 보기` 를 눌러 되돌아온 검토 결과도 끝난 뒤 같은 내용의 것이고(낡은 검토가 남지만 글 내용·판은 같다), 번호를 올려 막지 않는다.
    여덟 갈래 = 어댑터가 부르는 서비스 함수: 연결 `connect_folder`·연결 해제 `disconnect_folder`·권한 점검 `check_access`·올리기 `run_pages_publish`·병합 확인 `merge_check_pages`·정리 `abandon_pages_publish`·공개 확인 `check_pages_deploy`·옛 기록 되돌리기 `cancel_pages_publish`.
    서비스가 부품을 부르는 순간마다(쓰는 도중) 모든 글의 내용을 대어 처음과 같은지 보고, 갈래가 끝난 뒤(결과를 컨트롤러에 넣기 전의 틈)에도 대어 본다. 나중에 이 쓰기가 글을 바꾸게 되면 이 시험이 빨개진다."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.backend = ss.FakeBackend()
        self.ctx = ss.make_ctx(self.tmp, backend=self.backend)
        self.ids = []

    def content_of(self, project_id):
        """저장소의 이 글이 가진 **내용**(제목·본문·글 판 번호·Pages 칸의 렌더링과 그 판) — 상태는 뺀다."""
        with self.ctx.store() as store:
            project = store.load(project_id)
        cell = project.variant(posts.PAGES)
        return {"revision": project.revision, "title": project.title, "source": project.source_content, "rendered": cell.rendered, "rendered_revision": cell.rendered_revision}

    def everything(self):
        return {project_id: self.content_of(project_id) for project_id in self.ids}

    def approved(self, title):
        self.ctx.clock.advance(seconds=1)
        project_id = ss.make_approved(self.ctx, title=title)
        self.ids.append(project_id)
        return project_id

    def test_classification_the_eight_pages_writes_never_change_the_post_content_or_revision_so_no_start_raise_is_needed(self):
        with world(*OPEN_WORLD):
            first, second, legacy = self.approved("첫째 글"), self.approved("둘째 글"), self.approved("셋째 글")
            with self.ctx.store() as store:                                                # 옛 방식(main 에 곧바로 올리던 시절)이 남긴 '이 PC 에 기록함' 상태를 직접 만든다 — 새 흐름은 이 상태를 만들지 않는다
                project = store.load(legacy)
                project.transition(posts.PAGES, st.COMMITTED, now=self.ctx.stamp())
                store.save(project)
            Journal(self.ctx.workspace.journal_dir).write(PublishRecord(legacy, ss.KO_PATH, "c" * 40, "b" * 40, STAGE_COMMITTED))
            baseline = self.everything()
            self.assertEqual(len(set(map(repr, baseline.values()))), 3, "세 글은 서로 다른 글이다")
            flights, test = [], self

            class Watching(list):
                def append(self, call):                                                    # 서비스가 부품(backend)을 부르는 순간 — 쓰는 도중의 모습
                    flights.append((call[0], test.everything()))
                    super().append(call)

            self.backend.calls = Watching(self.backend.calls)
            status_of = lambda project_id: ss.status_of(self.ctx, project_id)              # noqa: E731
            done = []

            def step(name, call):
                result = call()
                self.assertEqual(self.everything(), baseline, f"{name} — 끝난 뒤(결과를 컨트롤러에 넣기 전 틈)에도 글 내용·판 번호는 그대로다")
                done.append(name)
                return result

            folder = str(self.tmp / "chanceblog")
            self.assertTrue(step("연결", lambda: pages_connect.connect_folder(self.ctx, folder)).folder)
            self.assertTrue(step("권한 점검", lambda: pages_connect.check_access(self.ctx)).ok)
            self.assertEqual(step("올리기 1", lambda: pages_flow.run_pages_publish(self.ctx, first, confirmed=True, wait=False)).status, st.MERGE_PENDING)
            self.ctx.clock.advance(seconds=1)
            self.assertEqual(step("올리기 2", lambda: pages_flow.run_pages_publish(self.ctx, second, confirmed=True, wait=False)).status, st.MERGE_PENDING)
            self.backend.merge_results = [MainCheck("merged", commit="d" * 40)]
            self.assertEqual(step("병합 확인", lambda: pages_flow.merge_check_pages(self.ctx, first)).status, st.PUSHED)
            self.assertEqual(step("공개 확인", lambda: pages_flow.check_pages_deploy(self.ctx, first)).status, st.PUBLISHED)
            self.assertEqual(step("정리", lambda: pages_flow.abandon_pages_publish(self.ctx, second, confirmed=True)).status, st.PUBLISH_FAILED)
            self.assertEqual(step("옛 기록 되돌리기", lambda: pages_flow.cancel_pages_publish(self.ctx, legacy, confirmed=True)).status, st.PUBLISH_FAILED)
            self.assertTrue(step("연결 해제", lambda: pages_connect.disconnect_folder(self.ctx)).cleared)
            self.assertEqual(done, ["연결", "권한 점검", "올리기 1", "올리기 2", "병합 확인", "공개 확인", "정리", "옛 기록 되돌리기", "연결 해제"], "여덟 갈래를 모두 돌렸다(올리기는 두 글)")
            self.assertEqual([status_of(first), status_of(second), status_of(legacy)], [st.PUBLISHED, st.PUBLISH_FAILED, st.PUBLISH_FAILED], "상태는 갈래마다 사실대로 옮겨 갔다 — 시험이 빈 껍데기가 아니다")
            names = {name for name, _snapshot in flights}
            self.assertTrue({"inspect", "build_branch_commit", "push_branch", "post_on_main", "check_deployed", "discard"} <= names, f"부품을 부르는 순간마다 글 내용을 댔다: {sorted(names)}")
            for name, snapshot in flights:
                self.assertEqual(snapshot, baseline, f"{name} 을 부르는 순간(쓰는 도중)에도 글 내용·판 번호는 그대로다")


class BloggerCardWriteResumeTest(bfs.FlowCase):
    """측정(고침 라운드 2, 검증 S 권장 '`Blogger` 카드 쓰기도 쓰기 세대 번호를 올려야 하나') — 진짜 서비스·가짜 구글·임시 보관함으로 돌린 결과: Blogger 카드 쓰기(`blogger_flow.save_draft`)는 Blogger 칸만 DRAFT_SAVED 로 옮기고
    글 검토가 다루는 칸(Pages·네이버)의 상태·저장 렌더링·글 판 번호는 그대로다. 그래서 떠난 사이 Blogger 쓰기가 끝나도 따로 둔 결과(A)는 저장된 렌더링과 여전히 맞고, 되돌려 승인해도 막힌 단정이 새로 들어가지 않는다 — 번호를 올리지 않는 것이 맞다.
    이 시험이 빨개지면 Blogger 쓰기가 글 검토의 칸을 건드리게 됐다는 뜻이다 — D-1054 ⑥(나)를 고치고 Blogger 컨트롤러에도 쓰기 끝남 후크를 단다."""
    SLOT = "blogger_en"

    def cells(self, pid):
        with self.ctx.store() as store:
            project = store.load(pid)
        pages, blog = project.variant(posts.PAGES), project.variant(self.SLOT)
        return {"revision": project.revision, "pages": (pages.status, pages.rendered_revision, pages.rendered), "blogger": (blog.status, blog.rendered_revision)}

    def test_a_blogger_card_write_while_you_are_away_touches_only_the_blogger_cell_so_the_parked_result_still_matches_what_is_stored(self):
        provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: self.ctx)
        pid = self.approve(self.SLOT, title="에너지 절약 습관", markdown=ss.ko_text())      # 글을 만들고 Blogger 영문 칸을 승인까지 해 둔다(서비스 시험의 도우미)
        state = app_state.AppState(services.FakeHomeProvider(), posts=provider)
        state.posts.apply_loaded(provider.load_posts(SAFE, NEVER))
        at(state, "posts")
        self.assertEqual(open_post(state.posts, pid), "ok")
        review_now(state, RAW_A)                                                         # Pages 검토(A) — 승인할 수 있는 결과
        review = state.posts.review
        self.assertTrue(state.posts.approval()[0])
        self.assertTrue(state.nav("home"))                                               # 떠난다 — 결과를 따로 둔다
        before, epoch = self.cells(pid), state.posts.epoch
        self.login(self.SLOT)
        self.assertEqual(self.save(pid, self.SLOT).post_id, "1001")                       # 진짜 Blogger 카드 쓰기 — 가짜 구글에 초안으로 올라간다
        after = self.cells(pid)
        self.assertEqual(before["blogger"], (st.APPROVED, 1), "쓰기 전에는 승인된 Blogger 칸")
        self.assertEqual(after["blogger"], (st.DRAFT_SAVED, 1), "Blogger 칸만 초안 저장됨으로 갔다")
        self.assertEqual({key: after[key] for key in ("revision", "pages")}, {key: before[key] for key in ("revision", "pages")}, "Pages 칸의 상태·저장 렌더링과 글 판 번호는 그대로다")
        self.assertEqual(state.posts.epoch, epoch)
        at(state, "posts")
        self.assertEqual(press_resume(state), "started")
        self.assertIs(state.posts.review, review, "바뀐 칸이 없으니 따로 둔 결과가 그대로 돌아온다")
        self.assertTrue(state.posts.approval()[0])
        self.assertIsNone(state.posts.notice)
        self.assertIsNotNone(state.posts.approve_dialog(), "승인 확인창이 뜬다")
        results = {}
        status, job = state.posts.start_approve(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        job.join(WAIT_LIMIT)
        self.assertIn("ok", results, results)
        state.posts.apply_write_ok(results["ok"])
        final = self.cells(pid)
        self.assertEqual((final["pages"][0], final["pages"][2]), (st.APPROVED, before["pages"][2]), "승인은 따로 둔 결과가 본 저장 렌더링에 붙었다")
        self.assertNotIn(CLAIM, final["pages"][2])
        self.assertEqual(final["blogger"], after["blogger"])


if __name__ == "__main__":
    unittest.main()
