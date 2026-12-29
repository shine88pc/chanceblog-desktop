"""초안 → 글 검토 다리와 앱 안 연습용 글(BRIDGE, 결정 D-1070 이후)이 **실제 화면에서** 이어지는 PySide6 시험 — 창을 화면에 띄우지 않는다(offscreen). **PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가
없다 — 순수 규칙은 `test_ui_bridge_core`·`test_ui_bridge_service`). 가짜 공급자의 메모리 값만 쓰고 사용자의 클립보드·데이터 폴더·설정 파일·네트워크는 건드리지 않는다.

운영자 요구: 초안 화면에서 만든 글을 글 검토로 **다시 붙여 넣지 않고** 보내고, 어느 길로 나가든 글이 조용히 사라지면 안 된다. 이 시험이 실제 화면에서 못박는 것:
  1) `글 검토로 보내기` 는 행동 줄의 3차 단추이고 `네이버 글쓰기 열기` 앞에 있다(복사 단추가 아니다 — 클립보드를 건드리지 않는다).
  2) 고친 곳이 없으면 곧바로 글 검토로 가서 가져오기 대화가 편집기의 글 그대로 채워져 열리고, `가져오기` 를 누르면 새 글의 상세가 곧바로 열린다.
  3) **저장하지 않은 고침이 있으면 NAV 의 세 갈래 확인창이 먼저다**(`저장` 처음 포커스 / `저장 안 하고 나가기` / `계속 고치기`) — 그동안 화면·초안·글 검토는 한 글자도 안 바뀐다.
     · `저장 안 하고 나가기` → 초안은 지워지지만(기존 규칙) **가져오기 대화에는 그 글이 그대로 남는다**(확인창을 열기 전에 글을 붙잡아 두었다)
     · `계속 고치기`·Esc → 초안이 그대로이고 아무것도 바뀌지 않는다(글 검토 상태·가져오기 대화·알림 모두) · `저장` → 저장이 끝난 뒤에 간다(저장한 글이 있고 대화에 같은 글)
     · 저장이 안 돼도 나가기를 막지 않고, 나가면 글은 가져오기 대화에 남는다 · 글 검토가 쓰기로 바쁘면 옮기지 않고 한 줄로 알리며 초안은 그대로다.
  4) 같은 글을 또 보내면 가져오기 대화 안에 확인 줄(`그 글 열기` / `그래도 새 글로 가져오기`)이 뜨고 새 글이 만들어지지 않는다 — 막지 않고, 일부러 하나 더도 된다.
     `그 글 열기` 는 화면의 목록이 낡아 그 글이 목록에 없어도 그 글의 상세를 연다(말없이 창만 닫지 않는다).
  5) `연습용 글 만들기` 는 빈 목록이면 안내 카드 안에, 아니면 목록 머리에 **하나만** 있고, 눌러도 대화 없이 글 하나가 만들어져 상세가 열린다. 연타해도 한 글이고 다음에 누르면 번호가 하나 는다.
"""
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ui_qt_drafts as qd  # noqa: E402
from test_ui_bridge_core import BODY as SAMPLE_BODY, Recording  # noqa: E402
from test_ui_drafts_core import APPLIANCE, GENERIC, OTHER_CHANNEL, SOFTWARE, STOPPED  # noqa: E402
from test_ui_qt_drafts import HAVE  # noqa: E402
from test_ui_qt_drafts_save import SaveBase, provider  # noqa: E402

if HAVE:
    from test_ui_qt_drafts import QAbstractButton, QTest, Qt, ui_offscreen  # noqa: E402
    from chanceblog_desktop.ui.qt import blog_parts  # noqa: E402

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.ui.core import drafts, post_practice, post_rules as rules, text  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobCancelled  # noqa: E402

