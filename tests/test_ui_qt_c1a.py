"""UI-C1a(틀 Shell)의 Qt 시험 — 창을 띄우지 않고(offscreen) 상단 앱 바(시계·좁은 폭)·사이드바·'다음 단계' 목록·위험 단추/배지 상태 색·Windows 125% 를 확인한다.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다). 순수 규칙(시계 글·분 경계·좁은 폭 순서·상세 창·버전)은 `test_ui_c1a_core.py` 가 PySide6 없이 지킨다 — 여기서는 **그려진 모습**·배치·키보드·접근 이름을 본다.

지키는 것:
  · 상단 앱 바: 높이 60·잎+ChanceBlog+소개+날짜·시간뿐(단추 0 — 설정 아이콘·검색·알림·사용자·날씨·창 조절 없음)·가짜 시계의 글·분 경계에서만 글자 갱신(한 번 기다리는 타이머)·좁은 폭에서 소개 먼저 숨김→날짜 줄임·겹침 없음.
  · 사이드바: 폭 208·묶음 이름은 실제 메뉴가 있는 묶음에만·실제 Navigation 은 홈·설정뿐·현재 메뉴 색·'다음 단계' 목록(클릭 불가·Tab 제외·55% 섞은 토큰 색·'준비 중' 배지·가리켜도 변화 없음·기본 커서)·
    미완성 화면으로 가는 길 0(소스·실행 모두)·하단은 브랜드와 버전뿐('개발 버전' 표시)·최소 창(900×560)에서 안 넘침.
  · 굳은 배치: 다시 그린 직후·창 크기를 바꾼 뒤 추천 줄·글 줄이 '누르는 칸 최소 높이' 로 눌려 제목이 잘리지 않는다(논리 1280×720 의 서랍 닫기·폭 900~1920 끌기 — UI-C1d 에서 새 홈의 줄로 바꿨다).
  · 접근성 색 상태: 위험 단추·의미 배지 세 종(추천·가격변화·주의)의 Default·Hover·Pressed·Disabled 색과 대비, Windows 125% 흉내(`QT_SCALE_FACTOR=1.25` 자식 프로세스)에서 글자 잘림 0·누르는 칸 36px 이상.
"""
import ast
import datetime
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from chanceblog_desktop.ui.core import app_state, clock as clock_rules, services, text, tokens, version as version_rules  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QWidget
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import board as board_module
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import shell as shell_module
    from chanceblog_desktop.ui.qt import sidebar as sidebar_module
    from chanceblog_desktop.ui.qt import theme
    from chanceblog_desktop.ui.qt.sidebar import SoonItem
    from chanceblog_desktop.ui.qt.topbar import TopBar

COLORS = tokens.palette()
FRIDAY = datetime.datetime(2026, 11, 6, 20, 10, 0)
SAMPLE_NEXT_STEPS = (("later", "nav_history", "calendar_check"),)                                       # 의도적 갱신(글 흐름 1b, D-651): 실제 '다음 단계' 목록은 비었다(발행 기록이 실제 메뉴가 됐다) — 상자의 모양 규칙은 이 시험용 사본으로 계속 지킨다


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class QtBase(unittest.TestCase):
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

    def make(self, provider=None, size=(1440, 900), clock=None, **kwargs):
        fake = clock or clock_rules.FixedClock(FRIDAY)
        window = shell_module.AppShell(provider or services.FakeHomeProvider(), autoload=False, clipboard=lambda _t: True, clock=fake, **kwargs)
        window.resize(*size)
        window.show()
        self.addCleanup(window.close)
        window.reload()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.list_state != "loading", 10))
        self.settle()
        return window

    def make_with_soon(self, **kwargs):
        """의도적 갱신(글 흐름 1b, D-651): 실제 앱의 '다음 단계' 목록은 비었다 — 그 상자(누를 수 없음·Tab 제외·준비 중 배지·55% 섞은 색)의 모양 규칙은 지우지 않고 **목록을 시험이 채운 사본**(`SAMPLE_NEXT_STEPS`)으로 계속 지킨다."""
        with mock.patch.object(sidebar_module, "NEXT_STEPS", SAMPLE_NEXT_STEPS):
            return self.make(**kwargs)

    def bar(self, clock=None, width=1200):
        bar = TopBar(clock or clock_rules.FixedClock(FRIDAY))
        bar.resize(width, tokens.FRAME["app_bar"])
        bar.show()
        self.addCleanup(bar.close)
        self.settle()
        return bar

    def width_for(self, bar, available):
        """바의 남은 폭(`measures()[0]`)이 `available` 이 되는 바 폭."""
        return bar.width() - bar.measures()[0] + available


