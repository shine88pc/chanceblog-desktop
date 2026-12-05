"""AI 제안을 글에 합치고 비교해 보이는 순수 계산 — 소제목 읽기·화면 쪽 닫힘 점검·합치기·좌우 비교 줄(구현 갈래 AI-1c, 결정 D-1130 이후). Qt·`assist/`·`service/` 를 가져오지 않는다.

이 파일이 하는 일(모두 문자열 계산이라 시계·파일·접속·무작위가 없고, 같은 입력은 늘 같은 결과다):
  · `scan_blocks`/`headings_of` — 글을 블록(소제목·문단·목록·인용·코드)으로 읽는다. **점검표(`content/quality.py` 의 `_blocks`·`_plain_headings`)와 같은 규칙**이다: ATX `#`~`######` 소제목, 네이버 평문은 한 줄짜리 짧은 문단을
    소제목으로 어림(제목 길이 상한 이하·평서문 끝 아님), Pages·Blogger 는 늘 마크다운. 비공개 함수를 가져오지 않고 같은 규칙을 구현했고, `tests/test_ui_assist_merge.py` 가 `assess(...)` 의 소제목 수와 맞대 본다.
    블록마다 원문 안 위치(시작·끝)를 함께 돌려줘서 합칠 때 **건드리지 않은 글은 바이트 그대로** 남는다.
  · `screen_problems` — AI 가 쓴 글이 화면과 글에 들어가기 전에 한 번 더 막는다: 날 HTML 태그·위험 스킴·마크다운 링크와 그림·주소. 관문(AI-4)은 이런 것을 신호 없이 통과시키므로(D-1118 ⑪) 화면 몫이다. 날 글자로만 보이고 '정화했다' 고 말하지 않는다.
    비밀·경로·번호·연락처 모양(`assist/request.check_user_text`)은 이 파일이 `assist/` 를 가져올 수 없어서 어댑터가 `secret_check` 로 건넨다.
  · `merge` — 고른 제안(`Piece`)을 글에 합친다. `length`·`free` 는 대상 소제목 구역의 마지막 블록 뒤(소제목 없음 = 맨 앞 구역)에 새 문단들, `intro` 는 첫 문단 블록을 **교체**, `structure` 는 새 소제목과 문단을 글 **끝에** 덧붙임(자리를 알 수 없다 — 알려진 한계),
    `title` 은 고른 후보 하나, `timing` 은 지원하지 않는다(참고용). 대상 소제목을 못 찾으면 그 제안은 합칠 곳이 없다. 소제목 이름 비교는 NFC·공백·따옴표·괄호·대소문자를 접어서 한다(`fold_name`).
  · `diff_rows` — 합치기 전·후 글을 블록 단위로 맞대어 좌우 비교 줄을 만든다. 안 바뀐 긴 구간은 한 줄로 접고, 더한·새로 쓴 블록에는 어느 제안인지(번호)를 붙인다. 입력 크기에 선형에 가깝다(되풀이 모양 글에서도 제곱 시간이 되지 않는다).

글(원문)은 어떤 값의 `repr` 에도 들어 있지 않다. 입력이 모양에 맞지 않으면 ValueError 를 내고 그 문장에는 글이 없다.
"""
from __future__ import annotations

import dataclasses
import re
import unicodedata
from bisect import bisect_left
from typing import NamedTuple

# ---- 종류 이름 — 점검표(`content/quality.py` 의 KIND_*)·요청서(`assist/request.py` 의 IMP_*)와 같은 값이다(시험이 견준다) -------------------------------
KIND_NAVER, KIND_PAGES, KIND_BLOGGER = "naver", "pages", "blogger"
KINDS = (KIND_NAVER, KIND_PAGES, KIND_BLOGGER)
PIECE_LENGTH, PIECE_INTRO, PIECE_STRUCTURE, PIECE_TITLE, PIECE_TIMING, PIECE_FREE = "length", "intro", "structure", "title", "timing", "free"
PIECE_KINDS = (PIECE_LENGTH, PIECE_INTRO, PIECE_STRUCTURE, PIECE_TITLE, PIECE_TIMING, PIECE_FREE)

PROBLEM_MARKUP, PROBLEM_SECRET = "markup", "secret"          # 화면 막힘 이유 — 종류만(값은 어디에도 없다)
PROBLEM_KINDS = (PROBLEM_MARKUP, PROBLEM_SECRET)

SKIP_NOWHERE = "nowhere"            # 대상 소제목을 글에서 찾지 못했다
SKIP_UNSUPPORTED = "unsupported"    # 아직 글에 넣지 않는 종류(시기)
SKIP_EMPTY = "empty"                # 넣을 글이 없다
SKIP_BLOCKED = "blocked"            # 화면 막힘이 걸린 제안
SKIP_CONFLICT = "conflict"          # 같은 자리를 다른 제안이 이미 고쳤다
SKIP_NO_CHOICE = "no_choice"        # 제목 후보를 고르지 않았다
SKIP_REASONS = (SKIP_NOWHERE, SKIP_UNSUPPORTED, SKIP_EMPTY, SKIP_BLOCKED, SKIP_CONFLICT, SKIP_NO_CHOICE)

