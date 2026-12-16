"""AI 글쓰기 길 — 글 고치기 화면의 글(`PostHost`, 둘째 호스트) 시험 — AI-1c WIP 8(순수 코어 부분). PySide6·접속·파일이 없다(가짜 보완 공급자 + 진짜 `PostsController`·`JobRunner` + 가짜 글 공급자).

못박는 것(지시서 §2-1 호스트 정체·§4-3 R5 의 코어 부분):
  · 호스트 접합(`identity`·`snapshot`·`locked`·`write`) — 고치는 중일 때만 글이 있고 정체는 `(글 번호, 판)` 쌍이며 점검 종류는 고른 플랫폼에서 온다(네이버 둘이면 `naver`·그 블로그, Pages 면 `pages`). 저장하는 글과 칸에 들어가지 않는 제목은 쓰지 않는다.
  · **같은 보드 시험을 두 호스트로**(초안 대역·글 고치기) — 열기는 AI 를 부르지 않는다·한 바퀴(결과 → `이대로 사용` → `되돌리기`)는 호스트를 통해 글을 바꾸고 되돌린다·정체가 바뀌면 세션을 버리고 설정 값은 남긴다·잠긴 동안은 아무것도 넣지 않고 그 문장은 호스트가 정한다.
  · 저장에 성공하면(판이 오르고 고치기가 끝난다) 세션이 버려진다 — 다시 고치기를 시작하면 새 세션이다(R5 의 코어 부분; 진짜 서비스로 도는 쪽은 `test_ui_assist_e2e`).
  · 문 지킴이: 글 고치기의 세 갈래 확인창 본문 끝에 `SAVE_CONFIRM` 한 줄은 되돌릴 AI 반영이 있을 때만 붙고 단추·흐름은 그대로다. 메뉴를 떠나면 보드가 비워진다.
  · 점검 종류가 바뀌면(플랫폼 칩) 점검표 카드는 낡음으로 보이고 다시 점검하면 새 종류로 잰다.
알려진 한계(시험이 못박는다): 글 고치기 호스트는 주제·핵심 키워드 재료가 없어(`context` 가 None) 진짜 어댑터의 요청서가 거절된다 — `test_ui_assist_e2e` 가 그 문장을 못박고, 재료가 생기는 갈래가 이 시험을 일부러 고친다.
모든 글은 지어낸 예시다.
"""
import json
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from test_ui_assist_core import ADDED, AI_CALLS, BODY, Bench  # noqa: E402
from test_ui_posts_edit_core import SAFE, NEVER, begin_edit, hold_calls, open_post, save  # noqa: E402

from chanceblog_desktop.ui.core import app_state, assist_fake as af, assist_view as av, jobs, post_fake, posts, posts_view  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402


