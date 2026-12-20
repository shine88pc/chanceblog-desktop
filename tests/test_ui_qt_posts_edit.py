"""글 고치기(POSTEDIT, 결정 D-1060 이후)의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 글 상세 안의 편집 모드(제목 줄 단추·편집 카드·분량 줄·저장·취소·세 갈래 확인창·Esc·Ctrl+S)와 운영자 경로를 확인한다.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 순수 부분은 `test_ui_posts_edit_core`·`test_ui_posts_edit_adapter`). 사용자의 클립보드·보관소·데이터 폴더·설정 파일은 건드리지 않는다(가짜 공급자·임시 폴더).

지키는 것:
  1) 고칠 수 있는 글의 제목 줄에는 `글 고치기`(보조 단추)가 있고, 이미 밖으로 나간 글에는 그 단추가 없고 `복제해서 새 글로 가져오기` 와 이유 한 줄이 있다.
  2) 누르면 미리보기 카드 자리에 편집 카드가 들어온다(대화상자가 아니다) — 제목 칸·본문 칸(평문)·분량 줄·고친 정도·`처음 상태로`·`취소`·`저장`(주요 하나). 글을 칠 때 화면 전체를 다시 그리지 않고(커서·되돌리기 기록을 지킨다) 분량 줄·단추만 바뀐다.
  3) 저장: 되돌아가는 플랫폼이 있으면 확인창이 먼저고, 저장하면 판이 오르고 승인이 풀렸다는 안내가 보이며 상세로 돌아간다. 실패하면 이유가 카드 안에 보이고 고친 글은 칸에 그대로다.
  4) 나가기 보호: Esc·`취소`·`목록으로`·다른 메뉴·창 닫기 모두 고친 곳이 있으면 세 갈래 확인창(저장 / 저장 안 하고 나가기 / 계속 고치기 — 처음 포커스는 저장, Esc 는 계속 고치기)이 먼저다. Ctrl+S 는 저장한다.
  5) 막힘 줄 아래의 `이 글 고치기` 가 편집기를 열고(분량이면 본문 끝), 가져오기 대화는 같은 제목의 글이 있으면 한 줄 알린다(막지 않는다).
  6) **운영자 경로를 화면으로 끝까지**(실제 서비스): 가져오기 → 검토 시작 → 막힘 → `이 글 고치기` → 본문을 늘림 → 분량 줄이 '채웠어요' → 저장 → '승인이 풀렸어요' → 다시 검토 → 막힘 없음.
  7) 필수 창 크기 여섯에서 가로 스크롤이 없고 모든 단추·칸이 접근 이름을 가진다. 켠 세계(Pages 구역이 있는 판)에서도 고치는 동안 올리기 구역은 그려지지 않는다.
"""
import importlib.util
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import service_support as support  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import app_state, post_fake, post_rules, posts, services, text  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobCancelled  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QTextCursor
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QApplication, QPlainTextEdit, QPushButton, QScrollArea, QWidget
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import post_parts
    from chanceblog_desktop.ui.qt import shell as shell_module

T = text.T
SIZES = ((1366, 768), (1093, 614), (1536, 864), (1280, 720), (1920, 1080), (900, 560))
RAW_FIELDS = {"category": "생활정보", "image_url": "https://img.example.invalid/a.jpg"}
NL = chr(10)
SHORT = "## 짧은 글" + NL * 2 + "아주 짧은 예시 글이에요."
LONG = post_fake.sample_text()
OPERATOR_BODY = "에너지 절약은 작은 습관에서 시작돼요. " * 12                  # 운영자 경로의 본문 — 264자


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def setUp(self):
        self.errors = []
        self._hook = sys.excepthook
        sys.excepthook = lambda kind, value, trace: self.errors.append(f"{kind.__name__}: {value}")

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def wait_for(self, condition, seconds=15):
        self.assertTrue(ui_offscreen.wait_until(self.app, condition, seconds), f"{seconds}초 안에 기다린 상태가 되지 않았다")

    def hold_calls(self, provider, *names):
        """시간(`delay`) 대신 **신호**로 '일이 도는 동안' 을 붙잡는다 — 가짜 공급자의 `delay` 는 PC 부하가 시험의 확인 단계보다 길어지면 일이 먼저 끝나 시험이 빨개진다(공용 PC 에서 실제로 났다).
        이름이 든 공급자 일(`edit_post`·`review_post`·`load_source` …)은 돌려받은 `release` 를 `set()` 하기 전에는 끝나지 않고(그 일이 취소되면 멈춘다), 시작하면 `started` 가 선다.
        시험이 끝날 때는(실패해도) 풀어서 일꾼이 매달리지 않게 한다 — 이 등록이 창 닫기보다 나중이라 먼저 돈다."""
        release, started = threading.Event(), threading.Event()
        original = provider._enter

        def held(name, cancelled):
            if name in names:
                started.set()
                while not release.wait(0.02):
                    if cancelled():
                        raise JobCancelled()
            original(name, cancelled)

        provider._enter = held
        self.addCleanup(release.set)
        return release, started

    def make(self, provider, size=(1366, 768), **shell_kwargs):
        """창 하나를 만들어 글 검토로 간다. `shell_kwargs` 는 앱 틀에 그대로 넘긴다(예: 이동 규칙과 만나는 시험의 `seeds=` — 기본 시험은 아무것도 넘기지 않는다)."""
        window = shell_module.AppShell(services.FakeHomeProvider(), posts=provider, file_picker=lambda parent, title, filters: "C:/예시 폴더/내 글.md", autoload=False, **shell_kwargs)
        window.resize(*size)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.activateWindow()
        window.go("posts")
        self.wait_for(lambda: window.state.posts.state != "loading" and not window.state.posts.loading)
        self.settle()
        return window

    def ui(self, window):
        return window.screen_widget.posts_ui

    def labels(self, root):
        return [label.plain_text() for label in root.findChildren(UI.Label) if label.isVisibleTo(root.window())]

    def buttons(self, root):
        return {button.text(): button for button in root.findChildren(QAbstractButton) if button.isVisibleTo(root.window())}

    def open_post(self, window, project_id):
        card = self.ui(window).list_card
        row = {item.post_id: item for item in card.findChildren(post_parts.PostRow)}[project_id]
        QTest.mouseClick(row, Qt.LeftButton)
        self.wait_for(lambda: window.state.posts.detail_state == "normal")
        self.settle(8)

    def with_post(self, markdown=None, title="고칠 글", scenario="empty", **kwargs):
        provider = post_fake.FakePostsProvider(scenario, **kwargs)
        project_id = provider.add_post(title, markdown if markdown is not None else SHORT)
        window = self.make(provider)
        self.open_post(window, project_id)
        return window, provider, project_id

    def start_edit(self, window, where=None):
        if where is None:
            self.ui(window).edit_button.click()
        else:
            window.post_edit_open(where)
        self.wait_for(lambda: window.state.posts.edit_mode == "editing")
        self.settle(8)
        return window._post_edit_card()

    def wait_write(self, window):
        self.wait_for(lambda: not window.state.posts.busy and window.state.posts.pending is None)
        self.settle(8)

    def dialog_buttons(self, window):
        return {button.text(): button for button in window.dialog.findChildren(QAbstractButton)}

    def dialog_key(self, window, key):
        return next(button for button in window.dialog.findChildren(QAbstractButton) if button.property("focus_key") == f"dialog-{key}")

    def pages_review(self, window, **change):
        self.buttons(window.screen_widget)[T["post_review_start"]].click()
        self.settle()
        form = window.post_pages_form
        self.assertIsNotNone(form)
        for name, value in {**RAW_FIELDS, **change}.items():
            form.inputs[name].setText(value)
        form.start_button.click()
        self.wait_write(window)
        return form