ROW_SAME, ROW_FOLDED, ROW_ADDED, ROW_NEW, ROW_BEFORE = "same", "folded", "added", "new", "before"
ROW_KINDS = (ROW_SAME, ROW_FOLDED, ROW_ADDED, ROW_NEW, ROW_BEFORE)
FOLD_OVER = 2                       # 안 바뀐 블록이 이보다 많이 이어지면 한 줄로 접는다(1–2 블록은 그대로 보여 위치를 짐작하게 한다)
DEFAULT_LEVEL = 2                   # 마크다운 글에 소제목을 새로 달 때 기본 단계(글에 소제목이 있으면 마지막 소제목의 단계를 따른다)

MAX_MARK_RUN = 30                   # `content/quality.MAX_MARK_RUN` 과 같은 값 — 결합 글자가 이만큼 넘게 이어진 곳은 넘는 글자를 버리고 읽는다(정규화가 제곱 시간이 되지 않게)

# ---- 점검표와 같은 규칙에 쓰는 정규식(같은 모양 — 시험이 소제목 수를 맞대 본다) ---------------------------------------------------------------------
_ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*))?$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|" + chr(0x7E) + r"{3,})[^\n]*$")          # 물결 글자는 소스에 직접 쓰지 않는다(`re.escape` 도 안 쓴다 — 점검표 규칙과 정규식 글자까지 같아야 시험이 같은 값으로 본다)
_RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_QUOTE = re.compile(r"^ {0,3}>[ ]?")
_BULLET = re.compile(r"^ *(?:[-*+•ㆍ▪○●□■▶✔])[ \t]+\S")
_ORDERED_FIRST = re.compile(r"^ *1[.)][ \t]+\S")
_ORDERED = re.compile(r"^ *\d{1,9}[.)][ \t]+\S")
_MARK = re.compile(r"^ *(?:[-*+•ㆍ▪○●□■▶✔]|\d{1,9}[.)])[ \t]+")
_DECLARATIVE_END = re.compile(r"[.!。！…][\"'”’」』)\]]*$")
_EOL = re.compile(r"\r\n|\r|\n")
_MARK_CATEGORIES = ("Mn", "Mc", "Me")
_MARK_CANDIDATE = re.compile(r"[^\w\s]{%d}" % (MAX_MARK_RUN + 1))
_INVISIBLE_CODES = (0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, (0x180B, 0x180E), (0x200B, 0x200F), (0x2060, 0x2064), (0x206A, 0x206F), 0x3164, (0xFE00, 0xFE0F), 0xFEFF, 0xFFA0, 0xE0001, (0xE0020, 0xE007F))      # `check/garbage.py` 의 보이지 않는 글자 목록과 같다(시험이 견준다)


def _class(codes):
    parts = []
    for item in codes:
        parts.append(f"\\U{item[0]:08x}-\\U{item[1]:08x}" if isinstance(item, tuple) else f"\\U{item:08x}")
    return "".join(parts)


_INVISIBLE = re.compile("[" + _class(_INVISIBLE_CODES) + "]")
_STRIP = re.compile("[" + _class(_INVISIBLE_CODES) + r"\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f‪-‮⁦-⁩" + "]")        # 화면 막힘 점검에서 낱말 사이에 끼워 숨기는 글자(보이지 않는 글자·제어 문자·방향 표시)를 걷는다
_NAME_NOISE = re.compile(r"[\s「」'\"“”‘’()（）\[\]]+")                                 # `assist/reply.py` 가 소제목 이름을 비교할 때 지우는 글자와 같다(요청서가 '아는 소제목' 으로 읽은 것이 합칠 때도 같은 소제목이게)


def _cap_marks(text):
    """결합 글자가 `MAX_MARK_RUN` 개를 넘게 이어진 곳에서 넘는 글자를 뺀 글 — 그런 곳이 없으면 같은 글. 점검표의 같은 일(`_trim_marks`)과 같다."""
    if text.isascii() or not _MARK_CANDIDATE.search(text):
        return text
    kept, run, dropped = [], 0, False
    for char in text:
        if unicodedata.category(char) in _MARK_CATEGORIES:
            run += 1
            if run > MAX_MARK_RUN:
                dropped = True
                continue
        else:
            run = 0
        kept.append(char)
    return "".join(kept) if dropped else text


def _squeeze(parts):
    return " ".join(" ".join(parts).split())


def _atx_text(rest):
    if not rest:
        return ""
    text = rest.rstrip(" \t")
    without = text.rstrip("#")
    if len(without) < len(text) and without.endswith((" ", "\t")):
        text = without.rstrip(" \t")
    return text


def _item(line):
    return bool(_BULLET.match(line) or _ORDERED.match(line))


def _starts_block(line):
    return bool(_FENCE.match(line) or _ATX.match(line) or _RULE.match(line) or _QUOTE.match(line) or _BULLET.match(line) or _ORDERED_FIRST.match(line))


