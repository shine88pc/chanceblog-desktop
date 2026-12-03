"""글 품질 점검표 시험 3/4 — 재료를 받아 재는 지표 다섯(9 비슷함·중복 · 11 말투 일관성 · 12 시기 맞음 · 13 사용자 사실 반영 · 15 AI 활용 표시), AI-1a·결정 D-1117.

재료가 없으면 `재지 못함`(이유 코드)이고 지어내서 `충분` 으로 채우지 않는다 — 이 시험이 지표마다 그 조건을 하나씩 못박는다. 오늘 날짜는 인자로 받는다(시계를 읽지 않는다).
13번의 '같다고 보는 기준'(결정 D-1117)은 `FactEqualityTest` 의 표가 정본이다. 모든 글은 지어낸 예시다.
"""
import random
import unittest
from datetime import date
from unittest import mock

import quality_samples as S

from chanceblog_desktop.check import claims, garbage, similarity
from chanceblog_desktop.content import quality as q
from chanceblog_desktop.content import style_stats

NAVER, PAGES, BLOGGER = q.KIND_NAVER, q.KIND_PAGES, q.KIND_BLOGGER
OK, LACKING, HINT, UNKNOWN, NA = q.STATE_OK, q.STATE_LACKING, q.STATE_HINT, q.STATE_UNKNOWN, q.STATE_NA
WARN, ADVISE, NONE = q.LEVEL_WARN, q.LEVEL_ADVISE, q.LEVEL_NONE


def result(metric, title="제목", body="", **kwargs):
    return q.assess(title, body, **kwargs).result(metric)


def scrambled(seed, size):
    """겹치는 세 글자 묶음이 거의 없는 글(공백으로 낱말이 나뉜다) — 같은 씨앗은 같은 글이다."""
    rng = random.Random(seed)
    return " ".join("".join(chr(0xAC00 + rng.randrange(11000)) for _ in range(4)) for _ in range(size))


def comparable(seed, size=60, **kwargs):
    return similarity.Comparable(scrambled(seed + 5000, 2), scrambled(seed, size), **kwargs)


