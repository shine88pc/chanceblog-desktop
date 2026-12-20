"""일상 메뉴 구조 압축(Track A P2, D-1186) 시험 — PySide6 없이 돈다(CI 와 같은 조건).

사용자가 보는 메뉴를 여덟(홈·주제 후보·초안 작성·글 검토·발행 기록·Seed 관리·블로그 관리·설정)에서 **일상 메뉴 넷**(오늘 할 일·글쓰기·발행 기록·설정)으로 압축했다.
이 시험이 못박는 것:
  1) 사이드바 메뉴(`app_state.NAV`)는 넷이고 이름은 오늘 할 일·글쓰기·발행 기록·설정이다. 묶음(`NAV_GROUPS`)은 둘(일상 작업·시스템)이고 모든 메뉴가 묶음 하나에 한 번씩 있다.
  2) 화면 열쇠 여덟(`app_state.SCREENS`)과 `screens.SCREEN_BUILDERS` 는 그대로다 — 기능·라우트 삭제 없음. 표의 열쇠는 화면 열쇠와 같은 순서로 같다.
  3) 메뉴 ↔ 화면 연결: 오늘 할 일=홈·주제 후보·글 검토, 글쓰기=초안 작성, 발행 기록=발행 기록, 설정=설정·관심 주제(Seed)·블로그 관리. 설정 하위 두 화면은 반드시 도달 가능하다(고급 탭의 `shell.go("seed")`·`shell.go("blogs")`).
  4) 탭(`tabs_for`): 오늘 할 일의 화면 셋에는 단계 탭(홈·주제 후보·글 검토)이 있고, 설정 화면에는 기본·고급 탭이 있다(고급 탭이 Seed·블로그 관리 화면으로 가는 길). 초안 작성·발행 기록·Seed·블로그 관리 화면에는 탭이 없다.
  5) 소스 규칙(CI 에는 Qt 가 없다): `screens.menu_tabs` 가 밑줄형 `TabBar` 로 탭을 만들고, 오늘 할 일 탭은 `shell.go`, 설정 탭은 `shell.open_settings_tab` 에 잇는다. `shell.render` 는 탭을 화면 바깥 틀에 놓고 사이드바 눌림 표시는 지금 화면이 속한 메뉴(`state.menu_key()`)로 정한다. `shell.go` 는 메뉴 열쇠를 첫 화면 열쇠로 바꿔(`state.resolve_key`) 부른다.
  6) 상태: 설정 탭 기본값은 `basic`, `to_root("settings")` 는 기본 탭으로 돌린다. 화면 열쇠로 옮기는 `nav` 규칙은 예전 그대로다.
"""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import app_state, nav_root, text  # noqa: E402

UI_DIR = ROOT / "src" / "chanceblog_desktop" / "ui"
QT_DIR = UI_DIR / "qt"
T = text.T
MENUS = ["today", "write", "history", "settings"]
SCREENS = ["home", "topics", "drafts", "posts", "history", "seed", "blogs", "settings"]


def tree(path):
    return ast.parse(path.read_text(encoding="utf-8"))


def function_named(module_tree, name):
    found = [node for node in ast.walk(module_tree) if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1, (name, len(found))
    return found[0]


def method_named(module_tree, class_name, name):
    found = [node for cls in ast.walk(module_tree) if isinstance(cls, ast.ClassDef) and cls.name == class_name for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1, (class_name, name, len(found))
    return found[0]


def builder_table(module_tree):
    found = [node for node in module_tree.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "SCREEN_BUILDERS" for target in node.targets)]
    assert len(found) == 1 and isinstance(found[0].value, ast.Dict)
    return [key.value for key in found[0].value.keys]


def constant_calls(function, attr):
    """함수 안에서 `…<attr>("글자")` 꼴로 부르는 글자 인자들."""
    return [arg.value for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == attr
            for arg in node.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)]


