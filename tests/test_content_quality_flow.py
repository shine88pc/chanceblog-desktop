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
import dataclasses
import random
import re
import time
import unittest
from pathlib import Path
from unittest import mock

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
        with mock.patch.dict(q.AI_HELP, {q.LENGTH: q.AI_NO}):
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
        with mock.patch.dict(q.AI_HELP, {2: q.AI_NO}):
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
        with mock.patch.object(q, "SHORTFALL_ORDER", (13, 2)), mock.patch.dict(q.AI_HELP, {12: q.AI_YES, 9: q.AI_YES}):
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
        with mock.patch.dict(q.AI_HELP, {q.LENGTH: q.AI_NO}):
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
    """아주 긴 글·병적 입력 — 한계 안에서 시간이 글 길이에 선형이고 예외 없이 끝난다. AI-4 의 길이 상한을 **그대로 재사용하지 않는다**(결정 D-1117): 점검표는 글을 막지 않고 읽으므로,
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

    def test_a_very_long_whitespace_run_is_read_without_the_quadratic_leak_table_cost(self):
        body = S.paragraph(3) + " " * 90_000 + "\n죄송합니다. 다시 쓸게요"
        report = self.run_all(body)
        self.assertEqual(report.result(q.AI_LEAK).signals, ("leak-05",))

    def test_many_headings_and_many_paragraphs_do_not_make_the_similarity_step_quadratic(self):
        others = tuple(similarity.Comparable(f"다른 {n}", "\n\n".join("나" * (n + 1) for _ in range(900))) for n in range(5))
        started = time.perf_counter()
        report = q.assess("제목", "\n\n".join("가" * (n % 9 + 1) for n in range(900)), materials=q.Materials(other_posts=others))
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
        self.assertEqual((q.MAX_OTHER_POSTS, q.MAX_PARAGRAPHS_COMPARED, q.MAX_USER_SENTENCES), (200, 1000, 200))
        self.assertLess(q.MAX_MARK_RUN, rules.REPLY_LIMIT_MAX)
        self.assertLess(rules.REPLY_LIMIT_MAX, self.LIMIT)
        self.assertEqual(q.LEAK_RULES_MARKDOWN_OK, (15, 16))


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


class SourceRulesTest(unittest.TestCase):
    """`content/quality.py` 의 소스 규칙 — 층(content 는 service·ui·topics·render·publish 를 가져오지 않는다)·시계·무작위·파일·접속 없음·기준 숫자 리터럴 복제 0."""

    ALLOWED_IMPORTS = {"__future__", "re", "unicodedata", "collections.abc", "dataclasses", "datetime", "typing"}
    FORBIDDEN_LAYERS = ("service", "ui", "topics", "render", "publish", "net", "app", "assist")
    # 표(모듈 맨 위 대문자 상수)에 적어도 되는 정수 — 이름과 값을 한 쌍씩 못박는다. 이 모듈이 **새로 정하는** 숫자의 전부이고(결정 D-1117), 프로필·게이트·검사 모듈의 기준 숫자는 하나도 없다.
    TABLE_NUMBERS = {
        "LENGTH": {1, 16},                                      # 지표 번호 1에서 15(range 의 끝)
        "METRICS": {1, 16},
        "INTRO_TABLE": {2, 50} | set(range(1, 17)),             # 도입부 표 — 첫 문단 최소 글자 50·키워드 앞 문장 수 2·상투구 번호 1에서 16
        "MAX_OTHER_POSTS": {200}, "MAX_PARAGRAPHS_COMPARED": {1000}, "MAX_USER_SENTENCES": {200},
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
        tree = self.tree()
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
                names = [target.id for target in node.targets if isinstance(target, ast.Name)]
                self.assertTrue(all(name in ("AI_HELP", "METRIC_KEYS", "MODE_METRIC", "REDUCE_ONLY_SIGNALS") for name in names), names)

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
        self.assertEqual((q.MAX_OTHER_POSTS, q.MAX_PARAGRAPHS_COMPARED, q.MAX_USER_SENTENCES, q.MIN_OWN_POSTS, q.MAX_VALUE_TEXT, q.MONTHS_PER_YEAR, q.PERMILLE, q.MAX_MARK_RUN), (200, 1000, 200, 2, 40, 12, 1000, 30))
        self.assertEqual(q.PRIVACY_DETECTORS, ("scan_secrets", "named_secret_spans", "looks_secret", "personal_number_problem"))
        self.assertEqual((q.INTRO_TABLE.min_chars, q.INTRO_TABLE.keyword_sentences, len(q.INTRO_TABLE.cliches)), (50, 2, 16))
        self.assertEqual([number for number, _phrase in q.INTRO_TABLE.cliches], list(range(1, 17)))
        for _number, phrase in q.INTRO_TABLE.cliches:
            self.assertEqual(phrase, "".join(ch for ch in phrase if ch.isalnum()).casefold(), phrase)
        self.assertEqual(len({phrase for _number, phrase in q.INTRO_TABLE.cliches}), 16)
        self.assertEqual(q.LEAK_RULES_MARKDOWN_OK, (15, 16))
        self.assertEqual([rules.AI_LEAK_RULES[number - 1].number for number in q.LEAK_RULES_MARKDOWN_OK], [15, 16])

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
        for name in ("assess", "compare", "shortfall_order", "mode_availability", "QualityReport", "MetricResult", "Materials", "Comparison", "ModeAvailability", "AI_HELP", "SHORTFALL_ORDER", "INTRO_TABLE", "LENGTH", "AI_NOTICE",
                     "REASON_EMPTY", "REASON_NO_SLOT", "NOTE_HEADINGS_ESTIMATED", "NOTE_TITLE_NOT_SCANNED", "MODE_REASON_NO_SHORTFALL", "SIG_LENGTH_LOW", "SIG_LOCAL_PATH"):
            self.assertIn(name, listed, name)


if __name__ == "__main__":
    unittest.main()
