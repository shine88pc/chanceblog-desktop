"""요청서 만들기 — 사용자가 복사해서 쓰는 AI 에 붙여 넣을 글을 **정해 둔 재료만으로** 짓고, 보내기 전 점검 P0–P8 을 모두 통과해야 글이 나온다(결정 D-1102·D-1105·D-1108·D-1118, 구현 갈래 AI-1b).

**요청서를 짜는 코드는 이 한 파일뿐이다**(`assemble_prompt` — D-1108 이 `tests/test_service_draft_engine.py` 의 '프롬프트 조립 함수 없음' 시험에 이 파일 한 곳만 허락했다).
순수 계산이다: 접속·파일 쓰기·시계·무작위·AI SDK 가져오기가 없고 가져오는 것만으로는 아무 일도 일어나지 않는다. 언제 부르는지는 이 파일이 정하지 않는다(부르는 쪽이 `보완하기`·`추가 보완` 단추를 눌렀을 때만 부른다).

재료 — `MaterialKind`(허용 목록). **글 문단 원문 종류는 없다**(D-1102 ③ — 소제목 **이름**과 숫자만 들어간다). 부르는 쪽은 종류가 정해진 값 객체를 건넨다(`PostInfo`·`Structure`·`Taboo`·`UserFacts`·
`Improvements`·`BlockedKinds`·`TimingSignals`·`UserAsk`). 역할·고정 지침 일곱·출력 형식은 코드가 넣고 사용자가 바꿀 수 없다. 이 밖의 종류·같은 종류 둘·빠진 필수 재료(`PostInfo`)는 거절한다(P6).
문체 숫자(말투 프로필)는 결정 D-1173 으로 재료가 됐다 — `ToneGuide` 는 숫자 프로필(`content/tone_profile.ToneProfile`)만 받고 지시문 줄은 그 숫자에서 이 파일이 만든다(원문 낱말·제목·프로필 이름은 재료에 없다).

점검(정본 `docs/AI_REQUEST.md` 7절) — 하나라도 걸리면 요청서를 만들지 않고 걸린 **종류와 위치**만 담은 `Refusal` 을 돌려준다(걸린 값은 어디에도 없다):
  P0 앱이 채우는 값(주제·키워드·소제목 이름·말투·금칙·시기 신호)은 값마다 좁은 글자표·길이 하나를 통과한 것만 쓴다 — 통과하지 못한 값은 **비우고** `Request.dropped` 에 칸 이름만 남긴다(주제·핵심 키워드가
     모두 비면 거절)
  P1 비밀 모양 — `security.scan.scan_secrets`·`security.shape.named_secret_spans`·`looks_secret`(AI 답 관문과 같은 세 가지)
  P2 이 PC 의 폴더 경로 — `service.gate.local_path_problem` 과 이 파일이 더한 `/home/이름`·`/Users/이름` 모양
  P3 주민등록번호·카드 번호 모양 — `content.photo_manifest.personal_number_problem`
     (P1–P3 는 글 그대로와 전각 숫자·기호를 반각으로 바꾼 글 — 글자 수가 같아 위치가 같다 — 둘 다 본다)
  P4 연락처(전화·이메일) 모양 — **이 파일의 새 규칙**(`contact_spans`). 한국 휴대·지역 번호(지역번호 뒤 `02)` 도)·국제 번호(`+82`·`0082`·`82-10-…`)·이메일, 붙임표는 여러 모양을 같게 본다.
     대표번호(1588 꼴)·080·날짜·가격·범위·점이 없는 `a@b` 는 걸지 않는다.
     알려진 한계: 실명·주소는 규칙으로 못 찾는다 · 인터넷 주소(URL)와 사업자등록번호는 걸지 않는다 · 한글로 푼 번호(공일공…)와 띄어 쓴 이메일(`hong (at) example.com`)은 못 찾는다 ·
     사용자 폴더 밖의 경로(`D:/work/…`·`%USERPROFILE%/…`·홈 폴더 약칭 경로)는 호출하는 쪽이 `local_paths` 로 이름을 댄 폴더만 걸린다
  P5 눈에 보이지 않는 글자(`check.garbage` 의 `invisible`·`control`)와 요청서 길이 상한 `MAX_REQUEST_CHARS`
  P6 재료 종류가 열거형 안에 있는지 — 이 파일은 정확한 형만 받는다(하위 클래스·모르는 객체 거절). 가져올 수 있는 모듈 허용 목록은 소스를 읽는 시험이 지킨다
  P7 안전 판정이 '중지' 인 글감은 요청서를 만들지 않는다 — 부르는 쪽이 준 `safety_stop` 이나 `topics.safety.check_text` 의 중지
  P8 요청서·사용자 글의 원문은 `repr`·예외·거절·로그에 없다(이 파일은 로그를 남기지 않는다 — 종류·위치·횟수만)
사용자가 적은 글(`UserFacts`·`UserAsk`)은 고쳐 쓰지 않고 그대로 넣는다. 원고 문장을 적어도 앱이 구분할 수 없다 — 알려진 한계(D-1102 ⑤)라 안내와 미리 보기의 '그대로 보임' 으로 다룬다(`Request.user_spans`).

주 함수(계약은 각 함수 설명): `build_request`(재료 → `Request` | `Refusal`) · `recheck`(복사하기 전에 요청서 글 다시 점검) · `check_user_text`·`check_ask`(프롬프트·사실 칸 점검) · `assemble_prompt`(내부 — 점검을 마친 줄을 잇는다).
`build_request`·`recheck`·`check_*` 는 **어떤 입력에도 예외를 내지 않는다**(이상한 객체는 `Problem` 이 된다).
"""
from __future__ import annotations

import dataclasses
import enum
import re

from ..check import garbage
from ..content import quality_rules as rules
from ..content import tone_profile as _tone
from ..content.photo_manifest import personal_number_problem
from ..security import scan, shape
from ..service.gate import local_path_problem
from ..topics import safety

# ---- 숫자 — 한도와 근거(결정 D-1118) ----------------------------------------------------------------------------------------------------
MAX_ASK_CHARS = 300                  # 사용자 부탁(프롬프트 칸) 길이 — D-1109 ('300자까지')
MAX_REQUEST_CHARS = 8_000            # 요청서 길이 상한(P5) — 고정 문장 약 1천 자와 앱이 채우는 칸(칸마다 상한이 있어 합쳐 약 5천 자 안쪽)을 넘는 것은 사용자가 적은 글뿐이다. 한글 한 글자가 JSON 에서
#                                      최대 6바이트(\uXXXX)라 8,000자는 48,000바이트로 앱이 직접 부르는 길의 요청 본문 상한 64 KiB 안에 들어간다(AI-2a 지시서) — 이모지만 가득한 극단 입력은 그쪽 상한이 따로 막는다
MAX_ITEMS = 6                        # 보완 항목 수(종류마다 하나씩이라 종류 수와 같다)
MAX_KEYWORDS = 8                     # 핵심 키워드·보조 키워드 각각
MAX_HEADINGS = 12                    # 지금 소제목 이름
MAX_TABOO = 12                       # 금지 표현·다루지 않을 주제 각각
MAX_TIMING_LINES = 3                 # 시기 신호 줄 수 — 줄을 채우는 AI-3 갈래에 넘기는 값
MAX_TIMING_CHARS = 100               # 시기 신호 한 줄 길이
MAX_ITEM_HEADINGS = 5                # 분량 보완이 문단을 더할 소제목으로 이름을 대는 수
_MAX_LOCALIZE_LINES = 400            # 걸린 검사를 줄마다 다시 불러 위치를 찾는 줄 수의 상한(AI 답 관문과 같은 값 — 넘으면 글 전체 구간 하나)

