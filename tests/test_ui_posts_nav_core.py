"""글 고치기(POSTEDIT)와 공통 이동 규칙(NAV)이 **만나는 곳**의 순수 층 시험(결정 D-1065·D-1069 ③, 이동 규칙 D-1050–D-1055 머리 위에서) — PySide6 없이 돈다(CI 와 같은 조건).
가짜 공급자의 메모리 값만 쓰고 파일·네트워크를 쓰지 않는다. 모든 시험을 스위치가 모두 꺼진 세계와 켜기 묶음 여섯이 켜진 세계에서 차례로 돌린다(이동 규칙의 `world()` 를 그대로 쓴다).

운영자 요구: 글을 고치는 중에 사이드바에서 어느 길로 나가든(다른 메뉴·같은 메뉴를 다시 누름·Esc·`이어서 보기`) 저장하지 않은 고침이 조용히 사라지면 안 된다. 이 시험이 못박는 것:
  1) **묻는 곳은 하나다** — 고친 곳이 저장되지 않았으면 다른 메뉴는 `leave_guard`, 같은 메뉴는 `root_guard` 가 같은 세 갈래 확인창(`저장` / `저장 안 하고 나가기` / `계속 고치기`, 처음 포커스 `저장`)을 돌려주고
     한 번의 누름에는 둘 중 하나만 답한다(두 번 묻지 않는다). 확인창에 `root` 표시는 없다(셸이 Seed·블로그 확인창과 가른다). 고친 곳이 없던 편집 모드(읽는 중·처음 그대로·고쳤다가 되돌림)는 묻지 않는다.
  2) **묻지 않고 가는 길은 없다** — `AppState.nav` 와 `to_root` 는 고친 곳이 있는데 `force` 가 아니면 가지 않고(False) 아무것도 바꾸지 않는다. `nav` 의 약속(옮겼나 — 같은 메뉴는 `force` 여도 False)은 그대로다.
  3) **나간 뒤**: `저장 안 하고 나가기`·저장한 뒤의 이동은 편집을 끝내고(칸의 글·편집 표시 모두 지움) 글은 **읽기 모양**으로 따로 둔다 — `이어서 보기` 는 늘 읽기 모양의 상세이고 편집·승인 상태를 되살리지 않는다.
     저장했으면 `이어서 보기` 는 새 판을 보이고 승인은 풀린 채다(옛 검토 결과 0). 같은 메뉴는 목록으로 가고 `이어서 보기` 줄을 두지 않는다. 고친 곳이 없던 편집 모드는 묻지 않고 함께 닫는다.
  4) `계속 고치기`·저장 실패는 움직이지 않는다 — 칸의 글과 실패 이유가 그대로고, 고친 곳이 있으니 다음 누름도 다시 묻는다.
  5) (소스) 이 길들의 접점이 코드에 실제로 있다 — CI 에는 Qt 가 없어 이 읽기가 셸 쪽의 유일한 방어선이다.
  6) **쓰기 세대 번호**(`posts.epoch` — NAV 의 `이어서 보기` 가 옛 검토 결과를 되돌릴지 정하는 번호)를 글 고치기의 저장이 지킨다(NAV D-1054 ⑩ — 본문을 바꾸는 쓰기는 시작과 끝에 올린다): 저장이 실제로 시작한 때 한 번(거절된 시작에는 오르지 않는다),
     끝나는 네 길(저장됨·저장 못 함·취소됨·예상 못 한 오류)마다 정확히 한 번 오르고 읽기에는 오르지 않으며, 저장이 도는 중과 '일감은 끝났지만 결과를 아직 못 받은 틈' 에도 `이어서 보기` 는 옛 검토 결과를 되돌리지 않고,
     저장한 뒤에도 그 전에 따로 둔 검토 결과가 돌아오지 않는다(`PostEditEpochTest`·`PostEditNavResumeGuardTest`, 소스 쪽은 `PostEditNavSourceTest`).
  7) **검토 결과가 도착하는 곳**(NAV 의 `navroot_review_away` 와 겹친다): 떠난 사이·다른 글의 고치는 카드가 떠 있는 동안 도착한 결과는 받지 않고 고치던 칸·고친 표시·승인에 닿지 않으며, 같은 글의 결과는 고치는 동안 승인을 열지 못하고 저장하면 사라진다(`PostEditNavArrivalTest`).
"""
import ast
import functools
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ui_nav_core import MENUS, OPEN_WORLD, SCREENS, at, finish, loaded_state, press_resume, review_now, start_review, world  # noqa: E402
from test_ui_nav_core import open_post as open_post_for_nav  # noqa: E402
from test_ui_posts_edit_core import LONG, RAW, SHORT, begin_edit, drive, hold_calls, reload_detail, review_pages, save  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import nav_root, post_fake, posts, text  # noqa: E402

UI_DIR = ROOT / "src" / "chanceblog_desktop" / "ui"
QT_DIR = UI_DIR / "qt"
T = text.T
OTHERS = [key for key in SCREENS if key != "posts"]      # 화면 열쇠 여덟 중 글 검토를 뺀 일곱(D-1186 메뉴 압축 뒤에도 화면 열쇠·이동 규칙은 그대로)
WORLDS = {"꺼진 세계": (), "켠 세계": OPEN_WORLD}
EDITED = "\n\n고친 줄이에요."


def both_worlds(test):
    """시험 하나를 스위치가 모두 꺼진 세계와 켠 세계(켜기 묶음 여섯)에서 차례로 돌린다 — 출하 값이 무엇이든 두 장면이 모두 시험된다."""
    @functools.wraps(test)
    def run(self):
        for name, switches in WORLDS.items():
            with self.subTest(world=name), world(*switches):
                test(self)
    return run


def in_both_worlds(*classes):
    for cls in classes:
        for name in [name for name in dir(cls) if name.startswith("test_")]:
            setattr(cls, name, both_worlds(getattr(cls, name)))
    return classes


def editing(dirty=True, body=SHORT, title="고칠 글", stage="", **provider_kwargs):
    """글 검토에서 글 하나를 열고 글 고치기를 시작한 화면 상태 → (상태, 글 번호). `dirty` 면 본문 끝에 한 줄 더 쳤다(저장은 안 했다).
    `stage`: `reviewed`(Pages 검토를 마친 글) · `approved`(승인까지 한 글) — 그 글을 고친다. 글은 이 시험의 가짜 공급자 하나뿐이다."""
    provider = post_fake.FakePostsProvider("empty", **provider_kwargs)
    project_id = provider.add_post(title, body)
    state = loaded_state(posts=provider)
    at(state, "posts")
    assert open_post_for_nav(state.posts, project_id) == "ok"
    if stage:
        review_pages(state.posts)
        if stage == "approved":
            assert state.posts.approve_dialog() is not None
            drive(state.posts, lambda **cb: state.posts.start_approve(**cb))
            assert state.posts.detail.platform(posts.PAGES).status == st.APPROVED
    kind, _source = begin_edit(state.posts)
    assert kind == "edit", kind
    if dirty:
        state.posts.edit_text_changed(state.posts.edit_title, state.posts.edit_body + EDITED)
    return state, project_id


def opened(body=LONG, title="고칠 글", **provider_kwargs):
    """글 검토에서 글 하나를 **열기만** 한 화면 상태(고치기는 시작하지 않았다) → (상태, 글 번호). `editing` 이 고치기 전에 거치는 자리와 같다."""
    provider = post_fake.FakePostsProvider("empty", **provider_kwargs)
    project_id = provider.add_post(title, body)
    state = loaded_state(posts=provider)
    at(state, "posts")
    assert open_post_for_nav(state.posts, project_id) == "ok"
    return state, project_id


def snapshot(state):
    """묻기·거절이 아무것도 바꾸지 않았는지 보려고 쥐는 값(`edit_ask` 는 '확인창을 보였다' 표시라 일부러 뺀다)."""
    posts_ = state.posts
    return (state.page, posts_.open_id, posts_.edit_mode, posts_.edit_title, posts_.edit_body, posts_.edit_original, posts_.platform, posts_.review, state.resume)


def note_of(state):
    """따로 둔 글의 내용 — (글 번호, 플랫폼, 검토 결과), 없으면 None. 이 시험이 지키는 것은 '편집·승인 상태가 없다' 이므로 NAV 가 따로 둔 글에 더하는 칸(쓰기 세대 `epoch` 같은 것)은 보지 않는다."""
    note = state.resume
    return None if note is None else (note.project_id, note.platform, note.review)


def parked_note(project_id, platform=posts.PAGES, review=None):
    """손으로 만든 '따로 둔 글' — 필수 칸만 채운다(NAV 가 칸을 더해도 기본값이 있으면 그대로 돈다)."""
    return nav_root.ResumePost(project_id, platform, review)


def resume_and_read(state):
    """`이어서 보기` 를 누르고 읽기가 끝나기를 기다려 상세를 받는다."""
    results = {}
    status, job = state.resume_open(on_done=lambda result, _payload: results.setdefault("ok", result))
    assert status == "started", status
    job.join(10)
    assert state.posts.apply_detail(results["ok"])


def edit_state_cleared(case, state):
    posts_ = state.posts
    case.assertEqual((posts_.edit_mode, posts_.edit_title, posts_.edit_body, posts_.edit_original, posts_.edit_id, posts_.edit_ask, posts_.edit_confirm, posts_.edit_message, posts_.edit_dirty),
                     ("", "", "", None, None, False, None, "", False), "편집 표시가 하나도 남지 않았다")
    case.assertIsNone(posts_.edit_view())
    case.assertIsNone(state.posts_view()["detail"]["editor"] if state.posts_view()["detail"] else None)


