"""AI 글쓰기 길 — 초안 화면의 점검표 카드와 `AI 자동 보완` 카드(AI-1c, 결정 D-1130)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 가짜 공급자(`FakeAssistProvider`)와 임시 폴더만으로 돈다.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 순수 규칙은 `test_ui_assist_view`·`test_ui_assist_adapter`·`test_ui_assist_text` 가 지킨다). 사용자의 클립보드·브라우저·데이터 폴더·설정 파일·네트워크는 건드리지 않는다
(클립보드는 시험이 주입한 가짜 함수, AI 는 가짜 공급자 — 이 시험은 네트워크 차단 아래에서만 돈다).

이 걸음(WIP 5 — 카드와 복사 길)이 지키는 것:
  1) 카드는 초안 글 카드 바로 아래에 있고 글이 없으면 보이지 않는다. 체크는 처음 해제이며, 해제된 동안은 점검표 한 줄과 체크·안내뿐이고 프롬프트 칸·붙여 넣기 칸은 아직 만들지 않았다.
  2) **체크·방식·프롬프트·펼침·글 치기는 요청서·AI 를 시작하지 않는다** — 가짜 공급자의 호출 기록에 `prepare`·`read`·`ask` 가 없고 클립보드는 비어 있다. `보완하기` 를 눌렀을 때 비로소 요청서가 만들어진다.
  3) 복사 길: `보완하기` → 복사 단계(접힌 미리 보기·접힘 밖 약관·`복사`·붙여 넣기 칸) → `복사` 를 눌러야 클립보드에 쓰고, `답 읽기` 를 눌러야 읽는다(붙여 넣는 것·치는 것은 읽기를 시작하지 않는다).
  4) 글을 치는 동안 화면 전체를 다시 그리지 않는다(프롬프트 칸의 글·커서가 그대로) — 점검표는 '낡음' 한 줄만 켜고 다시 재지 않는다. 붙여 넣기 칸의 글은 창이 다시 그려져도 남는다.
  5) 모든 단추·칸은 접근 이름이 있고 Tab 은 이름 있는 곳만 지난다. AI 가 준 글은 `Label` 로만 그려져 서식·링크로 읽히지 않는다.

 5b) 카드를 만들고 단계를 걷는 동안 새 최상위 창이 뜨지 않고 앱 창이 활성인 채다(`CardShapeTest` — 부모 없는 틀에 `setVisible(True)` 를 하면 창이 깜빡이고 활성을 잃는다. WIP 5·6 에서 나온 사고의 지킴).

이 걸음(WIP 6 — 결과 화면)이 지키는 것(`ResultTest`·`ApplyTest`·`ExtraAndUndoTest`·`SaveAndLeaveTest`):
  6) 결과 단계: 본문 카드가 접히고(`원래 글 펼치기` 로 다시 펼친다) 좌우 비교·제안 줄(`반영` 상자·제목 후보 라디오 줄·관문 결과 낱말)·요약·`이대로 사용`·`추가 보완`·`되돌리기` 가 보인다. 상자를 누르면 카드만 다시 그리고(화면·편집기는 그대로) 합친 글을 다시 잰다(바뀐 한 번에 한 번).
  7) `이대로 사용` 은 편집기에 합친 글을 한 번 쓰고(신호 없이) 글자 수·고친 정도 줄이 따라가며 `AI 반영함` 칩과 `되돌리기` 가 남는다. 글이 바뀌었으면(낡음) 아무것도 쓰지 않고, 합친 글 점검이 막으면 메시지만 보이고 글은 그대로다.
  8) `추가 보완` 은 프롬프트 글을 남기고 요청서를 스스로 만들지 않으며 다음 요청서는 확정한 글에서 만든다. 마지막 라운드 뒤에는 꺼지고 이유가 보인다. 결과 단계의 `되돌리기` 는 결과를 버린다(글 그대로).
  9) 적용 뒤 `되돌리기` — 손으로 더 고치지 않았으면 바로 처음 글로, 더 고쳤으면 먼저 묻고(`계속 쓰기` 가 처음 포커스, 닫으면 아무것도 안 바뀐다). 저장(단추·Ctrl+S) 앞에서는 되돌릴 수 없다고 먼저 묻고, 나가기·닫기 확인창은 그 문장으로 끝난다.

이 걸음(WIP 7 — 켠 세계의 직접 길)이 지키는 것(`DirectRoadTest`·`DirectLadderTest` — 가짜 공급자의 `available` 이 참):
 10) `보완하기` 한 번이 요청서 한 번·AI 한 번이고 복사 단계도 붙여 넣기도 없이 결과 단계로 간다. 호출은 작업 스레드에서만 하고 클립보드는 건드리지 않으며 글은 `이대로 사용` 전까지 그대로다.
 11) 진행 표시(`AI 에게 부탁하는 중이에요… N초`)는 1초 단발 타이머 하나가 한 번에 한 초씩 올린다 — AI 에게 부탁하는 동안에만 걸려 있고 답·취소·체크 해제·화면 떠남에서 꺼진다. 틱은 아무것도 부르지 않는다.
 12) `취소` 는 도는 호출에 취소 신호를 보내고 `ready` 로 돌아가 한 줄로 알린다. 취소 신호를 못 읽는 공급자여도, 체크를 해제해도 늦게 온 답은 글도 화면도 바꾸지 않는다.
 13) `_assist_before_call` 은 호출 직전에 한 번만 불리고 거짓이면 호출 0 으로 처음 상태에 돌아온다.
 14) 열두 모드(`FAKE_MODES`): 읽을 수 있는 셋은 결과 단계(잘린·막힌 제안은 고를 수 없다), 나머지 아홉은 `assist/messages.py` 문장 그대로와 다음 행동 단추(순서까지)가 보이고 글·클립보드는 그대로이며 `직접 고치기` 는 실패 문장을 닫는다.
"""
import html
import importlib.util
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from chanceblog_desktop.assist import messages  # noqa: E402
from chanceblog_desktop.assist.provider import FAKE_MODES  # noqa: E402
from chanceblog_desktop.ui import assist_adapter as aa  # noqa: E402
from chanceblog_desktop.ui.core import assist_merge as am  # noqa: E402
from chanceblog_desktop.ui.core import assist_view as av  # noqa: E402
from chanceblog_desktop.ui.core import services  # noqa: E402
from chanceblog_desktop.ui.core.assist_fake import SENTENCES, FakeAssistProvider, default_reading, make_item, make_piece, reading_of  # noqa: E402
from chanceblog_desktop.ui.core.clock import FixedClock  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402
from test_ui_assist_e2e import LADDER  # noqa: E402  — 열두 모드의 끝 단계·문장 코드·다음 행동 표(창 없는 시험이 정본)

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    import test_ui_qt_drafts as qd  # noqa: E402,I001
    import test_ui_qt_drafts_save as qs  # noqa: E402,I001
    from PySide6.QtCore import QEvent, QObject, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QLabel, QPlainTextEdit, QTextEdit, QWidget
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module
    from chanceblog_desktop.ui.qt.blog_parts import NoticeBar
    Base = qd.Base

    class WindowWatch(QObject):
        """앱 전체의 `Show` 사건 중 **최상위 창**(`isWindow()`)이 보인 것만 이름으로 적는다 — 아무것도 바꾸거나 막지 않는다."""

        def __init__(self):
            super().__init__()
            self.shown = []

        def eventFilter(self, obj, event):
            if event.type() == QEvent.Show and obj.isWidgetType() and obj.isWindow():
                self.shown.append(type(obj).__name__)
            return False
else:
    Base = unittest.TestCase

REQUEST_CALLS = ("prepare", "read", "ask", "recheck", "check_merged", "summarize")        # 요청서를 만들거나 읽거나 AI 를 부르는(또는 지금 글을 다시 재는) 호출 — 기록에 있으면 무언가 시작한 것이다
ONE_PARAGRAPH = "내가 직접 확인한 사실을 한 문단으로 적어요. "
ADDED = "AI 가 더한 문단입니다. 같은 이야기를 한 번 더 풀어 씁니다."                  # 가짜 공급자의 기본 읽기 결과가 더하는 문단
ANSWER = "[AI 답] 문단을 더했어요."
ATTACK = '<b>굵게</b> <a href="https://example.com/x">링크</a> <img src=x onerror=1>'          # AI 글이 서식·링크처럼 보이게 쓰인 모양 — 글자 그대로 보여야 한다


