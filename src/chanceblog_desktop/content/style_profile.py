"""레퍼런스 문체 프로필 자동 추출과 초안 문체 검증 — **순수 규칙**만으로 돌아간다(결정 D-1216).

운영자가 등록한 레퍼런스(참고 글) 2~3편의 실제 원문 텍스트에서 아래 여섯 가지를 겉모양 규칙으로 세어 `StyleProfile` 로 돌려주고,
초안 텍스트를 그 프로필과 견주어 **경고 목록 + 보완 항목 1~3줄**을 `StyleCheck` 로 돌려준다.

여섯 가지(추출 항목):
  1) 인사말/예고 — `안녕하세요` 같은 인사말로 시작하는가(`has_greeting`), `오늘은 ~ 소개해 볼게요` 같은 예고가 있는가(`has_intro_preview`).
  2) 줄바꿈 호흡 — 평균·중앙값 줄 길이(공백 제외·포함), 짧은 줄(20자 이하) 비율(`short_line_ratio`), 긴 줄(60자 이상) 수(`long_lines`), 사진 자리 문단 분리(`photo_paragraph_split`).
  3) 문장 종결·마침표 습관 — 마침표로 끝나는 줄 비율(`period_ratio`), 대표 종결어미 빈도(`endings` — 고정 목록의 어미별 횟수).
  4) 시그니처 표현·리액션 — `ㅎㅎ`·`ㅋㅋ`·`히히`·`>_<`·`ㅠㅠ`·`:)`·`^^` 토큰 횟수(`reactions`), 괄호 사담(`parentheses`), 물음·느낌표(`questions`·`exclaims`).
  5) 구조·분량 기준 — 소제목·구분선(`uses_headings`), 불릿(`uses_bullets`), 사진 1장당 글자 수 범위(`chars_per_photo_min`/`max`), 총 본문 목표 분량(`chars_min`/`chars_max` — 레퍼런스 본문 글자 수의 최소·최대).
  6) 금지 AI 상투구 — 기본 목록(`DEFAULT_BANNED_PHRASES`) 가운데 레퍼런스에 전혀 나오지 않는 표현(`banned_phrases`).

**원문은 결과에 한 글자도 남지 않는다** — `StyleProfile` 의 모든 칸은 숫자·참/거짓·None 과 고정 목록의 표현(종결어미·리액션 토큰·금지 상투구)뿐이고, 레퍼런스 원문 문장·낱말은 담지 않는다.
`to_dict`/`from_dict` 는 저장용 직렬화다(JSON 으로 쓸 수 있는 값뿐). 파일·네트워크·시계·무작위·전역 상태는 쓰지 않는다.
품질 안전망(경고 두 가지):
  7) 마지막 문장 미완성(`trailing_incomplete`) — 마지막 줄이 연결 어미·꼬리(`~면`, `~서`, `~는데`, `~며`, `~면서`, `~지만`, `~거나`, `~려고`, `맞춰` 등)로 끊겼으면 경고한다. `요/다/죠/네/까/야/해/돼` 와 리액션·문장부호로 끝난 자연스러운 마무리는 통과한다.
  8) 과도한 한글 숫자 풀어쓰기(`korean_numeral_spelling`) — 단위·스펙·연도/날짜·단계·수량 앞의 한글 숫자(`삼 단계`, `천 피피엠`, `이천이십구년`, `네 개` 등)를 정규식으로 찾되, 오탐을 줄이려 **2곳 이상이거나 숫자와 단위가 붙어 있는 두 글자 이상 숫자 1곳**일 때만 경고한다.
미확인 사실 원칙: 가격·연령·건전지·내돈내산처럼 확인하지 않은 사실은 지어 쓰지 않고 빈칸이나 확인 요청으로 남긴다 — 그 원칙을 보완 항목(`FACT_NOTE`)에도 적는다.
정규식은 모두 선형 시간이다(겹치는 글자 모음을 쓰지 않는다). Python 3.10 문법.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, fields
from fractions import Fraction

MAX_TEXTS = 10                                   # 프로필 하나를 만들 때 읽는 글 수 상한
MAX_CHARS = 100_000                              # 글 하나의 상한(`content/style_stats.MAX_CHARS` 와 같은 값)
MIN_REFERENCE_TEXTS = 2                          # 프로필을 만들 최소 글 수(2~3편 기준, 운영자 요청)
SHORT_LINE_MAX = 20                              # 이 글자 수(공백 제외) 이하인 줄은 짧은 한 줄 호흡
LONG_LINE_CHARS = 60                             # 이 글자 수(공백 제외) 이상인 줄은 긴 줄(호흡 이탈)
ENDING_TOP = 5                                   # 대표 종결어미를 몇 개까지 담나

# 대표 종결어미 — 긴 것부터 본다(해요가 어요보다 먼저다).
ENDING_SUFFIXES = ("더라구요", "거든요", "이에요", "예요", "네요", "해요", "아요", "어요", "데요", "지요", "죠",
                   "습니다", "입니다", "합니다", "니다", "까요", "나요", "구요", "고요", "다")
# 리액션 토큰 — 고정 목록의 토큰별 횟수만 센다.
REACTIONS = ("ㅎㅎ", "ㅋㅋ", "히히", ">_<", "ㅠㅠ", ":)", "^^")
LAUGH_TOKENS = ("ㅎㅎ", "ㅋㅋ", "히히")           # 웃음 표현(리액션 점검에서 따로 본다)
# 금지 AI 상투구 — 과장·홍보/AI 가 흔히 쓰는 문구. 레퍼런스에 실제로 나오는 표현은 프로필의 `banned_phrases` 에서 뺀다.
DEFAULT_BANNED_PHRASES = (
    "소개해 볼게요", "소개해 드릴게요", "소개해드릴게요", "소개해 드려요",
    "한 번 살펴보세요", "살펴보세요", "둘러보세요",
    "고민 중이라면", "고민 중이시라면", "고민이라면",
    "추천드려요", "추천해 드려요", "추천드립니다",
    "함께 챙길 수 있는", "함께 챙길 수 있어요", "함께 챙겨요",
    "놓치지 마세요", "도움이 되셨으면", "많은 도움이 되었길",
    "정리해 봤어요", "알아보았어요", "알아볼게요",
    "참고하세요", "체크해 보세요", "기대해 주세요",
    "만족하실 거예요", "후회 없으실 거예요",
)
# 미확인 사실 원칙 — 보완 항목 마지막 줄에 늘 붙는다(프롬프트·검증 안내 문구에도 반영).
FACT_NOTE = "가격·연령·건전지·내돈내산처럼 확인하지 않은 사실은 지어 쓰지 말고 빈칸이나 확인 요청으로 남기세요."
VERDICT_OK = "레퍼런스 문체와 잘 맞아요."

_GREETING = re.compile(r"^\s*(?:안녕하세요|안녕하십니까|안녕하십니까요|반가워요|반갑습니다|안녕|hello|hi)(?:[\s!,.:)~]|$)", re.IGNORECASE)
_INTRO_PREVIEW = re.compile(r"(?:오늘은|이번에는|이번엔|지금부터).{0,60}(?:소개|알려|알아보|정리|보여 ?드|이야기|공유)|(?:소개|알려|정리)(?:해|하여)\s*(?:볼게요|드릴게요|드려요|볼까요|보겠습니다)")
_HEADING = re.compile(r"^\s*#{1,6}\s")
_DIVIDER = re.compile(r"^\s*(?:[-=*_]\s*){3,}$")
_BULLET = re.compile(r"^\s*(?:[-*+•·▪○●□■▶✔]\s+|\d{1,3}[.)]\s+|[①-⑳]\s*)")
_PARENS = re.compile(r"\([^()\n]{1,80}\)")
_WS = re.compile(r"\s+")
_TRAIL_NOISE = set(" \t.!?~…,;:'\"()[]{}<>^ㅋㅎㅠㅜㅡ_+-=*`")          # 끝모양을 볼 때 떼는 글자(부호·닫는 괄호·웃음 자모)
# 마지막 줄이 자연스럽게 끝난 것으로 보는 종결 — 이 글자로 끝나면 미완성으로 보지 않는다.
COMPLETE_ENDINGS = ("요", "다", "죠", "네", "까", "야", "해", "돼")
# 마지막 줄이 문장 중간에서 끊겼을 때 남는 연결 어미·꼬리(긴 것부터).
_INCOMPLETE_END = re.compile(r"(?:으라서|으니까|으면서|으려고|느라고|이라는|이라서|해서|아서|어서|여서|라서|니까|는데|은데|인데|건데|던데|한데|"
                             r"면서|지만|거나|려고|으면|므로|도록|기에|길래|더니|느라|다가|맞춰|춰|쳐|며|으며|면|서)$")
# 연결 어미처럼 보여도 낱말인 것 — 미완성으로 보지 않는다.
_INCOMPLETE_NOUNS = ("화면", "장면", "표면", "수면", "측면", "단면", "평면", "지면", "벽면", "해면", "질서", "도서")
# 한글 숫자 풀어쓰기 — 고유어 수와 한자어 수(한 글자 이상).
_KOREAN_SINO = "영일이삼사오육칠팔구십백천만"
_KOREAN_NATIVE = ("하나|둘|셋|넷|다섯|여섯|일곱|여덟|아홉|열한|열|스물|서른|마흔|쉰|예순|일흔|여든|아흔|"
                  "한|두|세|네")
# 숫자 뒤에 오면 풀어쓰기로 보는 단위·스펙·연도/날짜·단계·수량(긴 것부터). 흔히 낱말의 일부가 되는 말(`번`·`쪽`·`분`·`주`·`장`·`원`)은 넣지 않았다.
_KOREAN_UNITS = ("피피엠|프로|퍼센트|그램|킬로그램|밀리그램|밀리리터|리터|센티미터|밀리미터|킬로미터|인치|"
                 "개입|박스|단계|개월|시간|학년|년|월|일|세|살|개|종|도|달")
# 단위 뒤에 붙을 수 있는 조사·꼬리(한 번만) — 이 밖의 글자가 바로 붙으면 낱말의 일부로 본다.
_KOREAN_UNIT_TAIL = (r"(?:까지라|이에요|예요|이야|입니다|이었다|이라는|이라고|이라도|이라서|이라는|이라|이란|이다|일까|일지|"
                     r"은|는|이|가|을|를|의|에|에도|에서|만|부터|까지|씩|로|으로|과|와|도|라|라고|다|이고|여|이며|"
                     r"마다|째|쯤|정도|전|후|동안|간|가량|이나|나|만큼|보다|처럼|같이|용|짜리|들이|들)?")
_KOREAN_NUMERAL = re.compile(rf"(?<![가-힣A-Za-z0-9])(?P<num>[{_KOREAN_SINO}]+|{_KOREAN_NATIVE})(?P<space> ?)(?P<unit>{_KOREAN_UNITS}){_KOREAN_UNIT_TAIL}(?![가-힣])")


def _prepare(text):
    """줄 끝 통일 → 보이지 않는 제어 문자 정리 → NFC. 문자열을 그대로 돌려준다."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf") or ch == "\n")
    return unicodedata.normalize("NFC", text)