T = text.T
CHOICES = [T["drf_choice_save"], T["drf_choice_discard_leave"], T["drf_choice_stay"]]


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class Base(SaveBase):
    """초안 화면 시험의 부품(`SaveBase`)에 **글 검토 공급자**를 함께 넣는 창 만들기를 더한 것 — 한 창에서 초안 화면과 글 검토를 오간다."""

    def make(self, candidates=None, drafts_provider=None, size=(1600, 960), clipboard=None, opener=None, home=None, posts_provider=None):
        window = qd.shell_module.AppShell(home or qd.services.FakeHomeProvider(), candidates=candidates or qd.candidates_with(GENERIC, SOFTWARE, APPLIANCE, STOPPED, OTHER_CHANNEL), drafts=drafts_provider,
                                          posts=posts_provider, autoload=False, clock=qd.FixedClock(qd.NOW), clipboard=clipboard or self.clipboard, url_opener=opener or (lambda url: self.opened.append(url) or True))
        window.resize(*size)
        window.show()
        self.addCleanup(lambda: (window.state.posts.edit_discard(), window.state.drafts.leave(), window.close_dialog() if window.dialog.is_open else None, window.close()))         # 나중에 등록한 것이 먼저 돈다 — 열린 대화·고친 초안 때문에 창 닫기가 묻지 않게
        self.settle()
        self.activate(window)
        window.go("topics")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        return window

    def wait_for(self, condition, seconds=15):
        self.assertTrue(ui_offscreen.wait_until(self.app, condition, seconds), f"{seconds}초 안에 기다린 상태가 되지 않았다")

    def idle(self, window, seconds=15):
        """글 검토·초안·저장이 모두 가만해질 때까지(쓰기 결과를 받은 뒤까지) 기다린다."""
        state = window.state
        self.wait_for(lambda: not (state.posts.loading or state.posts.busy or state.posts.pending is not None or state.candidates.loading or state.drafts.busy or state.drafts.store_busy), seconds)
        self.settle(6)

    def hold_calls(self, fake, *names):
        """시간이 아니라 신호로 '일이 도는 동안' 을 붙잡는다(글 고치기 시험의 `hold_calls` 와 같다) — `release` 를 `set()` 하기 전에는 끝나지 않고 시작하면 `started` 가 선다. 시험이 끝나면(실패해도) 푼다."""
        release, started = threading.Event(), threading.Event()
        original = fake._enter

        def held(name, cancelled):
            if name in names:
                started.set()
                while not release.wait(0.02):
                    if cancelled():
                        raise JobCancelled()
            original(name, cancelled)

        fake._enter = held
        self.addCleanup(release.set)
        return release, started

    def edit_title(self, window, extra=" v2"):
        ui = self.ui(window)
        ui.title.setFocus(Qt.OtherFocusReason)
        ui.title.end(False)
        QTest.keyClicks(ui.title, extra)
        self.settle(2)

    def draft_window(self, *, edited, drafts_provider=None, posts_provider=None, size=(1600, 960)):
        """초안이 보이는 창 — `edited` 면 제목과 본문을 고쳐 저장하지 않은 고침이 있다."""
        fake = drafts_provider if drafts_provider is not None else provider()
        fake_posts = posts_provider if posts_provider is not None else Recording("empty")
        window = self.drafted(drafts_provider=fake, posts_provider=fake_posts, size=size)
        if edited:
            self.edit_body(window)
            self.edit_title(window)
            self.assertTrue(window.state.drafts.has_unsaved())
        else:
            self.assertFalse(window.state.drafts.has_unsaved())
        return window, fake, fake_posts

    def press_bridge(self, window):
        self.button(window, "act:bridge").click()
        self.settle(4)

    def import_form(self, window):
        """가져오기 대화가 열려 채워질 때까지 기다려 안쪽 부품을 돌려준다."""
        self.wait_for(lambda: window.post_import_form is not None and window.state.posts.import_open and window.dialog.is_open)
        self.settle(3)
        return window.post_import_form

    @staticmethod
    def dialog_text(form):
        return form.title_text(), form.body_text().replace("\r\n", "\n")

    def notices(self, window):
        return [bar.text.plain_text() for bar in window.screen_widget.findChildren(blog_parts.NoticeBar)]

    def posts_snapshot(self, window):
        """글 검토 쪽 상태 — `계속 고치기` 가 아무것도 안 바꿨음을 견준다."""
        posts = window.state.posts
        return (posts.state, posts.import_open, posts.import_origin, posts.import_note, posts.import_dirty, posts.open_id, posts.notice, posts.busy, posts.pending is None, len(posts.data.rows) if posts.data is not None else None)

    def draft_snapshot(self, window):
        drafts_state = window.state.drafts
        return (window.state.page, drafts_state.state, drafts_state.title, drafts_state.body, drafts_state.has_unsaved(), drafts_state.leave_asked, drafts_state.store_busy)


