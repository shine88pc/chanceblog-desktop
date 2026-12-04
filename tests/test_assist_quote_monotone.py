"""AI-1b 따옴표 읽기 단조성 시험(결정 D-1118 12차 — 안전 독립 검증 S 최종 필수 1) — 새 따옴표 표지를 더해도 옛 읽기가 잡던 인용이 풀리지 않고 11차 걸림도 사라지지 않는다. 네트워크·시크릿·Qt 없이 돈다.

왜: 11차에 말을 옮기는 따옴표 «»·‹›·„“·〝〞 를 읽게 하면서 (A) 새 여는 표지가 곧은 따옴표의 닫는 짝을 먼저 먹거나 곧은 인용 안쪽에 닫히지 않은 채 열려 있어 옛 짝이 안 만들어지고 (B) `fold` 가 새 표지도 지워
안쪽 글자 수가 10 아래로 내려가, WIP10 에서 막히던 인용이 WIP11 에서 통과했다(관문을 통과하는 길). 12차는 인용 점검을 새 읽기(새 표·새 fold·새 재료 글)와 옛 읽기(옛 표·옛 fold·옛 재료 글)로 **각자 끝까지**
(줄마다 본 것·이어 본 것·합치기) 돌려 마지막에 합친다 — 이 시험이 그 구성을 못박는다. (처음 구성은 줄 하나 안에서 두 읽기를 합쳤는데, 여러 줄 답에서 합친 자리가 이어 본 글의 겹침 규칙과 부딪쳐 11차가 알리던 걸림이 통째 버려지는 경우가 있어
지금 구성으로 바꿨다 — `MultiLineMonotoneTest` 의 고정 반례.)

지키는 것:
  1) **읽기 둘** — `quoted_texts` 는 기본이 새 읽기(11차와 같다)이고 `reading=_OLD_READING` 이면 옛 읽기(10차와 같다). 새 표지가 줄 어디에 끼어도 옛 읽기의 짝은 그대로다.
  2) **단조(줄 하나)** — 고정 씨앗의 임의 줄에서 인용 걸림이 덮는 자리는 (10차 읽기 ∪ 11차 읽기)가 덮는 자리와 정확히 같다(옛 읽기가 덮던 자리를 잃지 않고 새 거짓 양성도 없다). 재료가 있어도 같다 — 각 읽기가 자기 fold·자기 재료 글로 견준다.
     `_quote_findings(view, grounds)` 를 읽기 없이 부르면 두 읽기를 줄마다 읽어 합친 걸림이다(검증 도구가 실제 관문의 줄 수준으로 재는 호출 — 읽기를 정하면 그 읽기 하나, `_extra_findings` 는 읽기를 정해 부른다).
  3) **단조(여러 줄 답)** — 이어 본 글까지 합친 `_extra_findings` 의 인용 걸림은 (11차의 길 ∪ 옛 읽기를 같은 길로 돌린 것)과 자리까지 같고, 11차·옛 읽기·10차의 걸림은 하나도 사라지지 않으며(합친 자리 하나에 든다), 옛 읽기가 더 잡은 것이 없으면 11차와 순서까지 같다.
     `read_answer` 가 알리는 걸림과 판정도 같다.
  4) **관문 전체(줄 하나)** — `read_answer` 줄 수준에서 옛 읽기가 막던 줄은 막힌다. 고정 반례(S1–S5·S10 과 통제)가 실제 `read_answer` 에서 막힌다·통과한다.
  5) 읽기마다 자기 fold 로 글자 수를 센다(옛 짝은 옛 fold — 새 표지를 지우면 9자로 줄어 놓치는 길이 없다, 새 짝은 새 fold — 옛 fold 로 세면 거짓 양성이 늘어난다).
  6) 두 읽기가 같은 곳을 다르게 읽어 걸림 자리가 겹치면 하나로 합친다(안쪽이 바깥에 들면 바깥·걸치면 합친 자리, 같은 읽기끼리의 겹침은 그대로). 되살린 것이 없으면 새 읽기의 걸림 그대로이고, 합친 결과는 입력 순서와 상관없이 같다.
  7) 새 닫는 표지(`»` `›` `〞`)는 안쪽의 닫히지 않은 열기를 건너뛰어 가장 가까운 짝에 닫는다(스택을 아래로 훑는다). 건강 단정 판정은 60자 넘는 긴 문장에서도 돈다.
  8) **선형 시간** — 시간이 아니라 실행한 줄 수로 센다(입력을 두 배씩 키울 때 두 배에 2.5배·여덟 배에 9배 안). 시간 비율은 부하에 흔들려 선형인 코드도 빨개졌다. 줄 수를 세는 도구 자체도 시험한다.
  9) **문서가 말하는 합치기의 한계** — 덮음 등식(12차 = 10차 ∪ 11차)은 이어 볼 줄이 없는 글에서만 맞고, 같은 읽기끼리 겹친 걸림도 다른 읽기의 걸림이 그 사슬에 닿으면 합친 자리 하나에 들며, 옛 읽기의 어긋난 짝이 두 인용에 걸치면 둘과 그 사이 글을 덮는다.
"""
import itertools
import os
import random
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import reply as RP  # noqa: E402
from chanceblog_desktop.assist import request as R  # noqa: E402
from chanceblog_desktop.content import quality_rules as rules  # noqa: E402

SEED = 20261204
Q = "침구는계절마다바꿔덮는편이좋다"                       # 재료에 없는 인용 글(공백을 뺀 15자 — 건강·이름 말이 없다)
Q_SPACED = "침구는 계절마다 바꿔 덮는 편이 좋다"
TEN = "가나다라마바사아자차"                                # 공백을 뺀 정확히 10자
FLOOR = 10                                                  # 시험이 따로 쥔 문턱(`RP.MIN_QUOTE_CHARS` 와 같은지는 `test_assist_gate_plus` 가 못박는다)
EDGE = ".,!?…·:;" + chr(0x7E) + "-"
DEPTH = 16
HEADINGS = ("고르는 기준", "관리 방법")
CODE = R.CODE_UNGROUNDED_QUOTE

# ---- 참조 읽기 — 코드가 바뀌어도 이 사본은 바뀌지 않는다 ------------------------------------------------------------------------------------------
# 단조성 기준: WIP10 `5d43ea0e` 의 읽기 — 옛 표(곧은 따옴표·낫표 여섯만)
OLD_MARKS = re.compile("[\"'「」『』]")
OLD_CLOSER_OF = {"「": "」", "『": "』"}
OLD_CLOSERS = "」』"
OLD_DROP = str.maketrans("", "", "\"'「」『』")
# 단조성 기준: WIP11 `a58ded9a` 의 읽기 — 새 표(말을 옮기는 따옴표 일곱 표지를 더한 표)
NEW_MARKS = re.compile("[\"'「」『』«»‹›„〝〞]")
NEW_CLOSER_OF = {"「": "」", "『": "』", "«": "»", "‹": "›", "„": '"', "〝": "〞"}
NEW_CLOSERS = "」』»›〞"
NEW_DROP = str.maketrans("", "", "\"'「」『』«»‹›„〝〞")


def ref_pairs(line, marks, closer_of, closers):
    """WIP10·WIP11 의 짝 훑기와 같은 알고리즘(표만 다르다) — 스택 한 번 훑기."""
    found, stack = [], []
    for match in marks.finditer(line):
        mark, at = match.group(), match.start()
        if mark in closer_of:
            if len(stack) < DEPTH:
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
                continue
            elif len(stack) < DEPTH:
                stack.append((mark, at))
    return found


def old_quoted_texts(line):
    return ref_pairs(line, OLD_MARKS, OLD_CLOSER_OF, OLD_CLOSERS)


def wip11_quoted_texts(line):
    return ref_pairs(line, NEW_MARKS, NEW_CLOSER_OF, NEW_CLOSERS)


def old_fold(text):
    return "".join(rules.normalize_for_rules(text).translate(OLD_DROP).split()).strip(EDGE)


def wip11_fold(text):
    return "".join(rules.normalize_for_rules(text).translate(NEW_DROP).split()).strip(EDGE)


def span_cover(spans):
    out = set()
    for opened, closed in spans:
        out.update(range(opened, closed))
    return out


def old_cover(norm, materials=""):
    """옛 읽기가 줄에서 '근거 없는 인용' 으로 덮는 자리(글자 번호 집합) — 옛 짝·옛 fold·옛 재료 글."""
    grounds = old_fold(materials)
    return span_cover((opened, closed) for opened, closed, inner in old_quoted_texts(norm) if len(old_fold(inner)) >= FLOOR and old_fold(inner) not in grounds)


def wip11_cover(norm, materials=""):
    """WIP11 읽기가 덮는 자리 — 새 짝·새 fold·새 재료 글."""
    grounds = wip11_fold(materials)
    return span_cover((opened, closed) for opened, closed, inner in wip11_quoted_texts(norm) if len(wip11_fold(inner)) >= FLOOR and wip11_fold(inner) not in grounds)


def view_spans(view, materials, pairs, fold):
    """한 읽기가 한 글(`view`)에서 근거 없는 인용으로 거는 자리 (시작, 끝) 목록 — 줄마다 `pairs` 로 짝을 읽고 `fold` 로 글자 수와 재료를 견준다(참조 사본)."""
    grounds = fold(materials)
    out = []
    for index, norm in enumerate(view.norm_lines):
        start, end = view.span_of_line(index)
        exact = len(norm) == end - start
        for opened, closed, inner in pairs(norm):
            core = fold(inner)
            if len(core) >= FLOOR and core not in grounds:
                out.append((start + opened if exact else start, start + closed if exact else end))
    return out


def reading_run(text, materials, pairs, fold, joined_path):
    """한 읽기의 길 전체(참조 사본) — 줄마다 본 걸림에, 줄 바꿈으로 쪼갠 글을 이어 붙인 글에서만 걸리는 것을 더한다(겹치는 이미 알린 것이 있으면 더하지 않고, 더한 것이 겹치는 앞의 것은 뺀다).
    11차의 `_extra_findings` 가 인용에 하던 일이다(이어 붙이는 규칙 `_CONTINUATION` 은 11차 그대로라 소스의 것을 쓴다). `joined_path=False` 는 이어 보기가 없던 10차의 길이다."""
    view = rules.TextView(text)
    found = view_spans(view, materials, pairs, fold)
    joined = RP._CONTINUATION.sub(" ", view.text) if joined_path else view.text
    if joined != view.text:
        for item in view_spans(rules.TextView(joined), materials, pairs, fold):
            if not any(item[0] < old[1] and old[0] < item[1] for old in found):
                found = [old for old in found if not (old[0] < item[1] and item[0] < old[1])] + [item]
    return found


