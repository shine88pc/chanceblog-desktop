"""설정 텔레그램 카드 안 '운영 구역'(단계 1, 표시 전용)의 상태·동작·뷰모델 — 순수 파이썬(화면 도구를 모른다). Qt 화면은 `connection_view()`가 만든 딕셔너리를 그리기만 한다.

흐름과 규칙:
  · **표시 전용이다** — 폴링 시작·중지, 등록, 결정 실행 단추가 없다. 읽기는 구역을 그릴 때 한 번만 시작하고 되풀이하지 않는다.
  · **토큰 등록 여부는 기존 연결 데이터를 재사용한다** — 설정 화면이 이미 읽은 연결 데이터의 텔레그램 항목 `key_found`(있음/없음/모름)로 판단하고 보관소를 다시 열지 않는다. 토큰 값은 읽지 않는다.
  · 허용 목록 수와 확인 대기 건수 숫자 둘만 공급자가 읽는다. 채팅 번호·요약은 뷰모델에 없다.
  · 상태 파일이 깨졌으면 오류로 표시하고 숫자를 지어내지 않는다. 모든 공급자 호출은 작업 스레드로 넘기는 일감 안에서만 일어난다(시험이 소스를 훑는다).
"""
from __future__ import annotations

from dataclasses import replace

from .jobs import JobFailure
from .text import T

STATE_KEY = "telegram-load"                                  # 운영 상태 읽는 작업의 이름


def _stamped(item, epoch):
    return replace(item, epoch=epoch) if hasattr(item, "epoch") else item


def _token_line(conn_data):
    """연결 데이터의 텔레그램 항목으로 토큰 등록 여부 한 줄 — 항목 없음/값 있음/항목만 있음/모름 넷을 구분한다."""
    purposes = getattr(conn_data, "purposes", ()) or ()
    purpose = next((item for item in purposes if getattr(item, "key", "") == "telegram"), None)
    entries = getattr(purpose, "entries", ()) or () if purpose is not None else ()
    if not entries:
        return T["tg_token_missing"]
    found = [getattr(entry, "key_found", None) for entry in entries]
    if any(value is True for value in found):
        return T["tg_token_registered"]
    if any(value is None for value in found):
        return T["tg_token_unknown"]
    return T["tg_token_entry_only"]


class TelegramController:
    def __init__(self, provider, runner):
        self.provider, self.runner = provider, runner
        self.state = "loading"
        self.data = None
        self.failure = None
        self.failed_at = None
        self.epoch = 0
        self.requested = False                               # 운영 상태 읽기를 한 번 시작했나(구역을 그릴 때 한 번만 읽고 자동으로 되풀이하지 않는다)

    @property
    def loading(self):
        return self.runner.running(STATE_KEY)

    def wants_state(self):
        """화면이 운영 상태 읽기를 시작해야 하나 — 아직 한 번도 읽지 않았고 읽는 중도 아닐 때만(되풀이하지 않는다)."""
        return bool(not self.requested and not self.loading)

    def start_load_state(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """운영 상태를 작업 스레드에서 읽는다 — 이미 읽는 중이면 None(공급자를 부르지 않는다)."""
        if self.requested:
            return None
        self.requested = True
        if self.data is None or self.state == "error":
            self.state = "loading"
        epoch = self.epoch
        job = self.runner.start(STATE_KEY, lambda progress, cancelled: _stamped(self.provider.load_state(progress, cancelled), epoch), on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.requested = False
            return None
        return job

    def is_stale(self, item):
        stamp = getattr(item, "epoch", None)
        return stamp is not None and stamp != self.epoch

    def apply_loaded(self, data):
        """읽은 운영 상태를 받는다 → 받았으면 True. 낡은 세대면 버리고 False."""
        if self.is_stale(data):
            return False
        self.data, self.failure, self.state = data, None, "normal"
        return True

    def apply_load_failed(self, failure, when=None):
        from .app_state import clean_failure
        self.failure, self.failed_at, self.state = clean_failure(failure), when, "error"

    def apply_cancelled(self):
        self.state = "normal" if self.data is not None else "error"

    def apply_unexpected(self, error, when=None):
        from .app_state import clean_failure
        self.data = None
        self.epoch += 1
        self.failure, self.failed_at, self.state = clean_failure(JobFailure(T["job_failed"], code=type(error).__name__)), when, "error"

    def connection_view(self, conn_data):
        """설정 텔레그램 카드 안 운영 구역 뷰모델 — 단추 없이 상태 줄만 있다."""
        lines = [_token_line(conn_data)]
        if self.state == "normal" and self.data is not None:
            lines.append(T["tg_allowed_count"].format(n=self.data.allowed_count) if self.data.allowed_count else T["tg_allowed_none"])
            lines.append(T["tg_pending_count"].format(n=self.data.pending_count) if self.data.pending_count else T["tg_pending_none"])
        elif self.state == "error":
            failure = getattr(self.failure, "user_message", "") if self.failure is not None else ""
            lines.append(failure or T["tg_load_failed"])
        else:
            lines.append(T["tg_loading"])
        lines += [T["tg_polling_off"], T["tg_nlp_off"], T["tg_auto_publish_off"]]
        return {"visible": True, "title": T["tg_title"], "desc": T["tg_desc"], "a11y": T["tg_a11y"], "state": self.state, "lines": lines}
