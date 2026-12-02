"""'GitHub 에 글 올리기'(Pages) 화면의 PySide6 시험 — 창을 화면에 띄우지 않고(offscreen) 설정의 연결 구역·글 상세의 Pages 구역·병합 기다리는 글 띠·공개 확인의 중단·꺼진 판 모습을 본다
(UI1C-PAGES B1, 결정 D-920–D-929, 설계서 UI1C 6-5 의 `PagesQtConnectTest`·`PagesQtPublishFlowTest`·`PagesQtPendingBandTest`·`PagesQtDeployProgressTest`·`PagesQtOffBuildTest`·`PagesQtCopyLinkOnlyTest`).
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 안전에 중요한 성질은 순수·서비스·어댑터·소스 규칙·접속 0 시험이 지킨다. 이 시험은 모양·접근성·배선 확인용이고 로컬에서 한 번에 하나만 돌린다).
사용자의 클립보드·보관소·데이터 폴더·설정 파일은 건드리지 않는다 — 가짜 공급자·가짜 폴더 선택기·가짜 클립보드만 쓴다. 폴더 고르기 창은 진짜로 띄우지 않는다.
"""
import dataclasses
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import pages_fake, post_fake, services, text  # noqa: E402
from chanceblog_desktop.ui.core.open_state import OpenState  # noqa: E402
from chanceblog_desktop.ui.core.pages_fake import FakePagesProvider  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module

T = text.T
ALL_OPEN = OpenState(pages_push=True, pages_site=True)
PICKED = "C:/예시/chanceblog 저장소"                                  # 폴더 선택기가 돌려줄 가짜 위치 — 그런 폴더는 없다(가짜 공급자는 열지 않는다)
SIZES = ((1366, 768), (1093, 614), (1536, 864), (1280, 720), (1920, 1080), (900, 560))


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def setUp(self):
        self.errors, self.picked, self.copied = [], [], []
        self._hook = sys.excepthook
        sys.excepthook = lambda kind, value, trace: self.errors.append(f"{kind.__name__}: {value}")

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def wait_for(self, condition, seconds=10):
        self.assertTrue(ui_offscreen.wait_until(self.app, condition, seconds), f"{seconds}초 안에 기다린 상태가 되지 않았다")

    def make(self, provider=None, posts=None, opened=ALL_OPEN, page="settings", picker=None, size=(1366, 768)):
        provider = provider or FakePagesProvider()
        folder_picker = picker if picker is not None else (lambda parent, title: self.picked.append(title) or PICKED)
        window = shell_module.AppShell(services.FakeHomeProvider(), posts=posts or post_fake.FakePostsProvider("normal"), pages=provider, folder_picker=folder_picker, clipboard=lambda value: self.copied.append(value) or True,
                                       autoload=False)
        window.state.pages.read_open = lambda: opened
        window.resize(*size)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.activateWindow()
        if page == "settings":
            window.go("settings")
            self.wait_for(lambda: window.state.conn_state not in ("loading",), 10)
            window.state.set_group_open("publish", True)
            self.wait_for(lambda: window.state.pages.conn_state != "unread" or not opened.pages_push, 10)
            window.render()
        elif page == "posts":
            window.go("posts")
            self.wait_for(lambda: window.state.posts.state != "loading" and not window.state.posts.loading, 10)
        self.settle()
        return window

    def section(self, window):
        found = [widget for widget in window.screen_widget.findChildren(QWidget) if str(widget.property("pages_part") or "").startswith("connection:")]
        return found[0] if found else None

    def buttons(self, root):
        return {button.text(): button for button in root.findChildren(QAbstractButton)}

    def labels(self, root):
        return [label.plain_text() for label in root.findChildren(UI.Label)]

    def dialog_button(self, window, label):
        return {button.text(): button for button in window.dialog.findChildren(QAbstractButton)}[label]