def _size(value):
    """`repr` 용 길이 — 글·튜플이 아닌 잘못된 값이 와도 예외를 내지 않는다(값 모양은 `Piece` 가 따로 거절한다)."""
    try:
        return len(value)
    except TypeError:
        return 0


# ---- 값 --------------------------------------------------------------------------------------------------------------------------------
class Block(NamedTuple):
    """글 안의 블록 하나 — `kind`(heading·paragraph·list·quote·fence)·`text`(줄을 한 칸으로 이은 글, 소제목·목록은 표시를 뗀 글)·원문 안 `start`~`end`(마지막 줄의 줄바꿈 글자 앞까지)·줄 수·소제목 단계(`#` 개수, 평문 소제목은 0)."""
    kind: str
    text: str
    start: int
    end: int
    lines: int
    level: int = 0

    def __repr__(self):
        return f"Block({self.kind}, {self.start}-{self.end}, lines={self.lines}, level={self.level})"


class Line(NamedTuple):
    """제안 안의 줄 하나 — 문단(`is_list` 거짓) 또는 목록 한 항목."""
    text: str
    is_list: bool = False

    def __repr__(self):
        return f"Line(chars={_size(self.text)}, is_list={self.is_list})"


class Section(NamedTuple):
    """소제목 하나(또는 맨 앞 — `heading` 이 빈 글) 아래에 더할 줄들."""
    heading: str
    lines: tuple

    def __repr__(self):
        return f"Section(heading_chars={_size(self.heading)}, lines={_size(self.lines)})"


@dataclasses.dataclass(frozen=True, repr=False)
class Piece:
    """AI 제안 하나를 합치기 쉬운 값으로 옮긴 것 — 어댑터가 `assist.reply.Proposal` 에서 만든다(이 파일은 `assist/` 를 모른다).
    `number` 는 보완 번호·`kind` 는 `PIECE_KINDS`·`sections` 는 더할 곳과 줄들(제목 후보면 비어 있다)·`titles` 는 제목 후보 줄들·`problems` 는 화면 막힘 종류들(`PROBLEM_*`, 비어 있어야 글에 넣을 수 있다)."""
    number: int
    kind: str
    sections: tuple = ()
    titles: tuple = ()
    problems: tuple = ()

    def __post_init__(self):
        if type(self.number) is not int or self.number < 0:
            raise ValueError("보완 번호는 0 이상의 정수여야 한다")
        if self.kind not in PIECE_KINDS:
            raise ValueError("모르는 제안 종류다")
        if not isinstance(self.sections, tuple) or not all(isinstance(item, Section) and isinstance(item.heading, str) and isinstance(item.lines, tuple)
                                                           and all(isinstance(line, Line) and isinstance(line.text, str) for line in item.lines) for item in self.sections):
            raise ValueError("더할 곳(sections)이 모양에 맞지 않는다")
        if not isinstance(self.titles, tuple) or not all(isinstance(item, str) for item in self.titles):
            raise ValueError("제목 후보(titles)는 글 튜플이어야 한다")
        if not isinstance(self.problems, tuple) or not all(item in PROBLEM_KINDS for item in self.problems):
            raise ValueError("화면 막힘(problems)이 모양에 맞지 않는다")

    def texts(self):
        """제안이 담은 글 전부(소제목 이름·문단·목록 항목·제목 후보) — 화면 막힘 점검에 넘길 재료."""
        found = []
        for section in self.sections:
            if section.heading:
                found.append(section.heading)
            found.extend(line.text for line in section.lines)
        found.extend(self.titles)
        return tuple(found)

    def __repr__(self):
        return f"Piece(number={self.number}, kind={self.kind}, sections={_size(self.sections)}, titles={_size(self.titles)}, problems={self.problems})"


@dataclasses.dataclass(frozen=True, repr=False)
class Merged:
    """합친 결과 — `body`(합친 본문)·`title`(고른 제목, 안 골랐으면 None)·`applied`(넣은 제안 번호들)·`skipped`(`((번호, 이유), …)`, 이유는 `SKIP_*`)·
    `spans`(고친 곳마다 `(합친 글 안 시작, 끝, 옛 글 안 시작, 끝, 제안 번호)` — 옛 글의 그 구간을 합친 글의 그 구간으로 바꾼 것)·`tags`(더한 블록의 글과 제안 번호 짝 — 좌우 비교가 어느 제안인지 붙이는 데 쓴다)."""
    body: str
    title: object
    applied: tuple
    skipped: tuple
    spans: tuple
    tags: tuple

    def __repr__(self):
        return f"Merged(chars={_size(self.body)}, title={'yes' if self.title is not None else 'no'}, applied={self.applied}, skipped={self.skipped})"


class Row(NamedTuple):
    """좌우 비교의 줄 하나 — `kind`(`ROW_*`)·`text`(블록 글, 접힌 줄은 빈 글)·`count`(접힌 줄의 블록 수)·`number`(어느 제안이 더했나 — 모르면 0)."""
    kind: str
    text: str = ""
    count: int = 0
    number: int = 0

    def __repr__(self):
        return f"Row({self.kind}, chars={_size(self.text)}, count={self.count}, number={self.number})"


