"""설정 텔레그램 카드 안 '텔레그램 연결 상태' 한눈 카드(단계 1, 표시 전용) — 뷰모델(`TelegramController.connection_view`)을 공통 부품(`components.py`)으로 조립하기만 한다.
상태 파일 존재·봇 토큰 설정 여부·허용 채팅 수·확인 대기 건수·마지막 연결 시험·동작 스위치(접속 스위치·폴링·자연어 해석·자동 발행)를 이름표와 배지 줄로 보인다. **단추는 없다**(연결 시험은 같은 카드 위쪽 봇 토큰 항목의 기존 `연결 시험` 단추를 그대로 쓴다).
비밀을 받지 않는다: 토큰 값·길이·앞뒤 글자·채팅 번호·확인 대기 요약은 뷰모델에도 이 구역에도 없다. 모든 글은 글자 위젯으로만 그린다(서식 글 위젯 없음).
읽기는 이 구역을 그릴 때 한 번 시작하고(`shell.telegram_state_wanted` — 파일만 읽는다, 접속 0) 이 파일은 서비스도 어댑터도 가져오지 않는다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from . import components as UI


def _row(label, badge, parent_spacing):
    line = QHBoxLayout()
    line.setSpacing(parent_spacing)
    line.addWidget(UI.label(label, "caption"), 0, Qt.AlignTop)
    line.addWidget(UI.Badge(badge["tone"], badge["text"]), 0, Qt.AlignTop)
    line.addStretch(1)
    return line


def telegram_section(vm, shell, emphasize=True):
    """연결 상태 한눈 카드 위젯 — `vm`은 `TelegramController.connection_view()`의 값(`visible`이 참일 때만 부른다)."""
    shell.telegram_state_wanted()                                                # 한 번만 — 파일만 읽는다(접속 0)
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(K.SPACE["2"])
    box.setAccessibleName(vm["a11y"])
    column.addWidget(UI.label(vm["title"], "small"))
    column.addWidget(UI.label(vm["desc"], "caption", wrap=True))
    for row in vm["rows"]:
        column.addLayout(_row(row["label"], row, K.SPACE["2"]))
    for row in vm["switches"]:
        column.addLayout(_row(row["label"], row, K.SPACE["2"]))
    for note in vm["notes"]:
        column.addWidget(UI.label(note, "caption", wrap=True))
    return box