class PagesQtConnectTest(Base):
    def test_a_connected_folder_shows_the_two_fixed_notes_and_the_three_buttons_with_one_primary(self):
        window = self.make()
        section = self.section(window)
        self.assertIsNotNone(section)
        self.assertEqual(section.property("pages_part"), "connection:connected")
        shown = self.labels(section)
        self.assertIn("chanceblog 저장소가 맞아요 — main 가지", shown)
        self.assertIn(T["pg_conn_note_main"], shown)
        self.assertIn(T["pg_conn_note_login"], shown)
        self.assertEqual(sorted(section.buttons), ["access", "change", "disconnect"])
        self.assertEqual([name for name, button in section.buttons.items() if button.property("kind") == "primary"], ["access"])
        self.assertTrue(all(button.accessibleName() for button in section.buttons.values()))
        self.assertEqual([call[0] for call in window.state.pages_provider.calls], ["load_connection"])

    def test_with_no_connection_the_card_says_so_and_the_connect_button_is_the_one_primary_button(self):
        window = self.make(FakePagesProvider(connected=False))
        section = self.section(window)
        self.assertEqual(section.property("pages_part"), "connection:none")
        self.assertIn(T["pg_conn_none"], self.labels(section))
        self.assertEqual(list(section.buttons), ["connect"])
        self.assertEqual(section.buttons["connect"].property("kind"), "primary")

    def test_the_connect_button_opens_the_folder_picker_and_passes_the_picked_place_only_in_the_request(self):
        provider = FakePagesProvider(connected=False)
        window = self.make(provider)
        self.section(window).buttons["connect"].click()
        self.wait_for(lambda: window.state.pages.pending is None and not window.state.pages.busy, 10)
        self.settle(8)
        self.assertEqual(self.picked, [T["pg_pick_title"]])
        self.assertEqual(provider.folder, PICKED)
        self.assertEqual([call[0] for call in provider.calls if call[0] == "connect"], ["connect"])
        section = self.section(window)
        self.assertEqual(section.property("pages_part"), "connection:connected")
        self.assertIn(T["pg_done_connected"], self.labels(section))
        self.assertNotIn(PICKED, repr(vars(window.state.pages)), "컨트롤러는 폴더 위치를 기억하지 않는다")

    def test_not_choosing_a_folder_does_nothing(self):
        provider = FakePagesProvider(connected=False)
        window = self.make(provider, picker=lambda parent, title: "")
        self.section(window).buttons["connect"].click()
        self.settle(8)
        self.assertEqual([call[0] for call in provider.calls], ["load_connection"], "고르지 않으면 서비스를 부르지 않는다")

    def test_the_picker_is_a_function_the_shell_takes_so_no_real_dialog_is_ever_opened_by_a_test(self):
        window = self.make()
        self.assertTrue(callable(window._folder_picker))
        self.assertIsNot(window._folder_picker, shell_module.qt_folder_picker)
        self.assertEqual(shell_module.qt_folder_picker.__name__, "qt_folder_picker")

    def test_the_disconnect_button_asks_first_with_cancel_as_the_first_focus_and_cancel_changes_nothing(self):
        provider = FakePagesProvider()
        window = self.make(provider)
        self.section(window).buttons["disconnect"].click()
        self.settle()
        self.assertTrue(window.dialog.is_open)
        self.assertIn(T["pg_disc_body"], self.labels(window.dialog) + [label.plain_text() for label in window.dialog.findChildren(UI.Label)] + [window.dialog.findChild(UI.DialogBody).plain_text()])
        self.assertEqual(QApplication.focusWidget().text(), T["pg_disc_cancel"], "처음 포커스는 안전한 쪽(취소)")
        self.dialog_button(window, T["pg_disc_cancel"]).click()
        self.settle()
        self.assertFalse(window.dialog.is_open)
        self.assertFalse(window.state.pages.disconnect_asked, "취소하면 확인창을 보였다는 표식도 거둔다")
        self.assertEqual([call[0] for call in provider.calls], ["load_connection"])

    def test_the_disconnect_goes_through_only_after_the_confirm_button(self):
        provider = FakePagesProvider()
        window = self.make(provider)
        self.section(window).buttons["disconnect"].click()
        self.settle()
        self.dialog_button(window, T["pg_disc_ok"]).click()
        self.wait_for(lambda: window.state.pages.pending is None and not window.state.pages.busy, 10)
        self.settle(8)
        self.assertEqual([call[0] for call in provider.calls if call[0] == "disconnect"], ["disconnect"])
        self.assertEqual(self.section(window).property("pages_part"), "connection:none")
        self.assertIn(T["pg_done_disconnected"], self.labels(self.section(window)))

    def test_the_access_check_button_runs_the_check_and_says_the_fixed_sentence(self):
        provider = FakePagesProvider()
        window = self.make(provider)
        self.assertIn(T["pg_access_intro"], self.labels(self.section(window)), "한 줄 설명이 먼저 보인다")
        self.section(window).buttons["access"].click()
        self.wait_for(lambda: window.state.pages.pending is None and not window.state.pages.busy, 10)
        self.settle(8)
        self.assertEqual([call[0] for call in provider.calls if call[0] == "check_access"], ["check_access"])
        self.assertIn("새 가지를 올릴 수 있어요. 실제로는 올리지 않았어요.", self.labels(self.section(window)))

    def test_a_folder_that_must_be_checked_shows_its_fixed_sentence_and_the_change_and_disconnect_buttons(self):
        provider = FakePagesProvider()
        provider.problem = "shape"
        window = self.make(provider)
        section = self.section(window)
        self.assertEqual(section.property("pages_part"), "connection:invalid")
        self.assertIn(T["pg_conn_bad_title"], self.labels(section))
        self.assertIn(T["pg_conn_bad_shape"], self.labels(section))
        self.assertEqual(sorted(section.buttons), ["change", "disconnect"])

    def test_a_read_failure_shows_the_retry_button_and_the_retry_reads_again(self):
        from chanceblog_desktop.ui.core.pages import PagesFailure
        provider = FakePagesProvider()
        provider.fail["load_connection"] = PagesFailure(T["pg_fail_other"], code="UNEXPECTED_ERROR", kind="internal")
        window = self.make(provider)
        section = self.section(window)
        self.assertEqual((section.property("pages_part"), list(section.buttons)), ("connection:error", ["retry"]))
        del provider.fail["load_connection"]
        section.buttons["retry"].click()
        self.wait_for(lambda: window.state.pages.conn_state == "ready", 10)
        self.settle(8)
        self.assertEqual(self.section(window).property("pages_part"), "connection:connected")

    def test_the_card_has_no_horizontal_scroll_and_every_button_is_inside_the_window_at_the_six_required_sizes(self):
        for size in SIZES:
            with self.subTest(size=size):
                window = self.make(size=size)
                section = self.section(window)
                scroll = window.scroll
                self.assertFalse(scroll.horizontalScrollBar().isVisible(), size)
                for button in section.buttons.values():
                    self.assertTrue(button.isVisibleTo(window))
                    self.assertGreaterEqual(button.width(), 40)
                window.close()

    def test_settings_opened_with_the_switch_closed_reads_nothing(self):
        provider = FakePagesProvider()
        window = self.make(provider, opened=OpenState())
        self.assertEqual(provider.calls, [])
        self.assertIsNone(self.section(window))


