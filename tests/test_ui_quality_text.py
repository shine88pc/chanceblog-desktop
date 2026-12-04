"""글 품질 점검표 문구 시험 — `ui/core/quality_text.py` (AI-1a, 결정 D-1117). Qt 가 없다.

지키는 것:
  · 문구 표 `QUALITY_T` 의 열쇠는 코드(상태·단계·지표·AI 도움 표지·재지 못한 이유·알림·보완 방식)에서 나오는 것과 **정확히 같다**(빠진 문구도 남는 문구도 없다) — 모든 열쇠가 `quality_` 로 시작한다.
  · 모든 문구가 화면 문구 표의 규칙을 지킨다: 결과를 약속하는 말(`text.FORBIDDEN`)·영문 오류 코드·예외 글·물결표·웹 주소가 없고, 점수·등급·합격 같은 판정 말과 개발 용어가 없고,
    'AI 에 자동으로 보낸다' 같은 약속이 없다(이 갈래는 호출을 모른다).
  · 점검표가 낼 수 있는 모든 코드는 문구가 있고, 문구가 있는 모든 코드는 실제로 나올 수 있다(둘이 어긋나면 빨개진다).
  · 보완 요약은 **지표 이름·숫자·'늘었어요/줄었어요' 같은 고정 말로만** 만든다 — 줄마다 문구 틀과 정확히 맞는지, CANARY 문장(제목·본문·사용자 입력)이 어디에도 없는지 확인한다.
  · 소스는 순수하다 — Qt·화면 문구 표(`text`)·시계·파일·접속이 없고, 새 파일이 사진 연동 소스 훑기에 걸리지 않는다.
  · 코드와 문장의 짝이 맞고(`PairingTest`), 자동 항목의 회색 이유가 부족이 남은 글에서도 참이며(`ModeSentenceTruthTest`), AI 를 말하는 문구는 허용 목록에 있는 것뿐이다(`TableTest` 의 K-5 시험) — WIP7.
모든 글은 지어낸 예시다.
"""
import ast
import dataclasses
import re
import unittest
from pathlib import Path

import quality_samples as S

from chanceblog_desktop.check import garbage, similarity
from chanceblog_desktop.content import quality as q
from chanceblog_desktop.content import style_stats
from chanceblog_desktop.ui.core import quality_text as qt
from chanceblog_desktop.ui.core import text

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "quality_text.py"
TILDE = chr(0x7E)
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
FIXED_MESSAGE = "모르는 코드라 문구를 찾지 못했다"
OK, LACKING, HINT, UNKNOWN, NA = q.STATE_OK, q.STATE_LACKING, q.STATE_HINT, q.STATE_UNKNOWN, q.STATE_NA
WARN, ADVISE, NONE = q.LEVEL_WARN, q.LEVEL_ADVISE, q.LEVEL_NONE


def report_with(overrides=None, kind=q.KIND_NAVER):
    results = {metric: q.MetricResult(metric, OK) for metric in q.METRICS}
    results.update(overrides or {})
    return q.QualityReport(kind, tuple(results[metric] for metric in q.METRICS))


def lacking(metric, level=WARN, gap=1, **kwargs):
    return q.MetricResult(metric, LACKING, level, "", gap, **kwargs)


def hint(metric, gap=1, **kwargs):
    return q.MetricResult(metric, HINT, gap=gap, **kwargs)


def unknown(metric, reason=q.REASON_EMPTY, **kwargs):
    return q.MetricResult(metric, UNKNOWN, reason=reason, **kwargs)


def ok(metric, **kwargs):
    return q.MetricResult(metric, OK, **kwargs)


def expected_keys():
    keys = {f"quality_state_{state}" for state in q.STATES} | {f"quality_state_{state}_line" for state in q.STATES}
    keys |= {f"quality_level_{level}" for level in q.LEVELS if level} | {f"quality_level_{level}_line" for level in q.LEVELS if level}
    keys |= {f"quality_metric_{q.METRIC_KEYS[metric]}" for metric in q.METRICS}
    keys |= {f"quality_ai_{mark}" for mark in q.AI_VALUES} | {f"quality_ai_{mark}_long" for mark in q.AI_VALUES}
    keys |= {f"quality_unknown_{reason}" for reason in q.REASONS}
    keys |= {"quality_na_season"}
    keys |= {f"quality_note_{note}" for note in q.NOTES}
    keys |= {f"quality_mode_{mode}" for mode in q.MODES} | {f"quality_mode_none_{mode}" for mode in q.MODES}
    keys |= {"quality_mode_unmeasured", "quality_mode_unmeasured_why", "quality_mode_na"}
    keys |= {f"quality_mode_toomuch_{mode}" for mode in q.MODES if mode == q.MODE_AUTO or q.MODE_METRIC[mode] in q.REDUCE_ONLY_SIGNALS}
    keys |= {"quality_summary_title_some", "quality_summary_title_none", "quality_summary_worse_title", "quality_summary_state", "quality_summary_skipped", "quality_verb_up", "quality_verb_down"}
    for name, kind in qt.DELTA_KINDS.items():
        keys |= {f"quality_delta_{name}_up", f"quality_delta_{name}_down"} if kind == "flag" else {f"quality_delta_{name}"}
    return keys


# 모양이 문장인 열쇠(마침표로 끝난다) / 짧은 이름표·틀인 열쇠(마침표로 끝나지 않는다)
SENTENCE_PREFIXES = ("quality_unknown_", "quality_note_", "quality_mode_none_", "quality_mode_toomuch_", "quality_na_season", "quality_mode_unmeasured", "quality_mode_na", "quality_summary_skipped")


def is_sentence_key(key):
    return key.startswith(SENTENCE_PREFIXES)