class PostEditButtonsTest(Base):
    def test_an_editable_post_has_a_secondary_edit_button_in_the_title_row_and_no_copy_button(self):
        window, provider, project_id = self.with_post(LONG)
        ui = self.ui(window)
        self.assertIsNotNone(ui.edit_button)
        self.assertIsNone(ui.copy_button)
        self.assertEqual((ui.edit_button.text(), ui.edit_button.property("kind"), ui.edit_button.accessibleName()), (T["post_edit_open"], "secondary", T["post_edit_open_a11y"]))
        self.assertEqual(ui.edit_button.property("focus_key"), "post:edit-open")
        self.assertIsNotNone(ui.preview, "미리보기 카드는 그대로 있다")
        self.assertIsNone(ui.editor)
        primary = [button.text() for button in window.screen_widget.findChildren(QPushButton) if button.property("kind") == "primary" and button.isVisibleTo(window)]
        self.assertEqual(primary, [T["post_review_start"]], "주요 단추는 하나 — 글 고치기는 보조다")

    def test_a_post_that_went_outside_has_the_copy_button_a_reason_line_and_no_edit_button(self):
        window, provider, project_id = self.with_post(LONG)
        provider.projects[project_id].variants[posts.PAGES].status = st.MERGE_PENDING
        window.reload_posts()
        window.post_reload_detail()
        self.wait_for(lambda: not window.state.posts.loading and window.state.posts.detail.platform(posts.PAGES).status == st.MERGE_PENDING)
        self.settle(8)
        ui = self.ui(window)
        self.assertIsNone(ui.edit_button)
        self.assertIsNotNone(ui.copy_button)
        self.assertEqual((ui.copy_button.text(), ui.copy_button.property("kind")), (T["post_copy_new"], "secondary"))
        self.assertIn(T["post_edit_locked"].format(names="GitHub Pages(병합 기다리는 중)"), self.labels(window.screen_widget))
        self.assertEqual(window.post_edit_open(), "locked")
        self.assertEqual(window.state.posts.edit_mode, "")

    def test_the_buttons_are_off_while_another_write_runs(self):
        window, provider, project_id = self.with_post(LONG)
        release, started = self.hold_calls(provider, "review_post")                          # 읽기가 끝난 뒤 쓰기(검토 시작)가 도는 동안을 신호로 붙잡는다(시간이 아니라 신호 — PC 부하와 상관없다)
        self.buttons(window.screen_widget)[T["post_review_start"]].click()
        self.settle()
        form = window.post_pages_form
        for name, value in RAW_FIELDS.items():
            form.inputs[name].setText(value)
        form.start_button.click()
        self.wait_for(lambda: window.state.posts.busy)
        self.wait_for(started.is_set)
        self.settle(6)
        self.assertFalse(self.ui(window).edit_button.isEnabled())
        release.set()
        self.wait_write(window)
        self.assertTrue(self.ui(window).edit_button.isEnabled())


class PostEditCardTest(Base):
    def test_pressing_edit_replaces_the_preview_card_with_the_edit_card_and_fills_the_text(self):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        card = self.start_edit(window)
        ui = self.ui(window)
        self.assertIsNotNone(ui.editor)
        self.assertIsNone(ui.preview)
        self.assertIsNone(ui.edit_button, "고치는 동안 제목 줄의 글 고치기는 없다")
        self.assertEqual((card.title_text(), card.body_text()), ("원래 제목", SHORT))
        self.assertFalse(window.dialog.is_open, "대화상자가 아니다")
        self.assertEqual(self.labels(ui.editor)[0], T["post_edit_title"])
        texts = self.labels(ui.editor)
        for needle in (T["post_edit_intro"], T["post_edit_title_label"], T["post_edit_body_label"], T["post_edit_state_clean"], T["post_edit_amount_for"].format(name="GitHub Pages")):
            self.assertIn(needle, texts)
        self.assertRegex(" ".join(texts), r"한글 \d+자 · 1,000자까지 [\d,]+자 남았어요")
        self.assertEqual((card.save_button.isEnabled(), card.reset_button.isEnabled(), card.cancel_button.isEnabled()), (False, False, True))
        self.assertEqual([button.property("kind") for button in (card.reset_button, card.cancel_button, card.save_button)], ["ghost", "secondary", "primary"])
        self.assertEqual(card.body_input.property("editor"), True)
        self.assertEqual((card.title_input.accessibleName(), card.body_input.accessibleName()), (T["post_edit_title_a11y"], T["post_edit_body_a11y"]))
        self.assertEqual(card.title_input.maxLength(), 200)

    def test_the_review_card_keeps_the_chips_and_says_review_waits_and_no_upload_area_is_drawn(self):
        window, provider, project_id = self.with_post(SHORT)
        self.start_edit(window)
        review = self.ui(window).review
        self.assertEqual(set(review.chips), set(posts.PLATFORMS))
        self.assertIn(T["post_edit_review_wait"], self.labels(review))
        self.assertEqual(review.buttons, {})
        self.assertNotIn(T["post_review_start"], self.buttons(window.screen_widget))
        self.assertNotIn(T["post_approve"], self.buttons(window.screen_widget))

    def test_the_first_focus_goes_to_the_body_and_a_length_fix_goes_to_its_end(self):
        window, provider, project_id = self.with_post(SHORT)
        card = self.start_edit(window)
        self.assertEqual(card.body_input.textCursor().position(), 0)
        self.assertTrue(card.body_input.hasFocus() or QApplication.focusWidget() is card.body_input)
        window.post_edit_cancel()
        self.settle()
        card = self.start_edit(window, "body_end")
        self.assertEqual(card.body_input.textCursor().position(), len(SHORT))
        window.post_edit_cancel()
        self.settle()
        card = self.start_edit(window, "title")
        self.assertTrue(card.title_input.hasFocus() or QApplication.focusWidget() is card.title_input)

    def test_typing_changes_the_amount_line_and_the_buttons_without_rebuilding_the_screen(self):
        window, provider, project_id = self.with_post(SHORT)
        card = self.start_edit(window)
        page_before, body_before = id(window.screen_widget), id(card.body_input)
        before = card.amount.plain_text()
        card.body_input.moveCursor(QTextCursor.End)
        card.body_input.insertPlainText(NL * 2 + "더 쓴 글이에요. " * 80)
        self.settle(4)
        self.assertEqual((id(window.screen_widget), id(window._post_edit_card().body_input)), (page_before, body_before), "글을 칠 때 화면 전체를 다시 그리지 않는다 — 커서·한글 조합이 사라지지 않게")
        self.assertNotEqual(card.amount.plain_text(), before)
        self.assertEqual(card.amount.plain_text(), window.state.posts.edit_view()["amount"]["text"])
        self.assertEqual(card.state.plain_text(), T["post_edit_state_dirty"])
        self.assertEqual((card.save_button.isEnabled(), card.reset_button.isEnabled()), (True, True))
        self.assertEqual(window.state.posts.edit_body, card.body_text(), "컨트롤러가 글을 받아 두었다")
        card.title_input.setText("")
        card.title_input.textEdited.emit("")
        self.settle(3)
        self.assertFalse(card.save_button.isEnabled(), "제목이 비면 저장할 수 없다")
        self.assertIn(T["post_edit_why_empty"], card.save_button.accessibleDescription())

    def test_the_amount_turns_to_enough_once_the_minimum_is_reached(self):
        window, provider, project_id = self.with_post(SHORT)
        card = self.start_edit(window)
        card.body_input.setPlainText(LONG)
        self.settle(3)
        self.assertTrue(card.amount.plain_text().endswith("1,000자 기준을 채웠어요"), card.amount.plain_text())
        self.assertEqual(card.amount.property("tone"), "green")

    def test_a_chip_click_changes_the_basis_without_losing_the_text_or_the_undo_history(self):
        window, provider, project_id = self.with_post(SHORT)
        card = self.start_edit(window)
        card.body_input.insertPlainText("앞에 붙인 글. ")
        self.settle(3)
        page = id(window.screen_widget)
        review = self.ui(window).review
        review.chips[posts.NAVER_A].click()
        self.settle(4)
        self.assertEqual(id(window.screen_widget), page, "칩을 눌러도 화면을 다시 그리지 않는다")
        self.assertTrue(review.chips[posts.NAVER_A].isChecked() and not review.chips[posts.PAGES].isChecked())
        self.assertEqual(card.amount.plain_text(), T["post_edit_amount_free"].format(chars=f"{post_fake.fake_readable_chars(card.body_text()):,}"))
        self.assertIn(T["post_edit_amount_for"].format(name="네이버 A"), self.labels(self.ui(window).editor))
        self.assertTrue(card.body_input.document().isUndoAvailable(), "되돌리기 기록이 그대로다")
        card.body_input.undo()
        self.assertFalse(card.body_text().startswith("앞에 붙인 글"))

    def test_reset_returns_the_original_and_ctrl_z_brings_the_edit_back(self):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        card = self.start_edit(window)
        card.title_input.setText("바뀐 제목")
        card.title_input.textEdited.emit("바뀐 제목")
        card.body_input.insertPlainText("바뀐 본문. ")
        self.settle(3)
        self.assertTrue(card.reset_button.isEnabled())
        card.reset_button.click()
        self.settle(4)
        self.assertEqual((card.title_text(), card.body_text()), ("원래 제목", SHORT))
        self.assertEqual(card.state.plain_text(), T["post_edit_state_clean"])
        self.assertFalse(card.save_button.isEnabled())
        card.body_input.undo()
        self.settle(3)
        self.assertTrue(card.body_text().startswith("바뀐 본문"), "처음 상태로 도 한 번의 편집이라 Ctrl+Z 로 방금 고친 글로 돌아간다")
        self.assertTrue(card.save_button.isEnabled())
        card.title_input.setFocus(Qt.OtherFocusReason)
        QTest.keyClick(card.title_input, Qt.Key_Z, Qt.ControlModifier)
        self.settle(3)
        self.assertEqual(card.title_text(), "바뀐 제목", "제목 칸도 한 번의 편집으로 바뀌어서 그 칸의 Ctrl+Z 한 번에 방금 고친 제목으로 돌아간다(`setText` 는 되돌리기 기록을 지운다 — M-1)")
        self.assertEqual(window.state.posts.edit_title, "바뀐 제목", "되돌린 제목을 컨트롤러도 받아 두었다")

    def test_reset_then_ctrl_z_brings_back_a_typed_title_and_a_typed_body_each_in_its_own_box(self):
        """M-1 — `처음 상태로` 의 약속('Ctrl+Z 로 다시 되돌릴 수 있어요')은 제목 칸과 본문 칸 각각에서 지켜진다. 글자를 실제 키 입력으로 치고(제목 칸은 키 입력으로 친 글도 되돌리기 기록에 있다)
        눌러 본다: 처음 상태로 → 제목 칸에서 Ctrl+Z → 방금 친 제목 · 본문 칸에서 Ctrl+Z → 방금 친 본문. 되돌리면 고친 곳이 다시 있고 저장 단추가 켜진다."""
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        card = self.start_edit(window)
        card.title_input.setFocus(Qt.OtherFocusReason)
        card.title_input.end(False)
        QTest.keyClicks(card.title_input, " XY")
        card.body_input.setFocus(Qt.OtherFocusReason)
        card.body_input.moveCursor(QTextCursor.End)
        QTest.keyClicks(card.body_input, " end")
        self.settle(3)
        typed = (card.title_text(), card.body_text())
        self.assertEqual(typed, ("원래 제목 XY", SHORT + " end"))
        self.assertTrue(window.state.posts.edit_dirty)
        card.reset_button.click()
        self.settle(3)
        self.assertEqual((card.title_text(), card.body_text()), ("원래 제목", SHORT))
        self.assertFalse(window.state.posts.edit_dirty)
        self.assertFalse(card.save_button.isEnabled())
        card.title_input.setFocus(Qt.OtherFocusReason)
        QTest.keyClick(card.title_input, Qt.Key_Z, Qt.ControlModifier)
        self.settle(3)
        self.assertEqual((card.title_text(), card.body_text()), ("원래 제목 XY", SHORT), "제목 칸의 Ctrl+Z 한 번 — 방금 친 제목이 돌아오고 본문은 그대로다")
        self.assertTrue(window.state.posts.edit_dirty and card.save_button.isEnabled(), "되돌렸으니 고친 곳이 다시 있다")
        card.body_input.setFocus(Qt.OtherFocusReason)
        QTest.keyClick(card.body_input, Qt.Key_Z, Qt.ControlModifier)
        self.settle(3)
        self.assertEqual((card.title_text(), card.body_text()), typed, "본문 칸의 Ctrl+Z 한 번 — 방금 친 본문도 돌아와 처음 상태로 를 누르기 전 글이 모두 돌아왔다")
        self.assertEqual((window.state.posts.edit_title, window.state.posts.edit_body), typed, "컨트롤러가 받아 둔 글도 같다")

    def test_reset_with_only_the_title_edited_leaves_the_body_history_alone(self):
        """칸마다 한 번의 편집이라는 약속에서 — 이미 처음 글인 칸은 건드리지 않아 되돌리기 기록에 아무것도 달라지지 않는 걸음이 쌓이지 않는다(제목만 고쳤으면 본문 칸의 Ctrl+Z 는 본문에 아무 일도 하지 않는다)."""
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        card = self.start_edit(window)
        card.title_input.setFocus(Qt.OtherFocusReason)
        card.title_input.end(False)
        QTest.keyClicks(card.title_input, " XY")
        self.settle(2)
        self.assertFalse(card.body_input.document().isUndoAvailable(), "본문은 친 적이 없다")
        card.reset_button.click()
        self.settle(3)
        self.assertEqual(card.title_text(), "원래 제목")
        self.assertFalse(card.body_input.document().isUndoAvailable(), "처음 글이던 본문 칸은 처음 상태로 가 건드리지 않았다 — 되돌릴 걸음이 없다")

    def test_a_screen_redraw_while_editing_puts_the_held_text_back_in_the_boxes(self):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        card = self.start_edit(window)
        card.title_input.setText("바뀐 제목")
        card.title_input.textEdited.emit("바뀐 제목")
        card.body_input.insertPlainText("바뀐 본문. ")
        self.settle(3)
        window.render()
        self.settle(6)
        again = window._post_edit_card()
        self.assertIsNot(again, card)
        self.assertEqual((again.title_text(), again.body_text()), ("바뀐 제목", "바뀐 본문. " + SHORT))
        self.assertTrue(again.save_button.isEnabled())

    def test_the_body_box_is_plain_text_and_a_script_stays_literal_text(self):
        window, provider, project_id = self.with_post("<script>alert(1)</script> 글이에요.")
        card = self.start_edit(window)
        self.assertEqual(card.body_text(), "<script>alert(1)</script> 글이에요.")
        self.assertIsInstance(card.body_input, QPlainTextEdit, "평문 칸이다 — 서식 글 위젯이 아니다")
        self.assertEqual(card.body_input.document().toHtml().count("<script>"), 0, "서식 글로 읽지 않는다")


