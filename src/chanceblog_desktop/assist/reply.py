"""붙인 답 읽기 — 사용자가 자기 AI 에서 받아 붙여 넣은 답을 `[[보완 N]]`…`[[끝 N]]` 표지로 읽어 **제안 목록**으로 바꾸고, 제안마다 AI 답 관문(`service/reply_gate.check_ai_reply`)을 거친다(결정 D-1105 4·8절, 구현 갈래 AI-1b).

순수 계산이다 — 접속·파일·시계·무작위·로그가 없고 가져오는 것만으로는 아무 일도 일어나지 않는다. 답의 원문은 `repr`·예외·로그 어디에도 남기지 않는다(종류·횟수·위치만).
AI-1c(화면)가 그대로 쓰는 계약이다 — 계약표는 보고서에 있다. 큰 입력에서도 선형 시간이다(답 전체는 `MAX_ANSWER_CHARS`, 제안 하나는 관문의 길이 상한이 막는다).

읽는 방식(표지가 없거나 틀리면 **기본값으로 채우지 않고 '못 읽음' 으로 닫는다** — 클라우드 `parse_labeled_post` 와 같은 원칙):
  · 표지 사이 글만 제안이다. 표지 밖 줄(인사·설명)은 읽지 않고 `Cleaned.outside_lines` 로 센다.
  · 번호가 요청서의 항목 번호에 없으면 쓰지 않고 알린다(`unexpected_number`). 같은 번호가 글이 있는 덩어리로 둘 이상이면 어느 것인지 모르니 **어느 것도 쓰지 않는다**(`duplicate_number`).
    요청서의 번호인데 답에 없으면 `missing_numbers`. 읽은 것만 쓰는 부분 읽기가 기본이다 — 쓸 수 있는 제안이 하나도 없으면 '못 읽음'(`unreadable`).
  · 끝 표지가 없거나 번호가 다른 덩어리는 읽어서 보여 주되 **선택할 수 없다**(`truncated`). 짝 없는 끝 표지·번호가 다른 끝 표지는 알리고 무시한다.
  · 요청서 '형식' 의 자리표시 줄(`소제목: (소제목 이름)` 같은 것)만 되풀이한 덩어리는 예시를 되풀이한 것이라 읽지 않는다(`echo`).
  · 정리: 코드 펜스 줄·굵은 표시(`**`)·제목 기호(`#`)·빈 라벨 줄을 걷어 내고 걷은 종류와 개수만 `Cleaned` 로 알린다.
  · 덩어리 앞뒤의 인사는 **한 번 걷고 한 번 다시 검사한다**: 관문이 AI 흘림을 맨 앞·맨 끝 줄 하나 안에 통째로 든 것(`edge` 가 head·tail)으로만 알렸고 그 줄이 라벨 없는 줄이며 그 줄만으로도 걸리면(맨 앞 한 줄·맨 끝 한 줄까지)
    그 줄만 지운 글로 관문을 다시 불러 AI 흘림도 막힘도 없을 때에만 걷은 글을 쓴다. 본문 속·여러 줄에 걸친 흘림·겹쳐 쌓인 인사이거나 걷은 뒤에도 막히면 걷지 않은 글과 처음 판정 그대로 둔다(막힘 = 반려).
  · 제안마다 종류에 맞는 모양을 지켜야 한다(분량·사용자 부탁은 소제목 이름 또는 `소제목: (없음)` 아래 문단, 도입부·시기는 맨 앞 문단, 구조는 새 소제목과 문단, 제목 후보는 한 줄씩). 어긋나면 `ShapeIssue` 를 달고 선택할 수 없다.
  · 제안은 관문을 거친다 — 막힘이 있으면 선택할 수 없다. 확인 권장은 선택할 수 있고 사람이 본다(D-1107).
  · 관문은 AI-4 의 `check_ai_reply` 에 이 패키지가 셋을 더한다(D-1118 ⑫ — D-1116 ⑥ 이 'AI-1b 가 얹는다' 고 넘긴 것): 건강 효과(앱의 판정기 `topics.safety.check_text` 를 문장마다 따로 부른다, 새 낱말표 없음 — 단계가 중지면 막힘·'근거 확인 필요' 면 확인 권장)·
    요청서에 없던 인용(막힘 — 따옴표 안 글이 재료에 글자 그대로 없을 때, 공백을 뺀 10자 이상만)·요청서에 없던 기관·사람 이름 같은 말(확인 권장 — 접미사 고정 표, 막지 않는다).
    줄 바꿈으로 쪼갠 문장·인용은 라벨 없는 줄을 앞 줄에 이은 글로 한 번 더 본다. 셋 모두 걸린 글은 담지 않고 위치만 알린다.
  · 읽은 글은 해석하거나 렌더링하지 않고 글자 그대로 담는다 — 날 HTML 태그·`javascript:` 링크·마크다운 링크는 걷지도 표시하지도 않는다(관문이 신호를 주지 않는 것은 화면과 글에 넣는 길의 점검 몫, D-1118 ⑪).
"""
from __future__ import annotations

import bisect
import dataclasses
import re

from ..check.claims import split_sentences
from ..content import quality_rules as rules
from ..service.reply_gate import check_ai_reply
from ..topics import safety
from . import request as req

# ---- 한도 -------------------------------------------------------------------------------------------------------------------------------
MAX_ANSWER_CHARS = rules.REPLY_LIMIT_MAX * req.MAX_ITEMS     # 붙인 답 전체의 상한 — 항목마다 관문이 읽는 가장 긴 답의 합(72,000자). 넘으면 읽지 않는다(결정 D-1118)
MAX_NOTES = 60                                               # 알림 목록의 상한(표지를 잔뜩 넣은 답이 목록을 키우지 않게)

# ---- 읽기 결과의 상태(`Reading.status`) -------------------------------------------------------------------------------------------------
STATUS_OK = "ok"                    # 쓸 수 있는 제안이 하나 이상 있다(막힌 것도 포함 — 선택 가능 여부는 제안마다)
STATUS_EMPTY = "empty"              # 붙여 넣은 글이 비었다
STATUS_NOT_TEXT = "not_text"        # 글이 아니다
STATUS_TOO_LONG = "too_long"        # 너무 길어 읽지 않았다
STATUS_UNREADABLE = "unreadable"    # 표지가 없거나 틀려 읽을 수 있는 제안이 없다
STATUSES = (STATUS_OK, STATUS_EMPTY, STATUS_NOT_TEXT, STATUS_TOO_LONG, STATUS_UNREADABLE)

# ---- 알림 종류(`Note.kind`) -------------------------------------------------------------------------------------------------------------
NOTE_UNEXPECTED = "unexpected_number"       # 요청서에 없는 번호의 덩어리 — 쓰지 않았다
NOTE_DUPLICATE = "duplicate_number"         # 같은 번호의 덩어리가 글이 있는 채로 둘 이상 — 어느 것도 쓰지 않았다
NOTE_TRUNCATED = "truncated"                # 끝 표지가 없거나 번호가 달라 닫히지 않은 덩어리 — 보여 주되 선택할 수 없다
NOTE_STRAY_END = "stray_end"                # 짝 없는 끝 표지 — 무시했다
NOTE_MISMATCH_END = "mismatched_end"        # 덩어리를 닫지 못하는 번호가 다른 끝 표지 — 무시했다
NOTE_ECHO = "echo"                          # 요청서의 형식 예시를 되풀이한 덩어리 — 읽지 않았다
NOTE_EMPTY_BLOCK = "empty_block"            # 표지 사이에 글이 없는 덩어리 — 읽지 않았다
NOTE_KINDS = (NOTE_UNEXPECTED, NOTE_DUPLICATE, NOTE_TRUNCATED, NOTE_STRAY_END, NOTE_MISMATCH_END, NOTE_ECHO, NOTE_EMPTY_BLOCK)