# ---- 점검에 걸린 것의 종류(`Problem.kind`) ----------------------------------------------------------------------------------------------
KIND_SECRET = "secret"                         # P1
KIND_LOCAL_PATH = "local_path"                 # P2
KIND_PERSONAL_NUMBER = "personal_number"       # P3
KIND_CONTACT = "contact"                       # P4
KIND_INVISIBLE = "invisible"                   # P5 보이지 않는 글자·제어 문자
KIND_TOO_LONG = "too_long"                     # P5 요청서가 상한을 넘음(`Problem.number` = 글자 수)
KIND_TEXT_TOO_LONG = "text_too_long"           # 사용자가 적은 한 칸이 너무 길어 읽지 않음(`number` = 글자 수)
KIND_ASK_TOO_LONG = "ask_too_long"             # 사용자 부탁이 300자를 넘음(`number` = 글자 수)
KIND_MARKER = "marker"                         # 답 표지 모양 `[[보완 1]]`·`[[끝 1]]` 이 사용자가 적은 글에 있음 — 답 읽기가 헷갈린다
KIND_SAFETY_STOP = "safety_stop"               # P7
KIND_MATERIAL = "material"                     # P6 모르는 재료 종류·같은 종류 둘·글이 아닌 사용자 글
KIND_MISSING = "missing_value"                 # 꼭 있어야 하는 값이 없거나 글자표(P0)를 통과하지 못함
KIND_ITEM = "item_invalid"                     # 보완 항목의 값이 맞지 않음(부르는 쪽 실수)
KIND_NOTHING = "nothing_to_improve"            # 보완 항목도 사용자 부탁도 없음
KIND_DROPPED = "dropped"                       # P0 — 값을 비웠다(요청서는 만든다 — `Request.dropped` 에만 있다)
PROBLEM_KINDS = (KIND_SECRET, KIND_LOCAL_PATH, KIND_PERSONAL_NUMBER, KIND_CONTACT, KIND_INVISIBLE, KIND_TOO_LONG, KIND_TEXT_TOO_LONG, KIND_ASK_TOO_LONG, KIND_MARKER, KIND_SAFETY_STOP,
                 KIND_MATERIAL, KIND_MISSING, KIND_ITEM, KIND_NOTHING, KIND_DROPPED)
PROBLEM_LABELS = {                              # 종류의 쉬운 한국어 이름(걸린 값이 아니다) — `assist/messages.py` 와 미리 보기가 쓴다
    KIND_SECRET: "키·비밀번호 모양", KIND_LOCAL_PATH: "이 PC 의 폴더 경로", KIND_PERSONAL_NUMBER: "주민·카드 번호 모양", KIND_CONTACT: "전화번호·이메일 모양", KIND_INVISIBLE: "보이지 않는 글자",
    KIND_TOO_LONG: "너무 긴 요청서", KIND_TEXT_TOO_LONG: "너무 긴 글", KIND_ASK_TOO_LONG: "너무 긴 프롬프트", KIND_MARKER: "답 표지 모양", KIND_SAFETY_STOP: "안전 판정 중지", KIND_MATERIAL: "알 수 없는 재료",
    KIND_MISSING: "꼭 필요한 값", KIND_ITEM: "보완 항목 값", KIND_NOTHING: "보완할 곳", KIND_DROPPED: "비운 값",
}
SENSITIVE_KINDS = (KIND_SECRET, KIND_LOCAL_PATH, KIND_PERSONAL_NUMBER, KIND_CONTACT, KIND_INVISIBLE, KIND_MARKER)      # 사용자가 적은 글에서 걸려 요청서를 막는 종류 전부 — 화면 문장은 앞의 넷(비밀·경로·번호·연락처)과 뒤의 둘(보이지 않는 글자·답 표지 모양)을 따로 센다(`messages.py`)


# ---- 재료 열거형(허용 목록) -------------------------------------------------------------------------------------------------------------
class MaterialKind(enum.Enum):
    """요청서에 들어갈 수 있는 재료의 종류 — 이 목록에 없는 재료는 이 파일이 받지 못한다(D-1102 ④). **글 문단 원문 종류는 없다.** 소스를 읽는 시험이 이 목록을 못박는다."""
    ROLE = "role"                          # 역할·목적 한 문단 — 코드
    RULES = "rules"                        # 고정 지침 일곱 — 코드
    POST_INFO = "post_info"                # 글 정보: 블로그·대상 독자·말투·글 종류·주제·핵심/보조 키워드
    STRUCTURE = "structure"                # 구조: 지금 소제목의 **이름**
    TABOO = "taboo"                        # 금칙: 프로필의 금지 표현·다루지 않을 주제
    USER_FACTS = "user_facts"              # 사용자가 직접 적은 사실(있는 것만, 원문 그대로)
    IMPROVEMENTS = "improvements"          # 보완할 부분: 번호를 붙인 목록(지표 이름과 수치)
    BLOCKED_KINDS = "blocked_kinds"        # `추가 보완` 요청서에만: 앞 제안이 관문에 걸린 종류의 이름
    TIMING = "timing"                      # 시기 신호 줄(앱이 접속 없이 만든 것 — 줄은 AI-3 가 채운다)
    TONE_PROFILE = "tone_profile"          # 말투 프로필 숫자(D-1173 — 지시문 줄은 숫자에서 코드가 만든다, 원문 없음)
    USER_ASK = "user_ask"                  # 사용자 부탁(프롬프트 칸 — 첫 요청과 추가 보완 공통)
    OUTPUT_FORMAT = "output_format"        # 출력 형식 — 코드


CODE_OWNED = frozenset({MaterialKind.ROLE, MaterialKind.RULES, MaterialKind.OUTPUT_FORMAT})       # 코드가 넣고 부르는 쪽이 건네지 못하는 것
MATERIAL_NAMES = {                          # 미리 보기의 '넣은 것' 이름
    MaterialKind.POST_INFO: "주제·키워드·말투 안내", MaterialKind.STRUCTURE: "소제목 이름", MaterialKind.TABOO: "금지 표현", MaterialKind.USER_FACTS: "내가 적은 사실",
    MaterialKind.IMPROVEMENTS: "보완할 부분의 수치", MaterialKind.BLOCKED_KINDS: "관문에 걸린 이유의 이름", MaterialKind.TIMING: "시기 신호", MaterialKind.USER_ASK: "프롬프트",
    MaterialKind.TONE_PROFILE: "말투 프로필 수치",
}
EXCLUDED_ALWAYS = ("키·비밀번호", "내 PC 경로", "이름·주소·전화·이메일", "글 원고 전체", "참고 글 원문·제목")          # 미리 보기의 '뺀 것' — 재료 목록에 아예 없어서 구조로 막힌 것(AI_REQUEST.md 6절)

# 보완 항목 종류(`Improvement.kind`)
IMP_LENGTH, IMP_INTRO, IMP_STRUCTURE, IMP_TITLE, IMP_TIMING, IMP_FREE = "length", "intro", "structure", "title", "timing", "free"
IMPROVEMENT_KINDS = (IMP_LENGTH, IMP_INTRO, IMP_STRUCTURE, IMP_TITLE, IMP_TIMING, IMP_FREE)
IMPROVEMENT_LABELS = {IMP_LENGTH: "분량", IMP_INTRO: "도입부", IMP_STRUCTURE: "구조", IMP_TITLE: "제목 후보", IMP_TIMING: "시기", IMP_FREE: "사용자 부탁"}

ROLE_TEXT = "당신은 한국어 블로그 글의 부족한 부분만 채우는 편집 도우미입니다. 아래 규칙을 꼭 지키세요."
FIXED_RULES = (                              # 고정 지침 일곱 — 코드가 넣고 사용자가 바꿀 수 없다(AI_REQUEST.md 3절·D-1105 ①)
    "1. '재료'에 없는 숫자·날짜·가격·통계·인용문·사람이나 기관 이름을 쓰지 마세요.",
    "2. 직접 써 보고 가 본 것처럼 쓰지 마세요(써 보니·다녀왔어요·구매했어요 같은 말 금지).",
    "3. 건강·돈·법률 효과를 단정하지 마세요. 일반 안내만 쓰세요.",
    "4. 링크·표·코드·굵은 글씨·제목 기호를 쓰지 말고, 형식에 적은 표지 말고는 대괄호를 쓰지 마세요.",
    "5. 인사·사과·설명 없이 아래 '형식' 안의 글만 쓰세요.",
    "6. 모르는 것은 일반 안내 문장으로 쓰고 지어내지 마세요.",
    "7. 최신 소식이나 유행을 아는 척하지 마세요. 아래 '시기 신호'가 있으면 그것만 근거로 쓰세요.",
)
HEADER_MATERIALS = "재료"
HEADER_ITEMS = "보완할 부분"
NO_HEADING_TEXT = "(없음)"                  # 소제목이 없는 보완 — 답 읽기가 '맨 앞에 문단 더하기' 로 읽는다
PLACEHOLDER_HEADING = "소제목: (소제목 이름)"   # 형식 예시의 자리 줄 — 답 읽기가 이 줄만 남은 덩어리를 '예시를 되풀이한 것' 으로 거른다
PLACEHOLDER_PARAGRAPH = "문단: (문단)"
PLACEHOLDER_TITLE = "목록: (제목 후보)"
PLACEHOLDER_LINES = frozenset({PLACEHOLDER_HEADING, PLACEHOLDER_PARAGRAPH, PLACEHOLDER_TITLE, "소제목: " + NO_HEADING_TEXT})
FRONT_KINDS = frozenset({IMP_INTRO, IMP_TIMING})          # 맨 앞에 문단을 더하는 보완(소제목 줄은 `소제목: (없음)`)
_FORMAT_LINES = {
    IMP_LENGTH: (PLACEHOLDER_HEADING, PLACEHOLDER_PARAGRAPH), IMP_STRUCTURE: (PLACEHOLDER_HEADING, PLACEHOLDER_PARAGRAPH), IMP_FREE: (PLACEHOLDER_HEADING, PLACEHOLDER_PARAGRAPH),
    IMP_INTRO: ("소제목: " + NO_HEADING_TEXT, PLACEHOLDER_PARAGRAPH), IMP_TIMING: ("소제목: " + NO_HEADING_TEXT, PLACEHOLDER_PARAGRAPH),
    IMP_TITLE: (PLACEHOLDER_TITLE, PLACEHOLDER_TITLE),
}