class PostBench(Bench):
    """`Bench` 와 같은 도구 한 묶음(`to_result`·`to_applied`·`settle`·`calls` …)인데 글이 초안 대역이 아니라 진짜 글 컨트롤러(`PostsController` + 가짜 글 공급자)의 **고치는 칸**이다."""

    def __init__(self, *, available=False, body=BODY, title="고칠 글", on=True, mode=None, ask="", opened=True, platform=posts.PAGES):
        import queue
        self.fake = af.FakeAssistProvider(available=available)
        self.fake.prefs.update({"on": on, "ask": ask})
        if mode:
            self.fake.prefs["mode"] = mode
        self.runner = jobs.JobRunner()
        self.provider = post_fake.FakePostsProvider("empty")
        self.project_id = self.provider.add_post(title, body)
        self.posts = posts_view.PostsController(self.provider, self.runner)
        self.posts.apply_loaded(self.provider.load_posts(SAFE, NEVER))
        open_post(self.posts, self.project_id)
        self.posts.select_platform(platform)
        self.edit()
        self.host = av.PostHost(self.posts)
        self.board = av.AssistBoard(self.fake, self.runner, hosts={"post": self.host})
        self.events = queue.Queue()
        self.board.callbacks = {"on_done": lambda result, payload: self.events.put(("done", payload, result)),
                                "on_error": lambda failure, payload: self.events.put(("error", payload, failure)),
                                "on_cancel": lambda payload: self.events.put(("cancel", payload, None))}
        self.effects = []
        self.releases = []                                         # 저장을 붙잡아 둔 문(`lock`) — 시험이 끝나면 풀어 준다
        if opened:
            self.open()

    def edit(self):
        """`글 고치기` 를 눌러 원고를 읽고 칸에 채운 상태로 만든다(이미 고치는 중이면 아무것도 안 한다)."""
        if not self.posts.edit_mode:
            kind, _source = begin_edit(self.posts)
            assert kind == "edit", kind

    def open(self):
        started = self.board.host_shown("post")
        self.settle()
        return started

    def editor(self):
        return (self.posts.edit_title, self.posts.edit_body)

    def type_in(self, title=None, body=None):
        """칸에 손으로 친 것처럼 컨트롤러에 글을 받아 둔다(보드는 모른다)."""
        self.posts.edit_text_changed(self.posts.edit_title if title is None else title, self.posts.edit_body if body is None else body)

    def lock(self):
        """저장을 시작해 붙잡아 둔다 — 저장이 끝나지 않았으니 호스트는 잠긴다(고친 곳이 있어야 저장이 시작되므로 제목 끝에 한 글자를 더한다)."""
        release, started = hold_calls(self.provider, "edit_post")
        self.releases.append(release)
        self.type_in(title=self.posts.edit_title + "!")
        self.posts.edit_save_dialog()
        results = {}
        status, job = self.posts.start_edit_save(self.posts.edit_title, self.posts.edit_body, on_done=lambda result, _p: results.setdefault("ok", result), on_error=lambda failure, _p: results.setdefault("failed", failure))
        assert status == "started", status
        assert started.wait(10)
        self.saving = (job, results)

    def finish_save(self):
        """붙잡은 저장을 풀고 끝낸다 → 컨트롤러가 결과를 받는다(고치기가 끝난다)."""
        for release in self.releases:
            release.set()
        job, results = self.saving
        job.join(10)
        return self.posts.apply_write_ok(results["ok"])

    def release(self):
        super().release()
        for release in self.releases:
            release.set()


class DraftBench(Bench):
    """초안 호스트 쪽 — `Bench` 에 호스트 이름과 '정체를 바꾸는'·'잠그는' 손잡이를 더한 것."""
    host_name = "draft"

    def lock(self):
        self.drafts.busy = True

    def change_identity(self):
        self.drafts.regenerate()

    def hand_edit(self):
        self.drafts.body += "손으로 고친 문단\n"


class PostBenchWithHandles(PostBench):
    host_name = "post"

    def change_identity(self):
        """저장에 성공한 것과 같은 일 — 고치기가 끝난다(다음에 고치면 판이 오른 새 정체다)."""
        self.posts.edit_reset()

    def hand_edit(self):
        self.type_in(body=self.posts.edit_body + "손으로 고친 문단\n")


HOSTS = {"draft": (DraftBench, "assist_locked"), "post": (PostBenchWithHandles, "assist_locked_post")}


