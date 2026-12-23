"""설정 텔레그램 카드 안 '운영 구역'(단계 1, 표시 전용)의 앱 틀 쪽 동작 — `AppShell`에 섞어 쓰는 묶음(`TelegramActionsMixin`).
구역을 그릴 때 읽기 시작을 한 번만 요청하고, 작업 스레드의 결과를 받아 설정 화면을 다시 그린다. 규칙(표시 전용·숫자 둘만·깨진 상태는 오류)은 모두 core에 있고 여기에는 없다.
이 파일은 어댑터를 가져오지 않고 네트워크·하위 프로세스·파일 도구도 없다.
"""
from __future__ import annotations

from ..core.app_state import report_unexpected
from ..core.text import T
from .workers import JobBridge


class TelegramActionsMixin:
    def _init_telegram(self):
        """작업 다리 하나 — 운영 상태 읽기가 다른 화면의 읽기와 따로 돈다."""
        self.telegram_bridge = JobBridge(self)
        self.telegram_bridge.loaded.connect(self._on_telegram_state)
        self.telegram_bridge.failed.connect(self._on_telegram_state_failed)
        self.telegram_bridge.cancelled.connect(self._on_telegram_state_cancelled)

    def telegram_state_wanted(self):
        """운영 구역을 그릴 때 부른다 — 아직 읽지 않았으면 읽기를 시작한다(파일만 읽는다, 접속 0). 한 번뿐이고 되풀이하지 않는다."""
        if self.state.telegram.wants_state():
            self.state.telegram.start_load_state(**self.telegram_bridge.callbacks())

    def _render_telegram(self):
        if self.state.page == "settings":                                        # 다른 화면을 보는 중이면 값만 받아 두고 다시 그리지 않는다
            self.render()

    def _on_telegram_state(self, data):
        self._guarded(self._show_telegram_state, data, recover=self._recover_telegram)

    def _on_telegram_state_failed(self, failure):
        self._guarded(self._show_telegram_state_failed, failure, recover=self._recover_telegram)

    def _on_telegram_state_cancelled(self):
        self._guarded(self._show_telegram_state_cancelled, recover=self._recover_telegram)

    def _show_telegram_state(self, data):
        if not self.state.telegram.apply_loaded(data):                           # 낡은 세대라 버리고 다시 읽는다
            self.state.telegram.start_load_state(**self.telegram_bridge.callbacks())
        self._render_telegram()

    def _show_telegram_state_failed(self, failure):
        self.state.telegram.apply_load_failed(failure, self.clock.now())
        self._render_telegram()

    def _show_telegram_state_cancelled(self):
        self.state.telegram.apply_cancelled()
        self._render_telegram()

    def _recover_telegram(self, error):
        """텔레그램 읽기 슬롯에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 오류 상태로(예외 이름만 진단 정보에). 오류 화면마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)
        self.state.telegram.apply_unexpected(error, self.clock.now())
        try:
            self._render_telegram()
        except Exception:
            self.notify(T["job_failed"])
