"""입력 칸 정리 1차(INPUTS-1)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 새로 생긴 칩·접기·직접 쓰기 칸이 실제 사용 경로(칩을 누르고 단추를 누르고 글을 친다)로 일하는지 확인한다.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 순수 부분은 `test_ui_inputs_*`). 사용자의 클립보드·보관소·데이터 폴더·설정 파일은 건드리지 않는다(가짜 공급자·임시 폴더).

지키는 것:
  1) Seed 서랍: 대분류·중분류는 이미 등록한 분류의 칩이고 입력 칸은 '새로 적기' 를 눌러야 보인다. 대분류 칩을 누르면 중분류 칩이 그 대분류의 것으로 바뀐다 — 서랍을 다시 그리지 않고 그 칸의 칩 한 줄만 바뀐다(다른 칸의 입력·포커스는 그대로).
  2) 우선·제외 키워드는 제안 칩이고 '직접 추가' 를 눌러야 입력 칸이 보인다. 짝 칸에서 고른 낱말·한도를 넘는 칩은 꺼진다.
  3) 제안 이유는 접혀 있다 — 단추를 눌러야 보이고, 글이나 오류가 있으면 열려 있다.
  4) 칩을 누르는 사용 경로로 새 Seed 를 등록하면 키로 친 칸은 출발 낱말 하나뿐이다.
  5) 설정: '아직 앱이 쓰지 않는 연결(준비 중)' 은 접힌 아코디언(용도 묶음 넷 아래·정보 위)이고, 쓰임 없는 용도의 '키 등록' 단추와 키 줄은 그 안에만 있다(카드는 제자리에서 이름·상태·읽기 전용 줄만 보인다). 펴고 접은 것은 다시 그려도 기억된다.
  6) 설정: 비밀이 아닌 칸(클라이언트 ID·고객 ID)은 글자로 보이고 칸마다 모양 줄이 있으며 비밀 칸은 점이다 — 닫거나 취소하면 두 종류 모두 비워진다. Blogger 별칭 바꾸기는 영문·한글 칩이고 다른 항목이 쓰는 이름은 꺼진다(Blogger 키 입력이 열린 빌드).
  7) 사진: '목록 고치기'(새 종류·새 장소 분위기 입력 칸)는 화면에 없다 — 스위치(`SHOW_LIST_EDITING`)를 켜면 그대로 되살아난다.
  8) 초안: '특정 독자층' 칸에는 이 초안이 겨냥한 독자가 미리 보이고(고치지 않으면 보내지 않는다) 칸마다 한도가 안내에 있다.
  9) 설정 시험(5·6)은 스위치가 모두 꺼진 세계(기본)와 켜기 묶음 여섯이 켜진 세계에서 차례로 돈다 — 두 세계의 설정 화면이 같은 칸을 가진다.
"""
import contextlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import capability_support  # noqa: E402
import key_leak_support as leak  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.ui import keys_adapter  # noqa: E402
from chanceblog_desktop.ui.core import blog_options as bo, blogs, keys, seeds, services, text  # noqa: E402
from test_ui_inputs_drafts import LIMITS  # noqa: E402,I001
from test_ui_keys_adapter import box_of  # noqa: E402,I001
from test_ui_keys_core import FAKE_SECRETS, REAL_SHAPED_IDS  # noqa: E402,I001
from test_ui_nav_core import OPEN_WORLD, world  # noqa: E402,I001
from test_ui_qt_keys import KEY, NEEDLES  # noqa: E402,I001

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLineEdit, QWidget
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import photo_screen
    from test_ui_qt_blogs import Base as BlogsBase  # noqa: E402,I001
    from test_ui_qt_drafts import Base as DraftBase  # noqa: E402,I001
    from test_ui_qt_keys import Base as KeysBase  # noqa: E402,I001
    from test_ui_qt_photo import PhotoBase, fake_path  # noqa: E402,I001
    from test_ui_qt_seeds import Base as SeedBase  # noqa: E402,I001