class TableTest(unittest.TestCase):
    def test_the_keys_are_exactly_the_ones_the_codes_need_and_all_start_with_quality(self):
        self.assertEqual(set(qt.QUALITY_T), expected_keys())
        self.assertTrue(all(key.startswith("quality_") for key in qt.QUALITY_T))

    def test_the_delta_kinds_and_the_untold_measures_do_not_overlap_and_cover_what_the_checklist_measures(self):
        self.assertEqual(set(qt.DELTA_KINDS) & set(qt.UNTOLD_MEASURES), set())
        self.assertEqual(set(qt.DELTA_KINDS.values()), {"count", "permille", "flag"})
        measured = {value.name for kind in (q.KIND_NAVER, q.KIND_PAGES) for report in self.reports(kind) for item in report.results for value in (*item.measured,) if isinstance(value.value, int)}
        self.assertEqual(measured - set(qt.DELTA_KINDS) - set(qt.UNTOLD_MEASURES), set())
        self.assertEqual(len(qt.UNTOLD_MEASURES), len(set(qt.UNTOLD_MEASURES)))

    def reports(self, kind):
        body = S.markdown(3) + "\n\n" + S.CLAIM_BUY + " " + S.ADVICE_HEALTH + " 정말 정말 정말 좋아요 " + S.fake_token()
        return (q.assess("제목", body, kind=kind, materials=q.Materials(must_include=("반드시 넣을 사실입니다",), core_keywords=("작은 화분",), local_path_found=True, own_styles=self.styles(),
                                                                           other_posts=(similarity.Comparable("다른 글", S.paragraph(5, 300)),), season_months=(11, 12), today="2026-12-03")),
                q.assess("제목", S.markdown(3), kind=kind))

    def styles(self):
        return (style_stats.analyze(" ".join(chr(0xAC00 + index % 40) * 14 + "요." for index in range(50)), "md"), style_stats.analyze(" ".join(chr(0xAC00 + index % 40) * 24 + "요." for index in range(50)), "md"))

    def test_no_key_collides_with_the_shared_screen_table_unless_the_phrase_is_the_same(self):
        for key, value in qt.QUALITY_T.items():
            if key in text.T:
                self.assertEqual(text.T[key], value, key)

    def test_every_phrase_is_plain_text_without_promise_words_error_codes_tildes_or_web_addresses(self):
        for key, value in qt.QUALITY_T.items():
            with self.subTest(key=key):
                self.assertIsInstance(value, str)
                self.assertTrue(value)
                self.assertEqual(value, value.strip())
                self.assertNotIn("  ", value)
                self.assertNotRegex(value, r"[\n\r\t]")
                for word in text.FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotRegex(value, r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
                self.assertNotRegex(value, r"Traceback|Exception|Error\b")
                self.assertNotIn(TILDE, value)
                self.assertNotRegex(value, r"(?i)(https?|ftp)://|www[.]")
                if key != "quality_summary_state":                      # 이 틀은 자리표시와 기호뿐이다 — 이름·상태 이름표가 한글을 채운다
                    self.assertRegex(value, "[가-힣]")

    def test_there_is_no_verdict_word_and_no_developer_word(self):
        verdicts = ("점수", "등급", "합격", "불합격", "탈락", "신뢰도", "수준이", "좋은 글", "나쁜 글", "진단", "성향", "추천", "우수", "미달")
        developer = ("함수", "변수", "정규식", "정규 표현", "알고리즘", "파이썬", "예외", "모듈", "에러", "디버그", "서버", "API")
        for key, value in qt.QUALITY_T.items():
            for word in (*verdicts, *developer):
                self.assertNotIn(word, value, f"{key}: {word}")

    def test_there_is_no_promise_to_send_anything_to_the_ai_automatically(self):
        promises = ("자동으로", "알아서", "보내", "전송", "호출", "요청해", "업로드", "클라우드", "대신 써", "대신 고쳐")
        for key, value in qt.QUALITY_T.items():
            for word in promises:
                self.assertNotIn(word, value, f"{key}: {word}")

    AI_ALIASES = ("AI", "인공지능", "에이아이", "챗봇", "GPT", "Claude", "클로드", "Gemini", "제미나이")
    ALLOWED_AI_PHRASES = {      # AI 를 가리키는 문구 전부 — AI 가 무엇을 도울 수 있나·무엇을 맡기지 않나·무엇을 거르나만 말한다(스스로 한다는 약속이 아니다)
        "quality_metric_ai_leak": "AI 말투 흔적", "quality_metric_ai_notice": "AI 활용 표시",
        "quality_ai_yes": "AI 도움 가능", "quality_ai_conditional": "AI 도움 일부", "quality_ai_no": "AI 에 맡기지 않음", "quality_ai_na": "AI 해당 없음",
        "quality_ai_yes_long": "이 항목은 AI 가 보완을 도울 수 있어요", "quality_ai_conditional_long": "정해 둔 재료 안에서만 AI 가 도울 수 있어요", "quality_ai_no_long": "이 항목은 AI 에 맡기지 않고 직접 고쳐요",
        "quality_ai_na_long": "AI 가 쓴 답을 거르거나 표시하는 쪽 항목이라 AI 에 맡기는 일이 아니에요",
        "quality_unknown_NO_SLOT": "AI 를 반영했는지 남기는 칸이 아직 없어서 재지 못했어요.", "quality_delta_leak_hits": "AI 말투 흔적 {before}곳 → {after}곳 {verb}",
        "quality_mode_na": "이 항목은 AI 로 보완하는 일이 아니에요.", "quality_mode_none_auto": "AI 가 고칠 수 있는 부족한 곳은 없어요.",
    }

    def test_a_phrase_that_names_the_ai_is_only_one_of_the_allowed_ones_never_a_promise_that_it_acts_by_itself(self):
        """K-5(WIP7 Q-6) — AI 는 `보완하기` 단추를 눌렀을 때만 돈다. 금칙 낱말 목록은 'AI 가 바로 채워요'·'버튼 없이도 AI 가 고쳐요' 같은 약속을 못 잡으므로 거꾸로 막는다: AI 를 가리키는 문구는 허용 목록에 있는 것뿐이다."""
        found = {key: value for key, value in qt.QUALITY_T.items() if any(alias in value for alias in self.AI_ALIASES)}
        self.assertEqual(set(found.items()) - set(self.ALLOWED_AI_PHRASES.items()), set(), "허용 목록에 없는 문구가 AI 를 말한다 — AI 가 스스로 일한다고 약속하는 문구가 아닌지 보고 목록에 올린다")
        self.assertEqual(set(self.ALLOWED_AI_PHRASES) - set(found), set(), "허용 목록의 문구가 AI 를 말하지 않게 바뀌었다 — 목록도 함께 고친다")

    def test_sentences_end_with_a_period_and_the_short_labels_do_not(self):
        for key, value in qt.QUALITY_T.items():
            with self.subTest(key=key):
                if key == "quality_mode_unmeasured_why":
                    self.assertTrue(value.endswith("{why}"), value)                 # 이유 문장(마침표로 끝난다)이 뒤에 붙는다
                elif is_sentence_key(key):
                    self.assertTrue(value.endswith("."), value)
                else:
                    self.assertFalse(value.endswith("."), value)

    def test_the_phrases_are_short(self):
        for key, value in qt.QUALITY_T.items():
            limit = 90 if is_sentence_key(key) else 70 if "{" in value else 60 if key.endswith(("_line", "_long")) else 40
            self.assertLessEqual(len(value), limit, f"{key}: {len(value)}자")

    def test_the_placeholders_are_only_the_ones_each_template_takes(self):
        takes = {"quality_summary_state": {"name", "before", "after"}, "quality_summary_skipped": {"n"}, "quality_mode_unmeasured_why": {"why"}}
        for key, value in qt.QUALITY_T.items():
            found = set(PLACEHOLDER.findall(value))
            if key.startswith("quality_delta_") and not key.endswith(("_up", "_down")):
                expected = {"before", "after", "verb"}
            else:
                expected = takes.get(key, set())
            self.assertEqual(found, expected, key)
            self.assertEqual(value.count("{"), len(found), key)
            self.assertEqual(value.count("}"), len(found), key)

    def test_the_flag_phrases_have_no_placeholder_and_say_what_happened(self):
        for name, kind in qt.DELTA_KINDS.items():
            if kind == "flag":
                up, down = qt.QUALITY_T[f"quality_delta_{name}_up"], qt.QUALITY_T[f"quality_delta_{name}_down"]
                self.assertNotEqual(up, down)
                self.assertNotIn("{", up + down)

    def test_the_decided_badges_and_levels_are_spelled_exactly(self):
        self.assertEqual({state: qt.state_label(state) for state in q.STATES}, {"ok": "충분", "lacking": "부족", "hint": "참고 신호", "unknown": "재지 못함", "na": "해당 없음"})
        self.assertEqual((qt.level_label(WARN), qt.level_label(ADVISE), qt.level_label(NONE)), ("경고", "권장", ""))
        self.assertEqual({mark: qt.ai_help_label(mark) for mark in q.AI_VALUES}, {"yes": "AI 도움 가능", "conditional": "AI 도움 일부", "no": "AI 에 맡기지 않음", "na": "AI 해당 없음"})

    def test_each_metric_has_its_own_name(self):
        names = [qt.metric_name(metric) for metric in q.METRICS]
        self.assertEqual(len(set(names)), 15)
        self.assertEqual(names[0], "분량")
        self.assertEqual(names[9], "제목")

    def test_each_ai_explanation_names_who_does_the_fixing_and_the_no_mark_says_the_user_does_it(self):
        self.assertIn("도울 수", qt.ai_help_label(q.AI_YES, long=True))
        self.assertIn("정해 둔 재료", qt.ai_help_label(q.AI_CONDITIONAL, long=True))
        self.assertIn("직접 고쳐요", qt.ai_help_label(q.AI_NO, long=True))
        self.assertIn("AI 에 맡기는 일이 아니에요", qt.ai_help_label(q.AI_NA, long=True))


class LookupTest(unittest.TestCase):
    def test_every_code_has_a_phrase_and_the_long_and_line_forms_differ_from_the_short_ones(self):
        for state in q.STATES:
            self.assertTrue(qt.state_label(state))
            self.assertNotEqual(qt.state_line(state), qt.state_label(state))
        for level in (WARN, ADVISE):
            self.assertNotEqual(qt.level_label(level, line=True), qt.level_label(level))
        for mark in q.AI_VALUES:
            self.assertNotEqual(qt.ai_help_label(mark, long=True), qt.ai_help_label(mark))
        for reason in q.REASONS:
            self.assertTrue(qt.unknown_reason_text(reason).endswith("."))
        for note in q.NOTES:
            self.assertTrue(qt.note_text(note).endswith("."))
        for mode in q.MODES:
            self.assertTrue(qt.mode_label(mode))

    def test_a_code_it_does_not_know_is_a_value_error_with_a_fixed_message_that_does_not_echo_it(self):
        calls = (qt.state_label, qt.state_line, qt.level_label, qt.ai_help_label, qt.unknown_reason_text, qt.note_text, qt.mode_label)
        for call in calls:
            for bad in (S.CANARY_USER, "", "x", 5, None, ("ok",), True):
                with self.subTest(call=call.__name__, bad=repr(bad)[:12]):
                    if call is qt.level_label and bad == "":
                        continue
                    with self.assertRaises(ValueError) as caught:
                        call(bad)
                    self.assertEqual(str(caught.exception), FIXED_MESSAGE)
                    self.assertNotIn("카나리아", str(caught.exception))

    def test_the_keyword_arguments_are_keyword_only(self):
        with self.assertRaises(TypeError):
            qt.level_label(WARN, True)
        with self.assertRaises(TypeError):
            qt.ai_help_label(q.AI_YES, True)

    def test_a_metric_number_must_be_one_to_fifteen(self):
        for call in (qt.metric_name, qt.na_text):
            for bad in (0, 16, -1, True, False, 1.0, "1", None, S.CANARY_USER):
                with self.subTest(call=call.__name__, bad=repr(bad)[:12]):
                    with self.assertRaises(ValueError) as caught:
                        call(bad)
                    self.assertNotIn("카나리아", str(caught.exception))
            for good in q.METRICS:
                self.assertTrue(call(good))

    def test_the_not_applicable_sentence_for_the_season_metric_explains_why(self):
        self.assertEqual(qt.na_text(q.SEASON), qt.QUALITY_T["quality_na_season"])
        for metric in q.METRICS:
            if metric != q.SEASON:
                self.assertEqual(qt.na_text(metric), qt.QUALITY_T["quality_state_na_line"])

    def test_the_gray_reason_of_each_dropdown_item(self):
        none_text = {mode: qt.QUALITY_T[f"quality_mode_none_{mode}"] for mode in q.MODES}
        no_shortfall = q.mode_availability(report_with())
        self.assertEqual([qt.mode_reason_text(item) for item in no_shortfall], [none_text[item.mode] for item in no_shortfall])
        usable = q.mode_availability(report_with({1: lacking(1), 2: lacking(2), 3: hint(3), 10: lacking(10)}))
        self.assertEqual([qt.mode_reason_text(item) for item in usable], [""] * 5)
        unmeasured = {item.mode: item for item in q.mode_availability(report_with({1: unknown(1, q.REASON_NO_CRITERION), 2: unknown(2, q.REASON_NO_RULE), 10: unknown(10, q.REASON_EMPTY), 3: unknown(3, q.REASON_NO_PARAGRAPH)}))}
        self.assertEqual(qt.mode_reason_text(unmeasured["length"]), qt.QUALITY_T["quality_mode_unmeasured_why"].format(why=qt.unknown_reason_text(q.REASON_NO_CRITERION)))
        self.assertEqual(qt.mode_reason_text(unmeasured["structure"]), qt.QUALITY_T["quality_mode_unmeasured_why"].format(why=qt.unknown_reason_text(q.REASON_NO_RULE)))
        self.assertEqual(qt.mode_reason_text(unmeasured["title"]), qt.QUALITY_T["quality_mode_unmeasured_why"].format(why=qt.unknown_reason_text(q.REASON_EMPTY)))
        everything = q.mode_availability(report_with({metric: unknown(metric) for metric in q.SHORTFALL_ORDER}))
        self.assertEqual(qt.mode_reason_text(everything[0]), qt.QUALITY_T["quality_mode_unmeasured"])
        self.assertEqual(everything[0].mode, q.MODE_AUTO)
        not_applicable = q.ModeAvailability(q.MODE_LENGTH, q.LENGTH, False, q.MODE_REASON_NOT_APPLICABLE, ())
        self.assertEqual(qt.mode_reason_text(not_applicable), qt.QUALITY_T["quality_mode_na"])

    def test_the_gray_reason_when_only_cutting_would_help_is_told_in_easy_words(self):
        report = report_with({2: lacking(2, WARN, 1, signals=("headings_many",)), 1: lacking(1, WARN, 4, signals=("length_high",))})
        items = {item.mode: item for item in q.mode_availability(report)}
        self.assertEqual(qt.mode_reason_text(items["structure"]), "소제목이 이미 충분히 많아요.")
        self.assertEqual(qt.mode_reason_text(items["length"]), "분량이 이미 충분히 많아요.")
        self.assertEqual(qt.mode_reason_text(items["auto"]), "더해서 채울 곳은 없어요. 넘치는 부분은 직접 줄여 주세요.")
        self.assertEqual(items["structure"].reason, q.MODE_REASON_TOO_MUCH)
        for mode in ("intro", "title"):
            with self.assertRaises(ValueError) as caught:
                qt.mode_reason_text(q.ModeAvailability(mode, q.MODE_METRIC[mode], False, q.MODE_REASON_TOO_MUCH, ()))
            self.assertEqual(str(caught.exception), FIXED_MESSAGE)

    def test_the_too_much_phrases_exist_exactly_for_the_modes_that_can_be_cut_only(self):
        keys = {key for key in qt.QUALITY_T if key.startswith("quality_mode_toomuch_")}
        self.assertEqual(keys, {"quality_mode_toomuch_auto", "quality_mode_toomuch_length", "quality_mode_toomuch_structure"})
        self.assertEqual({mode for mode in q.MODES[1:] if q.MODE_METRIC[mode] in q.REDUCE_ONLY_SIGNALS}, {"length", "structure"})

    def test_a_malformed_availability_is_a_value_error(self):
        good = q.ModeAvailability(q.MODE_LENGTH, q.LENGTH, False, q.MODE_REASON_NO_SHORTFALL, ())
        bad = (S.CANARY_USER, None, ("length",), good._replace(mode=S.CANARY_USER), good._replace(reason=S.CANARY_USER), good._replace(mode=5), good._replace(reason=None),
               q.ModeAvailability(q.MODE_LENGTH, q.LENGTH, False, q.MODE_REASON_UNMEASURED, (), S.CANARY_USER))
        for item in bad:
            with self.subTest(item=repr(item)[:20]):
                with self.assertRaises(ValueError) as caught:
                    qt.mode_reason_text(item)
                self.assertNotIn("카나리아", str(caught.exception))


class EveryCodeTest(unittest.TestCase):
    """점검표가 낼 수 있는 코드와 문구가 있는 코드가 정확히 같다 — 나오는데 말이 없거나, 말이 있는데 나올 수 없는 코드가 없다."""

    def own_styles(self):
        return (style_stats.analyze(" ".join(chr(0xAC00 + index % 40) * 14 + "요." for index in range(50)), "md"), style_stats.analyze(" ".join(chr(0xAC00 + index % 40) * 24 + "요." for index in range(50)), "md"))

    def inputs(self):
        own = self.own_styles()
        full = q.Materials(must_include=("반드시 넣을 사실입니다",), user_sentences=("사용자가 적은 문장입니다",), experience_given=True, core_keywords=("작은 화분",), own_styles=own,
                           other_posts=(similarity.Comparable("다른 글", S.paragraph(5, 300)),), season_months=(11, 12, 1), today="2026-12-03", local_path_found=False)
        many_posts = tuple(similarity.Comparable(f"다른 {n}", S.paragraph(3, n), date=f"2026-01-{n % 28 + 1:02d}") for n in range(q.MAX_OTHER_POSTS + 5))
        many_paragraphs = (similarity.Comparable("다른", "\n\n".join("나" * (n + 1) for n in range(q.MAX_PARAGRAPHS_COMPARED + 5))),)
        many_facts = tuple(f"사실 {S.sentence(n)}" for n in range(q.MAX_USER_SENTENCES + 5))
        navr, pages, blogger = q.KIND_NAVER, q.KIND_PAGES, q.KIND_BLOGGER
        return [
            ("", "", navr, None), ("제목", " ", navr, None), ("제목", S.solid(garbage.MAX_SCAN_CHARS + 1), navr, full), (S.solid(garbage.MAX_SCAN_CHARS + 1), S.markdown(3), navr, full),
            ("제목", S.markdown(3), pages, None), ("제목", S.markdown(3), blogger, full), ("제목", S.plain(3), navr, None), ("제목", S.plain(3), navr, full), ("제목", "## 소제목\n\n- 목록\n", navr, full),
            ("제목", S.markdown(3), navr, dataclasses.replace(full, season_months=(), today=None)), ("제목", S.markdown(3), navr, dataclasses.replace(full, season_months=(11,), today=None)),
            ("제목", S.markdown(3), navr, dataclasses.replace(full, own_styles=own[:1], local_path_found=True)), ("제목", S.paragraph(2), navr, full),
            ("제목", S.markdown(3), navr, dataclasses.replace(full, other_posts=many_posts)), ("제목", S.markdown(3), navr, dataclasses.replace(full, other_posts=many_paragraphs)),
            ("제목", S.markdown(3), navr, dataclasses.replace(full, must_include=many_facts)), ("제목", S.markdown(3, per_section=45), navr, full),
        ]

    def cut_only_report(self):
        fake = S.profile(min_chars=100, max_chars=100_000, paragraph_max_chars=10_000, subheading_min=3, subheading_max=5)
        return q.assess("좋은 제목", S.plain(8, per_section=16), profile=fake)

    def reports(self):
        return [q.assess(title, body, kind=kind, materials=materials) for title, body, kind, materials in self.inputs()]

    def test_every_code_the_checklist_can_produce_is_reachable_and_has_a_phrase(self):
        reasons, notes, states, levels, marks, mode_reasons = set(), set(), set(), set(), set(), set()
        for report in self.reports():
            for item in report.results:
                states.add(item.state)
                levels.add(item.level)
                marks.add(item.ai_help)
                self.assertTrue(qt.metric_name(item.metric))
                self.assertTrue(qt.state_label(item.state))
                self.assertTrue(qt.state_line(item.state))
                self.assertIn(qt.level_label(item.level), ("", "경고", "권장"))
                self.assertTrue(qt.ai_help_label(item.ai_help))
                self.assertTrue(qt.ai_help_label(item.ai_help, long=True))
                if item.reason:
                    reasons.add(item.reason)
                    self.assertTrue(qt.unknown_reason_text(item.reason))
                if item.state == NA:
                    self.assertTrue(qt.na_text(item.metric))
                for note in item.notes:
                    notes.add(note)
                    self.assertTrue(qt.note_text(note))
            for availability in q.mode_availability(report):
                self.assertIsInstance(qt.mode_reason_text(availability), str)
                mode_reasons.add(availability.reason)
        for availability in q.mode_availability(self.cut_only_report()):
            self.assertIsInstance(qt.mode_reason_text(availability), str)
            mode_reasons.add(availability.reason)
        self.assertEqual(mode_reasons, set(q.MODE_REASONS) - {q.MODE_REASON_NOT_APPLICABLE})          # 넣어 둔 표로는 '해당 없음' 이유가 나올 수 없다 — 따로 시험한다
        self.assertEqual(reasons, set(q.REASONS))
        self.assertEqual(notes, set(q.NOTES))
        self.assertEqual(states, set(q.STATES))
        self.assertEqual(levels, {NONE, WARN, ADVISE})
        self.assertEqual(marks, set(q.AI_VALUES))

    def test_every_reason_phrase_and_every_note_phrase_is_different_from_the_others(self):
        self.assertEqual(len({qt.unknown_reason_text(reason) for reason in q.REASONS}), len(q.REASONS))
        self.assertEqual(len({qt.note_text(note) for note in q.NOTES}), len(q.NOTES))
        self.assertEqual(len({qt.mode_label(mode) for mode in q.MODES}), len(q.MODES))
        self.assertEqual(len({qt.QUALITY_T[f"quality_mode_none_{mode}"] for mode in q.MODES}), len(q.MODES))

    def test_every_measured_name_the_checklist_reports_is_told_or_listed_as_untold(self):
        names = set()
        for report in self.reports():
            for item in report.results:
                names |= {value.name for value in item.measured if isinstance(value.value, int)}
        self.assertEqual(names - set(qt.DELTA_KINDS) - set(qt.UNTOLD_MEASURES), set())
        self.assertEqual(set(qt.DELTA_KINDS) - names, set())                      # 말이 있는 이름은 모두 실제로 나온다
        self.assertEqual(set(qt.UNTOLD_MEASURES) - names, set())


class PairingTest(unittest.TestCase):
    """코드와 문장의 짝(WIP7 Q-5) — 문장을 맞바꿔도(재지 못한 이유 '오늘 날짜' 와 '넣기로 한 문장', 회색 이유 '도입부' 와 '제목', 알림 '중지 단계' 와 '상담 부정') 모든 시험이 초록이던 틈. 코드마다 그 문장을 알아볼 낱말이 들어 있고 같은 묶음의 다른 문장에는 없다."""

    REASON_WORDS = {q.REASON_EMPTY: "비어", q.REASON_TOO_LONG: "너무 길", q.REASON_NO_CRITERION: "분량 기준", q.REASON_NO_RULE: "항목의 기준", q.REASON_NO_PARAGRAPH: "첫 문단", q.REASON_NO_OTHER_POSTS: "견줄 다른 글",
                    q.REASON_NO_OWN_STYLES: "말투 숫자가 없", q.REASON_OWN_STYLES_FEW: "둘 이상", q.REASON_POST_SHORT: "짧아서", q.REASON_NO_SEASON_INFO: "어느 철", q.REASON_NO_TODAY: "오늘 날짜",
                    q.REASON_NO_USER_FACTS: "넣기로 한 문장", q.REASON_NO_SLOT: "남기는 칸"}
    NOTE_WORDS = {q.NOTE_HEADINGS_ESTIMATED: "어림해", q.NOTE_DEFAULT_PROFILE: "기본 기준", q.NOTE_KEYWORD_SKIPPED: "핵심 키워드", q.NOTE_PARAGRAPH_LIMIT_SKIPPED: "문단 길이 기준", q.NOTE_LIMIT_PERSONAL: "전화번호",
                  q.NOTE_LOCAL_PATH_UNCHECKED: "폴더 경로", q.NOTE_STOP_STAGE_UNCHECKED: "중지", q.NOTE_CONSULT_DENIAL_UNCHECKED: "상담", q.NOTE_PROMISE_UNCHECKED: "약속한 내용", q.NOTE_PREPARING_UNCHECKED: "준비 시기",
                  q.NOTE_OTHERS_TRIMMED: "최근 글만", q.NOTE_OTHERS_SKIPPED: "문단이 너무 많거나 글이 너무 긴", q.NOTE_FACTS_TRIMMED: "넣기로 한 문장이 많아", q.NOTE_TITLE_NOT_SCANNED: "제목이 너무 길어서"}
    NONE_WORDS = {"auto": "AI 가 고칠 수 있는", "length": "분량은", "structure": "소제목", "intro": "도입부", "title": "제목은 이미"}
    TOOMUCH_WORDS = {"auto": "넘치는 부분", "length": "분량이 이미", "structure": "소제목이 이미"}

    def assert_paired(self, words, texts):
        self.assertEqual(set(words), set(texts))                                  # 낱말 표가 모든 코드를 덮는다
        for code, word in words.items():
            with self.subTest(code=code):
                self.assertIn(word, texts[code])
                for other, text in texts.items():
                    if other != code:
                        self.assertNotIn(word, text, f"{code} 의 낱말이 {other} 의 문장에도 있다")

    def grey(self, mode, reason, detail=""):
        return qt.mode_reason_text(q.ModeAvailability(mode, q.MODE_METRIC.get(mode), False, reason, (), detail))

    def test_each_unknown_reason_sentence_is_the_one_for_its_code(self):
        self.assert_paired(self.REASON_WORDS, {code: qt.unknown_reason_text(code) for code in q.REASONS})

    def test_each_note_sentence_is_the_one_for_its_code(self):
        self.assert_paired(self.NOTE_WORDS, {code: qt.note_text(code) for code in q.NOTES})

    def test_the_skipped_others_notice_names_both_reasons_and_every_real_skip_shows_that_one_sentence(self):
        """WIP10 — `OTHER_POSTS_SKIPPED` 의 문장은 건너뛰는 이유 둘(문단이 너무 많다·풀어서 글이 너무 길다)을 다 말한다 — 전에는 '문단이 너무 많은 다른 글' 만 말해 풀어서 길어 건너뛴 글에는 거짓이었다(독립 검증 Q10-1 의 UI 문장 지적).
        (1) 두 이유의 낱말이 이 문장에 다 있고 다른 알림 문장에는 하나도 없다 — 위 짝 시험의 낱말 하나에 더해 낱말 둘을 따로 못박는다(앞의 '문단이 너무 많은' 도 아래 낱말 '문단이 너무 많' 으로 그대로 지킨다)
        (2) 이유가 다른 실제 점검표 넷(문단이 105개·본문이 풀어서 10만 자 초과·제목이 풀어서 초과·태그가 풀어서 초과)이 같은 알림 코드를 내고 화면 문장이 (1)의 그 문장이며 보통 글 한 편은 그 알림이 없다."""
        sentence = qt.note_text(q.NOTE_OTHERS_SKIPPED)
        for word in ("문단이 너무 많", "글이 너무 긴"):
            self.assertIn(word, sentence)
            for note in q.NOTES:
                if note != q.NOTE_OTHERS_SKIPPED:
                    self.assertNotIn(word, qt.note_text(note), f"{note} 의 문장에도 같은 낱말이 있다")
        fdfa = "\ufdfa"
        self.assertGreater(len(fdfa) * 6_000 * 18, q.MAX_EXPANDED_CHARS)
        cases = {"문단 수": similarity.Comparable("다른 글", "\n\n".join("나" * (n + 1) for n in range(q.MAX_PARAGRAPHS_COMPARED + 5))),
                 "본문이 풀어서 길다": similarity.Comparable("다른 글", fdfa * 6_000),
                 "제목이 풀어서 길다": similarity.Comparable(fdfa * 6_000, S.paragraph(2, 300)),
                 "태그가 풀어서 길다": similarity.Comparable("다른 글", S.paragraph(2, 300), tags=(fdfa * 3_000, fdfa * 3_000))}
        for name, other in cases.items():
            with self.subTest(skipped_for=name):
                item = q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=(other,))).result(q.SIMILAR)
                self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_NO_OTHER_POSTS))
                self.assertIn(q.NOTE_OTHERS_SKIPPED, item.notes)
                self.assertEqual([qt.note_text(note) for note in item.notes if note == q.NOTE_OTHERS_SKIPPED], [sentence])
        normal = q.assess("제목", S.markdown(3), materials=q.Materials(other_posts=(similarity.Comparable("다른 글", S.paragraph(4, 300), date="2026-01-01"),))).result(q.SIMILAR)
        self.assertNotIn(q.NOTE_OTHERS_SKIPPED, normal.notes)

    def test_each_grey_reason_sentence_is_the_one_for_its_dropdown_item_and_its_reason(self):
        self.assert_paired(self.NONE_WORDS, {mode: self.grey(mode, q.MODE_REASON_NO_SHORTFALL) for mode in q.MODES})
        self.assert_paired(self.TOOMUCH_WORDS, {mode: self.grey(mode, q.MODE_REASON_TOO_MUCH) for mode in ("auto", "length", "structure")})
        for reason, word in self.REASON_WORDS.items():
            with self.subTest(detail=reason):
                text = self.grey("length", q.MODE_REASON_UNMEASURED, reason)
                self.assertIn(word, text)
                self.assertTrue(text.endswith(qt.unknown_reason_text(reason)))
        self.assertIn("아직 재지 못해서", self.grey("auto", q.MODE_REASON_UNMEASURED))
        self.assertIn("AI 로 보완하는 일이 아니", self.grey("length", q.MODE_REASON_NOT_APPLICABLE))