# 이 패키지(AI-1b)가 AI-4 의 이유 코드 17개에 **더하는** 이유 코드 셋(결정 D-1118 ⑫) — AI-4 파일(`content/quality_rules.py`·`service/reply_gate.py`)은 한 줄도 바꾸지 않고 코드·판정은 `assist/reply.py` 가 소유한다.
# 건강 효과 단정과 요청서에 없던 인용은 막힘, 건강 효과 말의 근거 확인(앱의 판정기가 '근거 확인 필요' 로 보는 문장)과 요청서에 없던 기관·사람 이름 같은 말은 확인 권장(막지 않는다) — 이유 코드 넷이다(결정 D-1118 ⑫).
# 막힘 둘만 `REASON_NAMES` 에 이름이 있다(확인 권장은 `추가 보완` 요청서의 '넣지 못한 이유' 재료가 아니다).
CODE_HEALTH_CLAIM = "HEALTH_CLAIM"
CODE_HEALTH_EVIDENCE = "HEALTH_EVIDENCE"
CODE_UNGROUNDED_QUOTE = "UNGROUNDED_QUOTE"
CODE_UNGROUNDED_NAME = "UNGROUNDED_NAME"
EXTRA_BLOCK_CODES = (CODE_HEALTH_CLAIM, CODE_UNGROUNDED_QUOTE)
EXTRA_REVIEW_CODES = (CODE_UNGROUNDED_NAME, CODE_HEALTH_EVIDENCE)

# `추가 보완` 요청서에 한 줄로 더해지는 '앞 제안이 관문에 걸린 종류의 이름' — AI 에게 피하라고 이를 때와 사용자에게 보일 때 같은 말을 쓴다(걸린 문장은 넣지 않는다). 키는 막힘 이유 코드 전부다 — AI-4 의 13개와 이 패키지가 더한 둘(`EXTRA_BLOCK_CODES`)
REASON_NAMES = {
    rules.CODE_NOT_TEXT: "글이 아닌 답", rules.CODE_EMPTY: "내용이 없는 답", rules.CODE_TOO_LONG: "너무 긴 답", rules.CODE_WHITESPACE: "공백이 너무 길게 이어진 답",
    rules.CODE_SECRET: "비밀번호·키 모양", rules.CODE_LOCAL_PATH: "이 PC 의 폴더 경로", rules.CODE_PERSONAL_NUMBER: "주민·카드 번호 모양", rules.CODE_AI_LEAK: "인사·서문 같은 AI 말투",
    rules.CODE_TITLE_BAN: "제목에 쓰지 않는 표현", rules.CODE_FORBIDDEN: "블로그에서 금지한 표현", rules.CODE_EXPERIENCE: "직접 써 본 것처럼 쓴 문장", rules.CODE_BROKEN_SHAPE: "깨지거나 숨은 글자",
    rules.CODE_UNGROUNDED_NUMBER: "재료에 없던 숫자",
    CODE_HEALTH_CLAIM: "건강 효과를 단정한 문장", CODE_UNGROUNDED_QUOTE: "재료에 없던 인용문",
}

# ---- P0: 값마다 좁은 글자표 하나(진단 정보 복사 D-539 와 같은 방식) ----------------------------------------------------------------------
_TILDE = "\\x7e"                                        # 소스에 물결표를 날것으로 쓰지 않는다 — 정규식이 16진수 표기로 읽는다
_NAME = re.compile(r"[0-9A-Za-z가-힣][0-9A-Za-z가-힣 .,·:/()+&%'!?\-–]*")                # 주제·키워드·소제목 이름·블로그·글 종류
_HINT = re.compile(r"[0-9A-Za-z가-힣][0-9A-Za-z가-힣 .,·:/()+&%'!?\-–" + _TILDE + r"]*")  # 대상 독자·말투·금칙·시기 신호(범위를 물결표로 쓰는 말이 있다)
_METRIC = re.compile(r"[a-z][a-z0-9_]{0,23}")                                                       # 호출하는 쪽의 지표 이름표(답 읽기가 그대로 돌려준다)

# ---- P4: 연락처 모양 — 새로 만든 규칙(결정 D-1118) --------------------------------------------------------------------------------------
_DASHES = "\\-.·\\u2010-\\u2015\\u2212\\u2043\\u2e17\\u2e3a\\u2e3b\\u301c\\u3030\\u30fc\\uff70\\ufe31\\ufe32\\ufe58\\ufe63"  # 번호 사이에 쓰는 붙임표·점·가운뎃점·여러 줄표(‐ – — ―)·수학 빼기 부호와 그 밖의 붙임표 모양(물결·장음·작은 줄표)
_SEP = r"(?:\)?[ \t]{0,2}[" + _DASHES + r"][ \t]{0,2}|\)?[ \t]{1,2}|\))?"                              # 번호 사이의 구분 — 붙임표류 하나(앞뒤 공백 둘까지) 또는 공백 하나·둘 또는 없음, 지역번호 뒤의 닫는 괄호 `02)` 는 앞에 올 수 있다
_MOBILE = re.compile(r"(?<![0-9])01[016789]" + _SEP + r"[0-9]{3,4}" + _SEP + r"[0-9]{4}(?![0-9])")                           # 010-1234-5678·01012345678·010 - 1234 - 5678
_LANDLINE = re.compile(r"(?<![0-9])(?:02|0[3-6][1-5]|070)" + _SEP + r"[0-9]{3,4}" + _SEP + r"[0-9]{4}(?![0-9])")                  # 02-123-4567·031-123-4567·070-1234-5678(대표번호 15xx·080 은 걸지 않는다)
_INTERNATIONAL = re.compile(r"(?<![0-9A-Za-z])(?:\+|00)[1-9][0-9]{0,2}(?:[ \t" + _DASHES + r"]{0,3}\(?[0-9]{1,4}\)?){2,4}(?![0-9])")        # +82 10-1234-5678·+1 (415) 555-2671(숫자 8–15개일 때만)
_KOREA_CODE = re.compile(r"(?<![0-9A-Za-z])82(?:[ \t]{0,2}[" + _DASHES + r"][ \t]{0,2}|[ \t]{1,2})(?:\(0\)|0)?\(?(?:1[016789]|2|[3-6][1-5]|70)\)?" + _SEP + r"[0-9]{3,4}" + _SEP + r"[0-9]{4}(?![0-9])")  # 82-10-1234-5678·82 (0)10-…(+ 없이 쓰는 국가 번호 — 82 뒤에 구분이 꼭 있어야 한다)
_EMAIL = re.compile(r"(?<![\w.+\-])[\w.+\-]{1,64}@[\w\-]{1,63}(?:\.[\w\-]{1,63}){1,5}(?![\w\-])")                            # local@domain.tld(점이 없는 `a@b` 는 걸지 않는다 — 'A@B 비교'·'10개@2,000원' 같은 글이 많다)
_SPACES = {code: 0x20 for code in (0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F)}         # 줄바꿈 없는 공백 U+00A0·U+2000–U+200A(너비가 다른 공백)·U+202F·U+205F 와 NFKC 가 접지 못하는 U+1680 — 웹 표에서 복사한 번호에 흔하다(앞의 넷은 `security/mask.py` 가 접는 공백 구역과 같다)
_FOLD = {**{code: code - 0xFEE0 for code in range(0xFF01, 0xFF5F)}, **_SPACES, 0x3000: 0x20, 0xFE6B: 0x40}     # 전각 영문·숫자·기호(＋ － ． ＠ 포함)와 전각 공백·여러 모양의 공백·작은 골뱅이(U+FE6B)를 반각·보통 공백으로 — 글자 수가 그대로라 위치가 같다
_POSIX_HOME = re.compile(r"(?<![A-Za-z0-9_.:/\-" + _TILDE + r"])/(?:home|Users)/[^\s/\"'<>|]{1,64}")  # /home/이름/… ·/Users/이름/… — 공용 관문(`local_path_problem`)이 보지 않는 사용자 폴더 모양
_HIDDEN_EXTRA = re.compile("[\\u202a-\\u202e\\u2066-\\u2069\\u2028\\u2029\\ufff9-\\ufffc]")  # `check.garbage` 가 못 잡는 방향 제어·줄 구분자·주석 표시 글자(눈에 보이지 않거나 글 순서를 뒤집는다)
_MARKER = re.compile(r"\[\[[ \t]*(?:보완|끝)[ \t]*[0-9]{0,3}[ \t]*\]\]")                                                      # 답 표지 모양
_NEWLINE = re.compile(r"\r\n|\n|\r")                                                                                         # `security.scan` 이 줄을 세는 방식


