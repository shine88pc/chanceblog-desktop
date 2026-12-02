"""AI-4 관문 강화 — 글 품질 규칙 표(`content/quality_rules.py`)의 시험: 표 대조·표 줄마다·걸린 곳·사용자 금지 표현 합침.

지키는 것:
  1) 표 대조 — 앱의 AI 흘림 16줄·제목 금칙 14줄이 앱 안에 박제한 클라우드 값(`tests/fixtures/cloud_naver_tables.json`, 클라우드 커밋 066e1598)과 정규식 글자 그대로 같다. 클라우드 사본이 없어도 CI 에서 깨지지 않는다
     (환경 변수 CHANCEBLOG_CLOUD_PROFILE 에 클라우드 프로필 파일 경로를 주면 진짜 사본과도 견주고, 없으면 그 시험만 건너뛴다).
  2) 표 줄마다 — 줄마다 '걸려야 하는 입력'에서는 그 줄이 걸리고 '이웃한(거의 같지만 걸리면 안 되는) 입력'에서는 걸리지 않는다. 시험이 없는 줄이 하나라도 있으면 빨갛다(줄 안의 갈래마다 따로).
     평범한 글 몇십 문장은 어느 줄에도 걸리지 않는다(오탐 0).
  3) 걸린 곳 — 원문 줄 번호와 구간, 한 줄에 한 번, 앞 빈 줄을 삼킨 맞춤도 내용이 있는 줄로, 정규화(NFKC·보이지 않는 글자)로 가려진 것도 잡되 위치는 원문 기준.
  4) 사용자 금지 표현과 제목 표를 합쳐 건다 — 합침·대소문자·정규식 글자는 낱말 취급·중복·줄바꿈이 든 것 버림·본문에는 제목 표를 걸지 않음.
"""
import json
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_rules_cases import CLEAN_BODY, CLEAN_TITLES, LEAK_CASES, TITLE_CASES  # noqa: E402

from chanceblog_desktop.content import quality_rules as qr  # noqa: E402

FROZEN = json.loads((ROOT / "tests" / "fixtures" / "cloud_naver_tables.json").read_text(encoding="utf-8"))


def numbers(hits):
    return {hit.rule for hit in hits}


def top_level_alternatives(pattern):
    """정규식을 괄호·대괄호 밖의 `|` 로 나눈 갈래들 — 표 줄 하나 안의 갈래마다 시험이 있는지 보려고."""
    parts, current, depth, in_class, escaped = [], [], 0, False, False
    for char in pattern:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\":
            current.append(char)
            escaped = True
        elif in_class:
            current.append(char)
            in_class = char != "]"
        elif char == "[":
            current.append(char)
            in_class = True
        elif char == "|" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            depth += {"(": 1, ")": -1}.get(char, 0)
            current.append(char)
    parts.append("".join(current))
    return parts