class TopBarTest(QtBase):
    def test_the_bar_is_60_high_and_holds_only_leaf_name_tagline_and_date_and_no_buttons(self):
        window = self.make()
        bar = window.topbar
        self.assertEqual(bar.height(), tokens.FRAME["app_bar"])
        self.assertEqual(bar.height(), 60)
        self.assertEqual([label.plain_text() for label in (bar.name, bar.tagline)], ["ChanceBlog", "고르고 · 만들고 · 복사하기"])
        self.assertEqual(bar.date_label.plain_text(), "2026년 11월 6일 (금) 20:10")
        self.assertEqual(bar.findChildren(QAbstractButton), [], "상단 앱 바에는 단추가 하나도 없다 — 설정 아이콘·검색·알림·사용자·날씨·창 조절 없음")
        texts = [label.text() for label in bar.findChildren(QLabel)]
        self.assertEqual(sorted(texts), sorted(["ChanceBlog", "고르고 · 만들고 · 복사하기", "2026년 11월 6일 (금) 20:10"]))        # 글은 이 셋뿐(잎 아이콘은 글이 없는 그림 칸)
        self.assertEqual(len(bar.findChildren(theme.IconWidget)), 1)

    def test_the_settings_icon_is_gone_from_the_whole_window_and_the_sidebar_is_the_only_way_to_settings(self):
        window = self.make()
        keys = {widget.property("focus_key") for widget in window.findChildren(QWidget)}
        self.assertNotIn("top-settings", keys)
        self.assertTrue(window.nav_buttons["settings"].isVisible())
        window.nav_buttons["settings"].click()
        self.settle()
        self.assertEqual(window.state.page, "settings")

    def test_name_and_tagline_sizes_are_20_and_13(self):
        bar = self.bar()
        self.assertEqual((bar.name.font().pixelSize(), bar.tagline.font().pixelSize()), (20, 13))
        self.assertEqual(bar.name.property("role"), "h2")

    def test_the_leaf_starts_at_the_left_margin_and_the_date_hugs_its_text_at_the_right_end(self):
        bar = self.bar(width=1200)
        margin = tokens.SPACE["6"]
        self.assertEqual(bar.icon.geometry().left(), margin)                                          # 잎은 왼쪽 여백에서 시작
        self.assertEqual(bar.date_label.geometry().right() + 1, bar.width() - margin)                  # 날짜는 오른쪽 여백 바로 안쪽에서 끝난다
        for label in (bar.name, bar.tagline, bar.date_label):
            self.assertEqual(label.width(), label.sizeHint().width(), label.plain_text())              # 남는 폭은 날짜 앞의 늘어나는 빈 칸이 가져간다 — 글자 칸이 늘어 날짜 글이 가운데로 오지 않는다
        self.assertGreater(bar.date_label.geometry().left() - bar.tagline.geometry().right(), 300)     # 소개와 날짜 사이가 비어 있다

    def test_the_date_is_the_injected_clock_not_the_system_time(self):
        fake = clock_rules.FixedClock(datetime.datetime(2031, 3, 9, 7, 5))                # 2031-03-09 는 일요일 — 실제 오늘과 다른 날
        bar = self.bar(fake)
        self.assertEqual(bar.date_label.plain_text(), "2031년 3월 9일 (일) 07:05")
        self.assertNotEqual(bar.date_label.plain_text(), clock_rules.date_levels(datetime.datetime.now())[0])        # 컴퓨터의 실제 시각이 아니라 넣어 준 시계의 시각

    def test_the_text_changes_only_on_the_minute_boundary_and_only_that_label_is_set(self):
        fake = clock_rules.FixedClock(datetime.datetime(2026, 11, 6, 20, 10, 30, 500000))
        bar = self.bar(fake)
        spy = mock.Mock(wraps=bar.date_label.set_text)
        bar.date_label.set_text = spy
        apply_spy = mock.Mock(wraps=bar._apply)                                            # 같은 분 안에서는 폭을 다시 재지도 않는다(앱을 느리게 하지 않는다)
        bar._apply = apply_spy
        for second, micro in ((31, 0), (45, 250000), (59, 999000)):                        # 같은 분 안에서는 몇 번 깨어나도 글을 다시 쓰지 않는다
            fake.set(datetime.datetime(2026, 11, 6, 20, 10, second, micro))
            bar.tick()
            self.assertEqual(bar.date_label.plain_text(), "2026년 11월 6일 (금) 20:10", (second, micro))
        self.assertEqual((spy.call_count, apply_spy.call_count), (0, 0))
        fake.set(datetime.datetime(2026, 11, 6, 20, 11, 0, 20000))                         # 분이 바뀐 직후
        bar.tick()
        self.assertEqual(bar.date_label.plain_text(), "2026년 11월 6일 (금) 20:11")
        self.assertEqual((spy.call_count, apply_spy.call_count), (1, 1))
        fake.set(datetime.datetime(2026, 11, 6, 23, 59, 59, 900000))                       # 자정을 넘기면 날짜도 바뀐다
        bar.tick()
        fake.set(datetime.datetime(2026, 11, 7, 0, 0, 0, 30000))
        bar.tick()
        self.assertEqual(bar.date_label.plain_text(), "2026년 11월 7일 (토) 00:00")

    def test_the_timer_is_a_single_shot_for_the_next_minute_not_a_seconds_tick(self):
        for second, micro in ((0, 0), (30, 500000), (45, 0), (59, 999000)):
            fake = clock_rules.FixedClock(datetime.datetime(2026, 11, 6, 20, 10, second, micro))
            bar = self.bar(fake)
            self.assertTrue(bar.timer.isSingleShot())
            self.assertTrue(bar.timer.isActive())
            expected = clock_rules.ms_until_next_minute(fake.now()) + clock_rules.TICK_MARGIN_MS
            self.assertEqual(bar.timer.interval(), expected, (second, micro))
            if second <= 45:
                self.assertGreaterEqual(bar.timer.interval(), 14000, "분이 바뀌기 전에는 깨어나지 않는다(초 단위 갱신이 아니다)")

    def test_the_real_timer_fires_at_the_boundary_and_redraws(self):
        fake = clock_rules.FixedClock(datetime.datetime(2026, 11, 6, 20, 10, 59, 980000))      # 다음 분까지 20ms
        bar = self.bar(fake)
        self.assertEqual(bar.date_label.plain_text(), "2026년 11월 6일 (금) 20:10")
        self.assertLess(bar.timer.interval(), 200)
        fake.set(datetime.datetime(2026, 11, 6, 20, 11, 0, 5000))                             # 시계를 분 경계 뒤로 보낸다(스스로 흐르지 않는 가짜 시계)
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: bar.date_label.plain_text().endswith("20:11"), 3), "타이머가 분 경계에서 글자를 바꿨어야 한다")
        self.assertGreater(bar.timer.interval(), 50000, "다시 건 타이머는 다음 분 경계까지 한 번 기다린다")

    def test_the_bar_stays_the_same_widget_across_screens_and_keeps_the_clock_text(self):
        window = self.make()
        bar, text_before = window.topbar, window.topbar.date_label.plain_text()
        window.nav_buttons["settings"].click()
        self.settle()
        self.assertIs(window.topbar, bar)
        self.assertEqual(window.topbar.date_label.plain_text(), text_before)
        self.assertTrue(bar.isVisible())

    def test_screen_readers_always_get_the_full_date_and_the_bar_has_a_name(self):
        bar = self.bar()
        self.assertEqual(bar.date_label.accessibleName(), "현재 날짜와 시간 2026년 11월 6일 (금) 20:10")
        self.assertEqual(bar.accessibleName(), text.T["topbar_a11y"])

    def test_the_shell_gets_the_clock_and_uses_it_for_the_diagnostic_time_too(self):
        fake = clock_rules.FixedClock(datetime.datetime(2031, 3, 9, 7, 5, 9))
        window = self.make(clock=fake)
        self.assertIs(window.clock, fake)
        window.state.apply_failure(services.ServiceFailure("연결이 끊겼어요.", code="X_Y"), window.clock.now())
        self.assertEqual(window.state.failed_at, datetime.datetime(2031, 3, 9, 7, 5, 9))

    def test_without_a_clock_the_shell_uses_the_system_clock(self):
        window = shell_module.AppShell(services.FakeHomeProvider(), autoload=False, clipboard=lambda _t: True)
        self.addCleanup(window.close)
        self.assertIsInstance(window.clock, clock_rules.SystemClock)


class TopBarNarrowTest(QtBase):
    def test_everything_shows_when_there_is_room(self):
        bar = self.bar(width=1200)
        self.assertTrue(bar.tagline.isVisible())
        self.assertEqual(bar.plan, clock_rules.TopbarPlan(True, 0))
        self.assertEqual(bar.date_label.toolTip(), "")

    def test_the_tagline_hides_first_and_only_then_the_date_gets_shorter(self):
        bar = self.bar(width=1200)
        _available, tagline, dates, gap = bar.measures()
        steps = ((tagline + gap + dates[0], True, 0), (tagline + gap + dates[0] - 1, False, 0), (dates[0], False, 0), (dates[0] - 1, False, 1), (dates[1], False, 1), (dates[1] - 1, False, 2))
        for available, shown, level in steps:
            bar.resize(self.width_for(bar, available), tokens.FRAME["app_bar"])
            self.settle(3)
            self.assertEqual((bar.tagline.isVisible(), bar.plan.level), (shown, level), available)
            self.assertEqual(bar.date_label.plain_text(), bar.levels[level], available)
            self.assertEqual(bar.date_label.toolTip(), bar.levels[0] if level else "", "줄여 보일 때는 전체 날짜가 말풍선으로 나온다")
            self.assertEqual(bar.date_label.accessibleName(), text.T["clock_a11y"].format(text=bar.levels[0]), "화면 읽기 프로그램에는 늘 전체 날짜")

    def test_the_measured_room_matches_the_real_room_between_the_tagline_and_the_date(self):
        bar = self.bar(width=1200)
        available, tagline, dates, gap = bar.measures()
        real_free = bar.date_label.geometry().left() - (bar.tagline.geometry().right() + 1) - 2 * gap      # 소개와 날짜 사이 '늘어나는 빈 칸' 의 실제 폭(양쪽 간격을 뺀 것)
        planned_free = available - tagline - gap - dates[0]                                                  # 판단에 쓴 남은 폭에서 소개·간격·날짜를 뺀 값
        self.assertLessEqual(abs(real_free - planned_free), 6, (real_free, planned_free))                  # 간격 개수(3개)를 잘못 세면 간격(12px)만큼 벗어난다 — 그 어긋남이 경계 판단을 12px 밀어 낸다

    def test_the_three_date_levels_are_the_documented_ones_and_nothing_overlaps_at_any_step(self):
        bar = self.bar(width=1200)
        self.assertEqual(bar.levels, ("2026년 11월 6일 (금) 20:10", "11월 6일 (금) 20:10", "11/6 20:10"))
        _available, tagline, dates, gap = bar.measures()
        for available in range(tagline + gap + dates[0] + 20, dates[2] - 1, -7):
            bar.resize(self.width_for(bar, available), tokens.FRAME["app_bar"])
            self.settle(2)
            date_box = bar.date_label.geometry()
            self.assertLessEqual(date_box.right(), bar.width() - tokens.SPACE["6"] + 1, available)         # 오른쪽 여백 안에
            self.assertGreaterEqual(date_box.width(), bar.date_label.fontMetrics().horizontalAdvance(bar.date_label.plain_text()), "날짜 글자가 칸보다 길지 않다(잘림 없음)")
            if bar.tagline.isVisible():
                self.assertLess(bar.tagline.geometry().right(), date_box.left(), available)                  # 소개 문구와 날짜가 겹치지 않는다
            self.assertLess(bar.name.geometry().right(), date_box.left(), available)

    def test_the_shortest_level_is_kept_even_when_nothing_fits(self):
        bar = self.bar(width=1200)
        bar.setMinimumWidth(0)                                                            # 레이아웃의 최소 폭보다 좁게 줄여 본다(실제 창은 최소 900 이라 여기까지 오지 않는다)
        bar.resize(120, tokens.FRAME["app_bar"])
        self.settle(3)
        self.assertEqual((bar.tagline.isVisible(), bar.plan.level), (False, 2))
        self.assertEqual(bar.date_label.plain_text(), "11/6 20:10")

    def test_the_minimum_window_shows_everything_and_a_roomy_one_too(self):
        for size in ((900, 560), (1180, 720), (1366, 768), (1536, 864), (1920, 1080)):
            window = self.make(size=size)
            self.assertTrue(window.topbar.tagline.isVisible(), size)
            self.assertEqual(window.topbar.plan.level, 0, size)
            self.assertLess(window.topbar.name.geometry().right(), window.topbar.tagline.geometry().left(), size)
            self.assertLess(window.topbar.tagline.geometry().right(), window.topbar.date_label.geometry().left(), size)


