"""AI-4 관문 강화 — `content/quality_rules.py` 의 구조 규칙·길이 상한·숫자 열쇠·이유 코드·판정 자료형 시험.

지키는 것:
  1) 구조 규칙은 기준 숫자를 **프로필에서 읽는다**(복제 0) — 프로필 값(또는 같은 이름의 속성이 있는 아무 객체)을 바꾸면 결과가 따라 바뀌고, 프로필이 없으면 `NaverProfile` 의 기본값을 읽는다.
  2) 길이 상한·공백 연속 가드의 경계(딱 그 길이는 통과·하나 넘으면 막힘)와 잘못된 인자의 거절.
  3) 숫자 열쇠 — 전각·천 단위 쉼표·앞 0·수천 자리 숫자도 예외 없이.
  4) 이유 코드·등급·한국어 이름 표가 서로 어긋나지 않고, `ReplyFinding`·`ReplyVerdict` 가 잘못된 값을 거절하며, 판정은 막힘 > 확인 권장 > 통과 순으로 정해진다.
  5) AI-1b 가 글자로 저장·화면 연결에 쓰는 약속 — 이유 코드 17개·판정·종류·구조·표 이름·`edge` 의 **글자 값**과 자료형 칸 이름을 글자 그대로 못박는다(다른 시험은 상수 이름만 쓴다).
  6) 같은 자리에 겹친 걸림의 순서(코드 글자 순 → 세부 글자 순)·찾기 함수에 가드가 없다는 머리말 안내(`reply_limit`·`has_long_whitespace_run` 을 먼저 거는 것).
"""
import dataclasses
import json
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.check import claims, garbage  # noqa: E402
from chanceblog_desktop.content import quality_rules as qr  # noqa: E402
from chanceblog_desktop.content.profiles import NaverProfile  # noqa: E402
from chanceblog_desktop.security import shape  # noqa: E402

PROFILE_DEFAULTS = {item.name: item.default for item in dataclasses.fields(NaverProfile)}


def make_profile(**changes):
    return NaverProfile(key="naver_a", display_name="블로그 A", blog_url="https://blog.naver.com/example_a", **changes)