class PostEditSaveQtTest(Base):
    def test_saving_a_post_with_nothing_to_reset_saves_at_once_and_shows_the_notice(self):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        card = self.start_edit(window)
        card.body_input.setPlainText(LONG)
        card.title_input.setText("새 제목")
        card.title_input.textEdited.emit("새 제목")
        self.settle(3)
        card.save_button.click()
        self.wait_write(window)
        self.assertFalse(window.dialog.is_open, "되돌아가는 플랫폼이 없으면 물을 것이 없다")
        self.assertEqual((provider.projects[project_id].title, provider.projects[project_id].revision, provider.projects[project_id].source_content), ("새 제목", 2, LONG))
        ui = self.ui(window)
        self.assertIsNone(ui.editor)
        self.assertIsNotNone(ui.preview)
        self.assertIsNotNone(ui.edit_button)
        self.assertIn(T["post_edit_done"].format(before=1, after=2), self.labels(window.screen_widget))
        self.assertIn("새 제목", self.labels(window.screen_widget))
        self.assertEqual(window.state.posts.edit_mode, "")

    def test_a_reviewed_post_asks_first_and_the_notice_says_the_review_restarted(self):
        window, provider, project_id = self.with_post(SHORT)
        self.pages_review(window)
        self.assertEqual(window.state.posts.detail.platform(posts.PAGES).status, st.REVIEW_REQUIRED)
        card = self.start_edit(window, "body_end")
        card.body_input.insertPlainText(" 더 쓴 글이에요.")
        self.settle(3)
        card.save_button.click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(provider.projects[project_id].revision, 1, "확인창에서 저장을 누르기 전에는 저장하지 않는다")
        self.assertIn(T["post_edit_save_title_review"], [label.plain_text() for label in window.dialog.findChildren(UI.Label)])
        self.assertEqual((self.dialog_key(window, "ok").text(), self.dialog_key(window, "cancel").text()), (T["post_edit_save_ok"], T["post_edit_save_cancel"]))
        self.assertIs(window.dialog_default, self.dialog_key(window, "cancel"), "처음 포커스는 계속 고치기(안전한 쪽)")
        self.dialog_buttons(window)[T["post_edit_save_ok"]].click()
        self.wait_write(window)
        self.assertEqual((provider.projects[project_id].revision, window.state.posts.detail.platform(posts.PAGES).status), (2, st.DRAFT_GENERATED))
        self.assertIn(T["post_edit_done"].format(before=1, after=2) + T["post_edit_done_review"], self.labels(window.screen_widget))
        self.assertIn(T["post_res_none"], self.labels(window.screen_widget), "옛 검토 결과는 사라졌다")
        self.assertNotIn(T["post_approve"], self.buttons(window.screen_widget))

    def test_cancelling_the_save_confirmation_keeps_editing_and_saves_nothing(self):
        window, provider, project_id = self.with_post(SHORT)
        self.pages_review(window)
        card = self.start_edit(window)
        card.body_input.insertPlainText("더. ")
        self.settle(3)
        card.save_button.click()
        self.settle(4)
        self.dialog_buttons(window)[T["post_edit_save_cancel"]].click()
        self.settle(4)
        self.assertEqual((provider.projects[project_id].revision, window.state.posts.edit_mode, window._post_edit_card().body_text().startswith("더. ")), (1, "editing", True))
        self.assertIsNone(window.state.posts.edit_confirm, "취소로 닫은 확인창은 더 믿지 않는다")

    def test_ctrl_s_saves_and_a_second_press_while_saving_does_nothing_more(self):
        window, provider, project_id = self.with_post(SHORT)
        card = self.start_edit(window)
        card.body_input.insertPlainText("한 줄 더. ")
        self.settle(3)
        release, started = self.hold_calls(provider, "edit_post")                            # 저장을 신호로 붙잡는다(시간이 아니라 신호 — 두 번째 누름은 늘 저장이 도는 중에 일어난다)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.wait_for(lambda: window.state.posts.busy)
        self.wait_for(started.is_set)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.settle(4)
        self.assertTrue(window.state.posts.pending_edit(), "두 번째 누름 뒤에도 저장은 아직 도는 중이다 — 이 시험이 뜻을 가진다")
        release.set()
        self.wait_write(window)
        self.assertEqual(provider.projects[project_id].revision, 2)
        self.assertEqual(provider.calls.count("edit_post"), 1, "두 번 눌러도 한 번만 저장된다")

    def test_ctrl_s_with_nothing_changed_says_there_is_nothing_to_save(self):
        window, provider, project_id = self.with_post(SHORT)
        self.start_edit(window)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.settle(4)
        self.assertNotIn("edit_post", provider.calls)
        self.assertTrue(window.toast.isVisible())

    def test_a_failed_save_shows_the_reason_in_the_card_and_keeps_every_typed_character(self):
        window, provider, project_id = self.with_post(SHORT, fail={"edit_post": posts.PostFailure(T["post_fail_locked"], code="STORE_LOCKED", kind="locked")})
        card = self.start_edit(window)
        card.body_input.insertPlainText("지키는 글. ")
        self.settle(3)
        typed = card.body_text()
        card.save_button.click()
        self.wait_write(window)
        again = window._post_edit_card()
        self.assertEqual(again.body_text(), typed, "다시 그려도 고친 글은 칸에 그대로다")
        self.assertIn(T["post_fail_locked"], self.labels(window.screen_widget))
        self.assertTrue(again.message.isVisible())
        self.assertTrue(again.save_button.isEnabled(), "고친 글이 그대로이니 다시 저장할 수 있다")
        self.assertEqual(provider.projects[project_id].revision, 1)

    def test_a_key_shape_is_refused_with_where_and_kind_only(self):
        window, provider, project_id = self.with_post(SHORT)
        card = self.start_edit(window)
        card.body_input.insertPlainText(support.KEY + " ")
        self.settle(3)
        card.save_button.click()
        self.wait_write(window)
        shown = " ".join(self.labels(window.screen_widget))
        self.assertNotIn(support.KEY, shown)
        self.assertNotIn(support.KEY[:10], shown)
        self.assertIn("저장하지 않았어요", shown)
        self.assertEqual(provider.projects[project_id].revision, 1)


