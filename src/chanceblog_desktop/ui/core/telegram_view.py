"""설정 텔레그램 카드 안 '텔레그램 연결 상태' 한눈 카드(단계 1, 표시 전용)의 상태·동작·뷰모델 — 순수 파이썬(화면 도구를 모른다). Qt 화면은 `connection_view()`가 만든 딕셔너리를 그리기만 한다.

흐름과 규칙:
  · **표시 전용이다** — 폴링 시작·중지, 등록, 결정 실행 단추가 없다. 읽기는 구역을 그릴 때 한 번만 시작하고 되풀이하지 않는다.
  · **토큰 등록 여부는 기존 연결 데이터를 재사용한다** — 설정 화면이 이미 읽은 연결 데이터의 텔레그램 항목 `key_found`(있음/없음/모름)로 판단하고 보관소를 다시 열지 않는다. 토큰 값·길이·앞뒤 글자는 읽지도 않는다.
  · 허용 목록 수·확인 대기 건수·`telegram.json` 상태 파일 존재 여부만 공급자가 읽는다. 채팅 번호·요약·후보 번호는 뷰모델에 없다.
  · 동작 스위치는 실제 상수 기준이다 — 접속 스위치는 `open_state.read_open_state()`의 열린 용도(`KIND_TELEGRAM`), 폴링·자연어 해석·자동 발행은 `RUNTIME_SWITCHES`(모두 기본 꺼짐)다.
  · 마지막 연결 시험 시각·결과는 연결 데이터의 기존 로컬 기록(`checked`·`check`·`last_ok`)이 있을 때만 보이고 없으면 '시험 기록 없음'이다(기록을 지어내지 않는다).
  · 화면에 아직 연결되지 않은 것(메시지 받기 화면·허용 목록 등록 화면, PC-017 대기)은 있는 사실 그대로 한 줄로 구분해 적는다.
  · 상태 파일이 깨졌으면 오류로 표시하고 숫자를 지어내지 않는다. 모든 공급자 호출은 작업 스레드로 넘기는 일감 안에서만 일어난다(시험이 소스를 훑는다).
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

from . import open_state
from .jobs import JobFailure
from .telegram import RUNTIME_SWITCHES
from .text import T

STATE_KEY = "telegram-load"                                  # 운영 상태 읽는 작업의 이름
KST = timezone(timedelta(hours=9))
CHECK_WORDS = {"ok": "tg_test_ok", "auth_failed": "tg_test_auth", "error": "tg_test_error"}     # 기존 연결 데이터의 시험 결과 이름 → 문구표 열쇠(모르는 값은 기록으로 치지 않는다)
SWITCH_LABELS = (("polling", "tg_sw_polling"), ("nlp", "tg_sw_nlp"), ("auto_publish", "tg_sw_auto"))


def _stamped(item, epoch):
    return replace(item, epoch=epoch) if hasattr(item, "epoch") else item


def _when(stamp):
    """UTC `YYYY-MM-DDTHH:MM:SSZ` → 한국 시간 `YYYY-MM-DD HH:MM`. 모르거나 모양이 틀리면 ''(기록을 지어내지 않는다)."""
    try:
        return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(KST).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return ""


def _telegram_parts(conn_data):
    """연결 데이터에서 텔레그램 용도와 첫 항목을 꺼낸다 — 항목이 없으면 (용도, None)."""
    purposes = getattr(conn_data, "purposes", ()) or ()
    purpose = next((item for item in purposes if getattr(item, "key", "") == "telegram"), None)
    entries = (getattr(purpose, "entries", ()) or ()) if purpose is not None else ()
    return purpose, (entries[0] if entries else None)


def _token_row(entries):
    """봇 토큰 설정 여부 한 줄 — 항목 없음/값 있음/항목만 있음/모름 넷을 구분한다. 값·길이·앞뒤 글자는 없다."""
    if not entries:
        return {"key": "token", "label": T["tg_row_token"], "text": T["tg_token_unset"], "tone": "muted"}
    found = [getattr(item, "key_found", None) for item in entries]
    if any(value is True for value in found):
        return {"key": "token", "label": T["tg_row_token"], "text": T["tg_token_set"], "tone": "ok"}
    if any(value is None for value in found):
        return {"key": "token", "label": T["tg_row_token"], "text": T["tg_token_unknown"], "tone": "warning"}
    return {"key": "token", "label": T["tg_row_token"], "text": T["tg_token_entry_only"], "tone": "warning"}


def _last_test_row(entry):
    """마지막 연결 시험 한 줄 — 기존 로컬 기록(checked·check·last_ok)만 읽는다. 없으면 '시험 기록 없음'."""
    when = _when(getattr(entry, "checked", "")) if entry is not None else ""
    check = getattr(entry, "check", "") if entry is not None else ""
    if when and check in CHECK_WORDS:
        tone = "ok" if check == "ok" else ("danger" if check == "auth_failed" else "warning")
        return {"key": "test", "label": T["tg_row_test"], "text": T[CHECK_WORDS[check]].format(when=when), "tone": tone}
    success = _when(getattr(entry, "last_ok", "")) if entry is not None else ""
    if success:
        return {"key": "test", "label": T["tg_row_test"], "text": T["tg_test_ok"].format(when=success), "tone": "ok"}
    return {"key": "test", "label": T["tg_row_test"], "text": T["tg_test_none"], "tone": "muted"}


def _switch_rows():
    """동작 스위치 줄 — 접속 스위치는 실제 스위치를 읽는 한 곳(`open_state`)의 열린 용도, 나머지 셋은 `RUNTIME_SWITCHES`(모두 기본 꺼짐)."""
    opened = open_state.KIND_TELEGRAM in open_state.read_open_state().kinds
    rows = [{"key": "switch", "label": T["tg_sw_switch"], "text": T["tg_sw_switch_on"] if opened else T["tg_sw_switch_off"], "tone": "info" if opened else "muted"}]
    for key, label_key in SWITCH_LABELS:
        on = next((bool(value) for name, value in RUNTIME_SWITCHES if name == key), False)
        rows.append({"key": key, "label": T[label_key], "text": T["tg_on"] if on else T["tg_off"], "tone": "info" if on else "muted"})
    return rows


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
        """설정 텔레그램 카드 안 '텔레그램 연결 상태' 한눈 카드 뷰모델 — 단추 없이 상태 줄만 있다.
        `rows`(연결 상태 요약)·`switches`(동작 스위치)·`notes`(안내 한 줄들)로 나뉘고, 비밀값은 어디에도 없다."""
        purpose, entry = _telegram_parts(conn_data)
        entries = (getattr(purpose, "entries", ()) or ()) if purpose is not None else ()
        rows, notes = [], []
        if self.state == "normal" and self.data is not None:
            rows.append({"key": "file", "label": T["tg_row_file"], "text": T["tg_file_yes"] if self.data.state_file else T["tg_file_no"], "tone": "ok" if self.data.state_file else "muted"})
        rows.append(_token_row(entries))
        if self.state == "normal" and self.data is not None:
            allowed = self.data.allowed_count
            rows.append({"key": "allowed", "label": T["tg_row_allowed"], "text": T["tg_allowed_count"].format(n=allowed) if allowed else T["tg_allowed_none"], "tone": "ok" if allowed else "muted"})
            pending = self.data.pending_count
            rows.append({"key": "pending", "label": T["tg_row_pending"], "text": T["tg_pending_count"].format(n=pending) if pending else T["tg_pending_none"], "tone": "info" if pending else "muted"})
        rows.append(_last_test_row(entry))
        if self.state == "error":
            failure = getattr(self.failure, "user_message", "") if self.failure is not None else ""
            notes.append(failure or T["tg_load_failed"])
        elif self.state == "loading" or self.data is None:
            notes.append(T["tg_loading"])
        notes += [T["tg_pc017_wiring"], T["tg_pc017_wait"]]
        if purpose is not None and bool(getattr(purpose, "can_test", False)):
            notes += [T["tg_test_guide"], T["tg_test_meaning"]]
        return {"visible": True, "title": T["tg_title"], "desc": T["tg_desc"], "a11y": T["tg_a11y"], "state": self.state, "rows": rows, "switches": _switch_rows(), "notes": notes}