def _visible(line):
    """공백을 뺀 글자 수."""
    return len(_WS.sub("", line))


def _core(line):
    """줄 끝의 부호·웃음 자모를 떼고 종결어미를 볼 알맹이."""
    return line.rstrip("".join(_TRAIL_NOISE))


def _ending_of(line):
    """줄의 종결어미(고정 목록) 또는 빈 글."""
    core = _core(line)
    for ending in ENDING_SUFFIXES:
        if core.endswith(ending):
            return ending
    return ""


def _ends_period(line):
    """줄이 마침표 하나로 끝나는가 — 말줄임표(`..`·`...`)와 소수점은 마침표 습관으로 세지 않는다."""
    stripped = line.rstrip()
    if not stripped.endswith("."):
        return False
    if stripped.endswith(".."):
        return False
    before = stripped[:-1]
    return bool(before) and not before[-1].isdigit()


def _reaction_counts(text):
    return tuple((token, text.count(token)) for token in REACTIONS if text.count(token) > 0)


def _median(values):
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def _int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


@dataclass(frozen=True)
class StyleProfile:
    """레퍼런스 여러 편에서 규칙으로 뽑은 문체 프로필 — 모든 칸이 숫자·참/거짓·None 과 고정 목록의 표현뿐이다(원문 없음).
    비율·평균은 칸에서 `Fraction` 으로 계산하는 속성이고 칸 자체는 센 개수다. 사진 수를 모르면 사진 관련 칸은 None(0 이 아니다)."""
    texts: int                              # 센 레퍼런스 글 수
    has_greeting: bool                      # 인사말로 시작하는 글이 있는가
    has_intro_preview: bool                 # `오늘은 ~ 소개해 볼게요` 같은 예고가 있는가
    lines: int                              # 빈 줄이 아닌 줄 수
    line_chars_no_space: int                # 줄 글자 수(공백 제외) 합
    line_chars_spaced: int                  # 줄 글자 수(공백 포함) 합
    median_line_no_space: int               # 줄 글자 수(공백 제외) 가운데값
    median_line_spaced: int                 # 줄 글자 수(공백 포함) 가운데값
    short_lines: int                        # 20자 이하(공백 제외) 짧은 줄 수
    long_lines: int                         # 60자 이상(공백 제외) 긴 줄 수
    period_lines: int                       # 마침표 하나로 끝난 줄 수
    endings: tuple                          # ((종결어미, 횟수), …) 횟수 많은 순(같으면 고정 목록 순) — 최대 ENDING_TOP 개
    reactions: tuple                        # ((리액션 토큰, 횟수), …) 횟수 많은 순 — 0 인 토큰은 뺀다
    parentheses: int                        # 괄호 사담 `(…)` 수
    questions: int                          # 물음표 수
    exclaims: int                           # 느낌표 수
    uses_headings: bool                     # 소제목(`#`)이나 구분선(`---`)이 있는가
    uses_bullets: bool                      # 불릿·번호 목록 줄이 있는가
    chars_min: int                          # 글 본문 글자 수(공백 포함) 최소 — 총 본문 목표 분량 아래
    chars_max: int                          # 글 본문 글자 수(공백 포함) 최대 — 총 본문 목표 분량 위
    chars_per_photo_min: int | None         # 사진 1장당 글자 수 최소(사진 수를 알 때)
    chars_per_photo_max: int | None         # 사진 1장당 글자 수 최대
    photos_min: int | None                  # 글 한 편의 사진 수 최소
    photos_max: int | None                  # 글 한 편의 사진 수 최대
    photo_paragraph_split: bool | None      # 사진 자리마다 여러 줄 덩어리로 문단이 나뉘는가(사진 수를 알 때)
    banned_phrases: tuple                   # 레퍼런스에 전혀 나오지 않는 금지 AI 상투구

    def __post_init__(self):
        for item in fields(self):
            value = getattr(self, item.name)
            if item.name in ("has_greeting", "has_intro_preview", "uses_headings", "uses_bullets"):
                ok = isinstance(value, bool)
            elif item.name in ("chars_per_photo_min", "chars_per_photo_max", "photos_min", "photos_max"):
                ok = value is None or _int(value)
            elif item.name == "photo_paragraph_split":
                ok = value is None or isinstance(value, bool)
            elif item.name in ("endings", "reactions"):
                ok = isinstance(value, tuple) and all(isinstance(entry, tuple) and len(entry) == 2 and isinstance(entry[0], str) and _int(entry[1]) for entry in value)
            elif item.name == "banned_phrases":
                ok = isinstance(value, tuple) and all(isinstance(phrase, str) and phrase for phrase in value)
            else:
                ok = _int(value)
            if not ok:
                raise ValueError("프로필 칸이 올바르지 않다")

    # ---- 비율·평균(분수, 값이 있으면) ----
    @property
    def avg_line_no_space(self):
        """줄 평균 글자 수(공백 제외) 또는 None."""
        return Fraction(self.line_chars_no_space, self.lines) if self.lines else None

    @property
    def avg_line_spaced(self):
        """줄 평균 글자 수(공백 포함) 또는 None."""
        return Fraction(self.line_chars_spaced, self.lines) if self.lines else None

    @property
    def short_line_ratio(self):
        """짧은 줄(20자 이하) 비율 또는 None."""
        return Fraction(self.short_lines, self.lines) if self.lines else None

    @property
    def period_ratio(self):
        """마침표로 끝난 줄 비율 또는 None."""
        return Fraction(self.period_lines, self.lines) if self.lines else None

    @property
    def reaction_total(self):
        """리액션 토큰 총 횟수."""
        return sum(count for _token, count in self.reactions)

    @property
    def laugh_count(self):
        """웃음 표현(ㅎㅎ·ㅋㅋ·히히) 횟수."""
        return sum(count for token, count in self.reactions if token in LAUGH_TOKENS)

    def to_dict(self):
        """저장 모양 — JSON 으로 쓸 수 있는 값뿐이고 원문은 없다."""
        return {"texts": self.texts, "has_greeting": self.has_greeting, "has_intro_preview": self.has_intro_preview,
                "lines": self.lines, "line_chars_no_space": self.line_chars_no_space, "line_chars_spaced": self.line_chars_spaced,
                "median_line_no_space": self.median_line_no_space, "median_line_spaced": self.median_line_spaced,
                "short_lines": self.short_lines, "long_lines": self.long_lines, "period_lines": self.period_lines,
                "endings": [[ending, count] for ending, count in self.endings], "reactions": [[token, count] for token, count in self.reactions],
                "parentheses": self.parentheses, "questions": self.questions, "exclaims": self.exclaims,
                "uses_headings": self.uses_headings, "uses_bullets": self.uses_bullets, "chars_min": self.chars_min, "chars_max": self.chars_max,
                "chars_per_photo_min": self.chars_per_photo_min, "chars_per_photo_max": self.chars_per_photo_max,
                "photos_min": self.photos_min, "photos_max": self.photos_max, "photo_paragraph_split": self.photo_paragraph_split,
                "banned_phrases": list(self.banned_phrases)}

    @classmethod
    def from_dict(cls, raw):
        """저장 모양 → `StyleProfile`. 칸이 틀리면 `ValueError`(고정 문장 — 값은 오류에 없다)."""
        keys = {item.name for item in fields(cls)}
        if not isinstance(raw, dict) or set(raw) != keys:
            raise ValueError("프로필 저장 모양이 올바르지 않다")
        try:
            return cls(**{**raw, "endings": tuple((str(ending), count) for ending, count in raw["endings"]),
                          "reactions": tuple((str(token), count) for token, count in raw["reactions"]),
                          "banned_phrases": tuple(raw["banned_phrases"])})
        except (TypeError, ValueError):
            raise ValueError("프로필 저장 모양이 올바르지 않다") from None


