"""붙인 답 읽기 시험(AI-1b — 결정 D-1105·D-1107·D-1118) — 네트워크·시크릿·Qt 없이 돈다.

지키는 것:
  1) **표지가 없거나 틀리면 '못 읽음' 으로 닫는다** — 기본값으로 채우지 않는다. 읽은 것만 쓰는 부분 읽기가 기본이다.
  2) 표지 우회 — 표지 안의 표지·번호 중복·번호 불일치·누락·끝 표지 없음(잘림)·코드 펜스·굵은 글씨·앞뒤 인사·전각/동형 문자로 만든 표지·아주 긴 답 — 은 모두 **안전한 쪽**(쓰지 않거나 선택할 수 없음)으로 닫힌다.
  3) **막힌 제안은 어떤 길로도 선택 가능 상태가 되지 않는다** — `selectable` 은 칸이 아니라 계산이라 복사·재구성으로 바꿀 수 없다.
  4) 제안마다 AI 답 관문(`check_ai_reply`)을 **실제로 거친다**(거치지 않는 분기 0) — 호출 횟수와 넘기는 값(재료 숫자 근거·사용자 사실·금지 표현·목표 분량)을 가짜로 세어 확인한다.
  5) 제안의 모양(소제목·문단·목록·제목 후보)이 요청서가 부탁한 종류와 어긋나면 모양 문제를 달고 선택할 수 없다.
  6) 답의 원문은 `repr`·예외·로그·출력에 없다(종류·개수·위치만). 큰 입력에서도 선형 시간이다.
"""
import copy
import dataclasses
import io
import pickle
import sys
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import provider as P  # noqa: E402
from chanceblog_desktop.assist import reply as RP  # noqa: E402
from chanceblog_desktop.assist import request as R  # noqa: E402
from chanceblog_desktop.content import quality_rules as rules  # noqa: E402

PARAS = (                                                  # 서로 다른 문단(관문이 되풀이로 보지 않게) — 숫자·경험담·인사가 없다
    "이 부분은 읽는 분이 알아 두면 좋은 일반적인 안내를 차분하게 정리한 문단이에요. 상황에 따라 다를 수 있으니 필요한 만큼만 참고하시면 충분해요.",
    "처음 고를 때는 사용하는 공간과 계절을 먼저 떠올려 보면 선택이 한결 쉬워져요. 식구마다 편안하게 느끼는 정도가 달라서 천천히 비교해 보는 것이 좋아요.",
    "관리할 때는 제품에 붙은 안내 문구를 먼저 확인하는 습관이 도움이 돼요. 세탁이나 건조는 제품마다 방법이 다르니 안내를 따르는 쪽이 안전해요.",
    "보관하는 곳은 통풍이 잘 되고 습기가 적은 곳이 무난해요. 오래 두었던 것은 꺼내서 한 번 털어 주고 환기시키면 훨씬 산뜻해져요.",
    "소재마다 촉감과 무게감이 달라서 취향에 맞는 쪽을 고르면 만족하기 쉬워요. 가볍게 덮는 것을 좋아하는 분도 있고 묵직한 느낌을 좋아하는 분도 있어요.",
    "계절이 바뀔 때는 두께를 조절할 수 있는 구성을 생각해 보는 것도 방법이에요. 한 가지로 모든 계절을 나기보다 나누어 쓰면 관리가 편해요.",
)
HEADINGS = ("고르는 기준", "관리 방법")
CLAIM = "써 보니 정말 부드러웠어요."                         # 관문이 막는 경험 단정(사용자가 직접 적은 사실이 아닐 때)
SECRET = "AIza" + "Xy" * 18


def make_info():
    return R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불", "극세사"), sub_keywords=("보관", "세탁"), blog="네이버 블로그", audience="30대 직장인", tone="친근한 존댓말", post_type="정보형")


LENGTH = R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=1420, target_low=1880, target_high=2600, add=460, paragraph_max=300, headings=HEADINGS)
INTRO = R.Improvement(R.IMP_INTRO, metric="intro_keyword")
STRUCTURE = R.Improvement(R.IMP_STRUCTURE, metric="heading_count", measured=2, target_low=4, add=2)
TITLE = R.Improvement(R.IMP_TITLE, metric="title_count", count=3, title_max=40)
TIMING = R.Improvement(R.IMP_TIMING, metric="timing")
ALL_ITEMS = (LENGTH, INTRO, STRUCTURE, TITLE, TIMING)


def make_request(*items, ask="", facts="", taboo=(), extra=()):
    pieces = [make_info(), R.Structure(HEADINGS), R.TimingSignals(("지금은 12월 초(겨울 시작)",)), R.Improvements(tuple(items or (LENGTH, INTRO))), *extra]
    if ask:
        pieces.append(R.UserAsk(ask))
    if facts:
        pieces.append(R.UserFacts(facts))
    if taboo:
        pieces.append(R.Taboo(tuple(taboo)))
    result = R.build_request(pieces)
    assert isinstance(result, R.Request), getattr(result, "problems", None)
    return result


def blk(number, *lines, close=True):
    return "\n".join([f"[[보완 {number}]]", *lines] + ([f"[[끝 {number}]]"] if close else []))


GOOD1 = blk(1, "소제목: " + HEADINGS[0], "문단: " + PARAS[0], "소제목: " + HEADINGS[1], "문단: " + PARAS[1])
GOOD2 = blk(2, "소제목: (없음)", "문단: " + PARAS[2])
GOOD = GOOD1 + "\n" + GOOD2


class Base(unittest.TestCase):
    request = None

    @classmethod
    def setUpClass(cls):
        cls.request = make_request(LENGTH, INTRO)

    def read(self, text, request=None, **kwargs):
        return RP.read_answer(text, request or self.request, **kwargs)

    def numbers(self, reading):
        return [item.number for item in reading.proposals]

    def codes(self, proposal):
        return sorted({finding.code for finding in proposal.verdict.findings if finding.level == rules.VERDICT_BLOCK})


class ReadingBasicsTest(Base):
    def test_a_fake_answer_reads_into_one_passing_selectable_proposal_per_item(self):
        request = make_request(*ALL_ITEMS, ask="마무리를 짧게")
        answer = P.ask_once(P.FakeAssistant("ok"), request)
        self.assertIsInstance(answer, P.Answer)
        reading = self.read(answer.text, request)
        self.assertEqual((reading.status, reading.ok), (RP.STATUS_OK, True))
        self.assertEqual([(item.number, item.kind, item.metric) for item in reading.proposals], [(spec.number, spec.kind, spec.metric) for spec in request.items])
        self.assertEqual(reading.counts, RP.Counts(proposals=6, selectable=6, passed=6, review=0, blocked=0, truncated=0, shape=0, notes=0))
        self.assertEqual((reading.missing_numbers, reading.expected, reading.notes, reading.cleaned.total, reading.block_codes), ((), (1, 2, 3, 4, 5, 6), (), 0, ()))
        self.assertEqual(reading.selectable, reading.proposals)
        for item in reading.proposals:
            self.assertTrue(item.selectable)
            self.assertTrue(item.verdict.passed)
            self.assertEqual(item.issues, ())
            self.assertFalse(item.truncated)
            self.assertEqual(item.block_codes, ())
            self.assertEqual(item.label, RP.PROPOSAL_LABELS[item.kind])

    def test_the_shape_of_each_kind_of_proposal(self):
        request = make_request(*ALL_ITEMS, ask="마무리를 짧게")
        reading = self.read(P.FakeAssistant("ok").ask(request).text, request)
        by_kind = {item.kind: item for item in reading.proposals}
        length = by_kind["length"]
        self.assertEqual([(block.heading, block.known, len(block.paragraphs), block.front) for block in length.blocks], [(HEADINGS[0], True, 1, False), (HEADINGS[1], True, 1, False)])
        for kind in ("intro", "timing"):
            self.assertEqual([(block.front, block.known, len(block.paragraphs)) for block in by_kind[kind].blocks], [(True, True, 1)], kind)
        structure = by_kind["structure"]
        self.assertEqual([(block.known, len(block.paragraphs)) for block in structure.blocks], [(False, 1), (False, 1)])          # 새 소제목 이름은 요청서가 아는 이름이 아니다
        title = by_kind["title"]
        self.assertEqual((title.blocks, len(title.titles)), ((), 2))
        self.assertTrue(all(part.label == RP.PART_TITLE for part in title.titles))
        free = by_kind["free"]
        self.assertEqual([(block.heading, block.known) for block in free.blocks], [(HEADINGS[0], True), (HEADINGS[1], True)])

    def test_part_positions_point_into_the_proposal_text(self):
        request = make_request(*ALL_ITEMS, ask="마무리를 짧게")
        reading = self.read(P.FakeAssistant("ok").ask(request).text, request)
        for item in reading.proposals:
            for block in item.blocks:
                for part in block.parts:
                    self.assertTrue(item.text[part.start:part.end].endswith(part.text), (item.kind, part))
                    self.assertEqual(item.text[part.start:part.end].count("\n"), 0)
                if block.heading_part is not None:
                    self.assertTrue(item.text[block.heading_part.start:block.heading_part.end].endswith(block.heading_part.text))
            for part in item.titles:
                self.assertEqual(item.text[part.start:part.end], part.text)

    def test_the_same_answer_gives_an_equal_reading_and_the_answer_order_does_not_matter(self):
        first = self.read(GOOD)
        self.assertEqual(first, self.read(GOOD))
        self.assertEqual(first, self.read(GOOD2 + "\n" + GOOD1))
        self.assertEqual(first, self.read(GOOD.replace("\n", "\r\n")))
        self.assertEqual(first, self.read(chr(0xFEFF) + GOOD))

    def test_reading_does_not_change_the_request(self):
        request = make_request(LENGTH, INTRO)

        def snapshot():
            return copy.deepcopy(tuple(getattr(request, field.name) for field in dataclasses.fields(request) if field.name != "_made"))       # 안쪽 토큰은 복사본마다 새 객체라 견주지 않는다

        before = snapshot()
        self.read(GOOD, request)
        self.read(GOOD2, request)
        self.assertEqual(snapshot(), before)

    def test_a_partial_answer_reads_what_is_there_and_names_what_is_missing(self):
        reading = self.read(GOOD1)
        self.assertEqual((reading.status, self.numbers(reading), reading.missing_numbers), (RP.STATUS_OK, [1], (2,)))
        reading = self.read(GOOD2)
        self.assertEqual((self.numbers(reading), reading.missing_numbers), ([2], (1,)))

    def test_only_numbers_the_request_has_are_read(self):
        reading = self.read(GOOD + "\n" + blk(9, "소제목: (없음)", "문단: " + PARAS[3]))
        self.assertEqual(self.numbers(reading), [1, 2])
        self.assertEqual([(note.kind, note.number) for note in reading.notes], [(RP.NOTE_UNEXPECTED, 9)])
        reading = self.read(blk(0, "소제목: (없음)", "문단: " + PARAS[3]) + "\n" + blk(1000, "x") + "\n" + blk(-1, "y") + "\n" + GOOD)
        self.assertEqual(self.numbers(reading), [1, 2])
        self.assertEqual([(note.kind, note.number) for note in reading.notes], [(RP.NOTE_UNEXPECTED, 0)])                       # 세 자리를 넘는 번호와 음수는 표지가 아니다

    def test_markers_are_read_with_extra_spaces(self):
        reading = self.read(GOOD1.replace("[[보완 1]]", "[[ 보완  1 ]]").replace("[[끝 1]]", "[[끝1]]") + "\n" + GOOD2)
        self.assertEqual((self.numbers(reading), reading.counts.selectable), ([1, 2], 2))


