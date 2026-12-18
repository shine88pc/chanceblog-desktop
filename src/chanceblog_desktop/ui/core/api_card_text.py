"""설정 'API 카드' 화면(확인 요청 079 ①)의 문구 — `text.py` 의 `T` 에 합쳐진다(`T.update(API_CARD_T)`).

카드 하나가 키 하나다. 문장에는 별칭(가린 뒤 줄인 글)·제공처 이름·상태·등록 시각만 들어가고 키 값·일부 글자·길이는 어느 문장에도 없다.
제공처는 지금 있는 여섯 가지뿐이다(구글 블로그 연결·구글 Gemini·네이버 API HUB·네이버 검색광고·이미지 제공처·텔레그램 봇).
"""
from __future__ import annotations

API_CARD_T = {
    "apicard_title": "API 카드",
    "apicard_desc": "키 하나가 카드 하나예요. 값은 점으로만 보이고 저장한 뒤에는 다시 보여 드리지 않아요. 키는 이 컴퓨터의 Windows 자격 증명 관리자에만 있어요.",
    "apicard_create": "새 API 카드 만들기",
    "apicard_create_a11y": "새 API 카드 만들기 — 제공처를 먼저 골라요",
    "apicard_empty": "아직 만든 API 카드가 없어요. '새 API 카드 만들기' 를 눌러 키를 넣어 주세요. 키가 없어도 모든 핵심 기능은 그대로 써요.",
    "apicard_count": "카드 {n}장",
    "apicard_fallback": "아래의 용도별 연결 카드에서도 같은 키를 그대로 볼 수 있어요. 어느 쪽에서 지우거나 별칭을 바꿔도 같은 키예요.",
    "apicard_gemini_note": "구글 Gemini 카드는 키를 넣어 두는 데까지만 해요. AI를 직접 부르는 기능은 꺼져 있어요.",
    "apicard_masked": "••••••••",
    "apicard_field": "{field}: {masked}",
    "apicard_registered": "등록 시각: {when}",
    "apicard_registered_unknown": "등록 시각: 알 수 없어요",
    "apicard_status": "상태: {state}",
    "apicard_provider": "제공처: {name}",
    "apicard_card_a11y": "{alias} API 카드, {provider}, {state}",
    "apicard_unnamed": "이름 없는 카드",
    "apicard_choose_title": "어느 제공처의 카드인가요?",
    "apicard_choose_desc": "제공처를 고르면 그 제공처가 쓰는 칸만 있는 입력 창이 열려요. 직접 붙여 넣을 수 있고, 구글 블로그 연결은 구글이 내려 주는 JSON 파일도 고를 수 있어요. 저장은 '저장' 을 누를 때만 해요.",
    "apicard_choose_cancel": "취소",
    "apicard_provider_blogger": "구글 블로그 연결",
    "apicard_provider_ai_assist": "구글 Gemini",
    "apicard_provider_naver_apihub": "네이버 API HUB",
    "apicard_provider_naver_searchad": "네이버 검색광고",
    "apicard_provider_image_provider": "이미지 제공처",
    "apicard_provider_telegram": "텔레그램 봇",
    "apicard_provider_with": "{provider} · {sub}",
    "apicard_reason_off": "이 빌드에서는 이 제공처의 키 입력을 받지 않아요. 이미 넣어 둔 카드는 그대로 보여요.",
    "apicard_reason_full": "이 제공처는 카드를 더 둘 수 없어요. 바꾸려면 기존 카드를 먼저 지워 주세요.",
    "apicard_reason_store": "이 컴퓨터에서는 키 저장소를 쓸 수 없어요.",
    "apicard_reason_busy": "저장하는 중이에요. 끝나면 눌러 주세요.",
    "apicard_reason_readonly": "이 화면에서는 읽기만 할 수 있어요.",
    "apicard_reason_none": "지금 만들 수 있는 카드가 없어요.",
}
