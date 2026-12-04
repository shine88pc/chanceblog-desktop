"""글 품질 점검표 시험 1/4 — 글 모양을 재는 지표 다섯(1 분량 · 2 구조 · 3 도입부 · 4 같은 말 반복 · 5 글 모양 깨짐), AI-1a·결정 D-1117.

지표마다: 잰 값의 경계(바로 아래·같음·바로 위)·`재지 못함` 조건·종류(네이버·Pages·Blogger)별 차이·**프로필 값을 바꾸면 경계가 따라 움직임**(가짜 프로필 — 앱 기본값과 일부러 다른 숫자라 소스에 기본값이 박혀 있으면 어긋난다).
기준 숫자는 이 시험이 소스에서 다시 읽는다(`rules.profile_value`·`draft_body.LOW_CHARS`) — 기본값이 바뀌어도 시험이 따라가고, 소스에 같은 숫자가 복제되지 않았음은 `test_content_quality_flow` 의 복제 시험이 따로 본다.
모든 글은 지어낸 예시(`quality_samples`)다.
"""
import unittest
from unittest import mock

import quality_samples as S

from chanceblog_desktop.check import garbage
from chanceblog_desktop.content import draft_body
from chanceblog_desktop.content import quality as q
from chanceblog_desktop.content import quality_rules as rules

NAVER, PAGES, BLOGGER = q.KIND_NAVER, q.KIND_PAGES, q.KIND_BLOGGER
OK, LACKING, HINT, UNKNOWN, NA = q.STATE_OK, q.STATE_LACKING, q.STATE_HINT, q.STATE_UNKNOWN, q.STATE_NA
WARN, ADVISE, NONE = q.LEVEL_WARN, q.LEVEL_ADVISE, q.LEVEL_NONE


def result(metric, title="제목", body="", **kwargs):
    return q.assess(title, body, **kwargs).result(metric)