QT_DIR = ROOT / "src" / "chanceblog_desktop" / "ui" / "qt"
REAL = {"home", "topics", "drafts", "posts", "history", "seed", "blogs", "settings"}                               # 의도적 갱신(P4b, D-210): 블로그 관리가 완성돼 실제 메뉴에 올랐다(데이터·관리 묶음) / 의도적 갱신(Seed 관리, D-230): Seed 관리도 같은 묶음에 올랐다 / 의도적 갱신(P4d, D-270): 주제 후보도 완성돼 핵심 작업 묶음에 올랐다 / 의도적 갱신(P4e, D-282): 초안 작성도 완성돼 핵심 작업 묶음의 주제 후보 다음에 올랐다 / 의도적 갱신(글 흐름 1a, D-633): 글 검토 메뉴가 초안 작성 다음에 올랐다 / 의도적 갱신(글 흐름 1b, D-651): 발행 기록이 다음 단계 목록에서 실제 메뉴로 올라 글 검토 다음에 놓였다(메뉴 여덟)


def hexed(image, x, y):
    return image.pixelColor(int(x), int(y)).name().upper()


def count_color(image, color, tolerance=0):
    target = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    found = 0
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = image.pixelColor(x, y)
            if pixel.alpha() > 200 and all(abs(a - b) <= tolerance for a, b in zip((pixel.red(), pixel.green(), pixel.blue()), target, strict=True)):
                found += 1
    return found