class PostEditLeaveQtTest(Base):
    def dirty_edit(self, **kwargs):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목", **kwargs)
        card = self.start_edit(window)
        card.body_input.insertPlainText("고친 글. ")
        self.settle(3)
        return window, provider, project_id, card

    def test_escape_with_nothing_changed_just_leaves_the_edit_mode(self):
        window, provider, project_id = self.with_post(SHORT)
        self.start_edit(window)
        QTest.keyClick(window, Qt.Key_Escape)
        self.settle(4)
        self.assertEqual((window.state.posts.edit_mode, window.dialog.is_open), ("", False))
        self.assertIsNotNone(self.ui(window).preview)
        self.assertIsNotNone(self.ui(window).edit_button)

    def test_escape_with_changes_asks_three_ways_with_save_focused_and_stay_on_escape_again(self):
        window, provider, project_id, card = self.dirty_edit()
        QTest.keyClick(window, Qt.Key_Escape)
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        names = [button.text() for button in window.dialog.findChildren(QAbstractButton) if button.property("focus_key") and str(button.property("focus_key")).startswith("dialog-")]
        self.assertEqual(names, [T["post_edit_choice_save"], T["post_edit_choice_leave"], T["post_edit_choice_stay"]])
        self.assertTrue(self.dialog_key(window, "save").hasFocus() or window.dialog_default is self.dialog_key(window, "save"), "처음 포커스는 저장")
        self.assertEqual(self.dialog_key(window, "discard").property("kind"), "danger")
        self.assertIn(T["post_edit_leave_body"], [label.plain_text() for label in window.dialog.findChildren(UI.Label)] + [window.dialog.findChild(UI.DialogBody).plain_text()])
        QTest.keyClick(window, Qt.Key_Escape)
        self.settle(4)
        self.assertEqual((window.dialog.is_open, window.state.posts.edit_mode, window._post_edit_card().body_text().startswith("고친 글.")), (False, "editing", True), "Esc 는 계속 고치기")
        self.assertFalse(window.state.posts.edit_ask)

    def test_the_stay_button_keeps_everything_and_the_discard_button_forgets_the_edit(self):
        window, provider, project_id, card = self.dirty_edit()
        window.post_edit_cancel()
        self.settle(4)
        self.dialog_key(window, "stay").click()
        self.settle(4)
        self.assertEqual((window.state.posts.edit_mode, window.dialog.is_open), ("editing", False))
        window.post_edit_cancel()
        self.settle(4)
        self.dialog_key(window, "discard").click()
        self.settle(6)
        self.assertEqual((window.state.posts.edit_mode, provider.projects[project_id].revision, provider.projects[project_id].source_content), ("", 1, SHORT), "저장 안 하고 나가면 글은 그대로다")
        self.assertIn("원래 제목", self.labels(window.screen_widget))
        self.assertIsNotNone(self.ui(window).preview)

    def test_the_save_button_of_the_dialog_saves_and_leaves(self):
        window, provider, project_id, card = self.dirty_edit()
        window.post_edit_cancel()
        self.settle(4)
        self.dialog_key(window, "save").click()
        self.wait_write(window)
        self.assertEqual((provider.projects[project_id].revision, window.state.posts.edit_mode), (2, ""))
        self.assertTrue(provider.projects[project_id].source_content.startswith("고친 글. "))

    def test_the_back_button_asks_too_and_a_save_through_it_ends_on_the_list(self):
        window, provider, project_id, card = self.dirty_edit()
        self.ui(window).back_button.click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        self.assertEqual((window.state.posts.open_id, window.state.posts.edit_mode), (project_id, "editing"), "묻는 동안 아무것도 닫지 않는다")
        self.dialog_key(window, "save").click()
        self.wait_write(window)
        self.settle(6)
        self.assertEqual((window.state.posts.open_id, self.ui(window).list_card is not None), (None, True))
        self.assertEqual(provider.projects[project_id].revision, 2)

    def test_the_back_button_with_nothing_changed_goes_straight_to_the_list(self):
        window, provider, project_id = self.with_post(SHORT)
        self.start_edit(window)
        self.ui(window).back_button.click()
        self.settle(6)
        self.assertEqual((window.state.posts.open_id, window.state.posts.edit_mode, window.dialog.is_open), (None, "", False))

    def test_another_menu_asks_and_stay_keeps_the_page_and_discard_goes_there(self):
        window, provider, project_id, card = self.dirty_edit()
        def home_tab():
            next(button for button in window.scroll.widget().findChildren(QAbstractButton) if button.property("focus_key") == "tab:home").click()      # 오늘 할 일의 홈 탭으로 간다(D-1185)
        home_tab()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(window.state.page, "posts")
        self.assertTrue(window.nav_buttons["today"].isChecked(), "막힌 이동에서 누른 메뉴가 눌린 채 남지 않는다 — 글 검토는 오늘 할 일 메뉴다(D-1185)")
        self.dialog_key(window, "stay").click()
        self.settle(4)
        self.assertEqual((window.state.page, window.state.posts.edit_mode), ("posts", "editing"))
        home_tab()
        self.settle(4)
        self.dialog_key(window, "discard").click()
        self.settle(6)
        self.assertEqual((window.state.page, window.state.posts.edit_mode), ("home", ""))
        self.assertEqual(provider.projects[project_id].source_content, SHORT)

    def test_another_menu_with_nothing_changed_goes_without_asking(self):
        window, provider, project_id = self.with_post(SHORT)
        self.start_edit(window)
        next(button for button in window.scroll.widget().findChildren(QAbstractButton) if button.property("focus_key") == "tab:home").click()      # 오늘 할 일의 홈 탭(D-1185)
        self.settle(6)
        self.assertEqual((window.state.page, window.dialog.is_open), ("home", False))

    def test_closing_the_window_asks_and_stay_keeps_the_window_open(self):
        window, provider, project_id, card = self.dirty_edit()
        window.close()
        self.settle(4)
        self.assertTrue(window.isVisible())
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(self.dialog_key(window, "discard").text(), T["post_edit_choice_close"])
        self.dialog_key(window, "stay").click()
        self.settle(4)
        self.assertTrue(window.isVisible())
        self.assertEqual(window._post_edit_card().body_text().startswith("고친 글."), True)
        window.state.posts.edit_discard()                                                    # 시험이 끝날 때 창을 닫는 길이 다시 묻지 않게

    def test_the_cancel_button_while_saving_does_nothing(self):
        window, provider, project_id = self.with_post(SHORT)
        card = self.start_edit(window)
        card.body_input.insertPlainText("저장 중. ")
        self.settle(3)
        release, started = self.hold_calls(provider, "edit_post")                            # 저장이 도는 동안을 신호로 붙잡는다(`delay` 는 PC 부하가 `settle` 보다 길어지면 저장이 먼저 끝나 카드가 사라져 시험이 빨개졌다)
        card.save_button.click()
        self.wait_for(lambda: window.state.posts.busy)
        self.wait_for(started.is_set)
        self.settle(4)
        busy_card = window._post_edit_card()
        self.assertTrue(busy_card.body_input.isReadOnly() and busy_card.title_input.isReadOnly())
        self.assertFalse(busy_card.cancel_button.isEnabled())
        self.assertEqual(window.post_edit_cancel(), "busy")
        release.set()
        self.wait_write(window)