class MenuStructureTest(unittest.TestCase):
    def test_the_sidebar_has_four_daily_menus_with_their_names(self):
        self.assertEqual([key for key, _label, _icon in app_state.NAV], MENUS)
        self.assertEqual([T[label] for _key, label, _icon in app_state.NAV], ["오늘 할 일", "글쓰기", "발행 기록", "설정"])
        for key, label, _icon in app_state.NAV:
            self.assertTrue(T[label].strip(), key)                          # 아이콘 이름은 아래 시험이 진짜 아이콘인지 본다

    def test_menu_icons_are_real_icons(self):
        from chanceblog_desktop.ui.core import icons
        for key, _label, icon in app_state.NAV:
            self.assertIn(icon, icons.ICONS, key)

    def test_groups_cover_every_menu_once(self):
        self.assertEqual([(key, label, menus) for key, label, menus in app_state.NAV_GROUPS], [("core", "nav_group_core", ("today", "write", "history")), ("system", "nav_group_system", ("settings",))])
        self.assertEqual([T[label] for _key, label, _menus in app_state.NAV_GROUPS], ["일상 작업", "시스템"])
        in_groups = [menu for _key, _label, menus in app_state.NAV_GROUPS for menu in menus]
        self.assertEqual(sorted(in_groups), sorted(MENUS))
        self.assertEqual([(key, [item[0] for item in items]) for key, _label, items in app_state.nav_groups()], [("core", ["today", "write", "history"]), ("system", ["settings"])])
        for _key, _label, items in app_state.nav_groups():
            for menu in items:
                self.assertIn(menu, app_state.NAV)

    def test_screen_keys_and_screen_builders_are_unchanged(self):
        self.assertEqual(list(app_state.SCREENS), SCREENS)
        table = builder_table(tree(QT_DIR / "screens.py"))
        self.assertEqual(table, SCREENS, "화면 키·SCREEN_BUILDERS 는 메뉴 압축 뒤에도 그대로다(기능·라우트 삭제 금지)")
        self.assertEqual(saved_nav_root_keys(), SCREENS, "첫 화면 규칙은 화면마다 하나다")
        for key in ("nav_home", "nav_topics", "nav_posts", "nav_draft", "nav_history", "nav_seed", "nav_blogs", "nav_settings"):
            self.assertIn(key, T, f"화면 이름 문구 열쇠 {key} 는 남아 있다")

    def test_every_menu_opens_its_screens_and_every_screen_belongs_to_one_menu(self):
        self.assertEqual(app_state.MENU_SCREENS, {"today": ("home", "topics", "posts"), "write": ("drafts",), "history": ("history",), "settings": ("settings", "seed", "blogs")})
        self.assertEqual(list(app_state.MENU_SCREENS), MENUS)
        flat = [screen for screens in app_state.MENU_SCREENS.values() for screen in screens]
        self.assertEqual(sorted(flat), sorted(SCREENS), "모든 화면이 정확히 한 메뉴에 있다")
        self.assertEqual(len(flat), len(set(flat)))
        for menu, screens in app_state.MENU_SCREENS.items():
            for screen in screens:
                self.assertEqual(app_state.SCREEN_MENU[screen], menu)
                self.assertEqual(app_state.menu_for_screen(screen), menu)
        self.assertIsNone(app_state.menu_for_screen("nope"))
        for screen in ("seed", "blogs"):
            self.assertEqual(app_state.menu_for_screen(screen), "settings", "Seed 관리·블로그 관리는 설정 메뉴 소속이다")
            self.assertIn(screen, app_state.MENU_SCREENS["settings"], "설정 하위에서 반드시 도달 가능해야 한다")

    def test_screen_for_turns_a_menu_into_its_first_screen_and_leaves_screens_alone(self):
        self.assertEqual(app_state.screen_for("today"), "home")
        self.assertEqual(app_state.screen_for("write"), "drafts")
        self.assertEqual(app_state.screen_for("history"), "history")
        self.assertEqual(app_state.screen_for("settings"), "settings")
        for screen in SCREENS:
            self.assertEqual(app_state.screen_for(screen), screen)
        for unknown in ("nope", "draft", "", None):
            self.assertEqual(app_state.screen_for(unknown), unknown)

    def test_tabs_for_today_and_settings(self):
        today = app_state.tabs_for("home")
        self.assertEqual(today, {"tabs": [("home", "nav_home"), ("topics", "nav_topics"), ("posts", "nav_posts")], "current": "home", "a11y": "menu_tabs_a11y"})
        self.assertEqual([T[label] for _key, label in today["tabs"]], ["홈", "주제 후보", "글 검토"])
        for page in ("home", "topics", "posts"):
            self.assertEqual(app_state.tabs_for(page)["current"], page)
            self.assertEqual(app_state.tabs_for(page)["tabs"], today["tabs"])
        for page in ("drafts", "history"):
            self.assertIsNone(app_state.tabs_for(page), "한 화면짜리 메뉴에는 탭이 없다")
        basic = app_state.tabs_for("settings")
        self.assertEqual(basic, {"tabs": [("basic", "nav_settings_basic"), ("advanced", "nav_settings_advanced")], "current": "basic", "a11y": "settings_tabs_a11y"})
        self.assertEqual([T[label] for _key, label in basic["tabs"]], ["기본", "고급"])
        self.assertEqual(app_state.tabs_for("settings", "advanced")["current"], "advanced")
        self.assertEqual(app_state.tabs_for("settings", "nope")["current"], "basic", "모르는 탭은 기본으로")
        for page in ("seed", "blogs"):
            self.assertIsNone(app_state.tabs_for(page, "basic"), "관심 주제·블로그 관리 화면에는 탭 줄이 없다 — 그 화면들의 레이아웃을 그대로 두기 위해서다(설정 단추로 설정 화면에 돌아온다)")