class BridgeButtonTest(Base):
    def test_the_button_is_a_third_level_action_before_the_naver_open_button_and_it_never_touches_the_clipboard(self):
        window, fake, fake_posts = self.draft_window(edited=False)
        ui = self.ui(window)
        keys = [spec["key"] for spec in ui.action_bar.specs]
        self.assertEqual(keys, ["save", "title", "body", "all", "bridge", "open"])
        spec = ui.action_bar.specs[keys.index("bridge")]
        self.assertEqual((spec["text"], spec["kind"]), (T["drf_bridge"], "tertiary"), "보조 한도(셋)를 쓰지 않는 3차 단추")
        button = self.button(window, "act:bridge")
        self.assertEqual((button.text(), button.accessibleName(), button.toolTip()), (T["drf_bridge"], T["drf_bridge_a11y"], T["drf_bridge_tip"]))
        self.assertEqual([item["kind"] for item in ui.action_bar.specs].count("primary"), 1, "주요 단추는 여전히 하나")
        self.assertTrue(button.isEnabled())
        self.assertTrue(button.isVisibleTo(window), "기본 창 크기에서는 접히지 않고 바로 보인다")
        self.assertEqual(self.copied, [], "초안 화면을 연 것만으로 클립보드는 바뀌지 않는다")
        self.press_bridge(window)
        self.assertEqual(self.copied, [], "글 검토로 보내기는 복사가 아니다 — 클립보드는 한 번도 안 바뀐다")

    def test_the_row_keeps_the_bridge_button_visible_and_folds_the_naver_open_button_first_only_at_the_minimum_width(self):
        """재 본 값(2026-12-04, 저장 단추가 있는 실제 모양): 창 폭 1000 이상에서는 여섯 단추가 모두 보이고 최소 폭 900 에서만 `네이버 글쓰기 열기` 가 `더보기 ⋮` 로 접힌다(거기서 그대로 누를 수 있다) — `글 검토로 보내기` 는 `open` 앞이라 늦게 접힌다."""
        for width, folded in ((1366, []), (1280, []), (1100, []), (900, ["open"])):
            with self.subTest(width=width):
                window, fake, fake_posts = self.draft_window(edited=False, size=(width, 768))
                bar = self.ui(window).action_bar
                self.assertEqual([bar.specs[index]["key"] for index in bar.folded], folded)
                self.assertTrue(self.button(window, "act:bridge").isVisibleTo(window), "보내기 단추는 최소 폭에서도 바로 보인다")
                self.assertEqual([key for key, label in bar.menu_items() if key == "open"], folded, "접힌 `open` 은 더보기 메뉴에 그대로 있다")
                window.close_dialog() if window.dialog.is_open else None

    def test_the_button_name_is_not_the_name_of_any_other_text_on_the_screen(self):
        window, fake, fake_posts = self.draft_window(edited=False)
        found = [value for value in self.everything(window) if value == T["drf_bridge"]]
        self.assertEqual(len(found), 1, "버튼 글자는 화면 안에서 하나뿐이다(실제 글 문구표의 다른 글과 겹치지 않는다)")


