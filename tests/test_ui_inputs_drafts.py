"""입력 칸 정리 1차(INPUTS-1)의 초안 '만드는 방법' 칸 부분 시험(PySide6 없이 돈다 — CI 와 같은 조건).

운영자 원칙: "이 칸에는 무엇을 키인하라고 놔둔 거지? 어떤 형식으로 적어야 하는 게 맞을까? 라는 고민이 있어서는 안 된다." — 선택 칸 여덟은 그대로 두되, 안내가 한도와 모양을 **미리** 말한다(거절된 뒤에야 알던 숫자였다).

지키는 것:
  1) 칸마다 한도 숫자가 안내에 있다 — 한 줄 칸은 글자 수, 줄마다 적는 칸은 줄 수와 한 줄의 글자 수. 숫자는 서비스(`content/draft_options.py`)가 실제로 받는 한도와 같다(한도 안은 받고 하나 넘으면 거절한다).
  2) '실제 가격이나 날짜' 칸의 예는 서비스가 받는 모양이고, '참고 URL' 칸이 미리 말한 받지 않는 주소(로그인 정보가 든 주소·내부 주소·https 가 아닌 주소)는 서비스가 실제로 거절한다.
  3) '특정 독자층' 칸에는 이 초안이 겨냥한 독자가 미리 보인다 — **보이기만 한다**: 고치지 않으면 서비스에 보내지 않아(보내면 글 구성이 달라진다) 다시 만들어도 같은 독자다. 고치면 적은 글이 가고, 같은 글을 다시 치거나 비우면 보내지 않는다.
실제 블로그·후보 이름은 이 시험에 없다(예시 낱말뿐).
"""
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from chanceblog_desktop.content import draft_options as do  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.ui.core import draft_rules as rules, text  # noqa: E402
from test_ui_drafts_core import GENERIC, drive, made, new_controller, target_of  # noqa: E402,I001

T = text.T
# (줄 수 한도, 한 줄(한 칸)의 글자 한도) — 한 줄 칸은 줄 수 0. 운영자 결정표(docs/UI_INPUTS.md T04–T11)의 숫자다
LIMITS = {"message": (0, 500), "experience": (0, 1000), "opinion": (0, 500), "conclusion": (0, 300), "audience": (0, 100), "must_include": (10, 200), "price_date": (10, 100), "urls": (10, 300)}
SINGLE = ("message", "experience", "opinion", "conclusion", "audience")
LISTS = ("must_include", "price_date", "urls")


def rows_of(controller):
    """선택 입력 칸들 — 참고 URL 은 늘 보이는 레퍼런스 카드(`reference`)로 옮겨졌다(단일 스텝 글쓰기)."""
    vm = controller.options_vm()
    rows = {row["name"]: row for row in vm["fields"]}
    field = (vm.get("reference") or {}).get("field")
    if field is not None:
        rows[field["name"]] = field
    return rows


def refused(options):
    """서비스에 그대로 건넸을 때 거절하는가(`DRAFT_OPTION_INVALID`)."""
    try:
        rules.build_options(options)
    except AppError as error:
        return error.code == "DRAFT_OPTION_INVALID"
    return False


def lines_of(name, count, width):
    """서로 다른 줄 `count` 개, 각각 정확히 `width` 자(같은 줄은 서비스가 하나로 합친다)."""
    if name == "urls":
        head = "https://example.com/p"
        return [f"{head}{number:02d}" + "a" * (width - len(head) - 2) for number in range(count)]
    return [f"{number:02d}" + "가" * (width - 2) for number in range(count)]