def contact_spans(text):
    """글 속 전화번호·이메일 모양의 자리 → ((종류, 시작, 끝), …) 글자 번호(끝은 포함하지 않는다) — 종류는 `phone`·`email`. 걸린 값은 돌려주지 않는다. 글이 아니면 빈 튜플이다. 입력 길이에 선형이다(한정된 반복뿐)."""
    if not isinstance(text, str):
        return ()
    text = text.translate(_FOLD)                                                                    # 전각 숫자·기호는 반각으로 본다(1:1 이라 아래 위치가 원래 글의 위치다)
    found = []
    for pattern in (_MOBILE, _LANDLINE, _KOREA_CODE):
        found += [("phone", match.start(), match.end()) for match in pattern.finditer(text)]
    for match in _INTERNATIONAL.finditer(text):
        group = match.group()
        digits = sum(ch.isdigit() for ch in group) - (2 if group.startswith("00") else 0)          # 앞의 00(국제 접두)은 번호 자릿수가 아니다
        if 8 <= digits <= 15:
            found.append(("phone", match.start(), match.end()))
    found += [("email", match.start(), match.end()) for match in _EMAIL.finditer(text)]
    return _merged(found)


def _merged(found):
    """종류가 같고 겹치는 자리는 하나로(`+82 10-…` 가 두 규칙에 걸려도 한 곳이다) → 시작 순으로 정렬한 튜플. 맞닿기만 한 두 자리는 합치지 않는다."""
    merged = []
    for kind, start, end in sorted(set(found), key=lambda item: (item[1], item[2], item[0])):
        if merged and merged[-1][0] == kind and start < merged[-1][2]:
            merged[-1] = (kind, merged[-1][1], max(merged[-1][2], end))
        else:
            merged.append((kind, start, end))
    return tuple(merged)


# ---- 값 객체 ----------------------------------------------------------------------------------------------------------------------------
class _Quiet:
    """값 객체의 `repr` 에는 종류 이름만 — 사용자가 적은 글·주제가 오류 기록·진단에 찍히지 않게(P8)."""

    def __repr__(self):
        return f"{type(self).__name__}(…)"


@dataclasses.dataclass(frozen=True, repr=False)
class PostInfo(_Quiet):
    """글 정보(필수) — 주제와 핵심 키워드는 꼭 있어야 하고(통과한 것이 하나도 없으면 거절) 나머지는 비워 둘 수 있다. 값은 후보·승인된 채널 프로필에서 읽은 것이다."""
    topic: str = ""
    keywords: tuple = ()
    sub_keywords: tuple = ()
    blog: str = ""
    audience: str = ""
    tone: str = ""
    post_type: str = ""
    kind = MaterialKind.POST_INFO


@dataclasses.dataclass(frozen=True, repr=False)
class Structure(_Quiet):
    """구조 — 지금 글의 소제목 **이름**뿐이다(문단 글은 없다). 분량 목표·문단 길이 상한 같은 숫자는 보완 항목에 들어간다."""
    headings: tuple = ()
    kind = MaterialKind.STRUCTURE


@dataclasses.dataclass(frozen=True, repr=False)
class Taboo(_Quiet):
    """금칙 — 프로필의 금지 표현과 이 블로그에서 다루지 않을 주제."""
    phrases: tuple = ()
    excluded_topics: tuple = ()
    kind = MaterialKind.TABOO


@dataclasses.dataclass(frozen=True, repr=False)
class UserFacts(_Quiet):
    """사용자가 초안을 만들 때 직접 적은 사실(경험·의견·반드시 넣을 문장·가격과 날짜) — 있는 것만, **원문 그대로**. 비어 있으면(공백뿐이어도) 이 줄은 없다."""
    text: str = ""
    kind = MaterialKind.USER_FACTS


@dataclasses.dataclass(frozen=True, repr=False)
class UserAsk(_Quiet):
    """사용자 부탁(`프롬프트` 칸) — 첫 요청과 `추가 보완` 이 같은 칸·같은 항목이다. 300자 이하(줄바꿈 허용)·**원문 그대로**·비어 있으면(공백뿐이어도) '자동' = 보완 항목만으로 요청서를 만든다."""
    text: str = ""
    kind = MaterialKind.USER_ASK


@dataclasses.dataclass(frozen=True, repr=False)
class TimingSignals(_Quiet):
    """시기 신호 줄 — 앱이 접속 없이 만든 줄(줄 만드는 규칙은 AI-3). 줄은 `MAX_TIMING_LINES` 개·줄마다 `MAX_TIMING_CHARS` 자까지, 글자표(P0)를 통과한 것만 쓴다."""
    lines: tuple = ()
    kind = MaterialKind.TIMING


@dataclasses.dataclass(frozen=True, repr=False)
class ToneGuide(_Quiet):
    """말투 프로필 — 참고 글에서 센 **숫자 프로필**(`content/tone_profile.ToneProfile`) 하나뿐이다(D-1173). 이름·원문·제목 칸은 없고,
    요청서 줄은 `tone_profile.instruction_lines` 가 숫자·고정 목록 연결 표현만으로 만든다. 다른 형·문장 없는 프로필은 거절한다."""
    profile: object = None
    kind = MaterialKind.TONE_PROFILE


@dataclasses.dataclass(frozen=True, repr=False)
class BlockedKinds(_Quiet):
    """`추가 보완` 요청서에만 — 앞 제안이 관문에 걸린 **종류**(`content/quality_rules.py` 의 막힘 이유 코드)다. 걸린 문장은 받지 않는다. 요청서에는 `REASON_NAMES` 의 이름이 한 줄로 들어간다."""
    codes: tuple = ()
    kind = MaterialKind.BLOCKED_KINDS


@dataclasses.dataclass(frozen=True, repr=False)
class Improvement(_Quiet):
    """보완 항목 하나(점검표 결과를 호출하는 쪽이 이 값으로 바꾼다 — 이 파일은 점검표 코드를 모른다). 종류마다 쓰는 칸이 정해져 있다(모자라면 거절):
      length    measured(지금 글자 수·공백 제외)·target_low·target_high·add(더할 글자 수)·paragraph_max(문단 길이 상한) / headings(문단을 더할 소제목 — 없어도 된다)
      intro     keyword(첫 두 문장에 들어갈 핵심 키워드 — 비면 글 정보의 첫 핵심 키워드)
      structure measured(지금 소제목 수)·target_low(소제목 하한)·add(더할 소제목 수)
      title     count(후보 수)·title_max(제목 길이 상한) / keyword(비면 첫 핵심 키워드)
      timing    (칸 없음 — 시기 신호가 있어야 한다)
      free      (칸 없음 — 사용자 부탁이 있어야 한다. 부탁이 있는데 이 항목이 없으면 이 파일이 맨 끝에 자동으로 더한다)
    metric 은 부르는 쪽의 지표 이름표(영문 소문자·숫자·밑줄)이고 답 읽기가 제안에 그대로 돌려준다(보완 전·후 수치 요약에 쓰려고)."""
    kind: str
    metric: str = ""
    measured: object = None
    target_low: object = None
    target_high: object = None
    add: object = None
    headings: tuple = ()
    keyword: str = ""
    paragraph_max: object = None
    count: object = None
    title_max: object = None


