"""AI 글쓰기 길의 '점검표 → 보완 항목' 접착제 시험 — `ui/assist_plan.py` (AI-1c). Qt·파일·접속이 없다.

점검표 결과(`content/quality.py` 의 `QualityReport`)를 손으로 만든 값으로 바꿔 가며(진짜 `assist/request.py`·`content/quality.py` 를 쓴다) 지키는 것:
  · 항목의 칸 값은 점검표가 잰 값에서만 온다 — 기준 값을 못 읽었거나 요청서가 받는 범위를 벗어나면 항목을 **만들지 않는다**(경계: 부족 1글자·딱 맞음·초과, 글자 수 칸·문단 상한 40–2000·제목 상한 10–200).
  · 만든 항목은 늘 요청서 만들기(`build_request`)가 받는다(만들었다가 요청서가 '보완 항목 값' 으로 거절하게 두지 않는다).
  · 자동 방식은 `shortfall_order` 차례에서 요청서가 줄로 만들 수 있는 지표(분량·구조·도입부·제목)만 고르고, 개별 방식은 그 지표 하나이며, 못 만드는 쪽은 이유 글이 있다.
  · '고칠 곳 없음' 은 둘이다 — 부족이 전혀 없으면 `NOTHING_TO_IMPROVE`(바꾸지 않는 기존 문장), 부족은 있으나 AI 가 고칠 수 있는 것이 없으면 `assist_nothing_fixable`(MUST 14).
  · 못 잰 지표는 '충분' 이 되지 않는다. 카드 값은 15줄이고 줄마다 문장이 있으며 점검표 표 넷은 `dict` 로 복사해 쓴다(MUST 13).
모든 글은 지어낸 예시다.
"""
import copy
import json
import unittest

from chanceblog_desktop.assist import messages as messages
from chanceblog_desktop.assist import request as req
from chanceblog_desktop.content import quality as q
from chanceblog_desktop.content import quality_rules as rules
from chanceblog_desktop.ui import assist_plan as plan
from chanceblog_desktop.ui.core import quality_text as qt
from chanceblog_desktop.ui.core.text import T

LENGTH_BASIS = (("profile.min_chars", 1800), ("profile.max_chars", 20000), ("draft_body.LOW_CHARS", 1500))
STRUCTURE_BASIS = (("profile.paragraph_max_chars", 180), ("profile.subheading_min", 3))


def result(metric, state=q.STATE_OK, *, signals=(), measured=(), basis=(), reason="", notes=(), level=None, gap=None):
    """점검표 지표 결과 하나 — 부족이면 단계 경고·거리 1, 재지 못함이면 이유를 준다(`MetricResult` 의 모양 검사를 그대로 통과해야 한다)."""
    if level is None:
        level = q.LEVEL_WARN if state == q.STATE_LACKING else q.LEVEL_NONE
    if gap is None:
        gap = 1 if state in (q.STATE_LACKING, q.STATE_HINT) else 0
    return q.MetricResult(metric, state, level, reason, gap, tuple(signals), tuple(q.Value(*item) for item in measured), tuple(q.Value(*item) for item in basis), tuple(notes))


def report_of(overrides=None, kind=q.KIND_NAVER):
    """모두 '충분' 인 점검표에 `overrides`({지표 번호: 결과})를 덮은 것 — 분량·구조 줄에는 기준 값(`LENGTH_BASIS`·`STRUCTURE_BASIS`)과 잰 값이 들어 있다."""
    base = {metric: result(metric) for metric in q.METRICS}
    base[q.LENGTH] = result(q.LENGTH, measured=(("chars", 2500),), basis=LENGTH_BASIS)
    base[q.STRUCTURE] = result(q.STRUCTURE, measured=(("headings", 5),), basis=STRUCTURE_BASIS)
    base.update(overrides or {})
    return q.QualityReport(kind, tuple(base[metric] for metric in q.METRICS))


def short_length(chars=1000, basis=LENGTH_BASIS):
    return result(q.LENGTH, q.STATE_LACKING, signals=(q.SIG_LENGTH_LOW,), measured=(("chars", chars),), basis=basis)


