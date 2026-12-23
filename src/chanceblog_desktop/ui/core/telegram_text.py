"""설정 텔레그램 카드 안 '운영 구역'(단계 1, 표시 전용)의 문구 — `text.py`의 `T`에 합쳐진다(`T.update(TELEGRAM_T)`). 쉬운 한국어(해요체)로 썼고, 결과를 약속하는 표현·영문 오류 코드는 없다.
이 파일에는 토큰 값·채팅 번호·확인 대기 요약이 없다(숫자 둘만 화면에 나간다).
"""
from __future__ import annotations

TELEGRAM_T = {
    "tg_title": "텔레그램 운영 상태",
    "tg_desc": "지금 상태를 보여 주기만 해요. 여기서 켜거나 실행하지 않아요.",
    "tg_loading": "운영 상태를 읽고 있어요.",
    "tg_load_failed": "운영 상태를 읽지 못했어요. 상태 파일이 깨졌으면 고치지 않고 그대로 두었어요.",
    "tg_token_registered": "봇 토큰이 등록되어 있어요.",
    "tg_token_missing": "봇 토큰이 아직 등록되지 않았어요.",
    "tg_token_entry_only": "봇 토큰 항목은 있지만 값이 없어요.",
    "tg_token_unknown": "봇 토큰이 등록됐는지 확인하지 못했어요.",
    "tg_allowed_none": "허용 목록에 등록된 채팅이 없어요.",
    "tg_allowed_count": "허용 목록에 채팅 {n}개가 등록되어 있어요.",
    "tg_pending_none": "확인 대기 중인 일이 없어요.",
    "tg_pending_count": "확인 대기 중인 일이 {n}건 있어요.",
    "tg_polling_off": "메시지를 받는 일(폴링)은 멈춰 있어요.",
    "tg_nlp_off": "자연어 해석은 꺼져 있어요.",
    "tg_auto_publish_off": "자동 발행은 꺼져 있어요.",
    "tg_a11y": "텔레그램 운영 상태 구역",
}