@dataclasses.dataclass(frozen=True, repr=False)
class Improvements(_Quiet):
    """보완할 부분 — `Improvement` 의 목록(번호는 이 목록의 차례 1, 2 … 가 된다). 한 종류는 한 번만 쓸 수 있다."""
    items: tuple = ()
    kind = MaterialKind.IMPROVEMENTS


_CLASS_KINDS = {PostInfo: MaterialKind.POST_INFO, Structure: MaterialKind.STRUCTURE, Taboo: MaterialKind.TABOO, UserFacts: MaterialKind.USER_FACTS, UserAsk: MaterialKind.USER_ASK,
                TimingSignals: MaterialKind.TIMING, ToneGuide: MaterialKind.TONE_PROFILE, BlockedKinds: MaterialKind.BLOCKED_KINDS, Improvements: MaterialKind.IMPROVEMENTS}


# ---- 결과 값 ----------------------------------------------------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class Problem:
    """점검에 걸린 것 하나 — 종류(`PROBLEM_KINDS`)·칸 이름·칸 안 글자 위치(0부터, 끝은 포함하지 않는다 — 모르면 -1)·길이 같은 숫자(없으면 0)뿐이다. **걸린 값은 없다**."""
    kind: str
    where: str
    start: int = -1
    end: int = -1
    number: int = 0


@dataclasses.dataclass(frozen=True, repr=False)
class Refusal:
    """요청서를 만들지 않은 결과 — 걸린 것의 종류와 위치(`problems`)와 글자표를 통과하지 못해 비운 칸(`dropped`)뿐이다. 값은 `repr`·예외·로그 어디에도 없다."""
    problems: tuple
    dropped: tuple = ()
    ok = False

    def __post_init__(self):
        if not self.problems:
            raise ValueError("거절에는 걸린 것이 하나 이상 있어야 한다")

    @property
    def kinds(self):
        return tuple(dict.fromkeys(item.kind for item in self.problems))

    def count(self, *kinds):
        """걸린 곳의 수(종류를 주면 그 종류만)."""
        return sum(1 for item in self.problems if not kinds or item.kind in kinds)

    def of(self, kind):
        return tuple(item for item in self.problems if item.kind == kind)

    def __repr__(self):
        return f"Refusal(kinds={self.kinds}, problems={len(self.problems)})"


@dataclasses.dataclass(frozen=True, repr=False)
class ItemSpec:
    """요청서가 부탁한 보완 항목의 계약 — 답 읽기(`reply.py`)가 번호·종류·소제목을 맞춰 보는 데 쓴다. `target_chars` 가 0 이면 목표 분량을 모른다. `headings` 는 이 항목이 쓰라고 한 소제목 이름들이다."""
    number: int
    kind: str
    metric: str = ""
    headings: tuple = ()
    target_chars: int = 0

    def __repr__(self):
        return f"ItemSpec(number={self.number}, kind={self.kind})"


_TOKEN = object()


@dataclasses.dataclass(frozen=True, repr=False)
class Request:
    """점검을 모두 통과한 요청서 — `text` 가 사용자가 복사해 갈 글이다. **`build_request` 만 만든다**(다른 곳에서 만들면 TypeError — 공급자는 이 형만 받는다).
    `repr` 에는 글자 수와 항목 수뿐이다(글은 없다). 미리 보기에 숨기는 것이 없다: `text` 전체를 보이고 `user_spans`(사용자가 적은 글이 그대로 들어간 구간 — (이름, 시작, 끝))를 표시하면 된다.
    `included`(넣은 것)·`excluded`(뺀 것)·`dropped`(글자표를 통과하지 못해 비운 칸의 `Problem`)는 미리 보기의 '넣은 것/뺀 것' 줄 재료다.
    `headings`·`forbidden`·`facts`·`materials_text` 는 답 읽기가 관문에 넘기는 값이다(지금 소제목·금지 표현·사용자 사실·'재료' 칸의 글 — 숫자 근거)."""
    text: str
    items: tuple
    headings: tuple
    forbidden: tuple
    facts: str
    materials_text: str
    included: tuple
    excluded: tuple
    dropped: tuple
    user_spans: tuple
    _made: object = None
    ok = True

    def __post_init__(self):
        if self._made is not _TOKEN:
            raise TypeError("요청서는 build_request 로만 만들 수 있어요")

    @property
    def chars(self):
        return len(self.text)

    def __repr__(self):
        return f"Request(chars={len(self.text)}, items={len(self.items)})"


# ---- 점검 도우미 ------------------------------------------------------------------------------------------------------------------------
def _shape(value, pattern, low, high):
    """정확한 `str` 이고 길이와 글자표를 통과한 글이면 그 글, 아니면 None — 어떤 값이 와도 예외를 내지 않는다(`str` 의 하위 클래스는 받지 않는다)."""
    try:
        if type(value) is not str or not low <= len(value) <= high or not pattern.fullmatch(value):
            return None
        if value != value.strip() or "  " in value or "//" in value or "www." in value.lower():
            return None
        return value
    except Exception:
        return None


def _int(value, low, high):
    return value if type(value) is int and low <= value <= high else None


def _seq(value):
    """튜플이나 목록이면 튜플로, 아니면 None(글 하나를 글자 하나씩 읽는 실수를 막는다)."""
    return tuple(value) if type(value) in (tuple, list) else None


def _flag(function, *args):
    """검사 함수를 부른다 — 못 돌면 '걸렸다' 로 본다(실패 닫힘)."""
    try:
        return bool(function(*args))
    except Exception:
        return True


def _spans(function, text):
    try:
        return [(int(start), int(end)) for start, end in function(text)]
    except Exception:
        return [(0, len(text))]


def _line_spans(text):
    spans, start = [], 0
    for match in _NEWLINE.finditer(text):
        spans.append((start, match.start()))
        start = match.end()
    spans.append((start, len(text)))
    return spans


def _located(text, predicate):
    """검사가 글 전체에서 참이면 줄마다 다시 불러 걸린 줄들의 구간을 찾는다 — 줄이 너무 많거나 줄 하나로는 안 걸리면(여러 줄에 걸친 근거) 글 전체 구간 하나."""
    if not predicate(text):
        return []
    lines = _line_spans(text)
    if len(lines) <= _MAX_LOCALIZE_LINES:
        found = [(start, end) for start, end in lines if text[start:end].strip() and predicate(text[start:end])]
        if found:
            return found
    return [(0, len(text))]


def _paths(local_paths):
    if isinstance(local_paths, str):
        return [local_paths]
    try:
        return [str(path) for path in local_paths] if local_paths is not None else []
    except TypeError:
        return []


def _personal(text):
    return personal_number_problem(text) is not None


def _path_problem(text, paths):
    """P2 — 공용 관문(`local_path_problem`)의 모양(드라이브 사용자 폴더·UNC·8.3·file:·WSL)과 이 PC 의 실제 폴더, 그리고 이 파일이 더한 `/home/이름`·`/Users/이름` 모양."""
    return bool(local_path_problem(text, paths)) or _POSIX_HOME.search(text) is not None


def scan_text(where, text, local_paths=()):
    """글 한 덩어리의 P1–P4 → (Problem, …). 값이 아니라 종류와 위치만 돌려준다. 글이 `MAX_REQUEST_CHARS` 보다 길면 읽지 않고 `text_too_long` 하나만(입력이 커도 시간이 늘지 않게). 글이 아니면 `material`.
    P1–P3 는 글 그대로와 전각을 반각으로 바꾼 글(글자 수가 같아 위치가 같다) 둘 다 본다 — 전각 숫자·기호로 쓴 번호·경로도 같은 점검에 걸린다."""
    if type(text) is not str:
        return (Problem(KIND_MATERIAL, where),)
    if len(text) > MAX_REQUEST_CHARS:
        return (Problem(KIND_TEXT_TOO_LONG, where, 0, len(text), len(text)),)
    paths = _paths(local_paths)
    found = _scan_form(where, text, paths)
    narrow = text.translate(_FOLD)
    if narrow != text:
        found += [item for item in _scan_form(where, narrow, paths) if item not in found]
    found += [Problem(KIND_CONTACT, where, start, end) for _kind, start, end in contact_spans(text)]
    return tuple(found)