def slow_unite(spans, revived):
    """겹침으로 이어진 덩어리를 제곱 시간으로 구한다(참조 사본) — 두 읽기가 모두 든 덩어리는 합친 자리 하나, 아니면 그대로."""
    if not revived:
        return list(spans)
    items = [(start, end, False) for start, end in spans] + [(start, end, True) for start, end in revived]
    groups = []
    for item in items:
        joined = [group for group in groups if any(item[0] < other[1] and other[0] < item[1] for other in group)]
        merged = [item] + [other for group in joined for other in group]
        groups = [group for group in groups if group not in joined] + [merged]
    out = []
    for group in groups:
        if len({fresh for _start, _end, fresh in group}) == 2:
            out.append((min(start for start, _end, _fresh in group), max(end for _start, end, _fresh in group)))
        else:
            out.extend((start, end) for start, end, _fresh in group)
    return out


def expected_spans(new, old):
    """새 읽기의 길이 알린 자리(`new`)에 옛 읽기의 길이 더 알린 자리(`old` 에서 `new` 에 없는 것)를 합친 것 — 더 알린 것이 없으면 `new` 그대로(순서도), 있으면 시작 순."""
    revived = [span for span in old if span not in set(new)]
    return list(new) if not revived else sorted(slow_unite(new, revived))


def contained(spans, span):
    return any(start <= span[0] and span[1] <= end for start, end in spans)


def request_of(materials=""):
    return types.SimpleNamespace(materials_text=materials)


def prod_findings(text, materials=""):
    """실제 `_extra_findings` 가 인용에 거는 걸림(코드 `UNGROUNDED_QUOTE`)."""
    return [item for item in RP._extra_findings(text, request_of(materials)) if item.code == CODE]


def prod_spans(text, materials=""):
    return [(item.start, item.end) for item in prod_findings(text, materials)]


def united_findings(view, grounds, legacy_grounds=None):
    """줄 바꿈이 없는 글에서 `_extra_findings` 가 인용에 거는 길 — 읽기 둘의 줄마다 본 걸림을 합친 것(건강·이름은 뺀다)."""
    legacy_grounds = grounds if legacy_grounds is None else legacy_grounds
    return RP._unite_findings(RP._quote_findings(view, grounds), RP._quote_findings(view, legacy_grounds, RP._OLD_READING), view)


def findings_cover(line, materials=""):
    """실제 인용 걸림이 줄 하나에서 덮는 자리 — 글자 수가 안 바뀌는 줄만 쓰므로 자리가 정확하다."""
    request = request_of(materials)
    return span_cover((item.start, item.end) for item in united_findings(rules.TextView(line), RP._grounds(request), RP._legacy_grounds(request)))


ATOMS = list("\"'「」『』") + list("«»‹›„“”〝〞") + [Q, TEN, " ", "it's", "5", "ab"]      # 옛 표지 6 + 새 표지 9 + 15자 조각 + 10자 조각 + 공백 + 영문 줄임표 + 숫자 + 글자
ROW_ATOMS = ATOMS + [TEN[:9], "앞말", "뒷말", "가"]                                           # 여러 줄 답의 줄 조각 — 9자 조각과 말을 더한다
MATERIALS = ("", Q, "침구는계절마다바«꿔»덮는편이좋다", "침구는계절마다바'꿔'덮는편이좋다", TEN, "가나다라마바«사»아자차", "가나다라마바사아자차«")        # 재료 글 — 새 표지가 글자 사이에 낀 것·끝에 붙은 것을 섞는다
LABELS = ("", "", "문단: ", "소제목: ", "목록: ")


def lines(count, seed=SEED):
    rng = random.Random(seed)
    for _ in range(count):
        yield "".join(rng.choice(ATOMS) for _ in range(rng.randint(2, 14)))


def answer_rows(count, seed):
    """여러 줄 답의 줄 목록 — 줄 2–5개, 줄마다 원자 2–10개(라벨 없는 줄은 앞 줄에 이어 쓴 문장이다). 공백뿐인 줄은 만들지 않는다."""
    rng = random.Random(seed)
    for _ in range(count):
        rows = []
        for _ in range(rng.randint(2, 5)):
            row = "".join(rng.choice(ROW_ATOMS) for _ in range(rng.randint(2, 10)))
            rows.append(row if row.strip() else row + "가")
        yield rows


def answers(count, seed):
    """줄 바꿈이 든 글 — 줄마다 라벨(`문단: ` 등)이 붙은 것과 라벨 없이 이어 쓴 것을 섞는다."""
    rng = random.Random(seed + 7)
    for rows in answer_rows(count, seed):
        yield "\n".join(rng.choice(LABELS) + row for row in rows)


def normalized(line):
    norm = rules.normalize_for_rules(line)
    assert len(norm) == len(line), "원자는 글자 수를 안 바꾸는 것만 쓴다(자리가 정확해야 한다)"
    return norm


def make_request(facts="", wide=False):
    """`wide` 는 분량 보완(한 제안 9,000자 상한)이라 줄이 많은 답도 '너무 길어요' 로 닫히지 않는다."""
    info = R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불", "극세사"), sub_keywords=("보관", "세탁"))
    if wide:
        pieces = [info, R.Improvements((R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=100, target_low=3000, target_high=6000, add=3000, paragraph_max=300),))]
    else:
        length = R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=1420, target_low=1880, target_high=2600, add=460, paragraph_max=300, headings=HEADINGS)
        pieces = [info, R.Structure(HEADINGS), R.Improvements((length, R.Improvement(R.IMP_INTRO, metric="intro_keyword")))]
    if facts:
        pieces.append(R.UserFacts(facts))
    result = R.build_request(pieces)
    assert isinstance(result, R.Request), getattr(result, "problems", None)
    return result


def read_line(line, request):
    """한 줄을 문단 하나인 답으로 읽는다 → (제안, 이 줄이 제안 글에서 시작하는 자리)."""
    text = "\n".join(["[[보완 1]]", "소제목: " + HEADINGS[0], "문단: " + line, "[[끝 1]]"])
    proposal = RP.read_answer(text, request).proposals[0]
    assert proposal.text.count(line) == 1, line
    return proposal, proposal.text.index(line)


def quote_spans(proposal):
    return [proposal.text[finding.start:finding.end] for finding in proposal.verdict.findings if finding.code == CODE]


def block_codes(proposal):
    return sorted({finding.code for finding in proposal.verdict.findings if finding.level == rules.VERDICT_BLOCK})


# ---- 읽는 표와 fold --------------------------------------------------------------------------------------------------------------------------
class ReadingTablesTest(unittest.TestCase):
    def test_the_current_fold_is_wip11s_and_the_legacy_fold_is_wip10s_and_the_legacy_table_has_the_six_old_marks_only(self):
        samples = (Q, Q_SPACED, f"“{Q}”", f"«{Q}»", f"„{Q}“", f"〝{Q}〞", f"‹{Q}›", f"{Q}.", f"침구는«계절»마다 {TEN}", "  가나다 ‹라마바› 'ab' 「5」 『ab』  ", "", "ＡＢＣ １２３«»", chr(0x200B) + "가" + chr(0xA0) + "나«")
        for text in samples:
            self.assertEqual(RP.fold(text), wip11_fold(text), repr(text))
            self.assertEqual(RP._legacy_fold(text), old_fold(text), repr(text))
        self.assertEqual(RP.fold("«가나다»‹라›„마“〝바〞"), "가나다라마바")                                  # 새 fold 는 새 표지도 지운다 — 기존 시험이 값으로 못박은 것
        self.assertEqual(RP._legacy_fold("«가나다»‹라›„마“〝바〞"), "«가나다»‹라›„마〝바〞")                      # 옛 fold 는 옛 표지(곧은 따옴표, 굽은 것은 고른 모양에서 곧게 된 뒤)만 지우고 새 표지 일곱은 글자로 남긴다
        self.assertEqual(RP._legacy_fold("'가' \"나\" 「다」 『라』"), "가나다라")
        self.assertEqual((RP._MARKS_LEGACY.pattern, RP._CLOSER_OF_LEGACY, RP._CLOSERS_LEGACY), (OLD_MARKS.pattern, OLD_CLOSER_OF, OLD_CLOSERS))
        self.assertEqual(RP._MARKS.pattern, NEW_MARKS.pattern)
        self.assertEqual((RP._CLOSER_OF, RP._CLOSERS), (NEW_CLOSER_OF, NEW_CLOSERS))

    def test_the_two_readings_are_the_new_table_with_the_new_fold_and_the_old_table_with_the_old_fold(self):
        self.assertEqual(RP._NEW_READING, (RP._MARKS, RP._CLOSER_OF, RP._CLOSERS, RP.fold))
        self.assertEqual(RP._OLD_READING, (RP._MARKS_LEGACY, RP._CLOSER_OF_LEGACY, RP._CLOSERS_LEGACY, RP._legacy_fold))

    def test_the_legacy_grounds_keep_the_new_marks_and_the_current_grounds_drop_them(self):
        request = types.SimpleNamespace(materials_text="침구는«계절»마다 바꿔 덮는 편이 좋다")
        self.assertEqual(RP._grounds(request), RP.fold(request.materials_text))
        self.assertEqual(RP._grounds(request), Q)
        self.assertEqual(RP._legacy_grounds(request), "침구는«계절»마다바꿔덮는편이좋다")
        for other in (None, 5, b"x"):
            self.assertEqual((RP._grounds(types.SimpleNamespace(materials_text=other)), RP._legacy_grounds(types.SimpleNamespace(materials_text=other))), ("", ""))


# ---- 단조(짝) --------------------------------------------------------------------------------------------------------------------------------
OLD_TEXTS = (
    f'전문가는 "{Q_SPACED}" 라고 말합니다.',
    f"전문가는 '{Q_SPACED}' 라고 말합니다.",
    f"전문가는 「{Q_SPACED}」 라고 말합니다.",
    f"전문가는 『{Q_SPACED}』 라고 말합니다.",
    f"겉 \"바깥 글이 여기에 길게 '{Q_SPACED}' 이어짐\" 끝",
    f"『바깥 「{Q_SPACED}」 다시 바깥』 끝",
    f"『바깥 「{Q_SPACED} 닫히지 않음』 끝",
    f'말했어요 "가격은 5" 라고 {Q_SPACED}',
    f"'{Q_SPACED}' 와 \"{Q_SPACED} 하나 더\"",
    f"「{Q_SPACED} 「 짝 없음」 끝",
    f'"{Q_SPACED}" "{Q_SPACED}" "{Q_SPACED}"',
)
NEW_ONLY_MARKS = "«»‹›„〝〞"


