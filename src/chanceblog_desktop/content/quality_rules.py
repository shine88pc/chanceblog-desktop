"""글 품질 규칙 표 — 'AI 가 준 답(글 조각)'을 가려내는 **앱 소유 표**와 표를 거는 순수 함수(AI-4 관문 강화, 결정 D-1116).

이 모듈이 소유하는 것(상수 표 + 순수 함수뿐이다 — 접속·파일 쓰기·시계·무작위·전역 상태가 없다):
  ① **AI 흘림 표**(`AI_LEAK_RULES`, 16줄) — 'AI 로서 …'·'죄송'·'다음은 … 초안입니다'·코드 블록·`**`·`#` 줄 같은, AI 가 글 속에 흘리는 자기 소개·서문·인사·표시 잔여물.
     앱의 Pages 경로(`service/gate.LEAK_PATTERNS`)에는 6개뿐이고 네이버 경로에는 없었다.
  ② **제목 금칙 표**(`TITLE_BAN_RULES`, 14줄) — '충격'·'대박'·'후기'·'순위' 같은 자극·낚시·순위·후기 제목 표현. 사용자가 프로필에 적은 금지 표현(`forbidden_phrases`)은 `title_ban_hits`·`forbidden_hits` 가 **함께** 건다.
  ③ **구조 규칙**(`structure_problems`) — 소제목 수·목록 필요·문단 길이. 기준 숫자는 이 모듈에 적지 않고 **프로필을 읽는다**(`profile_value` — 프로필이 없으면 `NaverProfile` 의 기본값을 읽는다).
  ④ 'AI 결과 검사'의 **자료형과 이유 코드**(`ReplyFinding`·`ReplyVerdict`·`CODE_*`·`VERDICT_*`) — 이 표들로 답을 재는 묶음 함수는 `service/reply_gate.check_ai_reply` 이다(이 층은 `service` 를 가져올 수 없어
     이 PC 의 폴더 경로 검사를 못 쓰므로 묶음은 한 층 위에 있다). 품질 점검표(AI-1a)는 이 모듈의 찾기 함수(`leak_hits`·`title_ban_hits`·`structure_problems`)를 쓸 수 있다 — **찾기 함수에는 가드가 없다.**
     부르기 전에 `reply_limit` 로 읽을 길이를 정하고 `has_long_whitespace_run` 으로 거른다(가드는 `service/reply_gate.check_ai_reply` 안에만 있다; 두 함수는 이 모듈에 있어 가져와 쓸 수 있다).
     가드 없이 큰 글에 바로 부르면 몇 초에서 수십 초가 걸린다(이 PC 실측: `leak_hits("x" + "\\n" * 48000 + "제목: 가")` 약 25초, `numbers_in("1. " * 64000)` 약 2초).

**표의 출처(박제)**: 클라우드 저장소 `chanceblog` 의 `pipeline/profiles/naver_life_tips_ko.json` — `leak_patterns` 16개·`title_banned_patterns` 14개(커밋 `066e1598`, 2026-12-03 가져옴)의 **정규식 글자 그대로**다
(`CLOUD_SOURCE_FILE`·`CLOUD_SOURCE_COMMIT`). 표 대조 시험(`tests/test_quality_rules_tables.py`)은 앱 안에 박제한 같은 값(`tests/fixtures/cloud_naver_tables.json`)과 이 표를 견준다 — 클라우드 사본이 없어도 CI 에서 깨지지 않는다.
갱신 방법: ① 클라우드 쪽 프로필 파일을 새 커밋에서 읽는다 ② `tests/fixtures/cloud_naver_tables.json` 의 값과 커밋을 바꾼다 ③ 이 표의 `Rule` 줄을 그 값으로 바꾼다(한국어 이름은 줄마다 새로 단다) ④ 시험이 초록이 될 때까지 맞춘다(표 대조 시험은 둘이 다르면 빨갛다).
앱은 클라우드를 읽지 않는다 — `vendor/` 는 프로필 JSON 을 가져오지 않는다(`vendor/VENDOR.json` 의 다섯 파일뿐).

**어떻게 거나** — 클라우드 `pipeline/gates.py` 의 `matches_any` 와 같다: 글을 **고른 모양**(`normalize_for_rules` — NFKC·보이지 않는 서식 문자(Cf) 제거·굽은 따옴표·특수 하이픈 접기)으로 만들고 표의 정규식을 `re.IGNORECASE` 로 건다.
화면에 나가는 글은 바뀌지 않는다. 다른 점 둘: ① 글 전체가 아니라 **줄마다** 골라 이어 붙인다(줄바꿈은 정규화가 건드리지 않아 결과가 같고, 걸린 곳을 원문 줄로 되짚을 수 있다) ② 제목 표는 **줄마다 따로** 건다(한 줄이 제목 후보 하나).
**위치**는 걸린 곳을 포함하는 원문 줄 구간(`RuleHit.start`·`end`, 줄바꿈 제외·끝은 포함하지 않음)과 줄 번호(1부터)다. 걸린 글 자체는 결과에 담지 않는다(비밀이 섞인 글일 수 있어 위치로 다시 잘라 보인다).
줄은 `\\n` 으로만 나눈다 — `\\r\\n` 글은 줄 구간 끝에 `\\r` 이 들어가고, `\\r` 단독·`\\x0b`·`\\x0c`·`\\x85`·U+2028·U+2029 는 줄을 나누지 않는다(줄 번호도 그렇다). 그래서 줄 처음 규칙(표 12번 `제목:`·`라벨:`·`내용:`, 16번 `# `)은
`\\n` 뒤만 줄 처음으로 본다 — 앞 문장 뒤의 `\\r` 단독·U+2028·U+2029 로 나눈 줄은 걸리지 않는다(클라우드 `matches_any` 도 같다 — 표를 글자 그대로 옮긴 결과이지 새 결함이 아니다).
정규식 맞춤이 둘 이상의 줄에 걸치면(`저는⏎AI 입니다.`) `leak_scan` 이 그 줄을 따로 알려 준다 — 한 줄만 지워서는 조각이 남기 때문이다.

**큰 입력**: 표의 정규식 둘(`(?m)^\\s*…`)은 줄바꿈·공백이 길게 이어진 글에서 제곱 시간이 걸린다(실측: 줄바꿈 6천 개 0.5초·1만 2천 개 2.0초·2만 4천 개 8.1초). 클라우드 `gates.py` 의 `OVERSIZE_FACTOR` 조기 반환이 앱의 벤더 판에는 없어서
**앱 쪽 두 가지**로 막는다 — ① 읽을 수 있는 답의 길이 상한(`reply_limit`: 목표 분량의 `REPLY_OVERSIZE_FACTOR` 배, `REPLY_LIMIT_MIN`~`REPLY_LIMIT_MAX` 사이 — 넘으면 읽지 않고 '너무 길어요') ② 공백·줄바꿈이 `MAX_WHITESPACE_RUN` 자를
넘게 이어진 답은 읽지 않고 막는다(`has_long_whitespace_run` — 사람이 쓴 글에는 없는 모양이다). 두 가드를 지난 글은 읽을 수 있는 길이 상한(본문 12,000자) 안이라 몇 초를 넘지 않는다(검증 실측 최악 0.2~1초, PC·입력에 따라 다름).
다만 길이에 비례하지는 않는다 — 표 11번의 `[대상` 되풀이와 NFKC 정규화는 제곱 꼴이라 상한을 올리려면 다시 잰다(시험이 병적 입력으로 잰다).
"""
from __future__ import annotations