class SimilarTest(unittest.TestCase):
    """지표 9 — 비슷함·중복: `check/similarity.compare` 를 다른 글마다 걸어 가장 높은 값으로 판정한다. 다른 글 목록이 없으면 `재지 못함`."""

    ME_SEED = 1

    def me(self, size=60):
        return comparable(self.ME_SEED, size)

    def similar(self, others, **kwargs):
        me = self.me()
        materials = q.Materials(other_posts=others, **kwargs)
        return result(q.SIMILAR, title=me.title, body=me.body, materials=materials)

    def test_without_other_posts_it_cannot_be_measured_and_is_not_made_up(self):
        for others in ((), None):
            with self.subTest(others=others):
                item = result(q.SIMILAR, body=S.paragraph(3), materials=q.Materials(other_posts=others))
                self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_NO_OTHER_POSTS))
        self.assertEqual(result(q.SIMILAR, body=S.paragraph(3)).reason, q.REASON_NO_OTHER_POSTS)

    def test_the_no_posts_reason_is_given_before_the_empty_body_reason(self):
        self.assertEqual(result(q.SIMILAR, body="").reason, q.REASON_NO_OTHER_POSTS)
        self.assertEqual(result(q.SIMILAR, body="", materials=q.Materials(other_posts=(comparable(2),))).reason, q.REASON_EMPTY)

    def test_an_unrelated_post_is_sufficient(self):
        item = self.similar((comparable(2),))
        self.assertEqual((item.state, item.level, item.signals, item.gap), (OK, NONE, (), 0))
        self.assertEqual((item.measure("compared"), item.measure("skipped")), (1, 0))
        self.assertLess(item.measure("overall_permille"), round(similarity.Thresholds().warn_overall * 1000))          # 관계 없는 글은 경고 기준에 한참 못 미친다

    def test_the_same_post_is_a_high_similarity_and_a_warning(self):
        item = self.similar((self.me(),))
        self.assertEqual((item.state, item.level, item.signals), (LACKING, WARN, ("similar_high",)))
        self.assertGreaterEqual(item.measure("overall_permille"), 600)
        self.assertEqual(item.gap, item.measure("overall_permille"))
        self.assertEqual(item.measure("body_permille"), 1000)

    def test_the_thresholds_the_caller_gives_decide_between_the_three_levels(self):
        same = (self.me(),)
        silent = similarity.Thresholds(high_overall=1.1, high_body=1.1, high_title=1.1, high_intro=1.1, warn_overall=1.1, warn_body=1.1, warn_title=1.1, warn_intro=1.1)
        warn_only = similarity.Thresholds(high_overall=1.1, high_body=1.1, high_title=1.1, high_intro=1.1, warn_overall=0.0, warn_body=0.0, warn_title=0.0, warn_intro=0.0)
        high = similarity.Thresholds(high_overall=0.0, high_body=0.0, high_title=0.0, high_intro=0.0)
        rows = ((silent, OK, NONE, ()), (warn_only, LACKING, ADVISE, ("similar_warn",)), (high, LACKING, WARN, ("similar_high",)))
        for thresholds, state, level, signals in rows:
            with self.subTest(level=level):
                item = self.similar(same, similarity_thresholds=thresholds)
                self.assertEqual((item.state, item.level, item.signals), (state, level, signals))
        self.assertEqual(self.similar(same, similarity_thresholds=warn_only).basis_value("similarity.Thresholds.warn_overall"), 0)
        self.assertEqual(self.similar(same, similarity_thresholds=warn_only).basis_value("similarity.Thresholds.high_overall"), 1100)

    def test_the_default_thresholds_are_read_from_the_check_module(self):
        item = self.similar((comparable(2),))
        defaults = similarity.Thresholds()
        self.assertEqual(item.basis_value("similarity.Thresholds.high_overall"), round(defaults.high_overall * 1000))
        self.assertEqual(item.basis_value("similarity.Thresholds.warn_title"), round(defaults.warn_title * 1000))
        self.assertEqual(len(item.basis), 8)

    def test_the_highest_value_over_all_other_posts_decides(self):
        item = self.similar((comparable(2), self.me(), comparable(3)))
        self.assertEqual((item.state, item.level), (LACKING, WARN))
        self.assertEqual(item.measure("compared"), 3)

    def test_it_agrees_with_the_check_module_called_directly(self):
        me, other = self.me(), comparable(2)
        direct = similarity.compare(me, other)
        item = self.similar((other,))
        self.assertEqual((item.measure("overall_permille"), item.measure("title_permille"), item.measure("intro_permille"), item.measure("body_permille")),
                         tuple(round(value * 1000) for value in (direct.overall, direct.title, direct.intro, direct.body)))

    def test_the_order_of_the_other_posts_does_not_change_the_result(self):
        others = [comparable(seed, date=f"2026-01-{seed:02d}") for seed in range(2, 12)] + [self.me()]
        first = self.similar(tuple(others))
        for seed in range(5):
            shuffled = list(others)
            random.Random(seed).shuffle(shuffled)
            self.assertEqual(self.similar(tuple(shuffled)), first)
        self.assertEqual(self.similar(tuple(reversed(others))), first)

    def test_too_many_other_posts_are_trimmed_to_the_most_recent_and_it_is_said(self):
        total = q.MAX_OTHER_POSTS + 1
        dates = [f"2026-{1 + index // 28:02d}-{1 + index % 28:02d}" for index in range(total)]
        old_twin = [similarity.Comparable(self.me().title, self.me().body, date=dates[0])] + [comparable(seed + 10, 10, date=dates[seed]) for seed in range(1, total)]
        item = self.similar(tuple(old_twin))
        self.assertEqual((item.state, item.measure("compared"), q.NOTE_OTHERS_TRIMMED in item.notes), (OK, q.MAX_OTHER_POSTS, True))
        new_twin = [comparable(seed + 10, 10, date=dates[seed]) for seed in range(total - 1)] + [similarity.Comparable(self.me().title, self.me().body, date=dates[-1])]
        item = self.similar(tuple(new_twin))
        self.assertEqual((item.state, item.level, item.measure("compared"), q.NOTE_OTHERS_TRIMMED in item.notes), (LACKING, WARN, q.MAX_OTHER_POSTS, True))
        shuffled = list(new_twin)
        random.Random(7).shuffle(shuffled)
        self.assertEqual(self.similar(tuple(shuffled)), item)

    def test_exactly_the_limit_is_not_trimmed(self):
        others = tuple(comparable(seed + 10, 10, date=f"2026-01-{1 + seed % 28:02d}") for seed in range(q.MAX_OTHER_POSTS))
        item = self.similar(others)
        self.assertEqual((item.measure("compared"), q.NOTE_OTHERS_TRIMMED in item.notes), (q.MAX_OTHER_POSTS, False))

    def test_a_post_with_too_many_paragraphs_is_not_compared(self):
        many = "\n\n".join("가" for _ in range(q.MAX_PARAGRAPHS_COMPARED + 1))
        item = result(q.SIMILAR, body=many, materials=q.Materials(other_posts=(comparable(2),)))
        self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_TOO_LONG))
        edge = "\n\n".join("가" for _ in range(q.MAX_PARAGRAPHS_COMPARED))
        self.assertNotEqual(result(q.SIMILAR, body=edge, materials=q.Materials(other_posts=(comparable(2),))).state, UNKNOWN)

    def test_another_post_with_too_many_paragraphs_is_skipped_and_it_is_said(self):
        many = similarity.Comparable("다른 제목", "\n\n".join("나" for _ in range(q.MAX_PARAGRAPHS_COMPARED + 1)))
        item = self.similar((many, comparable(2)))
        self.assertEqual((item.measure("compared"), item.measure("skipped"), q.NOTE_OTHERS_SKIPPED in item.notes), (1, 1, True))
        item = self.similar((many,))
        self.assertEqual((item.state, item.reason, q.NOTE_OTHERS_SKIPPED in item.notes), (UNKNOWN, q.REASON_NO_OTHER_POSTS, True))

    def test_another_post_with_exactly_the_paragraph_limit_is_still_compared(self):
        """변이 B9b(다른 글 쪽 경계 > 를 >=) 가 첫 시험에서 안 잡혔다 — 이 글 쪽 경계는 있었고 다른 글 쪽은 '넘는 글'만 있었다."""
        edge = similarity.Comparable("다른 제목", "\n\n".join("나" for _ in range(q.MAX_PARAGRAPHS_COMPARED)))
        item = self.similar((edge,))
        self.assertNotEqual(item.state, UNKNOWN)
        self.assertEqual((item.measure("compared"), item.measure("skipped"), q.NOTE_OTHERS_SKIPPED in item.notes), (1, 0, False))

    def test_the_paragraph_limit_is_three_hundred_for_my_post_and_for_another_post_and_a_skipped_post_never_reaches_the_comparison(self):
        """WIP8 — 한도를 1,000개에서 300개로 낮췄다(D-1117 ⑨). 위의 시험들은 상수 이름으로 경계를 보므로 상수를 바꾸면 경계가 따라 움직여 잡지 못한다 — 여기서는 숫자 그대로 못박는다: 정확히 300 문단은 견주고 301 문단은 견주지 않는다
        (내 글이면 `재지 못함(TOO_LONG)`, 다른 글이면 그 글만 건너뛰고 알림 `OTHER_POSTS_SKIPPED`). 견주지 않은 글은 문단 모양을 견주는 `similarity.compare` 를 부르지도 않는다(견줌 수가 아니라 호출 수로 본다)."""
        self.assertEqual(q.MAX_PARAGRAPHS_COMPARED, 300)
        real, calls = similarity.compare, []

        def spy(first, second, thresholds):
            calls.append((first.title, second.title))
            return real(first, second, thresholds)

        def paragraphs(count, mark):
            return "\n\n".join(f"{mark} {number}" for number in range(count))

        other = comparable(2)
        with mock.patch.object(similarity, "compare", spy):
            for count, compared in ((299, True), (300, True), (301, False)):
                with self.subTest(post="mine", paragraphs=count):
                    del calls[:]
                    item = result(q.SIMILAR, title="내 글", body=paragraphs(count, "가"), materials=q.Materials(other_posts=(other,)))
                    if compared:
                        self.assertEqual((item.state != UNKNOWN, item.measure("compared"), len(calls)), (True, 1, 1))
                    else:
                        self.assertEqual((item.state, item.reason, len(calls)), (UNKNOWN, q.REASON_TOO_LONG, 0))
                with self.subTest(post="other", paragraphs=count):
                    del calls[:]
                    big = similarity.Comparable("큰 글", paragraphs(count, "나"), date="2026-01-01")
                    item = self.similar((big, other))
                    self.assertEqual((item.measure("compared"), item.measure("skipped"), q.NOTE_OTHERS_SKIPPED in item.notes, len(calls)), (2, 0, False, 2) if compared else (1, 1, True, 1))

    def test_it_is_the_same_for_every_kind_of_post(self):
        for kind in (NAVER, PAGES, BLOGGER):
            with self.subTest(kind=kind):
                me = self.me()
                item = result(q.SIMILAR, title=me.title, body=me.body, kind=kind, materials=q.Materials(other_posts=(me,)))
                self.assertEqual(item.signals, ("similar_high",))

    def test_malformed_materials_are_value_errors(self):
        for bad in ((object(),), ("글",), (1,)):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    q.assess("제목", "글", materials=q.Materials(other_posts=bad))
        with self.assertRaises(ValueError):
            q.assess("제목", "글", materials=q.Materials(similarity_thresholds=0.5))

    def test_a_single_post_instead_of_a_list_is_read_as_a_one_item_list(self):
        me = self.me()
        item = result(q.SIMILAR, title=me.title, body=me.body, materials=q.Materials(other_posts=me))
        self.assertEqual(item.measure("compared"), 1)

    def test_empty_and_too_long_cannot_be_measured(self):
        others = (comparable(2),)
        self.assertEqual(result(q.SIMILAR, body=" ", materials=q.Materials(other_posts=others)).reason, q.REASON_EMPTY)
        self.assertEqual(result(q.SIMILAR, body=S.solid(garbage.MAX_SCAN_CHARS + 1), materials=q.Materials(other_posts=others)).reason, q.REASON_TOO_LONG)