class PairingMonotoneTest(unittest.TestCase):
    N = 2000

    def test_a_new_mark_put_anywhere_never_hides_an_old_pair_from_the_old_reading_and_the_gate_still_covers_it(self):
        lost, hidden = [], []
        for text in OLD_TEXTS:
            for mark in NEW_ONLY_MARKS:
                for at in range(len(text) + 1):
                    line = text[:at] + mark + text[at:]
                    norm = normalized(line)
                    if RP.quoted_texts(norm, RP._OLD_READING) != old_quoted_texts(norm):
                        hidden.append((mark, at, text[:12]))
                    if old_cover(norm) - findings_cover(norm):
                        lost.append((mark, at, text[:12]))
        self.assertEqual(hidden, [], f"옛 읽기가 읽는 짝이 10차와 다른 줄 {len(hidden)}건")
        self.assertEqual(lost, [], f"새 표지에 가려져 걸림이 사라진 옛 짝 {len(lost)}건")

    def test_random_lines_read_exactly_as_wip11_by_default_and_exactly_as_wip10_with_the_old_reading(self):
        new_wrong, old_wrong = [], []
        for line in lines(self.N):
            norm = normalized(line)
            if RP.quoted_texts(norm) != wip11_quoted_texts(norm):
                new_wrong.append(line)
            if RP.quoted_texts(norm, RP._OLD_READING) != old_quoted_texts(norm):
                old_wrong.append(line)
        self.assertEqual(new_wrong[:3], [], f"기본 읽기가 11차와 다른 줄 {len(new_wrong)} / {self.N}")
        self.assertEqual(old_wrong[:3], [], f"옛 읽기가 10차와 다른 줄 {len(old_wrong)} / {self.N}")

    def test_text_without_new_marks_reads_exactly_as_the_old_reading(self):
        for text in OLD_TEXTS:
            self.assertEqual(RP.quoted_texts(text), old_quoted_texts(text), text)
        for line in lines(self.N):
            if not any(mark in line for mark in NEW_ONLY_MARKS + "“”"):
                self.assertEqual(RP.quoted_texts(line), old_quoted_texts(line), line)

    def test_many_stray_new_openers_do_not_fill_the_depth_cap_for_the_straight_pair_behind_them(self):
        for mark in "«‹„〝":
            line = mark * DEPTH + f' 전문가는 "{Q_SPACED}" 라고 말합니다.'
            pair = f'"{Q_SPACED}"'
            self.assertIn(pair, [line[opened:closed] for opened, closed, _inner in RP.quoted_texts(line, RP._OLD_READING)], mark)
            self.assertTrue(any(pair in line[item.start:item.end] for item in united_findings(rules.TextView(line), "")), mark)    # 옛 읽기가 되살려 관문이 막는다(`„` 는 새 짝과 겹쳐 합친 자리 하나 안에 든다)
            if mark != "„":
                self.assertEqual(wip11_quoted_texts(line), [], mark)                      # 새 읽기만으로는 깊이 상한이 가렸다(`„` 는 곧은 따옴표로 닫혀 새 읽기도 짝을 만든다)
                self.assertEqual(RP.quoted_texts(line), [], mark)


# ---- 단조(걸림 · 줄 하나) ----------------------------------------------------------------------------------------------------------------------
class FindingsMonotoneTest(unittest.TestCase):
    N = 2000

    def test_the_findings_never_cover_less_than_the_old_reading_and_cover_exactly_the_two_readings_together_without_materials(self):
        lost, more = [], []
        for line in lines(self.N):
            norm = normalized(line)
            old, new, got = old_cover(norm), wip11_cover(norm), findings_cover(norm)
            if old - got:
                lost.append((line, sorted(old - got)[:3]))
            if got != old | new:
                more.append((line, sorted(got ^ (old | new))[:3]))
        self.assertEqual(lost[:3], [], f"옛 읽기가 덮던 자리를 잃은 줄 {len(lost)} / {self.N}")
        self.assertEqual(more[:3], [], f"옛 읽기 ∪ 새 읽기 와 다르게 덮은 줄 {len(more)} / {self.N}")

    def test_the_same_holds_with_materials_because_each_reading_compares_with_its_own_materials(self):
        lost, more = [], []
        for number, line in enumerate(lines(self.N, seed=SEED + 1)):
            norm, materials = normalized(line), MATERIALS[number % len(MATERIALS)]
            old, new, got = old_cover(norm, materials), wip11_cover(norm, materials), findings_cover(norm, materials)
            if old - got:
                lost.append((line, materials, sorted(old - got)[:3]))
            if got != old | new:
                more.append((line, materials, sorted(got ^ (old | new))[:3]))
        self.assertEqual(lost[:3], [], f"재료가 있어도 옛 읽기가 덮던 자리를 잃은 줄 {len(lost)} / {self.N}")
        self.assertEqual(more[:3], [], f"재료가 있을 때 옛 읽기 ∪ 새 읽기 와 다르게 덮은 줄 {len(more)} / {self.N}")

    def test_a_quote_found_in_the_materials_after_dropping_the_marks_is_still_blocked_where_the_old_reading_blocked_it(self):
        line = f'앞말 "{Q_SPACED}" 뒷말'
        materials = "침구는 «계절»마다 바꿔 덮는 편이 좋다"                              # 새 표지가 글자 사이에 낀 재료 — 새 재료 글(표지를 지움)은 인용을 '근거 있음' 으로 보지만 옛 재료 글은 아니다
        self.assertEqual(wip11_cover(line, materials), set())
        self.assertNotEqual(old_cover(line, materials), set())
        self.assertEqual(findings_cover(line, materials), old_cover(line, materials))   # WIP10 이 막던 줄을 WIP12 도 막는다
        self.assertEqual(findings_cover(line, "침구는 계절마다 바꿔 덮는 편이 좋다"), set())     # 표지 없는 재료에는 그대로 근거 있음이다

    def test_a_pair_the_two_readings_both_find_is_reported_once(self):
        view = rules.TextView(f'앞말 "{Q_SPACED}" 뒷말')
        found = united_findings(view, "")
        self.assertEqual([(item.start, item.end) for item in found], [(3, 3 + len(Q_SPACED) + 2)])
        view = rules.TextView(f"앞말 「{Q_SPACED}」 뒷말 '{Q_SPACED}' 끝")
        self.assertEqual(len(united_findings(view, "")), 2)                              # 서로 다른 짝은 하나씩

    def test_the_quote_findings_called_without_a_reading_read_both_readings_and_unite_them(self):
        lost, wrong = [], []      # `_quote_findings(view, grounds)` 를 읽기 없이 부르면(검증 도구가 실제 관문의 줄 수준으로 재는 호출) 두 읽기를 줄마다 읽어 합친다 — 옛 읽기의 걸림을 하나도 잃지 않는다
        for number, line in enumerate(lines(self.N, seed=SEED + 5)):
            norm, view = normalized(line), rules.TextView(line)
            got = RP._quote_findings(view, "")
            if span_cover((item.start, item.end) for item in got) != old_cover(norm) | wip11_cover(norm):
                wrong.append(line)
            if old_cover(norm) - span_cover((item.start, item.end) for item in got):
                lost.append(line)
            if got != united_findings(rules.TextView(line), ""):
                wrong.append(line)
        self.assertEqual(lost[:3], [], f"읽기 없이 부른 인용 걸림이 옛 읽기가 덮던 자리를 잃은 줄 {len(lost)} / {self.N}")
        self.assertEqual(wrong[:3], [], f"읽기 없이 부른 인용 걸림이 두 읽기를 합친 것과 다른 줄 {len(wrong)} / {self.N}")

    def test_without_a_reading_the_old_reading_gets_its_own_materials_text_or_the_same_one_when_none_is_given(self):
        for number, line in enumerate(lines(400, seed=SEED + 6)):
            materials = MATERIALS[number % len(MATERIALS)]
            request = request_of(materials)
            grounds, legacy = RP._grounds(request), RP._legacy_grounds(request)
            view = rules.TextView(line)
            self.assertEqual(RP._quote_findings(view, grounds, None, legacy), united_findings(view, grounds, legacy), (line, materials))
            self.assertEqual(RP._quote_findings(view, grounds), RP._quote_findings(view, grounds, None, grounds), (line, materials))
        line = f'앞말 "{Q_SPACED}" 뒷말'
        request = request_of("침구는 «계절»마다 바꿔 덮는 편이 좋다")                    # 새 재료 글은 이 인용을 근거로 보지만 옛 재료 글은 아니다
        grounds, legacy = RP._grounds(request), RP._legacy_grounds(request)
        view = rules.TextView(line)
        self.assertEqual([(item.start, item.end) for item in RP._quote_findings(view, grounds, None, legacy)], [(3, 3 + len(Q_SPACED) + 2)])      # 옛 읽기가 자기 재료 글에 없어 막는다
        self.assertEqual(RP._quote_findings(view, grounds), [])                         # 옛 재료 글을 안 주면 새 재료 글로 견주니 옛 읽기도 근거 있음으로 본다

    def test_a_straight_quote_closed_over_an_unclosed_new_opener_is_found_only_by_the_default_and_the_old_reading(self):
        view_text = f'"앞말 «{Q}"'
        explicit_new = RP._quote_findings(rules.TextView(view_text), "", RP._NEW_READING)
        explicit_old = RP._quote_findings(rules.TextView(view_text), "", RP._OLD_READING)
        default = RP._quote_findings(rules.TextView(view_text), "")
        self.assertEqual(explicit_new, [])                                                 # 새 읽기는 `«` 가 곧은 따옴표의 짝을 먹어 짝을 못 읽는다(11차의 구멍)
        self.assertEqual([(item.start, item.end) for item in explicit_old], [(0, len(view_text))])
        self.assertEqual(default, explicit_old)

    def test_the_real_extra_findings_path_equals_the_two_readings_united_for_lines_without_a_line_break(self):
        wrong = []
        for number, line in enumerate(lines(400, seed=SEED + 4)):
            materials = MATERIALS[number % len(MATERIALS)]
            request = request_of(materials)
            view = rules.TextView(line)
            expected = [(item.start, item.end) for item in united_findings(view, RP._grounds(request), RP._legacy_grounds(request))]
            if prod_spans(line, materials) != expected:
                wrong.append((line, materials))
        self.assertEqual(wrong[:3], [], f"`_extra_findings` 가 읽기 둘의 줄마다 본 걸림을 합친 것과 다른 줄 {len(wrong)} / 400")


