"""AI-4 관문 강화 — 글 품질 규칙 표(`content/quality_rules.py`)의 시험: 표 대조·표 줄마다·걸린 곳·사용자 금지 표현 합침.

지키는 것:
  1) 표 대조 — 앱의 AI 흘림 16줄·제목 금칙 14줄이 앱 안에 박제한 클라우드 값(`tests/fixtures/cloud_naver_tables.json`, 클라우드 커밋 066e1598)과 정규식 글자 그대로 같다. 클라우드 사본이 없어도 CI 에서 깨지지 않는다
     (환경 변수 CHANCEBLOG_CLOUD_PROFILE 에 클라우드 프로필 파일 경로를 주면 진짜 사본과도 견주고, 없으면 그 시험만 건너뛴다).
  2) 표 줄마다 — 줄마다 걸림 입력과 이웃 입력이 하나씩 있다('걸려야 하는 입력'에서는 그 줄이 걸리고 '이웃한(거의 같지만 걸리면 안 되는) 입력'에서는 걸리지 않는다). 입력이 없는 줄이 하나라도 있으면 빨갛다.
     줄 안의 맨 바깥 갈래(`|`)마다는 '그 갈래에 걸리는 입력이 그 줄 입력 가운데 하나는 있다' 만 본다(괄호 속 갈래마다 따로 입력이 있는 것은 아니다). 평범한 글 몇십 문장은 어느 줄에도 걸리지 않는다(오탐 0).
  3) 걸린 곳 — 원문 줄 번호와 구간, 한 줄에 한 번, 앞 빈 줄을 삼킨 맞춤도 내용이 있는 줄로, 정규화(NFKC·보이지 않는 글자)로 가려진 것도 잡되 위치는 원문 기준.
  4) 사용자 금지 표현과 제목 표를 합쳐 건다 — 합침·대소문자·정규식 글자는 낱말 취급·중복·줄바꿈이 든 것 버림·본문에는 제목 표를 걸지 않음·표현 하나의 길이 상한(정규화 뒤 60자 — 프로필이 받는 원문 60자와 같은 숫자지만 `…`·`㈜`·`ﬁ`·`㎏` 이 든 표현은 원문이 60자 안이어도 넘을 수 있다).
  5) 줄 이름표(`label`)의 괄호 속 보기가 자기 번호의 정규식에 걸린다(이름표가 서로 바뀌면 빨갛다) · 가져온 날이 모듈 머리말과 박제 파일에서 같다.
  6) 제목 후보는 줄마다 따로 건다 — 두 줄에 걸친 짝(`이것만⏎알면`)은 걸리지 않는다 · AI 흘림의 `leak_scan` 은 맞춤이 여러 줄에 걸친 줄을 따로 알린다(앞 빈 줄·한 줄 맞춤은 아니다).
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

from chanceblog_desktop.content import profiles, quality_rules as qr  # noqa: E402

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

    def test_the_fetched_date_is_the_same_in_the_module_text_and_the_frozen_file(self):
        in_module = re.search(r"(\d{4}-\d{2}-\d{2}) 가져옴", qr.__doc__)
        in_frozen = re.match(r"(\d{4}-\d{2}-\d{2})", FROZEN["_source"]["fetched"])
        self.assertTrue(in_module and in_frozen)
        self.assertEqual(in_module.group(1), in_frozen.group(1))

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


class LabelExamplesTest(unittest.TestCase):
    """줄 이름표(`label` — 사용자에게 보이는 쉬운 한국어)의 괄호 속 보기가 **그 번호의 정규식에 걸린다** — 이름표가 자기 줄의 것인지 건다(두 줄의 이름표가 서로 바뀌어도 초록이던 틈).
    보기는 이름표 안의 '…' 따옴표 글과, 따옴표 없이 괄호만 쓴 둘(코드 블록 표시·굵은 글씨 표시)이다. 정규화 전의 글자 그대로 건다 — 보기의 줄임표 `…` 는 '아무 글' 이라는 뜻이다."""

    # 이름표의 보기가 정규식에 그대로는 걸리지 않는 줄과 그 이유(허용 목록 — 줄이 늘면 이유를 달아 더한다)
    NOT_AN_INPUT = {("leak", 2): "'AI 로서 …' — 정규식은 '로서' 바로 뒤에 저는·제가·저의·죄송·도움 중 하나를 요구하는데 이름표의 줄임표는 '아무 말' 이라 그대로는 입력이 아니다"}

    @staticmethod
    def examples(label):
        return re.findall(r"'([^']+)'", label) + re.findall(r"\(([`*]+)\)", label)

    @staticmethod
    def as_text(table, example):
        """보기를 줄 앞뒤에 말을 붙인 입력으로 — 줄 처음·뒤 공백이 필요한 규칙(`# `·`절대 `)도 걸리게."""
        return "앞 문장이에요.\n" + example + " 본문이에요.\n끝 문장이에요." if table == "leak" else example + " 본문"

    def rows(self):
        return [("leak", rule) for rule in qr.AI_LEAK_RULES] + [("title", rule) for rule in qr.TITLE_BAN_RULES]

    def test_every_example_in_a_label_fires_its_own_row(self):
        seen = 0
        for table, rule in self.rows():
            for example in self.examples(rule.label):
                seen += 1
                with self.subTest(table=table, rule=rule.number, example=example):
                    found = re.search(rule.pattern, self.as_text(table, example), re.IGNORECASE)
                    if (table, rule.number) in self.NOT_AN_INPUT:
                        self.assertIsNone(found, "이 허용 항목은 이제 필요 없다")
                    else:
                        self.assertIsNotNone(found, f"이름표의 보기가 자기 줄 정규식에 걸리지 않는다: {rule.label}")
        self.assertEqual(seen, 32)                                                    # 이 시험이 뽑는 보기 수(AI 흘림 표·제목 금칙 표 이름표의 따옴표 글과 괄호 표시) — 보기가 줄거나 늘면 이 숫자와 허용 목록을 함께 본다

    def test_the_allowed_exceptions_are_real_label_examples(self):
        for key in self.NOT_AN_INPUT:
            table, number = key
            rule = (qr.AI_LEAK_RULES if table == "leak" else qr.TITLE_BAN_RULES)[number - 1]
            self.assertTrue(self.examples(rule.label), key)

    def test_a_label_never_shows_the_example_of_another_row_of_its_table(self):
        # 이름표의 보기가 다른 줄 이름표에도 그대로 나오면 사용자가 어느 줄인지 헷갈린다(두 줄의 보기가 겹치지 않는다)
        for name, rules in (("leak", qr.AI_LEAK_RULES), ("title", qr.TITLE_BAN_RULES)):
            owner = {}
            for rule in rules:
                for example in self.examples(rule.label):
                    with self.subTest(table=name, example=example):
                        self.assertNotIn(example, owner, f"{owner.get(example)} 번 이름표와 보기가 같다")
                    owner[example] = rule.number

    def test_labels_of_the_rows_the_verifier_swapped_name_their_own_words(self):
        self.assertIn("죄송", qr.AI_LEAK_RULES[4].label)
        self.assertIn("요청하신", qr.AI_LEAK_RULES[5].label)
        self.assertIn("대박", qr.TITLE_BAN_RULES[3].label)
        self.assertIn("후기", qr.TITLE_BAN_RULES[13].label)

    def test_the_label_of_title_rule_11_names_the_marks_it_catches(self):
        rule = qr.TITLE_BAN_RULES[10]                                                 # 11번 — 괄호 속 보기가 없는 이름표라 위 보기 시험이 못 건다: 이름표의 낱말과 정규식이 같은 것을 가리킨다
        self.assertEqual(rule.number, 11)
        for word in ("느낌표", "물음표", "겹침"):
            with self.subTest(word=word):
                self.assertIn(word, rule.label)
        for text in ("!!", "??", "?!", "!?!"):
            with self.subTest(caught=text):
                self.assertIsNotNone(re.search(rule.pattern, "제목 " + text, re.IGNORECASE))
        for text in ("!", "?", "! ?"):
            with self.subTest(single=text):
                self.assertIsNone(re.search(rule.pattern, "제목 " + text, re.IGNORECASE))


class LeakScanTest(unittest.TestCase):
    """`leak_scan` — `leak_hits` 와 같은 걸림에 더해, 정규식 맞춤이 둘 이상의 줄에 걸친 `(번호, 줄)` 을 따로 알린다(AI 흘림을 한 줄만 지워서는 조각이 남는 경우)."""
    SPANNING = (
        (1, "저는\nAI 입니다."), (2, "AI 로서\n저는 도와드릴 수 없어요."), (6, "요청하신\n글입니다."), (7, "다음은\n블로그 글 초안입니다."), (7, "다음은 블로그\n글입니다."),
        (8, "네,\n알겠습니다!"), (11, "[대상\n독자]를 위한 글이에요."), (12, "제목\n: 오늘의 습도"), (13, "todo\n:"), (16, "#\n오늘의 습도"),
    )
    ONE_LINE = ("저는 AI 입니다.", "다음은 블로그 글 초안입니다.", "[대상 독자]를 위한 글이에요.", "제목: 오늘의 습도", "# 오늘의 습도", "죄송합니다", "**굵게**", "todo: 채우기", "\n\n제목: 오늘의 습도", "\n \n  ## 오늘의 습도")

    def test_the_hits_are_exactly_what_leak_hits_gives(self):
        for _, text in self.SPANNING:
            for reply in (text, "앞 줄이에요.\n" + text + "\n끝 줄이에요."):
                with self.subTest(reply=reply):
                    self.assertEqual(qr.leak_scan(reply)[0], qr.leak_hits(reply))
        for text in self.ONE_LINE:
            self.assertEqual(qr.leak_scan(text)[0], qr.leak_hits(text))

    def test_the_hits_come_in_position_order_even_when_the_rule_order_is_a_different_one(self):
        # 걸림은 표 순서(규칙 1 → 5)로 모이지만 머리말대로 `leak_hits` 와 같은 튜플 — 줄 순서(1줄 → 3줄)로 정렬해 돌려준다
        text = "죄송합니다.\n본문이에요.\n저는 AI 입니다."
        hits, spanning = qr.leak_scan(text)
        self.assertEqual([(hit.rule, hit.line) for hit in hits], [(5, 1), (1, 3)])
        self.assertNotEqual([hit.rule for hit in hits], sorted(hit.rule for hit in hits))      # 규칙 순서와 줄 순서가 다른 입력이다(아니면 이 시험은 정렬을 못 지킨다)
        self.assertEqual(hits, qr.leak_hits(text))
        self.assertEqual(spanning, frozenset())

    def test_a_match_over_two_lines_is_spanning_on_the_line_it_starts(self):
        for rule, text in self.SPANNING:
            with self.subTest(rule=rule, text=text):
                hits, spanning = qr.leak_scan("앞 줄이에요.\n" + text)
                self.assertIn((rule, 2), spanning)
                self.assertIn((rule, 2), {(hit.rule, hit.line) for hit in hits})

    def test_one_line_matches_and_blank_lines_before_a_match_are_not_spanning(self):
        for text in self.ONE_LINE:
            with self.subTest(text=text):
                hits, spanning = qr.leak_scan(text)
                self.assertTrue(hits)
                self.assertEqual(spanning, frozenset())

    def test_a_spanning_match_hidden_behind_a_one_line_match_on_the_same_line_still_counts(self):
        hits, spanning = qr.leak_scan("저는 AI 입니다. 저는\nAI 입니다.")
        self.assertEqual([(hit.rule, hit.line) for hit in hits], [(1, 1)])
        self.assertEqual(spanning, frozenset({(1, 1)}))
        hits, spanning = qr.leak_scan("죄송합니다 저는\nAI 입니다.")
        self.assertEqual([(hit.rule, hit.line) for hit in hits], [(1, 1), (5, 1)])
        self.assertEqual(spanning, frozenset({(1, 1)}))

    def test_the_same_reply_with_windows_line_breaks_gives_the_same_pairs(self):
        for rule, text in self.SPANNING:
            with self.subTest(rule=rule):
                lf = qr.leak_scan("앞 줄이에요.\n" + text)
                crlf = qr.leak_scan(("앞 줄이에요.\n" + text).replace("\n", "\r\n"))
                self.assertEqual(crlf[1], lf[1])
                self.assertEqual([(hit.rule, hit.line) for hit in crlf[0]], [(hit.rule, hit.line) for hit in lf[0]])

    def test_a_text_view_gives_the_same_answer_and_not_a_text_is_a_type_error(self):
        text = "앞\n저는\nAI 입니다.\n끝"
        self.assertEqual(qr.leak_scan(qr.TextView(text)), qr.leak_scan(text))
        with self.assertRaises(TypeError):
            qr.leak_scan(None)

    def test_the_hit_cap_still_applies_to_the_scan(self):
        hits, spanning = qr.leak_scan("죄송\n" * 600)
        self.assertEqual((len(hits), spanning), (qr.MAX_HITS, frozenset()))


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

    def test_lines_are_split_at_the_newline_character_only(self):
        # 줄 번호·줄 구간의 약속 — `str.splitlines()` 처럼 `\x0b`·`\x0c`·`\x1c`~`\x1e`·`\x85`·U+2028·U+2029·홀로 있는 `\r` 에서 나누지 않는다. 윈도 줄바꿈의 `\r` 은 앞 줄 끝에 남는다(문서화된 동작)
        for char in ("\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", " ", " ", "\r"):
            with self.subTest(char=char.encode("unicode_escape")):
                text = "가" + char + "나\r\n다\n라"
                view = qr.TextView(text)
                self.assertEqual(view.lines, ("가" + char + "나\r", "다", "라"))
                self.assertEqual([view.line_of(text.index(mark)) for mark in ("나", "다", "라")], [0, 1, 2])
                self.assertEqual(view.span_of_line(0), (0, len("가" + char + "나\r")))
        self.assertEqual(qr.TextView("가\r\n나").lines, ("가\r", "나"))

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

    def test_a_phrase_longer_than_the_cap_is_dropped_and_the_cap_itself_is_kept(self):
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        self.assertEqual(limit, profiles.MAX_PHRASE, "프로필이 받는 표현 길이와 같은 숫자여야 프로필로 들어온 표현이 판정에서 빠지지 않는다")
        exact, over = "가" * limit, "가" * (limit + 1)
        self.assertEqual(qr.accepted_phrases([exact, over]), (exact,))
        self.assertEqual(qr.accepted_phrases([over]), ())
        self.assertEqual(qr.accepted_phrases(over), ())
        self.assertEqual([(hit.table, hit.rule) for hit in qr.forbidden_hits("앞 " + exact + " 뒤", [over, exact])], [("forbidden", 1)])      # 버려진 표현은 차례 번호도 쓰지 않는다
        self.assertEqual(qr.forbidden_hits("앞 " + over + " 뒤", [over]), ())

    def test_the_cap_counts_the_normalized_phrase_without_its_outer_spaces(self):
        self.assertEqual(qr.accepted_phrases(["…" * 20]), ("..." * 20,))                          # NFKC 로 세 글자가 되어 60자 — 받는다
        self.assertEqual(qr.accepted_phrases(["…" * 21]), ())                                      # 63자 — 버린다
        self.assertEqual(qr.accepted_phrases([" " * 10 + "가" * 60 + " " * 10]), ("가" * 60,))        # 바깥 공백은 세지 않는다

    def test_a_phrase_short_in_the_original_is_dropped_when_it_is_over_the_cap_after_normalizing(self):
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        # (이름, 표현, 원문 글자 수, 정규화 뒤 글자 수, 쓰이는가) — `…` 는 NFKC 로 세 글자, `㈜` 도 세 글자(`(주)`)라 원문이 상한 안이어도 정규화 뒤 상한을 넘을 수 있다(두 글자가 되는 `ﬁ`·`㎏` 도 같다 — `test_quality_rules_existing` 의 `PhraseCapSentenceTest` 가 그 경계를 짚는다)
        cases = (
            ("원문 58자 + `…` 하나", "a" * (limit - 3) + "…", limit - 2, limit, True),
            ("`…` 20개", "…" * (limit // 3), limit // 3, limit, True),
            ("영문 60자", "a" * limit, limit, limit, True),
            ("원문 59자 + `…` 하나", "a" * (limit - 2) + "…", limit - 1, limit + 1, False),
            ("원문 60자 + `…` 하나", "a" * (limit - 1) + "…", limit, limit + 2, False),
            ("원문 60자 + `㈜` 하나", "a" * (limit - 1) + "㈜", limit, limit + 2, False),
            ("`…` 21개", "…" * (limit // 3 + 1), limit // 3 + 1, limit + 3, False),
            ("영문 40자 + `…` 20개", "a" * (limit * 2 // 3) + "…" * (limit // 3), limit, limit * 5 // 3, False),
            ("영문 61자", "a" * (limit + 1), limit + 1, limit + 1, False),
        )
        for name, phrase, raw, grown, used in cases:
            with self.subTest(case=name):
                self.assertEqual((len(phrase), len(qr.normalize_for_rules(phrase))), (raw, grown))
                self.assertEqual(used, grown <= limit)
                self.assertEqual(qr.accepted_phrases([phrase]), (qr.normalize_for_rules(phrase),) if used else ())
                if raw <= limit and not used:                                                        # 프로필이 받는 길이(`MAX_PHRASE`) 안인데도 버려지는 경우
                    self.assertLessEqual(len(phrase), profiles.MAX_PHRASE)
                    self.assertEqual(qr.forbidden_hits("앞 " + phrase + " 뒤", [phrase]), ())
                if used:
                    self.assertEqual([(hit.table, hit.rule) for hit in qr.forbidden_hits("앞 " + phrase + " 뒤", [phrase])], [("forbidden", 1)])

    def test_dropped_long_phrases_do_not_use_up_the_count_cap_or_the_duplicate_memory(self):
        longs = ["길" * 61] * 5
        many = [f"표현{index}" for index in range(qr.MAX_FORBIDDEN_PHRASES + 3)]
        kept = qr.accepted_phrases(longs + many)
        self.assertEqual((len(kept), kept[0], kept[-1]), (qr.MAX_FORBIDDEN_PHRASES, "표현0", f"표현{qr.MAX_FORBIDDEN_PHRASES - 1}"))

    def test_a_dropped_long_phrase_is_not_put_into_the_duplicate_memory_even_when_its_casefold_equals_a_kept_one(self):
        # `a` 59개 + `ss`(61자)와 `a` 59개 + `ß`(60자)는 대소문자 접기(`casefold`)로 같은 말 — 긴 쪽을 버린 뒤에도 중복 기억에 넣으면 쓸 수 있는 짧은 쪽까지 버려진다
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        longer, shorter = "a" * (limit - 1) + "ss", "a" * (limit - 1) + "ß"
        self.assertEqual((len(qr.normalize_for_rules(longer).strip()), len(qr.normalize_for_rules(shorter).strip())), (limit + 1, limit))      # 61자(버림) · 60자(쓰임)
        self.assertEqual(qr.normalize_for_rules(longer).casefold(), qr.normalize_for_rules(shorter).casefold())                                  # 같은 말로 접힌다
        self.assertEqual(qr.accepted_phrases([longer, shorter]), (shorter,))
        self.assertEqual(qr.accepted_phrases([shorter, longer]), (shorter,))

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

    def test_a_phrase_split_over_two_title_candidates_is_never_a_hit(self):
        # 서로 다른 두 후보 줄에 걸친 짝 — 글 전체에 한 번 걸면(`\s*` 가 줄바꿈을 삼켜) 걸리지만 줄마다 따로 걸면 걸리지 않는다
        for text in ("이것만\n알면", "모르면\n손해", "1\n위", "top\n3", "아직도\n이렇게", "당신만\n모르는", "절대\n안 돼"):
            with self.subTest(text=text):
                self.assertEqual(qr.title_ban_hits(text), ())
        self.assertEqual([(hit.line, hit.rule) for hit in qr.title_ban_hits("이것만\n알면\n대박")], [(3, 4)])
        self.assertEqual([(hit.line, hit.rule) for hit in qr.title_ban_hits("이것만 알면\n모르면\n손해")], [(1, 6)])


if __name__ == "__main__":
    unittest.main()