@dataclass(frozen=True)
class StyleWarning:
    """초안 문체 점검의 경고 하나 — `code`(기계가 읽는 이름)와 `text`(사람이 읽는 고정 문장)."""
    code: str
    text: str

    def __post_init__(self):
        if not isinstance(self.code, str) or not self.code or not isinstance(self.text, str) or not self.text:
            raise ValueError("경고는 이름과 문장이 있어야 한다")


@dataclass(frozen=True)
class StyleCheck:
    """초안 문체 점검 결과 — 경고 목록(`warnings`)과 보완 항목 1~3줄(`advice`). 저장을 막지 않는 참고 정보다."""
    warnings: tuple
    advice: tuple

    def __post_init__(self):
        if not isinstance(self.warnings, tuple) or not all(isinstance(item, StyleWarning) for item in self.warnings):
            raise ValueError("경고는 StyleWarning 목록이어야 한다")
        if not isinstance(self.advice, tuple) or not 1 <= len(self.advice) <= 3 or not all(isinstance(line, str) and line for line in self.advice):
            raise ValueError("보완 항목은 1~3줄이어야 한다")

    @property
    def codes(self):
        """경고 이름들(있으면)."""
        return tuple(item.code for item in self.warnings)

    @property
    def ok(self):
        """걸린 경고가 없다."""
        return not self.warnings

    def to_dict(self):
        return {"warnings": [{"code": item.code, "text": item.text} for item in self.warnings], "advice": list(self.advice)}


