"""블로그 추가 단계 상태 기계의 **컨트롤러**(UXREG-A 2-3, 결정 D-1150 이후) — 순수 규칙(`blog_wizard.reduce`)과 공급자(포트)·작업 스레드(`JobRunner`)를 이어 주는 얇은 껍질. PySide6 를 모른다.

화면(B 갈래)이 아는 것은 이 클래스의 세 가지뿐이다: `send(이름, 값)`(사람이 누른 것) · `view()`(그릴 뷰모델) · `notify`(상태가 바뀌었다는 알림 — **작업 스레드에서 불릴 수 있으니** 화면은 자기 스레드로 넘겨서 `view()` 를 다시 읽는다).
공급자 호출은 작업 스레드로 넘기는 일감 안에서만 일어난다(`tests/test_ui_thread_rules.py` 가 못박는다). 같은 시각에 일감은 하나뿐이다(두 번 눌러도 포트는 한 번만 불린다).
이 파일의 **뼈대(WIP 1)** 는 공개 이름과 메서드 모양만 있고 본문은 WIP 4 에서 채운다.
"""
from __future__ import annotations

from .blog_wizard import PRESSES, WizardProvider, new_state, view_of                  # noqa: F401
from .posts_view import WRITE_KEY                                                    # 일감 열쇠 — 'Blogger 쓰기' 와 같은 열쇠라 한 번에 하나만 돈다(`BlogImportController` 와 같다)

SEND_RESULTS = ("ok", "busy", "ignored", "unknown")                                  # `send` 가 돌려주는 말 — 처리했다 · 일하는 중이라 무시했다 · 지금 단계에 없는 누름이라 무시했다 · 모르는 누름 이름
LEAVE_RESULTS = ("", "saving", "dirty")                                              # `leave_check` — 그냥 나가도 된다 · 저장 중이라 막는다 · 쓴 것이 사라진다고 확인한다


class BlogWizard:
    """`BlogWizard(공급자, 일감 실행기, notify=None)` — 본문은 WIP 4."""
    work_key = WRITE_KEY

    def __init__(self, provider, runner, *, notify=None):
        self.provider, self.runner, self.notify = provider, runner, notify
        self.state = new_state()

    @property
    def step(self):
        return self.state.step

    @property
    def kind(self):
        return self.state.kind

    @property
    def busy(self):
        return bool(self.state.working)

    def send(self, name, value=None):
        """누름 하나를 받는다 → `SEND_RESULTS` 중 하나(본문은 WIP 4)."""
        raise NotImplementedError("uxrega WIP 1 뼈대")

    def view(self):
        return view_of(self.state)

    def leave_check(self):
        """나가도 되나 → `LEAVE_RESULTS` 중 하나(본문은 WIP 4)."""
        raise NotImplementedError("uxrega WIP 1 뼈대")

    def close(self):
        """화면을 닫을 때 — 돌고 있는 일감에 취소를 알린다(본문은 WIP 4)."""
        raise NotImplementedError("uxrega WIP 1 뼈대")


__all__ = ["BlogWizard", "LEAVE_RESULTS", "SEND_RESULTS"]