def few_headings(measured=1, basis=STRUCTURE_BASIS):
    return result(q.STRUCTURE, q.STATE_LACKING, signals=(rules.STRUCT_HEADINGS_FEW,), measured=(("headings", measured),), basis=basis)


def long_title(basis=(("profile.max_title_chars", 60),)):
    return result(q.TITLE, q.STATE_LACKING, signals=(q.SIG_TITLE_LONG,), measured=(("title_chars", 80),), basis=basis)


def weak_intro(state=q.STATE_LACKING):
    return result(q.INTRO, state, signals=(q.SIG_INTRO_SHORT,))


def accepted(items, headings=("소제목 하나",)):
    """요청서 만들기가 이 항목들을 받는가 — 받으면 `Request`, 거절하면 `Refusal`."""
    pieces = [req.PostInfo(topic="시험 주제", keywords=("시험 키워드",)), req.Structure(headings=tuple(headings)), req.Improvements(tuple(items))]
    return req.build_request(pieces, local_paths=(), safety_stop=False)


class LengthItemTest(unittest.TestCase):
    def test_every_value_comes_from_the_report(self):
        item = plan.item_for(report_of({q.LENGTH: short_length(1000)}), q.LENGTH, headings=("가", "나"))
        self.assertEqual((item.kind, item.metric, item.measured, item.target_low, item.target_high, item.add, item.paragraph_max, item.headings),
                         (req.IMP_LENGTH, "length", 1000, 1800, 20000, 800, 180, ("가", "나")))

    def test_the_floor_is_the_larger_of_the_profile_minimum_and_the_draft_goal(self):
        item = plan.item_for(report_of({q.LENGTH: short_length(1000, (("profile.min_chars", 1200), ("profile.max_chars", 20000), ("draft_body.LOW_CHARS", 1500)))}), q.LENGTH)
        self.assertEqual((item.target_low, item.add), (1500, 500))

    def test_one_char_short_makes_an_item_and_exactly_enough_or_more_does_not(self):
        for chars, add in ((1799, 1), (1798, 2), (0, 1800)):
            with self.subTest(chars=chars):
                item = plan.item_for(report_of({q.LENGTH: short_length(chars)}), q.LENGTH)
                self.assertEqual(item.add, add)
        for chars in (1800, 1801, 5000):
            with self.subTest(chars=chars):
                self.assertIsNone(plan.item_for(report_of({q.LENGTH: short_length(chars)}), q.LENGTH))

    def test_a_ceiling_below_the_floor_makes_no_item(self):
        self.assertIsNone(plan.item_for(report_of({q.LENGTH: short_length(1000, (("profile.min_chars", 1800), ("profile.max_chars", 1700), ("draft_body.LOW_CHARS", 1500)))}), q.LENGTH))

    def test_a_value_the_report_did_not_measure_makes_no_item(self):
        for name in ("profile.min_chars", "profile.max_chars", "draft_body.LOW_CHARS"):
            with self.subTest(missing=name):
                basis = tuple(item for item in LENGTH_BASIS if item[0] != name)
                self.assertIsNone(plan.item_for(report_of({q.LENGTH: short_length(1000, basis)}), q.LENGTH))
        self.assertIsNone(plan.item_for(report_of({q.LENGTH: result(q.LENGTH, q.STATE_LACKING, signals=(q.SIG_LENGTH_LOW,), basis=LENGTH_BASIS)}), q.LENGTH), "잰 글자 수가 없다")
        self.assertIsNone(plan.item_for(report_of({q.STRUCTURE: result(q.STRUCTURE, measured=(("headings", 5),)), q.LENGTH: short_length(1000)}), q.LENGTH), "문단 상한(구조의 기준 값)을 못 읽었다")

    def test_the_paragraph_cap_is_taken_only_inside_the_range_the_request_accepts(self):
        for cap, made in ((39, False), (40, True), (2000, True), (2001, False)):
            with self.subTest(cap=cap):
                report = report_of({q.LENGTH: short_length(1000), q.STRUCTURE: result(q.STRUCTURE, measured=(("headings", 5),), basis=(("profile.paragraph_max_chars", cap),))})
                item = plan.item_for(report, q.LENGTH)
                self.assertEqual(item is not None, made)
                if made:
                    self.assertIsInstance(accepted([item]), req.Request)

    def test_a_pages_or_blogger_report_without_a_profile_basis_makes_no_length_item(self):
        report = report_of({q.LENGTH: short_length(1000, ()), q.STRUCTURE: result(q.STRUCTURE)}, kind=q.KIND_PAGES)
        self.assertIsNone(plan.item_for(report, q.LENGTH))
        by_mode = {state.mode: state for state in plan.mode_states(report)}
        self.assertEqual((by_mode[q.MODE_LENGTH].enabled, by_mode[q.MODE_LENGTH].status, by_mode[q.MODE_LENGTH].reason), (False, plan.NOT_WIRED, T["assist_not_wired"]))

    def test_the_range_check_takes_only_whole_numbers_inside_the_range(self):
        """요청서(`_render_item`)가 받는 모양과 같다 — 참/거짓·소수·글자는 숫자가 아니고, 범위 끝은 들어가며 한 칸 밖은 아니다."""
        for bad in (True, False, 1.0, 5.5, "5", None, (5,)):
            with self.subTest(bad=bad):
                self.assertIsNone(plan._in(bad, 0, 10))
        for value, expected in ((0, 0), (5, 5), (10, 10), (-1, None), (11, None)):
            with self.subTest(value=value):
                self.assertEqual(plan._in(value, 0, 10), expected)

    def test_a_measure_missing_from_the_report_makes_no_item_even_when_every_basis_value_is_there(self):
        report = report_of({q.LENGTH: q.MetricResult(q.LENGTH, q.STATE_LACKING, q.LEVEL_WARN, "", 1, (q.SIG_LENGTH_LOW,), (), tuple(q.Value(*item) for item in LENGTH_BASIS))})
        self.assertIsNone(plan.item_for(report, q.LENGTH))