def _measure(text):
    """글 하나 → (줄 목록, 줄 길이(공백 제외) 목록, 줄 길이(공백 포함) 목록, 줄 정보 목록)."""
    prepared = _prepare(text)
    lines = [line.strip() for line in prepared.split("\n") if line.strip()]
    visible = [_visible(line) for line in lines]
    spaced = [len(line) for line in lines]
    return prepared, lines, visible, spaced


def extract_style_profile(texts, photo_counts=None):
    """레퍼런스 글들(`texts` — 글 문자열 목록, 1~MAX_TEXTS 개)에서 `StyleProfile` 을 뽑는다.
    `photo_counts` 는 글마다의 사진 수 목록(같은 길이, 모르면 None) — 주면 사진 1장당 글자 수와 사진 자리 문단 분리를 함께 센다.
    글이 없거나 너무 많거나, 문자열이 아니거나, 한 글이 너무 길거나, 사진 수 목록 길이가 다르면 `ValueError`(원문은 오류에 없다)."""
    if isinstance(texts, (str, bytes)) or not isinstance(texts, (list, tuple)):
        raise ValueError("글은 목록이어야 한다")
    items = list(texts)
    if not 1 <= len(items) <= MAX_TEXTS:
        raise ValueError("글은 1개에서 10개까지 셀 수 있다")
    if photo_counts is None:
        photos = [None] * len(items)
    else:
        if isinstance(photo_counts, (str, bytes)):
            raise ValueError("사진 수는 목록이어야 한다")
        photos = list(photo_counts)
        if len(photos) != len(items) or any(count is not None and (not _int(count)) for count in photos):
            raise ValueError("사진 수 목록이 올바르지 않다")
    has_greeting = has_intro_preview = uses_headings = uses_bullets = False
    line_total = chars_ns_total = chars_sp_total = short = long = period_lines = 0
    visibles, spaceds = [], []
    endings = {ending: 0 for ending in ENDING_SUFFIXES}
    reactions = {token: 0 for token in REACTIONS}
    parentheses = questions = exclaims = 0
    chars = []
    per_photo, photo_list, split_flags = [], [], []
    for text, count in zip(items, photos):
        if not isinstance(text, str):
            raise ValueError("글은 문자열이어야 한다")
        if len(text) > MAX_CHARS:
            raise ValueError("글이 너무 길다")
        prepared, lines, visible, spaced = _measure(text)
        chars.append(len(prepared.strip()))
        if lines and _GREETING.match(lines[0]):
            has_greeting = True
        for line, vis, sp in zip(lines, visible, spaced):
            line_total += 1
            chars_ns_total += vis
            chars_sp_total += sp
            visibles.append(vis)
            spaceds.append(sp)
            if vis <= SHORT_LINE_MAX:
                short += 1
            if vis >= LONG_LINE_CHARS:
                long += 1
            if _ends_period(line):
                period_lines += 1
            ending = _ending_of(line)
            if ending:
                endings[ending] += 1
            if _HEADING.match(line) or _DIVIDER.match(line):
                uses_headings = True
            if _BULLET.match(line):
                uses_bullets = True
            if _INTRO_PREVIEW.search(line):
                has_intro_preview = True
        for token in REACTIONS:
            reactions[token] += prepared.count(token)
        parentheses += len(_PARENS.findall(prepared))
        questions += prepared.count("?") + prepared.count("？")
        exclaims += prepared.count("!") + prepared.count("！")
        if count:                                     # 사진 수를 아는 글 — 0장이면 사진 1장당 글자 수를 셀 수 없다
            photo_list.append(count)
            per_photo.append(round(chars[-1] / count))
            split_flags.append(_photo_paragraphs_ok(lines, count))
    ordered_endings = tuple(sorted(((ending, number) for ending, number in endings.items() if number),
                                   key=lambda pair: (-pair[1], ENDING_SUFFIXES.index(pair[0])))[:ENDING_TOP])
    ordered_reactions = tuple(sorted(((token, number) for token, number in reactions.items() if number),
                                     key=lambda pair: (-pair[1], REACTIONS.index(pair[0]))))
    joined = "\n".join(_prepare(text) for text in items)
    banned = tuple(phrase for phrase in DEFAULT_BANNED_PHRASES if phrase not in joined)
    return StyleProfile(
        texts=len(items), has_greeting=has_greeting, has_intro_preview=has_intro_preview, lines=line_total,
        line_chars_no_space=chars_ns_total, line_chars_spaced=chars_sp_total, median_line_no_space=_median(visibles), median_line_spaced=_median(spaceds),
        short_lines=short, long_lines=long, period_lines=period_lines, endings=ordered_endings, reactions=ordered_reactions,
        parentheses=parentheses, questions=questions, exclaims=exclaims, uses_headings=uses_headings, uses_bullets=uses_bullets,
        chars_min=min(chars), chars_max=max(chars), chars_per_photo_min=min(per_photo) if per_photo else None,
        chars_per_photo_max=max(per_photo) if per_photo else None, photos_min=min(photo_list) if photo_list else None,
        photos_max=max(photo_list) if photo_list else None, photo_paragraph_split=all(split_flags) if split_flags else None,
        banned_phrases=banned)