def prose(count, size, ending="요."):
    """문장 `count` 개 — 문장마다 한글 `size` 개와 끝말(`ending`)이고 서로 같지 않다(한 문단)."""
    return " ".join(chr(0xAC00 + index % 40) * (size - 1) + chr(0xAD00 + index // 40) + ending for index in range(count))


class VoiceTest(unittest.TestCase):
    """지표 11 — 말투 일관성: 내 글들의 최소에서 최대까지의 범위 밖인 항목이 있으면 `참고 신호`(막지 않는다). 내 글이 짧지 않은 둘 이상이 아니거나 이 글이 짧으면 `재지 못함`."""

    def stats(self, size, count=50, ending="요."):
        return style_stats.analyze(prose(count, size, ending), "md")

    def voice(self, body, own, kind=NAVER, **kwargs):
        return result(q.VOICE, body=body, kind=kind, materials=q.Materials(own_styles=own), **kwargs)

    def setUp(self):
        self.own = (self.stats(15), self.stats(25))

    def test_the_sample_posts_are_not_short(self):
        for item in self.own:
            self.assertFalse(item.short)
            self.assertFalse(item.no_sentences)

    def test_a_post_inside_the_range_is_sufficient_on_every_item(self):
        item = self.voice(prose(50, 20), self.own, kind=PAGES)
        self.assertEqual((item.state, item.signals, item.gap), (OK, (), 0))
        self.assertEqual((item.measure("items_compared"), item.measure("items_outside")), (6, 0))

    def test_a_post_outside_the_range_is_a_hint_with_the_item_name_and_never_a_shortfall(self):
        item = self.voice(prose(50, 60), self.own, kind=PAGES)
        self.assertEqual((item.state, item.level, item.signals, item.gap), (HINT, NONE, ("sentence_length",), 1))
        self.assertEqual(self.voice(prose(50, 10), self.own, kind=PAGES).signals, ("sentence_length",))          # 문장 수는 내 글 범위 안(50)이고 문장만 더 짧다

    def test_the_minimum_number_of_own_posts_moves_the_result(self):
        one = (self.stats(15),)
        self.assertEqual(self.voice(prose(50, 15), one, kind=PAGES).reason, q.REASON_OWN_STYLES_FEW)
        with mock.patch.object(q, "MIN_OWN_POSTS", 1):
            inside = self.voice(prose(50, 15), one, kind=PAGES)
            outside = self.voice(prose(50, 20), one, kind=PAGES)
        self.assertEqual((inside.state, outside.state, outside.signals), (OK, HINT, ("sentence_length",)))
        self.assertEqual(inside.basis_value("quality.MIN_OWN_POSTS"), 1)
        with mock.patch.object(q, "MIN_OWN_POSTS", 3):
            few = self.voice(prose(50, 20), self.own, kind=PAGES)
        self.assertEqual((few.state, few.reason), (UNKNOWN, q.REASON_OWN_STYLES_FEW))
        self.assertEqual(self.voice(prose(50, 20), self.own, kind=PAGES).state, OK)

    def test_the_range_edges_are_inside(self):
        edge_low = self.voice(prose(50, 15), self.own, kind=PAGES)
        edge_high = self.voice(prose(50, 25), self.own, kind=PAGES)
        self.assertEqual((edge_low.state, edge_high.state), (OK, OK))

    def test_the_ending_mix_is_compared_as_one_item(self):
        formal = self.voice(prose(50, 20, ending="니다."), self.own, kind=PAGES)
        self.assertEqual((formal.state, formal.signals), (HINT, ("endings",)))

    def test_a_question_ratio_and_a_list_are_compared_too(self):
        asking = self.voice(prose(50, 20, ending="요?"), self.own, kind=PAGES)
        self.assertIn("question", asking.signals)
        listing = self.voice(prose(50, 20) + "\n\n- 하나\n- 둘\n\n" + prose(50, 20, ending="요.").replace("가", "나"), self.own, kind=PAGES)
        self.assertIn("list", listing.signals)

    def test_a_plain_naver_body_has_no_heading_item_to_compare(self):
        plain = self.voice(prose(50, 20), self.own)
        markdown = self.voice(prose(50, 20), self.own, kind=PAGES)
        self.assertEqual((plain.measure("items_compared"), markdown.measure("items_compared")), (5, 6))

    def test_without_any_own_post_it_cannot_be_measured(self):
        for own in ((), None):
            with self.subTest(own=own):
                item = self.voice(prose(50, 20), own)
                self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_NO_OWN_STYLES))

    def test_one_usable_own_post_is_not_enough_for_a_range(self):
        for own in ((self.own[0],), (self.own[0], self.stats(15, count=3)), (self.own[0], style_stats.analyze("", "md"))):
            with self.subTest(count=len(own)):
                item = self.voice(prose(50, 20), own)
                self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_OWN_STYLES_FEW))

    def test_a_short_post_is_not_measured_because_the_numbers_shake(self):
        item = self.voice(prose(3, 20), self.own)
        self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_POST_SHORT))
        for count in (style_stats.MIN_SENTENCES - 1,):
            self.assertEqual(self.voice(prose(count, 80), self.own).reason, q.REASON_POST_SHORT)

    def test_the_short_limits_are_read_from_the_style_module(self):
        item = self.voice(prose(50, 20), self.own, kind=PAGES)
        self.assertEqual((item.basis_value("style_stats.MIN_SENTENCES"), item.basis_value("style_stats.MIN_CHARS"), item.basis_value("own_posts_used")), (style_stats.MIN_SENTENCES, style_stats.MIN_CHARS, 2))

    def test_a_short_or_empty_own_post_is_left_out_of_the_range_and_the_count(self):
        own = (*self.own, self.stats(15, count=3), style_stats.analyze("", "md"))
        item = self.voice(prose(50, 60), own, kind=PAGES)
        self.assertEqual((item.signals, item.basis_value("own_posts_used")), (("sentence_length",), 2))

    def test_the_order_of_the_own_posts_does_not_matter(self):
        forward = self.voice(prose(50, 60), self.own, kind=PAGES)
        self.assertEqual(self.voice(prose(50, 60), tuple(reversed(self.own)), kind=PAGES), forward)

    def test_the_empty_body_comes_after_the_own_post_checks(self):
        self.assertEqual(self.voice("", ()).reason, q.REASON_NO_OWN_STYLES)
        self.assertEqual(self.voice("", self.own).reason, q.REASON_EMPTY)
        self.assertEqual(self.voice(S.solid(garbage.MAX_SCAN_CHARS + 1), self.own).reason, q.REASON_TOO_LONG)

    def test_the_scan_limit_and_the_style_limit_are_the_same_number(self):
        self.assertEqual(style_stats.MAX_CHARS, garbage.MAX_SCAN_CHARS)

    def test_malformed_materials_are_value_errors(self):
        for bad in ((object(),), ("글",), (1,)):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    q.assess("제목", "글", materials=q.Materials(own_styles=bad))

    def test_a_single_stats_instead_of_a_list_is_not_accepted_silently_as_a_range(self):
        item = self.voice(prose(50, 20), self.own[0])
        self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_OWN_STYLES_FEW))