class PostEditNavAskTest(unittest.TestCase):
    """묻는 쪽 — 고친 곳이 저장되지 않았으면 나가려는 어느 누름에도 세 갈래 확인창이 먼저고, 한 번만 묻는다."""

    def check_dialog(self, dialog):
        self.assertIsNotNone(dialog)
        self.assertEqual([item["key"] for item in dialog["choices"]], ["save", "discard", "stay"])
        self.assertEqual([item["text"] for item in dialog["choices"]], [T["post_edit_choice_save"], T["post_edit_choice_leave"], T["post_edit_choice_stay"]])
        self.assertEqual([item["kind"] for item in dialog["choices"]], ["primary", "danger", "secondary"])
        self.assertEqual((dialog["first"], dialog["after"], dialog["posts_edit"], dialog["title"]), ("save", "leave", True, T["post_edit_leave_title"]))
        self.assertNotIn("root", dialog, "`root` 표시가 있으면 셸이 Seed·블로그 확인창으로 보낸다 — 글 고치기의 확인창은 `posts_edit` 로만 가른다")

    def test_every_other_menu_is_asked_by_leave_guard_with_the_three_way_dialog_and_nothing_moves(self):
        for key in OTHERS:
            with self.subTest(menu=key):
                state, _project_id = editing()
                before = snapshot(state)
                dialog = state.leave_guard(key)
                self.check_dialog(dialog)
                self.assertIsNone(state.root_guard(key), "다른 메뉴는 같은 메뉴 질문(`root_guard`)의 몫이 아니다 — 한 번만 묻는다")
                self.assertFalse(state.nav(key), "묻지 않고 부르는 길이 있어도 고친 글은 사라지지 않는다")
                self.assertEqual(snapshot(state), before)
                self.assertTrue(state.posts.edit_dirty)

    def test_the_same_menu_is_asked_by_root_guard_with_the_very_same_dialog_and_goes_nowhere_without_force(self):
        state, _project_id = editing()
        before = snapshot(state)
        self.assertIsNone(state.leave_guard("posts"), "같은 메뉴는 다른 메뉴로 가는 질문(`leave_guard`)의 몫이 아니다")
        dialog = state.root_guard("posts")
        self.check_dialog(dialog)
        self.assertEqual(dialog, state.posts.edit_leave_dialog("leave"), "다른 메뉴로 가는 질문과 같은 확인창이다")
        self.assertEqual(dialog, nav_root.root_dialog(state, "posts"))
        self.assertFalse(state.to_root("posts"), "확인 없이는 첫 화면으로 가지 않는다")
        self.assertFalse(state.nav("posts"), "같은 메뉴는 옮기는 일이 아니다 — `nav` 의 약속(옮겼나)은 그대로")
        self.assertFalse(state.nav("posts", force=True), "`force` 여도 같은 메뉴는 `nav` 가 옮기지 않는다 — 첫 화면으로 가는 길은 `to_root` 하나")
        self.assertEqual(snapshot(state), before)

    def test_exactly_one_of_the_two_questions_applies_to_any_press(self):
        state, _project_id = editing()
        for key in SCREENS:
            with self.subTest(menu=key):
                answers = [state.leave_guard(key), state.root_guard(key)]
                self.assertEqual([item is not None for item in answers], [key != "posts", key == "posts"])
        for key in ("nope", "", None, 5):
            with self.subTest(unknown=repr(key)):
                self.assertEqual((state.leave_guard(key), state.root_guard(key)), (None, None), "없는 메뉴는 묻지 않는다")

    def test_the_same_menu_question_belongs_to_the_menu_being_looked_at_and_to_no_other(self):
        state, _project_id = editing()
        state.page = "home"                                                    # 일부러 만든 이상한 상태 — 고친 글은 글 검토 컨트롤러에 그대로인데 보는 메뉴만 다르다
        self.assertEqual((state.nav_kind("posts"), state.root_guard("posts"), state.to_root("posts"), state.leave_guard("posts")), ("move", None, False, None),
                         "글 검토는 지금 보는 메뉴가 아니다 — 같은 메뉴 질문도 첫 화면으로 가는 길도 답하지 않는다")

    def test_the_two_questions_agree_with_the_surface_check_the_first_screen_uses(self):
        state, _project_id = editing()
        self.assertTrue(nav_root.surface_unsaved(state, "posts"))
        self.assertFalse(nav_root.surface_unsaved(state, "drafts") or nav_root.surface_unsaved(state, "seed") or nav_root.surface_unsaved(state, "blogs"), "다른 화면의 입력은 글 고치기와 상관없다")
        state.posts.edit_text_changed(state.posts.edit_original[0], state.posts.edit_original[1])
        self.assertFalse(nav_root.surface_unsaved(state, "posts"), "고쳤다가 처음 그대로로 되돌리면 버릴 것이 없다")
        self.assertIsNone(state.root_guard("posts"))

    def test_nothing_is_asked_when_nothing_would_be_lost(self):
        def reading():
            state, project_id = editing(dirty=False)
            state.posts.edit_reset()
            results = {}
            status, job = state.posts.start_edit("body_start", on_done=lambda result, _payload: results.setdefault("ok", result))
            assert status == "started"
            job.join(10)
            assert state.posts.edit_mode == "reading"
            return state

        def reverted():
            state, _project_id = editing()
            state.posts.edit_text_changed(*state.posts.edit_original)
            return state

        def not_editing():
            state, _project_id = editing(dirty=False)
            state.posts.edit_reset()
            return state

        cases = {"처음 그대로": lambda: editing(dirty=False)[0], "원고를 읽는 중": reading, "고쳤다가 되돌림": reverted, "고치기를 시작하지 않은 글": not_editing}
        for label, build in cases.items():
            with self.subTest(case=label):
                state = build()
                for key in SCREENS:
                    self.assertEqual((state.leave_guard(key), state.root_guard(key)), (None, None), (label, key))
                self.assertFalse(state.posts.edit_ask)

    def test_asking_marks_the_edit_as_asked_and_stay_takes_the_mark_back_and_keeps_every_character(self):
        state, _project_id = editing()
        before = snapshot(state)
        state.leave_guard("home")
        self.assertTrue(state.posts.edit_ask)
        state.posts.discard_edit_leave()                                              # `계속 고치기`
        self.assertFalse(state.posts.edit_ask)
        self.assertEqual(snapshot(state), before)
        self.assertTrue(state.root_guard("posts") is not None, "한 번 `계속 고치기` 를 골랐어도 고친 곳이 있으니 다음 누름은 다시 묻는다")

    def test_the_dialog_names_what_saving_would_reset_in_the_same_words_for_both_questions(self):
        state, _project_id = editing(body=LONG, stage="approved")
        state.posts.edit_text_changed(state.posts.edit_title, state.posts.edit_body + EDITED)
        other = state.leave_guard("home")
        same = state.root_guard("posts")
        self.assertEqual(other, same)
        self.assertIn("GitHub Pages · 승인됨", other["body"])
        self.assertIn(T["post_edit_leave_body"], other["body"])

    def test_a_save_in_flight_keeps_the_move_refused(self):
        state, _project_id = editing()
        release, _held = hold_calls(state.posts.provider, "edit_post")                                  # 저장이 도는 동안을 신호로 붙잡는다(시간이 아니라 신호 — PC 부하와 상관없다)
        self.addCleanup(release.set)
        status, job = state.posts.start_edit_save(state.posts.edit_title, state.posts.edit_body)
        self.assertEqual(status, "started")
        self.assertTrue(state.posts.pending_edit())
        self.assertFalse(state.nav("home"), "쓰는 중인 고침은 아직 고친 곳이 있는 글이다")
        self.assertFalse(state.to_root("posts"))
        self.assertEqual(state.page, "posts")
        release.set()
        job.join(10)


