"""글 상세 위 진행 안내 고정 줄(FLOW 갈래, 결정 D-1080 이후)의 PySide6 시험 — 창을 화면에 띄우지 않는다(offscreen). **PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 —
단계·문장·단추 이름·알림의 규칙은 순수 시험 `test_ui_flow_rules`·`test_ui_flow_claims`·`test_ui_flow_view` 가 지킨다. 이 시험은 그 값이 **실제 창의 어디에 놓이고 눌렀을 때 무슨 일이 일어나는지**를 못박는다).
가짜 공급자의 메모리 값만 쓰고 사용자의 클립보드·데이터 폴더·설정 파일·네트워크는 건드리지 않는다. 열림(스위치)은 `ui_flow_support.world` 로 닫은 세계와 켠 세계를 모두 돈다.

못박는 것(운영자 지시 ① ② ③과 FLOW 지시서):
  1) 고정 줄은 본문 스크롤 **밖**(스크롤 영역 바로 위)에 있고 스크롤해도 같은 자리에 있다. 창 크기 어디서나(최소 900×560 포함) 본문과 겹치지 않고 가로로 넘치지 않는다.
  2) 글 상세에서만 있다 — 목록·다른 메뉴에서는 줄도 빈 자리도 없고, 열고 닫기를 되풀이해도 남는 부품이 없다.
  3) 단추는 새 일을 하지 않는다 — 부를 수 있는 셸 메서드 목록(`CALL_TARGETS`)은 실제 셸의 메서드이고 확정·시작 쪽은 없다. 줄의 단추를 누르면 **이미 있는 단추와 같은 메서드가 같은 값으로** 불린다(표의 모든 `call` 이름).
  4) 긴 글을 끝까지 스크롤한 채로도 줄의 단추가 실제 일을 한다. 꺼진 단추는 이유를 말하고 눌러도 아무 일도 없다. Blogger 단추는 카드 안의 실제 단추로 데려가 포커스만 준다(눌러 주지 않는다).
  5) 글 고치기 중에는 단추가 없고(`editing` 문장) 분량 줄·편집 카드와 겹치지 않으며, 세 갈래 확인창이 뜨면 확인창이 줄 **위**에 있고 줄은 포커스를 받지 않는다.
  6) 키보드: 처음 포커스는 `목록으로`, Tab 은 줄의 단추 → 본문. 글을 읽는 중에는 `목록으로` 하나뿐인 최소 줄.
  7) 글 목록 카드의 '다음 할 일' 한 구절이 상태 줄 옆에 보이고 표의 값과 같다(닫은 세계에서는 '꺼짐' 구절).
  8) 막다른 길 정리(`FlowDeadEndTest`): 홈 서랍의 `이 주제로 초안 만들기` 가 후보 읽기(필요하면) → 주제 후보의 `이 주제로 만들기` 와 같은 길 → 초안 화면까지 가고 쓰기는 없다 · 못 켜는 후보·목록에 없는 주제·읽기 실패·읽는 동안
     떠남은 이유만 알리고 끝난다 · 발행 기록 줄의 `글 열기` 가 글 검토에서 그 글의 상세를 그 줄의 플랫폼으로 연다(글이 없는 줄은 안내만) · 위 로고는 마우스로만 홈으로 가고 대화상자·서랍이 덮으면 아무 일도 없다.
"""
import contextlib
import datetime
import functools
import importlib.util
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import ui_flow_support as S  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import app_state, blogger_fake, clock as clock_rules, flow_rules as fr, post_fake, services, text  # noqa: E402
from chanceblog_desktop.ui.core.candidates import CandidateFailure, FakeCandidatesProvider  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobCancelled  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QRect, Qt
    from PySide6.QtGui import QTextCursor
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import flow_bar, post_parts
    from chanceblog_desktop.ui.qt import shell as shell_module

T = text.T
NOW = datetime.datetime(2026, 12, 4, 9, 0, 0)
NL = chr(10)
SHORT = "## 짧은 글" + NL * 2 + "아주 짧은 예시 글이에요."
LONG = post_fake.sample_text() + (NL * 2 + "에너지 절약은 작은 습관에서 시작돼요. " * 12) * 6      # 최소 창(900×560)에서도 한참 스크롤되는 긴 글
SIZES = ((1366, 768), (900, 560), (1920, 1080), (1093, 614))
MIN_VIEW = 160                                                                  # 고정 줄 아래 본문이 최소 이만큼은 보여야 한다(최소 창 높이 560 기준 약 30%)
WORLDS = {"꺼진 세계": (), "켠 세계": S.OPEN_WORLD}


def both_worlds(test):
    """시험 하나를 스위치가 모두 꺼진 세계와 켠 세계에서 차례로 돌린다(NAV 시험과 같은 방식 — 출하 값이 무엇이든 두 장면이 모두 시험된다)."""
    @functools.wraps(test)
    def run(self):
        for name, switches in WORLDS.items():
            with self.subTest(world=name), S.world(*switches):
                test(self)
    return run