class PagesQtOffBuildTest(Base):
    """꺼진 빌드(1.0.0) — 연결 구역이 **그려지지 않고** 서비스·공급자 호출이 0 이다. 'GitHub 저장소' 카드는 지금과 같다."""

    def setUp(self):
        super().setUp()
        import capability_support
        capability_support.use_world(self)                                         # 합성 닫힌 판(1.0.0 처럼) — 켜기 묶음(D-950)이 출하 판의 올리기를 열어도 닫힌 빌드의 카드 문장을 그대로 시험한다

    def test_the_closed_card_draws_no_connection_area_and_no_connect_button_and_calls_nothing(self):
        provider = FakePagesProvider()
        window = self.make(provider, opened=OpenState())
        self.assertIsNone(self.section(window))
        self.assertEqual(provider.calls, [])
        all_buttons = set(self.buttons(window.screen_widget))
        for name in (T["pg_btn_connect"], T["pg_btn_change"], T["pg_btn_access"], T["pg_btn_disconnect"]):
            self.assertNotIn(name, all_buttons)
        self.assertTrue(any(T["purpose_github_repo_off"] in label for label in self.labels(window.screen_widget)), "닫힌 판의 카드 문장은 지금 그대로다")

# ---- 글 상세의 Pages 구역·병합 기다리는 글 띠·공개 확인의 중단 (UI1C-PAGES B1-b·B1-c) ----------------------------------------------------------------------------------
import threading  # noqa: E402
import unittest.mock  # noqa: E402

from chanceblog_desktop.ui.core import posts_view  # noqa: E402
from chanceblog_desktop.ui.core.posts import PAGES  # noqa: E402