import bisect
import dataclasses
import re
import unicodedata
from typing import NamedTuple

from .profiles import NaverProfile

# ---- 출처(박제) -----------------------------------------------------------------------------------------------------------------
CLOUD_SOURCE_FILE = "pipeline/profiles/naver_life_tips_ko.json"          # 클라우드 저장소(chanceblog) 안의 경로
CLOUD_SOURCE_COMMIT = "066e1598"                                          # 이 표를 가져온 클라우드 커밋(앞 8자리 — 전체는 `tests/fixtures/cloud_naver_tables.json`)


class Rule(NamedTuple):
    number: int            # 표 안 번호(1부터) — 클라우드 파일 안의 차례(0부터인 JSON 번호 + 1)
    pattern: str           # 정규식 — 클라우드와 글자 그대로
    label: str             # 쉬운 한국어 이름(걸린 글은 담지 않는다)


# ---- 표 ① AI 흘림(클라우드 네이버 프로필 `leak_patterns`) ----------------------------------------------------------------------------
AI_LEAK_RULES = (
    Rule(1, r"(?:저는|제가|전)\s*(?:(?:AI|인공지능|언어\s*모델|챗봇|어시스턴트)\s*){1,3}(?:입니다|이에요|예요|이라|이기에|로서|으로서)", "AI 자기소개('저는 AI 입니다' 꼴)"),
    Rule(2, r"(?:AI|인공지능|언어\s*모델|어시스턴트)\s*(?:로서|으로서)\s*(?:저는|제가|저의|죄송|도움)", "'AI 로서 …' 꼴 자기소개"),
    Rule(3, r"as an? (?:ai|language model|assistant)\b", "영어 자기소개('as an AI …')"),
    Rule(4, r"as a (?:large )?language model", "영어 자기소개('as a language model')"),
    Rule(5, r"죄송", "사과 말('죄송')"),
    Rule(6, r"(?:요청하신|말씀하신)\s*(?:블로그|글|주제|내용|형식)", "요청에 답하는 말('요청하신 글')"),
    Rule(7, r"다음은\s*[^.\n]{0,24}(?:블로그\s*글|초안|글입니다|포스팅)", "머리말 서문('다음은 … 초안입니다')"),
    Rule(8, r"(?:물론이죠|물론입니다|네,?\s*알겠습니다|알겠습니다)[!,.]", "맞장구 인사('물론이죠!')"),
    Rule(9, r"```", "코드 블록 표시(```)"),
    Rule(10, r"\{topic\}", "빈 자리표시('{topic}')"),
    Rule(11, r"\[(?:대상|링크|이미지|사진|출처|URL|주제)[^\]]*\]", "대괄호 자리표시('[대상 …]')"),
    Rule(12, r"(?m)^\s*(?:제목|라벨|내용)\s*:", "'제목:'·'라벨:'·'내용:' 줄"),
    Rule(13, r"\btodo\s*[:：]", "할 일 표시('TODO:')"),
    Rule(14, r"lorem ipsum", "더미 문구('lorem ipsum')"),
    Rule(15, r"\*\*", "굵은 글씨 표시(**)"),
    Rule(16, r"(?m)^\s*#{1,6}\s", "제목 기호('#') 줄"),
)

# ---- 표 ② 제목 금칙(클라우드 네이버 프로필 `title_banned_patterns`) ------------------------------------------------------------------
TITLE_BAN_RULES = (
    Rule(1, r"충격", "자극 낱말('충격')"),
    Rule(2, r"경악", "자극 낱말('경악')"),
    Rule(3, r"소름", "자극 낱말('소름')"),
    Rule(4, r"대박", "자극 낱말('대박')"),
    Rule(5, r"미쳤", "자극 낱말('미쳤')"),
    Rule(6, r"이것만\s*알면", "'이것만 알면' 꼴"),
    Rule(7, r"(?:^|\s)절대\s", "'절대' 단정"),
    Rule(8, r"무조건", "'무조건' 단정"),
    Rule(9, r"비밀(?!번호)", "'비밀' 낚시(비밀번호는 제외)"),
    Rule(10, r"의사들이", "권위 인용('의사들이')"),
    Rule(11, r"[!?]{2,}", "느낌표·물음표 겹침"),
    Rule(12, r"모르면\s*손해|아직도\s*(?:모르|이렇게)|당신만\s*모르|역대급|레전드|난리|혁명", "과장 문구('모르면 손해'·'역대급' 등)"),
    Rule(13, r"최고의|최강|1\s*위|순위|랭킹|\b(?:best|top)\s*\d+\b", "순위·최고 표현('최고의'·'순위' 등)"),
    Rule(14, r"후기|리뷰|인터뷰", "후기·리뷰·인터뷰"),
)