class BridgeNavQtTest(Base):
    def test_without_unsaved_edits_the_press_goes_straight_to_the_filled_dialog_and_the_import_opens_the_new_post(self):
        window, fake, fake_posts = self.draft_window(edited=False)
        sent = window.state.drafts.bridge_text()
        self.assertTrue(sent and sent[0] and sent[1])
        self.press_bridge(window)
        form = self.import_form(window)
        self.assertEqual((window.state.page, window.dialog.is_open, window.state.posts.import_origin), ("posts", True, "bridge"), "묻는 것 없이 옮겨 갔다")
        self.assertEqual(self.dialog_text(form), (sent[0], sent[1].replace("\r\n", "\n")), "편집기의 글 그대로 — 다시 붙여 넣을 것이 없다")
        self.assertIn(T["post_bridge_note"], self.texts(window.dialog))
        self.assertEqual(self.copied, [])
        form.start_button.click()
        self.idle(window)
        self.assertEqual([(request.title, request.check_same) for request in fake_posts.requests], [(sent[0], True)])
        self.assertEqual(len(fake_posts.projects), 1, "새 글이 하나 만들어졌다")
        created = next(iter(fake_posts.projects))
        self.assertEqual((window.state.posts.open_id, window.state.posts.detail_state, window.state.posts.detail.title), (created, "normal", sent[0]), "새 글의 상세가 곧바로 열린다(명시적 열기)")
        self.assertEqual((window.dialog.is_open, window.post_import_form, window.state.page), (False, None, "posts"))
        self.assertIn(T["post_im_done"].format(title=sent[0]), self.notices(window))
        self.assertFalse(window.state.drafts.has_unsaved())

    def test_unsaved_edits_ask_first_with_the_three_choices_and_nothing_moves_until_the_answer(self):
        window, fake, fake_posts = self.draft_window(edited=True)
        before = (self.draft_snapshot(window), self.posts_snapshot(window))
        self.press_bridge(window)
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(list(self.dialog_buttons(window)), CHOICES)
        self.assertEqual(window.dialog_default.text(), T["drf_choice_save"], "처음 포커스는 저장")
        self.assertEqual((window.state.page, window.state.posts.import_open, window.post_import_form), ("drafts", False, None), "답하기 전에는 옮기지 않고 대화도 열지 않는다")
        self.assertEqual(self.draft_snapshot(window)[:5], before[0][:5])
        self.assertEqual(self.posts_snapshot(window), before[1])
        self.assertEqual(fake.saved, {})
        self.assertEqual(fake_posts.requests, [])

    def test_leave_without_saving_keeps_the_text_in_the_import_dialog_while_the_draft_is_gone(self):
        window, fake, fake_posts = self.draft_window(edited=True)
        sent = window.state.drafts.bridge_text()
        self.assertIn(" v2", sent[0])
        self.press_bridge(window)
        self.dialog_buttons(window)[T["drf_choice_discard_leave"]].click()
        form = self.import_form(window)
        self.assertEqual((window.state.page, window.state.posts.import_origin), ("posts", "bridge"))
        self.assertEqual(self.dialog_text(form), (sent[0], sent[1].replace("\r\n", "\n")), "저장 안 하고 나가도 가져오기 대화에는 고친 글이 그대로 있다")
        self.assertEqual((fake.saved, fake.save_calls), ({}, []), "저장하지 않았다")
        self.assertFalse(window.state.drafts.has_unsaved(), "초안은 기존 규칙대로 지워졌다")
        self.assertIsNone(window.state.drafts.bridge_text())
        cancel = form.cancel_button
        cancel.click()
        self.settle(3)
        self.assertTrue(window.state.posts.import_ask, "채워진 글이 있어 닫기 전에 한 번 더 묻는다 — 글이 조용히 사라지지 않는다")
        self.assertTrue(window.dialog.is_open)

    def test_keep_editing_and_escape_change_nothing_and_the_draft_is_intact(self):
        window, fake, fake_posts = self.draft_window(edited=True)
        editor_text = self.ui(window).editor.toPlainText()
        title_text = self.ui(window).title.text()
        before = (self.draft_snapshot(window), self.posts_snapshot(window))
        for how in ("button", "escape"):
            with self.subTest(how=how):
                self.press_bridge(window)
                self.assertEqual(list(self.dialog_buttons(window)), CHOICES)
                if how == "button":
                    self.dialog_buttons(window)[T["drf_choice_stay"]].click()
                else:
                    QTest.keyClick(window, Qt.Key_Escape)
                self.settle(3)
                self.assertFalse(window.dialog.is_open)
                self.assertEqual((self.draft_snapshot(window), self.posts_snapshot(window)), before, "아무것도 바뀌지 않았다")
                self.assertEqual((self.ui(window).editor.toPlainText(), self.ui(window).title.text()), (editor_text, title_text), "칸의 글도 그대로")
                self.assertIsNone(window.post_import_form)
                self.assertEqual(fake_posts.requests, [])
                self.assertEqual(fake.saved, {})
        self.press_bridge(window)
        self.assertTrue(window.dialog.is_open, "다시 눌러도 같은 확인창이 뜬다 — 낡은 글이 남지 않는다")

    def test_save_saves_first_and_then_goes_with_the_edited_text(self):
        window, fake, fake_posts = self.draft_window(edited=True)
        sent = window.state.drafts.bridge_text()
        self.press_bridge(window)
        self.dialog_buttons(window)[T["drf_choice_save"]].click()
        form = self.import_form(window)
        self.assertEqual(window.state.page, "posts")
        self.assertEqual([(row.title, row.body) for row in fake.saved.values()], [sent], "저장이 먼저 끝났다 — 저장한 글이 고친 글이다")
        self.assertEqual(self.dialog_text(form), (sent[0], sent[1].replace("\r\n", "\n")))

    def test_a_failed_save_does_not_trap_the_user_and_leaving_still_carries_the_text(self):
        window, fake, fake_posts = self.draft_window(edited=True, drafts_provider=provider(save_fail=drafts.save_failure(AppError("DISK_FULL"))))
        sent = window.state.drafts.bridge_text()
        self.press_bridge(window)
        self.dialog_buttons(window)[T["drf_choice_save"]].click()
        self.wait_for(lambda: window.dialog.is_open and T["drf_savefail_leave_title"] in self.texts(window.dialog))
        self.settle()
        buttons = self.dialog_buttons(window)
        self.assertEqual(list(buttons), [T["drf_choice_stay"], T["drf_choice_discard_leave"]])
        buttons[T["drf_choice_stay"]].click()
        self.settle(3)
        self.assertEqual((window.state.page, window.dialog.is_open, window.state.drafts.bridge_text()), ("drafts", False, sent), "계속 고치기 — 그대로")
        self.press_bridge(window)
        self.dialog_buttons(window)[T["drf_choice_save"]].click()
        self.wait_for(lambda: window.dialog.is_open and T["drf_savefail_leave_title"] in self.texts(window.dialog))
        self.settle()
        self.dialog_buttons(window)[T["drf_choice_discard_leave"]].click()
        form = self.import_form(window)
        self.assertEqual(self.dialog_text(form), (sent[0], sent[1].replace("\r\n", "\n")), "저장이 안 돼도 나가면 글은 가져오기 대화에 남는다")

    def test_a_saved_and_unchanged_draft_goes_straight_without_any_question(self):
        window, fake, fake_posts = self.draft_window(edited=True)
        sent = window.state.drafts.bridge_text()
        self.press_save(window)
        self.assertFalse(window.state.drafts.has_unsaved())
        self.press_bridge(window)
        form = self.import_form(window)
        self.assertEqual((window.state.page, self.dialog_text(form)), ("posts", (sent[0], sent[1].replace("\r\n", "\n"))))
        self.assertEqual(len(fake.saved), 1)

    def test_a_running_posts_write_stops_the_move_with_one_line_and_the_draft_stays(self):
        window, fake, fake_posts = self.draft_window(edited=True)
        self.assertTrue(window.state.posts.apply_loaded(fake_posts.load_posts(lambda *a: None, lambda: False)))      # 글 검토 목록을 이미 읽은 창으로 만든다 — 목록을 읽기 전에는 연습용 글 규칙(`start_practice`)이 거절한다(N9, 독립 검증 S). `go("posts")` 로 읽으면 고친 초안에서 나가는 확인창이 뜬다
        release, started = self.hold_calls(fake_posts, "import_post")
        status, _job = window.state.posts.start_practice(**window.posts_write_bridge.callbacks())
        self.assertEqual(status, "started")
        self.wait_for(started.is_set)
        before = self.draft_snapshot(window)
        self.press_bridge(window)
        self.assertEqual((window.toast.isVisible(), window.toast.text()), (True, T["post_busy"]))
        self.assertEqual((self.draft_snapshot(window), window.dialog.is_open, window.post_import_form), (before, False, None), "글 검토가 바빠 옮기지 않았다 — 확인창도 대화도 없고 초안은 그대로")
        release.set()
        self.idle(window)

    def test_an_arrival_that_cannot_open_the_dialog_says_so_and_nothing_breaks(self):
        window, fake, fake_posts = self.draft_window(edited=False)
        window.state.posts.open_bridge = lambda: False                                # 그 사이 쓰기가 시작된 것처럼(알려진 한계: 이때 글은 옮겨지지 않는다)
        self.press_bridge(window)
        self.assertEqual(window.state.page, "posts")
        self.assertEqual((window.toast.isVisible(), window.toast.text(), window.dialog.is_open, window.post_import_form), (True, T["post_busy"], False, None))


