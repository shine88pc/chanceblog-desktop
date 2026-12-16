"""글 품질 점검표 시험 4/4 — 점검표의 모양과 약속(결정성·글 문장 없음·AI 도움 표·종류별 차이), 전/후 비교, '부족한 곳부터' 순서, 보완 방식 드롭다운, 병적 입력, 기준 숫자 복제 0, 소스 규칙. AI-1a·결정 D-1117.

이 파일은 앞의 셋(`test_content_quality_body`·`_claims`·`_context`)이 지표마다 본 것을 가로질러 묶는다:
  · 점검표는 늘 15개이고 번호 순이며 같은 입력은 같은 결과다(두 번 돌려 같음, 목록 재료의 입력 순서를 섞어도 같음).
  · 결과에는 글 문장이 한 글자도 없다 — 칸마다 정수·짧은 이름·코드뿐이고, CANARY 문장을 제목·본문·사용자 입력에 넣어도 결과·예외에 나오지 않는다.
  · `AI 도움` 표·보완 순서·도입부 표는 값 그대로 못박는다(바꾸면 이 시험이 빨개지고 결정 D-1117 을 같이 고친다).
  · 전/후 비교(`compare`)는 '이런 부분이 보완됐어요' 문장의 유일한 재료다.
  · 소스는 층 규칙(content 는 service·ui 를 가져오지 않는다)을 지키고 시계·무작위·파일·접속이 없으며, **기준 숫자가 리터럴로 복제되지 않았다**(숫자 리터럴 허용 목록).
모든 글은 지어낸 예시다.
"""
import ast
import collections
import copy
import dataclasses
import datetime
import itertools
import json
import pickle
import random
import re
import time
import unicodedata
import unittest
from pathlib import Path
from types import MappingProxyType
from unittest import mock

import quality_rules_baseline as baseline
import quality_samples as S

from chanceblog_desktop.check import claims, garbage, similarity
from chanceblog_desktop.content import draft_body
from chanceblog_desktop.content import quality as q
from chanceblog_desktop.content import quality_rules as rules
from chanceblog_desktop.content import style_stats

NAVER, PAGES, BLOGGER = q.KIND_NAVER, q.KIND_PAGES, q.KIND_BLOGGER
OK, LACKING, HINT, UNKNOWN, NA = q.STATE_OK, q.STATE_LACKING, q.STATE_HINT, q.STATE_UNKNOWN, q.STATE_NA
WARN, ADVISE, NONE = q.LEVEL_WARN, q.LEVEL_ADVISE, q.LEVEL_NONE
ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src" / "chanceblog_desktop" / "content" / "quality.py"


def synthetic(overrides=None, kind=NAVER):
    """모든 지표가 `충분` 인 점검표 하나 — `overrides`(번호 → `MetricResult`)만 바꾼다."""
    results = {metric: q.MetricResult(metric, OK) for metric in q.METRICS}
    results.update(overrides or {})
    return q.QualityReport(kind, tuple(results[metric] for metric in q.METRICS))


def lacking(metric, level=WARN, gap=1, **kwargs):
    return q.MetricResult(metric, LACKING, level, "", gap, **kwargs)


def hint(metric, gap=1):
    return q.MetricResult(metric, HINT, gap=gap)


def unknown(metric, reason=q.REASON_EMPTY):
    return q.MetricResult(metric, UNKNOWN, reason=reason)


def long_plain(headings):
    """앱 초안 모양(소제목이 한 줄뿐인 평문) — 분량 목표를 넘는 길이라 분량(1)은 걸리지 않는다(구조만 따로 보려고)."""
    return S.plain(headings, per_section=max(1, 130 // headings))


def rich_materials():
    own = (style_stats.analyze(" ".join(chr(0xAC00 + index % 40) * 14 + "요." for index in range(50)), "md"), style_stats.analyze(" ".join(chr(0xAC00 + index % 40) * 24 + "요." for index in range(50)), "md"))
    return q.Materials(must_include=("반드시 넣을 사실입니다",), user_sentences=("사용자가 적은 문장입니다",), experience_given=True, core_keywords=("작은 화분",), own_styles=own,
                       other_posts=(similarity.Comparable("다른 글", S.paragraph(5, 300)),), season_months=(11, 12, 1), today="2026-12-03", local_path_found=False)


def patched_help(changes):
    """`AI_HELP` 는 읽기 전용이라 `mock.patch.dict` 로 못 고친다(WIP7 R2) — 값을 바꾼 새 표를 `mock.patch.object(q, "AI_HELP", …)` 로 갈아 끼운다. 표를 읽는 곳은 모두 모듈 이름으로 읽으므로 같은 효과다."""
    return MappingProxyType({**q.AI_HELP, **changes})


class ShapeAndContractTest(unittest.TestCase):
    def test_the_report_always_has_fifteen_results_in_number_order_for_every_kind(self):
        for kind in (NAVER, PAGES, BLOGGER):
            for title, body in (("제목", S.markdown(3)), ("", ""), ("제목", " "), ("제목", S.solid(garbage.MAX_SCAN_CHARS + 1))):
                with self.subTest(kind=kind, size=len(body)):
                    report = q.assess(title, body, kind=kind)
                    self.assertEqual((report.kind, tuple(item.metric for item in report.results)), (kind, q.METRICS))
                    self.assertEqual(q.METRICS, tuple(range(1, 16)))
                    self.assertTrue(all(isinstance(item, q.MetricResult) for item in report.results))
                    self.assertEqual(tuple(report.result(metric).metric for metric in q.METRICS), q.METRICS)

    def test_the_default_kind_is_naver_and_keywords_only(self):
        self.assertEqual(q.assess("제목", S.markdown(3)).kind, NAVER)
        with self.assertRaises(TypeError):
            q.assess("제목", S.markdown(3), NAVER)

    def test_the_metric_names_and_keys_are_pinned(self):
        self.assertEqual(q.METRIC_KEYS, {1: "length", 2: "structure", 3: "intro", 4: "repeat", 5: "shape", 6: "ai_leak", 7: "no_invent", 8: "advice", 9: "similar", 10: "title", 11: "voice", 12: "season", 13: "user_facts",
                                         14: "privacy", 15: "ai_notice"})
        self.assertEqual((q.LENGTH, q.STRUCTURE, q.INTRO, q.REPEAT, q.SHAPE, q.AI_LEAK, q.NO_INVENT, q.ADVICE, q.SIMILAR, q.TITLE, q.VOICE, q.SEASON, q.USER_FACTS, q.PRIVACY, q.AI_NOTICE), q.METRICS)
        self.assertEqual(q.assess("제목", S.markdown(3)).result(3).key, "intro")

    def test_the_vocabularies_are_pinned(self):
        self.assertEqual(q.STATES, ("ok", "lacking", "hint", "unknown", "na"))
        self.assertEqual(q.LEVELS, ("", "warn", "advise"))
        self.assertEqual(q.AI_VALUES, ("yes", "conditional", "no", "na"))
        self.assertEqual(q.KINDS, ("naver", "pages", "blogger"))
        self.assertEqual(q.CHANGES, ("improved", "same", "worse", "new", "unknown"))
        self.assertEqual(q.MODES, ("auto", "length", "structure", "intro", "title"))
        self.assertEqual(q.MODE_REASONS, ("", "NO_SHORTFALL", "UNMEASURED", "NOT_APPLICABLE", "TOO_MUCH"))
        self.assertEqual(len(q.REASONS), 13)
        self.assertEqual(len(q.NOTES), 14)
        self.assertEqual(len(set(q.REASONS)), len(q.REASONS))
        self.assertEqual(len(set(q.NOTES)), len(q.NOTES))

    def test_arguments_of_the_wrong_kind_are_value_errors_with_a_fixed_message_that_does_not_echo_the_text(self):
        bad_calls = (lambda: q.assess(S.CANARY_TITLE, 5), lambda: q.assess(5, S.CANARY_BODY), lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, kind=S.CANARY_TITLE), lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=S.CANARY_USER),
                     lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=q.Materials(today=S.CANARY_USER)), lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=q.Materials(season_months=S.CANARY_USER)),
                     lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=q.Materials(own_styles=(S.CANARY_USER,))), lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=q.Materials(other_posts=(S.CANARY_USER,))),
                     lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=q.Materials(must_include=(S.CANARY_USER, 5))), lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=q.Materials(core_keywords=(5,))),
                     lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=q.Materials(local_path_found=S.CANARY_USER)), lambda: q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=q.Materials(length_min=S.CANARY_USER)))
        for index, call in enumerate(bad_calls):
            with self.subTest(index=index):
                with self.assertRaises(ValueError) as caught:
                    call()
                self.assertNotIn("카나리아", str(caught.exception))
                self.assertNotIn("카나리아", repr(caught.exception.args))

    def test_no_exception_comes_from_the_content_of_the_text(self):
        odd = ("", " ", "\x00", "\ud800", "‮" * 50, "\U0001f600" * 500, "�" * 500, "{" * 500, "[" * 500, "`" * 500, "#" * 500, "- " * 500, "> " * 500, "\r\n\r\n" * 200, "\t" * 500, "가" + "́" * 500)
        for kind in (NAVER, PAGES, BLOGGER):
            for text in odd:
                with self.subTest(kind=kind, text=repr(text[:6])):
                    q.assess(text, text, kind=kind, materials=rich_materials())

    def test_a_malformed_materials_object_is_a_value_error(self):
        for bad in (object(), {"must_include": ()}, 5):
            with self.assertRaises(ValueError):
                q.assess("제목", "글", materials=bad)

    FIXED_OTHER_POSTS = "other_posts 의 항목은 Comparable 이어야 한다"

    def test_a_malformed_other_post_is_a_value_error_with_the_fixed_message_and_never_a_raw_type_error(self):
        """모양이 틀린 다른 글(WIP7 R4) — `Comparable` 은 칸 모양을 검사하지 않아 날짜가 None·날짜 객체·정수이거나 본문이 None·정수인 글이 섞이면 정렬에서 원시 TypeError 가 샌다. 칸마다 모양을 보고 같은 고정 문구 ValueError 로 거절하고 값은 되풀이하지 않는다."""
        good = similarity.Comparable("다른 글", S.paragraph(2), date="2026-10-01")
        wrong = (dict(date=None), dict(date=datetime.date(2026, 10, 1)), dict(date=20261001), dict(title=None), dict(title=5, date=S.CANARY_TITLE), dict(body=None), dict(body=5), dict(body=S.CANARY_BODY.encode()),
                 dict(intro=None), dict(intro=5), dict(tags=None), dict(tags=S.CANARY_USER), dict(tags=(5,)), dict(tags=(S.CANARY_USER, None)), dict(tags={S.CANARY_USER}), dict(images=None), dict(images=S.CANARY_USER),
                 dict(images=(5,)), dict(images=[S.CANARY_USER, 5]), dict(images=(("가",),)))
        for changes in wrong:
            with self.subTest(changes=repr(changes)[:48]):
                other = dataclasses.replace(good, **changes)
                for others in ((other,), (good, other), (other, good)):
                    with self.assertRaises(ValueError) as caught:
                        q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=others))
                    self.assertEqual(str(caught.exception), self.FIXED_OTHER_POSTS)
                    self.assertNotIn("카나리아", str(caught.exception))
                    self.assertNotIn("카나리아", repr(caught.exception.args))
                    self.assertIsNone(caught.exception.__context__)

    def test_the_valid_shapes_of_other_posts_still_pass_and_a_list_is_read_like_a_tuple(self):
        posts = (similarity.Comparable("다른 글", S.paragraph(2), tags=("가", "나"), images=("a.png",), date="2026-10-01", intro="소개"),
                 similarity.Comparable("다른 글 둘", S.paragraph(2, 9), tags=["가", "나"], images=["a.png"], date="", intro=""),
                 similarity.Comparable("다른 글 셋", S.paragraph(2, 19)))
        base = q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=posts))
        self.assertEqual(base.result(q.SIMILAR).measure("compared"), 3)
        as_tuples = tuple(dataclasses.replace(post, tags=tuple(post.tags), images=tuple(post.images)) for post in posts)
        self.assertEqual(q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=as_tuples)), base)
        for others in (tuple(reversed(posts)), posts[:1], posts[1:]):
            report = q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=others))
            self.assertEqual(report.result(q.SIMILAR).measure("compared"), len(others))
        self.assertEqual(q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=posts[0])).result(q.SIMILAR).measure("compared"), 1)          # 하나만 주면 하나짜리 목록

    def test_a_profile_or_include_hints_of_the_wrong_kind_is_a_value_error_with_a_fixed_message(self):
        """WIP7 R-9 — `assess(profile=3)`·`shortfall_order(include_hints='네')` 가 조용히 받아지던 곳. 프로필은 `None` 이거나 기준 칸 이름의 속성을 가진 객체(`NaverProfile`·가짜 프로필 모두)이고 `include_hints` 는 참/거짓이다."""
        from chanceblog_desktop.content.profiles import NaverProfile
        for bad in (3, 3.5, "프로필", S.CANARY_USER, (1, 2), [S.CANARY_USER], {"min_chars": 100}, True, object(), b"x"):
            with self.subTest(profile=repr(bad)[:20]):
                with self.assertRaises(ValueError) as caught:
                    q.assess("제목", S.markdown(3), profile=bad)
                self.assertEqual(str(caught.exception), "profile 은 프로필 객체나 None 이어야 한다")
                self.assertNotIn("카나리아", str(caught.exception))
        for good in (None, S.profile(), NaverProfile("naver_a", "시험 블로그", "https://blog.naver.com/testblog")):
            self.assertEqual(len(q.assess("제목", S.markdown(3), profile=good).results), 15)
        report = synthetic({2: lacking(2), 3: hint(3)})
        for bad in ("네", 1, 0, None, "", (), S.CANARY_USER):
            with self.subTest(include_hints=repr(bad)[:20]):
                with self.assertRaises(ValueError) as caught:
                    q.shortfall_order(report, include_hints=bad)
                self.assertEqual(str(caught.exception), "include_hints 는 참/거짓이어야 한다")
                self.assertNotIn("카나리아", str(caught.exception))
        self.assertEqual((q.shortfall_order(report, include_hints=False), q.shortfall_order(report, include_hints=True)), ((2,), (2, 3)))

    def test_the_today_text_must_be_exactly_year_month_day_so_both_pythons_agree(self):
        """WIP7 R-1 — `date.fromisoformat` 은 3.11 부터 `20261203`·`2026-W49-4` 같은 모양도 받고 3.10 은 ValueError 다. 모양을 `YYYY-MM-DD` 하나로 먼저 걸러 두 파이썬이 같은 결과를 낸다."""
        for bad in ("20261203", "2026-1-3", "2026-12-3", "2026-12-03T00:00", "2026-W49-4", " 2026-12-03", "2026-12-03 ", "2026-12-03\n", "２０２６-１２-０３", "2026/12/03", "2026-13-01", "2026-02-30", ""):
            with self.subTest(today=bad):
                with self.assertRaises(ValueError) as caught:
                    q.assess("제목", S.markdown(3), materials=q.Materials(today=bad, season_months=(12,)))
                self.assertEqual(str(caught.exception), "today 는 날짜(YYYY-MM-DD)여야 한다")
        for good, month in (("2026-12-03", 12), ("2000-02-29", 2), (datetime.date(2026, 12, 3), 12)):
            with self.subTest(today=good):
                item = q.assess("제목", S.markdown(3), materials=q.Materials(today=good, season_months=(12,))).result(q.SEASON)
                self.assertEqual((item.measure("today_month"), item.state), (month, OK if month == 12 else LACKING))        # 달이 12월일 때만 시기가 맞다

    def test_the_result_validates_its_own_shape(self):
        bad = (dict(metric=0, state=OK), dict(metric=16, state=OK), dict(metric=True, state=OK), dict(metric=1, state="x"), dict(metric=1, state=LACKING), dict(metric=1, state=OK, level=WARN),
               dict(metric=1, state=LACKING, level="x"), dict(metric=1, state=UNKNOWN), dict(metric=1, state=OK, reason=q.REASON_EMPTY), dict(metric=1, state=UNKNOWN, reason="x"),
               dict(metric=1, state=OK, gap=-1), dict(metric=1, state=OK, gap=True), dict(metric=1, state=OK, gap=1.5), dict(metric=1, state=OK, notes=("x",)), dict(metric=1, state=OK, notes=(5,)),
               dict(metric=1, state=OK, signals=(5,)), dict(metric=1, state=OK, measured=("chars",)), dict(metric=1, state=OK, measured=(q.Value("chars", 1.5),)), dict(metric=1, state=OK, measured=(q.Value("chars", True),)),
               dict(metric=1, state=OK, basis=(q.Value("x", "가" * 41),)), dict(metric=1, state=OK, signals=5), dict(metric=1, state=OK, measured=5))
        for index, kwargs in enumerate(bad):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    q.MetricResult(**kwargs)
        q.MetricResult(1, OK, basis=(q.Value("x", "가" * 40), q.Value("y", 5)))
        q.MetricResult(1, UNKNOWN, reason=q.REASON_EMPTY)
        q.MetricResult(1, LACKING, ADVISE)

    def test_the_report_validates_its_own_shape(self):
        good = synthetic()
        for kwargs in (dict(kind="x", results=good.results), dict(kind=NAVER, results=good.results[:14]), dict(kind=NAVER, results=tuple(reversed(good.results))), dict(kind=NAVER, results=list(good.results)),
                       dict(kind=NAVER, results=(*good.results[:14], "x")), dict(kind=NAVER, results=5)):
            with self.assertRaises(ValueError):
                q.QualityReport(**kwargs)
        for metric in (0, 16, True, "1", None):
            with self.assertRaises(ValueError):
                good.result(metric)

    def test_the_results_are_frozen(self):
        item = q.assess("제목", S.markdown(3)).result(1)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            item.state = OK
        with self.assertRaises(dataclasses.FrozenInstanceError):
            q.assess("제목", S.markdown(3)).kind = PAGES

    def test_the_state_helpers_group_the_metrics_by_state(self):
        report = synthetic({2: lacking(2), 4: hint(4), 9: unknown(9), 12: q.MetricResult(12, NA)})
        self.assertEqual((report.with_state(LACKING), report.with_state(HINT), report.with_state(UNKNOWN), report.with_state(NA)), ((2,), (4,), (9,), (12,)))
        self.assertEqual(len(report.with_state(OK)), 11)


class AiHelpTableTest(unittest.TestCase):
    """`AI 도움` 표지는 코드의 표 하나가 정본이다(결정 D-1106 ④⑤·D-1117) — 값을 그대로 못박는다."""

    EXPECTED = {1: "conditional", 2: "yes", 3: "yes", 4: "no", 5: "no", 6: "na", 7: "no", 8: "no", 9: "conditional", 10: "yes", 11: "no", 12: "conditional", 13: "yes", 14: "no", 15: "na"}

    def test_the_table_is_exactly_the_decided_one(self):
        self.assertEqual(q.AI_HELP, self.EXPECTED)
        self.assertEqual(set(q.AI_HELP), set(q.METRICS))
        self.assertTrue(set(q.AI_HELP.values()) <= set(q.AI_VALUES))

    def test_every_result_reads_its_mark_from_the_table(self):
        report = q.assess("제목", S.markdown(3), materials=rich_materials())
        for item in report.results:
            self.assertEqual(item.ai_help, self.EXPECTED[item.metric])
        with mock.patch.object(q, "AI_HELP", patched_help({q.LENGTH: q.AI_NO})):
            self.assertEqual(report.result(q.LENGTH).ai_help, q.AI_NO)
            self.assertEqual(q.assess("제목", S.markdown(3)).result(q.LENGTH).ai_help, q.AI_NO)

    def test_the_counts_per_mark(self):
        counts = {mark: sorted(metric for metric, value in self.EXPECTED.items() if value == mark) for mark in q.AI_VALUES}
        self.assertEqual(counts, {"yes": [2, 3, 10, 13], "conditional": [1, 9, 12], "no": [4, 5, 7, 8, 11, 14], "na": [6, 15]})

    def test_the_four_repeat_and_voice_marks_follow_the_ai_quality_decision_not_the_design_table(self):
        self.assertEqual((q.AI_HELP[q.REPEAT], q.AI_HELP[q.VOICE]), (q.AI_NO, q.AI_NO))


class DeterminismTest(unittest.TestCase):
    def test_the_same_input_gives_the_same_report_twice_for_every_kind(self):
        for kind in (NAVER, PAGES, BLOGGER):
            with self.subTest(kind=kind):
                materials = rich_materials()
                first = q.assess("제목", S.markdown(4), kind=kind, materials=materials)
                self.assertEqual(q.assess("제목", S.markdown(4), kind=kind, materials=materials), first)
                self.assertEqual(q.assess("제목", S.markdown(4), kind=kind, materials=rich_materials()), first)
                self.assertEqual(repr(q.assess("제목", S.markdown(4), kind=kind, materials=materials)), repr(first))

    def test_the_order_of_the_list_materials_does_not_change_the_report(self):
        base = rich_materials()
        others = tuple(similarity.Comparable(f"다른 글 {n}", S.paragraph(4, 20 * n), date=f"2026-01-{n:02d}") for n in range(1, 8))
        reference = q.assess("제목", S.markdown(4), materials=dataclasses.replace(base, other_posts=others))
        for seed in range(6):
            shuffled = list(others)
            random.Random(seed).shuffle(shuffled)
            keywords = ["작은 화분", "보일러", "창가"]
            random.Random(seed).shuffle(keywords)
            musts = ["반드시 넣을 사실입니다", "또 하나의 사실입니다", "세 번째 사실입니다"]
            random.Random(seed).shuffle(musts)
            months = [11, 12, 1]
            random.Random(seed).shuffle(months)
            first = q.assess("제목", S.markdown(4), materials=dataclasses.replace(base, other_posts=tuple(shuffled), core_keywords=tuple(keywords), must_include=tuple(musts), season_months=tuple(months)))
            second = q.assess("제목", S.markdown(4), materials=dataclasses.replace(base, other_posts=others, core_keywords=("작은 화분", "보일러", "창가"), must_include=("반드시 넣을 사실입니다", "또 하나의 사실입니다", "세 번째 사실입니다"),
                                                                                  season_months=(11, 12, 1)))
            self.assertEqual(first, second)
        self.assertEqual(reference.kind, NAVER)

    def test_the_order_of_the_own_posts_does_not_change_the_report(self):
        base = rich_materials()
        forward = q.assess("제목", S.markdown(4), materials=base)
        backward = q.assess("제목", S.markdown(4), materials=dataclasses.replace(base, own_styles=tuple(reversed(base.own_styles))))
        self.assertEqual(forward, backward)

    def test_a_sequence_is_as_good_as_a_tuple(self):
        base = rich_materials()
        as_lists = dataclasses.replace(base, must_include=list(base.must_include), core_keywords=list(base.core_keywords), own_styles=list(base.own_styles), other_posts=list(base.other_posts), season_months=list(base.season_months))
        self.assertEqual(q.assess("제목", S.markdown(4), materials=as_lists), q.assess("제목", S.markdown(4), materials=base))

    def test_the_line_ending_style_of_the_body_does_not_change_the_report(self):
        """윈도 편집기에서 붙여 넣은 CRLF·옛 Mac 의 CR 줄 끝도 LF 글과 같게 읽는다 — 줄 끝 때문에 소제목·문단·문장이 달리 세어지지 않는다(재료를 다 줘서 열다섯 지표를 모두 본다)."""
        materials = rich_materials()
        for kind in (NAVER, PAGES, BLOGGER):
            for body in (S.markdown(5), S.plain(5), "## 준비물\n\n- 첫째\n- 둘째\n\n1. 하나\n2. 둘\n\n" + S.paragraph(8) + "\n\n" + S.CLAIM_BUY + "\n\n반드시 넣을 사실입니다"):
                expected = q.assess("제목", body, kind=kind, materials=materials)
                for ending in ("\r\n", "\r"):
                    with self.subTest(kind=kind, ending=repr(ending), body=body[:10]):
                        self.assertEqual(q.assess("제목", body.replace("\n", ending), kind=kind, materials=materials), expected)

    def test_a_generator_is_read_once_and_gives_the_same_result(self):
        base = rich_materials()
        generated = dataclasses.replace(base, must_include=(item for item in base.must_include), core_keywords=(item for item in base.core_keywords))
        self.assertEqual(q.assess("제목", S.markdown(4), materials=generated), q.assess("제목", S.markdown(4), materials=base))

    def test_the_call_does_not_change_its_inputs(self):
        materials = rich_materials()
        before = repr(materials)
        q.assess("제목", S.markdown(4), materials=materials)
        self.assertEqual(repr(materials), before)

    def test_the_result_does_not_depend_on_the_clock_or_the_randomness_of_the_process(self):
        with mock.patch("time.time", side_effect=AssertionError("시계를 읽었다")), mock.patch("random.random", side_effect=AssertionError("무작위를 썼다")):
            q.assess("제목", S.markdown(4), materials=rich_materials())

    def test_the_whole_call_chain_touches_no_clock_randomness_file_network_or_process_at_runtime(self):
        import contextlib
        import socket
        import subprocess
        materials = rich_materials()
        q.assess("제목", S.markdown(3), materials=materials)                 # 늦게 가져오는 보안 묶음을 미리 불러 둔다(가져오기는 파일을 읽는다)

        def refuse(name):
            def raiser(*args, **kwargs):
                raise AssertionError(f"{name} 을 불렀다")
            return raiser
        targets = ("time.time", "time.monotonic", "time.process_time", "time.localtime", "time.gmtime", "time.sleep", "random.random", "random.randint", "random.choice", "random.shuffle", "random.sample", "random.getrandbits",
                   "builtins.open", "io.open", "os.listdir", "os.scandir", "os.getenv", "socket.socket", "socket.create_connection", "socket.getaddrinfo", "subprocess.Popen")
        self.assertTrue(socket and subprocess)
        with contextlib.ExitStack() as stack:
            for target in targets:
                stack.enter_context(mock.patch(target, side_effect=refuse(target)))
            for kind in (NAVER, PAGES, BLOGGER):
                report = q.assess("제목", S.markdown(4), kind=kind, materials=materials)
                other = q.assess("다른 제목", S.markdown(5), kind=kind, materials=materials)
                comparison = q.compare(report, other)
                q.shortfall_order(report, include_hints=True)
                q.mode_availability(report)
                repr(comparison)