AI_LEAK_PATTERNS = tuple(rule.pattern for rule in AI_LEAK_RULES)
TITLE_BAN_PATTERNS = tuple(rule.pattern for rule in TITLE_BAN_RULES)
_LEAK_RX = tuple(re.compile(rule.pattern, re.IGNORECASE) for rule in AI_LEAK_RULES)
_TITLE_RX = tuple(re.compile(rule.pattern, re.IGNORECASE) for rule in TITLE_BAN_RULES)

TABLE_LEAK = "leak"
TABLE_TITLE = "title"
TABLE_FORBIDDEN = "forbidden"
MAX_HITS = 500                       # 표 하나가 한 번에 돌려주는 걸림의 최대 수(줄마다·표 줄마다 하나씩 — 입력 상한 안에서도 결과가 끝없이 커지지 않게)
MAX_FORBIDDEN_PHRASES = 200          # 받아들이는 금지 표현의 최대 수(프로필은 100개까지 받는다 — 그 두 배)
MAX_FORBIDDEN_PHRASE_CHARS = 60      # 받아들이는 금지 표현 하나의 최대 길이 — 고른 모양(정규화 뒤)의 글자 수로 센다. 프로필의 `MAX_PHRASE`(원문 글자 수)와 같은 숫자다(시험이 견준다). 원문이 60자 안이어도 `…`·`㈜`·`ﬁ`·`㎏` 처럼 NFKC 로 둘 이상의 글자가 되는 글자가 들어 정규화 뒤 60자를 넘으면 버린다(원문 60자에 `…` 하나만 있어도 62자, 원문 58자까지는 하나 들어도 60자라 쓰인다. `ﬁ`·`㎏` 은 원문 60자에 하나만 있어도 61자라 버려지고 59자까지는 쓰인다). 긴 표현 200개를 한 줄에 걸면 수 초에서 십수 초가 걸려서 둔다

# 클라우드 `pipeline/gates.py` 의 `_PUNCT_FOLD` 와 같다 — 굽은 따옴표·특수 하이픈을 곧은 것으로
_PUNCT_FOLD = str.maketrans({"‘": "'", "’": "'", "ʼ": "'", "＇": "'", "“": '"', "”": '"', "‐": "-", "‑": "-", "–": "-"})


def normalize_for_rules(text):
    """표를 걸기 전에 글을 고른 모양 — 클라우드 `pipeline/gates.py` 의 `_normalized` 와 같다: NFKC(전각 영문·합자·풀어 쓴 자모를 보통 글자로)·보이지 않는 서식 문자(범주 Cf) 제거·굽은 따옴표와 특수 하이픈 접기.
    글이 아니면 빈 글이다. ASCII 글은 이 셋 중 어느 것에도 걸리지 않아 그대로 돌려준다."""
    if not isinstance(text, str):
        return ""
    if text.isascii():
        return text
    text = unicodedata.normalize("NFKC", text)
    return "".join(char for char in text if unicodedata.category(char) != "Cf").translate(_PUNCT_FOLD)


class RuleHit(NamedTuple):
    table: str             # `TABLE_LEAK`·`TABLE_TITLE`·`TABLE_FORBIDDEN`
    rule: int              # 그 표 안 번호(1부터) — 금지 표현은 `accepted_phrases` 안의 차례
    line: int              # 걸린 줄 번호(1부터)
    start: int             # 원문에서 그 줄이 시작하는 글자 번호(0부터)
    end: int               # 그 줄이 끝나는 글자 번호(줄바꿈은 뺀다, 끝은 포함하지 않는다)


class TextView:
    """글 하나를 '원문 줄'과 '규칙을 거는 모양'으로 함께 들고 있는다 — 맞춤은 고른 모양에서, 위치는 원문 줄 구간으로 알린다. 찾기 함수들은 글(str) 대신 이것을 받아 같은 글을 되풀이해 고르지 않는다."""

    def __init__(self, text):
        if not isinstance(text, str):
            raise TypeError("글(str)이어야 한다")
        self.text = text
        lines = text.split("\n")
        self.lines = tuple(lines)
        self.norm_lines = tuple(normalize_for_rules(line) for line in lines)
        self.norm = "\n".join(self.norm_lines)
        starts, ends, position = [], [], 0
        for line in lines:
            starts.append(position)
            ends.append(position + len(line))
            position += len(line) + 1
        self.starts, self.ends = tuple(starts), tuple(ends)
        norm_starts, position = [], 0
        for line in self.norm_lines:
            norm_starts.append(position)
            position += len(line) + 1
        self._norm_starts = tuple(norm_starts)

    def norm_line_of(self, position):
        """고른 모양 글의 글자 번호 → 줄 번호(0부터)."""
        return max(bisect.bisect_right(self._norm_starts, position) - 1, 0)

    def line_of(self, offset):
        """원문의 글자 번호 → 줄 번호(0부터)."""
        return min(max(bisect.bisect_right(self.starts, offset) - 1, 0), len(self.lines) - 1)

    def span_of_line(self, index):
        return self.starts[index], self.ends[index]

    def content_lines(self):
        """내용이 있는(보이지 않는 글자만이 아닌) 첫 줄과 마지막 줄의 번호(0부터) — 없으면 (-1, -1)."""
        filled = [index for index, line in enumerate(self.norm_lines) if line.strip()]
        return (filled[0], filled[-1]) if filled else (-1, -1)


def _as_view(text):
    return text if isinstance(text, TextView) else TextView(text)


_LINE_BREAK = re.compile(r"[\r\n]")


def _first_visible(match):
    """맞은 글에서 처음 나오는 공백 아닌 글자의 자리 — `^\\s*` 로 앞 빈 줄까지 삼킨 맞춤도 '내용이 있는 줄'로 되짚는다."""
    found = match.group()
    return match.start() + len(found) - len(found.lstrip())