class TwoHostsMixin:
    """같은 보드 시험을 두 호스트로 — 하위 클래스가 `Make`(도구 한 묶음의 클래스)와 `LOCKED_KEY` 를 정한다."""
    Make = None
    LOCKED_KEY = ""

    def bench(self, **kwargs):
        bench = self.Make(**kwargs)
        self.addCleanup(bench.runner.cancel_all)
        self.addCleanup(bench.release)
        return bench

    def test_opening_the_screen_reads_the_settings_and_the_card_and_never_calls_the_ai(self):
        bench = self.bench(opened=False)
        started = bench.open()
        self.assertEqual(set(started), {"prefs", "assess"})
        self.assertEqual(bench.board.active, self.Make.host_name)
        self.assertEqual(bench.calls(*AI_CALLS), [], "열기는 요청서도 AI 도 부르지 않는다")
        self.assertEqual(bench.board.view()["step"], "ready")
        self.assertEqual(bench.open(), (), "다시 열어도 아무것도 다시 읽지 않는다")

    def test_a_full_lap_writes_through_the_host_and_undo_restores_the_text(self):
        bench = self.bench()
        original = bench.editor()
        bench.to_result()
        self.assertEqual(bench.editor(), original, "결과를 보는 동안 글은 그대로다")
        self.assertEqual(bench.board.use_result()["status"], "started")
        bench.settle()
        self.assertEqual(bench.board.step(), "applied")
        self.assertNotEqual(bench.editor(), original)
        self.assertIn(ADDED, bench.editor()[1], "AI 가 더한 문단이 호스트의 글에 들어갔다")
        self.assertEqual(bench.board.undo()["status"], "undone")
        self.assertEqual(bench.editor(), original, "되돌리기는 처음 글이다")
        self.assertEqual(bench.calls("prepare", "ask", "read").count("ask"), 0)

    def test_a_new_identity_drops_the_session_and_keeps_the_settings(self):
        bench = self.bench(mode="intro", ask="도입부 위주로")
        bench.to_applied()
        self.assertIsNotNone(bench.board.session.undo)
        bench.change_identity()
        self.assertTrue(bench.board.sync(), "정체가 달라졌으면 세션을 버렸다고 알린다")
        self.assertIsNone(bench.board.session)
        self.assertFalse(bench.board.has_snapshot())
        self.assertIsNone(bench.board.save_dialog())
        self.assertEqual((bench.board.prefs["mode"], bench.board.prefs["ask"], bench.board.prefs["on"]), ("intro", "도입부 위주로", True))
        self.assertEqual(bench.board.rounds_made(), 0)

    def test_every_action_after_the_identity_changed_finds_the_session_gone(self):
        bench = self.bench()
        bench.to_result()
        bench.change_identity()
        board = bench.board
        for outcome in (board.pick(1, True), board.more(), board.undo(), board.use_result(), board.read_answer("답"), board.copy_request(), board.cancel()):
            self.assertEqual(outcome, {"status": "unavailable"})
        self.assertIsNone(board.session)

    def test_a_result_that_arrives_after_the_identity_changed_is_dropped(self):
        bench = self.bench()
        bench.to_working()
        bench.change_identity()
        bench.release()
        bench.settle()
        self.assertEqual(bench.board.step(), "ready")
        self.assertIsNone(bench.board.request)
        self.assertIsNone(bench.board.session)

    def test_while_the_host_is_locked_nothing_is_applied_and_the_sentence_is_the_hosts(self):
        bench = self.bench()
        bench.to_result()
        bench.lock()
        before = bench.editor()
        self.assertEqual(bench.board.use_result()["status"], "locked")
        self.assertEqual(bench.view()["result"]["message"]["text"], T[self.LOCKED_KEY], "잠김 문장은 호스트가 정한다")
        self.assertEqual(bench.editor(), before)
        self.assertEqual(bench.calls("check_merged"), [])

    def test_a_lock_that_starts_during_the_final_check_blocks_the_write(self):
        bench = self.bench()
        bench.to_result()
        bench.fake.holds["check_merged"] = threading.Event()
        bench.board.use_result()
        bench.wait(lambda: bench.fake.count("check_merged") == 1)
        bench.lock()
        before = bench.editor()
        bench.release()
        bench.settle()
        self.assertEqual(bench.editor(), before)
        self.assertEqual(bench.effect()["status"], "locked")
        self.assertEqual(bench.view()["result"]["message"]["text"], T[self.LOCKED_KEY])
        self.assertFalse(bench.board.has_snapshot())

    def test_typing_in_the_editor_only_marks_the_card_stale_and_starts_nothing(self):
        bench = self.bench()
        self.assertEqual(bench.board.view()["card"]["state"], "ready")
        calls = bench.fake.names()
        bench.hand_edit()
        bench.board.text_changed()
        self.assertEqual(bench.board.view()["card"]["state"], "stale")
        self.assertEqual(bench.fake.names(), calls, "글을 치는 것은 아무것도 부르지 않는다")

    def test_the_view_is_plain_data_a_screen_can_copy(self):
        bench = self.bench()
        json.dumps(bench.view(), ensure_ascii=False)
        bench.to_applied()
        json.dumps(bench.view(), ensure_ascii=False)