class LinkedPages(FakePagesProvider):
    """가짜 Pages 공급자가 가짜 글 공급자의 글 상태를 **실제로 옮기게** 이은 시험용 짝 — 화면이 쓰기 뒤 글을 다시 읽으면 바뀐 상태가 보인다(서비스의 전이표와 같은 방향)."""

    def __init__(self, posts, **kwargs):
        super().__init__(**kwargs)
        self.posts = posts
        self.hold = None                                      # 공개 확인이 이 사건이 켜질 때까지 기다린다(중단 시험)
        self.gate = None                                      # 올리기가 이 사건이 켜질 때까지 기다린다

    def _sync(self, project_id):
        project = self.posts.projects.get(project_id)
        if project is not None:
            self.statuses[project_id] = project.variant(PAGES).status

    def _move(self, project_id, status, **fields):
        project = self.posts.projects[project_id]
        project.transition(PAGES, status, now=self.posts._next_stamp(), **fields)
        self.statuses[project_id] = status

    def plan_publish(self, request, progress, cancelled):
        self._sync(request.project_id)
        return super().plan_publish(request, progress, cancelled)

    def publish(self, request, progress, cancelled):
        if self.gate is not None:
            self.gate.wait(10)
        self._sync(request.project_id)
        outcome = super().publish(request, progress, cancelled)
        self.statuses[request.project_id] = st.APPROVED
        self._move(request.project_id, st.MERGE_PENDING, remote_id=pages_fake.FAKE_BRANCH + "@" + "c" * 40)
        return outcome

    def merge_check(self, request, progress, cancelled):
        self._sync(request.project_id)
        outcome = super().merge_check(request, progress, cancelled)
        if outcome.kind == "merged" and self.posts.projects[request.project_id].variant(PAGES).status == st.MERGE_PENDING:
            self.statuses[request.project_id] = st.MERGE_PENDING
            self._move(request.project_id, st.PUSHED)
        return outcome

    def abandon(self, request, progress, cancelled):
        self._sync(request.project_id)
        outcome = super().abandon(request, progress, cancelled)
        self.statuses[request.project_id] = st.MERGE_PENDING
        self._move(request.project_id, st.PUBLISH_FAILED, error_code="PAGES_MERGE_ABANDONED")
        return outcome

    def check_deploy(self, request, progress, cancelled):
        self._sync(request.project_id)
        if self.hold is not None:
            progress(0.1, T["pg_deploy_progress"].format(n=1, sec=3))
            self.hold.wait(10)
            if cancelled():
                from chanceblog_desktop.ui.core.jobs import JobCancelled
                raise JobCancelled()
        outcome = super().check_deploy(request, progress, cancelled)
        if outcome.kind == "deployed":
            self.statuses[request.project_id] = st.PUSHED
            self._move(request.project_id, st.PUBLISHED, published_url=pages_fake.FAKE_URL)
        return outcome


def make_post(posts, status, title="올릴 글"):
    """가짜 글 공급자에 Pages 상태가 `status` 인 글 하나를 만들어 글 번호를 돌려준다(서비스의 전이표를 따라 한 걸음씩)."""
    project_id = posts.add_post(title, post_fake.sample_text())
    project = posts.projects[project_id]
    stamp = posts._next_stamp
    project.set_rendered(PAGES, "Pages 용 글", now=stamp())
    path = [st.REVIEW_REQUIRED, st.APPROVED, st.MERGE_PENDING, st.PUSHED, st.PUBLISHED]
    if status == st.COMMITTED:
        path = [st.REVIEW_REQUIRED, st.APPROVED, st.COMMITTED]
    for step in path:
        fields = {"remote_id": pages_fake.FAKE_BRANCH + "@" + "c" * 40} if step == st.MERGE_PENDING else {"published_url": pages_fake.FAKE_URL} if step == st.PUBLISHED else {}
        project.transition(PAGES, step, now=stamp(), **fields)
        if step == status:
            break
    return project_id


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class PostBase(Base):
    def post_window(self, status, opened=ALL_OPEN, connected=True, extra=(), hold=None, gate=None, show=True):
        posts = post_fake.FakePostsProvider("empty")
        project_id = make_post(posts, status)
        for other in extra:
            make_post(posts, other, title="다른 글")
        pages = LinkedPages(posts, connected=connected)
        pages.hold, pages.gate = hold, gate
        pages.titles[project_id] = "올릴 글"                                                # 가짜 서비스의 계획이 글의 제목을 그대로 돌려준다(진짜 서비스처럼)
        window = self.make(pages, posts=posts, opened=opened, page="posts")                         # 글 검토 화면을 열면 셸이 연결 정보를 읽는다(`go` 의 `_pages_opened`) — 따로 읽지 않는다
        self.wait_for(lambda: window.state.pages.conn_state == "ready" or not opened.pages_push, 10)
        return window, pages, posts, project_id

    def open_detail(self, window, project_id):
        window.post_open(project_id)
        self.wait_for(lambda: window.state.posts.detail_state == "normal", 10)
        window.render()
        self.settle(8)

    def area(self, window):
        found = [widget for widget in window.screen_widget.findChildren(QWidget) if str(widget.property("pages_part") or "").startswith("area:")]
        return found[0] if found else None

    def band(self, window):
        found = [widget for widget in window.screen_widget.findChildren(QWidget) if widget.property("pages_part") == "band"]
        return found[0] if found else None

    def idle(self, window):
        self.wait_for(lambda: not window.state.pages.busy and window.state.pages.pending is None and not window.state.pages.planning and not window.state.posts.loading, 10)
        self.settle(10)

    def reread(self, window):
        window.reload_posts()
        self.wait_for(lambda: not window.state.posts.loading, 10)
        self.settle(8)

    @staticmethod
    def shown_text(root):
        return [label.plain_text() for label in root.findChildren(UI.Label) if label.isVisibleTo(root)]

    def dialog_text(self, window):
        return [label.plain_text() for label in window.dialog.findChildren(UI.Label)] + [window.dialog.findChild(UI.DialogBody).plain_text()]