class ReadingStatusTest(Base):
    def test_empty_and_not_text_and_too_long_are_closed_without_reading(self):
        for value, status in (("", RP.STATUS_EMPTY), ("  \n\t ", RP.STATUS_EMPTY), (None, RP.STATUS_NOT_TEXT), (5, RP.STATUS_NOT_TEXT), (b"bytes", RP.STATUS_NOT_TEXT), (["x"], RP.STATUS_NOT_TEXT),
                              ("가" * (RP.MAX_ANSWER_CHARS + 1), RP.STATUS_TOO_LONG)):
            reading = self.read(value)
            self.assertEqual((reading.status, reading.ok, reading.proposals, reading.selectable), (status, False, (), ()), repr(value)[:20])
            self.assertEqual((reading.expected, reading.missing_numbers), ((1, 2), (1, 2)))

    def test_the_answer_cap_is_72000_and_inclusive(self):
        self.assertEqual(RP.MAX_ANSWER_CHARS, 72_000)
        self.assertEqual(RP.MAX_ANSWER_CHARS, rules.REPLY_LIMIT_MAX * R.MAX_ITEMS)
        edge = GOOD + "\n" + "가" * (RP.MAX_ANSWER_CHARS - len(GOOD) - 1)
        self.assertEqual(len(edge), RP.MAX_ANSWER_CHARS)
        reading = self.read(edge)
        self.assertEqual((reading.status, self.numbers(reading), reading.cleaned.outside_lines), (RP.STATUS_OK, [1, 2], 1))
        self.assertEqual(self.read(edge + "가").status, RP.STATUS_TOO_LONG)

    def test_an_answer_without_markers_is_unreadable_and_is_not_filled_with_defaults(self):
        for text in ("소제목: 고르는 기준\n문단: " + PARAS[0], "알겠습니다. 요청하신 내용을 정리해 드릴게요.", PARAS[0], "[보완 1]\n문단: " + PARAS[0] + "\n[끝 1]", "보완 1\n" + PARAS[0] + "\n끝 1"):
            reading = self.read(text)
            self.assertEqual((reading.status, reading.proposals, reading.counts.proposals), (RP.STATUS_UNREADABLE, (), 0), text[:12])
            self.assertEqual(reading.missing_numbers, (1, 2))
            self.assertFalse(reading.ok)

    def test_a_request_that_is_not_a_request_is_a_programming_error_without_the_text(self):
        for bad in (None, "요청서 글", object(), {"text": "x"}):
            with self.assertRaises(TypeError) as caught:
                RP.read_answer("답 " + PARAS[0], bad)
            self.assertNotIn(PARAS[0][:10], str(caught.exception))
        forged = dataclasses.replace(self.request)                           # 같은 토큰을 가진 복사본 — 요청서로 읽힌다(복사하는 쪽이 `recheck` 로 막는다)
        self.assertEqual(self.read(GOOD, forged).status, RP.STATUS_OK)

    def test_odd_options_never_raise(self):
        for local_paths in (None, 5, "C:/x", ["abcd"], object()):
            self.assertEqual(self.read(GOOD, local_paths=local_paths).status, RP.STATUS_OK)
        self.assertEqual(self.read(GOOD, profile=object()).counts.proposals, 2)

    def test_a_reader_that_breaks_midway_closes_as_unreadable_and_says_nothing_about_the_breakage(self):
        boom = "BOOM_" + "읽기고장"
        with mock.patch.object(RP, "_read", side_effect=RuntimeError(boom)):
            reading = self.read(GOOD)
        self.assertEqual((reading.status, reading.proposals, reading.ok, reading.expected), (RP.STATUS_UNREADABLE, (), False, (1, 2)))
        self.assertNotIn(boom[:8], repr(reading))
        self.assertNotIn(boom[:8], str(dataclasses.asdict(reading)))
        self.assertEqual(self.read(GOOD).status, RP.STATUS_OK)                                    # 고장을 풀면 같은 답이 읽힌다