def _scan_form(where, text, paths):
    """P1(키·비밀)·P2(경로)·P3(주민·카드 번호) 를 글 한 모양에 돌린다 → [Problem, …]. 위치는 이 글 안의 위치다."""
    found = []
    try:
        exact = scan.scan_secrets(text)
    except Exception:
        exact = None
    if exact is None:
        found.append(Problem(KIND_SECRET, where, 0, len(text)))
    elif exact:
        starts = [0] + [match.end() for match in _NEWLINE.finditer(text)]
        for item in exact:
            base = starts[item.line - 1]
            found.append(Problem(KIND_SECRET, where, base + item.col_start - 1, base + item.col_end))
    for start, end in _spans(shape.named_secret_spans, text):
        found.append(Problem(KIND_SECRET, where, start, end))
    if _flag(shape.looks_secret, text):
        for start, end in _located(text, lambda part: _flag(shape.looks_secret, part)):
            if not any(start <= item.start and item.end <= end for item in found):        # 정확한 구간을 이미 알렸으면 그 줄 전체를 또 알리지 않는다
                found.append(Problem(KIND_SECRET, where, start, end))
    found += [Problem(KIND_LOCAL_PATH, where, start, end) for start, end in _located(text, lambda part: _flag(_path_problem, part, paths))]
    found += [Problem(KIND_PERSONAL_NUMBER, where, start, end) for start, end in _located(text, lambda part: _flag(_personal, part))]
    return found


def _invisible_problems(where, text):
    """P5 — 보이지 않는 글자·제어 문자(이모지 이음처럼 정상으로 쓰는 문맥은 `check.garbage` 가 거른다)."""
    try:
        report = garbage.scan("", text)
    except Exception:
        return [Problem(KIND_INVISIBLE, where, 0, len(text))]
    if report.skipped:
        return [Problem(KIND_TEXT_TOO_LONG, where, 0, len(text), len(text))]
    found = [Problem(KIND_INVISIBLE, where, start, end) for finding in report.findings if finding.kind in ("invisible", "control") for _field, start, end in finding.spans]
    return found + [Problem(KIND_INVISIBLE, where, match.start(), match.end()) for match in _HIDDEN_EXTRA.finditer(text)]


def check_user_text(where, text, *, local_paths=()):
    """사용자가 적은 글(`프롬프트`·사실 칸) 하나의 점검 — 길이 상한 · P1–P4 · 보이지 않는 글자 · 답 표지 모양 → (Problem, …). 칸을 쓰는 동안 바로 보여 주거나 `build_request` 안에서 쓴다.
    `None`·빈 글·공백뿐인 글은 걸리는 것이 없다. `where` 는 `Problem.where` 로 그대로 돌려줄 칸 이름이다."""
    if text is None:
        return ()
    if type(text) is not str:
        return (Problem(KIND_MATERIAL, where),)
    if not text.strip():
        return ()
    found = list(scan_text(where, text, local_paths))
    if len(text) <= MAX_REQUEST_CHARS:
        found += _invisible_problems(where, text)
        found += [Problem(KIND_MARKER, where, match.start(), match.end()) for match in _MARKER.finditer(text)]
    return tuple(found)


def check_ask(text, *, local_paths=()):
    """`프롬프트` 칸의 점검 — 300자를 넘으면 `ask_too_long`(`number` = 지금 글자 수)과 함께 `check_user_text` 의 모든 점검(요청서 상한을 넘는 글은 `ask_too_long` 하나만)."""
    if type(text) is str and text.strip() and len(text) > MAX_ASK_CHARS:
        head = Problem(KIND_ASK_TOO_LONG, "user_ask", MAX_ASK_CHARS, len(text), len(text))
        return (head,) if len(text) > MAX_REQUEST_CHARS else (head,) + check_user_text("user_ask", text, local_paths=local_paths)
    return check_user_text("user_ask", text, local_paths=local_paths)


# ---- 재료를 모으고 값마다 글자표(P0)를 통과시킨다 ---------------------------------------------------------------------------------------
class _Collected:
    """`build_request` 안에서 쓰는 점검 통과 값 모음 — 이 모듈 밖으로 나가지 않는다."""

    def __init__(self):
        self.problems = []
        self.dropped = []
        self.scans = []                                          # (칸 이름, 글) — 글자표를 통과한 값도 P1–P4 를 거친다
        self.topic = self.blog = self.audience = self.tone = self.post_type = self.facts = self.ask = ""
        self.keywords = self.sub_keywords = self.headings = self.phrases = self.excluded_topics = self.timing = self.reasons = ()
        self.items = None
        self.tone_lines = ()
        self.present = []
        self.broken = False                                      # 재료 목록 자체를 읽을 수 없다 — 다른 점검은 하지 않는다

    def keep(self, where, value, pattern, low, high):
        text = _shape(value, pattern, low, high)
        if text is None:
            if value is not None and value != "":
                self.dropped.append(Problem(KIND_DROPPED, where))
            return ""
        self.scans.append((where, text))
        return text

    def keep_all(self, name, values, pattern, low, high, limit):
        if values is None or (type(values) in (tuple, list) and not values):
            return ()
        seq = _seq(values)
        if seq is None:
            self.dropped.append(Problem(KIND_DROPPED, name))
            return ()
        kept = []
        for index, value in enumerate(seq, 1):
            where = f"{name}:{index}"
            if len(kept) >= limit:
                self.dropped.append(Problem(KIND_DROPPED, where))
                continue
            text = self.keep(where, value, pattern, low, high)
            if text and text not in kept:
                kept.append(text)
        return tuple(kept)


def _collect(materials, paths):
    got = _Collected()
    seen = {}
    try:
        listed = list(materials)
    except TypeError:
        got.problems.append(Problem(KIND_MATERIAL, "materials"))
        got.broken = True
        return got
    for index, material in enumerate(listed, 1):
        kind = _CLASS_KINDS.get(type(material))
        if kind is None:
            got.problems.append(Problem(KIND_MATERIAL, f"material:{index}"))
        elif kind in seen:
            got.problems.append(Problem(KIND_MATERIAL, kind.value))
        else:
            seen[kind] = material
    info = seen.get(MaterialKind.POST_INFO)
    if info is None:
        got.problems.append(Problem(KIND_MISSING, "post_info"))
    else:
        got.present.append(MaterialKind.POST_INFO)
        got.topic = got.keep("topic", info.topic, _NAME, 1, 80)
        if not got.topic:
            got.problems.append(Problem(KIND_MISSING, "topic"))
        got.keywords = got.keep_all("keyword", info.keywords, _NAME, 1, 40, MAX_KEYWORDS)
        if not got.keywords:
            got.problems.append(Problem(KIND_MISSING, "keywords"))
        got.sub_keywords = got.keep_all("sub_keyword", info.sub_keywords, _NAME, 1, 40, MAX_KEYWORDS)
        got.blog = got.keep("blog", info.blog, _NAME, 1, 30)
        got.audience = got.keep("audience", info.audience, _HINT, 1, 120)
        got.tone = got.keep("tone", info.tone, _HINT, 1, 120)
        got.post_type = got.keep("post_type", info.post_type, _NAME, 1, 20)
    structure = seen.get(MaterialKind.STRUCTURE)
    if structure is not None:
        got.present.append(MaterialKind.STRUCTURE)
        got.headings = got.keep_all("heading", structure.headings, _NAME, 1, 60, MAX_HEADINGS)
    taboo = seen.get(MaterialKind.TABOO)
    if taboo is not None:
        got.present.append(MaterialKind.TABOO)
        got.phrases = got.keep_all("taboo", taboo.phrases, _HINT, 1, 30, MAX_TABOO)
        got.excluded_topics = got.keep_all("excluded", taboo.excluded_topics, _HINT, 1, 30, MAX_TABOO)
    timing = seen.get(MaterialKind.TIMING)
    if timing is not None:
        got.timing = got.keep_all("timing", timing.lines, _HINT, 1, MAX_TIMING_CHARS, MAX_TIMING_LINES)
        if got.timing:
            got.present.append(MaterialKind.TIMING)
    tone = seen.get(MaterialKind.TONE_PROFILE)
    if tone is not None:
        lines = _tone.instruction_lines(tone.profile) if type(tone.profile) is _tone.ToneProfile else ()
        if lines:
            got.tone_lines = lines
            got.present.append(MaterialKind.TONE_PROFILE)
        else:
            got.problems.append(Problem(KIND_MATERIAL, "tone_profile"))
    blocked = seen.get(MaterialKind.BLOCKED_KINDS)
    if blocked is not None:
        codes = _seq(blocked.codes)
        if codes is None:
            got.dropped.append(Problem(KIND_DROPPED, "blocked"))
        else:
            known = [type(code) is str and code in REASON_NAMES for code in codes]
            got.reasons = tuple(dict.fromkeys(code for code, ok in zip(codes, known) if ok))
            got.dropped += [Problem(KIND_DROPPED, f"blocked:{number}") for number, ok in enumerate(known, 1) if not ok]
            if got.reasons:
                got.present.append(MaterialKind.BLOCKED_KINDS)
    for kind, name in ((MaterialKind.USER_FACTS, "user_facts"), (MaterialKind.USER_ASK, "user_ask")):
        material = seen.get(kind)
        if material is None or material.text is None:
            continue
        if type(material.text) is not str:
            got.problems.append(Problem(KIND_MATERIAL, name))
            continue
        if not material.text.strip():
            continue
        if kind is MaterialKind.USER_FACTS:
            got.facts = material.text
            got.problems += check_user_text(name, material.text, local_paths=paths)
        else:
            got.ask = material.text
            got.problems += check_ask(material.text, local_paths=paths)
        got.present.append(kind)
    got.items = seen.get(MaterialKind.IMPROVEMENTS)
    return got