else:
    SeedBase = KeysBase = DraftBase = PhotoBase = BlogsBase = unittest.TestCase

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
        return next(button for button in drawer.findChildren(QAbstractButton) if button.property("focus_key") == "seeds:fold")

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
        self.assertEqual(len(minor.findChildren(QAbstractButton)), len(minor.chips) + 1, "예전 칩은 칸에서 떼어졌다(새 칩과 직접 쓰기 칩만 남는다)")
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

    def test_a_chip_keeps_the_typed_new_name_and_the_new_chip_brings_it_back_in_the_box(self):
        """S 검증 F3 — 직접 쓴 글이 칩으로 바뀌어 들어가도 '새로 적기' 를 다시 누르면 입력 칸에 돌아온다(기억은 화면 상태에만 있다). 사용자가 누르는 길 그대로다."""
        window = self.open_new()
        major = self.dui(window).fields["major"]
        major.custom_chip.click()
        self.settle(4)
        self.type_into(window, "major", "내가 쓴 새 대분류")
        self.assertEqual(window.state.seeds.new_values["major"], "내가 쓴 새 대분류")
        major.chips["예시 대분류 둘"].click()
        self.settle(4)
        self.assertEqual((window.state.seeds.new_values["major"], major.edit.text()), ("예시 대분류 둘", "예시 대분류 둘"), "칩이 글을 대신한다")
        self.assertFalse(visible_to(major.edit, major), "칩을 고르면 입력 칸은 다시 닫힌다")
        major.custom_chip.click()
        self.settle(4)
        self.assertEqual((window.state.seeds.new_values["major"], major.edit.text()), ("내가 쓴 새 대분류", "내가 쓴 새 대분류"), "새로 적기를 다시 열면 쓴 글이 돌아온다")
        self.assertTrue(visible_to(major.edit, major))
        self.assertIs(window.focusWidget(), major.edit, "돌아온 글을 바로 고칠 수 있게 포커스가 간다")

    def test_the_fold_buttons_accessible_name_follows_open_and_closed(self):
        """S 검증 F2 — 접힘 단추의 접근 이름이 상태를 따라간다(닫혀 있으면 기존 이름 그대로, 열려 있으면 '접기' 이름). 다시 그려도 지금 상태의 이름으로 만들어진다."""
        window = self.open_new()
        button = self.fold_button(window)
        closed, opened = T["sf_fold_a11y"], T["sf_fold_a11y_open"]
        self.assertNotEqual(closed, opened)
        self.assertEqual((button.text(), button.accessibleName()), (T["sf_fold_show"], closed), "닫힌 이름은 그대로다")
        button.click()
        self.settle(3)
        self.assertEqual((button.text(), button.accessibleName()), (T["sf_fold_hide"], opened), "펼치면 이름이 바뀐다")
        window.seed_edit("scope", "common")                                                      # 칸 구성이 바뀌어 서랍을 다시 그린다 — 열려 있는 채로 만들어진다
        self.settle(8)
        again = self.fold_button(window)
        self.assertEqual((again.text(), again.accessibleName()), (T["sf_fold_hide"], opened), "다시 그려도 열려 있는 이름이다")
        again.click()
        self.settle(3)
        self.assertEqual((again.text(), again.accessibleName()), (T["sf_fold_show"], closed), "다시 접으면 닫힌 이름으로 돌아온다")

    def test_registering_a_seed_with_the_chips_needs_only_one_typed_box(self):
        provider = seeds.FakeSeedsProvider()
        window = self.open_new(provider=provider)
        ui = self.dui(window)
        typed = []
        edits = [view.edit for view in ui.fields.values() if view.edit is not None and visible_to(view.edit, window.drawer)]
        self.assertEqual([view.name for view in ui.fields.values() if view.edit is not None and visible_to(view.edit, window.drawer)], ["keyword"], "처음에 보이는 입력 칸은 출발 낱말 하나뿐이다(접힌 칸은 서랍 안에서 숨겨져 있다)")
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


