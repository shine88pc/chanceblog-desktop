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
import json
import random
import re
import time
import unicodedata
import unittest
from pathlib import Path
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

    def spent(self, make, size, repeats=3, **kwargs):
        body = make(size)
        best = None
        for _ in range(repeats):
            started = time.perf_counter()
            q.assess("제목", body, **kwargs)
            elapsed = time.perf_counter() - started
            best = elapsed if best is None else min(best, elapsed)
        return best

    def assert_roughly_linear(self, make, **kwargs):
        """입력을 두 배로 하면 시간은 약 두 배다 — 네 배를 넘으면 어느 규칙이 제곱이다(소음을 감안해 넉넉하게)."""
        small, large = self.spent(make, 20_000, **kwargs), self.spent(make, 40_000, **kwargs)
        self.assertLess(large, max(small, 0.05) * 4, f"{small:.3f}s → {large:.3f}s")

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

    def test_a_very_long_whitespace_run_is_read_without_the_quadratic_leak_table_cost(self):
        body = S.paragraph(3) + " " * 90_000 + "\n죄송합니다. 다시 쓸게요"
        report = self.run_all(body)
        self.assertEqual(report.result(q.AI_LEAK).signals, ("leak-05",))

    LOOSE_SECONDS = 8.0                      # 가드 없이 AI-4 의 찾기 함수를 부르면 아래 입력들이 20초 안팎이다 — 가드가 빠지면 잡히고 느린 PC 에서는 흔들리지 않는 느슨한 안전망

    def test_the_two_inputs_that_made_the_other_lane_tables_quadratic_are_read_in_linear_time_through_the_sheet(self):
        """AI-4 검증이 잰 사실: 줄바꿈이 길게 이어진 글(x 줄바꿈 n개 y)은 두 배마다 약 4배(4.8만 개에 19.7초), 표 11번 `[대상` 되풀이도 두 배마다 약 4배 — 점검표는 가드를 지켜 읽는다."""
        flood_lines, flood_brackets = "x" + "\n" * 48_000 + "y", "[대상" * 24_000
        cases = (("줄바꿈 이음", "제목", flood_lines), ("대괄호 되풀이", "제목", flood_brackets), ("제목의 줄바꿈 이음", flood_lines, S.markdown(3)), ("제목의 대괄호 되풀이", flood_brackets, S.markdown(3)),
                 ("한도 위 줄바꿈 이음 반복", "제목", ("x" + "\n" * 300) * 300), ("한도 딱 맞는 줄바꿈 이음 반복", "제목", ("x" + "\n" * rules.MAX_WHITESPACE_RUN) * 400))
        for name, title, body in cases:
            for kind in (NAVER, PAGES):
                with self.subTest(shape=name, kind=kind):
                    started = time.perf_counter()
                    report = q.assess(title, body, kind=kind)
                    elapsed = time.perf_counter() - started
                    self.assertLess(elapsed, self.LOOSE_SECONDS, f"{elapsed:.1f}초")
                    self.assertEqual(len(report.results), 15)
                    self.assertNotEqual(report.result(q.AI_LEAK).state, UNKNOWN)

    def test_a_flood_of_characters_that_grow_when_normalized_is_read_in_linear_time_too(self):
        """합자(한 글자가 열여덟 글자로 풀린다)를 읽을 길이 한도까지 채운 글 — 풀린 뒤 길이는 한도를 넘을 수 있어도 선형이다."""
        started = time.perf_counter()
        report = q.assess("제목", "ﷺ" * rules.REPLY_LIMIT_MAX + "\n죄송합니다. 다시 쓸게요")
        self.assertLess(time.perf_counter() - started, self.LOOSE_SECONDS)
        self.assertEqual(report.result(q.AI_LEAK).signals, ("leak-05",))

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
        """앱이 만든 초안에 새 어림 규칙(도입부 셋·단정)이나 분량이 걸리면 거짓 경고다 — 5가지 글 종류 × 주제 셋 = 15편을 재 본다(60편 실측: 첫 문단 64자에서 79자·분량 1,880자에서 1,939자, 걸린 것 0).
        구조(2)는 소제목이 7개에서 8개라 프로필 기본(3개에서 5개)보다 많다는 기존 `draft_body` 검사와 같은 경고만 나오고, 그 경고는 AI 도움을 켜지 않는다."""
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

    def test_no_test_of_this_lane_reads_the_document_that_lives_only_on_another_branch(self):
        needle = "AI_QUALITY" + ".md"
        for path in sorted(ROOT.joinpath("tests").glob("test_content_quality_*.py")) + [ROOT / "tests" / "test_ui_quality_text.py", ROOT / "tests" / "quality_samples.py"]:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"[\"'/]" + re.escape(needle) + r"[\"']", text), path.name)
            self.assertIsNone(re.search(r"(read_text|open|Path)\([^)]*AI_QUALITY", text), path.name)

    def test_the_generated_index_lists_the_row(self):
        index = (ROOT / "docs" / "DECISIONS_INDEX.md").read_text(encoding="utf-8")
        self.assertIn("D-1117", index)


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
