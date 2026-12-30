"""가짜 텔레그램 공급자 — 메모리에서만 일한다(예시 화면·시험). 서비스·파일·네트워크를 모른다(단계 1, 표시 전용).
시험을 돕는 칸: `calls`(부른 메서드 이름)·`threads`(부른 스레드)·`fail_next`(다음 호출을 일부러 실패시킴).
"""
from __future__ import annotations

import threading

from .jobs import JobCancelled
from .telegram import TelegramData, TelegramFailure, TelegramProvider
from .text import T


def broken_state_failure():
    """상태 파일이 깨진 경우의 실패 — 어댑터가 내는 것과 같은 모양(쉬운 안내 + 종류 corrupt)."""
    return TelegramFailure(T["tg_load_failed"], code="TELEGRAM_STATE_INVALID", kind="corrupt")


class FakeTelegramProvider(TelegramProvider):
    sample = True

    def __init__(self, *, allowed_count=0, pending_count=0, state_file=False):
        self.allowed_count, self.pending_count, self.state_file = allowed_count, pending_count, state_file
        self.calls = []
        self.threads = {}
        self.fail_next = None                                # 다음 호출이 낼 실패(시험이 넣는다)

    def load_state(self, progress, cancelled):
        self.calls.append("load_state")
        self.threads["load_state"] = threading.current_thread().name
        if cancelled():
            raise JobCancelled()
        if self.fail_next is not None:
            failure, self.fail_next = self.fail_next, None
            raise failure
        return TelegramData(allowed_count=self.allowed_count, pending_count=self.pending_count, state_file=self.state_file, sample=True)