class BridgeSameContentQtTest(Base):
    def posts_window(self, fake_posts):
        window = self.make(posts_provider=fake_posts)
        window.go("posts")
        self.idle(window)
        return window

    def test_the_same_text_sent_again_shows_the_question_in_the_dialog_and_open_goes_to_the_existing_post(self):
        fake_posts = Recording("empty")
        existing = fake_posts.add_post("같은 제목이에요", SAMPLE_BODY)
        window = self.posts_window(fake_posts)
        form = window._post_open_bridge("같은 제목이에요", SAMPLE_BODY.replace("\n", "\r\n"))
        self.assertIsNotNone(form)
        form.start_button.click()
        self.idle(window)
        self.assertEqual((len(fake_posts.projects), window.state.posts.import_open, window.dialog.is_open), (1, True, True), "새 글을 만들지 않았고 대화는 열려 있다")
        self.assertEqual([button.text() for button in form.same_buttons], [T["post_im_same_open"], T["post_im_same_again"]])
        self.assertEqual([button.property("focus_key") for button in form.same_buttons], ["post:same-open", "post:same-again"])
        self.assertIn(rules.same_title_note("같은 제목이에요", window.state.posts.data.rows), self.texts(window.dialog), "안내는 글 고치기의 같은 제목 안내 그대로다")
        self.assertFalse(form.start_button.isEnabled(), "확인 줄이 떠 있는 동안 `가져오기` 는 꺼진다")
        self.settle(4)
        self.assertTrue(form.same_buttons[0].hasFocus(), "처음 포커스는 새 글을 만들지 않는 `그 글 열기`")
        form.same_buttons[0].click()
        self.wait_for(lambda: window.state.posts.detail_state == "normal")
        self.settle(4)
        self.assertEqual((window.state.posts.open_id, len(fake_posts.projects), window.dialog.is_open, window.post_import_form), (existing, 1, False, None))

    def test_open_that_post_opens_the_existing_post_even_when_the_list_on_screen_was_read_before_it_existed(self):
        # R1(독립 검증 S 의 s5 장면): 글 검토 목록을 읽은 뒤에 같은 글이 생겨 화면의 목록에 그 글이 없어도 `그 글 열기` 는 말없이 창만 닫지 않고 그 글의 상세를 연다
        fake_posts = Recording("empty")
        window = self.posts_window(fake_posts)
        existing = fake_posts.add_post("같은 제목이에요", SAMPLE_BODY)                  # 목록을 읽은 뒤에 같은 글이 생겼다(다른 곳에서 가져왔다) — 화면의 목록은 낡았다
        form = window._post_open_bridge("같은 제목이에요", SAMPLE_BODY)
        form.start_button.click()
        self.idle(window)
        self.assertEqual([button.text() for button in form.same_buttons], [T["post_im_same_open"], T["post_im_same_again"]])
        self.assertEqual((len(fake_posts.projects), window.state.posts.import_open, window.dialog.is_open), (1, True, True), "새 글을 만들지 않았고 확인 줄이 떠 있다")
        self.assertIsNone(window.state.posts.row(existing), "화면의 목록에는 그 글이 없다")
        form.same_buttons[0].click()
        self.wait_for(lambda: window.state.posts.detail_state == "normal")
        self.settle(4)
        posts = window.state.posts
        self.assertEqual((posts.open_id, posts.detail.title, len(fake_posts.projects), window.dialog.is_open, window.post_import_form), (existing, "같은 제목이에요", 1, False, None), "그 글의 상세가 열렸다 — 말없이 창만 닫지 않는다")

    def test_import_again_on_purpose_makes_one_more_post_and_editing_the_text_withdraws_the_question(self):
        fake_posts = Recording("empty")
        existing = fake_posts.add_post("같은 제목이에요", SAMPLE_BODY)
        window = self.posts_window(fake_posts)
        form = window._post_open_bridge("같은 제목이에요", SAMPLE_BODY)
        form.start_button.click()
        self.idle(window)
        self.assertEqual(len(form.same_buttons), 2)
        form.same_buttons[1].click()
        self.idle(window)
        self.assertEqual(len(fake_posts.projects), 2, "막지 않는다 — 일부러 하나 더")
        self.assertNotEqual(window.state.posts.open_id, existing)
        self.assertEqual([request.check_same for request in fake_posts.requests], [True, False])
        window.post_close()
        self.settle(3)
        form = window._post_open_bridge("같은 제목이에요", SAMPLE_BODY)
        form.start_button.click()
        self.idle(window)
        self.assertEqual(len(form.same_buttons), 2, "또 같은 글이다")
        QTest.keyClicks(form.title_input, "!")
        self.settle(2)
        self.assertEqual((form.same_buttons, window.state.posts.import_same), ([], None), "글을 고치면 확인 줄을 거둔다")
        self.assertTrue(form.start_button.isEnabled())

    def test_a_pasted_import_is_not_asked_and_makes_a_post_even_for_the_same_text(self):
        fake_posts = Recording("empty")
        fake_posts.add_post("같은 제목이에요", SAMPLE_BODY)
        window = self.posts_window(fake_posts)
        form = window.post_import()
        form.title_input.setText("같은 제목이에요")
        form.body_input.setPlainText(SAMPLE_BODY)
        self.settle(2)
        form.start_button.click()
        self.idle(window)
        self.assertEqual((len(fake_posts.projects), [request.check_same for request in fake_posts.requests]), (2, [False]), "붙여 넣기는 예전 그대로")