class GateMonotoneTest(unittest.TestCase):
    """`read_answer` 줄 수준 — 실제 관문 전체(AI-4 관문 + 셋을 더한 합치기)에서도 옛 읽기가 막던 줄은 막힌다.
    관문 한 번이 줄 하나에 몇 ms 라서(독립 검증 Q: 600줄에 단독 3.5초) 무작위 줄 1,200개 가운데 참조 읽기(옛 읽기·11차 읽기)가 인용을 덮는 줄은 모두 관문에 넣고 덮는 것이 없는 줄은 통제로 스물다섯 줄만 넣는다 —
    덮는 것이 없는 줄이 1,200개 가운데 1,059개라 예전에는 시간의 89% 를 거기에 썼다(앞 600줄의 덮는 줄 65개는 그대로 들어 있고 덮는 줄은 141개로 늘었다). 단언은 줄이지 않았다 — 덮는 것이 없는 줄이 걸림을 받지 않는 것은 한 단계 아래 시험(줄 2,000개)이 본다."""
    POOL = 1200
    PLAIN = 25

    def sample(self):
        covering, plain = [], []
        for line in lines(self.POOL, seed=SEED + 2):
            line = line.strip()
            if not line:
                continue
            norm = normalized(line)
            old, new = old_cover(norm), wip11_cover(norm)
            if old or new:
                covering.append((line, old, new))
            elif len(plain) < self.PLAIN:
                plain.append((line, old, new))
        return covering + plain

    def test_a_line_the_old_reading_blocked_is_still_blocked_and_points_at_least_where_the_old_reading_pointed(self):
        request = make_request()
        sample = self.sample()
        lost, wrong = [], []
        for line, old, new in sample:
            proposal, base = read_line(line, request)
            covered = span_cover((finding.start - base, finding.end - base) for finding in proposal.verdict.findings if finding.code == CODE)
            if old:
                if not (proposal.verdict.verdict == rules.VERDICT_BLOCK and not proposal.selectable and CODE in block_codes(proposal) and old <= covered):
                    lost.append(line)
            if covered != old | new:
                wrong.append(line)
        self.assertEqual(lost[:3], [], f"옛 읽기가 막던 줄이 풀린 줄 {len(lost)}")
        self.assertEqual(wrong[:3], [], f"관문의 인용 걸림이 옛 읽기 ∪ 새 읽기 와 다른 줄 {len(wrong)}")
        self.assertGreater(sum(1 for _line, old, _new in sample if old), 60)                       # 옛 읽기가 막는 줄이 충분히 들어 있다
        self.assertGreater(sum(1 for _line, old, new in sample if old and old != new), 25)         # 두 읽기가 다르게 읽는 줄(새 표지가 옛 짝을 가리는 줄)도
        self.assertGreater(sum(1 for _line, old, new in sample if new and not old), 30)            # 새 읽기만 읽는 줄도(새 거짓 양성을 가려내는 쪽)
        self.assertEqual(sum(1 for _line, old, new in sample if not old and not new), self.PLAIN)


# ---- 단조(여러 줄 답 — 줄마다 본 것 · 이어 본 것 · 합치기) ---------------------------------------------------------------------------------------------
class MultiLineMonotoneTest(unittest.TestCase):
    """줄 바꿈이 든 글 — 이어 본 글까지 합친 `_extra_findings` 가 11차의 길(줄마다 본 것 + 이어 본 것 + 합치기)과 옛 읽기를 같은 길로 돌린 것을 합친 그대로다.
    인용 점검만 보려고 건강·이름 점검은 끈다(코드가 달라 인용 걸림과 합쳐지지 않는다) — 켠 채인 짧은 시험이 따로 있다."""
    N = 1500

    @classmethod
    def setUpClass(cls):
        for name in ("_health_findings", "_name_findings"):
            patch = mock.patch.object(RP, name, return_value=[])
            patch.start()
            cls.addClassCleanup(patch.stop)

    def violations(self, text, materials):
        new = reading_run(text, materials, wip11_quoted_texts, wip11_fold, True)            # 11차의 길
        old = reading_run(text, materials, old_quoted_texts, old_fold, True)                # 옛 읽기를 같은 길로
        tenth = view_spans(rules.TextView(text), materials, old_quoted_texts, old_fold)     # 10차의 길(줄마다 본 것뿐 — 이어 보기가 없었다)
        found = prod_findings(text, materials)
        got = [(item.start, item.end) for item in found]
        bad = []
        if got != expected_spans(new, old):
            bad.append("자리가 (11차의 길 ∪ 옛 읽기의 길)과 다르다")
        for label, spans in (("11차", new), ("옛 읽기", old), ("10차", tenth)):
            lost = [span for span in spans if not contained(got, span)]
            if lost:
                bad.append(f"{label} 걸림 {lost[:2]} 가 사라졌다")
        if span_cover(got) != span_cover(new) | span_cover(old):
            bad.append("덮는 자리가 (11차 ∪ 옛 읽기)와 다르다")
        if not span_cover(tenth) <= span_cover(old):
            bad.append("참조 — 옛 읽기의 길이 10차 걸림을 잃었다")
        view = rules.TextView(text)
        if any(item.line != view.line_of(item.start) + 1 for item in found):
            bad.append("줄 번호가 걸림이 시작하는 원문 줄이 아니다")
        if len(set(got)) != len(got):
            bad.append("같은 자리가 둘이다")
        return bad

    def sweep(self, seed, with_materials):
        bad = []
        for number, text in enumerate(answers(self.N, seed)):
            materials = MATERIALS[number % len(MATERIALS)] if with_materials else ""
            problems = self.violations(text, materials)
            if problems:
                bad.append((text, materials, problems))
        return bad

    def test_without_materials_the_findings_are_wip11s_path_united_with_the_old_readings_path_and_nothing_is_lost(self):
        bad = self.sweep(SEED + 10, False)
        self.assertEqual(bad[:2], [], f"여러 줄 답 {len(bad)} / {self.N}")

    def test_with_materials_each_reading_compares_with_its_own_materials_text_in_the_joined_path_too(self):
        bad = self.sweep(SEED + 11, True)
        self.assertEqual(bad[:2], [], f"재료가 있는 여러 줄 답 {len(bad)} / {self.N}")

    def test_answers_the_old_reading_finds_nothing_more_in_come_out_exactly_as_wip11_in_the_same_order(self):
        same = more = 0
        for number, text in enumerate(answers(600, SEED + 12)):
            materials = MATERIALS[number % len(MATERIALS)]
            new = reading_run(text, materials, wip11_quoted_texts, wip11_fold, True)
            old = reading_run(text, materials, old_quoted_texts, old_fold, True)
            if all(span in set(new) for span in old):
                self.assertEqual(prod_spans(text, materials), new, text)
                same += 1
            else:
                more += 1
        self.assertGreater(same, 100)                                                       # 두 갈래가 모두 시험에서 나온다(시험이 한쪽만 보지 않는다)
        self.assertGreater(more, 20)

    def test_a_finding_wip11_made_only_in_the_joined_path_is_not_dropped_by_the_physical_lines_revived_finding(self):
        text = "문단: 5it's”가나다라마바사아자„«앞말뒷말“''‹뒷말앞말\n가나다라마바사아자““»」『 앞말』›가가\n문단: 」」›«\"' “"
        new = reading_run(text, "", wip11_quoted_texts, wip11_fold, True)
        tenth = view_spans(rules.TextView(text), "", old_quoted_texts, old_fold)
        self.assertEqual((new, tenth), ([(20, 46)], [(9, 26)]))                              # 11차는 이어 본 글에서만 걸리는 (20, 46), 10차는 줄마다 본 (9, 26)
        self.assertEqual(prod_spans(text), [(9, 46)])                                       # 12차는 둘을 덮는 합친 자리 하나 — 11차 걸림이 줄마다 본 되살린 걸림에 밀려 버려지지 않는다
        self.assertEqual(text[9:46], "”가나다라마바사아자„«앞말뒷말“''‹뒷말앞말\n가나다라마바사아자““»")

    def test_a_united_span_that_bridges_two_wip11_findings_is_kept_instead_of_being_dropped_with_them(self):
        text = "\n".join(("문단: 『가나다라마바사아자차‹\"「침구는계절마다바꿔덮는편이좋다가앞말」뒷말",
                          "문단: 〞가나다라마바사아자 가나다라마바사아자〞〝»가나다라마바사아자차「",
                          "it's„앞말\"〞』 ”가나다라마바사아자차」가나다라마바사아자\"‹"))
        new = reading_run(text, "", wip11_quoted_texts, wip11_fold, True)
        self.assertEqual(sorted(new), [(17, 37), (65, 88), (90, 112)])                       # 11차: 세 걸림(이어 본 글에서만 걸리는 둘 포함)
        self.assertEqual(prod_spans(text), [(17, 37), (65, 112)])                            # 12차: 옛 읽기가 되살린 걸림이 뒤의 둘을 잇는다 — 둘을 덮는 합친 자리 하나


class MultiLineRealGateTest(unittest.TestCase):
    """건강·이름 점검을 켠 실제 관문(`_extra_findings`·`read_answer`)에서도 같다 — 표본이 작다(건강 판정이 느려서)."""

    def test_the_whole_extra_findings_with_health_and_name_checks_on_agrees_for_a_sample(self):
        bad = []
        for number, text in enumerate(answers(150, SEED + 13)):
            materials = MATERIALS[number % len(MATERIALS)]
            new = reading_run(text, materials, wip11_quoted_texts, wip11_fold, True)
            old = reading_run(text, materials, old_quoted_texts, old_fold, True)
            if prod_spans(text, materials) != expected_spans(new, old):
                bad.append(text)
        self.assertEqual(bad[:2], [], f"건강·이름을 켠 여러 줄 답 {len(bad)} / 150")

    def test_read_answer_reports_the_same_spans_and_the_same_verdict_for_answers_with_continuation_lines(self):
        facts = ("", Q_SPACED, "침구는 «계절»마다 바꿔 덮는 편이 좋다")
        bad, blocked = [], 0
        for number, rows in enumerate(answer_rows(150, SEED + 14)):
            request = make_request(facts=facts[number % len(facts)], wide=True)
            text = "\n".join(["[[보완 1]]", "소제목: (없음)", "문단: " + rows[0], *rows[1:], "[[끝 1]]"])
            proposal = RP.read_answer(text, request).proposals[0]
            materials = request.materials_text
            new = reading_run(proposal.text, materials, wip11_quoted_texts, wip11_fold, True)
            old = reading_run(proposal.text, materials, old_quoted_texts, old_fold, True)
            tenth = view_spans(rules.TextView(proposal.text), materials, old_quoted_texts, old_fold)
            got = [(finding.start, finding.end) for finding in proposal.verdict.findings if finding.code == CODE]
            if got != sorted(expected_spans(new, old)):
                bad.append((rows, "걸림 자리"))
            if (new or old or tenth) and not (proposal.verdict.verdict == rules.VERDICT_BLOCK and not proposal.selectable and CODE in block_codes(proposal)):
                bad.append((rows, "판정"))
            blocked += bool(new or old or tenth)
        self.assertEqual(bad[:2], [], f"`read_answer` 가 알리는 것이 다른 답 {len(bad)} / 150")
        self.assertGreater(blocked, 30)

    def test_a_health_finding_comes_once_and_before_the_united_quote_findings(self):
        text = f'문단: 이 영양제를 먹으면 당뇨가 완치됩니다. 전문가는 "앞말 «{Q}" 뒷말'            # 건강 단정 한 문장 + 옛 읽기가 되살린 인용
        found = RP._extra_findings(text, request_of(""))
        self.assertEqual([item.code for item in found], [R.CODE_HEALTH_CLAIM, CODE])           # 건강 점검은 새 읽기 쪽에서 한 번만 돌고, 합친 인용 걸림은 다른 걸림 뒤에 온다
        self.assertEqual(text[found[1].start:found[1].end], f'"앞말 «{Q}"')