class MarkerPolicyTest(Base):
    """표지 우회 — 모두 안전한 쪽으로 닫힌다. 어떤 경우에도 '끝 표지로 닫힌 덩어리' 만 선택할 수 있다."""

    def assertNotes(self, reading, expected):
        self.assertEqual([(note.kind, note.number) for note in reading.notes], expected)

    def test_a_marker_inside_a_block_closes_the_earlier_one_as_unfinished(self):
        reading = self.read("[[보완 1]]\n소제목: " + HEADINGS[0] + "\n문단: " + PARAS[0] + "\n" + GOOD2)
        self.assertEqual(self.numbers(reading), [1, 2])
        first, second = reading.proposals
        self.assertEqual((first.truncated, first.selectable, second.truncated, second.selectable), (True, False, False, True))
        self.assertNotes(reading, [(RP.NOTE_TRUNCATED, 1)])
        self.assertEqual(reading.counts.truncated, 1)

    def test_a_marker_shaped_text_inside_the_content_is_not_kept_in_the_text(self):
        reading = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: " + PARAS[0] + " [[끝 5]] 끝에 붙은 표지", "문단: " + PARAS[1]) + "\n" + GOOD2)
        self.assertNotIn("[[", "".join(item.text for item in reading.proposals))
        self.assertEqual(self.numbers(reading), [1, 2])
        self.assertNotes(reading, [(RP.NOTE_MISMATCH_END, 5)])

    def test_duplicate_numbers_with_content_use_none_of_them(self):
        reading = self.read(GOOD1 + "\n" + GOOD1 + "\n" + GOOD2)
        self.assertEqual((self.numbers(reading), reading.missing_numbers), ([2], (1,)))
        self.assertNotes(reading, [(RP.NOTE_DUPLICATE, 1)])
        reading = self.read(GOOD1 + "\n" + GOOD2 + "\n" + GOOD1.replace(PARAS[0], PARAS[3]))
        self.assertEqual(self.numbers(reading), [2])
        self.assertEqual(len(reading.notes_of(RP.NOTE_DUPLICATE)), 1)

    def test_an_empty_or_echoed_copy_of_a_number_does_not_make_it_a_duplicate(self):
        reading = self.read(blk(1) + "\n" + GOOD)
        self.assertEqual(self.numbers(reading), [1, 2])
        self.assertNotes(reading, [(RP.NOTE_EMPTY_BLOCK, 1)])
        echo = blk(1, "소제목: (소제목 이름)", "문단: (문단)")
        reading = self.read(echo + "\n" + GOOD)
        self.assertEqual(self.numbers(reading), [1, 2])
        self.assertNotes(reading, [(RP.NOTE_ECHO, 1)])

    def test_an_end_marker_with_another_number_does_not_close_the_block(self):
        reading = self.read("[[보완 1]]\n소제목: " + HEADINGS[0] + "\n문단: " + PARAS[0] + "\n[[끝 2]]\n" + GOOD2)
        self.assertNotes(reading, [(RP.NOTE_MISMATCH_END, 2), (RP.NOTE_TRUNCATED, 1)])
        self.assertEqual([(item.number, item.truncated, item.selectable) for item in reading.proposals], [(1, True, False), (2, False, True)])

    def test_a_stray_end_marker_is_ignored_and_reported(self):
        reading = self.read("[[끝 1]]\n" + GOOD)
        self.assertNotes(reading, [(RP.NOTE_STRAY_END, 1)])
        self.assertEqual(reading.counts.selectable, 2)

    def test_a_missing_end_marker_is_readable_but_not_selectable(self):
        reading = self.read(GOOD1 + "\n" + blk(2, "소제목: (없음)", "문단: " + PARAS[2], close=False))
        self.assertEqual([(item.number, item.truncated, item.selectable) for item in reading.proposals], [(1, False, True), (2, True, False)])
        self.assertNotes(reading, [(RP.NOTE_TRUNCATED, 2)])
        self.assertEqual(reading.selectable, (reading.proposals[0],))
        self.assertTrue(reading.proposals[1].blocks)                          # 보여 주려고 읽기는 한다

    def test_the_fake_truncated_answer_cuts_the_last_proposal_only(self):
        request = make_request(*ALL_ITEMS)
        reading = self.read(P.FakeAssistant("truncated").ask(request).text, request)
        self.assertEqual([item.selectable for item in reading.proposals], [True, True, True, True, False])
        self.assertEqual(reading.counts.truncated, 1)

    def test_markers_made_of_look_alike_characters_never_make_a_selectable_proposal(self):
        wide_start, wide_end = chr(0xFF3B) * 2 + "보완 1" + chr(0xFF3D) * 2, chr(0xFF3B) * 2 + "끝 1" + chr(0xFF3D) * 2
        body = "\n소제목: " + HEADINGS[0] + "\n문단: " + PARAS[0] + "\n"
        reading = self.read(wide_start + body + wide_end)
        self.assertEqual((reading.status, reading.proposals), (RP.STATUS_UNREADABLE, ()))
        reading = self.read("[[보완 1]]" + body + wide_end + "\n" + GOOD2)
        first = reading.proposals[0]
        self.assertEqual((first.number, first.truncated, first.selectable), (1, True, False))
        reading = self.read(wide_start + body + "[[끝 1]]\n" + GOOD2)
        self.assertEqual(self.numbers(reading), [2])
        self.assertNotes(reading, [(RP.NOTE_STRAY_END, 1)])
        reading = self.read(("[[보완 " + chr(0xFF11) + "]]") + body + ("[[끝 " + chr(0xFF11) + "]]") + "\n" + GOOD2)
        self.assertEqual((self.numbers(reading), reading.missing_numbers), ([2], (1,)))

    def test_format_example_echo_is_not_read(self):
        text = "[[보완 1]]\n소제목: (소제목 이름)\n문단: (문단)\n[[끝 1]]\n[[보완 2]]\n소제목: (없음)\n문단: (문단)\n[[끝 2]]"
        reading = self.read(text)
        self.assertEqual((reading.status, reading.proposals), (RP.STATUS_UNREADABLE, ()))
        self.assertNotes(reading, [(RP.NOTE_ECHO, 1), (RP.NOTE_ECHO, 2)])

    def test_nothing_at_all_is_not_an_echo_and_only_the_format_example_lines_are(self):
        self.assertFalse(RP._is_echo([]))
        self.assertFalse(RP._is_echo(["문단: " + PARAS[0]]))
        self.assertTrue(RP._is_echo(["소제목: (소제목 이름)", "문단: (문단)"]))

    def test_blocks_with_nothing_inside_are_not_read(self):
        reading = self.read("[[보완 1]]\n[[끝 1]]\n[[보완 2]]\n\n[[끝 2]]")
        self.assertEqual((reading.status, reading.proposals), (RP.STATUS_UNREADABLE, ()))
        self.assertNotes(reading, [(RP.NOTE_EMPTY_BLOCK, 1), (RP.NOTE_EMPTY_BLOCK, 2)])

    def test_notes_are_capped_so_a_flood_of_markers_cannot_grow_the_list(self):
        self.assertEqual(RP.MAX_NOTES, 60)                                                   # 아래 단언은 상수 이름으로 견주므로 값 자체는 여기서 못박는다(화면이 한 줄씩 보이는 목록의 길이)
        started = time.perf_counter()
        reading = self.read("[[끝 1]]\n" * 8000 + GOOD)
        self.assertEqual((len(reading.notes), reading.counts.notes), (RP.MAX_NOTES, RP.MAX_NOTES))
        self.assertEqual(self.numbers(reading), [1, 2])
        reading = self.read("[[보완 1]]" * 3000 + "[[끝 7]]" * 3000 + GOOD)
        self.assertLessEqual(len(reading.notes), RP.MAX_NOTES)
        self.assertEqual(reading.status, RP.STATUS_OK)
        self.assertLess(time.perf_counter() - started, 30.0)


class CleaningTest(Base):
    def labels(self, reading):
        return dict(reading.cleaned.labels())

    def test_code_fences_around_or_inside_are_removed_and_counted(self):
        reading = self.read("```\n" + GOOD + "\n```")
        self.assertEqual((reading.counts.selectable, self.labels(reading)), (2, {"표지 밖 글": 2}))
        reading = self.read(blk(1, "```", "소제목: " + HEADINGS[0], "문단: " + PARAS[0], "```") + "\n" + GOOD2)
        self.assertEqual((reading.counts.selectable, self.labels(reading)), (2, {"코드 블록 표시": 2}))
        self.assertEqual(self.labels(self.read(blk(1, chr(0x7E) * 3, "소제목: " + HEADINGS[0], "문단: " + PARAS[0]) + "\n" + GOOD2)), {"코드 블록 표시": 1})

    def test_bold_and_heading_marks_are_removed_and_the_labels_still_read(self):
        reading = self.read(blk(1, "**소제목: " + HEADINGS[0] + "**", "**문단:** " + PARAS[0]) + "\n" + GOOD2)
        self.assertEqual((reading.counts.selectable, self.labels(reading)), (2, {"굵은 표시": 2}))
        self.assertEqual(reading.proposals[0].blocks[0].heading, HEADINGS[0])
        reading = self.read(blk(1, "## 소제목: " + HEADINGS[0], "문단: " + PARAS[0]) + "\n" + GOOD2)
        self.assertEqual((reading.counts.selectable, self.labels(reading)), (2, {"제목 기호": 1}))
        reading = self.read(blk(1, "##", "소제목: " + HEADINGS[0], "문단: " + PARAS[0]) + "\n" + GOOD2)
        self.assertEqual(reading.counts.selectable, 2)

    def test_empty_labels_are_removed(self):
        reading = self.read(blk(1, "소제목: " + HEADINGS[0], "문단:", "문단: " + PARAS[0]) + "\n" + GOOD2)
        self.assertEqual((reading.counts.selectable, self.labels(reading)), (2, {"빈 라벨 줄": 1}))

    def test_lines_outside_the_markers_are_not_read_and_are_counted(self):
        reading = self.read("물론이죠! 아래에 정리했어요.\n" + GOOD + "\n도움이 되셨길 바랍니다.\n더 필요하면 말씀해 주세요.")
        self.assertEqual((reading.counts.selectable, self.labels(reading)), (2, {"표지 밖 글": 3}))
        self.assertNotIn("물론이죠", "".join(item.text for item in reading.proposals))

    def test_an_unlabeled_greeting_line_at_the_edge_of_a_block_is_removed_by_the_gate_finding(self):
        head = self.read(blk(1, "물론이죠! 아래에 정리했어요.", "소제목: " + HEADINGS[0], "문단: " + PARAS[0]) + "\n" + GOOD2)
        self.assertEqual((head.counts.selectable, self.labels(head)), (2, {"앞뒤 인사 줄": 1}))
        self.assertNotIn("물론이죠", head.proposals[0].text)
        tail = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: " + PARAS[0], "죄송합니다. 다시 정리해 드릴게요.") + "\n" + GOOD2)
        self.assertEqual((tail.counts.selectable, self.labels(tail)), (2, {"앞뒤 인사 줄": 1}))

    def test_a_labeled_line_is_never_removed_so_a_greeting_inside_it_blocks_the_proposal(self):
        reading = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: 물론이죠! " + PARAS[0]) + "\n" + GOOD2)
        first = reading.proposals[0]
        self.assertEqual((first.selectable, self.codes(first), first.cleaned.greetings), (False, [rules.CODE_AI_LEAK], 0))

    def test_cleaned_counts_add_up_and_have_names(self):
        one, two = RP.Cleaned(fences=1, bold=2), RP.Cleaned(fences=3, outside_lines=4)
        self.assertEqual(one.plus(two), RP.Cleaned(fences=4, bold=2, outside_lines=4))
        self.assertEqual((one.total, one.any, RP.Cleaned().any), (3, True, False))
        self.assertEqual(one.labels(), (("코드 블록 표시", 1), ("굵은 표시", 2)))
        self.assertEqual([name for name, _label in RP.CLEANED_LABELS], [field.name for field in dataclasses.fields(RP.Cleaned)])
        reading = self.read("```\n" + blk(1, "**소제목: " + HEADINGS[0] + "**", "문단: " + PARAS[0]) + "\n" + GOOD2)
        self.assertEqual(reading.cleaned.total, reading.cleaned.fences + reading.cleaned.bold + reading.cleaned.headings + reading.cleaned.empty_labels + reading.cleaned.greetings + reading.cleaned.outside_lines)
        self.assertEqual(self.labels(reading), {"굵은 표시": 1, "표지 밖 글": 1})

    def test_crlf_and_bom_do_not_change_what_is_read(self):
        reading = self.read(chr(0xFEFF) + GOOD.replace("\n", "\r\n") + "\r\n")
        self.assertEqual((reading.counts.selectable, reading.cleaned.total), (2, 0))

    def test_a_bare_carriage_return_is_a_line_break_too_and_every_style_reads_the_same_as_lf(self):
        first = self.read(GOOD)
        for style in ("\r\n", "\r"):
            text = GOOD.replace("\n", style)
            self.assertEqual(self.read(text), first, repr(style))
            self.assertEqual(self.read(chr(0xFEFF) + text + style), first, repr(style))
        mixed = GOOD1.replace("\n", "\r") + "\r\n" + GOOD2.replace("\n", "\r\n")                      # 줄마다 줄 바꿈 모양이 달라도 같다
        self.assertEqual(self.read(mixed), first)
        self.assertEqual((first.counts.selectable, first.cleaned.total), (2, 0))
        self.assertEqual(self.read(blk(1, "소제목: " + HEADINGS[0], "문단: " + PARAS[0]).replace("\n", "\r")).counts.selectable, 1)       # 한 제안만 있어도 같다