class StructureRulesTest(unittest.TestCase):
    def test_without_a_profile_the_numbers_are_the_profile_class_defaults(self):
        for name in ("subheading_min", "subheading_max", "paragraph_max_chars", "max_chars", "max_title_chars"):
            with self.subTest(name=name):
                self.assertEqual(qr.profile_value(None, name), PROFILE_DEFAULTS[name])

    def test_a_real_profile_overrides_the_default(self):
        profile = make_profile(subheading_min=1, subheading_max=2, paragraph_max_chars=50, max_chars=1500, min_chars=100, max_title_chars=30)
        self.assertEqual([qr.profile_value(profile, name) for name in ("subheading_min", "subheading_max", "paragraph_max_chars", "max_chars", "max_title_chars")], [1, 2, 50, 1500, 30])

    def test_any_object_with_the_attributes_works_and_numbers_are_read_not_copied(self):
        stand_in = SimpleNamespace(subheading_min=7, subheading_max=9, paragraph_max_chars=20)
        self.assertEqual(qr.structure_problems(6, [21, 20], None, stand_in), (qr.StructureProblem(qr.STRUCT_HEADINGS_FEW, -1, 6, 7), qr.StructureProblem(qr.STRUCT_PARAGRAPH_LONG, 0, 21, 20)))
        self.assertEqual(qr.structure_problems(10, [], True, stand_in), (qr.StructureProblem(qr.STRUCT_HEADINGS_MANY, -1, 10, 9),))
        self.assertEqual(qr.structure_problems(8, [20], None, stand_in), ())

    def test_a_missing_attribute_falls_back_to_the_default(self):
        stand_in = SimpleNamespace(subheading_min=7)
        self.assertEqual(qr.profile_value(stand_in, "subheading_max"), PROFILE_DEFAULTS["subheading_max"])
        self.assertEqual(qr.profile_value(SimpleNamespace(subheading_min=None), "subheading_min"), PROFILE_DEFAULTS["subheading_min"])

    def test_an_unknown_name_is_a_key_error(self):
        with self.assertRaises(KeyError):
            qr.profile_value(None, "no_such_value")

    def test_heading_count_boundaries(self):
        low, high = qr.profile_value(None, "subheading_min"), qr.profile_value(None, "subheading_max")
        self.assertEqual(qr.structure_problems(low - 1, [], None), (qr.StructureProblem(qr.STRUCT_HEADINGS_FEW, -1, low - 1, low),))
        self.assertEqual(qr.structure_problems(0, [], None), (qr.StructureProblem(qr.STRUCT_HEADINGS_FEW, -1, 0, low),))
        self.assertEqual(qr.structure_problems(low, [], None), ())
        self.assertEqual(qr.structure_problems(high, [], None), ())
        self.assertEqual(qr.structure_problems(high + 1, [], None), (qr.StructureProblem(qr.STRUCT_HEADINGS_MANY, -1, high + 1, high),))

    def test_an_unknown_heading_count_skips_the_rule(self):
        self.assertEqual(qr.structure_problems(None, [], None), ())

    def test_paragraph_length_boundary_and_index(self):
        limit = qr.profile_value(None, "paragraph_max_chars")
        found = qr.structure_problems(None, [limit, limit + 1, 5, limit + 40], None)
        self.assertEqual(found, (qr.StructureProblem(qr.STRUCT_PARAGRAPH_LONG, 1, limit + 1, limit), qr.StructureProblem(qr.STRUCT_PARAGRAPH_LONG, 3, limit + 40, limit)))
        self.assertEqual(qr.structure_problems(None, None, None), ())
        self.assertEqual(qr.structure_problems(None, (), None), ())

    def test_list_needed_rule(self):
        self.assertEqual(qr.structure_problems(None, [], False, require_list=True), (qr.StructureProblem(qr.STRUCT_LIST_MISSING, -1, 0, 1),))
        self.assertEqual(qr.structure_problems(None, [], True, require_list=True), ())
        self.assertEqual(qr.structure_problems(None, [], None, require_list=True), ())           # 목록 여부를 모르면 따지지 않는다
        self.assertEqual(qr.structure_problems(None, [], False), ())                             # 앱 프로필에는 칸이 없어 기본으로 꺼 둔다
        self.assertEqual(qr.structure_problems(None, [], False, make_profile()), ())

    def test_the_list_rule_follows_a_profile_attribute_and_the_argument_wins(self):
        wants_list = SimpleNamespace(require_list=True)
        self.assertEqual([item.kind for item in qr.structure_problems(None, [], False, wants_list)], [qr.STRUCT_LIST_MISSING])
        self.assertEqual(qr.structure_problems(None, [], False, wants_list, require_list=False), ())
        self.assertEqual(qr.structure_problems(None, [], False, SimpleNamespace(require_list=False), require_list=True)[0].kind, qr.STRUCT_LIST_MISSING)

    def test_problems_come_in_heading_list_paragraph_order(self):
        found = qr.structure_problems(0, [10 ** 4], False, require_list=True)
        self.assertEqual([item.kind for item in found], [qr.STRUCT_HEADINGS_FEW, qr.STRUCT_LIST_MISSING, qr.STRUCT_PARAGRAPH_LONG])

    def test_wrong_kinds_of_numbers_are_refused(self):
        for bad in (-1, True, 1.5, "3"):
            with self.subTest(heading_count=bad):
                with self.assertRaises(ValueError):
                    qr.structure_problems(bad, [], None)
            with self.subTest(paragraph_length=bad):
                with self.assertRaises(ValueError):
                    qr.structure_problems(None, [bad], None)

    def test_structure_kinds_and_labels_agree(self):
        self.assertEqual(set(qr.STRUCT_KINDS), set(qr.STRUCT_LABELS))
        self.assertEqual(len(set(qr.STRUCT_KINDS)), 4)