class ContentFreeTest(unittest.TestCase):
    """결과에는 글 문장이 한 글자도 없다 — 칸마다 정수·짧은 이름·코드뿐이다."""

    NAMES = re.compile(r"^[A-Za-z][A-Za-z0-9_.]*$")
    SHORT_VALUE = re.compile(r"^[0-9,]*$")

    def loaded_report(self, kind=NAVER):
        body = S.CANARY_BODY + "\n\n" + S.paragraph(3) + "\n\n" + S.CLAIM_BUY + " " + S.ADVICE_HEALTH + " " + S.fake_token() + " 정말 정말 정말 좋아요 " + S.CANARY_USER
        materials = dataclasses.replace(rich_materials(), must_include=(S.CANARY_USER,), user_sentences=(S.CANARY_USER,), core_keywords=(S.CANARY_TITLE,),
                                        other_posts=(similarity.Comparable(S.CANARY_TITLE, body),), local_path_found=True)
        return q.assess(S.CANARY_TITLE, body, kind=kind, materials=materials)

    def test_no_canary_or_text_fragment_is_in_any_result(self):
        for kind in (NAVER, PAGES, BLOGGER):
            with self.subTest(kind=kind):
                report = self.loaded_report(kind)
                text = repr(report)
                for piece in ("카나리아", "쿼츠", "정말 정말", "ghp_", "제주도", S.CLAIM_BUY[:6], "당뇨", "화분"):
                    self.assertNotIn(piece, text, piece)

    def test_every_value_is_an_integer_or_a_short_digit_string_and_every_name_is_an_identifier(self):
        for kind in (NAVER, PAGES, BLOGGER):
            report = self.loaded_report(kind)
            for item in report.results:
                for value in (*item.measured, *item.basis):
                    with self.subTest(kind=kind, metric=item.metric, name=value.name):
                        self.assertRegex(value.name, self.NAMES)
                        self.assertTrue((isinstance(value.value, int) and not isinstance(value.value, bool)) or (isinstance(value.value, str) and self.SHORT_VALUE.match(value.value) and len(value.value) <= 40), value)

    def test_every_signal_note_and_reason_is_a_known_code(self):
        known = set(re.findall(r'"([a-z_]+)"', SOURCE.read_text(encoding="utf-8"))) | set(rules.STRUCT_KINDS) | set(claims.VIOLATIONS) | set(claims.REVIEWS)
        for kind in (NAVER, PAGES, BLOGGER):
            for item in self.loaded_report(kind).results:
                for note in item.notes:
                    self.assertIn(note, q.NOTES)
                self.assertEqual(item.reason in q.REASONS, item.state == UNKNOWN)
                for signal in item.signals:
                    self.assertRegex(signal, r"^[a-z_]+(-[0-9]{2})?$")
                    self.assertTrue(signal in known or signal.startswith("leak-") or signal in set(garbage.KINDS) or signal in ("health", "finance", "legal"), signal)

    def test_the_measured_values_of_each_metric_are_the_documented_names(self):
        report = self.loaded_report()
        names = {item.metric: {value.name for value in item.measured} for item in report.results}
        self.assertEqual(names[1], {"chars"})
        self.assertEqual(names[2], {"headings", "paragraphs", "longest_paragraph", "lists"})
        self.assertEqual(names[3], {"first_chars", "keyword_in_head", "cliche_hits"})
        self.assertEqual(names[4], {"dup_word", "dup_sentence"})
        self.assertEqual(names[5], set(garbage.KINDS) - {"dup_word", "dup_sentence"})
        self.assertEqual(names[6], {"leak_hits"})
        self.assertEqual(names[7], {"violations", "reviews"})
        self.assertEqual(names[8], {"flagged_sentences", "sensitive_sentences"})
        self.assertEqual(names[9], {"overall_permille", "body_permille", "title_permille", "intro_permille", "compared", "skipped"})
        self.assertEqual(names[10], {"title_chars", "ban_hits", "forbidden_hits"})
        voiced = q.assess("제목", S.markdown(4, per_section=12), materials=rich_materials())
        self.assertEqual({value.name for value in voiced.result(11).measured}, {"items_compared", "items_outside"})
        self.assertEqual(names[12], {"today_month", "in_season"})
        self.assertEqual(names[13], {"given", "included", "missing"})
        self.assertEqual(names[14], {"secret_findings", "personal_numbers", "local_path"})
        self.assertEqual(names[15], set())

    def test_the_text_module_has_a_phrase_for_every_measured_name_or_lists_it_as_untold(self):
        from chanceblog_desktop.ui.core import quality_text as qt
        report = self.loaded_report()
        for item in report.results:
            for value in item.measured:
                if isinstance(value.value, int):
                    with self.subTest(name=value.name):
                        self.assertTrue(value.name in qt.DELTA_KINDS or value.name in qt.UNTOLD_MEASURES, value.name)

    def test_the_comparison_holds_numbers_only(self):
        comparison = q.compare(self.loaded_report(), q.assess("제목", S.markdown(3)))
        text = repr(comparison)
        self.assertNotIn("카나리아", text)
        for change in comparison.changes:
            for delta in change.deltas:
                self.assertIsInstance(delta.before, int)
                self.assertIsInstance(delta.after, int)
                self.assertRegex(delta.name, self.NAMES)

    def test_a_forbidden_phrase_of_the_profile_and_the_title_it_hits_never_come_back_in_a_result(self):
        fake = S.profile(forbidden_phrases=(S.CANARY_TITLE,))
        report = q.assess(S.CANARY_TITLE + "입니다", S.markdown(3), profile=fake)
        title = report.result(q.TITLE)
        self.assertEqual((title.measure("forbidden_hits"), "title_forbidden" in title.signals), (1, True))
        self.assertEqual(title.basis_value("profile.forbidden_phrases"), 1)
        text = repr(report)
        for piece in ("카나리아", "쿼츠"):
            self.assertNotIn(piece, text, piece)


class KindDifferenceTest(unittest.TestCase):
    """종류(네이버·Pages·Blogger)별 차이는 아래 표가 전부다 — 같은 글·같은 재료에서 지표 하나씩 어떻게 다른지."""

    def reports(self, body=None, **kwargs):
        body = body if body is not None else S.markdown(3)
        return {kind: q.assess("제목", body, kind=kind, **kwargs) for kind in (NAVER, PAGES, BLOGGER)}

    def test_pages_and_blogger_are_always_the_same_as_each_other(self):
        for body in (S.markdown(3), S.plain(3), S.paragraph(5), ""):
            for materials in (None, q.Materials(length_min=10, paragraph_max_chars=60, title_max_chars=20)):
                with self.subTest(body=len(body), materials=materials is not None):
                    reports = self.reports(body, materials=materials)
                    self.assertEqual([item for item in reports[PAGES].results], [item for item in reports[BLOGGER].results])

    def test_the_metrics_that_differ_between_naver_and_pages_without_any_criterion_given(self):
        reports = self.reports()
        differing = {metric for metric in q.METRICS if reports[NAVER].result(metric) != reports[PAGES].result(metric)}
        self.assertEqual(differing, {q.LENGTH, q.STRUCTURE, q.INTRO, q.TITLE})
        self.assertEqual((reports[PAGES].result(q.LENGTH).reason, reports[PAGES].result(q.STRUCTURE).reason), (q.REASON_NO_CRITERION, q.REASON_NO_RULE))

    def test_the_other_metrics_are_the_same_for_every_kind(self):
        reports = self.reports(S.markdown(3) + "\n\n" + S.CLAIM_BUY + " " + S.ADVICE_HEALTH + " 정말 정말 정말 좋아요.")
        for metric in (q.REPEAT, q.SHAPE, q.NO_INVENT, q.ADVICE, q.PRIVACY, q.AI_NOTICE, q.SEASON, q.USER_FACTS, q.SIMILAR):
            with self.subTest(metric=metric):
                self.assertEqual(reports[NAVER].result(metric), reports[PAGES].result(metric))

    def test_the_default_profile_note_is_naver_only(self):
        reports = self.reports()
        self.assertTrue(any(q.NOTE_DEFAULT_PROFILE in item.notes for item in reports[NAVER].results))
        self.assertFalse(any(q.NOTE_DEFAULT_PROFILE in item.notes for item in reports[PAGES].results))

    def test_a_profile_given_to_pages_is_not_read(self):
        fake = S.profile(min_chars=1, max_chars=2, max_title_chars=1, subheading_min=9, subheading_max=9)
        with_profile = q.assess("제목", S.markdown(3), kind=PAGES, profile=fake)
        without = q.assess("제목", S.markdown(3), kind=PAGES)
        self.assertEqual(with_profile.result(q.LENGTH), without.result(q.LENGTH))
        self.assertEqual(with_profile.result(q.TITLE).basis_value("title_max_chars"), without.result(q.TITLE).basis_value("title_max_chars"))


class CompareTest(unittest.TestCase):
    """전/후 비교 — '이런 부분이 보완됐어요' 문장의 유일한 재료."""

    def change(self, before, after, metric=None):
        metric = before.metric if metric is None else metric
        return q.compare(synthetic({metric: before}), synthetic({metric: after})).change(metric)

    def test_a_better_state_is_improved_whatever_the_numbers(self):
        rows = ((lacking(1, WARN), lacking(1, ADVISE)), (lacking(1, WARN), q.MetricResult(1, OK)), (lacking(1, ADVISE), q.MetricResult(1, OK)), (lacking(1, WARN), hint(1)), (hint(4), q.MetricResult(4, OK)))
        for before, after in rows:
            with self.subTest(before=(before.state, before.level), after=(after.state, after.level)):
                self.assertEqual(self.change(before, after, before.metric).kind, q.CHANGE_IMPROVED)

    def test_the_same_state_with_a_smaller_gap_is_improved_and_a_larger_gap_is_worse(self):
        self.assertEqual(self.change(lacking(1, WARN, gap=10), lacking(1, WARN, gap=3)).kind, q.CHANGE_IMPROVED)
        self.assertEqual(self.change(lacking(1, WARN, gap=3), lacking(1, WARN, gap=10)).kind, q.CHANGE_WORSE)
        self.assertEqual(self.change(lacking(1, WARN, gap=3), lacking(1, WARN, gap=3)).kind, q.CHANGE_SAME)
        self.assertEqual(self.change(hint(4, gap=2), hint(4, gap=1)).kind, q.CHANGE_IMPROVED)
        self.assertEqual(self.change(hint(4, gap=1), hint(4, gap=2)).kind, q.CHANGE_WORSE)

    def test_a_worse_state_is_worse_when_it_was_already_a_problem_and_new_when_it_was_sufficient(self):
        self.assertEqual(self.change(lacking(1, ADVISE), lacking(1, WARN)).kind, q.CHANGE_WORSE)
        self.assertEqual(self.change(hint(4), lacking(4, ADVISE)).kind, q.CHANGE_WORSE)
        self.assertEqual(self.change(q.MetricResult(1, OK), lacking(1, ADVISE)).kind, q.CHANGE_NEW)
        self.assertEqual(self.change(q.MetricResult(4, OK), hint(4)).kind, q.CHANGE_NEW)

    def test_sufficient_both_times_is_the_same(self):
        self.assertEqual(self.change(q.MetricResult(1, OK), q.MetricResult(1, OK)).kind, q.CHANGE_SAME)

    def test_a_metric_that_could_not_be_measured_on_either_side_is_not_compared(self):
        for before, after in ((unknown(1), q.MetricResult(1, OK)), (q.MetricResult(1, OK), unknown(1)), (unknown(1), unknown(1)), (unknown(1), lacking(1)), (lacking(1), unknown(1))):
            with self.subTest(before=before.state, after=after.state):
                item = self.change(before, after)
                self.assertEqual((item.kind, item.deltas), (q.CHANGE_UNKNOWN, ()))

    def test_not_applicable_on_both_sides_is_the_same_and_on_one_side_is_not_compared(self):
        self.assertEqual(self.change(q.MetricResult(12, NA), q.MetricResult(12, NA), 12).kind, q.CHANGE_SAME)
        self.assertEqual(self.change(q.MetricResult(12, NA), q.MetricResult(12, OK), 12).kind, q.CHANGE_UNKNOWN)
        self.assertEqual(self.change(unknown(12), q.MetricResult(12, NA), 12).kind, q.CHANGE_UNKNOWN)

    def test_the_numbers_that_changed_are_listed_before_to_after_in_measured_order(self):
        before = lacking(1, WARN, 5, measured=(q.Value("chars", 300), q.Value("steady", 7), q.Value("other", 1)))
        after = q.MetricResult(1, OK, measured=(q.Value("chars", 2000), q.Value("steady", 7), q.Value("other", 0)))
        item = self.change(before, after)
        self.assertEqual(item.deltas, (q.Delta("chars", 300, 2000), q.Delta("other", 1, 0)))
        self.assertEqual((item.before_state, item.after_state), (LACKING, OK))

    def test_a_number_missing_on_one_side_or_not_a_number_is_left_out(self):
        before = q.MetricResult(1, OK, measured=(q.Value("a", 1), q.Value("b", 2), q.Value("name", "1,2")))
        after = q.MetricResult(1, OK, measured=(q.Value("a", 5), q.Value("name", "3")))
        self.assertEqual(self.change(before, after).deltas, (q.Delta("a", 1, 5),))

    def test_the_comparison_has_fifteen_changes_and_can_be_asked_by_kind_and_metric(self):
        report = q.assess("제목", S.markdown(3))
        comparison = q.compare(report, report)
        self.assertEqual(tuple(item.metric for item in comparison.changes), q.METRICS)
        self.assertEqual({item.kind for item in comparison.changes} - {q.CHANGE_SAME, q.CHANGE_UNKNOWN}, set())
        self.assertEqual(comparison.of_kind(q.CHANGE_IMPROVED), ())
        self.assertEqual(comparison.change(3).metric, 3)
        for metric in (0, 16, True, "1"):
            with self.assertRaises(ValueError):
                comparison.change(metric)

    def test_the_same_report_is_the_same_everywhere_and_a_swap_turns_improved_into_not_improved(self):
        short = q.assess("제목", S.solid(300))
        long = q.assess("제목", S.solid(2500))
        forward, backward = q.compare(short, long), q.compare(long, short)
        self.assertEqual(forward.change(q.LENGTH).kind, q.CHANGE_IMPROVED)
        self.assertIn(backward.change(q.LENGTH).kind, (q.CHANGE_NEW, q.CHANGE_WORSE))
        self.assertEqual(forward.change(q.LENGTH).deltas, (q.Delta("chars", 300, 2500),))
        for item in q.compare(short, short).changes:
            self.assertIn(item.kind, (q.CHANGE_SAME, q.CHANGE_UNKNOWN))

    def test_a_real_before_and_after_pair(self):
        before = q.assess("제목", S.solid(400) + "\n\n" + S.solid(10), profile=S.profile(min_chars=100, max_chars=5000))
        after = q.assess("제목", S.markdown(2, per_section=3) , profile=S.profile(min_chars=100, max_chars=5000, paragraph_max_chars=10_000))
        comparison = q.compare(before, after)
        self.assertEqual(comparison.change(q.LENGTH).before_state, before.result(q.LENGTH).state)
        self.assertEqual(comparison.change(q.STRUCTURE).after_state, after.result(q.STRUCTURE).state)

    def test_the_arguments_must_be_reports_of_the_same_kind(self):
        report = q.assess("제목", S.markdown(3))
        for bad in ((report, 5), (5, report), (report.results, report), (None, None)):
            with self.assertRaises(ValueError):
                q.compare(*bad)
        with self.assertRaises(ValueError) as caught:
            q.compare(q.assess(S.CANARY_TITLE, S.CANARY_BODY, kind=PAGES), q.assess(S.CANARY_TITLE, S.CANARY_BODY, kind=NAVER))
        self.assertNotIn("카나리아", str(caught.exception))

    def test_it_does_not_change_its_arguments(self):
        before, after = q.assess("제목", S.solid(300)), q.assess("제목", S.solid(2500))
        snapshot = (repr(before), repr(after))
        q.compare(before, after)
        self.assertEqual((repr(before), repr(after)), snapshot)


class ShortfallOrderTest(unittest.TestCase):
    """'부족한 곳부터' 순서 — AI 도움이 예·조건부이고 `부족` 인 지표를 단계(경고 먼저)·`SHORTFALL_ORDER` 순으로. 같은 입력은 늘 같은 차례다."""

    def test_the_order_constant_is_the_decided_one_and_covers_exactly_the_helpable_metrics(self):
        self.assertEqual(q.SHORTFALL_ORDER, (13, 2, 3, 1, 9, 10, 12))
        helpable = {metric for metric, mark in q.AI_HELP.items() if mark in (q.AI_YES, q.AI_CONDITIONAL)}
        self.assertEqual(set(q.SHORTFALL_ORDER), helpable)
        self.assertEqual(len(set(q.SHORTFALL_ORDER)), len(q.SHORTFALL_ORDER))

    def test_every_shortfall_comes_in_the_constant_order_when_all_have_the_same_level(self):
        every = synthetic({metric: lacking(metric, ADVISE) for metric in q.SHORTFALL_ORDER})
        self.assertEqual(q.shortfall_order(every), q.SHORTFALL_ORDER)
        every = synthetic({metric: lacking(metric, WARN) for metric in q.SHORTFALL_ORDER})
        self.assertEqual(q.shortfall_order(every), q.SHORTFALL_ORDER)

    def test_the_warning_level_comes_before_the_advice_level_and_then_the_constant_order(self):
        report = synthetic({13: lacking(13, ADVISE), 2: lacking(2, WARN), 1: lacking(1, WARN), 12: lacking(12, ADVISE), 10: lacking(10, WARN)})
        self.assertEqual(q.shortfall_order(report), (2, 1, 10, 13, 12))

    def test_a_metric_the_ai_does_not_help_is_left_out_even_when_it_is_lacking(self):
        report = synthetic({metric: lacking(metric, WARN) for metric in q.METRICS})
        self.assertEqual(q.shortfall_order(report), q.SHORTFALL_ORDER)
        only_no = synthetic({4: lacking(4, ADVISE), 5: lacking(5), 6: lacking(6), 7: lacking(7), 8: lacking(8), 11: hint(11), 14: lacking(14)})
        self.assertEqual(q.shortfall_order(only_no), ())

    def test_nothing_lacking_gives_an_empty_order(self):
        self.assertEqual(q.shortfall_order(synthetic()), ())
        self.assertEqual(q.shortfall_order(synthetic({9: unknown(9, q.REASON_NO_OTHER_POSTS), 12: q.MetricResult(12, NA)})), ())

    def test_hints_are_left_out_unless_asked_and_follow_the_constant_order_after_the_shortfalls(self):
        report = synthetic({3: hint(3), 1: lacking(1, ADVISE), 13: hint(13), 4: hint(4)})
        self.assertEqual(q.shortfall_order(report), (1,))
        self.assertEqual(q.shortfall_order(report, include_hints=True), (1, 13, 3))

    def test_the_order_does_not_depend_on_the_order_the_results_come_in(self):
        report = synthetic({13: lacking(13, ADVISE), 2: lacking(2, WARN), 1: lacking(1, WARN), 9: lacking(9, ADVISE), 12: lacking(12, ADVISE)})
        expected = q.shortfall_order(report)
        for seed in range(8):
            shuffled = list(report.results)
            random.Random(seed).shuffle(shuffled)
            self.assertEqual(q.shortfall_order(tuple(shuffled)), expected)
            self.assertEqual(q.shortfall_order(iter(shuffled)), expected)
        self.assertEqual(q.shortfall_order(list(report.results)), expected)

    def test_the_constant_decides_the_order_so_changing_it_changes_the_result(self):
        report = synthetic({2: lacking(2), 13: lacking(13)})
        self.assertEqual(q.shortfall_order(report), (13, 2))
        with mock.patch.object(q, "SHORTFALL_ORDER", (2, 13, 3, 1, 9, 10, 12)):
            self.assertEqual(q.shortfall_order(report), (2, 13))

    def test_the_ai_help_table_decides_which_metrics_are_taken(self):
        report = synthetic({4: lacking(4), 2: lacking(2)})
        self.assertEqual(q.shortfall_order(report), (2,))
        with mock.patch.object(q, "AI_HELP", patched_help({2: q.AI_NO})):
            self.assertEqual(q.shortfall_order(report), ())

    def test_a_real_post_with_several_shortfalls(self):
        body = S.solid(300)
        materials = q.Materials(must_include=("반드시 넣을 사실입니다",))
        report = q.assess("제목", body, profile=S.profile(min_chars=1000, max_chars=5000, subheading_min=2, subheading_max=3), materials=materials)
        self.assertEqual(report.result(q.USER_FACTS).state, LACKING)
        self.assertEqual(report.result(q.LENGTH).level, WARN)
        self.assertEqual(report.result(q.STRUCTURE).state, LACKING)
        self.assertEqual(q.shortfall_order(report), (13, 2, 1))

    def test_a_malformed_report_is_a_value_error(self):
        for bad in (None, 5, "글", (), [], (synthetic().results[0], synthetic().results[0]), ("x",)):
            with self.subTest(bad=repr(bad)[:20]):
                with self.assertRaises(ValueError):
                    q.shortfall_order(bad)

    def test_the_signals_that_only_cutting_can_fix_are_a_pinned_table(self):
        self.assertEqual(q.REDUCE_ONLY_SIGNALS, {q.STRUCTURE: (rules.STRUCT_HEADINGS_MANY,), q.LENGTH: ("length_high",)})
        self.assertEqual(q.REDUCE_ONLY_SIGNALS, {2: ("headings_many",), 1: ("length_high",)})
        self.assertTrue(set(q.REDUCE_ONLY_SIGNALS) <= set(q.SHORTFALL_ORDER))

    def test_a_structure_that_is_lacking_only_because_of_too_many_headings_is_not_taken_but_still_shown_as_lacking(self):
        report = synthetic({2: lacking(2, WARN, 1, signals=("headings_many",))})
        self.assertEqual(report.result(2).state, LACKING)
        self.assertEqual(q.shortfall_order(report), ())
        for signals in (("headings_few",), ("list_missing",), ("paragraph_long",), ("headings_many", "paragraph_long"), ("headings_many", "list_missing"), ("headings_few", "paragraph_long")):
            with self.subTest(signals=signals):
                self.assertEqual(q.shortfall_order(synthetic({2: lacking(2, WARN, 1, signals=signals)})), (2,))

    def test_a_length_that_is_lacking_only_because_it_is_too_long_is_not_taken(self):
        self.assertEqual(q.shortfall_order(synthetic({1: lacking(1, WARN, 5, signals=("length_high",))})), ())
        for signals in (("length_low",), ("length_target",), ("length_low", "length_target"), ("length_high", "length_low")):
            with self.subTest(signals=signals):
                self.assertEqual(q.shortfall_order(synthetic({1: lacking(1, WARN, 5, signals=signals)})), (1,))

    def test_a_metric_with_no_signal_code_is_taken_because_the_code_cannot_say_it_is_cut_only(self):
        self.assertEqual(q.shortfall_order(synthetic({2: lacking(2), 1: lacking(1)})), (2, 1))

    def test_the_cut_only_exclusion_leaves_the_other_shortfalls_in_their_order(self):
        report = synthetic({13: lacking(13), 2: lacking(2, WARN, 1, signals=("headings_many",)), 1: lacking(1, WARN, 1, signals=("length_high",)), 10: lacking(10)})
        self.assertEqual(q.shortfall_order(report), (13, 10))

    def test_a_real_app_like_draft_with_more_headings_than_the_profile_allows_is_lacking_but_not_taken(self):
        fake = S.profile(min_chars=100, max_chars=100_000, paragraph_max_chars=10_000, subheading_min=3, subheading_max=5)
        report = q.assess("좋은 제목", long_plain(8), profile=fake)
        structure = report.result(q.STRUCTURE)
        self.assertEqual((structure.state, structure.level, structure.signals), (LACKING, WARN, ("headings_many",)))
        self.assertEqual(structure.measure("headings"), 8)
        self.assertEqual(q.shortfall_order(report), ())
        few = q.assess("좋은 제목", long_plain(1), profile=fake)
        self.assertEqual(few.result(q.STRUCTURE).signals, ("headings_few",))
        self.assertEqual(q.shortfall_order(few), (2,))

    def test_a_real_post_longer_than_the_profile_allows_is_lacking_but_not_taken(self):
        fake = S.profile(min_chars=100, max_chars=500, paragraph_max_chars=10_000, subheading_min=1, subheading_max=9)
        report = q.assess("좋은 제목", S.markdown(2, per_section=30), profile=fake)
        length = report.result(q.LENGTH)
        self.assertEqual((length.state, length.level, length.signals), (LACKING, WARN, ("length_high",)))
        self.assertNotIn(q.LENGTH, q.shortfall_order(report))

    def test_the_tie_rule_puts_the_smaller_metric_number_first_and_the_ones_outside_the_constant_last(self):
        with mock.patch.object(q, "SHORTFALL_ORDER", (13, 2)), mock.patch.object(q, "AI_HELP", patched_help({12: q.AI_YES, 9: q.AI_YES})):
            report = synthetic({metric: lacking(metric, WARN) for metric in (12, 9, 2, 13, 1)})
            self.assertEqual(q.shortfall_order(report), (13, 2, 1, 9, 12))
            shuffled = list(report.results)
            random.Random(3).shuffle(shuffled)
            self.assertEqual(q.shortfall_order(tuple(shuffled)), (13, 2, 1, 9, 12))

    def test_a_shortfall_comes_before_a_hint_even_when_the_hint_is_earlier_in_the_constant(self):
        report = synthetic({13: hint(13), 1: lacking(1, ADVISE)})
        self.assertEqual(q.shortfall_order(report, include_hints=True), (1, 13))


class ModeAvailabilityTest(unittest.TestCase):
    """보완 방식 드롭다운 — 항목마다 쓸 수 있음과 이유. 부족이 없으면 회색 + 이유(설계서 K-1 3번)."""

    def modes(self, report):
        return {item.mode: item for item in q.mode_availability(report)}

    def test_there_are_five_items_in_the_menu_order_and_the_metrics_they_point_to(self):
        items = q.mode_availability(synthetic())
        self.assertEqual(tuple(item.mode for item in items), q.MODES)
        self.assertEqual({item.mode: item.metric for item in items}, {"auto": None, "length": 1, "structure": 2, "intro": 3, "title": 10})
        self.assertEqual(q.MODE_METRIC, {"length": 1, "structure": 2, "intro": 3, "title": 10})

    def test_with_no_shortfall_every_item_is_grey_with_the_no_shortfall_reason(self):
        for item in q.mode_availability(synthetic()):
            with self.subTest(mode=item.mode):
                self.assertEqual((item.available, item.reason, item.order, item.detail), (False, q.MODE_REASON_NO_SHORTFALL, (), ""))

    def test_each_item_turns_on_only_for_its_own_metric(self):
        for mode, metric in q.MODE_METRIC.items():
            report = synthetic({metric: lacking(metric)})
            items = self.modes(report)
            with self.subTest(mode=mode):
                self.assertEqual((items[mode].available, items[mode].reason, items[mode].order), (True, "", (metric,)))
                self.assertEqual((items["auto"].available, items["auto"].order), (True, (metric,)))
                for other in q.MODE_METRIC:
                    if other != mode:
                        self.assertEqual((items[other].available, items[other].reason), (False, q.MODE_REASON_NO_SHORTFALL))

    def test_the_auto_item_carries_the_shortfall_order(self):
        report = synthetic({13: lacking(13), 2: lacking(2, ADVISE), 1: lacking(1)})
        auto = self.modes(report)["auto"]
        self.assertEqual((auto.available, auto.order), (True, q.shortfall_order(report)))

    def test_a_hint_turns_on_the_intro_item_only(self):
        items = self.modes(synthetic({3: hint(3)}))
        self.assertEqual((items["intro"].available, items["intro"].order), (True, (3,)))
        self.assertEqual((items["auto"].available, items["auto"].reason), (False, q.MODE_REASON_NO_SHORTFALL))
        self.assertEqual((items["length"].available, items["structure"].available, items["title"].available), (False, False, False))

    def test_a_metric_that_could_not_be_measured_is_grey_with_the_unmeasured_reason_and_the_cause(self):
        report = synthetic({1: unknown(1, q.REASON_NO_CRITERION), 2: unknown(2, q.REASON_NO_RULE), 3: unknown(3, q.REASON_NO_PARAGRAPH), 10: unknown(10, q.REASON_EMPTY)})
        items = self.modes(report)
        self.assertEqual([(items[mode].available, items[mode].reason, items[mode].detail) for mode in ("length", "structure", "intro", "title")],
                         [(False, q.MODE_REASON_UNMEASURED, q.REASON_NO_CRITERION), (False, q.MODE_REASON_UNMEASURED, q.REASON_NO_RULE), (False, q.MODE_REASON_UNMEASURED, q.REASON_NO_PARAGRAPH),
                          (False, q.MODE_REASON_UNMEASURED, q.REASON_EMPTY)])

    def test_the_auto_item_is_unmeasured_only_when_none_of_its_metrics_could_be_measured(self):
        nothing = synthetic({metric: unknown(metric) for metric in q.SHORTFALL_ORDER})
        auto = self.modes(nothing)["auto"]
        self.assertEqual((auto.available, auto.reason, auto.detail), (False, q.MODE_REASON_UNMEASURED, ""))
        some = synthetic({**{metric: unknown(metric) for metric in q.SHORTFALL_ORDER}, 1: q.MetricResult(1, OK)})
        self.assertEqual(self.modes(some)["auto"].reason, q.MODE_REASON_NO_SHORTFALL)
        na_only = synthetic({**{metric: unknown(metric) for metric in q.SHORTFALL_ORDER}, 12: q.MetricResult(12, NA)})
        self.assertEqual(self.modes(na_only)["auto"].reason, q.MODE_REASON_UNMEASURED)

    def test_an_ai_no_shortfall_does_not_turn_the_auto_item_on(self):
        items = self.modes(synthetic({4: lacking(4), 14: lacking(14)}))
        self.assertEqual((items["auto"].available, items["auto"].reason), (False, q.MODE_REASON_NO_SHORTFALL))

    def test_an_item_whose_metric_the_ai_does_not_help_is_grey_as_not_applicable(self):
        with mock.patch.object(q, "AI_HELP", patched_help({q.LENGTH: q.AI_NO})):
            items = self.modes(synthetic({1: lacking(1)}))
            self.assertEqual((items["length"].available, items["length"].reason), (False, q.MODE_REASON_NOT_APPLICABLE))
            self.assertEqual((items["auto"].available, items["auto"].order), (False, ()))

    def test_it_takes_the_results_in_any_order_and_the_same_answer_comes_back(self):
        report = synthetic({13: lacking(13), 2: lacking(2), 3: hint(3), 10: unknown(10)})
        expected = q.mode_availability(report)
        shuffled = list(report.results)
        random.Random(1).shuffle(shuffled)
        self.assertEqual(q.mode_availability(tuple(shuffled)), expected)

    def test_a_partial_or_malformed_report_is_a_value_error(self):
        report = synthetic()
        for bad in (None, 5, (), tuple(item for item in report.results if item.metric != 10), (report.results[0], report.results[0])):
            with self.subTest(bad=repr(bad)[:20]):
                with self.assertRaises(ValueError):
                    q.mode_availability(bad)

    def test_a_lacking_that_only_cutting_can_fix_is_grey_with_the_too_much_reason(self):
        report = synthetic({2: lacking(2, WARN, 1, signals=("headings_many",)), 1: lacking(1, WARN, 4, signals=("length_high",))})
        items = self.modes(report)
        for mode in ("length", "structure"):
            self.assertEqual((items[mode].available, items[mode].reason, items[mode].order, items[mode].detail), (False, q.MODE_REASON_TOO_MUCH, (), ""), mode)
        self.assertEqual((items["auto"].available, items["auto"].reason, items["auto"].order), (False, q.MODE_REASON_TOO_MUCH, ()))
        self.assertEqual((items["intro"].reason, items["title"].reason), (q.MODE_REASON_NO_SHORTFALL, q.MODE_REASON_NO_SHORTFALL))

    def test_a_cut_only_signal_next_to_a_fixable_one_keeps_the_item_on(self):
        items = self.modes(synthetic({2: lacking(2, WARN, 2, signals=("headings_many", "paragraph_long"))}))
        self.assertEqual((items["structure"].available, items["structure"].reason, items["structure"].order), (True, "", (2,)))
        self.assertEqual((items["auto"].available, items["auto"].order), (True, (2,)))

    def test_the_auto_item_is_on_when_something_else_is_fixable_even_if_another_metric_is_cut_only(self):
        items = self.modes(synthetic({2: lacking(2, WARN, 1, signals=("headings_many",)), 13: lacking(13)}))
        self.assertEqual((items["auto"].available, items["auto"].reason, items["auto"].order), (True, "", (13,)))
        self.assertEqual((items["structure"].available, items["structure"].reason), (False, q.MODE_REASON_TOO_MUCH))

    def test_the_too_much_reason_wins_over_unmeasured_and_no_shortfall_for_the_auto_item(self):
        report = synthetic({**{metric: unknown(metric) for metric in q.SHORTFALL_ORDER}, 2: lacking(2, WARN, 1, signals=("headings_many",))})
        self.assertEqual(self.modes(report)["auto"].reason, q.MODE_REASON_TOO_MUCH)

    def test_a_real_app_like_draft_with_too_many_headings_turns_the_structure_item_off_with_the_too_much_reason(self):
        fake = S.profile(min_chars=100, max_chars=100_000, paragraph_max_chars=10_000, subheading_min=3, subheading_max=5)
        report = q.assess("좋은 제목", long_plain(8), profile=fake)
        items = self.modes(report)
        self.assertEqual((items["structure"].available, items["structure"].reason), (False, q.MODE_REASON_TOO_MUCH))
        self.assertEqual((items["auto"].available, items["auto"].reason), (False, q.MODE_REASON_TOO_MUCH))
        self.assertEqual(report.result(q.STRUCTURE).state, LACKING)

    def test_a_real_post_through_the_whole_chain(self):
        fake = S.profile(min_chars=1000, max_chars=5000, subheading_min=2, subheading_max=3)
        report = q.assess("좋은 제목", S.solid(300), profile=fake)
        items = self.modes(report)
        self.assertTrue(items["length"].available)
        self.assertTrue(items["structure"].available)
        self.assertEqual((items["title"].available, items["title"].reason), (False, q.MODE_REASON_NO_SHORTFALL))
        self.assertTrue(items["auto"].available)
        self.assertEqual(items["auto"].order, q.shortfall_order(report))