# ---- 1) 한도 ----------------------------------------------------------------------------------------------------------------------------------
class LimitTest(unittest.TestCase):
    def test_the_limits_are_the_ones_decided_for_the_eight_fields_and_the_services_own_numbers(self):
        self.assertEqual(rules.option_limits(), LIMITS)
        self.assertEqual([name for name, _single in rules.OPTION_FIELDS], list(LIMITS), "칸의 순서도 같다")
        self.assertEqual({name for name, single in rules.OPTION_FIELDS if single}, set(SINGLE), "한 줄 칸과 줄마다 적는 칸이 갈린다")
        for name, high in (("message", do.MAX_MESSAGE), ("experience", do.MAX_EXPERIENCE), ("opinion", do.MAX_OPINION), ("conclusion", do.MAX_CONCLUSION), ("audience", do.MAX_AUDIENCE)):
            self.assertEqual(rules.option_limits()[name], (0, high), name)
        self.assertEqual(rules.option_limits()["must_include"], (do.MAX_MUST_INCLUDE, do.MAX_SENTENCE))
        self.assertEqual(rules.option_limits()["price_date"], (do.MAX_PRICE_DATE, do.MAX_PRICE_DATE_ITEM))
        self.assertEqual(rules.option_limits()["urls"], (do.MAX_URLS, do.MAX_URL))

    def test_the_service_takes_exactly_the_limit_and_refuses_one_more_so_the_hint_never_lies(self):
        for name in SINGLE:
            high = LIMITS[name][1]
            with self.subTest(name=name):
                self.assertEqual(getattr(rules.build_options({name: "가" * high}), name), "가" * high)
                self.assertTrue(refused({name: "가" * (high + 1)}))
        for name in LISTS:
            count, width = LIMITS[name]
            with self.subTest(name=name):
                self.assertEqual(len(getattr(rules.build_options({name: "\n".join(lines_of(name, count, width))}), name)), count, "줄 수 한도 — 서로 다른 줄 그만큼은 받는다")
                self.assertTrue(refused({name: "\n".join(lines_of(name, count + 1, width))}), "줄 하나가 더 있으면 거절한다")
                one_longer = lines_of(name, 1, width + 1)
                self.assertTrue(refused({name: "\n".join(one_longer)}), "한 줄의 글자가 하나 더 길면 거절한다")


class HintTest(unittest.TestCase):
    def test_every_field_row_carries_its_limit_and_the_hint_says_it_in_the_users_words_with_no_blank_left(self):
        controller = made(GENERIC)
        rows = rows_of(controller)
        self.assertEqual(list(rows), list(LIMITS))
        for name, (count, width) in LIMITS.items():
            row = rows[name]
            with self.subTest(name=name):
                self.assertEqual((row["lines"], row["limit"]), (count, width))
                self.assertNotRegex(row["hint"], r"[{}]", "채울 자리가 남지 않았다")
                self.assertIn(f"{width:,}자까지", row["hint"], "글자 수 한도가 안내에 있다")
                if name in LISTS:
                    self.assertIn(f"{count}줄까지", row["hint"], "줄 수 한도가 안내에 있다")
                else:
                    self.assertNotIn("줄까지", row["hint"], "한 줄 칸은 줄 수를 말하지 않는다")

    def test_the_hint_numbers_come_from_the_text_table_with_two_blanks_and_nothing_else(self):
        for name in LIMITS:
            raw = T["drf_hint_" + name]
            blanks = {part.split("}")[0] for part in raw.split("{")[1:]}
            with self.subTest(name=name):
                self.assertEqual(blanks, {"limit", "count"} if name in LISTS else {"limit"})
        self.assertEqual({part.split("}")[0] for part in T["drf_hint_audience_given"].split("{")[1:]}, {"limit"})

    def test_the_price_example_is_a_line_the_service_takes_and_it_fits_the_lines_limit(self):
        hint = T["drf_hint_price_date"]
        self.assertIn("예) ", hint)
        example = hint.split("예) ", 1)[1].split(". ", 1)[0]
        self.assertTrue(example.strip())
        self.assertLessEqual(len(example), LIMITS["price_date"][1])
        self.assertEqual(rules.build_options({"price_date": example}).price_date, (example,))

    def test_the_addresses_the_url_hint_says_it_does_not_take_are_refused_by_the_service(self):
        hint = T["drf_hint_urls"]
        self.assertIn("https 로 시작하는 공개 주소", hint)
        self.assertIn("로그인 정보가 든 주소나 내부 주소는 받지 않아요", hint)
        self.assertEqual(rules.build_options({"urls": "https://example.com/a"}).urls, ("https://example.com/a",), "공개 https 주소는 받는다")
        for wrong in ("http://example.com/a", "https://user:secret@example.com/a", "https://intranet.local/a", "https://10.0.0.1/a", "https://localhost/a", "https://printer/a"):
            with self.subTest(wrong=wrong):
                self.assertTrue(refused({"urls": wrong}))