class ReplyLimitTest(unittest.TestCase):
    def test_the_documented_guard_numbers(self):
        self.assertEqual((qr.REPLY_OVERSIZE_FACTOR, qr.REPLY_LIMIT_MIN, qr.REPLY_LIMIT_MAX, qr.MAX_WHITESPACE_RUN), (3, 1000, 12000, 200))
        self.assertLess(qr.REPLY_LIMIT_MIN, qr.REPLY_LIMIT_MAX)

    def test_the_cap_stays_below_what_the_other_scanners_read(self):
        self.assertLessEqual(qr.REPLY_LIMIT_MAX, garbage.MAX_SCAN_CHARS)
        self.assertLessEqual(qr.REPLY_LIMIT_MAX, shape.MAX_SCAN_CHARS)

    def test_limit_is_three_times_the_target_between_the_floor_and_the_cap(self):
        self.assertEqual(qr.reply_limit(qr.KIND_BODY, 2000), 2000 * qr.REPLY_OVERSIZE_FACTOR)
        self.assertEqual(qr.reply_limit(qr.KIND_BODY, 1), qr.REPLY_LIMIT_MIN)
        self.assertEqual(qr.reply_limit(qr.KIND_BODY, 10 ** 6), qr.REPLY_LIMIT_MAX)
        self.assertEqual(qr.reply_limit(qr.KIND_BODY, 4000), 12000)
        self.assertEqual(qr.reply_limit(qr.KIND_BODY, 4001), qr.REPLY_LIMIT_MAX)
        self.assertEqual(qr.reply_limit(qr.KIND_TITLE, 500), 1500)

    def test_without_a_target_the_profile_length_limits_are_the_target(self):
        profile = make_profile(max_chars=1500, min_chars=100, max_title_chars=30)
        self.assertEqual(qr.reply_limit(qr.KIND_BODY, None, profile), 1500 * qr.REPLY_OVERSIZE_FACTOR)
        self.assertEqual(qr.reply_limit(qr.KIND_TITLE, None, profile), qr.REPLY_LIMIT_MIN)
        self.assertEqual(qr.reply_limit(qr.KIND_BODY), min(qr.REPLY_LIMIT_MAX, qr.REPLY_OVERSIZE_FACTOR * PROFILE_DEFAULTS["max_chars"]))
        self.assertEqual(qr.reply_limit(qr.KIND_TITLE), qr.REPLY_LIMIT_MIN)

    def test_wrong_arguments_are_refused(self):
        with self.assertRaises(ValueError):
            qr.reply_limit("poem")
        for bad in (0, -5, True, 1.5, "10"):
            with self.subTest(target_chars=bad):
                with self.assertRaises(ValueError):
                    qr.reply_limit(qr.KIND_BODY, bad)

    def test_kinds(self):
        self.assertEqual(qr.KINDS, (qr.KIND_BODY, qr.KIND_TITLE))