class LengthTest(unittest.TestCase):
    """지표 1 — 분량: 경고 = 프로필 하한 미만·상한 초과, 권장 = 초안 목표(`draft_body.LOW_CHARS`) 미만."""

    def length(self, size, **kwargs):
        return result(q.LENGTH, body=S.solid(size), **kwargs)

    def test_the_default_boundaries_are_read_from_the_profile_defaults_and_the_draft_target(self):
        low, high = rules.profile_value(None, "min_chars"), rules.profile_value(None, "max_chars")
        target = min(draft_body.LOW_CHARS, high)
        self.assertLess(low, target)
        rows = ((low - 1, LACKING, WARN, ["length_low", "length_target"]), (low, LACKING, ADVISE, ["length_target"]), (target - 1, LACKING, ADVISE, ["length_target"]), (target, OK, NONE, []),
                (high, OK, NONE, []), (high + 1, LACKING, WARN, ["length_high"]))
        for size, state, level, signals in rows:
            with self.subTest(size=size):
                item = self.length(size)
                self.assertEqual((item.state, item.level, list(item.signals)), (state, level, signals))
                self.assertEqual(item.measure("chars"), size)
                self.assertEqual((item.basis_value("profile.min_chars"), item.basis_value("profile.max_chars"), item.basis_value("draft_body.LOW_CHARS")), (low, high, target))

    def test_the_gap_is_the_distance_to_the_sufficient_range(self):
        low, high = rules.profile_value(None, "min_chars"), rules.profile_value(None, "max_chars")
        target = min(draft_body.LOW_CHARS, high)
        self.assertEqual(self.length(low - 1).gap, target - (low - 1))
        self.assertEqual(self.length(target - 1).gap, 1)
        self.assertEqual(self.length(target).gap, 0)
        self.assertEqual(self.length(high + 1).gap, 1)

    def test_a_fake_profile_moves_every_boundary(self):
        fake = S.profile(min_chars=100, max_chars=300)
        for size, state, level in ((99, LACKING, WARN), (100, LACKING, ADVISE), (299, LACKING, ADVISE), (300, OK, NONE), (301, LACKING, WARN)):
            with self.subTest(size=size):
                item = self.length(size, profile=fake)
                self.assertEqual((item.state, item.level), (state, level))
                self.assertEqual((item.basis_value("profile.min_chars"), item.basis_value("profile.max_chars")), (100, 300))

    def test_the_draft_target_is_read_when_the_profile_upper_limit_is_above_it(self):
        fake = S.profile(min_chars=100, max_chars=draft_body.LOW_CHARS + 500)
        for size, state in ((draft_body.LOW_CHARS - 1, LACKING), (draft_body.LOW_CHARS, OK)):
            self.assertEqual(self.length(size, profile=fake).state, state)
        with mock.patch.object(draft_body, "LOW_CHARS", 150):
            self.assertEqual(self.length(149, profile=fake).level, ADVISE)
            self.assertEqual(self.length(150, profile=fake).state, OK)
            self.assertEqual(self.length(150, profile=fake).basis_value("draft_body.LOW_CHARS"), 150)

    def test_the_target_never_exceeds_the_profile_upper_limit(self):
        fake = S.profile(min_chars=10, max_chars=40)
        item = self.length(40, profile=fake)
        self.assertEqual((item.state, item.basis_value("draft_body.LOW_CHARS")), (OK, 40))

    def test_whitespace_and_invisible_marks_are_not_counted(self):
        body = "가 나\n\n다\t라 ​마 바"
        self.assertEqual(result(q.LENGTH, body=body).measure("chars"), 6)

    def test_markup_marks_of_headings_lists_and_quotes_are_not_counted(self):
        body = "## 가나\n\n- 다라\n\n> 마바\n\n사아"
        self.assertEqual(result(q.LENGTH, body=body).measure("chars"), 8)

    def test_the_default_profile_note_is_there_only_without_a_profile(self):
        self.assertIn(q.NOTE_DEFAULT_PROFILE, self.length(10).notes)
        self.assertNotIn(q.NOTE_DEFAULT_PROFILE, self.length(10, profile=S.profile()).notes)

    def test_pages_and_blogger_have_no_criterion_unless_the_caller_gives_one(self):
        for kind in (PAGES, BLOGGER):
            with self.subTest(kind=kind):
                item = self.length(500, kind=kind)
                self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_NO_CRITERION))

    def test_pages_and_blogger_read_the_lower_and_upper_limits_the_caller_gives(self):
        for kind in (PAGES, BLOGGER):
            for size, state, signals in ((9, LACKING, ["length_low"]), (10, OK, []), (20, OK, []), (21, LACKING, ["length_high"])):
                with self.subTest(kind=kind, size=size):
                    item = self.length(size, kind=kind, materials=q.Materials(length_min=10, length_max=20))
                    self.assertEqual((item.state, list(item.signals)), (state, signals))
                    self.assertEqual((item.level, item.basis_value("length_min"), item.basis_value("length_max")), (WARN if signals else NONE, 10, 20))

    def test_a_lower_limit_alone_or_an_upper_limit_alone_is_enough(self):
        self.assertEqual(self.length(5, kind=PAGES, materials=q.Materials(length_min=6)).state, LACKING)
        self.assertEqual(self.length(10_000, kind=PAGES, materials=q.Materials(length_min=6)).state, OK)
        self.assertEqual(self.length(1, kind=PAGES, materials=q.Materials(length_max=5)).state, OK)
        self.assertEqual(self.length(6, kind=PAGES, materials=q.Materials(length_max=5)).state, LACKING)

    def test_a_count_the_caller_gives_replaces_the_one_this_module_makes(self):
        materials = q.Materials(length_min=10, chars=3)
        item = self.length(500, kind=PAGES, materials=materials)
        self.assertEqual((item.state, item.measure("chars")), (LACKING, 3))

    def test_a_count_of_zero_from_the_caller_is_a_real_count_and_a_negative_or_fractional_one_is_not(self):
        """부르는 쪽이 `gate.readable_chars` 가 준 0(읽을 글자가 없음)을 그대로 넘길 수 있다 — 0 은 값이고 오류가 아니다(하한·상한은 1 이상)."""
        item = self.length(500, kind=PAGES, materials=q.Materials(length_min=10, chars=0))
        self.assertEqual((item.state, item.level, item.measure("chars"), item.gap), (LACKING, WARN, 0, 10))
        for bad in (-1, True, 1.5, "3"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    q.assess("제목", "글", kind=PAGES, materials=q.Materials(length_min=10, chars=bad))

    def test_the_kind_limits_do_not_apply_to_the_naver_path(self):
        item = self.length(500, materials=q.Materials(length_min=10_000))
        self.assertEqual(item.basis_value("profile.min_chars"), rules.profile_value(None, "min_chars"))

    def test_an_empty_or_blank_body_cannot_be_measured(self):
        for body in ("", "   \n\t ", "​​"):
            with self.subTest(body=repr(body)):
                item = result(q.LENGTH, body=body)
                self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_EMPTY))

    def test_a_body_above_the_scan_limit_is_still_measured_for_the_length(self):
        item = self.length(garbage.MAX_SCAN_CHARS + 1)
        self.assertEqual((item.state, item.level, item.measure("chars")), (LACKING, WARN, garbage.MAX_SCAN_CHARS + 1))

    def test_a_malformed_limit_is_a_value_error_before_the_text_is_looked_at(self):
        for bad in (0, -1, True, 1.5, "10"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    q.assess("제목", "글", kind=PAGES, materials=q.Materials(length_min=bad))


class StructureTest(unittest.TestCase):
    """지표 2 — 구조(네이버만): 소제목 수가 프로필 범위 밖·목록이 꼭 필요한데 없음·문단이 프로필 문단 길이보다 김. AI-4 의 `structure_problems` 를 부른다."""

    def structure(self, body, **kwargs):
        return result(q.STRUCTURE, body=body, **kwargs)

    def test_the_heading_count_boundaries_follow_the_default_profile_range(self):
        low, high = rules.profile_value(None, "subheading_min"), rules.profile_value(None, "subheading_max")
        fake = S.profile(subheading_min=low, subheading_max=high, paragraph_max_chars=10_000)
        for count, signals in ((low - 1, ["headings_few"]), (low, []), (high, []), (high + 1, ["headings_many"])):
            with self.subTest(count=count):
                item = self.structure(S.markdown(count), profile=fake)
                self.assertEqual(list(item.signals), signals)
                self.assertEqual((item.state, item.measure("headings")), (LACKING if signals else OK, count))
                self.assertEqual((item.basis_value("profile.subheading_min"), item.basis_value("profile.subheading_max")), (low, high))

    def test_the_default_profile_is_read_when_there_is_no_profile(self):
        low, high = rules.profile_value(None, "subheading_min"), rules.profile_value(None, "subheading_max")
        self.assertEqual(self.structure(S.markdown(low - 1)).signals, ("headings_few",))
        self.assertNotIn("headings_few", self.structure(S.markdown(low)).signals)
        self.assertNotIn("headings_many", self.structure(S.markdown(high)).signals)
        self.assertEqual(self.structure(S.markdown(high + 1)).signals, ("headings_many",))
        self.assertIn(q.NOTE_DEFAULT_PROFILE, self.structure(S.markdown(low)).notes)

    def test_a_fake_profile_moves_the_heading_boundaries(self):
        fake = S.profile(subheading_min=2, subheading_max=3, paragraph_max_chars=10_000)
        for count, signals in ((1, ["headings_few"]), (2, []), (3, []), (4, ["headings_many"])):
            with self.subTest(count=count):
                self.assertEqual(list(self.structure(S.markdown(count), profile=fake).signals), signals)
        wide = S.profile(subheading_min=7, subheading_max=9, paragraph_max_chars=10_000)
        self.assertEqual(self.structure(S.markdown(6), profile=wide).signals, ("headings_few",))
        self.assertEqual(self.structure(S.markdown(7), profile=wide).signals, ())

    def test_the_paragraph_length_boundary_is_the_profile_value_and_counts_spaces(self):
        for limit in (50, 180, 400):
            fake = S.profile(subheading_min=1, subheading_max=9, paragraph_max_chars=limit)
            for size, signals in ((limit, []), (limit + 1, ["paragraph_long"])):
                with self.subTest(limit=limit, size=size):
                    item = self.structure("## 소제목\n\n" + S.solid(size), profile=fake)
                    self.assertEqual(list(item.signals), signals)
                    self.assertEqual((item.measure("longest_paragraph"), item.basis_value("profile.paragraph_max_chars")), (size, limit))
        fake = S.profile(subheading_min=1, subheading_max=9, paragraph_max_chars=10)
        self.assertEqual(self.structure("## 소제목\n\n" + "가 " * 5 + "나", profile=fake).signals, ("paragraph_long",))      # 공백 포함 11자

    def test_lines_of_one_paragraph_are_joined_into_one_paragraph(self):
        fake = S.profile(subheading_min=1, subheading_max=9, paragraph_max_chars=30)
        body = "## 소제목\n\n" + S.solid(20) + "\n" + S.solid(20)
        item = self.structure(body, profile=fake)
        self.assertEqual((item.measure("paragraphs"), item.measure("longest_paragraph"), item.signals), (1, 41, ("paragraph_long",)))

    def test_a_list_is_required_only_when_the_profile_asks_for_it(self):
        base = S.markdown(1)
        self.assertEqual(self.structure(base, profile=S.profile(paragraph_max_chars=10_000)).signals, ())
        needing = S.profile(require_list=True, paragraph_max_chars=10_000)
        self.assertEqual(self.structure(base, profile=needing).signals, ("list_missing",))
        for line in ("- 가", "* 가", "+ 가", "• 가", "1. 가", "1) 가"):
            with self.subTest(line=line):
                item = self.structure(base + "\n\n" + line, profile=needing)
                self.assertEqual((item.signals, item.measure("lists")), ((), 1))
        self.assertEqual(self.structure(base, profile=needing).basis_value("profile.require_list"), 1)

    def test_a_date_like_line_is_not_a_numbered_list(self):
        needing = S.profile(require_list=True, paragraph_max_chars=10_000)
        item = self.structure(S.markdown(1) + "\n\n2026. 10. 30 에 고쳤어요", profile=needing)
        self.assertEqual(item.signals, ("list_missing",))

    def test_headings_of_every_markdown_level_count_like_the_renderer(self):
        fake = S.profile(subheading_min=1, subheading_max=9, paragraph_max_chars=10_000)
        body = "# 가\n\n문장이에요.\n\n### 나\n\n문장이에요.\n\n###### 다\n\n문장이에요."
        self.assertEqual(self.structure(body, profile=fake).measure("headings"), 3)
        self.assertEqual(self.structure("#해시태그 같은 줄이에요.\n\n문장이에요.", profile=fake).measure("headings"), 0)      # `#` 뒤에 공백이 없으면 제목이 아니다
        self.assertEqual(self.structure("## \n\n문장이에요.", profile=fake).measure("headings"), 0)                  # 내용이 없는 제목 줄은 버려진다

    def test_a_code_block_hides_the_heading_marks_inside_it(self):
        fake = S.profile(subheading_min=1, subheading_max=9, paragraph_max_chars=10_000)
        body = "## 가\n\n```\n# 코드 안의 줄\n```\n\n문장이에요."
        item = self.structure(body, profile=fake)
        self.assertEqual((item.measure("headings"), item.measure("paragraphs")), (1, 1))

    def test_a_plain_body_estimates_a_heading_from_a_one_line_paragraph_and_says_so(self):
        fake = S.profile(subheading_min=1, subheading_max=9, paragraph_max_chars=10_000, max_title_chars=40)
        item = self.structure(S.plain(3), profile=fake)
        self.assertEqual((item.measure("headings"), item.notes.count(q.NOTE_HEADINGS_ESTIMATED)), (3, 1))
        self.assertNotIn(q.NOTE_HEADINGS_ESTIMATED, self.structure(S.markdown(3), profile=fake).notes)

    def test_a_one_line_paragraph_that_ends_like_a_sentence_or_is_too_long_is_not_estimated_as_a_heading(self):
        fake = S.profile(subheading_min=0, subheading_max=9, paragraph_max_chars=10_000, max_title_chars=12)
        for line, heading in (("짧은 제목", True), ("짧은 문장이에요.", False), ("짧은 문장이에요!", False), ("짧은 문장이에요…", False), ("짧은 문장이에요.”", False), (S.solid(12), True), (S.solid(13), False)):
            with self.subTest(line=line):
                item = self.structure("첫 문단이에요.\n\n" + line + "\n\n다음 문단이에요.", profile=fake)
                self.assertEqual(item.measure("headings"), int(heading))

    def test_the_heading_estimate_limit_is_the_profile_title_length(self):
        for limit in (10, 30):
            fake = S.profile(subheading_min=0, subheading_max=9, paragraph_max_chars=10_000, max_title_chars=limit)
            for size, heading in ((limit, 1), (limit + 1, 0)):
                with self.subTest(limit=limit, size=size):
                    self.assertEqual(self.structure("첫 문단이에요.\n\n" + S.solid(size) + "\n\n다음 문단이에요.", profile=fake).measure("headings"), heading)

    def test_pages_and_blogger_have_no_structure_rule(self):
        for kind in (PAGES, BLOGGER):
            for body in (S.markdown(3), ""):
                with self.subTest(kind=kind, body=bool(body)):
                    item = self.structure(body, kind=kind)
                    self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_NO_RULE))

    def test_empty_and_too_long_cannot_be_measured(self):
        self.assertEqual(self.structure("  ").reason, q.REASON_EMPTY)
        self.assertEqual(self.structure(S.solid(garbage.MAX_SCAN_CHARS + 1)).reason, q.REASON_TOO_LONG)

    def test_it_agrees_with_the_package_builder_on_the_heading_count(self):
        from chanceblog_desktop.check.profile_options import subheading_count
        from chanceblog_desktop.content.profiles import NaverProfile
        from chanceblog_desktop.render.naver import build_package
        real = NaverProfile("naver_a", "블로그 에이", "https://blog.naver.com/exampleaaa", default_tags=("생활",))
        for count in (0, 1, 3, 6):
            body = S.markdown(count)
            with self.subTest(count=count):
                package = build_package(real, title="제목", body=body, tags=("생활",))
                self.assertEqual(self.structure(body, profile=real).measure("headings"), subheading_count(package.body_html))

    def test_the_gap_counts_the_problems(self):
        fake = S.profile(subheading_min=3, subheading_max=3, paragraph_max_chars=5)
        item = self.structure("## 가\n\n" + S.solid(6) + "\n\n" + S.solid(7), profile=fake)
        self.assertEqual((item.gap, item.signals), (3, ("headings_few", "paragraph_long")))
        self.assertEqual(self.structure(S.markdown(3), profile=S.profile(subheading_min=3, subheading_max=3, paragraph_max_chars=10_000)).gap, 0)