class DraftHostFlowsTest(TwoHostsMixin, unittest.TestCase):
    Make, LOCKED_KEY = DraftBench, "assist_locked"


class PostHostFlowsTest(TwoHostsMixin, unittest.TestCase):
    Make, LOCKED_KEY = PostBenchWithHandles, "assist_locked_post"


class PostHostContractTest(unittest.TestCase):
    """호스트 접합 넷을 진짜 글 컨트롤러로 — 고치는 중이 아니면 글이 없다."""

    def controller(self, **kwargs):
        provider = post_fake.FakePostsProvider("empty", **kwargs)
        project_id = provider.add_post("고칠 글", BODY)
        controller = posts_view.PostsController(provider, jobs.JobRunner())
        controller.apply_loaded(provider.load_posts(SAFE, NEVER))
        self.addCleanup(controller.runner.cancel_all)
        return controller, provider, project_id

    def test_the_constants_equal_the_ones_the_post_flow_owns(self):
        self.assertEqual(av.PostHost.NAVER_BLOGS, posts.NAVER_PLATFORMS)
        self.assertEqual(av.PostHost.TITLE_MAX, posts_view.MAX_TITLE)
        controller, _provider, project_id = self.controller()
        open_post(controller, project_id)
        begin_edit(controller)
        self.assertEqual(controller.edit_view()["title_max"], av.PostHost.TITLE_MAX, "제목 칸의 상한과 같다")
        self.assertNotIn(posts.PAGES, av.PostHost.NAVER_BLOGS)

    def test_without_an_edit_there_is_no_text_no_identity_and_the_host_is_locked(self):
        controller, _provider, project_id = self.controller()
        host = av.PostHost(controller)
        self.assertEqual((host.identity(), host.snapshot(), host.locked()), (None, None, True), "열린 글이 없다")
        self.assertFalse(host.write("제목", "본문"))
        open_post(controller, project_id)
        self.assertEqual((host.identity(), host.snapshot(), host.locked()), (None, None, True), "글 상세만 열려 있다")
        self.assertFalse(host.write("제목", "본문"))
        status, job = controller.start_edit("body_start", on_done=lambda *a: None, on_error=lambda *a: None)          # 원고를 읽는 중(받기 전)
        self.assertEqual(status, "started")
        job.join(10)
        self.assertEqual(controller.edit_mode, "reading")
        self.assertEqual((host.identity(), host.snapshot(), host.locked()), (None, None, True), "읽는 중에는 글이 없다")
        self.assertFalse(host.write("제목", "본문"))
        self.assertEqual(controller.edit_title, "", "읽는 중에 쓰려던 글은 받아 두지 않았다")

    def test_an_edit_without_the_read_original_has_no_text_either(self):
        """변이 점검이 찾은 틈 — `edit_mode` 가 'editing' 이어도 읽은 원고(`edit_original`)가 없으면 호스트는 글이 없다(컨트롤러의 '고치는 중' 판정과 같은 두 조건). 어긋난 상태에서도 AI 가 빈 칸에 글을 쓰지 않는다."""
        controller, _provider, project_id = self.controller()
        open_post(controller, project_id)
        begin_edit(controller)
        host = av.PostHost(controller)
        self.assertEqual(controller.edit_mode, "editing")
        self.assertIsNotNone(host.snapshot())
        original = controller.edit_original
        controller.edit_original = None
        self.addCleanup(setattr, controller, "edit_original", original)
        self.assertEqual((host.identity(), host.snapshot(), host.locked()), (None, None, True), "원고가 없으면 글도 정체도 없고 잠긴 것으로 본다")
        self.assertFalse(host.write("제목", "본문"))

    def test_while_editing_the_identity_is_the_post_and_revision_and_the_snapshot_is_the_cards_text(self):
        controller, _provider, project_id = self.controller()
        open_post(controller, project_id)
        begin_edit(controller)
        host = av.PostHost(controller)
        self.assertEqual(host.identity(), (project_id, controller.edit_revision))
        self.assertEqual(host.snapshot(), {"host": "post", "title": "고칠 글", "body": BODY, "kind": "pages", "blog": None, "post_type": None, "context": None, "measure_key": ("pages", None)})
        self.assertFalse(host.locked())

    def test_the_kind_follows_the_chosen_platform(self):
        controller, _provider, project_id = self.controller()
        open_post(controller, project_id)
        begin_edit(controller)
        host = av.PostHost(controller)
        for platform, kind, blog in ((posts.PAGES, "pages", None), (posts.NAVER_A, "naver", posts.NAVER_A), (posts.NAVER_B, "naver", posts.NAVER_B), (posts.PAGES, "pages", None)):
            with self.subTest(platform=platform):
                self.assertTrue(controller.select_platform(platform))
                snap = host.snapshot()
                self.assertEqual((snap["kind"], snap["blog"]), (kind, blog))
                self.assertEqual(host.identity(), (project_id, controller.edit_revision), "플랫폼을 바꿔도 같은 글이다")

    def test_write_hands_the_text_to_the_controller_and_refuses_what_the_field_cannot_hold(self):
        controller, _provider, project_id = self.controller()
        open_post(controller, project_id)
        begin_edit(controller)
        host = av.PostHost(controller)
        self.assertFalse(controller.edit_dirty)
        controller.edit_message = "이전 저장 실패 문장"
        self.assertTrue(host.write("새 제목", BODY + "더한 문단\n"))
        self.assertEqual((controller.edit_title, controller.edit_body), ("새 제목", BODY + "더한 문단\n"))
        self.assertTrue(controller.edit_dirty)
        self.assertEqual(controller.edit_message, "", "받아 두면 이전 실패 문장은 거둔다(칸을 친 것과 같다)")
        before = (controller.edit_title, controller.edit_body)
        self.assertFalse(host.write("가" * (av.PostHost.TITLE_MAX + 1), "본문"), "칸에 들어가지 않는 제목은 쓰지 않는다")
        self.assertTrue(host.write("가" * av.PostHost.TITLE_MAX, "본문"), "상한 그대로는 쓴다")
        controller.edit_text_changed(*before)
        for bad in ((None, "본문"), ("제목", None), (b"title", "본문"), (7, 7)):
            self.assertFalse(host.write(*bad), bad)
            self.assertEqual((controller.edit_title, controller.edit_body), before)

    def test_a_save_in_flight_locks_the_host_and_nothing_is_written_to_it(self):
        bench = PostBenchWithHandles(opened=False)
        self.addCleanup(bench.runner.cancel_all)
        self.addCleanup(bench.release)
        bench.lock()
        host = bench.host
        before = bench.editor()
        self.assertTrue(host.locked())
        self.assertFalse(host.write("끼어든 제목", "끼어든 본문"))
        self.assertEqual(bench.editor(), before, "저장하는 글은 AI 반영으로 바뀌지 않는다")
        self.assertEqual(host.identity(), (bench.project_id, bench.posts.edit_revision), "저장하는 동안에도 같은 글이다")
        bench.finish_save()
        self.assertEqual((host.identity(), host.snapshot(), host.locked()), (None, None, True), "저장이 끝나면 고치기도 끝난다")

    def test_the_locked_sentence_names_both_causes_and_is_in_the_screen_table(self):
        self.assertEqual(av.PostHost.locked_key, "assist_locked_post")
        self.assertEqual(av.DraftHost.locked_key, "assist_locked")
        self.assertIn("저장", T["assist_locked_post"])
        self.assertIn("제목", T["assist_locked_post"])
        self.assertNotEqual(T["assist_locked_post"], T["assist_locked"])
        self.assertTrue(T["assist_locked_post"].endswith("요."))