class PostEditFixAndCopyQtTest(Base):
    def test_the_fix_button_under_a_length_block_opens_the_editor_at_the_end_of_the_text(self):
        window, provider, project_id = self.with_post(SHORT)
        self.pages_review(window)
        gates = [frame for frame in window.screen_widget.findChildren(QWidget) if frame.property("post_part") == "section:gates"][0]
        self.assertEqual(gates.badge.text(), T["post_badge_block"])
        fix = gates.fix_button
        self.assertEqual((fix.text(), fix.property("kind"), fix.property("focus_key")), (T["post_edit_fix"], "secondary", "post:fix:gates"))
        self.assertIn(post_rules.gate_sentence_fixed("LEN_BODY", "post_fix_edit"), self.labels(gates))
        fix.click()
        self.wait_for(lambda: window.state.posts.edit_mode == "editing")
        self.settle(8)
        card = window._post_edit_card()
        self.assertEqual(card.body_input.textCursor().position(), len(SHORT))
        self.assertRegex(card.amount.plain_text(), r"한글 \d+자 · 1,000자까지 [\d,]+자 남았어요")

    def test_a_post_that_went_outside_shows_no_fix_button_and_the_sentence_points_to_the_copy(self):
        window, provider, project_id = self.with_post(SHORT)
        self.pages_review(window)
        provider.projects[project_id].variants[posts.NAVER_B].status = st.PUBLISHED_MANUAL
        window.post_reload_detail()
        self.wait_for(lambda: window.state.posts.detail.platform(posts.NAVER_B).status == st.PUBLISHED_MANUAL)
        self.settle(8)
        gates = [frame for frame in window.screen_widget.findChildren(QWidget) if frame.property("post_part") == "section:gates"][0]
        self.assertFalse(hasattr(gates, "fix_button"))
        self.assertTrue([line for line in self.labels(gates) if line.endswith(T["post_fix_copy"])])

    def test_the_copy_button_opens_the_import_dialog_filled_with_the_title_and_the_body(self):
        window, provider, project_id = self.with_post(LONG, title="올라간 글")
        provider.projects[project_id].variants[posts.PAGES].status = st.PUSHED
        window.post_reload_detail()
        self.wait_for(lambda: window.state.posts.detail.platform(posts.PAGES).status == st.PUSHED)
        window.reload_posts()
        self.wait_for(lambda: not window.state.posts.loading)
        self.settle(8)
        self.ui(window).copy_button.click()
        self.wait_for(lambda: window.dialog.is_open)
        self.settle(8)
        form = window.post_import_form
        self.assertIsNotNone(form)
        self.assertEqual((form.title_text(), form.body_text()), ("올라간 글", LONG))
        shown = [label.plain_text() for label in window.dialog.findChildren(UI.Label)]
        self.assertIn(T["post_copy_new_note"], shown)
        self.assertIn(T["post_im_same_title_one"].format(status="GitHub Pages: 올림(공개 확인 전)"), shown)
        self.assertTrue(form.start_button.isEnabled(), "같은 제목이어도 막지 않는다")
        form.body_input.insertPlainText("고친 부분. ")
        form.start_button.click()
        self.wait_write(window)
        self.assertEqual(len(provider.projects), 2, "새 글이 하나 더 생겼다")
        self.assertEqual(provider.projects[project_id].variants[posts.PAGES].status, st.PUSHED)
        self.assertEqual(provider.projects[project_id].revision, 1, "원래 글은 그대로다")

    def test_the_import_dialog_shows_the_same_title_line_for_any_import_and_never_blocks(self):
        window, provider, project_id = self.with_post(SHORT, title="겹치는 제목")
        window.post_close()
        self.settle(6)
        window.post_import()
        self.settle(4)
        form = window.post_import_form
        form.title_input.setText("새 제목")
        self.settle(3)
        self.assertFalse(form.same_note.isVisible())
        form.title_input.setText("  겹치는   제목 ")
        form.body_input.setPlainText("본문이에요")
        self.settle(3)
        self.assertTrue(form.same_note.isVisible())
        self.assertEqual(form.same_note.plain_text(), T["post_im_same_title_one"].format(status=T["post_row_none"]))
        self.assertTrue(form.start_button.isEnabled())


class PostEditLayoutTest(Base):
    def test_the_edit_card_has_no_horizontal_scroll_and_keeps_every_control_reachable_at_six_sizes(self):
        for size in SIZES:
            with self.subTest(size=size):
                window, provider, project_id = self.with_post(LONG)
                window.resize(*size)
                self.settle(6)
                card = self.start_edit(window)
                self.settle(6)
                self.assertEqual(window.scroll.horizontalScrollBar().maximum(), 0, f"{size}: 가로 스크롤이 생겼다")
                for control in (card.title_input, card.body_input, card.save_button, card.cancel_button, card.reset_button):
                    self.assertTrue(control.isVisibleTo(window))
                    self.assertGreaterEqual(control.width(), 20)
                for button in (card.save_button, card.cancel_button, card.reset_button):
                    self.assertGreaterEqual(button.height(), 36, "누르는 칸 36px 이상")
                window.close()

    def test_every_control_in_the_card_has_an_accessible_name_and_the_tab_order_follows_the_screen(self):
        window, provider, project_id = self.with_post(SHORT)
        card = self.start_edit(window)
        for widget in (card.title_input, card.body_input, card.save_button, card.cancel_button, card.reset_button):
            self.assertTrue(widget.accessibleName(), type(widget).__name__)
        card.title_input.setFocus()
        order, probe = [], card.title_input
        for _ in range(4):
            probe = probe.nextInFocusChain()
            while probe.focusPolicy() == Qt.NoFocus or not probe.isVisibleTo(window) or not probe.isEnabled():
                probe = probe.nextInFocusChain()
            order.append(probe)
        self.assertEqual(order[0], card.body_input, "제목 다음은 본문")