class ModeSentenceTruthTest(unittest.TestCase):
    """자동 항목의 회색 이유(WIP7 Q-7) — 부족이 남아 있어도 AI 가 돕지 않는 지표(되풀이 4·지어내지 않기 7·단정 8·비밀 14)만 부족이면 `mode_availability` 가 같은 이유 코드(NO_SHORTFALL)를 낸다.
    그러면 '부족한 곳이 없어요' 라고만 말하는 문장은 거짓이므로 AI 도움 범위로 한정한 문장이어야 한다. 이유 코드와 계산은 그대로다."""

    PROFILE = S.profile(min_chars=100, max_chars=100_000, paragraph_max_chars=10_000, subheading_min=3, subheading_max=5, max_title_chars=60)
    SENTENCE = "AI 가 고칠 수 있는 부족한 곳은 없어요."

    def body(self):
        return S.markdown(4, per_section=40)                    # 이 기준에서는 부족이 하나도 없는 글

    def grey_auto(self, body, title="좋은 제목"):
        report = q.assess(title, body, profile=self.PROFILE)
        auto = q.mode_availability(report)[0]
        return report, auto, qt.mode_reason_text(auto)

    def test_a_post_with_no_shortfall_at_all_gets_the_scoped_sentence_and_it_is_true(self):
        report, auto, sentence = self.grey_auto(self.body())
        self.assertEqual(report.with_state(LACKING), ())
        self.assertEqual((auto.mode, auto.available, auto.reason, auto.order), (q.MODE_AUTO, False, q.MODE_REASON_NO_SHORTFALL, ()))
        self.assertEqual(sentence, self.SENTENCE)

    def test_a_post_whose_only_shortfall_is_one_the_ai_does_not_help_does_not_get_the_bare_no_shortfall_sentence(self):
        cases = ((q.PRIVACY, self.body() + "\n\n" + S.fake_token()), (q.NO_INVENT, self.body() + "\n\n" + S.CLAIM_VISIT), (q.ADVICE, self.body() + "\n\n" + S.ADVICE_HEALTH),
                 (q.REPEAT, self.body() + "\n\n정말 정말 정말 좋아요."))
        for metric, body in cases:
            with self.subTest(metric=metric):
                report, auto, sentence = self.grey_auto(body)
                self.assertEqual(report.with_state(LACKING), (metric,))               # 그 지표만 부족이다
                self.assertNotIn(q.AI_HELP[metric], (q.AI_YES, q.AI_CONDITIONAL))      # 그리고 AI 가 돕지 않는 지표다
                self.assertEqual((auto.available, auto.reason, auto.order), (False, q.MODE_REASON_NO_SHORTFALL, ()))
                self.assertEqual(sentence, self.SENTENCE)
                self.assertIn("AI", sentence)                                         # 한정어가 있다 — '부족한 곳이 없어요' 라고만 말하지 않는다
                self.assertIn("고칠 수 있는", sentence)
                self.assertNotEqual(sentence.rstrip("."), "지금은 부족한 곳이 없어요")


