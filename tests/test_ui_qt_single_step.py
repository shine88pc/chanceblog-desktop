"""단일 스텝 글쓰기·늘 보이는 레퍼런스·설정 한 줄 연결 상태의 Qt 화면 시험(결정 D-1197) — PySide6 가 있을 때만 돈다(창을 띄우지 않는다).

지키는 것:
  1) 글쓰기 화면이 한 화면 안에서 ① 주제·레퍼런스 → ② 초안 작성 → ③ 검토·수정 → ④ 발행으로 이어진다(화면(page)은 늘 drafts).
  2) ① 로 돌아갔다 와도 고친 초안이 유지된다. 참고 URL 은 늘 보이는 레퍼런스 카드에 있고, 적으면 고친 본문을 덮지 않고 끝에 `참고한 자료` 절만 더한다.
  3) `검토로 보내기` 는 대화상자 없이 같은 화면의 ③ 으로 가고, 승인 뒤 ④ 에서 `네이버 글쓰기 열기`가 보인다.
  4) 설정 기본 탭은 연결 상태 한 줄 목록(점·이름·제공처·한 단어 상태·상세)이고 상세는 처음에 접혀 있으며, 900×560 에서도 잘림이 없다.
"""
import datetime
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from test_ui_drafts_core import APPLIANCE, GENERIC, OTHER_CHANNEL, SOFTWARE, STOPPED  # noqa: E402

from chanceblog_desktop.ui.core import candidates as cd, services  # noqa: E402
from chanceblog_desktop.ui.core.clock import FixedClock  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtWidgets import QAbstractButton, QPlainTextEdit, QWidget
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import shell as shell_module
    from chanceblog_desktop.ui.qt.status_parts import StatusRow

NOW = datetime.datetime(2026, 11, 6, 20, 10)


def candidates_with(*extra):
    provider = cd.FakeCandidatesProvider()
    provider.candidates = [*provider.candidates, *extra]
    return provider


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
        self.opened = []

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def make(self, size=(1366, 768)):
        window = shell_module.AppShell(services.FakeHomeProvider(), candidates=candidates_with(GENERIC, SOFTWARE, APPLIANCE, STOPPED, OTHER_CHANNEL), autoload=False,
                                       clock=FixedClock(NOW), clipboard=lambda value: True, url_opener=lambda url: self.opened.append(url) or True)
        window.resize(*size)
        window.show()
        self.addCleanup(lambda: (window.state.drafts.leave(), window.close()))
        self.settle()
        window.go("drafts")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        return window

    def buttons(self, window):
        return {button.property("focus_key"): button for button in window.screen_widget.findChildren(QAbstractButton) if button.property("focus_key")}

    def url_field(self, window):
        found = [edit for edit in window.screen_widget.findChildren(QPlainTextEdit) if edit.property("focus_key") == "drf-field:urls"]
        self.assertEqual(len(found), 1, "참고 URL 칸이 하나 보인다")
        return found[0]

    def to_draft(self, window):
        row = window.state.candidates.rows()[0]
        window.cand_open(row.candidate.candidate_id)
        self.settle(3)
        button = self.buttons(window)["write:make-draft"]
        self.assertTrue(button.isEnabled())
        button.click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.drafts.state == "normal" and not window.state.drafts.busy, 15))
        self.settle(4)

    def to_review(self, window):
        self.to_draft(window)
        self.buttons(window)["act:bridge"].click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.write_step == 3 and window.state.posts.open_id is not None
                                                and window.state.posts.detail_state == "normal" and not window.state.posts.busy, 15))
        self.settle(4)

    def approve(self, window):
        window.post_review(window.state.posts.platform)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.posts.review is not None and not window.state.posts.busy, 15))
        self.settle(3)
        window.post_approve()
        self.settle(2)
        ok = [button for button in window.dialog.findChildren(QAbstractButton) if button.property("focus_key") == "dialog-ok"]
        self.assertEqual(len(ok), 1)
        ok[0].click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.write_step == 4 and not window.state.posts.busy, 15))
        self.settle(4)