# ---- 제안의 모양 문제(`ShapeIssue.kind`) — 하나라도 있으면 선택할 수 없다 ------------------------------------------------------------------
SHAPE_NO_CONTENT = "no_content"                     # 쓸 글이 없다(소제목만 있거나 줄이 하나도 없다)
SHAPE_HEADING_MISSING = "heading_missing"           # 소제목 줄 없이 글이 나왔는데 어디에 더할지 알 수 없다
SHAPE_FRONT_NOT_ALLOWED = "front_not_allowed"       # `소제목: (없음)` 인데 맨 앞에 더할 수 없는 보완
SHAPE_HEADING_UNKNOWN = "heading_unknown"           # 요청서가 이름을 댄 소제목이 아니다
SHAPE_HEADING_UNEXPECTED = "heading_unexpected"     # 소제목을 달 수 없는 보완(도입부·시기)에 소제목을 달았다
SHAPE_EXTRA_BLOCK = "extra_block"                   # 한 덩어리만 와야 하는 보완에 덩어리가 둘 이상
SHAPE_LIST_NOT_ALLOWED = "list_not_allowed"         # 목록을 쓸 수 없는 보완(도입부·시기)에 목록
SHAPE_LABEL_NOT_ALLOWED = "label_not_allowed"       # 제목 후보에 소제목·문단 라벨
SHAPE_KINDS = (SHAPE_NO_CONTENT, SHAPE_HEADING_MISSING, SHAPE_FRONT_NOT_ALLOWED, SHAPE_HEADING_UNKNOWN, SHAPE_HEADING_UNEXPECTED, SHAPE_EXTRA_BLOCK, SHAPE_LIST_NOT_ALLOWED, SHAPE_LABEL_NOT_ALLOWED)

PART_HEADING, PART_PARAGRAPH, PART_LIST, PART_TITLE = "heading", "paragraph", "list", "title"

PROPOSAL_LABELS = {                   # 제안 종류의 이름(비교 화면의 '보완 1 — …')
    req.IMP_LENGTH: "문단 더하기", req.IMP_INTRO: "도입부 새로 쓰기", req.IMP_STRUCTURE: "소제목 제안", req.IMP_TITLE: "제목 후보", req.IMP_TIMING: "시기 문단 더하기", req.IMP_FREE: "사용자 부탁",
}
CLEANED_LABELS = (                    # (`Cleaned` 필드, '정리한 것' 에 보일 이름)
    ("fences", "코드 블록 표시"), ("bold", "굵은 표시"), ("headings", "제목 기호"), ("empty_labels", "빈 라벨 줄"), ("greetings", "앞뒤 인사 줄"), ("outside_lines", "표지 밖 글"),
)

_MARK = re.compile(r"\[\[[ \t]*(보완|끝)[ \t]*([0-9]{1,3})[ \t]*\]\]")
_LABEL = re.compile(r"^[ \t]*(소제목|문단|목록)[ \t]*[:：][ \t]*(.*)$")
_FENCE = re.compile(r"^[ \t]*(?:`{3,}|\x7e{3,})")
_HEADMARK = re.compile(r"^#{1,6}(?:[ \t]+|$)")
_NAME_NOISE = re.compile(r"[\s「」'\"“”‘’()（）\[\]]+")


# ---- 결과 값 ----------------------------------------------------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class Cleaned:
    """앱이 걷어 낸 것의 종류별 개수 — '정리한 것' 표시의 재료다(걷은 글은 담지 않는다)."""
    fences: int = 0
    bold: int = 0
    headings: int = 0
    empty_labels: int = 0
    greetings: int = 0
    outside_lines: int = 0

    @property
    def total(self):
        return self.fences + self.bold + self.headings + self.empty_labels + self.greetings + self.outside_lines

    @property
    def any(self):
        return self.total > 0

    def plus(self, other):
        return Cleaned(*(getattr(self, field.name) + getattr(other, field.name) for field in dataclasses.fields(self)))

    def labels(self):
        """((이름, 개수), …) — 걷은 것이 있는 종류만."""
        return tuple((label, getattr(self, name)) for name, label in CLEANED_LABELS if getattr(self, name))



@dataclasses.dataclass(frozen=True)
class Note:
    """읽는 중 알아챈 일 하나 — 종류(`NOTE_KINDS`)와 덩어리 번호뿐이다(0 이면 번호 없음)."""
    kind: str
    number: int = 0


@dataclasses.dataclass(frozen=True)
class ShapeIssue:
    """제안의 모양 문제 하나 — 종류(`SHAPE_KINDS`)와 `Proposal.text` 의 줄 번호(1부터, 모르면 0)뿐이다."""
    kind: str
    line: int = 0


@dataclasses.dataclass(frozen=True, repr=False)
class Part:
    """제안 안의 줄 하나 — 라벨 종류(`PART_*`)·라벨을 뗀 글·`Proposal.text` 안의 위치(관문의 걸림 위치와 같은 기준 — 줄 시작과 끝, 끝은 포함하지 않는다). 글은 `repr` 에 없다."""
    label: str
    text: str
    start: int
    end: int

    def __repr__(self):
        return f"Part({self.label}, chars={len(self.text)})"


@dataclasses.dataclass(frozen=True, repr=False)
class Block:
    """소제목 하나(또는 맨 앞) 아래에 더할 글 — `heading` 이 빈 글이면 '맨 앞에 더하기'. `known` 은 요청서가 아는 소제목 이름인가(맨 앞이면 참)."""
    heading: str
    known: bool
    parts: tuple
    heading_part: object = None

    @property
    def paragraphs(self):
        return tuple(part.text for part in self.parts if part.label == PART_PARAGRAPH)

    @property
    def items(self):
        return tuple(part.text for part in self.parts if part.label == PART_LIST)

    @property
    def front(self):
        return self.heading == ""

    def __repr__(self):
        return f"Block(front={self.front}, parts={len(self.parts)})"


@dataclasses.dataclass(frozen=True, repr=False)
class Proposal:
    """제안 하나(`[[보완 N]]` 덩어리 하나) — AI-1c 의 적용·좌우 비교가 그대로 쓰는 값이다.
    `kind` 는 요청서가 부탁한 보완 종류(`request.IMP_*`)·`metric` 은 부른 쪽이 붙인 지표 이름표·`blocks` 는 문단·목록을 더할 곳(제목 후보면 빈 튜플)·`titles` 는 제목 후보 줄(그 밖엔 빈 튜플)·
    `text` 는 관문에 넘긴 글이자 걸림 위치의 기준(repr 에 없다)·`verdict` 는 관문 판정(`quality_rules.ReplyVerdict` — AI-4 의 걸림과 이 패키지가 더한 `GateFinding` 이 함께 든다)·`cleaned` 는 이 덩어리에서 걷은 것·`issues` 는 모양 문제·
    `truncated` 는 끝 표지가 없는 덩어리다. **`selectable`(글에 넣을 수 있는가 — 막힘 없음·잘림 없음·모양 문제 없음)은 칸이 아니라 위 값들에서 그때그때 계산한다**: 복사(`replace`)·재구성으로 값을 '선택 가능' 으로 바꿀 수 없고
    막힌 제안은 어떤 길로 만들어도 선택할 수 없다."""
    number: int
    kind: str
    metric: str
    blocks: tuple
    titles: tuple
    text: str
    verdict: object
    cleaned: Cleaned
    issues: tuple
    truncated: bool

    @property
    def selectable(self):
        return not self.truncated and not self.issues and not self.verdict.blocked

    @property
    def label(self):
        return PROPOSAL_LABELS.get(self.kind, "")

    @property
    def block_codes(self):
        """막힘 이유 코드(겹치지 않게, 나온 차례대로) — `추가 보완` 요청서의 `BlockedKinds` 재료."""
        return self.verdict.codes(rules.VERDICT_BLOCK)

    def __repr__(self):
        return f"Proposal(number={self.number}, kind={self.kind}, verdict={self.verdict.verdict}, selectable={self.selectable})"


@dataclasses.dataclass(frozen=True)
class Counts:
    """읽은 결과의 개수 요약 — 비교 화면 아래의 '통과 3 · 막힘 0 · 확인 권장 1' 줄과 알림의 재료."""
    proposals: int = 0
    selectable: int = 0
    passed: int = 0
    review: int = 0
    blocked: int = 0
    truncated: int = 0
    shape: int = 0
    notes: int = 0


