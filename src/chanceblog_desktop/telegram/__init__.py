"""텔레그램 1단계(알림·승인 단추·규칙 명령, 결정 D-1174) — 설계 계약은 docs/TELEGRAM_NLP.md.

`core` 는 접속 없는 상태 기계(허용 목록·확인 대기·만료), `client` 는 접속 틀(`net/`)을 지나는
Bot API 어댑터다. 스위치는 운영자 지시로 켜진 채 나가고(D-1179), 자연어 AI 해석은 2단계 모듈이 맡는다.
"""
from __future__ import annotations