def _spans_lines(match):
    """맞춤이 둘 이상의 줄에 걸쳤는가 — 맞은 글에서 **앞쪽** 공백(`^\\s*` 가 삼킨 앞 빈 줄)을 뺀 글에 줄바꿈(`\\n`·`\\r`)이 들어 있으면 그렇다.
    규칙 16 의 끝 `\\s` 가 줄바꿈을 삼키므로 `#` 만 있는 줄(`#⏎오늘의 습도`)은 여러 줄로 본다 — 반려 쪽으로 안전하다."""
    return bool(_LINE_BREAK.search(match.group().lstrip()))


def _whole_hits(view, table, rules, compiled, spanning=None):
    hits, seen = [], set()
    for rule, regex in zip(rules, compiled):
        for match in regex.finditer(view.norm):
            line = view.norm_line_of(_first_visible(match))
            if spanning is not None and _spans_lines(match):
                spanning.add((rule.number, line + 1))                      # 같은 줄의 한 줄짜리 맞춤에 가려지는 걸림(아래 중복 거르기)도 센다
            if (rule.number, line) in seen:
                continue
            seen.add((rule.number, line))
            hits.append(RuleHit(table, rule.number, line + 1, *view.span_of_line(line)))
            if len(hits) >= MAX_HITS:
                return hits
    return hits


def _line_hits(view, table, rules, compiled):
    hits = []
    for line, text in enumerate(view.norm_lines):
        if not text:
            continue
        for rule, regex in zip(rules, compiled):
            if regex.search(text):
                hits.append(RuleHit(table, rule.number, line + 1, *view.span_of_line(line)))
                if len(hits) >= MAX_HITS:
                    return hits
    return hits


def _sorted(hits):
    return tuple(sorted(hits, key=lambda hit: (hit.line, hit.table, hit.rule)))


def leak_hits(text):
    """글(또는 `TextView`) 속 AI 흘림 — `AI_LEAK_RULES` 16줄을 글 전체에 건다(줄 머리 규칙 `(?m)^` 이 있어 글 전체). 한 줄에 같은 규칙이 여러 번 맞아도 하나다. 위치 순 `RuleHit` 튜플 — 없으면 빈 튜플."""
    view = _as_view(text)
    return _sorted(_whole_hits(view, TABLE_LEAK, AI_LEAK_RULES, _LEAK_RX))


def leak_scan(text):
    """`leak_hits` 와 같은 걸림에 **맞춤이 둘 이상의 줄에 걸친 걸림**을 더해 알려 준다 — `(hits, spanning)`. `hits` 는 `leak_hits` 가 돌려주는 것과 같은 튜플이고, `spanning` 은 `(표 안 번호, 줄 번호)` 의 `frozenset` 이다
    (`RuleHit.rule`·`RuleHit.line` 과 같은 번호 — 그 줄에서 시작한 같은 규칙의 맞춤 가운데 하나라도 여러 줄에 걸치면 그 짝이 들어 있다. 같은 줄의 한 줄짜리 맞춤에 가려져 걸림 목록에는 안 나온 것도 센다).
    맞춤이 여러 줄에 걸친 흘림(`저는⏎AI 입니다.`)은 한 줄만 지워서는 조각이 남으므로 `service/reply_gate` 가 `EDGE_BODY`(반려)로 알린다. 찾기 함수라 가드가 없다(맨 위 설명) — `leak_hits` 와 같다."""
    view = _as_view(text)
    spanning = set()
    hits = _whole_hits(view, TABLE_LEAK, AI_LEAK_RULES, _LEAK_RX, spanning)
    return _sorted(hits), frozenset(spanning)


def accepted_phrases(phrases):
    """사용자 금지 표현 가운데 거는 것 — 고른 모양(`normalize_for_rules`)으로 만들고 앞뒤 공백을 떼며, 빈 것·줄바꿈이 든 것·`MAX_FORBIDDEN_PHRASE_CHARS` 자를 넘는 것·대소문자만 다른 되풀이·글이 아닌 것은 버린다.
    최대 `MAX_FORBIDDEN_PHRASES` 개. 길이는 고른 모양(정규화 뒤)의 글자 수로 센다 — 원문이 60자 안이어도 `…`·`㈜`·`ﬁ`·`㎏` 처럼 NFKC 로 둘 이상의 글자가 되는 글자가 들어 정규화 뒤 60자를 넘으면 프로필이 받은 표현이어도 여기서 버려진다(원문 60자에 `…` 하나만 있어도 62자, 원문 58자까지는 하나 들어도 60자라 쓰인다. `ﬁ`·`㎏` 은 원문 60자에 하나만 있어도 61자라 버려지고 59자까지는 쓰인다).
    버린 표현은 아무 신호 없이 사라진다 — 몇 개가 안 쓰였는지는 프로필의 금지 표현 목록 길이와 이 함수가 돌려준 튜플의 길이를 견주면 알 수 있다(왜 버렸는지까지는 알려 주지 않는다).
    한 낱말을 글 하나로 잘못 넘기면(`str`) 글자 하나하나가 금지 표현이 되므로 하나짜리 목록으로 본다."""
    if isinstance(phrases, str):
        phrases = (phrases,)
    seen, kept = set(), []
    for phrase in phrases or ():
        if not isinstance(phrase, str):
            continue
        key = normalize_for_rules(phrase).strip()
        folded = key.casefold()
        if not key or "\n" in key or len(key) > MAX_FORBIDDEN_PHRASE_CHARS or folded in seen:
            continue
        seen.add(folded)
        kept.append(key)
        if len(kept) >= MAX_FORBIDDEN_PHRASES:
            break
    return tuple(kept)


