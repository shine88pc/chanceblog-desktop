"""레퍼런스 글 말투 프로필의 **순수 추출과 적용 지시문 변환**(1단계 추출·2단계 적용, 결정 D-1171·D-1173) — 운영자가 등록한 참고 글 여러 편을 규칙만으로 세어 숫자 프로필로 돌려준다(결정 D-1171).
AI·네트워크·파일·시계·무작위가 없고, 결과에는 원문 문장·낱말이 담기지 않는다 — 연결 표현도 아래 고정 목록(`CONNECTIVES`)의 표현별 개수뿐이라
글에 있던 다른 낱말은 결과에 남지 않는다. 외부 글은 데이터로만 읽고 명령·경로·주소로 쓰지 않는다(AGENTS.md 규칙 3).

세는 것: ① 문장 길이 분포(공백 뺀 글자 수 구간별 문장 수와 평균·가운데값) ② 종결어미/어투 비율(합니다체·해요체·평서체·그 밖 — `style_stats` 와 같은 겉모양 규칙)
③ 문단 구성(문단 수·문단당 문장 수 평균과 분포·소제목 수) ④ 자주 쓰는 연결 표현(고정 목록의 표현이 문장 머리에 온 횟수) ⑤ 질문형·목록 비율.
문장·문단 나누기는 `style_stats` 의 전처리·나누기를 그대로 재사용해 기존 문체 참고값과 숫자가 어긋나지 않게 한다(같은 패키지 안의 재사용).
형태소 분석이 아니라 겉모양 규칙이라 오차가 있다 — 짧은 글·한글 적은 글 같은 신뢰 안내는 `notices` 로 함께 돌려준다.
저장은 이 모듈이 하지 않는다(`service/tone_profiles.py` 가 사용자 데이터 폴더에만 둔다). 2단계 적용은 `instruction_lines`(숫자→사람이 읽을 지시문, AI 복사 길 재료)·`dominant_style`(규칙 초안의 합니다체/해요체)·`paragraph_chars`(규칙 초안의 문단 길이 목표)다 — 모두 숫자·고정 목록 표현만 쓰고 원문 낱말·제목은 넣지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from . import style_stats as _style

MAX_TEXTS = 20                                      # 프로필 하나를 만들 때 읽는 참고 글 수 상한(참고 글 보관함 상한 50 안)
LENGTH_BUCKETS = (20, 40, 60, 90)                   # 문장 길이(공백 뺀 글자) 구간 경계 — (20 이하, 21–40, 41–60, 61–90, 91 이상)
PARAGRAPH_BUCKETS = (1, 2, 3, 4)                    # 문단당 문장 수 구간 경계 — (1, 2, 3, 4, 5 이상)
CONNECTIVES = ("그러나", "하지만", "그래서", "따라서", "또한", "그리고", "먼저", "다음으로", "예를 들어", "특히",
               "다만", "한편", "결국", "즉", "반대로", "무엇보다", "실제로", "정리하면", "참고로", "덕분에")
# 문장 머리에서만 센다 — 낱말 가운데에 끼인 같은 글자를 연결 표현으로 잘못 세지 않으려고 뒤에 공백·쉼표·문장 끝이 와야 한다.
_CONNECTIVE_RES = tuple((word, re.compile(r"^" + re.escape(word) + r"(?=[\s,])")) for word in CONNECTIVES)
_LEAD = re.compile(r"^[\s\"'“”‘’(\[「『]+")          # 문장 머리의 따옴표·괄호는 걷고 연결 표현을 본다


@dataclass(frozen=True)
class ToneProfile:
    """참고 글 여러 편을 모아 센 말투 프로필 — 모든 칸이 숫자·고정 목록의 표현별 개수다(원문 없음).
    비율·평균은 칸에서 `Fraction` 으로 계산하는 속성이고 칸 자체는 센 개수다. `headings` 가 None 이면 제목 표시가 없는 글이 섞여 알 수 없다."""
    texts: int                      # 센 글 수
    sentences: int                  # 산문 문장 수
    chars: int                      # 문장 글자 수(공백 뺀) 합
    paragraphs: int                 # 문장이 든 산문 문단 수
    list_blocks: int                # 목록 덩어리 수
    headings: int | None            # 소제목 수(마크다운만 — 한 글이라도 모르면 None)
    end_formal: int                 # …니다·…니까·…십시오
    end_polite: int                 # …요·…죠
    end_plain: int                  # …다(위의 것 제외)
    end_other: int                  # 그 밖
    questions: int                  # 질문형 문장
    length_buckets: tuple           # 문장 길이 구간별 문장 수(`LENGTH_BUCKETS` 경계 + 마지막 구간 = 5칸)
    paragraph_buckets: tuple        # 문단당 문장 수 구간별 문단 수(5칸)
    median_length: int              # 문장 길이 가운데값(문장이 없으면 0)
    connectives: tuple              # (고정 목록 표현, 문장 머리에 온 횟수) — 0인 표현은 빼고 많은 순(같으면 목록 순)
    notices: tuple                  # 신뢰 안내 열쇠(`style_stats.NOTICES` 가운데 켜진 것, 글마다 모아 중복 없이)

    def __post_init__(self):
        counts = (self.texts, self.sentences, self.chars, self.paragraphs, self.list_blocks, self.end_formal,
                  self.end_polite, self.end_plain, self.end_other, self.questions, self.median_length)
        if any(not isinstance(item, int) or isinstance(item, bool) or item < 0 for item in counts):
            raise ValueError("프로필의 셈 값은 0 이상의 정수여야 한다")
        if self.headings is not None and (not isinstance(self.headings, int) or isinstance(self.headings, bool) or self.headings < 0):
            raise ValueError("소제목 수는 0 이상의 정수나 None 이어야 한다")
        for buckets, total in ((self.length_buckets, self.sentences), (self.paragraph_buckets, self.paragraphs)):
            if len(buckets) != 5 or any(not isinstance(item, int) or isinstance(item, bool) or item < 0 for item in buckets) or sum(buckets) != total:
                raise ValueError("구간별 개수의 합은 전체 수와 같아야 한다")
        if self.end_formal + self.end_polite + self.end_plain + self.end_other != self.sentences:
            raise ValueError("종결어미 부류별 개수의 합은 문장 수와 같아야 한다")
        if any(word not in CONNECTIVES or not isinstance(count, int) or isinstance(count, bool) or count <= 0 for word, count in self.connectives):
            raise ValueError("연결 표현은 고정 목록의 표현과 양의 개수뿐이어야 한다")
        if any(name not in _style.NOTICES for name in self.notices):
            raise ValueError("알 수 없는 신뢰 안내다")

    @property
    def sentence_length(self):
        """평균 문장 길이(공백 뺀 글자) — 문장이 없으면 None."""
        return Fraction(self.chars, self.sentences) if self.sentences else None

    @property
    def per_paragraph(self):
        """문단당 평균 문장 수 — 문단이 없으면 None."""
        return Fraction(self.sentences, self.paragraphs) if self.paragraphs else None

    @property
    def end_shares(self):
        """종결어미 네 부류(합니다체·해요체·평서체·그 밖)의 비율 또는 None."""
        counts = (self.end_formal, self.end_polite, self.end_plain, self.end_other)
        return tuple(Fraction(count, self.sentences) for count in counts) if self.sentences else None

    @property
    def question_share(self):
        return Fraction(self.questions, self.sentences) if self.sentences else None

    @property
    def list_share(self):
        total = self.list_blocks + self.paragraphs
        return Fraction(self.list_blocks, total) if total else None

    def to_dict(self):
        """저장 모양(JSON 으로 쓸 수 있는 값뿐) — 원문·제목은 없다."""
        return {"texts": self.texts, "sentences": self.sentences, "chars": self.chars, "paragraphs": self.paragraphs,
                "list_blocks": self.list_blocks, "headings": self.headings, "end_formal": self.end_formal,
                "end_polite": self.end_polite, "end_plain": self.end_plain, "end_other": self.end_other,
                "questions": self.questions, "length_buckets": list(self.length_buckets),
                "paragraph_buckets": list(self.paragraph_buckets), "median_length": self.median_length,
                "connectives": [[word, count] for word, count in self.connectives], "notices": list(self.notices)}

    @classmethod
    def from_dict(cls, raw):
        """저장 모양 → `ToneProfile`. 칸이 틀리면 `ValueError`(고정 문장 — 값은 오류에 없다)."""
        keys = {"texts", "sentences", "chars", "paragraphs", "list_blocks", "headings", "end_formal", "end_polite",
                "end_plain", "end_other", "questions", "length_buckets", "paragraph_buckets", "median_length",
                "connectives", "notices"}
        if not isinstance(raw, dict) or set(raw) != keys:
            raise ValueError("프로필 저장 모양이 올바르지 않다")
        try:
            connectives = tuple((word, count) for word, count in raw["connectives"])
            return cls(texts=raw["texts"], sentences=raw["sentences"], chars=raw["chars"], paragraphs=raw["paragraphs"],
                       list_blocks=raw["list_blocks"], headings=raw["headings"], end_formal=raw["end_formal"],
                       end_polite=raw["end_polite"], end_plain=raw["end_plain"], end_other=raw["end_other"],
                       questions=raw["questions"], length_buckets=tuple(raw["length_buckets"]),
                       paragraph_buckets=tuple(raw["paragraph_buckets"]), median_length=raw["median_length"],
                       connectives=connectives, notices=tuple(raw["notices"]))
        except (TypeError, ValueError):
            raise ValueError("프로필 저장 모양이 올바르지 않다") from None


def _bucket(value, bounds):
    for index, bound in enumerate(bounds):
        if value <= bound:
            return index
    return len(bounds)


def _sentences_of(text, form):
    """글 하나 → (문단별 문장 목록, 목록 덩어리 수, 소제목 수 또는 None). 나누기는 `style_stats` 와 같은 규칙이다."""
    markdown = form == "md"
    paragraphs, lists, headings, _quote = _style._parse(_style._prepare(text), markdown)
    cleaned = None if markdown else [[_style._clean(line, False) for line in lines] if len(lines) > 1 else None for lines in paragraphs]
    lined_mode = False if markdown else _style._line_mode(cleaned)
    result = []
    for number, lines in enumerate(paragraphs):
        joined = _style._split(_style._clean(_style._join(lines), markdown))
        lined = joined if markdown or len(lines) == 1 else [piece for line in cleaned[number] for piece in _style._split(line)]
        chosen = lined if lined_mode else joined
        if chosen:
            result.append(chosen)
    return result, lists, headings


def extract(texts):
    """참고 글들(`(글, 형식)` 쌍 — 형식은 `style_stats.FORMS`)을 모아 센 `ToneProfile`.
    글이 없거나 `MAX_TEXTS` 를 넘거나 형식이 틀리거나 한 글이 너무 길면 `ValueError`(고정 문장 — 글은 오류에 없다)."""
    items = list(texts)
    if not 1 <= len(items) <= MAX_TEXTS:
        raise ValueError("참고 글은 1개에서 20개까지 셀 수 있다")
    lengths, paragraph_sizes = [], []
    counts = [0, 0, 0, 0]                       # 종결어미 네 부류
    sentences = chars = paragraphs = lists = questions = 0
    headings_known, headings = True, 0
    connective_counts = {word: 0 for word in CONNECTIVES}
    notices = set()
    for text, form in items:
        stats = _style.analyze(text, form)      # 한도·형식 검사는 기존 규칙 그대로(너무 길면 ValueError)
        notices.update(stats.notices())
        grouped, found_lists, found_headings = _sentences_of(text, form)
        lists += found_lists
        if found_headings is None:
            headings_known = False
        else:
            headings += found_headings
        for group in grouped:
            paragraphs += 1
            paragraph_sizes.append(len(group))
            for sentence in group:
                sentences += 1
                size = _style._visible(sentence)
                chars += size
                lengths.append(size)
                kind, asked, _light = _style._ending(sentence)
                counts[kind] += 1
                questions += int(asked)
                head = _LEAD.sub("", sentence)
                for word, pattern in _CONNECTIVE_RES:
                    if pattern.match(head):
                        connective_counts[word] += 1
                        break
    length_buckets = [0] * 5
    for size in lengths:
        length_buckets[_bucket(size, LENGTH_BUCKETS)] += 1
    paragraph_buckets = [0] * 5
    for size in paragraph_sizes:
        paragraph_buckets[_bucket(size, PARAGRAPH_BUCKETS)] += 1
    ordered = sorted(lengths)
    median = ordered[len(ordered) // 2] if ordered else 0
    connectives = tuple(sorted(((word, count) for word, count in connective_counts.items() if count),
                               key=lambda item: (-item[1], CONNECTIVES.index(item[0]))))
    return ToneProfile(texts=len(items), sentences=sentences, chars=chars, paragraphs=paragraphs, list_blocks=lists,
                       headings=headings if headings_known else None, end_formal=counts[0], end_polite=counts[1],
                       end_plain=counts[2], end_other=counts[3], questions=questions,
                       length_buckets=tuple(length_buckets), paragraph_buckets=tuple(paragraph_buckets),
                       median_length=median, connectives=connectives,
                       notices=tuple(name for name in _style.NOTICES if name in notices))



END_LABELS = ("합니다체", "해요체", "평서체", "그 밖")   # 종결어미 네 부류의 이름(`ToneProfile.end_shares` 차례)
LENGTH_LABELS = ("20자 이하", "21–40자", "41–60자", "61–90자", "91자 이상")
PARAGRAPH_LABELS = ("1문장", "2문장", "3문장", "4문장", "5문장 이상")
STYLE_FORMAL, STYLE_POLITE = "hapsyo", "haeyo"          # 규칙 초안(`content/body_lang.py`)의 두 말투와 같은 값
DOMINANT_SHARE = Fraction(2, 5)                         # 한 어투가 이 비율(40%) 이상이고 다른 존댓말 어투보다 많을 때만 규칙 초안 말투를 바꾼다
PARAGRAPH_MIN, PARAGRAPH_MAX = 120, 320                 # 규칙 초안 문단 길이 목표의 아래·위 한계(자)


def _percent(share):
    return "알 수 없음" if share is None else f"{float(share) * 100:.0f}%"


def _one_decimal(value):
    return "알 수 없음" if value is None else f"{float(value):.1f}"


def instruction_lines(profile):
    """말투 프로필 숫자 → 사람이 읽을 지시문 줄들(AI 복사 길 재료와 `tone show` 미리 보기). 문장이 없으면 빈 튜플이다.
    줄에는 숫자·고정 목록 연결 표현·고정 문장만 있고 참고 글의 낱말·제목·문장은 없다 — 프로필 자체에 원문이 없기 때문이다."""
    if not isinstance(profile, ToneProfile) or not profile.sentences:
        return ()
    shares = profile.end_shares
    lines = [
        f"말투 프로필(참고 글 {profile.texts}편에서 센 숫자만 — 원문은 넣지 않음): 문장 평균 {_one_decimal(profile.sentence_length)}자(가운데값 {profile.median_length}자), 문단당 평균 {_one_decimal(profile.per_paragraph)}문장입니다.",
        "종결어미 비율: " + " · ".join(f"{label} {_percent(share)}" for label, share in zip(END_LABELS, shares)) + ". 가장 많은 어투를 중심으로 쓰고 비율이 크게 어긋나지 않게 하세요.",
        "문장 길이 분포: " + " · ".join(f"{label} {count}문장" for label, count in zip(LENGTH_LABELS, profile.length_buckets)) + ". 짧은 문장과 긴 문장을 이 분포에 가깝게 섞으세요.",
        "문단 구성: " + " · ".join(f"{label} 문단 {count}개" for label, count in zip(PARAGRAPH_LABELS, profile.paragraph_buckets)) + ". 문단을 이 구성에 가깝게 나누세요.",
    ]
    if profile.connectives:
        lines.append("자주 쓰는 연결 표현(문장 머리): " + ", ".join(f"{word} {count}회" for word, count in profile.connectives[:8]) + ". 자연스러울 때만 가끔 쓰고 억지로 넣지 마세요.")
    lines.append(f"질문형 문장 {_percent(profile.question_share)} · 목록 덩어리 비율 {_percent(profile.list_share)}입니다. 위 숫자에 가깝게 쓰되 참고 글의 문장·낱말을 베끼지 마세요.")
    return tuple(lines)


def dominant_style(profile):
    """규칙 초안에 적용할 말투(`hapsyo`·`haeyo`) 또는 None — 합니다체/해요체 한쪽이 40% 이상이고 다른 쪽보다 많을 때만 정한다.
    평서체 중심이거나 비율이 고르면 규칙 초안의 두 말투로 옮길 수 없어 None(기존 말투 유지)이다. AI 지시문은 비율 그대로 전한다."""
    if not isinstance(profile, ToneProfile) or not profile.sentences:
        return None
    formal, polite = Fraction(profile.end_formal, profile.sentences), Fraction(profile.end_polite, profile.sentences)
    if formal >= DOMINANT_SHARE and formal > polite:
        return STYLE_FORMAL
    if polite >= DOMINANT_SHARE and polite > formal:
        return STYLE_POLITE
    return None


def paragraph_chars(profile):
    """규칙 초안의 문단 길이 목표(자) 또는 None — 평균 문장 길이 × 문단당 문장 수를 `PARAGRAPH_MIN`–`PARAGRAPH_MAX` 로 자른 값이다."""
    if not isinstance(profile, ToneProfile) or profile.sentence_length is None or profile.per_paragraph is None:
        return None
    return max(PARAGRAPH_MIN, min(PARAGRAPH_MAX, round(float(profile.sentence_length * profile.per_paragraph))))

__all__ = ["CONNECTIVES", "DOMINANT_SHARE", "END_LABELS", "LENGTH_BUCKETS", "LENGTH_LABELS", "MAX_TEXTS", "PARAGRAPH_BUCKETS", "PARAGRAPH_LABELS", "PARAGRAPH_MAX", "PARAGRAPH_MIN",
           "STYLE_FORMAL", "STYLE_POLITE", "ToneProfile", "dominant_style", "extract", "instruction_lines", "paragraph_chars"]