def _pct(ratio):
    """분수 비율 → 퍼센트 정수 글('0%·33%')."""
    return f"{round(float(ratio) * 100)}%"


def _num(value):
    """정수 → 천 단위 쉼표 글('1,829')."""
    return f"{value:,}"


def _photo_paragraphs_ok(lines, photo_count):
    """사진 자리마다 여러 줄 덩어리로 문단이 나뉘었는가 — 사진 1장마다 두 줄 이상(`줄 수 ≥ 2×사진 수`).
    프로필 추출(`extract_style_profile`)과 초안 검사(`check_draft_style`)가 **이 판정 하나**를 같이 쓴다."""
    return len(lines) >= 2 * photo_count


def _trailing_incomplete(text):
    """마지막 줄이 문장 중간에서 끊겼는가 — 자연스러운 완결(`요/다/죠/네/까/야/해/돼`)과 리액션·문장부호는 통과."""
    last = ""
    for line in reversed(_prepare(text).split("\n")):
        if line.strip():
            last = line.strip()
            break
    core = last
    while core:
        before = core
        core = core.rstrip("".join(_TRAIL_NOISE)).rstrip()
        if core.endswith("히히"):
            core = core[:-2].rstrip()
        if core == before:
            break
    if not core or core.endswith(COMPLETE_ENDINGS) or core.endswith(_INCOMPLETE_NOUNS):
        return False
    return _INCOMPLETE_END.search(core) is not None