class DeltaTextTest(unittest.TestCase):
    def test_a_count_is_told_with_thousands_commas_and_the_direction(self):
        self.assertEqual(qt.delta_text(q.Delta("chars", 1420, 12000)), "분량 1,420자 → 12,000자 늘었어요")
        self.assertEqual(qt.delta_text(q.Delta("chars", 12000, 1420)), "분량 12,000자 → 1,420자 줄었어요")
        self.assertEqual(qt.delta_text(q.Delta("chars", 0, 999)), "분량 0자 → 999자 늘었어요")
        self.assertEqual(qt.delta_text(q.Delta("chars", 999, 1000)), "분량 999자 → 1,000자 늘었어요")
        self.assertEqual(qt.delta_text(q.Delta("headings", 2, 4)), "소제목 2개 → 4개 늘었어요")
        self.assertEqual(qt.delta_text(q.Delta("dup_word", 3, 0)), "같은 낱말 반복 3곳 → 0곳 줄었어요")
        self.assertEqual(qt.delta_text(q.Delta("chars", 1234567, 1234568)), "분량 1,234,567자 → 1,234,568자 늘었어요")

    def test_the_same_number_before_and_after_says_nothing(self):
        for name in qt.DELTA_KINDS:
            self.assertEqual(qt.delta_text(q.Delta(name, 1, 1)), "")
            self.assertEqual(qt.delta_text(q.Delta(name, 0, 0)), "")

    def test_a_name_that_is_not_told_says_nothing(self):
        for name in (*qt.UNTOLD_MEASURES, "unknown_name", "", "profile.min_chars"):
            self.assertEqual(qt.delta_text(q.Delta(name, 1, 5)), "")

    def test_every_told_name_has_a_phrase_for_both_directions(self):
        for name, kind in qt.DELTA_KINDS.items():
            with self.subTest(name=name):
                if kind == "flag":
                    up, down = qt.delta_text(q.Delta(name, 0, 1)), qt.delta_text(q.Delta(name, 1, 0))
                    self.assertTrue(up and down)
                    self.assertNotEqual(up, down)
                    self.assertEqual(qt.delta_text(q.Delta(name, 0, 2)), "")
                    self.assertEqual(qt.delta_text(q.Delta(name, 3, 1)), "")
                else:
                    rising, falling = qt.delta_text(q.Delta(name, 100, 900)), qt.delta_text(q.Delta(name, 900, 100))
                    self.assertTrue(rising.endswith(qt.QUALITY_T["quality_verb_up"]), rising)
                    self.assertTrue(falling.endswith(qt.QUALITY_T["quality_verb_down"]), falling)

    def test_a_ratio_is_told_as_a_whole_percent_with_a_fixed_rounding(self):
        self.assertEqual(qt.delta_text(q.Delta("overall_permille", 700, 300)), "다른 글과 닮은 정도 70% → 30% 줄었어요")
        self.assertEqual(qt.delta_text(q.Delta("body_permille", 0, 1000)), "본문 닮은 정도 0% → 100% 늘었어요")
        self.assertEqual(qt.delta_text(q.Delta("title_permille", 995, 4)), "제목 닮은 정도 100% → 0% 줄었어요")
        self.assertEqual(qt.delta_text(q.Delta("intro_permille", 14, 15)), "도입부 닮은 정도 1% → 2% 늘었어요")

    def test_the_rounding_of_the_percent_is_pinned_at_every_boundary(self):
        rows = ((0, 0), (1, 0), (4, 0), (5, 1), (9, 1), (10, 1), (14, 1), (15, 2), (494, 49), (495, 50), (504, 50), (505, 51), (994, 99), (995, 100), (1000, 100))
        for permille, percent in rows:
            with self.subTest(permille=permille):
                self.assertEqual(qt._percent(permille), percent)

    def test_a_ratio_that_rounds_to_the_same_percent_says_nothing_instead_of_a_wrong_direction(self):
        self.assertEqual(qt.delta_text(q.Delta("overall_permille", 701, 704)), "")
        self.assertEqual(qt.delta_text(q.Delta("overall_permille", 704, 701)), "")
        self.assertEqual(qt.delta_text(q.Delta("overall_permille", 704, 705)), "다른 글과 닮은 정도 70% → 71% 늘었어요")

    def test_a_malformed_delta_is_a_value_error_that_does_not_echo_anything(self):
        bad = (None, ("chars", 1, 2), q.Delta("chars", 1.5, 2), q.Delta("chars", 1, "2"), q.Delta("chars", True, 2), q.Delta("chars", 1, None), q.Delta(["chars"], 1, 2), q.Delta(None, 1, 2), S.CANARY_USER,
               q.Delta(S.CANARY_USER, S.CANARY_USER, 2))
        for item in bad:
            with self.subTest(item=repr(item)[:24]):
                with self.assertRaises(ValueError) as caught:
                    qt.delta_text(item)
                self.assertNotIn("카나리아", str(caught.exception))

    def test_a_negative_or_huge_number_does_not_break_the_text(self):
        self.assertEqual(qt.delta_text(q.Delta("chars", 10 ** 12, 10 ** 12 + 1)), "분량 1,000,000,000,000자 → 1,000,000,000,001자 늘었어요")
        self.assertIn("줄었어요", qt.delta_text(q.Delta("chars", 5, -5)))


