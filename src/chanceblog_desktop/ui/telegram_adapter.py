"""설정 텔레그램 카드 안 '운영 구역'(단계 1, 표시 전용)의 실제 공급자 — 서비스를 화면이 아는 모양(`ui/core/telegram.py`)으로 맞추는 얇은 어댑터다.
부르는 서비스 함수는 `service/telegram.py`의 `load_state` **읽기 하나뿐**이다. 토큰 값을 읽지 않고, 폴링·등록·결정 실행을 부르지 않으며,
상태 파일이 깨졌으면 고치거나 지우지 않고 쉬운 안내로 바꾼다. 돌려주는 것은 허용 목록 수와 확인 대기 건수 숫자 둘뿐이다 —
채팅 번호·후보 번호·확인 대기 요약은 이 파일을 나가지 않는다. 모든 공개 메서드는 작업 스레드에서만 불리고 끝 두 인자는 `progress, cancelled`다.
이 모듈은 PySide6도 스위치도 모른다.
"""
from __future__ import annotations

from ..errors import AppError
from ..service.context import make_context
from .adapters import is_folder
from .core.jobs import JobCancelled
from .core.telegram import TelegramData, TelegramFailure, TelegramProvider
from .core.text import T


class ServiceTelegramProvider(TelegramProvider):
    sample = False

    def __init__(self, data_dir=None, *, context_factory=None):
        self._data_dir, self._factory = data_dir, context_factory or make_context

    def load_state(self, progress, cancelled):
        if cancelled():
            raise JobCancelled()
        if self._data_dir is not None and not is_folder(self._data_dir):
            raise TelegramFailure(T["data_dir_missing"], code="DATA_DIR_NOT_FOUND", kind="io")
        try:
            ctx = self._factory(data_dir=self._data_dir)
            from ..service import telegram as telegram_service
            reading = ctx.reading_only()
            state = telegram_service.load_state(reading)
            exists = telegram_service.state_file_exists(reading)
        except AppError as error:
            kind = "corrupt" if error.code == "TELEGRAM_STATE_INVALID" else "internal"
            raise TelegramFailure(T["tg_load_failed"], code=error.code, kind=kind) from None
        return TelegramData(allowed_count=len(state.allowed_chat_ids), pending_count=len(state.pending), state_file=exists)


__all__ = ["ServiceTelegramProvider"]