# ---- 설정: 아직 앱이 쓰지 않는 연결(준비 중) 구역 -----------------------------------------------------------------------------------------------
UNUSED_IN_SAMPLE = ("naver_apihub", "naver_searchad", "ai_assist")           # 예시 화면에서 호출 코드가 없는 용도 — 예시의 이미지 공급자는 호출 코드가 있는 것으로 보여 제자리에 남는다(실제 서비스 표에서는 네 용도 모두 없다 — test_ui_inputs_settings)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class BlogFoldNameQtTest(BlogsBase):
    def fold_button(self, window):
        return next(item for item in window.screen_widget.findChildren(QAbstractButton) if item.property("focus_key") == "blogs:fold:topic")

    def test_the_fold_buttons_accessible_name_follows_open_and_closed(self):
        """S 검증 F2 — 블로그 관리 '고급' 구역의 접힘 단추도 접근 이름이 상태를 따라간다(닫힌 이름은 그대로, 열린 이름은 '접기'). 다른 블로그로 갔다 와서 다시 그려도 지금 상태의 이름이다."""
        window = self.make()
        button = self.fold_button(window)
        title = T["blogs_sec_topic"]
        closed, opened = T["bf_fold_a11y"].format(title=title), T["bf_fold_a11y_open"].format(title=title)
        self.assertNotEqual(closed, opened)
        self.assertIn(title, opened)
        self.assertEqual((button.text(), button.accessibleName()), (T["bf_fold_show"], closed), "닫힌 이름은 그대로다")
        button.click()
        self.settle(3)
        self.assertEqual((button.text(), button.accessibleName()), (T["bf_fold_hide"], opened), "펼치면 이름이 바뀐다")
        window.blog_select("naver_b")                                                            # 다른 블로그로 갔다 오면 구역을 새로 만든다 — 이 블로그의 펼침은 기억되어 있다
        self.settle(4)
        self.assertEqual((self.fold_button(window).text(), self.fold_button(window).accessibleName()), (T["bf_fold_show"], closed), "다른 블로그의 구역은 닫혀 있다")
        window.blog_select("naver_a")
        self.settle(4)
        again = self.fold_button(window)
        self.assertEqual((again.text(), again.accessibleName()), (T["bf_fold_hide"], opened), "다시 그려도 열려 있는 이름이다")
        again.click()
        self.settle(3)
        self.assertEqual((again.text(), again.accessibleName()), (T["bf_fold_show"], closed), "다시 접으면 닫힌 이름으로 돌아온다")


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class BlogTypedTextQtTest(BlogsBase):
    def test_a_choice_chip_keeps_the_typed_own_words_and_the_own_words_chip_brings_them_back_in_the_box(self):
        """S 검증 F3 — 블로그 관리의 보기 칸(문체)도 같다: 직접 입력에 쓴 글이 보기 칩으로 바뀌어도 '직접 입력' 을 다시 누르면 돌아온다. 사용자가 누르는 길 그대로다."""
        window = self.make(blogs.FakeBlogsProvider("empty"))                                       # 연결한 블로그가 없는 예시 — 새 네이버 폼이 빈 슬롯에 열린다
        self.add_blog(window)
        view = self.ui(window).fields["tone"]
        choice = next(iter(view.chips))
        values = lambda: window.state.blogs.values(window.state.blogs.selected)["tone"]            # noqa: E731
        view.custom_chip.click()
        self.settle(4)
        self.type_into(window, "tone", "내가 쓴 문체")
        self.assertEqual(values(), "내가 쓴 문체")
        view.chips[choice].click()
        self.settle(4)
        self.assertEqual((values(), view.edit.text()), (choice, choice), "보기 칩이 글을 대신한다")
        self.assertFalse(view.edit.isVisibleTo(window), "보기를 고르면 입력 칸은 다시 닫힌다")
        view.custom_chip.click()
        self.settle(4)
        self.assertEqual((values(), view.edit.text()), ("내가 쓴 문체", "내가 쓴 문체"), "직접 입력을 다시 열면 쓴 글이 돌아온다")
        self.assertTrue(view.edit.isVisibleTo(window))
        self.assertIs(QApplication.focusWidget(), view.edit, "돌아온 글을 바로 고칠 수 있게 포커스가 간다")

    def test_the_own_words_already_saved_come_back_too_after_a_choice_chip_replaced_them(self):
        """고침 라운드 2(Q 검증 G2 — QQ11) — 가장 흔한 실제 경우: 저장돼 있던 직접 쓴 글(이번에는 '직접 입력' 을 누른 적이 없다)도 보기 칩이 대신한 뒤 '직접 입력' 을 다시 누르면 입력 칸에 돌아온다. 사용자가 누르는 길 그대로다."""
        window = self.make()                                                                         # 예시 네이버 A — 문체 '친절한 설명체' 는 보기에 없는, 저장돼 있는 직접 쓴 글이다
        state = window.state.blogs
        self.assertEqual(state.selected, "naver_a")
        view = self.ui(window).fields["tone"]
        saved = state.values("naver_a")["tone"]
        choice = next(iter(view.chips))
        self.assertTrue(saved and saved not in view.chips, "시험 조건: 저장된 글은 보기에 없는 직접 쓴 글이다")
        self.assertEqual(state.custom_open, set(), "시험 조건: 이번에는 '직접 입력' 을 누른 적이 없다")
        self.assertTrue(view.edit.isVisibleTo(window), "저장된 직접 쓴 글은 입력 칸에 그대로 보인다")
        self.assertEqual(view.edit.text(), saved)
        view.chips[choice].click()
        self.settle(4)
        self.assertEqual((state.values("naver_a")["tone"], view.edit.text()), (choice, choice), "보기 칩이 글을 대신한다")
        self.assertFalse(view.edit.isVisibleTo(window), "보기를 고르면 입력 칸은 닫힌다")
        view.custom_chip.click()
        self.settle(4)
        self.assertEqual((state.values("naver_a")["tone"], view.edit.text()), (saved, saved), "직접 입력을 다시 누르면 저장돼 있던 글이 돌아온다")
        self.assertTrue(view.edit.isVisibleTo(window))
        self.assertIs(QApplication.focusWidget(), view.edit, "돌아온 글을 바로 고칠 수 있게 포커스가 간다")