class ChangeLineTest(unittest.TestCase):
    def change(self, kind, deltas=(), metric=q.LENGTH, before=LACKING, after=OK):
        return q.MetricChange(metric, kind, before, after, tuple(deltas))

    def test_the_numbers_that_changed_are_joined_in_the_order_they_were_measured(self):
        line = qt.change_line(self.change(q.CHANGE_IMPROVED, (q.Delta("headings", 0, 3), q.Delta("paragraphs", 1, 4), q.Delta("longest_paragraph", 900, 300))))
        self.assertEqual(line, "소제목 0개 → 3개 늘었어요 · 문단 1개 → 4개 늘었어요 · 가장 긴 문단 900자 → 300자 줄었어요")

    def test_at_most_four_numbers_are_told_in_the_measured_order(self):
        deltas = tuple(q.Delta(name, 1, 5) for name in ("chars", "headings", "paragraphs", "longest_paragraph", "first_chars", "cliche_hits"))
        parts = qt.change_line(self.change(q.CHANGE_IMPROVED, deltas)).split(" · ")
        self.assertEqual(len(parts), qt.MAX_PARTS)
        self.assertEqual(qt.MAX_PARTS, 4)
        self.assertTrue(parts[0].startswith("분량") and parts[3].startswith("가장 긴 문단"))

    def test_the_numbers_that_are_not_told_do_not_use_up_the_four_places(self):
        deltas = (q.Delta("compared", 1, 5), q.Delta("given", 1, 5), q.Delta("chars", 1, 5), q.Delta("headings", 1, 5), q.Delta("paragraphs", 1, 5), q.Delta("first_chars", 1, 5), q.Delta("dup_word", 1, 5))
        parts = qt.change_line(self.change(q.CHANGE_IMPROVED, deltas)).split(" · ")
        self.assertEqual([part.split(" ")[0] for part in parts], ["분량", "소제목", "문단", "첫"])

    def test_without_any_number_to_tell_only_the_name_and_the_two_states_are_told(self):
        for deltas in ((), (q.Delta("compared", 1, 5),), (q.Delta("chars", 1, 1),)):
            with self.subTest(deltas=deltas):
                self.assertEqual(qt.change_line(self.change(q.CHANGE_IMPROVED, deltas, metric=q.TITLE, before=LACKING, after=OK)), "제목: 부족 → 충분")
        self.assertEqual(qt.change_line(self.change(q.CHANGE_WORSE, (), metric=q.INTRO, before=OK, after=HINT)), "도입부(첫 문단): 충분 → 참고 신호")
        self.assertEqual(qt.change_line(self.change(q.CHANGE_NEW, (), metric=q.REPEAT, before=OK, after=LACKING)), "같은 말 반복: 충분 → 부족")

    def test_a_metric_that_stayed_or_could_not_be_compared_has_no_line(self):
        for kind in (q.CHANGE_SAME, q.CHANGE_UNKNOWN):
            self.assertEqual(qt.change_line(self.change(kind, (q.Delta("chars", 1, 5),))), "")

    def test_a_malformed_change_is_a_value_error(self):
        for bad in (None, ("x",), S.CANARY_USER, self.change(q.CHANGE_IMPROVED, ("chars",)), self.change(q.CHANGE_IMPROVED, (), metric=99), self.change(q.CHANGE_IMPROVED, (), before=S.CANARY_USER),
                    self.change(q.CHANGE_IMPROVED, (q.Delta("chars", 1.5, 2),))):
            with self.subTest(bad=repr(bad)[:24]):
                with self.assertRaises(ValueError) as caught:
                    qt.change_line(bad)
                self.assertNotIn("카나리아", str(caught.exception))


