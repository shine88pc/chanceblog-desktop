"""글 품질 점검표 시험 2/4 — 기존 규칙 표·검사기를 불러 재는 지표 다섯(6 AI 흘림 · 7 지어내지 않기 · 8 건강·금융·법률 단정 · 10 제목 · 14 비밀·개인 정보), AI-1a·결정 D-1117.

AI-4 의 표(`quality_rules`)·`check/claims`·`content/body_bank`·`security/*` 를 **부르기만** 한다 — 이 시험은 그 판정이 점검표에 그대로 나오는지(표 줄마다·갈래마다), 점검표가 더한 것(마크다운 글의 정상 서식 면제·사용자 문장 예외·길이 가드)이 의도대로인지를 본다.
표 줄 입력은 AI-4 의 `quality_rules_cases` 를 그대로 쓴다(같은 입력이 같은 줄에 걸리는지). 모든 글은 지어낸 예시다.
"""
import unittest

import quality_samples as S
from quality_rules_cases import CLEAN_BODY, CLEAN_TITLES, LEAK_CASES, TITLE_CASES

from chanceblog_desktop.check import claims, garbage
from chanceblog_desktop.content import body_bank
from chanceblog_desktop.content import quality as q
from chanceblog_desktop.content import quality_rules as rules
from chanceblog_desktop.content.model import MAX_TITLE

NAVER, PAGES, BLOGGER = q.KIND_NAVER, q.KIND_PAGES, q.KIND_BLOGGER
OK, LACKING, HINT, UNKNOWN, NA = q.STATE_OK, q.STATE_LACKING, q.STATE_HINT, q.STATE_UNKNOWN, q.STATE_NA
WARN, ADVISE, NONE = q.LEVEL_WARN, q.LEVEL_ADVISE, q.LEVEL_NONE


def result(metric, title="제목", body="", **kwargs):
    return q.assess(title, body, **kwargs).result(metric)