class IntroTest(unittest.TestCase):
    """지표 3 — 도입부(새 어림 규칙 셋, 모두 `참고 신호` 로만): 첫 문단이 너무 짧거나 김 · 핵심 키워드가 앞 두 문장에 없음 · 상투구 사전 일치."""

    def intro(self, body, **kwargs):
        return result(q.INTRO, body=body, **kwargs)

    def first(self, size, filler="가"):
        return (filler * (size - 1)) + "."

    def test_the_short_boundary_is_the_table_value_and_counts_spaces(self):
        low = q.INTRO_TABLE.min_chars
        for size, signals in ((low - 1, ["intro_short"]), (low, []), (low + 1, [])):
            with self.subTest(size=size):
                item = self.intro(self.first(size), profile=S.profile(paragraph_max_chars=10_000))
                self.assertEqual(list(item.signals), signals)
                self.assertEqual((item.measure("first_chars"), item.basis_value("intro.min_chars")), (size, low))
        spaced = "가 " * (low // 2 - 1) + "나"
        self.assertEqual(len(spaced), low - 1)
        self.assertEqual(self.intro(spaced, profile=S.profile(paragraph_max_chars=10_000)).signals, ("intro_short",))

    def test_the_first_paragraph_length_counts_the_spaces_so_the_limit_is_read_with_them(self):
        """WIP7 Q-4 — 첫 문단의 길이는 공백을 포함한 글자 수다. 위 시험의 띄어쓴 예는 공백을 빼고 세어도 하한보다 짧아서 '공백을 빼고 센다' 는 잘못을 못 잡았다.
        여기는 짝이다: 공백을 포함하면 하한과 같아서 충분하고 공백을 빼면 하한보다 짧은 글, 그리고 공백을 포함해도 하한보다 하나 짧아서 부족한 글."""
        low = q.INTRO_TABLE.min_chars

        def spaced(size):
            pairs = (size - 1) // 2
            return "가 " * pairs + "나" * (size - 2 * pairs)

        exact, below = spaced(low), spaced(low - 1)
        self.assertEqual((len(exact), len(below)), (low, low - 1))
        self.assertLess(len("".join(exact.split())), low)                         # 공백을 빼고 세면 하한보다 짧다 — 그래도 충분해야 한다
        fake = S.profile(paragraph_max_chars=10_000)
        item = self.intro(exact, profile=fake)
        self.assertEqual((list(item.signals), item.measure("first_chars")), ([], low))
        item = self.intro(below, profile=fake)
        self.assertEqual((list(item.signals), item.measure("first_chars")), (["intro_short"], low - 1))

    def test_the_short_boundary_follows_the_table(self):
        table = q.IntroTable(20, q.INTRO_TABLE.keyword_sentences, q.INTRO_TABLE.cliches)
        with mock.patch.object(q, "INTRO_TABLE", table):
            self.assertEqual(self.intro(self.first(19), profile=S.profile()).signals, ("intro_short",))
            self.assertEqual(self.intro(self.first(20), profile=S.profile()).signals, ())

    def test_the_long_boundary_is_the_profile_paragraph_limit(self):
        for limit in (60, 180):
            fake = S.profile(paragraph_max_chars=limit)
            for size, signals in ((limit, []), (limit + 1, ["intro_long"])):
                with self.subTest(limit=limit, size=size):
                    item = self.intro(self.first(size), profile=fake)
                    self.assertEqual(list(item.signals), signals)
                    self.assertEqual(item.basis_value("paragraph_max_chars"), limit)

    def test_the_default_profile_limit_is_read_without_a_profile(self):
        limit = rules.profile_value(None, "paragraph_max_chars")
        self.assertEqual(self.intro(self.first(limit)).signals, ())
        self.assertEqual(self.intro(self.first(limit + 1)).signals, ("intro_long",))

    def test_pages_skip_the_long_rule_unless_the_caller_gives_the_limit(self):
        item = self.intro(self.first(5_000), kind=PAGES)
        self.assertEqual((item.signals, item.notes.count(q.NOTE_PARAGRAPH_LIMIT_SKIPPED)), ((), 1))
        item = self.intro(self.first(61), kind=PAGES, materials=q.Materials(paragraph_max_chars=60))
        self.assertEqual((item.signals, item.basis_value("paragraph_max_chars")), (("intro_long",), 60))
        self.assertNotIn(q.NOTE_PARAGRAPH_LIMIT_SKIPPED, item.notes)

    def test_the_keyword_must_be_in_the_first_sentences_by_the_table_count(self):
        count = q.INTRO_TABLE.keyword_sentences
        fillers = [S.sentence(index) for index in range(count)]
        for position in range(count + 1):
            sentences = list(fillers)
            sentences.insert(position, "보일러 점검은 중요해요.")
            body = " ".join(sentences) + " " + S.paragraph(3, 50)
            with self.subTest(position=position):
                item = self.intro(body, profile=S.profile(paragraph_max_chars=10_000), materials=q.Materials(core_keywords=("보일러 점검",)))
                self.assertEqual(item.measure("keyword_in_head"), int(position < count))
                self.assertEqual("keyword_missing" in item.signals, position >= count)

    def test_the_keyword_table_count_is_read_from_the_table(self):
        sentences = [S.sentence(0), S.sentence(1), "보일러 점검은 중요해요.", S.sentence(2)]
        body = " ".join(sentences) + " " + S.paragraph(3, 50)
        kwargs = dict(profile=S.profile(paragraph_max_chars=10_000), materials=q.Materials(core_keywords=("보일러",)))
        self.assertIn("keyword_missing", self.intro(body, **kwargs).signals)
        with mock.patch.object(q, "INTRO_TABLE", q.IntroTable(q.INTRO_TABLE.min_chars, 3, q.INTRO_TABLE.cliches)):
            self.assertNotIn("keyword_missing", self.intro(body, **kwargs).signals)

    def test_the_head_sentences_continue_into_the_next_paragraph(self):
        body = S.sentence(0) + "\n\n" + "보일러 점검은 중요해요. " + S.paragraph(3, 5) + "\n\n" + S.paragraph(2, 20)
        item = self.intro(body, profile=S.profile(paragraph_max_chars=10_000), materials=q.Materials(core_keywords=("보일러",)))
        self.assertEqual(item.measure("keyword_in_head"), 1)

    def test_the_keyword_match_ignores_spacing_punctuation_and_case(self):
        body = "무선청소기, 어떻게 고를까요? " + S.paragraph(4, 5)
        for keyword in ("무선 청소기", "무선-청소기", "무선청소기"):
            with self.subTest(keyword=keyword):
                item = self.intro(body, profile=S.profile(paragraph_max_chars=10_000), materials=q.Materials(core_keywords=(keyword,)))
                self.assertEqual(item.measure("keyword_in_head"), 1)
        body = "WiFi 공유기를 고르는 법. " + S.paragraph(4, 5)
        item = self.intro(body, profile=S.profile(paragraph_max_chars=10_000), materials=q.Materials(core_keywords=("wifi",)))
        self.assertEqual(item.measure("keyword_in_head"), 1)

    def test_any_one_keyword_is_enough_and_blank_keywords_are_ignored(self):
        body = "보일러 점검은 중요해요. " + S.paragraph(4, 5)
        kwargs = dict(profile=S.profile(paragraph_max_chars=10_000))
        self.assertEqual(self.intro(body, materials=q.Materials(core_keywords=("에어컨", "보일러")), **kwargs).measure("keyword_in_head"), 1)
        item = self.intro(body, materials=q.Materials(core_keywords=("", "  ", "...")), **kwargs)
        self.assertEqual((item.measure("keyword_in_head"), q.NOTE_KEYWORD_SKIPPED in item.notes), (None, True))

    def test_no_keywords_skip_the_keyword_rule_and_say_so(self):
        item = self.intro(S.paragraph(4), profile=S.profile(paragraph_max_chars=10_000))
        self.assertEqual((item.signals, q.NOTE_KEYWORD_SKIPPED in item.notes), ((), True))
        self.assertIsNone(item.measure("keyword_in_head"))

    def test_every_cliche_in_the_table_is_matched_and_each_line_has_an_effect(self):
        self.assertEqual(len(q.INTRO_TABLE.cliches), 16)
        for number, phrase in q.INTRO_TABLE.cliches:
            body = S.paragraph(2) + " " + phrase + " " + S.paragraph(2, 10)
            fake = S.profile(paragraph_max_chars=10_000)
            with self.subTest(number=number, phrase=phrase):
                item = self.intro(body, profile=fake)
                self.assertIn("cliche", item.signals)
                self.assertGreaterEqual(item.measure("cliche_hits"), 1)
                without = q.IntroTable(q.INTRO_TABLE.min_chars, q.INTRO_TABLE.keyword_sentences, tuple(line for line in q.INTRO_TABLE.cliches if line[0] != number))
                with mock.patch.object(q, "INTRO_TABLE", without):
                    self.assertNotIn("cliche", self.intro(body, profile=fake).signals)

    def test_the_cliche_match_ignores_spacing_and_punctuation(self):
        fake = S.profile(paragraph_max_chars=10_000)
        for text in ("안 녕 하 세 요!", "안녕하세요", "안녕,하세요"):
            with self.subTest(text=text):
                self.assertIn("cliche", self.intro(S.paragraph(3) + " " + text, profile=fake).signals)
        self.assertNotIn("cliche", self.intro(S.paragraph(4), profile=fake).signals)

    def test_only_the_first_paragraph_is_scanned_for_cliches(self):
        fake = S.profile(paragraph_max_chars=10_000)
        body = S.paragraph(4) + "\n\n안녕하세요 여러분 " + S.paragraph(3, 9)
        self.assertNotIn("cliche", self.intro(body, profile=fake).signals)

    def test_a_cliche_in_a_heading_is_not_the_first_paragraph(self):
        fake = S.profile(paragraph_max_chars=10_000)
        body = "## 안녕하세요\n\n" + S.paragraph(4)
        self.assertNotIn("cliche", self.intro(body, profile=fake).signals)

    def test_the_hint_is_never_a_shortfall(self):
        bodies = (self.first(5), S.paragraph(2) + " 안녕하세요", S.paragraph(5), self.first(500))
        for body in bodies:
            with self.subTest(body=len(body)):
                item = self.intro(body, profile=S.profile(paragraph_max_chars=100), materials=q.Materials(core_keywords=("에어컨",)))
                self.assertIn(item.state, (OK, HINT))
                self.assertEqual((item.level, item.gap), (NONE, len(item.signals)))

    def test_without_a_first_paragraph_it_cannot_be_measured(self):
        for body in ("## 소제목뿐\n\n- 목록뿐", "## 가\n\n> 인용뿐"):
            with self.subTest(body=body):
                item = self.intro(body)
                self.assertEqual((item.state, item.reason), (UNKNOWN, q.REASON_NO_PARAGRAPH))
        self.assertEqual(self.intro("").reason, q.REASON_EMPTY)
        self.assertEqual(self.intro(S.solid(garbage.MAX_SCAN_CHARS + 1)).reason, q.REASON_TOO_LONG)

    def test_the_first_paragraph_is_the_first_prose_paragraph_even_after_a_heading(self):
        body = "## 가\n\n" + self.first(10) + "\n\n" + self.first(200)
        item = self.intro(body, profile=S.profile(paragraph_max_chars=10_000))
        self.assertEqual((item.measure("first_chars"), item.signals), (10, ("intro_short",)))


class RepeatAndShapeTest(unittest.TestCase):
    """지표 4(같은 말 반복 — 권장)·5(글 모양 깨짐 — 경고): `check/garbage.scan` 의 걸림을 종류별로 센다."""

    SHAPE = {"broken": "깨진 � 글자", "invisible": "보이지​않는 글자", "control": "제어\x01글자", "entity": "공백&nbsp;표시", "fence": "```\n코드\n```", "placeholder": "빈 {{이름}} 자리"}

    def test_the_two_metrics_split_the_scan_kinds_between_them(self):
        self.assertEqual(q._REPEAT_KINDS, ("dup_word", "dup_sentence"))
        self.assertEqual(set(q._REPEAT_KINDS) | set(q._SHAPE_KINDS), set(garbage.KINDS))
        self.assertEqual(set(q._REPEAT_KINDS) & set(q._SHAPE_KINDS), set())
        self.assertEqual(q._SHAPE_KINDS, tuple(kind for kind in garbage.KINDS if kind not in ("dup_word", "dup_sentence")))

    def test_a_word_three_times_in_a_row_is_a_repeat_and_twice_is_not(self):
        item = result(q.REPEAT, body=S.paragraph(2) + " 정말 정말 정말 좋아요.")
        self.assertEqual((item.state, item.level, item.signals, item.measure("dup_word")), (LACKING, ADVISE, ("dup_word",), 1))
        item = result(q.REPEAT, body=S.paragraph(2) + " 정말 정말 좋아요.")
        self.assertEqual((item.state, item.measure("dup_word")), (OK, 0))

    def test_a_sentence_of_ten_or_more_letters_twice_is_a_repeat(self):
        same = "오늘은 날씨가 정말 맑아서 산책하기 좋아요."
        item = result(q.REPEAT, body=same + " " + S.sentence(1) + " " + same)
        self.assertEqual((item.state, item.signals, item.measure("dup_sentence")), (LACKING, ("dup_sentence",), 1))
        self.assertEqual(result(q.REPEAT, body=same + " " + S.sentence(1)).state, OK)

    def test_each_shape_kind_is_found_by_its_own_name(self):
        for kind, text in self.SHAPE.items():
            with self.subTest(kind=kind):
                item = result(q.SHAPE, body=S.paragraph(2) + "\n\n" + text)
                self.assertEqual((item.state, item.level), (LACKING, WARN))
                self.assertIn(kind, item.signals)
                self.assertGreaterEqual(item.measure(kind), 1)
                self.assertEqual(item.gap, sum(item.measure(name) for name in q._SHAPE_KINDS))

    def test_a_shape_problem_is_not_a_repeat_and_a_repeat_is_not_a_shape_problem(self):
        report = q.assess("제목", S.paragraph(2) + " 정말 정말 정말 좋아요. 깨진 � 글자")
        self.assertEqual((report.result(q.REPEAT).signals, report.result(q.SHAPE).signals), (("dup_word",), ("broken",)))

    def test_every_kind_is_measured_even_when_it_is_zero(self):
        item = result(q.SHAPE, body=S.paragraph(3))
        self.assertEqual([value.name for value in item.measured], list(q._SHAPE_KINDS))
        self.assertEqual({value.value for value in item.measured}, {0})
        item = result(q.REPEAT, body=S.paragraph(3))
        self.assertEqual([value.name for value in item.measured], list(q._REPEAT_KINDS))

    def test_the_counts_equal_the_scan_findings(self):
        body = S.paragraph(2) + " 정말 정말 정말 좋아요. 깨진 � 글자 보이지​않는 글자 공백&nbsp;표시 빈 {{이름}} 자리"
        report = garbage.scan("제목", body)
        shape = result(q.SHAPE, body=body)
        for kind in q._SHAPE_KINDS:
            self.assertEqual(shape.measure(kind), sum(1 for item in report.findings if item.kind == kind), kind)

    def test_the_title_is_scanned_too(self):
        item = result(q.SHAPE, title="제목�", body=S.paragraph(3))
        self.assertEqual((item.state, item.signals), (LACKING, ("broken",)))

    def test_both_are_the_same_for_every_kind_of_post(self):
        body = S.paragraph(2) + " 정말 정말 정말 좋아요. 깨진 � 글자"
        for kind in (NAVER, PAGES, BLOGGER):
            with self.subTest(kind=kind):
                report = q.assess("제목", body, kind=kind)
                self.assertEqual((report.result(q.REPEAT).state, report.result(q.SHAPE).state), (LACKING, LACKING))

    def test_empty_and_too_long_cannot_be_measured(self):
        for metric in (q.REPEAT, q.SHAPE):
            self.assertEqual(result(metric, body=" ").reason, q.REASON_EMPTY)
            self.assertEqual(result(metric, body=S.solid(garbage.MAX_SCAN_CHARS + 1)).reason, q.REASON_TOO_LONG)
            self.assertEqual(result(metric, title=S.solid(garbage.MAX_SCAN_CHARS + 1), body=S.paragraph(3)).reason, q.REASON_TOO_LONG)


if __name__ == "__main__":
    unittest.main()