def pattern_of(template, **fillers):
    out = []
    for part in re.split(r"(\{[a-z_]+\})", template):
        hit = re.fullmatch(r"\{([a-z_]+)\}", part)
        out.append(fillers[hit.group(1)] if hit else re.escape(part))
    return re.compile("".join(out))


NUMBER = r"[0-9][0-9,]*"
VERB = "(?:" + "|".join(re.escape(qt.QUALITY_T[key]) for key in ("quality_verb_up", "quality_verb_down")) + ")"
NAMES = "(?:" + "|".join(re.escape(qt.metric_name(metric)) for metric in q.METRICS) + ")"
STATE_LABELS = "(?:" + "|".join(re.escape(qt.state_label(state)) for state in q.STATES) + ")"


def line_patterns():
    found = []
    for key, value in qt.QUALITY_T.items():
        if key.startswith("quality_delta_"):
            found.append(pattern_of(value, before=NUMBER, after=NUMBER, verb=VERB))
    found.append(pattern_of(qt.QUALITY_T["quality_summary_state"], name=NAMES, before=STATE_LABELS, after=STATE_LABELS))
    return found


def made_of_templates(line):
    patterns = line_patterns()
    return all(any(pattern.fullmatch(piece) for pattern in patterns) for piece in line.split(" · "))


