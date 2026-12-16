"""블로그 추가 단계 상태 기계의 **컨트롤러**(UXREG-A 2-3, 결정 D-1150 이후) — 순수 규칙(`blog_wizard.reduce`)과 공급자(포트)·작업 스레드(`JobRunner`)를 이어 주는 얇은 껍질. PySide6 를 모른다.

화면(B 갈래)이 아는 것은 이 클래스의 네 가지뿐이다: `send(이름, 값)`(사람이 누른 것) · `view()`(그릴 뷰모델) · `leave_check()`·`close()`(나갈 때) · `notify`(상태가 바뀌었다는 알림 — **작업 스레드에서 불릴 수 있으니**
화면은 자기 스레드로 넘겨서 `view()` 를 다시 읽는다. 뷰모델이 바뀌지 않았으면 부르지 않는다).
공급자 호출은 작업 스레드로 넘기는 일감 안에서만 일어난다(`tests/test_ui_thread_rules.py` 가 못박는다). 누름 하나에서 시작하는 일감은 많아야 하나이고, 일하는 동안의 다른 누름은 받지 않는다(두 번 눌러도 포트는 한 번만 불린다).

일감 열쇠: `blogwiz-<이 컨트롤러 번호>-<세대>` — 처음으로·나가기로 세대가 오르면 옛 일감에 취소를 알리고 새 세대는 옛 일감이 끝나기를 기다리지 않고 바로 시작한다(옛 일감의 결과는 세대 번호로 버린다).
그래서 설정의 Blogger 쓰기(`WRITE_KEY`)와는 열쇠가 달라 동시에 돌 수 있다 — 같은 로그인·저장이 겹치면 **공급자(서비스)가** `busy`·`conflict` 로 막아 돌려준다.
작업 스레드의 콜백은 `send` 와 같은 잠금 아래에서 상태를 바꾼다(재진입 가능 — 스레드 없는 실행기가 콜백을 그 자리에서 불러도 된다). 알림은 잠금 밖에서 부른다.
`reduce` 가 예외를 내면(있어서는 안 된다) 상태를 '다시 시도' 가 있는 실패로 풀고 `internal_errors` 를 올린다 — '영원히 일하는 중' 에 빠지지 않게 하는 안전판이고, 시험은 이 수가 0 이어야 통과한다.
"""
from __future__ import annotations

import itertools
import threading

from . import blog_wizard as bw
from .blog_wizard import PRESSES, Press, Result, WizardProvider, new_state, view_of                  # noqa: F401

SEND_RESULTS = ("ok", "busy", "ignored", "unknown")                                  # `send` 가 돌려주는 말 — 처리했다 · 일하는 중이라 무시했다 · 지금 단계에 없는 누름이라 무시했다 · 모르는 누름 이름
LEAVE_RESULTS = ("", "saving", "dirty")                                              # `leave_check` — 그냥 나가도 된다 · 저장 중이라 막는다 · 쓴 것이 사라진다고 확인한다
_INSTANCES = itertools.count(1)                                                      # 컨트롤러마다 다른 일감 열쇠 앞머리 — 화면을 닫았다 다시 열어도 옛 일감과 열쇠가 겹치지 않는다