class PostEditNavMoveTest(unittest.TestCase):
    """묻고 난 뒤의 움직임 — 가는 길(저장 안 하고 나가기·저장한 뒤)·가지 않는 길(계속 고치기·저장 실패)·묻지 않는 길(고친 곳 없음)."""

    def test_discarding_and_going_to_another_menu_parks_the_post_in_read_form(self):
        for key in OTHERS:
            with self.subTest(menu=key):
                state, project_id = editing()
                platform = state.posts.platform
                self.assertIsNotNone(state.leave_guard(key))
                state.posts.edit_discard()                                            # `저장 안 하고 나가기` — 셸이 먼저 하는 일
                self.assertTrue(state.nav(key, force=True), "셸이 이어서 하는 이동(`go(key, force=True)`)")
                self.assertEqual((state.page, state.posts.open_id, state.posts.detail_state, state.posts.review), (key, None, "none", None))
                edit_state_cleared(self, state)
                self.assertEqual(note_of(state), (project_id, platform, None), "따로 두는 글에는 편집·승인 상태가 없다")
                stored = state.posts.provider.projects[project_id]
                self.assertEqual((stored.source_content, stored.revision), (SHORT, 1), "버린 고침은 어디에도 쓰이지 않았다")
                at(state, "posts")
                self.assertEqual(state.posts_view()["mode"], "list", "돌아오면 목록부터")
                self.assertEqual(state.resume_view()["id"], project_id)
                resume_and_read(state)
                self.assertEqual((state.posts.open_id, state.posts.edit_mode, state.posts.edit_dirty, state.posts.approve_asked, state.resume), (project_id, "", False, None, None))
                view = state.posts_view()
                self.assertEqual(view["mode"], "detail")
                self.assertIsNone(view["detail"]["editor"], "읽기 모양이다 — 편집 카드가 되살아나지 않는다")
                self.assertTrue(view["detail"]["edit_row"]["edit"]["visible"], "고치려면 `글 고치기` 를 다시 누른다")
                self.assertEqual(state.posts.detail.revision, 1)

    def test_force_closes_the_edit_by_itself_because_the_caller_has_already_asked(self):
        for key in OTHERS:
            with self.subTest(menu=key):
                state, project_id = editing()
                self.assertTrue(state.nav(key, force=True))
                edit_state_cleared(self, state)
                self.assertEqual(state.resume.project_id, project_id)
                self.assertIsNone(state.resume.review)
        state, project_id = editing()
        note = nav_root.park_post(state)
        self.assertEqual((note.project_id, note.platform, note.review), (project_id, posts.PAGES, None))
        self.assertEqual((state.posts.open_id, state.posts.edit_mode), (None, ""), "`park_post` 는 묻지 않는다 — 부른 쪽이 먼저 물었다")

    def test_discarding_the_same_menu_goes_to_the_list_and_leaves_no_resume_line(self):
        state, project_id = editing()
        state.resume = parked_note("옛글")            # 전에 떠났다 돌아와 목록에서 다른 글을 직접 연 경우 — 따로 둔 글이 남아 있다
        self.assertIsNotNone(state.root_guard("posts"))
        state.posts.edit_discard()
        self.assertTrue(state.to_root("posts", force=True))
        edit_state_cleared(self, state)
        self.assertEqual((state.page, state.posts.open_id, state.resume), ("posts", None, None), "상세에서 일부러 목록으로 왔다 — 옛 따로 둔 글도 버린다")
        self.assertIsNone(state.resume_view(), "일부러 목록으로 왔다 — 방금 그 글을 이어서 보라는 줄을 또 두지 않는다")
        self.assertEqual(state.posts_view()["mode"], "list")
        self.assertEqual(state.posts.provider.projects[project_id].source_content, SHORT)

    def test_the_first_screen_closes_the_edit_by_itself_when_the_caller_has_already_asked(self):
        state, _project_id = editing()
        self.assertTrue(state.to_root("posts", force=True))
        edit_state_cleared(self, state)
        self.assertEqual((state.posts.open_id, state.resume), (None, None))
        state, _project_id = editing()
        self.assertTrue(nav_root.reset_to_root(state, "posts"), "첫 화면 규칙은 묻지 않는다 — 입력을 지키는 질문은 `AppState.to_root` 가 먼저 본다")
        edit_state_cleared(self, state)

    def test_a_clean_edit_mode_is_closed_and_parked_without_asking(self):
        def clean():
            return editing(dirty=False)

        def reverted():
            state, project_id = editing()
            state.posts.edit_text_changed(*state.posts.edit_original)
            return state, project_id

        for label, build in {"처음 그대로": clean, "고쳤다가 되돌림": reverted}.items():
            with self.subTest(case=label, route="다른 메뉴"):
                state, project_id = build()
                self.assertTrue(state.nav("home"), "묻지 않고 간다")
                edit_state_cleared(self, state)
                self.assertEqual(note_of(state), (project_id, posts.PAGES, None))
                at(state, "posts")
                resume_and_read(state)
                self.assertEqual((state.posts.edit_mode, state.posts_view()["mode"]), ("", "detail"))
            with self.subTest(case=label, route="같은 메뉴"):
                state, _project_id = build()
                self.assertTrue(state.to_root("posts"), "묻지 않고 목록으로 간다")
                edit_state_cleared(self, state)
                self.assertEqual((state.posts.open_id, state.resume), (None, None))

    def test_leaving_while_the_source_is_still_being_read_ends_the_reading_and_a_late_result_is_ignored(self):
        for route in ("다른 메뉴", "같은 메뉴"):
            with self.subTest(route=route):
                state, project_id = editing(dirty=False)
                state.posts.edit_reset()
                results = {}
                status, job = state.posts.start_edit("body_start", on_done=lambda result, _payload: results.setdefault("ok", result))
                self.assertEqual(status, "started")
                job.join(10)
                self.assertEqual(state.posts.edit_mode, "reading")
                self.assertIsNone(state.leave_guard("home"))
                self.assertIsNone(state.root_guard("posts"))
                self.assertTrue(state.nav("home") if route == "다른 메뉴" else state.to_root("posts"))
                self.assertEqual(state.posts.edit_mode, "")
                self.assertEqual(state.posts.apply_source(results["ok"]), ("ignored", None), "늦게 온 원고는 받지 않는다 — 편집 모드가 다시 살아나지 않는다")
                self.assertEqual(state.posts.edit_mode, "")

    def test_after_a_save_the_move_asks_nothing_and_the_resume_line_shows_the_new_revision_with_the_approval_released(self):
        state, project_id = editing(body=LONG, stage="approved", dirty=False)
        state.posts.edit_text_changed(state.posts.edit_title, LONG + EDITED)
        self.assertIsNotNone(state.leave_guard("home"))
        generation = state.posts.epoch
        status, end, todo = save(state.posts, state.posts.edit_title, LONG + EDITED)             # 확인창의 `저장`(되돌아갈 플랫폼은 확인창 글에 이미 적혀 있었다)
        self.assertEqual((status, end, todo), ("started", "ok", {"reload_list": True}))
        self.assertGreater(state.posts.epoch, generation, "저장이 끝나면 쓰기 세대가 오른다 — 따로 둔 글이 세대를 함께 담는 규칙(NAV)에서 저장 전에 떠난 글의 옛 검토 결과는 되살아나지 않는다")
        self.assertEqual((state.posts.edit_mode, state.posts.review, state.posts.approve_asked), ("", None, None))
        self.assertIsNone(state.leave_guard("home"), "저장했으면 더 묻지 않는다")
        self.assertTrue(state.nav("home"), "저장이 끝난 뒤의 이동은 묻지 않고 간다")
        self.assertEqual(note_of(state), (project_id, posts.PAGES, None), "옛 검토 결과는 따로 두지 않는다")
        at(state, "posts")
        resume_and_read(state)
        detail = state.posts.detail
        self.assertEqual((detail.revision, detail.platform(posts.PAGES).status), (2, st.DRAFT_GENERATED), "새 판이고 승인은 풀렸다")
        self.assertEqual((state.posts.review, state.posts.approve_asked, state.posts.edit_mode), (None, None, ""))
        self.assertEqual(state.posts.approval(), (False, "post_approve_why_none"))
        self.assertIsNone(state.posts.approve_dialog())
        self.assertEqual(state.posts.start_approve()[0], "refused", "승인을 우회하는 길이 없다")
        review_pages(state.posts)
        self.assertTrue(state.posts.approval()[0], "다시 검토하면 승인할 수 있다")

    def test_after_a_save_the_same_menu_goes_to_the_list_without_asking(self):
        state, project_id = editing(body=LONG, stage="reviewed", dirty=False)
        state.posts.edit_text_changed(state.posts.edit_title, LONG + EDITED)
        self.assertIsNotNone(state.root_guard("posts"))
        save(state.posts, state.posts.edit_title, LONG + EDITED)
        self.assertIsNone(state.root_guard("posts"))
        self.assertTrue(state.to_root("posts"))
        self.assertEqual((state.posts.open_id, state.resume, state.posts.provider.projects[project_id].revision), (None, None, 2))

    def test_a_discarded_edit_of_a_reviewed_post_parks_the_same_revisions_result_not_an_invented_one(self):
        """고치기를 시작하기 전의 검토 결과는 같은 판의 결과다 — 버렸으니 글은 그대로이고, `이어서 보기` 가 그 결과를 되돌려도 판이 다르면 화면이 쓰지 않는다(`_result_view`)."""
        state, project_id = editing(body=LONG, stage="reviewed")
        review = state.posts.review
        self.assertIsNotNone(review)
        state.posts.edit_discard()
        self.assertTrue(state.nav("home", force=True))
        self.assertEqual(note_of(state), (project_id, posts.PAGES, review))
        at(state, "posts")
        resume_and_read(state)
        self.assertEqual((state.posts.review, state.posts.detail.revision, review.revision), (review, 1, 1))
        self.assertEqual(state.posts.approve_asked, None, "승인 확인 표시는 따로 두지 않는다")
        self.assertEqual(state.posts.edit_mode, "")

    def test_stay_keeps_everything_through_every_refused_exit(self):
        state, project_id = editing()
        before = snapshot(state)
        for key in OTHERS:
            self.assertFalse(state.nav(key))
        self.assertFalse(state.to_root("posts"))
        self.assertFalse(state.nav("posts"))
        self.assertIsNone(state.posts.close_post(), "어느 길로 불러도 고친 글은 사라지지 않는다")
        self.assertEqual(snapshot(state), before)
        self.assertTrue(state.posts.edit_ask)
        self.assertEqual(state.posts_view()["notice"], {"level": "warning", "text": T["post_edit_unsaved_notice"]})
        state.posts.discard_edit_leave()
        self.assertEqual(snapshot(state), before)
        self.assertEqual(state.posts.provider.projects[project_id].source_content, SHORT)

    def test_a_failed_save_leaves_the_edit_and_the_reason_and_the_next_press_asks_again(self):
        failure = posts.PostFailure(T["post_fail_locked"], code="STORE_LOCKED", kind="locked")
        state, project_id = editing(dirty=False, fail={"edit_post": failure})
        state.posts.edit_text_changed(state.posts.edit_title, state.posts.edit_body + EDITED)
        before = snapshot(state)
        self.assertIsNotNone(state.leave_guard("home"))
        status, end, todo = save(state.posts, state.posts.edit_title, state.posts.edit_body)    # 확인창의 `저장` 이 시작한 저장이 실패한다
        self.assertEqual((status, end, todo), ("started", "failed", {}))
        self.assertEqual((state.page, state.posts.edit_mode, state.posts.edit_message), ("posts", "editing", T["post_fail_locked"]), "움직이지 않고 이유가 카드 안에 남는다")
        self.assertEqual(snapshot(state), before)
        self.assertFalse(state.nav("home"))
        self.assertIsNotNone(state.leave_guard("home"), "고친 곳이 있으니 다음 누름도 묻는다")
        self.assertIsNotNone(state.root_guard("posts"))
        state.posts.provider.fail.pop("edit_post")
        status, end, _todo = save(state.posts, state.posts.edit_title, state.posts.edit_body)
        self.assertEqual((status, end), ("started", "ok"))
        self.assertIsNone(state.leave_guard("home"))
        self.assertTrue(state.nav("home"))

    def test_every_finished_save_raises_the_write_generation_whether_it_worked_or_not(self):
        """쓰기 세대(`posts.epoch`)는 모든 쓰기 끝남에 오른다 — NAV 의 `이어서 보기` 는 따로 둘 때와 같은 세대일 때만 옛 검토 결과를 되돌린다. 글 고치기 저장도 같은 말이어야 한다(성공·실패 모두).
        저장은 시작에서도 한 번 오르므로(NAV D-1054 ⑩ — 시작의 한 번은 `PostEditEpochTest` 의 새 시험이 따로 본다) 저장 하나가 시작부터 끝까지 지나면 둘 오른다."""
        failure = posts.PostFailure(T["post_fail_locked"], code="STORE_LOCKED", kind="locked")
        state, _project_id = editing(dirty=False, fail={"edit_post": failure})
        state.posts.edit_text_changed(state.posts.edit_title, state.posts.edit_body + EDITED)
        generation = state.posts.epoch
        self.assertEqual(save(state.posts)[1], "failed")
        self.assertEqual(state.posts.epoch, generation + 2, "실패해도 쓰기가 끝났다 — 시작에서 한 번, 끝에서 한 번")
        state.posts.provider.fail.pop("edit_post")
        self.assertEqual(save(state.posts)[1], "ok")
        self.assertEqual(state.posts.epoch, generation + 4, "성공한 저장도 시작과 끝에서 한 번씩 오른다")

    def test_a_stale_save_keeps_the_edit_and_asks_to_read_again_and_still_does_not_move(self):
        failure = posts.PostFailure(T["post_fail_edit_stale"], code="STALE", kind="stale")
        state, _project_id = editing(dirty=False, fail={"edit_post": failure})
        state.posts.edit_text_changed(state.posts.edit_title, state.posts.edit_body + EDITED)
        status, end, todo = save(state.posts, state.posts.edit_title, state.posts.edit_body)
        self.assertEqual((end, todo), ("failed", {"reload": True}))
        self.assertEqual((state.posts.edit_mode, state.posts.edit_dirty), ("editing", True))
        self.assertFalse(state.nav("home"))

    def test_nav_keeps_its_true_or_false_promise(self):
        state, _project_id = editing(dirty=False)
        self.assertEqual([state.nav(key) for key in ("posts", "nope", "")], [False, False, False], "같은 메뉴·없는 메뉴는 False")
        self.assertTrue(state.nav("history"), "고친 곳이 없으면 옮긴다")
        self.assertFalse(state.nav("history"), "같은 메뉴는 늘 False")
        state, _project_id = editing()
        self.assertFalse(state.nav("history"))
        self.assertTrue(state.nav("history", force=True))
        self.assertEqual((state.page, state.posts.edit_mode), ("history", ""))

    def test_other_menus_never_park_or_ask_anything_without_an_open_post(self):
        state, _project_id = editing(dirty=False)
        state.posts.close_post()
        for key in OTHERS:
            at(state, key)
            self.assertIsNone(state.resume)
        at(state, "posts")
        self.assertEqual((state.leave_guard("home"), state.root_guard("posts")), (None, None))

    def test_the_busy_rule_of_the_first_screen_belongs_to_the_drafts_and_a_running_save_is_held_by_the_unsaved_rule(self):
        """NAV 의 '만드는 중이면 같은 메뉴를 다시 눌러도 첫 화면으로 가지 않는다'(`surface_busy`)는 초안 작성의 것이다 — 글 고치기에서는 저장이 도는 중에도 막는 것은 '고친 곳이 있다'(`surface_unsaved`)와 셸의 첫 줄이고,
        저장이 끝난 뒤의 이동은 이 규칙에 걸리지 않는다."""
        state, _project_id = editing()
        self.assertEqual((nav_root.surface_busy(state, "posts"), nav_root.surface_unsaved(state, "posts")), (False, True))
        release, started = hold_calls(state.posts.provider, "edit_post")
        status, job = state.posts.start_edit_save(state.posts.edit_title, state.posts.edit_body)
        self.addCleanup(lambda: (release.set(), job.join(10)))
        self.assertEqual(status, "started")
        self.assertTrue(started.wait(10))
        self.assertEqual((nav_root.surface_busy(state, "posts"), nav_root.surface_unsaved(state, "posts")), (False, True), "쓰는 중에도 막는 쪽은 '고친 곳' 이다 — 쓰는 도중의 글은 아직 고친 곳이 있는 글이다")
        self.assertFalse(state.to_root("posts"))
        self.assertEqual(state.posts.edit_mode, "editing")
        state, _project_id = editing()
        self.assertEqual(save(state.posts)[1], "ok")
        self.assertEqual((nav_root.surface_busy(state, "posts"), nav_root.surface_unsaved(state, "posts")), (False, False))
        self.assertTrue(state.to_root("posts"), "저장이 끝났으면 묻지도 막지도 않는다")