class Rig:
    """가짜 공급자 셋(글·Pages·Blogger) — 글을 얹고 플랫폼 상태를 서비스 전이표대로 만든다(`ui_flow_support.reach`)."""

    def __init__(self, *, connected=True, signed_in=True, profiles=S.NAVER_PLATFORMS):
        self.posts = post_fake.FakePostsProvider("empty", profiles=profiles)
        self.pages = S.LinkedPages(self.posts, connected=connected)
        self.blogger = blogger_fake.FakeBloggerProvider(logged_in=(S.BLOG_EN, S.BLOG_KO) if signed_in else (), connected=(S.BLOG_EN, S.BLOG_KO) if signed_in else ())
        self.project_id = None

    def add_post(self, title="올릴 글", body=None):
        self.project_id = self.posts.add_post(title, body or SHORT)
        self.blogger.add_post(title, project_id=self.project_id)
        return self.project_id

    def put(self, platform, target):
        if platform in (S.BLOG_EN, S.BLOG_KO):
            self.blogger.set_slot_status(self.project_id, platform, target)
        else:
            S.reach(self.posts.projects[self.project_id], platform, target, self.posts._next_stamp)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def setUp(self):
        self.errors, self.copied, self.opened_urls = [], [], []
        self._hook = sys.excepthook
        sys.excepthook = lambda kind, value, trace: self.errors.append(f"{kind.__name__}: {value}")
        self.flush()

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    # ---- 기다림 ----
    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def wait_for(self, condition, seconds=30):
        self.assertTrue(ui_offscreen.wait_until(self.app, condition, seconds), f"{seconds}초 안에 기다린 상태가 되지 않았다")

    def flush(self):
        """미뤄 둔 지우기(`deleteLater`)를 지금 끝낸다 — 이 시험에는 이벤트 루프가 없어 직접 부르지 않으면 지운 부품이 남는다."""
        self.settle(2)
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def idle(self, window, seconds=30):
        state = window.state
        self.wait_for(lambda: not (state.posts.loading or state.posts.busy or state.pages.busy or state.pages.reading or state.blogger.busy or state.blogger.loading or state.blogger.post_loading), seconds)
        self.settle(8)

    def hold_calls(self, provider, *names):
        """시간 대신 **신호**로 '일이 도는 동안' 을 붙잡는다 — 이름이 든 공급자 일은 돌려받은 `release` 를 `set()` 하기 전에는 끝나지 않고 시작하면 `started` 가 선다(끝나면 늘 풀어 일꾼이 매달리지 않게 한다)."""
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

    # ---- 창 ----
    def make(self, rig, size=(1366, 768)):
        window = shell_module.AppShell(services.FakeHomeProvider(), posts=rig.posts, pages=rig.pages, blogger=rig.blogger, autoload=False, clock=clock_rules.FixedClock(NOW),
                                       clipboard=lambda value: self.copied.append(value) or True, url_opener=lambda url: self.opened_urls.append(url) or True,
                                       file_picker=lambda parent, title, filters: "C:/예시/내 글.md", folder_picker=lambda parent, title: "C:/예시/저장소")
        window.resize(*size)
        window.show()
        self.addCleanup(self.close_window, window)
        self.settle()
        window.activateWindow()
        window.go("posts")
        self.wait_for(lambda: window.state.posts.state != "loading" and not window.state.posts.loading)
        self.settle()
        return window

    def close_window(self, window):
        """창을 닫는다 — 고치던 글이 있으면 닫기가 세 갈래 확인창으로 막히므로(`posts_guard_quit`) 먼저 버린다(NAV 시험이 고치던 초안을 먼저 지우는 것과 같다)."""
        with contextlib.suppress(RuntimeError):
            if window.state.posts.edit_dirty:
                window.state.posts.edit_discard()
            window.close()

    def row(self, window, project_id):
        card = window.screen_widget.posts_ui.list_card
        return {item.post_id: item for item in card.findChildren(post_parts.PostRow)}[project_id]

    def open_post(self, window, project_id, chip=None):
        QTest.mouseClick(self.row(window, project_id), Qt.LeftButton)
        self.wait_for(lambda: window.state.posts.detail_state == "normal")
        self.idle(window)
        if chip is not None:
            window.post_platform(chip)
            self.idle(window)

    def ui(self, window):
        return window.screen_widget.posts_ui

    def bars(self, window):
        """살아 있는 고정 줄 부품 — 이 창에 붙어 있거나 부모 없이 남은 것(지우기가 끝나기 전의 낡은 줄도 센다)."""
        return [widget for widget in QApplication.allWidgets() if isinstance(widget, flow_bar.FlowBar) and (widget.window() is window or widget.parent() is None)]

    def box(self, window, widget):
        return QRect(widget.mapTo(window, QPoint(0, 0)), widget.size())

    def view_box(self, window):
        return self.box(window, window.scroll.viewport())

    def page_buttons(self, window, label):
        page = window.scroll.widget()
        return [button for button in page.findChildren(QAbstractButton) if button.text() == label and button.isVisibleTo(window)]

    def check_bar_box(self, window, bar, *, min_view=MIN_VIEW):
        """고정 줄이 창 안·본문 영역 **위**에 있고 가로로 넘치지 않으며 본문 스크롤 안에 있지 않다."""
        rect, view = self.box(window, bar), self.view_box(window)
        self.assertTrue(bar.isVisibleTo(window))
        self.assertTrue(window.rect().contains(rect), f"고정 줄이 창 밖으로 나갔다: {rect} / {window.rect()}")
        self.assertLess(rect.bottom(), view.top(), "고정 줄은 본문 영역 위에 있어야 한다(겹치지 않는다)")
        self.assertEqual(window.scroll.horizontalScrollBar().maximum(), 0, "가로 스크롤이 생기면 안 된다")
        self.assertFalse(window.scroll.widget().isAncestorOf(bar), "고정 줄은 스크롤되는 본문 안에 있으면 안 된다")
        self.assertGreaterEqual(view.height(), min_view, "고정 줄 아래 본문이 너무 낮다")
        for badge in bar.stage_badges:
            right = badge.mapTo(bar, QPoint(badge.width(), 0)).x()
            self.assertLessEqual(right, bar.width(), "단계 배지가 줄 밖으로 넘쳤다")
            self.assertTrue(badge.isVisibleTo(window))
        for button in bar.stops():
            self.assertTrue(window.rect().contains(self.box(window, button)))