# ---- 줄마다 · 이어 본 · 답 세 층 ------------------------------------------------------------------------------------------------------------------
class ThreeLayersTest(unittest.TestCase):
    """줄마다 본 걸림(`_quote_findings`)·이어 본 걸림(`_joined_findings`)·답 수준(`read_answer`) 세 층이 각자 읽기마다 같은 모양이다."""

    def test_each_reading_reports_its_own_findings_per_line_and_in_the_joined_text_exactly_like_the_reference(self):
        wrong = []
        for number, text in enumerate(answers(400, SEED + 20)):
            materials = MATERIALS[number % len(MATERIALS)]
            view = rules.TextView(text)
            for reading, pairs, fold in ((RP._NEW_READING, wip11_quoted_texts, wip11_fold), (RP._OLD_READING, old_quoted_texts, old_fold)):
                grounds = reading[3](materials)
                got = [(item.start, item.end) for item in RP._quote_findings(view, grounds, reading)]
                if got != view_spans(view, materials, pairs, fold):
                    wrong.append((text, "줄마다", reading is RP._NEW_READING))
                joined = [(item.start, item.end) for item in RP._joined_findings(view, grounds, rules.KIND_BODY, reading, False)]
                other = RP._CONTINUATION.sub(" ", view.text)
                want = [] if other == view.text else view_spans(rules.TextView(other), materials, pairs, fold)
                if joined != want:
                    wrong.append((text, "이어 본", reading is RP._NEW_READING))
        self.assertEqual(wrong[:2], [], f"읽기마다 본 걸림이 참조와 다른 {len(wrong)}건")

    def test_the_joined_path_runs_the_health_check_only_when_asked_and_a_title_candidate_is_never_joined(self):
        text = "문단: 이 영양제를 먹으면 당뇨가\n완치됩니다."
        view = rules.TextView(text)
        with_health = RP._joined_findings(view, "", rules.KIND_BODY)
        self.assertEqual([item.code for item in with_health], [R.CODE_HEALTH_CLAIM])
        self.assertEqual(RP._joined_findings(view, "", rules.KIND_BODY, RP._NEW_READING, False), [])
        self.assertEqual(RP._joined_findings(view, "", rules.KIND_TITLE), [])
        split_quote = rules.TextView('문단: 전문가는 "침구는 계절마다\n바꿔 덮는 편이 좋다" 라고 말합니다.')           # 줄 바꿈으로 쪼갠 인용 — 이어 붙여야 읽힌다
        for reading in (RP._NEW_READING, RP._OLD_READING):
            self.assertEqual(len(RP._joined_findings(split_quote, "", rules.KIND_BODY, reading, False)), 1)
            self.assertEqual(RP._joined_findings(split_quote, "", rules.KIND_TITLE, reading, False), [])       # 제목 후보는 읽기와 상관없이 이어 보지 않는다
        one_line = rules.TextView('문단: 전문가는 "침구는 계절마다 바꿔 덮는 편이 좋다" 라고 말합니다.')            # 줄 하나뿐이면 이어 붙일 것이 없다 — 줄마다 본 걸림은 `_quote_findings` 가 이미 알린다
        self.assertEqual(RP._joined_findings(one_line, "", rules.KIND_BODY), [])
        self.assertEqual(len(RP._quote_findings(one_line, "")), 1)


# ---- 걸림 합치기(`_unite_findings`) ------------------------------------------------------------------------------------------------------------
def quote_finding(start, end, line=1):
    return RP._gate_finding(CODE, "quote", start, end, line)


class UniteFindingsTest(unittest.TestCase):
    TEXT = "가나다라마바사아자차\n카타파하가나다라마바사\n아자차카타파하"

    def test_without_a_revived_finding_the_new_readings_findings_come_back_unchanged_in_order(self):
        view = rules.TextView(self.TEXT)
        health = RP._gate_finding(R.CODE_HEALTH_EVIDENCE, "health_evidence", 0, 5, 1)
        found = [quote_finding(12, 15, 2), health, quote_finding(1, 4)]
        self.assertIs(RP._unite_findings(found, [], view), found)
        self.assertIs(RP._unite_findings(found, [quote_finding(12, 15, 2), quote_finding(1, 4)], view), found)          # 같은 자리뿐이면 더한 것이 없다
        self.assertEqual(RP._unite_findings([], [], view), [])

    def test_a_revived_finding_that_overlaps_nothing_is_added_in_start_order_after_the_other_findings(self):
        view = rules.TextView(self.TEXT)
        health = RP._gate_finding(R.CODE_HEALTH_EVIDENCE, "health_evidence", 0, 5, 1)
        got = RP._unite_findings([quote_finding(12, 15, 2), health], [quote_finding(2, 4)], view)
        self.assertEqual([(item.code, item.start, item.end) for item in got], [(health.code, 0, 5), (CODE, 2, 4), (CODE, 12, 15)])

    def test_overlapping_findings_of_the_two_readings_become_one_whose_line_is_the_line_it_starts_on(self):
        view = rules.TextView(self.TEXT)                                                   # 줄 시작 0·11·23
        got = RP._unite_findings([quote_finding(13, 20, 2)], [quote_finding(8, 15, 1)], view)
        self.assertEqual([(item.start, item.end, item.line, item.code, item.level) for item in got], [(8, 20, 1, CODE, rules.VERDICT_BLOCK)])
        got = RP._unite_findings([quote_finding(8, 15, 1)], [quote_finding(13, 20, 2)], view)
        self.assertEqual([(item.start, item.end, item.line) for item in got], [(8, 20, 1)])
        got = RP._unite_findings([quote_finding(8, 12, 1), quote_finding(13, 20, 2)], [quote_finding(10, 16, 1)], view)      # 되살린 하나가 둘을 잇는다
        self.assertEqual([(item.start, item.end, item.line) for item in got], [(8, 20, 1)])

    def test_a_finding_that_sits_inside_the_other_readings_finding_gives_way_to_the_outer_one_object(self):
        view = rules.TextView(self.TEXT)
        outer, inner = quote_finding(2, 20, 1), quote_finding(5, 9, 1)
        for found, legacy in (([outer], [inner]), ([inner], [outer])):
            got = RP._unite_findings(found, legacy, view)
            self.assertEqual(got, [outer])
            self.assertIs(got[0], outer)

    def test_findings_of_the_same_reading_that_overlap_each_other_stay_two(self):
        view = rules.TextView(self.TEXT)
        got = RP._unite_findings([quote_finding(0, 10, 1), quote_finding(3, 7, 1)], [quote_finding(15, 18, 2)], view)
        self.assertEqual([(item.start, item.end) for item in got], [(0, 10), (3, 7), (15, 18)])

    def test_the_united_quote_findings_do_not_depend_on_the_order_the_readings_listed_them(self):
        view = rules.TextView(self.TEXT)
        rng = random.Random(SEED)
        for _ in range(300):
            mine = [quote_finding(a, a + rng.randint(1, 6)) for a in {rng.randint(0, 24) for _ in range(rng.randint(0, 5))}]
            legacy = [quote_finding(a, a + rng.randint(1, 6)) for a in {rng.randint(0, 24) for _ in range(rng.randint(1, 5))}]
            want = [(item.start, item.end) for item in RP._unite_findings(list(mine), list(legacy), view)]
            revived = [item for item in legacy if (item.start, item.end) not in {(i.start, i.end) for i in mine}]
            for _ in range(4):
                rng.shuffle(mine)
                rng.shuffle(legacy)
                got = [(item.start, item.end) for item in RP._unite_findings(list(mine), list(legacy), view)]
                if revived:
                    self.assertEqual(got, want, (mine, legacy))                              # 더한 것이 있으면 시작 순으로 같다
                else:
                    self.assertEqual(got, [(item.start, item.end) for item in mine], (mine, legacy))      # 없으면 새 읽기 걸림 그대로(순서도)


# ---- 문서가 말하는 합치기의 한계(D-1118 (나)·⑭ — 독립 검증 S12-1·S12-2·S12-3·Q12-1) ----------------------------------------------------------------------
class UnionLimitsTest(unittest.TestCase):
    """문서가 '이 등식·이 합치기는 이 입력에서만 맞는다' 고 적은 곳이 소스의 동작 그대로다 — 문서를 고치면 이 시험이 같이 가고, 소스가 달라지면 이 시험이 문서를 고치게 한다(문장은 `test_assist_doc_facts` 가 못박는다).
    (가) 이어 본 글: 옛 읽기도 이어 본 글에 돌므로 10차도 11차도 통과하던 줄 바꿈으로 쪼갠 글이 12차에 막힌다 — 덮음 등식(12차 = 10차 ∪ 11차)은 이어 볼 줄이 없는 글에서만 맞는다.
    (나) 같은 읽기끼리 겹친 걸림도 다른 읽기의 걸림이 그 겹침 사슬에 닿으면 합친 자리 하나에 든다(덮는 자리는 그대로이고 개수만 준다).
    (다) 옛 읽기의 어긋난 짝이 두 인용에 걸치면 합친 자리 하나가 두 인용과 그 사이 글을 덮는다(판정·코드는 그대로이고 덮음만 는다)."""
    ONE_LINE = '문단: 전문가는 "가나다라마바사 아자»" 라고 말합니다.'
    TWO_LINES = '문단: 전문가는 "가나다라마바사\n 아자»" 라고 말합니다.'
    CONTROL = '문단: 전문가는 "가나다라마바사 아자" 라고 말합니다.'                      # 닫는 » 를 뺀 대조 — 9자라 어느 읽기도 막지 않는다
    SPLIT_AFTER_OPENER = '문단: 앞말 "앞말 «침구는계절마다바꿔덮는편이좋다\n뒷말 이어서 끝나는" 말'
    CHAIN = '"„침구는계절마다바꿔덮는편이좋다”“""'
    TWO_QUOTES = '„침구는계절마다바꿔덮는편이좋다“ „다른 문장은 이것입니다 길게“'

    @staticmethod
    def three(text):
        """(10차 걸림, 11차의 길 걸림, 12차 걸림) — 앞의 둘은 참조 읽기, 12차는 실제 합친 길이다."""
        tenth = view_spans(rules.TextView(text), "", old_quoted_texts, old_fold)
        eleventh = reading_run(text, "", wip11_quoted_texts, wip11_fold, True)
        return tenth, sorted(eleventh), prod_spans(text)

    def test_a_text_split_over_lines_that_the_tenth_and_the_eleventh_both_passed_is_blocked_because_the_old_reading_also_reads_the_joined_text(self):
        tenth, eleventh, twelfth = self.three(self.ONE_LINE)
        self.assertEqual((bool(tenth), bool(eleventh), bool(twelfth)), (True, False, True))                       # 한 줄: 10차 막힘 · 11차 통과 · 12차 막힘
        self.assertEqual(span_cover(twelfth), span_cover(tenth) | span_cover(eleventh))                           # 이어 볼 줄이 없으면 12차의 덮음 = 10차 ∪ 11차
        tenth, eleventh, twelfth = self.three(self.TWO_LINES)
        self.assertEqual((bool(tenth), bool(eleventh), bool(twelfth)), (False, False, True))                      # 같은 글을 둘로 쪼개면 10차 통과 · 11차 통과 · 12차 막힘
        self.assertNotEqual(span_cover(twelfth), span_cover(tenth) | span_cover(eleventh))                        # 이어 볼 줄이 있으면 그 등식은 깨진다
        old_joined = reading_run(self.TWO_LINES, "", old_quoted_texts, old_fold, True)
        self.assertEqual(span_cover(twelfth), span_cover(eleventh) | span_cover(old_joined))                      # 여러 줄에서는 12차의 덮음 = 11차의 덮음 ∪ (옛 읽기를 11차와 같은 길로 돌린 덮음)
        self.assertEqual(self.three(self.CONTROL), ([], [], []))                                                   # 닫는 » 를 빼면 9자라 셋 다 통과
        self.assertEqual(self.three(self.SPLIT_AFTER_OPENER), ([], [], [(7, 39)]))                                # 검증자 S 의 이음 줄 예
        answer = "\n".join(["[[보완 1]]", "소제목: " + HEADINGS[0], self.TWO_LINES, "[[끝 1]]"])
        proposal = RP.read_answer(answer, make_request()).proposals[0]
        self.assertEqual((proposal.verdict.verdict, proposal.selectable), (rules.VERDICT_BLOCK, False))           # 실제 관문 끝에서도 막힌다

    def test_a_same_reading_overlap_chain_that_the_other_reading_touches_falls_into_one_united_span_and_only_the_count_drops(self):
        tenth, eleventh, twelfth = self.three(self.CHAIN)
        self.assertEqual((tenth, eleventh, twelfth), ([(0, 18)], [(0, 19), (1, 18)], [(0, 19)]))
        self.assertEqual(span_cover(twelfth), span_cover(eleventh))                                                # 덮는 자리는 그대로
        view = rules.TextView(self.CHAIN)
        got = RP._unite_findings([quote_finding(1, 18), quote_finding(0, 19)], [quote_finding(0, 18)], view)
        self.assertEqual([(item.start, item.end) for item in got], [(0, 19)])                                      # 새 읽기의 겹친 둘이 합친 자리 하나에 든다
        got = RP._unite_findings([quote_finding(1, 18), quote_finding(0, 19)], [quote_finding(19, 21)], view)
        self.assertEqual(sorted((item.start, item.end) for item in got), [(0, 19), (1, 18), (19, 21)])             # 다른 읽기의 걸림이 사슬에 닿지 않으면 같은 읽기의 겹친 둘은 그대로 둘이다

    def test_an_old_reading_span_that_straddles_two_quotes_unites_both_quotes_and_the_text_between_but_not_the_verdict(self):
        tenth, eleventh, twelfth = self.three(self.TWO_QUOTES)
        self.assertEqual((tenth, eleventh, twelfth), ([(16, 35)], [(0, 17), (18, 35)], [(0, 35)]))
        self.assertEqual(span_cover(twelfth), span_cover(eleventh) | {17})                                          # 합친 자리가 두 인용과 그 사이 글(공백 한 칸)까지 덮는다 — 덮음이 는다
        self.assertEqual(span_cover(twelfth) - span_cover(eleventh), {17})                                          # 느는 글자는 그 사이 한 칸뿐이다(11차의 덮음에는 그 칸이 없다)
        view = rules.TextView(self.TWO_QUOTES)
        got = RP._unite_findings([quote_finding(0, 17), quote_finding(18, 35)], [quote_finding(16, 35)], view)
        self.assertEqual([(item.start, item.end) for item in got], [(0, 35)])
        found = RP._extra_findings(self.TWO_QUOTES, request_of(""))
        self.assertEqual({(item.code, item.level) for item in found}, {(CODE, rules.VERDICT_BLOCK)})              # 판정과 이유 코드는 11차와 같다(막힘·근거 없는 인용)


