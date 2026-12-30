"""설정 텔레그램 카드 안 '운영 구역'(단계 1, 표시 전용)이 아는 값과 공급자의 모양 — 화면은 이 모양만 안다.
실제 서비스(`service/telegram.py`의 `load_state` 읽기 하나)는 얇은 어댑터(`ui/telegram_adapter.py`)가 같은 모양으로 맞추고, 메모리에서만 일하는 가짜(`telegram_fake.py`)가 예시·시험을 맡는다.

규칙:
  · **원문 값을 받지 않는다** — 허용 목록 수와 확인 대기 건수 숫자 둘뿐이다. 채팅 번호·후보 번호·확인 대기 요약·토큰 값은 이 값들에 어디에도 없다.
  · 공급자의 메서드는 **작업 스레드**에서만 불린다(끝 두 인자는 `progress, cancelled`). 화면 스레드는 공급자를 부르지 않는다.
  · 읽기는 파일도 폴더도 만들지 않고 접속하지 않는다. 폴링·등록·결정 실행은 단계 1에 없다(단추도 없다).
PySide6 도 서비스도 파일도 모른다.
"""
from __future__ import annotations

from dataclasses import dataclass

from .jobs import JobFailure

KINDS_OF_FAILURE = ("corrupt", "io", "internal")
# 지금 앱에서 도는 동작 스위치 — 폴링(`service.telegram.poll_once`)을 화면에서 부르는 곳이 없고,
# 자연어 해석기를 꽂는 곳도, 자동 발행을 켜는 곳도 없어 모두 꺼짐이다(기본 꺼짐).
# 하나라도 붙이는 변경을 하면 이 표와 카드 문구를 함께 고친다(시험이 기본값을 지킨다).
RUNTIME_SWITCHES = (("polling", False), ("nlp", False), ("auto_publish", False))


class TelegramFailure(JobFailure):
    """텔레그램 운영 구역의 실패 — 쉬운 문장(`user_message`)과 진단용 코드, 화면이 다르게 다룰 종류(`kind`). 문장에 들어가는 값은 고정 이름뿐이다."""

    def __init__(self, user_message, code="", *, kind="internal", retryable=True):
        super().__init__(user_message, code, retryable)
        self.kind = kind if kind in KINDS_OF_FAILURE else "internal"


@dataclass(frozen=True)
class TelegramData:
    allowed_count: int = 0                                   # 허용 목록에 등록된 채팅 수(번호 자체는 없다)
    pending_count: int = 0                                   # 확인 대기 건수(요약·번호는 없다)
    state_file: bool = False                                 # 데이터 폴더에 telegram.json 상태 파일이 있나(내용·경로는 없다)
    sample: bool = False
    epoch: object = None                                     # 컨트롤러가 읽기를 시작할 때 붙이는 세대 번호(공급자는 비워 둔다)


class TelegramProvider:
    """공급자 틀 — 실제는 `ui/telegram_adapter.py`, 시험·예시는 가짜. 모든 메서드는 작업 스레드에서만 불린다."""

    sample = False

    def load_state(self, progress, cancelled):
        raise NotImplementedError