class PostEditOperatorPathQtTest(Base):
    """운영자 경로를 화면으로 끝까지 — 실제 서비스(임시 폴더·가짜 백엔드). 점검자가 짚은 순서 그대로 누른다."""

    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = support.make_ctx(self.tmp.name, repo="")
        self.provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: self.ctx)

    def test_import_review_blocked_fix_longer_amount_save_review_again_without_importing_twice(self):
        self.run_path(False)

    def test_the_same_road_in_the_open_world_where_pages_publishing_is_allowed(self):
        """켠 세계(Pages 올리기가 열린 판)에서도 같은 길이 같게 돈다 — 고치기 길은 올리기 스위치와 상관없다(시험 도우미가 소스 상수를 임시로만 연다)."""
        self.run_path(True)

    def run_path(self, opened):
        import capability_support as cs
        from chanceblog_desktop.service import projects
        if opened:
            cs.external_write_on()
            self.addCleanup(cs.external_write_off)
        window = self.make(self.provider)
        # ① 글 가져오기 — 본문 264자
        window.post_import()
        self.settle(6)
        form = window.post_import_form
        form.title_input.setText("시험 글 하나")
        form.body_input.setPlainText(OPERATOR_BODY)
        form.start_button.click()
        self.wait_write(window)
        self.assertEqual((len(OPERATOR_BODY), len(projects.list_projects(self.ctx))), (264, 1))
        # ② 검토 시작 — 분량이 모자라 막힌다
        self.pages_review(window, category="생활정보")
        gates = [frame for frame in window.screen_widget.findChildren(QWidget) if frame.property("post_part") == "section:gates"][0]
        self.assertEqual(gates.badge.text(), T["post_badge_block"])
        self.assertFalse(self.ui(window).review.buttons["approve"].isEnabled())
        self.assertTrue([line for line in self.labels(gates) if line.endswith(T["post_fix_edit"])], "안내가 '이 글 고치기' 를 가리킨다")
        # ③ 이 글 고치기 — 분량 줄이 남은 글자 수를 말한다
        gates.fix_button.click()
        self.wait_for(lambda: window.state.posts.edit_mode == "editing")
        self.settle(10)
        card = window._post_edit_card()
        self.assertEqual(card.body_text(), OPERATOR_BODY)
        self.assertEqual(card.amount.plain_text(), "한글 204자 · 1,000자까지 796자 남았어요")
        # ④ 본문을 늘린다 — 줄이 채웠다고 바뀐다
        card.body_input.moveCursor(QTextCursor.End)
        card.body_input.insertPlainText(NL * 2 + support.ko_text(1100))
        self.settle(4)
        self.assertTrue(card.amount.plain_text().endswith("1,000자 기준을 채웠어요"), card.amount.plain_text())
        # ⑤ 저장 — 검토 중이던 Pages 가 되돌아가므로 확인창이 먼저다
        card.save_button.click()
        self.settle(6)
        self.assertTrue(window.dialog.is_open)
        self.dialog_buttons(window)[T["post_edit_save_ok"]].click()
        self.wait_write(window)
        shown = self.labels(window.screen_widget)
        self.assertIn(T["post_edit_done"].format(before=1, after=2) + T["post_edit_done_review"], shown)
        project_id = window.state.posts.open_id
        self.assertEqual(support.status_of(self.ctx, project_id), st.DRAFT_GENERATED)
        self.assertEqual(projects.show_project(self.ctx, project_id).revision, 2)
        # ⑥ 다시 검토 — 막힘이 없고 승인할 수 있다(Pages 값은 이 앱을 연 동안 기억하고 있다)
        self.buttons(window.screen_widget)[T["post_review_again"] if T["post_review_again"] in self.buttons(window.screen_widget) else T["post_review_start"]].click()
        self.settle(6)
        form = window.post_pages_form
        self.assertEqual(form.inputs["category"].text(), "생활정보", "지난번에 쓴 값이 채워져 있다")
        form.inputs["image_url"].setText(RAW_FIELDS["image_url"])
        form.start_button.click()
        self.wait_write(window)
        review = self.ui(window).review
        self.assertTrue(review.buttons["approve"].isEnabled())
        self.assertEqual(len(projects.list_projects(self.ctx)), 1, "같은 제목으로 다시 가져오지 않았다")


class PostEditWorldsTest(Base):
    """꺼진 세계(스위치 모두 꺼짐 — 지금 판)와 켠 세계(Pages 올리기가 열린 판)에서 같은 글 길이 같게 돈다: 고치는 동안 올리기 구역은 그려지지 않고, 저장하면 승인이 풀려 구역이 사라지며, 올라간 글에는 복제만 있다.
    켠 세계는 시험 도우미(`capability_support.external_write_on`)가 소스 상수를 임시로만 연다(끝나면 되돌리고 어댑터 등록부도 비운다)."""

    def world(self, opened):
        import capability_support as cs
        if opened:
            cs.external_write_on()
            self.addCleanup(cs.external_write_off)
        self.assertEqual(open_pages(), opened)

    def areas(self, window):
        return [widget for widget in window.screen_widget.findChildren(QWidget) if str(widget.property("pages_part") or "").startswith("area:")]

    def approved(self, window):
        self.pages_review(window)
        self.buttons(window.screen_widget)[T["post_approve"]].click()
        self.settle(4)
        self.dialog_buttons(window)[T["post_confirm_ok"]].click()
        self.wait_write(window)
        self.assertEqual(window.state.posts.detail.platform(posts.PAGES).status, st.APPROVED)

    def run_world(self, opened):
        self.world(opened)
        window, provider, project_id = self.with_post(LONG)
        self.approved(window)
        self.assertEqual([widget.property("pages_part") for widget in self.areas(window)], ["area:APPROVED"], "승인된 글에는 올리기 구역이 있다(닫힌 판은 '꺼져 있어요' 한 줄, 열린 판은 단추)")
        publish_button = T["pg_btn_publish"] in self.buttons(window.screen_widget)
        self.assertEqual(publish_button, opened, "열린 판에서만 올리기 단추가 있다")
        card = self.start_edit(window)
        self.assertEqual(self.areas(window), [], "고치는 동안 올리기 구역은 그려지지 않는다")
        self.assertNotIn(T["pg_btn_publish"], self.buttons(window.screen_widget))
        card.body_input.insertPlainText("더. ")
        self.settle(3)
        card.save_button.click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open, "승인한 글을 고치면 승인이 풀린다고 먼저 묻는다")
        self.assertEqual(self.dialog_key(window, "ok").text(), T["post_edit_save_ok"])
        self.assertIn(T["post_edit_save_title_approved"], [label.plain_text() for label in window.dialog.findChildren(UI.Label)])
        self.dialog_buttons(window)[T["post_edit_save_ok"]].click()
        self.wait_write(window)
        self.assertEqual(self.areas(window), [], "승인이 풀렸으니 올리기 구역도 없다")
        self.assertEqual(window.state.posts.detail.platform(posts.PAGES).status, st.DRAFT_GENERATED)
        self.assertIn(T["post_edit_done"].format(before=1, after=2) + T["post_edit_done_approved"], self.labels(window.screen_widget))

    def test_the_approved_post_road_is_the_same_in_the_closed_world(self):
        self.run_world(False)

    def test_the_approved_post_road_is_the_same_in_the_open_world(self):
        self.run_world(True)

    def run_pending(self, opened):
        self.world(opened)
        window, provider, project_id = self.with_post(LONG)
        provider.projects[project_id].variants[posts.PAGES].status = st.MERGE_PENDING
        provider.projects[project_id].variants[posts.PAGES].remote_id = "desktop/post-20261102-103012-0a1b2c3d@" + "c" * 40
        window.post_reload_detail()
        self.wait_for(lambda: window.state.posts.detail.platform(posts.PAGES).status == st.MERGE_PENDING)
        self.settle(8)
        self.assertIsNone(self.ui(window).edit_button)
        self.assertIsNotNone(self.ui(window).copy_button)
        self.assertEqual([widget.property("pages_part") for widget in self.areas(window)], ["area:MERGE_PENDING"], "병합 기다리는 글의 구역은 그대로다(고치기 갈래가 건드리지 않는다)")
        self.assertEqual(window.post_edit_open(), "locked")
        self.assertEqual(window.state.posts.edit_mode, "")

    def test_a_merge_pending_post_has_only_the_copy_button_in_the_closed_world(self):
        self.run_pending(False)

    def test_a_merge_pending_post_has_only_the_copy_button_in_the_open_world(self):
        self.run_pending(True)