class BlogWizard:
    """`BlogWizard(공급자, 일감 실행기, notify=None)` — 공급자는 `blog_wizard.WizardProvider` 모양, 실행기는 `jobs.JobRunner` 모양(`start`·`cancel`)이다."""

    def __init__(self, provider, runner, *, notify=None):
        self.provider, self.runner = provider, runner
        self._notify = notify
        self._lock = threading.RLock()
        self._id = next(_INSTANCES)
        self._state = new_state()
        self._published = view_of(self._state)
        self._closed = False
        self.started = 0                                     # 시작한 일감 수(시험이 '한 번 누름에 일감 하나' 를 센다)
        self.internal_errors = 0                             # `reduce` 가 낸 예외 수(0 이어야 한다)
        self.notify_error = ""                               # 알림 함수가 낸 마지막 예외 이름(내용은 남기지 않는다)

    # ---- 읽기 ----
    @property
    def state(self):
        return self._state

    @property
    def step(self):
        return self._state.step

    @property
    def kind(self):
        return self._state.kind

    @property
    def busy(self):
        return bool(self._state.working)

    def view(self):
        """그릴 뷰모델(`blog_wizard.view_of`) — 부를 때마다 새 사전이다."""
        with self._lock:
            return view_of(self._state)

    # ---- 누름 ----
    def send(self, name, value=None):
        """누름 하나를 받는다 → `SEND_RESULTS` 중 하나. `ok` 가 아니면 상태도 일감도 바뀌지 않는다."""
        press = Press(name, value)
        with self._lock:
            if self._closed:
                return "ignored"
            verdict = bw.classify_press(self._state, press)
            if verdict != "ok":
                return verdict
            self._apply(press)
        self._publish()
        return "ok"

    def withdraw_key_card_note(self):
        """카드 입력 창을 열지 못했다(연결 읽기 실패·그 사이 단계 이동 등) — '입력 창을 열었어요' 안내만 거둔다. 다른 안내는 건드리지 않는다."""
        with self._lock:
            if self._closed or self._state.note != "key_card_open":
                return False
            self._state = bw.without_key_card_note(self._state)
        self._publish()
        return True

    def leave_check(self):
        """나가도 되나 → `LEAVE_RESULTS` 중 하나 — 쓰는 일이 도는 중이면 `saving`(나가지 못하게), 아직 저장하지 않았고 친 것이 있으면 `dirty`(사라진다고 한 번 확인), 아니면 빈 글."""
        with self._lock:
            state = self._state
            if state.working in bw.WRITE_PORTS or (state.working == bw.PORT_CHECK and state.confirming):
                return "saving"
            if not state.saved and (state.address_text.strip() or state.chosen or state.name_edited):
                return "dirty"
            return ""

    def close(self):
        """화면을 닫을 때 — 돌고 있는 일감에 취소를 알리고 그 뒤에 닿는 결과는 버린다(쓰는 일은 취소할 수 없으니 끝까지 돌지만 결과는 상태에 닿지 않는다)."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self.runner.cancel(self._key(self._state.generation))

    # ---- 안쪽 ----
    def _key(self, generation):
        return f"blogwiz-{self._id}-{generation}"

    def _apply(self, event):
        """사건 하나를 규칙에 넣고 새 상태를 적고 할 일이 있으면 일감을 시작한다(잠금 안에서 부른다)."""
        old = self._state
        try:
            new, effect = bw.reduce(old, event)
        except Exception:                                    # 안전판 — 규칙이 예외를 내도 '일하는 중' 에 갇히지 않는다(시험이 0 을 못박는다)
            self.internal_errors += 1
            new, effect = bw.stuck_recovery(old), None
        self._state = new
        if old.working and ((new.cancelling and not old.cancelling) or new.generation != old.generation):
            self.runner.cancel(self._key(old.generation))
        if effect is not None:
            self._launch(effect)

    def _launch(self, effect):
        port, request, generation = effect.port, effect.request, effect.generation

        def work(progress, cancelled):                       # 작업 스레드에서 도는 일감 — 공급자는 여기서만 부른다
            if port == bw.PORT_REREAD:
                return self.provider.reread_state(request, progress, cancelled)
            if port == bw.PORT_LOGIN:
                return self.provider.login(request, progress, cancelled)
            if port == bw.PORT_BLOGS:
                return self.provider.list_blogs(request, progress, cancelled)
            if port == bw.PORT_SAVE:
                return self.provider.save_blog(request, progress, cancelled)
            return self.provider.check_blog(request, progress, cancelled)

        job = self.runner.start(self._key(generation), work, payload=(port, generation), on_done=self._on_done, on_error=self._on_error, on_cancel=self._on_cancel)
        if job is None:                                      # 같은 열쇠의 일감이 아직 돈다 — 시작하지 못했다고 규칙에 알린다(실패로 읽혀 '다시 시도' 가 생긴다)
            self._apply(Result(port, failure=bw.REFUSED, generation=generation))
        else:
            self.started += 1

    def _on_done(self, value, payload):
        self._deliver(Result(payload[0], value=value, generation=payload[1]))

    def _on_error(self, failure, payload):
        self._deliver(Result(payload[0], failure=failure, generation=payload[1]))

    def _on_cancel(self, payload):
        self._deliver(Result(payload[0], cancelled=True, generation=payload[1]))

    def _deliver(self, result):
        """작업 스레드에서 닿은 일감의 끝 — 닫혔으면 버린다. 낡은 세대의 결과는 규칙이 버린다."""
        with self._lock:
            if self._closed:
                return
            self._apply(result)
        self._publish()

    def _publish(self):
        """뷰모델이 바뀌었을 때만 알린다(알림은 잠금 밖에서)."""
        with self._lock:
            view = view_of(self._state)
            if view == self._published:
                return
            self._published = view
            notify = self._notify
        if notify is not None:
            try:
                notify()
            except Exception as error:                       # 화면 쪽 알림의 실수가 상태 기계를 깨지 않게 — 내용은 남기지 않고 이름만
                self.notify_error = type(error).__name__


__all__ = ["BlogWizard", "LEAVE_RESULTS", "SEND_RESULTS"]