class FlowBarPlacementTest(Base):
    @both_worlds
    def test_the_bar_sits_above_the_scroll_area_stays_put_when_the_page_scrolls_and_never_overlaps_it_at_any_window_size(self):
        rig = Rig()
        rig.add_post("긴 글", LONG)
        window = self.make(rig)
        self.open_post(window, rig.project_id)
        for size in SIZES:
            with self.subTest(size=size):
                window.resize(*size)
                self.settle(8)
                bar = window.flow_bar
                self.assertIsNotNone(bar)
                self.assertTrue(window.flow_host.isVisible())
                self.check_bar_box(window, bar)
                scrollbar = window.scroll.verticalScrollBar()
                scrollbar.setValue(0)
                self.settle()
                bar_before, review_before = self.box(window, bar), self.box(window, self.ui(window).review)
                if size in ((900, 560), (1366, 768)):
                    self.assertGreater(scrollbar.maximum(), 0, "시험 글이 짧아 스크롤되지 않는다")
                if scrollbar.maximum() > 0:
                    scrollbar.setValue(scrollbar.maximum())
                    self.settle()
                    self.assertEqual(self.box(window, bar), bar_before, "스크롤해도 고정 줄은 같은 자리여야 한다")
                    self.assertLess(self.box(window, self.ui(window).review).top(), review_before.top(), "본문은 스크롤되어 움직였어야 한다")
                    self.assertTrue(bar.back_button.isVisibleTo(window))
                    self.check_bar_box(window, bar)
                scrollbar.setValue(0)

    @both_worlds
    def test_the_bar_exists_only_in_post_detail_and_leaves_nothing_behind(self):
        rig = Rig()
        rig.add_post("한 글", SHORT)
        window = self.make(rig)
        self.assertIsNone(window.flow_bar)
        self.assertTrue(window.flow_host.isHidden())
        self.assertEqual(self.bars(window), [], "글 목록에는 고정 줄이 없다")
        for key in list(window.nav_buttons):
            window.nav_buttons[key].click()
            self.idle(window)
            self.assertEqual(window.state.page, app_state.screen_for(key))          # 의도적 갱신(Track A P2, D-1186): 사이드바 메뉴 넷 — 오늘 할 일은 홈에서 시작한다
            self.assertIsNone(window.flow_bar, key)
            self.assertTrue(window.flow_host.isHidden(), key)
            self.flush()
            self.assertEqual(self.bars(window), [], key)
        window.go("posts")                                                                 # 의도적 갱신(Track A P2, D-1186): 글 검토는 오늘 할 일의 단계 탭이다 — 화면 열쇠로 바로 간다
        self.idle(window)
        self.open_post(window, rig.project_id)
        self.assertEqual(len(self.bars(window)), 1)
        self.assertTrue(window.flow_host.isVisible())
        self.assertEqual(window.flow_host_layout.count(), 1, "자리 안에는 줄 하나뿐이다")
        window.nav_buttons["today"].click()                                        # 다른 메뉴로 가면 줄도 자리도 치워진다(글 상세는 `이어서 보기` 로 돌아온다)
        self.idle(window)
        self.flush()
        self.assertEqual((window.flow_bar, window.flow_host.isHidden(), self.bars(window)), (None, True, []))
        window.go("posts")
        self.idle(window)
        self.assertIsNone(window.flow_bar, "돌아오면 먼저 목록이 보인다 — 줄이 없다")

    @both_worlds
    def test_opening_and_closing_the_detail_again_and_again_leaves_exactly_one_or_no_bar(self):
        rig = Rig()
        rig.add_post("되풀이", SHORT)
        window = self.make(rig)
        for index in range(30):
            self.open_post(window, rig.project_id)
            self.assertEqual(len(self.bars(window)), 1, index)
            self.assertEqual(window.flow_host_layout.count(), 1, index)
            window.post_close()
            self.settle(4)
            self.flush()                                                              # `bars()` 는 지우기(`deleteLater`)가 끝나기 전의 줄도 센다 — 시험 코드가 직접 부른 `post_close` 가 예약한 지우기는 `settle` 로 끝나지 않고 `flush` 가 끝낸다
            self.assertIsNone(window.flow_bar, index)
            self.assertTrue(window.flow_host.isHidden(), index)
        self.flush()
        self.assertEqual(self.bars(window), [], "30번 열고 닫은 뒤 남은 줄 부품이 없다")
        self.assertEqual(window.flow_host_layout.count(), 0)

    @both_worlds
    def test_the_back_button_the_screen_exposes_is_the_bars_own_and_it_goes_to_the_list(self):
        rig = Rig()
        rig.add_post("한 글", SHORT)
        window = self.make(rig)
        self.open_post(window, rig.project_id)
        bar = window.flow_bar
        ui = self.ui(window)
        self.assertIs(ui.back_button, bar.back_button)
        self.assertEqual(bar.back_button.text(), "목록으로")
        self.assertEqual([button.text() for button in window.scroll.widget().findChildren(QAbstractButton) if button.text() == bar.back_button.text()], [], "본문 안에 `목록으로` 가 하나 더 있으면 안 된다")
        self.assertEqual(window.focusWidget().property("focus_key"), "post:back", "글을 열면 포커스는 `목록으로` 에 있다")
        bar.back_button.click()
        self.wait_for(lambda: window.state.posts.open_id is None)
        self.settle()
        self.assertIsNone(window.flow_bar)
        self.assertIsNotNone(self.ui(window).list_card)

    @both_worlds
    def test_the_bar_shows_the_channel_the_title_and_one_stage_marked_now_with_shapes_not_only_colors(self):
        rig = Rig()
        rig.add_post("이름이 아주 아주 아주 아주 아주 아주 아주 아주 아주 아주 아주 긴 글 제목이에요 정말로 아주 길어요", SHORT)
        rig.put(S.PAGES_KEY, st.MERGE_PENDING)
        window = self.make(rig)
        self.open_post(window, rig.project_id)
        bar = window.flow_bar
        vm = bar.vm
        self.assertEqual(bar.channel_badge.text(), vm["channel"])
        self.assertEqual(bar.title_label.text(), vm["title"])
        self.assertIn(vm["title"], bar.title_label.toolTip(), "넘쳐서 …로 줄어도 전체 제목은 말풍선에 있다")
        self.assertLess(bar.title_label.width(), bar.width())
        self.assertLessEqual(bar.channel_badge.mapTo(bar, QPoint(bar.channel_badge.width(), 0)).x(), bar.width(), "긴 제목이 채널 배지를 밀어내지 않는다")
        texts = [badge.text() for badge in bar.stage_badges]
        self.assertEqual(texts, [f"{item['mark']} {item['text']}" for item in vm["stages"]])
        self.assertEqual([badge.property("flow_state") for badge in bar.stage_badges], [item["state"] for item in vm["stages"]])
        self.assertEqual(len({text[0] for text in texts}), 3, "끝남·지금·아직이 서로 다른 모양 글자로 갈린다")
        self.assertTrue(all(badge.accessibleName() for badge in bar.stage_badges))
        self.assertEqual(bar.stage_row.accessibleName(), vm["stages_a11y"])
        self.assertEqual(bar.accessibleName(), vm["a11y"])
        self.assertEqual(bar.sentence_label.plain_text(), vm["next"])
        self.check_bar_box(window, bar)