# ---- 읽기마다 자기 fold ---------------------------------------------------------------------------------------------------------------------
class MaterialsWiringTest(unittest.TestCase):
    """옛 읽기가 옛 재료 글로 견주는 길이 `read_answer` 끝에서 끝까지(그리고 줄 바꿈으로 쪼갠 인용을 이어 보는 길에도) 이어져 있다."""
    MARKED = "침구는 «계절»마다 바꿔 덮는 편이 좋다"                 # 새 표지가 글자 사이에 낀 재료 — 새 재료 글은 표지를 지워 인용과 같아진다

    def test_an_old_pair_is_compared_with_the_old_materials_text_through_read_answer(self):
        proposal, _base = read_line(f'앞말 "{Q_SPACED}" 뒷말', make_request(facts=self.MARKED))
        self.assertEqual(quote_spans(proposal), [f'"{Q_SPACED}"'])                      # WIP10 이 막던 줄이다 — 새 읽기만이면 근거 있음으로 풀린다
        proposal, _base = read_line(f'앞말 "{Q_SPACED}" 뒷말', make_request(facts=Q_SPACED))
        self.assertEqual(quote_spans(proposal), [])
        proposal, _base = read_line(f"앞말 «{Q_SPACED}» 뒷말", make_request(facts=self.MARKED))
        self.assertEqual(quote_spans(proposal), [])                                     # 새 짝은 새 재료 글로 견준다 — 표지를 지운 재료와 같아 근거 있음

    def test_the_lines_joined_path_gets_the_old_materials_text_too(self):
        request = make_request(facts=self.MARKED)
        text = "\n".join(["[[보완 1]]", "소제목: " + HEADINGS[0], '문단: 전문가는 "침구는 계절마다', '바꿔 덮는 편이 좋다" 라고 말합니다.', "[[끝 1]]"])
        proposal = RP.read_answer(text, request).proposals[0]
        self.assertEqual(quote_spans(proposal), ['"침구는 계절마다\n바꿔 덮는 편이 좋다"'])
        proposal = RP.read_answer(text, make_request(facts=Q_SPACED)).proposals[0]
        self.assertEqual(quote_spans(proposal), [])

    def test_the_name_check_compares_with_the_new_materials_text_so_a_name_with_new_marks_in_the_materials_is_found(self):
        """이름 확인(`_name_findings`)은 새 읽기의 재료 글(`_grounds` — 새 표지를 지운 글)로 견준다. 옛 재료 글(`_legacy_grounds` — 새 표지가 글자로 남는다)로 견주면 재료에 새 표지가 낀 이름이 '재료에 없음' 으로 읽혀
        확인 권장이 거짓으로 붙는다(독립 검증 Q 변이 WQ42 — 인용 점검의 두 읽기와 달리 이름 점검은 읽기를 가리지 않고 새 재료 글 하나로만 견준다)."""
        text = "문단: 김철수 박사는 이렇게 말합니다."

        def names(request):
            return [item.code for item in RP._extra_findings(text, request) if item.code == R.CODE_UNGROUNDED_NAME]

        for materials in ("담당은 김철수 박사", "담당은 김«철»수 박사", "담당은 «김철수 박사»", "담당은 김‹철›수 박사", "담당은 „김철수 박사“", '담당은 "김철수" 박사'):
            self.assertEqual(names(request_of(materials)), [], materials)                  # 재료에 있는 이름은 표지가 어디에 끼어 있어도 확인 권장이 안 붙는다
        self.assertEqual(names(request_of("담당은 이영희 선생")), [R.CODE_UNGROUNDED_NAME])      # 통제 — 재료에 이름이 없으면 확인 권장이 하나 붙는다
        proposal, _base = read_line("김철수 박사는 이렇게 말합니다.", make_request(facts="담당은 김«철»수 박사"))
        self.assertNotIn(R.CODE_UNGROUNDED_NAME, {finding.code for finding in proposal.verdict.findings})        # 관문 끝에서 끝까지도 같다
        proposal, _base = read_line("김철수 박사는 이렇게 말합니다.", make_request(facts="담당은 이영희 선생"))
        self.assertIn(R.CODE_UNGROUNDED_NAME, {finding.code for finding in proposal.verdict.findings})


# ---- 고정 반례 -------------------------------------------------------------------------------------------------------------------------------
class FixedCounterexampleTest(unittest.TestCase):
    """S 가 찾은 최소 반례(S1–S5·S10)와 통제 — 실제 `read_answer`, 문단 하나, 재료에 없는 15자 인용 Q. WIP10 은 막고 WIP11 은 통과시키던 줄이다."""

    @classmethod
    def setUpClass(cls):
        cls.request = make_request()

    def check(self, line, spans):
        proposal, _base = read_line(line, self.request)
        self.assertEqual((proposal.verdict.verdict, proposal.selectable, CODE in block_codes(proposal)), (rules.VERDICT_BLOCK, False, True), line)
        self.assertEqual(quote_spans(proposal), spans, line)

    def test_the_minimal_counter_examples_are_blocked_again_with_the_old_pairs_place(self):
        self.check(f'„문장 "{Q}" 끝“', [f'"{Q}"'])                                       # S1 — `„` 가 곧은 인용의 닫는 짝을 먹는다
        self.check(f'앞말 "앞말 «{Q}" 뒷말', [f'"앞말 «{Q}"'])                             # S2 — 닫히지 않은 새 여는 표지가 곧은 인용을 가린다
        self.check(f'앞말 "앞말 ‹{Q}" 뒷말', [f'"앞말 ‹{Q}"'])                             # S3
        self.check(f'앞말 "앞말 〝{Q}" 뒷말', [f'"앞말 〝{Q}"'])                           # S4
        self.check(f'앞말 "앞말 „{Q}" 뒷말', [f'"앞말 „{Q}"'])                             # S5 — 새 읽기만으로는 안쪽 자리만 줄어들던 줄: 옛 짝의 자리 하나로 알린다(겹치는 걸림은 하나)
        self.check('앞말 "침구는계절마다바«꿔»" 뒷말', ['"침구는계절마다바«꿔»"'])           # S10 — 원인 B: 새 표지를 지우면 9자라 놓치던 줄
        self.check('전문가는 "가나다라마바사아자»" 라고 말합니다.', ['"가나다라마바사아자»"'])   # Q — 9자 + 닫는 `»`: 옛 fold 로는 10자

    def test_the_old_marks_beside_the_new_ones_that_never_hid_anything_stay_blocked(self):
        self.check(f"앞말 「앞말 «{Q}」 뒷말", [f"「앞말 «{Q}」"])                          # S7 — 낫표는 닫는 글자가 달라 영향이 없었다
        self.check(f'앞말 "{Q}" 뒷말', [f'"{Q}"'])                                       # S8 통제

    def test_the_control_with_only_new_marks_is_blocked_by_the_new_reading_as_it_was_in_wip11(self):
        self.check(f"앞말 «{Q}» 뒷말", [f"«{Q}»"])                                         # S9 통제 — WIP10 통과·WIP11 막힘(의도한 새 동작)이고 WIP12 도 막힌다
        self.check(f"앞말 ‹{Q}› 뒷말", [f"‹{Q}›"])
        self.check(f"앞말 〝{Q}〞 뒷말", [f"〝{Q}〞"])
        self.check(f"앞말 „{Q}“ 뒷말", [f"„{Q}“"])

    def test_sixteen_stray_new_openers_in_front_do_not_let_the_straight_quote_through(self):
        for mark in "«‹〝":
            self.check(mark * DEPTH + f' 전문가는 "{Q_SPACED}" 라고 말합니다.', [f'"{Q_SPACED}"'])
        self.check("„" * DEPTH + f' 전문가는 "{Q_SPACED}" 라고 말합니다.', [f'„„ 전문가는 "{Q_SPACED}"'])         # `„` 는 곧은 따옴표로 닫혀 새 읽기가 맨 위 둘을 짝으로 읽는다 — 옛 짝과 겹치니 합친 자리 하나
        for mark in "«‹„〝":
            self.check(f'전문가는 "{Q_SPACED} {mark} 그리고 더" 라고 말합니다.', [f'"{Q_SPACED} {mark} 그리고 더"'])
        self.check(f'„전문가는 "{Q_SPACED}" 라고 말합니다.', [f'"{Q_SPACED}"'])

    def test_a_grounded_quote_is_still_left_alone_in_every_shape(self):
        request = make_request(facts=Q_SPACED)
        for line in (f'„문장 "{Q_SPACED}" 끝“', f"앞말 «{Q_SPACED}» 뒷말", f'앞말 "{Q_SPACED}" 뒷말', f"앞말 „{Q_SPACED}“ 뒷말", f"앞말 「{Q_SPACED}」 뒷말"):
            proposal, _base = read_line(line, request)
            self.assertNotIn(CODE, [finding.code for finding in proposal.verdict.findings], line)


