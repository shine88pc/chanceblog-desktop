"""글 품질 점검표 시험(`test_content_quality_*`·`test_ui_quality_text`)의 입력 모음(시험이 아니다) — AI-1a, 결정 D-1117.

모든 글은 지어낸 예시이고 실제 블로그·사람·주소가 아니다. 비밀 모양 값은 소스에 통째로 적지 않고 실행할 때 조각을 이어 만든다(저장소의 비밀 점검에 걸리지 않게).
`sentence(n)` 은 숫자·경험·가격 같은 '지어내지 않기' 낱말이 없는 문장이다 — 서로 다른 번호는 서로 다른 문장이라 같은 문장 반복(`dup_sentence`)에 걸리지 않는다(0–699).
"""
from __future__ import annotations

from types import SimpleNamespace

ADJECTIVES = ("작은", "따뜻한", "조용한", "넓은", "낡은", "푸른", "단단한", "가벼운", "깊은", "맑은")
NOUNS = ("화분", "창가", "책상", "골목", "서랍", "의자", "주전자", "우산", "수첩", "시계")
VERBS = ("놓여 있어요", "눈에 띄어요", "기다리고 있어요", "남아 있어요", "흔들려요", "쉬고 있어요", "반짝여요")
PLACES = ("마당", "복도", "다락", "부엌", "거실", "현관", "옥상")


def sentence(n):
    """번호 n(0–699) 하나가 문장 하나 — 숫자가 없고 서로 겹치지 않는다."""
    return f"{PLACES[(n // 100) % len(PLACES)]}의 {ADJECTIVES[n % 10]} {NOUNS[(n // 10) % 10]}이 {VERBS[(n // 3) % len(VERBS)]}."


def paragraph(count, start=0):
    """문장 `count` 개를 이은 문단."""
    return " ".join(sentence(start + index) for index in range(count))


def solid(size, char="가"):
    """공백 없는 글자 `size` 개 — 공백 뺀 글자 수와 문단 길이가 둘 다 `size` 다."""
    return char * size


def markdown(headings, per_section=2, start=0, intro=True):
    """소제목(`## `) `headings` 개와 각 아래 문단이 있는 마크다운 — 첫 문단(도입부)이 앞에 온다."""
    parts = [paragraph(3, start)] if intro else []
    for index in range(headings):
        parts.append(f"## 소제목 {chr(0xAC00 + index)}\n\n{paragraph(per_section, start + 10 + index * per_section)}")
    return "\n\n".join(parts)


def plain(headings, per_section=2, start=0):
    """소제목이 `#` 없이 한 줄뿐인 평문(앱 초안 모양) — 소제목 줄은 마침표로 끝나지 않는다."""
    parts = [paragraph(3, start)]
    for index in range(headings):
        parts.append(f"소제목 {chr(0xAC00 + index)}\n\n{paragraph(per_section, start + 10 + index * per_section)}")
    return "\n\n".join(parts)


def profile(**changes):
    """가짜 프로필 — 앱 기본값(`NaverProfile`)과 일부러 다른 숫자라서, 소스에 기본값 리터럴이 박혀 있으면 결과가 어긋난다."""
    base = dict(min_chars=100, max_chars=300, max_title_chars=20, paragraph_max_chars=50, subheading_min=1, subheading_max=2, forbidden_phrases=(), require_list=False)
    base.update(changes)
    return SimpleNamespace(**base)


def fake_token():
    """GitHub 토큰 모양(가짜) — 통째로 적지 않고 이어 만든다."""
    return "gh" + "p_" + "Ab3" * 12


def fake_aws_key():
    return "AK" + "IA" + "ABCDEFGHIJKLMNOP"


def fake_named_secret(name="api" + "_key", separator=" = ", value=("Zx9Qw8", "Er7Ty6", "Ui5Op4", "As3")):
    """이름 붙은 비밀 모양(가짜) — `이름 = 값`. 값에 영문자와 숫자가 함께 있고 6자 이상이라 '이름 붙은 비밀' 탐지기가 잡는다(토큰 머리나 긴 덩어리 모양 검사에는 걸리지 않는다 — 그래서 그 탐지기만의 몫이다).
    통째로 적지 않고 조각을 이어 만든다."""
    return name + separator + "".join(value)


def fake_resident_number():
    """주민등록번호 모양(생년월일이 맞는 6+7자리, 지어낸 값)."""
    return "900101" + "-" + "1234567"


def fake_card_number():
    """카드 번호 모양 — 검사 숫자가 맞는 공개 시험용 번호."""
    return "4111 1111 1111 1111"


CLAIM_USE = "직접 사용해 보니 정말 편했습니다."
CLAIM_VISIT = "지난달에 제주도에 다녀왔습니다."
CLAIM_BUY = "이 제품을 구매했습니다."
REVIEW_PRICE = "가격은 3만 원입니다."
ADVICE_HEALTH = "이 약은 반드시 당뇨에 효과가 있습니다."
ADVICE_FINANCE = "대출 이자를 무조건 줄일 수 있습니다."
ADVICE_LEGAL = "소송에서 반드시 이길 수 있습니다."
SENSITIVE_PLAIN = "당뇨 환자는 의사와 상담하세요."
CANARY_BODY = "카나리아본문문장쿼츠는절대로결과에나오면안되는글입니다"
CANARY_TITLE = "카나리아제목쿼츠"
CANARY_USER = "카나리아사용자문장쿼츠를반드시넣어주세요"