class PostSaveTest(unittest.TestCase):
    """저장에 성공하면 세션이 버려진다(R5 의 코어 부분) — 같은 글을 다시 고치면 판이 오른 새 정체와 새 세션이다."""

    def test_a_successful_save_ends_the_session_and_the_next_edit_starts_a_new_one(self):
        bench = PostBenchWithHandles(mode="intro", ask="도입부 위주로")
        self.addCleanup(bench.runner.cancel_all)
        bench.to_applied()
        first_identity = bench.board.identity
        self.assertEqual(first_identity, (bench.project_id, bench.posts.edit_revision))
        self.assertTrue(bench.posts.edit_dirty, "AI 반영은 고친 곳이 된다")
        status, kind, action = save(bench.posts)
        self.assertEqual((status, kind), ("started", "ok"), (status, kind))
        self.assertEqual(bench.posts.edit_mode, "", "저장이 끝나면 편집 모드도 끝난다")
        self.assertTrue(bench.board.sync(), "정체가 없어졌으니 세션을 버린다")
        self.assertIsNone(bench.board.session)
        self.assertFalse(bench.board.has_snapshot(), "저장한 글은 되돌릴 일이 없다")
        self.assertEqual((bench.board.prefs["mode"], bench.board.prefs["ask"], bench.board.prefs["on"]), ("intro", "도입부 위주로", True), "설정 값은 남는다")
        bench.edit()
        self.assertEqual(bench.posts.edit_revision, first_identity[1] + 1, "저장했으니 판이 올랐다")
        started = bench.open()
        self.assertEqual(set(started), {"assess"}, "새 글(새 판)의 점검표를 새로 읽는다 — 설정 값은 다시 읽지 않는다")
        self.assertEqual((bench.board.step(), bench.board.rounds_made(), bench.board.identity), ("ready", 0, (bench.project_id, bench.posts.edit_revision)))
        self.assertTrue(bench.board.view()["card"]["state"] in ("ready", "stale", "checking"))

    def test_cancelling_the_edit_also_ends_the_session(self):
        bench = PostBenchWithHandles()
        self.addCleanup(bench.runner.cancel_all)
        bench.to_applied()
        self.assertEqual(bench.posts.request_cancel_edit(), "ask", "AI 반영은 고친 곳이라 세 갈래 확인창이 먼저다")
        bench.posts.edit_discard()
        self.assertTrue(bench.board.sync())
        self.assertIsNone(bench.board.session)
        self.assertFalse(bench.board.view()["visible"], "고치기가 끝났으니 카드는 보일 곳이 없다")


