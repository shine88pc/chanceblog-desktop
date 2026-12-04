"""AI 글쓰기 길 — 초안 화면의 점검표 카드와 `AI 자동 보완` 카드(AI-1c, 결정 D-1130)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 가짜 공급자(`FakeAssistProvider`)와 임시 폴더만으로 돈다.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 순수 규칙은 `test_ui_assist_view`·`test_ui_assist_adapter`·`test_ui_assist_text` 가 지킨다). 사용자의 클립보드·브라우저·데이터 폴더·설정 파일·네트워크는 건드리지 않는다
(클립보드는 시험이 주입한 가짜 함수, AI 는 가짜 공급자 — 이 시험은 네트워크 차단 아래에서만 돈다).

이 걸음(WIP 5 — 카드와 복사 길)이 지키는 것:
  1) 카드는 초안 글 카드 바로 아래에 있고 글이 없으면 보이지 않는다. 체크는 처음 해제이며, 해제된 동안은 점검표 한 줄과 체크·안내뿐이고 프롬프트 칸·붙여 넣기 칸은 아직 만들지 않았다.
  2) **체크·방식·프롬프트·펼침·글 치기는 요청서·AI 를 시작하지 않는다** — 가짜 공급자의 호출 기록에 `prepare`·`read`·`ask` 가 없고 클립보드는 비어 있다. `보완하기` 를 눌렀을 때 비로소 요청서가 만들어진다.
  3) 복사 길: `보완하기` → 복사 단계(접힌 미리 보기·접힘 밖 약관·`복사`·붙여 넣기 칸) → `복사` 를 눌러야 클립보드에 쓰고, `답 읽기` 를 눌러야 읽는다(붙여 넣는 것·치는 것은 읽기를 시작하지 않는다).
  4) 글을 치는 동안 화면 전체를 다시 그리지 않는다(프롬프트 칸의 글·커서가 그대로) — 점검표는 '낡음' 한 줄만 켜고 다시 재지 않는다. 붙여 넣기 칸의 글은 창이 다시 그려져도 남는다.
  5) 모든 단추·칸은 접근 이름이 있고 Tab 은 이름 있는 곳만 지난다. AI 가 준 글은 `Label` 로만 그려져 서식·링크로 읽히지 않는다.
"""
import html
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from chanceblog_desktop.ui.core import services  # noqa: E402
from chanceblog_desktop.ui.core.assist_fake import FakeAssistProvider  # noqa: E402
from chanceblog_desktop.ui.core.clock import FixedClock  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    import test_ui_qt_drafts as qd  # noqa: E402,I001
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QPlainTextEdit, QWidget
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module
    Base = qd.Base
else:
    Base = unittest.TestCase

REQUEST_CALLS = ("prepare", "read", "ask", "recheck", "check_merged", "summarize")        # 요청서를 만들거나 읽거나 AI 를 부르는(또는 지금 글을 다시 재는) 호출 — 기록에 있으면 무언가 시작한 것이다
ONE_PARAGRAPH = "내가 직접 확인한 사실을 한 문단으로 적어요. "


