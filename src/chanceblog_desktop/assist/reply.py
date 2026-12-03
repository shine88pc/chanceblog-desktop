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
  · 읽은 글은 해석하거나 렌더링하지 않고 글자 그대로 담는다 — 날 HTML 태그·`javascript:` 링크·마크다운 링크는 걷지도 표시하지도 않는다(관문이 신호를 주지 않는 것은 화면과 글에 넣는 길의 점검 몫, D-1118 ⑪).
"""
from __future__ import annotations

import bisect
import dataclasses
import re

from ..content import quality_rules as rules
from ..service.reply_gate import check_ai_reply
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
    `text` 는 관문에 넘긴 글이자 걸림 위치의 기준(repr 에 없다)·`verdict` 는 관문 판정(`quality_rules.ReplyVerdict`)·`cleaned` 는 이 덩어리에서 걷은 것·`issues` 는 모양 문제·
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


# ---- 관문 -------------------------------------------------------------------------------------------------------------------------------
def _failed_verdict(text):
    """관문이 돌지 못했다 — 막힘으로 닫는다(실패 닫힘)."""
    finding = rules.make_finding(rules.CODE_NOT_TEXT, "gate_failed", rules.CODE_LABELS[rules.CODE_NOT_TEXT], 0, 0, 1)
    return rules.make_verdict([finding], len(text), 0)


def _check(text, kind, target, request, profile, paths):
    try:
        return check_ai_reply(text, kind=kind, profile=profile, forbidden=request.forbidden, experience_given=bool(request.facts), user_sentences=request.facts,
                              local_paths=paths, grounded_numbers=request.materials_text, target_chars=target)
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
        if not _has_leak(_check(picked[index], kind, target, request, profile, paths)):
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
    "Block", "CLEANED_LABELS", "Cleaned", "Counts", "MAX_ANSWER_CHARS", "NOTE_KINDS", "Note", "PROPOSAL_LABELS", "Part", "Proposal", "Reading", "SHAPE_KINDS", "STATUSES",
    "STATUS_EMPTY", "STATUS_NOT_TEXT", "STATUS_OK", "STATUS_TOO_LONG", "STATUS_UNREADABLE", "ShapeIssue", "read_answer",
]
