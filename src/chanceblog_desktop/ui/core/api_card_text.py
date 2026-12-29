"""설정 'API 카드' 화면(확인 요청 079 ①)의 문구 — `text.py` 의 `T` 에 합쳐진다(`T.update(API_CARD_T)`).

카드 하나가 키 하나다. 문장에는 별칭(가린 뒤 줄인 글)·제공처 이름·상태·등록 시각만 들어가고 키 값·일부 글자·길이는 어느 문장에도 없다.
제공처는 지금 있는 여섯 가지뿐이다(구글 블로그 연결·구글 Gemini·네이버 API HUB·네이버 검색광고·이미지 제공처·텔레그램 봇).
"""
from __future__ import annotations

API_CARD_T = {
    "apicard_title": "연결 키",
    "apicard_desc": "서비스에 연결할 때 받은 키를 한 장씩 카드처럼 보여 드려요. 키는 Windows 자격 증명 관리자에만 있어요.",
    "apicard_create": "새 연결 키 등록",
    "apicard_create_a11y": "새 연결 키 등록 — 서비스를 먼저 골라요",
    "apicard_empty": "아직 등록한 키가 없어요. 키가 없어도 핵심 기능은 써요.",
    "apicard_count": "키 {n}개",
    "apicard_fallback": "아래 카드와 같은 키예요.",
    "apicard_gemini_note": "AI 직접 호출은 꺼져 있어요.",
    "apicard_masked": "••••••••",
    "apicard_field": "{field}: {masked}",
    "apicard_registered": "등록 시각: {when}",
    "apicard_registered_unknown": "등록 시각: 알 수 없어요",
    "apicard_status": "상태: {state}",
    "apicard_provider": "제공처: {name}",
    "apicard_card_a11y": "{alias} 연결 키, {provider}, {state}",
    "apicard_unnamed": "이름 없는 키",
    "apicard_choose_title": "어느 서비스의 키인가요?",
    "apicard_choose_desc": "서비스를 고르면 입력 창이 열려요. 저장은 '저장' 을 누를 때만 해요.",
    "apicard_choose_cancel": "취소",
    "apicard_provider_blogger": "구글 블로그 연결",
    "apicard_provider_ai_assist": "구글 Gemini",
    "apicard_provider_naver_apihub": "네이버 API HUB",
    "apicard_provider_naver_searchad": "네이버 검색광고",
    "apicard_provider_image_provider": "이미지 제공처",
    "apicard_provider_telegram": "텔레그램 봇",
    "apicard_provider_with": "{provider} · {sub}",
    "apicard_reason_off": "이 빌드에서는 이 서비스의 키 입력을 받지 않아요. 이미 넣어 둔 키는 그대로 보여요.",
    "apicard_reason_full": "이 서비스는 키를 더 둘 수 없어요. 바꾸려면 기존 키를 먼저 지워 주세요.",
    "apicard_reason_store": "이 컴퓨터에서는 키 저장소를 쓸 수 없어요.",
    "apicard_reason_busy": "저장하는 중이에요. 끝나면 눌러 주세요.",
    "apicard_reason_readonly": "이 화면에서는 읽기만 할 수 있어요.",
    "apicard_reason_none": "지금 만들 수 있는 키가 없어요.",
    # 연결 상태 한 줄 목록(설정 기본 탭) — 점·서비스명·한 단어 상태, 상세는 펼침 안
    "apistatus_title": "연결 상태",
    "apistatus_desc": "서비스별 연결 상태를 한 줄로 보여 드려요. ‘상세’를 펼치면 키와 등록 시각, 사용량이 보여요.",
    "apistatus_summary": "연결됨 {connected} · 확인 필요 {check}",
    "apistatus_none": "아직 등록한 연결 키가 없어요. ‘새 연결 키 등록’으로 하나 더해 보세요.",
    "apistatus_detail": "상세", "apistatus_detail_close": "접기",
    "apistatus_detail_a11y": "{name} 연결 상세, {state}",
    "apistatus_row_a11y": "{name}, {provider}, {state}",
    "apistatus_state_connected": "연결됨", "apistatus_state_check": "확인 필요", "apistatus_state_auth": "인증 오류", "apistatus_state_limited": "요청 한도 도달",
    "apistatus_state_not_connected": "연결 안 됨", "apistatus_state_nokey": "키 없음", "apistatus_state_off": "꺼짐", "apistatus_state_prep": "준비 중",
    "apistatus_more": "외 {n}개",
}