class PerReadingFoldTest(unittest.TestCase):
    def test_an_old_pair_counts_its_characters_with_the_old_fold_and_a_new_pair_with_the_new_fold(self):
        cases = (
            ('앞말 "침구는계절마다바«꿔»" 뒷말', True),                      # 옛 짝 — 새 표지를 지우면 9자지만 옛 fold 로는 11자
            ('전문가는 "가나다라마바사아자»" 라고 말합니다.', True),             # 옛 짝 — 9자 + `»`
            ("앞말 «가나다라마바사아«자»» 뒷말", False),                      # 새 짝 — 안쪽 새 표지를 지우면 9자: 옛 fold 로 세면(11자) 거짓 양성이 늘어난다
            ("앞말 ‹가나다라마바사아〝자〞› 뒷말", False),
            ("앞말 «가나다라마바사아자차» 뒷말", True),                       # 새 짝 — 10자는 막힌다
            ("앞말 «가나다라마바사아자» 뒷말", False),                         # 새 짝 — 9자는 안 막힌다(경계)
        )
        for line, blocked in cases:
            self.assertEqual(bool(findings_cover(line)), blocked, line)
            self.assertEqual(bool(old_cover(line) | wip11_cover(line)), blocked, line)

    def test_the_new_fold_is_not_applied_to_old_pairs_and_the_old_fold_is_not_applied_to_new_pairs(self):
        old_pair = '앞말 "침구는계절마다바«꿔»" 뒷말'
        new_pair = "앞말 «가나다라마바사아«자»» 뒷말"
        self.assertEqual(wip11_cover(old_pair), set())                                  # 새 읽기만이면 놓친다
        self.assertEqual(old_cover(new_pair), set())                                    # 옛 읽기는 새 표지 쌍을 읽지 않는다
        self.assertNotEqual(findings_cover(old_pair), set())
        self.assertEqual(findings_cover(new_pair), set())
        pairs = RP.quoted_texts(new_pair)
        self.assertEqual(len(pairs), 2)
        self.assertGreaterEqual(len(RP._legacy_fold(pairs[-1][2])), RP.MIN_QUOTE_CHARS)   # 옛 fold 로는 10자 이상이라 옛 fold 를 새 짝에 쓰면 막혀 버린다 — 그러지 않는다
        self.assertLess(len(RP.fold(pairs[-1][2])), RP.MIN_QUOTE_CHARS)


# ---- 겹치는 걸림은 하나로 -----------------------------------------------------------------------------------------------------------------------
class UniteSpansTest(unittest.TestCase):
    def test_overlapping_spans_of_the_two_readings_become_one_and_the_rest_stay(self):
        cases = (
            ([(7, 24)], [(3, 24)], [(3, 24)]),                                          # 새 읽기 걸림이 옛 읽기 걸림 안에 든다 → 바깥(옛 짝의 자리)
            ([(3, 40)], [(7, 24)], [(3, 40)]),                                          # 옛 읽기 걸림이 새 읽기 걸림 안에 든다 → 바깥(새 짝의 자리)
            ([(7, 40)], [(3, 24)], [(3, 40)]),                                          # 걸치기만 한다 → 합친 자리
            ([(3, 10)], [(10, 20)], [(3, 10), (10, 20)]),                               # 맞닿기만 하면 겹침이 아니다 → 둘
            ([(4, 26), (27, 44)], [(25, 44)], [(4, 44)]),                               # 되살린 하나가 새 걸림 둘을 잇는다 → 하나
            ([(0, 10), (20, 30)], [(40, 50)], [(0, 10), (20, 30), (40, 50)]),           # 안 겹치면 모두 그대로(위치 순)
            ([(0, 50), (10, 20)], [], [(0, 50), (10, 20)]),                             # 되살린 것이 없으면 새 읽기 걸림 그대로(순서도)
            ([(10, 20), (0, 50)], [], [(10, 20), (0, 50)]),
            ([], [(5, 15), (10, 30)], [(5, 15), (10, 30)]),                             # 같은 읽기끼리의 겹침(옛 읽기의 안쪽·바깥 인용)은 그대로 둘이다 — 하나로 합치는 것은 두 읽기 사이의 겹침뿐
            ([(5, 15), (10, 30)], [], [(5, 15), (10, 30)]),
            ([(0, 5)], [(2, 4), (6, 9)], [(0, 5), (6, 9)]),
        )
        for spans, revived, expected in cases:
            self.assertEqual(RP._unite_spans(spans, revived), expected, (spans, revived))

    def test_the_united_spans_match_a_slow_reference_and_never_cover_less(self):
        rng = random.Random(SEED)
        for _ in range(500):
            spans = [(a, a + rng.randint(1, 8)) for a in (rng.randint(0, 30) for _ in range(rng.randint(0, 5)))]
            revived = [(a, a + rng.randint(1, 8)) for a in (rng.randint(0, 30) for _ in range(rng.randint(0, 5)))]
            united = RP._unite_spans(spans, revived)
            self.assertEqual(span_cover(united), span_cover(spans) | span_cover(revived), (spans, revived))
            self.assertEqual(sorted(united), sorted(slow_unite(spans, revived)), (spans, revived))

    def test_in_the_findings_the_nested_case_keeps_the_outer_old_pair_and_the_bridging_case_gives_one_finding(self):
        nested = rules.TextView(f'앞말 "앞말 „{Q}" 뒷말')
        found = united_findings(nested, "")
        self.assertEqual([nested.text[item.start:item.end] for item in found], [f'"앞말 „{Q}"'])
        partial = rules.TextView(f'앞말 "앞말 «{Q}" 뒷말»')
        found = united_findings(partial, "")
        self.assertEqual([partial.text[item.start:item.end] for item in found], [f'"앞말 «{Q}" 뒷말»'])         # 새 짝(« … »)과 옛 짝이 걸친다 → 합친 자리 하나
        inner = rules.TextView('«앞말 "침구는계절마다바«꿔»" 뒷말 이어짐»')
        found = united_findings(inner, "")
        self.assertEqual([inner.text[item.start:item.end] for item in found], [inner.text])                    # 새 짝 안의 옛 짝(글자 수로만 되살아난 것)은 바깥 하나

    def test_without_a_revived_finding_the_new_readings_own_overlaps_are_untouched(self):
        both = rules.TextView(f"『바깥 「{Q_SPACED}」 다시 바깥 이어짐』")                    # 같은 읽기 안의 안쪽·바깥 인용은 두 걸림 그대로(WIP10·WIP11 과 같다)
        found = united_findings(both, "")
        self.assertEqual([both.text[item.start:item.end] for item in found], [f"「{Q_SPACED}」", both.text])
        new = rules.TextView(f"«바깥 ‹{Q_SPACED}› 다시 바깥 이어짐»")
        found = united_findings(new, "")
        self.assertEqual([new.text[item.start:item.end] for item in found], [f"‹{Q_SPACED}›", new.text])


# ---- 새 닫는 표지는 스택을 아래로 훑는다 -------------------------------------------------------------------------------------------------------
class ClosingMarkScanTest(unittest.TestCase):
    """새 읽기의 닫는 표지(`»` `›` `〞`)와 옛 낫표(`」` `』`)는 안쪽에 닫히지 않은 열기가 있어도 가장 가까운 짝에 닫는다(그 위의 열기는 버린다) — 맨 위만 보면 짝이 안 생긴다."""
    PAIRS = (("«", "»"), ("‹", "›"), ("〝", "〞"), ("「", "」"), ("『", "』"))
    STRAYS = ("‹", "„", "〝", "«", "「", "『", "\"", "'")

    def test_a_closing_mark_closes_over_one_two_and_three_unclosed_openers_inside(self):
        for opening, closing in self.PAIRS:
            others = [mark for mark in self.STRAYS if mark != opening]
            for count in (1, 2, 3):
                for start in range(len(others)):
                    strays = "".join(others[(start + step) % len(others)] for step in range(count))
                    line = f"{opening}{Q_SPACED} {strays} 뒷말{closing}"
                    pairs = RP.quoted_texts(line)
                    self.assertIn((0, len(line), line[1:-1]), pairs, (opening, closing, strays))
                    self.assertIn((0, len(line), line[1:-1]), wip11_quoted_texts(line), (opening, closing, strays))      # 새 읽기 한 번으로 이미 읽힌다 — 옛 읽기가 되살린 것이 아니다

    def test_the_whole_gate_blocks_an_ungrounded_quote_closed_over_unclosed_new_openers(self):
        request = make_request()
        for opening, closing in (("«", "»"), ("‹", "›"), ("〝", "〞")):
            for strays in ("‹", "„ 〝", "« ‹ 〝"):
                if opening in strays:
                    continue
                line = f"앞말 {opening}{Q_SPACED} {strays} 더{closing} 끝"
                proposal, _base = read_line(line, request)
                self.assertEqual(quote_spans(proposal), [f"{opening}{Q_SPACED} {strays} 더{closing}"], line)

    def test_the_openers_a_closing_mark_skipped_are_dropped_and_cannot_close_later(self):
        for opening, closing in (("«", "»"), ("‹", "›"), ("〝", "〞"), ("「", "」")):
            for stray_opening, stray_closing in (("‹", "›"), ("«", "»"), ("〝", "〞"), ("「", "」")):
                if stray_opening == opening:
                    continue
                line = f"{opening}가나다 라마바 {stray_opening}사아자 차카타 {closing} 파하 {stray_closing}"
                current = RP.quoted_texts(line)                                                 # 새 읽기
                self.assertEqual([(a, b) for a, b, _inner in current], [(0, line.index(closing) + 1)], line)     # 건너뛴 열기는 버려져 뒤의 닫는 표지가 짝으로 쓰지 못한다
                self.assertEqual(current, wip11_quoted_texts(line), line)

    def test_a_closing_mark_without_its_opener_or_with_another_kinds_opener_closes_nothing(self):
        for line in (f"{Q_SPACED}»", f"‹{Q_SPACED}»", f"«{Q_SPACED}›", f"〝{Q_SPACED}»", f"「{Q_SPACED}〞", f"„{Q_SPACED}»"):
            self.assertEqual(RP.quoted_texts(line), [], line)