class SummaryTest(unittest.TestCase):
    PROFILE = S.profile(min_chars=1000, max_chars=5000, paragraph_max_chars=3000, subheading_min=2, subheading_max=4)

    def pair(self):
        before = q.assess("제목", S.solid(300), profile=self.PROFILE)
        after = q.assess("제목", S.markdown(3, per_section=45), profile=self.PROFILE)
        return before, after

    def test_a_real_before_and_after_gives_the_improved_lines_in_metric_order(self):
        before, after = self.pair()
        summary = qt.summarize(q.compare(before, after))
        self.assertEqual(summary.title, "이런 부분이 보완됐어요")
        numbers = [line.metric for line in summary.improved]
        self.assertEqual(numbers, sorted(numbers))
        self.assertIn(q.LENGTH, numbers)
        self.assertIn(q.STRUCTURE, numbers)
        chars = after.result(q.LENGTH).measure("chars")
        by_metric = {line.metric: line.text for line in summary.improved}
        self.assertEqual(by_metric[q.LENGTH], f"분량 300자 → {chars:,}자 늘었어요")
        self.assertTrue(by_metric[q.STRUCTURE].startswith("소제목 0개 → 3개 늘었어요"))
        for line in (*summary.improved, *summary.worse):
            self.assertTrue(made_of_templates(line.text), line.text)

    def test_what_got_worse_is_told_under_its_own_title(self):
        better = q.assess("제목", S.markdown(3, per_section=45), profile=self.PROFILE)
        worse = q.assess("제목", S.solid(300), profile=self.PROFILE)
        summary = qt.summarize(q.compare(better, worse))
        self.assertEqual(summary.worse_title, "이런 부분은 더 부족해졌어요")
        self.assertIn(q.LENGTH, [line.metric for line in summary.worse])
        self.assertIn(summary.title, ("점검표에서 달라진 곳을 찾지 못했어요", "이런 부분이 보완됐어요"))
        for line in summary.worse:
            self.assertTrue(made_of_templates(line.text), line.text)

    def test_the_same_report_twice_has_no_improved_line_and_says_so(self):
        before, _after = self.pair()
        summary = qt.summarize(q.compare(before, before))
        self.assertEqual((summary.title, summary.improved, summary.worse_title, summary.worse), ("점검표에서 달라진 곳을 찾지 못했어요", (), "", ()))
        unknown_count = len(q.compare(before, before).of_kind(q.CHANGE_UNKNOWN))
        self.assertGreater(unknown_count, 0)
        self.assertEqual(summary.skipped, qt.QUALITY_T["quality_summary_skipped"].format(n=unknown_count))

    def test_the_skipped_line_is_empty_when_everything_could_be_compared(self):
        everything = report_with()
        self.assertEqual(qt.summarize(q.compare(everything, everything)).skipped, "")

    def test_every_kind_of_change_in_one_comparison(self):
        before = report_with({1: lacking(1, WARN, 5, measured=(q.Value("chars", 300),)), 2: lacking(2, ADVISE, 2, measured=(q.Value("headings", 1), q.Value("paragraphs", 3))), 3: hint(3, 1, measured=(q.Value("first_chars", 10),)),
                              4: ok(4, measured=(q.Value("dup_word", 0),)), 5: unknown(5), 6: ok(6), 7: lacking(7, WARN, 1, measured=(q.Value("violations", 1),)), 9: ok(9, measured=(q.Value("overall_permille", 100),)),
                              12: q.MetricResult(12, NA)})
        after = report_with({1: ok(1, measured=(q.Value("chars", 2000),)), 2: lacking(2, ADVISE, 1, measured=(q.Value("headings", 3), q.Value("paragraphs", 3))), 3: ok(3, measured=(q.Value("first_chars", 400),)),
                             4: lacking(4, ADVISE, 1, measured=(q.Value("dup_word", 2),)), 5: ok(5), 6: ok(6), 7: lacking(7, WARN, 3, measured=(q.Value("violations", 3),)),
                             9: lacking(9, WARN, 650, measured=(q.Value("overall_permille", 750),)), 12: q.MetricResult(12, NA)})
        comparison = q.compare(before, after)
        self.assertEqual([item.kind for item in comparison.changes][:9], [q.CHANGE_IMPROVED, q.CHANGE_IMPROVED, q.CHANGE_IMPROVED, q.CHANGE_NEW, q.CHANGE_UNKNOWN, q.CHANGE_SAME, q.CHANGE_WORSE, q.CHANGE_SAME, q.CHANGE_NEW])
        summary = qt.summarize(comparison)
        self.assertEqual([(line.metric, line.text) for line in summary.improved],
                         [(1, "분량 300자 → 2,000자 늘었어요"), (2, "소제목 1개 → 3개 늘었어요"), (3, "첫 문단 10자 → 400자 늘었어요")])
        self.assertEqual([(line.metric, line.text) for line in summary.worse],
                         [(4, "같은 낱말 반복 0곳 → 2곳 늘었어요"), (7, "지어낸 것으로 보이는 표현 1곳 → 3곳 늘었어요"), (9, "다른 글과 닮은 정도 10% → 75% 늘었어요")])
        self.assertEqual((summary.title, summary.worse_title), ("이런 부분이 보완됐어요", "이런 부분은 더 부족해졌어요"))
        unknown_count = len(comparison.of_kind(q.CHANGE_UNKNOWN))
        self.assertEqual(summary.skipped, qt.QUALITY_T["quality_summary_skipped"].format(n=unknown_count))

    def test_every_line_and_title_is_made_only_of_templates_and_numbers(self):
        patterns = line_patterns()
        self.assertGreater(len(patterns), 30)
        before, after = self.pair()
        for summary in (qt.summarize(q.compare(before, after)), qt.summarize(q.compare(after, before)), qt.summarize(q.compare(before, before))):
            self.assertIn(summary.title, (qt.QUALITY_T["quality_summary_title_some"], qt.QUALITY_T["quality_summary_title_none"]))
            self.assertIn(summary.worse_title, ("", qt.QUALITY_T["quality_summary_worse_title"]))
            self.assertTrue(not summary.skipped or pattern_of(qt.QUALITY_T["quality_summary_skipped"], n=NUMBER).fullmatch(summary.skipped), summary.skipped)
            for line in (*summary.improved, *summary.worse):
                self.assertIsInstance(line, qt.SummaryLine)
                self.assertTrue(made_of_templates(line.text), line.text)

    def test_the_template_check_itself_rejects_a_sentence_of_the_article(self):
        for sentence in (S.CANARY_BODY, "분량 300자 → 2,000자 늘었어요 · " + S.CANARY_BODY, "분량 많은자 → 2,000자 늘었어요", S.sentence(3), "분량 300자 → 2,000자 늘었어요 " + S.CANARY_USER, ""):
            self.assertFalse(made_of_templates(sentence), sentence)
        self.assertTrue(made_of_templates("분량 300자 → 2,000자 늘었어요 · 소제목 0개 → 3개 늘었어요"))
        self.assertTrue(made_of_templates("제목: 부족 → 충분"))
        self.assertTrue(made_of_templates("목록이 생겼어요"))

    def test_no_article_sentence_and_no_user_sentence_reaches_the_summary_in_any_form(self):
        materials = q.Materials(must_include=(S.CANARY_USER,), user_sentences=(S.CANARY_USER,), experience_given=True, core_keywords=(S.CANARY_TITLE,), other_posts=(similarity.Comparable(S.CANARY_TITLE, S.CANARY_BODY),),
                                season_months=(1,), today="2026-12-03", local_path_found=True)
        before = q.assess(S.CANARY_TITLE, S.CANARY_BODY, materials=materials)
        after = q.assess(S.CANARY_TITLE + "!", S.CANARY_BODY + "\n\n" + S.markdown(3, per_section=30) + "\n\n" + S.CANARY_USER + " " + S.CLAIM_BUY + " " + S.fake_token(), materials=materials)
        comparison = q.compare(before, after)
        for summary in (qt.summarize(comparison), qt.summarize(q.compare(after, before))):
            dumped = repr(summary)
            for piece in ("카나리아", "쿼츠", "ghp_", "제주도", "구매했습니다", "마당의"):
                self.assertNotIn(piece, dumped, piece)
            for line in (*summary.improved, *summary.worse):
                self.assertTrue(made_of_templates(line.text), line.text)
        every_text = []
        for report in (before, after):
            for item in report.results:
                every_text += [qt.metric_name(item.metric), qt.state_label(item.state), qt.state_line(item.state), qt.level_label(item.level), qt.ai_help_label(item.ai_help), qt.ai_help_label(item.ai_help, long=True)]
                every_text += [qt.unknown_reason_text(item.reason)] if item.reason else []
                every_text += [qt.note_text(note) for note in item.notes]
            every_text += [qt.mode_reason_text(item) for item in q.mode_availability(report)]
        self.assertNotIn("카나리아", repr(every_text))

    def test_the_summary_is_the_same_twice_and_does_not_change_its_input(self):
        before, after = self.pair()
        comparison = q.compare(before, after)
        snapshot = repr(comparison)
        self.assertEqual(qt.summarize(comparison), qt.summarize(comparison))
        self.assertEqual(qt.summarize(q.compare(before, after)), qt.summarize(comparison))
        self.assertEqual(repr(comparison), snapshot)

    def test_the_summary_types_are_plain_named_tuples(self):
        before, after = self.pair()
        summary = qt.summarize(q.compare(before, after))
        self.assertIsInstance(summary, qt.ChangeSummary)
        self.assertEqual(summary._fields, ("title", "improved", "worse_title", "worse", "skipped"))
        self.assertEqual(qt.SummaryLine._fields, ("metric", "text"))
        self.assertIsInstance(summary.improved, tuple)
        self.assertIsInstance(summary.worse, tuple)

    def test_a_comparison_that_is_not_a_comparison_is_a_value_error(self):
        good = q.compare(report_with(), report_with())
        bad = (None, 5, S.CANARY_USER, good.changes, q.Comparison(("x",)), q.Comparison(list(good.changes)), q.Comparison(None))
        for item in bad:
            with self.subTest(item=repr(item)[:24]):
                with self.assertRaises(ValueError) as caught:
                    qt.summarize(item)
                self.assertNotIn("카나리아", str(caught.exception))