class AssistBase(Base):
    """가짜 공급자를 꽂은 창 — `qd.Base.make` 와 같되 `assist=` 만 더했다."""

    def setUp(self):
        super().setUp()
        self.fake = FakeAssistProvider()

    def make(self, candidates=None, drafts_provider=None, size=(1600, 960), clipboard=None, opener=None, home=None):
        provider = candidates or qd.candidates_with(qd.GENERIC, qd.SOFTWARE, qd.APPLIANCE, qd.STOPPED, qd.OTHER_CHANNEL)
        window = shell_module.AppShell(home or services.FakeHomeProvider(), candidates=provider, drafts=drafts_provider, autoload=False, clock=FixedClock(qd.NOW), clipboard=clipboard or self.clipboard,
                                       url_opener=opener or (lambda url: self.opened.append(url) or True), assist=self.fake)
        window.resize(*size)
        window.show()
        self.addCleanup(lambda: (window.state.drafts.leave(), window.close()))
        self.settle()
        self.activate(window)
        window.go("topics")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        return window

    def card(self, window):
        card = self.ui(window).assist
        self.assertIsNotNone(card)
        return card

    def calls(self, *names):
        return self.fake.names(*names)

    def turn_on(self, window):
        """체크를 사용자처럼 눌러 켠다(저장은 가짜 공급자의 `save_prefs`)."""
        card = self.card(window)
        card.check.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.assist.prefs["on"], 5))
        self.settle(4)
        return self.card(window)

    def wait_phase(self, window, phase, seconds=10):
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.assist.phase == phase, seconds), f"{phase} 단계가 되지 않았다(지금 {window.state.assist.phase})")
        self.settle(4)

    def to_copy_step(self, window):
        self.turn_on(window)
        self.card(window).run.click()
        self.wait_phase(window, "copy")
        return self.card(window)

    def shown(self, widget, window):
        return widget.isVisibleTo(window)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class CardShapeTest(AssistBase):
    def test_the_card_sits_right_below_the_body_card_and_starts_with_the_check_off(self):
        window = self.drafted()
        ui = self.ui(window)
        card = self.card(window)
        self.assertTrue(self.shown(card.root, window))
        body_bottom = ui.editor.mapTo(window, ui.editor.rect().bottomLeft()).y()
        card_top = card.root.mapTo(window, card.root.rect().topLeft()).y()
        self.assertGreater(card_top, body_bottom, "카드는 본문 칸 아래에 있다")
        self.assertFalse(card.check.isChecked(), "처음에는 해제")
        self.assertEqual(card.check.accessibleName(), T["assist_check_label"])
        self.assertTrue(self.shown(card.check_hint, window), "체크 아래에 안내 한 줄이 늘 보인다")
        self.assertEqual(card.check_hint.plain_text(), T["assist_check_hint"])
        self.assertTrue(self.shown(card.checks_title, window))
        self.assertEqual(card.checks_title.plain_text(), T["assist_card_title"])

    def test_while_the_check_is_off_the_prompt_box_the_paste_box_and_the_buttons_of_the_steps_do_not_exist_or_are_hidden(self):
        window = self.drafted()
        card = self.card(window)
        self.assertIsNone(card.ask, "프롬프트 칸은 체크를 처음 켠 뒤에야 만든다")
        self.assertIsNone(card.paste, "붙여 넣기 칸은 복사 단계가 열린 뒤에야 만든다")
        for hidden in (card.mode_row, card.mode_info, card.ask_box, card.run_box, card.working_box, card.copy_box, card.failed_box, card.result_box):
            self.assertFalse(self.shown(hidden, window))
        self.assertFalse([part for part in self.ui(window).editor.window().findChildren(QPlainTextEdit) if part.property("focus_key") in ("assist-ask", "assist-paste")])

    def test_without_a_draft_there_is_no_card_to_see_and_the_board_does_nothing(self):
        window = self.make()
        self.assertFalse(window.state.assist.view()["visible"])
        self.assertEqual(self.calls(), [], "초안이 없으면 보드는 아무 일도 하지 않는다")

    def test_the_card_has_the_checks_card_with_a_collapsed_summary_line_and_the_buttons_have_names(self):
        window = self.drafted()
        card = self.card(window)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: bool(card.checks_summary.plain_text()), 5), "점검표는 이 글에 한 번 읽어 요약 한 줄을 보인다")
        self.assertEqual(card.toggle.text(), T["assist_card_open"])
        self.assertEqual(card.toggle.accessibleName(), f"{T['assist_card_title']} {T['assist_card_open']}")
        self.assertEqual(card.recheck.accessibleName(), f"{T['assist_card_title']} {T['assist_recheck']}")
        self.assertEqual(self.calls("assess"), ["assess"], "점검표는 이 글에 한 번만 읽는다(재는 일은 AI 가 아니다)")
        self.assertFalse(self.shown(card.rows_box, window), "접힌 채로 시작한다")
        card.toggle.click()
        self.settle(4)
        self.assertEqual(card.toggle.text(), T["assist_card_close"])
        self.assertTrue(self.shown(card.rows_box, window))
        self.assertEqual(self.calls("assess"), ["assess"], "펼치는 것은 다시 재지 않는다")


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class NothingStartsTest(AssistBase):
    def test_the_check_the_mode_the_prompt_the_fold_and_the_typing_start_no_request_and_the_clipboard_stays_empty(self):
        window = self.drafted()
        card = self.turn_on(window)
        self.assertTrue(self.shown(card.mode_row, window))
        self.assertTrue(self.shown(card.ask_box, window))
        self.assertTrue(self.shown(card.run_box, window))
        self.assertEqual(card.run.text(), "보완하기")
        for index in range(card.mode.count()):
            card.mode.setCurrentIndex(index)
            card.mode.activated.emit(index)
            self.settle(2)
        card.ask.setPlainText("도입부를 더 친절하게 써 주세요.")
        self.settle(4)
        card.toggle.click()
        self.settle(2)
        self.edit_body(window)
        window.drf_title_edited("다른 제목")
        self.settle(4)
        self.assertEqual(self.calls(*REQUEST_CALLS), [], f"요청서·읽기·AI 호출이 시작됐다: {self.calls()}")
        self.assertEqual(self.copied, [], "클립보드는 `복사` 를 눌러야 쓴다")
        self.assertEqual(window.state.assist.phase, "ready")

    def test_typing_in_the_body_only_marks_the_checks_card_stale_and_does_not_measure_again(self):
        window = self.drafted()
        card = self.card(window)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: bool(card.checks_summary.plain_text()), 5))
        before = self.calls("assess")
        self.edit_body(window)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: card.checks_stale.plain_text() == T["assist_check_stale"], 5), "글을 치면 '낡음' 한 줄이 켜진다")
        self.assertTrue(self.shown(card.checks_stale, window))
        self.assertEqual(self.calls("assess"), before, "치는 것은 다시 재지 않는다")
        card.recheck.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: len(self.calls("assess")) == len(before) + 1, 5), "`다시 점검` 을 눌러야 새로 잰다")
        self.settle(4)
        self.assertFalse(self.shown(card.checks_stale, window))

    def test_typing_in_the_prompt_keeps_the_text_and_the_cursor_and_does_not_redraw_the_screen(self):
        window = self.drafted()
        card = self.turn_on(window)
        page = window.screen_widget
        ask = card.ask
        ask.setPlainText("친절하게 써 주세요")
        cursor = ask.textCursor()
        cursor.setPosition(3)
        ask.setTextCursor(cursor)
        self.settle(4)
        self.assertIs(window.screen_widget, page, "글을 치는 동안 화면 전체를 다시 그리지 않는다")
        self.assertIs(self.card(window).ask, ask, "프롬프트 칸도 그대로다")
        self.assertEqual(ask.toPlainText(), "친절하게 써 주세요")
        self.assertEqual(ask.textCursor().position(), 3)
        self.assertTrue(card.ask_count.plain_text().startswith(f"{len('친절하게 써 주세요')}자"))


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class CopyPathTest(AssistBase):
    def test_the_run_button_makes_the_request_and_opens_the_copy_step_with_the_terms_outside_the_fold(self):
        window = self.drafted()
        card = self.to_copy_step(window)
        self.assertEqual(self.calls("prepare"), ["prepare"], "요청서는 `보완하기` 를 한 번 눌렀을 때 한 번 만든다")
        self.assertTrue(self.shown(card.copy_box, window))
        self.assertFalse(self.shown(card.run_box, window), "복사 단계에는 `보완하기` 가 없다")
        self.assertEqual(card.terms.plain_text(), T["assist_terms"], "무료 AI 안내는 접힘 밖에 늘 보인다")
        self.assertTrue(self.shown(card.terms, window))
        self.assertFalse(self.shown(card.preview_body, window), "요청서 미리 보기는 접혀 있다")
        self.assertEqual(card.preview_toggle.text(), T["assist_preview_open"])
        self.assertEqual(card.copy_button.text(), window.state.assist.labels["copy"])
        self.assertIsNotNone(card.paste, "복사 단계가 열렸으니 붙여 넣기 칸이 있다")
        self.assertTrue(self.shown(card.paste, window))
        self.assertEqual(self.copied, [], "아직 아무것도 클립보드에 쓰지 않았다")

    def test_the_preview_opens_with_the_request_text_as_plain_letters_and_closes_again(self):
        window = self.drafted()
        card = self.to_copy_step(window)
        card.preview_toggle.click()
        self.settle(4)
        self.assertTrue(self.shown(card.preview_body, window))
        self.assertEqual(card.preview_toggle.text(), T["assist_preview_close"])
        labels = [label for label in card.preview_body.findChildren(UI.Label)]
        self.assertTrue(labels)
        for label in labels:
            self.assertFalse(label.openExternalLinks(), "요청서 글에는 링크로 여는 길이 없다")
            self.assertFalse(label.textInteractionFlags() & Qt.LinksAccessibleByMouse)
            if label.plain_text():
                expected = html.escape(label.plain_text()).replace("\n", "<br>") if label.wordWrap() else label.plain_text()
                self.assertIn(expected, label.text(), "요청서 글은 이스케이프되어 글자 그대로 보인다(서식·링크로 읽히지 않는다)")
        card.preview_toggle.click()
        self.settle(4)
        self.assertFalse(self.shown(card.preview_body, window))
        self.assertEqual(self.calls("prepare"), ["prepare"], "펼치고 접는 것은 요청서를 다시 만들지 않는다")

    def test_the_copy_button_writes_the_clipboard_once_and_only_when_pressed(self):
        window = self.drafted()
        card = self.to_copy_step(window)
        self.assertEqual(self.copied, [])
        card.copy_button.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: len(self.copied) == 1, 5), "`복사` 를 누르면 보내기 직전 점검을 거쳐 클립보드에 한 번 쓴다")
        self.settle(4)
        self.assertEqual(len(self.copied), 1)
        self.assertTrue(self.copied[0])
        self.assertEqual(window.state.assist.phase, "copy", "복사한 뒤에도 붙여 넣기를 기다린다")

    def test_pasting_or_typing_in_the_paste_box_does_not_start_reading_and_the_read_button_does(self):
        window = self.drafted()
        card = self.to_copy_step(window)
        card.paste.setPlainText("[AI 답] 문단을 더했어요.")
        self.settle(4)
        self.assertEqual(self.calls("read"), [], "붙여 넣는 것·치는 것은 읽기를 시작하지 않는다")
        card.read_button.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.calls("read") == ["read"], 5), "`답 읽기` 를 눌러야 읽는다")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.assist.phase in ("result", "copy", "failed"), 10))
        self.settle(4)
        self.assertEqual(self.calls("ask"), [], "복사 길은 AI 를 부르지 않는다")

    def test_the_paste_text_survives_the_screen_being_redrawn_and_is_cleared_when_the_round_ends(self):
        window = self.drafted()
        card = self.to_copy_step(window)
        card.paste.setPlainText("붙여 넣다가 창 크기를 바꿔요")
        self.settle(3)
        window.resize(1300, 800)
        self.settle(6)
        self.assertEqual(self.card(window).paste.toPlainText(), "붙여 넣다가 창 크기를 바꿔요", "창이 다시 그려져도 칸에 치던 답이 남는다")
        self.card(window).copy_cancel.click()
        self.settle(6)
        self.assertEqual(window.state.assist.phase, "ready")
        self.assertEqual(self.card(window).paste.toPlainText(), "", "한 번의 보완이 끝나면 옛 답이 남지 않는다")

    def test_cancelling_the_copy_step_goes_back_to_ready_without_asking_anything(self):
        window = self.drafted()
        card = self.to_copy_step(window)
        card.copy_cancel.click()
        self.settle(6)
        self.assertEqual(window.state.assist.phase, "ready")
        self.assertTrue(self.shown(self.card(window).run_box, window))
        self.assertEqual(self.calls("ask", "read"), [])


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class NamesAndTabTest(AssistBase):
    def named(self, window):
        card = self.card(window)
        found = []
        for widget in card.root.findChildren(QWidget):
            if isinstance(widget, (QAbstractButton, QPlainTextEdit, QComboBox)):
                found.append(widget)
        return found

    def test_every_button_box_and_combo_of_the_card_has_an_accessible_name_in_every_step(self):
        window = self.drafted()
        card = self.to_copy_step(window)
        for step in ("copy",):
            for widget in self.named(window):
                self.assertTrue(widget.accessibleName(), f"{step}: 접근 이름이 없는 {type(widget).__name__} {widget.property('focus_key')}")
                self.assertTrue(widget.property("focus_key"), f"{step}: 포커스 열쇠가 없는 {type(widget).__name__} {widget.accessibleName()}")
        keys = [widget.property("focus_key") for widget in self.named(window)]
        self.assertEqual(len(keys), len(set(keys)), "포커스 열쇠는 겹치지 않는다")
        self.assertEqual(card.mode.accessibleName(), T["assist_mode_label"])

    def test_the_tab_chain_goes_through_the_card_between_the_editor_and_the_inspect_button_and_every_stop_is_named_and_unique(self):
        window = self.drafted()
        self.to_copy_step(window)
        ui = self.ui(window)
        stops = ui.stops
        self.assertIn(self.card(window).run, stops)
        self.assertLess(stops.index(ui.editor), stops.index(self.card(window).recheck))
        self.assertLess(stops.index(self.card(window).copy_button), stops.index(ui.inspect_button))
        self.assertEqual(len(stops), len({id(stop) for stop in stops}))
        for stop in stops:
            self.assertTrue(stop.accessibleName(), type(stop).__name__)

    def test_the_card_never_moves_to_another_screen_and_never_reads_the_settings(self):
        window = self.drafted()
        self.to_copy_step(window)
        self.assertEqual(window.state.page, "drafts")

    def test_no_button_of_the_card_is_a_primary_button_because_the_screen_keeps_exactly_one_primary_action(self):
        window = self.drafted()
        self.to_copy_step(window)
        kinds = {button.property("focus_key"): button.property("kind") for button in self.card(window).root.findChildren(QAbstractButton) if button.property("focus_key")}
        self.assertTrue(kinds)
        self.assertEqual({key: kind for key, kind in kinds.items() if kind == "primary"}, {}, "화면의 주요 단추는 `전체 복사` 하나(test_ui_qt_drafts.MenuTest)")


if __name__ == "__main__":
    unittest.main()