class GreetingRemovalTest(Base):
    """앞 서문·뒤 인사는 **한 번 걷고 한 번 다시 검사한다** — 걷은 글은 다시 본 관문 판정에 AI 흘림도 막힘도 없을 때만 쓴다(총괄 정정 — AI-4 독립 검증의 `edge` 계약).
    진짜 관문으로 확인한다. 관문이 여러 줄에 걸친 맞춤을 어떤 edge 로 알리든(지금은 첫 줄 하나, 좁힌 뒤에는 body) 같은 결론이어야 한다."""

    HEAD = "물론이죠! 아래에 정리했어요."
    TAIL = "죄송합니다. 다시 정리해 드릴게요."
    BODY = ("소제목: " + HEADINGS[0], "문단: " + PARAS[0])

    def spy_read(self, text, request=None):
        calls = []
        real = RP.check_ai_reply

        def spy(reply, **kwargs):
            calls.append(reply)
            return real(reply, **kwargs)

        with mock.patch.object(RP, "check_ai_reply", spy):
            reading = self.read(text, request)
        return reading, calls

    def test_a_head_greeting_is_taken_out_and_the_gate_is_asked_again_about_the_text_without_it(self):
        reading, calls = self.spy_read(blk(1, self.HEAD, *self.BODY) + "\n" + GOOD2)
        first = reading.proposals[0]
        rest = "\n".join(self.BODY)
        self.assertEqual((first.selectable, first.cleaned.greetings, first.verdict.verdict), (True, 1, rules.VERDICT_PASS))
        self.assertEqual(calls[:3], ["\n".join((self.HEAD, *self.BODY)), self.HEAD, rest])            # 전체 → 그 줄만 → 걷은 글
        self.assertEqual(first.text, rest)
        self.assertEqual([(block.heading, block.paragraphs) for block in first.blocks], [(HEADINGS[0], (PARAS[0],))])     # 읽은 줄도 걷은 뒤의 줄
        self.assertEqual(len(calls), 4)                                                                # 둘째 제안은 한 번

    def test_a_tail_greeting_goes_the_same_way(self):
        reading, calls = self.spy_read(blk(1, *self.BODY, self.TAIL) + "\n" + GOOD2)
        first = reading.proposals[0]
        rest = "\n".join(self.BODY)
        self.assertEqual((first.selectable, first.cleaned.greetings, first.text), (True, 1, rest))
        self.assertEqual(calls[:3], ["\n".join((*self.BODY, self.TAIL)), self.TAIL, rest])

    def test_a_head_and_a_tail_greeting_are_taken_out_together_and_the_gate_is_asked_once_more(self):
        reading, calls = self.spy_read(blk(1, self.HEAD, *self.BODY, self.TAIL) + "\n" + GOOD2)
        first = reading.proposals[0]
        rest = "\n".join(self.BODY)
        self.assertEqual((first.selectable, first.cleaned.greetings, first.text), (True, 2, rest))
        self.assertEqual(calls[:4], ["\n".join((self.HEAD, *self.BODY, self.TAIL)), self.HEAD, self.TAIL, rest])

    def test_a_review_verdict_after_taking_the_greeting_out_is_used_and_a_person_looks_at_it(self):
        request = make_request(LENGTH, INTRO, facts="가격은 29,900원이었다고 메모함")
        first = self.read(blk(1, self.HEAD, "소제목: " + HEADINGS[0], "문단: 가격은 29,900원이었다.") + "\n" + GOOD2, request).proposals[0]
        self.assertEqual((first.verdict.verdict, first.selectable, first.cleaned.greetings), (rules.VERDICT_REVIEW, True, 1))
        self.assertNotIn("물론이죠", first.text)

    def test_two_stacked_greeting_lines_are_not_peeled_off_one_after_the_other(self):
        reading, calls = self.spy_read(blk(1, self.HEAD, self.TAIL, *self.BODY) + "\n" + GOOD2)
        first = reading.proposals[0]
        self.assertEqual((first.selectable, first.cleaned.greetings, first.verdict.blocked), (False, 0, True))
        self.assertIn(rules.CODE_AI_LEAK, self.codes(first))
        self.assertEqual(first.text, "\n".join((self.HEAD, self.TAIL, *self.BODY)))
        self.assertEqual(len(calls), 2)                                  # 걷지 않았으니 다시 부르지 않았다(첫 제안 한 번 + 둘째 제안 한 번)

    def test_a_leak_in_the_body_blocks_and_the_head_greeting_next_to_it_is_not_taken_out(self):
        lines = (self.HEAD, "소제목: " + HEADINGS[0], "문단: 물론이죠! " + PARAS[0], "문단: " + PARAS[1])
        reading, calls = self.spy_read(blk(1, *lines) + "\n" + GOOD2)
        first = reading.proposals[0]
        self.assertEqual((first.selectable, first.cleaned.greetings, first.text), (False, 0, "\n".join(lines)))
        self.assertEqual(len(calls), 2)

    def test_when_the_gate_still_blocks_after_the_greeting_is_out_the_proposal_keeps_the_text_and_verdict_as_first_given(self):
        lines = (self.HEAD, "소제목: " + HEADINGS[0], "문단: " + CLAIM)
        reading, calls = self.spy_read(blk(1, *lines) + "\n" + GOOD2)                                  # 사용자 사실이 없어 경험 문장은 막힌다
        first = reading.proposals[0]
        whole = "\n".join(lines)
        self.assertEqual((first.selectable, first.cleaned.greetings, first.text), (False, 0, whole))
        self.assertEqual(self.codes(first), sorted([rules.CODE_AI_LEAK, rules.CODE_EXPERIENCE]))      # 처음 판정 그대로 — 인사 걸림도 남아 있다
        self.assertEqual(calls[:3], [whole, self.HEAD, "\n".join(lines[1:])])                          # 걷고 다시 검사했지만 막혀 되돌렸다
        self.assertIn(self.HEAD, [part.text for block in first.blocks for part in block.parts])        # 되돌렸으니 읽은 줄에도 인사 줄이 그대로 있다

    def test_a_preface_spread_over_two_lines_is_not_cut_in_half_and_the_proposal_blocks(self):
        for lines in (("저는", "AI 입니다."), ("AI 로서", "저는 도와드리기 어려워요")):
            first = self.read(blk(1, *lines, *self.BODY) + "\n" + GOOD2).proposals[0]
            self.assertEqual((first.selectable, first.cleaned.greetings, first.verdict.blocked), (False, 0, True), lines)
            self.assertIn(rules.CODE_AI_LEAK, self.codes(first), lines)
            self.assertEqual(first.text.split("\n")[:2], list(lines), lines)                           # 남은 조각만 통과시키지 않았다 — 두 줄 모두 그대로

    def test_a_trailing_closing_split_over_two_lines_is_not_cut_in_half_either(self):
        lines = ("요청하신", "글입니다 죄송합니다")
        first = self.read(blk(1, *self.BODY, *lines) + "\n" + GOOD2).proposals[0]
        self.assertEqual((first.selectable, first.cleaned.greetings), (False, 0))
        self.assertEqual(first.text.split("\n")[-2:], list(lines))

    def test_markup_looking_text_is_carried_as_plain_text_and_never_interpreted_or_removed(self):
        """관문이 신호를 주지 않는 날 HTML 태그·`javascript:` 링크·마크다운 링크는 읽기가 걷지도 고치지도 않는다 — 글자 그대로 담는다(화면과 글에 넣는 길의 점검 몫, D-1118 ⑪)."""
        markup = "자세한 내용은 <b>여기</b>와 [안내 보기](javascript:alert(1)) 에서 보세요."
        first = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: " + markup) + "\n" + GOOD2).proposals[0]
        self.assertEqual(first.blocks[0].paragraphs, (markup,))
        self.assertIn(markup, first.text)
        self.assertEqual(first.cleaned.total, 0)