class PostEditNavResumeGuardTest(unittest.TestCase):
    """`이어서 보기` 는 목록 위에서만 눌린다 — 그래도 규칙으로 막는다: 고치는 글이 있는데 다른 글을 열어 그 글을 떠나는 길은 없다."""

    def test_resuming_while_a_post_is_being_edited_does_nothing_and_keeps_the_parked_post(self):
        state, _project_id = editing()
        other = state.posts.provider.add_post("다른 글", SHORT)
        state.posts.apply_loaded(state.posts.provider.load_posts(lambda *a: None, lambda: False))
        state.resume = parked_note(other)
        before = snapshot(state)
        self.assertEqual(state.resume_open(), ("busy", None))
        self.assertEqual(snapshot(state), before, "고치던 글도 따로 둔 글도 그대로다")
        self.assertIsNone(state.resume_view(), "열린 글이 있으면 목록 위 줄이 아니다")

    def test_resuming_while_reading_the_source_does_nothing_either(self):
        state, _project_id = editing(dirty=False)
        state.posts.edit_reset()
        state.posts.start_edit("body_start")[1].join(10)
        self.assertEqual(state.posts.edit_mode, "reading")
        state.resume = parked_note("없는글")
        self.assertEqual(state.resume_open(), ("busy", None))
        self.assertIsNotNone(state.resume)

    def test_resuming_without_any_edit_works_as_before(self):
        state, project_id = editing(dirty=False)
        self.assertTrue(state.nav("home"))
        at(state, "posts")
        resume_and_read(state)
        self.assertEqual((state.posts.open_id, state.posts.edit_mode), (project_id, ""))

    # ---- 저장이 도는 중·일감은 끝났지만 결과를 아직 못 받은 틈에 누른 `이어서 보기`(NAV D-1054 ⑩ — 글 고치기 저장도 본문을 바꾸는 쓰기다) ----------------------------------------------
    def parked_review_and_started_edit(self, rereview=False, **provider_kwargs):
        """검토를 마친 글을 떠났다가(검토 결과가 함께 따로 놓였다) 줄을 누르지 않고 목록 줄로 그 글을 열어 고치기를 시작한 상태 → (상태, 글 번호, 따로 둔 글). 저장 확인창은 본 것으로 친다(검토한 글은 되돌아갈 플랫폼을 적은 확인창이 먼저다).
        따로 둔 글의 번호는 그때까지 쓰기가 끝난 값이고, 그 뒤 저장이 시작하기 전까지 쓰기는 없다 — 저장의 시작이 번호를 올리지 않으면 도는 동안 번호가 같아진다. `rereview` 면 줄 없이 연 글을 새로 검토해 컨트롤러가 쥔 검토(R2)가 따로 둔 검토(R1)와 다르게 둔다(그 번호는 따로 둔 번호보다 한 번 더 올라 있다)."""
        state, project_id = opened(**provider_kwargs)
        review_pages(state.posts)
        old_review = state.posts.review
        self.assertIsNotNone(old_review)
        self.assertTrue(state.nav("home"))
        old = state.resume
        self.assertEqual((old.project_id, old.review), (project_id, old_review), "떠날 때 검토 결과를 함께 따로 두었다")
        at(state, "posts")
        self.assertEqual(open_post_for_nav(state.posts, project_id), "ok")
        if rereview:
            review_pages(state.posts)
            self.assertIsNotNone(state.posts.review)
            self.assertIsNot(state.posts.review, old_review)
        self.assertEqual(begin_edit(state.posts)[0], "edit")
        state.posts.edit_text_changed(state.posts.edit_title, state.posts.edit_body + EDITED)
        state.posts.edit_save_dialog()
        return state, project_id, old

    def start_held_save(self, state):
        """저장을 시작하고 서비스를 부르는 곳에서 붙잡는다(신호) → (붙잡은 것을 푸는 신호, 작업, 끝난 결과·실패가 쌓이는 칸)."""
        release, started = hold_calls(state.posts.provider, "edit_post")
        results = {}
        status, job = state.posts.start_edit_save(state.posts.edit_title, state.posts.edit_body, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        self.addCleanup(lambda: (release.set(), job.join(10)))
        self.assertTrue(started.wait(10), "저장이 서비스를 부르는 곳까지 갔다")
        return release, job, results

    def resume_is_refused_and_changes_nothing(self, state, old):
        before = snapshot(state)
        self.assertEqual(state.resume_open(), ("busy", None))
        self.assertEqual(snapshot(state), before, "고치던 글도 칸의 글도 따로 둔 글도 검토 결과도 그대로다")
        self.assertIs(state.resume, old)

    def after_the_save_the_old_review_cannot_open_an_approval(self, state, project_id, old):
        """저장이 성공으로 끝난 뒤 — 따로 둔 줄이 어떻게든 남아 눌려도(일부러 열고 닫으면 줄은 거둬지므로 직접 되돌려 놓는다 — NAV 의 `ResumeStaleTest` 와 같은 방법) 옛 결과는 돌아오지 않고 승인을 열 길이 없다."""
        posts_ = state.posts
        self.assertEqual((posts_.review, posts_.edit_mode, posts_.detail.revision), (None, "", 2), "저장이 검토를 풀었다")
        posts_.close_post()
        state.resume = old
        self.assertEqual(press_resume(state), "started")
        self.assertEqual((posts_.open_id, posts_.review, posts_.notice), (project_id, None, ("info", T["navroot_resume_changed"])), "옛 판의 결과는 되돌아오지 않고 왜 없는지 한 줄로 말한다")
        self.assertEqual(posts_.approval(), (False, "post_approve_why_none"))
        self.assertIsNone(posts_.approve_dialog())
        self.assertEqual(posts_.start_approve()[0], "refused", "승인을 우회하는 길이 없다")
        self.assertNotEqual(posts_.provider.projects[project_id].variants[posts.PAGES].status, st.APPROVED)

    def test_pressing_resume_while_the_edit_is_being_saved_does_nothing_and_the_old_review_cannot_open_an_approval_afterwards(self):
        """저장이 도는 중(일꾼이 서비스를 부르는 곳에서 붙잡혀 있다) — 검토를 마친 글을 떠나며 따로 둔 결과(옛 판의 것)가 있는 채 그 글을 줄 없이 열어 고쳐 저장하는 사이 `이어서 보기` 를 누른다.
        NAV 원칙(D-1054 ⑩): 본문을 바꾸는 쓰기는 시작에서 번호를 올려 따로 둔 결과가 도는 동안에도 낡다. 겹으로 `edit_mode` 가 `이어서 보기` 를 막는다(고치는 글을 두고 다른 글을 여는 길이 없다) — 둘 다 닫혀 있어
        `AppState.post_rewrite_running` 에 이어 줄 것이 없다(저장의 결과는 같은 컨트롤러로 들어와 `apply_write_ok` 가 검토를 비운다)."""
        state, project_id, old = self.parked_review_and_started_edit()
        release, job, results = self.start_held_save(state)
        self.assertTrue(state.posts.busy)
        self.assertNotEqual(state.posts.epoch, old.epoch, "시작에서 번호가 올랐다 — 막이 없어도 옛 결과는 돌아오지 못한다")
        self.resume_is_refused_and_changes_nothing(state, old)
        release.set()
        self.assertTrue(job.join(10))
        state.posts.apply_write_ok(results["ok"])
        self.after_the_save_the_old_review_cannot_open_an_approval(state, project_id, old)

    def test_pressing_resume_after_the_save_job_ended_but_before_its_result_was_put_in_does_nothing_either(self):
        """틈 — 일감은 끝나 일꾼이 쉬고(`busy` 거짓) 결과는 아직 컨트롤러에 닿지 않았다(`jobs.Job._finish` 는 콜백보다 먼저 '안 도는 중' 이 되고 결과를 넣는 일은 화면 스레드의 슬롯이라 그 뒤다). 같은 순서로 본다."""
        state, project_id, old = self.parked_review_and_started_edit()
        release, job, results = self.start_held_save(state)
        release.set()
        self.assertTrue(job.join(10))
        self.assertEqual((state.posts.busy, (state.posts.pending or {}).get("kind"), state.posts.edit_mode), (False, "edit", "editing"), "틈: 일꾼은 쉬고 결과는 아직 컨트롤러에 닿지 않았다")
        self.assertNotEqual(state.posts.epoch, old.epoch, "시작에서 올랐다")
        self.resume_is_refused_and_changes_nothing(state, old)
        state.posts.apply_write_ok(results["ok"])
        self.after_the_save_the_old_review_cannot_open_an_approval(state, project_id, old)

    def test_a_save_that_ended_without_changing_the_post_keeps_the_review_the_controller_holds_and_the_parked_one_stays_out(self):
        """저장이 못 되거나(실패)·취소되거나·예상 못 한 오류로 끝나면 글은 바뀌지 않았다 — 컨트롤러가 쥔 검토 결과는 그대로 믿을 수 있다(NAV 분류표: 글 내용을 바꾸지 않은 쓰기 뒤의 검토는 해가 없다). 따로 둔 결과는
        번호가 시작에서 올랐으니(실패해도 쓰기는 끝났다 — NAV D-1054 ②) 돌아오지 않는다(승인하려면 다시 검토 — 과잉이지만 해 없는 쪽)."""
        for ending in ("failed", "cancelled", "unexpected"):
            with self.subTest(ending=ending):
                failure = posts.PostFailure(T["post_fail_locked"], code="STORE_LOCKED", kind="locked")
                state, project_id, old = self.parked_review_and_started_edit(rereview=True, **({"fail": {"edit_post": failure}} if ending == "failed" else {}))
                review, before = state.posts.review, state.posts.epoch
                self.assertIsNotNone(review)
                release, job, results = self.start_held_save(state)
                self.resume_is_refused_and_changes_nothing(state, old)
                if ending == "failed":
                    release.set()
                    self.assertTrue(job.join(10))
                    state.posts.apply_write_failed(results["failed"])
                elif ending == "cancelled":
                    job.cancel()
                    self.assertTrue(job.join(10))
                    state.posts.apply_write_failed(None)
                else:
                    state.posts.apply_write_unexpected(RuntimeError("예상 못 한 오류"))
                    job.cancel()                                                               # 도는 일을 멈춰 글이 정말로 저장되지 않게 한다
                    self.assertTrue(job.join(10))
                posts_ = state.posts
                self.assertEqual((posts_.edit_mode, posts_.edit_dirty, posts_.detail.revision), ("editing", True, 1), "글은 바뀌지 않았고 고치던 칸의 글은 그대로다")
                self.assertIs(posts_.review, review, "글이 바뀌지 않았으니 컨트롤러가 쥔 검토 결과는 그대로다")
                self.assertEqual(posts_.epoch, before + 2, "시작에서 한 번, 끝에서 한 번")
                posts_.edit_discard()
                self.assertEqual((posts_.approval()[0], posts_.edit_mode), (True, ""), "고침을 버리고 읽기 모양으로 돌아오면 같은 검토 결과로 승인 길이 그대로 열려 있다")
                posts_.close_post()
                state.resume = old
                self.assertEqual(press_resume(state), "started")
                self.assertEqual((posts_.review, posts_.notice), (None, ("info", T["navroot_resume_changed"])), "따로 둔 결과는 번호가 달라 돌아오지 않는다")


class RefusingRunner:
    """아무것도 돌지 않는데 `start` 는 늘 거절하는 작업 실행기 — `busy` 비교는 통과했는데 실행기가 거절하는 틈(`PostsController._start` 의 `busy`)을 시험이 만든다."""

    def running(self, key=None):
        return False

    def start(self, key, work, **callbacks):
        return None


class PostEditEpochTest(unittest.TestCase):
    """쓰기 세대 번호(`posts.epoch`)를 글 고치기의 저장이 지킨다 — NAV 의 `이어서 보기` 는 따로 둘 때와 **같은 세대일 때만** 받아 둔 검토 결과를 되돌리므로, 새로 더하는 쓰기는 끝날 때 이 번호를 올려야 한다(안 올리면 옛 판의 결과로 승인이 열린다).
    저장이 끝나는 길은 넷이고(저장됨·저장 못 함·취소됨·예상 못 한 오류) 길마다 정확히 한 번 오른다 — 아래 네 시험은 **끝**에서 오르는 한 번만 본다(시작 뒤의 값에서 잰다). 본문을 바꾸는 쓰기라 시작에서도 한 번 오르고(NAV D-1054 ⑩) 거절된 시작에는 오르지 않는다 — 그것은 `test_a_save_raises_it_once_when_it_really_starts_…` 가 본다.
    읽기(목록·글·고치려고 원고를 읽기)에는 오르지 않는다. NAV 쪽의 같은 약속은 `test_ui_nav_core` 의 `ResumeStaleTest`."""

    def edited(self, **provider_kwargs):
        state, project_id = editing(dirty=False, **provider_kwargs)
        state.posts.edit_text_changed(state.posts.edit_title, state.posts.edit_body + EDITED)
        return state, project_id

    def held_save(self, state):
        """저장을 시작하고 서비스를 부르는 곳에서 붙잡는다(시간이 아니라 신호) → (작업, 취소로 끝났다는 알림이 쌓이는 칸). 붙잡은 것을 푸는 신호는 `self.release`, 끝난 일의 결과·실패는 `self.results`(`ok`·`failed`)에 쌓인다."""
        release, started = hold_calls(state.posts.provider, "edit_post")
        cancelled, self.release, self.results = [], release, {}
        status, job = state.posts.start_edit_save(state.posts.edit_title, state.posts.edit_body, on_cancel=cancelled.append, on_done=lambda result, _payload: self.results.setdefault("ok", result), on_error=lambda failure, _payload: self.results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        self.addCleanup(lambda: (release.set(), job.join(10)))
        self.assertTrue(started.wait(10), "저장이 서비스를 부르는 곳까지 갔다")
        return job, cancelled

    def started_and_ended(self, state):
        """저장을 시작하고 일감이 끝나기를 기다린다 → (시작 뒤·끝을 받기 전의 세대 번호, 결과 칸). 컨트롤러가 끝을 받는 일(화면의 슬롯)은 시험이 한다."""
        results = {}
        status, job = state.posts.start_edit_save(state.posts.edit_title, state.posts.edit_body, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        self.assertTrue(job.join(10))
        return state.posts.epoch, results

    def test_a_saved_edit_raises_it_exactly_once(self):
        state, _project_id = self.edited()
        generation, results = self.started_and_ended(state)
        state.posts.apply_write_ok(results["ok"])
        self.assertEqual(state.posts.epoch, generation + 1, "끝에서 한 번")

    def test_a_save_that_could_not_be_done_raises_it_exactly_once_and_keeps_the_text(self):
        failure = posts.PostFailure(T["post_fail_locked"], code="STORE_LOCKED", kind="locked")
        state, _project_id = self.edited(fail={"edit_post": failure})
        generation, results = self.started_and_ended(state)
        state.posts.apply_write_failed(results["failed"])
        self.assertEqual(state.posts.epoch, generation + 1, "끝에서 한 번")
        self.assertEqual((state.posts.edit_mode, state.posts.edit_dirty, state.posts.edit_message), ("editing", True, T["post_fail_locked"]))

    def test_a_cancelled_save_raises_it_exactly_once_through_the_failure_ending_and_keeps_the_text(self):
        state, _project_id = self.edited()
        job, cancelled = self.held_save(state)
        generation = state.posts.epoch
        job.cancel()                                                                   # 저장이 끝나기 전에 취소된다(창을 닫는 길처럼)
        self.assertTrue(job.join(10))
        self.assertEqual(len(cancelled), 1, "작업은 취소로 끝났다")
        self.assertEqual(state.posts.epoch, generation, "세대는 컨트롤러가 끝을 받을 때 오른다 — 작업 스레드가 끝난 것만으로는 오르지 않는다")
        self.assertEqual(state.posts.apply_write_failed(None), {}, "셸의 `_on_posts_write_cancelled` 가 취소를 보내는 길이다(소스 시험이 못박는다)")
        self.assertEqual(state.posts.epoch, generation + 1)
        self.assertEqual((state.posts.edit_mode, state.posts.edit_dirty, state.posts.edit_message, state.posts.pending_edit()), ("editing", True, T["post_fail_other"], False))

    def test_an_unexpected_error_while_the_save_is_open_raises_it_exactly_once_and_keeps_the_text(self):
        state, _project_id = self.edited()
        self.held_save(state)
        generation = state.posts.epoch
        state.posts.apply_write_unexpected(RuntimeError("예상 못 한 오류"))
        self.assertEqual(state.posts.epoch, generation + 1)
        self.assertEqual((state.posts.edit_mode, state.posts.edit_dirty, state.posts.edit_message), ("editing", True, T["post_fail_other"]))

    def test_a_save_raises_it_once_when_it_really_starts_and_once_more_when_its_result_is_put_in(self):
        """본문을 바꾸는 쓰기는 시작과 끝에 번호를 올린다(NAV D-1054 ⑩) — 저장 하나가 번호를 둘 올리고, 시작의 한 번은 저장이 아직 도는 중에 이미 올라 있다(그래서 시작 전에 따로 둔 검토 결과는 도는 동안에도 낡은 것이다).
        일감이 끝난 것만으로는 오르지 않고 결과를 컨트롤러가 받을 때 오른다(`jobs.Job` 은 콜백보다 먼저 '안 도는 중' 이 된다 — 그 틈에도 시작의 한 번은 이미 올라 있다)."""
        state, _project_id = self.edited()
        generation = state.posts.epoch
        job, _cancelled = self.held_save(state)
        self.assertEqual((state.posts.busy, state.posts.epoch), (True, generation + 1), "시작할 때 한 번 — 저장은 아직 도는 중이다")
        self.release.set()
        self.assertTrue(job.join(10))
        self.assertEqual((state.posts.busy, state.posts.epoch), (False, generation + 1), "일감이 끝난 것만으로는 오르지 않는다 — 결과를 받을 때 오른다(틈)")
        state.posts.apply_write_ok(self.results["ok"])
        self.assertEqual(state.posts.epoch, generation + 2, "끝에서 한 번 더 — 저장 하나는 번호를 둘 올린다")

    def test_a_start_that_is_refused_raises_nothing_whatever_the_reason(self):
        """거절된 시작에는 번호가 오르지 않는다 — 시작하지 않은 쓰기가 번호를 올리면 멀쩡한 검토 결과가 '그 사이 글이 바뀌었을 수 있어서' 로 되돌아오지 못한다.
        `start_edit_save` 가 거절하는 다섯(`state`·`unchanged`·`invalid`·`unconfirmed`·도는 저장이 있는 `busy`)과, 비교는 통과했는데 작업 실행기가 거절하는 틈(`_start` 의 `busy`)을 모두 댄다."""
        cases = []
        state, _project_id = opened()                                                              # 고치는 중이 아니다
        cases.append(("state", state, lambda: state.posts.start_edit_save("제목", "본문이에요")))
        state, _project_id = editing(dirty=False)                                                  # 고친 곳이 없다
        cases.append(("unchanged", state, lambda: state.posts.start_edit_save(state.posts.edit_title, state.posts.edit_body)))
        state, _project_id = editing()                                                             # 본문을 비웠다
        cases.append(("invalid", state, lambda: state.posts.start_edit_save(state.posts.edit_title, "")))
        state, _project_id = editing(stage="reviewed")                                             # 검토한 글인데 확인창을 보이지 않았다
        cases.append(("unconfirmed", state, lambda: state.posts.start_edit_save(state.posts.edit_title, state.posts.edit_body)))
        state, _project_id = self.edited()                                                         # 저장이 이미 도는 중이다
        self.held_save(state)
        cases.append(("busy", state, lambda: state.posts.start_edit_save(state.posts.edit_title, state.posts.edit_body)))
        state, _project_id = editing()                                                             # 비교는 통과하고 실행기가 거절한다
        state.posts.runner = RefusingRunner()
        cases.append(("busy", state, lambda: state.posts.start_edit_save(state.posts.edit_title, state.posts.edit_body)))
        for expected, state, call in cases:
            with self.subTest(refused=expected, runner=type(state.posts.runner).__name__):
                generation, pending = state.posts.epoch, state.posts.pending
                self.assertEqual(call(), (expected, None))
                self.assertEqual(state.posts.epoch, generation, "거절된 시작에는 번호가 오르지 않는다")
                self.assertIs(state.posts.pending, pending, "거절된 시작은 '도는 중' 표시도 바꾸지 않는다")

    def test_a_review_write_raises_it_only_when_it_ends_so_the_start_bump_belongs_to_the_edit_save_alone(self):
        """시작에서 올리는 것은 본문을 바꾸는 쓰기(글 고치기 저장)뿐이다 — 검토·승인 같은 글 컨트롤러 쓰기는 NAV 분류표(D-1054 ⑩)대로 끝에서만 올린다(도는 중에 누른 `이어서 보기` 는 예전처럼 되돌린다).
        시작의 번호 올림을 모든 쓰기의 공통 시작(`_start`)으로 옮기면 이 시험이 빨개진다."""
        state, _project_id = opened()
        release, started = hold_calls(state.posts.provider, "review_post")
        results = {}
        generation = state.posts.epoch
        status, job = state.posts.start_review(posts.PAGES, dict(RAW), on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        self.addCleanup(lambda: (release.set(), job.join(10)))
        self.assertTrue(started.wait(10))
        self.assertEqual((state.posts.busy, state.posts.epoch), (True, generation), "검토는 시작에서 번호를 올리지 않는다")
        release.set()
        self.assertTrue(job.join(10))
        state.posts.apply_write_ok(results["ok"])
        self.assertEqual(state.posts.epoch, generation + 1, "끝에서 한 번")

    def test_reads_never_raise_it(self):
        state, _project_id = opened()
        generation = state.posts.epoch
        listed = {}
        state.posts.start_load(on_done=lambda result, _payload: listed.setdefault("ok", result)).join(10)
        self.assertTrue(state.posts.apply_loaded(listed["ok"]))
        reload_detail(state.posts)
        self.assertEqual(begin_edit(state.posts)[0], "edit")
        state.posts.edit_text_changed(state.posts.edit_title, state.posts.edit_body + EDITED)
        self.assertEqual(state.posts.epoch, generation, "목록 읽기·글 읽기·고치려고 원고를 읽기·칸에 치기는 쓰기가 아니다 — 오르면 멀쩡한 검토 결과도 되돌아오지 않는다")

    def test_after_a_saved_edit_the_review_parked_before_it_does_not_come_back_and_the_line_says_why(self):
        """NAV 의 방어를 글 고치기의 저장 뒤에도 못박는다: 검토를 마친 글을 떠났다 돌아와 줄을 누르지 않고 그 글을 열어 고쳐 저장했다면, 그때 따로 둔 검토 결과(옛 판의 것)로 승인이 열리면 안 된다.
        일부러 열고 닫으면 낡은 줄은 거둬지므로(NAV 검증 S F1) 줄이 어떻게든 남았다고 치고 세대 번호가 막는지만 본다 — NAV 의 `ResumeStaleTest` 가 쓰는 방법이다."""
        state, project_id = opened()
        review_pages(state.posts)
        old_review = state.posts.review
        self.assertIsNotNone(old_review)
        self.assertTrue(state.nav("home"))
        old = state.resume
        self.assertEqual((old.project_id, old.review), (project_id, old_review), "떠날 때 검토 결과를 함께 따로 두었다")
        at(state, "posts")
        self.assertEqual(open_post_for_nav(state.posts, project_id), "ok")             # 줄을 누르지 않고 목록 줄로 그 글을 그냥 연다
        self.assertEqual(begin_edit(state.posts)[0], "edit")
        state.posts.edit_text_changed(state.posts.edit_title, state.posts.edit_body + EDITED)
        self.assertEqual(save(state.posts)[1], "ok")
        self.assertEqual((state.posts.review, state.posts.detail.revision), (None, 2))
        state.posts.close_post()
        self.assertIsNone(state.resume, "일부러 열고 닫았다 — 낡은 줄은 거둔다")
        state.resume = old                                                             # 줄이 어떻게든 남아 있어도
        self.assertEqual(press_resume(state), "started")
        posts_ = state.posts
        self.assertEqual((posts_.open_id, posts_.review, posts_.notice), (project_id, None, ("info", T["navroot_resume_changed"])), "옛 판의 결과는 되돌아오지 않고 왜 없는지 한 줄로 말한다")
        self.assertEqual(posts_.approval(), (False, "post_approve_why_none"))
        self.assertIsNone(posts_.approve_dialog())
        self.assertEqual(posts_.start_approve()[0], "refused", "승인을 우회하는 길이 없다")
        self.assertNotEqual(posts_.provider.projects[project_id].variants[posts.PAGES].status, st.APPROVED)


class PostEditNavArrivalTest(unittest.TestCase):
    """검토 결과가 **떠난 사이·다른 글의 고치는 카드가 떠 있는 동안** 도착하는 곳 — NAV 는 '받을 글 상세가 없을 때 도착한 결과는 받아 두지 않고 한 줄로 알린다'(`navroot_review_away`)를 더했고 이것이 글 고치기와 겹친다.
    검토가 도는 중에는 `글 고치기` 가 시작되지 않는다(`start_edit` 이 `busy`) — 그래서 겹치는 장면은 일이 끝난 **뒤** 화면이 그 결과를 받기 **전**의 짧은 틈이다(일꾼은 이미 쉬고 있고 결과는 아직 컨트롤러에 닿지 않았다):
    시험은 일꾼이 끝나기를 기다린 뒤 `글 고치기` 를 누르고 그다음에 결과를 넘긴다."""

    def test_a_review_that_ends_while_you_are_away_is_dropped_and_the_post_can_then_be_edited_and_saved_with_no_approval_opening(self):
        state, project_id = opened()
        review_now(state, RAW)                                                         # 처음 검토 — 승인할 수 있다
        job, results = start_review(state, RAW)                                        # 다시 검토가 도는 중에
        self.assertTrue(state.nav("home"))                                             # 떠난다 — 글과 그때의 결과는 따로 둔다
        finish(state, job, results)                                                    # 떠난 사이 끝난다
        posts_ = state.posts
        self.assertEqual((posts_.review, posts_.notice), (None, ("info", T["navroot_review_away"])), "받을 글 상세가 없다 — 받아 두지 않고 한 줄로 알린다")
        at(state, "posts")
        self.assertEqual(press_resume(state), "started")
        self.assertEqual((posts_.open_id, posts_.review, posts_.notice), (project_id, None, ("info", T["navroot_resume_changed"])), "옛 결과는 되돌리지 않는다")
        kind, _source = begin_edit(posts_)
        self.assertEqual((kind, posts_.edit_mode, posts_.edit_dirty), ("edit", "editing", False), "이어서 본 글을 바로 고칠 수 있다")
        self.assertIsNone(posts_.notice, "고치기를 시작하면 지난 안내는 거둔다 — 카드 위에 '다시 검토' 안내가 남지 않는다")
        self.assertEqual((posts_.approval(), posts_.approve_dialog()), ((False, "post_res_lost"), None), "검토를 마친 글인데 결과가 없다 — 승인은 열리지 않는다(다시 검토)")
        posts_.edit_text_changed(posts_.edit_title, posts_.edit_body + EDITED)
        status, end, _todo = save(posts_)
        self.assertEqual((status, end, posts_.edit_mode, posts_.review, posts_.approve_asked, posts_.detail.revision), ("started", "ok", "", None, None, 2))
        self.assertEqual((posts_.approval(), posts_.approve_dialog()), ((False, "post_approve_why_none"), None))
        self.assertEqual(posts_.start_approve()[0], "refused", "승인을 우회하는 길이 없다")
        review_pages(posts_)
        self.assertTrue(posts_.approval()[0], "다시 검토하면 승인할 수 있다")

    def test_a_review_result_arriving_while_the_edit_card_of_another_post_is_open_is_dropped_and_the_edit_is_untouched(self):
        provider = post_fake.FakePostsProvider("empty")
        first, second = provider.add_post("먼저 본 글", LONG), provider.add_post("고칠 글", LONG)
        state = loaded_state(posts=provider)
        at(state, "posts")
        self.assertEqual(open_post_for_nav(state.posts, first), "ok")
        job, results = start_review(state, RAW)                                        # 먼저 본 글을 검토하는 중에
        self.assertTrue(state.nav("home"))                                             # 떠났다가
        at(state, "posts")
        self.assertEqual(open_post_for_nav(state.posts, second), "ok")                 # 줄을 누르지 않고 다른 글을 열어
        job.join(10)                                                                   # 일은 끝났다 — 화면이 결과를 받기 전의 틈이다(일꾼은 쉬고 있어 `글 고치기` 가 눌린다)
        posts_ = state.posts
        self.assertFalse(posts_.busy)
        self.assertEqual(begin_edit(posts_)[0], "edit")
        posts_.edit_text_changed(posts_.edit_title, posts_.edit_body + EDITED)
        before, generation = snapshot(state), posts_.epoch
        finish(state, job, results)                                                    # 이제 먼저 본 글의 결과가 도착한다
        self.assertEqual(posts_.epoch, generation + 1, "쓰기가 끝났으니 세대 번호는 오른다")
        self.assertEqual((posts_.review, posts_.notice), (None, ("info", T["navroot_review_away"])), "다른 글의 화면에 이 결과가 붙지 않고 한 줄로 알린다")
        self.assertEqual(snapshot(state), before, "고치던 칸의 글·기준·고른 플랫폼·따로 둔 글이 모두 그대로다")
        self.assertEqual((posts_.edit_mode, posts_.edit_dirty, posts_.edit_id), ("editing", True, second))
        self.assertIsNotNone(state.leave_guard("home"), "고친 곳은 여전히 지켜진다")
        self.assertEqual(provider.projects[second].revision, 1, "아무것도 저장되지 않았다")

    def test_a_review_result_of_the_same_post_arriving_while_its_edit_card_is_open_opens_no_approval_and_is_gone_after_the_save(self):
        state, project_id = opened()
        job, results = start_review(state, RAW)
        job.join(10)                                                                   # 일은 끝났다 — 화면이 결과를 받기 전의 틈이다
        posts_ = state.posts
        self.assertFalse(posts_.busy)
        self.assertEqual(begin_edit(posts_)[0], "edit")
        posts_.edit_text_changed(posts_.edit_title, posts_.edit_body + EDITED)
        held = (posts_.edit_mode, posts_.edit_id, posts_.edit_title, posts_.edit_body, posts_.edit_original, posts_.edit_revision)
        finish(state, job, results)                                                    # 이제 같은 글의 결과가 도착한다
        self.assertIsNotNone(posts_.review, "같은 글·같은 판의 결과는 받는다")
        self.assertEqual((posts_.edit_mode, posts_.edit_id, posts_.edit_title, posts_.edit_body, posts_.edit_original, posts_.edit_revision), held, "고치던 칸의 글·기준·판은 그대로다")
        self.assertTrue(posts_.edit_dirty)
        posts_.approve_dialog()                                                        # 화면에는 이 길이 없다(카드가 검토 구역을 대신한다) — 있어도 구조로 막힌다
        self.assertIn(posts_.start_approve()[0], ("editing", "refused"))
        self.assertNotIn("approve_post", posts_.provider.calls)
        self.assertEqual(save(posts_)[1], "ok")
        self.assertEqual((posts_.review, posts_.approve_asked), (None, None), "저장하면 그 결과는 사라진다 — 승인하려면 다시 검토한다")
        self.assertEqual((posts_.approval(), posts_.approve_dialog()), ((False, "post_approve_why_none"), None))
        self.assertEqual(posts_.provider.projects[project_id].revision, 2)


class PostEditNavSourceTest(unittest.TestCase):
    """CI 에는 PySide6 가 없어 셸·이동 규칙의 소스를 읽는 이 시험이 접점의 유일한 방어선이다 — 접점이 실제로 있고 순서가 맞다."""

    @staticmethod
    def tree(path):
        return ast.parse(path.read_text(encoding="utf-8"))

    @staticmethod
    def function(tree, name, class_name=None):
        found = [node for cls in ast.walk(tree) if isinstance(cls, ast.ClassDef) and (class_name is None or cls.name == class_name) for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name]
        found += [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name] if class_name is None else []
        assert len(found) == 1, (class_name, name, len(found))
        return found[0]

    @staticmethod
    def code_of(function):
        body = function.body[1:] if function.body and isinstance(function.body[0], ast.Expr) and isinstance(function.body[0].value, ast.Constant) else function.body
        return ast.unparse(ast.Module(body=body, type_ignores=[]))

    def test_the_shell_refuses_every_press_while_an_edit_is_being_saved_before_it_asks_anything(self):
        go = self.function(self.tree(QT_DIR / "shell.py"), "go", "AppShell")
        body = go.body[1:] if isinstance(go.body[0], ast.Expr) and isinstance(go.body[0].value, ast.Constant) else go.body
        first = ast.unparse(body[0])
        for needle in ("not force", "self.state.page == 'posts'", "pending_edit()"):
            self.assertIn(needle, first)
        self.assertEqual([ast.unparse(statement) for statement in body[0].body], ["self.notify(T['post_busy'])", "return"])
        self.assertIn("_marks_follow_screen", [ast.unparse(decorator) for decorator in go.decorator_list], "사이드바의 선택 표시는 이 `return` 을 포함해 `go` 가 어느 길로 끝나든 덮개(NAV F5)가 지금 화면에 맞춘다 — 이 안내 길에 따로 부르는 줄은 없다")
        source = self.code_of(go)
        self.assertLess(source.index("pending_edit"), source.index("leave_guard"), "저장 중이면 확인창도 띄우지 않는다 — 확인창의 `저장 안 하고 나가기` 가 쓰는 도중의 글을 버리는 길이 없다")

    def test_the_shell_asks_the_other_menu_question_first_and_the_same_menu_question_only_when_it_found_nothing(self):
        go = self.function(self.tree(QT_DIR / "shell.py"), "go", "AppShell")
        source = re.sub(r"lambda\s*:", "lambda:", self.code_of(go).replace("(not force)", "not force"))      # 3.10 의 ast.unparse 는 인자 없는 람다를 `lambda :` 로 쓴다
        self.assertIn("dialog = None if force else self.state.leave_guard(key)", source)
        self.assertIn("if dialog is None and not force:\n    dialog = self.state.root_guard(key)", source, "한 번의 누름에는 둘 중 하나만 묻는다")
        self.assertEqual(source.count("root_guard"), 1)
        self.assertEqual(source.count("leave_guard"), 1)
        self.assertIn("self._show_leave_choices(dialog, ('leave', leave_now))", source, "`root` 표시가 없는 세 갈래 확인창은 글 고치기의 것(`posts_edit`)으로 간다")
        self.assertIn("leave_now = lambda: self.go(key, force=True, arrive=arrive)", source, "저장·버린 뒤의 이동은 묻지 않는 한 곳을 쓰고 도착 뒤 할 일(`arrive` — BRIDGE, D-1070)도 그대로 싣는다")        # 의도적 갱신(BRIDGE, D-1070): 확인창 콜백이 `arrive` 를 함께 넘긴다 — 묻지 않는 한 곳이라는 뜻은 그대로

    def test_the_state_never_moves_away_from_an_unsaved_edit_without_force(self):
        state_tree = self.tree(UI_DIR / "core" / "app_state.py")
        nav = self.function(state_tree, "nav", "AppState")
        posts_branch = [node for node in nav.body if isinstance(node, ast.If) and ast.unparse(node.test) == "self.page == 'posts'"]
        self.assertEqual(len(posts_branch), 1)
        steps = [ast.unparse(statement) for statement in posts_branch[0].body]
        self.assertEqual(steps[1], "nav_root.park_post(self)")
        self.assertRegex(steps[0], r"^if self\.posts\.edit_dirty and \(?not force\)?:\n    return False$", "따로 두기 전에 고친 곳부터 보고, `force` 가 아니면 가지 않는다")
        to_root = self.code_of(self.function(state_tree, "to_root", "AppState"))
        self.assertLess(to_root.index("surface_unsaved"), to_root.index("reset_to_root"))
        leave = self.code_of(self.function(state_tree, "leave_guard", "AppState"))
        self.assertIn('self.posts.edit_leave_dialog("leave")'.replace('"', "'"), leave)
        self.assertLess(leave.index("edit_leave_dialog"), leave.index("drafts.leave_dialog"))

    def test_the_move_rules_close_a_post_only_after_the_caller_asked_so_they_force_and_never_build_a_dialog_of_their_own_for_posts(self):
        root_tree = self.tree(UI_DIR / "core" / "nav_root.py")
        for name in ("park_post", "_posts"):
            function = self.function(root_tree, name)
            calls = [node for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "close_post"]
            self.assertEqual(len(calls), 1, name)
            self.assertEqual([(keyword.arg, ast.unparse(keyword.value)) for keyword in calls[0].keywords], [("force", "True")], f"{name}: 부른 쪽이 먼저 물었으므로 닫는다(확인창은 컨트롤러가 만든다)")
        unsaved = self.code_of(self.function(root_tree, "surface_unsaved"))
        self.assertIn("state.posts.edit_dirty", unsaved)
        dialog = self.code_of(self.function(root_tree, "root_dialog"))
        self.assertIn("state.posts.edit_leave_dialog('leave')", dialog)
        literal_keys = {key.value for node in ast.walk(root_tree) if isinstance(node, ast.Dict) for key in node.keys if isinstance(key, ast.Constant)}
        self.assertNotIn("posts_edit", literal_keys, "글 고치기의 확인창은 컨트롤러가 한 곳에서 만든다 — 이동 규칙에는 복사본이 없다")
        self.assertIn("state.posts.edit_mode", self.code_of(self.function(root_tree, "resume_open")), "`이어서 보기` 가 고치는 글을 두고 다른 글을 열지 않는다")

    def test_the_resume_note_has_no_field_for_edit_or_approval_state(self):
        classes = [node for node in self.tree(UI_DIR / "core" / "nav_root.py").body if isinstance(node, ast.ClassDef) and node.name == "ResumePost"]
        self.assertEqual(len(classes), 1)
        fields = [member.target.id for member in classes[0].body if isinstance(member, ast.AnnAssign)]
        self.assertEqual(fields[:3], ["project_id", "platform", "review"])
        self.assertEqual(set(fields) - {"project_id", "platform", "review", "epoch"}, set(), "따로 두는 글에는 편집·승인 확인 표시를 넣을 칸이 없다 — 되살릴 것이 없다(NAV 가 더하는 쓰기 세대 `epoch` 만 더 있을 수 있다)")

    def test_the_three_write_endings_raise_the_write_generation_first_and_the_shell_sends_every_ending_of_the_edit_save_through_them(self):
        """CI 에는 Qt 가 없다 — 저장이 끝나는 길마다 컨트롤러의 세 끝남(`apply_write_*`)을 지나고(취소도 `apply_write_failed(None)` 으로), 세 끝남은 어느 갈래로 가기 **전에** 세대 번호를 한 번 올린다."""
        controller = self.tree(UI_DIR / "core" / "posts_view.py")
        for name in ("apply_write_ok", "apply_write_failed", "apply_write_unexpected"):
            function = self.function(controller, name, "PostsController")
            raises = [index for index, node in enumerate(function.body) if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add) and ast.unparse(node.target) == "self.epoch" and ast.unparse(node.value) == "1"]
            self.assertEqual(len(raises), 1, f"{name}: 끝날 때 조건 없이 한 번 오른다")
            before = [ast.unparse(node) for node in function.body[:raises[0]] if isinstance(node, (ast.Return, ast.If, ast.For, ast.While, ast.Try, ast.With, ast.Raise))]
            self.assertEqual(before, [], f"{name}: 오르기 전에 끝나는 길이 없다")
        flow = self.tree(QT_DIR / "post_flow.py")

        def code(name):
            return self.code_of(self.function(flow, name, "PostFlowMixin"))
        self.assertIn("posts.start_edit_save(card.title_text(), card.body_text(), **self.posts_write_bridge.callbacks())", code("_post_edit_start_save"), "저장은 글 쓰기 다리(`posts_write_bridge`)로 시작한다")
        self.assertIn("('posts_write_bridge', self._on_posts_written, self._on_posts_write_failed, self._on_posts_write_cancelled)", code("_init_posts"))
        self.assertEqual(code("_on_posts_written"), "self._guarded(self._show_posts_written, outcome, recover=self._recover_posts_write)")
        self.assertEqual(code("_on_posts_write_failed"), "self._guarded(self._show_posts_write_failed, failure, recover=self._recover_posts_write)")
        self.assertEqual(code("_on_posts_write_cancelled"), "self._guarded(self._show_posts_write_failed, None, recover=self._recover_posts_write)", "취소로 끝난 쓰기는 실패 끝남(`apply_write_failed(None)`)으로 간다 — 그래야 세대가 오른다")
        self.assertIn("self.state.posts.apply_write_ok(outcome)", code("_show_posts_written"))
        self.assertIn("self.state.posts.apply_write_failed(failure)", code("_show_posts_write_failed"))
        self.assertIn("self.state.posts.apply_write_unexpected(error)", code("_recover_posts_write"))

    def test_the_screen_reaches_the_service_edit_from_one_place_and_only_the_save_starts_it_so_no_second_way_to_change_a_post_escapes_the_write_generation(self):
        """NAV 의 분류 근거 시험(`test_ui_nav_core.SourceRulesTest.test_classification_basis_…`)은 `edit_project` 를 부르는 **파일**만 본다(정확히 `service/cli.py` 와 이 앱 화면의 `ui/posts_adapter.py`) —
        같은 파일에 호출이 하나 더 생기면 파일 집합이 그대로여서 못 잡는다. 이 시험이 그 틈을 메운다(NAV D-1054 ⑩ 접점): 화면 쪽 `edit_project` 호출은 어댑터의 `edit_post` 안 한 곳뿐이고,
        `edit_post` 를 부르는 곳은 컨트롤러의 `start_edit_save` 한 곳뿐이다 — 곧 글을 바꾸는 화면의 길은 쓰기 세대 번호를 시작과 끝에 올리는 그 저장 하나다."""
        def sites(tree, wanted):
            found = []

            def visit(node, owner):
                for child in ast.iter_child_nodes(node):
                    inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else owner
                    if isinstance(child, ast.Call):
                        func = child.func
                        if (func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")) == wanted:
                            found.append(inner)
                    visit(child, inner)
            visit(tree, "")
            return found
        screen = sorted(UI_DIR.rglob("*.py"))
        trees = {path.relative_to(UI_DIR).as_posix(): self.tree(path) for path in screen}
        service_edit = [(relative, owner) for relative, tree in trees.items() for owner in sites(tree, "edit_project")]
        self.assertEqual(service_edit, [("posts_adapter.py", "edit_post")], "화면에서 서비스의 글 고치기(`edit_project`)를 부르는 곳은 어댑터의 `edit_post` 한 곳이다 — 새 호출은 쓰기 세대 번호(시작과 끝)와 NAV D-1054 의 분류를 정하고 더한다")
        provider_edit = [(relative, owner) for relative, tree in trees.items() for owner in sites(tree, "edit_post")]
        self.assertEqual(provider_edit, [("core/posts_view.py", "start_edit_save")], "공급자의 `edit_post` 를 부르는 곳은 컨트롤러의 `start_edit_save` 한 곳이다 — 거기가 번호를 시작에서도 올린다")

    def test_the_document_names_the_contact_and_the_shell_lines_it_adds(self):
        doc = (ROOT / "docs" / "UI_POST_FLOW.md").read_text(encoding="utf-8")
        section = doc[doc.index("### 10-12."):]
        for needle in ("leave_guard", "root_guard", "close_post(force=True)", "pending_edit", "저장 안 하고 나가기", "계속 고치기", "이어서 보기", "한 번만 묻는다"):
            self.assertIn(needle, section)
        self.assertTrue(re.search(r"(?m)^\| 같은 메뉴를 다시 누름 \|", section))


in_both_worlds(PostEditNavAskTest, PostEditNavMoveTest, PostEditNavResumeGuardTest, PostEditEpochTest, PostEditNavArrivalTest)


if __name__ == "__main__":
    unittest.main()