class PostGuardsTest(unittest.TestCase):
    """문 지킴이 — 글 고치기의 세 갈래 확인창(취소·화면 이동·앱 닫기·같은 메뉴 다시 누르기) 본문 끝에 `SAVE_CONFIRM` 한 줄은 되돌릴 AI 반영이 있을 때만 붙는다.
    화면 이동(`leave_guard`)과 같은 메뉴 다시 누르기(`root_guard`)는 앱 상태의 문 지킴이를 그대로 부르고, 취소(Esc·목록으로)와 앱 닫기는 셸(Qt)의 길이라 코어에서는 **같은 손잡이**(`board.annotate_leave(posts.edit_leave_dialog(종류))`)를 못박는다 — 셸이 글 고치기 화면에 보드를 얹는 갈래가 이 손잡이로 잇는다."""

    def state_of(self, bench):
        state = app_state.AppState(assist=bench.fake)
        state.assist, state.posts, state.page = bench.board, bench.posts, "posts"                    # 같은 보드·같은 글 컨트롤러를 앱 상태에 꽂는다(문 지킴이가 읽는 것은 이 둘뿐이다)
        return state

    def asked(self, state):
        board, edit = state.assist, state.posts.edit_leave_dialog
        return {"cancel": board.annotate_leave(edit("cancel")), "leave": board.annotate_leave(edit("leave")), "close": board.annotate_leave(edit("close")), "guard": state.leave_guard("home"), "root": state.root_guard("posts")}

    def test_the_questions_end_with_the_save_sentence_only_while_there_is_something_to_undo(self):
        bench = PostBenchWithHandles()
        self.addCleanup(bench.runner.cancel_all)
        state = self.state_of(bench)
        sentence = bench.fake.sentences["save_confirm"]["text"]
        bench.hand_edit()
        plain = self.asked(state)
        for name, dialog in plain.items():
            self.assertIsNotNone(dialog, name)
            self.assertTrue(dialog["posts_edit"], name)
            self.assertNotIn(sentence, dialog["body"], f"{name}: AI 를 반영한 적이 없으면 문장은 없다")
        self.assertEqual([item["key"] for item in plain["guard"]["choices"]], ["save", "discard", "stay"])
        bench.type_in(body=BODY)                                                   # 손으로 고친 것을 되돌려 AI 반영만 남긴다
        bench.board.text_changed()
        bench.to_applied()
        annotated = self.asked(state)
        for name, dialog in annotated.items():
            self.assertTrue(dialog["body"].endswith(" " + sentence), f"{name}: {dialog['body']}")
            self.assertEqual({key: value for key, value in dialog.items() if key != "body"}, {key: value for key, value in plain[name].items() if key != "body"}, f"{name}: 단추·제목·흐름은 그대로다")
        self.assertEqual(bench.board.undo(True)["status"], "undone")
        bench.hand_edit()
        self.assertEqual(self.asked(state), plain, "되돌린 뒤에는 처음과 같은 물음이다")

    def test_no_question_stays_no_question_and_other_menus_are_not_touched(self):
        bench = PostBenchWithHandles()
        self.addCleanup(bench.runner.cancel_all)
        state = self.state_of(bench)
        bench.to_applied()
        bench.type_in(title=bench.board.session.undo[0], body=bench.board.session.undo[1])          # 글이 처음과 같아져 확인창이 없다
        self.assertEqual(self.asked(state), {"cancel": None, "leave": None, "close": None, "guard": None, "root": None})
        bench.hand_edit()
        self.assertIsNone(state.leave_guard("posts"), "같은 메뉴로는 이동이 아니다")
        self.assertIsNone(state.root_guard("topics"), "다른 메뉴를 다시 누른 것이 아니다")
        state.page = "home"
        self.assertIsNone(state.leave_guard("topics"), "글 검토 화면이 아니면 이 물음을 하지 않는다")

    def test_the_app_state_registers_both_hosts_and_leaving_the_posts_menu_empties_the_board(self):
        state = app_state.AppState(posts=post_fake.FakePostsProvider("empty"), assist=af.FakeAssistProvider())
        self.assertEqual(sorted(state.assist.hosts), ["draft", "post"])
        self.assertIs(state.assist.hosts["post"].posts, state.posts)
        self.assertIs(state.assist.hosts["draft"].drafts, state.drafts)
        self.assertIsInstance(state.assist.hosts["post"], av.PostHost)
        bench = PostBenchWithHandles()
        self.addCleanup(bench.runner.cancel_all)
        state = self.state_of(bench)
        state.assist_provider = bench.fake
        bench.to_applied()
        self.assertEqual(state.assist.active, "post")
        bench.type_in(title=bench.board.session.undo[0], body=bench.board.session.undo[1])          # 고친 곳이 없어야 떠날 수 있다
        self.assertTrue(state.nav("home"))
        self.assertIsNone(state.assist.active, "화면을 떠나면 보드는 붙은 호스트를 놓는다")
        self.assertIsNone(state.assist.session)
        self.assertEqual(state.assist.card_state, av.CARD_NONE)

    def test_leaving_with_unsaved_text_is_still_refused_and_the_board_keeps_its_session(self):
        bench = PostBenchWithHandles()
        self.addCleanup(bench.runner.cancel_all)
        state = self.state_of(bench)
        bench.to_applied()
        self.assertFalse(state.nav("home"), "저장하지 않은 글이 있으면 묻지 않고는 가지 않는다")
        self.assertEqual(state.assist.active, "post")
        self.assertIsNotNone(state.assist.session)
        self.assertTrue(state.nav("home", force=True))
        self.assertIsNone(state.assist.active)

    def test_pressing_the_posts_menu_again_is_refused_while_unsaved_and_then_empties_the_board_with_the_post(self):
        """같은 메뉴를 다시 누르면 열린 글이 닫히며 첫 화면(목록)으로 간다 — 저장하지 않은 글이 있으면 묻기 전엔 가지 않고, 가면 보드도 비워진다."""
        bench = PostBenchWithHandles()
        self.addCleanup(bench.runner.cancel_all)
        state = self.state_of(bench)
        bench.to_applied()
        self.assertFalse(state.to_root("posts"), "저장하지 않은 AI 반영이 있으면 묻지 않고는 첫 화면으로 가지 않는다")
        self.assertEqual((state.assist.active, bench.posts.open_id), ("post", bench.project_id))
        self.assertTrue(state.to_root("posts", force=True))
        self.assertIsNone(bench.posts.open_id, "열린 글이 닫혔다")
        self.assertEqual((state.assist.active, state.assist.session, state.assist.card_state), (None, None, av.CARD_NONE))