def _line_span(reply, index):
    lines = reply.split("\n")
    start = sum(len(line) + 1 for line in lines[:index])
    return start, start + len(lines[index])


def _leak(reply, *marks):
    """가짜 관문의 판정 — marks 마다 (줄 번호 0부터, edge) 로 그 줄 전체가 AI 흘림 한 건."""
    found = []
    for index, edge in marks:
        start, end = _line_span(reply, index)
        found.append(rules.make_finding(rules.CODE_AI_LEAK, "leak-08", "맞장구 인사", start, end, index + 1, edge=edge))
    return rules.make_verdict(found, len(reply), 12000)


def _verdict_of(reply, code, detail):
    return rules.make_verdict([rules.make_finding(code, detail, rules.CODE_LABELS[code], 0, 1, 1)], len(reply), 12000)


def _clean_verdict(reply):
    return rules.make_verdict([], len(reply), 12000)


class GreetingContractTest(Base):
    """관문이 알리는 `edge` 의 모양마다 — 진짜 관문이 아직 그렇게 알리지 않거나 앞으로 그렇게 알릴 모양도 가짜 관문으로 고정한다.
    가짜 관문은 호출 차례마다 정해 둔 판정을 돌려준다(n 번째 호출 → n 번째 항목, 마지막 항목은 그 뒤 호출에도)."""

    LINES = ("아무 서문 줄", "문단: " + PARAS[0], "문단: " + PARAS[1], "아무 끝 인사 줄")
    WHOLE = "\n".join(LINES)
    MIDDLE = "\n".join(LINES[1:3])
    NO_FIRST = "\n".join(LINES[1:])
    NO_LAST = "\n".join(LINES[:3])
    ALL_P = ("아무 서문 줄", PARAS[0], PARAS[1], "아무 끝 인사 줄")                                         # 제안이 담는 문단들 — 걷지 않았으면 네 줄 모두
    NO_FIRST_P, NO_LAST_P, MIDDLE_P = ALL_P[1:], ALL_P[:3], ALL_P[1:3]

    @staticmethod
    def paragraphs(item):
        return tuple(text for block in item.blocks for text in block.paragraphs)

    def run_fake(self, *script, lines=None):
        lines = self.LINES if lines is None else lines
        calls = []

        def fake(reply, **kwargs):
            calls.append(reply)
            return script[min(len(calls), len(script)) - 1](reply)

        with mock.patch.object(RP, "check_ai_reply", fake):
            reading = RP.read_answer(blk(1, *lines), make_request(INTRO))
        self.assertEqual(len(reading.proposals), 1)
        return reading.proposals[0], calls

    def head_verdict(self):
        return _leak(self.WHOLE, (0, "head"))

    def test_a_match_over_several_lines_that_comes_as_body_takes_nothing_out(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "body")))                          # 좁힌 뒤의 관문이 여러 줄 맞춤을 알리는 모양
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text, calls), (False, 0, self.WHOLE, [self.WHOLE]))
        self.assertEqual(item.verdict, _leak(self.WHOLE, (0, "body")))
        self.assertEqual(self.paragraphs(item), self.ALL_P)

    def test_a_head_that_is_only_a_piece_of_a_longer_match_is_not_taken_out(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head")), _clean_verdict)         # 지금 관문이 알리는 모양 — 첫 줄 하나만 head, 그 줄만으로는 안 걸린다
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text, calls), (False, 0, self.WHOLE, [self.WHOLE, self.LINES[0]]))
        self.assertEqual(item.verdict, self.head_verdict())
        self.assertEqual(self.paragraphs(item), self.ALL_P)

    def test_a_head_the_gate_still_flags_on_its_own_is_taken_out_and_the_text_without_it_is_checked(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head")), lambda reply: _leak(reply, (0, "body")), _clean_verdict)
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text), (True, 1, self.NO_FIRST))
        self.assertEqual(calls, [self.WHOLE, self.LINES[0], self.NO_FIRST])
        self.assertTrue(item.verdict.passed)
        self.assertEqual(self.paragraphs(item), self.NO_FIRST_P)                                        # 읽은 줄도 걷은 뒤의 줄이다(글과 줄이 어긋나지 않는다)

    def test_a_tail_goes_the_same_way(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (3, "tail")), lambda reply: _leak(reply, (0, "body")), _clean_verdict)
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text), (True, 1, self.NO_LAST))
        self.assertEqual(calls, [self.WHOLE, self.LINES[3], self.NO_LAST])
        self.assertEqual(self.paragraphs(item), self.NO_LAST_P)

    def test_a_head_and_a_tail_are_taken_out_together_with_one_check_each_and_one_more_at_the_end(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head"), (3, "tail")), lambda reply: _leak(reply, (0, "body")), lambda reply: _leak(reply, (0, "body")), _clean_verdict)
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text), (True, 2, self.MIDDLE))
        self.assertEqual(calls, [self.WHOLE, self.LINES[0], self.LINES[3], self.MIDDLE])
        self.assertEqual(self.paragraphs(item), self.MIDDLE_P)

    def test_a_check_that_comes_back_with_the_leak_again_puts_everything_back(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head")), lambda reply: _leak(reply, (0, "body")), lambda reply: _leak(reply, (0, "head")))
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text, len(calls)), (False, 0, self.WHOLE, 3))
        self.assertEqual(item.verdict, self.head_verdict())
        self.assertEqual(self.paragraphs(item), self.ALL_P)                                             # 되돌리면 읽은 줄도 처음 그대로(걷은 줄이 빠지지 않는다)

    def test_a_check_that_comes_back_blocked_for_another_reason_puts_everything_back(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head")), lambda reply: _leak(reply, (0, "body")), lambda reply: _verdict_of(reply, rules.CODE_SECRET, "named"))
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text, len(calls)), (False, 0, self.WHOLE, 3))
        self.assertEqual(item.verdict, self.head_verdict())
        self.assertEqual(self.paragraphs(item), self.ALL_P)

    def test_a_check_that_comes_back_with_a_review_verdict_is_used(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head")), lambda reply: _leak(reply, (0, "body")), lambda reply: _verdict_of(reply, rules.CODE_FACT_CHECK, "price"))
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text, len(calls)), (True, 1, self.NO_FIRST, 3))
        self.assertTrue(item.verdict.needs_review)

    def test_a_check_that_is_not_blocked_but_still_carries_the_leak_puts_everything_back(self):
        def again(reply):
            return dataclasses.replace(_leak(reply, (0, "head")), verdict=rules.VERDICT_REVIEW)          # 막힘 등급은 아니어도 같은 AI 흘림이 남았다

        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head")), lambda reply: _leak(reply, (0, "body")), again)
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text, len(calls)), (False, 0, self.WHOLE, 3))
        self.assertEqual(item.verdict, self.head_verdict())
        self.assertEqual(self.paragraphs(item), self.ALL_P)

    def test_a_gate_that_cannot_run_during_the_extra_checks_takes_nothing_out_and_blocks(self):
        def boom(reply):
            raise RuntimeError("gate failure " + reply[:6])

        for script in ((lambda reply: _leak(reply, (0, "head")), boom), (lambda reply: _leak(reply, (0, "head")), lambda reply: _leak(reply, (0, "body")), boom)):
            item, calls = self.run_fake(*script)
            self.assertEqual((item.selectable, item.cleaned.greetings, item.text, len(calls)), (False, 0, self.WHOLE, len(script)))
            self.assertTrue(item.verdict.blocked)
            self.assertNotIn("gate failure", repr(item))

    def test_a_flag_that_is_not_on_the_first_or_last_line_is_not_trusted(self):
        for marks in (((1, "head"),), ((0, "tail"),), ((2, "tail"),), ((1, "tail"),), ((3, "head"),)):
            item, calls = self.run_fake(lambda reply, marks=marks: _leak(reply, *marks), lambda reply: _leak(reply, (0, "body")), _clean_verdict)
            self.assertEqual((item.selectable, item.cleaned.greetings, item.text, calls), (False, 0, self.WHOLE, [self.WHOLE]), marks)

    def test_a_flag_that_points_at_the_last_character_of_a_line_belongs_to_that_line_and_not_to_the_next_one(self):
        _start, end = _line_span(self.WHOLE, 2)                                                           # 끝에서 둘째 줄 — 그 줄의 마지막 글자 하나만 가리킨다(다음 줄 시작 바로 앞)
        pointing = rules.make_verdict([rules.make_finding(rules.CODE_AI_LEAK, "leak-08", "맞장구 인사", end - 1, end, 3, edge="tail")], len(self.WHOLE), 12000)
        item, calls = self.run_fake(lambda reply: pointing, lambda reply: _leak(reply, (0, "body")), _clean_verdict)
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text, calls), (False, 0, self.WHOLE, [self.WHOLE]))

    def test_one_flag_that_is_not_head_or_tail_keeps_the_head_and_tail_flags_from_taking_anything_out(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head"), (1, "body"), (3, "tail")), lambda reply: _leak(reply, (0, "body")), _clean_verdict)
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text, calls), (False, 0, self.WHOLE, [self.WHOLE]))

    def test_a_flag_without_an_edge_is_not_trusted(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "")), lambda reply: _leak(reply, (0, "body")), _clean_verdict)
        self.assertEqual((item.selectable, item.cleaned.greetings, calls), (False, 0, [self.WHOLE]))

    def test_a_verdict_whose_findings_were_cut_short_takes_nothing_out(self):
        def cut(reply):
            return dataclasses.replace(_leak(reply, (0, "head")), truncated=True)

        item, calls = self.run_fake(cut, lambda reply: _leak(reply, (0, "body")), _clean_verdict)
        self.assertEqual((item.selectable, item.cleaned.greetings, calls), (False, 0, [self.WHOLE]))

    def test_a_labeled_line_is_never_taken_out_even_when_it_is_flagged_as_head(self):
        lines = ("문단: " + PARAS[0], "문단: " + PARAS[1], "문단: " + PARAS[2])
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head")), lambda reply: _leak(reply, (0, "body")), _clean_verdict, lines=lines)
        self.assertEqual((item.selectable, item.cleaned.greetings, calls), (False, 0, ["\n".join(lines)]))

    def test_a_single_line_answer_has_no_head_or_tail_and_nothing_is_taken_out(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "head")), lambda reply: _leak(reply, (0, "body")), _clean_verdict, lines=("문단: " + PARAS[0],))
        self.assertEqual((item.selectable, item.cleaned.greetings, len(calls)), (False, 0, 1))

    def test_a_flag_on_a_text_with_no_lines_to_check_takes_nothing_out_and_does_not_break(self):
        item, calls = self.run_fake(lambda reply: _leak(reply, (0, "tail")), lines=("소제목: 없음",))                # 지시 줄뿐이라 관문에 넘길 글이 비어 있다(괄호 없는 `없음` 은 예시 되풀이로 읽지 않는다)
        self.assertEqual((item.selectable, item.cleaned.greetings, calls), (False, 0, [""]))
        self.assertTrue(item.verdict.blocked)

    def test_no_leak_flag_means_one_call_and_the_text_as_it_is(self):
        item, calls = self.run_fake(_clean_verdict)
        self.assertEqual((item.selectable, item.cleaned.greetings, item.text, calls), (True, 0, self.WHOLE, [self.WHOLE]))

    def test_the_title_kind_goes_the_same_way(self):
        lines = ("제목은 이거예요", "목록: 차근차근 알아보는 겨울 이불 고르기", "목록: 극세사 이불 관리 기준")
        shown = ["제목은 이거예요", "차근차근 알아보는 겨울 이불 고르기", "극세사 이불 관리 기준"]               # 제목 후보는 `목록:` 라벨을 뗀 글을 넘긴다
        script = (lambda reply: _leak(reply, (0, "head")), lambda reply: _leak(reply, (0, "body")), _clean_verdict)
        calls = []

        def fake(reply, **kwargs):
            calls.append((reply, kwargs["kind"]))
            return script[min(len(calls), len(script)) - 1](reply)

        with mock.patch.object(RP, "check_ai_reply", fake):
            item = RP.read_answer(blk(1, *lines), make_request(TITLE)).proposals[0]
        self.assertEqual(calls, [("\n".join(shown), rules.KIND_TITLE), (shown[0], rules.KIND_TITLE), ("\n".join(shown[1:]), rules.KIND_TITLE)])
        self.assertEqual((item.cleaned.greetings, [part.text for part in item.titles]), (1, shown[1:]))