class SingleStepFlowTest(Base):
    def test_step_one_shows_reference_card_with_url_field_without_expanding_anything(self):
        window = self.make()
        self.assertEqual((window.state.page, window.state.write_step), ("drafts", 1))
        chips = {index: chip for index, chip in self.buttons(window).items() if str(index).startswith("wstep:")}
        self.assertEqual(sorted(chips), ["wstep:1", "wstep:2", "wstep:3", "wstep:4"])
        self.assertTrue(chips["wstep:1"].isEnabled())
        self.assertFalse(chips["wstep:2"].isEnabled())
        self.assertTrue(self.url_field(window).isVisibleTo(window.screen_widget), "참고 URL 칸이 접힘 없이 보인다")
        pick = window.state.drafts_view()["topics_pick"]
        self.assertIsNotNone(pick, "목록이 열리면 첫 후보가 골라져 있다")
        self.assertEqual(self.buttons(window)["write:make-draft"].isEnabled(), bool(pick["enabled"]))
        self.assertEqual(self.buttons(window)["write:make-draft"].text(), "이 주제로 초안 만들기")

    def test_steps_flow_in_the_same_screen_and_edits_are_kept_when_going_back(self):
        window = self.make()
        self.to_draft(window)
        self.assertEqual((window.state.page, window.state.write_step), ("drafts", 2))
        ui = window.screen_widget.drf_ui
        self.assertTrue(ui.reference.isVisibleTo(window.screen_widget), "레퍼런스 카드가 ② 에서도 늘 보인다")
        self.assertEqual(window.state.drafts.view()["normal"]["options"]["open"], False, "만드는 방법 칸은 접힌 채다")
        editor = ui.editor
        editor.setPlainText(editor.toPlainText() + "\n\n내가 고친 문단이에요.")
        self.settle(2)
        edited = window.state.drafts.body
        self.assertIn("내가 고친 문단이에요.", edited)
        # ① 로 돌아갔다가 다시 ② — 같은 화면 안이고 고친 본문이 그대로다
        self.buttons(window)["wstep:1"].click()
        self.settle(4)
        self.assertEqual((window.state.page, window.state.write_step), ("drafts", 1))
        self.assertEqual(window.state.drafts.body, edited)
        self.buttons(window)["wstep:2"].click()
        self.settle(4)
        self.assertEqual((window.state.page, window.state.write_step), ("drafts", 2))
        self.assertIn("내가 고친 문단이에요.", window.screen_widget.drf_ui.editor.toPlainText())

    def test_a_reference_url_typed_at_step_one_is_kept_into_step_two_and_counted_in_review(self):
        window = self.make()
        self.url_field(window).setPlainText("https://example.com/one")
        self.settle(3)
        self.assertEqual(window.state.drafts.fields.get("urls"), "https://example.com/one")
        self.assertFalse(window.screen_widget.write_ui.reference_applied.isVisibleTo(window.screen_widget), "초안이 아직 없으면 반영 안내는 숨긴다")
        self.to_draft(window)
        self.assertEqual(window.state.write_step, 2)
        self.assertEqual(self.url_field(window).toPlainText(), "https://example.com/one", "①에서 적은 참고 URL 이 ② 칸에 그대로 남는다")
        self.assertTrue(window.state.drafts.body.endswith("\n\n참고한 자료\n\nhttps://example.com/one"), "초안 본문 끝 참고한 자료 절에도 반영된다")
        self.assertTrue(window.screen_widget.drf_ui.reference_applied.isVisibleTo(window.screen_widget))
        self.buttons(window)["act:bridge"].click()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.write_step == 3 and window.state.posts.open_id is not None
                                                and window.state.posts.detail_state == "normal" and not window.state.posts.busy, 15))
        self.settle(4)
        info = window.state.drafts_view()["post"]["detail"]["preview"]["info"]
        self.assertIn("출처 1개", info, "③ 미리보기 출처 수가 본문 끝 참고한 자료의 주소 수와 같다")

    def test_reference_url_is_applied_at_once_without_overwriting_the_edited_body(self):
        window = self.make()
        self.to_draft(window)
        editor = window.screen_widget.drf_ui.editor
        editor.setPlainText(editor.toPlainText() + "\n\n내가 고친 문단이에요.")
        self.settle(2)
        edited = window.state.drafts.body
        window.drf_option_edited("urls", "https://example.com/one")
        self.settle(3)
        body = window.state.drafts.body
        self.assertTrue(body.startswith(edited), "고친 본문은 글자 그대로다")
        self.assertEqual(body, edited + "\n\n참고한 자료\n\nhttps://example.com/one")
        self.assertIn("참고한 자료", window.screen_widget.drf_ui.editor.toPlainText())
        self.assertEqual(self.url_field(window).toPlainText(), "https://example.com/one")

    def test_bridge_moves_to_step_three_in_place_then_approval_opens_step_four_with_naver_open(self):
        window = self.make()
        self.to_review(window)
        self.assertEqual((window.state.page, window.state.write_step), ("drafts", 3))
        self.assertEqual(window.state.posts.platform, "naver_a")
        self.assertFalse(window.state.write_step_available(4), "승인 전에는 발행 단계가 열리지 않는다")
        self.assertIsNotNone(window.screen_widget.posts_ui.review)
        self.approve(window)
        self.assertEqual((window.state.page, window.state.write_step), ("drafts", 4))
        self.assertIn("write:open-naver", self.buttons(window))
        self.assertTrue(self.buttons(window)["write:open-naver"].isEnabled())
        self.buttons(window)["write:open-naver"].click()
        self.settle(2)
        self.assertEqual(self.opened, ["https://blog.naver.com/example-blog-a?Redirect=Write"], "주소만 연다 — 자동 발행 없음")
        # 단계 막대에서 ③ 으로 돌아갈 수 있다
        self.buttons(window)["wstep:3"].click()
        self.settle(4)
        self.assertEqual((window.state.page, window.state.write_step), ("drafts", 3))