def open_blogger_input(test):
    """Blogger 키 입력이 열린 빌드로 이 시험 안에서만 연다(소스 상수는 False 그대로 — 시험이 임시로만 바꾸고 끝나면 되돌린다)."""
    capability_support.blogger_input_on()
    test.addCleanup(capability_support.blogger_input_off)


class SettingsBase(KeysBase):
    def setUp(self):
        super().setUp()
        open_blogger_input(self)

    def to_settings(self, window):
        window.go("settings")
        ui_offscreen.wait_until(self.app, lambda: window.state.conn_state != "loading" and not window.state.conn_loading, 10)
        self.settle()

    def closed_window(self, provider=None):
        """설정 화면을 아무 묶음도 따로 펴지 않은 채로 연다(`make` 의 기본은 설정 화면에서 모든 묶음을 펴 준다)."""
        window = self.make(provider, page="blogs")
        self.to_settings(window)
        return window

    def accordions(self, window):
        return {accordion.key: accordion for accordion in window.screen_widget.findChildren(UI.Accordion)}

    def captions(self, root):
        return [label.plain_text() for label in root.findChildren(UI.Label)]


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class SettingsPrepQtTest(SettingsBase):
    def test_the_area_is_a_closed_accordion_after_the_four_groups_and_before_info_and_the_unused_register_buttons_live_only_in_it(self):
        window = self.closed_window()
        accordions = self.accordions(window)
        self.assertEqual(list(accordions), ["data", "image", "ai", "publish", "prep", "info"])
        screen = window.screen_widget
        tops = [accordion.toggle.mapTo(screen, accordion.toggle.rect().topLeft()).y() for accordion in accordions.values()]
        self.assertEqual(tops, sorted(tops), "위에서 아래로 네 묶음 · 준비 중 · 정보")
        prep = accordions["prep"]
        self.assertEqual((prep.is_open, prep.toggle.text().strip()), (False, T["conn_group_prep"]))
        self.assertIn(T["conn_group_closed"], prep.toggle.accessibleName())
        self.assertFalse(prep.body.isVisibleTo(window), "접힌 채로 시작한다")
        for purpose in UNUSED_IN_SAMPLE:
            button = self.register_button(window, purpose)
            self.assertTrue(prep.body.isAncestorOf(button), purpose)
            self.assertFalse(button.isVisibleTo(window), purpose + ": 접혀 있으면 단추도 안 보인다")
            for group in ("data", "image", "ai", "publish"):
                self.assertFalse(accordions[group].body.isAncestorOf(button), f"{purpose} 의 키 등록 단추가 {group} 묶음에도 있다")
        self.assertTrue(accordions["publish"].body.isAncestorOf(self.register_button(window, "blogger")), "발행 용도는 제자리다")
        self.assertTrue(accordions["image"].body.isAncestorOf(self.register_button(window, "image_provider")), "예시 화면의 이미지 공급자는 호출 코드가 있는 용도라 제자리에 남는다")

    def test_opening_it_shows_the_buttons_and_the_open_state_is_remembered_across_a_redraw(self):
        window = self.closed_window()
        prep = self.accordions(window)["prep"]
        self.click(prep.toggle)
        self.assertTrue(prep.is_open)
        self.assertIn("prep", window.state.conn_open)
        for purpose in UNUSED_IN_SAMPLE:
            self.assertTrue(self.register_button(window, purpose).isVisibleTo(window), purpose)
        window.go("home")
        self.settle(4)
        self.to_settings(window)
        again = self.accordions(window)["prep"]
        self.assertTrue(again.is_open and again.body.isVisibleTo(window), "다시 그려도 펼친 채다")
        self.click(again.toggle)
        self.assertNotIn("prep", window.state.conn_open)

    def test_the_cards_stay_in_their_groups_with_read_only_lines_and_the_key_rows_and_buttons_are_only_in_the_area(self):
        window = self.closed_window()
        accordions = self.accordions(window)
        card = next(card for group in window.state.settings_view()["groups"] for card in group["cards"] if card["key"] == "naver_apihub")
        data = accordions["data"]
        data.flip()
        self.settle()
        self.assertIn(card["name"], self.captions(data.body), "카드는 제자리에 이름을 보인다")
        shown = [label.text() for label in data.body.findChildren(UI.ElidedLabel)]
        self.assertIn(card["entries"][0]["name"], shown, "등록된 키의 이름은 카드에 읽기 전용 줄로 남는다")
        keyed = [button for button in data.body.findChildren(QAbstractButton) if str(button.property("focus_key") or "").startswith("key")]
        self.assertEqual(keyed, [], "카드 안에는 키 단추가 없다")
        prep = accordions["prep"]
        prep.flip()
        self.settle()
        rows = self.rows(window, "naver_apihub")
        self.assertTrue(rows, "키 줄과 줄 단추는 준비 중 구역에 있다")
        self.assertTrue(all(prep.body.isAncestorOf(row) for row in rows))
        self.assertTrue(all(not data.body.isAncestorOf(row) for row in rows))
        image_rows = self.rows(window, "image_provider")
        self.assertTrue(image_rows and all(accordions["image"].body.isAncestorOf(row) for row in image_rows), "호출 코드가 있는 예시 용도의 키 줄은 제자리에 남는다")

    def test_the_register_dialog_opens_from_the_area_and_a_masked_secret_stays_dots(self):
        window = self.closed_window()
        self.click(self.accordions(window)["prep"].toggle)
        form = self.open_register(window, "ai_assist")
        self.assertEqual({name: edit.echoMode() for name, edit in form.secret_edits.items()}, {"key": QLineEdit.Password})
        captions = self.captions(form)
        self.assertNotIn(T["keys_reg_open_hint"], captions, "비밀 칸만 있는 창에는 글자로 보이는 칸의 안내가 없다")
        self.assertIn(T["keys_reg_field_hint"], captions)
        self.click(form.cancel_button)
        self.assertFalse(window.dialog.is_open)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ClosedBuildQtTest(KeysBase):
    """Blogger 키 입력이 닫힌 빌드(소스 상수 그대로) — 준비 중 구역은 같고 Blogger 의 키 등록 단추는 없다."""

    def test_the_closed_build_has_the_same_area_and_no_blogger_register_button(self):
        window = self.make(page="blogs")
        window.go("settings")
        ui_offscreen.wait_until(self.app, lambda: window.state.conn_state != "loading" and not window.state.conn_loading, 10)
        self.settle()
        accordions = {accordion.key: accordion for accordion in window.screen_widget.findChildren(UI.Accordion)}
        self.assertEqual(list(accordions), ["data", "image", "ai", "publish", "prep", "info"])
        buttons = {str(button.property("focus_key")) for button in window.screen_widget.findChildren(QAbstractButton)}
        self.assertNotIn("key-register:blogger", buttons)
        for purpose in ("naver_apihub", "naver_searchad", "image_provider", "ai_assist"):
            self.assertIn(f"key-register:{purpose}", buttons)