class FlowBarActionTest(Base):
    def test_every_name_the_bar_may_call_is_a_real_shell_method_and_none_of_them_confirms_or_starts_a_write(self):
        expected = {"post_review", "post_approve", "post_approve_similarity", "post_edit_open", "pages_publish", "pages_merge_check", "pages_deploy", "pages_legacy", "pages_go_settings", "post_go_blogs", "post_copy", "post_record"}
        self.assertEqual(set(fr.CALL_TARGETS), expected, "줄이 부를 수 있는 이름이 바뀌면 이 시험도 이유와 함께 바꾼다")
        for name in fr.CALL_TARGETS:
            self.assertTrue(callable(getattr(shell_module.AppShell, name, None)), name)
            self.assertNotRegex(name, r"_confirmed$|^start_|_start$|^_", name)
        self.assertEqual(set(fr.GOTO_KEYS), {"bg:review", "bg:approve", "bg:save"})

    @contextlib.contextmanager
    def stubbed(self, calls):
        """줄이 부를 수 있는 셸 메서드를 모두 **기록만 하는** 것으로 바꾼다(클래스 값이라 단추가 지어질 때 쥐는 같은 메서드도 바뀐다) — 어느 단추가 불렀는지·무슨 값으로 불렀는지만 본다."""
        with contextlib.ExitStack() as stack:
            for name in sorted(fr.CALL_TARGETS):
                def recorder(shell, *args, _name=name):
                    calls.append((_name, args))
                stack.enter_context(mock.patch.object(shell_module.AppShell, name, recorder))
            yield

    def pages_review(self, window, raw):
        """Pages 값 대화의 `검토 시작` 이 하는 일(칸 값으로 검토를 시작) — 대화 칸을 거치지 않고 같은 컨트롤러 호출을 한다."""
        posts = window.state.posts
        self.assertIsNotNone(posts.open_pages())
        status, _job = posts.start_review(S.PAGES, raw, **window.posts_write_bridge.callbacks())
        self.assertEqual(status, "started")
        window.render()
        self.wait_for(lambda: not posts.busy and posts.review is not None)
        self.idle(window)

    def scenario_table(self):
        """(이름, 글 만들기, 열고 난 뒤 준비, 기대하는 단추 이름, 기대하는 부름(메서드, 값)) — 표의 모든 `call` 이름이 한 번씩 나온다."""
        def pages(target):
            def build(rig):
                rig.put(S.PAGES_KEY, target)
            return build

        def naver(target):
            def build(rig):
                rig.put(S.NAVER_A, target)
            return build

        def reviewed(raw):
            def prepare(test, window):
                test.pages_review(window, raw)
            return prepare

        return [
            ("review", lambda rig: None, None, "review", ("post_review", (S.PAGES_KEY,))),
            ("review_naver", lambda rig: None, S.NAVER_A, "review", ("post_review", (S.NAVER_A,))),
            ("approve", lambda rig: None, reviewed(S.RAW_OK), "approve", ("post_approve", ())),
            ("edit", lambda rig: None, reviewed(S.RAW_BLOCK), "edit", ("post_edit_open", None)),
            ("publish", pages(st.APPROVED), None, "publish", ("pages_publish", ())),
            ("merge_check", pages(st.MERGE_PENDING), None, "merge_check", ("pages_merge_check", ())),
            ("deploy", pages(st.PUSHED), None, "deploy", ("pages_deploy", ())),
            ("legacy", pages(st.COMMITTED), None, "legacy", ("pages_legacy", ())),
            ("copy_all", naver(st.READY_TO_COPY), S.NAVER_A, "copy_all", ("post_copy", ("all",))),
            ("record", naver(st.COPY_COMPLETED), S.NAVER_A, "record", ("post_record", ())),
        ]

    def test_pressing_the_bar_button_calls_the_same_shell_method_with_the_same_values_as_the_existing_button(self):
        for name, build, prepare, action_name, expected in self.scenario_table():
            with self.subTest(scenario=name), S.world(*S.OPEN_WORLD):
                calls = []
                rig = Rig()
                rig.add_post("올릴 글", post_fake.sample_text() if name in ("approve", "edit") else SHORT)    # 짧은 글은 어떤 검토 값에서도 품질 관문(분량) 막힘이 있어 줄이 승인이 아니라 고치기를 가리키고 고치기 단추도 두 구역에 생긴다 — 이 두 장면은 관문을 넘는 글이어야 한다
                build(rig)
                with self.stubbed(calls):
                    window = self.make(rig)
                    try:
                        chip = prepare if isinstance(prepare, str) else None
                        self.open_post(window, rig.project_id, chip=chip)
                        if callable(prepare):
                            prepare(self, window)
                        bar = window.flow_bar
                        action = bar.vm["action"]
                        self.assertIsNotNone(action, f"{name}: 줄에 단추가 있어야 한다 — {bar.vm['step']}")
                        self.assertEqual((action["name"], action["enabled"]), (action_name, True))
                        self.assertIsNotNone(bar.action_button)
                        self.assertEqual(bar.action_button.text(), action["text"])
                        self.check_bar_box(window, bar)
                        existing = self.page_buttons(window, action["text"])
                        self.assertEqual(len(existing), 1, f"{name}: 본문에 같은 글자의 기존 단추가 하나 있어야 한다 — {action['text']}")
                        self.assertEqual(action["target"], fr.ACTIONS[action_name].target)
                        bar.action_button.click()
                        self.assertEqual(len(calls), 1, calls)
                        existing[0].click()
                        self.assertEqual(len(calls), 2, calls)
                        self.assertEqual(calls[0], calls[1], f"{name}: 줄의 단추와 기존 단추가 같은 메서드를 같은 값으로 불러야 한다")
                        self.assertEqual(calls[0][0], expected[0])
                        if expected[1] is not None:
                            self.assertEqual(calls[0][1], expected[1])
                        else:
                            self.assertEqual(len(calls[0][1]), 1, "고칠 곳(처음 포커스)을 한 값으로 넘긴다")
                        self.assertEqual(list(action["args"]), list(calls[0][1]))
                    finally:
                        window.close()
                        self.flush()

    def test_the_profile_step_button_goes_to_blog_management(self):
        """네이버 프로필이 없으면 진행 줄에 '블로그 관리로 가기' 단추가 있고, 누르면 블로그 관리로 간다(결정 D-1162 — 새 화면·쓰기 없음)."""
        rig = Rig(profiles=())
        rig.add_post("올릴 글", SHORT)
        window = self.make(rig)
        self.open_post(window, rig.project_id, chip=S.NAVER_A)
        bar = window.flow_bar
        self.assertEqual((bar.vm["step"], bar.vm["next"]), ("profile", T["flow_next_profile"]))
        self.assertIsNotNone(bar.action_button)
        self.assertEqual((bar.action_button.text(), bar.action_button.isEnabled()), (T["flow_go_blogs"], True))
        self.assertEqual(bar.vm["action"]["target"], "post_go_blogs")
        bar.action_button.click()
        self.idle(window)
        self.assertEqual(window.state.page, "blogs")

    def test_on_a_long_post_scrolled_to_the_end_the_bar_button_still_does_the_real_work_once(self):
        with S.world(*S.OPEN_WORLD):
            rig = Rig()
            rig.add_post("긴 글", LONG)
            window = self.make(rig)
            self.open_post(window, rig.project_id, chip=S.NAVER_A)
            scrollbar = window.scroll.verticalScrollBar()
            self.assertGreater(scrollbar.maximum(), 0)
            scrollbar.setValue(scrollbar.maximum())
            self.settle()
            bar = window.flow_bar
            before = self.box(window, bar)
            self.assertEqual(bar.vm["step"], "review_start")
            hit = window.childAt(bar.action_button.mapTo(window, bar.action_button.rect().center()))
            self.assertTrue(hit is bar.action_button or bar.action_button.isAncestorOf(hit), "스크롤한 채로도 줄의 단추가 맨 위에서 눌린다(가려지지 않는다)")
            QTest.mouseClick(bar.action_button, Qt.LeftButton)
            self.wait_for(lambda: window.state.posts.review is not None and not window.state.posts.busy)
            self.idle(window)
            self.assertEqual(rig.posts.calls.count("review_post"), 1, "검토는 한 번만 시작한다")
            self.assertEqual(rig.posts.projects[rig.project_id].variant(S.NAVER_A).status, st.REVIEW_REQUIRED)
            bar = window.flow_bar
            self.assertNotEqual(bar.vm["step"], "review_start", "상태가 바뀌었으니 줄도 바뀐다")
            self.assertEqual(self.box(window, bar), before, "다시 그려도 고정 줄은 같은 자리에 있다")
            self.assertEqual([badge.property("flow_state") for badge in bar.stage_badges[:2]], ["done", "now"], "가져옴은 끝났고 지금은 검토 결과를 읽고 승인하는 단계")

    def test_a_disabled_bar_button_says_why_and_pressing_it_does_nothing(self):
        with S.world(*S.OPEN_WORLD):
            rig = Rig()
            rig.add_post("병합을 기다리는 글", SHORT)
            rig.put(S.PAGES_KEY, st.MERGE_PENDING)
            rig.pages.merged.add(rig.project_id)                                                          # GitHub 에서 병합됐다고 표시 — 확인이 끝나면 '병합됨' 으로 돌아와 다음 단계(공개 확인)로 넘어간다
            window = self.make(rig)
            self.open_post(window, rig.project_id)
            bar = window.flow_bar
            self.assertEqual((bar.vm["step"], bar.vm["action"]["enabled"]), ("merge", True))
            merges = lambda: [call for call in rig.pages.calls if call[0] == "merge_check"]               # noqa: E731 — 공급자는 일을 **시작해서 풀린 뒤에야** 부름을 적는다(붙잡는 동안은 0건)
            with S.held(rig.pages, "merge_check") as (entered, release):
                bar.action_button.click()
                self.wait_for(entered.is_set)
                self.settle(8)
                bar = window.flow_bar
                action = bar.vm["action"]
                self.assertTrue(bar.vm["busy"])
                self.assertEqual((action["text"], action["enabled"], action["why"]), (T["pg_btn_merge_check"], False, T["flow_bar_busy"]))
                self.assertFalse(bar.action_button.isEnabled())
                self.assertEqual(bar.action_button.accessibleDescription(), action["why"], "꺼진 이유가 읽기용 설명으로도 있다")
                self.assertIn(action["why"], bar.action_button.toolTip())
                self.assertEqual(bar.action_button.text(), action["text"], "꺼져도 단추는 그 자리에 있다(사라지지 않는다)")
                self.assertIsNone(window.flow_action(action), "꺼진 단추는 눌러도 아무 일도 하지 않는다")
                QTest.mouseClick(bar.action_button, Qt.LeftButton)
                self.settle(4)
                self.assertEqual(merges(), [], "붙잡힌 동안은 아직 부름이 적히지 않았다 — 꺼진 단추를 눌러도 새 일이 시작되지 않았다")
                release()
            self.wait_for(lambda: not window.state.pages.busy)
            self.idle(window)
            self.assertEqual(len(merges()), 1, "병합 확인은 한 번만 일어났다(꺼진 단추는 두 번째를 시작하지 못했다)")
            self.assertEqual(window.flow_bar.vm["step"], "deploy", "병합이 끝나 다음 일(공개 확인)로 줄이 바뀌었다")
            self.assertTrue(window.flow_bar.action_button.isEnabled())

    def test_the_blogger_button_scrolls_to_the_real_card_button_and_only_gives_it_focus(self):
        with S.world(*S.WORLDS["draft"]):
            rig = Rig()
            rig.add_post("블로그에 쓸 글", LONG)
            window = self.make(rig)
            self.open_post(window, rig.project_id)
            chips = [widget for widget in window.scroll.widget().findChildren(QWidget) if str(widget.property("focus_key") or "").startswith("bg:chip:")]
            self.assertTrue(chips, "Blogger 카드의 칸 단추가 있어야 한다")
            chips[0].click()
            self.idle(window)
            bar = window.flow_bar
            action = bar.vm["action"]
            self.assertEqual((bar.vm["family"], action["mode"]), (fr.BLOGGER, "goto"), bar.vm["step"])
            self.assertTrue(action["enabled"])
            target = [widget for widget in window.scroll.widget().findChildren(QWidget) if widget.property("focus_key") == action["target"]]
            self.assertEqual(len(target), 1)
            window.scroll.verticalScrollBar().setValue(0)
            self.settle()
            writes_before = list(rig.blogger.calls)
            bar.action_button.click()
            self.settle(8)
            self.assertIs(window.focusWidget(), target[0], "카드 안의 실제 단추로 포커스가 갔다")
            view = self.view_box(window)
            self.assertTrue(view.contains(self.box(window, target[0])), f"스크롤해서 단추가 보이는 곳에 와야 한다: {self.box(window, target[0])} / {view}")
            self.assertEqual(self.box(window, bar), self.box(window, window.flow_bar))
            self.assertFalse(window.dialog.is_open, "눌러 주지 않았다 — 확인창도 없다")
            self.assertIsNone(window.state.blogger.pending)
            self.assertEqual(rig.blogger.calls, writes_before, "Blogger 공급자 호출이 늘지 않았다")