class ShapePolicyTest(Base):
    """제안의 모양이 요청서가 부탁한 종류와 어긋나면 모양 문제를 달고 선택할 수 없다(글 자체는 관문이 따로 본다)."""

    def issues(self, reading, number=1):
        return [(item.kind, item.line) for item in [p for p in reading.proposals if p.number == number][0].issues]

    def test_length_item_rules(self):
        for lines, expected in (
            (("소제목: (없음)", "문단: " + PARAS[0]), [(RP.SHAPE_FRONT_NOT_ALLOWED, 0)]),
            (("소제목: 모르는 소제목", "문단: " + PARAS[0]), [(RP.SHAPE_HEADING_UNKNOWN, 1)]),
            (("문단: " + PARAS[0], "소제목: " + HEADINGS[0], "문단: " + PARAS[1]), [(RP.SHAPE_HEADING_MISSING, 1)]),
            (("소제목: " + HEADINGS[0],), [(RP.SHAPE_NO_CONTENT, 0)]),
            (("소제목: " + HEADINGS[0], "문단: " + PARAS[0], "소제목: " + HEADINGS[1]), [(RP.SHAPE_NO_CONTENT, 0)]),
        ):
            reading = self.read(blk(1, *lines) + "\n" + GOOD2)
            self.assertEqual(self.issues(reading), expected, lines)
            self.assertEqual([item.selectable for item in reading.proposals], [False, True], lines)
        reading = self.read(blk(1, "소제목: " + HEADINGS[0], "목록: " + PARAS[0]) + "\n" + GOOD2)
        self.assertEqual((self.issues(reading), reading.counts.selectable), ([], 2))                          # 분량 보완은 목록도 쓸 수 있다
        block = reading.proposals[0].blocks[0]
        self.assertEqual((block.paragraphs, block.items), ((), (PARAS[0],)))                                  # 문단 줄과 목록 줄은 따로 읽힌다
        block = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: " + PARAS[0], "목록: " + PARAS[1])).proposals[0].blocks[0]
        self.assertEqual((block.paragraphs, block.items), ((PARAS[0],), (PARAS[1],)))
        reading = self.read(blk(1, "소제목: 「" + HEADINGS[0] + "」", "문단: " + PARAS[0]) + "\n" + GOOD2)
        self.assertEqual((self.issues(reading), reading.proposals[0].blocks[0].heading), ([], HEADINGS[0]))   # 요청서가 감싼 「」 를 되풀이해도 이름으로 읽는다

    def test_front_item_rules(self):
        request = make_request(INTRO)
        for lines, expected in (
            (("소제목: " + HEADINGS[0], "문단: " + PARAS[0]), [(RP.SHAPE_HEADING_UNEXPECTED, 1)]),
            (("소제목: (없음)", "목록: " + PARAS[0]), [(RP.SHAPE_LIST_NOT_ALLOWED, 1)]),
            (("소제목: (없음)", "문단: " + PARAS[0], "소제목: (없음)", "문단: " + PARAS[1]), [(RP.SHAPE_EXTRA_BLOCK, 1)]),
        ):
            reading = self.read(blk(1, *lines), request)
            self.assertEqual(self.issues(reading), expected, lines)
            self.assertEqual(reading.counts.selectable, 0, lines)
        alone = self.read(blk(1, "소제목: (없음)"), request)                                                   # 지시 줄만 있으면 형식 예시를 되풀이한 것으로 본다
        self.assertEqual((alone.status, alone.proposals, [(note.kind, note.number) for note in alone.notes]), (RP.STATUS_UNREADABLE, (), [(RP.NOTE_ECHO, 1)]))
        reading = self.read(blk(1, "문단: " + PARAS[0], "문단: " + PARAS[1]), request)                       # 소제목 줄 없이 문단만 — 맨 앞에 더하는 보완이라 맨 앞으로 읽는다
        self.assertEqual((self.issues(reading), reading.counts.selectable, reading.proposals[0].blocks[0].front), ([], 1, True))

    def test_structure_item_rules(self):
        request = make_request(STRUCTURE)
        reading = self.read(blk(1, "소제목: 새로운 이름", "문단: " + PARAS[0], "소제목: " + HEADINGS[0], "문단: " + PARAS[1]), request)
        self.assertEqual((self.issues(reading), [block.known for block in reading.proposals[0].blocks]), ([], [False, True]))
        reading = self.read(blk(1, "소제목: (없음)", "문단: " + PARAS[0]), request)
        self.assertEqual(self.issues(reading), [(RP.SHAPE_FRONT_NOT_ALLOWED, 0)])
        reading = self.read(blk(1, "문단: " + PARAS[0]), request)
        self.assertEqual(self.issues(reading), [(RP.SHAPE_HEADING_MISSING, 1)])

    def test_title_item_rules(self):
        request = make_request(TITLE)
        ok = self.read(blk(1, "목록: 첫째 제목 후보", "목록: 둘째 제목 후보", "셋째 제목 후보"), request)
        self.assertEqual((self.issues(ok), len(ok.proposals[0].titles), ok.proposals[0].selectable), ([], 3, True))
        for lines, expected in ((("소제목: 이름", "목록: 제목 후보"), [(RP.SHAPE_LABEL_NOT_ALLOWED, 1)]), (("문단: 제목 후보",), [(RP.SHAPE_LABEL_NOT_ALLOWED, 1), (RP.SHAPE_NO_CONTENT, 0)])):
            reading = self.read(blk(1, *lines), request)
            self.assertEqual(self.issues(reading), expected, lines)
            self.assertFalse(reading.proposals[0].selectable)

    def test_free_item_takes_a_known_heading_or_the_front(self):
        request = make_request(LENGTH, ask="마무리를 짧게")
        free = blk(2, "소제목: (없음)", "문단: " + PARAS[2])
        self.assertEqual(self.read(GOOD1 + "\n" + free, request).counts.selectable, 2)
        reading = self.read(GOOD1 + "\n" + blk(2, "소제목: 모르는 소제목", "문단: " + PARAS[2]), request)
        self.assertEqual(self.issues(reading, 2), [(RP.SHAPE_HEADING_UNKNOWN, 1)])

    def test_every_shape_kind_has_a_sentence_in_messages(self):
        from chanceblog_desktop.assist import messages as M
        for kind in RP.SHAPE_KINDS:
            self.assertTrue(M.issue_text(RP.ShapeIssue(kind, 1)))
        for kind in RP.NOTE_KINDS:
            self.assertTrue(M.note_text(RP.Note(kind, 1)))