def forbidden_hits(text, phrases):
    """글(또는 `TextView`) 속 사용자 금지 표현(프로필의 `forbidden_phrases` — 제목·본문 어디든) — 줄마다 대소문자 가리지 않고 낱말 그대로(정규식 글자는 낱말로 취급)를 찾는다.
    `RuleHit.rule` 은 `accepted_phrases(phrases)` 안의 차례(1부터)다."""
    kept = accepted_phrases(phrases)
    if not kept:
        return ()
    view = _as_view(text)
    rules = tuple(Rule(number, re.escape(phrase), "금지 표현") for number, phrase in enumerate(kept, 1))
    return _sorted(_line_hits(view, TABLE_FORBIDDEN, rules, tuple(re.compile(rule.pattern, re.IGNORECASE) for rule in rules)))


def title_ban_hits(title, forbidden=()):
    """제목(또는 제목 후보를 한 줄씩 적은 글, `TextView`) 속 금칙 — `TITLE_BAN_RULES` 14줄과 사용자 금지 표현(`forbidden`)을 **합쳐** 줄마다 건다. 위치 순 `RuleHit` 튜플.
    클라우드는 이 표를 제목에만 건다(본문에는 걸지 않는다) — 본문의 금지 표현은 `forbidden_hits` 만 쓴다."""
    view = _as_view(title)
    return _sorted(_line_hits(view, TABLE_TITLE, TITLE_BAN_RULES, _TITLE_RX) + list(forbidden_hits(view, forbidden)))


# ---- ③ 구조 규칙 --------------------------------------------------------------------------------------------------------------
STRUCT_HEADINGS_FEW = "headings_few"
STRUCT_HEADINGS_MANY = "headings_many"
STRUCT_LIST_MISSING = "list_missing"
STRUCT_PARAGRAPH_LONG = "paragraph_long"
STRUCT_KINDS = (STRUCT_HEADINGS_FEW, STRUCT_HEADINGS_MANY, STRUCT_LIST_MISSING, STRUCT_PARAGRAPH_LONG)
STRUCT_LABELS = {
    STRUCT_HEADINGS_FEW: "소제목이 기준보다 적어요", STRUCT_HEADINGS_MANY: "소제목이 기준보다 많아요", STRUCT_LIST_MISSING: "목록이 필요한데 없어요", STRUCT_PARAGRAPH_LONG: "문단이 기준보다 길어요",
}
_DEFAULTS = {field.name: field.default for field in dataclasses.fields(NaverProfile) if field.default is not dataclasses.MISSING}


def profile_value(profile, name):
    """프로필(없으면 `NaverProfile` 의 기본값)에서 값 하나를 읽는다 — 소제목 수(`subheading_min`·`subheading_max`)·문단 길이(`paragraph_max_chars`)·글 길이(`max_chars`)·제목 길이(`max_title_chars`) 같은 기준 숫자를
    이 모듈에 복제하지 않으려고. 프로필 객체는 이름이 같은 속성만 있으면 된다. 모르는 이름은 KeyError 다."""
    value = getattr(profile, name, None) if profile is not None else None
    return _DEFAULTS[name] if value is None else value


class StructureProblem(NamedTuple):
    kind: str              # `STRUCT_KINDS` 중 하나
    index: int             # 문단이면 그 문단의 순번(0부터), 글 전체 문제면 -1
    actual: int            # 실제 값(소제목 수·문단 글자 수; 목록은 0)
    limit: int             # 프로필에서 읽은 기준(목록은 1)


def _count(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} 는 0 이상의 정수여야 한다")
    return value


def structure_problems(heading_count, paragraph_lengths, has_list, profile=None, *, require_list=None):
    """글(또는 글 조각) 하나의 구조 문제 — 소제목 수가 프로필의 `subheading_min`~`subheading_max` 밖인가·목록이 꼭 있어야 하는데 없는가·문단이 `paragraph_max_chars` 보다 긴가. 기준은 프로필(없으면 `NaverProfile` 기본값)에서 읽는다.

    `heading_count`·`has_list` 는 모르거나 따지지 않으면 None(그 규칙은 건너뛴다 — 글 조각은 소제목 수·목록을 따질 수 없다). `paragraph_lengths` 는 문단마다의 글자 수(공백 포함)다.
    `require_list` 가 None 이면 프로필의 `require_list` 속성을 읽고 그것도 없으면 꺼 둔다(앱의 `NaverProfile` 에는 이 칸이 아직 없다 — 클라우드 프로필의 `structure.require_list` 에 해당한다).
    `StructureProblem` 튜플(소제목·목록·문단 순) — 없으면 빈 튜플. 글자·숫자가 아닌 입력은 ValueError."""
    found = []
    if heading_count is not None:
        count = _count(heading_count, "소제목 수")
        low, high = profile_value(profile, "subheading_min"), profile_value(profile, "subheading_max")
        if count < low:
            found.append(StructureProblem(STRUCT_HEADINGS_FEW, -1, count, low))
        elif count > high:
            found.append(StructureProblem(STRUCT_HEADINGS_MANY, -1, count, high))
    needed = getattr(profile, "require_list", False) if require_list is None else require_list
    if needed and has_list is not None and not has_list:
        found.append(StructureProblem(STRUCT_LIST_MISSING, -1, 0, 1))
    limit = profile_value(profile, "paragraph_max_chars")
    for index, length in enumerate(paragraph_lengths or ()):
        if _count(length, "문단 글자 수") > limit:
            found.append(StructureProblem(STRUCT_PARAGRAPH_LONG, index, length, limit))
    return tuple(found)