class SidebarTest(QtBase):
    def test_the_sidebar_is_208_wide_inside_184_to_208_with_the_document_background_and_right_line(self):
        window = self.make()
        side = window.sidebar
        self.assertEqual(side.width(), tokens.FRAME["sidebar"])
        self.assertEqual(side.width(), 208)                                                        # 범위의 끝 — 1366×768/100% 의 홈 모양을 그대로 두려는 값(D-172)
        self.assertTrue(184 <= side.width() <= 208)
        image = window.grab().toImage()
        top = window.topbar.height()
        self.assertEqual(hexed(image, 4, top + 300), COLORS["bg_sidebar"].upper())                  # 사이드바 바탕 #F7F9FC
        self.assertEqual(hexed(image, side.width() - 1, top + 300), COLORS["sidebar_border"].upper())          # 오른쪽 선 #E3E9F2
        self.assertEqual(hexed(image, side.width() + 6, top + 300), COLORS["bg_app"].upper())

    def test_group_names_show_only_for_groups_that_have_a_real_menu(self):
        """의도적 갱신(P4b, D-210): 데이터·관리 묶음에 블로그 관리가 올라 이제 세 묶음 이름이 모두 보인다. '실제 메뉴가 없는 묶음은 이름도 보이지 않는다' 는 규칙은 그대로이고, 아래에서 데이터 묶음을 일부러 비워 다시 확인한다."""
        side = self.make().sidebar
        self.assertEqual(list(side.group_titles), ["core", "system"])                               # 의도적 갱신(Track A P2, D-1186): 일상 메뉴 넷을 일상 작업·시스템 둘로 묶어 데이터·관리 묶음이 없어졌다
        self.assertEqual([label.plain_text() for label in side.group_titles.values()], ["일상 작업", "시스템"])
        self.assertEqual({label.property("role") for label in side.group_titles.values()}, {"micro"})
        emptied = tuple((key, label, () if key == "system" else menus) for key, label, menus in app_state.NAV_GROUPS)
        with mock.patch.object(app_state, "NAV_GROUPS", emptied):
            side = self.make().sidebar
        self.assertEqual(list(side.group_titles), ["core"])
        self.assertNotIn("시스템", {label.plain_text() for label in side.findChildren(UI.Label)}, "실제 메뉴가 없는 묶음은 이름도 보이지 않는다")

    def test_the_real_menu_is_home_and_settings_and_the_current_one_gets_the_new_colors(self):
        window = self.make()
        self.assertEqual(list(window.nav_buttons), ["today", "write", "history", "settings"])   # 의도적 갱신(P4e, D-282): 초안 작성이 주제 후보 다음에 올랐다 / 의도적 갱신(P4b, D-210): 블로그 관리가 메뉴에 올랐다 / 의도적 갱신(Seed 관리, D-230): Seed 관리가 블로그 관리 앞에 올랐다 / 의도적 갱신(P4d, D-270): 주제 후보가 홈 다음에 올랐다 / 의도적 갱신(글 흐름 1a, D-633): 글 검토 메뉴가 초안 작성 다음에 올랐다 / 의도적 갱신(글 흐름 1b, D-651): 발행 기록이 다음 단계 목록에서 실제 메뉴로 올라 글 검토 다음에 놓였다(메뉴 여덟)
        self.assertEqual([button.accessibleName() for button in window.nav_buttons.values()], ["오늘 할 일 메뉴로 이동", "글쓰기 메뉴로 이동", "발행 기록 메뉴로 이동", "설정 메뉴로 이동"])   # 의도적 갱신(Track A P2, D-1186): 사이드바 일상 메뉴 넷(오늘 할 일·글쓰기·발행 기록·설정)
        for button in window.nav_buttons.values():
            self.assertTrue(42 <= button.height() <= 46, button.height())                          # 문서의 메뉴 높이 42~46
            self.assertEqual(button.cursor().shape(), Qt.PointingHandCursor)
        home = window.nav_buttons["today"]
        self.assertTrue(home.isChecked())
        image = window.grab().toImage()
        spot = home.mapTo(window, QPoint(home.width() - 14, home.height() // 2))
        self.assertEqual(hexed(image, spot.x(), spot.y()), COLORS["nav_current_bg"].upper())      # 현재 메뉴 면 #DCEAFF
        self.assertGreater(count_color(home.grab().toImage(), COLORS["nav_current_text"], 40), 20)    # 글자·아이콘 #1F61BC
        other = window.nav_buttons["settings"]
        spot = other.mapTo(window, QPoint(other.width() - 14, other.height() // 2))
        self.assertEqual(hexed(image, spot.x(), spot.y()), COLORS["bg_sidebar"].upper())          # 현재가 아닌 메뉴는 면이 없다
        window.nav_buttons["settings"].click()
        self.settle()
        self.assertTrue(window.nav_buttons["settings"].isChecked() and not window.nav_buttons["today"].isChecked())

    def test_the_real_next_steps_list_is_empty_and_the_box_is_not_drawn_and_history_is_a_real_menu(self):
        """글 흐름 1b(D-651): 발행 기록이 실제 메뉴가 되어 다음 단계 목록이 비었다 — 사이드바는 목록이 비면 상자를 만들지 않고, 메뉴는 여덟이며 발행 기록이 글 검토 다음에 있다."""
        self.assertEqual(app_state.NEXT_STEPS, ())
        window = self.make()
        self.assertIsNone(window.sidebar.soon_list)
        self.assertEqual(list(window.nav_buttons)[2:], ["history", "settings"])       # 의도적 갱신(Track A P2, D-1186): 일상 메뉴 넷 — 발행 기록 다음에 설정
        self.assertEqual(window.nav_buttons["history"].accessibleName(), "발행 기록 메뉴로 이동")
        self.assertEqual([label.plain_text() for label in window.sidebar.findChildren(UI.Label) if label.plain_text() in ("다음 단계", "준비 중")], [], "다음 단계 제목도 준비 중 배지도 없다")

    def test_the_next_steps_list_has_the_five_unfinished_names_with_a_soon_badge_each(self):
        window = self.make_with_soon()
        box = window.sidebar.soon_list
        self.assertEqual(box.accessibleName(), "준비 중 — 아직 열 수 없는 화면")
        self.assertEqual(box.title.plain_text(), "다음 단계")
        items = box.items
        self.assertEqual([item.name.text() for item in items], ["발행 기록"])        # 의도적 갱신(P4e, D-282): 초안 작성도 완성돼 실제 메뉴로 올라가 아직 열 수 없는 화면은 하나(발행 기록)다 / 의도적 갱신(P4b, D-210): 블로그 관리는 완성돼 실제 메뉴로 올라갔다 / 의도적 갱신(Seed 관리, D-230): Seed 관리도 완성돼 올라가 아직 열 수 없는 화면은 셋이다 / 의도적 갱신(P4d, D-270): 주제 후보도 완성돼 올라가 아직 열 수 없는 화면은 둘이다(초안 작성·발행 기록)
        for item in items:
            self.assertIsInstance(item, SoonItem)
            self.assertEqual(item.badge.text(), "준비 중")                                          # 색만이 아니라 글자
            self.assertEqual(item.badge.property("badge"), "muted")                               # 의미 배지 중 중립 종류
            self.assertEqual(item.accessibleName(), f"{item.name.text()}, 준비 중")
            self.assertTrue(item.badge.isVisible() and item.name.isVisible() and item.icon.isVisible())
            # 의도적 갱신(P4e, D-282): 메뉴 하나(48)가 늘고 이 줄 하나(32)가 줄어 사이드바가 516 이 되어 최소 창의 한도 500 을 넘으므로, 누르는 칸이 아닌 이 줄의 높이를 배지 높이(24)로 줄였다(위아래 여백·묶음 이름 아래 여백과 함께 492)
            self.assertEqual(item.minimumHeight(), tokens.SIZE["badge_h"])                          # 줄 높이는 24 아래로 줄지 않는다(누르는 칸이 아니라 읽기 편한 줄 높이 — 최소 창 안에 사이드바가 들어가는 값)
            self.assertGreaterEqual(item.height(), tokens.SIZE["badge_h"], item.name.text())
        self.assertGreater(box.geometry().top(), window.nav_buttons["settings"].geometry().bottom() - 1)  # 실제 메뉴 아래에 따로

    def test_the_next_steps_list_cannot_be_clicked_focused_or_tabbed_to_and_nothing_happens(self):
        window = self.make_with_soon()
        box = window.sidebar.soon_list
        for widget in [box, *box.findChildren(QWidget)]:
            self.assertEqual(widget.focusPolicy(), Qt.NoFocus, widget)                            # Tab 정거장이 아니다
            self.assertNotIsInstance(widget, QAbstractButton)                                     # 단추가 하나도 없다
        calls = []
        real_nav = window.state.nav
        window.state.nav = lambda key, force=False: (calls.append(key), real_nav(key, force))[1]       # 의도적 갱신(P4e, D-282): 이동 함수에 `force` 인자가 생겨 같은 모양으로 감싼다
        before_screen = window.screen_widget
        for item in box.items:
            for target in (item, item.name, item.badge, item.icon):
                QTest.mouseClick(target, Qt.LeftButton)
                QTest.mouseDClick(target, Qt.LeftButton)
            QTest.keyClick(item, Qt.Key_Return)
            QTest.keyClick(item, Qt.Key_Space)
        self.settle()
        self.assertEqual(calls, [], "눌러도 화면 이동 요청이 한 번도 없다")
        self.assertEqual((window.state.page, window.toast.isVisible(), window.screen_widget is before_screen), ("home", False, True))
        window.activateWindow()                                                                   # Tab 으로 한 바퀴 — 어느 정거장도 '다음 단계' 목록 안에 없다
        ui_offscreen.wait_until(self.app, window.isActiveWindow, 2)
        window.nav_buttons["today"].setFocus(Qt.TabFocusReason)
        self.settle(2)
        seen = []
        for _ in range(60):
            QTest.keyClick(QApplication.focusWidget() or window, Qt.Key_Tab)
            self.settle(1)
            focus = QApplication.focusWidget()
            seen.append(focus)
            self.assertFalse(focus is box or (focus is not None and box.isAncestorOf(focus)), "Tab 이 '다음 단계' 항목에 닿았다")
            if focus is window.nav_buttons["today"]:
                break
        self.assertIn(window.nav_buttons["settings"], seen, "실제 메뉴(설정)에는 Tab 이 간다")

    def test_hovering_the_next_steps_changes_nothing_and_the_cursor_stays_an_arrow(self):
        window = self.make_with_soon()
        item = window.sidebar.soon_list.items[0]
        before = item.grab().toImage()
        QTest.mouseMove(item, QPoint(item.width() // 2, item.height() // 2))
        self.settle(3)
        self.assertTrue(before == item.grab().toImage(), "가리켜도 모양이 바뀌지 않는다")
        for widget in (item, item.name, item.badge, item.icon):
            self.assertEqual(widget.cursor().shape(), Qt.ArrowCursor)
        self.assertEqual(item.name.toolTip(), "")
        qss = theme.build_qss(COLORS)
        self.assertNotRegex(qss, r"soonitem[^{]*:hover|navsoon[^{]*:hover|QLabel\[soon[^{]*:hover")        # 가리킬 때 모양을 바꾸는 규칙이 없다

    def test_the_faded_color_is_a_token_mix_of_55_percent_and_no_opacity_effect_is_used(self):
        mixed = tokens.mix(COLORS["bg_sidebar"], COLORS["text_secondary"], 0.55)
        self.assertEqual(COLORS["soon_text"], mixed)                                              # 토큰 값이 55% 섞은 값과 같다(입력 색이나 비율이 바뀌면 이 시험이 알린다)
        self.assertTrue(0.50 <= tokens.SOON_OPACITY <= 0.60)
        window = self.make_with_soon()
        for item in window.sidebar.soon_list.items:
            self.assertEqual(item.name.palette().color(item.name.foregroundRole()).name().upper(), mixed.upper(), "이름 글자 색 = 55% 섞은 토큰 색")
            for widget in (item, item.name, item.icon):
                self.assertIsNone(widget.graphicsEffect(), "투명 효과(QGraphicsOpacityEffect)를 쓰지 않는다")
        code = "\n".join(line for line in (QT_DIR / "sidebar.py").read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith(("#", '"""')))
        self.assertNotRegex(code, r"QGraphicsOpacityEffect\(|setGraphicsEffect|setWindowOpacity|setOpacity")
        icon_image = window.sidebar.soon_list.items[0].icon.grab().toImage()
        self.assertGreater(count_color(icon_image, mixed, 30), 5, "아이콘도 같은 색으로 그려진다")

    def test_the_bottom_shows_only_the_brand_and_the_version_and_no_channel_shortcuts(self):
        window = self.make()
        side = window.sidebar
        texts = [label.plain_text() for label in side.findChildren(UI.Label)]
        self.assertIn("ChanceBlog Desktop", texts)
        self.assertIn(version_rules.version_label(window.version_info), texts)
        self.assertNotIn(text.T["brand_line"], texts, "한 줄 소개는 상단 앱 바로 갔다")
        self.assertEqual(side.findChild(QLabel, "brandversion").text(), version_rules.version_label(window.version_info))
        joined = " ".join(texts)
        for word in ("채널", "Naver", "Blogger", "GitHub", "네이버"):
            self.assertNotIn(word, joined, "채널 바로가기는 표시하지 않는다")

    def test_the_version_label_shows_v_number_or_the_dev_label(self):
        window = self.make()
        raw = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(window.sidebar.findChild(QLabel, "brandversion").text(), "v" + raw)
        dev = self.make(version_info=version_rules.VersionInfo("개발 버전", "dev"))
        self.assertEqual(dev.sidebar.findChild(QLabel, "brandversion").text(), "개발 버전")

    def test_the_version_label_shows_the_short_commit_next_to_the_version_when_the_bundle_has_one(self):
        """묶음(PACKAGE_INFO.json)의 커밋을 읽었으면 사이드바 아래에 기준 버전과 커밋을 함께 보인다 — 최신 본선인지 한눈에 보고, 빌드 정보가 없으면 버전만 보인다."""
        packaged = self.make(version_info=version_rules.VersionInfo("v1.4.5", "file", "ad363cf"))
        self.assertEqual(packaged.sidebar.findChild(QLabel, "brandversion").text(), "v1.4.5 · 커밋 ad363cf")
        plain = self.make(version_info=version_rules.VersionInfo("v1.4.5", "file"))
        self.assertEqual(plain.sidebar.findChild(QLabel, "brandversion").text(), "v1.4.5")

    def test_everything_fits_inside_the_sidebar_at_the_minimum_window_and_the_window_minimum_is_unchanged(self):
        window = self.make(size=(900, 560))
        self.assertEqual((window.minimumSize().width(), window.minimumSize().height()), (900, 560))
        side = window.sidebar
        self.assertLessEqual(side.minimumSizeHint().height(), 560 - tokens.FRAME["app_bar"])
        self.assertIsNone(side.soon_list, "의도적 갱신(글 흐름 1b, D-651): 실제 앱에는 다음 단계 상자가 없어 메뉴 여덟이 최소 창 안에 들어간다 — 상자의 배치 규칙은 아래 채운 사본(더 큰 창)이 계속 본다")
        brand = side.findChild(QWidget, "brandcard")
        self.assertLess(window.nav_buttons["settings"].geometry().bottom(), brand.geometry().top())
        self.assertLessEqual(brand.geometry().bottom(), side.height())
        window = self.make_with_soon(size=(1366, 768))
        side = window.sidebar
        box, brand = side.soon_list, side.findChild(QWidget, "brandcard")
        self.assertLess(window.nav_buttons["settings"].geometry().bottom(), box.geometry().top())
        previous = -1
        for item in box.items:
            geometry = item.geometry()
            self.assertGreater(geometry.top(), previous)                                           # 항목끼리 겹치지 않는다
            previous = geometry.bottom()
            self.assertLessEqual(box.geometry().top() + geometry.bottom(), brand.geometry().top(), "항목이 아래 브랜드 카드와 겹치지 않는다")
            self.assertGreaterEqual(item.name.width(), item.name.fontMetrics().horizontalAdvance(item.name.text()), "이름이 잘리지 않는다")
        self.assertLessEqual(brand.geometry().bottom(), side.height())


class NoRouteToUnfinishedScreensTest(QtBase):
    def test_in_the_source_the_only_place_that_asks_for_a_screen_is_the_sidebar_and_only_real_ones(self):
        """화면 이동을 요청하는 호출(`go`·`nav`·`navigate`)을 소스(`ast`)에서 훑는다 — 화면·부품에는 하나도 없고, 사이드바는 실제 메뉴 열쇠(변수)로만 요청한다."""
        found = {}
        for path in sorted(QT_DIR.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                    if name in ("go", "nav", "navigate"):
                        found.setdefault(path.name, []).append(ast.unparse(node))
        # 의도적 갱신(P4e, D-282): 화면 이동을 요청하는 곳은 여전히 사이드바와 셸뿐이다 — 초안 작성 화면(`draft_screen.py`)의 `← 주제 후보`·`주제 후보로 가기` 단추는 화면 부품이라 `go` 를 직접 부르지 않고
        # 셸의 `drf_to_topics`(이미 있는 주제 후보 화면으로 가는 함수 하나)를 부른다(아래에서 자리를 확인한다).
        # 의도적 갱신(UI1C-PAGES B1, D-920 · 이 시험을 되살린 D-1040): 'GitHub 에 글 올리기'(Pages) 화면의 `설정으로 가기` 단추가 **이미 있는 설정 화면으로** 가는 길 하나가 생겼다 —
        # 화면 동작 파일 `pages_actions.py` 의 `pages_go_settings` 가 `self.go('settings')` 를 부르는 한 곳뿐이다(아래에서 이름·대상·자리를 확인한다). 사이드바·셸의 호출은 그대로다.
        self.assertEqual(sorted(found), ["blog_wizard_actions.py", "pages_actions.py", "post_flow.py", "screens.py", "shell.py", "sidebar.py"], found)          # 의도적 갱신(D1-3·D-1162): 블로그 추가 알림의 설정 이동·진행 줄의 블로그 관리 이동(낡아 있던 목록을 사실대로 맞춤) / 의도적 갱신(Track A P2, D-1186): 메뉴 탭 줄(`screens.menu_tabs`)이 화면 열쇠로만 `shell.go(screen)`·`shell.go(target)` 을 부른다
        self.assertEqual(sorted(found["screens.py"]), ["shell.go(screen)", "shell.go(target)"], "탭 줄은 MENU_TABS·MENU_SCREENS 의 화면 열쇠로만 옮긴다 — 화면 부품은 여전히 이동을 직접 부르지 않는다")
        self.assertEqual(found["sidebar.py"], ["navigate(k)"], "사이드바는 실제 메뉴의 열쇠로만 화면을 요청한다")
        self.assertEqual(found["pages_actions.py"], ["self.go('settings')"], "Pages 화면 쪽 호출은 설정 화면으로 가는 `go('settings')` 하나뿐이다")
        self.assertEqual(found["blog_wizard_actions.py"], ["self.go('settings')", "self.go('drafts')"], "블로그 추가 쪽 호출은 알림의 설정 이동(D1-3)과 완료 뒤 초안 이동뿐이다")
        self.assertEqual(found["post_flow.py"], ["self.go('blogs')"], "글 검토 쪽 호출은 진행 줄의 블로그 관리 이동 하나뿐이다(D-1162·D1-3)")
        actions_tree = ast.parse((QT_DIR / "pages_actions.py").read_text(encoding="utf-8"))
        settings_owners = sorted(node.name for node in ast.walk(actions_tree) if isinstance(node, ast.FunctionDef)
                                 for call in ast.walk(node) if isinstance(call, ast.Call) and ast.unparse(call) == "self.go('settings')")
        self.assertEqual(settings_owners, ["pages_go_settings"], "그 호출은 `설정으로 가기` 처리(`pages_go_settings`) 안에 한 번만 있다")
        self.assertIn("settings", REAL, "Pages 화면이 가는 설정 화면은 완성된 실제 메뉴다")
        # 의도적 갱신(P4d, D-270): 주제 후보 화면의 '준비 안내' 카드(Seed 관리·블로그 관리 단추)가 **이미 있는 화면으로** 가는 길이 하나 생겼다 — 셸의 `cand_prep_action` 이 `self.go(key)` 를 부르는 한 곳뿐이고,
        # 그 호출은 `key in ("seed", "blogs")`(완성된 두 화면) 가지 안에만 있다(소스로 확인). 사이드바와 셸의 `go`→`nav` 는 그대로, 화면·부품(`candidate_screen.py` 포함)에는 여전히 하나도 없다.
        # 의도적 갱신(P4e, D-282): 셸에는 `go` 의 `nav` 호출(고친 내용이 있으면 `force` 로만 옮긴다 — 인자가 하나 늘었다)·확인창의 `그래도 이동` 이 부르는 `go(key, force=True)`·후보 상세의 `이 주제로 만들기` 가 초안 화면을 여는
        # `go('drafts')`·초안 화면의 되돌아가기 단추가 부르는 `go('topics')` 가 더해졌다 — 아래에서 자리를 확인한다.
        # 의도적 갱신(LOCALSAVE, D-364): 홈의 `저장한 초안 보기` 단추가 **이미 있는 완성된 화면(초안 작성)으로** 가는 길이 하나 더해졌다 — 셸의 `home_saved_drafts` 가 `self.go('drafts')` 를 부르는 한 곳뿐이고
        # 화면·부품(`screens.py`)에는 여전히 하나도 없다(홈 화면은 그 셸 함수만 부른다). 떠나기 확인창의 세 갈래(저장 / 저장 안 하고 나가기)는 `go` 안의 같은 `go(key, force=True)` 한 곳을 함께 쓴다.
        # 의도적 갱신(BRIDGE, D-1070): 초안 화면의 `글 검토로 보내기` 는 **새 이동 길이 아니라** 이미 있는 완성된 글 검토 화면으로 가는 `go('posts', arrive=arrive)` 하나(셸의 `drf_bridge` 안)다 — `arrive` 는 도착한 뒤 가져오기 창을 여는 함수이고
        # 확인창 콜백이 부르는 `go(key, force=True)` 는 같은 `arrive` 를 그대로 싣는다(`go(key, force=True, arrive=arrive)` — `go` 안 한 곳). 화면 부품에는 여전히 `go` 호출이 하나도 없다.
        # 의도적 갱신(FLOW U-16, D-1087): 위 앱 바의 로고·이름을 마우스로 누르면 **이미 있는 홈 화면으로** 가는 길 하나가 더해졌다 — 셸의 `home_from_logo` 가 `self.go('home')` 를 부르는 한 곳뿐이고(사이드바 `홈` 과 같은 `go`),
        # 앱 바(`topbar.py`)는 화면 이동을 직접 부르지 않고 셸이 건넨 그 함수만 받는다(위 파일 목록에 `topbar.py` 가 없는 것이 그 확인이다). 셸의 다른 호출은 그대로다 — 아래에서 목록·자리를 확인한다.
        self.assertEqual(sorted(found["shell.py"]), sorted(["self.state.nav(key, force=force)", "self.go(key)", "self.go(key, force=True, arrive=arrive)", "self.go(key, force=True, arrive=arrive)", "self.go('drafts')", "self.go('drafts')", "self.go('topics')", "self.go('posts')", "self.go('posts', arrive=arrive)", "self.go('home')", "self.go('settings')", "self.go('blogs')", "self.go(screen)"]), "셸의 `go` 가 상태의 `nav` 를 부르는 곳과, 완성된 화면으로 가는 `go` 몇 곳뿐 / 의도적 갱신(글 흐름 1b, D-651): 발행 기록의 빈 화면 `글 검토로 가기` 가 이미 있는 글 검토 화면으로 가는 `go('posts')` 하나가 셸의 `history_go_posts` 에 더해졌다(화면 부품에는 여전히 하나도 없다) / 의도적 갱신(FLOW U-16, D-1087): 위 앱 바의 로고·이름을 누르면 이미 있는 홈 화면으로 가는 `go('home')` 하나가 셸의 `home_from_logo` 에 더해졌다(앱 바 `topbar.py` 를 포함한 화면 부품에는 여전히 하나도 없다) / 의도적 갱신(D1-3): 홈 연결 상태→설정, 후보 점수 불일치→블로그 관리 / 의도적 갱신(2026-12-29, KPI 카드 클릭 이동): 홈 KPI 카드가 가리키는 화면(주제 후보·글 검토·발행 기록 — `board_view.kpi_target`)으로 옮기는 `self.go(screen)` 하나가 셸의 `home_kpi` 에 더해졌다")
        shell_tree = ast.parse((QT_DIR / "shell.py").read_text(encoding="utf-8"))
        prep = [node for node in ast.walk(shell_tree) if isinstance(node, ast.FunctionDef) and node.name == "cand_prep_action"]
        self.assertEqual(len(prep), 1)
        gos = [node for node in ast.walk(prep[0]) if isinstance(node, ast.Call) and ast.unparse(node) == "self.go(key)"]
        guards = [node for node in ast.walk(prep[0]) if isinstance(node, ast.If) and ast.unparse(node.test) == "key in ('seed', 'blogs')"]
        self.assertEqual((len(gos), len(guards)), (1, 1), "`go` 는 준비 안내 단추 처리 안에 한 번, 완성된 두 화면 가지 안에서만")
        self.assertTrue(any(inner is gos[0] for statement in guards[0].body for inner in ast.walk(statement)), "`go` 호출이 `key in ('seed', 'blogs')` 가지 밖에 있다")    # 독립 검증(P4d 수정 F4): `else` 쪽(`orelse`)은 가지 안이 아니다 — `go` 를 `else` 로 옮기는 변이도 잡는다
        self.assertEqual({"seed", "blogs"} - REAL, set(), "준비 안내가 가는 두 화면은 완성된 실제 메뉴다")
        wanted = ("self.go('drafts')", "self.go('topics')", "self.go(key, force=True, arrive=arrive)", "self.go('posts')", "self.go('posts', arrive=arrive)", "self.go('home')", "self.go('settings')", "self.go('blogs')", "self.go(screen)")          # 의도적 갱신(D1-3)           # 의도적 갱신(글 흐름 1b, D-651): 발행 기록의 빈 화면 단추가 가는 `go('posts')` 도 자리를 확인한다 / 의도적 갱신(FLOW U-16, D-1087): 위 앱 바 로고가 가는 `go('home')` 도 자리를 확인한다(강화) / 의도적 갱신(2026-12-29, KPI 카드 클릭 이동): 홈 KPI 카드가 가는 `go(screen)` 는 `home_kpi` 한 곳뿐이다
        owners = {}
        for node in ast.walk(shell_tree):
            if isinstance(node, ast.FunctionDef):
                for call in ast.walk(node):
                    if isinstance(call, ast.Call) and ast.unparse(call) in wanted:
                        owners.setdefault(ast.unparse(call), set()).add(node.name)
        self.assertEqual(owners, {"self.go('drafts')": {"cand_make_draft", "home_saved_drafts"}, "self.go('topics')": {"drf_to_topics"}, "self.go(key, force=True, arrive=arrive)": {"go"}, "self.go('posts')": {"history_go_posts"}, "self.go('posts', arrive=arrive)": {"drf_bridge"}, "self.go('home')": {"home_from_logo"}, "self.go('settings')": {"home_go_settings"}, "self.go('blogs')": {"cand_go_blogs"}, "self.go(screen)": {"home_kpi"}},
                         "초안 화면을 여는 `go` 는 후보 상세의 `이 주제로 만들기` 처리 안에 하나와 홈의 `저장한 초안 보기` 처리(`home_saved_drafts`)에 하나, 되돌아가기는 `drf_to_topics` 안에 하나, `force` 이동은 `go` 안의 확인창 콜백 하나뿐이다 / 의도적 갱신(글 흐름 1b, D-651): 글 검토로 가는 `go('posts')` 는 발행 기록 빈 화면 단추를 처리하는 `history_go_posts` 안의 하나뿐이다 / 의도적 갱신(FLOW U-16, D-1087): 홈으로 가는 `go('home')` 는 위 앱 바의 로고·이름을 누르면 부르는 `home_from_logo` 안의 하나뿐이다")
        self.assertEqual({"drafts", "topics", "posts", "home"} - REAL, set(), "초안 화면과 주제 후보 화면과 글 검토 화면과 홈 화면은 완성된 실제 메뉴다")           # 의도적 갱신(글 흐름 1b, D-651): 글 검토 화면도 같은 확인에 더했다(강화) / 의도적 갱신(FLOW U-16, D-1087): 로고가 가는 홈 화면도 같은 확인에 더했다(강화)

    def test_every_button_and_card_on_both_real_screens_never_asks_for_an_unfinished_screen(self):
        window = self.make()
        requested = []
        real_nav = window.state.nav
        window.state.nav = lambda key, force=False: (requested.append(key), real_nav(key, force))[1]       # 의도적 갱신(P4e, D-282): 이동 함수에 `force` 인자가 생겨 같은 모양으로 감싼다

        def pressables():
            return [w for w in window.findChildren(QWidget) if w.isVisible() and (isinstance(w, QAbstractButton) or isinstance(w, UI.Pressable)) and not window.sidebar.isAncestorOf(w)]

        pressed = 0
        for screen in ("home", "settings"):
            if window.state.page != screen:
                window.go(screen)
                ui_offscreen.wait_until(self.app, lambda: not window.state.conn_loading, 10)
                self.settle()
            names = [widget.accessibleName() or widget.text() for widget in pressables()]
            self.assertGreater(len(names), 4, screen)
            for name in names:
                current = next((w for w in pressables() if (w.accessibleName() or w.text()) == name), None)
                if current is None:
                    continue
                if isinstance(current, QAbstractButton):
                    if not current.isEnabled():
                        continue
                    current.click()
                elif current.focusPolicy() != Qt.NoFocus:
                    current.activated.emit()
                else:
                    continue
                pressed += 1
                self.settle(2)
                window.escape()
                window.escape()
                window.state.runner.cancel_all()
                self.settle(2)
                if window.state.page != screen:
                    window.go(screen)
                    self.settle(2)
        self.assertGreater(pressed, 10)
        self.assertEqual([key for key in requested if key not in REAL], [], "어느 단추·카드를 눌러도 미완성 화면을 요청하지 않는다")

    def test_asking_for_any_unfinished_screen_by_name_is_refused_by_the_shell_and_the_state(self):
        window = self.make()
        before = window.screen_widget
        for key in [key for key, _label, _icon in app_state.NEXT_STEPS] + ["draft", "nope", ""]:                  # 의도적 갱신(글 흐름 1b, D-651): 다음 단계 목록이 비어 빈 반복이 되지 않게 아직 없는 화면 이름을 직접 더했다(강화)
            self.assertFalse(window.state.nav(key), key)
            window.go(key)
        self.assertEqual((window.state.page, window.screen_widget is before), ("home", True))
        self.assertEqual({menu for _key, _label, menus in app_state.NAV_GROUPS for menu in menus}, set(app_state.MENU_SCREENS), "묶음에 든 메뉴 = MENU_SCREENS 의 메뉴(일상 메뉴 넷)")


class ColorStatesTest(QtBase):
    """위험 단추와 의미 배지 세 종(추천·가격변화·주의)의 **Default·Hover·Pressed·Disabled** 상태 — 실제로 그려진 픽셀의 배경색·글자색과 대비. 값은 손으로 적은 운영자 결정 값이다.
    꺼짐은 대비(4.5) 제외 항목이라 색 값과 '글자가 바탕과 구별됨'(1.5 이상)만 본다."""
    DANGER = {"default": ("#CE4646", "#FFFFFF"), "hover": ("#BA4247", "#FFFFFF"), "pressed": ("#BA4247", "#FFFFFF"), "disabled": ("#C5D0E0", "#FFFFFF")}
    BADGES = {"recommend": ("#FFF0CA", "#9D5F07", "추천"), "price_change": ("#E8F7DF", "#437B28", "가격변화"), "caution": ("#FFF2D6", "#9F6003", "주의")}

    def host(self, widget, width=None):
        box = QWidget()
        from PySide6.QtWidgets import QVBoxLayout
        layout = QVBoxLayout(box)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(widget)
        if width:
            box.setFixedWidth(width)
        box.show()
        self.addCleanup(box.close)
        self.settle()
        return box

    def hover(self, widget):
        QTest.mouseMove(widget, QPoint(widget.width() // 2, widget.height() // 2))
        self.settle(3)
        if not widget.underMouse():                                                      # 화면 없는 환경에서 진짜 가리킴이 안 만들어지면 가리킴 상태만 직접 만든다(스타일은 이 속성으로 판단한다)
            widget.setAttribute(Qt.WA_UnderMouse, True)
            widget.update()
            self.settle(3)

    def unhover(self, widget):
        widget.setAttribute(Qt.WA_UnderMouse, False)
        QTest.mouseMove(widget.window(), QPoint(2, 2))
        self.settle(3)

    def test_the_danger_button_in_all_four_states_has_the_decided_colors_and_readable_text(self):
        button = UI.Button("danger", "위험 단추")
        self.host(button)
        button.clearFocus()
        self.settle(2)
        seen = {}

        def sample(state):
            image = button.grab().toImage()
            seen[state] = (hexed(image, 8, image.height() // 2), image)

        sample("default")
        self.hover(button)
        sample("hover")
        self.unhover(button)
        button.setDown(True)
        self.settle(2)
        sample("pressed")
        button.setDown(False)
        button.setEnabled(False)
        self.settle(2)
        sample("disabled")
        for state, (bg, fg) in self.DANGER.items():
            found_bg, image = seen[state]
            self.assertEqual(found_bg, bg, state)                                            # 배경
            self.assertGreater(count_color(image, fg, 12), 8, f"{state}: 글자가 흰색이어야 한다")      # 글자
            ratio = tokens.contrast(fg, found_bg)
            if state == "disabled":
                self.assertGreaterEqual(ratio, 1.5, "꺼진 단추도 글자가 바탕과 구별된다(대비 제외 항목)")
                self.assertLess(ratio, 4.5)
            else:
                self.assertGreaterEqual(ratio, 4.5, state)
        self.assertEqual(round(tokens.contrast("#FFFFFF", "#CE4646"), 2), 4.58)
        self.assertEqual(button.minimumHeight(), tokens.SIZE["control"])

    def test_the_danger_stylesheet_rules_carry_exactly_those_colors(self):
        qss = theme.build_qss(COLORS)
        self.assertRegex(qss, r'QPushButton\[kind="danger"\] \{ background: #CE4646; color: #FFFFFF; border: 1px solid #CE4646;')
        self.assertRegex(qss, r'QPushButton\[kind="danger"\]:hover, QPushButton\[kind="danger"\]:pressed \{ background: #BA4247; border-color: #BA4247; \}')
        self.assertRegex(qss, r'QPushButton\[kind="primary"\]:disabled, QPushButton\[kind="danger"\]:disabled \{ background: #C5D0E0; border-color: #C5D0E0; color: #FFFFFF; \}')
        self.assertNotIn("#D94A4A", qss.replace('QPushButton[kind="danger_ghost"]', "").split('QPushButton[kind="danger"] {')[1].split("\n")[0], "위험 단추 규칙에 옛 채움 색이 없다")

    def test_the_three_changed_badges_keep_their_pair_in_all_four_states(self):
        for kind, (bg, fg, name) in self.BADGES.items():
            badge = UI.SemanticBadge(kind)
            self.host(badge)
            self.assertEqual(badge.text(), name)
            results = {}

            def sample(state, badge=badge, results=results, fg=fg):
                image = badge.grab().toImage()
                results[state] = (hexed(image, 10, image.height() // 2), count_color(image, fg, 60), image)

            sample("default")
            self.hover(badge)
            sample("hover")
            self.unhover(badge)
            QTest.mousePress(badge, Qt.LeftButton)
            self.settle(2)
            sample("pressed")
            QTest.mouseRelease(badge, Qt.LeftButton)
            badge.setEnabled(False)
            self.settle(2)
            sample("disabled")
            for state, (found_bg, dots, _image) in results.items():
                self.assertEqual(found_bg, bg, f"{kind} {state} 배경")
                self.assertGreater(dots, 8, f"{kind} {state}: 글자 색 점이 있어야 한다")
                self.assertGreaterEqual(tokens.contrast(fg, found_bg), 4.5, f"{kind} {state}")       # 꺼진 모습도 같은 쌍 — 4.5 이상 그대로
            self.assertEqual(badge.accessibleName(), name)
            self.assertEqual(badge.height(), tokens.SIZE["badge_h"])

    def test_the_badge_stylesheet_rules_carry_the_decided_pairs(self):
        qss = theme.build_qss(COLORS)
        for kind, (bg, fg, _name) in self.BADGES.items():
            self.assertIn(f'QLabel[semantic="{kind}"] {{ background: {bg}; color: {fg}; }}', qss)

    def test_the_old_document_values_are_nowhere_in_the_stylesheet(self):
        qss = theme.build_qss(COLORS).upper()
        for old in ("#B36A00", "#478327", "#A86500"):
            self.assertNotIn(old, qss)


class ScaleStatesTest(unittest.TestCase):
    """Windows 125% 흉내(`QT_SCALE_FACTOR=1.25`, 자식 프로세스 — 앱 코드에는 없다) — 위험 단추·배지 세 종·사이드바·상단 앱 바가 배율에서도 글자 잘림 0이고 누르는 칸이 36px 이상이다.
    실제 윈도 125% 의 글꼴 힌팅·DPI 반올림은 이 흉내와 다르다(운영자 PC 확인으로 남음)."""
    PROBE = r"""
import json, sys, datetime
sys.path.insert(0, sys.argv[1] + "/src"); sys.path.insert(0, sys.argv[1] + "/scripts")
import ui_offscreen
ui_offscreen.prepare_environment()
from PySide6.QtWidgets import QAbstractButton, QApplication, QVBoxLayout, QWidget
from chanceblog_desktop.ui.core import clock, services
from chanceblog_desktop.ui.qt import app as qapp, components as UI, shell as shell_module
ui_offscreen.install_system_fonts()
app = qapp.make_app()
out = {"scale": float(__import__("os").environ.get("QT_SCALE_FACTOR", "1"))}
box = QWidget(); lay = QVBoxLayout(box)
parts = [UI.Button("danger", "위험 단추"), UI.Button("danger_ghost", "제외하기"), UI.SemanticBadge("recommend"), UI.SemanticBadge("price_change"), UI.SemanticBadge("caution")]
for p in parts: lay.addWidget(p)
box.show(); ui_offscreen.settle(app, 6)
def clipped(widget, text=None):
    text = text if text is not None else widget.text()
    return widget.width() < widget.fontMetrics().horizontalAdvance(text) - 1
out["parts"] = {"clipped": [p.text() for p in parts if clipped(p)], "button_height": parts[0].height(), "ghost_height": parts[1].height(), "badge_heights": [p.height() for p in parts[2:]]}
window = shell_module.AppShell(services.FakeHomeProvider(), autoload=False, clipboard=lambda t: True, clock=clock.FixedClock(datetime.datetime(2026, 11, 6, 20, 10)))
window.resize(1536, 864); window.show(); window.reload()
ui_offscreen.wait_until(app, lambda: window.state.list_state != "loading", 10); ui_offscreen.settle(app, 6)
bar, side = window.topbar, window.sidebar
bad = []
for label in (bar.name, bar.tagline, bar.date_label):
    if label.isVisible() and label.width() < label.fontMetrics().horizontalAdvance(label.text()) - 1: bad.append(label.text())
for item in (side.soon_list.items if side.soon_list is not None else ()):  # 의도적 갱신(글 흐름 1b, D-651): 발행 기록이 실제 메뉴가 되어 다음 단계 목록이 비었다 — 실제 목록은 비어 있고 아래 시험이 목록을 채운 사본으로 상자의 모양 규칙을 계속 지킨다
    if item.name.width() < item.name.fontMetrics().horizontalAdvance(item.name.text()) - 1: bad.append(item.name.text())
    if item.badge.width() < item.badge.fontMetrics().horizontalAdvance(item.badge.text()) - 1: bad.append(item.badge.text())
for button in window.nav_buttons.values():
    if button.height() < 36: bad.append("nav " + button.text())
out["shell"] = {"clipped": bad, "nav_heights": [b.height() for b in window.nav_buttons.values()], "bar_height": bar.height(), "sidebar_width": side.width(), "tagline_visible": bar.tagline.isVisible()}
print(json.dumps(out))
"""

    @unittest.skipUnless(HAVE and __import__("os").name == "nt", "PySide6 와 윈도 글꼴이 있어야 한다")
    def test_at_125_percent_nothing_is_clipped_and_every_target_is_36px_or_more(self):
        import json
        import os
        import subprocess
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", self.PROBE, str(ROOT)], capture_output=True, text=True, encoding="utf-8",
                              env=dict(os.environ, PYTHONUTF8="1", QT_SCALE_FACTOR="1.25", QT_FONT_DPI="120"), timeout=240, creationflags=0x08000000)
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        report = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertEqual(report["scale"], 1.25)
        self.assertEqual(report["parts"]["clipped"], [])
        self.assertGreaterEqual(report["parts"]["button_height"], 36)
        self.assertGreaterEqual(report["parts"]["ghost_height"], 36)
        self.assertEqual(report["parts"]["badge_heights"], [24, 24, 24])
        self.assertEqual(report["shell"]["clipped"], [])
        self.assertTrue(all(height >= 36 for height in report["shell"]["nav_heights"]), report["shell"])
        self.assertEqual((report["shell"]["bar_height"], report["shell"]["sidebar_width"]), (60, 208))
        self.assertTrue(report["shell"]["tagline_visible"])


class RelayoutTest(QtBase):
    """굳어 버린 배치 — UI-C1a 의 사진 점검(논리 1280×720)에서 서랍을 열었다 닫아 다시 그린 뒤 홈 추천 행이 '누르는 칸 최소 높이'(96)로 눌려 제목이 잘리는 것이 드러났다. 행의 높이는 위쪽 배치에 반영되지 않은 채 굳었고(`row.heightForWidth` 는 110 인데 실제는 96),
    몇 번을 더 기다려도 그대로였다. 같은 일이 옛 코드(UI-C0)에서도 창 폭 1060·1080 으로 끌어 바꿀 때 있었다. 다시 그린 직후와 창 크기를 바꾼 뒤 한 번 배치를 처음부터 다시 계산하게 해 풀었다(`screens.relayout_screen`, D-172 ⑦)."""

    @staticmethod
    def squeezed(window):
        """줄 높이가 그 줄이 필요로 하는 높이보다 낮은 줄들의 높이, 제목 라벨이 필요한 높이보다 낮은 개수.
        의도적 갱신(UI-C1d, D-201): 옛 시험은 옛 추천 행(`TopicRow`)을 봤다 — 새 홈의 추천 줄(`BoardRow`)과 글 줄(`ListRow`)을 같은 기준으로 본다(제목 라벨은 추천 줄 `h3`·글 줄 `body_lg`)."""
        rows = window.screen_widget.findChildren(board_module.BoardRow) + window.screen_widget.findChildren(board_module.ListRow)
        short = [row.height() for row in rows if row.height() < row.layout().totalHeightForWidth(row.width())]
        titles = [label for row in rows for label in row.findChildren(UI.Label) if label.property("role") in ("h3", "body_lg") and label.heightForWidth(label.width()) > label.height() + 1]
        return short, len(titles)

    def test_rows_stay_whole_after_the_drawer_closes_and_the_screen_is_drawn_again_at_1280x720(self):
        """의도적 갱신(UI-C1d, D-201): 옛 추천 행(`TopicRow`)을 새 추천 줄(`BoardRow` 9개)로 세고 서랍은 첫 추천 구역의 둘째 줄로 연다 — 닫은 뒤 줄이 눌리지 않고 온전해야 한다는 단언은 그대로다."""
        window = self.make(size=(1280, 720))
        self.assertEqual(self.squeezed(window), ([], 0))
        self.assertEqual(len(window.screen_widget.findChildren(board_module.BoardRow)), 9)
        window.open_drawer(window.state.home_view()["board"]["recommend"][0]["rows"][1]["id"])
        ui_offscreen.wait_until(self.app, lambda: window.drawer.x() <= window.width() - window.drawer.width() + 2, 3)
        self.settle()
        window.close_drawer()                                                              # 다시 그린다
        self.settle(12)
        self.assertEqual(self.squeezed(window), ([], 0))
        self.assertEqual(ui_offscreen.find_clipping(window), [])
        window.show_sample_info()
        self.settle(6)
        self.assertEqual(self.squeezed(window), ([], 0))

    def test_rows_stay_whole_at_every_size_while_the_window_is_dragged_down_and_up_again(self):
        """창 폭을 1920 에서 900 까지 20 씩 줄였다가 다시 1920 까지 늘린다(높이 720 — 고치기 전에는 옛 코드도 새 코드도 이 끌기에서 폭 1060 에서 행이 눌렸다). 끌기를 하나하나 따라가야 굳은 상태가 생긴다."""
        window = self.make(size=(1920, 720))
        widths = list(range(1920, 899, -20)) + list(range(900, 1921, 20))
        squeezed = []
        for width in widths:
            window.resize(width, 720)
            self.settle(4)
            if self.squeezed(window) != ([], 0):
                squeezed.append(width)
        self.assertEqual(squeezed, [], "창 폭을 끌어 바꾸다가 추천 행이 눌린 폭")
        window.resize(1060, 768)
        self.settle(6)
        self.assertEqual(self.squeezed(window), ([], 0))
        self.assertEqual(ui_offscreen.find_clipping(window), [])

    def test_every_state_change_that_draws_the_screen_again_keeps_the_rows_whole_at_1280x720(self):
        """의도적 갱신(UI-C1d, D-201): 옛 시험은 칩 다섯 번·행 선택으로 다시 그렸다(칩·선택이 없어졌다). 새 홈은 다시 그리는 일을 — 다른 상태(일부만·오프라인·빈·정상)로 다시 불러오기·서랍 열고 닫기·예시 설명·다른 화면에 갔다 오기 —
        하나하나 하고 그때마다 줄이 눌리지 않는지 본다."""
        window = self.make(size=(1280, 720))
        for scenario in ("partial", "offline", "empty", "normal"):
            window.state.provider = services.FakeHomeProvider(scenario)
            self.assertTrue(window.reload(), scenario)
            self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.list_state != "loading", 10), scenario)
            self.settle(10)
            self.assertEqual(self.squeezed(window), ([], 0), scenario)
        for index in (0, 4, 8):
            window.open_drawer([row["id"] for item in window.state.home_view()["board"]["recommend"] for row in item["rows"]][index])
            ui_offscreen.wait_until(self.app, lambda: window.drawer.x() <= window.width() - window.drawer.width() + 2, 3)
            window.close_drawer()
            self.settle(10)
            self.assertEqual(self.squeezed(window), ([], 0), index)
        window.nav_buttons["settings"].click()
        self.settle(10)
        window.nav_buttons["today"].click()
        self.settle(10)
        self.assertEqual(self.squeezed(window), ([], 0))

    def test_drawing_and_resizing_schedule_one_relayout_and_the_helper_is_cheap_and_repeatable(self):
        import time
        from chanceblog_desktop.ui.qt import screens as screens_module
        window = self.make(size=(1280, 720))
        calls = []
        real = screens_module.relayout_screen
        screens_module.relayout_screen = lambda root: (calls.append(root), real(root))[1]
        self.addCleanup(setattr, screens_module, "relayout_screen", real)
        window.render()
        self.settle(4)
        self.assertGreaterEqual(len(calls), 1, "다시 그린 뒤 배치를 다시 계산한다")
        before = len(calls)
        window.resize(1300, 730)
        window.resize(1310, 740)                                                           # 끌어 바꾸는 동안은 미룬다
        self.settle(8)
        self.assertEqual(len(calls) - before, 1, "크기를 연달아 바꿔도 멈춘 뒤 한 번만")
        holder = window.scroll.widget()
        geometry = [w.geometry() for w in holder.findChildren(QWidget)]
        started = time.perf_counter()
        screens_module.relayout_screen(holder)
        screens_module.relayout_screen(holder)
        elapsed = time.perf_counter() - started
        self.settle(4)
        self.assertEqual(geometry, [w.geometry() for w in holder.findChildren(QWidget)], "여러 번 불러도 결과가 같다")
        self.assertLess(elapsed, 1.0)
        screens_module.relayout_screen(None)                                               # 화면이 아직 없어도 안전하다

    def test_a_window_that_closes_right_after_drawing_does_not_fail_in_the_timer(self):
        window = self.make(size=(1280, 720))
        window.render()
        window.close()
        self.settle(6)                                                                    # 타이머가 닫힌 창의 배치를 건드리다 오류를 내면 `tearDown` 의 예외 수집이 알린다


if __name__ == "__main__":
    unittest.main()