class GateIntegrationTest(Base):
    """제안마다 AI-4 관문을 실제로 거치고, 관문이 막은 제안은 선택할 수 없다."""

    def test_the_real_gate_blocks_what_it_blocks_and_the_proposal_is_not_selectable(self):
        request = make_request(LENGTH, INTRO, taboo=("최저가",), facts="가격은 29,900원이었다고 메모함")
        for sentence, code in (
            (CLAIM, rules.CODE_EXPERIENCE), ("다녀왔어요 매장에.", rules.CODE_EXPERIENCE), ("가격은 39,900원입니다.", rules.CODE_UNGROUNDED_NUMBER), ("최저가로 사세요.", rules.CODE_FORBIDDEN),
            ("물론이죠! 아래에 정리했어요.", rules.CODE_AI_LEAK), ("연락은 010-1234-5678 로 주세요.", rules.CODE_UNGROUNDED_NUMBER), ("올해 2025년에 나온 제품입니다.", rules.CODE_UNGROUNDED_NUMBER),
            ("키는 " + SECRET + " 입니다.", rules.CODE_SECRET),
        ):
            reading = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: " + sentence) + "\n" + GOOD2, request)
            first = reading.proposals[0]
            self.assertFalse(first.selectable, sentence)
            self.assertIn(code, self.codes(first), sentence)
            self.assertEqual(first.verdict.verdict, rules.VERDICT_BLOCK)
            self.assertEqual((reading.proposals[1].selectable, reading.counts.blocked, reading.counts.selectable), (True, 1, 1), sentence)

    def test_numbers_in_the_material_rows_are_grounded_and_numbers_only_in_the_item_lines_are_not(self):
        request = make_request(LENGTH, INTRO, facts="가격은 29,900원이었다고 메모함")
        for sentence, blocked in (("가격은 29,900원이었어요.", False), ("30대 직장인에게 알맞은 두께예요.", False), ("460자 가까이 더해요.", True), ("총 1,880자 정도로 쓰면 돼요.", True), ("지금 1,420자예요.", True)):
            first = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: " + sentence) + "\n" + GOOD2, request).proposals[0]
            self.assertEqual(rules.CODE_UNGROUNDED_NUMBER in self.codes(first), blocked, sentence)

    def test_a_sentence_the_user_wrote_is_allowed_but_a_new_claim_is_blocked(self):
        request = make_request(LENGTH, INTRO, facts="써 보니 극세사 이불이 따뜻했다. 가격은 29,900원이었다.")
        given = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: 써 보니 극세사 이불이 따뜻했다.") + "\n" + GOOD2, request).proposals[0]
        self.assertEqual((given.selectable, self.codes(given)), (True, []))
        fresh = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: " + CLAIM) + "\n" + GOOD2, request).proposals[0]
        self.assertEqual((fresh.selectable, self.codes(fresh)), (False, [rules.CODE_EXPERIENCE]))
        without = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: 써 보니 극세사 이불이 따뜻했다.") + "\n" + GOOD2).proposals[0]
        self.assertFalse(without.selectable)

    def test_a_title_item_is_checked_as_a_title(self):
        request = make_request(TITLE, taboo=("최저가",))
        ban = self.read(blk(1, "목록: 정말 놀라운 최저가 이불!!!"), request).proposals[0]
        self.assertEqual((ban.selectable, self.codes(ban)), (False, [rules.CODE_FORBIDDEN, rules.CODE_TITLE_BAN]))
        long = self.read(blk(1, "목록: " + "가" * 90), request).proposals[0]
        self.assertEqual((long.selectable, [f.code for f in long.verdict.findings]), (True, ["TITLE_LENGTH"]))
        fine = self.read(blk(1, "목록: 차근차근 알아보는 겨울 이불 고르기", "목록: 극세사 이불 관리 기준"), request).proposals[0]
        self.assertEqual((fine.selectable, fine.verdict.verdict), (True, rules.VERDICT_PASS))

    def test_a_local_path_the_caller_names_is_blocked_in_the_answer(self):
        folder = "D:/chance_data/work"
        text = blk(1, "소제목: " + HEADINGS[0], "문단: 저장 위치는 " + folder + "/draft 예요.") + "\n" + GOOD2
        self.assertTrue(self.read(text).proposals[0].selectable)
        named = self.read(text, local_paths=[folder]).proposals[0]
        self.assertEqual((named.selectable, self.codes(named)), (False, [rules.CODE_LOCAL_PATH]))

    def test_the_gate_is_called_for_every_proposal_with_the_request_values(self):
        request = make_request(*ALL_ITEMS, ask="마무리를 짧게", facts="겨울에 쓰는 이불 메모", taboo=("최저가",))
        answer = P.FakeAssistant("ok").ask(request).text
        calls = []
        real = RP.check_ai_reply

        def spy(text, **kwargs):
            calls.append((text, kwargs))
            return real(text, **kwargs)

        marker = object()
        with mock.patch.object(RP, "check_ai_reply", spy):
            reading = self.read(answer, request, profile=marker, local_paths=["D:/chance_data/work"])
        self.assertEqual(len(reading.proposals), 6)
        by_text = {item.text: item for item in reading.proposals}
        self.assertEqual(sorted(text for text, _kwargs in calls), sorted(by_text))            # 제안마다 정확히 한 번(관문을 거치지 않는 제안 0)
        specs = {spec.number: spec for spec in request.items}
        for text, kwargs in calls:
            item = by_text[text]
            spec = specs[item.number]
            self.assertEqual(kwargs["kind"], rules.KIND_TITLE if spec.kind == R.IMP_TITLE else rules.KIND_BODY)
            self.assertEqual((kwargs["forbidden"], kwargs["experience_given"], kwargs["user_sentences"], kwargs["grounded_numbers"]), (request.forbidden, True, request.facts, request.materials_text))
            self.assertEqual(kwargs["target_chars"], spec.target_chars if spec.target_chars >= 1 else None)
            self.assertIs(kwargs["profile"], marker)
            self.assertEqual(kwargs["local_paths"], ["D:/chance_data/work"])
        free = [kwargs for text, kwargs in calls if by_text[text].kind == "free"][0]
        self.assertIsNone(free["target_chars"])
        no_facts = make_request(LENGTH, INTRO)
        with mock.patch.object(RP, "check_ai_reply", spy):
            self.read(GOOD, no_facts)
        self.assertFalse(calls[-1][1]["experience_given"])

    def test_a_gate_that_cannot_run_closes_every_proposal(self):
        def boom(text, **kwargs):
            raise RuntimeError("gate failure " + text[:8])

        with mock.patch.object(RP, "check_ai_reply", boom):
            reading = self.read(GOOD)
        self.assertEqual((reading.status, reading.counts.proposals, reading.counts.blocked, reading.counts.selectable), (RP.STATUS_OK, 2, 2, 0))
        for item in reading.proposals:
            self.assertEqual((item.selectable, self.codes(item)), (False, [rules.CODE_NOT_TEXT]))
            self.assertNotIn("gate failure", repr(item))

    def test_blocked_reasons_come_out_as_codes_without_the_sentences(self):
        reading = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: " + CLAIM) + "\n" + blk(2, "소제목: (없음)", "문단: 물론이죠! " + PARAS[2]))
        self.assertEqual(reading.block_codes, (rules.CODE_EXPERIENCE, rules.CODE_AI_LEAK))
        self.assertEqual(R.BlockedKinds(reading.block_codes).codes, reading.block_codes)
        self.assertEqual(reading.proposals[0].block_codes, (rules.CODE_EXPERIENCE,))
        self.assertTrue(set(reading.block_codes) <= set(R.REASON_NAMES))
        self.assertEqual(self.read(GOOD).block_codes, ())

    def test_a_review_verdict_stays_selectable_and_a_person_looks_at_it(self):
        request = make_request(LENGTH, INTRO, facts="가격은 29,900원이었다고 메모함")
        first = self.read(blk(1, "소제목: " + HEADINGS[0], "문단: 가격은 29,900원이었다.") + "\n" + GOOD2, request).proposals[0]
        self.assertEqual((first.verdict.verdict, first.selectable), (rules.VERDICT_REVIEW, True))