# ---- 큰 입력 가드 -------------------------------------------------------------------------------------------------------------
KIND_BODY = "body"                   # 소제목·문단·목록 조각(본문에 들어갈 글)
KIND_TITLE = "title"                 # 제목 후보(한 줄이 후보 하나)
KINDS = (KIND_BODY, KIND_TITLE)
REPLY_OVERSIZE_FACTOR = 3            # 읽을 수 있는 답의 길이 = 목표 분량의 이 배수(AI 는 목표를 넘겨 쓰는 일이 흔하니 3배까지는 읽는다 — 클라우드 `OVERSIZE_FACTOR` 는 2)
REPLY_LIMIT_MIN = 1_000              # 목표가 작아도 이 길이까지는 읽는다(한 문단 보완·제목 후보 몇 개가 상한 때문에 막히지 않게)
REPLY_LIMIT_MAX = 12_000             # 아무리 큰 목표여도 이 길이를 넘는 답은 읽지 않는다(`check.garbage.MAX_SCAN_CHARS`·`security.shape.MAX_SCAN_CHARS` 보다 작다 — 시험이 견준다)
MAX_WHITESPACE_RUN = 200             # 공백·줄바꿈이 이만큼보다 길게 이어진 답은 읽지 않는다
_WHITESPACE_RUN = re.compile(r"\s{%d,}" % (MAX_WHITESPACE_RUN + 1))


def reply_limit(kind=KIND_BODY, target_chars=None, profile=None):
    """읽을 수 있는 답의 가장 긴 글자 수(공백·줄바꿈 포함) — 이보다 긴 답은 읽지 않고 '너무 길어요' 로 막는다. 목표 분량(`target_chars`; 없으면 본문은 프로필의 글 길이 상한 `max_chars`,
    제목은 `max_title_chars`)의 `REPLY_OVERSIZE_FACTOR` 배이고 `REPLY_LIMIT_MIN` 아래로 내려가지도 `REPLY_LIMIT_MAX` 위로 올라가지도 않는다. `kind` 가 모르는 값이거나 `target_chars` 가 1 이상의 정수가 아니면 ValueError."""
    if kind not in KINDS:
        raise ValueError("kind 는 KIND_BODY 나 KIND_TITLE 이어야 한다")
    if target_chars is None:
        target = profile_value(profile, "max_chars" if kind == KIND_BODY else "max_title_chars")
    elif isinstance(target_chars, bool) or not isinstance(target_chars, int) or target_chars < 1:
        raise ValueError("target_chars 는 1 이상의 정수여야 한다")
    else:
        target = target_chars
    return min(REPLY_LIMIT_MAX, max(REPLY_LIMIT_MIN, REPLY_OVERSIZE_FACTOR * target))


def has_long_whitespace_run(text):
    """공백·줄바꿈이 `MAX_WHITESPACE_RUN` 자를 넘게 이어졌는가 — 고른 모양(`normalize_for_rules`)의 글을 넘긴다(보이지 않는 서식 문자를 사이에 끼워 끊어 놓은 것도 이어진 것으로 보려고)."""
    return bool(_WHITESPACE_RUN.search(text))


# ---- 'AI 결과 검사'의 판정·이유 코드·자료형 ----------------------------------------------------------------------------------------
VERDICT_PASS = "pass"                # 통과
VERDICT_BLOCK = "block"              # 막힘 — 글에 넣을 수 없다
VERDICT_REVIEW = "review"            # 확인 권장 — 막지 않지만 사람이 한 번 더 본다
VERDICTS = (VERDICT_PASS, VERDICT_BLOCK, VERDICT_REVIEW)
VERDICT_LABELS = {VERDICT_PASS: "통과", VERDICT_BLOCK: "막힘", VERDICT_REVIEW: "확인 권장"}

# 이유 코드 — 한 코드는 늘 같은 등급이다(`CODE_LEVELS`). 세부(`ReplyFinding.detail`)는 표 줄 이름·분류 이름이다.
CODE_NOT_TEXT = "NOT_TEXT"
CODE_EMPTY = "EMPTY"
CODE_TOO_LONG = "TOO_LONG"
CODE_WHITESPACE = "WHITESPACE_RUN"
CODE_SECRET = "SECRET_SHAPE"
CODE_LOCAL_PATH = "LOCAL_PATH"
CODE_PERSONAL_NUMBER = "PERSONAL_NUMBER"
CODE_AI_LEAK = "AI_LEAK"
CODE_TITLE_BAN = "TITLE_BAN"
CODE_FORBIDDEN = "FORBIDDEN_PHRASE"
CODE_EXPERIENCE = "EXPERIENCE_CLAIM"
CODE_BROKEN_SHAPE = "BROKEN_SHAPE"
CODE_UNGROUNDED_NUMBER = "UNGROUNDED_NUMBER"
CODE_FACT_CHECK = "FACT_CHECK"
CODE_REPEAT = "REPEAT"
CODE_STRUCTURE = "STRUCTURE"
CODE_TITLE_LENGTH = "TITLE_LENGTH"
BLOCK_CODES = (CODE_NOT_TEXT, CODE_EMPTY, CODE_TOO_LONG, CODE_WHITESPACE, CODE_SECRET, CODE_LOCAL_PATH, CODE_PERSONAL_NUMBER, CODE_AI_LEAK, CODE_TITLE_BAN, CODE_FORBIDDEN, CODE_EXPERIENCE,
               CODE_BROKEN_SHAPE, CODE_UNGROUNDED_NUMBER)