def saved_nav_root_keys():
    return list(nav_root.RESETS)


class MenuSourceRulesTest(unittest.TestCase):
    """CI 에는 PySide6 가 없어 소스를 읽는 이 시험이 유일한 방어선이다 — 탭·설정 고급 길·사이드바 눌림 표시가 실제로 이어진 곳에 있다."""

    def test_screens_build_menu_tabs_with_the_tab_bar_and_connect_them(self):
        screens = tree(QT_DIR / "screens.py")
        menu_tabs = function_named(screens, "menu_tabs")
        names = [node.id for node in ast.walk(menu_tabs) if isinstance(node, ast.Name)]
        self.assertIn("TabBar", names)
        self.assertIn("tabs_for", [node.attr for node in ast.walk(menu_tabs) if isinstance(node, ast.Attribute)])
        self.assertIn("open_settings_tab", [node.attr for node in ast.walk(menu_tabs) if isinstance(node, ast.Attribute)])
        self.assertIn("go", constant_calls_lambda(menu_tabs), "오늘 할 일 탭은 shell.go 로 그 화면에 간다")
        self.assertIn("T", [node.id for node in ast.walk(menu_tabs) if isinstance(node, ast.Name)], "탭 이름은 문구 표에서 읽는다")

    def test_settings_advanced_tab_has_a_visible_button_path_to_seed_and_blogs(self):
        screens = tree(QT_DIR / "screens.py")
        advanced = function_named(screens, "settings_advanced")
        self.assertEqual(sorted(set(button_calls_with_go(advanced))), ["blogs", "seed"], "고급 탭의 단추가 관심 주제(seed)·블로그 관리(blogs) 화면으로 간다")
        for needle in ("settings_adv_seed_btn", "settings_adv_blogs_btn"):
            self.assertIn(needle, [node.value for node in ast.walk(advanced) if isinstance(node, ast.Constant)], needle)
        settings_screen = function_named(screens, "settings_screen")
        calls = [node.func.id for node in ast.walk(settings_screen) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
        self.assertIn("settings_advanced", calls, "설정 화면이 고급 탭일 때 고급 내용을 그린다")

    def test_shell_wraps_every_screen_with_menu_tabs_and_checks_the_menu_button(self):
        shell = tree(QT_DIR / "shell.py")
        render = method_named(shell, "AppShell", "render")
        attrs = [node.attr for node in ast.walk(render) if isinstance(node, ast.Attribute)]
        self.assertIn("menu_tabs", attrs, "render 가 화면 바깥 틀에 메뉴 탭 줄을 놓는다")
        self.assertIn("_finish_render", attrs, "render 가 화면을 바꾼 뒤 공통 마무리(눌림 표시·상세 창·포커스)를 부른다 · 의도적 갱신(P3, D-1188): 화면 캐시를 쓸 때와 새로 그릴 때가 같은 마무리를 함께 쓰도록 `_finish_render` 로 옮겼다")
        finish_attrs = [node.attr for node in ast.walk(method_named(shell, "AppShell", "_finish_render")) if isinstance(node, ast.Attribute)]
        self.assertIn("menu_key", finish_attrs, "사이드바의 눌림 표시는 지금 화면이 속한 메뉴로 정한다")
        go = method_named(shell, "AppShell", "go")
        self.assertIn("resolve_key", [node.attr for node in ast.walk(go) if isinstance(node, ast.Attribute)], "메뉴 열쇠는 그 메뉴의 첫 화면 열쇠로 바꿔 부른다")
        self.assertIn("open_settings_tab", [method.name for cls in shell.body if isinstance(cls, ast.ClassDef) and cls.name == "AppShell" for method in cls.body if isinstance(method, ast.FunctionDef)])
        sync_attrs = [node.attr for node in ast.walk(method_named(shell, "AppShell", "_sync_nav_checks")) if isinstance(node, ast.Attribute)]
        self.assertIn("menu_key", sync_attrs, "눌림 표시를 맞추는 곳도 지금 화면이 속한 메뉴로 정한다")

    def test_sidebar_draws_the_menu_groups_from_app_state(self):
        sidebar = tree(QT_DIR / "sidebar.py")
        names = [node.id for node in ast.walk(sidebar) if isinstance(node, ast.Name)]
        self.assertIn("nav_groups", names)
        self.assertNotIn("NAV", names, "사이드바는 화면 목록이 아니라 메뉴 목록(nav_groups)만 그린다")

    def test_new_text_keys_exist(self):
        for key in ("nav_today", "nav_write", "nav_history", "nav_settings", "nav_settings_basic", "nav_settings_advanced", "menu_tabs_a11y", "settings_tabs_a11y",
                    "settings_adv_sub", "settings_adv_seed_title", "settings_adv_seed_desc", "settings_adv_seed_btn",
                    "settings_adv_blogs_title", "settings_adv_blogs_desc", "settings_adv_blogs_btn", "settings_adv_note"):
            self.assertIn(key, T, key)
            self.assertTrue(str(T[key]).strip(), key)


def constant_calls_lambda(function):
    """함수 안 람다의 `…go("…")` 호출 이름 — 탭 연결 람다가 shell.go 를 부르는지 본다."""
    found = []
    for node in ast.walk(function):
        if isinstance(node, ast.Lambda) and isinstance(node.body, ast.Call) and isinstance(node.body.func, ast.Attribute) and node.body.func.attr == "go":
            found.append("go")
    return found


def button_calls_with_go(function):
    """`button.clicked.connect(lambda _=False, target=screen: shell.go(target))` 꼴의 람다가 받는 글자 화면 이름 — 루프 변수로 넘긴 글자 상수."""
    targets = []
    for node in ast.walk(function):
        if isinstance(node, ast.For) and isinstance(node.iter, ast.Tuple) and node.iter.elts and isinstance(node.iter.elts[0], ast.Tuple):
            for element in node.iter.elts:
                first = element.elts[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    targets.append(first.value)
    return targets


class MenuStateTest(unittest.TestCase):
    def test_settings_tab_defaults_to_basic_and_can_be_changed(self):
        state = app_state.AppState()
        self.assertEqual(state.settings_tab, "basic")
        self.assertEqual(state.settings_view()["tab"], "basic")
        self.assertTrue(state.set_settings_tab("advanced"))
        self.assertEqual(state.settings_tab, "advanced")
        self.assertEqual(state.settings_view()["tab"], "advanced")
        self.assertFalse(state.set_settings_tab("nope"))
        self.assertEqual(state.settings_tab, "advanced")
        self.assertTrue(state.set_settings_tab("basic"))

    def test_to_root_of_settings_returns_to_the_basic_tab(self):
        state = app_state.AppState()
        self.assertTrue(state.nav("settings"))
        self.assertTrue(state.set_settings_tab("advanced"))
        self.assertTrue(state.to_root("settings"))
        self.assertEqual(state.settings_tab, "basic")

    def test_menu_key_and_resolve_key_follow_the_screen_the_state_is_on(self):
        state = app_state.AppState()
        self.assertEqual(state.menu_key(), "today")
        self.assertEqual(state.resolve_key("today"), "home", "오늘 할 일의 첫 화면은 홈")
        self.assertEqual(state.resolve_key("write"), "drafts")
        self.assertEqual(state.resolve_key("settings"), "settings")
        self.assertEqual(state.resolve_key("topics"), "topics", "화면 열쇠는 그대로")
        self.assertTrue(state.nav("topics"))
        self.assertEqual(state.resolve_key("today"), "topics", "오늘 할 일의 탭을 보고 있으면 그 화면 그대로 — 다시 누르면 그 화면의 첫 화면으로")
        self.assertTrue(state.nav("seed"))
        self.assertEqual(state.menu_key(), "settings", "Seed 관리 화면은 설정 메뉴 소속이다")
        self.assertEqual(state.resolve_key("settings"), "settings", "Seed 관리에서 설정을 누르면 설정 화면(기본 탭)으로 돌아온다")
        self.assertTrue(state.nav("blogs"))
        self.assertEqual(state.menu_key(), "settings")
        self.assertTrue(state.nav("posts"))
        self.assertEqual(state.menu_key(), "today")
        self.assertEqual(state.resolve_key("today"), "posts")
        self.assertTrue(state.nav("drafts"))
        self.assertEqual(state.menu_key(), "write")
        self.assertEqual(state.resolve_key("today"), "home", "다른 메뉴에 있으면 오늘 할 일의 첫 화면으로")

    def test_nav_kind_reads_menu_keys_through_resolve_key(self):
        state = app_state.AppState()
        self.assertEqual(state.nav_kind("today"), "same")
        self.assertEqual(state.nav_kind("write"), "move")
        self.assertEqual(state.nav_kind("settings"), "move")
        state.nav("topics")
        self.assertEqual(state.nav_kind("today"), "same", "오늘 할 일의 탭을 보는 중 — 다시 누르면 그 화면의 첫 화면으로")
        self.assertEqual(state.nav_kind("topics"), "same")
        self.assertEqual(state.nav_kind("settings"), "move")
        self.assertEqual(state.nav_kind("nope"), "unknown")

    def test_screen_key_navigation_is_unchanged(self):
        state = app_state.AppState()
        for screen in SCREENS[1:]:
            self.assertTrue(state.nav(screen), screen)
            self.assertEqual(state.page, screen)
        self.assertFalse(state.nav("today"), "메뉴 열쇠는 화면 열쇠가 아니다 — 셸이 첫 화면 열쇠로 바꿔 부른다")
        self.assertFalse(state.nav("write"))


if __name__ == "__main__":
    unittest.main()