@dataclasses.dataclass(frozen=True, repr=False)
class Diff:
    """좌우 비교 — `left`(지금 글 줄들)·`right`(보완한 글 줄들)·`changed`(달라진 곳이 있나)·`added`(더한 블록 수)·`replaced`(바뀐 블록 수)."""
    left: tuple
    right: tuple
    changed: bool
    added: int
    replaced: int

    def __repr__(self):
        return f"Diff(left={_size(self.left)}, right={_size(self.right)}, changed={self.changed}, added={self.added}, replaced={self.replaced})"


# ---- 글 읽기 ---------------------------------------------------------------------------------------------------------------------------
def _check_text(value, what):
    if not isinstance(value, str):
        raise ValueError(f"{what} 은 글이어야 한다")


def _check_kind(kind, title_limit):
    if kind not in KINDS:
        raise ValueError("글 종류는 naver·pages·blogger 중 하나여야 한다")
    if kind == KIND_NAVER and (type(title_limit) is not int or title_limit < 1):
        raise ValueError("네이버 글은 제목 길이 상한(1 이상의 정수)이 있어야 소제목을 어림할 수 있다")


def _raw_lines(text):
    """(줄 글, 시작, 끝) 목록 — 줄바꿈은 CRLF·CR·LF 뿐이다(점검표와 같다). 끝은 줄바꿈 글자 앞."""
    found, start = [], 0
    for match in _EOL.finditer(text):
        found.append((text[start:match.start()], start, match.start()))
        start = match.end()
    found.append((text[start:], start, len(text)))
    return found


def scan_blocks(body, kind, title_limit=None):
    """글을 블록으로 읽는다 → `Block` 튜플. 점검표(`content/quality.py` 의 `_blocks` + 네이버 평문의 `_plain_headings`)와 같은 규칙이다 — 글이 비었거나(보이지 않는 글자뿐 포함) 블록이 없으면 빈 튜플.
    `kind` 는 naver·pages·blogger, `title_limit` 은 네이버 평문 소제목 어림의 제목 길이 상한(네이버만 필요). 글이 아니거나 종류가 틀리면 ValueError. 줄 수에 선형이다."""
    _check_text(body, "본문")
    _check_kind(kind, title_limit)
    if not _INVISIBLE.sub("", body).strip():
        return ()
    raw = _raw_lines(body)
    lines = [_cap_marks(item[0]) for item in raw]
    size, out, markdown, i = len(lines), [], False, 0
    while i < size:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        fence = _FENCE.match(line)
        if fence:
            char, width = fence.group(1)[0], len(fence.group(1))
            j, inner = i + 1, []
            while j < size and not (set(lines[j].strip()) == {char} and len(lines[j].strip()) >= width):
                inner.append(lines[j])
                j += 1
            if inner:
                out.append(Block("fence", _squeeze(inner), raw[i][1], raw[min(j, size - 1)][2], len(inner)))
            i = j + 1
            continue
        if _RULE.match(line):
            i += 1
            continue
        atx = _ATX.match(line)
        if atx:
            content = _atx_text(atx.group(2)).strip()
            if content:
                out.append(Block("heading", content, raw[i][1], raw[i][2], 1, len(atx.group(1))))
                markdown = True
            i += 1
            continue
        if _QUOTE.match(line):
            j, inner = i, []
            while j < size and _QUOTE.match(lines[j]):
                inner.append(_QUOTE.sub("", lines[j], count=1))
                j += 1
            out.append(Block("quote", _squeeze(inner), raw[i][1], raw[j - 1][2], len(inner)))
            i = j
            continue
        if _BULLET.match(line) or _ORDERED_FIRST.match(line):
            j, region, last = i, [], i
            while j < size:
                row = lines[j]
                if not row.strip():
                    k = j
                    while k < size and not lines[k].strip():
                        k += 1
                    if k < size and (_item(lines[k]) or lines[k].startswith("  ")) and not _RULE.match(lines[k]):
                        j = k
                        continue
                    break
                if (_item(row) or row.startswith("  ")) and not (_RULE.match(row) and not row.startswith("  ")):
                    region.append(_MARK.sub("", row, count=1))
                    last = j
                    j += 1
                    continue
                break
            out.append(Block("list", _squeeze(region), raw[i][1], raw[last][2], len(region)))
            i = j
            continue
        j, paragraph = i + 1, [line]
        while j < size and lines[j].strip() and not _starts_block(lines[j]):
            paragraph.append(lines[j])
            j += 1
        out.append(Block("paragraph", _squeeze(paragraph), raw[i][1], raw[j - 1][2], len(paragraph)))
        i = j
    if kind == KIND_NAVER and not markdown:                          # Pages·Blogger 글은 늘 마크다운이라 소제목을 어림하지 않는다
        out = [Block("heading", item.text, item.start, item.end, 1) if item.kind == "paragraph" and item.lines == 1 and len(item.text) <= title_limit and not _DECLARATIVE_END.search(item.text) else item
               for item in out]
    return tuple(out)