class PagesQtPublishFlowTest(PostBase):
    def test_an_approved_post_shows_the_publish_button_as_the_one_primary_button_with_the_restore_note(self):
        window, pages, posts, project_id = self.post_window(st.APPROVED)
        self.open_detail(window, project_id)
        area = self.area(window)
        self.assertEqual(area.property("pages_part"), "area:APPROVED")
        self.assertEqual(list(area.buttons), ["publish"])
        self.assertEqual((area.buttons["publish"].isEnabled(), area.buttons["publish"].property("kind")), (True, "primary"))
        self.assertIn(T["pg_restore_note"], self.shown_text(area))
        self.assertEqual(area.buttons["publish"].accessibleName(), T["pg_btn_publish_a11y"])
        self.assertEqual([call[0] for call in pages.calls], ["load_connection"], "화면을 여는 것만으로는 읽기 하나뿐이다")

    def test_the_confirmation_shows_the_nine_lines_and_the_four_fixed_sentences_with_cancel_first(self):
        window, pages, posts, project_id = self.post_window(st.APPROVED)
        self.open_detail(window, project_id)
        self.area(window).buttons["publish"].click()
        self.wait_for(lambda: window.dialog.is_open, 10)
        self.settle()
        texts = "\n".join(self.dialog_text(window))
        for fragment in ("글: 「올릴 글」", "분야 · 언어:", "크기:", "글 파일:", f"새 가지: {pages_fake.FAKE_BRANCH}", "올라가는 곳:", "합친 뒤 공개 주소:", "병합 기다리는 글: 지금 0개 → 올리면 1개(최대 3개)", "본문 앞부분:"):
            self.assertIn(fragment, texts)
        for note in (T["pg_pub_note_merge"], T["pg_pub_note_keep"], T["pg_pub_note_time"], T["pg_pub_note_wait"]):
            self.assertIn(note, texts)
        self.assertEqual(QApplication.focusWidget().text(), T["pg_pub_cancel"], "처음 포커스는 취소 — Enter 만 쳐서는 올라가지 않는다")
        self.assertEqual([name for name, _t in pages.calls if name == "publish"], [])

    def test_cancelling_the_confirmation_publishes_nothing_and_takes_the_mark_back(self):
        window, pages, posts, project_id = self.post_window(st.APPROVED)
        self.open_detail(window, project_id)
        self.area(window).buttons["publish"].click()
        self.wait_for(lambda: window.dialog.is_open, 10)
        self.dialog_button(window, T["pg_pub_cancel"]).click()
        self.settle()
        self.assertFalse(window.dialog.is_open)
        self.assertIsNone(window.state.pages.publish_asked)
        self.assertEqual([name for name, _t in pages.calls if name == "publish"], [])
        self.assertEqual(posts.projects[project_id].variant(PAGES).status, st.APPROVED)

    def publish_through(self, window, project_id):
        self.open_detail(window, project_id)
        self.area(window).buttons["publish"].click()
        self.wait_for(lambda: window.dialog.is_open, 10)
        self.dialog_button(window, T["pg_pub_ok"]).click()
        self.idle(window)

    def test_confirming_publishes_once_and_the_result_card_shows_the_branch_and_the_link_as_letters_with_a_copy_button(self):
        window, pages, posts, project_id = self.post_window(st.APPROVED)
        self.publish_through(window, project_id)
        self.assertEqual([name for name, _t in pages.calls if name == "publish"], ["publish"])
        self.assertEqual(posts.projects[project_id].variant(PAGES).status, st.MERGE_PENDING)
        area = self.area(window)
        self.assertEqual(area.property("pages_part"), "area:MERGE_PENDING")
        card = area.result
        shown = self.shown_text(card)
        self.assertIn(T["pg_result_text"], shown)
        self.assertEqual([item for item in shown if item[:2] in ("1.", "2.", "3.", "4.")], [f"1. {T['pg_result_step1']}", f"2. {T['pg_result_step2']}", f"3. {T['pg_result_step3']}", f"4. {T['pg_result_step4']}"])
        self.assertTrue(any(pages_fake.FAKE_BRANCH in item for item in shown))
        self.assertTrue(any(pages_fake.FAKE_LINK[:50] in item for item in shown), "비교 주소는 글자로 보인다")
        self.assertEqual(card.copy_button.text(), "주소 복사")
        self.assertEqual(sorted(area.buttons), ["abandon", "details", "merge_check"])

    def test_the_copy_button_copies_the_compare_address_and_nothing_is_ever_opened(self):
        opened = []
        window, pages, posts, project_id = self.post_window(st.APPROVED)
        window._url_opener = lambda url: opened.append(url) or True
        self.publish_through(window, project_id)
        self.area(window).result.copy_button.click()
        self.settle()
        self.assertEqual(self.copied, [pages_fake.FAKE_LINK])
        self.assertEqual(opened, [], "앱은 비교 주소를 열지 않는다")

    def test_a_key_shaped_address_is_not_copied(self):
        window, pages, posts, project_id = self.post_window(st.APPROVED)
        self.publish_through(window, project_id)
        bad = "https://example.invalid/?k=" + "AI" + "za" + "A" * 35                            # 키 모양이 든 주소 — 복사는 보이는 곳(결과 카드)과 같은 값을 쓰므로 계획의 주소도 함께 바꾼다
        window.state.pages.result["link"] = bad
        window.state.pages.plan = dataclasses.replace(window.state.pages.plan, link=bad)
        window.render()
        self.settle(8)
        self.area(window).result.copy_button.click()
        self.settle()
        self.assertEqual(self.copied, [])

    def test_without_a_connection_the_publish_button_is_off_with_the_reason_and_the_settings_button_goes_to_settings(self):
        window, pages, posts, project_id = self.post_window(st.APPROVED, connected=False)
        self.open_detail(window, project_id)
        area = self.area(window)
        self.assertEqual((area.buttons["publish"].isEnabled(), sorted(area.buttons)), (False, ["publish", "settings"]))
        self.assertIn(T["pg_need_connect"], self.shown_text(area))
        area.buttons["settings"].click()
        self.settle()
        self.assertEqual(window.state.page, "settings")

    def test_three_waiting_posts_turn_the_publish_button_off_with_the_limit_sentence(self):
        window, pages, posts, project_id = self.post_window(st.APPROVED, extra=(st.MERGE_PENDING, st.MERGE_PENDING, st.MERGE_PENDING))
        self.reread(window)
        self.open_detail(window, project_id)
        area = self.area(window)
        self.assertFalse(area.buttons["publish"].isEnabled())
        self.assertTrue(any("3개" in item for item in self.shown_text(area)))

    def test_every_button_has_an_accessible_name_and_there_is_no_horizontal_scroll_at_the_six_sizes(self):
        for size in SIZES:
            with self.subTest(size=size):
                window, pages, posts, project_id = self.post_window(st.APPROVED)
                window.resize(*size)
                self.open_detail(window, project_id)
                area = self.area(window)
                self.assertTrue(all(button.accessibleName() for button in area.buttons.values()))
                self.assertFalse(window.scroll.horizontalScrollBar().isVisible(), size)
                window.close()