REVIEW_CODES = (CODE_FACT_CHECK, CODE_REPEAT, CODE_STRUCTURE, CODE_TITLE_LENGTH)
CODE_LEVELS = {**{code: VERDICT_BLOCK for code in BLOCK_CODES}, **{code: VERDICT_REVIEW for code in REVIEW_CODES}}
CODE_LABELS = {
    CODE_NOT_TEXT: "글이 아니에요", CODE_EMPTY: "내용이 없어요", CODE_TOO_LONG: "너무 길어요", CODE_WHITESPACE: "공백이 너무 길게 이어져요", CODE_SECRET: "키·비밀번호 같은 비밀 모양이 있어요",
    CODE_LOCAL_PATH: "이 PC 의 폴더 경로가 있어요", CODE_PERSONAL_NUMBER: "주민등록번호·카드 번호 같은 숫자가 있어요", CODE_AI_LEAK: "AI 말투·서문·표시 같은 잔여물이 있어요",
    CODE_TITLE_BAN: "제목에 쓰지 않는 표현이 있어요", CODE_FORBIDDEN: "블로그에서 금지한 표현이 있어요", CODE_EXPERIENCE: "직접 겪은 것처럼 쓴 말이 있어요", CODE_BROKEN_SHAPE: "글 모양이 깨져 있어요",
    CODE_UNGROUNDED_NUMBER: "요청에 없던 숫자가 있어요", CODE_FACT_CHECK: "사실 확인이 필요한 말이 있어요", CODE_REPEAT: "같은 말이 되풀이돼요", CODE_STRUCTURE: "구조를 확인해 보세요",
    CODE_TITLE_LENGTH: "제목이 기준보다 길어요",
}
CODE_SHORT = {
    CODE_NOT_TEXT: "글 아님", CODE_EMPTY: "빈 답", CODE_TOO_LONG: "너무 김", CODE_WHITESPACE: "공백", CODE_SECRET: "비밀 모양", CODE_LOCAL_PATH: "폴더 경로", CODE_PERSONAL_NUMBER: "번호 모양",
    CODE_AI_LEAK: "AI 말투", CODE_TITLE_BAN: "제목 금칙", CODE_FORBIDDEN: "금지 표현", CODE_EXPERIENCE: "겪은 듯한 말", CODE_BROKEN_SHAPE: "글 모양", CODE_UNGROUNDED_NUMBER: "근거 없는 숫자",
    CODE_FACT_CHECK: "사실 확인", CODE_REPEAT: "되풀이", CODE_STRUCTURE: "구조", CODE_TITLE_LENGTH: "제목 길이",
}
SHAPE_LABELS = {
    "broken": "깨진 글자", "invisible": "보이지 않는 글자", "control": "제어 문자", "entity": "HTML 표시(&nbsp; 같은 것)", "fence": "코드 블록 표시", "placeholder": "자리표시({{ }} 같은 것)",
    "dup_word": "같은 낱말이 되풀이돼요", "dup_sentence": "같은 문장이 되풀이돼요",
}
FACT_SHORT = {"price": "가격", "date": "날짜", "time": "시각", "stat": "통계"}                 # 확인 권장 '(날짜)' 처럼 보일 짧은 이름 — `check.claims.REVIEWS` 와 같은 네 분류
EDGE_HEAD = "head"                   # AI 흘림이 내용이 있는 첫 줄 한 줄 안에 있다(맞춤 전체가 그 줄 안) — 맨 앞 서문일 수 있어 그 줄을 지우고 다시 검사할 수 있다
EDGE_TAIL = "tail"                   # 내용이 있는 마지막 줄 한 줄 안에 있다 — 맨 끝 인사일 수 있다
EDGE_BODY = "body"                   # 그 밖(본문 속 흘림·한 줄뿐인 답·맞춤이 여러 줄에 걸친 흘림) — 지우지 말고 반려한다
MAX_FINDINGS = 100                   # 한 판정이 담는 걸림의 최대 수(넘으면 `truncated`) — 판정은 자르기 전에 정한다


@dataclasses.dataclass(frozen=True)
class ReplyFinding:
    """걸림 한 건 — 이유 코드·세부·쉬운 한국어 이름·위치뿐이다(걸린 글은 담지 않는다 — 원문을 `start`~`end` 로 잘라 보인다)."""
    code: str              # `CODE_*`
    level: str             # `VERDICT_BLOCK` 이나 `VERDICT_REVIEW`(코드마다 정해져 있다)
    detail: str            # 세부 — 'leak-05'(AI 흘림 표 5번)·'title-14'·'forbidden-2'·'experience_use'(주장 분류)·'fence'(모양 깨짐 종류)·'price'·'paragraph_long' …
    label: str             # 이 걸림의 쉬운 한국어 이름
    short: str             # 아주 짧은 이름('날짜'·'AI 말투') — '확인 권장 1(날짜)' 처럼 보일 때
    start: int             # 걸린 곳을 포함하는 원문 구간의 시작 글자 번호(0부터) — 줄·문장·정확한 구간 가운데 알 수 있는 것
    end: int               # 끝(포함하지 않는다)
    line: int              # `start` 가 있는 원문 줄 번호(1부터)
    edge: str = ""         # AI 흘림에서만: `EDGE_*`

    def __post_init__(self):
        if self.code not in CODE_LEVELS or self.level != CODE_LEVELS[self.code]:
            raise ValueError("이유 코드와 등급이 맞지 않는다")
        if not (isinstance(self.start, int) and isinstance(self.end, int) and isinstance(self.line, int) and 0 <= self.start <= self.end and self.line >= 1):
            raise ValueError("위치는 0 <= start <= end, line >= 1 이어야 한다")
        if self.edge not in ("", EDGE_HEAD, EDGE_TAIL, EDGE_BODY):
            raise ValueError("edge 가 올바르지 않다")


def make_finding(code, detail, label, start, end, line, *, short="", edge=""):
    """`ReplyFinding` 을 만든다 — 등급은 코드에서 정하고(`CODE_LEVELS`) 짧은 이름이 없으면 코드의 짧은 이름을 쓴다."""
    return ReplyFinding(code, CODE_LEVELS[code], detail, label, short or CODE_SHORT[code], start, end, line, edge)


@dataclasses.dataclass(frozen=True)
class ReplyVerdict:
    """AI 가 준 답 하나의 판정 — `verdict`(통과·막힘·확인 권장)와 걸림 목록(막힘 먼저, 위치 순, 최대 `MAX_FINDINGS` 건)."""
    verdict: str           # `VERDICT_*` — 막힘이 하나라도 있으면 막힘, 막힘 없이 확인 권장이 있으면 확인 권장, 아무것도 없으면 통과
    findings: tuple        # `ReplyFinding` 들
    chars: int             # 받은 답의 글자 수
    limit: int             # 그 답에 적용한 읽을 수 있는 길이 상한(`reply_limit`)
    truncated: bool = False    # 걸림이 `MAX_FINDINGS` 를 넘어 일부만 담았다(판정은 전부 보고 정했다)

    @property
    def label(self):
        return VERDICT_LABELS[self.verdict]

    @property
    def passed(self):
        return self.verdict == VERDICT_PASS

    @property
    def blocked(self):
        return self.verdict == VERDICT_BLOCK

    @property
    def needs_review(self):
        return self.verdict == VERDICT_REVIEW

    def codes(self, level=None):
        """걸린 이유 코드(겹치지 않게, 나온 차례대로) — `level` 을 주면 그 등급만."""
        return tuple(dict.fromkeys(item.code for item in self.findings if level is None or item.level == level))

    def of_level(self, level):
        return tuple(item for item in self.findings if item.level == level)

    def to_dict(self):
        """글자·숫자·목록·사전뿐인 모양(기록·시험용) — 걸린 글은 없다."""
        return {"verdict": self.verdict, "chars": self.chars, "limit": self.limit, "truncated": self.truncated,
                "findings": [dataclasses.asdict(item) for item in self.findings]}