class FlowBarEditModeTest(Base):
    def start_edit(self, window):
        self.ui(window).edit_button.click()
        self.wait_for(lambda: window.state.posts.edit_mode == "editing")
        self.settle(8)
        return window._post_edit_card()

    def type_more(self, card, more):
        """본문 끝에 글을 더한다 — 글 고치기 시험들(`test_ui_qt_posts_edit`)과 같은 방식(`insertPlainText`): 한글도 그대로 들어가고 칸의 글이 바뀌었다는 신호도 같은 길로 간다."""
        card.body_input.setFocus(Qt.OtherFocusReason)
        card.body_input.moveCursor(QTextCursor.End)
        card.body_input.insertPlainText(more)
        self.settle(8)

    @both_worlds
    def test_while_editing_the_bar_has_no_button_says_so_and_stays_above_the_editor_and_the_amount_line(self):
        rig = Rig()
        rig.add_post("고칠 글", SHORT)
        window = self.make(rig)
        self.open_post(window, rig.project_id)
        card = self.start_edit(window)
        bar = window.flow_bar
        self.assertEqual(bar.vm["step"], fr.EDITING)
        self.assertIsNone(bar.action_button, "글을 고치는 동안 줄에는 단추가 없다")
        self.assertEqual(bar.sentence_label.plain_text(), T["flow_next_editing"])
        self.assertIs(self.ui(window).back_button, bar.back_button)
        self.check_bar_box(window, bar)
        self.type_more(card, " 한 줄을 더 붙였어요.")
        self.assertTrue(card.amount.isVisibleTo(window), "분량 줄이 보인다")
        window.scroll.ensureWidgetVisible(card.amount, 0, 24)
        self.settle(6)
        amount, view, rect = self.box(window, card.amount), self.view_box(window), self.box(window, bar)
        self.assertGreater(amount.top(), rect.bottom(), "분량 줄은 고정 줄 아래에 있다(가려지지 않는다)")
        self.assertTrue(view.contains(amount), "분량 줄이 본문 보이는 영역 안에 있다")
        self.assertIs(window.flow_bar, bar, "글자를 칠 때 줄을 다시 만들지 않는다")
        hit = window.childAt(card.amount.mapTo(window, card.amount.rect().center()))
        self.assertIsNotNone(hit)
        self.assertFalse(hit is bar or bar.isAncestorOf(hit), "분량 줄 자리를 고정 줄이 덮지 않았다")
        self.assertTrue(window.scroll.widget().isAncestorOf(hit), "그 자리에서 눌리는 것은 본문의 부품이다")

    @both_worlds
    def test_the_three_way_dialog_covers_the_bar_and_the_bar_cannot_take_focus_while_it_is_open(self):
        rig = Rig()
        rig.add_post("고칠 글", SHORT)
        window = self.make(rig)
        self.open_post(window, rig.project_id)
        card = self.start_edit(window)
        self.type_more(card, " 고쳤어요")
        self.assertTrue(window.state.posts.edit_dirty, "글이 바뀌었다 — 목록으로를 누르면 세 갈래 확인창이 먼저다")
        bar = window.flow_bar
        center = bar.back_button.mapTo(window, bar.back_button.rect().center())
        self.assertTrue(bar.back_button.focusPolicy() != Qt.NoFocus)
        bar.back_button.click()
        self.settle(8)
        self.assertTrue(window.dialog.is_open, "고친 곳이 있어 세 갈래 확인창이 먼저 뜬다")
        self.assertEqual(len([button for button in window.dialog.findChildren(QAbstractButton) if button.isVisibleTo(window.dialog)]), 3)
        hit = window.childAt(center)
        self.assertIsNotNone(hit)
        self.assertFalse(hit is bar or bar.isAncestorOf(hit), "확인창이 고정 줄 위에 있다 — 줄 단추 자리를 눌러도 줄이 받지 않는다")
        self.assertTrue(hit is window.dialog.scrim or hit is window.dialog or window.dialog.isAncestorOf(hit), "그 자리는 확인창의 막(전체 창을 덮는 scrim)이나 확인창이 받는다")
        self.assertEqual(bar.back_button.focusPolicy(), Qt.NoFocus, "확인창이 열린 동안 줄은 포커스를 받지 않는다")
        self.assertTrue(window.dialog.isAncestorOf(window.focusWidget()), "포커스는 확인창 안에 있다")
        QTest.keyClick(window, Qt.Key_Escape)                                     # Esc = 계속 고치기
        self.settle(8)
        self.assertFalse(window.dialog.is_open)
        self.assertEqual(window.state.posts.edit_mode, "editing", "계속 고치는 중이다")
        self.assertNotEqual(window.flow_bar.back_button.focusPolicy(), Qt.NoFocus, "확인창이 닫히면 줄이 다시 포커스를 받는다")
        self.assertIsNone(window.flow_bar.action_button)