class StructureItemTest(unittest.TestCase):
    def test_few_headings_make_an_item_that_adds_the_missing_count(self):
        for measured, add in ((0, 3), (1, 2), (2, 1)):
            with self.subTest(measured=measured):
                item = plan.item_for(report_of({q.STRUCTURE: few_headings(measured)}), q.STRUCTURE)
                self.assertEqual((item.kind, item.metric, item.measured, item.target_low, item.add), (req.IMP_STRUCTURE, "structure", measured, 3, add))
                self.assertIsInstance(accepted([item]), req.Request)

    def test_the_added_count_never_exceeds_what_the_request_accepts(self):
        item = plan.item_for(report_of({q.STRUCTURE: few_headings(0, (("profile.paragraph_max_chars", 180), ("profile.subheading_min", 900)))}), q.STRUCTURE)
        self.assertEqual(item.add, req.MAX_HEADINGS)

    def test_other_structure_findings_make_no_item(self):
        for signal in (rules.STRUCT_HEADINGS_MANY,):
            with self.subTest(signal=signal):
                self.assertIsNone(plan.item_for(report_of({q.STRUCTURE: result(q.STRUCTURE, q.STATE_LACKING, signals=(signal,), measured=(("headings", 30),), basis=STRUCTURE_BASIS)}), q.STRUCTURE))
        self.assertIsNone(plan.item_for(report_of({q.STRUCTURE: result(q.STRUCTURE, q.STATE_LACKING, signals=(), measured=(("headings", 1),), basis=STRUCTURE_BASIS)}), q.STRUCTURE), "소제목이 적다는 신호가 없다")

    def test_a_missing_measure_or_basis_makes_no_item(self):
        self.assertIsNone(plan.item_for(report_of({q.STRUCTURE: result(q.STRUCTURE, q.STATE_LACKING, signals=(rules.STRUCT_HEADINGS_FEW,), basis=STRUCTURE_BASIS)}), q.STRUCTURE))
        self.assertIsNone(plan.item_for(report_of({q.STRUCTURE: result(q.STRUCTURE, q.STATE_LACKING, signals=(rules.STRUCT_HEADINGS_FEW,), measured=(("headings", 1),))}), q.STRUCTURE))
        self.assertIsNone(plan.item_for(report_of({q.STRUCTURE: few_headings(3)}), q.STRUCTURE), "이미 기준 수를 채웠다면 더할 것이 없다")