def _korean_numeral_spots(text):
    """단위·스펙·연도/날짜·단계·수량 앞의 한글 숫자 풀어쓰기 자리 → 참/거짓 목록(참이면 숫자와 단위가 붙은 두 글자 이상 숫자)."""
    spots = []
    for match in _KOREAN_NUMERAL.finditer(text):
        attached = match.group("space") == ""
        spots.append(attached and len(match.group("num")) >= 2)
    return spots


def check_draft_style(draft_text, profile, photo_count=None):
    """초안 글을 레퍼런스 문체 프로필과 견준다 → `StyleCheck`(경고 목록 + 보완 항목 1~3줄). 저장·미리보기를 막지 않는 참고 정보다.
    `photo_count` 는 초안에 붙일 사진 수(모르면 None — 사진 관련 경고는 사진 수를 알 때만 낸다).
    초안이 문자열이 아니거나 프로필이 `StyleProfile` 이 아니거나 사진 수가 음수·정수가 아니면 `ValueError`."""
    if not isinstance(draft_text, str):
        raise ValueError("초안은 문자열이어야 한다")
    if not isinstance(profile, StyleProfile):
        raise ValueError("프로필이 올바르지 않다")
    if photo_count is not None and not _int(photo_count):
        raise ValueError("사진 수가 올바르지 않다")
    if not draft_text.strip():
        return StyleCheck((StyleWarning("empty", "초안 본문이 비어 있어요"),), (FACT_NOTE,))
    prepared, lines, visible, _spaced = _measure(draft_text)
    chars = len(prepared.strip())
    warnings = []
    if not profile.has_greeting and lines and _GREETING.match(lines[0]):
        warnings.append(StyleWarning("greeting", "인사말로 시작해요 — 레퍼런스는 인사 없이 상황부터 시작해요"))
    if not profile.has_intro_preview and any(_INTRO_PREVIEW.search(line) for line in lines):
        warnings.append(StyleWarning("intro_preview", "‘오늘은 ~ 소개해 볼게요’ 같은 예고가 있어요 — 레퍼런스는 바로 상황부터 시작해요"))
    lowered = prepared
    found_phrases = [phrase for phrase in profile.banned_phrases if phrase in lowered]
    if not found_phrases:
        found_phrases = [phrase for phrase in DEFAULT_BANNED_PHRASES if phrase in lowered]
    if found_phrases:
        warnings.append(StyleWarning("banned_phrase", "AI 상투구가 들어 있어요: " + ", ".join(f"‘{phrase}’" for phrase in found_phrases)))
    if chars < profile.chars_min:
        warnings.append(StyleWarning("length_short", f"분량이 짧아요 — {_num(chars)}자(레퍼런스 {_num(profile.chars_min)}~{_num(profile.chars_max)}자)"))
    elif chars > profile.chars_max:
        warnings.append(StyleWarning("length_long", f"분량이 길어요 — {_num(chars)}자(레퍼런스 {_num(profile.chars_min)}~{_num(profile.chars_max)}자)"))
    avg = Fraction(sum(visible), len(visible)) if visible else None
    long_lines = sum(1 for size in visible if size >= LONG_LINE_CHARS)
    if avg is not None and (long_lines > 0 or (profile.avg_line_no_space is not None and profile.avg_line_no_space > 0 and avg >= profile.avg_line_no_space * 2 and avg > SHORT_LINE_MAX)):
        ref_avg = "알 수 없음" if profile.avg_line_no_space is None else f"{round(float(profile.avg_line_no_space))}자"
        warnings.append(StyleWarning("line_breath", f"한 줄이 길어요 — 60자 넘는 줄 {long_lines}개, 한 줄 평균 {round(float(avg))}자(레퍼런스 한 줄 평균 {ref_avg}·한 줄 중앙값 {profile.median_line_no_space}자)"))
    if profile.period_ratio is not None:
        draft_period = sum(1 for line in lines if _ends_period(line))
        if (profile.period_lines == 0 and draft_period > 0) or (profile.period_lines > 0 and draft_period > profile.period_lines * 3 + len(lines) // 5):
            warnings.append(StyleWarning("period", f"마침표로 끝나는 줄이 {draft_period}/{len(lines)}줄이에요 — 레퍼런스는 마침표를 거의 쓰지 않아요({_pct(profile.period_ratio)})"))
    draft_laugh = sum(prepared.count(token) for token in LAUGH_TOKENS)
    if profile.laugh_count > 0 and draft_laugh == 0:
        warnings.append(StyleWarning("reactions", "레퍼런스에 있는 웃음 표현(ㅎㅎ·ㅋㅋ·히히)이 초안에는 없어요"))
    draft_parens = len(_PARENS.findall(prepared))
    draft_questions = prepared.count("?") + prepared.count("？")
    if profile.parentheses + profile.questions >= 2 and draft_parens == 0 and draft_questions == 0:
        warnings.append(StyleWarning("asides", "괄호 사담이나 묻는 말이 없어요 — 레퍼런스는 (…) 같은 사담이나 혼잣말을 섞어요"))
    if not profile.uses_headings and any(_HEADING.match(line) or _DIVIDER.match(line) for line in lines):
        warnings.append(StyleWarning("headings", "소제목·구분선이 있어요 — 레퍼런스는 소제목 없이 이어 써요"))
    if not profile.uses_bullets and any(_BULLET.match(line) for line in lines):
        warnings.append(StyleWarning("bullets", "불릿·번호 목록이 있어요 — 레퍼런스는 불릿 없이 줄글로 써요"))
    if _trailing_incomplete(prepared):
        warnings.append(StyleWarning("trailing_incomplete", "마지막 줄이 문장 중간에서 끊겼어요 — 이어질 말을 마저 쓰거나 문장을 끝까지 닫아 주세요"))
    numeral_spots = _korean_numeral_spots(prepared)
    if len(numeral_spots) >= 2 or any(numeral_spots):
        warnings.append(StyleWarning("korean_numeral_spelling", f"한글 숫자 풀어쓰기가 {len(numeral_spots)}곳 있어요 — 아라비아 숫자로 쓰면 읽기 편해요"))
    if photo_count and photo_count >= 1 and profile.chars_per_photo_min is not None and profile.chars_per_photo_max is not None:
        per = round(chars / photo_count)
        if per < profile.chars_per_photo_min:
            warnings.append(StyleWarning("photo_pace_low", f"사진 1장당 글자 수가 적어요 — {per}자(레퍼런스 {profile.chars_per_photo_min}~{profile.chars_per_photo_max}자, 사진 {photo_count}장)"))
        elif per > profile.chars_per_photo_max:
            warnings.append(StyleWarning("photo_pace_high", f"사진 1장당 글자 수가 많아요 — {per}자(레퍼런스 {profile.chars_per_photo_min}~{profile.chars_per_photo_max}자, 사진 {photo_count}장)"))
    if photo_count and photo_count >= 2 and profile.photo_paragraph_split and not _photo_paragraphs_ok(lines, photo_count):
        warnings.append(StyleWarning("photo_split", f"사진 {photo_count}장을 놓을 문단 구획이 부족해요 — 본문이 {len(lines)}줄뿐이에요(사진 1장당 2줄 이상). 사진 자리마다 문단을 나눠 보세요"))
    codes = {item.code for item in warnings}
    advice = []
    if "trailing_incomplete" in codes:
        advice.append("마지막 줄이 끊기지 않게 문장을 끝까지 마무리하세요.")
    if "korean_numeral_spelling" in codes:
        advice.append("아라비아 숫자·단위 표기(예: 3단계, 1000ppm, 60g)로 바꾸면 읽기 편해요.")
    if codes & {"greeting", "intro_preview", "banned_phrase"}:
        advice.append("인사말·예고·AI 상투구를 빼고 상황부터 바로 시작하세요.")
    if codes & {"length_short", "length_long", "photo_pace_low", "photo_pace_high", "photo_split"}:
        if "length_long" in codes:
            advice.append(f"본문을 레퍼런스 분량({_num(profile.chars_min)}~{_num(profile.chars_max)}자)에 맞춰 줄이고 사진 자리마다 문단을 나눠 보세요.")
        elif "length_short" in codes:
            photo_part = f", 사진 1장당 {profile.chars_per_photo_min}~{profile.chars_per_photo_max}자" if profile.chars_per_photo_min is not None else ""
            advice.append(f"본문을 레퍼런스 분량({_num(profile.chars_min)}~{_num(profile.chars_max)}자{photo_part})에 맞춰 늘려 보세요.")
        elif codes & {"photo_pace_low", "photo_pace_high"}:
            advice.append(f"사진 1장당 글자 수를 레퍼런스({profile.chars_per_photo_min}~{profile.chars_per_photo_max}자)에 맞춰 보세요.")
        else:
            advice.append("사진 자리마다 문단을 나눠 보세요.")
    if codes & {"line_breath", "period", "reactions", "asides", "headings", "bullets"}:
        advice.append("한 줄을 10~20자로 짧게 끊고 마침표를 줄여 ㅎㅎ·ㅋㅋ·:) 같은 리액션을 섞어 보세요.")
    if not advice:
        advice.append(VERDICT_OK)
    advice = advice[:2] + [FACT_NOTE]
    return StyleCheck(tuple(warnings), tuple(advice))


__all__ = ["DEFAULT_BANNED_PHRASES", "ENDING_TOP", "ENDING_SUFFIXES", "FACT_NOTE", "LAUGH_TOKENS", "LONG_LINE_CHARS", "MAX_CHARS", "MAX_TEXTS",
           "MIN_REFERENCE_TEXTS", "REACTIONS", "SHORT_LINE_MAX", "StyleCheck", "StyleProfile", "StyleWarning", "VERDICT_OK",
           "check_draft_style", "extract_style_profile"]