class PagesQtOffPostTest(PostBase):
    def setUp(self):
        super().setUp()
        import capability_support
        capability_support.use_world(self)                                         # 합성 닫힌 판 — 닫힌 빌드의 승인 문장·구역을 그대로 시험한다(열린 쪽은 시험이 `read_open_state` 를 바꿔 끼운다)

    def test_the_closed_build_shows_one_line_and_no_publish_button_and_never_calls_the_provider(self):
        window, pages, posts, project_id = self.post_window(st.APPROVED, opened=OpenState())
        self.open_detail(window, project_id)
        area = self.area(window)
        self.assertEqual(area.property("pages_part"), "area:APPROVED")
        self.assertEqual(area.buttons, {})
        self.assertIn(T["pg_area_off"], self.shown_text(area))
        self.assertEqual(pages.calls, [])

    def test_the_approval_sentences_say_the_old_words_in_a_closed_build_and_the_new_words_in_an_open_build_for_pages_only(self):
        import chanceblog_desktop.ui.core.posts_view as posts_view
        closed, _p, _posts, _id = self.post_window(st.REVIEW_REQUIRED, opened=OpenState())
        self.assertEqual(closed.state.posts.view()["sub"], T["post_sub"])
        opened, _p2, _posts2, _id2 = self.post_window(st.REVIEW_REQUIRED, opened=ALL_OPEN)
        with unittest.mock.patch.object(posts_view, "read_open_state", lambda: ALL_OPEN):
            self.assertEqual(opened.state.posts.view()["sub"], T["post_sub_open"])
            opened.state.posts.platform = "naver_a"
            self.assertEqual(opened.state.posts.view()["sub"], T["post_sub"], "네이버 글은 이 앱이 올리지 않으므로 옛 문장 그대로다")