class SeasonTest(unittest.TestCase):
    """지표 12 — 시기 맞음: 후보의 계절 달에 오늘이 드는가. 오늘은 인자로 받는다(시계를 읽지 않는다). 사계절 글은 `해당 없음`."""

    def season(self, months, today=None, **kwargs):
        return result(q.SEASON, body=S.paragraph(3), materials=q.Materials(season_months=months, today=today, **kwargs))

    def test_the_reasons_come_in_a_fixed_order(self):
        self.assertEqual(self.season(None, "2026-11-07").reason, q.REASON_NO_SEASON_INFO)
        self.assertEqual(self.season((11,), None).reason, q.REASON_NO_TODAY)
        self.assertEqual(self.season(None, None).reason, q.REASON_NO_SEASON_INFO)
        self.assertEqual(self.season((), None).state, NA)

    def test_all_year_means_not_applicable_even_without_a_date(self):
        item = self.season((), "2026-11-07")
        self.assertEqual((item.state, item.reason, item.level, item.gap), (NA, "", NONE, 0))

    def test_the_month_boundaries_inside_and_outside(self):
        months = (11, 12, 1)
        rows = (("2026-10-31", LACKING), ("2026-11-01", OK), ("2026-11-30", OK), ("2026-12-31", OK), ("2027-01-01", OK), ("2027-01-31", OK), ("2027-02-01", LACKING))
        for today, state in rows:
            with self.subTest(today=today):
                item = self.season(months, today)
                self.assertEqual(item.state, state)
                self.assertEqual((item.level, item.gap, list(item.signals)), (ADVISE, 1, ["season_off"]) if state == LACKING else (NONE, 0, []))

    def test_a_date_object_and_an_iso_string_are_the_same(self):
        self.assertEqual(self.season((3,), date(2026, 3, 9)), self.season((3,), "2026-03-09"))

    def test_the_measured_month_and_the_basis_are_numbers_only(self):
        item = self.season((12, 1, 12), "2026-12-24")
        self.assertEqual((item.measure("today_month"), item.measure("in_season"), item.basis_value("candidate.seasonality"), item.basis_value("candidate.seasonality_months")), (12, 1, "1,12", 2))

    def test_the_months_may_come_in_any_order_with_repeats(self):
        self.assertEqual(self.season((1, 12, 11, 1), "2026-12-01"), self.season((11, 12, 1), "2026-12-01"))

    def test_the_preparing_period_is_known_to_be_unchecked(self):
        self.assertIn(q.NOTE_PREPARING_UNCHECKED, self.season((3,), "2026-03-09").notes)

    def test_malformed_materials_are_value_errors(self):
        for months in ((0,), (13,), ("3",), (True,), (1.5,), 5):
            with self.subTest(months=months):
                with self.assertRaises(ValueError):
                    q.assess("제목", "글", materials=q.Materials(season_months=months, today="2026-03-09"))
        for today in ("2026-13-01", "11/07", 20261107, "2026-3-9 "):
            with self.subTest(today=today):
                with self.assertRaises(ValueError):
                    q.assess("제목", "글", materials=q.Materials(season_months=(3,), today=today))

    def test_the_text_does_not_matter(self):
        self.assertEqual(result(q.SEASON, body="", materials=q.Materials(season_months=(3,), today="2026-03-09")).state, OK)
        self.assertEqual(result(q.SEASON, body=S.solid(garbage.MAX_SCAN_CHARS + 1), materials=q.Materials(season_months=(3,), today="2026-03-09")).state, OK)

    def test_it_is_the_same_for_every_kind_of_post(self):
        for kind in (NAVER, PAGES, BLOGGER):
            with self.subTest(kind=kind):
                item = result(q.SEASON, body=S.paragraph(3), kind=kind, materials=q.Materials(season_months=(3,), today="2026-07-01"))
                self.assertEqual(item.signals, ("season_off",))