class WhitespaceRunTest(unittest.TestCase):
    def test_boundary(self):
        run = qr.MAX_WHITESPACE_RUN
        self.assertFalse(qr.has_long_whitespace_run("가" + " " * run + "나"))
        self.assertTrue(qr.has_long_whitespace_run("가" + " " * (run + 1) + "나"))
        self.assertTrue(qr.has_long_whitespace_run(" " * (run + 1)))

    def test_newlines_tabs_and_mixed_spaces_count_as_one_run(self):
        run = qr.MAX_WHITESPACE_RUN
        self.assertTrue(qr.has_long_whitespace_run("가" + "\n" * (run + 1) + "나"))
        self.assertTrue(qr.has_long_whitespace_run("가" + " \n\t" * ((run // 3) + 1) + "나"))
        self.assertFalse(qr.has_long_whitespace_run("가 " * 1000))
        self.assertFalse(qr.has_long_whitespace_run(("가" + " " * 100 + "\n") * 50))

    def test_a_letter_in_between_ends_the_run(self):
        run = qr.MAX_WHITESPACE_RUN
        self.assertFalse(qr.has_long_whitespace_run(" " * run + "." + " " * run))


class NumberKeyTest(unittest.TestCase):
    def test_keys(self):
        for token, key in (("1,000", "1000"), ("03", "3"), ("３.５", "3.5"), ("0", "0"), ("000", "0"), ("0.50", "0.50"), ("1,234,567", "1234567"), ("12", "12"), ("０１２", "12")):
            with self.subTest(token=token):
                self.assertEqual(qr.number_key(token), key)

    def test_a_huge_digit_run_is_not_an_error(self):
        digits = "9" * 6000
        self.assertEqual(qr.number_key(digits), digits)
        self.assertEqual(qr.number_key("0" * 6000), "0")
        self.assertEqual([key for key, _, _ in qr.numbers_in(digits)], [digits])

    def test_numbers_in_gives_original_spans(self):
        text = "가격 1,000원과 ３.５배 그리고 12"
        found = qr.numbers_in(text)
        self.assertEqual([(key, text[start:end]) for key, start, end in found], [("1000", "1,000"), ("3.5", "３.５"), ("12", "12")])

    def test_list_numbers_at_the_line_start_are_skipped_only_when_asked(self):
        text = "1. 첫째 3개\n  2) 둘째\n12. 열둘째\n123. 큰 번호\n값은 4. 그리고"
        self.assertEqual([key for key, _, _ in qr.numbers_in(text)], ["3", "123", "4"])
        self.assertEqual([key for key, _, _ in qr.numbers_in(text, skip_list_marks=False)], ["1", "3", "2", "12", "123", "4"])

    def test_number_keys_is_the_set_of_all_keys(self):
        self.assertEqual(qr.number_keys("1. 첫째 3개 1,000원 03"), frozenset({"1", "3", "1000"}))
        self.assertEqual(qr.number_keys("숫자 없음"), frozenset())


class CodeTablesTest(unittest.TestCase):
    ALL = qr.BLOCK_CODES + qr.REVIEW_CODES

    def test_every_code_has_one_level_one_label_and_one_short_name(self):
        self.assertEqual(len(self.ALL), len(set(self.ALL)))
        self.assertEqual((len(qr.BLOCK_CODES), len(qr.REVIEW_CODES)), (13, 4))
        self.assertEqual(set(qr.CODE_LEVELS), set(self.ALL))
        self.assertEqual(set(qr.CODE_LABELS), set(self.ALL))
        self.assertEqual(set(qr.CODE_SHORT), set(self.ALL))
        for code in self.ALL:
            with self.subTest(code=code):
                self.assertRegex(code, r"^[A-Z_]+$")
                self.assertEqual(qr.CODE_LEVELS[code], qr.VERDICT_BLOCK if code in qr.BLOCK_CODES else qr.VERDICT_REVIEW)
                self.assertRegex(qr.CODE_LABELS[code], "[가-힣]")
                self.assertRegex(qr.CODE_SHORT[code], "[가-힣]")

    def test_the_existing_check_vocabularies_are_all_named(self):
        self.assertEqual(set(qr.SHAPE_LABELS), set(garbage.KINDS))
        self.assertEqual(set(qr.FACT_SHORT), set(claims.REVIEWS))
        for kind, label in qr.SHAPE_LABELS.items():
            with self.subTest(kind=kind):
                self.assertRegex(label, "[가-힣]")

    def test_verdict_names_are_the_ones_the_screens_show(self):
        self.assertEqual(qr.VERDICTS, (qr.VERDICT_PASS, qr.VERDICT_BLOCK, qr.VERDICT_REVIEW))
        self.assertEqual([qr.VERDICT_LABELS[name] for name in qr.VERDICTS], ["통과", "막힘", "확인 권장"])

    def test_edges_and_limits(self):
        self.assertEqual({qr.EDGE_HEAD, qr.EDGE_TAIL, qr.EDGE_BODY}, {"head", "tail", "body"})
        self.assertEqual(qr.MAX_FINDINGS, 100)


class PromisedValuesTest(unittest.TestCase):
    """이 글자들은 AI-1b 가 저장·화면 연결에 쓰는 약속이다 — 바꾸면 소비자(AI-1b·AI-1c)를 같이 고친다.
    다른 시험은 상수 **이름**(`qr.CODE_AI_LEAK` 꼴)만 쓰므로 글자 값이 바뀌어도 초록이다 — 여기서 글자 그대로 못박는다."""
    CODES = (
        ("CODE_NOT_TEXT", "NOT_TEXT"), ("CODE_EMPTY", "EMPTY"), ("CODE_TOO_LONG", "TOO_LONG"), ("CODE_WHITESPACE", "WHITESPACE_RUN"), ("CODE_SECRET", "SECRET_SHAPE"), ("CODE_LOCAL_PATH", "LOCAL_PATH"),
        ("CODE_PERSONAL_NUMBER", "PERSONAL_NUMBER"), ("CODE_AI_LEAK", "AI_LEAK"), ("CODE_TITLE_BAN", "TITLE_BAN"), ("CODE_FORBIDDEN", "FORBIDDEN_PHRASE"), ("CODE_EXPERIENCE", "EXPERIENCE_CLAIM"),
        ("CODE_BROKEN_SHAPE", "BROKEN_SHAPE"), ("CODE_UNGROUNDED_NUMBER", "UNGROUNDED_NUMBER"), ("CODE_FACT_CHECK", "FACT_CHECK"), ("CODE_REPEAT", "REPEAT"), ("CODE_STRUCTURE", "STRUCTURE"),
        ("CODE_TITLE_LENGTH", "TITLE_LENGTH"),
    )
    BLOCK = ("NOT_TEXT", "EMPTY", "TOO_LONG", "WHITESPACE_RUN", "SECRET_SHAPE", "LOCAL_PATH", "PERSONAL_NUMBER", "AI_LEAK", "TITLE_BAN", "FORBIDDEN_PHRASE", "EXPERIENCE_CLAIM", "BROKEN_SHAPE", "UNGROUNDED_NUMBER")
    REVIEW = ("FACT_CHECK", "REPEAT", "STRUCTURE", "TITLE_LENGTH")

    def test_each_reason_code_constant_is_this_exact_string(self):
        for name, value in self.CODES:
            with self.subTest(name=name):
                self.assertEqual(getattr(qr, name), value)

    def test_the_seventeen_codes_sorted_are_exactly_these_strings(self):
        self.assertEqual(sorted(qr.BLOCK_CODES + qr.REVIEW_CODES), sorted(self.BLOCK + self.REVIEW))
        self.assertEqual((qr.BLOCK_CODES, qr.REVIEW_CODES), (self.BLOCK, self.REVIEW))
        self.assertEqual(len(self.CODES), 17)

    def test_no_other_reason_code_constant_exists(self):
        names = {name for name in dir(qr) if name.startswith("CODE_") and isinstance(getattr(qr, name), str)}
        self.assertEqual(names, {name for name, _ in self.CODES})

    def test_verdict_kind_structure_table_and_edge_names(self):
        self.assertEqual((qr.VERDICT_PASS, qr.VERDICT_BLOCK, qr.VERDICT_REVIEW), ("pass", "block", "review"))
        self.assertEqual((qr.KIND_BODY, qr.KIND_TITLE), ("body", "title"))
        self.assertEqual((qr.STRUCT_HEADINGS_FEW, qr.STRUCT_HEADINGS_MANY, qr.STRUCT_LIST_MISSING, qr.STRUCT_PARAGRAPH_LONG), ("headings_few", "headings_many", "list_missing", "paragraph_long"))
        self.assertEqual((qr.TABLE_LEAK, qr.TABLE_TITLE, qr.TABLE_FORBIDDEN), ("leak", "title", "forbidden"))
        self.assertEqual((qr.EDGE_HEAD, qr.EDGE_TAIL, qr.EDGE_BODY), ("head", "tail", "body"))

    def test_the_record_fields_are_these_names_in_this_order(self):
        self.assertEqual([item.name for item in dataclasses.fields(qr.ReplyFinding)], ["code", "level", "detail", "label", "short", "start", "end", "line", "edge"])
        self.assertEqual([item.name for item in dataclasses.fields(qr.ReplyVerdict)], ["verdict", "findings", "chars", "limit", "truncated"])
        self.assertEqual(qr.RuleHit._fields, ("table", "rule", "line", "start", "end"))
        self.assertEqual(qr.StructureProblem._fields, ("kind", "index", "actual", "limit"))

    def test_the_result_and_phrase_limits_are_these_numbers(self):
        self.assertEqual((qr.MAX_FINDINGS, qr.MAX_HITS, qr.MAX_FORBIDDEN_PHRASES, qr.MAX_FORBIDDEN_PHRASE_CHARS), (100, 500, 200, 60))


class FindingTest(unittest.TestCase):
    def test_make_finding_takes_the_level_from_the_code(self):
        for code in qr.BLOCK_CODES + qr.REVIEW_CODES:
            with self.subTest(code=code):
                finding = qr.make_finding(code, "세부", "이름", 3, 7, 2)
                self.assertEqual(finding.level, qr.CODE_LEVELS[code])
                self.assertEqual(finding.short, qr.CODE_SHORT[code])
        self.assertEqual(qr.make_finding(qr.CODE_FACT_CHECK, "price", "이름", 0, 1, 1, short="가격").short, "가격")
        self.assertEqual(qr.make_finding(qr.CODE_AI_LEAK, "leak-01", "이름", 0, 1, 1, edge=qr.EDGE_HEAD).edge, "head")

    def test_a_finding_refuses_wrong_values(self):
        good = dict(code=qr.CODE_AI_LEAK, level=qr.VERDICT_BLOCK, detail="d", label="l", short="s", start=0, end=1, line=1)
        qr.ReplyFinding(**good)
        for name, value in (("code", "NO_SUCH_CODE"), ("level", qr.VERDICT_REVIEW), ("level", "other"), ("start", -1), ("end", -1), ("start", 5), ("line", 0), ("line", -1), ("start", 1.0), ("line", "1"), ("edge", "middle")):
            with self.subTest(**{name: value}):
                with self.assertRaises(ValueError):
                    qr.ReplyFinding(**dict(good, **{name: value}))

    def test_a_finding_is_frozen_and_hashable(self):
        finding = qr.make_finding(qr.CODE_EMPTY, "", "이름", 0, 0, 1)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            finding.code = "OTHER"
        self.assertEqual(hash(finding), hash(qr.make_finding(qr.CODE_EMPTY, "", "이름", 0, 0, 1)))


class VerdictTest(unittest.TestCase):
    def finding(self, code, start, end=None, detail=""):
        return qr.make_finding(code, detail, "이름", start, start + 1 if end is None else end, 1)

    def test_no_findings_is_a_pass(self):
        verdict = qr.make_verdict([], 12, 1000)
        self.assertEqual((verdict.verdict, verdict.label, verdict.findings, verdict.chars, verdict.limit, verdict.truncated), (qr.VERDICT_PASS, "통과", (), 12, 1000, False))
        self.assertEqual((verdict.passed, verdict.blocked, verdict.needs_review), (True, False, False))

    def test_only_review_findings_need_review(self):
        verdict = qr.make_verdict([self.finding(qr.CODE_FACT_CHECK, 0)], 5, 1000)
        self.assertEqual((verdict.verdict, verdict.label, verdict.passed, verdict.blocked, verdict.needs_review), (qr.VERDICT_REVIEW, "확인 권장", False, False, True))

    def test_one_block_finding_blocks_even_among_many_review_findings(self):
        findings = [self.finding(qr.CODE_FACT_CHECK, index) for index in range(5)] + [self.finding(qr.CODE_SECRET, 50)]
        verdict = qr.make_verdict(findings, 100, 1000)
        self.assertEqual((verdict.verdict, verdict.label, verdict.blocked), (qr.VERDICT_BLOCK, "막힘", True))
        self.assertEqual(verdict.findings[0].code, qr.CODE_SECRET)                    # 막힘 먼저
        self.assertEqual([item.level for item in verdict.findings], [qr.VERDICT_BLOCK] + [qr.VERDICT_REVIEW] * 5)

    def test_findings_are_in_position_order_within_a_level_and_duplicates_are_merged(self):
        late, early = self.finding(qr.CODE_AI_LEAK, 30), self.finding(qr.CODE_FORBIDDEN, 4)
        verdict = qr.make_verdict([late, early, late, early], 40, 1000)
        self.assertEqual([item.start for item in verdict.findings], [4, 30])

    def test_findings_at_the_same_place_are_ordered_by_code_then_detail(self):
        items = [self.finding(qr.CODE_LOCAL_PATH, 3, 9, "path"), self.finding(qr.CODE_AI_LEAK, 3, 9, "leak-12"), self.finding(qr.CODE_AI_LEAK, 3, 9, "leak-05"), self.finding(qr.CODE_FORBIDDEN, 3, 9, "forbidden-1")]
        expected = [("AI_LEAK", "leak-05"), ("AI_LEAK", "leak-12"), ("FORBIDDEN_PHRASE", "forbidden-1"), ("LOCAL_PATH", "path")]
        for name, order in (("그대로", items), ("거꾸로", items[::-1]), ("돌려서", items[2:] + items[:2])):
            with self.subTest(order=name):
                self.assertEqual([(item.code, item.detail) for item in qr.make_verdict(order, 20, 1000).findings], expected)

    def test_codes_and_levels_helpers(self):
        verdict = qr.make_verdict([self.finding(qr.CODE_AI_LEAK, 1), self.finding(qr.CODE_AI_LEAK, 9), self.finding(qr.CODE_REPEAT, 3)], 20, 1000)
        self.assertEqual(verdict.codes(), (qr.CODE_AI_LEAK, qr.CODE_REPEAT))
        self.assertEqual(verdict.codes(qr.VERDICT_BLOCK), (qr.CODE_AI_LEAK,))
        self.assertEqual(verdict.codes(qr.VERDICT_REVIEW), (qr.CODE_REPEAT,))
        self.assertEqual(len(verdict.of_level(qr.VERDICT_BLOCK)), 2)

    def test_too_many_findings_are_cut_after_the_verdict_is_decided(self):
        reviews = [self.finding(qr.CODE_FACT_CHECK, index) for index in range(qr.MAX_FINDINGS + 50)]
        verdict = qr.make_verdict(reviews + [self.finding(qr.CODE_EXPERIENCE, 9999)], 20000, 12000)
        self.assertEqual(verdict.verdict, qr.VERDICT_BLOCK)
        self.assertEqual(len(verdict.findings), qr.MAX_FINDINGS)
        self.assertTrue(verdict.truncated)
        self.assertEqual(verdict.findings[0].code, qr.CODE_EXPERIENCE)
        exactly = qr.make_verdict(reviews[:qr.MAX_FINDINGS], 10, 1000)
        self.assertEqual((len(exactly.findings), exactly.truncated, exactly.verdict), (qr.MAX_FINDINGS, False, qr.VERDICT_REVIEW))

    def test_to_dict_is_plain_json_without_any_text(self):
        verdict = qr.make_verdict([self.finding(qr.CODE_AI_LEAK, 2, 8, "leak-05")], 30, 1000)
        data = verdict.to_dict()
        self.assertEqual(json.loads(json.dumps(data, ensure_ascii=False)), data)
        self.assertEqual(set(data), {"verdict", "chars", "limit", "truncated", "findings"})
        self.assertEqual(set(data["findings"][0]), {"code", "level", "detail", "label", "short", "start", "end", "line", "edge"})

    def test_the_verdict_is_frozen(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            qr.make_verdict([], 0, 1000).verdict = qr.VERDICT_BLOCK


class DocumentedAdviceTest(unittest.TestCase):
    """머리말이 소비자(AI-1a)에게 하는 안내가 코드와 어긋나지 않는다 — 찾기 함수에는 가드가 없고 가드 둘은 이 모듈에 있다."""

    def test_the_module_text_says_the_finders_have_no_guard_and_names_the_two_guards(self):
        text = " ".join(qr.__doc__.split())
        for needle in ("찾기 함수에는 가드가 없다", "`reply_limit`", "`has_long_whitespace_run`", "`service/reply_gate.check_ai_reply`", "가져와 쓸 수 있다"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_the_two_guards_it_names_are_public_functions_of_this_module(self):
        for name in ("reply_limit", "has_long_whitespace_run"):
            with self.subTest(name=name):
                self.assertIn(name, qr.__all__)
                self.assertTrue(callable(getattr(qr, name)))

    def test_the_scan_and_the_phrase_length_cap_the_consumers_read_are_public_names_of_this_module(self):
        # 소비자(`service/reply_gate`·AI-1b)가 읽는 이 갈래의 새 공개 이름 둘 — `__all__` 에서 빠지면 모듈의 공개 면을 훑는 쪽에게 안 보인다
        for name in ("leak_scan", "MAX_FORBIDDEN_PHRASE_CHARS"):
            with self.subTest(name=name):
                self.assertIn(name, qr.__all__)
                self.assertTrue(hasattr(qr, name))
        self.assertTrue(callable(qr.leak_scan))
        self.assertIsInstance(qr.MAX_FORBIDDEN_PHRASE_CHARS, int)

    def test_the_finders_do_not_call_the_guards_themselves(self):
        # 안내는 '가드가 없다' 이다 — 찾기 함수가 어느 날 가드를 갖게 되면 이 시험과 머리말을 함께 고친다(반환 모양은 그대로여야 한다)
        spaces = "x\n" + " " * (qr.MAX_WHITESPACE_RUN + 50) + "제목: 가"
        self.assertTrue(qr.has_long_whitespace_run(spaces))
        self.assertEqual([(hit.rule, hit.line) for hit in qr.leak_hits(spaces)], [(12, 2)])
        self.assertEqual(len(qr.numbers_in("x" * (qr.REPLY_LIMIT_MAX * 2) + " 7")), 1)

    def test_the_note_on_the_line_check_says_a_lone_hash_line_counts_as_many_lines_and_that_errs_toward_rejecting(self):
        # T3 — `_spans_lines` 설명: `#` 만 있는 줄은 규칙 16 의 끝 `\s` 가 줄바꿈을 삼켜 두 줄에 걸친 맞춤이 되고, 그것을 여러 줄로 보는 쪽이 반려 쪽으로 안전하다
        text = " ".join(qr._spans_lines.__doc__.split())
        for needle in ("`#⏎오늘의 습도`", "여러 줄로 본다", "반려 쪽으로 안전하다"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        hits, spanning = qr.leak_scan("앞 줄이에요.\n#\n오늘의 습도")
        self.assertEqual(([(hit.rule, hit.line) for hit in hits], sorted(spanning)), ([(16, 2)], [(16, 2)]))   # 둘째 줄의 `#` 가 다음 줄까지 걸친다 — 여러 줄 맞춤
        hits, spanning = qr.leak_scan("# 오늘의 습도")
        self.assertEqual(([(hit.rule, hit.line) for hit in hits], spanning), ([(16, 1)], frozenset()))          # 대조 — 같은 줄 안이면 한 줄 맞춤

    def test_the_phrase_filter_the_consumers_call_is_a_public_callable_name_of_this_module(self):
        # Q3-2 — `accepted_phrases`: 소비자(`service/reply_gate`·AI-1b 의 '일부 금지 표현이 쓰이지 않았다' 안내)가 부르는 이름이라 `__all__` 에서 빠지면 공개 면을 훑는 쪽에게 안 보인다
        self.assertIn("accepted_phrases", qr.__all__)
        self.assertTrue(callable(qr.accepted_phrases))


class PlainSourceTest(unittest.TestCase):
    def test_the_module_has_no_io_or_clock_or_random_imports(self):
        source = (ROOT / "src" / "chanceblog_desktop" / "content" / "quality_rules.py").read_text(encoding="utf-8")
        imported = set(re.findall(r"^(?:from|import)\s+([\w.]+)", source, flags=re.MULTILINE))
        self.assertLessEqual(imported, {"__future__", "bisect", "dataclasses", "re", "unicodedata", "typing", ".profiles"})

    def test_the_module_writes_and_opens_nothing(self):
        source = (ROOT / "src" / "chanceblog_desktop" / "content" / "quality_rules.py").read_text(encoding="utf-8")
        for needle in ("open(", ".write", "subprocess", "socket", "urllib", "os.environ", "time.", "random"):
            with self.subTest(needle=needle):
                self.assertNotIn(needle, source)


if __name__ == "__main__":
    unittest.main()