class TableComparisonTest(unittest.TestCase):
    """앱 표 ↔ 박제한 클라우드 값 — 클라우드 사본 없이도 도는 시험."""

    def test_leak_table_equals_the_frozen_cloud_values_character_for_character(self):
        frozen = FROZEN["leak_patterns"]
        self.assertEqual(len(qr.AI_LEAK_RULES), len(frozen))
        for rule, pattern in zip(qr.AI_LEAK_RULES, frozen):
            with self.subTest(number=rule.number):
                self.assertEqual(rule.pattern, pattern)
        self.assertEqual(qr.AI_LEAK_PATTERNS, tuple(frozen))

    def test_title_table_equals_the_frozen_cloud_values_character_for_character(self):
        frozen = FROZEN["title_banned_patterns"]
        self.assertEqual(len(qr.TITLE_BAN_RULES), len(frozen))
        for rule, pattern in zip(qr.TITLE_BAN_RULES, frozen):
            with self.subTest(number=rule.number):
                self.assertEqual(rule.pattern, pattern)
        self.assertEqual(qr.TITLE_BAN_PATTERNS, tuple(frozen))

    def test_table_sizes_are_the_cloud_sizes(self):
        self.assertEqual((len(qr.AI_LEAK_RULES), len(qr.TITLE_BAN_RULES)), (16, 14))

    def test_source_is_recorded_with_file_and_commit(self):
        source = FROZEN["_source"]
        self.assertEqual(qr.CLOUD_SOURCE_FILE, source["file"])
        self.assertEqual(qr.CLOUD_SOURCE_FILE, "pipeline/profiles/naver_life_tips_ko.json")
        self.assertRegex(source["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(len(qr.CLOUD_SOURCE_COMMIT), 8)
        self.assertTrue(source["commit"].startswith(qr.CLOUD_SOURCE_COMMIT))

    def test_frozen_copy_has_the_expected_shape(self):
        self.assertEqual(set(FROZEN), {"_source", "leak_patterns", "title_banned_patterns", "structure", "length", "title"})
        for name in ("leak_patterns", "title_banned_patterns"):
            with self.subTest(table=name):
                patterns = FROZEN[name]
                self.assertTrue(all(isinstance(item, str) and item for item in patterns))
                self.assertEqual(len(set(patterns)), len(patterns), "같은 정규식이 두 번 들어 있다")
                for pattern in patterns:
                    re.compile(pattern, re.IGNORECASE)

    def test_numbers_are_one_based_and_consecutive_and_labels_are_plain_korean(self):
        for name, rules in (("leak", qr.AI_LEAK_RULES), ("title", qr.TITLE_BAN_RULES)):
            with self.subTest(table=name):
                self.assertEqual([rule.number for rule in rules], list(range(1, len(rules) + 1)))
                labels = [rule.label for rule in rules]
                self.assertEqual(len(set(labels)), len(labels), "줄마다 이름이 달라야 한다")
                for label in labels:
                    self.assertRegex(label, "[가-힣]")

    @unittest.skipUnless(os.environ.get("CHANCEBLOG_CLOUD_PROFILE"), "클라우드 프로필 사본 경로(CHANCEBLOG_CLOUD_PROFILE)가 없다 — 박제한 값과만 견준다")
    def test_tables_and_frozen_copy_equal_the_real_cloud_profile(self):
        cloud = json.loads(Path(os.environ["CHANCEBLOG_CLOUD_PROFILE"]).read_text(encoding="utf-8"))
        self.assertEqual(qr.AI_LEAK_PATTERNS, tuple(cloud["leak_patterns"]))
        self.assertEqual(qr.TITLE_BAN_PATTERNS, tuple(cloud["title_banned_patterns"]))
        for name in ("structure", "length", "title"):
            with self.subTest(section=name):
                self.assertEqual(FROZEN[name], cloud[name])


class EveryRowTest(unittest.TestCase):
    """표 줄마다 — 걸려야 하는 입력은 걸리고 이웃 입력은 걸리지 않는다."""

    def test_every_leak_row_fires_on_its_input_and_not_on_the_neighbour(self):
        for number, hit, neighbour in LEAK_CASES:
            with self.subTest(rule=number, text=hit):
                self.assertIn(number, numbers(qr.leak_hits(hit)))
                self.assertNotIn(number, numbers(qr.leak_hits(neighbour)))

    def test_every_title_row_fires_on_its_input_and_not_on_the_neighbour(self):
        for number, hit, neighbour in TITLE_CASES:
            with self.subTest(rule=number, text=hit):
                self.assertIn(number, numbers(qr.title_ban_hits(hit)))
                self.assertNotIn(number, numbers(qr.title_ban_hits(neighbour)))

    def test_no_row_is_left_without_a_case(self):
        self.assertEqual({number for number, _, _ in LEAK_CASES}, {rule.number for rule in qr.AI_LEAK_RULES})
        self.assertEqual({number for number, _, _ in TITLE_CASES}, {rule.number for rule in qr.TITLE_BAN_RULES})

    def test_every_top_level_alternative_of_a_row_has_its_own_input(self):
        for table, rules, cases in (("leak", qr.AI_LEAK_RULES, LEAK_CASES), ("title", qr.TITLE_BAN_RULES, TITLE_CASES)):
            for rule in rules:
                texts = [qr.normalize_for_rules(hit) for number, hit, _ in cases if number == rule.number]
                for alternative in top_level_alternatives(rule.pattern):
                    with self.subTest(table=table, rule=rule.number, alternative=alternative):
                        self.assertTrue(any(re.search(alternative, text, re.IGNORECASE) for text in texts), "이 갈래를 걸어 보는 입력이 없다")

    def test_the_alternative_splitter_itself(self):
        self.assertEqual(top_level_alternatives("a|b"), ["a", "b"])
        self.assertEqual(top_level_alternatives("(?:a|b)c"), ["(?:a|b)c"])
        self.assertEqual(top_level_alternatives(r"[|]x|y\|z"), ["[|]x", r"y\|z"])
        self.assertEqual(top_level_alternatives(r"[^\]|]a|b"), [r"[^\]|]a", "b"])

    def test_ordinary_writing_never_trips_the_tables(self):
        for text in CLEAN_BODY:
            with self.subTest(body=text):
                self.assertEqual(qr.leak_hits(text), ())
        for title in CLEAN_TITLES:
            with self.subTest(title=title):
                self.assertEqual(qr.title_ban_hits(title), ())

    def test_the_title_table_is_not_applied_to_body_text(self):
        body = "충격 대박 후기 순위"
        self.assertEqual(qr.leak_hits(body), ())
        self.assertEqual(qr.forbidden_hits(body, ["없는말"]), ())
        self.assertEqual(numbers(qr.title_ban_hits(body)), {1, 4, 13, 14})

    def test_leak_rows_use_search_not_full_match_so_an_embedded_phrase_fires(self):
        self.assertIn(5, numbers(qr.leak_hits("앞 문장입니다. 죄송합니다 라고 시작해요. 뒤 문장입니다.")))
        self.assertIn(4, numbers(qr.title_ban_hits("이번 주 대박 소식")))

    def test_matching_ignores_case(self):
        self.assertIn(14, numbers(qr.leak_hits("LOREM IPSUM")))
        self.assertIn(3, numbers(qr.leak_hits("AS AN AI I SAY")))
        self.assertIn(13, numbers(qr.title_ban_hits("Best 3 Tips")))

    def test_boundaries_of_the_line_start_rules(self):
        self.assertEqual(numbers(qr.leak_hits("####### 일곱")), set())
        self.assertEqual(numbers(qr.leak_hits("#\n본문")), {16})
        self.assertEqual(numbers(qr.leak_hits("본문 # 중간")), set())
        self.assertEqual(numbers(qr.leak_hits("소제목: 가")), set())
        self.assertEqual(numbers(qr.leak_hits("제목\n: 가")), {12})              # 클라우드 정규식 그대로 — `\s*` 는 줄바꿈도 삼킨다


class NormalizationTest(unittest.TestCase):
    def test_normalize_for_rules_matches_the_cloud_gate_steps(self):
        self.assertEqual(qr.normalize_for_rules("ＡＩ ①"), "AI 1")                   # NFKC — 전각 영문·동그라미 숫자
        self.assertEqual(qr.normalize_for_rules("죄​송﻿"), "죄송")         # 보이지 않는 서식 문자(Cf) 제거
        self.assertEqual(qr.normalize_for_rules("‘a’ “b” a–b a‐b"), "'a' \"b\" a-b a-b")   # 굽은 따옴표·특수 하이픈 접기
        self.assertEqual(qr.normalize_for_rules("plain ascii"), "plain ascii")
        self.assertEqual(qr.normalize_for_rules(None), "")
        self.assertEqual(qr.normalize_for_rules(123), "")

    def test_disguised_phrases_are_still_caught_and_positions_stay_in_the_original(self):
        for text, rule in (("저는 ＡＩ 입니다", 1), ("죄​송합니다", 5), ("ＴＯＤＯ：채우기", 13), ("＊＊굵게＊＊", 15), ("ｌｏｒｅｍ ｉｐｓｕｍ", 14), ("｀｀｀", 9)):
            with self.subTest(text=text):
                whole = "앞 줄\n" + text + "\n뒤 줄"
                hits = qr.leak_hits(whole)
                self.assertEqual(numbers(hits), {rule})
                (hit,) = hits
                self.assertEqual(hit.line, 2)
                self.assertEqual(whole[hit.start:hit.end], text)

    def test_title_rows_catch_disguised_titles_too(self):
        self.assertEqual(numbers(qr.title_ban_hits("대​박 사건")), {4})
        self.assertEqual(numbers(qr.title_ban_hits("정말？！")), {11})


class HitPositionTest(unittest.TestCase):
    def test_hit_reports_the_original_line_number_and_span_without_the_newline(self):
        text = "앞 줄입니다\n죄송합니다\n끝 줄입니다"
        (hit,) = qr.leak_hits(text)
        self.assertEqual((hit.table, hit.rule, hit.line), (qr.TABLE_LEAK, 5, 2))
        self.assertEqual(text[hit.start:hit.end], "죄송합니다")

    def test_a_line_start_rule_that_swallows_blank_lines_is_located_on_the_real_line(self):
        text = "앞\n\n\n제목: x\n뒤"
        (hit,) = qr.leak_hits(text)
        self.assertEqual((hit.rule, hit.line), (12, 4))
        self.assertEqual(text[hit.start:hit.end], "제목: x")
        text = "\n\n   # 제목 줄"
        (hit,) = qr.leak_hits(text)
        self.assertEqual((hit.rule, hit.line), (16, 3))

    def test_one_hit_per_rule_and_line_but_a_second_line_is_a_second_hit(self):
        self.assertEqual(len(qr.leak_hits("죄송 죄송 죄송")), 1)
        two = qr.leak_hits("죄송\n죄송")
        self.assertEqual([(hit.rule, hit.line) for hit in two], [(5, 1), (5, 2)])

    def test_several_rules_on_one_line_are_several_hits_in_rule_order(self):
        hits = qr.leak_hits("**죄송** 합니다")
        self.assertEqual([(hit.line, hit.rule) for hit in hits], [(1, 5), (1, 15)])

    def test_hits_are_sorted_by_line_then_table_then_rule(self):
        hits = qr.title_ban_hits("후기\n대박 Zoom", forbidden=["zoom"])
        self.assertEqual([(hit.line, hit.table, hit.rule) for hit in hits], [(1, "title", 14), (2, "forbidden", 1), (2, "title", 4)])

    def test_finders_take_a_text_view_and_give_the_same_answer(self):
        text = "앞\n죄송합니다 **굵게**\n끝"
        self.assertEqual(qr.leak_hits(qr.TextView(text)), qr.leak_hits(text))
        self.assertEqual(qr.title_ban_hits(qr.TextView("대박\n후기")), qr.title_ban_hits("대박\n후기"))
        self.assertEqual(qr.forbidden_hits(qr.TextView("가나\n다"), ["다"]), qr.forbidden_hits("가나\n다", ["다"]))

    def test_not_a_text_is_a_type_error_for_the_finders(self):
        for finder in (qr.leak_hits, qr.title_ban_hits):
            with self.subTest(finder=finder.__name__):
                with self.assertRaises(TypeError):
                    finder(None)

    def test_hit_count_is_capped(self):
        self.assertEqual(len(qr.leak_hits("죄송\n" * 600)), qr.MAX_HITS)
        self.assertEqual(len(qr.title_ban_hits("대박\n" * 600)), qr.MAX_HITS)
        self.assertEqual(len(qr.forbidden_hits("가\n" * 600, ["가"])), qr.MAX_HITS)

    def test_empty_and_blank_texts_have_no_hits(self):
        for text in ("", "\n\n", "   ", "​"):
            with self.subTest(text=repr(text)):
                self.assertEqual((qr.leak_hits(text), qr.title_ban_hits(text), qr.forbidden_hits(text, ["가"])), ((), (), ()))


class TextViewTest(unittest.TestCase):
    def test_lines_spans_and_visible_lines(self):
        view = qr.TextView("​\n본문 첫째\n\n본문 둘째\n​")
        self.assertEqual(len(view.lines), 5)
        self.assertEqual(view.norm_lines[0], "")
        self.assertEqual(view.content_lines(), (1, 3))
        self.assertEqual(view.span_of_line(1), (2, 7))
        self.assertEqual(view.line_of(0), 0)
        self.assertEqual(view.line_of(3), 1)
        self.assertEqual(view.line_of(10 ** 6), 4)
        self.assertEqual(view.norm_line_of(0), 0)

    def test_text_with_nothing_visible_has_no_content_lines(self):
        self.assertEqual(qr.TextView(" \n​\n").content_lines(), (-1, -1))

    def test_not_a_text_is_refused(self):
        with self.assertRaises(TypeError):
            qr.TextView(["가"])


class ForbiddenPhraseMergeTest(unittest.TestCase):
    """사용자가 프로필에 적은 금지 표현(`forbidden_phrases`)이 제목 금칙 표와 합쳐져 걸린다."""

    def test_accepted_phrases_are_cleaned(self):
        self.assertEqual(qr.accepted_phrases(["  Zoom ", "zoom", "", "   ", "줄\n바꿈", None, 5, "ＡＢＣ", "​숨김"]), ("Zoom", "ABC", "숨김"))

    def test_a_single_string_is_one_phrase_not_a_list_of_letters(self):
        self.assertEqual(qr.accepted_phrases("zoom"), ("zoom",))
        self.assertEqual(numbers(qr.forbidden_hits("zoom 으로 해요", "zoom")), {1})
        self.assertEqual(qr.forbidden_hits("z 하나", "zoom"), ())

    def test_nothing_given_is_nothing_accepted(self):
        for value in (None, (), [], "", "   "):
            with self.subTest(value=value):
                self.assertEqual(qr.accepted_phrases(value), ())
                self.assertEqual(qr.forbidden_hits("아무 글", value), ())

    def test_the_number_of_phrases_is_capped(self):
        many = [f"표현{index}" for index in range(qr.MAX_FORBIDDEN_PHRASES + 50)]
        kept = qr.accepted_phrases(many)
        self.assertEqual(len(kept), qr.MAX_FORBIDDEN_PHRASES)
        self.assertEqual(kept[0], "표현0")

    def test_matching_is_case_insensitive_and_regex_characters_are_plain_letters(self):
        self.assertEqual(numbers(qr.forbidden_hits("ZOOM 으로 해요", ["zoom"])), {1})
        self.assertEqual(numbers(qr.forbidden_hits("a.b 와 A.B", ["a.b"])), {1})
        self.assertEqual(qr.forbidden_hits("axb 는 다른 말", ["a.b"]), ())
        for phrase in ("c++", "[x]", "(", "a|b", "^시작", "끝$", "\\d"):
            with self.subTest(phrase=phrase):
                self.assertEqual(numbers(qr.forbidden_hits("앞 " + phrase + " 뒤", [phrase])), {1})

    def test_the_rule_number_is_the_position_among_the_accepted_phrases(self):
        hits = qr.forbidden_hits("앞\n둘째 말\n끝", ["", "첫째", "둘째"])
        self.assertEqual([(hit.table, hit.rule, hit.line) for hit in hits], [("forbidden", 2, 2)])

    def test_a_phrase_is_looked_for_line_by_line_never_across_a_newline(self):
        self.assertEqual(qr.forbidden_hits("가\n나", ["가나"]), ())
        self.assertEqual(numbers(qr.forbidden_hits("가나\n나", ["가나"])), {1})

    def test_forbidden_phrases_are_matched_on_the_normalized_text(self):
        self.assertEqual(numbers(qr.forbidden_hits("ＺＯＯＭ 으로", ["zoom"])), {1})
        self.assertEqual(numbers(qr.forbidden_hits("줌​회의", ["줌회의"])), {1})

    def test_title_hits_merge_the_title_table_and_the_user_phrases(self):
        hits = qr.title_ban_hits("대박 Zoom 후기", forbidden=["zoom"])
        self.assertEqual({(hit.table, hit.rule) for hit in hits}, {("title", 4), ("title", 14), ("forbidden", 1)})
        self.assertEqual({hit.table for hit in qr.title_ban_hits("대박 Zoom 후기")}, {"title"})

    def test_a_user_phrase_alone_blocks_a_title_the_table_would_pass(self):
        self.assertEqual(qr.title_ban_hits("겨울철 습도 관리"), ())
        self.assertEqual([(hit.table, hit.rule) for hit in qr.title_ban_hits("겨울철 습도 관리", forbidden=["습도"])], [("forbidden", 1)])

    def test_user_phrases_do_not_change_which_title_rows_fire(self):
        plain = {(hit.rule, hit.line) for hit in qr.title_ban_hits("충격 후기\n대박") if hit.table == "title"}
        merged = {(hit.rule, hit.line) for hit in qr.title_ban_hits("충격 후기\n대박", forbidden=["없는말"]) if hit.table == "title"}
        self.assertEqual(plain, merged)
        self.assertEqual(plain, {(1, 1), (14, 1), (4, 2)})

    def test_title_candidates_are_judged_line_by_line(self):
        hits = qr.title_ban_hits("겨울철 습도 관리\n대박 습도 관리\n비밀번호 관리")
        self.assertEqual([(hit.line, hit.rule) for hit in hits], [(2, 4)])


if __name__ == "__main__":
    unittest.main()