def headings_of(body, kind, title_limit=None):
    """글의 소제목 이름들(차례대로) — 점검표의 소제목 수(`assess(...).result(STRUCTURE).measure("headings")`)와 개수·순서가 같다. 소제목을 만드는 쪽(요청서 재료)과 합치는 쪽이 이 함수 하나를 쓴다."""
    return tuple(item.text for item in scan_blocks(body, kind, title_limit) if item.kind == "heading")


def fold_name(name):
    """소제목 이름을 비교하려고 접은 글 — 공백·따옴표·괄호를 지우고 대소문자를 합친 뒤(`assist/reply.py` 가 '아는 소제목' 을 가리는 접기와 같다) 결합 글자 상한을 걸고 NFC 로 모은다.
    접은 글은 AI-1b 접기의 결과에서만 나오므로 **AI-1b 가 같다고 본 두 이름은 여기서도 같다**(요청서가 아는 소제목으로 읽은 것이 합칠 때 다른 소제목이 되지 않는다) — 거기에 한글 NFC/NFD 차이까지 같게 본다."""
    _check_text(name, "이름")
    return unicodedata.normalize("NFC", _cap_marks(_NAME_NOISE.sub("", name).casefold()))


# ---- 화면 쪽 닫힘 점검 -----------------------------------------------------------------------------------------------------------------
def _spaced(word):
    return r"\s*".join(re.escape(char) for char in word)


_HTML = re.compile(r"<[a-z/!]")
_LINK = re.compile(r"\]\s*\(|\]\[|\]:")                                        # `](`·`] (`·`]` 줄바꿈 `(`·`][`·`]:` — 대괄호 안이 어떤 모양이든(겹쳐도·이스케이프해도·코드 조각이 끼어도) 링크나 링크 정의가 이어질 수 있는 자리를 줄 어디서든 본다
                                                                               # (예전 `\[[^\[\]\n]*\]` 와 `^ {0,3}\[…\]:` 정규식은 안쪽 대괄호·인용/목록 표지 뒤의 정의를 놓쳤다 — 독립 검증 S 의 F-S2. 해롭지 않은 `[참고]: 내용` 도 막는다 = 알려진 한계)
_URL = re.compile(r"(?<![a-z0-9])(?:(?:https?|ftp)\s*:\s*/\s*/|www\s*\.)")
_SCHEME = re.compile(r"(?<![a-z0-9])(?:" + "|".join(_spaced(word) for word in ("javascript", "vbscript", "data")) + r")\s*:")


def _fold_text(text):
    """점검용으로 접은 글 — 결합 글자 상한·NFKC(전각→반각)·숨기는 글자 걷기·소문자. 접은 글은 점검에만 쓰고 보여 주지 않는다."""
    return _STRIP.sub("", unicodedata.normalize("NFKC", _cap_marks(text))).casefold()


def screen_problems(text, secret_check=None):
    """AI 가 쓴 글(제안의 모든 줄을 줄바꿈으로 이은 글)이 화면과 글에 들어가면 안 되는 종류들 → 튜플(겹치지 않게·`PROBLEM_MARKUP` 먼저). 값은 되풀이하지 않는다.
    `markup`: 날 HTML 태그(`<` 다음 영문자·`/`·`!`)·위험 스킴(`javascript:`·`vbscript:`·`data:` — 대소문자·공백·숨기는 글자·전각을 접어서)·마크다운 링크와 그림·링크 정의(대괄호 안이 겹치거나 이스케이프돼도 줄 어디서든 `](`·`] (`·`][`·`]:` 자리를 본다)·주소(`http(s)://`·`ftp://`·`www.`).
    `secret`: 어댑터가 건넨 `secret_check(text) -> bool` 이 참(비밀·경로·번호·연락처·보이지 않는 글자 모양)이거나 점검이 예외를 내면 — 실패 닫힘. 글이 아니면 ValueError."""
    _check_text(text, "글")
    found = []
    folded = _fold_text(text)
    if _HTML.search(folded) or _SCHEME.search(folded) or _URL.search(folded) or _LINK.search(folded):          # 링크 모양은 `](`·`][`·`]:` 자리가 글에 그대로 있어야 하므로(이스케이프한 `\]` 는 그 자리를 가리지 못한다) 이스케이프를 걷지 않고 본다
        found.append(PROBLEM_MARKUP)
    if secret_check is not None:
        try:
            risky = bool(secret_check(text))
        except Exception:
            risky = True
        if risky:
            found.append(PROBLEM_SECRET)
    return tuple(found)


# ---- 합치기 ----------------------------------------------------------------------------------------------------------------------------
class _Edit(NamedTuple):
    start: int
    end: int
    text: str
    number: int
    order: int


def _clash(found, replaced, inserted):
    """새 고침들이 이미 받아들인 고침과 겹치나 — 끼우기(너비 0)끼리는 겹치지 않고(같은 자리면 번호 차례다), 바꾸기 구간 안쪽에 끼우거나 바꾸기끼리 겹치면 겹친다.
    바꾸기는 도입부 제안 하나뿐이라 `replaced` 는 늘 짧다 — 끼우기가 아무리 많아도 일의 양은 고침 수에 비례한다."""
    for item in found:
        if item.start == item.end:
            if any(first < item.start < last for first, last in replaced):
                return True
        elif any(first < item.end and item.start < last for first, last in replaced) or any(item.start < spot < item.end for spot in inserted):
            return True
    return False