class PostEditFixSentenceScreenQtTest(Base):
    """F1 — 문장이 가리키는 단추 이름은 **그 문장이 뜨는 화면에 실제로 있다**(글자표 안 글자만 보지 않는다). 올리기 실패 문장 다섯이 `이 글 고치기` 를 가리켰는데 그 문장이 뜨는 승인된 글 화면에는
    제목 줄의 `글 고치기` 만 있었다(`이 글 고치기` 는 막힘 카드 안에만 있다)."""

    FIVE = ("pg_fail_check_failed", "pg_fail_secret", "bg_fail_check", "bg_fail_secret", "bg_fail_secret_plain")

    def names(self, window):
        return set(self.buttons(window.screen_widget))

    def quoted(self, key):
        found = re.findall(r"'([^']+)'", T[key])
        self.assertTrue(found, f"{key}: 가리키는 단추 이름이 따옴표 안에 있다")
        return found

    def approve(self, window):
        self.pages_review(window)
        self.buttons(window.screen_widget)[T["post_approve"]].click()
        self.settle(4)
        self.dialog_buttons(window)[T["post_confirm_ok"]].click()
        self.wait_write(window)
        self.assertEqual(window.state.posts.detail.platform(posts.PAGES).status, st.APPROVED)

    def test_the_five_upload_failure_sentences_name_a_button_that_is_on_the_approved_post_screen(self):
        window, provider, project_id = self.with_post(LONG)
        self.approve(window)
        names = self.names(window)
        self.assertIn(T["post_edit_open"], names, "승인된 글의 제목 줄에는 `글 고치기` 가 있다")
        self.assertNotIn(T["post_edit_fix"], names, "`이 글 고치기` 는 막힘 카드 안에만 있다 — 승인된 글 화면에는 없다")
        for key in self.FIVE:
            with self.subTest(key=key):
                for name in self.quoted(key):
                    self.assertIn(name, names, f"{key} 이 가리키는 `{name}` 단추가 이 화면에 없다")

    def test_the_same_sentences_and_the_card_sentence_name_buttons_that_are_on_the_blocked_card_screen(self):
        window, provider, project_id = self.with_post(SHORT)
        self.pages_review(window)
        names = self.names(window)
        gates = [frame for frame in window.screen_widget.findChildren(QWidget) if frame.property("post_part") == "section:gates"][0]
        self.assertEqual(gates.badge.text(), T["post_badge_block"])
        self.assertTrue({T["post_edit_open"], T["post_edit_fix"]} <= names, "막힘 카드 화면에는 제목 줄의 `글 고치기` 와 카드 안의 `이 글 고치기` 가 둘 다 있다")
        self.assertTrue([line for line in self.labels(gates) if line.endswith(T["post_fix_edit"])])
        for key in ("post_fix_edit",) + self.FIVE:
            with self.subTest(key=key):
                for name in self.quoted(key):
                    self.assertIn(name, names, f"{key} 이 가리키는 `{name}` 단추가 이 화면에 없다")

    def test_the_two_pages_sentences_shown_after_a_failed_upload_name_a_button_on_that_very_screen(self):
        """실제 화면에서: 승인된 글을 `GitHub 에 올리기` 로 올리다 발행 전 검사·키 모양에 걸리면 그 실패 문장이 올리기 구역에 뜬다 — 그 화면의 단추로 문장이 가리키는 이름을 찾는다."""
        import test_ui_qt_pages as pages_qt
        from chanceblog_desktop.ui.core.pages import PagesFailure
        for key, code in (("pg_fail_check_failed", "CHECK_FAILED"), ("pg_fail_secret", "SECRET_IN_TEXT_BLOCKED")):
            with self.subTest(key=key):
                provider = post_fake.FakePostsProvider("empty")
                project_id = pages_qt.make_post(provider, st.APPROVED)
                pages = pages_qt.LinkedPages(provider, connected=True)
                pages.titles[project_id] = "올릴 글"
                pages.fail["publish"] = PagesFailure(T[key], code=code, kind="fix_post")
                window = shell_module.AppShell(services.FakeHomeProvider(), posts=provider, pages=pages, folder_picker=lambda parent, title: pages_qt.PICKED, clipboard=lambda value: True, autoload=False)
                window.state.pages.read_open = lambda: pages_qt.ALL_OPEN
                window.resize(1366, 768)
                window.show()
                self.addCleanup(window.close)
                self.settle()
                window.activateWindow()
                window.go("posts")
                self.wait_for(lambda: window.state.posts.state != "loading" and not window.state.posts.loading)
                self.wait_for(lambda: window.state.pages.conn_state == "ready")
                window.post_open(project_id)
                self.wait_for(lambda: window.state.posts.detail_state == "normal")
                window.render()
                self.settle(8)
                area = [widget for widget in window.screen_widget.findChildren(QWidget) if str(widget.property("pages_part") or "").startswith("area:")][0]
                area.buttons["publish"].click()
                self.wait_for(lambda: window.dialog.is_open)
                self.dialog_buttons(window)[T["pg_pub_ok"]].click()
                self.wait_for(lambda: not window.state.pages.busy and window.state.pages.pending is None and not window.state.pages.planning and not window.state.posts.loading)
                self.settle(10)
                self.assertIn(T[key], self.labels(window.screen_widget), "그 실패 문장이 올리기 구역에 보인다")
                names = self.names(window)
                for name in self.quoted(key):
                    self.assertIn(name, names, f"{key} 이 가리키는 `{name}` 단추가 그 문장이 뜬 화면에 없다")


class PostEditRecoverQtTest(Base):
    """M-2 — 고치는 중에 읽기 슬롯(상세를 화면에 올리는 곳)에서 예상 못 한 예외가 나도 **고친 글은 사라지지 않는다**: 오류 화면이 '입력한 내용은 그대로 남아 있어요' 라고 말하므로 사실이어야 한다."""

    def dirty(self, body=LONG, **kwargs):
        window, provider, project_id = self.with_post(body, title="원래 제목", **kwargs)
        card = self.start_edit(window)
        card.title_input.setFocus(Qt.OtherFocusReason)
        card.title_input.end(False)
        QTest.keyClicks(card.title_input, " XY")
        card.body_input.insertPlainText("고친 글. ")
        self.settle(3)
        self.assertTrue(window.state.posts.edit_dirty)
        return window, provider, project_id, (card.title_text(), card.body_text())

    def boom_once(self, window, name):
        calls = []
        original = getattr(window, name)

        def boom(*args):
            calls.append(1)
            setattr(window, name, original)
            raise RuntimeError("시험용 예외")
        setattr(window, name, boom)
        return calls

    def test_a_read_slot_exception_while_editing_keeps_the_typed_text_and_the_retry_brings_the_card_back(self):
        window, provider, project_id, typed = self.dirty()
        calls = self.boom_once(window, "_show_post_detail_loaded")
        window.post_reload_detail()
        self.wait_for(lambda: bool(calls), 10)
        self.settle(8)
        controller = window.state.posts
        self.assertEqual((controller.edit_mode, (controller.edit_title, controller.edit_body), controller.edit_dirty, controller.open_id), ("editing", typed, True, project_id), "고친 글을 컨트롤러가 그대로 쥐고 있다")
        self.assertIsNone(window._post_edit_card(), "편집 카드는 오류 화면에 가려져 있다")
        shown = self.labels(window.screen_widget)
        self.assertIn(T["job_failed"], shown, "오류 화면의 문장('입력한 내용은 그대로 남아 있어요')이 이제 사실이다")
        self.assertIn(T["post_retry"], self.buttons(window.screen_widget))
        self.assertEqual(self.errors, [], "예외는 복구 길이 받았다(화면 슬롯 밖으로 새지 않았다)")
        self.buttons(window.screen_widget)[T["post_retry"]].click()
        self.wait_for(lambda: window.state.posts.detail_state == "normal" and window._post_edit_card() is not None, 20)
        self.settle(6)
        card = window._post_edit_card()
        self.assertEqual((card.title_text(), card.body_text()), typed, "다시 읽으면 편집 카드와 친 글이 돌아온다")
        self.assertTrue(card.save_button.isEnabled())
        self.assertEqual(provider.calls.count("edit_post"), 0, "아무것도 저장하지 않았다")

    def test_a_read_slot_exception_while_editing_nothing_closes_the_edit_as_before(self):
        window, provider, project_id = self.with_post(LONG)
        self.start_edit(window)
        calls = self.boom_once(window, "_show_post_detail_loaded")
        window.post_reload_detail()
        self.wait_for(lambda: bool(calls), 10)
        self.settle(8)
        self.assertEqual((window.state.posts.edit_mode, window.state.posts.open_id), ("", None), "고친 곳이 없으면 잃을 글이 없다 — 글과 함께 닫힌다")
        self.assertIsNone(window._post_edit_card())