# ---- 보완 항목 -> 요청서 줄 --------------------------------------------------------------------------------------------------------------
def _n(value):
    return f"{value:,}"


def _quoted(names):
    return ", ".join("「" + name + "」" for name in names)


def _render_item(number, item, got):
    """보완 항목 하나를 (줄들, `ItemSpec`) 으로 — 문장은 모두 코드가 갖고 있고 칸에는 점검을 통과한 값(숫자·이름)만 들어간다. 칸이 모자라거나 맞지 않으면 None."""
    kind = item.kind if type(item.kind) is str else ""
    metric = item.metric if type(item.metric) is str and _METRIC.fullmatch(item.metric) else ""
    keyword = _shape(item.keyword, _NAME, 1, 40) or (got.keywords[0] if got.keywords else "")
    if kind == IMP_LENGTH:
        measured, low, high = _int(item.measured, 0, 1_000_000), _int(item.target_low, 0, 1_000_000), _int(item.target_high, 0, 1_000_000)
        add, cap = _int(item.add, 1, 1_000_000), _int(item.paragraph_max, 40, 2_000)
        if None in (measured, low, high, add, cap) or high < low:
            return None
        names = _seq(item.headings)
        headings = tuple(dict.fromkeys(name for name in (names or ()) if _shape(name, _NAME, 1, 60) is not None))[:MAX_ITEM_HEADINGS]
        where = (f"소제목 {_quoted(headings)} 아래에 문단을 1–2개씩 더 쓰세요." if headings
                 else f"소제목 줄은 '소제목: {NO_HEADING_TEXT}' 으로 쓰고 문단을 2–3개 더 쓰세요.")
        lines = (f"[{number}] 분량: 지금 약 {_n(measured)}자(공백 제외), 목표 {_n(low)}–{_n(high)}자. {_n(add)}자 가까이 더해야 합니다.",
                 f"    {where} 한 문단은 3–4문장, {_n(cap)}자 이내입니다.")
        return lines, ItemSpec(number, kind, metric, headings, add)
    if kind == IMP_INTRO:
        if not keyword:
            return None
        lines = (f"[{number}] 도입부: 첫 문단을 새로 쓰세요. 2–3문장. 핵심 키워드 「{keyword}」 가 첫 두 문장 안에 들어가야 하고,",
                 "    독자가 이 주제를 찾아보는 상황에서 시작하세요. 인사말로 시작하지 마세요.")
        return lines, ItemSpec(number, kind, metric, (), 400)
    if kind == IMP_STRUCTURE:
        measured, low, add = _int(item.measured, 0, 1_000), _int(item.target_low, 1, 1_000), _int(item.add, 1, MAX_HEADINGS)
        if None in (measured, low, add):
            return None
        lines = (f"[{number}] 구조: 소제목이 {_n(measured)}개뿐입니다. {_n(low)}개 이상이 되도록 소제목 이름 {_n(add)}개와",
                 "    각 소제목 아래 문단 1개씩을 제안하세요. 목록이 필요하면 항목 3–5개로 쓰세요(항목마다 한 문장).")
        return lines, ItemSpec(number, kind, metric, got.headings, add * 500)
    if kind == IMP_TITLE:
        count, cap = _int(item.count, 1, 10), _int(item.title_max, 10, 200)
        if None in (count, cap) or not keyword:
            return None
        lines = (f"[{number}] 제목 후보: 제목 후보 {_n(count)}개를 제안하세요. 한 줄에 하나씩 쓰고 각 {_n(cap)}자 이내,",
                 f"    핵심 키워드 「{keyword}」 를 앞쪽에 넣으세요. 과장하거나 낚는 표현은 쓰지 마세요.")
        return lines, ItemSpec(number, kind, metric, (), cap * count)
    if kind == IMP_TIMING:
        if not got.timing:
            return None
        lines = (f"[{number}] 시기: 도입부 앞에 지금 시기에 맞는 상황 설명 2문장을 더하세요. 날짜·통계·가격·뉴스 언급 금지.",
                 "    같은 주제로 쓴 마지막 글과 같은 문장을 되풀이하지 말고 다른 각도로 쓰세요.")
        return lines, ItemSpec(number, kind, metric, (), 400)
    if kind == IMP_FREE:
        if not got.ask:
            return None
        lines = (f"[{number}] 사용자 부탁: 위 '사용자 부탁'을 따라 글에 더할 내용을 쓰세요(위 규칙이 먼저입니다).",
                 f"    소제목은 '지금 소제목' 에 있는 이름만 쓰고, 없으면 '소제목: {NO_HEADING_TEXT}' 으로 쓰세요.")
        return lines, ItemSpec(number, kind, metric, got.headings, 0)
    return None


def _items(got):
    """(줄 묶음들, `ItemSpec` 들) — 항목 번호는 목록의 차례다. 문제가 있으면 `got.problems` 에 더한다. 사용자 부탁이 있으면 '사용자 부탁' 항목이 꼭 있다(부탁이 요청서의 한 덩어리를 받도록 — 없으면 맨 끝에 더한다)."""
    listed = ()
    if got.items is not None:
        listed = _seq(got.items.items)
        if listed is None:
            got.problems.append(Problem(KIND_ITEM, "improvements"))
            listed = ()
    made, kinds = [], []
    for position, item in enumerate(listed, 1):
        where = f"improvement:{position}"
        if type(item) is not Improvement or item.kind in kinds or len(made) >= MAX_ITEMS:
            got.problems.append(Problem(KIND_ITEM, where))
            continue
        rendered = _render_item(len(made) + 1, item, got)
        if rendered is None:
            got.problems.append(Problem(KIND_ITEM, where))
            continue
        kinds.append(item.kind)
        made.append(rendered)
    if got.ask and IMP_FREE not in kinds and len(made) < MAX_ITEMS:
        made.append(_render_item(len(made) + 1, Improvement(IMP_FREE), got))
    if not made and not listed and not got.ask:
        got.problems.append(Problem(KIND_NOTHING, "improvements"))
    return [lines for lines, _spec in made], tuple(spec for _lines, spec in made)