def _compose(lines, nl):
    """줄들을 글로 — 문단은 빈 줄 하나로 가르고 이어지는 목록 항목은 `- ` 로 한 덩어리."""
    parts, run = [], []
    for line in lines:
        text = line.text.strip()
        if not text:
            continue
        if line.is_list:
            run.append("- " + _EOL.sub(" ", text))                  # 목록 항목은 한 줄 — 안에 줄바꿈이 있으면 한 칸으로
            continue
        text = _EOL.sub(nl, text)                                   # 문단 안 줄바꿈도 글의 줄바꿈 모양으로(CRLF 글에 LF 가 섞이지 않게)
        if run:
            parts.append(nl.join(run))
            run = []
        parts.append(text)
    if run:
        parts.append(nl.join(run))
    return (nl + nl).join(parts)


class _Context:
    def __init__(self, body, kind, title_limit):
        self.body, self.kind = body, kind
        self.blocks = scan_blocks(body, kind, title_limit)
        found = _EOL.search(body)
        self.nl = found.group(0) if found else "\n"
        self.blank = not body.strip()
        marked = [item for item in self.blocks if item.kind == "heading" and item.level]
        self.markdown_like = kind != KIND_NAVER or bool(marked)
        self.level = marked[-1].level if marked else DEFAULT_LEVEL
        self.front_end, self.sections, self.intro = None, {}, None
        current, seen_heading = None, False
        for block in self.blocks:
            if block.kind == "heading":
                seen_heading = True
                key = fold_name(block.text)
                if key in self.sections:                             # 이름이 같은 소제목이 또 나오면 처음 것이 구역을 갖고, 뒤 것 아래 글은 어느 구역에도 넣지 않는다
                    current = None
                else:
                    self.sections[key] = block.end
                    current = key
                continue
            if self.intro is None and block.kind == "paragraph":
                self.intro = block
            if not seen_heading:
                self.front_end = block.end
            elif current is not None:
                self.sections[current] = block.end

    def reason(self, piece):
        if piece.problems:
            return SKIP_BLOCKED
        kind = piece.kind
        if kind == PIECE_TIMING:
            return SKIP_UNSUPPORTED
        if kind == PIECE_TITLE:
            return "" if any(item.strip() for item in piece.titles) else SKIP_EMPTY
        if not any(line.text.strip() for section in piece.sections for line in section.lines):
            return SKIP_EMPTY
        if kind in (PIECE_LENGTH, PIECE_FREE):
            for section in piece.sections:
                if section.heading != "" and fold_name(section.heading) not in self.sections:
                    return SKIP_NOWHERE
        elif kind == PIECE_STRUCTURE and not all(" ".join(section.heading.split()) for section in piece.sections):
            return SKIP_EMPTY
        return ""

    def _front(self, text, number, order):
        nl = self.nl
        if self.front_end is not None:
            return _Edit(self.front_end, self.front_end, nl + nl + text, number, order)
        if self.blocks:
            first = self.blocks[0].start
            return _Edit(first, first, text + nl + nl, number, order)
        return self._tail(text, number, order)

    def _tail(self, text, number, order):
        nl = self.nl
        if self.blocks:
            last = self.blocks[-1].end
            return _Edit(last, last, nl + nl + text, number, order)
        end = len(self.body)
        return _Edit(end, end, text if self.blank else nl + nl + text, number, order)

    def _heading_line(self, name):
        name = " ".join(name.split())
        return "#" * self.level + " " + name if self.markdown_like else name

    def edits(self, piece, order):
        nl, number = self.nl, piece.number
        if piece.kind in (PIECE_LENGTH, PIECE_FREE):
            found = []
            for section in piece.sections:
                text = _compose(section.lines, nl)
                if not text:
                    continue
                if section.heading == "":
                    found.append(self._front(text, number, order))
                else:
                    end = self.sections[fold_name(section.heading)]
                    found.append(_Edit(end, end, nl + nl + text, number, order))
            return found
        if piece.kind == PIECE_INTRO:
            text = (nl + nl).join(item for item in (_compose(section.lines, nl) for section in piece.sections) if item)
            if self.intro is not None:
                return [_Edit(self.intro.start, self.intro.end, text, number, order)]
            return [self._front(text, number, order)]
        if piece.kind == PIECE_STRUCTURE:
            parts = []
            for section in piece.sections:
                body = _compose(section.lines, nl)
                parts.append(self._heading_line(section.heading) + (nl + nl + body if body else ""))
            return [self._tail((nl + nl).join(parts), number, order)]
        return []


def _check_pieces(picks):
    try:
        items = tuple(picks)
    except TypeError:
        raise ValueError("합칠 제안은 Piece 의 목록이어야 한다") from None
    if not all(isinstance(item, Piece) for item in items):
        raise ValueError("합칠 제안은 Piece 여야 한다")
    return items