class FlowBarKeyboardTest(Base):
    @both_worlds
    def test_tab_goes_from_the_back_button_to_the_bar_button_and_then_into_the_page(self):
        rig = Rig()
        rig.add_post("한 글", SHORT)
        window = self.make(rig)
        self.open_post(window, rig.project_id, chip=S.NAVER_A)
        bar = window.flow_bar
        self.assertIsNotNone(bar.action_button)
        bar.back_button.setFocus(Qt.TabFocusReason)
        self.settle(4)
        self.assertIs(window.focusWidget(), bar.back_button)
        window.focusNextPrevChild(True)
        self.settle(4)
        self.assertIs(window.focusWidget(), bar.action_button, "다음 Tab 은 줄의 단추")
        self.assertEqual(window.focusWidget().property("focus_key"), "flow:action")
        window.focusNextPrevChild(True)
        self.settle(4)
        self.assertTrue(window.scroll.widget().isAncestorOf(window.focusWidget()), "그다음은 본문")
        window.focusNextPrevChild(False)
        window.focusNextPrevChild(False)
        self.settle(4)
        self.assertIs(window.focusWidget(), bar.back_button, "거꾸로도 같은 차례")

    @both_worlds
    def test_when_the_bar_is_drawn_again_its_buttons_are_visible_at_once_and_the_focus_stays_on_the_button_it_was_on(self):
        """줄은 그릴 때마다 새로 만든다. 새 줄의 단추는 **그린 그 자리에서** 보이고(이벤트를 돌리기 전에 바로 본다) 같은 그리기 끝의 포커스 복원이 눌러 둔 단추의 새 것을 찾아 포커스를 준다 — `목록으로` 와 줄의 다음 할 일 단추 둘 다.
        글 상세를 열면 읽기가 끝나는 때 한 번 더 그려지므로(글 읽는 중 → 읽음) 열린 뒤의 포커스가 `목록으로` 에 남는 것도 이 길에 달려 있다."""
        rig = Rig()
        rig.add_post("한 글", SHORT)
        window = self.make(rig)
        self.open_post(window, rig.project_id, chip=S.NAVER_A)
        for key, pick in (("post:back", lambda bar: bar.back_button), ("flow:action", lambda bar: bar.action_button)):
            old_bar = window.flow_bar
            old = pick(old_bar)
            self.assertIsNotNone(old, key)
            self.assertEqual(old.property("focus_key"), key)
            old.setFocus(Qt.TabFocusReason)
            self.settle(4)
            self.assertIs(window.focusWidget(), old, f"{key}: 전제 — 포커스가 눌러 둔 단추에 있다")
            window.render()                                                           # 이벤트를 돌리지 않고 바로 본다
            new_bar = window.flow_bar
            new = pick(new_bar)
            self.assertIsNot(new_bar, old_bar, f"{key}: 줄은 다시 만들어졌다")
            self.assertIsNotNone(new, key)
            self.assertTrue(new.isVisibleTo(window), f"{key}: 다시 그린 줄의 단추가 그린 그 자리에서 보인다")
            self.assertIs(window.focusWidget(), new, f"{key}: 포커스는 눌러 둔 단추의 새 것에 있다")
            self.idle(window)
            self.assertIs(window.focusWidget(), new, f"{key}: 미뤄 둔 보이기·일이 끝난 뒤에도 같다")
            self.flush()                                                              # 옛 줄의 지우기(`deleteLater`)를 끝낸다 — `bars()` 는 지우기 전의 줄도 센다
            self.assertEqual(len(self.bars(window)), 1, f"{key}: 줄은 하나뿐이다")
            self.assertIs(window.focusWidget(), new, f"{key}: 옛 줄이 지워진 뒤에도 같다")

    def test_while_the_detail_is_still_being_read_the_bar_is_the_back_button_alone(self):
        with S.world(*S.OPEN_WORLD):
            rig = Rig()
            rig.add_post("한 글", SHORT)
            release, started = self.hold_calls(rig.posts, "load_post")
            window = self.make(rig)
            QTest.mouseClick(self.row(window, rig.project_id), Qt.LeftButton)
            self.wait_for(started.is_set)
            self.settle(8)
            bar = window.flow_bar
            self.assertIsNotNone(bar, "읽는 중에도 `목록으로` 줄은 있다")
            self.assertEqual(bar.vm["mode"], "minimal")
            self.assertEqual((bar.stage_row, bar.action_button, bar.title_label, bar.sentence_label), (None, None, None, None), "단계·단추를 지어내지 않는다")
            self.assertTrue(window.flow_host.isVisible())
            self.assertIs(self.ui(window).back_button, bar.back_button)
            self.check_bar_box(window, bar, min_view=80)
            release.set()
            self.wait_for(lambda: window.state.posts.detail_state == "normal")
            self.idle(window)
            self.assertEqual(window.flow_bar.vm["mode"], "full")


class FlowListCardTest(Base):
    @both_worlds
    def test_each_list_card_carries_the_next_step_phrase_the_table_gives_and_it_is_plain_text(self):
        rig = Rig()
        rig.add_post("승인한 글", SHORT)
        rig.put(S.PAGES_KEY, st.APPROVED)
        approved = rig.project_id
        rig.add_post("새로 가져온 글", SHORT)
        fresh = rig.project_id
        window = self.make(rig)
        vm_rows = {item["id"]: item for item in window.state.posts_view()["list"]["rows"]}
        for project_id in (approved, fresh):
            card = self.row(window, project_id)
            expected = vm_rows[project_id]["next_line"]
            self.assertTrue(expected, project_id)
            self.assertIsNotNone(card.next_label)
            self.assertEqual(card.next_label.plain_text(), expected)
            self.assertTrue(card.next_label.isVisibleTo(window))
            self.assertEqual(card.next_label.property("post_part"), "next")
        opened = window.state.pages.opened()
        if not opened["pages_push"]:
            self.assertIn(T["flow_row_off"], vm_rows[approved]["next_line"], "스위치가 닫힌 세계에서는 목록 카드가 없는 단추를 약속하지 않는다")
        else:
            self.assertNotIn(T["flow_row_off"], vm_rows[approved]["next_line"])


class FixedHome(services.HomeProvider):
    """추천 줄을 정해 둔 가짜 홈 공급자 — 홈 줄의 번호를 가짜 후보의 번호와 맞출 때 쓴다(실제 앱에서는 두 번호가 같다: `adapters` 가 후보 번호를 줄 번호로 쓴다)."""

    def __init__(self, data):
        self.data = data

    def load_home(self, progress, cancelled):
        return self.data


def home_data(rows, extra=()):
    """주어진 후보 줄(`CandidateRow`)들을 네이버 A 추천으로 놓은 홈 데이터 — 줄 번호 = 후보 번호. `extra` 는 후보 목록에 없는 번호의 줄(지워졌거나 옛 보관함의 주제)."""
    recs = tuple(services.RecommendRow(row.candidate.candidate_id, row.candidate.topic, row.candidate.scores.final, None, None) for row in rows)
    recs += tuple(services.RecommendRow(number, "목록에 없는 주제", 50, None, None) for number in extra)
    channels = (services.ChannelRead("A", rows=recs, name="예시 이름", enabled=True), services.ChannelRead("B", rows=(), name="예시 이름", enabled=True))
    return services.HomeData(topics=services.sample_topics(1), board=services.BoardData(channels, services.ListRead(), services.ListRead()), sample=True)