@dataclasses.dataclass(frozen=True, repr=False)
class Reading:
    """붙인 답을 읽은 결과 — `status`(`STATUS_*`)·`proposals`(요청서 항목 번호 차례)·`notes`(`Note` 들)·`cleaned`(전체에서 걷은 것 — 표지 밖 줄 포함)·`expected`(요청서의 항목 번호들)·`counts`.
    `STATUS_UNREADABLE`·`STATUS_EMPTY` 등이면 `proposals` 는 비어 있고 글에 넣을 것이 없다('참고용으로만 보기' 는 화면이 붙인 글을 그대로 보인다). 답의 글은 어디에도 담지 않는다."""
    status: str
    proposals: tuple = ()
    notes: tuple = ()
    cleaned: Cleaned = Cleaned()
    expected: tuple = ()
    counts: Counts = Counts()

    @property
    def ok(self):
        return self.status == STATUS_OK

    @property
    def selectable(self):
        return tuple(item for item in self.proposals if item.selectable)

    @property
    def missing_numbers(self):
        """요청서에는 있는데 쓸 수 있는 제안이 없는 항목 번호."""
        have = {item.number for item in self.proposals}
        return tuple(number for number in self.expected if number not in have)

    @property
    def block_codes(self):
        """모든 제안의 막힘 이유 코드(겹치지 않게) — `BlockedKinds` 에 그대로 넘긴다."""
        return tuple(dict.fromkeys(code for item in self.proposals for code in item.block_codes))

    def notes_of(self, kind):
        return tuple(item for item in self.notes if item.kind == kind)

    def __repr__(self):
        return f"Reading(status={self.status}, proposals={len(self.proposals)})"


# ---- 줄 읽기 ----------------------------------------------------------------------------------------------------------------------------
class _Line:
    """정리를 마친 줄 하나 — 라벨(`소제목`·`문단`·`목록` 또는 없음)과 라벨을 뗀 글."""
    __slots__ = ("raw", "name", "rest", "directive")

    def __init__(self, raw):
        self.raw = raw
        match = _LABEL.match(raw)
        self.name = match.group(1) if match else None
        self.rest = match.group(2).strip() if match else raw
        self.directive = self.name == "소제목" and _is_none(self.rest)

    @property
    def labeled(self):
        return self.name is not None

    def gate_text(self, title):
        """관문에 넘길 줄 — 소제목 없음 줄은 글이 아니라 지시라 빼고, 제목 후보는 `목록:` 라벨을 뗀다(제목 길이를 라벨 때문에 잘못 재지 않게)."""
        if self.directive:
            return None
        return self.rest if title and self.name == "목록" else self.raw


def _is_none(rest):
    return _NAME_NOISE.sub("", rest).strip(".:") == "없음"


def _norm(name):
    return _NAME_NOISE.sub("", name).casefold()


def _count_lines(text):
    return sum(1 for line in text.split("\n") if line.strip())


def _paths(local_paths):
    if isinstance(local_paths, str):
        return [local_paths]
    try:
        return [str(path) for path in local_paths] if local_paths is not None else []
    except TypeError:
        return []


class _Raw:
    __slots__ = ("number", "content", "closed")

    def __init__(self, number, content, closed):
        self.number, self.content, self.closed = number, content, closed


def _split(text, notes):
    """표지로 덩어리를 가른다 → (덩어리들, 표지 밖 줄 수). 끝 표지가 없는 덩어리는 `closed=False`."""
    raws, outside = [], 0
    open_number, open_start, cursor = None, 0, 0
    for match in _MARK.finditer(text):
        word, number = match.group(1), int(match.group(2))
        if word == "보완":
            if open_number is not None:
                raws.append(_Raw(open_number, text[open_start:match.start()], False))
            else:
                outside += _count_lines(text[cursor:match.start()])
            open_number, open_start = number, match.end()
        elif open_number is None:
            outside += _count_lines(text[cursor:match.start()])
            cursor = match.end()
            if len(notes) < MAX_NOTES:
                notes.append(Note(NOTE_STRAY_END, number))
        elif number == open_number:
            raws.append(_Raw(open_number, text[open_start:match.start()], True))
            open_number, cursor = None, match.end()
        elif len(notes) < MAX_NOTES:
            notes.append(Note(NOTE_MISMATCH_END, number))
    if open_number is not None:
        raws.append(_Raw(open_number, text[open_start:], False))
    else:
        outside += _count_lines(text[cursor:])
    return raws, outside