class IntroAndTitleItemTest(unittest.TestCase):
    def test_the_intro_item_is_made_for_a_hint_or_a_shortfall_only(self):
        for state, made in ((q.STATE_LACKING, True), (q.STATE_HINT, True), (q.STATE_OK, False), (q.STATE_UNKNOWN, False), (q.STATE_NA, False)):
            with self.subTest(state=state):
                kwargs = {"reason": q.REASON_NO_PARAGRAPH} if state == q.STATE_UNKNOWN else {}
                item = plan.item_for(report_of({q.INTRO: result(q.INTRO, state, **kwargs)}), q.INTRO)
                self.assertEqual(item is not None, made)
                if made:
                    self.assertEqual((item.kind, item.metric, item.keyword), (req.IMP_INTRO, "intro", ""))
                    self.assertIsInstance(accepted([item]), req.Request)

    def test_the_title_item_asks_for_three_candidates_within_the_profile_limit(self):
        item = plan.item_for(report_of({q.TITLE: long_title()}), q.TITLE)
        self.assertEqual((item.kind, item.metric, item.count, item.title_max, item.keyword), (req.IMP_TITLE, "title", 3, 60, ""))
        self.assertIsInstance(accepted([item]), req.Request)

    def test_the_title_limit_is_taken_only_inside_the_range_the_request_accepts(self):
        for limit, made in ((9, False), (10, True), (200, True), (201, False)):
            with self.subTest(limit=limit):
                item = plan.item_for(report_of({q.TITLE: long_title((("profile.max_title_chars", limit),))}), q.TITLE)
                self.assertEqual(item is not None, made)
                if made:
                    self.assertIsInstance(accepted([item]), req.Request)

    def test_the_title_item_needs_a_shortfall_and_a_limit(self):
        self.assertIsNone(plan.item_for(report_of(), q.TITLE))
        self.assertIsNone(plan.item_for(report_of({q.TITLE: long_title(())}), q.TITLE))

    def test_the_other_metrics_have_no_request_line(self):
        for metric in q.METRICS:
            if metric not in plan.FORMABLE:
                with self.subTest(metric=metric):
                    self.assertIsNone(plan.item_for(report_of({metric: result(metric, q.STATE_LACKING)}), metric))