class PagesQtPendingBandTest(PostBase):
    def test_the_band_lists_waiting_posts_with_title_and_status_and_open_goes_to_the_post(self):
        window, pages, posts, project_id = self.post_window(st.MERGE_PENDING, extra=(st.MERGE_PENDING,))
        self.reread(window)
        band = self.band(window)
        self.assertIsNotNone(band)
        shown = self.shown_text(band)
        self.assertEqual(shown[0], "병합을 기다리는 글이 2개예요(한 번에 3개까지).")
        self.assertTrue(all("병합 기다리는 중" in line for line in shown[1:3]))
        self.assertEqual(len(band.opens), 2)
        band.opens[project_id].click()
        self.wait_for(lambda: window.state.posts.open_id == project_id, 10)

    def test_the_band_shows_at_most_three_rows_and_the_full_sentence_with_three(self):
        window, pages, posts, project_id = self.post_window(st.MERGE_PENDING, extra=(st.MERGE_PENDING, st.MERGE_PENDING, st.MERGE_PENDING))
        self.reread(window)
        band = self.band(window)
        self.assertEqual(len(band.opens), 3)
        self.assertIn(T["pg_band_full"], self.shown_text(band))

    def test_the_closed_build_shows_one_off_line_in_the_band_and_nothing_else(self):
        window, pages, posts, project_id = self.post_window(st.MERGE_PENDING, opened=OpenState())
        self.reread(window)
        band = self.band(window)
        self.assertEqual(self.shown_text(band), [T["pg_band_off"]])
        self.assertEqual(band.opens, {})

    def test_no_band_without_waiting_posts(self):
        window, pages, posts, project_id = self.post_window(st.APPROVED)
        self.reread(window)
        self.assertIsNone(self.band(window))

    def test_the_merge_check_runs_only_when_pressed_and_says_not_yet_then_done(self):
        window, pages, posts, project_id = self.post_window(st.MERGE_PENDING)
        self.open_detail(window, project_id)
        self.settle(10)
        self.assertEqual([name for name, _t in pages.calls if name == "merge_check"], [], "화면을 열어 둔 것만으로는 병합 확인을 하지 않는다")
        area = self.area(window)
        self.assertEqual(sorted(area.buttons), ["abandon", "details", "merge_check"])
        area.buttons["merge_check"].click()
        self.idle(window)
        self.assertIn(T["pg_merge_not_yet"], self.shown_text(self.area(window)))
        pages.merged.add(project_id)
        self.area(window).buttons["merge_check"].click()
        self.idle(window)
        self.assertEqual(self.area(window).property("pages_part"), "area:PUSHED")
        self.assertEqual(posts.projects[project_id].variant(PAGES).status, st.PUSHED)

    def test_give_up_asks_first_with_cancel_first_and_keeps_the_branch_note(self):
        window, pages, posts, project_id = self.post_window(st.MERGE_PENDING)
        self.open_detail(window, project_id)
        self.area(window).buttons["abandon"].click()
        self.settle()
        self.assertTrue(window.dialog.is_open)
        self.assertIn("올려 둔 가지는 GitHub 에 그대로 남아요", "\n".join(self.dialog_text(window)))
        self.assertEqual(QApplication.focusWidget().text(), T["pg_aban_cancel"])
        self.dialog_button(window, T["pg_aban_cancel"]).click()
        self.settle()
        self.assertEqual([name for name, _t in pages.calls if name == "abandon"], [])
        self.area(window).buttons["abandon"].click()
        self.settle()
        self.dialog_button(window, T["pg_aban_ok"]).click()
        self.idle(window)
        self.assertEqual(posts.projects[project_id].variant(PAGES).status, st.PUBLISH_FAILED)
        self.assertIsNone(self.area(window))

    def test_the_details_button_shows_the_branch_the_time_and_the_link_as_letters(self):
        window, pages, posts, project_id = self.post_window(st.MERGE_PENDING)
        self.open_detail(window, project_id)
        self.area(window).buttons["details"].click()
        self.idle(window)
        details = self.area(window).details
        shown = self.shown_text(details)
        self.assertTrue(any(pages_fake.FAKE_BRANCH in item for item in shown))
        self.assertTrue(any("2026-11-02 10:30:12" in item for item in shown))
        details.copy_button.click()
        self.settle()
        self.assertEqual(self.copied, [pages_fake.FAKE_LINK])

    def test_an_old_committed_post_offers_only_the_legacy_undo_with_a_confirmation(self):
        window, pages, posts, project_id = self.post_window(st.COMMITTED)
        self.open_detail(window, project_id)
        area = self.area(window)
        self.assertEqual(list(area.buttons), ["legacy"])
        area.buttons["legacy"].click()
        self.settle()
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(QApplication.focusWidget().text(), T["pg_legacy_cancel"])