class SettingsStatusListTest(Base):
    def test_one_line_status_rows_are_uniform_details_collapsed_and_nothing_is_clipped(self):
        for size in ((1366, 768), (900, 560)):
            with self.subTest(size=size):
                window = shell_module.AppShell(services.FakeHomeProvider(), autoload=False, clock=FixedClock(NOW))
                window.resize(*size)
                window.show()
                self.addCleanup(lambda w=window: (w.state.drafts.leave(), w.close()))
                self.settle()
                window.go("settings")
                self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.conn_state == "normal" and not window.state.conn_loading, 10))
                self.settle(6)
                rows = window.screen_widget.findChildren(StatusRow)
                self.assertGreaterEqual(len(rows), 4, "키가 네 개 이상이어도 모두 한 줄 목록에 나온다")
                self.assertEqual(len({row.height() for row in rows}), 1, "줄 높이가 모두 같다")
                for row in rows:
                    self.assertFalse(row.is_open, "상세는 처음에 접혀 있다")
                    self.assertFalse(row.detail.isVisibleTo(window), "접힌 상세 내용은 보이지 않는다")
                    self.assertTrue(row.name.isVisibleTo(window) and row.status.isVisibleTo(window) and row.toggle.isVisibleTo(window))
                page = window.screen_widget
                self.assertEqual(ui_offscreen.find_clipping(page), [], "가로 넘침·글자 잘림이 없다")
                first = rows[0]
                first.toggle.click()
                self.settle(3)
                self.assertTrue(first.is_open and first.detail.isVisibleTo(window), "상세를 펼치면 등록 시각·가린 칸·행동 단추·사용량이 보인다")
                self.assertEqual([row.is_open for row in rows], [True] + [False] * (len(rows) - 1), "펼친 줄만 열린다")
                self.assertTrue(window.state.settings_view()["status"]["summary"])


if __name__ == "__main__":
    unittest.main()