def _order(finding):
    return (0 if finding.level == VERDICT_BLOCK else 1, finding.start, finding.end, finding.code, finding.detail)


def make_verdict(findings, chars, limit):
    """걸림 목록으로 판정을 만든다 — 같은 걸림은 하나로 합치고 막힘 먼저·위치 순으로 줄세우며, 판정은 자르기 전 전체로 정한다."""
    ordered = sorted(dict.fromkeys(findings), key=_order)
    if any(item.level == VERDICT_BLOCK for item in ordered):
        verdict = VERDICT_BLOCK
    else:
        verdict = VERDICT_REVIEW if ordered else VERDICT_PASS
    return ReplyVerdict(verdict, tuple(ordered[:MAX_FINDINGS]), chars, limit, len(ordered) > MAX_FINDINGS)


# ---- 근거 있는 숫자(선택 관문) ---------------------------------------------------------------------------------------------------
_NUMBER = re.compile(r"[0-9０-９][0-9０-９,]*(?:\.[0-9０-９]+)?")
_LIST_MARK = re.compile(r"[ \t]*\Z")


def number_key(token):
    """숫자 낱말 하나의 열쇠 — 전각 숫자는 보통 숫자로, 천 단위 쉼표는 지우고, 정수 부분의 앞 0 은 뗀다('1,000'→'1000'·'03'→'3'·'３.５'→'3.5')."""
    folded = unicodedata.normalize("NFKC", token).replace(",", "")
    whole, dot, fraction = folded.partition(".")
    return (whole.lstrip("0") or "0") + (dot + fraction if fraction else "")        # `int()` 를 쓰지 않는다 — 수천 자리 숫자를 파이썬이 거절(ValueError)하므로


def numbers_in(text, *, skip_list_marks=True):
    """글 속 숫자 낱말의 `(열쇠, 시작, 끝)` 목록(원문 자리) — `skip_list_marks` 이면 줄 머리의 '1.'·'2)' 같은 목록 번호는 건너뛴다."""
    found = []
    for match in _NUMBER.finditer(text):
        start, end = match.span()
        if skip_list_marks and end - start <= 2 and text[end:end + 1] in (".", ")") and text[end + 1:end + 2] in (" ", "\t") and _LIST_MARK.match(text[text.rfind("\n", 0, start) + 1:start]):
            continue
        found.append((number_key(match.group()), start, end))
    return found


def number_keys(text):
    """글 속 숫자들의 열쇠 집합 — 요청서 재료의 글에 넣어 '근거가 되는 숫자'를 만들 때 쓴다(`check_ai_reply(grounded_numbers=…)`)."""
    return frozenset(key for key, _, _ in numbers_in(text, skip_list_marks=False))


__all__ = [
    "AI_LEAK_PATTERNS", "AI_LEAK_RULES", "BLOCK_CODES", "CLOUD_SOURCE_COMMIT", "CLOUD_SOURCE_FILE", "CODE_AI_LEAK", "CODE_BROKEN_SHAPE", "CODE_EMPTY", "CODE_EXPERIENCE", "CODE_FACT_CHECK", "CODE_FORBIDDEN",
    "CODE_LABELS", "CODE_LEVELS", "CODE_LOCAL_PATH", "CODE_NOT_TEXT", "CODE_PERSONAL_NUMBER", "CODE_REPEAT", "CODE_SECRET", "CODE_SHORT", "CODE_STRUCTURE", "CODE_TITLE_BAN", "CODE_TITLE_LENGTH",
    "CODE_TOO_LONG", "CODE_UNGROUNDED_NUMBER", "CODE_WHITESPACE", "EDGE_BODY", "EDGE_HEAD", "EDGE_TAIL", "FACT_SHORT", "KINDS", "KIND_BODY", "KIND_TITLE", "MAX_FINDINGS", "MAX_FORBIDDEN_PHRASES", "MAX_FORBIDDEN_PHRASE_CHARS", "MAX_HITS",
    "MAX_WHITESPACE_RUN", "REPLY_LIMIT_MAX", "REPLY_LIMIT_MIN", "REPLY_OVERSIZE_FACTOR", "REVIEW_CODES", "ReplyFinding", "ReplyVerdict", "Rule", "RuleHit", "SHAPE_LABELS", "STRUCT_HEADINGS_FEW",
    "STRUCT_HEADINGS_MANY", "STRUCT_KINDS", "STRUCT_LABELS", "STRUCT_LIST_MISSING", "STRUCT_PARAGRAPH_LONG", "StructureProblem", "TABLE_FORBIDDEN", "TABLE_LEAK", "TABLE_TITLE", "TITLE_BAN_PATTERNS",
    "TITLE_BAN_RULES", "TextView", "VERDICTS", "VERDICT_BLOCK", "VERDICT_LABELS", "VERDICT_PASS", "VERDICT_REVIEW", "accepted_phrases", "forbidden_hits", "has_long_whitespace_run", "leak_hits", "leak_scan",
    "make_finding", "make_verdict", "normalize_for_rules", "number_key", "number_keys", "numbers_in", "profile_value", "reply_limit", "structure_problems", "title_ban_hits",
]
