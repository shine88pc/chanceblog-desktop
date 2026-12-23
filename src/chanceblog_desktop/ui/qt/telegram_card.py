"""설정 텔레그램 카드 안 '운영 구역'(단계 1, 표시 전용) — 뷰모델(`TelegramController.connection_view`)을 공통 부품(`components.py`)으로 조립하기만 한다.
토큰 등록 여부·허용 목록 수·확인 대기 건수·폴링 중지·자연어 해석 꺼짐·자동 발행 꺼짐을 줄로만 보인다. **단추는 없다**(눌러도 아무 일 없는 단추를 미리 만들지 않는다).
비밀을 받지 않는다: 토큰 값·채팅 번호·확인 대기 요약은 뷰모델에도 이 구역에도 없다. 모든 글은 글자 위젯으로만 그린다(서식 글 위젯 없음).
읽기는 이 구역을 그릴 때 한 번 시작하고(`shell.telegram_state_wanted` — 파일만 읽는다, 접속 0) 이 파일은 서비스도 어댑터도 가져오지 않는다.
"""
from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..core import tokens as K
from . import components as UI


def telegram_section(vm, shell, emphasize=True):
    """운영 구역 위젯 — `vm`은 `TelegramController.connection_view()`의 값(`visible`이 참일 때만 부른다)."""
    shell.telegram_state_wanted()                                                # 한 번만 — 파일만 읽는다(접속 0)
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(K.SPACE["2"])
    box.setAccessibleName(vm["a11y"])
    column.addWidget(UI.label(vm["title"], "small"))
    column.addWidget(UI.label(vm["desc"], "caption", wrap=True))
    for line in vm["lines"]:
        column.addWidget(UI.label(line, "small", wrap=True))
    return box