class FactEqualityTest(unittest.TestCase):
    """지표 13 — 사용자 사실 반영(결정 D-1117 의 '같다고 보는 기준'): `claims.flat` 으로 접은 사실 문장이 접은 본문 안에 통째로 들어 있으면 반영된 것이다.

    접기 = 보이지 않는 글자를 지우고 호환 글자를 풀고(전각→반각) 소문자로 하고 글자·숫자만 남긴다. 그래서 띄어쓰기·문장부호·대소문자·전각/반각·줄바꿈 차이는 같고, 숫자·낱말이 다르거나 순서가 다르면 다르다.
    접은 길이가 `claims.MIN_FLAT` 보다 짧은 입력은 어디에나 맞으므로 따지지 않는다.
    """

    FACT = "배터리는 2시간 동안 쓸 수 있어요."

    def facts(self, body, *facts, **kwargs):
        return result(q.USER_FACTS, body=body, materials=q.Materials(must_include=facts, **kwargs))

    def test_these_differences_are_the_same_sentence(self):
        same = ("배터리는 2시간 동안 쓸 수 있어요.", "배터리는  2시간   동안 쓸 수 있어요", "배터리는 2시간 동안 쓸 수 있어요!", "배터리는2시간동안쓸수있어요", "「배터리는 2시간 동안 쓸 수 있어요」", "배터리는 ２시간 동안 쓸 수 있어요.", "배터리는\n2시간 동안\n쓸 수 있어요.",
                "배터리는 2시간 동안​ 쓸 수 있어요.", "배터리는, 2시간 동안: 쓸 수 있어요?", "배터리는 2시간 동안 쓸 수 있어요")
        for text in same:
            with self.subTest(text=text):
                item = self.facts(S.paragraph(2) + "\n\n" + text + "\n\n" + S.paragraph(2, 9), self.FACT)
                self.assertEqual((item.state, item.measure("missing")), (OK, 0))

    def test_these_differences_are_different_sentences(self):
        different = ("배터리는 3시간 동안 쓸 수 있어요.", "배터리는 2시간 쓸 수 있어요.", "쓸 수 있어요 배터리는 2시간 동안", "배터리는 2시간 동안 쓸 수 없어요.", "배터리는 2시간 동안", "충전기는 2시간 동안 쓸 수 있어요.")
        for text in different:
            with self.subTest(text=text):
                item = self.facts(S.paragraph(2) + "\n\n" + text, self.FACT)
                self.assertEqual((item.state, item.level, item.signals, item.measure("missing"), item.gap), (LACKING, WARN, ("fact_missing",), 1, 1))

    def test_the_ascii_case_is_the_same(self):
        self.assertEqual(self.facts(S.paragraph(2) + " WiFi 6 지원해요", "wifi 6 지원해요").state, OK)

    def test_the_fact_may_be_part_of_a_longer_sentence_in_the_body(self):
        body = S.paragraph(2) + " 그래서 " + self.FACT + " 참고하세요."
        self.assertEqual(self.facts(body, self.FACT).state, OK)

    def test_a_fact_that_sits_inside_a_longer_number_or_word_is_still_found_so_the_check_is_lenient_on_that_side(self):
        """WIP7 Q-8 — 접은 사실이 접은 본문에 **부분 문자열로** 들어 있으면 반영된 것으로 센다. 그래서 더 긴 숫자·낱말 속에 든 경우도 '들어 있다' 이다:
        '2시간' 이 '12시간' 속에, '5만 원' 이 '15만 원' 속에, '가격이' 가 '아가격이' 속에, '쓸 수 있어요' 가 '쓸 수 있어요? 아니요' 속에. 빠뜨린 사실은 잡고 틀리게 넣은 사실은 못 잡는 쪽이고 D-1117 ④ 가 이 한계를 적었다.
        이 시험이 그 모양을 고정한다 — 낱말·숫자 경계까지 보게 고치면 이 시험이 빨개지고, 그때 결정 행의 문장과 이 시험을 함께 의식적으로 바꾼다."""
        pairs = (("2시간", "12시간"), ("5만 원", "15만 원"), ("가격이", "아가격이"), ("쓸 수 있어요", "쓸 수 있어요? 아니요"))
        for fact, longer in pairs:
            with self.subTest(fact=fact, longer=longer):
                absent = self.facts(S.paragraph(2) + "\n\n" + S.paragraph(2, 9), fact)
                self.assertEqual((absent.state, absent.measure("missing")), (LACKING, 1))              # 본문에 없으면 빠진 것이다
                found = self.facts(S.paragraph(2) + "\n\n" + longer + "\n\n" + S.paragraph(2, 9), fact)
                self.assertEqual((found.state, found.measure("missing")), (OK, 0))

    def test_each_given_sentence_counts_and_the_gap_is_the_number_missing(self):
        facts = ("첫째 사실이에요", "둘째 사실이에요", "셋째 사실이에요")
        body = S.paragraph(2) + " 첫째 사실이에요. 셋째 사실이에요."
        item = self.facts(body, *facts)
        self.assertEqual((item.measure("given"), item.measure("included"), item.measure("missing"), item.gap, item.state, item.level), (3, 2, 1, 1, LACKING, WARN))

    def test_the_same_fact_given_twice_counts_once_and_the_order_does_not_matter(self):
        body = S.paragraph(2) + " 첫째 사실이에요."
        once = self.facts(body, "첫째 사실이에요", "둘째 사실이에요")
        twice = self.facts(body, "둘째 사실이에요", "첫째 사실이에요", "첫째  사실이에요!")
        self.assertEqual(once, twice)
        self.assertEqual(once.measure("given"), 2)

    def test_inputs_shorter_than_the_flat_minimum_are_ignored(self):
        self.assertEqual(claims.MIN_FLAT, 2)
        short = "가"
        for given, state in (((short,), UNKNOWN), (("...", "!!"), UNKNOWN), ((short, "반드시 넣을 사실"), LACKING)):
            with self.subTest(given=given):
                item = self.facts(S.paragraph(3), *given)
                self.assertEqual(item.state, state)
        self.assertEqual(self.facts(S.paragraph(3), short).reason, q.REASON_NO_USER_FACTS)
        self.assertEqual(self.facts(S.paragraph(3), short, "반드시 넣을 사실").measure("given"), 1)
        long_enough = "가나"
        self.assertEqual(self.facts("가나다 " + S.paragraph(2), long_enough).state, OK)

    def test_no_given_sentence_cannot_be_measured(self):
        for given in ((), ("", "  ", "…")):
            with self.subTest(given=given):
                item = self.facts(S.paragraph(3), *given)
                self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_NO_USER_FACTS))
        self.assertEqual(result(q.USER_FACTS, body=S.paragraph(3)).reason, q.REASON_NO_USER_FACTS)

    def test_the_no_fact_reason_comes_before_the_empty_body_reason(self):
        self.assertEqual(self.facts("").reason, q.REASON_NO_USER_FACTS)
        self.assertEqual(self.facts("", self.FACT).reason, q.REASON_EMPTY)
        self.assertEqual(self.facts(S.solid(garbage.MAX_SCAN_CHARS + 1), self.FACT).reason, q.REASON_TOO_LONG)

    def test_a_given_sentence_in_the_title_only_is_not_in_the_body(self):
        item = result(q.USER_FACTS, title=self.FACT, body=S.paragraph(3), materials=q.Materials(must_include=(self.FACT,)))
        self.assertEqual(item.state, LACKING)

    def test_only_must_include_counts_not_the_other_user_sentences(self):
        item = result(q.USER_FACTS, body=S.paragraph(3), materials=q.Materials(user_sentences=(self.FACT,)))
        self.assertEqual(item.reason, q.REASON_NO_USER_FACTS)

    def test_too_many_given_sentences_are_cut_at_the_limit_and_it_is_said(self):
        facts = tuple(f"사실 문장 {S.sentence(index)}" for index in range(q.MAX_USER_SENTENCES + 5))
        item = self.facts(S.paragraph(3), *facts)
        self.assertEqual((item.measure("given"), q.NOTE_FACTS_TRIMMED in item.notes), (q.MAX_USER_SENTENCES, True))
        item = self.facts(S.paragraph(3), *facts[:q.MAX_USER_SENTENCES])
        self.assertEqual((item.measure("given"), q.NOTE_FACTS_TRIMMED in item.notes), (q.MAX_USER_SENTENCES, False))

    def test_the_cut_is_the_same_whatever_the_input_order(self):
        facts = [f"사실 문장 {S.sentence(index)}" for index in range(q.MAX_USER_SENTENCES + 5)]
        body = S.paragraph(3) + " " + " ".join(facts[:50])
        first = self.facts(body, *facts)
        random.Random(3).shuffle(facts)
        self.assertEqual(self.facts(body, *facts), first)

    def test_the_cut_keeps_the_first_of_the_sorted_sentences_and_leaves_out_the_last(self):
        """변이 B24(잘라낼 때 앞 대신 뒤를 남김)가 첫 시험에서 안 잡혔다 — '몇 개'만 보았지 '어느 것'인지는 보지 않았다. 접은 글을 정렬한 차례로 앞 `MAX_USER_SENTENCES` 개를 따진다."""
        facts = [f"사실 문장 {S.sentence(index)}" for index in range(q.MAX_USER_SENTENCES + 1)]
        self.assertEqual(len({claims.flat(item) for item in facts}), len(facts))
        ordered = sorted(facts, key=claims.flat)

        def body_without(skipped):
            return S.paragraph(3) + " " + " ".join(item for item in ordered if item != skipped)
        item = self.facts(body_without(ordered[-1]), *facts)
        self.assertEqual((item.state, item.measure("given"), item.measure("missing"), q.NOTE_FACTS_TRIMMED in item.notes), (OK, q.MAX_USER_SENTENCES, 0, True))
        item = self.facts(body_without(ordered[0]), *facts)
        self.assertEqual((item.state, item.level, item.measure("given"), item.measure("missing")), (LACKING, WARN, q.MAX_USER_SENTENCES, 1))

    def test_it_is_the_same_for_every_kind_of_post(self):
        for kind in (NAVER, PAGES, BLOGGER):
            with self.subTest(kind=kind):
                item = result(q.USER_FACTS, body=S.paragraph(2) + " " + self.FACT, kind=kind, materials=q.Materials(must_include=(self.FACT,)))
                self.assertEqual(item.state, OK)

    def test_a_single_string_is_one_sentence_not_a_list_of_letters(self):
        item = result(q.USER_FACTS, body=S.paragraph(3), materials=q.Materials(must_include="반드시 넣을 사실입니다"))
        self.assertEqual((item.measure("given"), item.state), (1, LACKING))

    def test_malformed_materials_are_value_errors(self):
        for bad in ((1,), (None,), (b"x",), 5):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    q.assess("제목", "글", materials=q.Materials(must_include=bad))