class PagesQtDeployProgressTest(PostBase):
    def test_the_deploy_button_runs_and_marks_the_post_published_with_the_address_as_letters(self):
        window, pages, posts, project_id = self.post_window(st.PUSHED)
        self.open_detail(window, project_id)
        area = self.area(window)
        self.assertEqual(list(area.buttons), ["deploy"])
        area.buttons["deploy"].click()
        self.idle(window)
        area = self.area(window)
        self.assertEqual(area.property("pages_part"), "area:PUBLISHED")
        self.assertTrue(any(pages_fake.FAKE_URL in item for item in self.shown_text(area)))
        area.copies["url"].click()
        self.settle()
        self.assertEqual(self.copied, [pages_fake.FAKE_URL])

    def test_the_progress_line_and_the_stop_button_show_while_it_runs_and_the_stop_sends_the_signal_then_rereads_the_state(self):
        hold = threading.Event()
        window, pages, posts, project_id = self.post_window(st.PUSHED, hold=hold)
        self.open_detail(window, project_id)
        self.area(window).buttons["deploy"].click()
        self.wait_for(lambda: window.state.pages.cancellable_running and "1번째 기다림" in window.state.pages.progress_text, 10)
        window.render()
        self.settle(8)
        area = self.area(window)
        self.assertIn("stop", area.buttons)
        self.assertIn("1번째 기다림", "\n".join(self.shown_text(area)))
        area.buttons["stop"].click()
        self.settle()
        hold.set()
        self.idle(window)
        self.assertEqual(posts.projects[project_id].variant(PAGES).status, st.PUSHED, "중단 뒤 올림 그대로")
        self.assertIn(T["pg_deploy_stopped"], self.shown_text(self.area(window)))
        self.assertEqual(self.area(window).property("pages_part"), "area:PUSHED")

    def test_closing_the_window_while_the_deploy_check_runs_sends_the_cancel_signal_first(self):
        hold = threading.Event()
        window, pages, posts, project_id = self.post_window(st.PUSHED, hold=hold)
        self.open_detail(window, project_id)
        self.area(window).buttons["deploy"].click()
        self.wait_for(lambda: window.state.pages.cancellable_running, 10)
        timer = threading.Timer(0.5, hold.set)
        timer.start()
        window.close()
        timer.join()
        self.assertTrue(window.state.pages.stopping, "닫을 때 취소 신호를 먼저 보냈다")

    def test_a_closing_window_sends_no_cancel_signal_to_a_write_that_is_not_the_deploy_check(self):
        gate = threading.Event()
        window, pages, posts, project_id = self.post_window(st.APPROVED, gate=gate)
        self.open_detail(window, project_id)
        self.area(window).buttons["publish"].click()
        self.wait_for(lambda: window.dialog.is_open, 10)
        self.dialog_button(window, T["pg_pub_ok"]).click()
        self.wait_for(lambda: window.state.pages.busy, 10)
        try:
            self.assertFalse(window.state.pages.cancellable_running)
            self.assertFalse(window._pages_close_cancel())
            self.assertFalse(window.state.runner.job(posts_view.WRITE_KEY).cancel_requested)
        finally:
            gate.set()
        self.idle(window)


class PagesQtCopyLinkOnlyTest(PostBase):
    def test_no_widget_of_the_pages_area_or_the_band_or_the_card_opens_anything(self):
        opened = []
        window, pages, posts, project_id = self.post_window(st.MERGE_PENDING, extra=(st.MERGE_PENDING,))
        window._url_opener = lambda url: opened.append(url) or True
        self.open_detail(window, project_id)
        area = self.area(window)
        self.assertNotIn("열기", [button.text() for button in area.buttons.values()])
        area.buttons["details"].click()
        self.idle(window)
        self.area(window).details.copy_button.click()
        self.settle()
        self.assertEqual(opened, [])
        source = "\n".join((ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / name).read_text(encoding="utf-8") for name in ("pages_area.py", "pages_actions.py", "pages_card.py"))
        for word in ("openUrl", "QDesktopServices", "webbrowser", "_url_opener", "qt_open_url", "startfile"):
            self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