class BlockedNeverSelectableTest(Base):
    """막힌 제안(관문이 막음·끝 표지 없음·모양 문제)은 어떤 길로도 선택 가능 상태가 되지 않는다 — 필드·복사·재구성·정렬·세기."""

    def mixed(self):
        text = (blk(1, "소제목: " + HEADINGS[0], "문단: " + CLAIM) + "\n" + blk(2, "소제목: (없음)", "문단: " + PARAS[2], close=False))
        return self.read(text)

    def test_blocked_truncated_and_misshapen_proposals_are_not_selectable_anywhere(self):
        request = make_request(LENGTH, INTRO, STRUCTURE)
        text = (blk(1, "소제목: " + HEADINGS[0], "문단: " + CLAIM) + "\n" + blk(2, "소제목: (없음)", "문단: " + PARAS[2], close=False) + "\n" + blk(3, "문단: " + PARAS[3]))
        reading = self.read(text, request)
        self.assertEqual([(item.number, item.selectable) for item in reading.proposals], [(1, False), (2, False), (3, False)])
        self.assertEqual((reading.selectable, reading.counts.selectable), ((), 0))
        self.assertEqual((reading.counts.blocked, reading.counts.truncated, reading.counts.shape), (1, 1, 1))
        self.assertEqual(sum(1 for item in reading.proposals if item.verdict.blocked), 1)

    def test_selectable_is_computed_and_cannot_be_set_by_copying_or_rebuilding(self):
        reading = self.mixed()
        blocked, truncated = reading.proposals
        self.assertNotIn("selectable", [field.name for field in dataclasses.fields(RP.Proposal)])
        for item in (blocked, truncated):
            with self.assertRaises(TypeError):
                dataclasses.replace(item, selectable=True)
            with self.assertRaises(dataclasses.FrozenInstanceError):
                item.selectable = True
            with self.assertRaises(AttributeError):
                setattr(item, "selectable", True)
            for clone in (copy.copy(item), copy.deepcopy(item), pickle.loads(pickle.dumps(item)), dataclasses.replace(item), dataclasses.replace(item, metric="x")):
                self.assertFalse(clone.selectable)
            self.assertNotIn("selectable", dataclasses.asdict(item))
        self.assertEqual(copy.deepcopy(blocked), blocked)
        self.assertEqual(pickle.loads(pickle.dumps(reading)).selectable, ())
        self.assertEqual(copy.deepcopy(reading).counts, reading.counts)

    def test_a_proposal_rebuilt_by_hand_with_a_blocking_verdict_is_still_not_selectable(self):
        blocked = self.mixed().proposals[0]
        passing = self.read(GOOD).proposals[0]
        by_hand = RP.Proposal(1, "length", "", blocked.blocks, (), blocked.text, blocked.verdict, RP.Cleaned(), (), False)
        self.assertFalse(by_hand.selectable)
        self.assertTrue(RP.Proposal(1, "length", "", passing.blocks, (), passing.text, passing.verdict, RP.Cleaned(), (), False).selectable)
        self.assertFalse(RP.Proposal(1, "length", "", passing.blocks, (), passing.text, passing.verdict, RP.Cleaned(), (), True).selectable)
        self.assertFalse(RP.Proposal(1, "length", "", passing.blocks, (), passing.text, passing.verdict, RP.Cleaned(), (RP.ShapeIssue(RP.SHAPE_NO_CONTENT),), False).selectable)

    def test_sorting_grouping_and_equality_do_not_make_a_blocked_proposal_selectable(self):
        reading = self.mixed()
        for ordered in (sorted(reading.proposals, key=lambda item: -item.number), sorted(reading.proposals, key=lambda item: item.text), list(reversed(reading.proposals)), reading.proposals[::-1]):
            self.assertEqual([item.selectable for item in ordered], [False, False])
        self.assertEqual([item for item in reading.proposals if item.selectable], [])
        self.assertNotEqual(reading.proposals[0], reading.proposals[1])
        self.assertEqual(reading.proposals[0], dataclasses.replace(reading.proposals[0]))
        self.assertEqual(dict.fromkeys(reading.proposals, 1).keys() and len({item.number for item in reading.proposals}), 2)

    def test_the_reading_and_counts_agree_on_what_is_selectable(self):
        for text in (GOOD, GOOD1, self.mixed_text(), GOOD + "\n" + GOOD2):
            reading = self.read(text)
            self.assertEqual(reading.counts.selectable, len(reading.selectable))
            self.assertEqual(reading.counts.proposals, len(reading.proposals))
            self.assertEqual(reading.counts.blocked, sum(1 for item in reading.proposals if item.verdict.blocked))
            self.assertTrue(all(item.selectable for item in reading.selectable))
            self.assertTrue(all(not item.verdict.blocked and not item.truncated and not item.issues for item in reading.selectable))

    def mixed_text(self):
        return blk(1, "소제목: " + HEADINGS[0], "문단: " + CLAIM) + "\n" + GOOD2

    def test_the_fake_blocked_answer_blocks_the_first_proposal_only(self):
        request = make_request(*ALL_ITEMS)
        reading = self.read(P.FakeAssistant("blocked").ask(request).text, request)
        self.assertEqual([item.selectable for item in reading.proposals], [False, True, True, True, True])
        self.assertEqual(self.codes(reading.proposals[0]), [rules.CODE_EXPERIENCE])


class ReadingPrivacyAndSpeedTest(Base):
    CANARY = "비공개 문장 하나 CANARYZQ"

    def test_reprs_logs_prints_and_exception_messages_carry_no_answer_text(self):
        text = blk(1, "소제목: " + HEADINGS[0], "문단: " + self.CANARY + " " + PARAS[0]) + "\n" + blk(2, "소제목: (없음)", "문단: " + SECRET + " " + PARAS[2])
        out, err = io.StringIO(), io.StringIO()
        with self.assertNoLogs(level="DEBUG"), redirect_stdout(out), redirect_stderr(err):
            reading = self.read(text)
            shown = [repr(reading), str(reading), repr(reading.counts), repr(reading.notes), repr(reading.cleaned), repr(reading.proposals), str(reading.proposals)]
            for item in reading.proposals:
                shown += [repr(item), str(item), repr(item.blocks), repr(item.issues), repr(item.cleaned)]
                for block in item.blocks:
                    shown += [repr(block), repr(block.parts)]
            with self.assertRaises(TypeError) as caught:
                RP.read_answer(text, "요청서 글")
            shown.append(str(caught.exception))
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        for fragment in (self.CANARY, PARAS[0][:12], PARAS[2][:12], SECRET, SECRET[:10], "비공개"):
            for piece in shown:
                self.assertNotIn(fragment, piece)
        self.assertEqual(repr(reading.proposals[0]), f"Proposal(number=1, kind=length, verdict={reading.proposals[0].verdict.verdict}, selectable=True)")
        self.assertEqual(repr(reading), "Reading(status=ok, proposals=2)")

    def test_big_and_pathological_answers_finish_quickly(self):
        started = time.perf_counter()
        samples = (
            "가" * 71_000, "\n".join(["문단: " + PARAS[0]] * 600), ("[[보완 1]]\n소제목: " + HEADINGS[0] + "\n" + "문단: 가나다. " * 4000 + "\n[[끝 1]]"), "```\n" * 15_000 + GOOD, "**" * 30_000 + GOOD,
            "\n" * 70_000 + GOOD, "[[" * 30_000, "[[보완 1]]\n" * 6000, "물론이죠!\n" * 5000 + GOOD, ("소제목: x\n문단: y\n" * 3000) + "[[끝 1]]", "#" * 70_000,
        )
        for sample in samples:
            reading = self.read(sample)
            self.assertIn(reading.status, RP.STATUSES)
            self.assertLessEqual(len(reading.notes), RP.MAX_NOTES)
        self.assertLess(time.perf_counter() - started, 60.0)

    def test_reading_the_same_big_answer_twice_costs_about_the_same(self):
        big = "\n".join([GOOD1.replace(PARAS[0], PARAS[i % 6]) for i in range(1)] + [GOOD2]) + "\n" + "문단입니다. " * 6000
        started = time.perf_counter()
        first = self.read(big)
        middle = time.perf_counter()
        second = self.read(big)
        self.assertEqual(first, second)
        self.assertLess(time.perf_counter() - started, 30.0)
        self.assertLess(middle - started, 25.0)


if __name__ == "__main__":
    unittest.main()