class PracticeQtTest(Base):
    def posts_window(self, scenario):
        fake_posts = Recording(scenario)
        window = self.make(posts_provider=fake_posts)
        window.go("posts")
        self.idle(window)
        return window, fake_posts

    def practice_buttons(self, window):
        return [button for button in window.screen_widget.findChildren(QAbstractButton) if str(button.property("focus_key") or "").startswith("post:practice")]

    def test_an_empty_list_has_the_button_in_the_guidance_card_and_the_header_has_none(self):
        window, fake_posts = self.posts_window("empty")
        found = self.practice_buttons(window)
        self.assertEqual([button.property("focus_key") for button in found], ["post:practice-empty"], "한 화면에 하나 — 빈 목록에서는 안내 카드 안에만 있다")
        button = found[0]
        self.assertEqual((button.text(), button.accessibleName(), button.property("kind"), button.isEnabled()), (T["post_practice"], T["post_practice_a11y"], "ghost", True))
        self.assertEqual(button.toolTip(), T["post_practice_tip"])
        self.assertIn(T["post_practice_hint"], self.texts(window.screen_widget))

    def test_with_posts_the_header_has_one_small_button_and_the_card_has_none(self):
        window, fake_posts = self.posts_window("normal")
        found = self.practice_buttons(window)
        self.assertEqual([button.property("focus_key") for button in found], ["post:practice"])
        self.assertEqual((found[0].text(), found[0].property("kind")), (T["post_practice"], "ghost"), "작은 보조 단추 — 주요 단추는 `글 가져오기` 하나")
        self.assertNotIn(T["post_practice_hint"], self.texts(window.screen_widget))

    def test_one_press_makes_one_post_without_a_dialog_and_opens_its_detail(self):
        window, fake_posts = self.posts_window("empty")
        self.practice_buttons(window)[0].click()
        self.idle(window)
        self.assertEqual([(request.title, request.kind, request.check_same) for request in fake_posts.requests], [("[시험] 연습용 글 1", "markdown", False)])
        self.assertEqual((len(fake_posts.projects), window.dialog.is_open), (1, False), "대화가 열리지 않는다")
        self.assertEqual((window.state.posts.detail.title, window.state.posts.detail_state), ("[시험] 연습용 글 1", "normal"), "만든 글의 상세가 열린다")
        self.assertIn(T["post_practice_done"].format(title="[시험] 연습용 글 1"), self.notices(window))

    def test_five_fast_presses_make_exactly_one_post_and_the_next_press_after_it_makes_number_two(self):
        window, fake_posts = self.posts_window("empty")
        release, started = self.hold_calls(fake_posts, "import_post")
        self.practice_buttons(window)[0].click()
        self.wait_for(started.is_set)
        statuses = [window.post_practice() for _ in range(5)]
        self.assertEqual(statuses, ["busy"] * 5, "연타 — 둘째 누름부터는 일을 시작하지 않는다")
        for button in self.practice_buttons(window):
            button.click()                                                         # 단추가 아직 눌러진다면 눌러도 같다
        self.assertEqual(len(fake_posts.requests), 1)
        release.set()
        self.idle(window)
        self.assertEqual((len(fake_posts.projects), window.state.posts.detail.title), (1, "[시험] 연습용 글 1"))
        window.post_close()
        self.settle(4)
        self.idle(window)
        self.assertEqual([button.property("focus_key") for button in self.practice_buttons(window)], ["post:practice"], "글이 생겼으니 목록 머리의 단추다")
        self.practice_buttons(window)[0].click()
        self.idle(window)
        self.assertEqual((len(fake_posts.projects), window.state.posts.detail.title), (2, "[시험] 연습용 글 2"), "누를 때마다 번호가 하나씩 는다")
        self.assertEqual(sorted(project.title for project in fake_posts.projects.values()), ["[시험] 연습용 글 1", "[시험] 연습용 글 2"])

    def test_the_button_is_off_while_the_import_dialog_is_open(self):
        window, fake_posts = self.posts_window("empty")
        window.post_import()
        self.settle(3)
        self.assertIsNone(window.post_practice(), "대화가 열려 있으면 누른 것으로 치지 않는다")
        self.assertEqual(fake_posts.requests, [])
        self.assertFalse(window.state.posts.view()["practice"]["enabled"])