class SourceTest(unittest.TestCase):
    BANNED_MODULES = {"os", "sys", "time", "random", "datetime", "socket", "urllib", "http", "subprocess", "shutil", "tempfile", "logging", "json", "sqlite3", "pathlib", "io", "ctypes", "threading", "re",
                      "PySide6", "PyQt5", "PyQt6", "chanceblog_desktop"}
    BANNED_CALLS = {"open", "print", "exec", "eval", "compile", "input", "__import__", "globals", "locals"}

    def tree(self):
        return ast.parse(SOURCE.read_text(encoding="utf-8"))

    def test_it_imports_only_typing_and_the_checklist_module_and_never_qt_or_the_shared_screen_table(self):
        names = set()
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Import):
                names |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                names.add(("." * node.level) + (node.module or "") if node.level else node.module)
        self.assertEqual(names, {"__future__", "typing", "...content"})
        self.assertEqual({name.split(".")[0] for name in names} & self.BANNED_MODULES, set())
        source = SOURCE.read_text(encoding="utf-8")
        for word in ("PySide", "PyQt", "QtWidgets", "QtCore"):
            self.assertFalse(word in source, word)

    def test_it_reads_only_the_checklist_module_by_name(self):
        tree = self.tree()
        froms = [node for node in tree.body if isinstance(node, ast.ImportFrom) and node.level == 3]
        self.assertEqual([(node.module, [alias.name for alias in node.names]) for node in froms], [("content", ["quality"])])

    def test_there_is_no_write_network_clock_random_or_logging_call(self):
        tree = self.tree()
        calls = {ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
        self.assertEqual(calls & self.BANNED_CALLS, set())
        self.assertEqual({call for call in calls if call.rsplit(".", 1)[-1] in ("write_text", "write_bytes", "unlink", "mkdir", "rmdir", "rename", "replace", "remove", "rmtree", "copy", "copyfile", "move", "touch", "chmod", "now",
                                                                                   "today", "random", "urlopen", "connect")}, set())

    def test_the_source_has_no_tilde_no_web_address_and_no_secret_word_in_a_string(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertFalse(TILDE in source, "소스에 물결표가 있다")
        self.assertIsNone(re.search(r"(?i)(https?|ftp)://|www[.]", source), "소스에 웹 주소가 있다")
        words = re.compile(r"(?i)(?<![A-Za-z0-9_])(api[_ -]?key|secret|token|passw(?:or)?d|credential)s?(?![A-Za-z0-9_])")
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertIsNone(words.search(node.value), node.value[:40])

    def test_the_new_file_does_not_contain_the_word_the_photo_source_sweeps_look_for(self):
        source = SOURCE.read_text(encoding="utf-8").lower()
        self.assertFalse("photo" in source, "소스에 photo 낱말이 있다")

    def test_it_holds_two_tables_and_pure_functions_and_two_row_types(self):
        tree = self.tree()
        tables = [target.id for node in tree.body if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Dict, ast.List, ast.Set)) for target in node.targets if isinstance(target, ast.Name) and target.id != "__all__"]
        self.assertEqual(tables, ["QUALITY_T", "DELTA_KINDS"])
        classes = [node.name for node in tree.body if isinstance(node, ast.ClassDef)]
        self.assertEqual(classes, ["SummaryLine", "ChangeSummary"])
        self.assertTrue(all(any(isinstance(base, ast.Name) and base.id == "NamedTuple" for base in node.bases) for node in tree.body if isinstance(node, ast.ClassDef)))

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
        self.assertEqual(set(listed), {name for name in defined if not name.startswith("_")} - {"__all__"})
        for name in listed:
            self.assertTrue(hasattr(qt, name), name)

    def test_the_whole_numbers_in_the_code_are_the_ones_the_rounding_and_the_limits_need(self):
        numbers = {node.value for node in ast.walk(self.tree()) if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool)}
        self.assertEqual(numbers, {0, 1, 4, 5, 10})
        self.assertEqual(qt.MAX_PARTS, 4)

    def test_importing_it_does_not_import_qt_the_screen_table_or_any_service(self):
        import subprocess
        import sys
        code = ("import sys\nfrom chanceblog_desktop.ui.core import quality_text\n"
                "bad = [name for name in sys.modules if name.split('.')[0] in ('PySide6', 'PyQt5', 'PyQt6') or name in ('chanceblog_desktop.ui.core.text', 'chanceblog_desktop.service') or name.startswith('chanceblog_desktop.service.')]\n"
                "print(','.join(sorted(bad)))\n")
        env = dict(__import__("os").environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True, env=env, timeout=120, cwd=str(ROOT))
        self.assertEqual(done.returncode, 0, done.stderr[-400:])
        self.assertEqual(done.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
