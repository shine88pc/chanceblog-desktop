"""설정 텔레그램 카드 안 '텔레그램 연결 상태' 한눈 카드(단계 1, 표시 전용)의 문구 — `text.py`의 `T`에 합쳐진다(`T.update(TELEGRAM_T)`). 쉬운 한국어(해요체)로 썼고, 결과를 약속하는 표현·영문 오류 코드는 없다.
이 파일에는 토큰 값·채팅 번호·확인 대기 요약이 없다(등록 여부와 숫자만 화면에 나간다).
"""
from __future__ import annotations

TELEGRAM_T = {
    "tg_title": "텔레그램 연결 상태",
    "tg_desc": "지금 상태를 보여 주기만 해요. 여기서 켜거나 실행하지 않아요.",
    "tg_loading": "운영 상태를 읽고 있어요.",
    "tg_load_failed": "운영 상태를 읽지 못했어요. 상태 파일이 깨졌으면 고치지 않고 그대로 두었어요.",
    # 연결 상태 요약 줄 — 이름표
    "tg_row_file": "상태 파일 telegram.json",
    "tg_row_token": "봇 토큰",
    "tg_row_allowed": "허용 채팅",
    "tg_row_pending": "확인 대기",
    "tg_row_test": "마지막 연결 시험",
    # 상태 파일(telegram.json) 존재 여부
    "tg_file_yes": "있음",
    "tg_file_no": "아직 없음",
    # 봇 토큰 설정 여부 — 값·길이·앞뒤 글자는 절대 없다
    "tg_token_set": "설정됨",
    "tg_token_unset": "미설정",
    "tg_token_entry_only": "미설정(항목만 있음)",
    "tg_token_unknown": "확인하지 못함",
    # 허용 채팅·확인 대기 — 개수만
    "tg_allowed_count": "{n}개",
    "tg_allowed_none": "등록 없음",
    "tg_pending_count": "{n}건",
    "tg_pending_none": "없음",
    # 마지막 연결 시험 — 기존 로컬 기록이 있을 때만, 없으면 시험 기록 없음
    "tg_test_ok": "성공 · {when}",
    "tg_test_auth": "인증 실패 · {when}",
    "tg_test_error": "확인하지 못함 · {when}",
    "tg_test_none": "시험 기록 없음",
    # 동작 스위치 — 실제 상수 기준(기본 꺼짐)
    "tg_sw_switch": "텔레그램 접속 스위치",
    "tg_sw_switch_on": "켜짐 · 연결 시험만",
    "tg_sw_switch_off": "꺼짐",
    "tg_sw_polling": "메시지 받기(폴링)",
    "tg_sw_nlp": "자연어 해석",
    "tg_sw_auto": "자동 발행",
    "tg_on": "켜짐",
    "tg_off": "꺼짐",
    # 아직 화면에 연결되지 않은 것 — 있는 사실 그대로
    "tg_pc017_wiring": "메시지 받기와 허용 목록 등록 화면은 아직 없어요.",
    "tg_pc017_wait": "실제 봇 확인(PC-017)은 그 뒤에 해요.",
    # 기존 연결 시험 동선 안내(연결 시험 단추가 있는 카드일 때만)
    "tg_test_guide": "연결 시험은 위 봇 토큰 항목에서 할 수 있어요.",
    "tg_test_meaning": "연결 시험은 메시지를 보내지 않아요.",
    "tg_a11y": "텔레그램 연결 상태 카드",
}