# ---- 설정: 비밀이 아닌 칸은 글자로·모양 줄·Blogger 별칭 칩(실제 어댑터·임시 폴더·가짜 보관소) -------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ReadableFieldsQtTest(SettingsBase):
    def make_real(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ctx = ss.make_ctx(tmp.name, clock=ss.Clock())
        self.store = self.ctx.keystore
        provider = keys_adapter.ServiceKeysProvider(None, context_factory=lambda data_dir=None: self.ctx)
        return provider, self.make(provider)

    def add_entry(self, provider, purpose, name, key=KEY):
        provider.add_key(purpose, services._PROVIDER_TABLE[purpose][0][0], name, box_of(purpose, key), False, lambda *_: None, lambda: False)

    def test_the_ids_are_text_the_secrets_are_dots_and_each_box_has_its_shape_line_and_nothing_stays_after_cancel(self):
        provider, window = self.make_real()
        form = self.open_register(window, "naver_apihub")
        self.assertEqual({name: edit.echoMode() for name, edit in form.secret_edits.items()}, {"client_id": QLineEdit.Normal, "client_secret": QLineEdit.Password})
        captions = self.captions(form)
        rows = {row["name"]: row for row in form.draft.vm()["fields"]}
        self.assertEqual(set(rows), {"client_id", "client_secret"})
        for name, row in rows.items():
            self.assertTrue(row["shape"].startswith("모양: "), name)
            self.assertIn(row["shape"], captions, name + ": 칸마다 모양 줄이 화면에 있다")
        self.assertEqual((captions.count(T["keys_reg_open_hint"]), captions.count(T["keys_reg_field_hint"])), (1, 1), "글자로 보이는 칸의 안내 하나, 가린 칸의 안내 하나")
        self.type_key(form)
        self.assertEqual(form.secret_edits["client_id"].text(), KEY, "글자로 보이는 칸은 친 글이 그대로 보인다")
        self.assertEqual(leak.widget_hits(window, NEEDLES, typing_into=list(form.secret_edits.values())), [], "칸 자신의 글 말고는 어디에도 없다")
        self.click(form.cancel_button)
        self.assertEqual({name: edit.text() for name, edit in form.secret_edits.items()}, {"client_id": "", "client_secret": ""}, "취소하면 글자로 보이던 칸도 비워진다")
        self.assertEqual(leak.widget_hits(window, NEEDLES), [])

    def test_the_blogger_client_id_is_text_with_the_google_cloud_line_and_the_alias_is_two_chips(self):
        provider, window = self.make_real()
        form = self.open_register(window, "blogger")
        self.assertEqual({name: edit.echoMode() for name, edit in form.secret_edits.items()}, {"client_id": QLineEdit.Normal, "client_secret": QLineEdit.Password})
        captions = self.captions(form)
        self.assertEqual(captions.count(T["keys_note_blogger_client_id"]), 1, "한 줄 안내는 클라이언트 ID 칸에만")
        self.assertIn("apps.googleusercontent.com", T["keys_note_blogger_client_id"])
        self.assertEqual(set(form.alias_chips), {"영문", "한글"})
        self.assertFalse(form.alias_edit.isVisibleTo(form), "입력 줄 대신 칩")
        self.assertEqual(form.draft.alias, "영문", "비어 있는 첫 이름이 미리 골라져 있다")
        self.click(form.alias_chips["한글"])
        self.assertEqual((form.draft.alias, form.alias_edit.text()), ("한글", "한글"), "칩이 같은 값을 넣는다")
        self.click(form.cancel_button)
        self.assertEqual({name: edit.text() for name, edit in form.secret_edits.items()}, {"client_id": "", "client_secret": ""})

    def test_a_secret_shape_typed_into_the_text_id_field_is_refused_cleared_with_its_undo_history_and_taken_off_the_clipboard(self):
        """고침 라운드 1(S 검증 F4) — 글자로 보이는 칸에 비밀 키 모양을 붙여 넣으면 '다음' 에서 막고, 칸을 비우고(되돌리기 기록까지), 같은 글이 클립보드에 있으면 비운다. 가려진 칸은 그대로다."""
        provider, window = self.make_real()
        wiped = []
        window._clipboard_wipe = lambda texts: wiped.append(list(texts)) or True
        for purpose in ("naver_apihub", "blogger"):
            with self.subTest(purpose=purpose):
                wiped.clear()
                form = self.open_register(window, purpose)
                fake = FAKE_SECRETS[0]
                self.type_key(form, fake, name="client_id")
                self.type_key(form, KEY, name="client_secret")
                edit = form.secret_edits["client_id"]
                self.assertEqual(edit.text(), fake)
                self.assertTrue(edit.isUndoAvailable(), "시험 조건: 친 글에는 되돌리기 기록이 있다")
                self.click(form.next_button)
                self.assertEqual((form.draft.step, form.draft.problems), ("input", {"client_id": "keyish"}), "다음 단계로 가지 않는다")
                self.assertEqual(edit.text(), "")
                self.assertFalse(edit.isUndoAvailable() or edit.isRedoAvailable(), "되돌리기로 키가 되살아나지 않는다")
                error = form.errors["client_id"]
                self.assertTrue(error.isVisibleTo(form))
                self.assertEqual(error.plain_text(), T["keys_problem_keyish"].format(field="클라이언트 ID"), "고정 문장이고 입력한 글을 되풀이하지 않는다")
                self.assertEqual(wiped, [[fake]], "같은 글이 클립보드에 있으면 비운다(비우는 함수가 그 글 하나로 불렸다)")
                self.assertEqual(form.secret_edits["client_secret"].text(), KEY, "가려지는 칸은 그대로다")
                self.assertEqual(leak.widget_hits(window, leak.needles(fake)), [], "어느 부품에도 그 글이 없다")
                self.click(form.cancel_button)

    def test_a_real_shaped_id_in_the_text_field_goes_on_to_the_confirm_step_and_a_secret_shape_in_a_masked_field_is_left_alone(self):
        provider, window = self.make_real()
        wiped = []
        window._clipboard_wipe = lambda texts: wiped.append(list(texts)) or True
        for purpose, ident in (("blogger", REAL_SHAPED_IDS[0]), ("naver_apihub", REAL_SHAPED_IDS[2])):
            with self.subTest(purpose=purpose):
                wiped.clear()
                form = self.open_register(window, purpose)
                self.type_key(form, ident, name="client_id")
                self.type_key(form, FAKE_SECRETS[0], name="client_secret")
                self.click(form.next_button)
                self.assertEqual((form.draft.step, form.draft.problems), ("confirm", {}), "아이디 모양은 막지 않고 가려진 칸의 비밀 모양도 정상이다")
                self.assertEqual(wiped, [], "아무것도 비우지 않았다")
                self.assertEqual(form.secret_edits["client_id"].text(), ident)
                self.click(form.confirm_cancel)

    def test_save_refuses_a_secret_shape_left_in_the_text_field_even_when_the_next_step_check_was_skipped(self):
        provider, window = self.make_real()
        wiped = []
        window._clipboard_wipe = lambda texts: wiped.append(list(texts)) or True
        form = self.open_register(window, "naver_apihub")
        self.type_key(form, REAL_SHAPED_IDS[2], name="client_id")
        self.type_key(form, KEY, name="client_secret")
        self.click(form.next_button)
        self.assertEqual(form.draft.step, "confirm")
        fake = FAKE_SECRETS[1]
        form.secret_edits["client_id"].setText(fake)                                           # 확인 단계에서 다른 길로 글이 들어왔다고 본다
        self.assertFalse(form.save())
        self.assertEqual((form.draft.step, form.draft.submitted, form.draft.problems), ("input", False, {"client_id": "keyish"}), "저장하지 않고 입력 단계로 돌아간다")
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(form.secret_edits["client_id"].text(), "")
        self.assertEqual(wiped, [[fake]])
        self.assertEqual(self.rows(window, "naver_apihub"), [], "키가 저장되지 않았다")
        self.click(form.cancel_button)

    def test_the_rename_window_offers_the_two_names_the_taken_one_is_off_and_a_chip_renames_through_the_real_path(self):
        provider, window = self.make_real()
        self.add_entry(provider, "blogger", "영문", leak.make_key("a"))
        self.add_entry(provider, "blogger", "한글", leak.make_key("b"))
        window.reload_connections()
        self.wait_write(window)
        english = next(row for row in self.rows(window, "blogger") if row.name.text() == "영문")
        self.click(english.buttons["rename"])
        form = window.key_rename_form
        self.assertEqual(set(form.chips), {"영문", "한글"})
        self.assertFalse(form.edit.isVisibleTo(form), "입력 줄 대신 칩")
        self.assertEqual((form.chips["영문"].isEnabled(), form.chips["영문"].isChecked()), (True, True), "자기 이름은 고른 채로 켜져 있다")
        self.assertFalse(form.chips["한글"].isEnabled(), "다른 항목이 쓰는 이름은 꺼진다")
        self.assertIn(T["bg_alias_taken"], form.chips["한글"].accessibleName())
        self.click(form.cancel_button)
        korean = next(row for row in self.rows(window, "blogger") if row.name.text() == "한글")
        self.click(korean.buttons["delete"])
        self.click(self.button_with(window, "지우기"))
        self.wait_write(window)
        self.click(self.rows(window, "blogger")[0].buttons["rename"])
        form = window.key_rename_form
        self.assertTrue(form.chips["한글"].isEnabled(), "이름을 쓰던 항목이 없어지면 칩이 다시 켜진다")
        self.click(form.chips["한글"])
        self.assertEqual(form.edit.text(), "한글", "칩이 같은 값을 넣는다")
        self.click(form.ok_button)
        self.wait_write(window)
        self.assertEqual([row.name.text() for row in self.rows(window, "blogger")], ["한글"])
        self.assertEqual(leak.file_hits(self.ctx.workspace.root, leak.needles(leak.make_key("a"), leak.make_key("b"))), [], "데이터 폴더에 키가 없다")

    def test_another_service_keeps_the_plain_input_line(self):
        provider, window = self.make_real()
        self.add_entry(provider, "ai_assist", "기본")
        window.reload_connections()
        self.wait_write(window)
        self.click(self.rows(window, "ai_assist")[0].buttons["rename"])
        form = window.key_rename_form
        self.assertEqual((form.chips, form.edit.isVisibleTo(form)), ({}, True))
        self.click(form.cancel_button)


# ---- 사진: 목록 고치기는 화면에 없다 ------------------------------------------------------------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class PhotoListsHiddenQtTest(PhotoBase):
    def test_the_list_editing_part_is_not_on_the_sheet_and_no_new_name_box_exists(self):
        self.assertIs(photo_screen.SHOW_LIST_EDITING, False)
        window, form = self.sheet()
        self.add_photos(form, fake_path(1), fake_path(2))
        self.assertEqual((form.lists_toggle, form.lists_body, form.lists_parts), (None, None, {}))
        found = {str(widget.property("focus_key") or "") for widget in form.findChildren(QWidget)}
        self.assertEqual([key for key in found if key.startswith(("pho:lists", "pho:list-"))], [], "목록 고치기의 단추·입력 칸이 없다")
        self.assertNotIn(T["pho_lists_open"], self.shown_texts(form))
        names = {edit.accessibleName() for edit in form.findChildren(QLineEdit)}
        self.assertTrue({T["pho_lists_new_type_a11y"], T["pho_lists_new_setting_a11y"]}.isdisjoint(names))

    def test_the_kept_code_comes_back_when_the_switch_is_turned_on(self):
        window, form = self.sheet(lists=True)
        self.assertIsNotNone(form.lists_toggle)
        self.assertEqual(set(form.lists_parts), {"types", "settings"})
        names = {edit.accessibleName() for edit in form.findChildren(QLineEdit)}
        self.assertTrue({T["pho_lists_new_type_a11y"], T["pho_lists_new_setting_a11y"]} <= names)


# ---- 초안: 옆 칸의 한도·미리 보이는 독자 ----------------------------------------------------------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class DraftSideFieldsQtTest(DraftBase):
    def with_options_open(self):
        window = self.drafted()
        ui = self.ui(window)
        ui.options_toggle.click()
        self.settle(3)
        self.assertTrue(ui.options_panel.isVisibleTo(window))
        return window, ui

    @staticmethod
    def value_of(widget):
        return widget.text() if isinstance(widget, QLineEdit) else widget.toPlainText()

    def test_every_field_hint_on_the_screen_says_its_limit_and_the_audience_box_shows_the_aimed_reader(self):
        window, ui = self.with_options_open()
        drafts = window.state.drafts
        rows = {row["name"]: row for row in drafts.options_vm()["fields"]}
        captions = [label.plain_text() for label in ui.options_panel.findChildren(UI.Label)]
        self.assertEqual(list(rows), list(LIMITS), "칸의 수와 순서")
        for name, (count, width) in LIMITS.items():
            self.assertIn(rows[name]["hint"], captions, name)
            self.assertIn(f"{width:,}자까지", rows[name]["hint"], name)
            if count:
                self.assertIn(f"{count}줄까지", rows[name]["hint"], name)
            self.assertIn(rows[name]["hint"], ui.fields[name].toolTip(), name + ": 툴팁에도 같은 안내")
        aimed = drafts.audience_prefill()
        self.assertTrue(aimed)
        self.assertEqual(self.value_of(ui.fields["audience"]), aimed, "이 초안이 겨냥한 독자가 미리 보인다")
        for name in LIMITS:
            if name != "audience":
                self.assertEqual(self.value_of(ui.fields[name]), "", name)

    def test_leaving_the_box_alone_sends_nothing_and_typing_another_reader_is_what_goes_and_typing_the_same_words_again_is_not(self):
        window, ui = self.with_options_open()
        drafts = window.state.drafts
        aimed = drafts.audience_prefill()
        self.assertEqual((drafts.fields, drafts.options_pending(), ui.pending_note.isVisibleTo(window)), ({}, False, False), "건드리지 않으면 반영할 것이 없다 — 알림 글도 없다(다시 만들기 버튼은 바쁘지 않은 동안 늘 눌린다)")
        edit = ui.fields["audience"]
        edit.setFocus(Qt.OtherFocusReason)
        edit.selectAll()
        self.type_ime(edit, "예시 다른 독자")                                                    # 한글은 입력기 이벤트로(`QTest.keyClicks` 는 한글에서 프로세스가 죽는다)
        self.assertEqual(drafts.fields, {"audience": "예시 다른 독자"})
        self.assertTrue(drafts.options_pending() and ui.apply.isEnabled() and ui.pending_note.isVisibleTo(window))
        edit.selectAll()
        self.type_ime(edit, aimed)
        self.assertEqual(edit.text(), aimed)
        self.assertEqual((drafts.fields, drafts.options_pending(), ui.pending_note.isVisibleTo(window)), ({}, False, False), "처음 글을 다시 치면 적은 것이 아니다")


# ---- 두 세계: 설정 시험을 켜기 묶음이 켜진 세계에서도 한 번 더 ------------------------------------------------------------------------------------
class OpenWorldMixin:
    """같은 시험을 스위치 여섯이 모두 켜진 세계(켜기 묶음)에서 한 번 더 돌린다 — 닫힌 세계(기본)와 결과가 같아야 한다(NAV 의 `world()` 도우미 — 시험 안에서만 켜고 끝나면 되돌린다)."""

    def setUp(self):
        super().setUp()
        stack = contextlib.ExitStack()
        stack.enter_context(world(*OPEN_WORLD))
        self.addCleanup(stack.close)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class SettingsPrepOpenWorldQtTest(OpenWorldMixin, SettingsPrepQtTest):
    pass


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ReadableFieldsOpenWorldQtTest(OpenWorldMixin, ReadableFieldsQtTest):
    pass


if __name__ == "__main__":
    unittest.main()
