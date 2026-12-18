"""텔레그램 1단계(알림·승인 단추·규칙 명령, 결정 D-1174) — 설계 계약은 docs/TELEGRAM_NLP.md.

`core` 는 접속 없는 상태 기계(허용 목록·확인 대기·만료), `client` 는 접속 틀(`net/`)을 지나는
Bot API 어댑터다. 스위치는 꺼진 채로 시작하고, 자연어 AI 해석은 2단계라 여기에 없다.
"""
from __future__ import annotations