# ---- 조립 -------------------------------------------------------------------------------------------------------------------------------
def assemble_prompt(material_rows, item_lines, note_lines, format_lines, count):
    """점검을 마친 줄들을 요청서 글로 잇는다 — 요청서의 모양(AI_REQUEST.md 2–5절: 역할 · 고정 지침 일곱 · 재료 · 보완할 부분 · 형식)이 이 함수 한 곳에 있다.
    `material_rows`: (줄, 사용자 글 구간들) 의 목록 — 구간은 (이름, 줄 안 시작, 줄 안 끝) · `item_lines`: 항목마다 줄 묶음 · `note_lines`: 보완할 부분 끝에 더할 줄들 · `format_lines`: 형식 예시 줄들 ·
    `count`: 항목 수(형식 표지의 마지막 번호). 이 함수는 점검을 하지 않는다 — **`build_request` 만 부른다.** → (요청서 글, 사용자 글 구간들 — 요청서 글 안의 글자 번호)."""
    lines, spans, size = [], [], 0

    def add(text, found=()):
        nonlocal size
        spans.extend((name, size + start, size + end) for name, start, end in found)
        lines.append(text)
        size += len(text) + 1

    add(ROLE_TEXT)
    for text in FIXED_RULES:
        add(text)
    add(HEADER_MATERIALS)
    for text, found in material_rows:
        add(text, found)
    add(HEADER_ITEMS)
    for group in item_lines:
        for text in group:
            add(text)
    for text in note_lines:
        add(text)
    add(f"형식([[보완 1]] 부터 [[끝 {count}]] 까지만 쓰세요)")
    for text in format_lines:
        add(text)
    return "\n".join(lines), tuple(spans)


def _format_lines(specs):
    lines = []
    for spec in specs:
        lines.append(f"[[보완 {spec.number}]]")
        lines.extend(_FORMAT_LINES[spec.kind])
        lines.append(f"[[끝 {spec.number}]]")
    return lines


def _material_rows(got):
    rows = []
    head = [f"블로그: {got.blog}" if got.blog else "", f"대상 독자: {got.audience}" if got.audience else "", f"말투: {got.tone}" if got.tone else ""]
    if any(head):
        rows.append(("- " + " / ".join(part for part in head if part), ()))
    info = [f"글 종류: {got.post_type}" if got.post_type else "", f"주제: {got.topic}", "핵심 키워드: " + _quoted(got.keywords),
            ("보조: " + _quoted(got.sub_keywords)) if got.sub_keywords else ""]
    rows.append(("- " + " / ".join(part for part in info if part), ()))
    rows.append(("- 지금 소제목: " + (_quoted(got.headings) if got.headings else NO_HEADING_TEXT), ()))
    if got.phrases:
        rows.append(("- 금지 표현: " + _quoted(got.phrases), ()))
    if got.excluded_topics:
        rows.append(("- 다루지 않을 주제: " + _quoted(got.excluded_topics), ()))
    if got.facts:
        prefix = '- 내가 직접 적은 사실: "'
        rows.append((prefix + got.facts + '"', (("user_facts", len(prefix), len(prefix) + len(got.facts)),)))
    if got.ask:
        prefix = '- 사용자 부탁: "'
        rows.append((prefix + got.ask + '"', (("user_ask", len(prefix), len(prefix) + len(got.ask)),)))
    rows += [("- 시기 신호: " + line, ()) for line in got.timing]
    rows += [("- " + line, ()) for line in got.tone_lines]
    return rows


def _safety_problems(got, safety_stop):
    stopped = bool(safety_stop)
    texts = [text for text in (got.topic, *got.keywords, *got.sub_keywords, *got.headings) if text][:safety.MAX_TEXTS]
    if texts and not stopped:
        try:
            report = safety.check_text(texts)
            stopped = bool(report.stop) or report.stage == safety.STAGE_STOP
        except Exception:
            stopped = True                                       # 판정을 못 하면 요청서를 만들지 않는다(실패 닫힘)
    return [Problem(KIND_SAFETY_STOP, "topic")] if stopped else []


def _final_problems(text, paths):
    """조립한 요청서 글 전체의 점검 — 길이 상한(P5)·P1–P4·보이지 않는 글자(P5)."""
    if len(text) > MAX_REQUEST_CHARS:
        return [Problem(KIND_TOO_LONG, "request", MAX_REQUEST_CHARS, len(text), len(text))]
    return list(scan_text("request", text, paths)) + _invisible_problems("request", text)


def build_request(materials, *, local_paths=(), safety_stop=False):
    """재료(값 객체들의 목록 — `PostInfo` 는 꼭, 나머지는 있는 것만)로 요청서를 짓는다 → `Request`(통과) 또는 `Refusal`(걸림 — 종류와 위치만). **같은 재료는 같은 요청서(바이트까지)이고 어떤 입력에도 예외를 내지 않는다.**
    순서: P6(재료 종류)·P0(값 글자표 — 못 통과한 값은 비운다)·P1–P5(사용자 글과 통과한 값)·P7(안전 판정 중지)·조립·조립한 글 전체의 P1–P5.
    `local_paths`: 이 PC 의 데이터 폴더·연결한 저장소 폴더(글 하나나 목록 — P2 가 글자 그대로도 찾는다). `safety_stop`: 후보의 안전 판정이 '중지' 인가(참이면 거절).
    보완 항목도 사용자 부탁도 없으면 `nothing_to_improve`, 사용자 부탁이 있으면 '사용자 부탁' 항목이 맨 끝에 자동으로 붙는다."""
    paths = _paths(local_paths)
    try:
        got = _collect(materials, paths)
        if got.broken:
            return Refusal(tuple(got.problems))
        for where, text in got.scans:
            got.problems += scan_text(where, text, paths)
        got.problems += _safety_problems(got, safety_stop)
        item_lines, specs = _items(got)
        if got.problems:
            return Refusal(tuple(got.problems), tuple(got.dropped))
        if any(spec.kind != IMP_FREE for spec in specs):
            got.present.append(MaterialKind.IMPROVEMENTS)                      # '보완할 부분의 수치' — 사용자 부탁만으로 만든 항목에는 수치가 없다
        notes = []
        if got.reasons:
            notes.append("지난 답에서 글에 넣지 못한 이유: " + ", ".join(REASON_NAMES[code] for code in got.reasons) + ". 이번에는 이런 문장을 쓰지 마세요.")
        rows = _material_rows(got)
        text, spans = assemble_prompt(rows, item_lines, notes, _format_lines(specs), len(specs))
        problems = _final_problems(text, paths)
        if problems:
            return Refusal(tuple(problems), tuple(got.dropped))
        return Request(text=text, items=specs, headings=got.headings, forbidden=got.phrases, facts=got.facts, materials_text="\n".join(row for row, _found in rows),
                       included=tuple(MATERIAL_NAMES[kind] for kind in MaterialKind if kind in got.present and kind in MATERIAL_NAMES), excluded=EXCLUDED_ALWAYS,
                       dropped=tuple(got.dropped), user_spans=spans, _made=_TOKEN)
    except Exception:
        return Refusal((Problem(KIND_MATERIAL, "materials"),))


def recheck(request, *, local_paths=()):
    """복사하기 전에 요청서 글을 다시 점검한다(복사한 순간부터 내용이 앱 밖에 있다 — D-1105 ③) → 걸리면 `Refusal`, 괜찮으면 None. `Request` 가 아니면 거절한다. 예외를 내지 않는다."""
    try:
        if type(request) is not Request:
            return Refusal((Problem(KIND_MATERIAL, "request"),))
        problems = _final_problems(request.text, _paths(local_paths))
        return Refusal(tuple(problems)) if problems else None
    except Exception:
        return Refusal((Problem(KIND_MATERIAL, "request"),))


__all__ = [
    "BlockedKinds", "CODE_HEALTH_CLAIM", "CODE_HEALTH_EVIDENCE", "CODE_OWNED", "CODE_UNGROUNDED_NAME", "CODE_UNGROUNDED_QUOTE", "EXCLUDED_ALWAYS", "EXTRA_BLOCK_CODES", "EXTRA_REVIEW_CODES", "FIXED_RULES", "FRONT_KINDS", "IMPROVEMENT_KINDS", "IMPROVEMENT_LABELS", "IMP_FREE", "IMP_INTRO", "IMP_LENGTH", "IMP_STRUCTURE", "IMP_TIMING",
    "IMP_TITLE", "Improvement", "Improvements", "ItemSpec", "MATERIAL_NAMES", "MAX_ASK_CHARS", "MAX_ITEMS", "MAX_REQUEST_CHARS", "MaterialKind", "NO_HEADING_TEXT", "PLACEHOLDER_LINES", "PROBLEM_KINDS",
    "PROBLEM_LABELS", "PostInfo", "ToneGuide", "Problem", "REASON_NAMES", "ROLE_TEXT", "Refusal", "Request", "SENSITIVE_KINDS", "Structure", "Taboo", "TimingSignals", "UserAsk", "UserFacts", "assemble_prompt",
    "build_request", "check_ask", "check_user_text", "contact_spans", "recheck", "scan_text",
]