class ModesTest(unittest.TestCase):
    def scenario(self):
        return report_of({q.LENGTH: short_length(1000), q.STRUCTURE: few_headings(1), q.INTRO: weak_intro(), q.TITLE: long_title()})

    def test_the_five_modes_come_in_the_quality_order_and_the_formed_ones_carry_items(self):
        states = plan.mode_states(self.scenario(), headings=("소제목 하나",))
        self.assertEqual([item.mode for item in states], list(q.MODES))
        self.assertTrue(all(item.enabled and item.status == plan.FORMED and item.reason == "" and len(item.items) == len(item.metrics) >= 1 for item in states))

    def test_the_auto_mode_follows_the_shortfall_order_and_keeps_only_what_the_request_can_write(self):
        report = self.scenario()
        order = q.shortfall_order(report)
        auto = plan.plan_for(report, q.MODE_AUTO, headings=("소제목 하나",))
        self.assertEqual(auto.status, plan.FORMED)
        self.assertEqual(auto.metrics, tuple(metric for metric in order if metric in plan.FORMABLE)[:req.MAX_ITEMS])
        self.assertEqual([item.kind for item in auto.items], [plan.KIND_OF[metric] for metric in auto.metrics])
        self.assertIsInstance(accepted(auto.items), req.Request)

    def test_an_unformable_shortfall_is_skipped_in_the_auto_order(self):
        report = report_of({q.LENGTH: short_length(1000), q.SIMILAR: result(q.SIMILAR, q.STATE_LACKING, signals=(q.SIG_SIMILAR_HIGH,))})
        self.assertIn(q.SIMILAR, q.shortfall_order(report))
        auto = plan.plan_for(report, q.MODE_AUTO)
        self.assertEqual(auto.metrics, (q.LENGTH,))

    def test_an_individual_mode_is_exactly_its_metric(self):
        report = self.scenario()
        for mode, kind in ((q.MODE_LENGTH, req.IMP_LENGTH), (q.MODE_STRUCTURE, req.IMP_STRUCTURE), (q.MODE_INTRO, req.IMP_INTRO), (q.MODE_TITLE, req.IMP_TITLE)):
            with self.subTest(mode=mode):
                got = plan.plan_for(report, mode, headings=("소제목 하나",))
                self.assertEqual((got.status, [item.kind for item in got.items], got.metrics), (plan.FORMED, [kind], (plan.MODE_METRIC[mode],)))

    def test_a_mode_with_nothing_to_fix_is_off_with_the_quality_reason(self):
        report = report_of({q.LENGTH: short_length(1000)})
        available = {item.mode: item for item in q.mode_availability(report)}
        for mode in (q.MODE_STRUCTURE, q.MODE_INTRO, q.MODE_TITLE):
            with self.subTest(mode=mode):
                got = plan.plan_for(report, mode)
                self.assertEqual((got.status, got.items, got.reason), (plan.MODE_OFF, (), qt.mode_reason_text(available[mode])))
                self.assertNotEqual(got.reason, "")

    def test_an_available_mode_whose_metric_has_no_request_line_says_so(self):
        report = report_of({q.INTRO: result(q.INTRO, q.STATE_LACKING, signals=(q.SIG_INTRO_SHORT,))})
        broken = report_of({q.TITLE: result(q.TITLE, q.STATE_LACKING, signals=(q.SIG_TITLE_LONG,))})              # 제목 상한(기준 값)을 못 읽은 제목 부족
        got = {state.mode: state for state in plan.mode_states(broken)}[q.MODE_TITLE]
        self.assertEqual((got.enabled, got.status, got.reason), (False, plan.NOT_WIRED, T["assist_not_wired"]))
        self.assertEqual(plan.plan_for(report, q.MODE_INTRO).status, plan.FORMED)

    def test_nothing_to_improve_and_nothing_fixable_are_two_different_sentences(self):
        clean = plan.plan_for(report_of(), q.MODE_AUTO)
        self.assertEqual((clean.status, clean.items, clean.reason), (plan.NOTHING, (), messages.message(messages.NOTHING_TO_IMPROVE).text))
        privacy = report_of({q.PRIVACY: result(q.PRIVACY, q.STATE_LACKING, signals=(q.SIG_LOCAL_PATH,))})                # 부족은 있으나 AI 가 고칠 수 없는 지표뿐
        fixable = plan.plan_for(privacy, q.MODE_AUTO)
        self.assertEqual((fixable.status, fixable.items, fixable.reason), (plan.NOT_FIXABLE, (), T["assist_nothing_fixable"]))
        self.assertNotEqual(clean.reason, fixable.reason)
        unwired = report_of({q.SIMILAR: result(q.SIMILAR, q.STATE_LACKING, signals=(q.SIG_SIMILAR_HIGH,))})              # AI 가 도울 수 있다고 하지만 이 화면이 요청서 줄을 못 만드는 지표뿐
        self.assertEqual(plan.plan_for(unwired, q.MODE_AUTO).status, plan.NOT_FIXABLE)

    def test_a_shortfall_that_only_shrinking_fixes_is_off_for_the_quality_reason(self):
        over = report_of({q.STRUCTURE: result(q.STRUCTURE, q.STATE_LACKING, signals=(rules.STRUCT_HEADINGS_MANY,), measured=(("headings", 30),), basis=STRUCTURE_BASIS)})
        got = plan.plan_for(over, q.MODE_AUTO)
        available = {item.mode: item for item in q.mode_availability(over)}
        self.assertEqual((got.status, got.items, got.reason), (plan.MODE_OFF, (), qt.mode_reason_text(available[q.MODE_AUTO])))
        self.assertEqual(available[q.MODE_AUTO].reason, q.MODE_REASON_TOO_MUCH)

    def test_unmeasured_metrics_are_never_treated_as_enough(self):
        unknown = report_of({metric: result(metric, q.STATE_UNKNOWN, reason=q.REASON_EMPTY) for metric in (q.LENGTH, q.STRUCTURE, q.INTRO, q.SIMILAR, q.TITLE, q.USER_FACTS, q.SEASON)})
        got = plan.plan_for(unknown, q.MODE_AUTO)
        self.assertEqual((got.status, got.items), (plan.MODE_OFF, ()))
        self.assertNotEqual(got.reason, messages.message(messages.NOTHING_TO_IMPROVE).text, "못 잰 것을 '보완할 곳이 없다' 로 말하면 안 된다")

    def test_an_unknown_mode_is_a_value_error(self):
        for mode in ("", "length ", "all", None, 3):
            with self.subTest(mode=mode):
                with self.assertRaises(ValueError):
                    plan.plan_for(report_of(), mode)

    def test_the_card_and_the_plan_come_from_the_same_states(self):
        report = self.scenario()
        card = plan.card_of(report, headings=("소제목 하나",))
        states = plan.mode_states(report, headings=("소제목 하나",))
        self.assertEqual([(item["key"], item["enabled"], item["reason"]) for item in card["modes"]], [(item.mode, item.enabled, item.reason) for item in states])