# ---- 2) 특정 독자층(T08) — 미리 보이기만 한다 --------------------------------------------------------------------------------------------
class AudiencePrefillTest(unittest.TestCase):
    def test_a_made_draft_shows_the_audience_it_aimed_at_and_sends_nothing_for_it(self):
        controller = made(GENERIC)
        aimed = controller.draft_body().audience
        self.assertTrue(aimed)
        row = rows_of(controller)["audience"]
        self.assertEqual(row["value"], aimed)
        self.assertEqual(row["hint"], T["drf_hint_audience_given"].format(limit="100"))
        self.assertIn("미리 넣었어요", row["hint"])
        self.assertEqual(rules.options_dict(controller.fields), {}, "보이기만 한다 — 서비스로 가는 값은 없다")
        self.assertFalse(controller.options_pending())
        self.assertFalse(controller.has_unsaved(), "고치지 않았으니 떠날 때 묻지 않는다")
        for name in LIMITS:
            if name != "audience":
                self.assertEqual(rows_of(controller)[name]["value"], "", name + " 은 미리 넣은 글이 없다")

    def test_remaking_without_touching_the_box_sends_no_audience_so_the_draft_keeps_the_same_reader(self):
        controller = made(GENERIC)
        before = controller.draft_body().audience
        controller.regen_asked = True
        drive(controller, controller.start_regenerate)
        self.assertNotIn("audience", controller.provider.calls[-1].options, "미리 넣은 글을 보내면 글 구성이 달라진다 — 보내지 않는다")
        self.assertEqual(controller.draft_body().audience, before)
        self.assertEqual(dict(controller.result.options), {})

    def test_typing_the_same_words_again_or_with_other_spacing_is_not_writing_them(self):
        controller = made(GENERIC)
        aimed = controller.draft_body().audience
        for typed in (aimed, f"  {aimed}  ", aimed.replace(" ", "   ")):
            with self.subTest(typed=typed):
                self.assertTrue(controller.set_option("audience", typed))
                self.assertNotIn("audience", controller.fields)
                self.assertFalse(controller.options_pending())
        self.assertEqual(rows_of(controller)["audience"]["value"], aimed)

    def test_a_changed_audience_is_sent_then_shown_as_written_with_the_plain_hint(self):
        controller = made(GENERIC)
        old = controller.draft_body().audience
        self.assertTrue(controller.set_option("audience", "예시 독자 한 명"))
        self.assertEqual(controller.fields["audience"], "예시 독자 한 명")
        self.assertTrue(controller.options_pending())
        row = rows_of(controller)["audience"]
        self.assertEqual((row["value"], row["hint"]), ("예시 독자 한 명", T["drf_hint_audience"].format(limit="100")))
        controller.regen_asked = True
        drive(controller, controller.start_regenerate)
        self.assertEqual(controller.provider.calls[-1].options["audience"], "예시 독자 한 명")
        self.assertEqual(controller.draft_body().audience, "예시 독자 한 명", "적은 독자가 서비스의 첫 번째 규칙이다")
        self.assertEqual((controller.options_pending(), rows_of(controller)["audience"]["value"]), (False, "예시 독자 한 명"))
        self.assertTrue(controller.set_option("audience", old), "적은 독자로 만든 글 위에서는 옛 글도 적은 글이다")
        self.assertEqual(controller.fields["audience"], old)
        self.assertTrue(controller.options_pending())

    def test_clearing_the_box_leaves_it_empty_and_sends_nothing(self):
        controller = made(GENERIC)
        self.assertTrue(controller.set_option("audience", ""))
        row = rows_of(controller)["audience"]
        self.assertEqual((row["value"], row["hint"]), ("", T["drf_hint_audience"].format(limit="100")), "비운 칸은 비워 둔다 — 미리 넣은 글이 되살아나지 않는다")
        self.assertEqual(rules.options_dict(controller.fields), {})
        self.assertFalse(controller.options_pending())

    def test_without_a_draft_there_is_nothing_to_show_and_a_long_reader_is_cut_to_the_limit(self):
        controller = new_controller()
        controller.open_target(target_of(GENERIC))
        self.assertEqual(controller.audience_prefill(), "")
        row = {item["name"]: item for item in controller._fields()}["audience"]
        self.assertEqual((row["value"], row["hint"]), ("", T["drf_hint_audience"].format(limit="100")), "초안이 없으면 미리 넣을 독자도 없다")
        made_controller = made(GENERIC)
        with mock.patch.object(made_controller, "draft_body", return_value=types.SimpleNamespace(audience="가 나 " * 80)):
            shown = made_controller.audience_prefill()
        self.assertEqual(len(shown), 100)
        self.assertNotIn("  ", shown, "공백은 하나로 줄인다")
        with mock.patch.object(made_controller, "draft_body", return_value=types.SimpleNamespace(audience=None)):
            self.assertEqual(made_controller.audience_prefill(), "")


if __name__ == "__main__":
    unittest.main()
