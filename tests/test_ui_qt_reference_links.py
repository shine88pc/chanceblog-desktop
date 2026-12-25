"""고정 레퍼런스 글감 링크(결정 D-1191)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 초안 작성 화면 '만드는 방법' 칸의 고르기 칩과
`고정 레퍼런스 관리` 대화상자(목록·새 링크·고치기·지우기 확인·거절 문장·닫기)를 실제로 눌러 본다. **PySide6 가 없으면 통째로 건너뛴다**(저장소 CI 에는 PySide6 가 없다).
가짜 공급자(메모리 — 기본 링크 `쁘띠엘의 작은세상`)로 돌고 이 PC 의 실제 데이터 폴더는 건드리지 않는다."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    from PySide6.QtWidgets import QAbstractButton, QLabel  # noqa: E402
    from chanceblog_desktop.ui.qt import components as UI  # noqa: E402
    from test_ui_qt_drafts import Base as DraftsBase  # noqa: E402
else:
    DraftsBase = unittest.TestCase


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ReferenceLinksQtTest(DraftsBase):
    def open_options(self, window):
        self.ui(window).options_toggle.click()
        self.settle(3)

    def chips(self, window):
        return self.ui(window).ref_chips

    def urls_field(self, window):
        return self.ui(window).fields["urls"]

    def dialog_button(self, window, key):
        found = [button for button in window.ref_links_form.findChildren(QAbstractButton) if button.property("focus_key") == key and button.isVisibleTo(window.ref_links_form)]
        self.assertEqual(len(found), 1, f"{key}: {len(found)}개")
        return found[0]

    def test_a_chip_adds_and_removes_the_saved_url_in_the_urls_field(self):
        window = self.drafted()
        self.open_options(window)
        chips = self.chips(window)
        self.assertEqual(list(chips), ["seedlink"])
        chip = chips["seedlink"]
        self.assertFalse(chip.isChecked())
        self.assertEqual(self.urls_field(window).value(), "")
        chip.click()
        self.settle(3)
        self.assertEqual(self.urls_field(window).value(), "https://m.blog.naver.com/yamyam0429")
        self.assertTrue(self.chips(window)["seedlink"].isChecked())
        self.chips(window)["seedlink"].click()
        self.settle(3)
        self.assertEqual(self.urls_field(window).value(), "")
        self.assertFalse(self.chips(window)["seedlink"].isChecked())
        self.assertEqual(window.state.drafts.ref_links[0].alias, "쁘띠엘의 작은세상")      # 고르기는 저장한 목록을 바꾸지 않는다

    def test_the_manage_dialog_adds_edits_and_deletes_and_the_chips_follow(self):
        window = self.drafted()
        self.open_options(window)
        self.ui(window).ref_manage.click()
        self.settle(10)
        form = window.ref_links_form
        self.assertIsNotNone(form)
        self.assertTrue(window.dialog.is_open)
        labels = [label.plain_text() if isinstance(label, UI.Label) else label.text() for label in form.findChildren(QLabel)]
        self.assertTrue(any("쁘띠엘의 작은세상" in text and "https://m.blog.naver.com/yamyam0429" in text for text in labels))
        form.alias_input.setText("공식 뉴스")
        form.url_input.setText("https://example.com/news")
        self.dialog_button(window, "reflink:save").click()
        self.settle(4)
        self.assertEqual([link.alias for link in window.ref_links.links], ["쁘띠엘의 작은세상", "공식 뉴스"])
        self.assertEqual(window.ref_links.notice, "저장했어요.")
        self.dialog_button(window, "reflink:open:0").click()                    # 기본 링크를 골라 고친다
        self.settle(4)
        self.assertEqual(form.alias_input.text(), "쁘띠엘의 작은세상")
        form.alias_input.setText("쁘띠엘")
        self.dialog_button(window, "reflink:save").click()
        self.settle(4)
        self.assertEqual([link.alias for link in window.ref_links.links], ["쁘띠엘", "공식 뉴스"])
        self.dialog_button(window, "reflink:delete:1").click()
        self.settle(4)
        self.assertTrue(window.ref_links.deleting)
        self.dialog_button(window, "reflink:delete-no").click()
        self.settle(4)
        self.assertIsNone(window.ref_links.deleting)
        self.assertEqual(len(window.ref_links.links), 2)
        self.dialog_button(window, "reflink:delete:1").click()
        self.settle(4)
        self.dialog_button(window, "reflink:delete-yes").click()
        self.settle(4)
        self.assertEqual([link.alias for link in window.ref_links.links], ["쁘띠엘"])
        self.dialog_button(window, "reflink:close").click()
        self.settle(6)
        self.assertIsNone(window.ref_links_form)
        self.assertEqual(list(self.chips(window)), ["seedlink"])
        self.assertEqual(self.chips(window)["seedlink"].text(), "쁘띠엘")

    def test_an_invalid_url_is_refused_with_a_fixed_sentence_and_the_inputs_keep_the_text(self):
        window = self.drafted()
        self.open_options(window)
        self.ui(window).ref_manage.click()
        self.settle(10)
        form = window.ref_links_form
        form.alias_input.setText("예")
        form.url_input.setText("ftp://example.com/x")
        self.dialog_button(window, "reflink:save").click()
        self.settle(4)
        self.assertEqual(len(window.ref_links.links), 1)
        self.assertEqual(window.ref_links.message, "가짜 공급자의 고정 거절 문장이에요")
        self.assertNotIn("ftp://example.com/x", window.ref_links.message)
        self.assertTrue(form.message.isVisibleTo(form))
        self.assertEqual((form.alias_input.text(), form.url_input.text()), ("예", "ftp://example.com/x"))

    def test_escape_cancels_the_delete_confirm_first_and_then_closes(self):
        window = self.drafted()
        self.open_options(window)
        self.ui(window).ref_manage.click()
        self.settle(10)
        self.dialog_button(window, "reflink:delete:0").click()
        self.settle(4)
        self.assertTrue(window.ref_links.deleting)
        window.escape()
        self.settle(4)
        self.assertIsNone(window.ref_links.deleting)
        self.assertIsNotNone(window.ref_links_form)
        window.escape()
        self.settle(6)
        self.assertIsNone(window.ref_links_form)
        self.assertFalse(window.dialog.is_open)

    def test_new_link_clears_the_editor(self):
        window = self.drafted()
        self.open_options(window)
        self.ui(window).ref_manage.click()
        self.settle(10)
        form = window.ref_links_form
        self.dialog_button(window, "reflink:open:0").click()
        self.settle(4)
        self.assertTrue(form.alias_input.text())
        self.dialog_button(window, "reflink:new").click()
        self.settle(4)
        self.assertEqual((form.alias_input.text(), form.url_input.text()), ("", ""))
        self.assertIsNone(window.ref_links.editing)


if __name__ == "__main__":
    unittest.main()
