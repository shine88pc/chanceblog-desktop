"""글 품질 점검표 시험 3/4 — 재료를 받아 재는 지표 다섯(9 비슷함·중복 · 11 말투 일관성 · 12 시기 맞음 · 13 사용자 사실 반영 · 15 AI 활용 표시), AI-1a·결정 D-1117.

재료가 없으면 `재지 못함`(이유 코드)이고 지어내서 `충분` 으로 채우지 않는다 — 이 시험이 지표마다 그 조건을 하나씩 못박는다. 오늘 날짜는 인자로 받는다(시계를 읽지 않는다).
13번의 '같다고 보는 기준'(결정 D-1117)은 `FactEqualityTest` 의 표가 정본이다. 모든 글은 지어낸 예시다.
"""
import random
import unicodedata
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
        """(이름의 '300' 은 WIP8 때의 값이다 — id 를 지키려고 그대로 둔다. 한도는 WIP9 에서 낮췄고 지금 값은 결정 행 D-1117 의 굵은 결정 문장이 정한다.) 위의 시험들은 상수 이름으로 경계를 보므로 상수를 바꾸면 경계가 따라 움직여 잡지 못한다 —
        여기서는 상수가 **문서에 적힌 숫자**와 같음을 못박고(`S.documented_limits()` — 시험에 숫자를 또 적지 않는다) 그 앞뒤로 경계를 본다: 정확히 한도 문단은 견주고 한도+1 문단은 견주지 않는다(내 글이면 `재지 못함(TOO_LONG)`, 다른 글이면 그 글만 건너뛰고
        알림 `OTHER_POSTS_SKIPPED`). 견주지 않은 글은 문단 모양을 견주는 `similarity.compare` 를 부르지도 않는다(견줌 수가 아니라 호출 수로 본다). 문단을 세는 법(빈 줄 사이에 공백·탭·NBSP·전각 공백이 끼거나 줄 끝이 CRLF 인 글)도 같은 경계 쌍으로 본다."""
        limit = S.documented_limits().paragraphs
        self.assertIsNotNone(limit, "결정 행 D-1117 에서 문단 한도를 읽지 못했다")
        self.assertEqual(q.MAX_PARAGRAPHS_COMPARED, limit)
        real, calls = similarity.compare, []

        def spy(first, second, thresholds):
            calls.append((first.title, second.title))
            return real(first, second, thresholds)

        def paragraphs(count, mark, separator="\n\n"):
            return separator.join(f"{mark} {number}" for number in range(count))

        other = comparable(2)
        cases = [(count, compared, "빈 줄", "\n\n") for count, compared in ((limit - 1, True), (limit, True), (limit + 1, False))]
        cases += [(count, compared, name, separator) for name, separator in SEPARATORS.items() if separator != "\n\n" for count, compared in ((limit, True), (limit + 1, False))]
        with mock.patch.object(similarity, "compare", spy):
            for count, compared, name, separator in cases:
                with self.subTest(post="mine", paragraphs=count, separator=name):
                    del calls[:]
                    item = result(q.SIMILAR, title="내 글", body=paragraphs(count, "가", separator), materials=q.Materials(other_posts=(other,)))
                    if compared:
                        self.assertEqual((item.state != UNKNOWN, item.measure("compared"), len(calls)), (True, 1, 1))
                    else:
                        self.assertEqual((item.state, item.reason, len(calls)), (UNKNOWN, q.REASON_TOO_LONG, 0))
                with self.subTest(post="other", paragraphs=count, separator=name):
                    del calls[:]
                    big = similarity.Comparable("큰 글", paragraphs(count, "나", separator), date="2026-01-01")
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


SEPARATORS = {"빈 줄": "\n\n", "줄 끝이 CRLF 인 빈 줄": "\r\n\r\n", "공백만 있는 줄": "\n \n", "탭만 있는 줄": "\n\t\n", "NBSP 줄": "\n\u00a0\n", "전각 공백 줄": "\n\u3000\n"}