class CardTest(unittest.TestCase):
    def test_the_card_has_one_row_per_metric_with_a_sentence_on_every_row(self):
        card = plan.card_of(report_of({q.LENGTH: short_length(1000), q.SIMILAR: result(q.SIMILAR, q.STATE_UNKNOWN, reason=q.REASON_NO_OTHER_POSTS)}))
        self.assertEqual(sorted(card), ["counts", "modes", "notes", "rows"])
        self.assertEqual([row["number"] for row in card["rows"]], list(q.METRICS))
        self.assertEqual([row["key"] for row in card["rows"]], [q.METRIC_KEYS[metric] for metric in q.METRICS])
        self.assertTrue(all(row["line"] and row["name"] and row["state_label"] for row in card["rows"]), "배지만 붙은 줄이 있다")
        self.assertEqual(sorted(card["counts"]), sorted((q.STATE_LACKING, q.STATE_UNKNOWN, q.STATE_OK, q.STATE_HINT, q.STATE_NA)))
        self.assertEqual(sum(card["counts"].values()), 15)
        self.assertEqual((card["counts"][q.STATE_LACKING], card["counts"][q.STATE_UNKNOWN]), (1, 1))

    def test_every_row_has_the_same_thirteen_cells(self):
        card = plan.card_of(report_of())
        self.assertEqual({tuple(sorted(row)) for row in card["rows"]},
                         {tuple(sorted(("key", "number", "name", "state", "state_label", "line", "level", "level_label", "level_line", "help", "help_long", "notes", "hint")))})

    def test_a_row_for_a_shortfall_says_the_state_sentence_and_an_unknown_row_says_its_reason(self):
        card = plan.card_of(report_of({q.LENGTH: short_length(1000), q.SIMILAR: result(q.SIMILAR, q.STATE_UNKNOWN, reason=q.REASON_NO_OTHER_POSTS)}))
        rows = {row["number"]: row for row in card["rows"]}
        self.assertEqual(rows[q.LENGTH]["line"], qt.state_line(q.STATE_LACKING))
        self.assertEqual(rows[q.SIMILAR]["line"], qt.unknown_reason_text(q.REASON_NO_OTHER_POSTS))
        self.assertEqual(rows[q.TITLE]["line"], qt.state_line(q.STATE_OK))

    def test_the_default_profile_note_is_said_once_for_the_whole_card(self):
        with_note = report_of({metric: result(metric, notes=(q.NOTE_DEFAULT_PROFILE,)) for metric in (q.LENGTH, q.STRUCTURE, q.TITLE)})
        card = plan.card_of(with_note)
        self.assertEqual(card["notes"], [qt.note_text(q.NOTE_DEFAULT_PROFILE)])
        self.assertTrue(all(qt.note_text(q.NOTE_DEFAULT_PROFILE) not in row["notes"] for row in card["rows"]))
        self.assertEqual(plan.card_of(report_of())["notes"], [])

    def test_other_notes_stay_on_their_rows_even_when_the_row_is_enough(self):
        card = plan.card_of(report_of({q.INTRO: result(q.INTRO, notes=(q.NOTE_KEYWORD_SKIPPED,))}))
        row = {row["number"]: row for row in card["rows"]}[q.INTRO]
        self.assertEqual((row["state"], row["notes"]), (q.STATE_OK, [qt.note_text(q.NOTE_KEYWORD_SKIPPED)]))

    def test_the_hint_marks_a_shortfall_that_only_shrinking_fixes_and_one_the_screen_cannot_write(self):
        card = plan.card_of(report_of({q.STRUCTURE: result(q.STRUCTURE, q.STATE_LACKING, signals=(rules.STRUCT_HEADINGS_MANY,), measured=(("headings", 30),), basis=STRUCTURE_BASIS),
                                       q.SIMILAR: result(q.SIMILAR, q.STATE_LACKING, signals=(q.SIG_SIMILAR_HIGH,)), q.LENGTH: short_length(1000)}))
        rows = {row["number"]: row for row in card["rows"]}
        self.assertEqual(rows[q.STRUCTURE]["hint"], T["assist_reduce_only"])
        self.assertEqual(rows[q.SIMILAR]["hint"], T["assist_not_wired"])
        self.assertEqual(rows[q.LENGTH]["hint"], "", "만들 수 있는 부족에는 덧붙이는 말이 없다")
        self.assertEqual(rows[q.TITLE]["hint"], "")