class FlowDeadEndTest(Base):
    """막다른 길 정리(U-10·U-16) — 발행 기록 줄의 `글 열기`·홈 서랍의 `이 주제로 초안 만들기`·위 로고. 모두 **이미 있는 길**(글 검토의 `이어서 보기`·주제 후보의 `이 주제로 만들기`·사이드바 `홈`)로 가고 새 쓰기는 없다."""

    # ---- 도우미 ----
    def sample_rows(self):
        """가짜 후보 중 — 만들 수 있는 네이버 후보·자동 초안 중지 후보·블로그가 없는 채널의 후보 하나씩. 새 공급자로 읽어서(창에 넣을 공급자의 `calls` 를 건드리지 않는다) 번호만 같다."""
        rows = FakeCandidatesProvider().load_candidates(lambda *args: None, lambda: False).rows
        return {"ok": next(row for row in rows if not row.stop and row.candidate.channel == "naver_a"), "stop": next(row for row in rows if row.stop),
                "other": next(row for row in rows if not row.stop and row.candidate.channel not in ("naver_a", "naver_b"))}

    def make_home(self, rows, *, candidates=None, size=(1366, 768), extra_rows=()):
        candidates = candidates or FakeCandidatesProvider()
        window = shell_module.AppShell(FixedHome(home_data(rows, extra_rows)), candidates=candidates, autoload=False, clock=clock_rules.FixedClock(NOW), clipboard=lambda value: self.copied.append(value) or True,
                                       url_opener=lambda url: self.opened_urls.append(url) or True, file_picker=lambda parent, title, filters: "C:/예시/내 글.md", folder_picker=lambda parent, title: "C:/예시/저장소")
        window.resize(*size)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.activateWindow()
        window.reload()
        self.wait_for(lambda: window.state.list_state != "loading")
        self.settle()
        return window, candidates

    def drawer_button(self, window, key):
        return next(button for button in window.drawer.findChildren(QAbstractButton) if button.property("focus_key") == key)

    def read_candidates(self, window):
        """주제 후보 화면을 한 번 열어 후보 목록을 읽어 둔 뒤 홈으로 돌아온다 — 서랍의 단추가 읽기를 기다리지 않는 장면."""
        window.go("topics")
        self.wait_for(lambda: window.state.candidates.data is not None and not window.state.candidates.loading)
        window.go("home")
        self.wait_for(lambda: window.state.list_state != "loading")
        self.settle()

    def click_at(self, window, point):
        """창 안의 한 점을 **마우스가 닿는 그 부품**에 누른다(겹친 막이가 있으면 막이가 받는다 — 실제 클릭과 같다)."""
        child = window.childAt(point) or window
        QTest.mouseClick(child, Qt.LeftButton, Qt.NoModifier, child.mapFrom(window, point))

    # ---- 홈 서랍 → 초안 만들기(U-10) ----
    def test_the_home_drawer_button_walks_the_candidate_path_to_a_made_draft_and_writes_nothing(self):
        rows = self.sample_rows()
        window, cands = self.make_home([rows["ok"]])
        topic_id = rows["ok"].candidate.candidate_id
        self.assertEqual(cands.calls, [], "처음에는 후보를 읽지 않았다")
        window.open_drawer(topic_id)
        self.settle()
        button = self.drawer_button(window, "drawer-make")
        self.assertEqual((button.text(), button.isEnabled()), (T["flow_drawer_make"], True))
        QTest.mouseClick(button, Qt.LeftButton)                                       # 후보를 아직 읽기 전 — 먼저 읽고(읽기만) 이어서 한다
        self.wait_for(lambda: window.state.page == "drafts")
        self.wait_for(lambda: window.state.drafts.state in ("normal", "error", "notfound", "refused"))
        self.settle()
        self.assertEqual(window.state.drafts.state, "normal", window.state.drafts.state)
        self.assertEqual(window.state.drafts.target.candidate_id, topic_id)
        self.assertEqual(window.state.drafts.target.title, rows["ok"].candidate.topic)
        self.assertEqual((window.state.drawer_id, window._drawer_return, window._flow_make_wait), (None, None, None), "서랍을 닫았고 기다리는 것·돌아갈 자리가 남지 않았다")
        self.assertEqual((cands.calls, cands.made_batches), (["load"], 0), "읽기 한 번뿐 — 후보를 만들거나 바꾸지 않는다")
        self.assertFalse(window.dialog.is_open)

    def test_when_the_candidates_are_already_read_the_button_goes_straight_on_without_reading_again(self):
        rows = self.sample_rows()
        window, cands = self.make_home([rows["ok"]])
        topic_id = rows["ok"].candidate.candidate_id
        self.read_candidates(window)
        self.assertEqual(cands.calls, ["load"])
        window.open_drawer(topic_id)
        self.settle()
        button = self.drawer_button(window, "drawer-make")
        self.assertTrue(button.isEnabled())
        QTest.mouseClick(button, Qt.LeftButton)
        self.assertEqual(window.state.page, "drafts", "읽을 것이 없으면 누르는 즉시 초안 화면으로 간다")
        self.wait_for(lambda: window.state.drafts.state in ("normal", "error", "notfound", "refused"))
        self.assertEqual((window.state.drafts.state, window.state.drafts.target.candidate_id), ("normal", topic_id))
        self.assertEqual(cands.calls, ["load"], "다시 읽지 않았다")

    def test_a_stopped_candidate_and_a_channel_without_a_blog_are_refused_with_the_reason_and_nothing_moves(self):
        cands = FakeCandidatesProvider()
        rows = self.sample_rows()
        window, _ = self.make_home([rows["stop"], rows["other"]], candidates=cands)
        self.read_candidates(window)
        for name, reason in (("stop", T["drf_make_why_stop"]), ("other", T["drf_make_why_channel"])):
            with self.subTest(which=name):
                topic_id = rows[name].candidate.candidate_id
                window.open_drawer(topic_id)
                self.settle()
                button = self.drawer_button(window, "drawer-make")
                self.assertFalse(button.isEnabled())
                self.assertEqual(button.accessibleDescription(), reason, "꺼진 이유를 읽는 프로그램도 안다")
                self.assertIn(reason, button.toolTip())
                self.assertFalse(window.home_make_draft(topic_id), "꺼 둔 단추를 코드로 불러도 초안 화면을 열지 않는다")
                self.assertEqual(window.toast.text(), reason)
                self.assertEqual((window.state.page, window.state.drafts.target, window.state.drawer_id), ("home", None, topic_id))
                window.close_drawer()
                self.settle()
        self.assertEqual(cands.calls, ["load"])

    def test_a_topic_the_candidate_list_does_not_have_is_said_to_be_gone_and_the_drawer_stays(self):
        cands = FakeCandidatesProvider()
        ok = self.sample_rows()["ok"]
        window, _ = self.make_home([ok], candidates=cands, extra_rows=("zz-no-such-candidate",))
        window.open_drawer("zz-no-such-candidate")
        self.settle()
        button = self.drawer_button(window, "drawer-make")
        self.assertTrue(button.isEnabled(), "읽기 전에는 단추를 켜 둔다 — 누르면 읽고 이어 간다")
        QTest.mouseClick(button, Qt.LeftButton)
        self.wait_for(lambda: window.toast.text() == T["flow_drawer_gone"])
        self.assertEqual((window.state.page, window.state.drawer_id, window._flow_make_wait, window.state.drafts.target), ("home", "zz-no-such-candidate", None, None))
        self.settle()
        button = self.drawer_button(window, "drawer-make")
        self.assertFalse(button.isEnabled(), "목록을 읽은 뒤에는 찾지 못하는 주제의 단추가 꺼져 있다")
        self.assertEqual(button.accessibleDescription(), T["flow_drawer_gone"])

    def test_a_failed_candidate_read_stops_the_waiting_and_says_so(self):
        failing = FakeCandidatesProvider(fail={"load": CandidateFailure(text.T["cand_error_desc"], code="SAMPLE_CANDIDATES_UNREADABLE", kind="corrupt")})
        ok = self.sample_rows()["ok"]
        window, _ = self.make_home([ok], candidates=failing)
        window.open_drawer(ok.candidate.candidate_id)
        self.settle()
        QTest.mouseClick(self.drawer_button(window, "drawer-make"), Qt.LeftButton)
        self.wait_for(lambda: window.toast.text() == T["flow_drawer_load_failed"])
        self.assertEqual((window.state.page, window._flow_make_wait, window.state.drafts.target), ("home", None, None))

    def test_leaving_before_the_candidate_read_ends_does_not_start_a_draft_afterwards(self):
        cands = FakeCandidatesProvider()
        ok = self.sample_rows()["ok"]
        release, started = self.hold_calls(cands, "load")
        window, _ = self.make_home([ok], candidates=cands)
        window.open_drawer(ok.candidate.candidate_id)
        self.settle()
        QTest.mouseClick(self.drawer_button(window, "drawer-make"), Qt.LeftButton)
        self.wait_for(started.is_set)
        self.assertEqual(window._flow_make_wait, ok.candidate.candidate_id)
        window.go("settings")                                                          # 읽는 동안 다른 메뉴로 떠난다
        self.settle(4)
        release.set()
        self.wait_for(lambda: not window.state.candidates.loading)
        self.settle(8)
        self.assertEqual((window.state.page, window.state.drafts.target, window._flow_make_wait), ("settings", None, None), "떠난 뒤에 읽기가 끝나도 초안 화면으로 끌려가지 않는다")

    # ---- 발행 기록 줄의 `글 열기` → 그 글의 상세(U-16) ----
    @both_worlds
    def test_the_history_row_button_opens_that_post_in_the_review_screen_on_the_rows_platform(self):
        rig = Rig()
        rig.add_post("발행 기록의 글", SHORT)
        rig.put(S.PAGES_KEY, st.APPROVED)
        rig.put(S.NAVER_B, st.READY_TO_COPY)
        project_id = rig.project_id
        rig.add_post("다른 글", SHORT)
        window = self.make(rig)
        window.go("history")
        self.wait_for(lambda: window.state.history.state != "loading" and not window.state.history.loading)
        self.settle()
        buttons = window.screen_widget.history_ui.open_buttons
        self.assertIn(f"{project_id}:{S.NAVER_B}", buttons)
        self.assertEqual(buttons[f"{project_id}:{S.NAVER_B}"].text(), T["flow_hist_open"])
        QTest.mouseClick(buttons[f"{project_id}:{S.NAVER_B}"], Qt.LeftButton)
        self.wait_for(lambda: window.state.page == "posts" and window.state.posts.open_id == project_id and window.state.posts.detail_state == "normal")
        self.idle(window)
        self.assertEqual((window.state.posts.platform, window.state.resume), (S.NAVER_B, None), "그 줄의 플랫폼으로 열렸고 따로 둔 글은 쓰였다")
        bar = window.flow_bar
        self.assertIsNotNone(bar)
        self.assertEqual(bar.vm["title"], "발행 기록의 글")
        self.assertEqual(window.focusWidget().property("focus_key"), "post:back", "열린 뒤 포커스는 `목록으로` 에 있다")
        self.assertEqual(window._flow_open_wanted, None)

    def test_a_history_row_with_no_post_behind_it_says_so_and_stays_on_the_list(self):
        rig = Rig()
        rig.posts.history_examples = True                                            # 글 검토와 이어져 있지 않은 예시 줄(`exh0000N`)
        window = self.make(rig)
        window.go("history")
        self.wait_for(lambda: window.state.history.state != "loading" and not window.state.history.loading)
        self.settle()
        buttons = window.screen_widget.history_ui.open_buttons
        self.assertIn("exh00001:naver_a", buttons)
        QTest.mouseClick(buttons["exh00001:naver_a"], Qt.LeftButton)
        self.wait_for(lambda: window.state.page == "posts" and window.toast.text() == T["flow_hist_open_gone"])
        self.idle(window)
        self.assertEqual((window.state.posts.open_id, window.state.resume, window._flow_open_wanted), (None, None, None))
        self.assertIsNone(window.flow_bar)

    # ---- 위 로고 → 홈(U-16) ----
    def test_the_logo_area_goes_home_by_mouse_only_and_nothing_else_in_the_bar_does(self):
        rig = Rig()
        rig.add_post("한 글", SHORT)
        window = self.make(rig)
        window.go("settings")
        self.idle(window)
        bar = window.topbar
        rect = bar.brand_rect()
        self.assertTrue(rect.isValid() and rect.width() > 60, rect)
        inside = bar.mapTo(window, rect.center())
        outside = bar.mapTo(window, QPoint(bar.width() - 20, bar.height() // 2))
        self.assertEqual((bar.focusPolicy(), bar.findChildren(QAbstractButton)), (Qt.NoFocus, []), "키보드 정거장을 늘리지 않았다(키보드 길은 사이드바 `홈`)")
        self.assertEqual(bar.icon.toolTip(), T["flow_logo_tip"])
        with mock.patch.object(window, "go", wraps=window.go) as go:
            self.click_at(window, outside)
            go.assert_not_called()
            QTest.mousePress(window.childAt(inside), Qt.LeftButton, Qt.NoModifier, window.childAt(inside).mapFrom(window, inside))     # 로고에서 눌러 바깥에서 떼면 취소(일반 단추와 같다)
            QTest.mouseRelease(window.childAt(outside), Qt.LeftButton, Qt.NoModifier, window.childAt(outside).mapFrom(window, outside))
            go.assert_not_called()
            self.click_at(window, inside)
            go.assert_called_once_with("home")
        self.idle(window)
        self.assertEqual(window.state.page, "home")

    def test_the_logo_does_nothing_while_a_dialog_or_a_drawer_covers_the_window(self):
        rig = Rig()
        rig.add_post("한 글", SHORT)
        window = self.make(rig)
        window.go("home")
        window.reload()                                                            # 자동 읽기가 꺼져 있다(`autoload=False`) — 홈 목록은 읽기를 시켜야 읽힌다(`go("home")` 만으로는 `list_state` 가 풀리지 않는다)
        self.wait_for(lambda: window.state.list_state != "loading")
        self.settle()
        inside = window.topbar.mapTo(window, window.topbar.brand_rect().center())
        with mock.patch.object(window, "go", wraps=window.go) as go:
            window.show_sample_info("posts")                                           # 대화상자 — 막이가 앱 바까지 덮는다
            self.settle()
            self.assertTrue(window.dialog.is_open)
            self.assertIsNot(window.childAt(inside), window.topbar.icon)
            self.click_at(window, inside)
            go.assert_not_called()
            window.escape()
            self.settle(4)
            self.assertFalse(window.dialog.is_open)
            first = [row["id"] for item in window.state.home_view()["board"]["recommend"] for row in item["rows"]][0]
            window.open_drawer(first)                                                  # 서랍 — 막이가 앱 바까지 덮는다
            self.settle(8)
            self.assertTrue(window.drawer.is_open)
            self.assertIsNot(window.childAt(inside), window.topbar.icon)
            self.click_at(window, inside)
            go.assert_not_called()


if __name__ == "__main__":
    unittest.main()