class PostKindTest(unittest.TestCase):
    """점검 종류가 바뀌면 점검표 카드는 낡음으로 보인다 — 플랫폼 칩을 바꾸면 잰 결과는 다른 기준의 것이다."""

    def test_switching_the_platform_marks_the_card_stale_and_a_recheck_measures_the_new_kind(self):
        bench = PostBenchWithHandles()
        self.addCleanup(bench.runner.cancel_all)
        self.assertEqual(bench.board.view()["card"]["state"], "ready")
        self.assertEqual(bench.fake.last("assess").spec["snapshot"]["kind"], "pages")
        calls = bench.fake.names()
        bench.posts.select_platform(posts.NAVER_A)
        card = bench.board.view()["card"]
        self.assertEqual((card["state"], card["stale"]), ("stale", T["assist_check_stale"]), "종류가 달라졌으니 낡음으로 보인다")
        self.assertEqual(bench.fake.names(), calls, "보이기만 바뀌고 아무것도 부르지 않는다")
        self.assertEqual(bench.board.recheck()["status"], "started")
        bench.settle()
        snap = bench.fake.last("assess").spec["snapshot"]
        self.assertEqual((snap["kind"], snap["blog"]), ("naver", posts.NAVER_A))
        self.assertEqual(bench.board.view()["card"]["state"], "ready", "새 종류로 다시 쟀다")
        bench.posts.select_platform(posts.NAVER_B)
        self.assertEqual(bench.board.view()["card"]["state"], "stale", "네이버 A → B 도 다른 블로그의 기준이다")
        bench.posts.select_platform(posts.NAVER_A)
        self.assertEqual(bench.board.view()["card"]["state"], "ready", "되돌아오면 잰 것과 같은 기준이다")

    def test_a_host_whose_kind_never_changes_is_not_made_stale(self):
        bench = DraftBench()
        self.addCleanup(bench.runner.cancel_all)
        self.assertEqual(bench.board.view()["card"]["state"], "ready")
        bench.drafts.title = "다른 제목"
        self.assertEqual(bench.board.view()["card"]["state"], "ready", "글이 바뀐 것은 `text_changed` 가 알린다 — 종류는 그대로다")


if __name__ == "__main__":
    unittest.main()
