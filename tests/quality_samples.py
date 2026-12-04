"""글 품질 점검표 시험(`test_content_quality_*`·`test_ui_quality_text`)의 입력 모음(시험이 아니다) — AI-1a, 결정 D-1117.

모든 글은 지어낸 예시이고 실제 블로그·사람·주소가 아니다. 비밀 모양 값은 소스에 통째로 적지 않고 실행할 때 조각을 이어 만든다(저장소의 비밀 점검에 걸리지 않게).
`sentence(n)` 은 숫자·경험·가격 같은 '지어내지 않기' 낱말이 없는 문장이다 — 서로 다른 번호는 서로 다른 문장이라 같은 문장 반복(`dup_sentence`)에 걸리지 않는다(0–699).
"""
from __future__ import annotations

import re
from pathlib import Path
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


def decision_row():
    """결정 행 D-1117 한 줄(`docs/DECISIONS.md` — 줄 끝이 CRLF 든 LF 든 읽는다). 정확히 한 줄이 아니면 AssertionError."""
    with open(Path(__file__).resolve().parent.parent / "docs" / "DECISIONS.md", encoding="utf-8", newline="") as handle:
        found = [line for line in re.split(r"\r\n|\n", handle.read()) if line.startswith("| D-1117 |")]
    assert len(found) == 1, "D-1117 행은 정확히 하나여야 한다"
    return found[0]


def documented_limits():
    """결정 행 D-1117 이 **글로 적은** 비슷함(9)의 두 한도 — 문단 한도 `.paragraphs`·제목 한도 `.title`(정수, 못 읽으면 None) — 와 풀어서 센 길이의 한도 `.expanded`(글자 수, WIP10 — 못 읽으면 None).

    한도 숫자를 시험에 또 적지 않으려고(WIP9: 숫자 리터럴이 시험 여러 곳에 박혀 한도를 바꿀 때 하나씩 고쳐야 했다) 상수를 따라가는 문장(`f"…{상수}…"`)이 아니라 **행의 굵은 결정 문장·제한 문장**에서 정규식으로 읽는다:
    문단 한도는 '**문단이 N개를 넘는 글은 비슷함을 견주지 않는다(' 한 곳, 제목 한도는 '제목은 정규화한 앞 N자' 와 '제목은 정규화(…)한 뒤의 앞 N자다' 모든 곳이 같은 숫자여야 읽힌다.
    풀어서 센 길이의 한도는 '풀어서 N만 자' 가 적힌 모든 곳(세 곳 이상)이 같은 숫자여야 읽힌다(N 에 만을 곱한 글자 수).
    코드 상수가 이 숫자와 같아야 한다고 못박는 시험이 따로 있어 한쪽만 고치면 빨개진다(문서와 코드가 따로 늙지 않게)."""
    try:
        row = decision_row()
    except (OSError, AssertionError):
        return SimpleNamespace(paragraphs=None, title=None, expanded=None)
    paragraphs = re.findall(r"\*\*문단이 ([0-9,]+)개를 넘는 글은 비슷함을 견주지 않는다\(", row)
    titles = re.findall(r"제목은 정규화한 앞 ([0-9,]+)자", row) + re.findall(r"제목은 정규화\([^)]*\)한 뒤의 앞 ([0-9,]+)자다", row)
    as_int = lambda found: int(found[0].replace(",", "")) if found and len({item.replace(",", "") for item in found}) == 1 else None
    expanded = re.findall(r"풀어서 ([0-9]+)만 자", row)
    return SimpleNamespace(paragraphs=as_int(paragraphs) if len(paragraphs) == 1 else None, title=as_int(titles) if len(titles) >= 3 else None,
                           expanded=as_int(expanded) * 10_000 if len(expanded) >= 3 and as_int(expanded) is not None else None)


# ---- 조각 경계 오차의 알갱이(WIP11, S11-1 — D-1117 ⑮의 (사)) ---------------------------------------------------------------------------------
# 관문(`quality._expanded_over`)은 글을 `NFKC_CHUNK` 자씩 따로 풀어 더하므로 조각 경계에서 이음이 갈리면 '조각 합' 이 '한 번에 푼 길이' 와 다르다. 모든 코드 포인트의 분해열을 한 곳씩 쪼개 구한 값이 아래이고
# (파이썬 3.12.0·유니코드 15.0.0 과 3.10.5·유니코드 13.0.0 에서 같다) 문서가 같은 값을 글로 적는다. 새 유니코드 판이 글자를 더하면 `ExpandedLimitTest` 의 전수 시험이 빨개지고 이 값과 문서를 다시 쓴다.
PIECE_SPLIT_FACTS = SimpleNamespace(strings=25_606,                                                      # 길이 2 이상인 정준(NFD)·호환(NFKD) 분해열(둘을 따로 센다)
                                    short=(0x0390, 0x03B0, 0x1FD2, 0x1FD3, 0x1FD7, 0x1FE2, 0x1FE3, 0x1FE7),   # 조각 합이 짧아지는 글자 — 분해열이 그리스 ι·υ + U+0308 + 악센트
                                    long_chars=12_226, hangul=11_172,                                     # 조각 합이 길어지는 글자(한글 음절 포함)
                                    low=-1, high=2)                                                       # 한 곳에서 '조각 합 − 한 번에 푼 길이' 의 가장 작은 값·큰 값


def piece_split_survey():
    """모든 코드 포인트의 정준(NFD)·호환(NFKD) 분해열을 한 곳씩 쪼개 '조각 합 − 한 번에 푼 길이' 를 구한다(조각 합 = 두 조각을 따로 NFKC·소문자로 푼 길이의 합, 한 번에 푼 길이 = 통째로 푼 길이 — 관문이 조각 경계에서 하는 일).
    돌려주는 값은 `PIECE_SPLIT_FACTS` 와 같은 모양이다. 1초 안팎이 걸린다."""
    import unicodedata

    def folded(text):
        return len(unicodedata.normalize("NFKC", text).casefold())

    strings, short, longer, low, high = 0, set(), set(), 0, 0
    for code_point in range(0x110000):
        if 0xD800 <= code_point <= 0xDFFF:
            continue
        for form in ("NFD", "NFKD"):
            decomposed = unicodedata.normalize(form, chr(code_point))
            if len(decomposed) < 2:
                continue
            strings += 1
            whole = folded(decomposed)
            for cut in range(1, len(decomposed)):
                diff = folded(decomposed[:cut]) + folded(decomposed[cut:]) - whole
                if diff < 0:
                    short.add(code_point)
                elif diff > 0:
                    longer.add(code_point)
                low, high = min(low, diff), max(high, diff)
    return SimpleNamespace(strings=strings, short=tuple(sorted(short)), long_chars=len(longer), hangul=sum(1 for item in longer if 0xAC00 <= item <= 0xD7A3), low=low, high=high)
