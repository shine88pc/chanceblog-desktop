"""입력 칸 정리 1차(INPUTS-1)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 새로 생긴 칩·접기·직접 쓰기 칸이 실제 사용 경로(칩을 누르고 단추를 누르고 글을 친다)로 일하는지 확인한다.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 순수 부분은 `test_ui_inputs_*`). 사용자의 클립보드·보관소·데이터 폴더·설정 파일은 건드리지 않는다(가짜 공급자·임시 폴더).

지키는 것:
  1) Seed 서랍: 대분류·중분류는 이미 등록한 분류의 칩이고 입력 칸은 '새로 적기' 를 눌러야 보인다. 대분류 칩을 누르면 중분류 칩이 그 대분류의 것으로 바뀐다 — 서랍을 다시 그리지 않고 그 칸의 칩 한 줄만 바뀐다(다른 칸의 입력·포커스는 그대로).
  2) 우선·제외 키워드는 제안 칩이고 '직접 추가' 를 눌러야 입력 칸이 보인다. 짝 칸에서 고른 낱말·한도를 넘는 칩은 꺼진다.
  3) 제안 이유는 접혀 있다 — 단추를 눌러야 보이고, 글이나 오류가 있으면 열려 있다.
  4) 칩을 누르는 사용 경로로 새 Seed 를 등록하면 키로 친 칸은 출발 낱말 하나뿐이다.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from chanceblog_desktop.ui.core import blog_options as bo, seeds, text  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QLineEdit
    from chanceblog_desktop.ui.qt import components as UI
    from test_ui_qt_seeds import Base as SeedBase  # noqa: E402,I001
else:
    SeedBase = unittest.TestCase

T = text.T


def visible_to(widget, parent):
    """부품이 (창이 보이는지와 상관없이) 부모 안에서 숨겨져 있지 않은가."""
    return widget.isVisibleTo(parent)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class SeedDrawerTest(SeedBase):
    def open_new(self, **kwargs):
        window = self.make(**kwargs)
        window.seed_open_new()
        self.settle(8)
        return window

    def fold_button(self, window):
        drawer = window.drawer
        return next(button for button in drawer.findChildren(UI.Button) if button.property("focus_key") == "seeds:fold")

    def test_the_major_and_minor_are_chips_of_the_registered_words_and_the_typing_box_is_hidden_until_new_is_pressed(self):
        window = self.open_new()
        fields = self.dui(window).fields
        for name in ("major", "minor"):
            view = fields[name]
            self.assertIsNotNone(view.custom_chip, name)
            self.assertEqual(view.custom_chip.text(), "새로 적기")
            self.assertFalse(visible_to(view.edit, view), name)
            self.assertTrue(view.chips, name)
        self.assertEqual(set(fields["major"].chips), {"예시 대분류 하나", "예시 대분류 둘", "예시 대분류 셋"})
        fields["major"].custom_chip.click()
        self.settle(4)
        self.assertTrue(visible_to(self.dui(window).fields["major"].edit, fields["major"]))
        self.assertIs(window.focusWidget(), self.dui(window).fields["major"].edit, "눌렀을 때 바로 칠 수 있게 포커스가 간다")

    def test_pressing_a_major_chip_sets_it_and_replaces_only_the_minor_chip_row_without_redrawing_the_drawer(self):
        window = self.open_new()
        ui = self.dui(window)
        major, minor = ui.fields["major"], ui.fields["minor"]
        old_minor_chips = set(minor.chips)
        row_before = minor._chip_row
        self.focus(ui.fields["keyword"].edit)
        major.chips["예시 대분류 둘"].click()
        self.settle(6)
        self.assertIs(self.dui(window), ui, "서랍을 다시 그리지 않는다")
        self.assertIs(ui.fields["major"], major)
        self.assertEqual(window.state.seeds.new_values["major"], "예시 대분류 둘")
        self.assertTrue(major.chips["예시 대분류 둘"].isChecked())
        self.assertEqual(set(minor.chips), {"예시 중분류 하나"}, "중분류 칩은 고른 대분류의 것으로 바뀐다")
        self.assertNotEqual(old_minor_chips, set(minor.chips))
        self.assertIsNot(minor._chip_row, row_before)
        self.assertIs(window.focusWidget(), ui.fields["keyword"].edit, "칩 한 줄을 바꿔도 다른 칸의 포커스는 그대로다")
        minor.chips["예시 중분류 하나"].click()
        self.settle(4)
        self.assertEqual(window.state.seeds.new_values["minor"], "예시 중분류 하나")
        major.chips["예시 대분류 둘"].click()
        self.settle(4)
        self.assertEqual(window.state.seeds.new_values["major"], "", "이미 고른 칩을 다시 누르면 비운다")
        self.assertGreater(len(minor.chips), 1, "고른 대분류가 없으면 등록된 중분류 전부")

    def test_the_rebuilt_chip_row_is_one_tab_stop_and_every_chip_has_a_name_and_the_old_chips_are_gone(self):
        window = self.open_new()
        ui = self.dui(window)
        minor = ui.fields["minor"]
        old_chips = list(minor.chips.values())
        ui.fields["major"].chips["예시 대분류 둘"].click()
        self.settle(6)
        group = minor.chip_group
        self.assertEqual({chip for chip in group.chips}, set(minor.chips.values()) | {minor.custom_chip})
        stops = [chip for chip in group.chips if chip.focusPolicy() == Qt.StrongFocus]
        self.assertEqual(len(stops), 1, "묶음 하나가 Tab 정거장 하나다")
        for chip in group.chips:
            self.assertTrue(chip.accessibleName().strip(), chip.text())
        self.assertEqual(minor.custom_chip.accessibleName(), T["sf_custom_new_a11y"].format(label="중분류"))
        self.assertEqual(len(minor.findChildren(UI.FilterChip)), len(minor.chips) + 1, "예전 칩은 칸에서 떼어졌다(새 칩과 직접 쓰기 칩만 남는다)")
        self.assertTrue(old_chips and all(chip not in minor.chips.values() for chip in old_chips))
        self.assertIs(minor.controls[1], list(minor.chips.values())[0])

    def test_with_no_registered_seed_the_typing_box_is_open_and_the_chip_row_is_just_the_new_chip(self):
        window = self.open_new(provider=seeds.FakeSeedsProvider("empty"))
        for name in ("major", "minor"):
            view = self.dui(window).fields[name]
            self.assertTrue(visible_to(view.edit, view), name)
            self.assertEqual((list(view.chips), view.custom_chip.isChecked()), ([], True))
        self.type_into(window, "major", "새 분류")
        self.assertEqual(window.state.seeds.new_values["major"], "새 분류")

    def test_keyword_chips_toggle_the_word_and_the_other_field_turns_that_chip_off(self):
        window = self.open_new()
        ui = self.dui(window)
        word = bo.KEYWORD_WORDS[1]
        self.assertFalse(visible_to(ui.fields["excluded_keywords"].edit, ui.fields["excluded_keywords"]))
        ui.fields["excluded_keywords"].chips[word].click()
        self.settle(4)
        self.assertEqual(window.state.seeds.new_values["excluded_keywords"], word)
        self.assertIs(self.dui(window), ui)
        mirrored = ui.fields["priority_keywords"].chips[word]
        self.assertFalse(mirrored.isEnabled(), "짝 칸에서 고른 낱말은 꺼진다")
        self.assertTrue(ui.fields["excluded_keywords"].chips[word].isChecked())
        ui.fields["priority_keywords"].chips[bo.KEYWORD_WORDS[0]].click()
        self.settle(4)
        self.assertEqual(window.state.seeds.new_values["priority_keywords"], bo.KEYWORD_WORDS[0])
        ui.fields["excluded_keywords"].custom_chip.click()
        self.settle(4)
        self.assertTrue(visible_to(ui.fields["excluded_keywords"].edit, ui.fields["excluded_keywords"]))
        self.assertEqual(ui.fields["excluded_keywords"].edit.text(), word, "직접 추가 입력 칸에 지금 고른 낱말이 쉼표 글로 보인다")

    def test_a_refused_chip_is_put_back_to_what_the_view_model_says(self):
        window = self.open_new()
        ui = self.dui(window)
        for word in bo.KEYWORD_WORDS[:10]:
            ui.fields["priority_keywords"].chips[word].click()
            self.settle(1)
        extra = bo.KEYWORD_WORDS[10]
        chip = ui.fields["priority_keywords"].chips[extra]
        self.assertFalse(chip.isEnabled(), "한도가 차면 남은 칩은 꺼진다")
        chip.setEnabled(True)                                                                    # Qt 가 먼저 눌려 바꿔 놓는 경우를 흉내 낸다(꺼진 칩은 눌리지 않지만 모델이 거절한 뒤의 되돌림을 본다)
        chip.click()
        self.settle(3)
        self.assertEqual(len(window.state.seeds.new_values["priority_keywords"].split(", ")), 10)
        chip = self.dui(window).fields["priority_keywords"].chips[extra]
        self.assertEqual((chip.isChecked(), chip.isEnabled()), (False, False), "모델이 거절하면 표시도 꺼짐도 되돌아온다")

    def test_the_reason_is_folded_and_the_button_opens_it_and_text_or_an_error_keeps_it_open_after_a_redraw(self):
        window = self.open_new()
        view = self.dui(window).fields["reason"]
        self.assertFalse(visible_to(view, window.drawer), "접혀 있다")
        button = self.fold_button(window)
        self.assertEqual(button.text(), "더 적기(선택)")
        button.click()
        self.settle(3)
        self.assertTrue(visible_to(view, window.drawer))
        self.assertEqual(button.text(), "더 적기 닫기")
        self.assertIn(window.state.seeds.drawer, window.state.seeds.folds_open)
        self.type_into(window, "reason", "이유 한 줄")
        window.seed_edit("scope", "common")                                                      # 칸 구성이 바뀌어 서랍을 다시 그린다
        self.settle(8)
        self.assertTrue(visible_to(self.dui(window).fields["reason"], window.drawer), "펼쳤으니 다시 그려도 열려 있다")
        self.fold_button(window).click()                                                         # 접으면 펼침 기억이 지워진다
        self.settle(3)
        self.assertNotIn(window.state.seeds.drawer, window.state.seeds.folds_open)
        window.seed_edit("scope", "naver_a")
        self.settle(8)
        self.assertTrue(visible_to(self.dui(window).fields["reason"], window.drawer), "접어 두었어도 글이 들어 있으면 다시 그릴 때 열려 있다(쓰던 글을 숨기지 않는다)")
        window.seed_edit("reason", "가" * 300)
        self.settle(4)
        self.fold_button(window).click()
        self.settle(3)
        self.fold_button(window).click()
        window.seed_edit("scope", "common")
        self.settle(8)
        self.assertTrue(visible_to(self.dui(window).fields["reason"], window.drawer), "오류가 있으면 열려 있다")
        self.assertTrue(self.dui(window).fields["reason"].error.plain_text(), "오류 글이 보인다")

    def test_registering_a_seed_with_the_chips_needs_only_one_typed_box(self):
        provider = seeds.FakeSeedsProvider()
        window = self.open_new(provider=provider)
        ui = self.dui(window)
        typed = []
        edits = [view.edit for view in ui.fields.values() if view.edit is not None and visible_to(view.edit, view)]
        self.assertEqual([view.name for view in ui.fields.values() if view.edit is not None and visible_to(view.edit, view)], ["keyword"], "처음에 보이는 입력 칸은 출발 낱말 하나뿐이다")
        self.assertTrue(all(isinstance(edit, QLineEdit) for edit in edits))
        self.type_into(window, "keyword", "예시 새 낱말")
        typed.append("keyword")
        ui.fields["major"].chips["예시 대분류 둘"].click()
        self.settle(4)
        ui.fields["minor"].chips["예시 중분류 하나"].click()
        self.settle(4)
        ui.fields["target_type"].chips["product"].click()
        self.settle(4)
        ui.fields["scope"].chips["naver_a"].click()
        self.settle(8)
        self.bar_button(window, "create").click()
        self.wait_write(window)
        made = next(seed for seed in provider.seeds if seed.seed_id == "M001")
        self.assertEqual((made.keyword, made.major, made.minor, made.scope, made.state), ("예시 새 낱말", "예시 대분류 둘", "예시 중분류 하나", "naver_a", "proposed"))
        self.assertEqual(typed, ["keyword"], "키로 친 칸은 하나")

    def test_tab_reaches_the_new_chip_and_the_fold_button_and_each_has_a_name(self):
        window = self.open_new()
        self.focus(self.dui(window).fields["keyword"].edit)
        seen = []
        for _ in range(60):
            QApplication.focusWidget().focusNextChild()
            self.settle(1)
            current = QApplication.focusWidget()
            self.assertIsNotNone(current)
            seen.append(current)
        names = {widget.accessibleName() for widget in seen}
        self.assertIn("더 적기(선택) 칸 펼치거나 접기", names)
        for name in ("major", "minor"):
            self.assertTrue(self.dui(window).fields[name].custom_chip.accessibleName().endswith("새로 적기 — 목록에 없는 이름을 적는 칸을 열어요"), "직접 쓰기 칩은 묶음 안에서 화살표로 닿는다")
        for widget in seen:
            self.assertTrue(widget.accessibleName().strip(), type(widget).__name__)


if __name__ == "__main__":
    unittest.main()