def blocked_reason(body, piece, *, kind, title_limit=None):
    """이 제안을 지금 글에 합칠 수 있나 → 합칠 수 있으면 빈 글, 아니면 이유(`SKIP_*`). 화면이 제안 선택 상자를 막고 이유를 보일 때 쓴다(글은 바꾸지 않는다)."""
    _check_text(body, "본문")
    _check_kind(kind, title_limit)
    if not isinstance(piece, Piece):
        raise ValueError("제안은 Piece 여야 한다")
    return _Context(body, kind, title_limit).reason(piece)


def merge(body, picks, *, kind, title_limit=None, choices=None):
    """고른 제안들을 글에 합친다 → `Merged`. 제안은 번호 차례로 합치고, 합칠 수 없는 제안(이유 `SKIP_*`)은 건너뛰고 알린다 — 일부만 합치는 일은 없다(제안 하나는 모두 합치거나 아무것도 합치지 않는다).
    `choices` 는 `{제안 번호: 제목 후보 순번}` — 제목 제안은 후보를 골라야 하고 기본값은 없다. 건드리지 않은 글은 한 바이트도 바뀌지 않고, 새로 들어가는 줄바꿈은 글의 줄바꿈 모양(CRLF·LF)을 따른다."""
    _check_text(body, "본문")
    _check_kind(kind, title_limit)
    ordered = sorted(_check_pieces(picks), key=lambda item: item.number)
    context = _Context(body, kind, title_limit)
    edits, applied, skipped, title = [], [], [], None
    replaced, inserted = [], []                                      # 받아들인 바꾸기 구간들과 끼운 자리들 — 겹침 점검용
    for order, piece in enumerate(ordered):
        number = piece.number
        reason = context.reason(piece)
        if reason:
            skipped.append((number, reason))
            continue
        if piece.kind == PIECE_TITLE:
            index = (choices or {}).get(number)
            if type(index) is not int or not 0 <= index < len(piece.titles) or not piece.titles[index].strip():
                skipped.append((number, SKIP_NO_CHOICE))
                continue
            title = " ".join(piece.titles[index].split())             # 제목은 한 줄 — 안의 줄바꿈·연속 공백은 한 칸으로
            applied.append(number)
            continue
        found = context.edits(piece, order)
        if _clash(found, replaced, inserted):
            skipped.append((number, SKIP_CONFLICT))
            continue
        edits.extend(found)
        for item in found:
            if item.start == item.end:
                inserted.append(item.start)
            else:
                replaced.append((item.start, item.end))
        applied.append(number)
    merged, spans = [], []
    cursor, size = 0, 0
    for index, item in sorted(enumerate(edits), key=lambda pair: (pair[1].start, pair[1].end, pair[1].order, pair[0])):
        merged.append(body[cursor:item.start])
        size += item.start - cursor
        merged.append(item.text)
        spans.append((size, size + len(item.text), item.start, item.end, item.number))
        size += len(item.text)
        cursor = item.end
    merged.append(body[cursor:])
    result = "".join(merged)
    tags = []
    for out_start, out_end, _old_start, _old_end, number in spans:
        for block in scan_blocks(result[out_start:out_end], KIND_PAGES):
            tags.append((block.text, number))
    return Merged(result, title, tuple(applied), tuple(skipped), tuple(spans), tuple(tags))


# ---- 좌우 비교 -------------------------------------------------------------------------------------------------------------------------
def _lis(values):
    """엄격하게 늘어나는 가장 긴 부분열의 자리(앞에서부터) — 참을성 정렬, n log n."""
    tails, tail_at, previous = [], [], [-1] * len(values)
    for index, value in enumerate(values):
        slot = bisect_left(tails, value)
        if slot > 0:
            previous[index] = tail_at[slot - 1]
        if slot == len(tails):
            tails.append(value)
            tail_at.append(index)
        else:
            tails[slot] = value
            tail_at[slot] = index
    chain, index = [], tail_at[-1] if tail_at else -1
    while index != -1:
        chain.append(index)
        index = previous[index]
    chain.reverse()
    return chain


def _align(before, after):
    """블록 열쇠 두 목록에서 같은 것끼리 짝지은 자리 `[(i, j), …]`(오름차순). 앞·뒤에서 같은 것을 걷고, 두 쪽에 한 번씩만 나오는 블록을 닻으로 삼아 사이를 다시 맞춘다(참을성 비교).
    일의 양에 상한이 있어(`budget`) 되풀이 모양 글에서도 제곱 시간이 되지 않는다 — 상한을 넘으면 남은 사이는 통째로 바뀐 것으로 본다."""
    pairs, budget = [], 40 * (len(before) + len(after)) + 1000
    stack = [(0, len(before), 0, len(after))]
    while stack:
        a0, a1, b0, b1 = stack.pop()
        while a0 < a1 and b0 < b1 and before[a0] == after[b0]:
            pairs.append((a0, b0))
            a0 += 1
            b0 += 1
        tail = []
        while a0 < a1 and b0 < b1 and before[a1 - 1] == after[b1 - 1]:
            a1 -= 1
            b1 -= 1
            tail.append((a1, b1))
        pairs.extend(tail)
        if a0 == a1 or b0 == b1:
            continue
        budget -= (a1 - a0) + (b1 - b0)
        if budget < 0:
            continue
        in_after = {}
        for j in range(b0, b1):
            in_after.setdefault(after[j], []).append(j)
        in_before = {}
        for i in range(a0, a1):
            in_before.setdefault(before[i], []).append(i)
        anchors = [(i, in_after[key][0]) for key, found in in_before.items() if len(found) == 1 and len(in_after.get(key, ())) == 1 for i in found]
        if not anchors:
            continue
        anchors.sort()
        keep = [anchors[index] for index in _lis([j for _i, j in anchors])]
        previous_a, previous_b = a0, b0
        for i, j in keep:
            pairs.append((i, j))
            stack.append((previous_a, i, previous_b, j))
            previous_a, previous_b = i + 1, j + 1
        stack.append((previous_a, a1, previous_b, b1))
    pairs.sort()
    return pairs