class PathologicalInputTest(unittest.TestCase):
    """아주 긴 글·병적 입력 — 한계 안에서 시간이 글 길이에 선형이고(비슷함(9)의 문단·제목 견주기만 입력 모양에 따라 시간이 크게 다르고 되풀이 입력에서 세제곱에 가까워 여기서 시간으로 재지 않는다 — 두 한도(견주기에 넘기는 글의 크기)는 `SimilarLimitsTest` 가 모양으로 지키고 최악의 시간은 D-1117 ⑨·⑮ 가 참고 측정으로 적는다) 예외 없이 끝난다. AI-4 의 길이 상한을 **그대로 재사용하지 않는다**(결정 D-1117): 점검표는 글을 막지 않고 읽으므로,
    상한은 `garbage.MAX_SCAN_CHARS` 하나이고 그 위에서는 분량·제목만 잰다. AI 흘림 표 하나만 AI-4 의 큰 입력 가드(`REPLY_LIMIT_MAX` 조각·공백 접기)를 따른다."""

    LIMIT = garbage.MAX_SCAN_CHARS
    SECONDS = 20.0

    def run_all(self, body, kind=NAVER):
        started = time.perf_counter()
        report = q.assess("제목", body, kind=kind, materials=rich_materials())
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, self.SECONDS, f"{elapsed:.1f}초")
        return report

    def test_one_hundred_thousand_characters_of_each_awkward_shape_finish_quickly(self):
        size = self.LIMIT
        shapes = {
            "ascii": "a" * size, "hangul": "가" * size, "newlines": "\n" * size, "spaces": " " * size, "words": ("정말 " * (size // 3))[:size], "sentences": ". ".join(S.sentence(index % 700) for index in range(size // 24))[:size],
            "headings": "# 가\n" * (size // 4), "bullets": "- 가\n" * (size // 4), "quotes": "> 가\n" * (size // 4), "fences": "```\n가\n" * (size // 6), "braces": "{{가}}" * (size // 5), "brackets": "[링크 가]" * (size // 6),
            "paragraphs": "가\n\n" * (size // 3), "long lines": ("가" * 5000 + "\n") * (size // 5000), "tabs and spaces": ("가 \t" * (size // 3))[:size], "star": "**" * (size // 2), "hash": "#" * size,
        }
        shapes.update({f"heading blanks {name}": make(size) for name, make in self.HEADING_LINE_SHAPES.items()})              # 소제목 줄 하나 안의 긴 공백 일곱 모양(WIP9, D-1117 ⑮ (라)) — 본문 한도 크기로
        for name, body in shapes.items():
            with self.subTest(shape=name):
                report = self.run_all(body[:size])
                self.assertEqual(len(report.results), 15)

    def test_a_body_over_the_limit_measures_only_the_length_and_the_title(self):
        report = q.assess("좋은 제목", S.solid(self.LIMIT + 1), materials=rich_materials())
        for metric in (q.STRUCTURE, q.INTRO, q.REPEAT, q.SHAPE, q.AI_LEAK, q.NO_INVENT, q.ADVICE, q.SIMILAR, q.VOICE, q.USER_FACTS, q.PRIVACY):
            with self.subTest(metric=metric):
                self.assertEqual((report.result(metric).state, report.result(metric).reason), (UNKNOWN, q.REASON_TOO_LONG))
        self.assertEqual(report.result(q.LENGTH).measure("chars"), self.LIMIT + 1)
        self.assertEqual(report.result(q.TITLE).state, OK)
        self.assertEqual(report.result(q.SEASON).state, OK)

    def test_a_title_over_the_limit_makes_the_body_metrics_too_long_but_the_title_is_still_judged(self):
        report = q.assess(S.solid(self.LIMIT + 1), S.markdown(3), materials=rich_materials())
        self.assertEqual(report.result(q.REPEAT).reason, q.REASON_TOO_LONG)
        self.assertEqual(report.result(q.TITLE).signals, ("title_long",))
        self.assertEqual(report.result(q.LENGTH).state in (OK, LACKING), True)

    def test_exactly_at_the_limit_everything_is_measured(self):
        report = q.assess("제목", S.solid(self.LIMIT))
        self.assertEqual(report.result(q.REPEAT).state, OK)
        self.assertEqual(report.result(q.STRUCTURE).state, LACKING)

    def test_the_time_grows_roughly_linearly_with_the_length(self):
        def spent(size):
            body = ("정말 좋은 하루예요. " * (size // 11 + 1))[:size]
            started = time.perf_counter()
            q.assess("제목", body)
            return time.perf_counter() - started
        spent(2000)
        small, large = min(spent(10_000) for _ in range(3)), min(spent(100_000) for _ in range(2))
        self.assertLess(large, max(small, 0.02) * 40, f"{small:.3f}s → {large:.3f}s")

    MARK_FLOODS = {
        "pairs": lambda size: "가" + "ཱི" * (size // 2), "single": lambda size: "ཱི" * size, "reversed pairs": lambda size: "ཱི" * (size // 2),
        "descending classes": lambda size: "가" + "̖́ͅ" * (size // 3), "between letters": lambda size: ("가" + "̖́ͅ" * 20) * (size // 61),
        "spacing marks": lambda size: "क" + "ः" * size, "enclosing marks": lambda size: "가" + "⃝" * size,
    }

    def test_a_flood_of_combining_marks_does_not_blow_up_the_time(self):
        """기존 검사의 정규화(NFKC)는 결합 글자 이음에서 제곱 시간이라(D-322) 10만 개에 6분이 걸렸다 — `MAX_MARK_RUN` 으로 줄인 글을 넘겨 막는다."""
        for name, make in self.MARK_FLOODS.items():
            for size in (20_000, self.LIMIT):
                with self.subTest(shape=name, size=size):
                    self.run_all(make(size)[:size])

    def test_a_flood_in_the_title_the_given_sentences_or_the_other_posts_is_bounded_too(self):
        flood = "가" + "ཱི" * 50_000
        others = (similarity.Comparable(flood, flood, tags=(flood,), intro=flood),)
        materials = dataclasses.replace(rich_materials(), must_include=(flood,), user_sentences=(flood,), core_keywords=(flood,), other_posts=others)
        started = time.perf_counter()
        report = q.assess(flood, S.markdown(3), materials=materials)
        self.assertLess(time.perf_counter() - started, self.SECONDS)
        self.assertEqual(len(report.results), 15)

    def test_the_lengths_are_measured_on_the_text_as_given_so_a_flood_cannot_make_a_long_text_look_short(self):
        flood = "가" + "ཱི" * 500
        fake = S.profile(min_chars=10, max_chars=100_000, max_title_chars=20, paragraph_max_chars=50, subheading_min=0, subheading_max=9)
        report = q.assess(flood, flood, profile=fake)
        self.assertEqual(report.result(q.LENGTH).measure("chars"), len(flood))
        self.assertEqual(report.result(q.STRUCTURE).measure("longest_paragraph"), len(flood))
        self.assertIn("paragraph_long", report.result(q.STRUCTURE).signals)
        self.assertEqual(report.result(q.TITLE).measure("title_chars"), len(flood))
        self.assertIn("title_long", report.result(q.TITLE).signals)
        self.assertEqual(report.result(q.INTRO).measure("first_chars"), len(flood))
        self.assertIn("intro_long", report.result(q.INTRO).signals)

    def test_the_rules_that_read_words_give_the_same_verdict_for_a_flood_and_for_the_flood_cut_to_the_limit(self):
        def make(marks):
            return S.paragraph(2) + " " + S.CLAIM_BUY + " " + "제품" + "ཱི" * marks + " " + S.ADVICE_HEALTH + " " + S.fake_token() + " 죄송합니다. 다시 쓸게요"
        cut = make(q.MAX_MARK_RUN // 2)
        for marks in (q.MAX_MARK_RUN // 2 + 1, 400, 20_000):
            flooded = make(marks)
            for metric in (q.AI_LEAK, q.NO_INVENT, q.ADVICE, q.PRIVACY):
                with self.subTest(marks=marks, metric=metric):
                    self.assertEqual(q.assess("제목", flooded).result(metric), q.assess("제목", cut).result(metric))
            self.assertTrue(q.assess("제목", flooded).result(q.NO_INVENT).signals, "지어낸 경험 문장은 흘러넘치는 결합 글자 곁에서도 잡힌다")

    def test_the_mark_run_limit_is_the_unicode_stream_safe_limit_and_below_every_other_limit(self):
        self.assertEqual(q.MAX_MARK_RUN, 30)
        self.assertLess(q.MAX_MARK_RUN, garbage.NFKC_CHUNK)

    def spent(self, make, size, repeats=5, **kwargs):
        """`assess` 한 번의 **CPU 시간**(`time.process_time` — 벽시계로 재면 공용 PC 가 바쁠 때 흔들린다, WIP7 Q-3)의 최솟값(WIP9 Q9-1). 윈도의 CPU 시계 눈금은 약 15.6밀리초라 작은 표본이 0.062·0.078·0.109 처럼 뛴다 — 그래서 다섯 번 재서 최솟값을 쓰고
        (눈금에 갇힌 값이 한 번 크게 나와도 버린다), 비율 시험의 바닥값 0.05초(`max(small, 0.05)`)는 눈금의 약 3.2배다(작은 쪽이 눈금 한두 칸으로 나와도 바닥값이 문턱을 받친다)."""
        body = make(size)
        best = None
        for _ in range(repeats):
            started = time.process_time()
            q.assess("제목", body, **kwargs)
            elapsed = time.process_time() - started
            best = elapsed if best is None else min(best, elapsed)
        return best

    def assert_roughly_linear(self, make, **kwargs):
        """입력을 두 배로 하면 시간은 약 두 배다 — 네 배를 넘으면 어느 규칙이 제곱이다(소음을 감안해 넉넉하게). 한계: 제곱 시간의 2만→4만 배수는 3.5에서 4.0 이라 문턱 4 와 같아 이 도우미는 제곱을 못 가를 수 있다(S 의 실측 3.98) —
        소제목 줄 안의 긴 공백 계열은 아래 `assert_linear_in_the_line`(크기 네 배·문턱 8·절대 상한)이 본다."""
        small, large = self.spent(make, 20_000, **kwargs), self.spent(make, 40_000, **kwargs)
        self.assertLessEqual(large, max(small, 0.05) * 4, f"{small:.3f}s → {large:.3f}s")      # 눈금 배수라 4칸→16칸(0.062→0.250, 비율 정확히 4)이 문턱과 같게 나올 수 있다 — 같으면 통과(Q12-1)

    def test_the_intro_rules_are_linear_in_a_very_long_first_paragraph(self):
        make = lambda size: ("안녕하세요 여러분 이번 포스팅에서 알아볼까요 " * (size // 22 + 1))[:size]
        self.assert_roughly_linear(make, materials=q.Materials(core_keywords=("없는 키워드",)))

    def test_the_user_fact_comparison_is_linear_in_the_length_of_the_post(self):
        facts = tuple(f"사실 {S.sentence(index)}" for index in range(60))
        make = lambda size: ". ".join(S.sentence(index % 700) for index in range(size // 24 + 1))[:size]
        self.assert_roughly_linear(make, materials=q.Materials(must_include=facts))

    def test_the_voice_numbers_are_linear_in_the_length_of_the_post(self):
        own = rich_materials().own_styles
        make = lambda size: "\n\n".join(S.paragraph(8, (index * 8) % 600) for index in range(size // 190 + 1))[:size]
        self.assert_roughly_linear(make, materials=q.Materials(own_styles=own))

    def test_the_similarity_step_is_linear_in_the_length_of_the_post(self):
        others = (similarity.Comparable("다른 글", S.paragraph(40, 100)),)
        make = lambda size: "\n\n".join(S.paragraph(5, (index * 5) % 600) for index in range(size // 120 + 1))[:size]
        self.assert_roughly_linear(make, materials=q.Materials(other_posts=others))

    HEADING_LINE_SHAPES = {
        "공백": lambda size: "# a" + " " * (size - 5) + "b",
        "탭": lambda size: "# a" + "\t" * (size - 5) + "b",
        "공백·탭 섞기": lambda size: "# a" + (" \t" * size)[:size - 5] + "b",
        "줄 가운데": lambda size: "# 가나다" + " " * (size - 10) + "라마 바사",
        "##": lambda size: "## a" + " " * (size - 6) + "b",
        "######": lambda size: "###### a" + " " * (size - 10) + "b",
        "소제목 줄 셋": lambda size: "\n".join("# a" + " " * (size // 3 - 5) + "b" for _ in range(3)),
    }

    def cpu_best(self, make, size, repeats=5, give_up_above=None):
        """`assess` 한 번의 CPU 시간 최솟값(`spent` 와 같은 재는 법) — `give_up_above` 초를 넘으면 더 재지 않는다(제곱 시간이면 한 번에 수십 초라 다시 재도 문턱 안으로 못 들어오고, 되돌린 정규식을 시험할 때 시간을 아낀다)."""
        body = make(size)
        best = None
        for _ in range(repeats):
            started = time.process_time()
            q.assess("제목", body)
            elapsed = time.process_time() - started
            best = elapsed if best is None else min(best, elapsed)
            if give_up_above is not None and best > give_up_above:
                break
        return best

    def assert_linear_in_the_line(self, make):
        """소제목 줄 하나 안의 긴 공백(WIP9, D-1117 ⑮ (라)) — 1만 자와 4만 자의 `assess` CPU 시간이 **크기 네 배에 배수 8 미만**이고(바닥값 `max(small, 0.05)`) 4만 자가 절대 상한 2.0초 안이다.
        왜 기존 `assert_roughly_linear`(2만→4만 자, 문턱 4)를 쓰지 않나: 제곱 시간의 2만→4만 배수는 3.5에서 4.0 이라 문턱 4 와 같다(S 가 옛 정규식으로 잰 CPU: 1만 자 1.58초·2만 자 5.45초·4만 자 21.67초 — 2만→4만 배수 3.98 로 문턱 4 아래) —
        옛 정규식으로 되돌려도 초록일 수 있다. 크기를 네 배로 하면 선형은 4배·제곱은 16배(1만→4만 13.7배)이고 문턱 8 은 그 기하평균이라 양쪽에서 가장 멀다. 바닥값 0.05초는 윈도 CPU 시계 눈금(약 15.6밀리초)의 약 3.2배다. 절대 상한 2.0초는 새 방법 0.1초 아래·옛 방법 21초 사이라
        양쪽 10배 이상 여유가 있어 PC 부하 ±30% 에도 안전하다."""
        small = self.cpu_best(make, 10_000, give_up_above=0.5)
        large = self.cpu_best(make, 40_000, give_up_above=2.0)
        self.assertLess(large, max(small, 0.05) * 8, f"{small:.3f}s → {large:.3f}s")
        self.assertLess(large, 2.0, f"4만 자 {large:.3f}s")

    def test_a_heading_line_with_a_very_long_run_of_blanks_is_read_in_linear_time_for_every_awkward_shape(self):
        for name, make in self.HEADING_LINE_SHAPES.items():
            with self.subTest(shape=name):
                self.assert_linear_in_the_line(make)

    def test_a_very_long_whitespace_run_is_read_without_the_quadratic_leak_table_cost(self):
        body = S.paragraph(3) + " " * 90_000 + "\n죄송합니다. 다시 쓸게요"
        report = self.run_all(body)
        self.assertEqual(report.result(q.AI_LEAK).signals, ("leak-05",))

    LOOSE_SECONDS = 8.0                      # 긴 공백 이음 접기(`_LONG_WHITESPACE`)가 빠지면 아래 줄바꿈 이음 입력(9.9만 개)이 개발 PC 에서 CPU 시간 9초 남짓(제목과 본문 둘 다 이으면 20초 남짓)이고 접기가 있으면 1초 안팎이다(WIP7 실측) — 접기가 빠지면 잡히고 느린 PC 에서는 흔들리지 않는 느슨한 안전망. CPU 시간(`time.process_time`)으로 잰다: 벽시계로 재면 공용 PC 가 바쁠 때 8.48초로 한 번 빨개졌다(시험 Q, WIP7 Q-3)

    def test_the_two_inputs_that_made_the_other_lane_tables_quadratic_are_read_in_linear_time_through_the_sheet(self):
        """AI-4 검증이 잰 사실: 줄바꿈이 길게 이어진 글(x 줄바꿈 n개 y)은 두 배마다 약 4배(4.8만 개에 19.7초), 표 11번 `[대상` 되풀이도 두 배마다 약 4배 — 점검표는 가드를 지켜 읽는다. 줄바꿈 이음 입력은 읽을 길이 한도(10만 자) 바로 아래인 9.9만 개까지 늘려 둔다(4.8만 개는 접기가 빠져도 CPU 시간 약 5초라 8초 안전망이 못 잡았다)."""
        flood_lines, flood_brackets = "x" + "\n" * 99_000 + "y", "[대상" * 24_000
        cases = (("줄바꿈 이음", "제목", flood_lines), ("대괄호 되풀이", "제목", flood_brackets), ("제목의 줄바꿈 이음", flood_lines, S.markdown(3)), ("제목의 대괄호 되풀이", flood_brackets, S.markdown(3)),
                 ("제목과 본문 둘 다 줄바꿈 이음", flood_lines, flood_lines), ("한도 위 줄바꿈 이음 반복", "제목", ("x" + "\n" * 300) * 300), ("한도 딱 맞는 줄바꿈 이음 반복", "제목", ("x" + "\n" * rules.MAX_WHITESPACE_RUN) * 400))
        for name, title, body in cases:
            for kind in (NAVER, PAGES):
                with self.subTest(shape=name, kind=kind):
                    started = time.process_time()
                    report = q.assess(title, body, kind=kind)
                    elapsed = time.process_time() - started
                    self.assertLess(elapsed, self.LOOSE_SECONDS, f"{elapsed:.1f}초")
                    self.assertEqual(len(report.results), 15)
                    self.assertNotEqual(report.result(q.AI_LEAK).state, UNKNOWN)

    def test_a_flood_of_characters_that_grow_when_normalized_is_read_in_linear_time_too(self):
        """합자(한 글자가 열여덟 글자로 풀린다)를 채운 글 — 풀어서 한도(`MAX_EXPANDED_CHARS`) 안이면 끝까지 읽고 선형이다. WIP10: 전에는 읽을 길이 한도(`REPLY_LIMIT_MAX`)만큼인 12,000개를 넣었는데 풀면 21만 6천 자라 이제 `재지 못함(TOO_LONG)` 이다
        (바로 아래 새 시험이 그 입력을 그대로 본다) — 그래서 같은 단언(`leak-05` 가 나온다)을 풀어서 한도 안인 5,000개(풀면 9만 자)로 유지한다: 입력만 작아졌고 단언은 그대로다(약화가 아니라 12,000개를 새 단언으로 옮긴 것)."""
        flood = "ﷺ" * 5_000
        self.assertLessEqual(len(unicodedata.normalize("NFKC", flood).casefold()), q.MAX_EXPANDED_CHARS, "이 입력은 풀어서 한도 안이어야 끝까지 읽는다")
        started = time.process_time()
        report = q.assess("제목", flood + "\n죄송합니다. 다시 쓸게요")
        self.assertLess(time.process_time() - started, self.LOOSE_SECONDS)
        self.assertEqual(report.result(q.AI_LEAK).signals, ("leak-05",))

    def test_the_same_flood_filled_to_the_reading_length_limit_grows_over_the_unfolded_limit_and_is_not_read_but_fast(self):
        """WIP10 — 위 시험의 옛 입력(읽을 길이 한도 `REPLY_LIMIT_MAX` 개의 `ﷺ`, 풀면 21만 6천 자)은 풀어서 한도를 넘어 분량(1)·제목(10) 외에는 `재지 못함(TOO_LONG)` 이다 — `leak-05` 가 나오지 않는다. 빠르다."""
        flood = "ﷺ" * rules.REPLY_LIMIT_MAX
        self.assertGreater(len(unicodedata.normalize("NFKC", flood).casefold()), q.MAX_EXPANDED_CHARS)
        started = time.process_time()
        report = q.assess("제목", flood + "\n죄송합니다. 다시 쓸게요")
        self.assertLess(time.process_time() - started, self.LOOSE_SECONDS)
        self.assertEqual((report.result(q.AI_LEAK).state, report.result(q.AI_LEAK).reason), (UNKNOWN, q.REASON_TOO_LONG))
        self.assertNotEqual(report.result(q.LENGTH).state, UNKNOWN)
        self.assertNotEqual(report.result(q.TITLE).state, UNKNOWN)

    EXPANDED_OVER_SECONDS = 2.0               # 풀어서 한도를 넘는 글 + 다른 글 한 편(WIP10) — 관문이 없던 때(WIP9) 같은 입력이 개발 PC 에서 CPU 시간 약 15초에서 48초였고 관문이 있으면 0.1초 안이다
    EXPANDED_FULL_SECONDS = 8.0               # 풀어서 한도까지 채운 최악(내 글의 제목·본문과 다른 글 한 편의 네 칸 모두 `㌀`) — 개발 PC 에서 약 1.1초에서 2.1초(D-1117 ⑨): 관문의 한도가 몇 배로 늘거나 관문이 빠지면 잡히고 느린 PC 에서는 흔들리지 않는 느슨한 안전망

    def best_cpu(self, work, repeats, limit):
        """`work()` 를 `repeats` 번까지 돌려 CPU 시간(`time.process_time`)의 최솟값을 돌려준다. 이미 `limit` 미만이면 거기서 멈추고(최솟값이 이미 통과다), 모든 시도가 `limit` 의 세 배 이상이면 더 재지 않는다(한 번 더 재도
        PC 흔들림으로 한도 밑까지 내려올 수 없다 — 관문이 빠진 때 한 입력에 15초에서 48초가 걸리므로 빨개질 때 시험 시간이 몇 분씩 늘지 않게). 벽시계로 재면 공용 PC 가 바쁠 때 흔들린다(WIP7 Q-3)."""
        best = None
        for _ in range(repeats):
            started = time.process_time()
            work()
            elapsed = time.process_time() - started
            best = elapsed if best is None else min(best, elapsed)
            if best < limit or best >= limit * 3:
                break
        return best

    def test_a_text_that_grows_over_the_unfolded_limit_is_read_fast_with_another_post_beside_it(self):
        """Q10-1·S10-1 — 풀어서 한도를 넘는 글(`ﷺ` 한 자가 열여덟 자)은 읽지 않으므로 다른 글 한 편이 곁에 있어도 빠르다: 문단 100개×990자(정규화하면 약 148만 자)·한 문단 9.9만 자·내 글 제목만 9.9만 자·다른 글 쪽만 9.9만 자(본문·제목).
        관문이 없던 때(WIP9)는 같은 입력이 CPU 시간 약 15초에서 48초였다 — `process_time` 세 번의 최솟값이 `EXPANDED_OVER_SECONDS` 미만이다. 조각 없이 한 번에 푸는 관문이면 개발 PC 에서는 관문 자체가 3초 남짓이라 이 시험이 빨개진다(더 빠른 PC 에서는 안 빨개질 수 있다 — 느슨한 안전망이며 관문 비용은 바로 아래 시험이 따로 재서 0.5초 미만을 요구한다)."""
        fdfa = "ﷺ"
        self.assertGreater(len(unicodedata.normalize("NFKC", fdfa).casefold()), 10)
        paragraphs, one = "\n\n".join(fdfa * 990 for _ in range(100)), fdfa * 99_000
        self.assertLessEqual(len(paragraphs), q.MAX_EXPANDED_CHARS, "원문은 한도 안이다")
        normal = similarity.Comparable("보통 글", S.paragraph(4, 300), date="2026-01-01")
        cases = {"문단 100개의 본문 + 같은 모양의 다른 글": ("제목", paragraphs, (similarity.Comparable("큰 글", paragraphs, date="2026-01-02"),)),
                 "한 문단 9.9만 자의 본문 + 같은 모양의 다른 글": ("제목", one, (similarity.Comparable("큰 글", one, date="2026-01-02"),)),
                 "내 글 제목만 9.9만 자": (one, S.markdown(3), (normal,)),
                 "다른 글의 본문만 9.9만 자": ("제목", S.markdown(3), (similarity.Comparable("큰 글", one, date="2026-01-02"), normal)),
                 "다른 글의 제목만 9.9만 자": ("제목", S.markdown(3), (similarity.Comparable(one, S.paragraph(2), date="2026-01-02"), normal))}
        for name, (title, body, others) in cases.items():
            with self.subTest(case=name):
                materials = dataclasses.replace(rich_materials(), other_posts=others)                      # 재료는 재는 구간 밖에서 만든다
                seconds = self.best_cpu(lambda: q.assess(title, body, materials=materials), 3, self.EXPANDED_OVER_SECONDS)
                self.assertLess(seconds, self.EXPANDED_OVER_SECONDS, f"{seconds:.1f}초")

    def test_the_worst_text_that_fills_the_unfolded_limit_is_read_in_bounded_time_with_another_post_beside_it(self):
        """풀어서 한도까지 채운 팽창 글의 최악(D-1117 ⑨) — 내 글의 제목·본문과 다른 글 한 편의 제목·본문·도입부·태그 네 칸 모두를 `㌀`(4배)로 한도까지 채운다: 개발 PC 에서 약 1.1초에서 2.1초(내 글만 약 0.8초에서 1.5초, 다른 글 한 편 몫 약 0.3초에서 0.6초 — 내 글이 보통이면 몫이 작고 같은 팽창 글이면 크다; 참고 측정이며 PC 부하에 따라 달라지고 같은 입력을 다시 재면 위쪽 끝이 3%에서 9% 더 나온 적이 있다).
        한도 안은 끝까지 읽으므로 이 시간은 0 이 아니다 — 상한은 `EXPANDED_FULL_SECONDS`(느슨한 안전망)이고 관문의 한도가 몇 배로 늘거나 관문이 빠지면 잡힌다. 입력이 정말 한도까지 읽혔는지(건너뛰지 않았는지)도 확인한다."""
        field = "\u3300" * (q.MAX_EXPANDED_CHARS // len(unicodedata.normalize("NFKC", "\u3300").casefold()))
        self.assertEqual(len(unicodedata.normalize("NFKC", field).casefold()), q.MAX_EXPANDED_CHARS)
        other = similarity.Comparable(field, field, tags=(field,), intro=field, date="2026-01-02")
        materials = dataclasses.replace(rich_materials(), other_posts=(other,))
        seen = []

        def work():
            seen.append(q.assess(field, field, materials=materials))

        seconds = self.best_cpu(work, 2, self.EXPANDED_FULL_SECONDS)
        self.assertLess(seconds, self.EXPANDED_FULL_SECONDS, f"{seconds:.1f}초")
        report = seen[0]
        self.assertEqual(report.result(q.SIMILAR).measure("compared"), 1, "한도 안의 글이라 견줬다 — 건너뛰었으면 이 시험이 최악을 재지 않은 것이다")
        self.assertNotEqual(report.result(q.REPEAT).reason, q.REASON_TOO_LONG)

    def test_the_gate_itself_is_cheap_on_the_texts_it_turns_away(self):
        """관문 비용(D-1117 ⑮의 (사)) — 한도를 넘는 팽창 글은 넘는 곳에서 멈추므로 `ﷺ` 9.9만 자도 몇 밀리초다(한 번에 푸는 순진한 관문은 같은 글에 3초 남짓). CPU 시간 세 번의 최솟값이 0.5초 미만."""
        text = "ﷺ" * 99_000
        self.assertLessEqual(len(text), q.MAX_EXPANDED_CHARS)
        seconds = self.best_cpu(lambda: self.assertTrue(q._expanded_over(text)), 3, 0.5)
        self.assertLess(seconds, 0.5, f"{seconds:.3f}초")

    def watch_the_other_lane_tables(self, seen):
        """AI-4 의 찾기 함수 셋을 그대로 부르되 받은 글을 적어 둔다 — `title_ban_hits` 안에서 `forbidden_hits` 가 받는 것(`TextView`)도 함께."""
        def watch(real):
            def wrapper(text, *args, **kwargs):
                seen.append((real.__name__, text.text if isinstance(text, rules.TextView) else text))
                return real(text, *args, **kwargs)
            return wrapper
        return (mock.patch.object(rules, "leak_hits", watch(rules.leak_hits)), mock.patch.object(rules, "title_ban_hits", watch(rules.title_ban_hits)),
                mock.patch.object(rules, "forbidden_hits", watch(rules.forbidden_hits)))

    def test_the_table_functions_of_the_other_lane_only_ever_get_a_text_that_kept_to_its_two_guards(self):
        """AI-4 의 `leak_hits`·`title_ban_hits`·`forbidden_hits` 에는 길이·공백 가드가 없다(가드 `reply_limit`·`has_long_whitespace_run` 은 AI 의 답을 막는 쪽에만 있다) — 점검표는 글을 막지 않으므로 막는 대신
        같은 한도로 접어서 부른다. 시간이 아니라 모양으로 본다: 부를 때마다 받은 글이 읽을 길이 이하이고 긴 공백 이음이 없어야 한다(느린 PC 에서도 흔들리지 않는다)."""
        seen = []
        fake = S.profile(forbidden_phrases=("충격적", "카나리아"))
        title_limit = rules.reply_limit(rules.KIND_TITLE, None, fake)
        floods = {"줄바꿈 이음": "x" + "\n" * 48_000 + "y", "대괄호 되풀이": "[대상" * 24_000, "한도 위 줄바꿈 이음 반복": ("x" + "\n" * 300) * 300, "서식 문자를 낀 공백 이음": ("x" + " ​" * 400) * 100,
                  "줄바꿈 없는 한 줄": "가" * garbage.MAX_SCAN_CHARS, "한도 딱 맞는 이음 반복": ("x" + "\n" * rules.MAX_WHITESPACE_RUN) * 400, "탭과 공백": ("x" + " \t" * 300) * 160}
        patches = self.watch_the_other_lane_tables(seen)
        with patches[0], patches[1], patches[2]:
            for name, flood in floods.items():
                for place, title, body in (("본문", "제목", flood), ("제목", flood, S.markdown(3))):
                    with self.subTest(shape=name, place=place):
                        del seen[:]
                        q.assess(title, body, profile=fake)
                        self.assertTrue(any(function == "leak_hits" for function, _ in seen), "표를 한 번도 부르지 않았다 — 시험이 비어 있다")
                        for function, got in seen:
                            bound = rules.REPLY_LIMIT_MAX if function == "leak_hits" else title_limit
                            self.assertLessEqual(len(got), bound, function)
                            self.assertFalse(rules.has_long_whitespace_run(rules.normalize_for_rules(got)), function)

    def test_a_title_over_the_title_reading_limit_is_not_given_to_the_title_table_at_all(self):
        seen = []
        fake = S.profile(forbidden_phrases=("충격적",))
        patches = self.watch_the_other_lane_tables(seen)
        with patches[0], patches[1], patches[2]:
            title = "가" * (rules.reply_limit(rules.KIND_TITLE, None, fake) + 1)
            report = q.assess(title, S.markdown(3), profile=fake)
        self.assertEqual([function for function, _ in seen if function != "leak_hits"], [])
        self.assertIn(q.NOTE_TITLE_NOT_SCANNED, report.result(q.TITLE).notes)
        self.assertEqual(report.result(q.TITLE).state, LACKING)
        self.assertIn("title_long", report.result(q.TITLE).signals)

    def test_the_title_table_gets_the_title_in_one_line_and_the_body_never_goes_to_the_forbidden_phrase_table(self):
        seen = []
        fake = S.profile(forbidden_phrases=("충격적",))
        patches = self.watch_the_other_lane_tables(seen)
        body = S.markdown(3) + "\n\n충격적인 이야기가 본문에 있어요"
        with patches[0], patches[1], patches[2]:
            report = q.assess("제목\n\n  둘째 줄\t셋째", body, profile=fake)
        titles = [got for function, got in seen if function in ("title_ban_hits", "forbidden_hits")]
        self.assertTrue(titles)
        for got in titles:
            self.assertNotIn("\n", got)
            self.assertNotIn("  ", got)
            self.assertNotIn("충격적인 이야기", got)
        self.assertEqual(report.result(q.TITLE).measure("forbidden_hits"), 0, "금지 표현은 제목에만 건다 — 본문에 있어도 제목 지표는 걸리지 않는다")

    def test_many_headings_and_many_paragraphs_do_not_make_the_similarity_step_quadratic(self):
        """문단이 한도(`MAX_PARAGRAPHS_COMPARED`)만큼 많은 글이 `SECONDS` 안에 끝난다(WIP8 이 한도 1,000개 때 900개이던 것을 한도로 바꿨고 한도는 WIP9 에서 더 낮아졌다). 이 시험의 입력은 되풀이 입력의 최악이 아니라 한도 크기의 글이 느려지지 않는지만 본다 —
        한도와 견주기 호출은 `SimilarLimitsTest` 가 모양으로 지키고 최악의 시간은 D-1117 ⑨·⑮ 의 참고 측정이다. 한도 위의 글은 바로 아래 새 시험이 본다."""
        others = tuple(similarity.Comparable(f"다른 {n}", "\n\n".join("나" * (n + 1) for _ in range(q.MAX_PARAGRAPHS_COMPARED))) for n in range(5))
        started = time.perf_counter()
        report = q.assess("제목", "\n\n".join("가" * (n % 9 + 1) for n in range(q.MAX_PARAGRAPHS_COMPARED)), materials=q.Materials(other_posts=others))
        self.assertLess(time.perf_counter() - started, self.SECONDS)
        self.assertNotEqual(report.result(q.SIMILAR).state, UNKNOWN)

    def test_many_given_sentences_and_keywords_are_bounded(self):
        facts = tuple(f"사실 {S.sentence(index)}" for index in range(700))
        keywords = tuple(f"키워드{index}" for index in range(2000))
        started = time.perf_counter()
        report = q.assess("제목", S.markdown(3), materials=q.Materials(must_include=facts, core_keywords=keywords, user_sentences=facts, experience_given=True))
        self.assertLess(time.perf_counter() - started, self.SECONDS)
        self.assertEqual(report.result(q.USER_FACTS).measure("given"), q.MAX_USER_SENTENCES)

    def test_the_limits_are_below_the_scan_limit_and_pinned(self):
        limits = S.documented_limits()
        self.assertEqual((q.MAX_OTHER_POSTS, q.MAX_PARAGRAPHS_COMPARED, q.MAX_TITLE_COMPARED_CHARS, q.MAX_USER_SENTENCES), (200, limits.paragraphs, limits.title, 200))
        self.assertLess(q.MAX_MARK_RUN, rules.REPLY_LIMIT_MAX)
        self.assertLess(rules.REPLY_LIMIT_MAX, self.LIMIT)
        self.assertEqual(q.LEAK_RULES_MARKDOWN_OK, (15, 16))

    def test_posts_over_the_paragraph_limit_up_to_a_thousand_paragraphs_are_not_compared_and_the_quadratic_step_never_runs(self):
        """한도(`MAX_PARAGRAPHS_COMPARED`)를 넘는 글은 견주지 않는다 — 한도 바로 위(한도+1·+2·두 배)부터 1,001개까지(WIP8 에서 한도를 1,000개에서 낮췄고(D-1117 ⑨) WIP9 에서 더 낮췄다). 시간이 아니라 모양으로 본다 — 견주지 않은 글은 문단 모양을 견주는
        `similarity.compare` 를 부르지도 않는다. 내 글이 그렇게 길면 `재지 못함(TOO_LONG)`, 다른 글이 그렇게 길면 그 글만 건너뛰고 알림 `OTHER_POSTS_SKIPPED`(나머지 글은 그대로 견준다)."""
        real, calls = similarity.compare, []

        def spy(first, second, thresholds):
            calls.append((first.title, second.title))
            return real(first, second, thresholds)

        normal = similarity.Comparable("보통 글", S.paragraph(5, 40), date="2026-10-01")
        with mock.patch.object(similarity, "compare", spy):
            for count in (q.MAX_PARAGRAPHS_COMPARED + 1, q.MAX_PARAGRAPHS_COMPARED + 2, 2 * q.MAX_PARAGRAPHS_COMPARED, 301, 302, 500, 999, 1000, 1001):               # 앞 셋은 한도에서 파생, 301 부터는 전의 한도(300·1,000)의 경계 — 지금은 모두 한도 위다
                with self.subTest(paragraphs=count):
                    del calls[:]
                    mine = q.assess("내 글", "\n\n".join(f"가 {n}" for n in range(count)), materials=q.Materials(other_posts=(normal,))).result(q.SIMILAR)
                    self.assertEqual((mine.state, mine.reason, calls), (UNKNOWN, q.REASON_TOO_LONG, []))
                    del calls[:]
                    big = tuple(similarity.Comparable(f"큰 글 {n}", "\n\n".join(f"나 {m}" for m in range(count)), date=f"2026-09-{n + 1:02d}") for n in range(3))
                    theirs = q.assess("내 글", S.markdown(3), materials=q.Materials(other_posts=(*big, normal))).result(q.SIMILAR)
                    self.assertEqual((theirs.measure("compared"), theirs.measure("skipped"), q.NOTE_OTHERS_SKIPPED in theirs.notes), (1, 3, True))
                    self.assertEqual(calls, [("내 글", "보통 글")], "건너뛴 글은 견주기를 부르지 않는다")


class HeadingLineReadingTest(unittest.TestCase):
    """소제목 줄 읽기(`_ATX` 와 `_atx_text`) — 선형 시간으로 고친 뒤(WIP9, D-1117 ⑮ (라))에도 읽는 소제목 글이 옛 한 줄 정규식과 모든 줄에서 같다. 옛 정규식은 소스에 없어 시험이 비교용 정본으로 들고 있다."""

    OLD = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")                  # WIP8 까지의 정규식(줄 안 긴 공백에서 글자 수의 제곱 시간이라 소스에서 뺐다)
    ALPHABET = ("#", " ", "\t", "a", "b", "\u00a0")                                               # 샵·공백·탭·글자 둘·NBSP(공백으로 보지 않는 글자)

    def old(self, line):
        found = self.OLD.match(line)
        return None if found is None else (found.group(1), found.group(2) or "")

    def new(self, line):
        found = q._ATX.match(line)
        return None if found is None else (found.group(1), q._atx_text(found.group(2)))

    def test_every_short_line_over_a_small_alphabet_is_read_the_same_as_by_the_old_regular_expression(self):
        total, bad, headings = 0, [], 0
        for length in range(8):
            for chars in itertools.product(self.ALPHABET, repeat=length):
                line = "".join(chars)
                total += 1
                before, after = self.old(line), self.new(line)
                headings += before is not None
                if before != after:
                    bad.append((line, before, after))
        self.assertEqual(total, sum(len(self.ALPHABET) ** length for length in range(8)))
        self.assertGreater(headings, total // 20, "소제목 줄이 너무 적으면 시험이 비어 있다")
        self.assertEqual(bad[:3], [])

    def test_random_and_repeating_lines_are_read_the_same_as_by_the_old_regular_expression(self):
        rng = random.Random(20261204)
        lines = ["".join(rng.choices(self.ALPHABET, (4, 5, 2, 2, 2, 1), k=rng.randint(8, 80))) for _ in range(20_000)]
        for unit in ("#", " ", "\t", " #", "# ", "a ", "\t#", "#\t", " ##", "\u00a0"):
            for repeat in (1, 2, 3, 7, 21, 55, 144):
                for prefix in ("", "# ", "## a", "   ### ", "#", "# a ", "###### "):
                    for suffix in ("", " #", " ##", "#", "b", " b ", "\t#\t", " "):
                        lines.append(prefix + unit * repeat + suffix)
        headings = 0
        for line in lines:
            before = self.old(line)
            headings += before is not None
            self.assertEqual(self.new(line), before, repr(line))
        self.assertGreater(headings, len(lines) // 10)

    def test_the_block_reader_gives_the_same_heading_text_as_the_old_regular_expression(self):
        """끝에서 끝까지 — `_blocks` 가 소제목 줄에서 내는 글(앞뒤 공백을 뗀 뒤)이 옛 정규식으로 읽은 글과 같고, 소제목이 아닌 줄은 소제목 블록이 되지 않는다. 몇 줄은 손으로 적은 정답과도 맞춘다."""
        for length in range(6):
            for chars in itertools.product(self.ALPHABET, repeat=length):
                line = "".join(chars)
                actual = [(block.kind, block.text) for block in q._blocks(line)[0]]
                if not line.strip():
                    self.assertEqual(actual, [], repr(line))
                    continue
                before = self.old(line)
                if before is None:
                    self.assertTrue(all(kind != "heading" for kind, _ in actual), repr(line))
                else:
                    text = before[1].strip()
                    self.assertEqual(actual, [("heading", text)] if text else [], repr(line))
        by_hand = {"## 소제목": "소제목", "# 소제목 ##": "소제목", "###### 소제목   ": "소제목", "#\t소제목\t#\t": "소제목", "# 소제목#": "소제목#", "# #소제목": "#소제목", "   # 소제목": "소제목", "#소제목": None, "####### 소제목": None, "    # 소제목": None, "#": None, "# ": None}
        for line, text in by_hand.items():
            with self.subTest(line=line):
                self.assertEqual([block.text for block in q._blocks(line)[0] if block.kind == "heading"], [] if text is None else [text])


class MarkRunTest(unittest.TestCase):
    """`_trim_marks` — 결합 글자가 한도를 넘게 이어진 곳만 줄이고 나머지는 같은 객체로 돌려준다."""

    MARKS = {"Mn": "́", "Mc": "ः", "Me": "⃝"}

    def test_a_run_up_to_the_limit_is_left_alone_and_the_same_object_comes_back(self):
        for category, mark in self.MARKS.items():
            with self.subTest(category=category):
                text = "가" + mark * q.MAX_MARK_RUN + "나"
                self.assertIs(q._trim_marks(text), text)

    def test_a_run_over_the_limit_keeps_exactly_the_limit_and_the_letters_around_it(self):
        for category, mark in self.MARKS.items():
            with self.subTest(category=category):
                self.assertEqual(q._trim_marks("가" + mark * (q.MAX_MARK_RUN + 1) + "나"), "가" + mark * q.MAX_MARK_RUN + "나")
                self.assertEqual(q._trim_marks("가" + mark * 5000 + "나" + mark * 3), "가" + mark * q.MAX_MARK_RUN + "나" + mark * 3)

    def test_marks_of_the_three_categories_count_as_one_run_and_a_letter_starts_a_new_run(self):
        mixed = "́ः⃝" * 20
        self.assertEqual(len(q._trim_marks("가" + mixed + "나")), 1 + q.MAX_MARK_RUN + 1)
        self.assertEqual(q._trim_marks("가" + mixed + "나")[1:1 + q.MAX_MARK_RUN], mixed[:q.MAX_MARK_RUN])
        full = ("가" + "́" * q.MAX_MARK_RUN) * 3
        self.assertIs(q._trim_marks(full), full)

    def test_text_without_a_long_run_comes_back_as_the_same_object(self):
        for text in ("", "plain ascii text", "한글 문장입니다.", "á" * 1000, "!" * 1000, "…" * 1000, "- " * 500, "가" * 100_000):
            with self.subTest(size=len(text)):
                self.assertIs(q._trim_marks(text), text)

    def test_things_that_are_not_text_come_back_unchanged(self):
        self.assertIsNone(q._trim_marks(None))
        self.assertEqual(q._trim_marks(5), 5)

    def test_it_is_deterministic_idempotent_and_never_longer(self):
        for size in (31, 100, 5000):
            text = "가" + "ཱི" * size + "나"
            once = q._trim_marks(text)
            self.assertEqual(once, q._trim_marks(text))
            self.assertEqual(q._trim_marks(once), once)
            self.assertLessEqual(len(once), len(text))

    def test_it_is_linear(self):
        text = ("가" + "ཱི" * 20) * 2500
        started = time.perf_counter()
        trimmed = q._trim_marks(text)
        self.assertLess(time.perf_counter() - started, 5.0)
        self.assertEqual(len(trimmed), 2500 * (1 + q.MAX_MARK_RUN))

    @staticmethod
    def longest_run(text):
        best = run = 0
        for char in text:
            run = run + 1 if unicodedata.category(char) in q._MARK_CATEGORIES else 0
            best = max(best, run)
        return best

    def test_no_normalization_call_in_the_whole_chain_receives_a_run_of_marks_longer_than_the_chunk(self):
        """시간으로 재면 PC 가 느릴 때 흔들린다(변이 K3: 다른 글을 줄이지 않아도 시간 시험이 안 빨개졌다) — 기존 검사들이 부르는 정규화 함수가 **받는 글**을 직접 본다.
        어느 입력 자리(제목·본문·사용자 문장·핵심 키워드·다른 글의 모든 칸)에 결합 글자 이음을 넣어도, 정규화(NFKC)는 `garbage.NFKC_CHUNK` 보다 긴 이음을 받지 않는다."""
        flood = "가" + "ཱི" * 3000
        seen = {"longest": 0, "calls": 0}
        real = unicodedata.normalize

        def spy(form, text):
            seen["calls"] += 1
            seen["longest"] = max(seen["longest"], self.longest_run(text))
            return real(form, text)

        other = similarity.Comparable(flood, "문단 하나. " + flood, tags=(flood, "태그"), intro=flood)
        materials = q.Materials(must_include=(flood,), user_sentences=(flood,), experience_given=True, core_keywords=(flood,), other_posts=(other,))
        with mock.patch.object(unicodedata, "normalize", spy):
            report = q.assess(flood, S.markdown(3) + "\n\n" + flood + ". 끝입니다.", materials=materials)
        self.assertEqual(len(report.results), 15)
        self.assertGreater(seen["calls"], 0, "정규화를 부르는 검사가 하나도 없으면 이 시험은 아무것도 보지 못한다")
        self.assertLessEqual(seen["longest"], garbage.NFKC_CHUNK, "정규화 함수가 chunk 보다 긴 결합 글자 이음을 받았다 — 어느 자리의 글을 줄이지 않았다")

    def test_each_input_place_alone_is_cut_before_any_normalization(self):
        """위 시험이 입력 자리 하나를 빼먹어도 못 알아채지 않게 — 자리마다 따로 이음을 넣어 본다."""
        flood = "가" + "ཱི" * 3000
        text = S.markdown(3)
        other = similarity.Comparable(flood, "문단 하나. " + flood, tags=(flood, "태그"), intro=flood)
        places = {
            "title": lambda: q.assess(flood, text),
            "body": lambda: q.assess("제목", text + "\n\n" + flood + ". 끝입니다."),
            "must_include": lambda: q.assess("제목", text, materials=q.Materials(must_include=(flood,))),
            "user_sentences": lambda: q.assess("제목", text, materials=q.Materials(user_sentences=(flood,), experience_given=True)),
            "core_keywords": lambda: q.assess("제목", text, materials=q.Materials(core_keywords=(flood,))),
            "other_posts": lambda: q.assess("제목", text, materials=q.Materials(other_posts=(other,))),
        }
        real = unicodedata.normalize
        for name, make in places.items():
            seen = {"longest": 0}

            def spy(form, piece):
                seen["longest"] = max(seen["longest"], self.longest_run(piece))
                return real(form, piece)

            with self.subTest(place=name), mock.patch.object(unicodedata, "normalize", spy):
                make()
                self.assertLessEqual(seen["longest"], garbage.NFKC_CHUNK)


class TextShapeAgreementTest(unittest.TestCase):
    """점검표가 세는 글자 수·소제목 수는 앱이 이미 세는 것과 같은 규칙이다 — 앱 초안(`draft_body`)과 복사 패키지(`build_package`)와 같은 값."""

    def draft(self, topic="겨울 보일러 점검 순서", keyword="보일러 점검", post_type=None):
        from chanceblog_desktop.content.candidates import Candidate
        from chanceblog_desktop.content.profiles import POST_TYPES
        cand = Candidate.new(topic, keyword, ("naver_a", "naver_b"), sub_keywords=("보일러 청소",), post_type=post_type or POST_TYPES[0], now="2026-11-02T03:00:00Z")
        return draft_body.build_body(cand, None, None, today="2026-11-07", blog="naver_a")

    def test_the_length_matches_the_draft_character_count(self):
        draft = self.draft()
        item = q.assess(draft.selected_title, draft.body_text).result(q.LENGTH)
        self.assertEqual(item.measure("chars"), draft.chars)

    def test_the_length_matches_the_package_character_count_for_a_markdown_post(self):
        from chanceblog_desktop.content.profiles import NaverProfile
        from chanceblog_desktop.render.naver import build_package
        real = NaverProfile("naver_a", "블로그 에이", "https://blog.naver.com/exampleaaa", default_tags=("생활",))
        body = S.markdown(4)
        package = build_package(real, title="제목", body=body, tags=("생활",))
        self.assertEqual(q.assess("제목", body, profile=real).result(q.LENGTH).measure("chars"), package.chars)

    def test_the_app_draft_is_read_as_a_plain_body_with_estimated_headings(self):
        draft = self.draft()
        report = q.assess(draft.selected_title, draft.body_text, materials=q.Materials(core_keywords=draft.core_keywords))
        structure = report.result(q.STRUCTURE)
        self.assertIn(q.NOTE_HEADINGS_ESTIMATED, structure.notes)
        self.assertEqual(structure.measure("headings"), len([block for block in draft.blocks if block.heading]))
        self.assertEqual(report.result(q.INTRO).state, OK)
        self.assertEqual(report.result(q.SHAPE).state, OK)
        self.assertEqual(report.result(q.AI_LEAK).state, OK)
        self.assertEqual(report.result(q.PRIVACY).state, OK)

    TOPICS = (("겨울 보일러 점검 순서", "보일러 점검"), ("현관 신발장 정리 방법", "신발장 정리"), ("건강검진 결과표 읽는 법", "건강검진"))

    def test_the_rough_rules_flag_none_of_the_drafts_the_app_itself_makes(self):
        """앱이 만든 초안에 새 어림 규칙(도입부 셋·단정)이나 분량이 걸리면 거짓 경고다 — 5가지 글 종류 × 주제 셋 = 15편을 재 본다(60편 실측: 첫 문단 64자에서 79자·분량 1,880자에서 1,939자, 걸린 것 0 — 참고 측정이며 후보에 따라 달라진다).
        구조(2)는 앱이 만든 초안 60편이 소제목 7개(36편)와 8개(24편)이고 프로필의 소제목 수는 3개에서 5개라 60편 모두 '소제목이 상한보다 많음' 만 나오고, 그 경고는 AI 도움을 켜지 않는다. 기존 `draft_body` 검사의 소제목 경고는 이와 다르다 —
        프로필이 없으면 0편, 프로필을 주면 내용 블록이 6개인 24편에만 나오고 그 숫자는 소제목이 아니라 내용 블록의 수다(D-1117 ⑦, `DraftHeadingFactsTest` 가 다시 센다). 이 어긋남은 기존 문제이고 AI-1c 화면이 붙기 전에 정한다."""
        from chanceblog_desktop.content.profiles import POST_TYPES
        for post_type in POST_TYPES:
            for topic, keyword in self.TOPICS:
                with self.subTest(post_type=post_type, topic=topic):
                    draft = self.draft(topic, keyword, post_type)
                    report = q.assess(draft.selected_title, draft.body_text, materials=q.Materials(core_keywords=draft.core_keywords))
                    self.assertEqual(report.result(q.INTRO).signals, ())
                    self.assertGreater(report.result(q.INTRO).measure("first_chars"), q.INTRO_TABLE.min_chars)
                    for metric in (q.LENGTH, q.INTRO, q.REPEAT, q.SHAPE, q.AI_LEAK, q.NO_INVENT, q.ADVICE, q.TITLE, q.PRIVACY):
                        self.assertEqual(report.result(metric).state, OK, metric)
                    self.assertTrue(set(report.result(q.STRUCTURE).signals) <= {"headings_many"}, report.result(q.STRUCTURE).signals)
                    self.assertNotIn(q.STRUCTURE, q.shortfall_order(report))


class DraftHeadingFactsTest(unittest.TestCase):
    """D-1117 ⑦ 이 적은 사실을 운영 경로로 다시 센다(WIP7 F1 — 문장이 거짓이었던 자리라 숫자도 시험이 지킨다): 앱이 만든 초안의 소제목 수·프로필의 소제목 수·점검표의 판정·기존 `draft_body` 검사의 소제목 경고·발행 준비 `option_warnings` 의 소제목 경고.
    글 종류가 소제목 수를 정하므로 후보가 달라도 같다 — 주제 셋 × 글 종류 다섯 = 15편으로 센다(결정 행의 60편은 후보 12개로 같은 방식으로 센 참고 측정이다)."""

    TOPICS = (("겨울 보일러 점검 순서", "보일러 점검"), ("현관 신발장 정리 방법", "신발장 정리"), ("건강검진 결과표 읽는 법", "건강검진"))
    SEVEN = ("정보형", "비교형", "제품·서비스 소개형")                       # 소제목 7개·내용 블록 5개
    EIGHT = ("문제 해결형", "장소·업체 정보형")                            # 소제목 8개·내용 블록 6개

    def profile(self):
        from chanceblog_desktop.content.profiles import NaverProfile
        return NaverProfile("naver_a", "시험 블로그", "https://blog.naver.com/testblog")

    def drafts(self, profile):
        from chanceblog_desktop.content.candidates import Candidate
        from chanceblog_desktop.content.profiles import POST_TYPES
        for post_type in POST_TYPES:
            for topic, keyword in self.TOPICS:
                cand = Candidate.new(topic, keyword, ("naver_a", "naver_b"), sub_keywords=(keyword + " 방법",), post_type=post_type, now="2026-11-02T03:00:00Z")
                yield post_type, draft_body.build_body(cand, profile, None, today="2026-11-07", blog="naver_a", post_type=post_type)

    def warnings(self, draft):
        return [text for text in draft.checks if "소제목이" in text and "다릅니다" in text]

    REFERENCE_TOPICS = (
        ("겨울 보일러 점검 순서", "보일러 점검"), ("현관 신발장 정리 방법", "신발장 정리"), ("봄철 알레르기 비염 관리 습관", "비염 관리"), ("전기요금 줄이는 대기전력 차단", "대기전력"),
        ("아이와 가기 좋은 서울 근교 나들이", "근교 나들이"), ("중고 노트북 살 때 확인할 것", "중고 노트북"), ("주방 기름때 청소 팁", "기름때 청소"), ("재택근무 책상 높이 맞추기", "책상 높이"),
        ("김치냉장고 온도 설정", "김치냉장고"), ("자동차 겨울 타이어 교체 시기", "겨울 타이어"), ("반려견 산책 코스 고르기", "반려견 산책"), ("건강검진 결과표 읽는 법", "건강검진"),
    )                                                                       # 결정 행 ⑦ 의 '후보 12개 × 글 종류 5가지 = 60편' 과 같은 크기(소제목 수는 글 종류가 정하므로 후보가 달라도 같다)

    @classmethod
    def counted(cls):
        """WIP8 T-3 — 결정 행 ⑦·점검표 소스 주석·구조 시험 설명글이 적은 숫자를 운영 경로로 센다: 후보 12개 × 글 종류 5가지 = 60편을 프로필 없이·프로필(`NaverProfile` 기본값)과 함께 `draft_body.build_body` 로 만들어
        점검표(`assess`)의 소제목 수·판정, 기존 `draft_body` 검사의 소제목 경고(와 그 문구의 숫자), 발행 준비 `option_warnings` 의 소제목 경고를 센다(읽기만 한다)."""
        from chanceblog_desktop.check import profile_options
        from chanceblog_desktop.content.candidates import Candidate
        from chanceblog_desktop.content.profiles import POST_TYPES, NaverProfile
        from chanceblog_desktop.render import naver
        def warn(draft):                                                    # 기존 검사의 소제목 경고(위 `warnings` 와 같은 모양)
            return [text for text in draft.checks if "소제목이" in text and "다릅니다" in text]

        profile = NaverProfile("naver_a", "시험 블로그", "https://blog.naver.com/testblog")
        headings, blocks, warned_kinds, option_zero, heading_counts_in_html = collections.Counter(), set(), set(), 0, set()
        total = without_profile = with_profile = all_too_many = 0
        for post_type in POST_TYPES:
            for topic, keyword in cls.REFERENCE_TOPICS:
                cand = Candidate.new(topic, keyword, ("naver_a", "naver_b"), sub_keywords=(keyword + " 방법",), post_type=post_type, now="2026-11-02T03:00:00Z")
                plain = draft_body.build_body(cand, None, None, today="2026-11-07", blog="naver_a", post_type=post_type)
                given = draft_body.build_body(cand, profile, None, today="2026-11-07", blog="naver_a", post_type=post_type)
                total += 1
                without_profile += 1 if warn(plain) else 0
                if warn(given):
                    with_profile += 1
                    warned_kinds.add(post_type)
                    blocks.add(len([block for block in given.blocks if block.kind in (draft_body.SECTION, draft_body.EXPERIENCE)]))
                verdicts = []
                for who, draft in ((None, plain), (profile, given)):
                    structure = q.assess(draft.selected_title, draft.body_text, profile=who, materials=q.Materials(core_keywords=draft.core_keywords)).result(q.STRUCTURE)
                    verdicts.append((structure.state, structure.level, structure.signals))
                    if who is not None:
                        headings[structure.measure("headings")] += 1
                all_too_many += 1 if verdicts == [(LACKING, WARN, ("headings_many",))] * 2 else 0
                package = naver.build_package(profile, title=given.selected_title, body=given.body_text, tags=tuple(given.tags) or ("태그",))
                heading_counts_in_html.add(profile_options.subheading_count(package.body_html))
                option_zero += 1 if any("소제목이 0개입니다" in text for text in profile_options.option_warnings(profile, package)) else 0
        return {"total": total, "kinds": len(POST_TYPES), "candidates": len(cls.REFERENCE_TOPICS), "headings": dict(headings), "profile_range": (profile.subheading_min, profile.subheading_max),
                "without_profile": without_profile, "with_profile": with_profile, "blocks": sorted(blocks), "warned_kinds": [kind for kind in POST_TYPES if kind in warned_kinds],
                "unwarned_kinds": [kind for kind in POST_TYPES if kind not in warned_kinds], "all_too_many": all_too_many, "option_zero": option_zero, "html_headings": sorted(heading_counts_in_html)}

    def test_the_kinds_split_into_the_seven_and_the_eight_heading_ones(self):
        from chanceblog_desktop.content.profiles import POST_TYPES
        self.assertEqual(set(self.SEVEN) | set(self.EIGHT), set(POST_TYPES))
        self.assertEqual(set(self.SEVEN) & set(self.EIGHT), set())

    def test_the_checklist_reads_every_app_draft_as_having_too_many_headings_with_or_without_a_profile(self):
        profile = self.profile()
        self.assertEqual((profile.subheading_min, profile.subheading_max), (3, 5))
        for given in (None, profile):
            for post_type, draft in self.drafts(given):
                with self.subTest(post_type=post_type, profile=given is not None):
                    structure = q.assess(draft.selected_title, draft.body_text, profile=given, materials=q.Materials(core_keywords=draft.core_keywords)).result(q.STRUCTURE)
                    self.assertEqual(structure.measure("headings"), 7 if post_type in self.SEVEN else 8)
                    self.assertEqual((structure.state, structure.level, structure.signals), (LACKING, WARN, ("headings_many",)))

    def test_the_old_draft_check_warns_only_for_the_eight_heading_drafts_and_only_with_a_profile_and_counts_blocks_not_headings(self):
        for post_type, draft in self.drafts(None):
            with self.subTest(post_type=post_type, profile=False):
                self.assertEqual(self.warnings(draft), [])
        for post_type, draft in self.drafts(self.profile()):
            blocks = len([block for block in draft.blocks if block.kind in (draft_body.SECTION, draft_body.EXPERIENCE)])
            texts = self.warnings(draft)
            with self.subTest(post_type=post_type, profile=True):
                self.assertEqual(blocks, 5 if post_type in self.SEVEN else 6)
                self.assertEqual(len(texts), 1 if post_type in self.EIGHT else 0)
                for text in texts:
                    self.assertEqual(int(re.search(r"소제목이 (\d+)개", text).group(1)), blocks)          # 문구의 숫자는 소제목 수가 아니라 내용 블록 수다

    def test_the_publish_options_count_the_html_headings_and_say_zero_for_the_same_drafts(self):
        from chanceblog_desktop.check import profile_options
        from chanceblog_desktop.render import naver
        profile = self.profile()
        for post_type, draft in self.drafts(profile):
            with self.subTest(post_type=post_type):
                package = naver.build_package(profile, title=draft.selected_title, body=draft.body_text, tags=tuple(draft.tags) or ("태그",))
                self.assertEqual(profile_options.subheading_count(package.body_html), 0)
                self.assertTrue(any("소제목이 0개입니다" in text for text in profile_options.option_warnings(profile, package)))


class ExistingVerdictsUnchangedTest(unittest.TestCase):
    """점검표는 기존 검사를 **부르기만** 한다 — 점검표를 돌려도(어떤 글이든) 기존 판정은 기준 앱 main 에서 박제한 표와 글자 그대로 같고(`test_quality_rules_existing` 와 같은 표), 점검표의 되풀이·글 모양·지어내지 않기 숫자는
    박제한 기존 검사의 결과와 같다(점검표가 기존 판정을 다르게 읽지 않는다)."""

    FROZEN = json.loads((baseline.FIXTURES / "existing_verdicts_a8001c3.json").read_text(encoding="utf-8"))

    def test_running_the_sheet_over_every_baseline_text_in_every_kind_changes_no_existing_verdict(self):
        materials = rich_materials()
        texts = [text for text in baseline.CLAIM_TEXTS] + [text for _name, text in baseline.GARBAGE_TEXTS] + [body for _name, _title, body, _forbidden in baseline.NAVER_CASES]
        texts += [baseline._pages_text(extra) for _name, extra in baseline.PAGES_EXTRAS[:6]]
        for kind in (NAVER, PAGES, BLOGGER):
            for title in baseline.TITLES:
                q.assess(title, S.markdown(3), kind=kind, materials=materials)
            for text in texts:
                q.assess("제목", text, kind=kind, materials=materials)
        after = json.loads(json.dumps(baseline.collect()))
        self.assertEqual(after, self.FROZEN)

    def test_the_repeat_and_shape_numbers_equal_the_frozen_existing_scan(self):
        for name, text in baseline.GARBAGE_TEXTS:
            with self.subTest(case=name):
                report = q.assess("제목", text)
                findings = self.FROZEN["garbage"][name]["findings"]
                for metric in (q.REPEAT, q.SHAPE):
                    item = report.result(metric)
                    if item.state == UNKNOWN:
                        continue
                    for value in item.measured:
                        self.assertEqual(value.value, sum(1 for found in findings if found[0] == value.name), value.name)

    def test_the_no_invent_numbers_equal_the_frozen_existing_claims(self):
        for text, found in self.FROZEN["claims"].items():
            with self.subTest(text=text[:12]):
                item = q.assess("제목", text).result(q.NO_INVENT)
                self.assertEqual(item.measure("violations"), sum(1 for claim in found if claim[0] in claims.VIOLATIONS))
                self.assertEqual(item.measure("reviews"), sum(1 for claim in found if claim[0] in claims.REVIEWS))

    TOUCHED = (claims, garbage, similarity, rules, style_stats, draft_body)

    @staticmethod
    def tables(module):
        """모듈 전역에 놓인 값(목록·딕셔너리·집합·튜플·글·숫자) — 부르는 쪽이 몰래 바꾸면 달라지는 것들(모양은 repr 로 못박는다)."""
        return {name: repr(value) for name, value in sorted(vars(module).items()) if isinstance(value, (list, dict, set, frozenset, tuple, str, bytes, int, float, bool))}

    def test_the_sheet_leaves_the_module_level_tables_of_the_modules_it_calls_as_it_found_them(self):
        """기존 검사를 '불러 쓰다가' 모듈 전역 상태(캐시·전역 목록)를 바꾸지 않는다 — 어떤 글이든 돌린 뒤에도 그 모듈들의 전역 값이 그대로다."""
        before = [self.tables(module) for module in self.TOUCHED]
        materials = rich_materials()
        for kind in (NAVER, PAGES, BLOGGER):
            for text in (S.markdown(3), S.plain(4), S.paragraph(40, 100), " ".join(S.sentence(index) for index in range(30)), "", "  ", chr(0x301) * 80, S.fake_token()):
                q.assess("제목", text, kind=kind, materials=materials)
        self.assertEqual([self.tables(module) for module in self.TOUCHED], before)


class DecisionRowTest(unittest.TestCase):
    """결정 행 D-1117 이 코드의 숫자·표와 같은 말을 한다 — 행을 고치거나 코드의 표를 고치면 어느 한쪽이 빨개진다(문서와 코드가 따로 늙지 않게). 읽는 문서는 `docs/DECISIONS.md` 뿐이다
    (정본 문서 AI_QUALITY 와 이 행이 따로 늙는 일은 `tests/test_ai_writing_docs.py` 가 맡아 이 시험은 그 문서를 읽지 않는다)."""

    DECISIONS = ROOT / "docs" / "DECISIONS.md"
    AI_NAMES = {1: "분량", 2: "구조", 3: "도입부", 4: "되풀이", 5: "글 모양", 6: "AI 흘림", 7: "지어내지 않기", 8: "단정", 9: "비슷함", 10: "제목", 11: "말투", 12: "시기", 13: "사용자 사실", 14: "비밀", 15: "AI 표시"}
    AI_WORDS = {"yes": "예", "conditional": "조건부", "no": "아니오", "na": "해당 없음"}

    def raw_and_lines(self):
        with open(self.DECISIONS, encoding="utf-8", newline="") as handle:
            raw = handle.read()
        return raw, re.split(r"\r\n|\n", raw)                     # 작업 나무(Windows)는 CRLF, CI(리눅스) 나무는 LF 다 — 둘 다 읽는다

    def row(self):
        found = [line for line in self.raw_and_lines()[1] if line.startswith("| D-1117 |")]
        self.assertEqual(len(found), 1, "D-1117 행은 정확히 하나여야 한다")
        return found[0]

    def test_the_row_is_one_line_right_after_d_1116_and_the_file_does_not_mix_its_line_ends(self):
        raw, lines = self.raw_and_lines()
        index = next(number for number, line in enumerate(lines) if line.startswith("| D-1117 |"))
        self.assertTrue(lines[index - 1].startswith("| D-1116 |"))
        self.assertIn(raw.count("\r\n"), (0, raw.count("\n")), "줄 끝이 섞이면 안 된다 — LF 뿐이거나 CRLF 뿐이다")

    def test_the_row_has_the_shape_of_the_table_and_is_a_t2_row_dated_today(self):
        row = self.row()
        self.assertEqual(row.count("|"), 5)
        self.assertTrue(row.startswith("| D-1117 | 2026-12-03 | **") and row.endswith(" |"))
        self.assertIn("변경 등급 T2", row)
        self.assertNotIn(chr(0x7E), row)
        self.assertNotIn("{" * 2, row)
        self.assertIsNone(re.search(r"(?i)https?://|www[.]", row))

    def test_d_1106_is_not_written_again_by_this_lane(self):
        self.assertLessEqual(sum(1 for line in self.raw_and_lines()[1] if line.startswith("| D-1106 |")), 1)

    def test_the_row_admits_the_known_limits_and_the_code_really_behaves_that_way(self):
        """감추지 않는다 — 행이 적은 한계(전화·이메일·실명·주소 없음·AI 활용 표시 칸 없음·사용자 거짓 사실·기존 탐지기가 놓치는 비밀 모양)는 코드의 알림 코드·이유 코드·예외 규칙과 같은 말이다."""
        row = self.row()
        for clause in ("전화·이메일·실명·주소를 찾는 점검은 아직 없으며", "제로폭 글자로 가른 AWS 키", "사용자가 거짓 사실을 넣으면 걸리지 않는다", "표시 칸이 없어 늘 재지 못함", "모두 결과의 알림 코드로 알린다",
                       "줄 끝(CRLF·CR)은 읽기 전에 모두 LF 로 통일한다", "자르는 곳에 걸친 표현은 놓칠 수 있다"):
            self.assertIn(clause, row, clause)
        report = q.assess("제목", S.paragraph(3))
        self.assertIn(q.NOTE_LIMIT_PERSONAL, report.result(q.PRIVACY).notes)
        self.assertEqual(report.result(q.AI_NOTICE).reason, q.REASON_NO_SLOT)
        body = S.paragraph(2) + " " + S.CLAIM_VISIT
        self.assertEqual(q.assess("제목", body).result(q.NO_INVENT).state, LACKING)
        given = q.Materials(user_sentences=(S.CLAIM_VISIT,), experience_given=True)
        self.assertEqual(q.assess("제목", body, materials=given).result(q.NO_INVENT).state, OK)          # 사용자가 넣은 문장과 같은 문장은 따지지 않는다 — 행이 말한 한계다

    def test_the_row_says_how_the_tables_of_the_other_lane_are_kept_inside_their_guards_and_the_code_does_it(self):
        """AI-4 의 찾기 함수 셋에는 길이·공백 가드가 없다 — 행이 말한 대로 점검표 쪽에서 가드의 한도를 지켜 부르는지(소스에서 부르는 곳과 읽는 한도 상수를 센다)."""
        row = self.row()
        for clause in ("`leak_hits`·`title_ban_hits`·`forbidden_hits`", "`reply_limit`·`has_long_whitespace_run`", "`REPLY_LIMIT_MAX` 자 조각으로 나눠 읽고", "`MAX_WHITESPACE_RUN` 넘는 공백을 줄바꿈 둘로 접으며",
                       "`reply_limit`(제목) 이하일 때만 `title_ban_hits` 를 부른다", "본문에는 쓰지 않는다", "시험은 8초 안전망"):
            self.assertIn(clause, row, clause)
        source = SOURCE.read_text(encoding="utf-8")
        for call in ("_rules.leak_hits(", "_rules.title_ban_hits(", "_rules.reply_limit(_rules.KIND_TITLE", "_rules.REPLY_LIMIT_MAX", "_rules.MAX_WHITESPACE_RUN"):
            self.assertIn(call, source, call)
        self.assertNotIn("_rules.forbidden_hits(", source, "금지 표현 표는 `title_ban_hits` 안에서만 — 본문에 직접 걸지 않는다")
        self.assertEqual(PathologicalInputTest.LOOSE_SECONDS, 8.0)

    def test_the_row_says_the_ai_leak_row_is_only_a_hint_and_the_code_does_it(self):
        row = self.row()
        self.assertIn("걸려도 '부족'·'경고' 가 아니라 참고 신호(확인해 보라는 뜻, 막지 않는다)로만 보이고 AI 도움에는 걸리지 않는다", row)
        item = q.assess("제목", S.paragraph(2) + "\n\n죄송합니다. 다시 쓸게요").result(q.AI_LEAK)
        self.assertEqual((item.state, item.level, item.ai_help), (HINT, NONE, q.AI_NA))

    def test_the_numbers_in_the_row_are_the_numbers_in_the_code(self):
        from chanceblog_desktop.check import claims as existing_claims
        row = self.row()
        self.assertIn("SHORTFALL_ORDER` = (" + ", ".join(str(number) for number in q.SHORTFALL_ORDER) + ")", row)
        self.assertIn(f"공백 포함 {q.INTRO_TABLE.min_chars}자 미만", row)
        self.assertIn(f"사전 {len(q.INTRO_TABLE.cliches)}개", row)
        self.assertEqual(q.INTRO_TABLE.keyword_sentences, 2)
        self.assertIn("첫 두 문장", row)
        self.assertIn(f"`MIN_OWN_POSTS`({q.MIN_OWN_POSTS})편", row)
        self.assertIn(f"`claims.MIN_FLAT`({existing_claims.MIN_FLAT})자", row)
        self.assertIn(f"{q.MAX_MARK_RUN}개(`MAX_MARK_RUN`", row)
        self.assertIn(f"문단 {q.MAX_PARAGRAPHS_COMPARED:,}개·다른 글 {q.MAX_OTHER_POSTS}편·사용자 문장 {q.MAX_USER_SENTENCES}개", row)
        self.assertIn(f"제목은 정규화한 앞 {q.MAX_TITLE_COMPARED_CHARS}자만 견준다", row)
        self.assertIn(f"`garbage.MAX_SCAN_CHARS`({garbage.MAX_SCAN_CHARS // 10_000}만 자)", row)
        self.assertIn(f"목표 분량의 3배, {rules.REPLY_LIMIT_MIN:,}자에서 {rules.REPLY_LIMIT_MAX:,}자 사이", row)
        for name in ("MIN_OWN_POSTS", "MAX_MARK_RUN", "INTRO_TABLE", "SHORTFALL_ORDER", "REDUCE_ONLY_SIGNALS", "LEAK_RULES_MARKDOWN_OK"):
            self.assertIn(name, row, name)
            self.assertTrue(hasattr(q, name), name)

    def test_the_ai_help_table_in_the_row_is_the_table_in_the_code(self):
        row = self.row()
        self.assertEqual(set(self.AI_NAMES), set(q.AI_HELP))
        for metric, name in self.AI_NAMES.items():
            self.assertIn(f"{name} {self.AI_WORDS[q.AI_HELP[metric]]}", row, name)

    def test_the_reasons_and_marks_the_row_tells_are_the_ones_the_screen_text_shows(self):
        from chanceblog_desktop.ui.core import quality_text as qt
        row = self.row()
        phrase = qt.QUALITY_T["quality_mode_toomuch_structure"].rstrip(".")
        self.assertEqual(phrase, "소제목이 이미 충분히 많아요")
        self.assertIn("'" + phrase + "'", row)
        self.assertEqual(sorted(q.REDUCE_ONLY_SIGNALS), [q.LENGTH, q.STRUCTURE])
        self.assertIn("`소제목·구조 잡기`", row)
        self.assertIn("총괄 확정 12-03", row)

    OLD_CLAIM = re.compile(r"`draft_body` 검사(?:도|와) 같은 경고")          # WIP7 F1 — 거짓으로 밝혀진 옛 문장의 모양(글자 그대로 적으면 이 파일이 자기 자신에 걸린다)

    def test_the_false_claim_that_the_old_draft_check_gives_the_same_warning_is_nowhere_and_the_three_places_tell_the_same_facts(self):
        """WIP7 F1(두 검증자가 독립으로 찾은 필수 지적) — 기존 소제목 검사가 앱 초안 60편 모두에 같은 소제목 경고를 낸다던 옛 문장은 거짓이었다(프로필이 없으면 0편, 프로필을 주면 24편에만). 문장이 있던 세 곳(결정 행·점검표 소스의 주석·구조 시험의 설명)에 옛 문장이 없고 같은 사실을 말한다.
        숫자는 `DraftHeadingFactsTest` 가 운영 경로로 다시 센다."""
        shape_test = TextShapeAgreementTest.test_the_rough_rules_flag_none_of_the_drafts_the_app_itself_makes
        row = self.row()
        places = {"D-1117 행": row, "점검표 소스": SOURCE.read_text(encoding="utf-8"), "구조 시험 설명": shape_test.__doc__}
        for name, text in places.items():
            with self.subTest(place=name):
                self.assertIsNone(self.OLD_CLAIM.search(text), "거짓으로 밝혀진 문장이 돌아왔다")
                for fact in ("36편", "24편", "내용 블록", "AI-1c"):
                    self.assertIn(fact, text, fact)
        self.assertIsNone(self.OLD_CLAIM.search(Path(__file__).read_text(encoding="utf-8")))
        for fact in ("60편 중 0편", "소제목이 6개입니다", "`option_warnings`", "소제목이 0개입니다", "`headings_many` 의 등급은 '경고' 그대로 둔다"):
            self.assertIn(fact, row, fact)

    def test_the_row_and_the_source_say_the_similar_check_is_quadratic_in_paragraphs_and_the_caller_keeps_it_off_the_screen_thread(self):
        """(이름은 WIP7 때의 것이라 id 를 지키려고 그대로 둔다 — '제곱' 은 WIP9 에서 사실로 고쳤다: 비슷함(9)의 문단 모양·제목 견주기는 입력 모양에 따라 시간이 크게 다르고 되풀이 입력에서 세제곱에 가깝다.)
        WIP7 R1·Q-2·WIP9 — 점검표는 글 길이와 다른 글 수에는 선형이고 비슷함(9)만 모양에 따라 다르다. 한도 안의 최악도 길어서 부르는 쪽은 화면 스레드 밖에서 부른다. 한도 숫자는 코드 상수와 같고, 시간 숫자는 참고 측정이라 시험이 지키지 않는다(Q9-5) —
        시험은 숫자가 아니라 '참고 측정' 표시·'되풀이 입력'·측정 방법 낱말·한도를 못박는다. WIP10(Q10-3): 머리말의 '이며 시험이 지키지 않는다' 는 새 상한 시험(`PathologicalInputTest`)이 생겨 사실이 아니게 되어
        '시험이 지키는 것은 … / 시험이 지키지 않는 것은 …' 으로 다시 썼다 — 같은 머리말 자리에서 같은 힘으로 못박는다(그 문장의 '참고 측정' 표시는 ⑨ 범위에서도 `item_9` 시험이 못박는다)."""
        row, doc = self.row(), q.__doc__
        marker = "참고 측정(CPU 시간·PC 부하에 따라 달라짐)"
        for clause in ("세제곱", "모양에 따라", "되풀이 입력", marker, "화면 스레드 밖에서 부른다", "새 결정으로 한다", "글 길이에 선형인 시간으로 읽는다", "CPU 시간"):
            self.assertIn(clause, row, clause)
        for clause in ("세제곱", "모양에 따라", "되풀이 입력", marker, "시험이 지키는 것은 숫자가 아니라 모양과 느슨한 상한 둘", "시험이 지키지 않는 것은 문장의 초 단위 숫자와 점검표 밖에서 같은 견주기를 부르는 길이다", "화면 스레드 밖에서 부른다", "`MAX_PARAGRAPHS_COMPARED`", "`MAX_TITLE_COMPARED_CHARS`", "`MAX_OTHER_POSTS`", "CPU 시간", "정정 이력은 D-1117 ⑮"):
            self.assertIn(clause, doc, clause)
        for old in ("비슷함(9)만은 문단 수의 제곱", "점검표 전체가 선형 시간으로 읽는다", "이 한계 안에서 시간은 글 길이에 선형이다", "약 6초에서 22초", "약 50초에서 80초"):
            self.assertNotIn(old, doc, old)
        outside = row.replace(self.item_15(), "")                                     # 틀렸던 옛 문장은 ⑮ 의 정정 이력에만 따옴표로 남는다(그 밖의 곳에는 없다)
        for old in ("비슷함(9)만은 문단 수의 제곱", "점검표 전체가 선형 시간으로 읽는다", "약 6초에서 22초", "약 50초에서 80초", "문단 수의 제곱"):
            self.assertNotIn(old, outside, old)

    def test_the_row_quotes_the_grey_reason_of_the_auto_item_as_the_screen_text_has_it(self):
        """WIP7 Q-7 — 자동 항목의 회색 이유는 AI 도움 범위로 한정한 문장이다(AI 가 돕지 않는 지표만 부족이어도 같은 이유 코드가 나오므로). 행이 인용한 글이 화면 문구 표와 같다."""
        from chanceblog_desktop.ui.core import quality_text as qt
        phrase = qt.QUALITY_T["quality_mode_none_auto"].rstrip(".")
        self.assertEqual(phrase, "AI 가 고칠 수 있는 부족한 곳은 없어요")
        self.assertIn("'" + phrase + "'", self.row())

    def test_the_notice_the_module_text_names_for_a_long_title_is_the_notice_it_has(self):
        """WIP7 참고 14 — 머리말이 옛 이름으로 부르던 알림의 값은 `TITLE_TABLE_SKIPPED` 다(상수 이름 `NOTE_TITLE_NOT_SCANNED` 는 그대로). 머리말의 알림 이름이 코드의 값과 같다."""
        self.assertEqual(q.NOTE_TITLE_NOT_SCANNED, "TITLE_TABLE_SKIPPED")
        self.assertIn("`" + q.NOTE_TITLE_NOT_SCANNED + "`", q.__doc__)
        self.assertNotIn("`TITLE_NOT_SCANNED`", q.__doc__)

    def test_no_test_of_this_lane_reads_the_document_that_lives_only_on_another_branch(self):
        needle = "AI_QUALITY" + ".md"
        for path in sorted(ROOT.joinpath("tests").glob("test_content_quality_*.py")) + [ROOT / "tests" / "test_ui_quality_text.py", ROOT / "tests" / "quality_samples.py"]:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"[\"'/]" + re.escape(needle) + r"[\"']", text), path.name)
            self.assertIsNone(re.search(r"(read_text|open|Path)\([^)]*AI_QUALITY", text), path.name)

    def test_the_generated_index_lists_the_row(self):
        index = (ROOT / "docs" / "DECISIONS_INDEX.md").read_text(encoding="utf-8")
        self.assertIn("D-1117", index)

    def test_the_numbers_of_the_heading_facts_in_the_three_places_are_the_numbers_counted_through_the_app(self):
        """WIP8 T-3(S 새 참고 1·Q N-3) — ⑦ 의 사실 숫자(24편·`option_warnings` 의 60편 모두·프로필 소제목 3개에서 5개·7개 36편과 8개 24편)를 낱말이 '있는지' 가 아니라 숫자까지 견준다: 세 곳(결정 행 ⑦·점검표 소스 주석·구조 시험 설명글)이
        적은 문장을 `DraftHeadingFactsTest.counted()` 가 운영 경로로 센 값으로 만들어 통째로 찾는다. 숫자 하나만 — 한 곳만, 프로필 범위, 편수, 7개·8개 — 틀리게 고치면 그 줄이 빨개진다."""
        facts = DraftHeadingFactsTest.counted()
        row, source = self.row(), SOURCE.read_text(encoding="utf-8")
        shape_doc = TextShapeAgreementTest.test_the_rough_rules_flag_none_of_the_drafts_the_app_itself_makes.__doc__
        total, (low, high) = facts["total"], facts["profile_range"]
        (few, few_count), (many, many_count) = sorted(facts["headings"].items())
        (blocks,), warned, zero = facts["blocks"], facts["with_profile"], facts["without_profile"]
        self.assertEqual((total, facts["kinds"], facts["candidates"], few_count + many_count), (60, 5, 12, total), "센 편수는 후보 12개 x 글 종류 5가지 = 60편이다")
        self.assertEqual(facts["all_too_many"], total, "점검표는 프로필이 있든 없든 60편 모두를 '소제목이 상한보다 많음' 으로 본다")
        self.assertEqual((facts["option_zero"], facts["html_headings"]), (total, [0]), "발행 준비는 같은 초안의 HTML 소제목을 0개로 세고 60편 모두에 경고한다")
        summary = f"앱이 만든 초안 {total}편은 소제목이 {few}개({few_count}편)와 {many}개({many_count}편)이고 프로필의 소제목 수는 {low}개에서 {high}개라 점검표는 {total}편 모두를 이렇게 본다"
        eights, sevens = "·".join(facts["warned_kinds"]), "·".join(facts["unwarned_kinds"])
        old_check_row = (f"프로필이 없으면 {total}편 중 {zero}편이고 프로필(소제목 {low}개에서 {high}개)을 주면 {warned}편({eights})에만 나오고 나머지 {total - warned}편({sevens})에는 나오지 않으며, "
                         f"그 문구의 '소제목이 {blocks}개입니다' 는 소제목이 아니라 내용 블록의 수를 센 것이다")
        old_check = f"프로필이 없으면 {zero}편, 프로필을 주면 내용 블록이 {blocks}개인 {warned}편에만 나오고 그 숫자는 소제목이 아니라 내용 블록의 수다"
        for fact in (summary, old_check_row, f"'소제목이 0개입니다' 를 {total}편 모두에 낸다(참고 측정 — 후보 {facts['candidates']}개 × 글 종류 {facts['kinds']}가지,"):
            self.assertIn(fact, row, fact)
        for fact in (summary, old_check):
            self.assertIn(fact, source, fact)
        for fact in (f"앱이 만든 초안 {total}편이 소제목 {few}개({few_count}편)와 {many}개({many_count}편)이고 프로필의 소제목 수는 {low}개에서 {high}개라 {total}편 모두", old_check):
            self.assertIn(fact, shape_doc, fact)

    def test_the_row_says_when_each_of_the_two_decisions_about_the_headings_was_made(self):
        """WIP8 D-1(S 새 참고 2) — ⑦ 끝의 날짜를 나눠 쓴다: '별도 항목으로 올렸다' 는 12-03 확정이고 'AI-1c 화면이 붙기 전에 정한다·두 갈래' 는 12-04 총괄 메모다(12-03 확정이 뒤의 것까지 덮지 않는다)."""
        row = self.row()
        self.assertIn("총괄이 별도 항목으로 올렸다(총괄 확정 12-03). 그것을 AI-1c 화면이 붙기 전에 정한다(초안 만들기를 프로필에 맞출지, 점검표의 등급을 낮출지 — 두 갈래, 총괄 메모 12-04).", row)
        self.assertNotIn("올렸으며 AI-1c 화면이 붙기 전에 정한다(초안 만들기를 프로필에 맞출지, 점검표의 등급을 낮출지 — 총괄 확정 12-03)", row)

    def test_the_row_says_the_paragraph_limit_was_lowered_why_and_how_it_was_measured_and_the_numbers_are_the_code(self):
        """WIP8·WIP9 — ⑨ 의 결정 문장: 한도(코드 상수 = 문서에 적힌 숫자)와 전의 값·경계·이유·측정 근거·새 최악이 적혀 있고 ⑧ 이 같은 한도를 말하며 머리말과 행이 같은 말을 한다. 머리말은 견주지 않을 때의 이유·알림을 코드 값 그대로 부르고(이름이 바뀌면 빨개진다)
        상수의 주석은 전의 값을 적는다. 시간 숫자는 시험이 못박지 않는다 — 참고 측정이라 PC 마다 달라지고 WIP8 에서는 무작위 모양만 잰 숫자가 문장에 남아 틀렸다(Q9-5)."""
        row, limit, title_limit = self.row(), q.MAX_PARAGRAPHS_COMPARED, q.MAX_TITLE_COMPARED_CHARS
        self.assertEqual(limit, S.documented_limits().paragraphs)
        self.assertRegex(row, rf"\*\*문단이 {limit}개를 넘는 글은 비슷함을 견주지 않는다\(전에는 [0-9,]+개, WIP8 에서 [0-9,]+개 — WIP9, 총괄 결정 12-04\)\*\*")
        for clause in (f"문단이 정확히 {limit}개인 글은 견준다", f"(나머지는 재지 못함 {q.REASON_TOO_LONG})", "(두 한도는 낮춘 것이다 — ⑨·⑮. ",
                       f"내 글이 그렇게 길면 비슷함(9)은 재지 못함(`{q.REASON_TOO_LONG}`)이고, 다른 글이 그렇게 길면 그 글만 건너뛰고 알림 `{q.NOTE_OTHERS_SKIPPED}` 로 알리며(한 편 이상 견준 때 견준 글 수와 건너뛴 글 수는 결과 칸에 남고, 한 편도 견주지 못하면 `재지 못함({q.REASON_NO_OTHER_POSTS})` 과 알림만 남고 숫자 칸은 없다)",
                       f"측정 근거: 잰 글 가운데 문단이 {limit}개를 넘는 것은 없다", "사람이 쓴 긴 글 표본은 저장소에 없어 재지 못했다",
                       f"새 최악: 문단 모양 항은 문단 {limit}개, 제목 항은 정규화한 제목 {title_limit}자", "세 항을 한 입력이 다 키워도 다른 글 한 편에 개발 PC 에서 CPU 시간 약",
                       "그래서 부르는 쪽(AI-1c 화면)은 `assess` 를 화면 스레드 밖에서 부른다", "한도를 더 낮추는 일도 견주지 않는 글이 늘어나는 동작 변경이라 이 행의 문장이 아니라 새 결정으로 한다",
                       "진짜 `assess` 한 번이 다른 글 한 편에", "이유: 문단 모양이 되풀이되는 입력"):
            self.assertIn(clause, row, clause)
        for clause in ("비슷함(9)의 시간은 입력 모양에 따라 크게 다르고 되풀이 입력에서는 크기의 세제곱에 가까워 한도 안에서도 최악이 길어서 한도를 낮췄다(WIP9 정정 — ⑮)",
                       "되풀이 입력에서는 세제곱에 가깝게 늘어난다 — 그래서 점검표의 시간은 글 길이와 다른 글의 수에는 선형이지만 비슷함(9)만은 모양에 따라 다르고, 한도 안의 최악의 시간은 ⑨ 에 적었다)"):
            self.assertIn(clause, row, clause)
        measured_max = int(re.search(r"구현자 시험 표본은 최대 ([0-9]+)개", row).group(1))
        self.assertLess(measured_max, limit, "'잰 글 가운데 한도를 넘는 것은 없다' 가 거짓이 되지 않으려면 잰 가장 큰 글이 한도 아래여야 한다")
        for old in ("한도를 낮추는 일은 견주지 않는 글이 늘어나는 동작 변경이라 이 행의 문장이 아니라 새 결정으로 한다.", "문단 200개짜리 200편이면 3초에서 6초이다", "문단 모양 견주기의 제곱 몫은 줄었지만", "문단 수의 제곱이라 한도 안에서도 최악이 길어서"):
            self.assertNotIn(old, row, old)
        self.assertIn(f"(내 글이면 `재지 못함({q.REASON_TOO_LONG})`, 다른 글이면 그 글만 건너뛰고 알림 `{q.NOTE_OTHERS_SKIPPED}`)", q.__doc__)
        source = SOURCE.read_text(encoding="utf-8")
        self.assertRegex(source, rf"MAX_PARAGRAPHS_COMPARED = {limit}\s+# 문단이 이보다 많은 글은 비슷함을 견주지 않는다\(전에는 [0-9,]+ 에서 [0-9,]+ 으로 — D-1117 ⑨·⑮\)")
        self.assertRegex(source, rf"MAX_TITLE_COMPARED_CHARS = {title_limit}\s+# 견줄 때 정규화한 제목의 앞 이만큼만 본다\(전에는 `check/similarity` 가 정하는 [0-9]+자 — D-1117 ⑮\)")
        for tail in ("— `check/similarity` 의 문단 모양 견주기는 되풀이 모양에서 문단 수의 세제곱에 가깝게 늘고 시간이 모양에 따라 크게 다르다",
                     "— 제목 견주기도 되풀이 모양에서 글자 수의 세제곱에 가깝다. 정규화한 제목이 이 길이 이하면 한 글자도 안 달라진다"):
            self.assertIn(tail, source, "상수 주석의 이유(세제곱·모양에 따라)가 문서와 같은 말을 한다")

    def test_the_limits_the_row_writes_in_its_decision_sentences_are_the_limits_in_the_code(self):
        """WIP9 — 한도 숫자를 시험에 또 적지 않으려고 문서의 굵은 결정 문장·제한 문장에서 정규식으로 읽어(`S.documented_limits()`) 코드 상수와 맞댄다: 문서만 고치거나 상수만 고치면 빨개진다. 상수를 따라가는 문장(`f"…{상수}…"`)은 늘 맞으므로 이 시험이 '숫자 자체' 를 못박는다."""
        limits = S.documented_limits()
        self.assertEqual((q.MAX_PARAGRAPHS_COMPARED, q.MAX_TITLE_COMPARED_CHARS), (limits.paragraphs, limits.title))
        row = self.row()
        self.assertIn(f"문단 {q.MAX_PARAGRAPHS_COMPARED:,}개·다른 글 {q.MAX_OTHER_POSTS}편·사용자 문장 {q.MAX_USER_SENTENCES}개까지만 견주고 제목은 정규화한 앞 {q.MAX_TITLE_COMPARED_CHARS}자만 견준다", row)

    def item_9(self):
        """결정 행의 ⑨(알려진 한계·비슷함(9)의 한도와 시간) 한 항목의 글 — 뒤의 ⑩ 앞에서 끊는다."""
        row = self.row()
        self.assertEqual(row.count(" ⑨ 알려진 한계"), 1)
        return row[row.index(" ⑨ 알려진 한계"):].split(" ⑩ ")[0]

    REFERENCE = "참고 측정(CPU 시간·PC 부하에 따라 달라짐)"

    def test_the_row_item_9_gives_the_time_ranges_marks_them_as_reference_measurements_and_says_what_the_tests_keep_and_what_they_do_not(self):
        """WIP10 S10-3·Q10-3 — ⑨ 의 새 시간 문장: (S10-3) 합친 최악을 한 숫자가 아니라 **범위**로 적는다(모양만 못박는다 — 숫자는 PC 마다 달라 참고 측정이다) (Q10-3) '참고 측정(CPU 시간·PC 부하에 따라 달라짐)' 표시와 '시험이 지키는 것/지키지 않는 것' 구절을 ⑨ 범위에서 못박는다
        (같은 표시가 ⑮ 등 다른 곳에도 있어 ⑨ 에서만 지워지면 아무 시험도 몰랐다). (Q11-1, WIP11) 그 표시가 ⑨ 에 세 군데인데 '하나라도 있으면 통과' 라 한 군데만 지워도 초록이었다(변이 D01~D03) — 세 군데를 앞뒤 글과 함께 각각 못박는다. (S11-4, WIP11) 풀어도 안 늘어나는 내 글만의 참고 측정에 표시가 하나 더 생겨 ⑨ 에 넷이고 그 하나도 앞뒤 글과 함께 각각 못박으며 개수(넷)도 센다. 시험이 지킨다고 적은 두 상한의 숫자는 이 파일의 상수에서 파생한다. 알려진 한계 한 문장(점검표 밖의 같은 견주기)도 ⑨ 에 있다."""
        item = self.item_9()
        for place, around in (("병적 입력 시간(한도 1,000개·300개)", "(" + self.REFERENCE + "이며 시험이 지키지 않는다)"),
                              ("풀어도 길어지지 않는 글의 새 최악 범위", "— " + self.REFERENCE + "이며 숫자는 PC 와 그때의 부하에 따라 달라서 한 숫자가 아니라 범위로 적는다)"),
                              ("풀어서 한도까지 채운 글의 최악 범위", "이 시간이 0 이 아니다 — " + self.REFERENCE + "이며 같은 입력을 다시 재면 위쪽 끝이 3%에서 9% 더 나온 적이 있다)"),
                              ("풀어도 안 늘어나는 내 글만의 참고 측정(WIP11)", "(다른 글 없이 — " + self.REFERENCE + "이며 관문이 없던 WIP9 머리에서도 같은 크기라 관문과 무관한 옛부터의 성질이다)")):          # Q11-1: 옛 `assertIn(REFERENCE, item)` 은 하나만 남아도 통과했다 — 각각 못박는다(WIP11: 셋에서 넷으로)
            self.assertIn(around, item, f"⑨ 의 '{place}' 에 참고 측정 표시가 있다")
        self.assertEqual(item.count(self.REFERENCE), 4, "⑨ 의 참고 측정 표시는 위 넷뿐이다 — 하나가 지워지고 다른 곳에 하나가 생겨도 빨개진다")
        self.assertRegex(item, r"풀어도 길어지지 않는 글의 새 최악: .*CPU 시간 약 [0-9.]+초에서 [0-9.]+초이며 200편이면 약 [0-9]+초에서 [0-9]+초이다", "합친 최악은 범위로 적는다")
        self.assertNotRegex(item, r"CPU 시간 약 0\.16초이며 200편이면 약 32초이다", "옛 한 숫자 문장이 ⑨ 에 돌아오지 않았다(정정 이력 ⑮의 (사) 에만 따옴표로 남는다)")
        over, full = PathologicalInputTest.EXPANDED_OVER_SECONDS, PathologicalInputTest.EXPANDED_FULL_SECONDS
        for clause in (f"풀면 늘어나는 글자로 풀어서 {q.MAX_EXPANDED_CHARS // 10_000}만 자까지 채운 글의 최악", "합친 최악(풀어서 늘어나는 글자로 채운 경우)은 내 글만 약", "다른 글 한 편 몫",
                       "시험이 지키는 것은 숫자가 아니라 모양과 느슨한 상한 둘", f"풀어서 한도를 넘는 글과 다른 글 한 편이 CPU 시간 {over:g}초 안", f"풀어서 한도까지 채운 최악(합친 최악 모양)이 {full:g}초 안",
                       "시험이 지키지 않는 것은 문장의 초 단위 숫자와 점검표 밖에서 같은 견주기를 부르는 길이다",
                       "알려진 한계: 점검표 밖에서 같은 `similarity.compare`(`check_pair` 포함)를 직접 부르는 곳(`service/naver_flow.py`·`service/previews.py`·`service/review.py`·`content/draft_plan.py`)은 이 관문을 지나지 않는다",
                       "`check/similarity` 가 한 번 견줄 때 두 글 합쳐 약 여덟 번 분량을 푸는 것의 근본 고침과 함께 후속이다", "그래서 부르는 쪽(AI-1c 화면)은 `assess` 를 화면 스레드 밖에서 부른다",
                       "내 글만 풀어도 안 늘어나는 글자로 채우면 모양에 따라 위 범위보다 길다: 10만 자에 가까운 한 덩이 코드 펜스 약"):
            self.assertIn(clause, item, clause)
        self.assertRegex(item, r"합친 최악\(풀어서 늘어나는 글자로 채운 경우\)은 내 글만 약 [0-9.]+초에서 [0-9.]+초에 다른 글 한 편 몫 약 [0-9.]+초에서 [0-9.]+초\(내 글이 보통이면 작고 같은 팽창 글이면 크다\)를 더해 한 편에 약 [0-9.]+초에서 [0-9.]+초이고 200편이면 몫만 약 [0-9]+초에서 [0-9]+초이다",
                         "합친 최악은 '풀어서 늘어나는 글자로 채운 경우' 라는 조건과 범위로 적는다(S11-4)")
        self.assertRegex(item, r"한 덩이 코드 펜스 약 [0-9.]+초에서 [0-9.]+초·번호 목록 약 [0-9.]+초에서 [0-9.]+초·소제목 줄만 이은 글 약 [0-9.]+초에서 [0-9.]+초\(다른 글 없이 — ",
                         "풀어도 안 늘어나는 내 글만의 참고 측정 셋(코드 펜스·번호 목록·소제목 줄)이 모양별 범위로 적혀 있다(S11-4)")
        self.assertNotIn("글마다 전체를 여덟 번", item, "옛 문장(S11-3)은 ⑮ 의 정정 이력에만 따옴표로 남는다")
        self.assertGreater(full, over, "두 상한의 크기 순서가 문장('2초 안'·'8초 안')과 같다")

    def test_the_row_item_15_part_sa_tells_the_expanded_limit_the_gate_the_boundary_error_the_reproductions_the_tag_and_list_limits_and_the_correction(self):
        """WIP10 ⑮의 (사) — 문장이 코드·시험과 같은 말을 한다: 굵은 결정 문장의 숫자('풀어서 N만 자')가 상수에서 파생한 값(`S.documented_limits().expanded`) · 관문의 모양(조각 크기를 코드에서 읽고 순진한 관문과 비교) · 조각 경계 오차(WIP11 정정: 양쪽 방향, 재현 숫자는 상수에서 파생, 옛 거짓 문장 둘은 정정 이력에만) ·
        재현과 새 최악 · 태그와 사용자 넣은 목록의 한계 · 정정 이력(옛 한 숫자 문장은 이 항목 안에서만 따옴표로 남는다).
        (WIP11 추가 2·3) 알갱이 글자와 전수 숫자는 `S.PIECE_SPLIT_FACTS` 에서 파생해(그 값이 실제 전수와 같은지는 `ExpandedLimitTest` 가 본다) 문서와 시험이 같은 값을 말한다. '참고 측정' 표시는 (사) 본문에 둘이고(관문 비용·사용자 목록 한계) 각각 앞뒤 글과 함께 못박으며 개수도 센다(Q D09)."""
        row, item = self.row(), self.item_15()
        limit, step = q.MAX_EXPANDED_CHARS, garbage.NFKC_CHUNK
        self.assertEqual(S.documented_limits().expanded, limit)
        self.assertEqual(limit, garbage.MAX_SCAN_CHARS)
        self.assertGreaterEqual(row.count(f"풀어서 {limit // 10_000}만 자"), 3, "숫자는 세 곳 이상에 같게 적혀 있다")
        boundaries, ten_thousands = -(-limit // step) - 1, limit // 10_000
        facts = S.PIECE_SPLIT_FACTS                                               # WIP11 추가 3: 알갱이 글자와 전수 숫자는 시험 입력 모음의 값에서 파생한다(그 값이 실제 전수와 같은지는 `ExpandedLimitTest` 가 본다)
        atoms = "·".join(f"U+{code_point:04X}" for code_point in facts.short)
        self.assertEqual((len(facts.short), facts.low, facts.high), (8, -1, 2), "알갱이는 여덟 글자이고 한 곳의 차이는 -1 에서 +2 다 — 문서가 '여덟' 이라 적는다")
        boundary_clauses = (                                                   # WIP11(S11-1): 조각 경계 오차 문장과 재현 숫자 — 숫자는 상수(한도·조각 크기)에서 파생해 문서만 또는 상수만 고치면 빨개진다
            f"풀어서 {ten_thousands}만 자 이하인 글은 원래 글 그대로 넘어가 판정이 한 글자도 안 달라진다(경계는 시험이 풀어서 정확히 {ten_thousands}만 자와 한 글자 더로 지킨다. 예외: 아래 조각 경계 오차 때문에 한도의 0.4% 안쪽에서는 어긋날 수 있다)",
            "조각 경계 오차(WIP11 정정, 독립 검증 S 의 S11-1): 조각으로 따로 푼 길이의 합은 한 번에 푼 길이와 양쪽으로 어긋난다",
            "합이 길어지는 쪽: 결합 글자나 한글 자모가 조각 경계에서 앞 글자와 합쳐지지 못하면", "경계마다 많게는 2글자 길다",
            "합이 짧아지는 쪽: 그리스 소문자 U+03B9·U+03C5 + U+0308 + 악센트(U+0301·U+0300·U+0342)는", "경계마다 1글자 짧다",
            f"이 부류는 분해된 그리스 ι·υ 이음(U+0308 뒤 악센트)이고 글자로는 {atoms} 여덟이며 마지막 결합 글자 앞에서 가를 때만 짧다",
            "다른 원리로 결합 글자 순서 바꿈도 같은 방향이다", "`I` + U+0308 + U+0301 을 가른 뒤 U+0323 을 잇는 글과 `h` + U+0302 를 가른 뒤 U+0331 을 잇는 글은 조각 합 2·한 번에 푼 길이 3 으로 이것도 1글자 짧다",
            f"모든 코드 포인트의 정준·호환 분해열 {facts.strings:,}개를 한 곳씩 쪼개 보니 조각 합이 짧은 곳은 위 여덟 글자의 한 곳씩뿐({-facts.low}글자)이고 긴 곳은 한글 음절 {facts.hangul:,}개를 포함한 {facts.long_chars:,}개 글자에서 많아야 {facts.high}글자였으며"
            "(전수 — 파이썬 3.12.0·유니코드 15.0.0 과 3.10.5·유니코드 13.0.0 에서 같고 시험이 같은 전수를 다시 한다)",
            "모든 자리에서도 짧은 쪽 1글자·긴 쪽 2글자를 넘지 않았다(호환 글자 수는 유니코드 판에 따라 다르다)",
            "독립 검증 S 의 열거도 같은 방향이었다: 시작 글자 하나에 결합 글자 둘을 붙인 글 전수(시작 글자 57종 774건)·결합 글자 셋을 붙인 약 2,130만 덩이(36,659건)·결합 글자 3개에서 6개를 섞은 무작위 50만 덩이(2,886건)에서 조각 합이 다른 건은 모두 1글자 짧은 쪽이었고 한글 자모는 따로 보았을 때 모두 반대 방향(조각 합이 더 긴 쪽)이었다",
            "이 한계는 열거한 공간의 측정이지 증명이 아니며 S 의 열거는 파이썬 3.12.0·유니코드 15.0.0 에서만 했다(3.10 은 유니코드 13.0.0 이라 열거가 다를 수 있고 새 유니코드 판이 글자를 더하면 이 문장이 낡을 수 있다)",
            f"정확히 아는 것은 경계 수(원문이 {ten_thousands}만 자 이하이면 `ceil({ten_thousands}만/{step}) - 1 = {boundaries}` 개)와 아래 두 재현뿐이고 경계마다 1글자·2글자는 증명하지 못했다",
            f"원문 {ten_thousands}만 자의 경계 {boundaries}개마다 U+03B9 + U+0308 을 앞 조각의 끝에, U+0301 을 뒤 조각의 첫머리에 걸고 풀면 두 글자가 되는 `ß` {boundaries}개를 더하면",
            f"한 번에 푼 길이 {limit + boundaries:,}·조각 합 {limit:,} 으로 통과해 한도를 {boundaries}자({boundaries / limit:.3%}) 넘고 운영 경로(`assess`)도 이 글을 막지 않고 읽는다",
            f"조각 합이 한 번에 푼 길이보다 짧아지는 가장 작은 글은 {step + 1}자(`a` {step - 2}개 뒤에 U+03B9 + U+0308 + U+0301, 경계 {step} 는 U+0308 뒤)로 조각 합 {step}·한 번에 푼 길이 {step + 1} 이고"
            f"(이 글만으로는 통과 예가 아니다 — 한도가 {step} 이면 원문 길이 {step + 1} 이 먼저 걸려 막히고 {step + 1} 이면 한 번에 푼 길이도 한도 이하다)",
            f"관문을 통과하는 가장 작은 예는 한도를 {step + 1} 으로 놓고 `a` {step - 3}개·`ß`·U+03B9·U+0308·U+0301 을 이은 원문 {step + 1}자로 조각 합 {step + 1}·한 번에 푼 길이 {step + 2} 이며",
            f"한글 U+1100 을 앞 조각의 끝에, U+1161 과 U+11A8 을 뒤 조각의 첫머리에 경계 {boundaries}개마다 걸고 `ß` 한 개를 더하면",
            f"`ß` 101개이면 {limit + 101:,} 과 {limit - boundaries + 101:,} 이고 — 시험 Q 의 재현과 같은 숫자이며 차이는 {boundaries} 인데 한도를 넘은 만큼은 101 이다",
            f"경계가 193개인 원문 {193 * step + 1:,}자에서 {194 * step:,}자 글의 최대는 193자다",
            f"한 번에 푼 길이 {limit - 2 * boundaries + 1:,}(한도 이하)인데 조각 합이 {limit + 1:,} 이라 넘는다고 한다(어긋남은 2 × {boundaries} = {2 * boundaries}자까지, 한도의 {2 * boundaries / limit:.2%} 밑)",
            f"관문 자체의 일은 원문이 {ten_thousands}만 자 이하일 때 조각 {boundaries + 1}개 이하를 푸는 것이고 그 뒤의 일은 한 번에 푼 길이에 비례하는데 그 길이가 한도를 넘는 것은 {boundaries}자({boundaries / limit:.1%})였다",
            "동작과 상수는 그대로다(한도에 여유를 두는 안은 숫자만 늘어 쓰지 않았다). 코드로 닫는 길(후속 제안)은 조각을 자를 곳 바로 뒤가 결합 글자나 한글 자모이면 그 이음이 끝날 때까지 자르는 곳을 미루는 것이다 — 실행 줄을 바꾸는 일이라 이 행의 문장이 아니라 새 결정으로 하고 이번에는 문장과 시험만 고쳤다",
            f"기존 판정: 풀어서 {ten_thousands}만 자 이하인 글은(조각 경계 오차를 일부러 만든 글은 빼고) 한 글자도 안 달라졌다",
        )
        for clause in (f"(사) **글을 NFKC·소문자로 풀어서 {limit // 10_000}만 자를 넘는 글은 읽지 않는다**(WIP10 — 독립 검증 S·Q 의 필수 지적, 동작 변경 하나)", "한도는 `MAX_EXPANDED_CHARS` 이고 값은 `garbage.MAX_SCAN_CHARS` 와 같은 상수에서 파생한다(숫자를 한 곳에만 둔다)",
                       "(`ﷺ` 한 자가 풀면 공백까지 18글자·`ﬃ` 3글자·`㌀` 4글자, 풀면 기호만 남는 `‴`·`⁗`·`⨌` 도)", "`check/similarity` 가 한 번 견줄 때 두 글 합쳐 약 여덟 번 분량(도입부를 채운 다른 글은 그보다 덜)을 푸는 탓에 시간이 풀린 길이에 비례해 늘었다(본문 전체를 한 번에 푸는 호출은 글마다 하나이고 나머지는 문단별 호출의 합이다",
                       "내 글(제목 또는 본문 — 결합 글자 이음을 `_trim_marks` 로 줄인 글로 잰다)이 풀어서 " + f"{limit // 10_000}만 자를 넘으면 원문을 그대로 두고 큰 글로 보아 분량(1)·제목(10)만 재고 나머지는 `재지 못함({q.REASON_TOO_LONG})`",
                       "다른 글은 제목·본문·도입부·태그를 붙인 글 가운데 하나라도 풀어서 " + f"{limit // 10_000}만 자를 넘으면(원문이 {limit // 10_000}만 자를 넘는 글도 — 결합 글자 이음을 줄인 뒤의 글이 기준이라 이음 때문에 원문이 길었던 글은 건너뛰지 않는다) 그 글만 건너뛰고 알림 `{q.NOTE_OTHERS_SKIPPED}` 를 단다",
                       f"풀어서 {limit // 10_000}만 자 이하인 글은 원래 글 그대로 넘어가 판정이 한 글자도 안 달라진다",
                       "한 번에 푸는 순진한 `len(normalize(…))` 관문은 `ﷺ` 9.9만 자에 약 3.1초에서 3.3초라 쓰지 않고", f"`NFKC_CHUNK`({step})자씩 NFKC·소문자로 풀어 센 합이 한도를 넘는 순간 멈춘다",
                       "기호와 공백을 빼지 않고 센다", *boundary_clauses,
                       "관문 비용(" + self.REFERENCE + "): 글 한 편에 몇 밀리초이고 한도를 넘는 글은 넘는 곳에서 멈춘다", "문단 100개×990자 `ﷺ`(정규화하면 약 148만 자)를 내 글과 다른 글 한 편에 주면 약 15초, 한 문단 9.9만 자는 약 48초, 내 글 제목만 9.9만 자는 약 25초였고 관문 뒤에는 각각 0.0초, 0.02초, 0.02초이다",
                       "다른 글의 태그는 붙여서 같은 관문에 건다(태그 5,000개 × `ﷺ` 20자는 전에는 한 편에 약 0.5초에서 0.6초를 더 썼고 이제는 건너뛴다)",
                       "태그 개수 자체와 사용자가 넣은 `must_include`·`core_keywords`·`user_sentences` 항목의 길이는 이 관문이 보지 않는다",
                       "더 쓴다 — " + self.REFERENCE + "이며 세 목록은 사용자가 넣는 말이라 이 갈래는 길이와 개수를 막지 않는다 — 알려진 한계이고 막는 관문을 더하는 일은 새 결정으로 한다)", "정정 이력(WIP10): WIP9 까지 ⑨ 와 머리말이 '한도 안의 최악' 이라고 적은 '다른 글 한 편에 약 0.16초이며 200편이면 약 32초' 는 풀어도 길어지지 않는 글에만 참이었고 풀면 늘어나는 글에는 거짓이었다"):
            self.assertIn(clause, item, clause)
        sa = item[item.index("(사) **글을 NFKC"):].split("정정 이력(WIP10)")[0]            # (사) 본문만 — (가)~(바) 의 같은 표시와 섞이지 않게(옛 `assertIn(REFERENCE, …(WIP10)[0])` 은 (라) 의 표시 때문에 (사) 의 표시가 다 지워져도 초록이었다)
        self.assertEqual(sa.count(self.REFERENCE), 2, "(사) 본문의 참고 측정 표시는 둘이다(관문 비용·사용자 목록 한계) — 앞뒤 글과 함께 각각 위에서 못박았다(Q D09)")
        self.assertRegex(sa, r"\(`ﷺ` 9\.9만 자짜리 항목 하나가 한 편에 약 [0-9.]+초를 더 쓰고 `user_sentences` 항목 하나\(`experience_given=True` 일 때\)는 약 [0-9.]+초에서 [0-9.]+초로 이 가운데 가장 크며 시간이 항목 길이의 제곱에 가깝게 늘어난다"
                                r"\(`user_sentences` 항목 하나는 19\.8만 자에 약 [0-9.]+초, `must_include` 항목 하나는 `ﷺ` 9\.9만 자에 약 [0-9.]+초에서 [0-9.]+초·19\.8만 자에 약 [0-9.]+초에서 [0-9.]+초\)",
                         "사용자 목록 항목의 시간은 항목 길이의 제곱에 가깝다는 모양과 두 크기(9.9만 자·19.8만 자)가 적혀 있다(S11-2)")
        outside = row.replace(item, "")
        self.assertNotIn("약 0.16초이며 200편이면 약 32초", outside, "틀렸던 옛 한 숫자 문장은 (사) 의 정정 이력에만 남는다")
        self.assertNotIn("순진한 `len(normalize(", outside)
        # 정정(WIP11, S11-1): 옛 단언 셋('조각 경계 오차: … 길어진다'·'조각 합이 더 작은 경우는 0개…'·'… 안전한 쪽으로만 틀린다')은 거짓(또는 반쪽)이라 새 문장 단언(위 `boundary_clauses`)으로 바꿨고, 옛 문장은 정정 이력(WIP11)에만 따옴표로 남는다.
        self.assertEqual(item.count("정정 이력(WIP11)"), 1)
        current, history = item.split("정정 이력(WIP11)")
        for old in ("조각 합이 더 작은 경우는 0개", "안전한 쪽으로만 틀린다", "조각 합은 한 번에 푼 길이보다 작지 않다"):
            self.assertNotIn(old, current, old)
            self.assertNotIn(old, outside, old)
        for quoted in ("'조각 합이 더 작은 경우는 0개였고 가장 큰 차이는 7글자(0.19%)였다'", "'한도 바로 밑 글이 경계에서 갈린 쌍 때문에 넘는다고 보일 수는 있으나 안전한 쪽으로만 틀린다'"):
            self.assertIn(quoted, history, "옛 거짓 문장은 정정 이력에만 따옴표로 남는다")
        self.assertIn("는 사실이 아니었다(독립 검증 S 의 S11-1)", history)
        self.assertIn("'`check/similarity` 가 글마다 전체를 여덟 번 푼다'", history, "S11-3 의 옛 문장은 정정 이력에만 따옴표로 남는다")
        self.assertNotIn("글마다 전체를 여덟 번", current)
        self.assertNotIn("글마다 전체를 여덟 번", outside)
        for fixed in ("한 번 견줄 때 두 글 합쳐 약 여덟 번 분량(본문 전체를 한 번에 푸는 호출은 글마다 하나)으로 고쳤고(S11-3)", "더했으며(S11-4)", "더했다(S11-2)", "조각 합이 짧아지는 글자는 모든 코드 포인트의 전수로 여덟이다(독립 검증 Q 의 전수를 같은 방법으로 다시 확인했다)",
                      "참고 측정 범위의 위쪽 끝은 재측정(시험 Q)이 3%에서 9% 넘어"):
            self.assertIn(fixed, history, fixed)
        doc = q._expanded_over.__doc__
        self.assertIn("조각 합은 한 번에 푼 길이와 양쪽으로 어긋난다(WIP11 정정)", doc)
        self.assertIn(f"경계가 최대 {boundaries}개라", doc)
        self.assertIn(f"한 번에 푼 길이가 한도를 최대 {boundaries}자(약 {boundaries / limit:.1%}) 넘고도 통과하는 글이 있고", doc)
        self.assertIn(f"최대 {2 * boundaries}자(2 × {boundaries}) 밑까지 있다", doc)
        for clause in (f"분해된 그리스 ι·υ 이음(U+0308 뒤 악센트 — 글자로는 {atoms} 여덟)이 경계에서 악센트와 갈리거나", "결합 글자 순서 바꿈(`I` + U+0308 + U+0301 뒤 U+0323 같은)이 경계 너머에서 일어나면 1글자를 덜 센다",
                       "경계마다 1글자·2글자는 열거한 공간의 측정이며 증명은 아니다: 모든 코드 포인트의 분해열 전수는 파이썬 3.12.0·유니코드 15.0.0 과 3.10.5·유니코드 13.0.0 에서 같다",
                       f"(조작한 글로 재현 — 조각 합이 더 짧은 가장 작은 글은 {step + 1}자, `a` {step - 2}개 뒤에 U+03B9 + U+0308 + U+0301 이며, 통과하는 가장 작은 예는 한도 {step + 1} 에 `a` {step - 3}개·`ß`·U+03B9 + U+0308 + U+0301 이다)"):
            self.assertIn(clause, doc, clause)                                  # 한 줄 안의 조각만 못박는다(설명글은 줄이 바뀐다)
        for old in ("작지 않다", "줄이기만 한다", "안전한 쪽으로만", "한 번에 푼 길이도 한도 이하다"):
            self.assertNotIn(old, doc, "`_expanded_over` 의 설명에 옛 거짓 문장이 돌아오지 않았다")

    def test_the_row_item_8_item_14_and_the_header_name_the_expanded_limit_and_the_header_says_what_the_tests_keep(self):
        """WIP10 — ⑧(길이 상한)의 한 문장·⑭ ⓖ(호출자가 알아야 할 동작 변경)·머리말의 '큰 글' 문단과 시간 문장이 풀어서 센 한도를 같은 말로 적는다. 머리말의 두 상한 숫자는 시험 상수에서 파생한다."""
        row, limit = self.row(), q.MAX_EXPANDED_CHARS // 10_000
        self.assertIn(f"이 상한은 원문 글자 수뿐 아니라 글을 NFKC·소문자로 풀어서 센 글자 수에도 같은 숫자로 걸린다 — 풀어서 {limit}만 자(`MAX_EXPANDED_CHARS`, ⑮의 (사))를 넘는 글은 `ﷺ` 처럼 원문이 한도 안이어도 같은 길로 읽지 않는다", row)
        self.assertIn(f"ⓖ 글을 NFKC·소문자로 풀어서 {limit}만 자를 넘는 글은 어느 칸이든 읽지 않는다(WIP10, ⑮의 (사))", self.item_14())
        self.assertIn(f"한 편도 견주지 못하면 숫자 칸 없이 `{q.REASON_NO_OTHER_POSTS}` 와 알림만 남는다", self.item_14())
        doc = q.__doc__
        over, full = PathologicalInputTest.EXPANDED_OVER_SECONDS, PathologicalInputTest.EXPANDED_FULL_SECONDS
        for clause in (f"NFKC·소문자로 풀어서 {limit}만 자(`MAX_EXPANDED_CHARS` — 같은 상수에서 파생한다", "`NFKC_CHUNK` 자씩 풀어 더하다가 한도를 넘으면 멈추며", "제목·본문·도입부·태그를 붙인 글 가운데 하나라도 넘으면 그 글만 건너뛴다",
                       f"풀어서 {limit}만 자까지 채운 글이면", self.REFERENCE, f"풀어서 한도를 넘는 글과 다른 글 한 편이 {over:g}초 안, 풀어서 한도까지 채운 최악이 {full:g}초 안",
                       "(그 길은 이 관문을 지나지 않는다 — D-1117 ⑨)", "정정 이력은 D-1117 ⑮"):
            self.assertIn(clause, doc, clause)
        self.assertRegex(doc, r"풀어도 길어지지 않는 글이면\(한 입력이 문단 모양·제목·글자 수 세 항을 다 키울 때\) 다른 글 한 편에 개발 PC 에서 CPU 시간 약 [0-9.]+초에서 [0-9.]+초이고 200편이면 약 [0-9]+초에서 [0-9]+초이며", "머리말의 합친 최악도 범위다")
        self.assertNotIn("CPU 시간 약 0.16초이고 200편이면 약 32초다", doc)
        for clause in ("`check/similarity` 가 한 번 견줄 때 두 글 합쳐 약 여덟 번 분량을 풀어서 시간이 풀린 길이에 비례해 늘기 때문이다", "둘 다 " + self.REFERENCE + "이며 같은 입력을 다시 재면 위쪽 끝이 3%에서 9% 더 나온 적이 있다",
                       "— " + self.REFERENCE + "이며 관문이 없던 WIP9 머리에서도 같은 크기라 관문과 무관한 옛부터의 성질이다)"):
            self.assertIn(clause, doc, clause)                                  # 참고 측정 표시 둘을 각각 앞뒤 글과 함께(S11-4 · 하나만 지워도 빨개진다)
        self.assertEqual(doc.count(self.REFERENCE), 2, "머리말의 참고 측정 표시는 둘이다")
        self.assertRegex(doc, rf"풀면 늘어나는 글자로 풀어서 {limit}만 자까지 채운 글이면 내 글만 약 [0-9.]+초에서 [0-9.]+초에 다른 글 한 편 몫 약 [0-9.]+초에서 [0-9.]+초를 더해 약 [0-9.]+초에서 [0-9.]+초이고 200편이면 몫만 약 [0-9]+초에서 [0-9]+초다",
                         "머리말의 풀어서 늘어나는 글자로 채운 경우도 범위다")
        self.assertRegex(doc, r"모양에 따라 더 길다\(10만 자에 가까운 한 덩이 코드 펜스 약 [0-9.]+초에서 [0-9.]+초·번호 목록 약 [0-9.]+초에서 [0-9.]+초·소제목 줄만 이은 글 약 [0-9.]+초에서 [0-9.]+초 — ",
                         "머리말에도 풀어도 안 늘어나는 내 글만의 참고 측정 셋이 모양별 범위로 있다(S11-4)")
        self.assertNotIn("글마다 전체를 여덟 번", doc)

    def item_14(self):
        """결정 행의 ⑭(호출자가 알아야 할 동작 변경) 한 항목의 글 — 뒤에 ⑮ 가 붙은 뒤로는 ⑮ 앞에서 끊는다."""
        row = self.row()
        start = row.index(" ⑭ 호출자가 알아야 할 동작 변경")
        return row[start:].split(" | ")[0].split(" ⑮ ")[0]

    def item_15(self):
        """결정 행의 ⑮(비교 항의 제한과 소제목 정규식, WIP9) 한 항목의 글."""
        row = self.row()
        self.assertEqual(row.count(" ⑮ "), 1)
        return row[row.index(" ⑮ "):].split(" | ")[0]

    def test_the_row_item_15_says_the_title_cut_the_honest_limits_the_unwired_unknown_reason_the_rewritten_regular_expression_and_the_correction_history(self):
        """WIP9 ⑮ — 문장이 코드·시험과 같은 말을 한다: (가) 제목은 정규화한 앞 N자(한도는 상수에서 파생)·정렬 열쇠는 전체 제목 (나) 정직한 한계 둘 (다) '아직 어떤 관문에도 연결돼 있지 않다' — 짝 시험이 `SourceRulesTest` 에 있다 (라) `_ATX` 를 선형으로 고침, 동작은 그대로
        (마) 정정 이력 — 틀렸던 옛 문장은 이 항목 안에서만 따옴표로 남고 행의 다른 곳에는 없다 (바) 자르기와 건너뛰기의 순서."""
        row, item = self.row(), self.item_15()
        limit, title_limit = q.MAX_PARAGRAPHS_COMPARED, q.MAX_TITLE_COMPARED_CHARS
        for clause in (f"(가) **비슷함(9)이 견주는 제목은 정규화(NFKC·소문자·공백과 기호 빼기)한 뒤의 앞 {title_limit}자다**(`MAX_TITLE_COMPARED_CHARS`, 내 글·다른 글의 제목 모두)", "(`_comparable_key`)는 전체 제목을 그대로 쓴다",
                       f"정규화한 제목이 {title_limit}자 이하이면 제목을 그대로 넘겨 판정이 한 글자도 안 달라지고", f"날것 앞 {title_limit}자를 자르지 않는 이유는 합자 같은 글자가 정규화로 늘어나 한도를 새기 때문이다", f"이유가 하나 더 있다: 정규화한 글을 견주기가 한 번 더 정규화하면 기호로 떨어져 있던 한글 자모(`가(\u11a8가` 꼴)가 합쳐져 드물게 달라지므로 정규화한 길이가 한도 이하인 제목은 정규화한 글이 아니라 원래 제목을 넘긴다",
                       "모두 짧아지기만 했으며 늘어난 것은 0개", f"정규화한 길이가 {title_limit}자 이하인 제목은 자르지 않고 그대로 견준다",
                       f"(나) 정직한 한계: 정규화한 제목이 {title_limit}자를 넘는 두 글은 앞 {title_limit}자만 견주므로 앞 {title_limit}자가 같고 그 뒤만 다른 긴 제목 둘은 같은 제목처럼 보일 수 있다",
                       f"빈 줄로 가른 항목이 많은 긴 안내글은 문단이 {limit}개를 넘어 비슷함(9)이 `재지 못함({q.REASON_TOO_LONG})` 이 될 수 있다",
                       f"(다) `재지 못함({q.REASON_TOO_LONG})`(과 건너뜀 알림)은 아직 어떤 관문에도 연결돼 있지 않다(AI-1c 가 붙기 전)", "`ui/core/quality_text.py` 하나뿐이고", "짝 시험이 이 집합을 못박아",
                       "(라) **소제목 줄 정규식(`_ATX`)을 선형 시간으로 고쳤다 — 동작은 그대로**", "`_atx_text`", "참고 측정(CPU 시간·PC 부하에 따라 달라짐)", "(시험이 작은 알파벳 전수로 옛 정규식과 맞대 본다)",
                       "옛 한 줄 정규식은 소제목 줄 안의 긴 공백에서 글자 수의 제곱 시간이었다",
                       "(마) 정정 이력(WIP9)", "WIP7·WIP8 이 '비슷함(9)만 빼면 점검표의 시간은 글 길이에 선형' 이라 쓴 것도", "되풀이 입력에서는 세제곱에 가깝고 한 편에 한도",
                       f"(바) 순서: 다른 글이 `MAX_OTHER_POSTS` 편을 넘으면 먼저 최근 그만큼으로 자르고(알림 `{q.NOTE_OTHERS_TRIMMED}`) 그 안에서 문단이 한도를 넘는 글을 건너뛴다(알림 `{q.NOTE_OTHERS_SKIPPED}`)"):
            self.assertIn(clause, item, clause)
        for old in (r"'비슷함\(9\)만은 문단 수의 제곱'", r"'한도 [0-9,]+개에서 약 50초에서 80초'", r"'한도 [0-9,]+개에서 약 6초에서 22초'"):
            self.assertRegex(item, old)
        outside = row.replace(item, "")
        for old in ("약 6초에서 22초", "약 50초에서 80초", "문단 수의 제곱"):
            self.assertNotIn(old, outside, "틀렸던 옛 문장은 ⑮ 의 정정 이력에만 남는다")
        self.assertIn("아직 어떤 관문에도 연결돼 있지 않다(AI-1c 가 붙기 전)", q.__doc__)
        for clause in ("정규화한 제목이 `MAX_TITLE_COMPARED_CHARS` 자를 넘는 두 글은 앞부분만 견주므로 앞이 같고 뒤만 다른 긴 제목 둘은 같은 제목처럼 보일 수 있고",
                       "빈 줄로 가른 항목이 많은 긴 안내글은 문단이 한도를 넘어 `재지 못함(TOO_LONG)` 이 될 수 있다"):
            self.assertIn(clause, q.__doc__, "머리말도 결정 행과 같은 정직한 한계 둘을 적는다")
        self.assertIn("정규화한 길이가 `MAX_TITLE_COMPARED_CHARS` 자 이하인 제목은 자르지 않고 원래 제목 그대로 견준다", q.__doc__)
        source = SOURCE.read_text(encoding="utf-8")
        self.assertNotIn("정규화한 글은 다시 정규화해도 같다", row + source, "S9-8 — 다시 정규화하면 달라질 수 있어(자모) 이 문장은 사실이 아니다")
        self.assertIn("기호로 떨어져 있던 한글 자모(`가(\u11a8가` 꼴)가 합쳐져 드물게 달라지므로(길이는 줄 뿐 늘지 않는다", source)

    def test_the_row_says_a_symbol_only_paragraph_is_counted_and_a_skipped_post_takes_a_place_in_the_window_of_recent_posts(self):
        """WIP9 S9-5·S9-6 — ⑨ 의 두 문장: (S9-5) 기호만 있는 문단도 점검표는 한 문단으로 세므로 견주기가 실제로 보는 문단보다 먼저 건너뛸 수 있다(보수적) — 공백만 있는 조각은 세지 않는다 (S9-6) 건너뛴 글도 '최근 200편 창' 자리를 차지한다(세 경우).
        숫자는 상수에서 파생하고 동작은 `SimilarLimitsTest` 가 견주기 호출 수·견줌/건너뜀 수로 못박는다."""
        row, window = self.row(), q.MAX_OTHER_POSTS
        for clause in ("기호만 있는 문단(`...` 같은)도 점검표는 한 문단으로 세므로 견주기가 실제로 보는 문단보다 먼저 건너뛸 수 있다 — 보수적이고 안전한 쪽이다", "공백만 있는 조각은 세지 않는다, 시험이 견주기 호출 수로 못박는다",
                       f"건너뛴 글도 '최근 {window}편 창' 자리를 차지한다", f"다른 글이 {window + 1}편이고 가장 최근 한 편의 문단이 한도를 넘으면 견준 글은 {window - 1}편·건너뛴 글은 1편이고",
                       f"가장 오래된 한 편이 그렇다면 그 글은 자르기에서 먼저 빠져 견준 글은 {window}편이며",
                       f"창 안이 모두 문단이 한도를 넘는 글이면 창 밖에 짧은 글이 있어도 비슷함(9)은 `재지 못함({q.REASON_NO_OTHER_POSTS})` 이다"):
            self.assertIn(clause, row, clause)

    def test_the_row_says_the_heading_fix_lane_changes_the_test_and_the_numbers_together(self):
        """WIP9 Q9-6 — 계획된 소제목 불일치 고치기 갈래가 들어가면 `DraftHeadingFactsTest.counted()`(운영 경로로 세는 값)를 쓰는 시험과 ⑦ 의 숫자가 함께 빨개진다 — 의도된 묶음이라고 ⑦ 끝에 적었다(고치는 갈래가 둘을 같이 고친다)."""
        sentence = "그 고침 갈래가 시험(`DraftHeadingFactsTest.counted()` — 운영 경로로 세는 값)과 이 ⑦ 의 숫자를 같이 고친다(고침이 들어가면 둘이 함께 빨개지는 것이 의도다)."
        self.assertIn("그때까지 `headings_many` 의 등급은 '경고' 그대로 둔다(정직한 값). " + sentence, self.row())
        self.assertTrue(callable(DraftHeadingFactsTest.counted))

    def test_the_row_lists_what_changed_for_callers_and_every_listed_shape_is_really_refused_with_the_fixed_message(self):
        """WIP8 D-3(S 새 참고 6) — ⑭ ⓑ 가 적은 '전에 받던 모양' 목록이 코드가 실제로 거절하는 것과 같다: 목록의 항목이 시험의 표와 같은 말이고 순서까지 같으며(항목을 더하거나 빼면 빨개진다), 항목마다 실제 입력을 넣어 고정 문구 `ValueError` 를
        확인한다(입력한 글은 되풀이하지 않는다)."""
        item = self.item_14()
        good = similarity.Comparable("다른 글", S.paragraph(2), date="2026-10-01")
        report = q.assess("제목", S.markdown(3))

        def other(**changes):
            return lambda: q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=(dataclasses.replace(good, **changes),)))

        def profiled(value):
            return lambda: q.assess("제목", S.markdown(3), profile=value)

        def hinted(value):
            return lambda: q.shortfall_order(report, include_hints=value)

        def dated(value):
            return lambda: q.assess("제목", S.markdown(3), materials=q.Materials(today=value, season_months=(12,)))

        fixed_other, fixed_profile, fixed_hints, fixed_today = "other_posts 의 항목은 Comparable 이어야 한다", "profile 은 프로필 객체나 None 이어야 한다", "include_hints 는 참/거짓이어야 한다", "today 는 날짜(YYYY-MM-DD)여야 한다"
        table = {
            "견줄 다른 글의 제목이나 도입부가 `None`": (fixed_other, [other(title=None), other(intro=None)]),
            "견줄 다른 글의 본문이나 날짜가 글이 아님(`None`·정수)": (fixed_other, [other(body=None), other(body=5), other(date=None), other(date=20261001)]),
            "견줄 다른 글의 태그가 글 하나": (fixed_other, [other(tags="태그"), other(tags=S.CANARY_USER)]),
            "견줄 다른 글의 태그나 이미지에 글이 아닌 항목(정수 등)": (fixed_other, [other(tags=(5,)), other(images=(5,)), other(images=[S.CANARY_USER, 5])]),
            "프로필이 정수·글·사전": (fixed_profile, [profiled(3), profiled("프로필"), profiled(S.CANARY_USER), profiled({"min_chars": 100})]),
            "`include_hints` 가 참/거짓이 아님": (fixed_hints, [hinted("네"), hinted(1), hinted(S.CANARY_USER)]),
            "오늘 날짜가 `20261203` 이나 `2026-W49-4` 같은 모양": (fixed_today, [dated("20261203"), dated("2026-W49-4")]),
        }
        listed = item.split("(WIP7): ", 1)[1].split(" ⓒ ", 1)[0].rstrip(". ").split(" / ")
        self.assertEqual(listed, list(table), "문서의 목록과 시험의 표가 같은 말·같은 차례여야 한다")
        for phrase, (message, calls) in table.items():
            for number, call in enumerate(calls):
                with self.subTest(shape=phrase, number=number):
                    with self.assertRaises(ValueError) as caught:
                        call()
                    self.assertEqual(str(caught.exception), message)
                    self.assertNotIn("카나리아", str(caught.exception))
        self.assertIn("전에 조용히 받거나 원시 `TypeError` 가 새던 모양이 이제 고정 문구 `ValueError`(입력한 글은 담지 않는다)다(WIP7)", item)

    def test_the_row_says_the_four_tables_are_read_only_and_how_to_copy_them_and_it_is_so(self):
        """WIP8 D-3 ⓐ — 표 넷은 읽기 전용 `MappingProxyType`: 읽기·`in`·`items`·`get`·`len`·`dict(표)` 복사는 되고, 대입·삭제는 `TypeError`, `update` 같은 바꾸는 메서드는 아예 없어 `AttributeError`, `json.dumps`·`copy.deepcopy`·`pickle` 은 `TypeError` 다(문서가 적은 그대로 — WIP9 S9-4:
        '쓰려 하면 TypeError' 는 메서드(`update` 등)에는 틀렸다)."""
        item = self.item_14()
        self.assertIn("읽기·`in`·`items`·`get`·`len` 은 그대로 되고 복사는 `dict(표)` 로 하며, 대입·삭제는 `TypeError`(`update` 등 메서드는 `AttributeError`)이고 `json.dumps`·`copy.deepcopy`·`pickle` 도 `TypeError` 다", item)
        self.assertNotIn("쓰려 하면 `TypeError`", item)
        for name in ("AI_HELP", "METRIC_KEYS", "MODE_METRIC", "REDUCE_ONLY_SIGNALS"):
            table = getattr(q, name)
            with self.subTest(table=name):
                self.assertIn("`" + name + "`", item)
                self.assertIsInstance(table, MappingProxyType)
                key = next(iter(table))
                self.assertIn(key, table)
                self.assertEqual((len(table), table.get(key), dict(table.items())), (len(dict(table)), dict(table)[key], dict(table)))
                copied = dict(table)
                copied["새 열쇠"] = 1                                          # 복사본은 고칠 수 있고 표는 그대로다
                self.assertNotIn("새 열쇠", table)
                with self.assertRaises(TypeError):
                    table["새 열쇠"] = 1
                with self.assertRaises(TypeError):
                    del table[key]
                with self.assertRaises(AttributeError):
                    table.update({})
                for dump in (json.dumps, copy.deepcopy, pickle.dumps):
                    with self.assertRaises(TypeError, msg=dump.__name__):
                        dump(table)

    def test_the_row_says_the_today_text_has_one_shape_and_the_date_of_another_post_is_not_checked_for_shape(self):
        """WIP8 D-3 ⓒ — 오늘 날짜는 글이면 `YYYY-MM-DD` 한 모양(날짜 객체는 그대로)이고 견줄 다른 글의 날짜 칸은 글이기만 하면 모양을 따지지 않는다(정렬 열쇠로만 쓴다) — 문서가 적은 그대로."""
        item = self.item_14()
        self.assertIn("오늘 날짜(`Materials.today`)는 글이면 `YYYY-MM-DD` 한 모양이다(날짜 객체는 그대로 된다", item)
        self.assertIn("(날짜 객체는 그대로 된다 — 파이썬 판마다 달리 받던 모양을 접었다)", item)
        self.assertIn("견줄 다른 글의 날짜 칸은 글이기만 하면 되고 모양은 따지지 않는다", item)
        for value in ("2026-12-03", datetime.date(2026, 12, 3)):
            q.assess("제목", S.markdown(3), materials=q.Materials(today=value, season_months=(12,)))
        for text in ("20261203", "아무 글", "2026-W49-4", ""):
            with self.subTest(date=text):
                post = similarity.Comparable("다른 글", S.paragraph(2), date=text)
                self.assertEqual(q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=(post,))).result(q.SIMILAR).measure("compared"), 1)

    def test_the_row_says_the_two_real_callers_build_other_posts_the_shape_checks_accept_and_they_do(self):
        """WIP8 D-3 ⓓ — `Comparable.from_package` 와 `draft_plan.compare_plans` 가 실제로 만드는 견줄 글은 글과 튜플이라 칸 모양 검사를 그대로 지나가 점검표가 견준다(문서가 '영향이 없다' 고 적은 그대로)."""
        from chanceblog_desktop.content import draft_plan
        from chanceblog_desktop.content.candidates import Candidate
        from chanceblog_desktop.content.profiles import POST_TYPES, NaverProfile
        from chanceblog_desktop.render import naver
        self.assertIn("실제 호출자인 `Comparable.from_package` 와 `draft_plan` 의 `compare_plans` 는 글과 튜플로 만들어 영향이 없다", self.item_14())
        first_profile = NaverProfile("naver_a", "블로그 에이", "https://blog.naver.com/exampleaaa")
        second_profile = NaverProfile("naver_b", "블로그 비", "https://blog.naver.com/examplebbb")
        package = naver.build_package(first_profile, title="시험 제목", body=S.markdown(3), tags=("생활", "정보"))
        built = [similarity.Comparable.from_package(package, date="2026-12-03")]
        candidate = Candidate.new("겨울 보일러 점검 순서", "보일러 점검", ("naver_a", "naver_b"), sub_keywords=("보일러 청소",), post_type=POST_TYPES[0], now="2026-11-02T03:00:00Z")
        plans = [draft_plan.build_plan(candidate, profile, None, today="2026-11-03") for profile in (first_profile, second_profile)]
        real = similarity.compare

        def spy(first, second, thresholds):
            built.extend((first, second))
            return real(first, second, thresholds)

        with mock.patch.object(similarity, "compare", spy):
            draft_plan.compare_plans(*plans)
        self.assertEqual(len(built), 3)
        for post in built:
            with self.subTest(title=post.title[:8]):
                self.assertTrue(isinstance(post.tags, tuple) and isinstance(post.images, tuple) and all(isinstance(value, str) for value in (post.title, post.body, post.intro, post.date)))
                item = q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=(post,))).result(q.SIMILAR)
                self.assertEqual((item.state != UNKNOWN, item.measure("compared")), (True, 1))

    def test_the_row_says_the_profile_value_shape_is_not_checked_and_lists_the_new_paragraph_limit(self):
        """WIP8 D-3 ⓔ·ⓕ — 프로필 칸 값의 모양은 보지 않아 이름 맞는 속성에 엉뚱한 값이 있으면 원시 오류가 그 값을 되풀이할 수 있다(머리말과 같은 말)·비슷함(9)의 문단 한도가 ⓕ 에 적혀 코드 상수와 같다."""
        item = self.item_14()
        self.assertIn("ⓔ 프로필 칸 값의 모양은 보지 않는다 — 이름 맞는 속성에 엉뚱한 값이 들어 있으면 원시 오류가 그 값을 되풀이할 수 있다(설정 값이며 글 문장은 아니다, 머리말에도 적었다).", item)
        self.assertRegex(item, rf"ⓕ 비슷함\(9\)은 문단이 {q.MAX_PARAGRAPHS_COMPARED}개를 넘는 글을 견주지 않고\(⑨, [^)]*\) 제목은 정규화한 앞 {q.MAX_TITLE_COMPARED_CHARS}자만 견준다\(⑮, WIP9\)\.")
        with self.assertRaises(ValueError) as caught:
            q.assess("제목", S.markdown(3), profile=S.profile(min_chars=S.CANARY_USER))
        self.assertIn("카나리아", str(caught.exception))                       # 문서가 '되풀이할 수 있다' 고 한 그대로(원시 `int()` 오류가 값을 담는다)

    def test_the_row_states_the_lenient_user_fact_limit_and_the_code_behaves_that_way(self):
        """WIP8 N-4(Q N-4·DM15) — ④ 의 '너그러운 쪽으로 틀리는 한계' 문장이 거짓이 되지 않게: 문장이 든 예시 넷을 문장에서 뽑아 실제로 넣어 본다(본문에 없으면 빠졌다 하고, 더 긴 숫자·낱말 속에 들어 있으면 들어 있다고 본다)."""
        row = self.row()
        begin = row.index("반대로 접은 글 안에 부분 문자열로 들어 있기만 해도 반영으로 세므로")
        sentence = row[begin:row.index("너그러운 쪽으로 틀리는 한계이고", begin)]
        self.assertIn("너그러운 쪽으로 틀리는 한계이고, 이 모양은 시험이 못박아 두었다(숫자 앞자리나 낱말 앞뒤 글자를 보도록 고치면 시험을 의식적으로 바꾸게 된다)", row)
        pairs = re.findall(r"'([^']+)' [은는] '([^']+)' 안에", sentence)
        self.assertEqual(len(pairs), 4)
        for fact, longer in pairs:
            with self.subTest(fact=fact, longer=longer):
                materials = q.Materials(must_include=(fact,))
                absent = q.assess("제목", S.paragraph(2) + "\n\n" + S.paragraph(2, 9), materials=materials).result(q.USER_FACTS)
                found = q.assess("제목", S.paragraph(2) + "\n\n" + longer + "\n\n" + S.paragraph(2, 9), materials=materials).result(q.USER_FACTS)
                self.assertEqual((absent.state, found.state), (LACKING, OK))

    def test_the_row_names_which_existing_tests_were_touched_and_those_files_exist(self):
        """WIP8 N-4(Q N-4·DM13) — ⑩ 의 괄호('기존 시험은 사진 정리 허용 목록 시험 둘에 한 줄씩 더한 것과 ⑫ 에 적은 문서 시험 고침뿐이다')가 옛 문장으로 돌아가지 않게 문장과 ⑫ 의 같은 파일 이름을 못박는다."""
        row = self.row()
        self.assertIn("(기존 시험은 사진 정리 허용 목록 시험 둘에 한 줄씩 더한 것과 ⑫ 에 적은 문서 시험 `tests/test_ai_writing_docs.py` 고침뿐이다)", row)
        self.assertNotIn("(사진 정리 허용 목록 시험 둘에 한 줄씩만 더했다)", row)
        self.assertTrue((ROOT / "tests" / "test_ai_writing_docs.py").is_file())
        self.assertIn("`tests/test_ai_writing_docs.py`", row[row.index("⑫ 병합 때 고친 문서"):row.index("⑬ 화면 갈래(AI-1c)에 넘기는 것")])


class SourceRulesTest(unittest.TestCase):
    """`content/quality.py` 의 소스 규칙 — 층(content 는 service·ui·topics·render·publish 를 가져오지 않는다)·시계·무작위·파일·접속 없음·기준 숫자 리터럴 복제 0."""

    ALLOWED_IMPORTS = {"__future__", "re", "unicodedata", "collections.abc", "dataclasses", "datetime", "types", "typing"}
    FORBIDDEN_LAYERS = ("service", "ui", "topics", "render", "publish", "net", "app", "assist")
    # 표(모듈 맨 위 대문자 상수)에 적어도 되는 정수 — 이름과 값을 한 쌍씩 못박는다. 이 모듈이 **새로 정하는** 숫자의 전부이고(결정 D-1117), 프로필·게이트·검사 모듈의 기준 숫자는 하나도 없다.
    TABLE_NUMBERS = {
        "LENGTH": {1, 16},                                      # 지표 번호 1에서 15(range 의 끝)
        "METRICS": {1, 16},
        "INTRO_TABLE": {2, 50} | set(range(1, 17)),             # 도입부 표 — 첫 문단 최소 글자 50·키워드 앞 문장 수 2·상투구 번호 1에서 16
        "MAX_OTHER_POSTS": {200}, "MAX_PARAGRAPHS_COMPARED": {S.documented_limits().paragraphs}, "MAX_TITLE_COMPARED_CHARS": {S.documented_limits().title}, "MAX_USER_SENTENCES": {200},     # 두 한도는 결정 행 D-1117 이 적은 숫자(시험에 또 적지 않는다)
        "LEAK_RULES_MARKDOWN_OK": {15, 16},                     # AI 흘림 표(AI-4)의 줄 번호 — 마크다운 정상 서식인 두 줄(번호는 시험이 표에서 다시 대 본다)
        "MIN_OWN_POSTS": {2}, "MAX_VALUE_TEXT": {40}, "MONTHS_PER_YEAR": {12}, "PERMILLE": {1000},
        "MAX_MARK_RUN": {30},                                   # 결합 글자 연속 상한 — 유니코드 스트림 안전 형식의 한도
    }
    CODE_NUMBERS = {0, 1, 2, 3}                                 # 함수·클래스 안에 직접 적어도 되는 정수 — 세기 시작·개수 비교·순위(0에서 3)·단계 이름 뿐이다. 4 이상은 표로 올린다
    CLOCK_AND_IO_CALLS = ("today", "now", "utcnow", "fromtimestamp", "monotonic", "perf_counter", "random", "randint", "choice", "shuffle", "sample", "getrandbits", "urlopen", "connect", "read_text", "write_text", "read_bytes",
                          "write_bytes", "getenv")

    def tree(self):
        return ast.parse(SOURCE.read_text(encoding="utf-8"))

    def numbers(self, node):
        return {item.value for item in ast.walk(node) if isinstance(item, ast.Constant) and isinstance(item.value, (int, float)) and not isinstance(item.value, bool)}

    def test_the_imports_are_the_allowed_ones_and_no_other_layer_is_reached(self):
        tree = self.tree()
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                modules.add(("." * node.level) + (node.module or "") if node.level else node.module)
        stdlib = {name for name in modules if not name.startswith(".")}
        self.assertEqual(stdlib, self.ALLOWED_IMPORTS)
        relative = {name for name in modules if name.startswith(".")}
        self.assertTrue(relative <= {"..check", "..security", ".", ".model", ".photo_manifest"}, relative)
        for name in relative:
            for layer in self.FORBIDDEN_LAYERS:
                self.assertFalse(name.lstrip(".").startswith(layer), name)

    def test_the_security_package_is_imported_lazily_inside_a_function(self):
        tree = self.tree()
        top = [node for node in tree.body if isinstance(node, ast.ImportFrom) and node.level and (node.module or "").startswith("security")]
        self.assertEqual(top, [])
        nested = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level == 2 and node.module == "security"]
        self.assertEqual(len(nested), 1)

    def test_there_is_no_clock_randomness_file_network_or_printing(self):
        tree = self.tree()
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        self.assertEqual(names & {"open", "print", "input", "exec", "eval", "compile", "__import__", "globals", "locals", "time", "random", "os", "sys", "logging", "socket", "pathlib", "subprocess", "json"}, set())
        calls = [ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in self.CLOCK_AND_IO_CALLS]
        self.assertEqual(calls, [])
        self.assertEqual([node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and node.attr in ("environ", "argv", "stdout", "stderr", "stdin")], [])
        source = SOURCE.read_text(encoding="utf-8")
        self.assertNotRegex(source, r"(?i)https?://|www[.]")
        self.assertNotIn(chr(0x7E), source)

    def test_the_module_level_values_are_immutable_except_the_four_named_tables(self):
        """(이름은 옛 허용에서 왔고 id 를 지키려고 그대로 둔다 — WIP7 R2 로 이제 넷도 예외가 아니다.) 모듈 맨 위에 가변 글자 그대로(목록·사전·집합)로 놓인 값이 하나도 없고, 표 넷은 `MappingProxyType` 로 감싼 읽기 전용이다."""
        tree = self.tree()
        mutable = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
        for node in tree.body:
            if isinstance(node, ast.Assign):
                self.assertNotIsInstance(node.value, mutable, [target.id for target in node.targets if isinstance(target, ast.Name)])
        wrapped = {target.id for node in tree.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "MappingProxyType"
                   for target in node.targets if isinstance(target, ast.Name)}
        self.assertEqual(wrapped, {"AI_HELP", "METRIC_KEYS", "MODE_METRIC", "REDUCE_ONLY_SIGNALS"})

    def test_the_four_tables_are_read_only_mappings_that_refuse_writes_and_every_reader_still_reads_them(self):
        """WIP7 R2 — 맨 위의 표 넷은 `MappingProxyType` 이라 대입·삭제는 TypeError 이고 바꾸는 메서드(`update` 등)는 없다(WIP9 S9-4). 읽는 쪽(값 비교·`in`·`items`·`get`)은 그대로 된다."""
        for name, expected_type in (("AI_HELP", str), ("METRIC_KEYS", str), ("MODE_METRIC", int), ("REDUCE_ONLY_SIGNALS", tuple)):
            table = getattr(q, name)
            with self.subTest(table=name):
                self.assertIsInstance(table, MappingProxyType)
                key = next(iter(table))
                with self.assertRaises(TypeError):
                    table[key] = None
                with self.assertRaises(TypeError):
                    table["새 열쇠"] = None
                with self.assertRaises(TypeError):
                    del table[key]
                for method in ("update", "pop", "popitem", "clear", "setdefault"):
                    self.assertFalse(hasattr(table, method), method)
                self.assertEqual(table, dict(table))
                self.assertIn(key, table)
                self.assertTrue(all(isinstance(value, expected_type) for value in table.values()))
                self.assertEqual(table.get(key), table[key])

    def test_the_module_text_says_what_is_true_about_state(self):
        """WIP7 R2 — 머리말이 '전역 상태가 없고' 라던 말은 거짓이었다(표 넷이 바꿀 수 있는 사전이었고 첫 호출 때 보안 모듈을 읽는다). 지금 머리말이 말하는 것이 코드와 같다."""
        doc = q.__doc__
        self.assertIn("실행 중 바뀌는 상태가 없다(첫 호출 때 보안 모듈을 한 번 읽는다)", doc)
        self.assertNotIn("전역 상태", doc)
        self.assertIn("읽기 전용(`MappingProxyType`)", doc)
        for name in ("AI_HELP", "METRIC_KEYS", "MODE_METRIC", "REDUCE_ONLY_SIGNALS"):
            self.assertIn("`" + name + "`", doc, name)

    def test_the_module_text_says_the_profile_values_are_not_shape_checked_and_that_is_what_happens(self):
        """WIP8 D-2(S 새 참고 4) — 머리말의 '틀리면 ValueError(고정 문구 …)' 에 한 줄: 프로필 칸 값의 모양은 보지 않는다. 이름 맞는 속성에 엉뚱한 값이 들어 있으면 원시 오류(`int()` 의 ValueError)가 그 값을 되풀이할 수 있다(설정 값이며 글 문장은 아니다) —
        동작은 바꾸지 않았고 머리말이 그 사실을 말한다. 이름이 하나도 안 맞는 객체는 고정 문구 ValueError 다."""
        sentence = "프로필 칸 값의 모양은 보지 않는다: 이름 맞는 속성에 엉뚱한 값이 들어 있으면 원시 오류가 그 값을 되풀이할 수 있다(설정 값이며 글 문장은 아니다)"
        self.assertIn(sentence, q.__doc__)
        self.assertIn("글 내용 때문에 예외가 나지 않는다", q.__doc__)
        with self.assertRaises(ValueError) as caught:
            q.assess("제목", S.markdown(3), profile=S.profile(min_chars=S.CANARY_USER))
        self.assertIn("카나리아", str(caught.exception))
        self.assertNotEqual(str(caught.exception), "profile 은 프로필 객체나 None 이어야 한다")
        with self.assertRaises(ValueError) as fixed:
            q.assess("제목", S.markdown(3), profile=type("NoFields", (), {"name": S.CANARY_USER})())
        self.assertEqual(str(fixed.exception), "profile 은 프로필 객체나 None 이어야 한다")

    def test_the_whole_numbers_written_in_the_tables_are_exactly_the_decided_ones(self):
        tree = self.tree()
        found = {}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                numbers = {value for value in self.numbers(node) if isinstance(value, int)}
                if numbers:
                    first = node.targets[0]
                    name = (first.elts[0] if isinstance(first, ast.Tuple) else first).id
                    if name.startswith("_") and numbers <= self.CODE_NUMBERS:          # 한도에 1 을 더해 '넘는 길이' 를 만드는 정규식 — 코드 속 작은 수와 같은 취급
                        continue
                    found[name] = numbers
        self.assertEqual(found, self.TABLE_NUMBERS)

    def test_the_code_itself_only_writes_small_whole_numbers_and_never_a_float(self):
        tree = self.tree()
        in_code = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                in_code |= self.numbers(node)
        self.assertEqual({value for value in in_code if not isinstance(value, int)}, set())
        self.assertEqual(in_code - self.CODE_NUMBERS, set())

    def test_every_constant_read_from_another_module_is_read_not_copied(self):
        source = SOURCE.read_text(encoding="utf-8")
        for needle in ("profile_value(", "_draft.LOW_CHARS", "_garbage.MAX_SCAN_CHARS", "_style.MIN_SENTENCES", "_style.MIN_CHARS", "_rules.REPLY_LIMIT_MAX", "_rules.MAX_WHITESPACE_RUN", "_claims.MIN_FLAT", "MAX_TITLE",
                       "_rules.structure_problems(", "_rules.leak_hits(", "_rules.title_ban_hits(", "_garbage.scan(", "_similarity.compare("):
            self.assertIn(needle, source, needle)
        for name in ("min_chars", "max_chars", "max_title_chars", "paragraph_max_chars", "subheading_min", "subheading_max"):
            self.assertRegex(source, rf'profile_number\("{name}"\)|profile_value\(profile, "{name}"\)', name)

    def test_the_new_tables_this_module_decides_are_pinned(self):
        limits = S.documented_limits()
        self.assertEqual((q.MAX_OTHER_POSTS, q.MAX_PARAGRAPHS_COMPARED, q.MAX_TITLE_COMPARED_CHARS, q.MAX_USER_SENTENCES, q.MIN_OWN_POSTS, q.MAX_VALUE_TEXT, q.MONTHS_PER_YEAR, q.PERMILLE, q.MAX_MARK_RUN),
                         (200, limits.paragraphs, limits.title, 200, 2, 40, 12, 1000, 30))
        self.assertEqual(q.PRIVACY_DETECTORS, ("scan_secrets", "named_secret_spans", "looks_secret", "personal_number_problem"))
        self.assertEqual((q.INTRO_TABLE.min_chars, q.INTRO_TABLE.keyword_sentences, len(q.INTRO_TABLE.cliches)), (50, 2, 16))
        self.assertEqual([number for number, _phrase in q.INTRO_TABLE.cliches], list(range(1, 17)))
        for _number, phrase in q.INTRO_TABLE.cliches:
            self.assertEqual(phrase, "".join(ch for ch in phrase if ch.isalnum()).casefold(), phrase)
        self.assertEqual(len({phrase for _number, phrase in q.INTRO_TABLE.cliches}), 16)
        self.assertEqual(q.LEAK_RULES_MARKDOWN_OK, (15, 16))
        self.assertEqual([rules.AI_LEAK_RULES[number - 1].number for number in q.LEAK_RULES_MARKDOWN_OK], [15, 16])

    def test_the_expanded_limit_is_read_from_the_scan_limit_and_the_chunk_size_from_the_scan_module_and_neither_is_copied(self):
        """WIP10 — 풀어서 센 한도는 `garbage.MAX_SCAN_CHARS` 에서 파생하고(숫자를 소스·문서·시험 세 곳에 따로 두지 않는다) 관문의 조각 크기는 `garbage.NFKC_CHUNK` 를 읽는다(복사하지 않는다)."""
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIs(q.MAX_EXPANDED_CHARS, garbage.MAX_SCAN_CHARS)
        self.assertRegex(source, r"(?m)^MAX_EXPANDED_CHARS = _garbage\.MAX_SCAN_CHARS\b")
        self.assertIn("_garbage.NFKC_CHUNK", source)
        self.assertIn("MAX_EXPANDED_CHARS", q.__all__)

    CALLERS = {"content/draft_plan.py", "content/quality.py", "service/naver_flow.py", "service/previews.py", "service/review.py"}

    def test_the_places_that_call_the_similarity_comparison_directly_are_the_four_the_row_names_plus_the_sheet(self):
        """D-1117 ⑨ 의 알려진 한계('점검표 밖에서 같은 `similarity.compare`(`check_pair` 포함)를 직접 부르는 곳은 이 관문을 지나지 않는다')가 사실인 동안만 참인 문장이다 — `src` 전체에서 그 둘을 부르는 모듈의 집합을 못박는다
        (직접 부르는 곳: `service/naver_flow.py`·`service/previews.py`·`service/review.py`·`content/draft_plan.py`, 그리고 관문을 지나는 `content/quality.py` 자신). **의도적 못**: 새 호출 지점이 생기면 이 시험이 빨개지고 그때 ⑨ 의 문장과 이 집합을 다시 쓴다.
        '부르는 곳' 은 호출(`similarity.compare(…)`·`similarity.check_pair(…)`, 또는 `from … import compare` 로 들여온 이름의 호출)이 있는 모듈이다 — 패키지 `check/__init__.py` 처럼 이름을 다시 내보내기만 하는 곳은 부르는 곳이 아니다.
        (WIP11, Q11-2·S11-5(a) — 변이 Q X01·X02·S 26) **별칭을 푼다**: 모듈을 `from … import similarity as sim`·`import … similarity as sim`·`import a.b.similarity`(점 이름으로 부름)로 들여오거나 함수를 `from … import compare as cmp` 로 들여와도 같은 호출로 센다 — 옛 시험은 `similarity`·`_similarity` 이름만 보아 다른 이름으로 들여온 새 호출 지점을 놓쳤다.
        아직 못 보는 것(의도적 못 — 기록만, 동작은 그대로): 대입으로 만든 별칭(`sim = similarity`)·`getattr(similarity, 'compare')(…)`·`importlib` 로 들여온 모듈·`from … import *`·호출하지 않고 값으로 넘기는 참조(`map(similarity.compare, …)`).
        그래서 '다섯' 은 문서가 이름 붙인 넷 + 점검표 자신이고 이 시험이 아는 만큼만 참이다(별칭을 푸는 부분은 `test_the_caller_scan_resolves_import_aliases_of_the_module_and_of_the_two_functions` 가 고정 입력으로 따로 못박는다)."""
        source_root = ROOT / "src" / "chanceblog_desktop"
        callers = set()
        for path in sorted(source_root.rglob("*.py")):
            relative = path.relative_to(source_root).as_posix()
            if relative == "check/similarity.py":
                continue                                                        # 정의한 곳(`check_pair` 가 `compare` 를 부른다)
            text = path.read_text(encoding="utf-8")
            if "compare" not in text and "check_pair" not in text:
                continue                                                        # 이름이 아예 없는 모듈은 구문 트리를 만들지 않는다(소스 전체를 훑는 시험의 시간)
            if self.similarity_call_in(text):
                callers.add(relative)
        self.assertEqual(callers, self.CALLERS)

    @staticmethod
    def similarity_call_in(text):
        """파이썬 소스 `text` 에 `similarity.compare`·`similarity.check_pair` 호출이 있는가 — 들여온 이름의 별칭을 푼다(WIP11, Q11-2·S11-5(a)). 위 시험과 아래 고정 입력 시험이 같이 쓴다."""
        tree = ast.parse(text)
        imported, modules = set(), {"similarity", "_similarity"}                # 호출하는 이름(`from … import compare as X`)과 모듈 이름(`from … import similarity as X`·`import …similarity as X`)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name in ("compare", "check_pair") and (node.module or "").split(".")[-1] in ("similarity", "check"):
                        imported.add(alias.asname or alias.name)
                    elif alias.name == "similarity":
                        modules.add(alias.asname or alias.name)
            elif isinstance(node, ast.Import):
                modules |= {alias.asname or alias.name for alias in node.names if alias.name.split(".")[-1] == "similarity"}

        def dotted(node):                                                       # `a.b.c` 꼴이면 'a.b.c', 아니면 None
            parts = []
            while isinstance(node, ast.Attribute):
                parts.append(node.attr)
                node = node.value
            return ".".join([node.id] + parts[::-1]) if isinstance(node, ast.Name) else None
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr in ("compare", "check_pair"):
                owner = dotted(func.value)
                if owner is not None and (owner in modules or owner.split(".")[-1] == "similarity"):
                    return True
            elif isinstance(func, ast.Name) and func.id in imported:
                return True
        return False

    def test_the_caller_scan_resolves_import_aliases_of_the_module_and_of_the_two_functions(self):
        """WIP11(Q11-2·S11-5(a), 변이 Q X01·X02·S 26) — 소스 훑기(`similarity_call_in`)가 다른 이름으로 들여온 호출도 부르는 곳으로 센다: 모듈 별칭·상대 가져오기 별칭·점 이름 가져오기(별칭 있음·없음)·함수 별칭·함수 그대로,
        그리고 부르는 곳이 아닌 둘(이름만 다시 내보내기·딴 객체의 `compare`)은 세지 않는다. 고정 입력이라 이 시험이 빨개지면 별칭을 푸는 부분이 고장난 것이다(위 훑기는 지금 소스에 새 호출 지점이 없으면 초록이라 이 고장을 못 본다)."""
        cases = (
            ("모듈 별칭", "from chanceblog_desktop.check import similarity as sim\n\ndef f(a, b):\n    return sim.compare(a, b)\n", True),
            ("상대 가져오기 별칭(check_pair)", "from ..check import similarity as _sim\n\ndef f(a, b):\n    return _sim.check_pair(a, b)\n", True),
            ("점 이름 가져오기 별칭", "import chanceblog_desktop.check.similarity as simmod\n\ndef f(a, b):\n    return simmod.compare(a, b)\n", True),
            ("점 이름 가져오기(별칭 없음)", "import chanceblog_desktop.check.similarity\n\ndef f(a, b):\n    return chanceblog_desktop.check.similarity.compare(a, b)\n", True),
            ("함수 별칭", "from chanceblog_desktop.check.similarity import compare as cmp\n\ndef f(a, b):\n    return cmp(a, b)\n", True),
            ("함수 그대로", "from chanceblog_desktop.check.similarity import check_pair\n\ndef f(a, b):\n    return check_pair(a, b)\n", True),
            ("모듈 이름 그대로", "from ..check import similarity\n\ndef f(a, b):\n    return similarity.compare(a, b)\n", True),
            ("이름만 다시 내보내기", "from .similarity import compare, check_pair\n__all__ = ['compare', 'check_pair']\n", False),
            ("딴 객체의 compare", "def f(a, b):\n    return a.compare(b)\n", False),
        )
        for label, text, expected in cases:
            self.assertEqual(self.similarity_call_in(text), expected, label)

    def test_the_public_list_is_exactly_the_names_defined_without_an_underscore(self):
        tree = self.tree()
        listed = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets))
        self.assertEqual(len(listed), len(set(listed)))
        defined = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                defined.add(node.name)
            elif isinstance(node, ast.Assign):
                defined |= {item.id for target in node.targets for item in ast.walk(target) if isinstance(item, ast.Name)}
        public = {name for name in defined if not name.startswith("_")} - {"__all__"}
        self.assertEqual(set(listed), public)
        for name in listed:
            self.assertTrue(hasattr(q, name), name)
        for name in ("assess", "compare", "shortfall_order", "mode_availability", "QualityReport", "MetricResult", "Materials", "Comparison", "ModeAvailability", "AI_HELP", "SHORTFALL_ORDER", "INTRO_TABLE", "LENGTH", "AI_NOTICE", "MAX_TITLE_COMPARED_CHARS",
                     "REASON_EMPTY", "REASON_NO_SLOT", "NOTE_HEADINGS_ESTIMATED", "NOTE_TITLE_NOT_SCANNED", "MODE_REASON_NO_SHORTFALL", "SIG_LENGTH_LOW", "SIG_LOCAL_PATH", "MAX_EXPANDED_CHARS"):
            self.assertIn(name, listed, name)

    # 이 시험이 보지 않는 것(S10-4·Q10-4 — 기록만, 동작은 그대로): 묶음 반복 `(…*)+` 꼴(`_RULE` 의 `(?:[ \t]*\1){2,}` 가 그런 꼴인데 S 가 10만 자 되풀이에서 선형임을 쟀다)과, 정규식을 변수에 담아 `re.compile(변수)` 로 부르는 경우(첫 인자가 글 리터럴일 때만 본다 — 변수에 담은 정규식도 이 시험이 못 본다)
    def test_no_regular_expression_of_the_module_repeats_lazily_without_a_bound(self):
        """WIP9(D-1117 ⑮ (라)) — `.*?` 처럼 제한 없는 느긋한 반복(`*?`·`+?`) 뒤에 선택 묶음이나 끝 맞춤이 오면 줄 안 긴 공백에서 글자 수의 제곱 시간이 된다(옛 `_ATX` 가 그랬다). 소스의 모든 정규식(`re.` 로 부르는 글)에 그런 반복이 없다 — `{0,N}?` 처럼 제한이 있는 것만 쓴다."""
        found = 0
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "re" and node.args:
                pattern = ast.unparse(node.args[0])
                found += 1
                self.assertIsNone(re.search(r"[*+]\?", pattern), pattern)
        self.assertGreaterEqual(found, 10, "정규식을 하나도 못 찾았다 — 시험이 비어 있다")

    def test_only_the_screen_text_table_imports_the_sheet_so_nothing_gates_on_the_unknown_reasons_yet(self):
        """D-1117 ⑮ (다)·머리말의 '재지 못함(TOO_LONG)은 아직 어떤 관문에도 연결돼 있지 않다(AI-1c 가 붙기 전)' 는 사실인 동안만 참인 문장이다 — `src` 에서 `content.quality` 를 가져오는 모듈의 집합을 못박는다(점검표 결과를 읽어 승인·올리기를 막는 코드는 없다).
        **의도적 못**: AI-1c 가 점검표를 관문에 붙이면 이 시험이 빨개지고, 그때 결정 행·머리말의 그 문장을 사실에 맞게 다시 쓰고 이 집합을 고친다.
        **의도적 갱신(AI-1c WIP 9)**: AI-1c 는 점검표를 화면 카드에 읽어 보이려고 어댑터 둘(`ui/assist_adapter.py` 가 재고 `ui/assist_plan.py` 가 보완 항목으로 잇는다)을 더했다 — 관문(승인·올리기·저장을 막는 곳)에 붙인 것이 아니다. 그래서 집합은 세 파일로 늘었고
        (단언은 그대로 집합 하나를 못박는다) 같은 힘의 둘째 단언을 더했다: 모든 가져오는 곳이 화면 층(`ui/`) 안에 있다 — 서비스·글 흐름·발행 쪽 어느 소스도 점검표를 가져오지 않으니 점검표 결과(재지 못함 포함)로 막는 코드는 없다.
        옛 문장 '(AI-1c 가 붙기 전)' 은 확정 행의 결정 칸이라 글자를 고치지 않고 같은 행의 상태 칸이 D-1139 ③ 으로 덮는다(`tests/test_ai_writing_docs.py` 의 COVERED_DECISION_SENTENCES)."""
        source_root = ROOT / "src" / "chanceblog_desktop"
        target = "chanceblog_desktop.content.quality"
        importers = set()
        for path in sorted(source_root.rglob("*.py")):
            relative = path.relative_to(source_root)
            package = ".".join(("chanceblog_desktop",) + relative.parent.parts)
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        parts = package.split(".")
                        base = ".".join(parts[:len(parts) - (node.level - 1)] + ([node.module] if node.module else []))
                    else:
                        base = node.module or ""
                    modules = [base] + [base + "." + alias.name for alias in node.names]
                if target in modules:
                    importers.add(relative.as_posix())
        importers.discard("content/quality.py")
        self.assertEqual(importers, {"ui/assist_adapter.py", "ui/assist_plan.py", "ui/core/quality_text.py"})
        self.assertEqual([name for name in sorted(importers) if not name.startswith("ui/")], [],
                         "점검표를 가져오는 곳은 모두 화면 층(ui/) 안이어야 한다 — 서비스·글 흐름·발행 쪽이 가져오면 점검표 결과(재지 못함 포함)로 막는 관문이 생겼다는 뜻이라 D-1117 ⑮ (다)·머리말의 문장을 다시 쓴다")

    def test_importing_the_module_pulls_in_no_forbidden_layer_and_no_qt(self):
        import os
        import subprocess
        import sys
        code = ("import sys\nimport chanceblog_desktop.content.quality\nlayers = %r\n"
                "bad = [name for name in sys.modules if name.split('.')[0] in ('PySide6', 'PyQt5', 'PyQt6') or any(name == 'chanceblog_desktop.' + layer or name.startswith('chanceblog_desktop.' + layer + '.') for layer in layers)]\n"
                "print(','.join(sorted(bad)))\n") % (self.FORBIDDEN_LAYERS,)
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True, env=env, timeout=180, cwd=str(ROOT))
        self.assertEqual(done.returncode, 0, done.stderr[-400:])
        self.assertEqual(done.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
