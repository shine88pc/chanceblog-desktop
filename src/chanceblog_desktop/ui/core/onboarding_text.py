"""첫 실행 연결 마법사(`onboarding.py`)의 문구 — `text.py` 의 `T` 에 합쳐진다(`T.update(ONBOARDING_T)`). 쉬운 한국어(`~해요`)로 새로 썼다.

이 파일에는 실제 블로그 주소·이름·키 값이 없다 — 화면 이름은 실제 화면(블로그 관리·관심 주제 관리·설정·AI 보조·데이터 연결·텔레그램 봇)의 이름 그대로이고,
안내는 로컬 폴더·파일·`settings.json` 값을 읽지 않는 고정 문장이다.
"""
from __future__ import annotations

ONBOARDING_T = {
    "onb_title": "첫 실행 연결 마법사",
    "onb_progress": "{n}/{total}단계 · {name}",
    "onb_steps_heading": "연결 순서",
    "onb_step_a11y": "{n}단계 {text} — {state}",
    "onb_step_state_done": "끝남", "onb_step_state_now": "지금 단계", "onb_step_state_todo": "아직",
    # 단계 넷 — 실제 앱의 연결 구조 순서: 블로그 준비 → 구글 AI 키(선택) → 네이버 검색어 트렌드(선택) → 텔레그램 알림(선택)
    "onb_step_blog_title": "블로그 준비",
    "onb_step_blog_desc": "블로그 관리에서 글을 쓸 블로그 주소와 이름을 넣어요. 관심 주제는 선택사항이라, 관심 주제 관리에서 주제를 승인하지 않아도 직접 주제를 적거나 사진·레퍼런스로 초안을 시작할 수 있어요. 키가 없어도 여기까지는 바로 할 수 있어요.",
    "onb_step_ai_title": "구글 AI 키 (선택)",
    "onb_step_ai_desc": "글 품질 보완을 AI에게 부탁하려면 설정 화면의 AI 보조에 구글 AI 키를 넣어요. 넣지 않아도 앱은 그대로 쓸 수 있어요.",
    "onb_step_naver_title": "네이버 검색어 트렌드 (선택)",
    "onb_step_naver_desc": "설정 화면의 데이터 연결에 네이버 API 허브 키를 넣으면 후보의 최근 관심도를 볼 수 있어요. 지금은 넣지 않아도 돼요.",
    "onb_step_telegram_title": "텔레그램 알림 (선택)",
    "onb_step_telegram_desc": "텔레그램 봇으로 알림을 받으려면 설정 화면의 텔레그램 카드에서 연결 상태를 확인해요. 알림을 받지 않아도 앱은 그대로 쓸 수 있어요.",
    # 바로 갈 화면 단추
    "onb_action_blogs": "블로그 관리 열기", "onb_action_blogs_a11y": "블로그 관리 화면을 열어 블로그 주소와 이름 넣기",
    "onb_action_settings": "설정 열기", "onb_action_settings_a11y": "설정 화면을 열어 {name} 연결 확인하기",
    # 단추
    "onb_prev": "이전", "onb_prev_a11y": "이전 단계로 돌아가기",
    "onb_next": "다음", "onb_next_a11y": "다음 단계로 가기",
    "onb_skip": "건너뛰기", "onb_skip_a11y": "이번에는 건너뛰고 나중에 다시 보기",
    "onb_finish": "마치기", "onb_finish_a11y": "마치고 다시 보지 않기",
    "onb_save_failed": "마쳤다는 표시를 저장하지 못했어요. 다음에 앱을 열면 마법사가 다시 보여요.",
    # 설정 화면의 다시 열기 카드
    "onb_entry_title": "첫 실행 연결 마법사",
    "onb_entry_desc": "블로그·AI 키·검색어 트렌드·텔레그램을 어느 순서로 연결하는지 다시 볼 수 있어요.",
    "onb_entry_open": "연결 마법사 다시 열기", "onb_entry_open_a11y": "첫 실행 연결 마법사 다시 열기",
    "onb_dialog_a11y": "첫 실행 연결 마법사 — 지금 {n}/{total}단계, {name}",
}