def three_parts():
    """제안 셋 — 통과(1)·확인 권장(2)·막힘(3). 문단을 더하는 제안이라 소제목이 없는 앱 초안에도 합쳐진다."""
    return (
        (make_piece(1, am.PIECE_LENGTH, "", ("첫째 제안 문단입니다.",)), make_item(1, "분량 채우기", preview=("첫째 제안 문단입니다.",))),
        (make_piece(2, am.PIECE_LENGTH, "", ("둘째 제안 문단입니다.",)), make_item(2, "문단 더하기", verdict="review", short=("근거가 약해요",), reasons=("확인이 필요해요",), preview=("둘째 제안 문단입니다.",))),
        (make_piece(3, am.PIECE_LENGTH, "", ("셋째 제안 문단입니다.",)), make_item(3, "막힌 제안", verdict="block", selectable=False, blocked_text="이 제안은 쓸 수 없어요", reasons=("이 제안은 쓸 수 없어요",))),
    )


def title_part(number=4):
    """제목 제안 — 후보 둘(라디오 줄)."""
    titles = ("제목 후보 가", "제목 후보 나")
    return make_piece(number, am.PIECE_TITLE, titles=titles), make_item(number, "제목 다듬기", titles=titles)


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

    def to_result(self, window, *parts, ask="", answer=ANSWER, focus=False, wait_summary=True, **reading):
        """체크 → (프롬프트) → `보완하기` → 답 붙여 넣기 → `답 읽기` → 결과 단계(요약이 끝날 때까지). `parts` 를 주면 가짜 공급자의 `read` 가 그 제안들로 읽기 결과를 돌려준다(`reading` 은 `reading_of` 의 이름 인자)."""
        if parts:
            self.fake.script["read"] = lambda spec: {"reading": reading_of(*parts, **reading)}
        card = self.turn_on(window)
        if ask:
            card.ask.setPlainText(ask)
            self.settle(4)
        card.run.click()
        self.wait_phase(window, "copy")
        card = self.card(window)
        card.paste.setPlainText(answer)
        self.settle(3)
        if focus:
            card.read_button.setFocus(Qt.OtherFocusReason)
        card.read_button.click()
        self.wait_phase(window, "result")
        if wait_summary:
            self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.summary_state(window) != "working", 10), "합친 글 요약이 끝나지 않았다")
            self.settle(4)
        return self.card(window)

    def summary_state(self, window):
        """결과 단계의 요약 상태(`None`·`working`·`ready`·`unknown`) — 결과 단계가 아니면 None."""
        summary = (window.state.assist.view().get("result") or {}).get("summary")
        return None if summary is None else summary.get("state")

    def wait_applied(self, window):
        """`이대로 사용` 이 끝나 편집기에 쓰이고 되돌릴 수 있는 상태가 될 때까지."""
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.assist.phase == "ready" and window.state.assist.has_snapshot(), 10), "적용되지 않았다")
        self.settle(4)

    def notice_texts(self, window):
        card = self.card(window)
        return [bar.text.plain_text() for bar in card.notice_box.findChildren(NoticeBar)] if card.notice_box.isVisibleTo(window) else []

    def dialog_keys(self, window):
        return {button.property("focus_key"): button for button in window.dialog.findChildren(QAbstractButton) if button.isVisibleTo(window.dialog) and button.property("focus_key")}

    def wait_store(self, window):
        ok = ui_offscreen.wait_until(self.app, lambda: not window.state.drafts.store_busy and window.state.drafts.store_pending is None, 10)
        self.settle()
        return ok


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

    def test_building_the_card_and_walking_to_the_result_and_the_apply_never_show_a_stray_top_level_window_nor_take_the_activation(self):
        """부모가 없는 틀(아직 레이아웃에 놓이기 전의 카드 틀·본문 카드)에 `setVisible(True)` 를 하면 그 틀이 최상위 창으로 떠서 깜빡이고 앱 창이 활성을 잃는다(운영 PC 에서는 보이는 창이다).
        그 뒤 키 시험·확인창 포커스가 모두 어긋난다 — 사건 하나(`Show`)를 직접 센다(활성 여부는 PC 가 바빠도 흔들릴 수 있어 거들 뿐이다)."""
        window = self.make()
        watch = WindowWatch()
        self.app.installEventFilter(watch)
        self.addCleanup(lambda: self.app.removeEventFilter(watch))
        self.assertTrue(window.isActiveWindow(), "시작할 때 앱 창은 활성이다")
        before = [top for top in QApplication.topLevelWidgets() if top.isVisible()]                  # 이 PC 의 한 프로세스에 이웃 모듈이 먼저 돌았으면 그 앱 창도 남아 있다 — 시작할 때 보이던 것을 기억한다
        self.open_candidate(window, "분야를 알 수 없는")
        self.make_button(window).click()
        self.assertTrue(self.wait_draft(window))
        self.settle(4)
        self.assertEqual(watch.shown, [], "초안 화면(카드 포함)을 만드는 동안 새 최상위 창이 뜨지 않는다")
        self.assertTrue(self.card(window).root.isVisibleTo(window), "카드는 놓인 뒤 함께 보인다(만드는 중에 보이기를 건너뛰어도 사라지지 않는다)")
        self.assertTrue(window.isActiveWindow(), "앱 창이 활성인 채다 — 다시 활성으로 만들 필요가 없다")
        card = self.to_result(window, *three_parts())
        self.assertEqual(watch.shown, [], "체크 → 보완하기 → 답 읽기 → 결과까지 걷는 동안에도")
        self.assertTrue(card.result_box.isVisibleTo(window))
        card.use_button.click()
        self.wait_applied(window)
        self.assertEqual(watch.shown, [], "`이대로 사용` 으로 적용한 뒤에도")
        visible = [top for top in QApplication.topLevelWidgets() if top.isVisible()]
        self.assertEqual([top for top in visible if top not in before], [], "새로 보이게 된 최상위 창이 없다 — 카드를 만들고 걷는 동안 늘어난 창은 0")
        self.assertIn(window, visible, "앱 창은 그대로 보인다")
        self.assertTrue(window.isActiveWindow())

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
            self.assertNotIn("<a ", label.text().lower(), "요청서 글이 살아 있는 링크 태그로 읽히지 않는다")      # 서식 글 라벨의 기본 상호작용 값(`LinksAccessibleByMouse`)은 링크가 없는 글에는 아무 일도 하지 않는다 — 링크 태그가 없다는 것이 지킬 일이다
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


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ResultTest(AssistBase):
    def test_the_result_folds_the_body_card_shows_the_two_columns_and_the_original_opens_and_closes_again(self):
        window = self.drafted()
        card = self.to_result(window)
        ui = self.ui(window)
        text = ui.editor.toPlainText()
        self.assertTrue(self.shown(card.result_box, window))
        self.assertFalse(self.shown(card.copy_box, window))
        self.assertFalse(self.shown(ui.body_card, window), "좌우 비교가 원래 글을 보여 주므로 본문 카드는 접힌다")
        self.assertTrue(self.shown(card.compare_box, window))
        self.assertEqual((card.left_title.plain_text(), card.right_title.plain_text()), (T["assist_left_title"], T["assist_right_title"]))
        self.assertIn(ADDED, self.texts(card.right_rows))
        self.assertNotIn(ADDED, self.texts(card.left_rows), "더한 문단은 오른쪽에만 있다")
        self.assertEqual(card.original_toggle.text(), T["assist_original_open"])
        card.original_toggle.click()
        self.settle(4)
        self.assertTrue(self.shown(ui.body_card, window))
        self.assertEqual(card.original_toggle.text(), T["assist_original_close"])
        self.assertEqual(ui.editor.toPlainText(), text, "펼치고 접는 것은 글을 바꾸지 않는다")
        card.original_toggle.click()
        self.settle(4)
        self.assertFalse(self.shown(ui.body_card, window))
        self.assertEqual(self.calls("prepare", "read", "ask", "check_merged"), ["prepare", "read"], "펼침·접음은 아무 일도 시작하지 않는다")

    def test_the_folded_body_stays_folded_when_the_screen_is_drawn_again(self):
        window = self.drafted()
        self.to_result(window)
        window.resize(1300, 800)
        self.settle(8)
        ui = self.ui(window)
        self.assertEqual(window.state.assist.phase, "result")
        self.assertFalse(self.shown(ui.body_card, window), "창 크기가 바뀌어 화면을 다시 그려도 결과 단계의 본문 카드는 접힌 채다")
        self.assertTrue(self.shown(self.card(window).result_box, window))
        self.assertTrue(self.shown(self.card(window).compare_box, window))

    def test_every_proposal_has_a_pick_box_with_its_verdict_word_and_a_blocked_one_is_off_with_its_reason(self):
        window = self.drafted()
        card = self.to_result(window, *three_parts(), counts_line="통과 1 · 확인 권장 1 · 막힘 1")
        boxes = card._pick_boxes
        self.assertEqual(sorted(boxes), [1, 2, 3])
        self.assertEqual([boxes[number].isChecked() for number in (1, 2, 3)], [True, False, False], "통과는 처음부터 고르고 확인 권장은 직접 골라야 하며 막힌 제안은 고를 수 없다")
        self.assertEqual([boxes[number].isEnabled() for number in (1, 2, 3)], [True, True, False])
        texts = self.texts(card.result_items)
        for word in ("통과", "확인 권장", "막힘", "이 제안은 쓸 수 없어요", "근거가 약해요", "확인이 필요해요", "첫째 제안 문단입니다.", "둘째 제안 문단입니다."):
            self.assertIn(word, texts)
        self.assertEqual(card.result_head.plain_text(), "통과 1 · 확인 권장 1 · 막힘 1")
        for number, box in boxes.items():
            self.assertEqual(box.property("focus_key"), f"assist-pick:{number}")
            self.assertIn(T["assist_tag_proposal"].format(number=number), box.accessibleName())
            self.assertTrue(box.accessibleName().startswith(T["assist_pick"] + " · "))
        tones = {label.plain_text(): label.property("tone") for label in card.result_items.findChildren(UI.Label) if label.plain_text() in ("통과", "확인 권장", "막힘")}
        self.assertEqual(tones, {"통과": "green", "확인 권장": "orange", "막힘": "red"}, "관문 결과는 낱말이 늘 함께 있고 색은 거들 뿐이다")

    def test_ticking_boxes_redraws_only_the_card_and_measures_the_merged_text_again_once_per_change(self):
        window = self.drafted()
        card = self.to_result(window, *three_parts())
        page, ui = window.screen_widget, self.ui(window)
        editor, text = ui.editor, ui.editor.toPlainText()
        box1, box2 = card._pick_boxes[1], card._pick_boxes[2]
        self.assertTrue(card.use_button.isEnabled())
        count = len(self.calls("summarize"))
        box2.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: len(self.calls("summarize")) == count + 1, 5), "고른 제안이 바뀌면 합친 글을 한 번 다시 잰다")
        self.settle(4)
        self.assertTrue(box2.isChecked())
        self.assertIs(window.screen_widget, page, "화면 전체를 다시 그리지 않는다")
        self.assertIs(self.ui(window), ui)
        self.assertIs(self.ui(window).editor, editor)
        self.assertIs(self.card(window)._pick_boxes[2], box2, "같은 상자가 그대로다(포커스·눌림이 그대로)")
        self.assertIn("둘째 제안 문단입니다.", self.texts(card.right_rows))
        box1.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: len(self.calls("summarize")) == count + 2, 5))
        self.settle(4)
        self.assertNotIn("첫째 제안 문단입니다.", self.texts(card.right_rows))
        box2.click()
        self.settle(6)
        self.assertEqual(len(self.calls("summarize")), count + 2, "고른 제안이 없으면 잴 글이 없다")
        self.assertIsNone(self.summary_state(window))
        self.assertFalse(card.use_button.isEnabled(), "고른 제안이 없으면 `이대로 사용` 은 꺼진다")
        self.assertEqual(card.use_why.plain_text(), T["assist_use_none"])
        self.assertTrue(self.shown(card.use_why, window))
        self.assertFalse(self.shown(card.compare_box, window), "바뀐 곳이 없으면 비교를 그리지 않는다")
        self.assertFalse(self.shown(card.summary_box, window))
        self.assertEqual(self.calls("prepare", "read", "ask", "check_merged"), ["prepare", "read"])
        self.assertEqual(editor.toPlainText(), text, "고르는 것은 편집기를 바꾸지 않는다")

    def test_the_summary_shows_the_working_line_then_the_lines_and_the_failure_line_when_it_cannot_measure(self):
        hold = threading.Event()
        self.addCleanup(hold.set)
        self.fake.holds["summarize"] = hold
        window = self.drafted()
        card = self.to_result(window, *three_parts(), wait_summary=False)
        self.assertTrue(self.shown(card.summary_box, window))
        self.assertEqual(self.texts(card.summary_box), {T["assist_checking"]}, "재는 동안은 그 말뿐이다")
        self.fake.script["summarize"] = lambda spec: {"title": "이런 부분이 보완됐어요", "lines": [{"metric": 1, "text": "분량이 늘었어요.", "kind": "up"}, {"metric": 2, "text": "소제목이 생겼어요.", "kind": "up"}],
                                                      "worse_title": "이런 부분은 나빠졌어요", "worse": [{"metric": 3, "text": "문장이 길어졌어요.", "kind": "down"}], "skipped": "비슷함은 재지 못했어요", "none": False}
        hold.set()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.summary_state(window) == "ready", 5))
        self.settle(4)
        self.assertEqual(self.texts(card.summary_box), {"이런 부분이 보완됐어요", "· 분량이 늘었어요.", "· 소제목이 생겼어요.", "이런 부분은 나빠졌어요", "· 문장이 길어졌어요.", "비슷함은 재지 못했어요"})
        tones = {label.plain_text(): label.property("tone") for label in card.summary_box.findChildren(UI.Label)}
        self.assertEqual((tones["이런 부분은 나빠졌어요"], tones["· 문장이 길어졌어요."]), ("orange", "orange"), "나빠진 곳은 낱말로 먼저 말하고 색은 거든다")
        self.fake.errors["summarize"] = RuntimeError("잴 수 없음")
        card._pick_boxes[2].click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.summary_state(window) == "unknown", 5))
        self.settle(4)
        self.assertEqual(self.texts(card.summary_box), {T["assist_check_failed"]}, "못 쟀으면 못 쟀다는 말뿐이다")
        self.assertTrue(card.use_button.isEnabled(), "요약을 못 재도 `이대로 사용` 은 막지 않는다 — 합친 글 점검은 따로 한다")

    def test_title_proposals_are_radio_rows_and_pressing_the_chosen_one_again_clears_the_choice(self):
        window = self.drafted()
        card = self.to_result(window, three_parts()[0], title_part(2))
        rows = card._title_rows[2]
        self.assertEqual(len(rows), 2)
        self.assertNotIn(2, card._pick_boxes, "제목 제안에는 상자가 없고 후보 줄뿐이다")
        names = ("제목 후보 가", "제목 후보 나")
        for index, (row, mark) in enumerate(rows):
            self.assertEqual(row.property("focus_key"), f"assist-title:2:{index}")
            self.assertEqual(row.accessibleName(), f"{T['assist_tag_proposal'].format(number=2)} · {names[index]}")
            self.assertEqual(mark.plain_text(), "○")
            self.assertFalse(row.property("selected"))
        self.assertFalse(self.shown(card.title_after, window), "아직 후보를 고르지 않았다")
        QTest.keyClick(rows[1][0], Qt.Key_Space)
        self.settle(4)
        rows = card._title_rows[2]
        self.assertEqual([mark.plain_text() for _row, mark in rows], ["○", "●"], "라디오 모양 — 하나만 고른다(색만으로 알리지 않는다)")
        self.assertEqual([bool(row.property("selected")) for row, _mark in rows], [False, True])
        self.assertEqual((rows[0][0].accessibleDescription(), rows[1][0].accessibleDescription()), ("", T["drf_pick_selected"]))
        self.assertTrue(self.shown(card.title_after, window))
        self.assertEqual(card.title_after.plain_text(), f"{T['assist_tag_new']} · 제목 후보 나")
        QTest.keyClick(rows[0][0], Qt.Key_Return)
        self.settle(4)
        rows = card._title_rows[2]
        self.assertEqual([mark.plain_text() for _row, mark in rows], ["●", "○"], "다른 후보를 고르면 옮겨 간다")
        self.assertEqual(card.title_after.plain_text(), f"{T['assist_tag_new']} · 제목 후보 가")
        QTest.keyClick(rows[0][0], Qt.Key_Space)
        self.settle(4)
        rows = card._title_rows[2]
        self.assertEqual([mark.plain_text() for _row, mark in rows], ["○", "○"], "고른 후보를 다시 누르면 고르기를 푼다")
        self.assertFalse(self.shown(card.title_after, window))
        item = window.state.assist.view()["result"]["items"][1]
        self.assertEqual((item["checked"], item["choice"]), (False, None))

    def test_with_only_blocked_proposals_use_is_off_with_its_reason_and_extra_and_undo_stay(self):
        window = self.drafted()
        card = self.to_result(window, (make_piece(1, am.PIECE_LENGTH, "", ("셋째 제안 문단입니다.",)), make_item(1, "막힌 제안", verdict="block", selectable=False, blocked_text="이 제안은 쓸 수 없어요")))
        self.assertIsNone(self.summary_state(window))
        self.assertFalse(card.use_button.isEnabled())
        self.assertTrue(self.shown(card.use_why, window))
        self.assertEqual(card.use_why.plain_text(), T["assist_use_none"])
        self.assertTrue(card.extra_button.isEnabled(), "막힌 제안만 있어도 `추가 보완` 과 `되돌리기`(결과 버리기)는 남는다")
        self.assertTrue(card.result_undo.isEnabled())
        self.assertFalse(self.shown(card.compare_box, window))
        self.assertFalse(self.shown(card.summary_box, window))
        card.use_button.click()
        self.settle(3)
        self.assertEqual(self.calls("check_merged"), [], "꺼진 단추는 아무것도 시작하지 않는다")

    def test_html_in_the_answer_is_shown_as_characters(self):
        window = self.drafted()
        part = (make_piece(1, am.PIECE_LENGTH, "", ("첫째 제안 문단입니다.",)), make_item(1, "분량 채우기", short=(ATTACK,), reasons=(ATTACK + " 이유",), preview=(ATTACK,)))
        card = self.to_result(window, part)
        shown = [label for label in card.result_box.findChildren(QLabel) if html.escape(ATTACK) in label.text()]
        self.assertGreaterEqual(len(shown), 3, "짧은 말·이유·미리 보기 줄이 모두 글자 그대로 보인다")
        for label in card.result_box.findChildren(QLabel):
            self.assertFalse(label.openExternalLinks(), "결과 화면의 글에는 링크로 여는 길이 없다")
            for tag in ("<b>", "<a ", "<img"):
                self.assertNotIn(tag, label.text().lower(), f"살아 있는 {tag} 태그가 있다: {label.text()[:60]}")
        self.assertEqual(card.result_box.findChildren(QTextEdit), [], "서식 글을 읽는 칸(QTextEdit·QTextBrowser)은 결과 화면에 없다")
        self.assertEqual(self.opened, [], "링크를 열지 않았다")

    def test_every_stop_of_the_result_step_is_named_unique_and_in_the_tab_chain(self):
        window = self.drafted()
        card = self.to_result(window, *three_parts(), title_part(4))
        ui = self.ui(window)
        stops = ui.stops
        self.assertEqual(len(stops), len({id(stop) for stop in stops}))
        for stop in stops:
            self.assertTrue(stop.accessibleName(), type(stop).__name__)
        required = [card.original_toggle, card._pick_boxes[1], card._pick_boxes[2], card._pick_boxes[3], card._title_rows[4][0][0], card._title_rows[4][1][0], card.use_button, card.extra_button, card.result_undo]
        positions = [stops.index(widget) for widget in required]
        self.assertEqual(positions, sorted(positions), "읽는 순서 — 원래 글 펼치기 → 제안 줄 → `이대로 사용` → `추가 보완` → `되돌리기`")
        self.assertLess(stops.index(ui.editor), positions[0])
        self.assertLess(positions[-1], stops.index(ui.inspect_button))
        keys = [widget.property("focus_key") for widget in card.root.findChildren(QWidget) if widget.property("focus_key") and widget.isVisibleTo(window)]
        self.assertEqual(len(keys), len(set(keys)), "포커스 열쇠는 겹치지 않는다")
        for widget in card.root.findChildren(QAbstractButton):
            if widget.isVisibleTo(window):
                self.assertTrue(widget.accessibleName(), widget.property("focus_key"))

    def test_the_focus_goes_to_the_first_pick_box_when_the_result_opens_and_stays_on_a_ticked_box(self):
        window = self.drafted()
        self.activate(window)
        self.assertTrue(window.isActiveWindow())
        card = self.to_result(window, *three_parts(), focus=True)
        box1, box2 = card._pick_boxes[1], card._pick_boxes[2]
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: QApplication.focusWidget() is box1, 3), "`답 읽기` 가 사라지면 포커스는 첫 상자로 간다(바로 `이대로 사용` 에 닿지 않게)")
        box2.setFocus(Qt.OtherFocusReason)
        QTest.keyClick(box2, Qt.Key_Space)
        self.settle(6)
        self.assertTrue(box2.isChecked())
        self.assertIs(self.card(window)._pick_boxes[2], box2)
        self.assertIs(QApplication.focusWidget(), box2, "고르는 동안 포커스가 그 상자에 남는다")


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ApplyTest(AssistBase):
    def test_use_writes_the_merged_text_into_the_editor_once_keeps_the_screen_and_shows_the_applied_row(self):
        window = self.drafted()
        card = self.to_result(window)
        page, ui = window.screen_widget, self.ui(window)
        editor, before, title_before = ui.editor, ui.editor.toPlainText(), ui.title.text()
        card.use_button.click()
        self.wait_applied(window)
        self.assertEqual(self.calls("check_merged"), ["check_merged"], "합친 글 점검은 한 번")
        after = editor.toPlainText()
        self.assertNotEqual(after, before)
        self.assertIn(ADDED, after)
        self.assertEqual(after, window.state.drafts.body, "칸의 글이 컨트롤러의 글과 같다")
        self.assertEqual(ui.title.text(), title_before)
        self.assertIs(window.screen_widget, page, "화면 전체를 다시 그리지 않는다")
        self.assertIs(self.ui(window).editor, editor)
        status = window.state.drafts.editor_status()
        self.assertEqual((ui.count.plain_text(), ui.edit.plain_text()), (status["count_text"], status["edit_text"]), "글자 수·고친 정도 줄이 따라간다")
        card = self.card(window)
        self.assertFalse(self.shown(card.result_box, window))
        self.assertTrue(self.shown(ui.body_card, window), "적용하면 본문 카드가 다시 펼쳐진다")
        self.assertTrue(self.shown(card.badge, window))
        self.assertTrue(self.shown(card.undo_button, window))
        self.assertEqual(self.notice_texts(window), [T["assist_applied"]])
        self.assertNotEqual(window.state.assist.card_state, av.CARD_STALE, "코드로 쓴 글은 사용자가 친 글이 아니라 '낡음' 을 켜지 않는다")
        self.assertEqual(self.calls("prepare", "read", "ask"), ["prepare", "read"], "적용은 AI 를 다시 부르지 않는다")

    def test_after_the_apply_the_focus_goes_to_the_editor_when_it_was_in_the_card(self):
        window = self.drafted()
        self.activate(window)
        self.assertTrue(window.isActiveWindow())
        card = self.to_result(window)
        card.use_button.setFocus(Qt.OtherFocusReason)
        card.use_button.click()
        self.wait_applied(window)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: QApplication.focusWidget() is self.ui(window).editor, 3), "사라진 `이대로 사용` 자리에서 바뀐 글로 간다")

    def test_a_changed_text_drops_the_result_and_writes_nothing(self):
        window = self.drafted()
        card = self.to_result(window)
        ui = self.ui(window)
        editor = self.edit_body(window, "\n\n내가 따로 쓴 문단이에요.")
        mine = editor.toPlainText()
        card.use_button.click()
        self.settle(6)
        self.assertEqual(self.calls("check_merged"), [], "낡은 결과는 점검도 하지 않는다")
        self.assertEqual(editor.toPlainText(), mine)
        self.assertNotIn(ADDED, window.state.drafts.body)
        self.assertEqual(window.state.assist.phase, "ready")
        self.assertIn(T["assist_stale"], self.notice_texts(window))
        self.assertFalse(self.shown(self.card(window).result_box, window))
        self.assertTrue(self.shown(ui.body_card, window))
        self.assertFalse(window.state.assist.has_snapshot())

    def test_a_refused_merge_check_shows_the_message_and_leaves_the_editor_alone_and_the_direct_edit_button_opens_the_folded_body(self):
        text = "합친 글에 막힌 곳이 있어서 쓰지 않았어요."
        self.fake.script["check_merged"] = lambda spec: {"ok": False, "message": {"code": "markup", "text": text, "actions": [{"key": "edit", "text": "직접 고치기"}], "where": None}}
        window = self.drafted()
        card = self.to_result(window)
        ui = self.ui(window)
        before = ui.editor.toPlainText()
        card.use_button.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.card(window).result_message.isVisibleTo(window), 10))
        self.settle(4)
        card = self.card(window)
        self.assertEqual(card.result_message.plain_text(), text)
        self.assertEqual([button.text() for button in card.result_message_buttons], ["직접 고치기"])
        self.assertEqual(self.calls("check_merged"), ["check_merged"])
        self.assertEqual(ui.editor.toPlainText(), before)
        self.assertEqual(window.state.assist.phase, "result")
        self.assertTrue(card.use_button.isEnabled())
        self.assertFalse(self.shown(ui.body_card, window))
        card.result_message_buttons[0].click()
        self.settle(4)
        self.assertTrue(self.shown(ui.body_card, window), "`직접 고치기` 가 아무 일도 안 하는 단추가 되지 않게 접힌 본문을 먼저 펼친다")
        self.assertEqual(window.state.assist.phase, "result", "결과는 그대로다")
        self.assertEqual(ui.editor.toPlainText(), before)

    def test_cancelling_the_merge_check_returns_to_the_result_and_writes_nothing(self):
        window = self.drafted()
        card = self.to_result(window)
        ui = self.ui(window)
        before = ui.editor.toPlainText()
        hold = threading.Event()
        self.addCleanup(hold.set)
        self.fake.holds["check_merged"] = hold
        card.use_button.click()
        self.wait_phase(window, "working")
        card = self.card(window)
        self.assertTrue(self.shown(card.working_box, window))
        self.assertEqual(card.working_text.plain_text(), T["assist_applying"])
        card.working_cancel.click()
        self.wait_phase(window, "result")
        card = self.card(window)
        self.assertEqual(ui.editor.toPlainText(), before)
        self.assertFalse(window.state.assist.has_snapshot())
        self.assertTrue(self.shown(card.result_box, window))
        self.assertTrue(card.use_button.isEnabled())

    def test_a_title_proposal_changes_the_title_field_too_and_undo_restores_both(self):
        window = self.drafted()
        card = self.to_result(window, three_parts()[0], title_part(2))
        ui = self.ui(window)
        title_before, body_before = ui.title.text(), ui.editor.toPlainText()
        QTest.keyClick(card._title_rows[2][1][0], Qt.Key_Space)
        self.settle(4)
        card.use_button.click()
        self.wait_applied(window)
        self.assertEqual((ui.title.text(), window.state.drafts.title), ("제목 후보 나", "제목 후보 나"))
        self.assertIn("첫째 제안 문단입니다.", ui.editor.toPlainText())
        self.card(window).undo_button.click()
        self.settle(6)
        self.assertEqual((ui.title.text(), ui.editor.toPlainText()), (title_before, body_before))
        self.assertEqual((window.state.drafts.title, window.state.drafts.body), (title_before, body_before))
        self.assertFalse(window.state.assist.has_snapshot())


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ExtraAndUndoTest(AssistBase):
    def test_extra_keeps_the_prompt_asks_for_nothing_by_itself_and_the_next_request_starts_from_the_confirmed_text(self):
        window = self.drafted()
        ask = "표를 더해 주세요"
        card = self.to_result(window, ask=ask)
        ui = self.ui(window)
        before = ui.editor.toPlainText()
        card.extra_button.click()
        self.wait_phase(window, "ready")
        card = self.card(window)
        self.assertEqual(card.ask.toPlainText(), ask, "프롬프트 글이 남는다")
        self.assertTrue(self.shown(card.run_box, window))
        self.assertEqual(card.run.text(), self.fake.constants["label_extra"])
        self.assertEqual(self.calls("prepare", "read", "ask", "check_merged"), ["prepare", "read"], "`추가 보완` 단추는 요청서를 만들지 않는다 — 다음 단추가 만든다")
        self.assertEqual(ui.editor.toPlainText(), before, "편집기는 아직 안 바뀐다")
        self.assertTrue(self.shown(ui.body_card, window))
        card.run.click()
        self.wait_phase(window, "copy")
        spec = self.fake.last("prepare").spec
        self.assertEqual((spec["ask"], spec["round"]), (ask, 2))
        self.assertIn(ADDED, spec["snapshot"]["body"], "다음 요청서는 확정한 글에서 만든다")
        self.assertNotIn(ADDED, ui.editor.toPlainText(), "편집기는 이 단추로도 바뀌지 않는다")

    def test_extra_puts_the_focus_in_the_prompt_box_at_the_end_of_its_text(self):
        window = self.drafted()
        self.activate(window)
        self.assertTrue(window.isActiveWindow())
        ask = "표를 더해 주세요"
        card = self.to_result(window, ask=ask)
        card.extra_button.setFocus(Qt.OtherFocusReason)
        card.extra_button.click()
        self.wait_phase(window, "ready")
        card = self.card(window)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: QApplication.focusWidget() is card.ask, 3), "프롬프트 칸이 다시 열리면 포커스는 그 칸으로 간다")
        self.assertEqual(card.ask.textCursor().position(), len(ask), "커서는 글 끝에 있어 바로 덧붙여 쓸 수 있다")

    def test_after_the_last_round_extra_is_off_with_the_reason(self):
        window = self.drafted()
        card = self.to_result(window)
        rounds = self.fake.constants["max_rounds"]
        for _ in range(rounds - 1):
            self.assertTrue(card.extra_button.isEnabled())
            card.extra_button.click()
            self.wait_phase(window, "ready")
            card = self.card(window)
            card.run.click()
            self.wait_phase(window, "copy")
            card = self.card(window)
            card.paste.setPlainText(ANSWER)
            self.settle(3)
            card.read_button.click()
            self.wait_phase(window, "result")
            self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.summary_state(window) != "working", 10))
            self.settle(4)
            card = self.card(window)
        self.assertFalse(card.extra_button.isEnabled())
        self.assertTrue(self.shown(card.extra_why, window))
        self.assertEqual(card.extra_why.plain_text(), SENTENCES["rounds_exhausted"]["text"])
        self.assertTrue(card.result_undo.isEnabled())
        self.assertEqual(self.calls("prepare"), ["prepare"] * rounds)

    def test_undo_in_the_result_step_discards_the_result_and_the_applied_row_has_no_second_undo_button(self):
        window = self.drafted()
        card = self.to_result(window)
        ui = self.ui(window)
        before = ui.editor.toPlainText()
        card.result_undo.click()
        self.wait_phase(window, "ready")
        card = self.card(window)
        self.assertEqual(ui.editor.toPlainText(), before)
        self.assertFalse(self.shown(card.result_box, window))
        self.assertTrue(self.shown(card.run_box, window))
        self.assertTrue(self.shown(ui.body_card, window))
        self.assertEqual(self.calls("check_merged"), [])
        self.assertFalse(self.shown(card.undo_button, window), "적용한 적이 없으면 글을 되돌리는 단추는 없다")
        card.run.click()
        self.wait_phase(window, "copy")
        card = self.card(window)
        card.paste.setPlainText(ANSWER)
        self.settle(3)
        card.read_button.click()
        self.wait_phase(window, "result")
        self.settle(4)
        self.card(window).use_button.click()
        self.wait_applied(window)
        applied = ui.editor.toPlainText()
        self.assertNotEqual(applied, before)
        card = self.card(window)
        card.run.click()
        self.wait_phase(window, "copy")
        card = self.card(window)
        card.paste.setPlainText(ANSWER)
        self.settle(3)
        card.read_button.click()
        self.wait_phase(window, "result")
        self.settle(4)
        card = self.card(window)
        self.assertTrue(self.shown(card.badge, window), "`AI 반영함` 칩은 남는다")
        self.assertFalse(self.shown(card.undo_button, window), "결과 단계에는 `되돌리기` 가 하나뿐이다(결과 버리기) — 같은 이름의 단추가 둘이면 어느 쪽이 글을 되돌리는지 헷갈린다")
        self.assertTrue(self.shown(card.result_undo, window))
        card.result_undo.click()
        self.wait_phase(window, "ready")
        card = self.card(window)
        self.assertEqual(ui.editor.toPlainText(), applied, "결과를 버려도 이미 반영한 글은 그대로다")
        self.assertTrue(self.shown(card.undo_button, window), "글을 되돌리는 단추는 결과를 버린 뒤에 다시 보인다")
        card.undo_button.click()
        self.settle(6)
        self.assertEqual(ui.editor.toPlainText(), before)

    def test_undo_after_an_apply_restores_the_text_at_once_when_nothing_was_typed_after(self):
        window = self.drafted()
        card = self.to_result(window)
        ui = self.ui(window)
        before = ui.editor.toPlainText()
        card.use_button.click()
        self.wait_applied(window)
        self.card(window).undo_button.click()
        self.settle(6)
        card = self.card(window)
        self.assertFalse(window.dialog.is_open, "손으로 더 고치지 않았으면 묻지 않는다")
        self.assertEqual((ui.editor.toPlainText(), window.state.drafts.body), (before, before))
        self.assertFalse(window.state.assist.has_snapshot())
        self.assertFalse(self.shown(card.undo_button, window))
        self.assertFalse(self.shown(card.badge, window))
        self.assertEqual(self.notice_texts(window), [T["assist_undone"]])
        self.assertIs(self.ui(window).editor, ui.editor)

    def test_undo_after_hand_edits_asks_first_stay_keeps_them_and_undo_restores_the_text_before_the_apply(self):
        window = self.drafted()
        card = self.to_result(window)
        ui = self.ui(window)
        before = ui.editor.toPlainText()
        card.use_button.click()
        self.wait_applied(window)
        editor = self.edit_body(window, "\n\n내가 더 쓴 문단이에요.")
        mine = editor.toPlainText()
        self.card(window).undo_button.click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        keys = self.dialog_keys(window)
        self.assertEqual(sorted(keys), ["dialog-stay", "dialog-undo"])
        self.assertIs(window.dialog_default, keys["dialog-stay"], "처음 포커스는 `계속 쓰기`")
        self.assertIn(T["assist_undo_confirm_body"], self.texts(window.dialog))
        self.assertEqual(editor.toPlainText(), mine, "묻는 동안 글은 그대로다")
        keys["dialog-stay"].click()
        self.settle(3)
        self.assertEqual((window.dialog.is_open, editor.toPlainText(), window.state.assist.has_snapshot()), (False, mine, True))
        self.card(window).undo_button.click()
        self.settle(3)
        self.assertTrue(window.dialog.is_open)
        QTest.keyClick(window, Qt.Key_Escape)
        self.settle(3)
        self.assertEqual((window.dialog.is_open, editor.toPlainText(), window.state.assist.has_snapshot()), (False, mine, True), "닫아도 아무것도 안 바뀐다")
        self.card(window).undo_button.click()
        self.settle(3)
        self.dialog_keys(window)["dialog-undo"].click()
        self.settle(6)
        self.assertEqual((editor.toPlainText(), window.state.drafts.body), (before, before), "고른 뒤에는 AI 를 반영하기 전 글로 간다")
        self.assertFalse(window.state.assist.has_snapshot())


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class SaveAndLeaveTest(AssistBase):
    def applied(self):
        fake = qs.provider()
        window = self.drafted(drafts_provider=fake)
        card = self.to_result(window)
        card.use_button.click()
        self.wait_applied(window)
        return window, fake

    def ends_with_sentence(self, window):
        sentence = SENTENCES["save_confirm"]["text"]
        return any(text.endswith(sentence) for text in self.texts(window.dialog))

    def test_saving_after_an_apply_asks_first_stay_does_not_save_and_save_saves_and_removes_the_undo(self):
        window, fake = self.applied()
        ui = self.ui(window)
        self.button(window, "act:save").click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        keys = self.dialog_keys(window)
        self.assertEqual(sorted(keys), ["dialog-save", "dialog-stay"])
        self.assertIs(window.dialog_default, keys["dialog-save"], "처음 포커스는 `저장`")
        self.assertIn(SENTENCES["save_confirm"]["text"], self.texts(window.dialog), "본문은 문장 그대로다")
        self.assertEqual(len(fake.save_calls), 0, "묻는 동안은 저장하지 않는다")
        keys["dialog-stay"].click()
        self.settle(4)
        self.assertEqual((window.dialog.is_open, len(fake.save_calls), window.state.assist.has_snapshot()), (False, 0, True))
        self.button(window, "act:save").click()
        self.settle(4)
        self.dialog_keys(window)["dialog-save"].click()
        self.assertTrue(self.wait_store(window))
        self.assertEqual(len(fake.save_calls), 1)
        card = self.card(window)
        self.assertFalse(window.state.assist.has_snapshot(), "저장하면 되돌릴 수 없다")
        self.assertFalse(self.shown(card.undo_button, window))
        self.assertTrue(self.shown(card.badge, window), "`AI 반영함` 칩은 세션이 끝날 때까지 남는다")
        self.edit_body(window)
        self.button(window, "act:save").click()
        self.assertTrue(self.wait_store(window))
        self.assertEqual((len(fake.save_calls), window.dialog.is_open), (2, False), "되돌릴 것이 없으면 묻지 않는다")
        self.assertIs(self.ui(window), ui)

    def test_ctrl_s_asks_the_same_question(self):
        window, fake = self.applied()
        self.activate(window)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(sorted(self.dialog_keys(window)), ["dialog-save", "dialog-stay"])
        self.assertEqual(len(fake.save_calls), 0)
        QTest.keyClick(window, Qt.Key_Escape)
        self.settle(3)
        self.assertEqual((window.dialog.is_open, len(fake.save_calls), window.state.assist.has_snapshot()), (False, 0, True))

    def test_the_leave_and_close_dialogs_end_with_the_save_confirm_sentence_while_an_undo_exists(self):
        window, fake = self.applied()
        window.go("topics")
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        self.assertTrue(self.ends_with_sentence(window), self.texts(window.dialog))
        self.assertEqual(sorted(self.dialog_keys(window)), ["dialog-discard", "dialog-save", "dialog-stay"], "단추·흐름은 그대로다")
        self.dialog_keys(window)["dialog-stay"].click()
        self.settle(3)
        self.assertEqual(window.state.page, "drafts")
        self.assertFalse(window.close())
        self.settle(3)
        self.assertTrue(window.dialog.is_open)
        self.assertTrue(self.ends_with_sentence(window), self.texts(window.dialog))
        self.assertEqual(sorted(self.dialog_keys(window)), ["dialog-discard", "dialog-save", "dialog-stay"])
        self.dialog_keys(window)["dialog-stay"].click()
        self.settle(3)
        self.assertEqual(len(fake.save_calls), 0)

    def test_the_leave_dialog_is_unchanged_when_only_the_user_edited_the_text(self):
        window = self.drafted(drafts_provider=qs.provider())
        self.edit_body(window)
        window.go("topics")
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        self.assertFalse(self.ends_with_sentence(window), "AI 를 반영한 적이 없으면 문장은 없다")
        self.assertEqual(sorted(self.dialog_keys(window)), ["dialog-discard", "dialog-save", "dialog-stay"])


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class DirectBase(AssistBase):
    """켠 세계 — 가짜 공급자의 `available` 이 참이라 `보완하기` 한 번이 요청서를 만들고 AI 를 한 번 부른다(복사 단계가 없다). `hold()` 는 `ask` 호출을 붙들어 두고(진행 표시·취소를 보려고) `gate` 로 푼다."""

    def setUp(self):
        super().setUp()
        self.fake = FakeAssistProvider(available=True)
        self.gate = threading.Event()
        self.addCleanup(self.gate.set)

    def turn_on(self, window):
        """이미 켜져 있으면 다시 누르지 않는다(체크는 누를 때마다 뒤집힌다) — 꺼져 있으면 사용자처럼 눌러 켠다."""
        if window.state.assist.prefs["on"]:
            return self.card(window)
        return super().turn_on(window)

    def hold(self, honor_cancel=True):
        """`ask` 가 불린 채 열려 있게 한다. `honor_cancel` 이 거짓이면 취소 신호를 읽지 못하는 공급자처럼 문이 열릴 때까지 기다린다(늦게 온 답을 버리는 시험용)."""
        if honor_cancel:
            self.fake.holds["ask"] = self.gate
        else:
            gate = self.gate
            self.fake.script["ask"] = lambda spec: (gate.wait(10), {"reading": default_reading(spec["request"])})[1]

    def start_call(self, window):
        """체크 → `보완하기` 한 번 → AI 에게 부탁하는 중(`ask` 가 불려 열려 있는 동안)까지."""
        card = self.turn_on(window)
        card.run.click()
        board = window.state.assist
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.calls("ask") == ["ask"] and (board.work or {}).get("what") == "ask", 10), "AI 에게 부탁하는 중이 되지 않았다")
        self.settle(4)
        return self.card(window)

    def to_direct_result(self, window):
        """체크 → `보완하기` 한 번 → 결과 단계(요약이 끝날 때까지) — 직접 길은 붙여 넣기도 `답 읽기` 도 없다."""
        card = self.turn_on(window)
        card.run.click()
        self.wait_phase(window, "result")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.summary_state(window) != "working", 10), "합친 글 요약이 끝나지 않았다")
        self.settle(4)
        return self.card(window)

    def editor_text(self, window):
        return self.ui(window).editor.toPlainText()

    def wait_idle(self, window):
        board = window.state.assist
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: not board.runner.running(av.RUN_KEY), 5), "도는 호출이 끝나지 않았다")
        self.settle(6)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class DirectRoadTest(DirectBase):
    def test_one_click_goes_from_the_button_to_the_result_with_one_request_one_call_and_no_copy_step(self):
        window = self.drafted()
        text = self.editor_text(window)
        card = self.to_direct_result(window)
        self.assertEqual(self.calls("prepare", "ask", "read", "recheck"), ["prepare", "ask"], "한 번 눌렀다 — 요청서 한 번·AI 한 번이고 복사도 읽기도 없다")
        self.assertIsNot(self.fake.last("ask").thread, threading.current_thread(), "AI 는 작업 스레드에서만 부른다")
        self.assertFalse(self.shown(card.copy_box, window), "직접 길에는 복사 단계가 없다")
        self.assertTrue(self.shown(card.result_box, window))
        self.assertTrue(card.use_button.isEnabled())
        self.assertEqual(self.copied, [], "클립보드는 건드리지 않는다")
        self.assertEqual(self.editor_text(window), text, "결과는 `이대로 사용` 을 누르기 전까지 글에 들어가지 않는다")
        self.assertFalse(window._assist_timer.isActive(), "결과가 뜨면 진행 틱은 꺼진다")

    def test_the_whole_direct_road_runs_from_the_card_use_writes_the_text_and_undo_restores_it(self):
        window = self.drafted()
        text = self.editor_text(window)
        card = self.turn_on(window)
        card.ask.setPlainText("표를 더해 주세요")
        self.settle(4)
        card.run.click()
        self.wait_phase(window, "result")
        self.assertEqual(self.fake.last("prepare").spec["ask"], "표를 더해 주세요", "프롬프트는 요청서를 만들 때 한 번 실린다")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.summary_state(window) != "working", 10))
        self.settle(4)
        self.card(window).use_button.click()
        self.wait_applied(window)
        self.assertIn(ADDED, self.editor_text(window))
        self.assertEqual(self.calls("ask"), ["ask"], "적용은 AI 를 다시 부르지 않는다")
        self.card(window).undo_button.click()
        self.settle(6)
        self.assertEqual((self.editor_text(window), self.calls("ask")), (text, ["ask"]))

    def test_the_calling_line_counts_one_second_per_tick_and_the_one_single_shot_timer_is_on_only_during_the_call(self):
        window = self.drafted()
        timer = window._assist_timer
        self.assertTrue(timer.isSingleShot())
        self.assertEqual(timer.interval(), 1000, "1초 단발 틱")
        self.assertFalse(timer.isActive(), "부르는 중이 아니면 꺼져 있다")
        timer.setInterval(600000)                                                    # 시험 동안 진짜 틱이 끼어들지 않게 — 틱은 아래에서 한 번씩 직접 울린다
        self.hold()
        card = self.start_call(window)
        self.assertTrue(self.shown(card.working_box, window))
        self.assertEqual(card.working_text.plain_text(), T["assist_calling"].format(seconds=0))
        self.assertEqual(card.working_cancel.text(), T["assist_cancel"])
        self.assertTrue(timer.isActive(), "AI 에게 부탁하는 동안에만 켜진다")
        for seconds in (1, 2, 3):
            timer.timeout.emit()
            self.settle(2)
            self.assertEqual(self.card(window).working_text.plain_text(), T["assist_calling"].format(seconds=seconds))
        self.assertEqual(self.calls("prepare", "ask"), ["prepare", "ask"], "틱은 아무것도 부르지 않는다")
        self.gate.set()
        self.wait_phase(window, "result")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.summary_state(window) != "working", 10))
        self.settle(4)
        self.assertFalse(timer.isActive(), "답이 오면 꺼진다")
        before = window.state.assist.view()
        timer.timeout.emit()                                                         # 지나간 틱 하나 — 아무 일도 없다
        self.settle(2)
        self.assertEqual(window.state.assist.view(), before)

    def test_a_real_tick_of_the_timer_adds_one_second_to_the_calling_line(self):
        window = self.drafted()
        window._assist_timer.setInterval(20)
        self.hold()
        card = self.start_call(window)
        board = window.state.assist
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: (board.work or {}).get("seconds", 0) >= 2, 10), "진짜 타이머가 한 번에 한 초씩 올린다")
        self.settle(4)
        prefix = T["assist_calling"].split("{seconds}")[0]
        self.assertTrue(self.card(window).working_text.plain_text().startswith(prefix))
        self.assertNotEqual(self.card(window).working_text.plain_text(), T["assist_calling"].format(seconds=0))
        self.assertEqual(self.calls("prepare", "ask"), ["prepare", "ask"], "틱은 아무것도 부르지 않는다")
        self.gate.set()
        self.wait_phase(window, "result")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: not window._assist_timer.isActive(), 3), "답이 오면 꺼진다")

    def test_the_timer_is_off_in_every_other_step_and_a_stray_tick_changes_nothing(self):
        window = self.drafted()
        timer = window._assist_timer
        board = window.state.assist
        card = self.turn_on(window)
        before = board.view()
        self.assertFalse(timer.isActive())
        timer.timeout.emit()
        self.settle(2)
        self.assertEqual(board.view(), before, "준비 단계의 틱은 아무것도 바꾸지 않는다")
        card = self.to_direct_result(window)
        self.assertFalse(timer.isActive())
        before = board.view()
        timer.timeout.emit()
        self.settle(2)
        self.assertEqual(board.view(), before, "결과 단계의 틱도 아무것도 바꾸지 않는다")
        self.assertEqual(self.calls("prepare", "ask"), ["prepare", "ask"])

    def test_cancel_in_the_call_goes_back_to_ready_with_the_cancel_sentence_and_the_text_unchanged(self):
        window = self.drafted()
        text = self.editor_text(window)
        self.hold()
        card = self.start_call(window)
        card.working_cancel.click()
        self.wait_phase(window, "ready")
        card = self.card(window)
        self.assertEqual(self.notice_texts(window), [SENTENCES["cancelled"]["text"]], "취소하면 한 줄로 알린다")
        self.assertTrue(self.shown(card.run_box, window))
        self.assertFalse(self.shown(card.working_box, window))
        self.assertFalse(window._assist_timer.isActive())
        self.wait_idle(window)                                                       # 문을 열지 않았다 — 취소 신호가 도는 호출에 닿아 스스로 끝난다
        board = window.state.assist
        self.assertEqual((self.calls("ask"), board.phase, self.editor_text(window), board.rounds_made()), (["ask"], "ready", text, 0))

    def test_after_the_cancel_the_focus_stays_in_the_card_on_a_visible_enabled_spot_and_never_on_the_vanished_cancel_button(self):
        """`취소` 단추가 사라지면 포커스는 카드 안의 보이고 켜진 곳으로 간다 — 늘 `보완하기` 가 먼저고, 취소한 호출이 아직 끝나지 않아 `보완하기` 가 잠깐 꺼져 있으면(같은 일감 이름으로 둘째 호출을 막는다) 프롬프트 칸이다.
        호출이 끝난 뒤 `보완하기` 가 켜져도 포커스를 다시 빼앗지 않는다(그 사이 프롬프트를 치고 있을 수 있다)."""
        window = self.drafted()
        self.activate(window)
        self.assertTrue(window.isActiveWindow())
        self.hold()
        card = self.start_call(window)
        card.working_cancel.setFocus(Qt.OtherFocusReason)
        self.assertIs(QApplication.focusWidget(), card.working_cancel)
        card.working_cancel.click()
        focus = QApplication.focusWidget()
        self.assertIsNotNone(focus, "포커스를 잃지 않는다")
        self.assertIn(focus.property("focus_key"), ("assist-run", "assist-ask"))
        self.assertTrue(focus.isVisible() and focus.isEnabled(), "보이고 켜진 칸이다")
        self.assertFalse(self.shown(card.working_cancel, window), "`취소` 단추는 사라졌다")
        self.wait_phase(window, "ready")
        self.wait_idle(window)
        self.assertTrue(self.card(window).run.isEnabled(), "취소한 호출이 끝나면 `보완하기` 가 다시 켜진다")
        self.assertIs(QApplication.focusWidget(), focus, "그 뒤에 포커스를 빼앗지 않는다")

    def test_a_late_answer_after_cancel_changes_nothing_even_when_the_provider_ignores_the_cancel_signal(self):
        window = self.drafted()
        text = self.editor_text(window)
        self.hold(honor_cancel=False)
        card = self.start_call(window)
        card.working_cancel.click()
        self.wait_phase(window, "ready")
        self.gate.set()                                                              # 늦게 온 답
        self.wait_idle(window)
        board = window.state.assist
        self.assertEqual((board.phase, board.rounds_made(), self.editor_text(window), self.calls("ask")), ("ready", 0, text, ["ask"]))
        self.assertFalse(self.shown(self.card(window).result_box, window))

    def test_unchecking_in_the_call_drops_the_late_answer_and_checking_again_starts_over_without_asking(self):
        window = self.drafted()
        text = self.editor_text(window)
        self.hold(honor_cancel=False)
        card = self.start_call(window)
        card.check.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: not window.state.assist.prefs["on"], 5))
        self.settle(4)
        self.assertEqual(window.state.assist.step(), "off")
        self.assertFalse(window._assist_timer.isActive(), "해제하면 진행 틱도 꺼진다")
        self.gate.set()                                                              # 늦게 온 답
        self.wait_idle(window)
        self.assertEqual((window.state.assist.step(), self.editor_text(window)), ("off", text))
        self.card(window).check.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.assist.prefs["on"], 5))
        self.settle(4)
        self.assertEqual((window.state.assist.phase, self.calls("ask")), ("ready", ["ask"]), "다시 켜면 처음부터이고 AI 는 부르지 않는다")

    def test_the_before_call_hook_runs_once_per_click_just_before_the_call(self):
        window = self.drafted()
        board = window.state.assist
        order = []
        board._assist_before_call = lambda: order.append(self.calls("ask")) or True
        self.to_direct_result(window)
        self.assertEqual(order, [[]], "호출 직전에 정확히 한 번 — 그때까지 `ask` 는 불리지 않았다")
        self.assertEqual(self.calls("ask"), ["ask"])

    def test_when_the_before_call_hook_says_no_the_call_is_not_made_and_the_card_is_back_at_ready(self):
        window = self.drafted()
        text = self.editor_text(window)
        order = []
        window.state.assist._assist_before_call = lambda: order.append(1) or False
        card = self.turn_on(window)
        card.run.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: bool(order), 10))
        self.wait_phase(window, "ready")
        self.assertEqual(self.calls("prepare", "ask"), ["prepare"], "요청서는 만들었지만 AI 는 부르지 않았다")
        self.assertEqual(order, [1])
        card = self.card(window)
        self.assertTrue(self.shown(card.run_box, window))
        self.assertTrue(card.run.isEnabled())
        self.assertFalse(self.shown(card.working_box, window))
        self.assertFalse(self.shown(card.copy_box, window))
        self.assertEqual(self.editor_text(window), text)
        self.assertFalse(window._assist_timer.isActive())


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class DirectLadderTest(DirectBase):
    @staticmethod
    def readable(mode):
        """결과 단계로 가는 세 모드(`ok`·`truncated`·`blocked`)의 읽기 결과 — 끝 표시가 없는 제안·막힌 제안은 고를 수 없다."""
        first = make_piece(1, am.PIECE_LENGTH, "", ("첫째 제안 문단입니다.",)), make_item(1, "분량 채우기", preview=("첫째 제안 문단입니다.",))
        second = make_piece(2, am.PIECE_LENGTH, "", ("둘째 제안 문단입니다.",)), make_item(2, "문단 더하기", preview=("둘째 제안 문단입니다.",))
        if mode == "truncated":
            second = second[0], make_item(2, "문단 더하기", selectable=False, blocked_text="끝 표시가 없어 참고용으로만 볼 수 있어요", preview=("둘째 제안 문단입니다.",))
            return reading_of(first, second, notes=("보완 2 은 끝 표시가 없어 참고용으로만 보여 드려요(글에 넣을 수 없어요).",))
        if mode == "blocked":
            first = first[0], make_item(1, "분량 채우기", verdict="block", selectable=False, blocked_text="이 제안은 글에 넣을 수 없어요", reasons=("이 제안은 글에 넣을 수 없어요",))
        return reading_of(first, second)

    def test_the_twelve_modes_each_show_their_sentence_and_next_actions_on_the_screen_and_the_text_stays(self):
        self.assertEqual(tuple(LADDER), FAKE_MODES, "표가 공급자의 열두 모드와 같은 순서·같은 이름이다")
        window = self.drafted()
        text = self.editor_text(window)
        board = window.state.assist
        self.turn_on(window)
        asked = 0
        for mode, (step, code, keys) in LADDER.items():
            with self.subTest(mode=mode):
                if step == "failed":
                    vm = aa.message_vm(messages.message(code))
                    self.fake.script["ask"] = lambda spec, vm=vm: {"message": vm}
                else:
                    reading = self.readable(mode)
                    self.fake.script["ask"] = lambda spec, reading=reading: {"reading": reading}
                self.card(window).run.click()
                self.wait_phase(window, step)
                asked += 1
                self.assertEqual(self.calls("ask"), ["ask"] * asked, "단추 한 번 = 호출 한 번")
                self.assertEqual((self.editor_text(window), self.copied), (text, []), "글은 한 글자도 안 바뀌고 클립보드도 그대로다")
                card = self.card(window)
                if step == "failed":
                    self.assertTrue(self.shown(card.failed_box, window))
                    self.assertEqual(card.failed_text.plain_text(), messages.message(code).text, "문장은 `assist/messages.py` 의 것 그대로")
                    self.assertEqual([button.property("focus_key") for button in card.fail_buttons], ["assist-fail-act:" + key for key in keys])
                    self.assertEqual([button.text() for button in card.fail_buttons], [board.labels[key] for key in keys])
                    self.assertTrue(all(self.shown(button, window) and button.isEnabled() for button in card.fail_buttons))
                    card.fail_buttons[-1].click()                                    # `직접 고치기` — 실패 문장은 닫히고 처음 상태로
                    self.wait_phase(window, "ready")
                    self.assertTrue(self.shown(self.card(window).run_box, window), "닫힌 뒤에는 `보완하기` 를 다시 누를 수 있다")
                    self.assertFalse(self.shown(self.card(window).failed_box, window))
                else:
                    self.assertTrue(ui_offscreen.wait_until(self.app, lambda: self.summary_state(window) != "working", 10))
                    self.settle(4)
                    card = self.card(window)
                    boxes = [card._pick_boxes[item["number"]] for item in board.view()["result"]["items"]]
                    states = [(box.isEnabled(), box.isChecked()) for box in boxes]
                    expected = {"ok": [(True, True), (True, True)], "truncated": [(True, True), (False, False)], "blocked": [(False, False), (True, True)]}[mode]
                    self.assertEqual(states, expected)
                    card.result_undo.click()                                         # 결과 버리기 — 처음 상태로
                    self.wait_phase(window, "ready")
        self.assertEqual((self.editor_text(window), self.copied), (text, []))

    def test_after_a_failure_the_copy_button_opens_the_copy_step_and_asks_nothing_more(self):
        window = self.drafted()
        board = window.state.assist
        card = self.turn_on(window)
        vm = aa.message_vm(messages.message(LADDER["quota"][1]))
        self.fake.script["ask"] = lambda spec: {"message": vm}
        card.run.click()
        self.wait_phase(window, "failed")
        card = self.card(window)
        self.assertEqual(card.fail_buttons[0].property("focus_key"), "assist-fail-act:copy")
        card.fail_buttons[0].click()
        self.wait_phase(window, "copy")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: len(self.copied) == 1, 5), "`복사` 단추의 일 — 보내기 직전 점검 뒤 클립보드에 한 번")
        self.assertEqual(self.calls("ask"), ["ask"], "복사 길은 AI 를 다시 부르지 않는다")
        self.assertTrue(self.shown(self.card(window).copy_box, window))
        self.card(window).copy_cancel.click()
        self.wait_phase(window, "ready")
        self.assertEqual((self.calls("ask"), len(self.copied)), (["ask"], 1))

    def test_the_direct_edit_button_puts_the_focus_in_the_editor_and_closes_the_failure(self):
        window = self.drafted()
        self.activate(window)
        self.assertTrue(window.isActiveWindow())
        card = self.turn_on(window)
        vm = aa.message_vm(messages.message(LADDER["quota"][1]))
        self.fake.script["ask"] = lambda spec: {"message": vm}
        card.run.click()
        self.wait_phase(window, "failed")
        card = self.card(window)
        card.fail_buttons[-1].setFocus(Qt.OtherFocusReason)
        card.fail_buttons[-1].click()
        self.wait_phase(window, "ready")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: QApplication.focusWidget() is self.ui(window).editor, 3), "`직접 고치기` 는 편집기로 포커스를 옮긴다")
        self.assertFalse(self.shown(self.card(window).failed_box, window))


if __name__ == "__main__":
    unittest.main()
