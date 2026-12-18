"""AI 글쓰기 길(AI-1c, 초안 화면)의 앱 틀 쪽 동작 — `AppShell` 에 섞어 쓰는 묶음(`AssistActionsMixin`). 카드(`assist_parts.AssistCard`)의 눌림·입력을 보드(`AssistBoard`)로 넘기고, 작업 스레드의 결과를 받아 **카드만 그 자리에서** 다시 그린다.
규칙(요청서·AI 는 `보완하기`·`추가 보완`·`복사`·`답 읽기` 단추를 눌렀을 때만 시작한다, 체크·방식·프롬프트·펼침·글 치기는 아무것도 시작하지 않는다)은 모두 보드(core)에 있고 여기에는 없다. 이 파일은 어댑터·서비스·네트워크·파일 도구를 가져오지 않는다.

클립보드는 `복사` 단추의 결과(보드가 점검을 마친 요청서 글)를 받았을 때 `AppShell.copy`(주입 클립보드) 한 곳으로만 쓴다. 화면을 옮기는 `go` 는 부르지 않는다(`설정으로` 단추를 그리지 않는 이유다).
작업 결과는 일마다 꼬리표(payload)가 달려 와 보드가 낡은 결과를 버린다 — 예기치 못한 예외는 그 꼬리표의 일만 '실패' 로 닫고(`apply_unexpected`) 예외 이름만 진단 정보에 남긴다(글은 싣지 않는다).
`이대로 사용`·`되돌리기` 는 보드가 컨트롤러의 글을 바꾸고, 이 파일은 그 글을 칸에 같은 글로 넣는다(`_assist_write_editor` — 신호 없이). 확인창(되돌리기·저장)은 셸의 `show_choice_dialog` 를 쓴다.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication

from ..core.app_state import report_unexpected
from ..core.text import T
from .assist_parts import AssistCard

TICK_MS = 1000                                                                            # 직접 길 진행 표시의 틱 간격 — 한 번에 한 초(`board.tick()`)


class AssistBridge(QObject):
    """작업 스레드 ↔ 화면 스레드 다리 — 콜백은 모두 작업 스레드에서 불리고 시그널만 내보낸다(화면을 직접 건드리지 않는다). `JobBridge` 와 달리 꼬리표를 함께 보낸다."""
    progress = Signal(float, str)
    done = Signal(object, object)                       # (결과, 꼬리표)
    failed = Signal(object, object)                     # (실패, 꼬리표)
    cancelled = Signal(object)                          # 꼬리표

    def callbacks(self):
        return {
            "on_progress": lambda fraction, text: self.progress.emit(float(fraction), str(text)),
            "on_done": lambda result, payload: self.done.emit(result, payload),
            "on_error": lambda failure, payload: self.failed.emit(failure, payload),
            "on_cancel": lambda payload: self.cancelled.emit(payload),
        }


class AssistActionsMixin:
    def _init_assist(self):
        """작업 다리 하나 — 보드의 모든 일(설정 읽기·점검·요청서·복사 점검·답 읽기)이 이 다리로 화면 스레드에 온다."""
        bridge = AssistBridge(self)
        bridge.done.connect(self._on_assist_done)
        bridge.failed.connect(self._on_assist_failed)
        bridge.cancelled.connect(self._on_assist_cancelled)
        self.assist_bridge = bridge
        self.state.assist.callbacks = bridge.callbacks()
        self._assist_saving = False                                                      # 저장 확인창에서 `저장` 을 골라 이어서 저장하는 동안만 참(그때는 다시 묻지 않는다)
        self._assist_paste = ""                                                          # 붙여 넣기 칸의 글 — 화면이 다시 그려져도(창 크기) 칸에 치던 답이 남게(메모리뿐, 어디에도 쓰지 않는다)
        timer = QTimer(self)                                                             # 직접 길 진행 표시의 1초 단발 틱 — 이 갈래의 타이머는 이 하나뿐이고 AI 에게 부탁하는 동안에만 걸려 있다(`_assist_follow_clock`)
        timer.setSingleShot(True)
        timer.setInterval(TICK_MS)
        timer.timeout.connect(self._assist_tick)
        self._assist_timer = timer

    # ---- 화면이 읽는 것 ----
    def assist_vm(self):
        """초안 화면이 카드를 만들 때 부른다 — 보드에 호스트가 열렸음을 알리고(설정 값은 처음 한 번·점검표는 이 글에 한 번 읽는다, 요청서·AI 는 아니다) 지금 값을 돌려준다."""
        board = self.state.assist
        board.host_shown("draft")
        return board.view()

    def assist_labels(self):
        """카드가 보이기 전에도 단추 이름을 갖게 — 공급자가 정한 단추 이름과 지금 `보완하기` 단추의 글."""
        board = self.state.assist
        return dict(board.labels, run=board.run_label())

    def assist_paste_text(self):
        return self._assist_paste if self.state.assist.phase in ("copy", "failed") else ""

    def _assist_card(self):
        page = self._drafts_screen()
        ui = getattr(page, "drf_ui", None) if page is not None else None
        return getattr(ui, "assist", None)

    # ---- 카드의 눌림·입력 ----
    def assist_set_on(self, flag):
        """`AI 자동 보완` 체크 — 바뀌는 즉시 저장(작업). 요청서·AI 는 시작하지 않는다."""
        self.state.assist.set_on(flag)
        if not flag:
            self._assist_paste = ""
        self._live_assist()

    def assist_set_mode(self, key):
        self.state.assist.set_mode(key)
        self._live_assist()

    def assist_set_tone_profile(self, key):
        self.state.assist.set_tone_profile(key)
        self._live_assist()

    def assist_ask_edited(self, text):
        """프롬프트 칸의 글이 바뀌었다 — 점검·저장을 합쳐서 한다(작업). 칸의 글·커서는 건드리지 않고 아래 글자 수·걸림 문장·단추 눌림만 그 자리에서 바꾼다."""
        self.state.assist.set_ask(text)
        self._live_assist()

    def assist_ask_committed(self):
        """프롬프트 칸이 포커스를 잃었다 — 아직 점검·저장하지 않은 마지막 값을 확정한다."""
        self.state.assist.commit_ask()

    def assist_paste_edited(self, text):
        """붙여 넣기 칸의 글 — 기억만 한다. 읽기는 `답 읽기` 단추를 눌렀을 때만 시작한다."""
        self._assist_paste = text if isinstance(text, str) else ""

    def assist_toggle_card(self):
        self.state.assist.toggle_card()
        self._live_assist()

    def assist_recheck(self):
        """`다시 점검` — 규칙 점검(AI·접속 없음)을 작업 스레드에서 새로 잰다."""
        self.state.assist.recheck()
        self._live_assist()

    def assist_toggle_preview(self):
        self.state.assist.toggle_preview()
        self._live_assist()

    def assist_run(self):
        """`보완하기`·`추가 보완` — 요청서를 만드는 **유일한 시작점**(작업). 시작하지 못하면 이유는 보드의 안내 줄로 보인다."""
        self._assist_after(self.state.assist.run())

    def assist_cancel(self):
        self._assist_after(self.state.assist.cancel())

    def assist_copy(self):
        """`복사` — 보내기 직전 한 번 더 점검(작업)하고, 통과한 글만 `_on_assist_done` 이 클립보드에 쓴다."""
        self._assist_after(self.state.assist.copy_request())

    def assist_read(self):
        """`답 읽기` — 붙여 넣기 칸의 글을 읽는다(작업). 칸에 치는 것·붙여 넣는 것은 읽기를 시작하지 않는다."""
        card = self._assist_card()
        text = card.paste_text() if card is not None else self._assist_paste
        self._assist_after(self.state.assist.read_answer(text))

    def assist_act(self, key):
        """메시지 단추 하나(`직접 고치기`·`프롬프트에 적기`·`되돌리기`·`추가 보완` …) — 처리 표는 보드의 `act`. `추가 보완` 은 프롬프트 칸이 다시 열린다 — 포커스는 그 칸의 글 끝에 둔다(바로 덧붙여 쓸 수 있고, 글은 그대로 남는다)."""
        effect = self.state.assist.act(key)
        self._assist_after(effect)
        if key == "extra" and (effect or {}).get("status") == "ready":
            card = self._assist_card()
            if card is not None:
                card.focus_ask(end=True)

    # ---- 결과 화면의 눌림 ----
    def assist_pick(self, number, flag):
        """제안 하나의 `반영` 상자 — 고를 수 없는 제안은 못 바꾼다. 바뀔 때마다 합친 글·비교·요약만 다시 만든다(화면 전체를 다시 그리지 않는다)."""
        self._assist_after(self.state.assist.pick(number, bool(flag)))

    def assist_pick_title(self, number, index):
        """제목 제안의 후보 하나(라디오 줄)."""
        self._assist_after(self.state.assist.pick_title(number, index))

    def assist_toggle_original(self):
        """`원래 글 펼치기`·`원래 글 접기` — 결과 단계에서 접힌 본문 카드를 펼치고 접는다(글은 바뀌지 않는다)."""
        self._assist_after(self.state.assist.toggle_original())

    def assist_use(self):
        """`이대로 사용` — 고른 제안을 합친 글을 점검(작업)하고 통과하면 편집기에 쓴다(결과는 `_on_assist_done`). 글이 바뀌었거나(낡음) 점검에 막히면 쓰지 않는다."""
        self._assist_after(self.state.assist.use_result())

    # ---- 저장(AI 반영 뒤 되돌릴 수 있는 동안) ----
    def assist_save_confirm(self):
        """사용자가 직접 누른 저장(`저장` 단추·Ctrl+S) 앞 — 되돌릴 수 있는 AI 반영이 있으면 확인창을 띄우고 True(저장은 아직 하지 않는다). `저장` 을 고르면 그때 이어서 저장한다."""
        dialog = self.state.assist.save_dialog()
        if dialog is None or self._assist_saving:
            return False
        handlers = {"save": self._assist_save_confirmed, "stay": None}
        self.show_choice_dialog(dialog["title"], dialog["body"], [(choice["key"], choice["text"], choice["kind"], handlers[choice["key"]]) for choice in dialog["choices"]], first=dialog["first"])
        return True

    def _assist_save_confirmed(self):
        self._assist_saving = True
        try:
            self.drf_save()
        finally:
            self._assist_saving = False

    def _assist_saved(self):
        """초안 저장에 성공했다 — 되돌리기 스냅샷과 단추를 지운다(`AI 반영함` 칩은 세션이 끝날 때까지 남는다)."""
        self.state.assist.saved()
        self._live_assist()

    def _assist_text_changed(self):
        """편집기 글을 쳤다 — 점검표를 '낡음' 으로만 표시한다(값만 바꾸고 아무것도 시작하지 않는다 — 다시 재지도 않는다). 이미 낡음이면 아무것도 다시 그리지 않는다."""
        board = self.state.assist
        before = board.card_state
        board.text_changed()
        if board.card_state != before:
            self._live_assist()

    # ---- 효과·그리기 ----
    def _assist_after(self, effect):
        """보드가 돌려준 효과를 처리하고 카드를 그 자리에서 다시 그린다. 적용·되돌리기가 컨트롤러의 글을 바꿨으면(`editor`) 칸에도 같은 글을 먼저 넣는다. 포커스는 새 칸이 보인 **뒤에** 옮긴다."""
        effect = effect or {}
        status = effect.get("status")
        card = self._assist_card()
        in_card = card is None or card.holds_focus() or QApplication.focusWidget() is None            # 포커스가 카드 안(또는 아무 데도 없음)일 때만 옮긴다 — 다른 칸에 치던 사람의 포커스는 빼앗지 않는다
        if status == "copy":
            ok = self.copy(effect.get("copy", ""))                                      # 클립보드는 이 길(`복사` 단추의 점검 결과)뿐이다
            self.state.assist.copied(ok)
        if effect.get("editor") is not None:
            self._assist_write_editor()
        self._live_assist()
        if status == "focus":
            self._assist_focus(effect)
        elif status in ("applied", "undone") and in_card:
            self._assist_focus({"focus": "editor"})                                     # 글이 바뀐 곳으로 — 사라진 단추(`이대로 사용`·`되돌리기`)에서 키보드 사용자가 바뀐 글을 바로 읽고 고칠 수 있게
        elif status == "confirm":
            self._assist_undo_dialog(effect.get("dialog"))

    def _assist_write_editor(self):
        """보드가 컨트롤러의 제목·본문을 바꿨다(`이대로 사용`·`되돌리기`) — 칸에 같은 글을 넣고(신호 없이) 글자 수·고친 정도·검사 카드를 그 자리에서 맞춘다. 다른 화면이면 아무것도 하지 않는다."""
        page = self._drafts_screen()
        if page is None:
            return
        from . import draft_screen as ds
        controller = self.state.drafts
        ds.show_text(page, controller.title, controller.body)
        self._live_drafts(picks=True, status=True, inspect=True, garbage=True)

    def _assist_undo_dialog(self, dialog):
        """`되돌리기` 앞 확인창 — AI 를 반영한 뒤 직접 고친 글도 함께 사라진다(처음 포커스는 `계속 쓰기`). `되돌리기` 를 고르면 확인한 것으로 한 번 더 부른다. 닫으면(Esc·`계속 쓰기`) 아무것도 바뀌지 않는다."""
        if not isinstance(dialog, dict):
            return
        board = self.state.assist
        handlers = {"undo": lambda: self._assist_after(board.undo(confirmed=True)), "stay": None}
        self.show_choice_dialog(dialog["title"], dialog["body"], [(choice["key"], choice["text"], choice["kind"], handlers[choice["key"]]) for choice in dialog["choices"]], first=dialog["first"],
                                on_cancel=board.discard_undo_dialog)

    def _live_assist(self):
        page = self._drafts_screen()
        if page is None:
            self._assist_timer.stop()                                                    # 초안 화면이 없으면 보여 줄 곳이 없다(보드는 화면을 떠날 때 도는 일을 끊는다)
            return
        from . import draft_screen as ds
        view = self.state.assist.view()
        if view.get("step") not in ("copy", "failed"):
            self._assist_paste = ""
        ds.refresh_assist(page, view)
        self._assist_follow_clock(view)

    def _assist_follow_clock(self, view):
        """틱이 필요한 때 — AI 에게 부탁하는 중(직접 길의 `ask`)일 때만 걸어 두고 그 밖에는 끈다. 이미 걸려 있으면 건드리지 않는다(초 세기가 흔들리지 않게)."""
        working = view.get("working") or {}
        wanted = view.get("step") == "working" and working.get("what") == "ask"
        timer = self._assist_timer
        if wanted and not timer.isActive():
            timer.start()
        elif not wanted and timer.isActive():
            timer.stop()

    def _assist_tick(self):
        """1초 틱 — 보드가 초를 하나 올렸으면 그 자리의 문장만 다시 그린다(요청서·AI 는 아무것도 시작하지 않는다). 단발이라 다시 그리는 길(`_live_assist`)이 필요하면 다시 건다."""
        if self.state.assist.tick():
            self._live_assist()

    def _assist_focus(self, effect):
        target = effect.get("focus")
        card = self._assist_card()
        if target == "editor":
            board = self.state.assist
            if AssistCard.folds_body(board.view()):                                     # 결과 단계에서 본문 카드가 접혀 있으면 먼저 펼친다 — 접힌 칸에는 포커스가 갈 수 없다(`직접 고치기` 가 아무 일도 안 하는 단추가 되지 않게)
                board.toggle_original()
                self._live_assist()
            page = self._drafts_screen()
            ui = getattr(page, "drf_ui", None) if page is not None else None
            if ui is not None and ui.editor is not None:
                ui.editor.setFocus(Qt.OtherFocusReason)
        elif card is not None and target == "ask":
            card.focus_ask(select=effect.get("select"), end=bool(effect.get("end")))
        elif card is not None and target == "paste":
            card.focus_paste()

    # ---- 일 결과 받기(화면 스레드) ----
    def _on_assist_done(self, result, payload):
        self._guarded(self._show_assist_done, result, payload, recover=lambda error: self._recover_assist(payload, error))

    def _on_assist_failed(self, failure, payload):
        self._guarded(self._show_assist_failed, failure, payload, recover=lambda error: self._recover_assist(payload, error))

    def _on_assist_cancelled(self, payload):
        self._guarded(self._show_assist_cancelled, payload, recover=lambda error: self._recover_assist(payload, error))

    def _show_assist_done(self, result, payload):
        self._assist_after(self.state.assist.apply_done(payload, result))

    def _show_assist_failed(self, failure, payload):
        self._assist_after(self.state.assist.apply_failed(payload, failure))

    def _show_assist_cancelled(self, payload):
        self._assist_after(self.state.assist.apply_cancelled(payload))

    def _recover_assist(self, payload, error):
        """슬롯에서 예외가 났다 — 그 일만 '실패' 로 닫고(예외 이름만 진단 정보에) 카드를 다시 그린다. 그것마저 안 되면 안내 한 줄만 띄운다."""
        report_unexpected(type(error), error)
        try:
            self.state.assist.apply_unexpected(payload, error)
            self._live_assist()
        except Exception:
            self.notify(T["job_failed"])


__all__ = ["AssistActionsMixin", "AssistBridge"]