# ---- 건강 판정은 긴 문장에서도 돈다 ------------------------------------------------------------------------------------------------------------
class HealthLongSentenceTest(unittest.TestCase):
    """S N9 — 60자 이상 한 문장 속 건강 단정도 막힌다(긴 문장의 건강 판정을 끈 변이를 이 시험이 따로 잡는다)."""
    CLAIM = "이 영양제를 먹으면 당뇨가 완치됩니다."
    PAD = "겨울 이불은 가볍고 따뜻한 것이 좋아요 "

    def block_codes_of(self, sentence):
        request = make_request()
        text = "\n".join(["[[보완 1]]", "소제목: " + HEADINGS[0], "문단: " + sentence, "[[끝 1]]"])
        return block_codes(RP.read_answer(text, request).proposals[0])

    def test_a_health_claim_is_blocked_in_sentences_of_sixty_to_four_hundred_characters(self):
        self.assertEqual(self.block_codes_of(self.CLAIM), [R.CODE_HEALTH_CLAIM])
        for size in (61, 80, 120, 250, 399):
            lead = (self.PAD * 40)[:size - len(self.CLAIM) - 1]
            sentence = lead.rstrip() + " " + self.CLAIM
            self.assertGreaterEqual(len(sentence), 60)
            self.assertLessEqual(len(sentence), 400)
            self.assertEqual(self.block_codes_of(sentence), [R.CODE_HEALTH_CLAIM], size)
            self.assertEqual(self.block_codes_of(self.CLAIM.rstrip(".") + " " + (self.PAD * 40)[:size - len(self.CLAIM)].rstrip() + "."), [R.CODE_HEALTH_CLAIM], size)

    def test_a_health_claim_in_a_very_long_sentence_is_found_in_the_piece_that_holds_it(self):
        lead = (self.PAD * 40)[:RP.HEALTH_UNIT_MAX + 50]
        for sentence in (self.CLAIM.rstrip(".") + " " + lead + ".", lead + " " + self.CLAIM):
            self.assertGreater(len(sentence), RP.HEALTH_UNIT_MAX)
            self.assertIn(R.CODE_HEALTH_CLAIM, self.block_codes_of(sentence))
            self.assertTrue(any(RP.health_stop(piece) for piece in RP.health_pieces(sentence)))


# ---- 결정성 · 상한 · 정렬 ---------------------------------------------------------------------------------------------------------------------
class DeterminismAndCapTest(unittest.TestCase):
    def test_the_same_answer_gives_the_same_findings_in_the_same_order_every_time(self):
        for number, text in enumerate(itertools.islice(answers(80, SEED + 30), 80)):
            materials = MATERIALS[number % len(MATERIALS)]
            self.assertEqual(RP._extra_findings(text, request_of(materials)), RP._extra_findings(text, request_of(materials)), text)

    def test_a_united_block_is_not_pushed_out_of_the_hundred_findings_by_review_findings_and_comes_first(self):
        request = make_request(wide=True)
        evidence = [f"문단: {chr(0xAC00 + index * 7)}마을 분들은 하루 세 번 이 차를 마시면 혈압이 내려갑니다." for index in range(120)]
        revived = f'문단: 앞말 "앞말 «{Q}" 뒷말'                                               # 11차는 통과·옛 읽기가 되살린 막힘
        text = "\n".join(["[[보완 1]]", "소제목: (없음)", *evidence, revived, "[[끝 1]]"])
        proposal = RP.read_answer(text, request).proposals[0]
        verdict = proposal.verdict
        self.assertEqual((verdict.verdict, proposal.selectable, verdict.truncated, len(verdict.findings)), (rules.VERDICT_BLOCK, False, True, rules.MAX_FINDINGS))
        self.assertEqual(verdict.findings[0].code, CODE)                                      # 막힘이 확인 권장보다 먼저라 100건에 밀리지 않는다
        self.assertEqual(proposal.text[verdict.findings[0].start:verdict.findings[0].end], f'"앞말 «{Q}"')
        self.assertTrue(all(item.level == rules.VERDICT_REVIEW for item in verdict.findings[1:]))
        self.assertEqual(rules.MAX_FINDINGS, 100)

    def test_the_depth_cap_stays_sixteen_in_both_readings(self):
        self.assertEqual(RP.MAX_QUOTE_DEPTH, DEPTH)
        deep = "「" * 20 + "가나다 라마바 사아자 차카타" + "」" * 20
        self.assertEqual(len(RP.quoted_texts(deep)), len(RP.quoted_texts(deep, RP._OLD_READING)))
        self.assertEqual([(a, b) for a, b, _inner in RP.quoted_texts(deep)], [(a, b) for a, b, _inner in old_quoted_texts(deep)])


# ---- 선형 시간 ------------------------------------------------------------------------------------------------------------------------------
PACKAGE_DIR = os.path.dirname(os.path.dirname(RP.__file__))             # `src/chanceblog_desktop` — 불러들인 그대로의 글자로 앞부분을 견준다(경로 글자를 고쳐 쓰면 `co_filename` 과 어긋난다)


def executed_steps(call, text, only=PACKAGE_DIR):
    """`call(text)` 를 부르는 동안 파이썬이 실행한 줄 수(`only` 로 시작하는 파일의 줄 사건)에 부른 파이썬 함수 수를 더한 값.
    시간이 아니라 센 수라 PC 가 바빠도 같은 소스·같은 입력이면 늘 같다(해시 씨앗·부하와 상관없다) — `sys.settrace` 를 쓰고, 이미 걸려 있던 추적 함수는 끝나면 돌려놓는다."""
    total = 0

    def on_line(frame, event, arg):
        nonlocal total
        if event == "line":
            total += 1
        return on_line

    def on_call(frame, event, arg):
        nonlocal total
        if event != "call":
            return None
        total += 1
        return on_line if frame.f_code.co_filename.startswith(only) else None

    previous = sys.gettrace()
    sys.settrace(on_call)
    try:
        call(text)
    finally:
        sys.settrace(previous)
    return total


class LinearTest(unittest.TestCase):
    """두 읽기를 읽고 겹친 걸림을 합치는 일이 한 줄의 길이에 제곱으로 느려지지 않는다 — 시간이 아니라 **실행한 줄 수**를 센다(PC 가 바빠도 흔들리지 않는다 — 시간 비율 시험은 변이 검사에서 선형인 코드도 부하에 빨개졌다).
    입력을 두 배씩 세 번 키울 때(50·100·200·400 블록) 줄 수가 한 번에 2.5배 안, 처음과 마지막이 9배 안이어야 한다 — 선형이면 두 배에 2배·여덟 배에 8배, 제곱이면 두 배에 4배·여덟 배에 64배라 확연히 넘는다.
    걸림이 수백 건으로 늘 때 줄 바꿈으로 쪼갠 글의 겹침 규칙(`_extra_findings` 의 11차 합치기)은 걸림 수에 곱으로 걸리는 11차의 모양 그대로라 여기서 재지 않는다 — 12차가 더한 일(읽기 둘·합치기)만 잰다.
    한계: 줄 수는 파이썬이 한 줄씩 도는 일만 센다 — C 로 도는 훑기(리스트 `in`·`index` 같은 것)의 제곱은 못 본다. 그것은 시간으로만 보이는데 시간은 부하에 흔들려 이 모듈은 시간을 단언하지 않는다."""
    BLOCKS = (50, 100, 200, 400)
    DOUBLING_LIMIT, WHOLE_LIMIT, FLOOR_STEPS = 2.5, 9, 1000
    SHAPES = {
        "revived": lambda n: ('"앞말 «가나다라마바사아자차카" 뒷말 ') * n,                       # 새 여는 표지가 곧은 인용을 가린다 — 옛 읽기가 하나씩 되살린다
        "nested": lambda n: ('앞말 "앞말 „가나다라마바사아자차카" 뒷말 ') * n,                    # 새 걸림이 옛 걸림 안에 든다 — 합칠 겹침이 블록마다 있다
        "bridging": lambda n: ('앞말 "앞말 «가나다라마바사아자차카" 뒷말» ') * n,                  # 걸치는 겹침
        "stray": lambda n: "«‹„〝" * (n * 6) + ' "가나다라마바사아자차카" ',
    }

    def counts(self, call, make):
        call(make(5))                                                                       # 처음 부를 때의 준비(정규식 쌓기 같은 것)를 센 수에 넣지 않는다
        return [executed_steps(call, make(blocks)) for blocks in self.BLOCKS]

    def assert_linear(self, label, counts):
        self.assertGreater(counts[0], self.FLOOR_STEPS, (label, counts))                    # 센 것이 있다 — 파일 글자가 어긋나 하나도 못 세면 비율이 알 수 없는 값이 되는데 그 길로 통과하지 못하게 한다
        for small, large in zip(counts, counts[1:]):
            self.assertLess(large / small, self.DOUBLING_LIMIT, (label, counts))            # 두 배에 2.5배 안
        self.assertLess(counts[-1] / counts[0], self.WHOLE_LIMIT, (label, counts))          # 여덟 배에 9배 안

    def test_reading_twice_and_uniting_the_spans_stay_linear_in_the_line_length(self):
        def quote_path(text):
            RP._quote_findings(rules.TextView(text), "")

        def extra_path(text):
            RP._extra_findings(text, request_of(""))

        for name, make in self.SHAPES.items():
            self.assert_linear(("줄마다 본 걸림 — 읽기 둘과 합치기", name), self.counts(quote_path, make))
        self.assert_linear(("관문 셋 전체(`_extra_findings`) — 줄 하나", "nested"), self.counts(extra_path, self.SHAPES["nested"]))

    def test_the_step_counter_tells_a_quadratic_loop_from_a_linear_one_counts_only_its_own_files_and_puts_the_old_tracer_back(self):
        def linear(text):
            for _char in text:
                pass

        def quadratic(text):
            for _outer in text:
                for _inner in text:
                    pass

        here = linear.__code__.co_filename
        small, large = "x" * 100, "x" * 200
        self.assertLess(executed_steps(linear, large, here) / executed_steps(linear, small, here), 2.1)
        self.assertGreater(executed_steps(quadratic, large, here) / executed_steps(quadratic, small, here), 3.5)
        self.assertEqual(executed_steps(quadratic, small, PACKAGE_DIR), 1)                  # 센 파일 밖의 줄은 세지 않는다 — 부른 함수 하나뿐
        self.assertEqual(executed_steps(linear, small, here), executed_steps(linear, small, here))      # 같은 입력은 늘 같은 수다
        marker = lambda frame, event, arg: None
        before = sys.gettrace()
        sys.settrace(marker)
        try:
            executed_steps(linear, small, here)
            self.assertIs(sys.gettrace(), marker)                                           # 이미 걸려 있던 추적 함수(커버리지 도구 같은 것)를 돌려놓는다
        finally:
            sys.settrace(before)


if __name__ == "__main__":
    unittest.main()