def _clean(content):
    """덩어리 안의 글을 줄로 가르고 코드 펜스·제목 기호·굵은 표시·빈 라벨 줄을 걷는다 → (줄 글 목록, 걷은 개수)."""
    fences = bold = headings = empty = 0
    lines = []
    for raw in _MARK.sub("\n", content).split("\n"):
        line = raw.strip()
        if not line:
            continue
        if _FENCE.match(raw):
            fences += 1
            continue
        if _HEADMARK.match(line):
            line = _HEADMARK.sub("", line, count=1).strip()
            headings += 1
        if "**" in line:
            bold += max(1, line.count("**") // 2)
            line = line.replace("**", "").strip()
        match = _LABEL.match(line)
        if (match and not match.group(2).strip()) or not line:
            empty += 1 if match else 0
            continue
        lines.append(line)
    return lines, Cleaned(fences=fences, bold=bold, headings=headings, empty_labels=empty)


def _is_echo(lines):
    """요청서 '형식' 의 자리표시 줄만 남은 덩어리인가."""
    if not lines:
        return False
    for line in lines:
        match = _LABEL.match(line)
        shown = f"{match.group(1)}: {match.group(2).strip()}" if match else line
        if shown not in req.PLACEHOLDER_LINES:
            return False
    return True


# ---- AI-1b 가 AI-4 관문에 얹는 셋(결정 D-1118 ⑫) ------------------------------------------------------------------------------------------
# AI-4 의 `check_ai_reply` 는 건강 효과 단정·요청서에 없던 인용·고유명사를 보지 않는다(D-1116 ⑥ — 'AI-1b 가 얹는다'). 코드와 판정은 이 파일이 소유하고 AI-4 파일은 한 줄도 바꾸지 않는다.
# 걸림은 `GateFinding`(AI-4 `ReplyFinding` 과 같은 칸)으로 `check_ai_reply` 의 판정에 합쳐져 `Proposal.verdict` 하나로 나간다. 걸린 글은 어디에도 담지 않는다(이유 코드·세부 이름·위치뿐).
MAX_HEALTH_UNITS = 800       # 한 번의 관문 호출에서 건강 판정을 거는 글 조각(문장)의 최대 수 — 한 조각이 약 1ms 라 최악 입력도 수 초 안이다. 넘으면 끝까지 보지 못한 것이라 '너무 길어요' 로 막는다(실패 닫힘)
HEALTH_UNIT_MAX = 400        # 글 조각 하나의 최대 글자 수(더 긴 문장은 이만큼씩 자른다) — 앱의 건강 판정 `ui/core/draft_rules.HEALTH_UNIT_MAX` 와 같다(시험이 같은지 견준다)
MIN_QUOTE_CHARS = 10         # 따옴표 안 글이 공백을 뺀 이 글자 수 이상일 때만 재료에 있는지 본다 — 강조어·짧은 낱말은 막지 않는다(경계 9·10·11 을 시험이 못박는다)
MAX_QUOTE_DEPTH = 16         # 따옴표를 겹쳐 연 깊이의 상한 — 넘게 여는 따옴표는 읽지 않는다(짝을 찾는 일이 늘 선형 시간이게)
MIN_NAME_PREFIX = 2          # 이름 앞부분(접미사 앞)의 최소 글자 수 — 접미사만 있는 낱말(병원·교수)은 이름이 아니다
MAX_NAME_PREFIX = 12         # 기관 이름 앞부분의 최대 글자 수
MAX_TITLE_PREFIX = 4         # 사람 이름 앞부분의 최대 글자 수
# 접미사 고정 표 — 긴 것이 앞(대학병원 이 병원 보다 먼저 걸린다). 새 낱말을 한 줄씩 늘리지 않는다: 바꾸면 표·이유·오탐 예를 결정 D-1118 ⑫ 와 시험(`test_assist_gate_plus`)이 같이 고친다.
ORG_SUFFIXES = ("대학병원", "대학교", "한의원", "연구소", "연구원", "위원회", "병원", "의원", "약국", "협회", "학회", "재단", "공단", "은행", "제약", "증권", "보험")      # 17 — 기관
TITLE_SUFFIXES = ("위원장", "변호사", "영양사", "박사", "교수", "원장", "의사", "약사", "기자", "대표", "장관", "소장", "회장")                                    # 13 — 직함
SURNAMES = "김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민나진지엄채원천방공현함변염여추도소석선설마"        # 61 — 사람 이름(직함 앞말)의 첫 글자: 흔한 성씨 한 글자(복성 남궁·황보·선우는 첫 글자 남·황·선으로 잡히고 제갈·사공·독고는 놓친다). 이 글자로 시작하지 않는 앞말('먼저 의사와')은 이름이 아니다
GENERIC_ORG_PREFIXES = ("종합", "대형", "개인", "일반", "전문", "동네", "시중", "요양", "한방", "치과", "건강", "생명", "자동차", "실손", "종신", "인터넷")           # 16 — 기관의 이름이 아니라 종류를 가리키는 앞말(종합병원·시중은행·건강보험): 앞말이 이것 하나뿐이면 기관 이름으로 보지 않는다
_JOSA = ("에서는", "에서도", "이라고", "이라는", "입니다", "에서", "에는", "으로", "께서", "에게", "라고", "라는", "이다", "이며", "이고", "은", "는", "이", "가", "을", "를", "의", "도", "만", "와", "과", "에", "로", "께", "님", "씨")
_JOSA_END = "은는이가을를에의도로와과서만"                       # 직함 앞 이름이 이 글자로 끝나면 조사가 붙은 말(병원에서 의사)이라 사람 이름으로 보지 않는다
_AFTER = r"(?=(?:" + "|".join(_JOSA) + r")|[^가-힣]|\Z)"      # 접미사 바로 뒤: 조사이거나 한글이 아닌 글자이거나 줄 끝 — 접미사 뒤에 한글이 더 이어지면(대표적·의사소통) 다른 낱말이다
_ORG = re.compile("(?:" + "|".join(ORG_SUFFIXES) + ")" + _AFTER)
_TITLE = re.compile("(?:" + "|".join(TITLE_SUFFIXES) + ")" + _AFTER)
_MARKS = re.compile("[\"'「」『』«»‹›„〝〞]")
_CLOSER_OF = {"「": "」", "『": "』", "«": "»", "‹": "›", "„": '"', "〝": "〞"}     # 여는 따옴표 → 닫는 따옴표. `„` 는 `“`·`”` 로 닫는데 고른 모양에서 그 둘은 곧은 `"` 가 된다. 《 》·〈 〉 는 책·기사 제목 표시라 일부러 넣지 않는다
_CLOSERS = "」』»›〞"
_QUOTE_DROP = str.maketrans("", "", "\"'「」『』«»‹›„〝〞")
# 옛 읽기의 표(WIP10 까지 — 곧은 따옴표·낫표 여섯만): 새 표지를 더하면서 새 여는 표지가 곧은 따옴표의 닫는 짝을 먼저 먹거나 새 표지를 지운 글자 수가 10 아래로 줄어, 옛 표로는 막히던 인용이 통과했다(D-1118 12차).
# 그래서 인용 점검은 옛 읽기(옛 표·옛 fold `_legacy_fold`·옛 재료 글 `_legacy_grounds`)로도 끝까지 한 번 더 돌려 — 줄마다 본 것·이어 본 것·합치기까지 — 새 읽기의 걸림에 합친다(`_extra_findings`). 옛 읽기가 잡던 것은 늘 잡히고 새 읽기의 걸림도 하나도 사라지지 않는다. 새 표를 바꾸면 이 옛 표는 그대로 둔다(옛 읽기의 기준이다).
_MARKS_LEGACY = re.compile("[\"'「」『』]")
_CLOSER_OF_LEGACY = {"「": "」", "『": "』"}
_CLOSERS_LEGACY = "」』"
_QUOTE_DROP_LEGACY = str.maketrans("", "", "\"'「」『』")
_EDGE_PUNCT = ".,!?…·:;\x7e-"
_UNREAD = (rules.CODE_NOT_TEXT, rules.CODE_EMPTY, rules.CODE_TOO_LONG, rules.CODE_WHITESPACE)   # AI-4 가 글을 읽지 않고 닫은 이유들 — 이 글에는 이 패키지의 셋도 걸지 않는다(같은 상한)
GATE_LABELS = {
    req.CODE_HEALTH_CLAIM: ("건강 효과를 단정한 말이 있어요", "건강 단정"),
    req.CODE_HEALTH_EVIDENCE: ("건강 효과 말이 있어요 — 근거를 확인해 주세요", "건강 근거 확인"),
    req.CODE_UNGROUNDED_QUOTE: ("요청에 없던 인용문이 있어요", "근거 없는 인용"),
    req.CODE_UNGROUNDED_NAME: ("요청에 없던 기관·사람 이름 같은 말이 있어요", "이름 확인"),
}


@dataclasses.dataclass(frozen=True)
class GateFinding:
    """이 패키지가 더한 관문의 걸림 한 건 — AI-4 `ReplyFinding` 과 같은 칸(code·level·detail·label·short·start·end·line·edge)이라 `Proposal.verdict.findings` 를 읽는 쪽은 둘을 구별하지 않는다.
    이유 코드는 `request.EXTRA_BLOCK_CODES`(막힘)·`request.EXTRA_REVIEW_CODES`(확인 권장)뿐이고 등급은 코드가 정한다. 걸린 글은 담지 않는다."""
    code: str
    level: str
    detail: str
    label: str
    short: str
    start: int
    end: int
    line: int
    edge: str = ""

    def __post_init__(self):
        wanted = rules.VERDICT_BLOCK if self.code in req.EXTRA_BLOCK_CODES else rules.VERDICT_REVIEW if self.code in req.EXTRA_REVIEW_CODES else None
        if wanted is None or self.level != wanted:
            raise ValueError("이유 코드와 등급이 맞지 않는다")
        if not (type(self.start) is int and type(self.end) is int and type(self.line) is int and 0 <= self.start <= self.end and self.line >= 1):
            raise ValueError("위치는 0 <= start <= end, line >= 1 이어야 한다")
        if self.edge != "":
            raise ValueError("edge 는 AI 흘림에서만 쓴다")


def _gate_finding(code, detail, start, end, line):
    label, short = GATE_LABELS[code]
    level = rules.VERDICT_BLOCK if code in req.EXTRA_BLOCK_CODES else rules.VERDICT_REVIEW
    return GateFinding(code, level, detail, label, short, start, end, line)


def fold(text):
    """근거를 견주는 모양 — 고른 모양(`normalize_for_rules`: NFKC·보이지 않는 서식 문자 제거·굽은 따옴표를 곧은 것으로)에서 따옴표를 모두 지우고 공백을 모두 지운 글, 양 끝의 구두점은 뗀다.
    따옴표 모양·띄어쓰기·끝 구두점만 다른 인용은 같은 글로 본다(띄어쓰기가 들쭉날쭉한 글에서 멀쩡한 인용을 막지 않으려고) — 그 밖의 글자는 그대로다."""
    return "".join(rules.normalize_for_rules(text).translate(_QUOTE_DROP).split()).strip(_EDGE_PUNCT)


def _legacy_fold(text):
    """옛 읽기의 `fold` — `fold` 와 같되 지우는 따옴표가 옛 표지 여섯(곧은 따옴표·낫표)뿐이다(새 표지 일곱은 글자로 남아 센다). 옛 읽기가 짝을 읽었으면 글자 수 문턱(`MIN_QUOTE_CHARS`)도 이 fold 로 센다 — 새 fold 로 세면 새 표지가 낀 옛 짝이 10자 아래로 내려가 통과한다."""
    return "".join(rules.normalize_for_rules(text).translate(_QUOTE_DROP_LEGACY).split()).strip(_EDGE_PUNCT)


_NEW_READING = (_MARKS, _CLOSER_OF, _CLOSERS, fold)                                      # 새 읽기 — 새 표(곧은 따옴표·낫표·말을 옮기는 일곱 표지)와 새 fold
_OLD_READING = (_MARKS_LEGACY, _CLOSER_OF_LEGACY, _CLOSERS_LEGACY, _legacy_fold)         # 옛 읽기 — 옛 표(곧은 따옴표·낫표 여섯)와 옛 fold


def quoted_texts(line, reading=_NEW_READING):
    """고른 모양의 한 줄에서 닫힌 따옴표 쌍마다 (여는 자리, 닫는 자리 다음, 안쪽 글) — 한 번 훑는다(겹침 깊이 `MAX_QUOTE_DEPTH`). 기본은 새 읽기라 곧은 따옴표 `"` `'`·낫표 `「」` `『』`·말을 옮기는 따옴표 `«»` `‹›` `„“`(고른 모양에서 `“`·`”` 는 곧은 `"` 라 `„"` 로 읽는다)·`〝〞` 를 읽는다(굽은 따옴표는 고른 모양에서 이미 곧은 것이다).
    `reading` 으로 옛 읽기(`_OLD_READING` — 곧은 따옴표·낫표 여섯만)를 고르면 옛 표로만 훑는다 — 인용 점검은 두 읽기를 각자 끝까지 돌려 합치므로(D-1118 12차) 새 표지가 옛 짝을 가려도 옛 읽기가 그 짝을 읽는다.
    책·기사 제목 표시 `《》` `〈〉`·백틱·`>` 인용 블록·콜론 발언은 인용으로 읽지 않는다(제목을 막지 않으려고, 나머지는 알려진 한계). 열기만 하고 닫지 않았거나 짝이 안 맞는 따옴표, 영문 줄임표의 `'`(don't·it's), 숫자 바로 뒤에서 열려는 `"`·`'`(인치·피트 표시)는 읽지 않는다. 줄 하나 안에서만 짝을 찾는다."""
    marks, closer_of, closers, _fold = reading
    found, stack = [], []
    for match in marks.finditer(line):
        mark, at = match.group(), match.start()
        if mark in closer_of:
            if len(stack) < MAX_QUOTE_DEPTH:
                stack.append((closer_of[mark], at))
        elif mark in closers:
            for depth in range(len(stack) - 1, -1, -1):
                if stack[depth][0] == mark:
                    opened = stack[depth][1]
                    found.append((opened, at + 1, line[opened + 1:at]))
                    del stack[depth:]
                    break
        else:
            if mark == "'" and 0 < at < len(line) - 1 and line[at - 1].isascii() and line[at - 1].isalpha() and line[at + 1].isascii() and line[at + 1].isalpha():
                continue
            if stack and stack[-1][0] == mark:
                opened = stack[-1][1]
                found.append((opened, at + 1, line[opened + 1:at]))
                stack.pop()
            elif at > 0 and line[at - 1].isascii() and line[at - 1].isdigit():
                continue                                          # 숫자 바로 뒤에서 열려는 따옴표는 인치·피트·분·초 표시(32" 모니터)라 인용이 아니다 — 열려 있는 짝이 있으면 위에서 닫는 따옴표로 읽었다
            elif len(stack) < MAX_QUOTE_DEPTH:
                stack.append((mark, at))
    return found


def _name_char(char):
    return "가" <= char <= "힣" or (char.isascii() and char.isalnum())


def name_phrases(line):
    """고른 모양의 한 줄에서 접미사 고정 표에 걸린 기관 이름(`org` — 서울대학교병원)·사람 이름과 직함(`title` — 김철수 박사)을 (종류, 시작, 끝) 차례로 — 이름 글은 `line[시작:끝]`. 접미사 앞에 이름이 2글자 이상 있어야 하고(병원·교수만으로는 이름이 아니다)
    접미사 바로 뒤는 조사이거나 한글이 아닌 글자여야 한다. 기관은 붙여 쓴 것만, 앞말이 기관의 종류를 가리키는 일반 낱말(`GENERIC_ORG_PREFIXES` — 종합병원·시중은행)뿐이면 이름으로 보지 않는다.
    직함은 이름과 한 칸 띄어도 읽되 이름은 흔한 성씨 한 글자(`SURNAMES`)로 시작해야 하고 조사가 붙은 말(병원에서 의사)·과(소아과 의사)로 끝나는 말은 이름으로 보지 않는다. 이름인지 아닌지는 알 수 없다 — 확인 권장 신호뿐이다."""
    found = []
    for match in _ORG.finditer(line):
        start = match.start()
        begin = start
        while begin > 0 and start - begin < MAX_NAME_PREFIX and _name_char(line[begin - 1]):
            begin -= 1
        if start - begin >= MIN_NAME_PREFIX and line[begin:start] not in GENERIC_ORG_PREFIXES:
            found.append(("org", begin, match.end()))
    for match in _TITLE.finditer(line):
        start = match.start()
        end = start - 1 if start > 0 and line[start - 1] == " " else start
        begin = end
        while begin > 0 and end - begin < MAX_TITLE_PREFIX and "가" <= line[begin - 1] <= "힣":
            begin -= 1
        if end - begin >= MIN_NAME_PREFIX and line[begin] in SURNAMES and line[end - 1] not in _JOSA_END:
            found.append(("title", begin, match.end()))
    return found


def health_pieces(text):
    """글 → 건강 판정을 **따로** 거는 글 조각들 — 앱의 `ui/core/draft_rules.health_units` 와 같은 규칙이다(문장 단위 `check/claims.split_sentences`, 한 조각은 `HEALTH_UNIT_MAX` 글자까지). 글 전체를 한 덩어리로 넣으면
    서로 먼 문장의 낱말이 섞여 정상 글이 중지로 읽혀서 문장마다 본다. 글이 아니거나 비어 있으면 빈 튜플."""
    pieces = []
    for sentence in split_sentences(text if isinstance(text, str) else ""):
        pieces += [sentence[start:start + HEALTH_UNIT_MAX] for start in range(0, len(sentence), HEALTH_UNIT_MAX)]
    return tuple(pieces)


def health_stage(piece):
    """글 조각 하나의 건강 효과 판정 단계(`safety.STAGE_*` — 중지 stop·근거 확인 필요 evidence·표시 mark·일반 general) — 앱의 판정기 `topics.safety.check_text` 를 그대로 부른다(새 낱말표를 만들지 않는다). 앱의 초안·글 검토 복사 관문(`ui/core/drafts.review_health`)과 같은 결과다."""
    return safety.check_text([piece]).stage


def health_stop(piece):
    """글 조각 하나가 건강 효과 단정(의료·효과 단정 위험 — 중지 단계)인가."""
    return health_stage(piece) == safety.STAGE_STOP


def _grounds(request):
    """요청서의 '재료' 칸의 글(주제·키워드·소제목 이름·금지 표현·사용자 사실·사용자 부탁·시기 신호)을 근거를 견주는 모양으로 — 인용·이름이 재료에 있는지 보는 글. 사용자 사실·부탁도 이 칸에 글 그대로 들어 있다(요청서 조립)."""
    text = request.materials_text
    return fold(text) if isinstance(text, str) else ""


def _legacy_grounds(request):
    """`_grounds` 의 옛 읽기 짝 — 같은 '재료' 칸의 글을 옛 fold(`_legacy_fold`)로 접은 글. 옛 읽기가 잡던 인용은 옛 읽기가 보던 재료 글과 견줘야 새 fold 가 재료의 새 표지를 지워 '근거 있음' 으로 바뀌는 일이 옛 걸림을 지우지 않는다."""
    text = request.materials_text
    return _legacy_fold(text) if isinstance(text, str) else ""


def _health_findings(view):
    found, count = [], 0
    for index, line in enumerate(view.lines):
        if not line.strip():
            continue
        base, _end = view.span_of_line(index)
        cursor = 0
        for piece in health_pieces(line):
            at = line.find(piece, cursor)
            if at < 0:
                at, size = 0, len(line)
            else:
                size = len(piece)
                cursor = at + size
            count += 1
            if count > MAX_HEALTH_UNITS:
                label = rules.CODE_LABELS[rules.CODE_TOO_LONG]
                found.append(rules.make_finding(rules.CODE_TOO_LONG, "health_units", label, base + at, base + at + size, index + 1))
                return found
            stage = health_stage(piece)
            if stage == safety.STAGE_STOP:
                found.append(_gate_finding(req.CODE_HEALTH_CLAIM, "health_stop", base + at, base + at + size, index + 1))
            elif stage == safety.STAGE_EVIDENCE:                  # 앱의 승인 검토가 '근거를 확인해 주세요' 로 보이는 문장 — 막지 않고 확인 권장 하나(표시 mark 단계는 신호를 주지 않는다)
                found.append(_gate_finding(req.CODE_HEALTH_EVIDENCE, "health_evidence", base + at, base + at + size, index + 1))
    return found


def _is_ungrounded(core, grounds):
    """접힌 인용 글이 근거 없는 인용인가 — 공백을 뺀 `MIN_QUOTE_CHARS` 자 이상이고 재료 글(접힌 것)에 글자 그대로 없을 때."""
    return len(core) >= MIN_QUOTE_CHARS and core not in grounds


def _unite_spans(spans, revived):
    """새 읽기의 걸림 자리(`spans`)에 옛 읽기가 되살린 자리(`revived`)를 더한다. 두 읽기의 자리가 겹치면 같은 인용을 두 가지로 읽은 것이라 겹친 것들을 합친 자리(가장 이른 시작에서 가장 늦은 끝까지) 하나로 알린다 —
    안쪽이 바깥에 들면 바깥 자리다. 같은 읽기끼리의 겹침(안쪽·바깥 인용이 둘 다 걸린 것)과 겹치지 않는 것은 그대로 두고, 되살린 것이 없으면 `spans` 를 그대로(순서도) 돌려준다. 걸린 자리는 하나도 줄지 않는다(합친 자리가 둘을 모두 덮는다). 정렬하고 한 번 훑는다."""
    if not revived:
        return spans
    marked = sorted([(start, end, False) for start, end in spans] + [(start, end, True) for start, end in revived])
    united, group, reach = [], [], 0
    for item in marked + [None]:
        if group and (item is None or item[0] >= reach):
            if len({fresh for _start, _end, fresh in group}) == 2:
                united.append((group[0][0], reach))
            else:
                united.extend((start, end) for start, end, _fresh in group)
            group = []
        if item is not None:
            reach = item[1] if not group else max(reach, item[1])
            group.append(item)
    return united


def _unite_findings(found, legacy, view):
    """새 읽기의 길이 모은 걸림(`found`)에 옛 읽기의 길이 더 잡은 인용 걸림(`legacy`)을 더한다 — 두 길은 각자 줄마다 본 것에 이어 본 것을 합쳐 끝까지 돈 결과라 어느 쪽의 걸림도 여기서 사라지지 않는다.
    같은 자리는 하나로, 자리가 겹치면 합친 자리 하나로 알린다(`_unite_spans`). 옛 읽기가 더 잡은 것이 없으면 `found` 를 그대로(순서도) 돌려준다. 건강 걸림은 `found` 에서 그대로다."""
    mine = [item for item in found if item.code == req.CODE_UNGROUNDED_QUOTE]
    known = {(item.start, item.end) for item in mine}
    revived = [item for item in legacy if (item.start, item.end) not in known]
    if not revived:
        return found
    spans = _unite_spans([(item.start, item.end) for item in mine], [(item.start, item.end) for item in revived])
    template = (mine or revived)[0]
    picked = {(item.start, item.end): item for item in (*revived, *mine)}
    return [item for item in found if item.code != req.CODE_UNGROUNDED_QUOTE] + [picked.get(span) or dataclasses.replace(template, start=span[0], end=span[1], line=view.line_of(span[0]) + 1) for span in spans]


def _quote_findings(view, grounds, reading=None, legacy_grounds=None):
    """근거 없는 인용 걸림 — 한 읽기(`reading` = 표·fold)가 줄마다 읽은 따옴표 짝 가운데 안쪽 글이 `MIN_QUOTE_CHARS` 자 이상이고 재료 글(`grounds` — 같은 읽기의 fold 로 접은 것)에 없는 것. 짝을 읽은 읽기가 자기 fold 로 글자 수를 센다.
    `reading` 을 안 주면 새 읽기와 옛 읽기를 모두 줄마다 읽어 걸림을 합친다(`_unite_findings` — 옛 읽기의 재료 글은 `legacy_grounds`, 없으면 `grounds`) — 글(줄들)의 줄마다 본 걸림이 옛 읽기의 것을 하나도 잃지 않는 모양이다.
    `_extra_findings` 는 읽기를 정해 읽기마다 줄마다 본 것에 이어 본 것을 끝까지 합친 뒤 같은 합침(`_unite_findings`)을 마지막에 한 번 한다."""
    if reading is None:
        return _unite_findings(_quote_findings(view, grounds, _NEW_READING), _quote_findings(view, grounds if legacy_grounds is None else legacy_grounds, _OLD_READING), view)
    fold_of = reading[3]
    found = []
    for index, norm in enumerate(view.norm_lines):
        start, end = view.span_of_line(index)
        exact = len(norm) == end - start                      # 고른 모양이 글자 수를 안 바꾼 줄은 따옴표 자리를 정확히, 바꾼 줄은 줄 전체로 알린다
        for opened, closed, inner in quoted_texts(norm, reading):
            if _is_ungrounded(fold_of(inner), grounds):
                found.append(_gate_finding(req.CODE_UNGROUNDED_QUOTE, "quote", start + opened if exact else start, start + closed if exact else end, index + 1))
    return found


def _name_findings(view, grounds):
    found = []
    for index, norm in enumerate(view.norm_lines):
        if not norm:
            continue
        start, end = view.span_of_line(index)
        exact = len(norm) == end - start                      # 고른 모양이 글자 수를 안 바꾼 줄은 이름 자리를 정확히, 바꾼 줄은 줄 전체로 알린다
        for detail, begin, close in name_phrases(norm):
            if fold(norm[begin:close]) not in grounds:
                found.append(_gate_finding(req.CODE_UNGROUNDED_NAME, detail, start + begin if exact else start, start + close if exact else end, index + 1))
    return found


_CONTINUATION = re.compile(r"[\n\u2028\u2029](?![ \t]*(?:소제목|문단|목록)[ \t]*[:：])")      # 줄 바꿈(·U+2028·U+2029) 뒤에 라벨(`소제목`·`문단`·`목록`)이 오지 않으면 앞 줄에 이어 쓴 문장이다


def _covers(item, other):
    """`item` 이 `other` 가 알린 곳을 이미 알렸는가 — 자리가 겹치고 종류가 같거나, `item` 이 건강 효과 단정(막힘)이고 `other` 가 같은 곳의 근거 확인(확인 권장)이다."""
    same = item.code == other.code or (item.code == req.CODE_HEALTH_CLAIM and other.code == req.CODE_HEALTH_EVIDENCE)
    return same and item.start < other.end and other.start < item.end


def _joined_findings(view, grounds, kind, reading=_NEW_READING, health=True):
    """줄 바꿈으로 쪼갠 문장·인용을 다시 본다 — 라벨로 시작하지 않는 줄을 앞 줄에 공백으로 이은 글(글자 수가 그대로라 위치가 같다)에 건강(`health` 일 때)·인용 점검을 한 번 더 건다. 인용은 `reading` 으로 읽는다.
    걸림의 줄 번호는 원문 줄이다. 제목 후보는 줄 하나가 후보 하나라 이어 보지 않는다."""
    if kind == rules.KIND_TITLE:
        return []
    joined = _CONTINUATION.sub(" ", view.text)
    if joined == view.text:
        return []
    other = rules.TextView(joined)
    found = (_health_findings(other) if health else []) + _quote_findings(other, grounds, reading)
    return [dataclasses.replace(item, line=view.line_of(item.start) + 1) for item in found]


def _extra_findings(text, request, kind=rules.KIND_BODY):
    view = rules.TextView(text)
    grounds, legacy_grounds = _grounds(request), _legacy_grounds(request)
    runs = []
    for reading, ground, health in ((_NEW_READING, grounds, True), (_OLD_READING, legacy_grounds, False)):      # 읽기 둘을 각자 끝까지 — 줄마다 본 것에 이어 본 것을 합친다(건강 점검은 읽기와 무관해 새 읽기 쪽에서 한 번만)
        found = (_health_findings(view) if health else []) + _quote_findings(view, ground, reading)
        for item in _joined_findings(view, ground, kind, reading, health):
            if not any(_covers(old, item) for old in found):
                found = [old for old in found if not _covers(item, old)] + [item]       # 이어 본 글에서만 걸린 것을 더하고, 그것이 이미 알린 약한 걸림은 뺀다
        runs.append(found)
    return _unite_findings(runs[0], runs[1], view) + _name_findings(view, grounds)


def _order(finding):
    return (0 if finding.level == rules.VERDICT_BLOCK else 1, finding.start, finding.end, finding.code, finding.detail)


def _merge(verdict, extra):
    """AI-4 판정에 이 패키지의 걸림을 합친다 — 같은 걸림은 하나로·막힘 먼저·위치 순·`MAX_FINDINGS` 까지(AI-4 `make_verdict` 와 같은 규칙, 걸림이 없으면 AI-4 판정 그대로)."""
    if not extra:
        return verdict
    ordered = sorted(dict.fromkeys((*verdict.findings, *extra)), key=_order)
    levels = {verdict.verdict, *(item.level for item in extra)}
    overall = rules.VERDICT_BLOCK if rules.VERDICT_BLOCK in levels else rules.VERDICT_REVIEW
    return rules.ReplyVerdict(overall, tuple(ordered[:rules.MAX_FINDINGS]), verdict.chars, verdict.limit, verdict.truncated or len(ordered) > rules.MAX_FINDINGS)


# ---- 관문 -------------------------------------------------------------------------------------------------------------------------------
def _failed_verdict(text):
    """관문이 돌지 못했다 — 막힘으로 닫는다(실패 닫힘)."""
    finding = rules.make_finding(rules.CODE_NOT_TEXT, "gate_failed", rules.CODE_LABELS[rules.CODE_NOT_TEXT], 0, 0, 1)
    return rules.make_verdict([finding], len(text), 0)


def _check(text, kind, target, request, profile, paths, extras=True):
    """AI-4 관문을 한 번 부르고(여기 한 곳뿐) 이 패키지의 셋을 합친다. AI-4 가 글을 읽지 않고 닫은 글(글이 아님·빔·너무 김·공백 이어짐)에는 셋을 걸지 않는다. 어디서든 예외가 나면 막힘으로 닫는다."""
    try:
        verdict = check_ai_reply(text, kind=kind, profile=profile, forbidden=request.forbidden, experience_given=bool(request.facts), user_sentences=request.facts,
                                 local_paths=paths, grounded_numbers=request.materials_text, target_chars=target)
        if not extras or any(code in _UNREAD for code in verdict.codes(rules.VERDICT_BLOCK)):
            return verdict
        return _merge(verdict, _extra_findings(text, request, kind))
    except Exception:
        return _failed_verdict(text)


def _view(lines, title):
    """관문에 넘길 (줄, 글) 목록 — 소제목 없음 줄 같은 지시는 글이 아니라 뺀다."""
    shown = [(line, line.gate_text(title)) for line in lines]
    return [(line, text) for line, text in shown if text is not None]


def _has_leak(verdict):
    return any(item.code == rules.CODE_AI_LEAK for item in verdict.findings)


def _edge_lines(verdict, view, kind, target, request, profile, paths):
    """걷어도 되는 줄들 — 관문이 알린 AI 흘림이 **하나도 빠짐없이** 맨 앞 줄(`head`)·맨 끝 줄(`tail`) 하나 안에 통째로 든 것이고, 그 줄이 라벨 없는 줄이며, 그 줄만 따로 넘겨도 AI 흘림이 걸릴 때만(맨 앞 한 줄·맨 끝 한 줄까지).
    하나라도 어긋나면(본문 속·한 줄뿐인 답·라벨 줄·관문이 말한 자리가 아닌 줄·걸림 목록이 잘린 판정·그 줄만으로는 안 걸리는 줄) 빈 목록 — 아무것도 걷지 않는다.
    '그 줄만으로는 안 걸린다' 는 이웃 줄과 이어진 여러 줄 맞춤(`저는` 다음 줄 `AI 입니다.`)의 한 조각이라는 뜻이다 — 그 줄만 지우면 남은 조각이 관문을 통과해 버리므로(AI-4 독립 검증) 관문의 `edge` 만 믿지 않고 이 층이 한 번 더 확인한다."""
    leaks = [item for item in verdict.findings if item.code == rules.CODE_AI_LEAK]
    if not view or verdict.truncated:
        return []
    starts, cursor = [], 0
    for _line, shown in view:
        starts.append(cursor)
        cursor += len(shown) + 1
    picked = {}
    for item in leaks:
        index = bisect.bisect_right(starts, item.start) - 1                # 줄 번호가 아니라 글자 위치로 줄을 찾는다
        at_head = item.edge == rules.EDGE_HEAD and index == 0
        at_tail = item.edge == rules.EDGE_TAIL and index == len(view) - 1
        if not (at_head or at_tail) or view[index][0].labeled:
            return []
        picked[index] = view[index][1]
    for index in sorted(picked):
        if not _has_leak(_check(picked[index], kind, target, request, profile, paths, extras=False)):
            return []
    return [view[index][0] for index in sorted(picked)]


def _gate(lines, spec, request, profile, paths):
    """덩어리를 관문에 넘긴다 → (판정, 남은 줄들, 걷은 줄 수, 관문에 넘긴 글).
    앞 서문·뒤 인사는 **한 번 걷고 한 번 다시 검사한다**: `_edge_lines` 가 걷어도 된다고 한 줄(들)만 지운 글로 관문을 다시 부르고, 다시 본 판정에 AI 흘림도 막힘도 없을 때(통과·확인 권장)에만 걷은 글을 쓴다.
    걷지 않기로 했거나 걷은 뒤에도 막히면 걷지 않은 글과 처음 판정 그대로 돌려준다(막힘 = 반려) — 걷은 글은 다시 검사해 깨끗하다고 확인한 뒤에만 쓰고, 겹쳐 쌓인 인사 줄을 하나씩 벗겨 내지 않는다."""
    title = spec.kind == req.IMP_TITLE
    kind = rules.KIND_TITLE if title else rules.KIND_BODY
    target = spec.target_chars if spec.target_chars >= 1 else None
    view = _view(lines, title)
    text = "\n".join(shown for _line, shown in view)
    verdict = _check(text, kind, target, request, profile, paths)
    drop = _edge_lines(verdict, view, kind, target, request, profile, paths)
    if not drop:
        return verdict, lines, 0, text
    gone = {id(line) for line in drop}
    kept = [line for line in lines if id(line) not in gone]
    kept_text = "\n".join(shown for _line, shown in _view(kept, title))
    again = _check(kept_text, kind, target, request, profile, paths)
    if again.blocked or _has_leak(again):
        return verdict, lines, 0, text
    return again, kept, len(drop), kept_text


# ---- 제안 모양 --------------------------------------------------------------------------------------------------------------------------
class _Builder:
    __slots__ = ("heading", "known", "heading_part", "parts")

    def __init__(self, heading, known, heading_part=None):
        self.heading, self.known, self.heading_part, self.parts = heading, known, heading_part, []


def _parse(lines, spec, request):
    """관문을 마친 줄들을 소제목 아래 글(`Block`)이나 제목 후보(`Part`)로 읽는다 → (블록들, 제목 후보들, 모양 문제들). 위치는 관문에 넘긴 글 기준이다."""
    title = spec.kind == req.IMP_TITLE
    issues, blocks, titles = [], [], []
    front_only = spec.kind in req.FRONT_KINDS
    if spec.kind == req.IMP_STRUCTURE:
        allowed, front_ok = None, False
    elif front_only:
        allowed, front_ok = frozenset(), True
    elif spec.kind == req.IMP_LENGTH:
        allowed, front_ok = frozenset(_norm(name) for name in spec.headings), not spec.headings
    else:                                                          # 사용자 부탁 — 요청서가 이름을 댄 소제목이거나 맨 앞
        allowed, front_ok = frozenset(_norm(name) for name in spec.headings), True
    lists_ok = not front_only
    current, position, number = None, 0, 0
    for line in lines:
        shown = line.gate_text(title)
        if shown is not None:
            number += 1
            start, end = position, position + len(shown)
            position = end + 1
        else:
            start = end = position
        if title:
            if line.name in ("소제목", "문단"):
                issues.append(ShapeIssue(SHAPE_LABEL_NOT_ALLOWED, number))
            elif shown is not None:
                titles.append(Part(PART_TITLE, shown, start, end))
            continue
        if line.name == "소제목":
            if front_only and blocks:
                issues.append(ShapeIssue(SHAPE_EXTRA_BLOCK, number))
            if line.directive:
                if not front_ok:
                    issues.append(ShapeIssue(SHAPE_FRONT_NOT_ALLOWED, number))
                current = _Builder("", True)
            else:
                name = _clean_name(line.rest)
                known = allowed is None and _norm(name) in {_norm(item) for item in request.headings} or (allowed is not None and _norm(name) in allowed)
                if front_only:
                    issues.append(ShapeIssue(SHAPE_HEADING_UNEXPECTED, number))
                elif allowed is not None and not known:
                    issues.append(ShapeIssue(SHAPE_HEADING_UNKNOWN, number))
                current = _Builder(name, known, Part(PART_HEADING, name, start, end))
            blocks.append(current)
            continue
        label = PART_LIST if line.name == "목록" else PART_PARAGRAPH
        if label == PART_LIST and not lists_ok:
            issues.append(ShapeIssue(SHAPE_LIST_NOT_ALLOWED, number))
        if current is None:                                        # 소제목 줄 없이 글이 먼저 나왔다 — 맨 앞에 더하는 보완이면 맨 앞으로 읽고, 아니면 어디인지 알 수 없다
            if not front_ok:
                issues.append(ShapeIssue(SHAPE_HEADING_MISSING, number))
            current = _Builder("", True)
            blocks.append(current)
        current.parts.append(Part(label, line.rest, start, end))
    if title:
        if not titles:
            issues.append(ShapeIssue(SHAPE_NO_CONTENT, 0))
        return (), tuple(titles), tuple(issues)
    if not any(block.parts for block in blocks):
        issues.append(ShapeIssue(SHAPE_NO_CONTENT, 0))
    else:
        issues.extend(ShapeIssue(SHAPE_NO_CONTENT, 0) for block in blocks if not block.parts)
    return tuple(Block(block.heading, block.known, tuple(block.parts), block.heading_part) for block in blocks), (), tuple(issues)


def _clean_name(rest):
    """소제목 이름 — 요청서가 이름을 감싼 「」·따옴표를 AI 가 그대로 되풀이했으면 벗긴다."""
    name = rest.strip()
    pairs = (("「", "」"), ("'", "'"), ('"', '"'), ("“", "”"), ("‘", "’"))
    for left, right in pairs:
        if len(name) >= 2 and name.startswith(left) and name.endswith(right):
            return name[1:-1].strip()
    return name


def _proposal(spec, raw, lines, cleaned, request, profile, paths):
    objects = [_Line(text) for text in lines]
    verdict, kept, removed, text = _gate(objects, spec, request, profile, paths)
    blocks, titles, issues = _parse(kept, spec, request)
    return Proposal(spec.number, spec.kind, spec.metric, blocks, titles, text, verdict, dataclasses.replace(cleaned, greetings=removed), issues, not raw.closed)


def _counts(proposals, notes):
    return Counts(proposals=len(proposals), selectable=sum(1 for item in proposals if item.selectable), passed=sum(1 for item in proposals if item.verdict.passed),
                  review=sum(1 for item in proposals if item.verdict.needs_review), blocked=sum(1 for item in proposals if item.verdict.blocked),
                  truncated=sum(1 for item in proposals if item.truncated), shape=sum(1 for item in proposals if item.issues), notes=len(notes))


def _closed(status, request=None):
    return Reading(status=status, expected=tuple(spec.number for spec in request.items) if request is not None else ())


def _read(text, request, profile, paths):
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    notes = []
    raws, outside = _split(text, notes)
    expected = {spec.number: spec for spec in request.items}
    groups = {}
    for raw in raws:
        groups.setdefault(raw.number, []).append(raw)
    proposals = []
    for number in sorted(groups):
        spec = expected.get(number)
        if spec is None:
            if len(notes) < MAX_NOTES:
                notes.append(Note(NOTE_UNEXPECTED, number))
            continue
        live = []
        for raw in groups[number]:
            lines, cleaned = _clean(raw.content)
            if not lines:
                kind = NOTE_EMPTY_BLOCK
            elif _is_echo(lines):
                kind = NOTE_ECHO
            else:
                live.append((raw, lines, cleaned))
                continue
            if len(notes) < MAX_NOTES:
                notes.append(Note(kind, number))
        if len(live) > 1:
            if len(notes) < MAX_NOTES:
                notes.append(Note(NOTE_DUPLICATE, number))
        elif live:
            proposals.append(_proposal(spec, live[0][0], live[0][1], live[0][2], request, profile, paths))
    for item in proposals:
        if item.truncated and len(notes) < MAX_NOTES:
            notes.append(Note(NOTE_TRUNCATED, item.number))
    cleaned = Cleaned(outside_lines=outside)
    for item in proposals:
        cleaned = cleaned.plus(item.cleaned)
    status = STATUS_OK if proposals else STATUS_UNREADABLE
    return Reading(status=status, proposals=tuple(proposals), notes=tuple(notes), cleaned=cleaned, expected=tuple(spec.number for spec in request.items), counts=_counts(proposals, notes))


def read_answer(text, request, *, profile=None, local_paths=()):
    """사용자가 붙여 넣은 답 `text` 를 요청서 `request`(`build_request` 가 만든 `Request`)에 맞춰 읽는다 → `Reading`.
    `profile` 은 관문에 넘기는 채널 프로필(없으면 기본 기준 — `forbidden_phrases`·`max_chars` 같은 값을 가진 것), `local_paths` 는 이 PC 의 폴더(경로 검사용).
    **예외: `request` 가 `Request` 가 아니면 `TypeError`(부르는 쪽 실수 — 글이 들어 있지 않은 문장).** 글이 이상해서 생기는 예외는 없다(`text` 가 글이 아니거나 비었거나 너무 길면 그 상태로 닫고, 읽다가 뜻밖의 일이 생겨도 '못 읽음' 으로 닫는다)."""
    if type(request) is not req.Request:
        raise TypeError("요청서는 build_request 가 만든 것이어야 해요")
    if not isinstance(text, str):
        return _closed(STATUS_NOT_TEXT, request)
    if not text.strip():
        return _closed(STATUS_EMPTY, request)
    if len(text) > MAX_ANSWER_CHARS:
        return _closed(STATUS_TOO_LONG, request)
    try:
        return _read(text, request, profile, _paths(local_paths))
    except Exception:
        return _closed(STATUS_UNREADABLE, request)


__all__ = [
    "Block", "CLEANED_LABELS", "Cleaned", "Counts", "GATE_LABELS", "GateFinding", "HEALTH_UNIT_MAX", "MAX_ANSWER_CHARS", "MAX_HEALTH_UNITS", "MAX_QUOTE_DEPTH", "MIN_QUOTE_CHARS", "NOTE_KINDS", "Note",
    "ORG_SUFFIXES", "PROPOSAL_LABELS", "Part", "Proposal", "Reading", "SHAPE_KINDS", "STATUSES", "STATUS_EMPTY", "STATUS_NOT_TEXT", "STATUS_OK", "STATUS_TOO_LONG", "STATUS_UNREADABLE", "ShapeIssue",
    "TITLE_SUFFIXES", "fold", "health_pieces", "health_stop", "name_phrases", "quoted_texts", "read_answer",
]