def _display(text, block):
    return text[block.start:block.end].replace("\r\n", "\n").replace("\r", "\n")


def diff_rows(before, after, *, kind, title_limit=None, tags=None):
    """합치기 전 글(`before`)과 후 글(`after`)을 블록 단위로 맞댄 좌우 비교 → `Diff`. 같은 블록은 `ROW_SAME`(`FOLD_OVER` 개보다 많이 이어지면 양쪽 열에서 같은 수의 `ROW_FOLDED` 한 줄로), 더한 블록은 오른쪽 `ROW_ADDED`,
    바뀐 블록은 왼쪽 `ROW_BEFORE` 와 오른쪽 `ROW_NEW`. `tags` 는 `{블록 글: 제안 번호}`(`Merged.tags`) — 더하거나 새로 쓴 블록에 어느 제안인지(번호)를 붙인다. 글을 읽는 규칙은 `scan_blocks` 와 같다.
    같은 블록이 이어지는 구간은 양쪽 모두에서 이어질 때만 한 구간이다(한쪽에 더한 블록이 끼면 구간이 끊긴다) — 그래서 두 열의 접힌 줄이 늘 같은 자리에 같은 수로 나온다."""
    _check_text(before, "지금 글")
    _check_text(after, "보완한 글")
    table = dict(tags or {})
    old, new = scan_blocks(before, kind, title_limit), scan_blocks(after, kind, title_limit)
    pairs = _align([(item.kind, item.text) for item in old], [(item.kind, item.text) for item in new])
    left, right, run = [], [], []
    counts = {"added": 0, "replaced": 0}
    cursor = [0, 0]

    def flush():
        if len(run) > FOLD_OVER:
            left.append(Row(ROW_FOLDED, "", len(run)))
            right.append(Row(ROW_FOLDED, "", len(run)))
        else:
            for pair_i, pair_j in run:
                left.append(Row(ROW_SAME, _display(before, old[pair_i])))
                right.append(Row(ROW_SAME, _display(after, new[pair_j])))
        run.clear()

    def gap(i_end, j_end):
        i, j = cursor
        both = i < i_end and j < j_end
        for index in range(i, i_end):
            left.append(Row(ROW_BEFORE, _display(before, old[index])))
        for index in range(j, j_end):
            right.append(Row(ROW_NEW if both else ROW_ADDED, _display(after, new[index]), 0, table.get(new[index].text, 0)))
        counts["replaced" if both else "added"] += j_end - j
        cursor[0], cursor[1] = i_end, j_end

    for pair_i, pair_j in pairs:
        if not (run and pair_i == run[-1][0] + 1 and pair_j == run[-1][1] + 1):
            flush()
            gap(pair_i, pair_j)
        run.append((pair_i, pair_j))
        cursor[0], cursor[1] = pair_i + 1, pair_j + 1
    flush()
    gap(len(old), len(new))
    changed = any(item.kind in (ROW_BEFORE, ROW_ADDED, ROW_NEW) for item in left + right)
    return Diff(tuple(left), tuple(right), changed, counts["added"], counts["replaced"])


__all__ = ["Block", "DEFAULT_LEVEL", "Diff", "FOLD_OVER", "KINDS", "KIND_BLOGGER", "KIND_NAVER", "KIND_PAGES", "Line", "MAX_MARK_RUN", "Merged", "PIECE_FREE", "PIECE_INTRO", "PIECE_KINDS", "PIECE_LENGTH",
           "PIECE_STRUCTURE", "PIECE_TIMING", "PIECE_TITLE", "PROBLEM_KINDS", "PROBLEM_MARKUP", "PROBLEM_SECRET", "Piece", "ROW_ADDED", "ROW_BEFORE", "ROW_FOLDED", "ROW_KINDS", "ROW_NEW", "ROW_SAME", "Row",
           "SKIP_BLOCKED", "SKIP_CONFLICT", "SKIP_EMPTY", "SKIP_NOWHERE", "SKIP_NO_CHOICE", "SKIP_REASONS", "SKIP_UNSUPPORTED", "Section", "blocked_reason", "diff_rows", "fold_name", "headings_of", "merge",
           "scan_blocks", "screen_problems"]