class AiNoticeTest(unittest.TestCase):
    """지표 15 — AI 활용 표시: 반영 여부를 남기는 칸이 아직 없다 → 늘 `재지 못함(NO_SLOT)`. AI-1c 가 칸을 만든 뒤 연결한다(그때 이 시험을 바꾼다)."""

    def test_it_is_never_made_up_as_sufficient(self):
        for body in ("", S.paragraph(3), S.solid(garbage.MAX_SCAN_CHARS + 1)):
            for kind in (NAVER, PAGES, BLOGGER):
                with self.subTest(kind=kind, size=len(body)):
                    item = result(q.AI_NOTICE, body=body, kind=kind)
                    self.assertEqual((item.state, item.reason, item.level, item.gap, item.signals, item.measured, item.basis), (UNKNOWN, q.REASON_NO_SLOT, NONE, 0, (), (), ()))

    def test_it_does_not_depend_on_any_material(self):
        full = q.Materials(must_include=("가나다",), core_keywords=("가나",), experience_given=True, local_path_found=True, season_months=(1,), today="2026-01-01")
        self.assertEqual(result(q.AI_NOTICE, body=S.paragraph(3), materials=full), result(q.AI_NOTICE, body=S.paragraph(3)))


if __name__ == "__main__":
    unittest.main()