class TablesTest(unittest.TestCase):
    def test_the_read_only_quality_tables_are_copied_with_dict(self):
        for name, source in (("METRIC_KEYS", q.METRIC_KEYS), ("MODE_METRIC", q.MODE_METRIC), ("REDUCE_ONLY", q.REDUCE_ONLY_SIGNALS)):
            with self.subTest(table=name):
                copied = getattr(plan, name)
                self.assertIs(type(copied), dict)
                self.assertEqual(copied, dict(source))
                with self.assertRaises(TypeError):
                    json.dumps(source)                                                     # 원본은 읽기 전용 표라 그대로는 못 쓴다(AI-1a WIP7 호출 규칙)
        self.assertEqual(copy.deepcopy(plan.REDUCE_ONLY), plan.REDUCE_ONLY)
        json.dumps({str(key): value for key, value in plan.METRIC_KEYS.items()})

    def test_the_field_source_table_names_real_fields_of_the_request_items(self):
        import dataclasses
        fields = {item.name for item in dataclasses.fields(req.Improvement)}
        self.assertEqual(set(plan.FIELD_SOURCES), set(plan.KIND_OF.values()))
        for kind, cells in plan.FIELD_SOURCES.items():
            with self.subTest(kind=kind):
                self.assertTrue(cells)
                self.assertLessEqual(set(cells), fields)
                self.assertTrue(all(isinstance(text, str) and len(text) > 10 for text in cells.values()))

    def test_every_filled_cell_of_a_made_item_has_a_source_line(self):
        report = report_of({q.LENGTH: short_length(1000), q.STRUCTURE: few_headings(1), q.INTRO: weak_intro(), q.TITLE: long_title()})
        for metric in plan.FORMABLE:
            item = plan.item_for(report, metric, headings=("소제목 하나",))
            with self.subTest(metric=metric):
                filled = {name for name in plan.FIELD_SOURCES[item.kind] if getattr(item, name) not in (None, "", ())}
                for name in ("measured", "target_low", "target_high", "add", "paragraph_max", "headings", "count", "title_max"):
                    if getattr(item, name) not in (None, "", ()):
                        self.assertIn(name, plan.FIELD_SOURCES[item.kind], f"{item.kind}.{name} 의 출처를 표에 적지 않았다")
                self.assertLessEqual(filled, set(plan.FIELD_SOURCES[item.kind]))

    def test_the_title_candidate_count_is_the_fixed_three_the_draft_makes(self):
        """초안이 만드는 제목 후보는 3개(`content/draft_body.py` `DraftBody.titles` 주석)라 같은 수를 고정해 둔다 — 요청서가 받는 수 안에 든다."""
        self.assertEqual(plan.TITLE_COUNT, 3)
        item = plan.item_for(report_of({q.TITLE: long_title()}), q.TITLE)
        self.assertEqual(item.count, plan.TITLE_COUNT)
        self.assertIsInstance(accepted([item]), req.Request)


if __name__ == "__main__":
    unittest.main()