class PostEditHiddenCardQtTest(Base):
    """R-3·R-1 — 편집 카드가 화면에서 숨은 동안(고치는 중 글 읽기가 실패해 오류 카드가 보인다) `저장` 은 이유를 한 줄로 말한다. 그리고 확인창이 떠 있는 동안 가려진 `저장` 이 눌려도 저장하지 않는다."""

    NOTICE = T["post_edit_no_card"].format(retry=T["post_retry"])

    def dirty(self, body=LONG, reviewed=False, **kwargs):
        window, provider, project_id = self.with_post(body, title="원래 제목", **kwargs)
        if reviewed:
            self.pages_review(window)
        card = self.start_edit(window)
        card.body_input.insertPlainText("고친 글. ")
        self.settle(3)
        return window, provider, project_id, (card.title_text(), card.body_text())

    def hide_the_card(self, window, provider):
        provider.fail = {"load_post": posts.PostFailure("읽을 수 없어요", kind="offline")}
        window.post_reload_detail()
        self.wait_for(lambda: not window.state.posts.busy and window.state.posts.detail_state == "error", 20)
        self.settle(6)
        self.assertIsNone(window._post_edit_card(), "편집 카드가 화면에 없다")
        self.assertEqual(window.state.posts.edit_mode, "editing")

    def toast(self, window):
        return window.toast.text() if window.toast.isVisible() else None

    def test_the_three_way_save_choice_says_why_it_cannot_save_and_that_the_move_did_not_happen(self):
        window, provider, project_id, typed = self.dirty()
        self.hide_the_card(window, provider)
        window.nav_buttons["today"].click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open, "고친 곳이 있으니 다른 메뉴로 가려면 묻는다")
        self.dialog_key(window, "save").click()
        self.settle(6)
        self.assertEqual((window.dialog.is_open, window.state.page, window.state.posts.edit_mode, provider.calls.count("edit_post")), (False, "posts", "editing", 0), "저장도 이동도 하지 않았다")
        self.assertEqual(self.toast(window), self.NOTICE + T["post_edit_no_card_after"], "이유와 '이어서 하려던 일도 하지 않았다' 를 말한다")
        provider.fail = {}
        self.buttons(window.screen_widget)[T["post_retry"]].click()
        self.wait_for(lambda: window._post_edit_card() is not None, 20)
        self.settle(6)
        card = window._post_edit_card()
        self.assertEqual((card.title_text(), card.body_text()), typed, "고친 글은 그대로 남아 있었다")
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.wait_write(window)
        self.assertEqual((provider.calls.count("edit_post"), provider.projects[project_id].revision), (1, 2), "카드가 돌아오면 같은 저장이 된다")

    def test_the_close_window_path_with_the_card_hidden_keeps_the_window_open_and_says_why(self):
        window, provider, project_id, typed = self.dirty()
        self.hide_the_card(window, provider)
        closed = window.close()
        self.settle(4)
        self.assertFalse(closed)
        self.assertTrue(window.dialog.is_open and window.isVisible())
        self.dialog_key(window, "save").click()
        self.settle(6)
        self.assertEqual((window.isVisible(), window.dialog.is_open, provider.calls.count("edit_post"), window.state.posts.edit_mode), (True, False, 0, "editing"), "창은 닫히지 않았고 저장도 하지 않았다")
        self.assertEqual(self.toast(window), self.NOTICE + T["post_edit_no_card_after"])

    def test_ctrl_s_with_the_card_hidden_is_handled_and_says_why(self):
        window, provider, project_id, typed = self.dirty()
        self.hide_the_card(window, provider)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.settle(4)
        self.assertEqual((window.dialog.is_open, provider.calls.count("edit_post"), window.state.posts.edit_mode), (False, 0, "editing"))
        self.assertEqual(self.toast(window), self.NOTICE, "이어서 하려던 일이 없으니 그 말은 붙지 않는다")

    def test_a_covered_save_button_pressed_while_the_three_way_dialog_is_open_saves_nothing(self):
        """R-1 — 접근성 동작으로는 확인창 뒤의 단추도 눌린다(실제 마우스는 scrim 이, 키보드는 포커스 가둠이 막는다). 눌려도 저장 확인을 건너뛰고 저장하지 않고, 확인창은 그대로 남는다."""
        for reviewed in (True, False):
            with self.subTest(reviewed=reviewed):
                window, provider, project_id, typed = self.dirty(SHORT, reviewed=reviewed)
                card = window._post_edit_card()
                window.nav_buttons["today"].click()
                self.settle(4)
                self.assertTrue(window.dialog.is_open)
                title = [label.plain_text() for label in window.dialog.findChildren(UI.Label)][0]
                card.save_button.click()
                self.settle(4)
                self.assertEqual((provider.calls.count("edit_post"), provider.projects[project_id].revision, window.state.posts.edit_confirm), (0, 1, None))
                self.assertTrue(window.dialog.is_open and [label.plain_text() for label in window.dialog.findChildren(UI.Label)][0] == title, "처음의 세 갈래 확인창이 그대로 열려 있다")
                self.dialog_key(window, "stay").click()
                self.settle(3)
                self.assertEqual((window.dialog.is_open, window.state.posts.edit_mode), (False, "editing"))

    def test_a_covered_save_button_pressed_while_the_save_confirmation_is_open_does_not_skip_it_either(self):
        window, provider, project_id, typed = self.dirty(SHORT, reviewed=True)
        card = window._post_edit_card()
        card.save_button.click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open, "검토 중인 글의 저장은 확인창이 먼저다")
        mark = window.state.posts.edit_confirm
        self.assertIsNotNone(mark)
        card.save_button.click()
        self.settle(4)
        self.assertEqual((provider.calls.count("edit_post"), window.state.posts.edit_confirm, window.dialog.is_open), (0, mark, True), "열려 있는 확인창이 그대로고 확인 표시도 그대로다")
        self.dialog_buttons(window)[T["post_edit_save_ok"]].click()
        self.wait_write(window)
        self.assertEqual((provider.calls.count("edit_post"), provider.projects[project_id].revision), (1, 2), "확인창의 `저장` 으로는 한 번 저장된다")


class PostEditReadBackQtTest(Base):
    """R1·R-2 — '고친 곳' 의 기준은 **칸에서 다시 읽은 글**이고, 제목은 앞뒤 공백을 뗀 글로 견준다(본문은 떼지 않는다). 평문 칸은 글을 조금 바꿔 돌려준다(줄바꿈이 아닌 공백 글자는 공백으로·줄 구분 글자는 줄바꿈으로·
    맨 앞의 보이지 않는 글자는 없앤다) — 한 글자도 안 쳤는데 '고친 곳 있음' 이 되어 저장 단추가 켜지고 저장하면 새 판이 오르던 길을 막는다."""

    ODD = "\ufeff줄 구분\u2028글자와\u2029공백\u00a0글자가 든 글이에요.\n\n둘째 줄이에요."

    def test_a_post_the_box_rewrites_starts_clean_and_ctrl_s_saves_nothing_and_asks_nothing(self):
        for reviewed in (False, True):
            with self.subTest(reviewed=reviewed):
                window, provider, project_id = self.with_post(self.ODD, title="원래 제목")
                if reviewed:
                    self.pages_review(window)
                card = self.start_edit(window)
                self.assertNotEqual(card.body_text(), self.ODD, "이 환경의 평문 칸은 글을 조금 바꿔 돌려준다 — 그렇지 않다면 이 시험이 지키는 것이 없다")
                controller = window.state.posts
                self.assertEqual((controller.edit_dirty, card.save_button.isEnabled(), card.reset_button.isEnabled(), card.state.plain_text()), (False, False, False, T["post_edit_state_clean"]))
                QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
                self.settle(4)
                self.assertEqual((provider.calls.count("edit_post"), window.dialog.is_open, provider.projects[project_id].revision), (0, False, 1), "안 쳤으니 저장도 확인창도 없다")
                self.assertTrue(window.toast.isVisible())
                QTest.keyClick(window, Qt.Key_Escape)
                self.settle(4)
                self.assertEqual((window.dialog.is_open, controller.edit_mode), (False, ""), "고친 곳이 없으니 Esc 는 묻지 않고 닫는다")

    def test_a_redraw_with_nothing_typed_keeps_the_read_back_baseline(self):
        window, provider, project_id = self.with_post(self.ODD, title="원래 제목")
        card = self.start_edit(window)
        window.render()
        self.settle(6)
        again = window._post_edit_card()
        self.assertIsNot(again, card)
        self.assertEqual((window.state.posts.edit_dirty, again.save_button.isEnabled()), (False, False))

    def test_one_typed_character_makes_a_change_and_the_saved_text_has_the_box_rewrites_too(self):
        """한 글자만 고쳐도 칸이 돌려주는 글이 저장되므로 다른 곳의 보이지 않는 글자·특수 공백이 조용히 바뀐다 — 알려진 한계(결정 D-1066 에 적었다)."""
        window, provider, project_id = self.with_post(self.ODD, title="원래 제목")
        card = self.start_edit(window)
        card.body_input.moveCursor(QTextCursor.End)
        QTest.keyClicks(card.body_input, " end")
        self.settle(3)
        typed = card.body_text()
        self.assertTrue(window.state.posts.edit_dirty)
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.wait_write(window)
        stored = provider.projects[project_id].source_content
        self.assertEqual((provider.projects[project_id].revision, stored), (2, typed))
        self.assertNotIn("\u00a0", stored)
        self.assertNotIn("\u2028", stored)

    def test_a_title_with_only_a_space_added_is_not_a_change_but_a_newline_in_the_body_is(self):
        window, provider, project_id = self.with_post(SHORT, title="원래 제목")
        card = self.start_edit(window)
        card.title_input.setFocus(Qt.OtherFocusReason)
        card.title_input.end(False)
        QTest.keyClicks(card.title_input, " ")
        self.settle(3)
        controller = window.state.posts
        self.assertEqual((card.title_text(), controller.edit_dirty, card.save_button.isEnabled(), card.state.plain_text()), ("원래 제목 ", False, False, T["post_edit_state_clean"]))
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.settle(4)
        self.assertEqual((provider.calls.count("edit_post"), window.dialog.is_open), (0, False))
        card.body_input.setFocus(Qt.OtherFocusReason)
        card.body_input.moveCursor(QTextCursor.End)
        QTest.keyClick(card.body_input, Qt.Key_Return)
        self.settle(3)
        self.assertEqual((controller.edit_dirty, card.save_button.isEnabled()), (True, True), "본문에 줄바꿈 하나만 더해도 서비스는 새 판으로 본다 — 본문은 떼지 않는다")
        QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
        self.wait_write(window)
        self.assertEqual((provider.projects[project_id].revision, provider.projects[project_id].source_content), (2, SHORT + NL))


def open_pages():
    from chanceblog_desktop.ui.core.open_state import read_open_state
    return read_open_state().pages_push


if __name__ == "__main__":
    unittest.main()