class SimilarLimitsTest(unittest.TestCase):
    """지표 9 의 두 한도 — 문단 `MAX_PARAGRAPHS_COMPARED`·제목 `MAX_TITLE_COMPARED_CHARS`(WIP9, D-1117 ⑨·⑮). 시간이 아니라 **모양**으로 본다: 견주기(`similarity.compare`)에 무엇을 몇 번 넘기는지·판정이 어떻게 나오는지를 보고,
    시험에 한도 숫자를 적지 않는다(상수에서 파생하고, 상수가 문서에 적힌 숫자와 같음은 `S.documented_limits()` 로 못박는다)."""

    BODY = "\n\n".join(S.paragraph(2, n * 2) for n in range(3))

    @staticmethod
    def hangul(count, start=0):
        """정규화해도 그대로이고 서로 다른 한글 `count` 자 — 정규화한 길이가 곧 `count` 다."""
        return "".join(chr(0xAC00 + (start + index) % 11000) for index in range(count))

    def run_one(self, mine, theirs, other_date="2026-01-01"):
        """내 글(제목 `mine`)과 다른 글 하나(제목 `theirs`)로 점검표를 돌려 견주기에 실제로 넘어간 두 글을 돌려준다."""
        other = similarity.Comparable(theirs, S.paragraph(4, 300), date=other_date)
        real, seen = similarity.compare, []

        def spy(first, second, thresholds):
            seen.append((first, second))
            return real(first, second, thresholds)

        with mock.patch.object(similarity, "compare", spy):
            item = q.assess(mine, self.BODY, materials=q.Materials(other_posts=(other,))).result(q.SIMILAR)
        self.assertEqual(len(seen), 1)
        return seen[0][0], seen[0][1], other, item

    def test_the_documented_limits_are_the_limits_in_the_code(self):
        limits = S.documented_limits()
        self.assertEqual((q.MAX_PARAGRAPHS_COMPARED, q.MAX_TITLE_COMPARED_CHARS), (limits.paragraphs, limits.title), "결정 행 D-1117 의 굵은 결정 문장이 적은 한도와 코드 상수가 같아야 한다")
        self.assertTrue(isinstance(limits.paragraphs, int) and isinstance(limits.title, int))

    def test_the_title_given_to_the_comparison_is_the_normalized_title_cut_to_the_limit_for_my_post_and_for_another_post_alike(self):
        limit = q.MAX_TITLE_COMPARED_CHARS
        for length in (1, limit - 1, limit, limit + 1, limit * 2, limit * 5):
            title = self.hangul(length)
            self.assertEqual(len(similarity.normalize(title)), length)
            for place in ("mine", "other"):
                with self.subTest(length=length, place=place):
                    first, second, other, _item = self.run_one(title if place == "mine" else "짧은 제목", title if place == "other" else "짧은 제목")
                    passed, untouched = (first.title, second.title) if place == "mine" else (second.title, first.title)
                    self.assertEqual(untouched, "짧은 제목")
                    self.assertLessEqual(len(similarity.normalize(passed)), limit)
                    if length <= limit:
                        self.assertEqual(passed, title)
                        if place == "other":
                            self.assertIs(second, other, "한도 이하인 다른 글은 고쳐 만들지 않고 그대로 넘긴다")
                    else:
                        self.assertEqual(passed, similarity.normalize(title)[:limit])

    def test_two_long_titles_that_agree_in_the_first_limit_characters_look_the_same_and_a_difference_inside_the_limit_still_shows(self):
        """정직한 한계(D-1117 ⑮ (나))와 그 반대쪽 — 정규화한 앞 N자가 같으면 그 뒤가 달라도 같은 제목처럼 보고, N자 안에서 다르면 다르게 본다."""
        limit = q.MAX_TITLE_COMPARED_CHARS
        same_head = self.run_one(self.hangul(limit) + self.hangul(50, 3000), self.hangul(limit) + self.hangul(80, 6000))[3]
        self.assertEqual(same_head.measure("title_permille"), 1000)
        inside = self.run_one(self.hangul(limit) + self.hangul(50, 3000), self.hangul(limit - 1) + "힣" + self.hangul(50, 3000))[3]
        self.assertLess(inside.measure("title_permille"), 1000)

    def test_the_order_in_which_other_posts_are_cut_uses_the_whole_title_and_not_the_cut_one(self):
        """다른 글을 최근 순으로 줄 세워 자르는 열쇠(`_comparable_key`)는 전체 제목이다 — 한도 뒤에서만 다른 제목 둘이 같은 날짜일 때 어느 쪽이 남는지가 전체 제목으로 정해진다. 잘린 제목으로 줄 세우면 본문 길이가 갈라 반대쪽이 남는다.
        어느 쪽이 남았는지는 판정(`state`·`signals`)으로는 못 가른다 — 둘 다 잘린 제목이 같아 제목 점수가 1000 이라 어느 쪽이 남아도 `similar_high` 가 나온다(WIP9 변이 W9-T09 가 이 단언만으로는 살아남았다).
        그래서 남은 쪽을 가르는 값으로 단언한다: 쌍둥이(본문이 내 글과 같다)가 남으면 본문 점수가 1000 이고 낯선 글이 남으면 그보다 낮다."""
        head = self.hangul(q.MAX_TITLE_COMPARED_CHARS)
        twin = similarity.Comparable(head + "나", self.BODY, date="2026-03-01")
        stranger = similarity.Comparable(head + "가", S.paragraph(6, 500) + "\n\n" + S.paragraph(6, 520), date="2026-03-01")
        self.assertLess(len(twin.body), len(stranger.body))
        fillers = tuple(similarity.Comparable(f"채움 {number}", S.paragraph(3, number), date=f"2026-09-{1 + number % 28:02d}") for number in range(q.MAX_OTHER_POSTS - 1))
        item = result(q.SIMILAR, title=head + "나", body=self.BODY, materials=q.Materials(other_posts=(twin, stranger) + fillers))
        self.assertEqual((item.measure("compared"), q.NOTE_OTHERS_TRIMMED in item.notes), (q.MAX_OTHER_POSTS, True))
        self.assertEqual((item.state, item.signals), (LACKING, ("similar_high",)), "남은 쪽은 제목이 뒤인 쌍둥이여야 한다")
        self.assertEqual(item.measure("body_permille"), q.PERMILLE, "남은 글이 쌍둥이면(본문이 내 글과 같다) 본문 점수가 1000 이다 — 낯선 글이 남으면 이 값이 낮다")

    EXPANDERS = ("ﷺ", "ß", "ﬃ", "㎱", "¼", "℡", "Ⅷ", "㌇", "㌖", "ﷻ")                  # 정규화로 2배에서 15배 늘어나는 글자(첫째가 15배)

    def test_titles_of_characters_that_grow_when_normalized_are_cut_by_the_normalized_length_too(self):
        """날것 앞 N자를 자르면 정규화가 글자를 늘려 한도를 샌다(합자 한 글자가 15글자) — 견주기에 넘기는 제목은 정규화한 뒤의 길이가 N 이하여야 한다(내 글·다른 글 모두)."""
        limit = q.MAX_TITLE_COMPARED_CHARS
        for char in self.EXPANDERS:
            grown = len(similarity.normalize(char))
            self.assertGreaterEqual(grown, 2, char)
            for raw in (limit, limit + limit // 4, limit * 5):
                title = char * raw
                for place in ("mine", "other"):
                    with self.subTest(char=hex(ord(char)), raw=raw, place=place):
                        first, second, _other, item = self.run_one(title if place == "mine" else "짧은 제목", title if place == "other" else "짧은 제목")
                        passed = (first if place == "mine" else second).title
                        self.assertEqual(len(similarity.normalize(passed)), min(limit, raw * grown))
                        self.assertNotEqual(item.state, UNKNOWN)

    LEAD = tuple(chr(code) for code in range(0x1100, 0x1113))                                  # 한글 초성 자모
    VOWEL = tuple(chr(code) for code in range(0x1161, 0x1176))                                 # 중성
    TRAIL = tuple(chr(code) for code in range(0x11A8, 0x11C3))                                 # 종성
    SYMBOLS = tuple("()[]{}!?.,;:·-_/*+=<>'\"") + (" ", "\t", "\u200b", "\u00a0", "\u3000", "—", "…", "「", "」")
    BASES = tuple("aeiouAEIOUnNcCsSzZ") + ("ß", "ǰ", "İ", "ı", "ﬃ", "ﷺ", "㎱", "¼", "ǆ", "ǅ", "ᾳ", "ΐ", "ŉ", "ǩ", "ᵃ", "ⓐ", "ℌ")
    COMBINING = tuple(chr(code) for code in list(range(0x0300, 0x0320)) + [0x0345, 0x3099, 0x309A, 0x0653, 0x064B])
    JAMO_SPECIMEN = "가(\u11a8가"                                                                  # 기호 뒤에 떨어진 자모 — 한 번 정규화하면 가·종성 자모·가(3글자), 다시 하면 각·가(2글자)

    def test_normalizing_a_normalized_text_again_never_makes_it_longer_and_changes_it_only_where_symbols_had_separated_hangul_jamo(self):
        """S9-8(추가 8) — 견주기가 정규화한 제목을 한 번 더 정규화할 때: 한 글자씩은 달라지지 않고(BMP 전부와 그 위 글자 표본) 늘어난 글자가 낀 무작위 이음도 같지만, 기호로 떨어져 있던 한글 자모(`가(ᆨ가` 꼴)는 두 번째에 합쳐져 드물게 달라진다 —
        길이는 줄 뿐 늘지 않는다. 그래서 정규화한 길이가 한도 이하인 제목은 정규화한 글이 아니라 원래 제목을 넘긴다(바로 아래 차분 시험이 점수로 못박는다). WIP9 앞부분에는 '정규화한 글은 다시 정규화해도 같다' 고 적었으나 자모에서는 틀려서 고쳤다.
        (전 범위 111만 글자와 자모·결합 글자·기호를 섞은 30만 개는 보고에 적은 일회성 확인 — 여기서는 표본으로 같은 모양을 본다.)"""
        bad = []
        for code in range(0x110000):
            if 0xD800 <= code <= 0xDFFF or (code >= 0x10000 and code % 13):
                continue
            once = similarity.normalize(chr(code))
            if similarity.normalize(once) != once:
                bad.append(hex(code))
        self.assertEqual(bad[:5], [], "한 글자씩은 다시 정규화해도 같다")
        rng = random.Random(9)
        pool = self.EXPANDERS + tuple("가나다라abc ·!1") + tuple(chr(0xFB00 + index) for index in range(7)) + tuple(chr(0x3300 + index) for index in range(0, 80, 7))
        for _ in range(5000):
            text = "".join(rng.choice(pool) for _ in range(rng.randint(1, 8)))
            once = similarity.normalize(text)
            self.assertEqual(similarity.normalize(once), once, repr(text))
        pools = {"자모와 기호": self.LEAD + self.VOWEL + self.TRAIL + tuple("가각개") + self.SYMBOLS * 3, "결합 글자와 기호": self.BASES + self.COMBINING + self.SYMBOLS * 3,
                 "전부": self.LEAD + self.VOWEL + self.TRAIL + tuple("가각개") + self.BASES + self.COMBINING + self.SYMBOLS * 4}
        rng, changed = random.Random(20261204), 0
        for name, pool in pools.items():
            for _ in range(12_000):
                text = "".join(rng.choice(pool) for _ in range(rng.randint(1, 10)))
                once = similarity.normalize(text)
                twice = similarity.normalize(once)
                self.assertLessEqual(len(twice), len(once), (name, repr(text)))
                if twice != once:
                    changed += 1
                    self.assertTrue(any("\u1100" <= char <= "\u11ff" for char in once), (name, repr(text), "달라지는 것은 자모가 든 글뿐이다"))
        self.assertGreater(changed, 0, "자모가 합쳐지는 글을 하나도 못 만났다 — 시험이 비어 있다")
        once = similarity.normalize(self.JAMO_SPECIMEN)
        self.assertEqual((len(once), len(similarity.normalize(once))), (3, 2))

    TITLE_SPECIMENS = (JAMO_SPECIMEN, "각가", "\u1100-\u1161", "가", "\u1112·\u1161·\u11ab", "한", "e!\u0301", "é", "a(\u030a", "å", "가 · 나 · 다", "가나다", "제목!!", "ﬃ 제목", "Ⅷ장 제목", "\u1161(\u11a8)\u1100", "【후기】 가(\u11a8가 나")

    def test_a_title_that_is_short_after_normalizing_keeps_exactly_the_old_score_even_when_normalizing_it_twice_would_change_it(self):
        """차분(WIP8 ↔ WIP9, S9-8): 정규화한 길이가 한도 이하인 제목은 견주기에 원래 제목이 그대로 가므로 점수가 옛 판정(날것 제목을 `similarity.compare` 에 직접 넘긴 값)과 같다 — 자모·결합 글자·기호가 섞인 제목도(모든 쌍).
        이빨: 정규화한 글을 넘기면 점수가 달라지는 쌍(`가(ᆨ가` 대 `각가`)가 있다는 것을 이 시험이 직접 확인한다 — 그 쌍이 있어야 '늘 정규화한 글을 넘기는' 변이가 빨개진다."""
        other_body, own_body = S.paragraph(4, 300), self.BODY
        thresholds = similarity.Thresholds()
        for mine in self.TITLE_SPECIMENS:
            self.assertLessEqual(len(similarity.normalize(mine)), q.MAX_TITLE_COMPARED_CHARS)
            for theirs in self.TITLE_SPECIMENS:
                other = similarity.Comparable(theirs, other_body, date="2026-01-01")
                direct = similarity.compare(similarity.Comparable(mine, own_body), other, thresholds)
                item = result(q.SIMILAR, title=mine, body=own_body, materials=q.Materials(other_posts=(other,)))
                with self.subTest(mine=ascii(mine), theirs=ascii(theirs)):
                    self.assertEqual((item.measure("title_permille"), item.measure("overall_permille")), (int(round(direct.title * q.PERMILLE)), int(round(direct.overall * q.PERMILLE))))
        raw = similarity.compare(similarity.Comparable(self.JAMO_SPECIMEN, own_body), similarity.Comparable("각가", other_body), thresholds)
        normalized_first = similarity.compare(similarity.Comparable(similarity.normalize(self.JAMO_SPECIMEN), own_body), similarity.Comparable("각가", other_body), thresholds)
        self.assertNotEqual(int(round(raw.title * q.PERMILLE)), int(round(normalized_first.title * q.PERMILLE)), "정규화한 글을 넘기면 점수가 달라지는 쌍이 있어야 이 시험에 이빨이 있다")

    def test_a_title_that_is_short_after_normalizing_is_given_to_the_comparison_unchanged_even_when_the_raw_title_is_long(self):
        limit = q.MAX_TITLE_COMPARED_CHARS
        raws = {"공백 많음": "가" + " " * (limit * 5) + "나", "기호 많음": "가" + "!?" * (limit * 3) + "나", "한도 딱 맞는 정규화": self.hangul(limit - 1) + " " * limit + "가"}
        for name, title in raws.items():
            self.assertLessEqual(len(similarity.normalize(title)), limit)
            for place in ("mine", "other"):
                with self.subTest(title=name, place=place):
                    first, second, other, _item = self.run_one(title if place == "mine" else "짧은 제목", title if place == "other" else "짧은 제목")
                    passed = (first if place == "mine" else second).title
                    self.assertEqual(similarity.normalize(passed), similarity.normalize(title), "정규화한 글자는 하나도 안 잘렸다")
                    if place == "other":
                        self.assertIs(second, other)

    SHAPES = {"교대": lambda count: ["가" if index % 2 else "가가가" for index in range(count)], "한 가지만": lambda count: ["가"] * count, "세 칸 주기": lambda count: ["가" * (1 + index % 3) for index in range(count)]}

    def test_posts_with_repeating_paragraph_shapes_are_compared_up_to_exactly_the_limit_and_not_above_it(self):
        """한도가 막는 것은 되풀이 모양에서 세제곱에 가까워지는 문단 모양 견주기다 — 되풀이 모양의 글도 정확히 한도는 견주고 한도+1 은 견주지 않는다(내 글·다른 글, 견주기 호출 수로 본다)."""
        limit = q.MAX_PARAGRAPHS_COMPARED
        real, calls = similarity.compare, []

        def spy(first, second, thresholds):
            calls.append(second.title)
            return real(first, second, thresholds)

        steady = similarity.Comparable("꾸준한 글", "\n\n".join(["가"] * 10), date="2026-01-01")
        for name, shape in self.SHAPES.items():
            for count, compared in ((limit, True), (limit + 1, False)):
                body = "\n\n".join(shape(count))
                with mock.patch.object(similarity, "compare", spy):
                    with self.subTest(shape=name, paragraphs=count, post="mine"):
                        del calls[:]
                        item = result(q.SIMILAR, title="내 글", body=body, materials=q.Materials(other_posts=(steady,)))
                        self.assertEqual((item.state != UNKNOWN, len(calls)), (True, 1) if compared else (False, 0))
                        self.assertEqual(item.reason, "" if compared else q.REASON_TOO_LONG)
                    with self.subTest(shape=name, paragraphs=count, post="other"):
                        del calls[:]
                        big = similarity.Comparable("큰 글", body, date="2026-01-02")
                        item = result(q.SIMILAR, title="내 글", body="\n\n".join(shape(limit)), materials=q.Materials(other_posts=(big, steady)))
                        self.assertEqual((item.measure("compared"), item.measure("skipped"), len(calls)), (2, 0, 2) if compared else (1, 1, 1))

    def test_the_paragraphs_are_counted_the_same_way_by_the_sheet_and_by_the_similarity_check_for_every_kind_of_blank_line(self):
        """문단 세는 법(Q9-10·11): 빈 줄 사이에 공백·탭·NBSP·전각 공백이 끼거나 줄 끝이 CRLF 여도, 앞뒤에 빈 줄이 붙거나 빈 줄이 이어져도 점검표(`_paragraph_count`)와 `similarity._paragraphs` 가 같은 개수를 센다 — 한도 경계의 그 개수다."""
        count = 400
        for name, separator in SEPARATORS.items():
            body = separator.join(["가나다라"] * count)
            variants = {"그대로": body, "앞에 빈 줄": separator + body, "뒤에 빈 줄": body + separator, "앞뒤에 이어진 빈 줄": separator * 2 + body + separator * 2, "사이마다 이어진 빈 줄": (separator * 2).join(["가나다라"] * count)}
            for variant, text in variants.items():
                with self.subTest(separator=name, variant=variant):
                    self.assertEqual(q._paragraph_count(text), count)
                    self.assertEqual(len(similarity._paragraphs(text)), count)
        limit, steady = q.MAX_PARAGRAPHS_COMPARED, similarity.Comparable("꾸준한 글", "\n\n".join(["가"] * 10), date="2026-01-01")
        for name, separator in SEPARATORS.items():                                      # 끝에서 끝까지 — 한도 문단 + 뒤의 빈 줄은 한도에 안 걸리고, 한도+1 문단은 걸린다(빈 조각이 문단으로 세어지면 빨강)
            with self.subTest(separator=name, edge="한도 경계"):
                exact = separator.join(["가나다라"] * limit) + separator
                over = separator.join(["가나다라"] * (limit + 1)) + separator
                self.assertNotEqual(result(q.SIMILAR, title="내 글", body=exact, materials=q.Materials(other_posts=(steady,))).state, UNKNOWN)
                self.assertEqual(result(q.SIMILAR, title="내 글", body=over, materials=q.Materials(other_posts=(steady,))).reason, q.REASON_TOO_LONG)
                for post, expected in ((exact, (2, 0)), (over, (1, 1))):                 # 다른 글 쪽도 같은 끝(한도 문단 + 뒤의 빈 줄은 견주고 한도+1 은 건너뛴다)
                    item = result(q.SIMILAR, title="내 글", body=self.BODY, materials=q.Materials(other_posts=(similarity.Comparable("긴 글", post, date="2026-01-02"), steady)))
                    self.assertEqual((item.measure("compared"), item.measure("skipped")), expected, "다른 글의 문단도 점검표와 같은 방식으로 센다")

    def test_other_posts_are_cut_to_the_most_recent_first_and_a_skipped_post_counts_among_them(self):
        """순서(Q9-8): 먼저 최근 `MAX_OTHER_POSTS` 편으로 자르고(알림 `OTHER_POSTS_TRIMMED`) 그 안에서 문단이 한도를 넘는 글을 건너뛴다(알림 `OTHER_POSTS_SKIPPED`) — 건너뛴 글도 그 편수에 든다. 순서를 바꾸면(건너뛴 뒤에 자름) 두 경우의 견줌·건너뜀 수와 알림이 달라진다."""
        big = "\n\n".join(["가"] * (q.MAX_PARAGRAPHS_COMPARED + 1))

        def normal(number, month):
            return similarity.Comparable(f"보통 {number}", S.paragraph(3, number % 600), date=f"2026-{month:02d}-{1 + number % 28:02d}")

        newer = tuple(normal(number, 9) for number in range(q.MAX_OTHER_POSTS))
        oldest_is_big = result(q.SIMILAR, title="내 글", body=self.BODY, materials=q.Materials(other_posts=(similarity.Comparable("오래된 큰 글", big, date="2026-01-01"),) + newer))
        self.assertEqual((oldest_is_big.measure("compared"), oldest_is_big.measure("skipped"), q.NOTE_OTHERS_TRIMMED in oldest_is_big.notes, q.NOTE_OTHERS_SKIPPED in oldest_is_big.notes), (q.MAX_OTHER_POSTS, 0, True, False),
                         "가장 오래된 큰 글은 자르기에서 먼저 빠지므로 건너뜀이 아니다")
        old_normal = normal(900, 1)
        recent_big = newer[1:] + (similarity.Comparable("최근 큰 글", big, date="2026-12-01"),)
        big_inside = result(q.SIMILAR, title="내 글", body=self.BODY, materials=q.Materials(other_posts=(old_normal,) + recent_big))
        self.assertEqual((big_inside.measure("compared"), big_inside.measure("skipped"), q.NOTE_OTHERS_TRIMMED in big_inside.notes, q.NOTE_OTHERS_SKIPPED in big_inside.notes), (q.MAX_OTHER_POSTS - 1, 1, True, True),
                         "최근 큰 글은 200편에 들어 있다가 건너뛰므로 견준 글은 199편이다")
        window_all_big = tuple(similarity.Comparable(f"큰 글 {number}", big, date=f"2026-09-{1 + number % 28:02d}") for number in range(q.MAX_OTHER_POSTS))
        covered = result(q.SIMILAR, title="내 글", body=self.BODY, materials=q.Materials(other_posts=(normal(901, 1),) + window_all_big))
        self.assertEqual((covered.state, covered.reason, q.NOTE_OTHERS_TRIMMED in covered.notes, q.NOTE_OTHERS_SKIPPED in covered.notes), (UNKNOWN, q.REASON_NO_OTHER_POSTS, True, True),
                         "창(최근 200편) 안이 모두 한도를 넘는 글이면 창 밖에 짧은 글이 있어도 견줄 글이 없다(S9-6)")

    def test_a_paragraph_made_only_of_symbols_counts_for_the_limit_but_a_blank_piece_does_not_and_the_call_count_shows_it(self):
        """S9-5(추가 8) — `_paragraph_count` 는 `part.strip()` 으로 거르고 `similarity._paragraphs` 는 정규화한 글이 남는 조각만 문단으로 본다: 기호만 있는 문단(`...`)은 점검표가 세지만 견주기는 안 센다 —
        견주기가 실제로 보는 문단보다 먼저 건너뛸 수 있다(보수적이고 안전한 쪽, D-1117 ⑨ 에 적었다). 내 글은 정확히 한도 문단이고 다른 글은 한도 문단(견줌)·한도+1 문단(건너뜀)이며, 둘 다 글 문단은 하나뿐이다. 대조: 공백만 있는 조각은 문단 셈에서 빠진다."""
        limit = q.MAX_PARAGRAPHS_COMPARED
        real, calls, original = S.paragraph(3, 7), [], similarity.compare

        def spy(first, second, thresholds):
            calls.append(second.title)
            return original(first, second, thresholds)

        def symbols(count):
            return "\n\n".join([real] + ["..."] * (count - 1))

        mine = "\n\n".join(["가나다라"] * limit)
        with mock.patch.object(similarity, "compare", spy):
            for count, compared in ((limit, True), (limit + 1, False)):
                with self.subTest(paragraphs=count):
                    del calls[:]
                    post = similarity.Comparable("기호 글", symbols(count), date="2026-01-01")
                    item = result(q.SIMILAR, title="내 글", body=mine, materials=q.Materials(other_posts=(post,)))
                    self.assertEqual((q._paragraph_count(post.body), len(similarity._paragraphs(post.body))), (count, 1), "점검표는 기호 문단을 세고 견주기는 세지 않는다")
                    self.assertEqual(calls, ["기호 글"] if compared else [])
                    if compared:
                        self.assertEqual((item.measure("compared"), item.measure("skipped")), (1, 0))
                    else:
                        self.assertEqual((item.state, item.reason, q.NOTE_OTHERS_SKIPPED in item.notes), (UNKNOWN, q.REASON_NO_OTHER_POSTS, True))
            del calls[:]
            blanks = real + "\n\n" + "\n\n".join(["   "] * (limit + 5))
            self.assertEqual((q._paragraph_count(blanks), len(similarity._paragraphs(blanks))), (1, 1), "공백만 있는 조각은 문단으로 세지 않는다")
            item = result(q.SIMILAR, title="내 글", body=mine, materials=q.Materials(other_posts=(similarity.Comparable("공백 글", blanks, date="2026-01-01"),)))
            self.assertEqual((calls, item.measure("compared"), item.measure("skipped")), (["공백 글"], 1, 0))


class ExpandedLimitTest(unittest.TestCase):
    """풀어서 길어지는 글(WIP10, D-1117 ⑮의 (사)) — 글자 수 한도(`garbage.MAX_SCAN_CHARS`)가 원문 글자 수로만 걸려 있으면 NFKC·소문자로 풀 때 늘어나는 글자(`ﷺ` 한 자가 18자)로 채운 글이 한도를 새고,
    `check/similarity` 가 한 번 견줄 때 두 글 합쳐 약 여덟 번 분량을 푸는 탓에 시간이 풀린 길이에 비례해 늘었다. 그래서 **풀어서 센 길이**(`MAX_EXPANDED_CHARS`)가 한도를 넘는 글은 읽지 않는다: 내 글(제목·본문)은 분량(1)·제목(10)만 재고 나머지는 `재지 못함(TOO_LONG)`,
    다른 글은 제목·본문·도입부·태그를 붙인 글 가운데 하나라도 넘으면 그 글만 건너뛴다(알림 `OTHER_POSTS_SKIPPED`). 시간이 아니라 **모양**으로 본다(견주기에 무엇이 넘어가는지·판정이 어떻게 나오는지) — 초 단위 상한은 `PathologicalInputTest` 가 CPU 시간으로 본다.
    풀면 늘어나는 글자는 제목 시험의 `SimilarLimitsTest.EXPANDERS` 를 그대로 쓴다(목록을 따로 두지 않는다 — Q10-2) + 풀면 기호만 남는 글자 셋: 정규화(`similarity.normalize`)는 기호를 빼서 정규화한 길이가 0 이지만 풀기(NFKC)는 길어진 글을 그대로 만들고
    시간이 그 길이에 비례하므로 관문은 기호를 빼지 않고 센다."""

    LIMIT = q.MAX_EXPANDED_CHARS
    EXPANDERS = SimilarLimitsTest.EXPANDERS                                       # 제목 시험과 같은 목록(정규화로 2배에서 15배, 풀기만 하면 18배까지)
    SYMBOL_ONLY = ("\u2034", "\u2057", "\u2a0c")                                 # ‴(′′′)·⁗(′′′′)·⨌(∫∫∫∫) — 풀면 기호만 남는 글자
    CHARS = EXPANDERS + SYMBOL_ONLY
    PLACES = ("body", "title", "intro", "tags")
    BODY = SimilarLimitsTest.BODY
    BODY_METRICS = (q.STRUCTURE, q.INTRO, q.REPEAT, q.SHAPE, q.AI_LEAK, q.NO_INVENT, q.ADVICE, q.SIMILAR, q.VOICE, q.USER_FACTS, q.PRIVACY)                 # 본문이 한도를 넘으면 재지 못하는 열한 개(분량(1)·제목(10)·시기(12)·AI 표시(15)는 따로)

    SEAMS = (                                                                   # (경계 앞 조각의 끝, 뒤 조각의 첫머리) — 경계에서 갈리면 조각 합이 한 번에 푼 길이에서 어긋나는 모양(D-1117 ⑮의 (사), S11-1)
        ("\u03b9\u0308", "\u0301"), ("\u03c5\u0308", "\u0300"), ("\u03b9\u0308", "\u0342"),       # 그리스 소문자 + U+0308 과 악센트 사이: 조각 합이 1글자 짧다
        ("e", "\u0301"), ("\u1100", "\u1161"), ("\uac00", "\u11a8"),                             # 한 글자가 둘로 센다(+1)
        ("\u1100", "\u1161\u11a8"), ("a", "\u0302\u0301"), ("\u03b1", "\u0313\u0301\u0345"),      # 한 글자가 셋·넷으로 센다(+2)
        ("\ufb03", "가"), ("ß", "\u0301"),                                                        # 합치는 일이 없는 경계(팽창 글자 곁)
    )
    BACKGROUND = ("가", "각", "나", "x", "ß", "\ufb03", "e", "a", "\u03b9", "\u0308", "\u0301", "\u1100", "\u1161", "\u11a8", " ", ".")       # 경계 밖 배경 — 결합 글자·자모·팽창 글자를 섞는다

    @staticmethod
    def unfolded(text):
        """NFKC·소문자로 푼 글자 수(공백·기호를 빼지 않는다) — 관문이 세는 길이를 한 번에 푼 값으로. 긴 결합 글자 이음에는 쓰지 않는다(한 덩어리로 풀면 제곱 시간이다)."""
        return len(unicodedata.normalize("NFKC", text).casefold())

    def fill(self, char, target):
        """풀어서 정확히 `target` 자인 글 — `char` 를 되풀이하고 모자란 만큼 '가' 로 채운다(원문은 `target` 보다 짧다)."""
        per = self.unfolded(char)
        count = target // per
        return char * count + "가" * (target - count * per)

    @classmethod
    def pieces(cls, text):
        """관문이 세는 조각 합 — `NFKC_CHUNK` 자씩 따로 푼 길이의 합(한 번에 푼 길이 `unfolded` 와 견줘 어긋남을 본다)."""
        step = garbage.NFKC_CHUNK
        return sum(cls.unfolded(text[start:start + step]) for start in range(0, len(text), step))

    def seam_text(self, rng, boundaries):
        """경계가 정확히 `boundaries` 개인 글(원문 `NFKC_CHUNK × boundaries + 1` 자에서 `NFKC_CHUNK × (boundaries + 1)` 자) — 배경은 `BACKGROUND` 에서 무작위로 뽑고 경계마다 `SEAMS` 의 한 모양을 앞 조각의 끝과 뒤 조각의 첫머리에 건다."""
        step = garbage.NFKC_CHUNK
        chars = [rng.choice(self.BACKGROUND) for _ in range(step * boundaries + rng.randint(1, step))]
        for number in range(1, boundaries + 1):
            tail, head = rng.choice(self.SEAMS)
            at = step * number
            chars[at - len(tail):at + len(head)] = tail + head
        return "".join(chars)

    def crafted(self, seam, boundaries, length, fillers):
        """원문 `length` 자 — 경계 `boundaries` 곳(조각 크기의 배수 자리)마다 `seam`(앞 조각의 끝, 뒤 조각의 첫머리)을 걸고, 경계에서 먼 자리에 `ß`(풀면 두 글자) `fillers` 개를 놓고 나머지는 '가' 로 채운다."""
        step = garbage.NFKC_CHUNK
        tail, head = seam
        chars = ["가"] * length
        for number in range(1, boundaries + 1):
            at = step * number
            chars[at - len(tail):at + len(head)] = tail + head
        placed = 0
        for chunk in range(-(-length // step)):
            for offset in range(20, step - 20):                                  # 경계에서 먼 자리만 쓴다
                if placed < fillers and step * chunk + offset < length:
                    chars[step * chunk + offset] = "ß"
                    placed += 1
        self.assertEqual(placed, fillers, "채울 자리가 모자라지 않다")
        return "".join(chars)

    def other(self, place, text):
        """`place`('body'·'title'·'intro'·'tags')에 `text` 를 넣은 다른 글 하나 — 나머지 칸은 보통 글이다."""
        fields = {"title": "다른 글", "body": S.paragraph(4, 300), "intro": "", "tags": ()}
        fields[place] = (text,) if place == "tags" else text
        return similarity.Comparable(fields["title"], fields["body"], tags=fields["tags"], intro=fields["intro"], date="2026-01-01")

    def rich(self, *others):
        """모든 재료가 갖춰진 `Materials` — 재료가 없으면 `재지 못함` 의 이유가 `TOO_LONG` 보다 먼저 나오는 지표(말투 `NO_OWN_STYLES`·사용자 사실·비슷함 `NO_OTHER_POSTS`)도 큰 글에서 이유 `TOO_LONG` 을 내게 한다(`PathologicalInputTest` 의 `rich_materials` 와 같은 모양)."""
        own = (style_stats.analyze(" ".join(chr(0xAC00 + index % 40) * 14 + "요." for index in range(50)), "md"), style_stats.analyze(" ".join(chr(0xAC00 + index % 40) * 24 + "요." for index in range(50)), "md"))
        return q.Materials(must_include=("반드시 넣을 사실입니다",), user_sentences=("사용자가 적은 문장입니다",), experience_given=True, core_keywords=("작은 화분",), own_styles=own,
                           other_posts=others, season_months=(11, 12, 1), today="2026-12-03", local_path_found=False)

    def sheet(self, others):
        """점검표를 돌려 견주기에 실제로 넘어간 다른 글들과 비슷함(9) 결과를 돌려준다. 견주기는 미리 낸 값으로 갈음한다 — 한도 크기의 글을 실제로 견주는 시간이 들지 않게(견주기의 시간은 여기서 보지 않는다)."""
        canned = similarity.compare(similarity.Comparable("가", "가나다"), similarity.Comparable("라", "마바사"))
        seen = []

        def stub(first, second, thresholds):
            seen.append(second)
            return canned

        with mock.patch.object(similarity, "compare", stub):
            item = q.assess("내 글", self.BODY, materials=q.Materials(other_posts=tuple(others))).result(q.SIMILAR)
        return seen, item

    def test_the_limit_is_the_scan_limit_and_the_number_the_decision_row_writes(self):
        self.assertEqual(q.MAX_EXPANDED_CHARS, garbage.MAX_SCAN_CHARS)
        self.assertEqual(S.documented_limits().expanded, q.MAX_EXPANDED_CHARS, "결정 행 D-1117 이 적은 '풀어서 N만 자' 가 코드 상수와 같아야 한다")

    def test_every_expander_really_grows_and_the_symbol_only_ones_leave_nothing_after_the_symbols_are_dropped(self):
        for char in self.CHARS:
            with self.subTest(char=hex(ord(char))):
                self.assertGreaterEqual(self.unfolded(char), 2)
                for target in (1, 7, 100, 3_001):
                    self.assertEqual(self.unfolded(self.fill(char, target)), target, "`fill` 이 풀어서 정확히 그 길이를 만든다")
        for char in self.SYMBOL_ONLY:
            with self.subTest(symbol_only=hex(ord(char))):
                self.assertEqual(similarity.normalize(char * 5), "", "기호로만 풀리는 글자는 정규화(기호 빼기)하면 아무것도 남지 않는다 — 풀기는 길어진다")
                self.assertGreater(self.unfolded(char * 5), 5)

    def test_the_gate_says_over_exactly_when_the_unfolded_length_passes_the_limit(self):
        for char in self.CHARS:
            for target, over in ((self.LIMIT - 1, False), (self.LIMIT, False), (self.LIMIT + 1, True), (self.LIMIT * 3, True)):
                with self.subTest(char=hex(ord(char)), unfolded=target):
                    text = self.fill(char, target)
                    self.assertLess(len(text), target, "원문은 풀어서 센 길이보다 짧다 — 원문 길이가 아니라 풀어서 센 길이 때문에 넘는다")
                    self.assertIs(q._expanded_over(text), over)
        self.assertIs(q._expanded_over("가" * self.LIMIT), False)
        self.assertIs(q._expanded_over("가" * (self.LIMIT + 1)), True)
        self.assertIs(q._expanded_over(""), False)

    def test_a_post_of_mine_over_the_unfolded_limit_measures_only_the_length_and_the_title_whether_the_body_or_the_title_is_what_grows(self):
        materials = self.rich(similarity.Comparable("다른 글", S.paragraph(4, 300), date="2026-01-01"))
        for char in self.CHARS:
            over = self.fill(char, self.LIMIT + 1)
            for place, title, body in (("body", "제목", over), ("title", over, S.markdown(3))):
                with self.subTest(char=hex(ord(char)), place=place):
                    report = q.assess(title, body, materials=materials)
                    self.assertEqual(len(report.results), 15)
                    for metric in self.BODY_METRICS:
                        item = report.result(metric)
                        self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_TOO_LONG), metric)
                    self.assertNotEqual(report.result(q.LENGTH).state, UNKNOWN, "분량(1)은 잰다")
                    self.assertNotEqual(report.result(q.TITLE).state, UNKNOWN, "제목(10)은 잰다")

    def test_exactly_at_the_unfolded_limit_my_post_is_still_read_in_full_and_one_more_character_is_not(self):
        materials = self.rich(similarity.Comparable("다른 글", S.paragraph(4, 300), date="2026-01-01"))
        for char in ("ß", "\ufdfa", "\u2034"):                                  # ß 5만 개(2배, 한 글자 더 넘음)·ﷺ(18배)·‴(기호로만 풀림)
            for place in ("body", "title"):
                for target, read in ((self.LIMIT, True), (self.LIMIT + 1, False)):
                    with self.subTest(char=hex(ord(char)), place=place, unfolded=target):
                        text = self.fill(char, target)
                        report = q.assess("제목", text, materials=materials) if place == "body" else q.assess(text, S.markdown(3), materials=materials)
                        for metric in self.BODY_METRICS:
                            self.assertEqual(report.result(metric).reason == q.REASON_TOO_LONG, not read, metric)

    def test_the_text_the_gate_measures_is_the_one_with_long_runs_of_marks_cut_down_so_such_a_post_is_read_as_it_is(self):
        """결합 글자 이음은 `_trim_marks` 로 줄인 글을 기존 검사에 넘기므로(MAX_MARK_RUN) 재는 글도 줄인 글이다 — 줄이기 전 글로 재면 이런 글이 거짓으로 '넘는다'. U+0F73(티베트 모음 표시)은 풀면 두 글자가 되어
    5만 개면 풀린 길이가 한도를 넘지만 줄인 글은 서른 글자 남짓이다. 내 글의 본문·제목과 다른 글의 네 칸 모두."""
        text = "가" + "\u0f73" * (self.LIMIT // 2 + 1)
        self.assertLessEqual(len(text), self.LIMIT, "원문은 한도 안이다")
        self.assertTrue(q._expanded_over(text), "줄이기 전에는 풀면 한도를 넘는다")
        self.assertFalse(q._expanded_over(q._trim_marks(text)), "줄인 글은 한도 안이다")
        materials = self.rich(similarity.Comparable("다른 글", S.paragraph(4, 300), date="2026-01-01"))
        for place, title, body in (("body", "제목", text), ("title", text, S.markdown(3))):
            with self.subTest(mine=place):
                report = q.assess(title, body, materials=materials)
                for metric in self.BODY_METRICS:
                    self.assertNotEqual(report.result(metric).reason, q.REASON_TOO_LONG, metric)
        for place in self.PLACES:
            with self.subTest(other=place):
                seen, item = self.sheet((self.other(place, text),))
                self.assertEqual((len(seen), item.measure("compared"), item.measure("skipped")), (1, 1, 0), "결합 글자 이음이 긴 다른 글은 줄인 글로 재서 건너뛰지 않는다")

    def test_another_post_is_skipped_when_any_one_of_its_fields_is_over_the_unfolded_limit_and_is_compared_untouched_at_the_limit(self):
        for char in self.CHARS:
            for place in self.PLACES:
                with self.subTest(char=hex(ord(char)), place=place):
                    at_limit = self.other(place, self.fill(char, self.LIMIT))
                    seen, item = self.sheet((at_limit,))
                    self.assertEqual((len(seen), item.measure("compared"), item.measure("skipped"), q.NOTE_OTHERS_SKIPPED in item.notes), (1, 1, 0, False), "풀어서 정확히 한도인 글은 견준다")
                    if place != "title":                                                              # 제목은 견주기가 정규화한 앞 N자로 자르므로 같은 글이 아닐 수 있다(바로 위 한도 시험)
                        self.assertIs(seen[0], at_limit, "한도 이하인 글은 고쳐 만들지 않고 그대로 넘긴다")
                    over = self.other(place, self.fill(char, self.LIMIT + 1))
                    seen, item = self.sheet((over,))
                    self.assertEqual((seen, item.state, item.reason, q.NOTE_OTHERS_SKIPPED in item.notes), ([], UNKNOWN, q.REASON_NO_OTHER_POSTS, True), "한 글자 넘으면 견주기를 부르지도 않는다")

    def test_the_tags_of_another_post_are_counted_joined_so_many_short_tags_cannot_slip_through(self):
        half = self.LIMIT // 2
        for char in ("\ufb03", "\ufdfa"):                                                            # ﬃ(3배)·ﷺ(18배)
            with self.subTest(char=hex(ord(char))):
                seen, item = self.sheet((similarity.Comparable("다른 글", S.paragraph(4, 300), tags=(self.fill(char, half), self.fill(char, half)), date="2026-01-01"),))
                self.assertEqual((len(seen), item.measure("skipped")), (1, 0), "태그 둘을 붙여 정확히 한도면 견준다")
                together = (self.fill(char, half + 5), self.fill(char, half + 5))
                for each in together:
                    self.assertFalse(q._expanded_over(each), "한 태그만으로는 한도 안이다")
                seen, item = self.sheet((similarity.Comparable("다른 글", S.paragraph(4, 300), tags=together, date="2026-01-01"),))
                self.assertEqual((seen, item.reason, q.NOTE_OTHERS_SKIPPED in item.notes), ([], q.REASON_NO_OTHER_POSTS, True), "붙이면 한도를 넘는 태그들은 칸 하나씩은 안이어도 건너뛴다")
        for count, kept in ((self.LIMIT, True), (self.LIMIT + 1, False)):                          # 한 글자 태그 아주 많이
            with self.subTest(one_char_tags=count):
                seen, item = self.sheet((similarity.Comparable("다른 글", S.paragraph(4, 300), tags=("가",) * count, date="2026-01-01"),))
                self.assertEqual(bool(seen), kept)

    def test_a_post_whose_raw_length_is_over_the_limit_is_skipped_even_when_it_gets_shorter_when_unfolded(self):
        """'e' 와 결합 악센트(U+0301) 한 쌍은 풀면(NFKC) 한 글자로 합쳐져 길이가 반이 된다 — 원문은 한도를 넘지만 풀어서는 한도 안인 글. 원문 길이를 먼저 보는 검사가 빠지면 이 글이 지나간다(조각 합은 한도 안이다)."""
        composing = "e\u0301" * (self.LIMIT // 2 + 1)
        self.assertGreater(len(composing), self.LIMIT)
        self.assertEqual(q._trim_marks(composing), composing, "결합 글자 이음이 아니라 줄이지 않는다")
        self.assertLessEqual(self.unfolded(composing), self.LIMIT, "풀면 한도 안이다")
        for place in self.PLACES:
            with self.subTest(place=place):
                seen, item = self.sheet((self.other(place, composing),))
                self.assertEqual((seen, item.reason, q.NOTE_OTHERS_SKIPPED in item.notes), ([], q.REASON_NO_OTHER_POSTS, True))

    def test_another_post_that_is_only_a_long_run_of_marks_is_measured_on_the_trimmed_text_so_it_is_compared_though_its_raw_length_is_over_the_limit_while_my_own_post_is_not(self):
        """D-1117 ⑮의 (사) '원문이 10만 자를 넘는 글도 — 결합 글자 이음을 줄인 뒤의 글이 기준이라 이음 때문에 원문이 길었던 글은 건너뛰지 않는다'(S11-1 곁가지) — 다른 글의 칸이 결합 글자 이음뿐이어서 원문이 한도를 넘어도(U+0F73 을 한도보다 많이)
        줄인 글은 서른 글자 남짓이라 건너뛰지 않고 견준다. 내 글은 원문이 한도를 넘으면 늘 큰 글이다(`재지 못함(TOO_LONG)`)."""
        run = "\u0f73" * (self.LIMIT + 5)
        self.assertGreater(len(run), self.LIMIT)
        self.assertFalse(q._expanded_over(q._trim_marks(run)), "줄인 글은 한도 안이다")
        for place in self.PLACES:
            with self.subTest(other=place):
                seen, item = self.sheet((self.other(place, run),))
                self.assertEqual((len(seen), item.measure("compared"), item.measure("skipped"), q.NOTE_OTHERS_SKIPPED in item.notes), (1, 1, 0, False))
        materials = self.rich(similarity.Comparable("다른 글", S.paragraph(4, 300), date="2026-01-01"))
        report = q.assess("제목", "가" + run, materials=materials)
        for metric in self.BODY_METRICS:
            self.assertEqual(report.result(metric).reason, q.REASON_TOO_LONG, metric)

    def test_a_post_of_mine_over_the_unfolded_limit_keeps_the_original_text_so_its_length_is_counted_on_the_original_and_not_on_the_one_with_the_runs_of_marks_cut_down(self):
        """D-1117 ⑮의 (사) '원문을 그대로 두고 큰 글로 보아 분량(1)·제목(10)만 잰다'(Q 의 변이 C12: 줄인 글을 그대로 두도록 바꿔도 초록이었다) — 풀어서 한도를 넘는 내 글(본문)은 결합 글자 이음을 줄이기 전의 글을 그대로 두고 분량(1)의 글자 수도 원문으로 센다.
        `ﷺ` 6,000개(풀면 10.8만 자)에 U+0301 이 1,000개 이어진 글: 이음은 줄지만(`MAX_MARK_RUN` 개) 줄인 글도 풀어서 한도를 넘고 원문과 줄인 글의 글자 수가 달라 어느 글로 세는지 가려진다."""
        body = "\ufdfa" * 6000 + "\u0301" * 1000
        trimmed = q._trim_marks(body)
        self.assertLessEqual(len(body), self.LIMIT, "원문은 한도 안이다")
        self.assertLess(len(trimmed), len(body), "이음은 줄어든다")
        self.assertTrue(q._expanded_over(trimmed), "줄인 글도 풀어서 한도를 넘는다")
        self.assertNotEqual(q._chars(body), q._chars(trimmed), "글자 수가 달라 어느 글로 세는지 가려진다")
        self.assertEqual(q.assess("제목", body).result(q.LENGTH).measure("chars"), q._chars(body), "분량(1)은 원문의 글자 수로 센다")

    def test_when_no_other_post_could_be_compared_only_the_unknown_reason_and_the_notice_are_left_and_with_one_compared_post_the_counts_are_kept(self):
        """D-1117 ⑨ 의 '견준 글 수와 건너뛴 글 수는 결과 칸에 남는다' 는 한 편 이상 견준 때만 참이다(S10-2) — 한 편도 견주지 못하면 `NO_OTHER_POSTS` 와 알림뿐이고 숫자 칸(견줌·건너뜀)이 없다. 건너뛰는 이유가 문단이 너무 많아서든 풀어서 너무 길어서든 같다."""
        too_many = "\n\n".join(["가"] * (q.MAX_PARAGRAPHS_COMPARED + 1))
        normal = similarity.Comparable("보통 글", S.paragraph(3, 200), date="2026-01-01")
        for name, big in (("문단이 너무 많음", too_many), ("풀어서 너무 김", self.fill("ß", self.LIMIT + 1))):
            with self.subTest(reason=name):
                skipped_post = similarity.Comparable("큰 글", big, date="2026-01-02")
                seen, none_left = self.sheet((skipped_post,))
                self.assertEqual((seen, none_left.state, none_left.reason, none_left.measured, q.NOTE_OTHERS_SKIPPED in none_left.notes), ([], UNKNOWN, q.REASON_NO_OTHER_POSTS, (), True))
                self.assertEqual((none_left.measure("compared"), none_left.measure("skipped")), (None, None))
                seen, some = self.sheet((skipped_post, normal))
                self.assertEqual((len(seen), some.measure("compared"), some.measure("skipped"), q.NOTE_OTHERS_SKIPPED in some.notes), (1, 1, 1, True))

    def test_the_sum_of_the_pieces_the_gate_counts_differs_from_the_whole_text_unfolded_at_once_in_both_directions_by_at_most_one_short_and_two_long_per_boundary(self):
        """조각 합과 한 번에 푼 길이는 양쪽으로 어긋난다(WIP11 정정, S11-1 — WIP10 은 '조각 합 ≥ 한 번에 푼 길이' 를 못박았으나 사실이 아니었다): 앞 글자와 합쳐질 결합 글자·한글 자모가 조각 경계에 걸리면 조각 합이 길고(경계마다 최대 2글자),
        풀면 도로 늘어나는 글자로 합쳐지는 이음(그리스 소문자 + U+0308 + 악센트)이 걸리면 짧다(경계마다 최대 1글자). 경계마다 어긋나는 모양 하나(`SEAMS`)를 일부러 걸고 배경은 자모·결합 글자·팽창 글자를 섞은 무작위 글 900개로
        '한 번에 푼 길이 − 조각 합 ≤ 경계 수'·'조각 합 − 한 번에 푼 길이 ≤ 2 × 경계 수' 를 확인한다 — 증명이 아니라 측정이다(D-1117 ⑮의 (사)). 두 방향이 모두 나와야 하므로 시험은 어느 쪽으로도 비어 있지 않다.
        관문이 정확히 '원문 길이 또는 조각 합' 으로 판정하는지(한도를 그 큰 쪽으로 두면 지나가고 한 글자 모자라면 넘는다고 한다)도 같은 글로 맞댄다 — 두 길이의 크기 순서와 상관없이 참이다."""
        step, rng, shorter, longer = garbage.NFKC_CHUNK, random.Random(20261204), 0, 0
        # 정정(WIP11, S11-1): WIP10 의 `assertGreaterEqual(pieces, whole)` 과 '한도가 한 번에 푼 길이보다 한 글자 모자라면 늘 넘는다' 는 거짓이었다(조각 합이 더 짧은 글이 있다) — 두 방향의 측정한 경계로 바꿨다.
        for number in range(900):
            boundaries = rng.randint(1, 5)
            text = self.seam_text(rng, boundaries)
            whole, pieces = self.unfolded(text), self.pieces(text)
            with self.subTest(number=number, boundaries=boundaries):
                self.assertEqual(-(-len(text) // step) - 1, boundaries, "경계 수는 원문 길이로 정해진다")
                self.assertLessEqual(whole - pieces, boundaries, "조각 합이 짧으면 경계마다 최대 한 글자다")
                self.assertLessEqual(pieces - whole, 2 * boundaries, "조각 합이 길면 경계마다 최대 두 글자다")
                bound = max(len(text), pieces)
                self.assertFalse(q._expanded_over(text, bound))
                self.assertTrue(q._expanded_over(text, bound - 1))
            shorter += pieces < whole
            longer += pieces > whole
        self.assertGreater(shorter, 0, "조각 합이 더 짧은 글을 하나도 못 만났다 — 시험이 비어 있다")
        self.assertGreater(longer, 0, "조각 합이 더 긴 글을 하나도 못 만났다 — 시험이 비어 있다")

    def test_a_combining_pair_split_by_a_piece_boundary_is_counted_as_two_and_that_is_how_the_gate_over_counts(self):
        """조각 경계 오차의 긴 쪽(D-1117 ⑮의 (사)) — 한 번에 풀면 합쳐질 'e' + 결합 악센트가 조각 경계에서 갈리면 두 글자로 센다. 그래서 풀어서 정확히 한도인 글이 경계에서 갈린 쌍 때문에 넘는다고 보일 수 있다(조각 합이 더 짧은 반대쪽 모양은 같은 시험의 아래 그리스 글과 고정 입력 시험이 못박는다 — WIP11 정정, S11-1).
        조각 없이 한 번에 풀면 이 글은 한도 안이라 이 시험이 빨개진다."""
        step = garbage.NFKC_CHUNK
        text = "\ufb03" + "가" * (step - 2) + "e" + "\u0301"                                        # 앞 조각은 'e' 까지 step 자, 결합 악센트는 다음 조각의 첫 글자
        self.assertEqual(len(text), step + 1)
        whole = self.unfolded(text)
        self.assertEqual(whole, 3 + (step - 2) + 1, "한 번에 풀면 ﬃ 는 세 글자이고 e 와 악센트는 한 글자로 합쳐진다")
        self.assertTrue(q._expanded_over(text, whole), "조각 합은 한 글자 더 길어 한도(= 한 번에 푼 길이)를 넘는다고 한다")
        self.assertFalse(q._expanded_over(text, whole + 1))
        greek = "\ufb03" + "가" * (step - 3) + "\u03b9\u0308" + "\u0301"                       # 같은 모양에 그리스 이음 — 조각 합이 더 짧은 쪽(S11-1): 앞 조각 안에서는 U+03B9 + U+0308 이 한 글자로 합쳐진다
        self.assertEqual(len(greek), step + 1)
        whole = self.unfolded(greek)
        self.assertEqual(whole, 3 + (step - 3) + 3, "한 번에 풀면 ﬃ 는 세 글자이고 U+03B9 + U+0308 + U+0301 은 소문자로 바꿀 때 도로 세 글자가 된다")
        self.assertEqual(self.pieces(greek), whole - 1)
        self.assertFalse(q._expanded_over(greek, whole - 1), "조각 합은 한 글자 짧아 한도가 한 번에 푼 길이보다 한 글자 모자라도 통과한다")
        self.assertTrue(q._expanded_over(greek, whole - 2))

    def test_a_piece_boundary_changes_the_count_by_minus_one_for_a_greek_letter_with_two_marks_and_by_plus_one_or_two_for_a_combining_pair_or_a_hangul_syllable_and_the_gate_follows_the_pieces(self):
        """조각 경계 하나에서 '조각 합 − 한 번에 푼 길이' 를 고정 입력으로 못박는다(D-1117 ⑮의 (사), S11-1). 그리스 소문자 U+03B9·U+03C5 + U+0308 + 악센트(U+0301·U+0300·U+0342)의 모든 짝과 결합 글자 순서 바꿈(`I` + U+0308 + U+0301 뒤 U+0323·`h` + U+0302 뒤 U+0331)이 −1 이다 —
        앞 조각의 U+03B9 + U+0308 은 한 글자로 합쳐지고 뒤 조각의 악센트는 한 글자라 조각 합은 둘인데, 한 번에 풀면 한 글자로 합쳐졌다가 소문자로 바꿀 때 도로 세 글자가 된다.
        `e` 와 U+0301·한글 U+1100 과 U+1161·U+AC00 과 U+11A8 사이는 +1, 한글 U+1100 과 U+1161 U+11A8·`a` 와 U+0302 U+0301·그리스 U+03B1 과 U+0313 U+0301 U+0345 사이는 +2 이고,
        첫 글자만 앞 조각에 있거나(U+03B9 와 U+0308 U+0301) 이미 합쳐진 끝(U+03B1 U+0313 U+0301 과 U+0345)이면 0 이다. 관문은 조각 합으로 판정하므로 −1 은 한 번에 푼 길이가 한도를 넘는데 통과하고 양수는 한 번에 푼 길이가 한도 이하인데 넘는다고 한다."""
        step = garbage.NFKC_CHUNK
        greek = tuple((base + "\u0308", mark, -1) for base in ("\u03b9", "\u03c5") for mark in ("\u0301", "\u0300", "\u0342"))
        reorder = (("I\u0308\u0301", "\u0323", -1), ("h\u0302", "\u0331", -1))          # 다른 원리(S11-1): 경계 너머의 U+0323·U+0331 이 결합 순위 때문에 앞으로 나와 시작 글자와 먼저 합쳐져, 한 번에 풀면 앞 조각 안의 합침이 일어나지 않는다 — 이것도 −1
        others = (("e", "\u0301", 1), ("\u1100", "\u1161", 1), ("\uac00", "\u11a8", 1), ("\u1100", "\u1161\u11a8", 2), ("a", "\u0302\u0301", 2), ("\u03b1", "\u0313\u0301\u0345", 2),
                  ("\u03b9", "\u0308\u0301", 0), ("\u03b1\u0313\u0301", "\u0345", 0))
        self.assertTrue(greek and reorder and others, "그리스 이음·순서 바꿈·그 밖의 세 표본 목록이 모두 있어야 한다 — 비면 그 쪽의 −1·+1·+2·0 을 아무 시험도 보지 않는다(Q12-2)")
        for tail, head, expected in greek + reorder + others:
            with self.subTest(tail=ascii(tail), head=ascii(head)):
                text = "\ufb03" + "가" * (step - 1 - len(tail)) + tail + head                  # 앞 조각은 tail 로 끝나고 뒤 조각은 head 로 시작한다(맨 앞 ﬃ 는 풀면 세 글자라 원문이 한 번에 푼 길이보다 짧다)
                whole, pieces = self.unfolded(text), self.pieces(text)
                self.assertEqual(len(text), step + len(head))
                self.assertEqual(pieces - whole, expected)
                self.assertLessEqual(len(text), min(whole, pieces), "원문이 가장 짧아 관문은 조각 합으로만 판정한다")
                if expected < 0:
                    self.assertFalse(q._expanded_over(text, pieces), "한도가 조각 합이면 통과한다")
                    self.assertGreater(whole, pieces, "그런데 한 번에 푼 길이는 그 한도를 넘는다")
                else:
                    self.assertIs(q._expanded_over(text, whole), expected > 0, "한도가 한 번에 푼 길이일 때 조각 합이 더 길면 넘는다고 하고 같으면 통과한다")
                    self.assertTrue(q._expanded_over(text, whole - 1))

    def test_the_smallest_text_whose_chunk_sum_is_short_is_513_characters_and_the_smallest_text_the_gate_lets_pass_over_the_limit_is_513_characters_with_a_sharp_s(self):
        """S11-1 의 가장 작은 재현 둘(D-1117 ⑮의 (사) (ⓐ)). (1) 조각 합이 한 번에 푼 길이보다 짧아지는 가장 작은 글: `a` 510개 뒤에 U+03B9 + U+0308 + U+0301(513자) — 경계 512 는 U+0308 뒤라 앞 조각은 `a` 510개와 U+03CA(U+03B9 + U+0308 이 합쳐진 한 글자) 511 글자이고
        뒤 조각은 U+0301 하나라 조각 합은 512 인데, 한 번에 풀면 U+03B9 + U+0308 + U+0301 이 U+0390 한 글자로 합쳐졌다가 소문자로 바꿀 때 도로 세 글자가 되어 513 이다. 이 글만으로는 관문의 통과 예가 아니다: 한도가 512 이면 원문 길이 513 이 먼저 걸려 막히고 513 이면 한 번에 푼 길이 513 도 한도 이하다
        (문서는 처음에 이 글을 통과 예처럼 적었고 이 시험이 잡았다). (2) 관문을 통과하는 가장 작은 예: 한도 513 에 `a` 509개·`ß`·U+03B9 + U+0308 + U+0301(원문 513자, `ß` 는 풀면 `ss` 라 한 글자 늘어난다) — 조각 합 513 으로 통과하는데 한 번에 푼 길이는 514 다.
        한도가 512 이하이면 원문이 한 조각이라 조각 합과 한 번에 푼 길이가 같으므로 513 이 가장 작은 한도다."""
        step = garbage.NFKC_CHUNK
        text = "a" * (step - 2) + "\u03b9\u0308\u0301"
        self.assertEqual(len(text), step + 1)
        self.assertEqual((self.unfolded(text[:step]), self.unfolded(text[step:])), (step - 1, 1))
        self.assertEqual((self.pieces(text), self.unfolded(text)), (step, step + 1))
        self.assertTrue(q._expanded_over(text, step), "한도가 512 이면 원문 길이 513 이 먼저 걸려 막힌다 — 통과 예가 아니다")
        self.assertFalse(q._expanded_over(text, step + 1), "한도가 513 이면 한 번에 푼 길이 513 도 한도 이하라 통과가 맞다 — 통과 예가 아니다")
        passing = "a" * (step - 3) + "ß" + "\u03b9\u0308\u0301"
        self.assertEqual(len(passing), step + 1)
        self.assertEqual((self.pieces(passing), self.unfolded(passing)), (step + 1, step + 2))
        self.assertFalse(q._expanded_over(passing, step + 1), "한도 513 에서 조각 합 513 으로 통과한다")
        self.assertGreater(self.unfolded(passing), step + 1, "그런데 한 번에 푼 길이 514 는 그 한도를 넘는다 — 관문을 통과하는 가장 작은 예")
        self.assertTrue(q._expanded_over(passing, step), "한도가 512 이면 원문 길이가 먼저 걸린다")
        for single in (text[:step], passing[:step]):
            self.assertEqual(self.pieces(single), self.unfolded(single), "512자 이하는 한 조각이라 조각 합과 한 번에 푼 길이가 같다")
        self.assertEqual(unicodedata.normalize("NFKC", text[:step])[-1], "\u03ca", "앞 조각 안에서는 U+03B9 + U+0308 이 한 글자 U+03CA 로 합쳐진다")
        self.assertEqual(unicodedata.normalize("NFKC", text)[-1], "\u0390", "한 번에 풀면 세 글자가 U+0390 하나로 합쳐졌다가")
        self.assertEqual(unicodedata.normalize("NFKC", text).casefold()[-3:], "\u03b9\u0308\u0301", "소문자로 바꿀 때 도로 세 글자가 된다")

    def test_every_decomposed_greek_letter_that_can_come_out_one_short_is_found_by_splitting_every_decomposition_at_every_place_and_each_gives_a_counterexample_at_a_boundary(self):
        """S11-1 알갱이 전수(D-1117 ⑮의 (사)) — 모든 코드 포인트의 정준(NFD)·호환(NFKD) 분해열을 한 곳씩 쪼개 '조각 합 − 한 번에 푼 길이' 를 구하면(`quality_samples.piece_split_survey`, 1초 안팎) 조각 합이 짧은 글자는 정확히 여덟
        (U+0390·U+03B0·U+1FD2·U+1FD3·U+1FD7·U+1FE2·U+1FE3·U+1FE7 — 그리스 ι·υ + U+0308 + 악센트로 분해되는 글자)이고 긴 글자는 12,226개(한글 음절 11,172개 포함), 차이는 −1 에서 +2 사이다. 문서(⑮의 (사))는 이 값을 글로 적는다.
        새 유니코드 판이 글자를 더하면 이 시험이 빨개지고 `quality_samples.PIECE_SPLIT_FACTS` 와 문서를 다시 쓴다(파이썬 3.12.0·유니코드 15.0.0 과 3.10.5·유니코드 13.0.0 에서 같음을 확인했다).
        여덟 글자 각각의 분해열로 경계 하나를 만든 글(`ﬃ` 로 원문을 짧게 하고 마지막 결합 글자 앞에서 자른다)은 조각 합이 정확히 한 번에 푼 길이 − 1 이다 — 무작위 글에 맡기지 않는 결정적 반례다."""
        facts, survey, step = S.PIECE_SPLIT_FACTS, S.piece_split_survey(), garbage.NFKC_CHUNK
        self.assertEqual((survey.strings, survey.short, survey.long_chars, survey.hangul, survey.low, survey.high), (facts.strings, facts.short, facts.long_chars, facts.hangul, facts.low, facts.high))
        for code_point in facts.short:
            with self.subTest(code_point=f"U+{code_point:04X}"):
                decomposed = unicodedata.normalize("NFD", chr(code_point))
                self.assertEqual((len(decomposed), decomposed[0] in "\u03b9\u03c5", decomposed[1]), (3, True, "\u0308"), "그리스 ι·υ + U+0308 + 악센트로 분해된다")
                tail, head = decomposed[:2], decomposed[2:]
                text = "\ufb03" + "가" * (step - 1 - len(tail)) + tail + head
                pieces = self.pieces(text)
                self.assertEqual(pieces, self.unfolded(text) - 1, "조각 합이 정확히 한 글자 짧다")
                self.assertFalse(q._expanded_over(text, pieces), "한도가 조각 합이면 통과한다")
                self.assertTrue(q._expanded_over(text, pieces - 1))

    def test_a_crafted_text_with_a_greek_pair_at_every_boundary_passes_the_gate_over_the_limit_by_the_number_of_boundaries_and_a_hangul_one_is_rejected_under_the_limit(self):
        """S11-1 의 재현을 한도 크기로 못박는다(D-1117 ⑮의 (사)). 원문이 한도(10만 자)인 글의 경계 195개(`한도 ÷ 조각` 올림 − 1)마다 그리스 U+03B9 + U+0308 을 앞 조각의 끝에, U+0301 을 뒤 조각의 첫머리에 걸고
        풀면 두 글자가 되는 `ß` 를 더하면: `ß` 195개는 조각 합이 정확히 한도라 통과하는데 한 번에 푼 길이는 한도를 195자 넘고, 한 개 더하면 넘는다고 한다. `ß` 101개는 조각 합 99,906·한 번에 푼 100,101 이다(시험 Q 의 재현과 같은 숫자 —
        차이는 195, 한도를 넘은 만큼은 101). 경계가 193개인 글(원문 98,817자에서 99,328자)의 최대 초과분은 193자다. 반대쪽: 한글 U+1100 을 앞 조각의 끝에, U+1161 U+11A8 을 뒤 조각의 첫머리에 경계마다 걸면
        조각 합이 경계마다 2글자 길어 `ß` 한 개만으로 한 번에 푼 길이 99,611(한도 이하)인데 넘는다고 하고, 어긋남은 2 × 195 = 390자까지다. 운영 경로(`assess`)도 같다. 시간에는 영향이 없다 — 원문이 한도 이하라 관문은 조각 196개 이하만 푼다."""
        limit, step = self.LIMIT, garbage.NFKC_CHUNK
        boundaries = -(-limit // step) - 1
        greek, hangul = ("\u03b9\u0308", "\u0301"), ("\u1100", "\u1161\u11a8")
        at_limit = self.crafted(greek, boundaries, limit, boundaries)                        # `ß` 가 경계 수만큼 — 조각 합이 정확히 한도
        self.assertEqual((len(at_limit), self.unfolded(at_limit), self.pieces(at_limit)), (limit, limit + boundaries, limit))
        self.assertFalse(q._expanded_over(at_limit), "조각 합이 정확히 한도라 통과한다 — 한 번에 푼 길이가 한도를 경계 수만큼 넘는데도")
        self.assertEqual(self.unfolded(at_limit) - limit, boundaries)
        self.assertTrue(q._expanded_over(self.crafted(greek, boundaries, limit, boundaries + 1)), "`ß` 한 개를 더하면 조각 합이 한도를 넘는다")
        q_like = self.crafted(greek, boundaries, limit, 101)
        self.assertEqual((self.unfolded(q_like), self.pieces(q_like)), (limit + 101, limit - boundaries + 101))
        self.assertFalse(q._expanded_over(q_like))
        for length in (193 * step + 1, 194 * step):                                         # 경계가 193개인 가장 짧은 글과 가장 긴 글
            with self.subTest(length=length):
                self.assertEqual(-(-length // step) - 1, 193)
                s_like = self.crafted(greek, 193, length, limit - length + 193)
                self.assertEqual((self.unfolded(s_like), self.pieces(s_like)), (limit + 193, limit))
                self.assertFalse(q._expanded_over(s_like))
        for fillers, rejected in ((0, False), (1, True), (2 * boundaries, True), (2 * boundaries + 1, True)):
            with self.subTest(hangul_fillers=fillers):
                text = self.crafted(hangul, boundaries, limit, fillers)
                self.assertEqual((self.unfolded(text), self.pieces(text)), (limit - 2 * boundaries + fillers, limit + fillers))
                self.assertIs(q._expanded_over(text), rejected)
        self.assertEqual(self.unfolded(self.crafted(hangul, boundaries, limit, 2 * boundaries)), limit, "한 번에 푼 길이가 정확히 한도인데도 넘는다고 한다")
        materials = self.rich(similarity.Comparable("다른 글", S.paragraph(4, 300), date="2026-01-01"))
        for name, text, read in (("그리스 이음", at_limit, True), ("한글 이음", self.crafted(hangul, boundaries, limit, 1), False)):               # 운영 경로: 내 글(`assess`)과 다른 글(견주기 앞의 거름)
            with self.subTest(production_path=name):
                report = q.assess("제목", text, materials=materials)
                for metric in self.BODY_METRICS:
                    self.assertEqual(report.result(metric).reason == q.REASON_TOO_LONG, not read, metric)
                seen, item = self.sheet((similarity.Comparable("다른 글", text, date="2026-01-01"),))
                self.assertEqual((len(seen), q.NOTE_OTHERS_SKIPPED in item.notes), (1, False) if read else (0, True))

    def test_the_gate_unfolds_in_pieces_and_stops_at_the_first_piece_that_takes_the_sum_over_the_limit_counted_by_the_unfolding_calls_and_not_by_the_clock(self):
        """관문의 일의 양(D-1117 ⑮의 (사) '`NFKC_CHUNK` 자씩 풀어 센 합이 한도를 넘는 순간 멈춘다') — 시간이 아니라 **푸는 횟수와 한 번에 푸는 글의 길이**로 본다(시간 상한은 PC 마다 흔들려서, 조각 없이 한 번에 풀기는 빠른 PC 에서 못 가릴 수 있고 일찍 멈춤을 빼는 것은 시간 상한으로는 가릴 수 없었다 — 구현자 변이 시험에서 둘 다 시간 시험만으로는 살아남거나 PC 에 기댔다).
        ① 푸는 글(`unicodedata.normalize` 에 넘어가는 글)은 한 번에 `NFKC_CHUNK` 자를 넘지 않는다 — 조각 없이 한 번에 풀면 이 시험이 빨개진다. ② 풀어서 한도를 넘는 글은 조각 합이 한도를 넘는 조각에서 멈춘다: 푸는 횟수가 '한도 ÷ 한 조각이 풀린 길이' 에 하나를 더한 수 이하이다 —
        일찍 멈춤을 빼면 글 전체를 조각마다 풀어서 빨개진다. ③ 풀어도 늘지 않는 글은 멈출 수 없어 조각 수만큼 푼다(시험이 비어 있지 않다는 확인). ④ 원문이 한도를 넘는 글은 한 번도 풀지 않는다(원문 길이만으로 정해진다)."""
        step, limit = garbage.NFKC_CHUNK, self.LIMIT
        calls, real = [], unicodedata.normalize

        def counting(form, text):
            calls.append(len(text))
            return real(form, text)

        def run(text):
            del calls[:]
            with mock.patch.object(unicodedata, "normalize", counting):
                over = q._expanded_over(text)
            return over, list(calls)

        flood, plain, raw_over = "\ufdfa" * 99_000, "가" * 99_000, "가" * (limit + 1)
        self.assertLessEqual(len(flood), limit, "원문은 한도 안이다 — 풀어서만 넘는다")
        per_piece = self.unfolded("\ufdfa" * step)
        self.assertGreater(per_piece, 1_000, "한 조각이 한도의 한 토막 이상으로 풀린다")
        over, unfolding = run(flood)
        self.assertTrue(over)
        self.assertLessEqual(max(unfolding), step, "한 번에 푸는 글은 조각 크기 이하다(조각 없이 한 번에 풀지 않는다)")
        self.assertLessEqual(len(unfolding), limit // per_piece + 1, f"풀어서 한도를 넘으면 넘는 조각에서 멈춘다 — 푼 횟수 {len(unfolding)}")
        self.assertGreaterEqual(len(unfolding), limit // per_piece, "한도를 넘는다고 정하려면 한도만큼은 풀어야 한다")
        under, unfolding = run(plain)
        self.assertFalse(under)
        self.assertEqual((len(unfolding), max(unfolding)), (-(-len(plain) // step), step), "풀어도 늘지 않는 글은 멈출 수 없어 조각 수만큼 푼다")
        over, unfolding = run(raw_over)
        self.assertEqual((over, unfolding), (True, []), "원문이 한도를 넘는 글은 한 번도 풀지 않고 넘는다고 한다")


if __name__ == "__main__":
    unittest.main()