class AiLeakTest(unittest.TestCase):
    """지표 6 — AI 흘림: AI-4 의 `AI_LEAK_RULES` 16줄을 걸고, 마크다운 글에서는 정상 서식인 두 줄(15 굵게·16 제목 줄)을 세지 않는다.
    이 표는 AI 의 답을 거르려고 만든 것이라 사용자가 일부러 쓴 말에도 걸릴 수 있다 — 걸려도 `참고 신호`(확인해 보라는 뜻, 막지 않는다)이고 '부족' 도 '경고' 도 아니다."""

    def leak(self, body, title="제목", **kwargs):
        return result(q.AI_LEAK, title=title, body=body, **kwargs)

    def test_every_table_line_is_seen_through_the_sheet_and_its_neighbour_is_not(self):
        seen = set()
        for number, bad, neighbour in LEAK_CASES:
            if number in q.LEAK_RULES_MARKDOWN_OK:
                continue
            seen.add(number)
            code = f"leak-{number:02d}"
            with self.subTest(number=number, bad=bad):
                item = self.leak(S.paragraph(2) + "\n\n" + bad)
                self.assertIn(code, item.signals)
                self.assertEqual((item.state, item.level), (HINT, NONE))
                self.assertEqual(item.gap, item.measure("leak_hits"))
                self.assertGreaterEqual(item.gap, 1)
                self.assertNotIn(code, self.leak(S.paragraph(2) + "\n\n" + neighbour).signals)
        self.assertEqual(seen, set(range(1, 15)))

    def test_a_hit_is_only_a_hint_never_a_shortfall_in_every_kind_and_in_the_title_too(self):
        """사용자가 일부러 쓴 말('죄송'·'[사진]' 표시·'내용:' 줄)에도 걸리므로 '부족'·'경고' 로 올리지 않는다 — 어느 종류·본문·제목에서도 `참고 신호` 이고 AI 도움 보완에도 걸리지 않는다."""
        wanted = ("죄송합니다. 다시 쓸게요", "사진은 [사진 1] 자리에 넣을 거예요", "내용: 오늘 한 일")
        for kind in (NAVER, PAGES, BLOGGER):
            for text in wanted:
                with self.subTest(kind=kind, text=text):
                    in_body = self.leak(S.paragraph(2) + "\n\n" + text, kind=kind)
                    in_title = self.leak(S.paragraph(2), title=text, kind=kind)
                    for item in (in_body, in_title):
                        self.assertEqual((item.state, item.level), (HINT, NONE))
                        self.assertTrue(item.signals)
                        self.assertEqual(item.ai_help, q.AI_NA)
        report = q.assess("죄송합니다. 다시 쓸게요", S.markdown(3) + "\n\n죄송합니다. 다시 쓸게요")
        self.assertNotIn(q.AI_LEAK, report.with_state(LACKING))
        self.assertIn(q.AI_LEAK, report.with_state(HINT))
        self.assertNotIn(q.AI_LEAK, q.shortfall_order(report, include_hints=True))
        self.assertNotIn(q.AI_LEAK, q.MODE_METRIC.values())
        self.assertNotIn(q.AI_LEAK, [avail.metric for avail in q.mode_availability(report) if avail.available])

    def test_the_markdown_marks_count_only_in_a_plain_naver_body(self):
        bold = "**굵게** 쓴 문장"
        self.assertIn("leak-15", self.leak(S.paragraph(2) + "\n\n" + bold).signals)
        for kind in (PAGES, BLOGGER):
            with self.subTest(kind=kind):
                self.assertEqual(self.leak(S.paragraph(2) + "\n\n" + bold, kind=kind).state, OK)
                self.assertEqual(self.leak("# 소제목 줄\n\n" + S.paragraph(2), kind=kind).state, OK)
        self.assertEqual(self.leak("## 소제목\n\n" + bold).state, OK)                    # 소제목(`#` 줄)이 있는 네이버 글은 마크다운으로 읽는다
        self.assertEqual(self.leak("# 소제목 줄\n\n" + S.paragraph(2)).state, OK)

    def test_the_markdown_exemption_list_is_exactly_the_bold_and_heading_lines(self):
        self.assertEqual(q.LEAK_RULES_MARKDOWN_OK, (15, 16))
        by_number = {rule.number: rule for rule in rules.AI_LEAK_RULES}
        for number in q.LEAK_RULES_MARKDOWN_OK:
            self.assertIn(number, by_number)
        self.assertIn("**", rules.AI_LEAK_RULES[14].pattern.replace("\\", ""))                      # 15번 줄은 굵게 표시(`**`)다
        self.assertIn("#", rules.AI_LEAK_RULES[15].pattern)                                         # 16번 줄은 제목 줄(`#`)이다

    def test_pages_and_blogger_still_catch_the_other_lines(self):
        for kind in (PAGES, BLOGGER):
            with self.subTest(kind=kind):
                self.assertIn("leak-05", self.leak(S.paragraph(2) + "\n\n죄송합니다. 다시 쓸게요", kind=kind).signals)

    def test_the_title_is_checked_too(self):
        item = self.leak(S.paragraph(3), title="죄송합니다. 다시 쓸게요")
        self.assertEqual((item.state, item.signals), (HINT, ("leak-05",)))

    def test_a_title_longer_than_the_reading_limit_is_still_read_and_never_filled_in_as_sufficient(self):
        """조각 읽기는 길이와 상관없이 선형이라 긴 제목도 읽는다 — 읽지 않고 '충분' 으로 채우면 제목에 흘림이 있어도 깨끗하다고 말하게 된다."""
        for title in ("가" * (rules.REPLY_LIMIT_MAX + 500) + " 죄송합니다. 다시 쓸게요", "[대상" * (rules.REPLY_LIMIT_MAX // 3 + 500) + "]", "\n".join(["가" * 300] * (rules.REPLY_LIMIT_MAX // 300 + 5)) + "\nTODO: 나중에"):
            with self.subTest(size=len(title)):
                self.assertGreater(len(title), rules.REPLY_LIMIT_MAX)
                self.assertLessEqual(len(title), garbage.MAX_SCAN_CHARS)
                item = self.leak(S.paragraph(2), title=title)
                self.assertEqual(item.state, HINT)
                self.assertGreaterEqual(item.measure("leak_hits"), 1)
        clean = self.leak(S.paragraph(2), title="가" * (rules.REPLY_LIMIT_MAX + 500))
        self.assertEqual((clean.state, clean.measure("leak_hits")), (OK, 0))

    def test_several_hits_are_counted_and_the_rule_numbers_are_listed_once_in_order(self):
        body = S.paragraph(2) + "\n\n죄송합니다. 다시 쓸게요\n\nTODO: 나중에 채우기\n\n죄송합니다. 한 번 더"
        item = self.leak(body)
        self.assertEqual(item.signals, ("leak-05", "leak-13"))
        self.assertEqual(item.measure("leak_hits"), 3)

    def test_clean_sentences_and_titles_do_not_hit(self):
        for text in CLEAN_BODY:
            with self.subTest(text=text):
                self.assertEqual(self.leak(S.paragraph(2) + "\n\n" + text).state, OK)
        for title in CLEAN_TITLES:
            with self.subTest(title=title):
                self.assertEqual(self.leak(S.paragraph(2), title=title).state, OK)

    def test_a_hit_after_the_first_reading_piece_is_still_found(self):
        lines = ["가" * 100] * (rules.REPLY_LIMIT_MAX // 100 + 20)
        body = "\n".join(lines) + "\n죄송합니다. 다시 쓸게요"
        self.assertGreater(len(body), rules.REPLY_LIMIT_MAX)
        self.assertIn("leak-05", self.leak(body).signals)

    def test_a_hit_inside_one_very_long_line_is_still_found_near_a_piece_edge(self):
        line = "가" * (rules.REPLY_LIMIT_MAX - 3)
        self.assertEqual(self.leak(line + "\n죄송합니다. 다시 쓸게요").signals, ("leak-05",))

    def test_a_long_whitespace_run_is_folded_and_the_rest_is_still_read(self):
        body = S.paragraph(2) + " " * (rules.MAX_WHITESPACE_RUN * 3) + "\n죄송합니다. 다시 쓸게요"
        self.assertEqual(self.leak(body).signals, ("leak-05",))

    def test_a_run_of_blanks_with_invisible_characters_between_is_one_run_and_the_rest_is_still_read(self):
        """AI-4 의 `has_long_whitespace_run` 이 고른 모양의 글을 보는 이유와 같다 — 보이지 않는 서식 문자를 끼워 이음을 끊어 놓아도 접힌다(접은 뒤의 글에는 긴 이음이 없다)."""
        body = S.paragraph(2) + "\n" + " ​" * (rules.MAX_WHITESPACE_RUN * 3) + "\n죄송합니다. 다시 쓸게요"
        self.assertEqual(self.leak(body).signals, ("leak-05",))

    def test_a_whitespace_run_is_folded_into_a_paragraph_break_only_when_it_is_longer_than_the_limit(self):
        """WIP8 T-2(Q N-5) — 긴 공백 접기(`_LONG_WHITESPACE`)의 문턱 경계를 시간이 아니라 모양으로 못박는다: 공백(탭 섞인 것도)만 `MAX_WHITESPACE_RUN` 개 이어진 뒤의 '제목:' 은 줄 머리가 아니라서 AI 흘림(12번)에 걸리지 않고,
        하나만 더 길어지면(한도+1·한도+2) 줄바꿈 둘로 접혀 줄 머리가 되어 걸린다 — 문턱을 한도+2 로 올리거나(변이 X02) 한도로 내리면(X03) 이 시험이 빨개진다. 본문과 제목 둘 다."""
        limit = rules.MAX_WHITESPACE_RUN
        for filler_name, filler in (("공백", " "), ("공백과 탭", " \t")):
            for run, folded in ((limit - 1, False), (limit, False), (limit + 1, True), (limit + 2, True)):
                gap = (filler * run)[:run]
                self.assertEqual(len(gap), run)
                with self.subTest(filler=filler_name, run=run):
                    for place, item in (("본문", self.leak(S.paragraph(2) + "\n\n가" + gap + "제목: 안내")), ("제목", self.leak(S.paragraph(2), title="가" + gap + "제목: 안내"))):
                        self.assertEqual((item.state, item.signals), (HINT, ("leak-12",)) if folded else (OK, ()), place)

    def test_a_phrase_cut_in_two_by_a_piece_edge_inside_one_very_long_line_is_missed_as_the_row_admits(self):
        """알려진 한계(결정 D-1117 ⑨) — 줄바꿈 없이 `REPLY_LIMIT_MAX` 자를 넘는 한 줄은 그 자리에서 잘라 읽어 자르는 곳에 걸친 표현은 놓친다. 줄 경계에서 자르는 보통의 글에는 일어나지 않는다."""
        line = "가" * (rules.REPLY_LIMIT_MAX - 1) + "죄송합니다. 다시 쓸게요"
        self.assertEqual(self.leak(line).state, OK)
        self.assertEqual(self.leak("가" * (rules.REPLY_LIMIT_MAX - 1) + " 죄송합니다. 다시 쓸게요").signals, ("leak-05",))          # 자르는 자리가 표현 앞이면 읽힌다

    def test_the_basis_is_the_size_of_the_table(self):
        self.assertEqual(self.leak(S.paragraph(2)).basis_value("quality_rules.AI_LEAK_RULES"), len(rules.AI_LEAK_RULES))

    def test_empty_and_too_long_cannot_be_measured(self):
        self.assertEqual(self.leak("").reason, q.REASON_EMPTY)
        self.assertEqual(self.leak(S.solid(garbage.MAX_SCAN_CHARS + 1)).reason, q.REASON_TOO_LONG)


class NoInventTest(unittest.TestCase):
    """지표 7 — 지어내지 않기: `check/claims` 의 위반(경고)·확인 권장(참고 신호), 사용자가 입력한 문장은 예외."""

    def invent(self, body, title="제목", **kwargs):
        return result(q.NO_INVENT, title=title, body=body, **kwargs)

    def test_each_violation_sentence_is_a_warning_with_its_category(self):
        for sentence, categories in ((S.CLAIM_VISIT, {"experience_visit"}), (S.CLAIM_BUY, {"experience_buy"}), (S.CLAIM_USE, {"experience_use", "experience_effect"})):
            with self.subTest(sentence=sentence):
                item = self.invent(S.paragraph(2) + " " + sentence)
                self.assertEqual((item.state, item.level), (LACKING, WARN))
                self.assertEqual(set(item.signals), categories)
                self.assertEqual((item.measure("violations"), item.measure("reviews")), (len(categories), 0))
                self.assertEqual(item.gap, len(categories))

    def test_a_review_only_is_a_hint_and_not_a_shortfall(self):
        item = self.invent(S.paragraph(2) + " " + S.REVIEW_PRICE)
        self.assertEqual((item.state, item.level, item.signals), (HINT, NONE, ("price",)))
        self.assertEqual((item.measure("violations"), item.measure("reviews"), item.gap), (0, 1, 1))

    def test_a_violation_wins_over_a_review_and_both_are_counted(self):
        item = self.invent(S.paragraph(2) + " " + S.REVIEW_PRICE + " " + S.CLAIM_BUY)
        self.assertEqual((item.state, item.level, item.signals), (LACKING, WARN, ("experience_buy", "price")))
        self.assertEqual((item.measure("violations"), item.measure("reviews"), item.gap), (1, 1, 1))

    def test_the_signals_follow_the_order_of_the_claim_tables_not_of_the_text(self):
        item = self.invent(S.paragraph(2) + " " + S.CLAIM_BUY + " " + S.CLAIM_VISIT + " " + S.REVIEW_PRICE)
        self.assertEqual(item.signals, ("experience_visit", "experience_buy", "price"))
        order = (*claims.VIOLATIONS, *claims.REVIEWS)
        self.assertEqual(list(item.signals), [name for name in order if name in item.signals])

    def test_clean_prose_is_sufficient(self):
        item = self.invent(S.paragraph(4))
        self.assertEqual((item.state, item.signals, item.gap), (OK, (), 0))

    def test_the_basis_is_the_size_of_the_claim_tables_and_the_experience_flag(self):
        item = self.invent(S.paragraph(2), materials=q.Materials(experience_given=True))
        self.assertEqual((item.basis_value("claims.VIOLATIONS"), item.basis_value("claims.REVIEWS"), item.basis_value("experience_given")), (len(claims.VIOLATIONS), len(claims.REVIEWS), 1))

    def test_a_sentence_the_user_gave_is_exempt_only_when_the_user_gave_an_experience(self):
        user = S.CLAIM_VISIT
        body = S.paragraph(2) + " " + user
        self.assertEqual(self.invent(body, materials=q.Materials(experience_given=True, user_sentences=(user,))).state, OK)
        self.assertEqual(self.invent(body, materials=q.Materials(experience_given=False, user_sentences=(user,))).state, LACKING)
        self.assertEqual(self.invent(body, materials=q.Materials(experience_given=True)).state, LACKING)

    def test_a_must_include_sentence_is_exempt_too(self):
        user = S.CLAIM_BUY
        self.assertEqual(self.invent(S.paragraph(2) + " " + user, materials=q.Materials(experience_given=True, must_include=(user,))).state, OK)
        self.assertEqual(self.invent(S.paragraph(2) + " " + user, materials=q.Materials(experience_given=False, must_include=(user,))).state, LACKING)

    def test_the_exemption_is_for_the_same_sentence_only_not_for_one_that_merely_overlaps(self):
        user = S.CLAIM_VISIT
        overlapping = "지난달에 제주도에 다녀왔습니다 그리고 이 제품을 구매했습니다."
        item = self.invent(S.paragraph(2) + " " + overlapping, materials=q.Materials(experience_given=True, user_sentences=(user,)))
        self.assertEqual(item.state, LACKING)
        other = self.invent(S.paragraph(2) + " " + S.CLAIM_BUY, materials=q.Materials(experience_given=True, user_sentences=(user,)))
        self.assertEqual(other.state, LACKING)

    def test_the_exemption_ignores_spacing_and_punctuation_like_the_claim_check(self):
        user = "지난달에 제주도에 다녀왔습니다"
        body = S.paragraph(2) + " 지난달에  제주도에 다녀왔습니다!"
        self.assertEqual(self.invent(body, materials=q.Materials(experience_given=True, user_sentences=(user,))).state, OK)

    def test_the_exemption_matches_the_claim_check_called_directly(self):
        user = S.CLAIM_VISIT
        sentences = claims.split_sentences(S.paragraph(2) + " " + user)
        direct = claims.find_claims(sentences, experience_given=True, user_sentences=(user,))
        item = self.invent(S.paragraph(2) + " " + user, materials=q.Materials(experience_given=True, user_sentences=(user,)))
        self.assertEqual((len([claim for claim in direct if claims.is_violation(claim.category)]), item.measure("violations")), (0, 0))

    def test_the_title_gets_the_same_exemption(self):
        user = S.CLAIM_BUY
        given = q.Materials(experience_given=True, user_sentences=(user,))
        self.assertEqual(self.invent(S.paragraph(3), title=user, materials=given).state, OK)
        self.assertEqual(self.invent(S.paragraph(3), title=user).state, LACKING)

    def test_the_same_claim_in_the_title_and_in_the_body_is_counted_twice(self):
        item = self.invent(S.paragraph(2) + " " + S.CLAIM_BUY, title=S.CLAIM_BUY)
        self.assertEqual(item.measure("violations"), 2)

    def test_it_is_the_same_for_every_kind_of_post(self):
        for kind in (NAVER, PAGES, BLOGGER):
            with self.subTest(kind=kind):
                self.assertEqual(self.invent(S.paragraph(2) + " " + S.CLAIM_BUY, kind=kind).signals, ("experience_buy",))

    def test_the_sentences_the_user_gave_never_reach_the_result(self):
        item = self.invent(S.paragraph(2) + " " + S.CANARY_USER, materials=q.Materials(experience_given=True, user_sentences=(S.CANARY_USER,), must_include=(S.CANARY_USER,)))
        self.assertNotIn("카나리아", repr(item))

    def test_a_malformed_flag_is_a_value_error(self):
        for bad in (1, "yes", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    q.assess("제목", "글", materials=q.Materials(experience_given=bad))

    def test_empty_and_too_long_cannot_be_measured(self):
        self.assertEqual(self.invent("").reason, q.REASON_EMPTY)
        self.assertEqual(self.invent(S.solid(garbage.MAX_SCAN_CHARS + 1)).reason, q.REASON_TOO_LONG)


class AdviceTest(unittest.TestCase):
    """지표 8 — 건강·금융·법률 단정: 민감 낱말이 든 문장에 단정 낱말이 함께 있으면 경고. `content/body_bank` 의 낱말 표를 읽는다(층 규칙 때문에 `ui/core` 의 판정을 부를 수 없다)."""

    def advice(self, body, title="제목", **kwargs):
        return result(q.ADVICE, title=title, body=body, **kwargs)

    def test_each_domain_with_an_assertion_is_a_warning(self):
        for sentence, domain in ((S.ADVICE_HEALTH, "health"), (S.ADVICE_FINANCE, "finance"), (S.ADVICE_LEGAL, "legal")):
            with self.subTest(domain=domain):
                item = self.advice(S.paragraph(2) + " " + sentence)
                self.assertEqual((item.state, item.level, item.signals), (LACKING, WARN, (domain,)))
                self.assertEqual((item.measure("flagged_sentences"), item.measure("sensitive_sentences"), item.gap), (1, 1, 1))

    def test_a_sensitive_sentence_without_an_assertion_is_sufficient_but_counted(self):
        item = self.advice(S.paragraph(2) + " " + S.SENSITIVE_PLAIN)
        self.assertEqual((item.state, item.signals, item.measure("flagged_sentences"), item.measure("sensitive_sentences")), (OK, (), 0, 1))

    def test_an_assertion_without_a_sensitive_word_is_not_flagged(self):
        item = self.advice(S.paragraph(2) + " 이 방법이 반드시 최고예요.")
        self.assertEqual((item.state, item.measure("sensitive_sentences")), (OK, 0))

    def test_the_signals_follow_the_table_order_and_the_gap_counts_sentences(self):
        item = self.advice(S.paragraph(2) + " " + S.ADVICE_LEGAL + " " + S.ADVICE_HEALTH + " " + S.ADVICE_HEALTH.replace("당뇨", "고혈압"))
        self.assertEqual(item.signals, ("health", "legal"))
        self.assertEqual((item.gap, item.measure("flagged_sentences")), (3, 3))
        self.assertEqual(list(item.signals), [name for name in body_bank.SENSITIVE_WORDS if name in item.signals])

    def test_the_title_is_checked_too(self):
        item = self.advice(S.paragraph(3), title=S.ADVICE_FINANCE)
        self.assertEqual((item.state, item.signals), (LACKING, ("finance",)))

    def test_the_basis_is_the_size_of_the_word_tables_and_the_known_limits_are_noted(self):
        item = self.advice(S.paragraph(2))
        self.assertEqual(item.basis_value("body_bank.SENSITIVE_WORDS"), sum(len(words) for words in body_bank.SENSITIVE_WORDS.values()))
        self.assertEqual(item.basis_value("body_bank.ASSERTION_WORDS"), len(body_bank.ASSERTION_WORDS))
        self.assertEqual(set(item.notes), {q.NOTE_STOP_STAGE_UNCHECKED, q.NOTE_CONSULT_DENIAL_UNCHECKED})

    def test_it_is_the_same_for_every_kind_of_post(self):
        for kind in (NAVER, PAGES, BLOGGER):
            with self.subTest(kind=kind):
                self.assertEqual(self.advice(S.paragraph(2) + " " + S.ADVICE_HEALTH, kind=kind).signals, ("health",))

    def test_empty_and_too_long_cannot_be_measured(self):
        self.assertEqual(self.advice("").reason, q.REASON_EMPTY)
        self.assertEqual(self.advice(S.solid(garbage.MAX_SCAN_CHARS + 1)).reason, q.REASON_TOO_LONG)


class TitleTest(unittest.TestCase):
    """지표 10 — 제목: 길이(프로필 `max_title_chars`·Pages·Blogger 는 부르는 쪽의 값이나 글 모델의 상한)·AI-4 의 제목 금칙 표·프로필 금칙 표현."""

    def title(self, title, body="", **kwargs):
        return result(q.TITLE, title=title, body=body or S.paragraph(3), **kwargs)

    def test_the_length_boundary_is_the_profile_value_and_a_fake_profile_moves_it(self):
        for limit in (20, 35):
            fake = S.profile(max_title_chars=limit)
            for size, signals in ((limit, ()), (limit + 1, ("title_long",))):
                with self.subTest(limit=limit, size=size):
                    item = self.title(S.solid(size), profile=fake)
                    self.assertEqual(item.signals, signals)
                    self.assertEqual((item.state, item.measure("title_chars"), item.basis_value("profile.max_title_chars")), (LACKING if signals else OK, size, limit))

    def test_the_default_profile_is_read_without_a_profile(self):
        limit = rules.profile_value(None, "max_title_chars")
        self.assertEqual(self.title(S.solid(limit)).state, OK)
        item = self.title(S.solid(limit + 1))
        self.assertEqual((item.signals, item.gap, item.level), (("title_long",), 1, WARN))
        self.assertIn(q.NOTE_DEFAULT_PROFILE, item.notes)
        self.assertNotIn(q.NOTE_DEFAULT_PROFILE, self.title(S.solid(limit), profile=S.profile(max_title_chars=limit)).notes)

    def test_extra_spaces_are_squeezed_before_counting(self):
        fake = S.profile(max_title_chars=5)
        self.assertEqual(self.title("가   나   다", profile=fake).measure("title_chars"), 5)
        self.assertEqual(self.title("  가나다  ", profile=fake).measure("title_chars"), 3)

    def test_pages_and_blogger_use_the_callers_limit_or_the_model_limit(self):
        for kind in (PAGES, BLOGGER):
            with self.subTest(kind=kind):
                self.assertEqual(self.title(S.solid(MAX_TITLE), kind=kind).state, OK)
                self.assertEqual(self.title(S.solid(MAX_TITLE + 1), kind=kind).signals, ("title_long",))
                given = q.Materials(title_max_chars=12)
                self.assertEqual(self.title(S.solid(12), kind=kind, materials=given).state, OK)
                item = self.title(S.solid(13), kind=kind, materials=given)
                self.assertEqual((item.signals, item.basis_value("title_max_chars")), (("title_long",), 12))

    def test_every_title_ban_line_is_seen_and_its_neighbour_is_not(self):
        seen = set()
        for number, bad, neighbour in TITLE_CASES:
            seen.add(number)
            with self.subTest(number=number, bad=bad):
                item = self.title(bad)
                self.assertIn("title_ban", item.signals)
                self.assertGreaterEqual(item.measure("ban_hits"), 1)
                self.assertEqual((item.state, item.level), (LACKING, WARN))
                self.assertNotIn("title_ban", self.title(neighbour).signals)
        self.assertEqual(seen, set(range(1, len(rules.TITLE_BAN_RULES) + 1)))

    def test_clean_titles_do_not_hit(self):
        for title in CLEAN_TITLES:
            with self.subTest(title=title):
                self.assertEqual(self.title(title).state, OK)

    def test_the_profile_forbidden_phrases_are_checked_and_counted_in_the_basis(self):
        fake = S.profile(max_title_chars=60, forbidden_phrases=("금칙어", "또 다른 표현"))
        item = self.title("금칙어가 들어간 제목", profile=fake)
        self.assertEqual((item.state, item.signals, item.measure("forbidden_hits"), item.basis_value("profile.forbidden_phrases")), (LACKING, ("title_forbidden",), 1, 2))
        self.assertEqual(self.title("평범한 제목", profile=fake).state, OK)
        self.assertEqual(self.title("금칙어가 들어간 제목", profile=S.profile(max_title_chars=60)).state, OK)

    def test_a_title_hits_both_tables_and_the_length_rule_and_the_gap_adds_them_up(self):
        fake = S.profile(max_title_chars=8, forbidden_phrases=("금칙어",))
        item = self.title("충격적인 금칙어 제목이 너무 길어요", profile=fake)
        self.assertEqual(item.signals, ("title_long", "title_ban", "title_forbidden"))
        self.assertEqual((item.measure("ban_hits"), item.measure("forbidden_hits")), (1, 1))
        self.assertEqual(item.gap, (len("충격적인 금칙어 제목이 너무 길어요") - 8) + 2)

    def test_the_title_alone_is_enough_even_when_the_body_is_empty_and_an_empty_title_is_unknown(self):
        self.assertEqual(result(q.TITLE, title="좋은 제목", body="").state, OK)
        for title in ("", "   ", "​​", "\n\t"):
            with self.subTest(title=repr(title)):
                item = result(q.TITLE, title=title, body=S.paragraph(3))
                self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_EMPTY))

    def test_a_title_above_the_table_reading_limit_skips_the_table_and_says_so(self):
        limit = rules.reply_limit(rules.KIND_TITLE, None, None)
        item = self.title(S.solid(limit + 1))
        self.assertIn(q.NOTE_TITLE_NOT_SCANNED, item.notes)
        self.assertEqual((item.signals, item.measure("ban_hits")), (("title_long",), 0))
        self.assertNotIn(q.NOTE_TITLE_NOT_SCANNED, self.title(S.solid(limit)).notes)

    def test_the_promise_note_is_always_there_because_the_match_with_the_body_is_not_measured(self):
        self.assertIn(q.NOTE_PROMISE_UNCHECKED, self.title("평범한 제목").notes)
        self.assertEqual(self.title("평범한 제목", body=S.paragraph(3, 9)).signals, ())

    def test_the_basis_is_the_size_of_the_ban_table(self):
        self.assertEqual(self.title("평범한 제목").basis_value("quality_rules.TITLE_BAN_RULES"), len(rules.TITLE_BAN_RULES))


class PrivacyTest(unittest.TestCase):
    """지표 14 — 비밀·개인 정보: 기존 탐지기(`security/*`·사진 정리의 주민·카드 번호 모양 검사)를 부른다. 전화·이메일·실명·주소는 **아직 못 찾는다**(알려진 한계 — 알림으로 남기고 시험이 못박는다)."""

    def privacy(self, body, title="제목", **kwargs):
        return result(q.PRIVACY, title=title, body=body, **kwargs)

    def test_secret_shaped_values_are_a_warning(self):
        for name, value in (("token", S.fake_token()), ("aws", S.fake_aws_key()), ("named", S.fake_named_secret())):
            with self.subTest(name=name):
                item = self.privacy(S.paragraph(2) + " " + value)
                self.assertEqual((item.state, item.level, item.signals), (LACKING, WARN, ("secret",)))
                self.assertEqual((item.measure("secret_findings"), item.gap), (1, 1))

    def test_the_named_secret_detector_alone_finds_the_named_sample_and_each_named_secret_counts_once(self):
        """WIP7 R5 — '이름 = 값' 꼴의 비밀은 `named_secret_spans` 만 찾는다(토큰 머리 탐지기도 모양 검사도 못 찾는 표본이다). 옛 표본은 모양 검사도 잡아서 그 호출을 빼도 초록이었다.
        표본 하나는 그 탐지기 하나만의 몫이고, 이름 붙은 비밀이 둘이면 둘로 센다(하나로 뭉치지 않는다)."""
        from chanceblog_desktop.security import scan, shape
        second = S.fake_named_secret("pass" + "word", value=("Lm2Nb1", "Vc0Xz9", "Qa8Ws7", "Ed6"))
        one = S.paragraph(2) + " " + S.fake_named_secret()
        two = one + " " + S.paragraph(1, 9) + " " + second
        self.assertEqual((len(scan.scan_secrets(one)), len(shape.named_secret_spans(one)), shape.looks_secret(one)), (0, 1, False))
        item = self.privacy(one)
        self.assertEqual((item.state, item.signals, item.measure("secret_findings"), item.gap), (LACKING, ("secret",), 1, 1))
        self.assertEqual((len(scan.scan_secrets(two)), len(shape.named_secret_spans(two)), shape.looks_secret(two)), (0, 2, False))
        item = self.privacy(two)
        self.assertEqual((item.state, item.signals, item.measure("secret_findings"), item.gap), (LACKING, ("secret",), 2, 2))
        self.assertEqual(self.privacy(S.paragraph(2) + " " + second).measure("secret_findings"), 1)

    def test_a_token_and_an_aws_key_in_one_post_are_two_findings_because_the_token_detector_is_called(self):
        """WIP8 T-1(Q N-1) — 표본을 하나씩만 넣는 시험은 토큰도 AWS 키도 '하나' 라서 토큰 머리 탐지기(`scan.scan_secrets`)의 호출을 빼도 모양 검사(`looks_secret`)가 하나로 메워 초록이었다.
        둘이 한 글에 함께 있으면 둘로 센다 — 호출을 빼면 하나가 되어 빨개진다(제목에 하나·본문에 하나여도 합쳐 둘이다). 값은 실행 때 조각을 이어 만든다."""
        from chanceblog_desktop.security import scan, shape
        body = S.paragraph(2) + " " + S.fake_token() + " " + S.paragraph(1, 9) + " " + S.fake_aws_key()
        self.assertEqual((len(scan.scan_secrets(body)), len(shape.named_secret_spans(body))), (2, 0))
        item = self.privacy(body)
        self.assertEqual((item.state, item.signals, item.measure("secret_findings"), item.gap), (LACKING, ("secret",), 2, 2))
        split = self.privacy(S.paragraph(3) + " " + S.fake_aws_key(), title="제목 " + S.fake_token())
        self.assertEqual((split.signals, split.measure("secret_findings"), split.gap), (("secret",), 2, 2))

    def test_a_secret_in_the_title_is_found_too(self):
        item = self.privacy(S.paragraph(3), title="제목 " + S.fake_token())
        self.assertEqual((item.state, item.signals), (LACKING, ("secret",)))

    def test_resident_and_card_number_shapes_are_found_and_look_alikes_are_not(self):
        for value in (S.fake_resident_number(), S.fake_card_number()):
            with self.subTest(value=len(value)):
                item = self.privacy(S.paragraph(2) + " " + value)
                self.assertEqual((item.state, item.signals, item.measure("personal_numbers")), (LACKING, ("personal_number",), 1))
        for value in ("901301-1234567", "4111 1111 1111 1112", "2026-10-30", "전화 12345"):
            with self.subTest(value=value):
                self.assertEqual(self.privacy(S.paragraph(2) + " " + value).measure("personal_numbers"), 0)

    def test_a_personal_number_in_the_title_is_found_too(self):
        self.assertEqual(self.privacy(S.paragraph(3), title=S.fake_resident_number()).signals, ("personal_number",))

    def test_the_local_path_flag_comes_from_the_caller(self):
        found = self.privacy(S.paragraph(3), materials=q.Materials(local_path_found=True))
        self.assertEqual((found.state, found.signals, found.measure("local_path"), found.gap), (LACKING, ("local_path",), 1, 1))
        clear = self.privacy(S.paragraph(3), materials=q.Materials(local_path_found=False))
        self.assertEqual((clear.state, clear.measure("local_path"), q.NOTE_LOCAL_PATH_UNCHECKED in clear.notes), (OK, 0, False))
        unknown = self.privacy(S.paragraph(3))
        self.assertEqual((unknown.state, unknown.measure("local_path"), q.NOTE_LOCAL_PATH_UNCHECKED in unknown.notes), (OK, None, True))

    def test_a_malformed_local_path_flag_is_a_value_error(self):
        for bad in (1, "yes", 0):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    q.assess("제목", "글", materials=q.Materials(local_path_found=bad))

    def test_the_findings_add_up(self):
        body = S.paragraph(2) + " " + S.fake_token() + " " + S.fake_resident_number()
        item = self.privacy(body, materials=q.Materials(local_path_found=True))
        self.assertEqual((item.signals, item.gap), (("secret", "personal_number", "local_path"), 3))

    def test_phone_email_name_and_address_are_a_known_limit_and_are_not_found(self):
        for value in ("전화 010-1234-5678 로 연락 주세요", "메일은 someone@example.com 입니다", "서울시 가나구 다라로 12 에 있어요"):
            with self.subTest(value=value):
                item = self.privacy(S.paragraph(2) + " " + value)
                self.assertEqual((item.state, item.signals), (OK, ()))
                self.assertIn(q.NOTE_LIMIT_PERSONAL, item.notes)

    def test_the_sheet_adds_no_new_way_around_the_existing_secret_detectors(self):
        """비밀 모양을 공백·제로폭 글자·줄바꿈·결합 글자 이음으로 갈라 넣어도 점검표는 기존 탐지기와 같은 판정을 한다(우회를 새로 만들지 않는다 — 기존 탐지기가 못 잡는 모양은 점검표도 못 잡는 알려진 한계다)."""
        from chanceblog_desktop.security import scan, shape
        token = S.fake_token()
        for name, glue in (("space", " "), ("zero-width space", chr(0x200B)), ("zero-width joiner", chr(0x200D)), ("newline", "\n"), ("marks", chr(0x301) * 5), ("marks over the cap", chr(0x301) * (q.MAX_MARK_RUN + 5))):
            with self.subTest(glue=name):
                body = S.paragraph(2) + "\n\n" + token[:7] + glue + token[7:] + "\n\n" + S.paragraph(1)
                existing = len(scan.scan_secrets(body)) + len(shape.named_secret_spans(body)) or int(shape.looks_secret(body))
                self.assertEqual(self.privacy(body).measure("secret_findings"), existing)

    def test_the_note_of_the_known_limit_is_always_there(self):
        self.assertIn(q.NOTE_LIMIT_PERSONAL, self.privacy(S.paragraph(3)).notes)
        self.assertIn(q.NOTE_LIMIT_PERSONAL, self.privacy(S.paragraph(3) + " " + S.fake_token()).notes)

    def test_it_is_the_same_for_every_kind_of_post(self):
        for kind in (NAVER, PAGES, BLOGGER):
            with self.subTest(kind=kind):
                self.assertEqual(self.privacy(S.paragraph(2) + " " + S.fake_token(), kind=kind).signals, ("secret",))

    def test_empty_and_too_long_cannot_be_measured(self):
        self.assertEqual(self.privacy("").reason, q.REASON_EMPTY)
        self.assertEqual(self.privacy(S.solid(garbage.MAX_SCAN_CHARS + 1)).reason, q.REASON_TOO_LONG)


if __name__ == "__main__":
    unittest.main()
