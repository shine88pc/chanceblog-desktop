"""입력 칸 정리 1차(INPUTS-1)의 Seed 관리 부분 시험(PySide6 없이 돈다 — CI 와 같은 조건).

운영자 원칙: "이 칸에는 무엇을 키인하라고 놔둔 거지? 어떤 형식으로 적어야 하는 게 맞을까? 라는 고민이 있어서는 안 된다." — 새 Seed 를 등록할 때 사용자만 아는 것은 출발 낱말 하나뿐이다. 나머지는 고르게 하거나 접어 둔다.

지키는 것:
  1) 대분류·중분류는 이미 등록한 Seed 의 낱말을 칩으로 고른다 — 많이 쓴 것부터, 중분류는 고른 대분류(이미 있는 분류일 때)의 것만. 가려지거나 줄어드는 글은 칩이 되지 않는다. 새 분류만 '새로 적기' 로 적는다(등록한 분류가 없으면 입력 칸이 바로 열려 있다).
  2) 우선·제외 키워드는 블로그 관리와 같은 제안 칩이다 — 한도·짝 칸(우선↔제외) 겹침은 칩으로 만들 수 없고, 목록에 없는 낱말만 '직접 추가' 로 적는다.
  3) 제안 이유는 '더 적기(선택)' 로 접는다 — 새 폼에서는 늘, 씨앗 상세에서는 이유가 비어 있을 때만. 글이나 오류가 있으면(브랜드 예외의 '이유를 적어 주세요' 도 오류다) 열려 있고, 접혀 있어도 값은 그대로다.
  4) 칩으로 고른 값은 직접 적은 값과 서비스로 가는 값이 같다(저장 형식·검사 규칙은 그대로다).
  5) 안내 문장은 사실이다 — 지역을 정하는 곳이 아직 앱에 없다는 것, 제안 파일이 없을 때 갈 곳.
실제 Seed 낱말·블로그 이름은 이 시험에 없다(예시 낱말뿐).
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import topics_support as ts  # noqa: E402

from chanceblog_desktop.content.profiles import find_markup  # noqa: E402
from chanceblog_desktop.topics import channels as ch  # noqa: E402
from chanceblog_desktop.topics import seeds as sd  # noqa: E402
from chanceblog_desktop.ui.core import blog_options as bo, jobs, seed_form as sf, seed_text, seeds, seeds_view, text  # noqa: E402
from test_ui_seeds_core import Real, drive, load, new_controller  # noqa: E402,I001

T = text.T
SECRET = "AK" + "IA" + "ABCDEFGHIJKLMNOP"


def fields_of(controller):
    return {field["name"]: field for field in controller.drawer_view()["fields"]}


def seed_list(*rows):
    """(번호, 대분류, 중분류) 목록 → 예시 씨앗들."""
    return [ts.example_seed(seed_id=f"ex-{number}", keyword=f"예시 낱말 {number}", major=major, minor=minor, scope="naver_a", state="proposed") for number, major, minor in rows]


def controller_with(test, items):
    real = Real(test, items)
    load(real.controller)
    return real


# ---- 1) 이미 등록한 분류를 칩으로 --------------------------------------------------------------------------------------------------------
class RegisteredWordsTest(unittest.TestCase):
    def test_the_words_come_most_used_first_then_in_registration_order_and_a_case_only_difference_is_one_word(self):
        items = seed_list((1, "가 분류", "하나"), (2, "나 분류", "하나"), (3, "나 분류", "하나"), (4, "다 분류", "둘"), (5, "Zed", "하나"), (6, "zed", "셋"), (7, "다 분류", "둘"), (8, "다 분류", "넷"))
        self.assertEqual(sf.registered_words(items, "major"), ("다 분류", "나 분류", "Zed", "가 분류"), "다 분류 3 · 나 분류 2 · Zed 2(대소문자만 다른 것은 하나로) · 가 분류 1 — 같은 수는 먼저 등록된 순")
        self.assertEqual(sf.registered_words(items, "minor"), ("하나", "둘", "셋", "넷"), "중분류도 같은 규칙(하나 4 · 둘 2 · 셋·넷 1)")

    def test_the_minor_words_follow_the_chosen_major_only_when_that_major_is_already_registered(self):
        items = seed_list((1, "가 분류", "하나"), (2, "가 분류", "둘"), (3, "나 분류", "셋"))
        self.assertEqual(sf.registered_words(items, "minor", "가 분류"), ("하나", "둘"))
        self.assertEqual(sf.registered_words(items, "minor", "  가   분류 "), ("하나", "둘"), "공백을 다듬은 같은 이름")
        self.assertEqual(sf.registered_words(items, "minor", "없는 분류"), ("하나", "둘", "셋"), "등록되지 않은 대분류(새 분류)면 등록된 중분류 전부")
        self.assertEqual(sf.registered_words(items, "minor", ""), ("하나", "둘", "셋"), "대분류를 안 골랐으면 전부")
        self.assertEqual(sf.registered_words(items, "major", "가 분류"), ("가 분류", "나 분류"), "대분류 칩은 고른 값에 따라 달라지지 않는다")

    def test_a_word_that_would_be_masked_is_never_offered_because_the_chip_text_goes_into_the_field_as_it_is(self):
        items = seed_list((1, "정상 분류", "하나"), (2, SECRET, "둘"))
        self.assertEqual(sf.registered_words(items, "major"), ("정상 분류",))
        self.assertNotIn(SECRET, repr(sf.registered_words(items, "major")))
        self.assertEqual(sf.registered_words(items, "minor"), ("하나", "둘"))
        self.assertEqual(sf.shown("가" * (ch.MAX_NAME + 5), ch.MAX_NAME) == "가" * (ch.MAX_NAME + 5), False, "길어서 줄어드는 글도 같은 규칙으로 걸러진다(저장된 씨앗에는 없지만 칩은 글 그대로를 넣는다)")

    def test_at_most_the_limit_is_offered_most_used_first(self):
        rows = [(number, f"분류 {number:02d}", "하나") for number in range(1, 31)] + [(100 + extra, "분류 30", "하나") for extra in range(3)]
        words = sf.registered_words(seed_list(*rows), "major")
        self.assertEqual((len(words), words[0], sf.PICK_LIMIT), (20, "분류 30", 20))

    def test_a_seed_without_a_word_or_with_the_empty_word_adds_nothing(self):
        items = seed_list((1, "분류", "하나"))
        self.assertEqual(sf.registered_words(items, "minor", "분류"), ("하나",))
        self.assertEqual(sf.registered_words([], "major"), ())


class NewFormPickTest(unittest.TestCase):
    def test_the_major_and_the_minor_are_chips_of_the_registered_words_and_the_typing_box_is_closed(self):
        controller = new_controller()
        controller.open_new()
        fields = fields_of(controller)
        for name in ("major", "minor"):
            field = fields[name]
            self.assertEqual((field["kind"], field["pick"], field["custom"], field["custom_label"]), ("line", True, False, "새로 적기"), name)
            self.assertTrue(field["options"] and all(not option["checked"] for option in field["options"]), name)
            self.assertTrue(field["required"], "필수 표시는 그대로다")
        self.assertEqual([option["label"] for option in fields["major"]["options"]][:1], ["예시 대분류 하나"], "가장 많이 쓴 분류가 먼저")
        self.assertIn("새로 적기", fields["major"]["hint"])
        self.assertFalse(fields["excluded_keywords"]["custom"], "직접 추가 입력 칸도 접혀 있다")

    def test_with_no_registered_seed_the_typing_box_is_open_right_away_so_there_is_no_dead_end(self):
        controller = new_controller("empty")
        controller.open_new()
        for name in ("major", "minor"):
            field = fields_of(controller)[name]
            self.assertEqual((field["options"], field["custom"], field["pick"]), ([], True, True), name)
        controller.edit("major", "새 분류")
        self.assertEqual(controller.new_values["major"], "새 분류", "입력 칸에 적는 것은 그대로 값이 된다")

    def test_choosing_a_chip_sets_the_value_and_choosing_it_again_clears_it_and_an_unknown_word_is_refused(self):
        controller = new_controller()
        controller.open_new()
        self.assertTrue(controller.choose_option("major", "예시 대분류 둘"))
        self.assertEqual(controller.new_values["major"], "예시 대분류 둘")
        self.assertEqual([option["checked"] for option in fields_of(controller)["major"]["options"] if option["label"] == "예시 대분류 둘"], [True])
        self.assertTrue(controller.choose_option("major", "예시 대분류 둘"))
        self.assertEqual(controller.new_values["major"], "", "이미 고른 칩을 다시 누르면 비운다")
        self.assertFalse(controller.choose_option("major", "등록한 적 없는 분류"))
        self.assertEqual(controller.new_values["major"], "")
        self.assertFalse(controller.choose_option("keyword", "예시 낱말 가"), "칩이 아닌 칸은 고를 수 없다")
        self.assertFalse(controller.choose_option("reason", "x"))

    def test_the_minor_chips_follow_the_chosen_major_and_a_minor_kept_from_before_is_shown_in_the_typing_box(self):
        controller = new_controller()
        controller.open_new()
        everything = [option["label"] for option in fields_of(controller)["minor"]["options"]]
        controller.choose_option("major", "예시 대분류 둘")
        under = [option["label"] for option in fields_of(controller)["minor"]["options"]]
        self.assertEqual(under, ["예시 중분류 하나"], "대분류 '둘' 의 중분류는 하나뿐이다")
        self.assertGreater(len(everything), len(under))
        controller.choose_option("minor", "예시 중분류 하나")
        controller.choose_option("major", "예시 대분류 하나")
        field = fields_of(controller)["minor"]
        self.assertIn("예시 중분류 하나", [option["label"] for option in field["options"]])
        controller.edit("minor", "다른 대분류에 있던 이름")
        field = fields_of(controller)["minor"]
        self.assertEqual((field["custom"], field["value"], [option["checked"] for option in field["options"]].count(True)), (True, "다른 대분류에 있던 이름", 0), "보기에 없는 글은 지우지 않고 입력 칸에 보인다")

    def test_opening_the_typing_box_keeps_what_is_there_and_choosing_a_chip_closes_it_again(self):
        controller = new_controller()
        controller.open_new()
        self.assertTrue(controller.open_custom("minor"))
        field = fields_of(controller)["minor"]
        self.assertEqual((field["custom"], field["value"]), (True, ""))
        controller.edit("minor", "새로 적은 이름")
        self.assertTrue(fields_of(controller)["minor"]["custom"])
        self.assertTrue(controller.choose_option("minor", "예시 중분류 하나"))
        field = fields_of(controller)["minor"]
        self.assertEqual((field["custom"], field["value"]), (False, "예시 중분류 하나"))
        self.assertFalse(controller.open_custom("keyword"), "칩이 없는 칸에는 직접 쓰기 칩이 없다")
        self.assertFalse(controller.open_custom("seed_type"))

    def test_a_chip_keeps_what_was_typed_in_the_new_box_and_opening_the_box_again_brings_it_back_without_touching_a_file(self):
        """S 검증 F3 — 직접 쓴 글이 칩으로 바뀌어 들어가도 '새로 적기' 를 다시 열면 돌아온다. 기억은 화면 상태에만 있고 파일에는 아무것도 쓰지 않는다."""
        real = controller_with(self, seed_list((1, "예시 대분류 하나", "예시 중분류 하나"), (2, "예시 대분류 둘", "예시 중분류 둘")))
        controller, before = real.controller, real.tree()
        controller.open_new()
        controller.open_custom("major")
        controller.edit("major", "내가 쓴 대분류")
        controller.open_custom("minor")
        controller.edit("minor", "내가 쓴 중분류")
        self.assertTrue(controller.choose_option("major", "예시 대분류 둘"))
        field = fields_of(controller)["major"]
        self.assertEqual((field["value"], field["custom"]), ("예시 대분류 둘", False), "고른 칩이 들어가고 입력 칸은 닫힌다")
        field = fields_of(controller)["minor"]
        self.assertEqual((field["value"], field["custom"]), ("내가 쓴 중분류", True), "다른 칸은 그대로다")
        self.assertTrue(controller.open_custom("major"))
        field = fields_of(controller)["major"]
        self.assertEqual((field["value"], field["custom"]), ("내가 쓴 대분류", True), "새로 적기를 다시 열면 쓴 글이 돌아온다")
        self.assertEqual(fields_of(controller)["minor"]["value"], "내가 쓴 중분류", "다른 칸의 글과 섞이지 않는다")
        self.assertEqual(controller.custom_typed, {}, "되살린 뒤에는 기억을 비운다 — 입력 칸이 그 글을 들고 있다")
        self.assertTrue(controller.open_custom("major"))
        self.assertEqual(fields_of(controller)["major"]["value"], "내가 쓴 대분류", "다시 눌러도 그대로다")
        self.assertEqual(real.tree(), before, "기억은 화면 상태에만 있다 — 저장 폴더는 한 바이트도 달라지지 않는다")

    def test_pressing_the_same_chip_again_clears_the_field_and_the_typed_text_still_comes_back(self):
        controller = new_controller()
        controller.open_new()
        controller.open_custom("major")
        controller.edit("major", "내가 쓴 대분류")
        controller.choose_option("major", "예시 대분류 둘")
        controller.choose_option("major", "예시 대분류 둘")
        self.assertEqual(controller.new_values["major"], "", "같은 칩을 다시 누르면 비운다")
        controller.open_custom("major")
        self.assertEqual(controller.new_values["major"], "내가 쓴 대분류", "칩을 다시 눌러 비운 뒤에도 쓴 글을 되살린다")

    def test_nothing_is_remembered_for_blank_text_or_a_word_that_is_itself_a_chip_and_other_text_is_never_overwritten(self):
        controller = new_controller()
        controller.open_new()
        controller.open_custom("major")
        controller.edit("major", "   ")
        controller.choose_option("major", "예시 대분류 둘")
        controller.open_custom("major")
        controller.edit("major", "예시 대분류 하나")                                              # 칩과 같은 글을 손으로 쳤다
        controller.choose_option("major", "예시 대분류 둘")
        self.assertEqual(controller.custom_typed, {}, "빈 글과 칩과 같은 글은 기억하지 않는다 — 칩 자체가 되살린다")
        controller.open_custom("major")
        controller.edit("major", "내가 쓴 대분류")
        controller.choose_option("major", "예시 대분류 둘")
        controller.edit("major", "다른 길로 들어온 글")                                           # 어떤 길로든 칸에 다른 글이 있으면
        controller.open_custom("major")
        self.assertEqual(controller.new_values["major"], "다른 길로 들어온 글", "되살리다가 있는 글을 덮어쓰지 않는다")
        self.assertEqual(controller.custom_typed, {(("new", None), "major"): "내가 쓴 대분류"}, "기억은 남는다")

    def test_the_remembered_text_counts_as_unsaved_input_and_discarding_the_form_forgets_it(self):
        controller = new_controller()
        controller.open_new()
        self.assertFalse(controller.has_unsaved() or controller.surface_unsaved())
        controller.open_custom("major")
        controller.edit("major", "내가 쓴 대분류")
        controller.choose_option("major", "예시 대분류 둘")
        controller.choose_option("major", "예시 대분류 둘")
        self.assertEqual(controller.new_values["major"], "", "칸 값은 처음과 같다(칩으로 비웠다)")
        self.assertTrue(controller.new_dirty() and controller.has_unsaved() and controller.surface_unsaved(), "그래도 기억해 둔 글은 사용자가 친 입력이다 — 닫을 때 말없이 사라지지 않는다")
        self.assertIsNotNone(controller.close_dialog())
        self.assertTrue(controller.discard_surface())
        self.assertEqual((controller.custom_typed, controller.new_dirty(), controller.has_unsaved()), ({}, False, False), "버리면 기억도 지운다")

    def test_a_registered_seed_never_carries_the_remembered_text_and_the_form_starts_clean_after_it(self):
        controller = new_controller()
        controller.open_new()
        controller.open_custom("major")
        controller.edit("major", "내가 쓴 대분류")
        controller.choose_option("major", "예시 대분류 둘")
        controller.edit("keyword", "예시 새 낱말")
        controller.edit("target_type", "product")
        controller.edit("scope", "naver_a")
        controller.choose_option("minor", "예시 중분류 하나")
        self.assertEqual(controller.custom_typed, {(("new", None), "major"): "내가 쓴 대분류"})
        self.assertEqual(drive(controller, controller.start_create)[:2], ("started", "ok"))
        made = controller.by_id()["M001"]
        self.assertEqual((made.major, made.minor), ("예시 대분류 둘", "예시 중분류 하나"), "등록되는 것은 칸에 있던 칩의 값이다")
        self.assertNotIn("내가 쓴 대분류", json.dumps(sd.seeds_to_dict([made]), ensure_ascii=False), "기억한 글은 서비스로 가지 않는다")
        self.assertEqual(controller.custom_typed, {}, "등록하고 나면 기억이 남지 않는다")

    def test_chips_do_not_change_the_field_list_so_the_drawer_is_redrawn_only_in_place(self):
        controller = new_controller()
        controller.open_new()
        self.assertIs(controller.choose_option("major", "예시 대분류 하나"), True)
        self.assertIs(controller.open_custom("minor"), True)
        self.assertIs(controller.toggle_choice("excluded_keywords", bo.KEYWORD_WORDS[0]), True)

    def test_the_new_chips_are_only_in_the_new_form_the_detail_drawer_has_no_major_or_minor_field(self):
        controller = new_controller()
        controller.open_detail("EX001")
        self.assertEqual({field["name"] for field in controller.drawer_view()["fields"]} & {"major", "minor", "keyword"}, set())
        self.assertFalse(controller.choose_option("major", "예시 대분류 하나"))
        self.assertFalse(controller.open_custom("major"))

    def test_picking_the_two_chips_and_typing_only_the_word_registers_the_same_seed_as_typing_everything(self):
        by_chips, by_typing = new_controller(), new_controller()
        for controller in (by_chips, by_typing):
            controller.open_new()
            controller.edit("keyword", "예시 새 낱말")
            controller.edit("target_type", "product")
            controller.edit("scope", "naver_a")
        by_chips.choose_option("major", "예시 대분류 둘")
        by_chips.choose_option("minor", "예시 중분류 하나")
        by_typing.edit("major", "예시 대분류 둘")
        by_typing.edit("minor", "예시 중분류 하나")
        self.assertEqual(drive(by_chips, by_chips.start_create)[:2], ("started", "ok"))
        self.assertEqual(drive(by_typing, by_typing.start_create)[:2], ("started", "ok"))
        one, two = by_chips.by_id()["M001"], by_typing.by_id()["M001"]
        self.assertEqual(sd.seeds_to_dict([one]), sd.seeds_to_dict([two]), "서비스에 가는 값이 같다")
        self.assertEqual((one.major, one.minor, one.state), ("예시 대분류 둘", "예시 중분류 하나", "proposed"))

    def test_a_missing_major_is_still_asked_for_with_the_required_sentence_under_the_chips(self):
        controller = new_controller()
        controller.open_new()
        self.assertEqual(controller.start_create()[0], "invalid")
        field = fields_of(controller)["major"]
        self.assertEqual((field["error"], field["custom"]), (T["bf_err_required"], False), "칩 아래에 필수 문장이 보이고 입력 칸은 열리지 않는다")


# ---- 2) 우선·제외 키워드는 제안 칩 ---------------------------------------------------------------------------------------------------------
class KeywordChipsTest(unittest.TestCase):
    def test_every_suggested_word_passes_the_services_word_rules_so_a_chip_can_never_make_a_save_fail(self):
        for word in bo.KEYWORD_WORDS:
            self.assertLessEqual(len(word), sd.MAX_EXCLUDED_WORD, word)
            self.assertFalse(find_markup(word), word)
        self.assertEqual(len({word.casefold() for word in bo.KEYWORD_WORDS}), len(bo.KEYWORD_WORDS))

    def test_the_two_keyword_fields_offer_the_same_suggestions_as_the_blog_management_in_both_drawers(self):
        controller = new_controller()
        for opener in (lambda: controller.open_detail("EX001"), controller.open_new):
            opener()
            fields = fields_of(controller)
            for name in ("excluded_keywords", "priority_keywords"):
                self.assertEqual([option["value"] for option in fields[name]["options"]], list(bo.KEYWORD_WORDS), name)
                self.assertFalse(fields[name]["custom"], "직접 추가 입력 칸은 접혀 있다")
                self.assertIn("직접 추가", fields[name]["hint"])
                self.assertEqual(sf.CREATE_SPEC[name].suggest, bo.KEYWORD_WORDS)
                self.assertEqual(sf.EDIT_SPEC[name].suggest, bo.KEYWORD_WORDS)

    def test_a_chip_adds_or_removes_the_word_and_keeps_the_other_words_in_order(self):
        controller = new_controller()
        controller.open_new()
        first, second = bo.KEYWORD_WORDS[0], bo.KEYWORD_WORDS[1]
        controller.edit("excluded_keywords", "내가 쓴 낱말")
        self.assertTrue(controller.toggle_choice("excluded_keywords", first))
        self.assertTrue(controller.toggle_choice("excluded_keywords", second))
        self.assertEqual(controller.new_values["excluded_keywords"], f"내가 쓴 낱말, {first}, {second}")
        self.assertTrue(controller.toggle_choice("excluded_keywords", first))
        self.assertEqual(controller.new_values["excluded_keywords"], f"내가 쓴 낱말, {second}")
        self.assertFalse(controller.toggle_choice("excluded_keywords", "목록에 없는 낱말"), "칩이 아닌 낱말은 칩으로 켤 수 없다")
        self.assertFalse(controller.toggle_choice("keyword", first))

    def test_a_word_chosen_in_the_other_keyword_field_cannot_be_turned_on_and_the_chip_says_why(self):
        controller = new_controller()
        controller.open_new()
        word = bo.KEYWORD_WORDS[2]
        controller.toggle_choice("excluded_keywords", word)
        priority = fields_of(controller)["priority_keywords"]
        chip = next(option for option in priority["options"] if option["value"] == word)
        self.assertEqual((chip["disabled"], chip["reason"], chip["checked"]), (True, T["bf_chip_other"], False))
        self.assertIn(T["bf_note_other"], priority["extra"], "꺼진 칩의 이유는 칸 아래에도 한 줄로 보인다")
        self.assertFalse(controller.toggle_choice("priority_keywords", word))
        self.assertEqual(controller.new_values["priority_keywords"], "")
        controller.toggle_choice("excluded_keywords", word)
        self.assertTrue(controller.toggle_choice("priority_keywords", word), "짝 칸에서 빼면 다시 켤 수 있다")

    def test_the_count_limit_blocks_turning_on_more_chips_but_turning_one_off_always_works(self):
        controller = new_controller()
        controller.open_new()
        words = list(bo.KEYWORD_WORDS[:sd.MAX_PRIORITY_KEYWORDS])
        for word in words:
            self.assertTrue(controller.toggle_choice("priority_keywords", word))
        field = fields_of(controller)["priority_keywords"]
        off = [option for option in field["options"] if option["disabled"]]
        self.assertEqual({option["reason"] for option in off}, {T["bf_chip_full"]})
        self.assertEqual(len(off), len(bo.KEYWORD_WORDS) - len(words))
        self.assertIn(T["bf_note_full"].format(count=sd.MAX_PRIORITY_KEYWORDS), field["extra"])
        self.assertFalse(controller.toggle_choice("priority_keywords", bo.KEYWORD_WORDS[sd.MAX_PRIORITY_KEYWORDS]))
        self.assertTrue(controller.toggle_choice("priority_keywords", words[0]), "켠 낱말을 끄는 것은 늘 된다")
        self.assertEqual(len(controller.new_values["priority_keywords"].split(", ")), sd.MAX_PRIORITY_KEYWORDS - 1)

    def test_the_typing_box_opens_for_a_word_that_is_not_a_suggestion_and_when_asked_and_on_an_error(self):
        controller = new_controller()
        controller.open_detail("EX002")
        field = fields_of(controller)["priority_keywords"]
        self.assertEqual((field["custom"], field["value"]), (True, "예시 우선 하나"), "손으로 쓴 값은 지우지 않고 입력 칸에 그대로 보인다")
        self.assertTrue(all(not option["checked"] for option in field["options"]))
        controller.open_detail("EX001")
        self.assertFalse(fields_of(controller)["excluded_keywords"]["custom"])
        self.assertTrue(controller.open_custom("excluded_keywords"))
        self.assertTrue(fields_of(controller)["excluded_keywords"]["custom"])
        controller.edit("priority_keywords", ", ".join(["가"] * 2))
        self.assertTrue(fields_of(controller)["priority_keywords"]["custom"], "오류가 있으면 입력 칸이 열려 있다")
        self.assertEqual(fields_of(controller)["priority_keywords"]["error"], T["bf_err_duplicate"])

    def test_a_chip_edit_in_the_detail_drawer_is_a_normal_unsaved_change_that_saves_through_the_provider(self):
        controller = new_controller()
        controller.open_detail("EX001")
        word = bo.KEYWORD_WORDS[3]
        self.assertTrue(controller.toggle_choice("excluded_keywords", word))
        self.assertEqual(controller.dirty_names(controller.open_seed()), ("excluded_keywords",))
        self.assertEqual(drive(controller, controller.start_save)[:2], ("started", "ok"))
        self.assertEqual(controller.by_id()["EX001"].excluded_keywords, (word,))
        self.assertTrue(fields_of(controller)["excluded_keywords"]["options"][3]["checked"])

    def test_the_chips_and_typing_give_the_same_checked_state_whatever_the_letter_case(self):
        controller = new_controller()
        controller.open_new()
        word = next(item for item in bo.KEYWORD_WORDS if any(letter.isascii() and letter.isalpha() for letter in item))
        controller.edit("excluded_keywords", word.swapcase())
        chip = next(option for option in fields_of(controller)["excluded_keywords"]["options"] if option["value"] == word)
        self.assertTrue(chip["checked"], "대소문자 구분 없이 같은 낱말이다(서비스의 중복·겹침 규칙과 같다)")


# ---- 3) 접어 둔 '더 적기(선택)' -----------------------------------------------------------------------------------------------------------
class FoldTest(unittest.TestCase):
    def test_the_new_form_folds_the_reason_closed_and_the_detail_folds_it_only_when_there_is_no_reason_yet(self):
        controller = new_controller()
        controller.open_new()
        fold = controller.drawer_view()["fold"]
        self.assertEqual((fold["fields"], fold["open"], fold["show"], fold["hide"]), (["reason"], False, "더 적기(선택)", "더 적기 닫기"))
        self.assertEqual((fold["a11y"], fold["a11y_open"]), ("더 적기(선택) 칸 펼치거나 접기", "더 적기(선택) 칸 접기"), "접근 이름이 닫힌 때와 열린 때 다르다(S 검증 F2) — 닫힌 이름은 그대로")
        self.assertEqual(sf.FOLDED, ("reason",))
        controller.open_detail("EX001")
        self.assertIsNone(controller.drawer_view()["fold"], "이유가 적힌 씨앗은 접지 않는다 — 적혀 있는 글을 숨기지 않는다")
        items = [ts.example_seed(seed_id="ex-a", keyword="예시 낱말 에이", reason="", scope="naver_a", state="proposed"), ts.example_seed(seed_id="ex-b", keyword="예시 낱말 비", reason="허용한 이유 한 줄", brand_case=True, scope="naver_b", state="proposed")]
        provider = seeds.FakeSeedsProvider()
        provider.seeds = items
        controller = seeds_view.SeedsController(provider, jobs.JobRunner())
        load(controller, provider)
        controller.open_detail("ex-a")
        self.assertEqual(controller.drawer_view()["fold"]["open"], False)
        controller.open_detail("ex-b")
        self.assertIsNone(controller.drawer_view()["fold"], "브랜드 예외는 이유가 필수라(서비스가 이유 없는 브랜드 예외를 받지 않는다) 늘 이유가 적혀 있어 접지 않는다")

    def test_the_fold_opens_when_asked_when_the_reason_has_text_or_an_error_and_forgets_it_with_the_form(self):
        controller = new_controller()
        controller.open_new()
        self.assertFalse(controller.drawer_view()["fold"]["open"])
        self.assertTrue(controller.set_fold(True))
        self.assertTrue(controller.drawer_view()["fold"]["open"])
        self.assertTrue(controller.set_fold(False))
        self.assertFalse(controller.drawer_view()["fold"]["open"])
        controller.edit("reason", "이유 한 줄")
        self.assertTrue(controller.drawer_view()["fold"]["open"], "글이 있으면 접어서 숨기지 않는다")
        controller.edit("reason", "가" * (sd.MAX_REASON + 1))
        self.assertTrue(controller.drawer_view()["fold"]["open"])
        self.assertEqual(fields_of(controller)["reason"]["error"], T["bf_err_too_long"].format(limit=sd.MAX_REASON, now=sd.MAX_REASON + 1))
        controller.edit("reason", "")
        controller.set_fold(True)
        controller.open_custom("minor")
        controller.edit("keyword", "쓰던 낱말")
        self.assertTrue(controller.discard_surface())
        controller.open_new()
        self.assertFalse(controller.drawer_view()["fold"]["open"], "새 폼을 비우면 펼친 칸도 처음으로")
        self.assertFalse(controller.custom_open)

    def test_the_reason_can_still_be_edited_and_saved_while_folded_and_a_revert_restores_the_closed_fold(self):
        provider = seeds.FakeSeedsProvider()
        provider.seeds = [ts.example_seed(seed_id="ex-a", keyword="예시 낱말 에이", reason="", scope="naver_a", state="proposed")]
        controller = seeds_view.SeedsController(provider, jobs.JobRunner())
        load(controller, provider)
        controller.open_detail("ex-a")
        controller.set_fold(True)
        self.assertTrue(controller.edit("reason", "고친 이유"))
        self.assertEqual(controller.dirty_names(controller.open_seed()), ("reason",))
        self.assertTrue(controller.revert())
        self.assertFalse(controller.drawer_view()["fold"]["open"], "되돌리면 처음 모습")
        controller.edit("reason", "저장할 이유")
        self.assertEqual(drive(controller, controller.start_save)[:2], ("started", "ok"))
        self.assertEqual(controller.by_id()["ex-a"].reason, "저장할 이유")

    def test_a_fold_that_is_not_there_cannot_be_set(self):
        controller = new_controller()
        self.assertFalse(controller.set_fold(True), "서랍이 닫혀 있다")


# ---- 4) 안내 문장은 사실이다 ----------------------------------------------------------------------------------------------------------------
class TextTest(unittest.TestCase):
    def test_the_region_sentences_name_the_placeholder_and_do_not_send_the_user_to_a_screen_that_has_no_such_field(self):
        controller = new_controller()
        controller.open_detail("EX006")
        notes = " ".join(controller.drawer_view()["notes"])
        self.assertIn(sd.REGION_PLACEHOLDER, notes)
        self.assertIn("블로그 관리의 고급에서 기준 지역으로 정해요", notes, "의도적 갱신(D1-7): 블로그 관리에 지역 칸이 생겼다")
        self.assertNotIn("아직 앱에 없어서", notes)
        controller.open_new()
        hint = fields_of(controller)["keyword"]["hint"]
        self.assertIn(sd.REGION_PLACEHOLDER, hint)
        self.assertIn(str(sd.MAX_KEYWORD), hint)
        self.assertIn("블로그 관리의 고급에서 기준 지역으로 정하고", hint)
        self.assertEqual(fields_of(controller)["keyword"]["placeholder"], "예) 겨울 난방비")

    def test_the_priority_keywords_hint_says_it_is_only_saved_and_no_candidate_code_reads_that_field_yet(self):
        """S 검증 N14 — 우선 키워드는 후보 생성이 읽지 않는다(D-110·D-241): 블로그 쪽 같은 칸처럼 칸 안내가 '지금은 저장만 해요' 라고 말한다(제외 키워드는 후보를 거르므로 그 말이 없다).
        읽는 코드가 생기면 이 시험이 빨개져 문장을 함께 고치게 한다."""
        controller = new_controller()
        controller.open_new()
        new_form = fields_of(controller)
        controller.open_detail("EX001")
        detail = fields_of(controller)
        for form in (new_form, detail):
            self.assertIn("지금은 저장만 해요", form["priority_keywords"]["hint"])
            self.assertNotIn("저장만", form["excluded_keywords"]["hint"], "제외 키워드는 후보를 거른다 — 저장만 한다고 말하면 거짓이다")
        readers = []
        for path in sorted((ROOT / "src" / "chanceblog_desktop").rglob("*.py")):
            relative = path.relative_to(ROOT / "src" / "chanceblog_desktop").as_posix()
            if relative.startswith("ui/") or relative in ("topics/seeds.py", "topics/channels.py"):
                continue                                                                          # 칸 정의·저장·화면 칸 표(씨앗·채널 프로필 칸 정의와 입출력)는 읽는 곳이 아니다
            if re.search(r"\.priority_keywords\b|\[[\"']priority_keywords[\"']\]", path.read_text(encoding="utf-8")):
                readers.append(relative)
        self.assertEqual(readers, [], "후보 생성 쪽에서 우선 키워드를 읽는 코드가 생겼다 — 칸 안내('지금은 저장만 해요')와 D-110·D-241 을 함께 고친다")

    def test_no_hint_or_sentence_keeps_an_unfilled_placeholder_such_as_the_limit_or_the_count(self):
        controller = new_controller()
        sentences = []
        for opener in (controller.open_new, lambda: controller.open_detail("EX006"), lambda: controller.open_detail("EX002")):
            opener()
            view = controller.drawer_view()
            sentences += [view["notes"], [field["hint"] for field in view["fields"]], [field["extra"] for field in view["fields"]]]
        for line in (item for group in sentences for item in group):
            for brace in ("{limit}", "{count}", "{region}", "{n}", "{label}"):
                self.assertNotIn(brace, line)

    def test_there_is_no_subtitle_and_the_buttons_name_the_two_ways_in(self):
        # Zero-Noise(D-1182): 제목 아래 부제 없음 — 길은 단추 이름이 말한다
        self.assertEqual(new_controller().view()["sub"], "")
        self.assertEqual(T["seeds_new"], "새 관심 주제 등록", "문장이 가리키는 단추의 이름이 맞다 · 의도적 갱신(P2-2, D-1187): Seed→관심 주제")
        self.assertEqual(T["seeds_import"], "제안 파일 불러오기")

    def test_the_new_texts_are_easy_words_and_none_of_them_promises_a_result(self):
        for key in ("sf_custom_new", "sf_custom_new_a11y", "sf_fold_show", "sf_fold_hide", "sf_fold_a11y", "sf_fold_a11y_open", "sf_hint_major", "sf_hint_minor", "sf_hint_excluded_keywords", "sf_hint_priority_keywords", "sf_hint_reason", "sf_hint_keyword", "seeds_info_region"):
            self.assertIn(key, seed_text.SEED_T, key)
            for word in text.FORBIDDEN:
                self.assertNotIn(word, T[key], key)


# ---- 5) 저장 형식·검사는 그대로 ---------------------------------------------------------------------------------------------------------------
class UnchangedTest(unittest.TestCase):
    def test_the_field_names_and_their_order_and_kinds_are_the_same_as_before_only_the_help_around_them_changed(self):
        self.assertEqual([(spec.name, spec.kind) for spec in sf.EDIT_FIELDS], [("priority", "flag"), ("excluded_keywords", "words"), ("priority_keywords", "words"), ("allowed_channels", "multi"), ("reason", "line")])
        self.assertEqual([(spec.name, spec.kind) for spec in sf.CREATE_FIELDS], [("keyword", "line"), ("major", "line"), ("minor", "line"), ("seed_type", "choice"), ("target_type", "choice"), ("scope", "choice"),
                                                                                  ("allowed_channels", "multi"), ("excluded_keywords", "words"), ("priority_keywords", "words"), ("sponsor_tag", "choice"), ("reason", "line")])
        self.assertEqual([spec.name for spec in sf.CREATE_FIELDS if spec.pick], ["major", "minor"])
        self.assertEqual([spec.name for spec in sf.CREATE_FIELDS if spec.suggest], ["excluded_keywords", "priority_keywords"])

    def test_the_seed_file_written_after_a_chip_registration_has_only_the_known_keys(self):
        real = controller_with(self, seeds.FakeSeedsProvider().seeds)
        controller = real.controller
        controller.open_new()
        controller.edit("keyword", "예시 새 낱말")
        controller.choose_option("major", "예시 대분류 둘")
        controller.choose_option("minor", "예시 중분류 하나")
        controller.edit("target_type", "product")
        controller.edit("scope", "naver_a")
        controller.toggle_choice("priority_keywords", bo.KEYWORD_WORDS[0])
        self.assertEqual(drive(controller, controller.start_create)[:2], ("started", "ok"))
        seed = controller.by_id()[controller.drawer[1]]
        self.assertEqual((seed.major, seed.minor, seed.priority_keywords, seed.state), ("예시 대분류 둘", "예시 중분류 하나", (bo.KEYWORD_WORDS[0],), "proposed"))
        self.assertEqual(json.loads(real.paths.seeds.read_text(encoding="utf-8")), sd.seeds_to_dict(controller.seeds()), "서비스가 자기 파일에 쓴 것이 화면이 읽은 것과 같다")


if __name__ == "__main__":
    unittest.main()