class SourceRulesTest(unittest.TestCase):
    """셸의 새 처리 함수가 서비스·공급자·파일·네트워크를 직접 부르지 않고 **옮기는 길은 `go` 하나**임을 소스로 못박는다(시험 코드이지 실행 때의 방어가 아니다)."""
    SHELL = ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / "shell.py"
    FLOW = ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / "post_flow.py"

    @staticmethod
    def functions(path, owner):
        import ast
        tree = ast.parse(path.read_text(encoding="utf-8"))
        cls = next(node for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and node.name == owner)
        return {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef)}

    @staticmethod
    def calls(function):
        import ast
        return sorted({ast.unparse(node.func) for node in ast.walk(function) if isinstance(node, ast.Call)})

    def test_the_bridge_handler_only_reads_the_draft_text_and_runs_the_in_place_import(self):
        handler = self.functions(self.SHELL, "AppShell")["drf_bridge"]
        calls = self.calls(handler)
        self.assertEqual([call for call in calls if call.startswith("self.go")], [], "의도적 갱신(단일 스텝 글쓰기): 다른 탭으로 옮기지 않는다 — 같은 화면의 ③ 검토·수정 단계로")
        allowed = ("self.state.drafts.bridge_text", "posts.open_bridge", "posts.start_import", "posts.close_import", "self.posts_write_bridge.callbacks", "self.notify", "self.render")
        self.assertTrue(all(call.startswith(allowed) for call in calls), calls)
        self.assertFalse([call for call in calls if "provider" in call or "service" in call or call in ("open", "write_text", "mkdir")])

    def test_the_post_handlers_of_the_bridge_and_the_practice_never_touch_providers_files_or_the_network(self):
        flow = self.functions(self.FLOW, "PostFlowMixin")
        for name in ("_post_open_bridge", "post_practice", "post_import_open_same", "post_import_again"):
            with self.subTest(handler=name):
                calls = self.calls(flow[name])
                self.assertFalse([call for call in calls if "provider" in call.lower() or "service" in call.lower() or call in ("open", "write_text", "mkdir", "subprocess.run")], calls)


if __name__ == "__main__":
    unittest.main()
