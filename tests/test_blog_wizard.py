"""블로그 추가 단계 상태 기계(UXREG-A 2-3, 결정 D-1150 이후)의 시험 — 순수 규칙(`blog_wizard`)·컨트롤러(`blog_wizard_ctl`)·가짜(`blog_wizard_fake`)·글자표(`blog_wizard_text`)·뷰모델.

지키는 것(번호는 설계 `uxreg/DESIGN.md` 3절·브리프 2-3 의 항목과 같다):
  1) 표: 종류별 단계 목록·누름 이름 스물셋·포트 다섯이 공급자 메서드와 같다. 글자표의 모든 키가 쓰이고 쓰이는 키가 모두 있다.
  2) 길: Blogger 일곱 단계·GitHub Pages·네이버 다섯 단계를 끝까지 — 포트 호출 순서(단계가 바뀔 때마다 상태를 다시 읽는다)·건너뜀·돌아가기·다시 하기·그대로 쓰기.
  3) 실패 이유: 로그인·주소·목록·저장·연결 확인의 이유마다 쉬운 문장과 다음 단추가 있다. 키 단계는 API 카드 고르기만 하고 없으면 같은 카드 입력 창을 연다(확인 079 ①).
  4) 있을 법한 행동: 두 번 누르기·같은 메뉴 다시 누르기·뒤로 갔다 오기·이름 고쳤다 되돌리기·같은 블로그 두 번·화면을 닫았다 열기·세상이 중간에 바뀜(키 지움·로그인 풀림·자리 참).
  5) 컨트롤러: 일하는 중에는 받지 않고(포트는 한 번만 불린다)·취소·처음으로·나가기·낡은 결과 버리기·알림은 바뀔 때만·닫은 뒤에는 상태가 안 바뀜·진짜 스레드에서도 공급자는 작업 스레드에서만 불린다.
  6) 뷰모델: 어느 상태에서도 같은 칸·JSON 으로 직렬화 가능·사용자 글은 가린 뒤에 줄여 나감.
  7) 순수성: 규칙 파일은 서비스·접속·스레드·파일을 가져오지 않는다.
상태×사건 전수와 무작위 사건 시험은 `test_blog_wizard_walk.py` 가 맡는다. 접속·파일·창 없이 돈다.
"""
import ast
import json
import re
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import blog_form as bf  # noqa: E402
from chanceblog_desktop.ui.core import blog_wizard as bw  # noqa: E402
from chanceblog_desktop.ui.core import blog_wizard_ctl as ctl  # noqa: E402
from chanceblog_desktop.ui.core import blog_wizard_fake as fake  # noqa: E402
from chanceblog_desktop.ui.core.blog_address import resolve  # noqa: E402
from chanceblog_desktop.ui.core.blog_wizard_text import BLOG_WIZARD_T  # noqa: E402
from chanceblog_desktop.ui.core.blogger import BlogChoice, BlogInfo, BlogList  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobRunner  # noqa: E402
from chanceblog_desktop.ui.core.text import FORBIDDEN, T  # noqa: E402

CORE = ROOT / "src" / "chanceblog_desktop" / "ui" / "core"
ADDRESS = fake.SAMPLE_ADDRESS
SECRET = "AIza" + "Xy" * 17 + "X"                       # 구글 키 모양(지어낸 값, 조합해서 만든다 — 비밀 스캔 오탐 방지) — 화면에 그대로 나가면 안 된다
ONE, TWO = "1234567890", "2345678901"                                   # 예시 블로그 번호 둘
KO, EN = "blogger_ko", "blogger_en"


def rig(**kw):
    """(마법사, 가짜 공급자, 수동 실행기) — 첫 읽기까지 마친 모습. 일감은 `fake.play` 가 누를 때마다 끝낸다."""
    provider = fake.FakeWizardProvider(**kw)
    runner = fake.ManualRunner()
    return fake.make_wizard(provider, runner), provider, runner


def inline(**kw):
    """(마법사, 가짜 공급자) — 일감이 누르는 그 자리에서 끝나는 모습."""
    provider = fake.FakeWizardProvider(**kw)
    return fake.make_wizard(provider, fake.InlineRunner()), provider


def notice_text(wizard):
    found = wizard.view()["notice"]
    return found["text"] if found else ""


def action_ids(wizard, enabled_only=True):
    return [item["id"] for item in wizard.view()["actions"] if item["enabled"] or not enabled_only]


def action(wizard, name):
    return next(item for item in wizard.view()["actions"] if item["id"] == name)


def step_states(wizard):
    return {item["id"]: item["state"] for item in wizard.view()["steps"]}


def make_card(wizard):
    """카드 입력 창에서 저장한 것으로 친다 — 만들기 누름 뒤 공급자에 카드가 생기고 다시 읽는다."""
    fake.play(wizard, bw.PRESS_MAKE_KEY_CARD)
    wizard.provider.keys.add(wizard.state.slot)
    fake.play(wizard, bw.PRESS_REREAD)


def to_login(wizard):
    fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
    make_card(wizard)


def to_address(wizard):
    to_login(wizard)
    fake.play(wizard, bw.PRESS_LOGIN)


def to_fill(wizard, address=ADDRESS):
    to_address(wizard)
    fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, address))


def to_confirm(wizard):
    to_fill(wizard)
    fake.play(wizard, bw.PRESS_REGISTER)


# ================================================================================================================================
class TableTest(unittest.TestCase):
    def test_every_kind_has_its_step_list_and_only_blogger_has_key_and_login(self):
        self.assertEqual(set(bw.STEPS), set(bw.KINDS))
        for kind, order in bw.STEPS.items():
            self.assertEqual((order[0], order[-1]), (bw.STEP_KIND, bw.STEP_DONE), kind)
            self.assertEqual(len(set(order)), len(order), kind)
            self.assertEqual(bw.STEP_KEY in order, kind == "blogger", kind)
            self.assertEqual(bw.STEP_LOGIN in order, kind == "blogger", kind)
        self.assertEqual(len(bw.STEPS["blogger"]), 7)
        self.assertEqual(len(bw.STEPS["github"]), 5)
        self.assertEqual(len(bw.STEPS["naver"]), 5)
        self.assertTrue(set(bw.SKIPPABLE) <= set(bw.STEPS["blogger"]))

    def test_the_twenty_three_press_names_are_distinct_and_each_has_a_handler_and_an_export(self):
        self.assertEqual(len(bw.PRESSES), 23)
        self.assertEqual(len(set(bw.PRESSES)), 23)
        self.assertEqual(set(bw.PRESS_HANDLERS), set(bw.PRESSES))
        constants = {value for name, value in vars(bw).items() if name.startswith("PRESS_") and isinstance(value, str)}
        self.assertEqual(constants, set(bw.PRESSES))
        exported = {name for name in bw.__all__ if name.startswith("PRESS_")}
        self.assertEqual(exported, {name for name in vars(bw) if name.startswith("PRESS_") and isinstance(getattr(bw, name), str)})
        for name in bw.__all__:
            self.assertTrue(hasattr(bw, name), name)

    def test_the_five_ports_are_the_provider_methods_and_the_fake_has_them_all(self):
        methods = {name for name in vars(bw.WizardProvider) if not name.startswith("_") and callable(getattr(bw.WizardProvider, name))}
        self.assertEqual(methods, set(bw.PORTS))
        self.assertEqual(len(bw.PORTS), 5)
        for name in bw.PORTS:
            self.assertIn(name, vars(fake.FakeWizardProvider), name)
        self.assertTrue(set(bw.LOCAL_PORTS) | set(bw.WRITE_PORTS) | set(bw.CANCELLABLE_PORTS) <= set(bw.PORTS))
        self.assertEqual(set(bw.PORTS) - set(bw.LOCAL_PORTS), {"login", "list_blogs", "check_blog"})       # 접속하는 포트는 셋뿐이다

    def test_the_provider_base_class_raises_for_every_port(self):
        provider = bw.WizardProvider()
        for name in bw.PORTS:
            with self.assertRaises(NotImplementedError):
                getattr(provider, name)(None, None, None)

    def test_the_request_types_keep_values_out_of_repr(self):
        opener = object()
        self.assertNotIn(repr(opener), repr(bw.WizardLoginRequest(KO, opener)))
        self.assertNotIn("내 블로그 이름", repr(bw.SaveBlogRequest(KO, "내 블로그 이름", ONE, "1")))
        self.assertNotIn("값", repr(bw.Press("edit_name", "값")))
        self.assertNotIn("값", repr(bw.Result("login", "값")))

    def test_the_frozen_state_cannot_be_changed_in_place(self):
        state = bw.new_state()
        with self.assertRaises(Exception):
            state.step = "fill"
        self.assertEqual(bw.new_state(), bw.new_state())

    def test_kind_blocker_reasons_in_order(self):
        free = {"naver": "naver_a", "blogger": KO, "github": "github_pages"}
        world = bw.WizardWorld(free=free)
        self.assertEqual(bw.kind_blocker(None, "blogger"), "")
        self.assertEqual(bw.kind_blocker(world, "naver"), "")
        self.assertEqual(bw.kind_blocker(bw.WizardWorld(free={**free, "naver": ""}), "naver"), "blogwiz_kind_full")
        self.assertEqual(bw.kind_blocker(bw.WizardWorld(free=free, connect_open=False), "blogger"), "blogwiz_kind_off")
        self.assertEqual(bw.kind_blocker(bw.WizardWorld(free=free, store_ok=False), "blogger"), "blogwiz_store_down")
        self.assertEqual(bw.kind_blocker(bw.WizardWorld(free=free, input_open=False), "blogger"), "blogwiz_key_input_off")
        self.assertEqual(bw.kind_blocker(bw.WizardWorld(free=free, input_open=False, keys=frozenset({KO})), "blogger"), "")          # 키가 이미 있으면 입력이 닫혀 있어도 쓸 수 있다
        self.assertEqual(bw.kind_blocker(bw.WizardWorld(free=free, input_open=False), "github"), "")


class TextTableTest(unittest.TestCase):
    DYNAMIC = (("blogwiz_kind_{}", bw.KINDS), ("blogwiz_kind_{}_a11y", bw.KINDS), ("blogwiz_step_{}", (bw.STEP_KIND, bw.STEP_KEY, bw.STEP_LOGIN, bw.STEP_ADDRESS, bw.STEP_FILL, bw.STEP_SAVE, bw.STEP_DONE)),
               ("blogwiz_why_{}", ("kind", "key", "login", "address", "fill", "save_blogger", "check", "save", "done")), ("blogwiz_login_{}", bw.LOGIN_REASONS), ("blogwiz_save_{}", bw.SAVE_FAILURES),
               ("blogwiz_check_{}", bw.CHECK_FAILURES), ("blogwiz_fill_{}", ("github", "naver")), ("blogwiz_working_{}", ("reread", "login", "blogs", "save", "check")))

    def used_keys(self):
        """코드가 글자 그대로 쓰는 `blogwiz_` 열쇠(문자열 상수)·이름 조각(`blogwiz_kind_` + 종류 …)의 앞머리·이름 조각으로 만드는 열쇠들."""
        literal, prefixes = set(), set()
        for name in ("blog_wizard.py", "blog_wizard_ctl.py", "blog_wizard_fake.py"):
            for node in ast.walk(ast.parse((CORE / name).read_text(encoding="utf-8"))):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if re.fullmatch(r"blogwiz_[a-z0-9_]*[a-z0-9]", node.value):
                        literal.add(node.value)
                    elif re.fullmatch(r"blogwiz_[a-z0-9_]*_", node.value):
                        prefixes.add(node.value)
        built = {pattern.format(item) for pattern, items in self.DYNAMIC for item in items}
        return literal, prefixes, built

    def test_every_key_the_code_names_exists_and_every_key_in_the_table_is_used(self):
        literal, prefixes, built = self.used_keys()
        self.assertEqual({key for key in literal | built if key not in T}, set(), "코드가 부르는 열쇠가 글자표에 없다")
        self.assertLessEqual(prefixes, {pattern.split("{")[0] for pattern, _items in self.DYNAMIC}, "코드가 이어 붙이는 열쇠 앞머리가 이 시험의 표에 없다")
        used = literal | built | {key for pair in bw.NOTES.values() for key in pair if key.startswith("blogwiz_")}
        unused = sorted(key for key in BLOG_WIZARD_T if key not in used)
        self.assertEqual(unused, ["blogwiz_act_fallback", "blogwiz_act_redo", "blogwiz_advanced_a11y", "blogwiz_advanced_a11y_open", "blogwiz_advanced_hide", "blogwiz_advanced_show", "blogwiz_close_ok", "blogwiz_done_checked", "blogwiz_leave_dirty", "blogwiz_leave_ok", "blogwiz_leave_saving", "blogwiz_leave_stay", "blogwiz_step_number", "blogwiz_steps_a11y", "blogwiz_title"], "화면(B)만 쓰는 열쇠 외에 안 쓰이는 열쇠가 있다")

    def test_the_table_is_merged_into_T_without_overwriting_anything(self):
        for key, value in BLOG_WIZARD_T.items():
            self.assertTrue(key.startswith("blogwiz_"), key)
            self.assertIs(T[key], value, key)
        self.assertEqual(len(BLOG_WIZARD_T), len(set(BLOG_WIZARD_T)))

    def test_sentences_are_plain_korean_without_codes_promises_or_stray_slots(self):
        slots = {"n", "total", "kind", "host", "name", "blog_id", "alias"}
        for key, value in BLOG_WIZARD_T.items():
            self.assertTrue(value.strip() and value == value.strip(), key)
            for word in FORBIDDEN:
                self.assertNotIn(word, value, key)
            self.assertNotRegex(value, r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b", key)
            self.assertNotRegex(value, r"Traceback|Exception|Error\b|https?://|://", key)
            self.assertEqual(set(re.findall(r"\{(\w*)\}", value)) - slots, set(), key)
            self.assertNotIn("{}", value, key)
        for key in ("blogwiz_fill_several", "blogwiz_fill_none_more", "blogwiz_fill_more"):
            self.assertEqual(BLOG_WIZARD_T[key].format(n=3).count("3"), 1, key)

    def test_button_names_are_short_and_the_buttons_the_sentences_name_exist(self):
        for key, value in BLOG_WIZARD_T.items():
            if key.startswith("blogwiz_act_"):
                self.assertLessEqual(len(value), 16, key)
        quoted = {name for key, value in BLOG_WIZARD_T.items() for name in re.findall(r"‘([^’]+)’", value) if key.startswith("blogwiz_") and not key.startswith("blogwiz_act_")}
        buttons = {value for key, value in BLOG_WIZARD_T.items() if key.startswith("blogwiz_act_")}
        elsewhere = {value for key, value in T.items() if not key.startswith("blogwiz_") and isinstance(value, str)}                 # 설정 화면 등 다른 화면의 단추 글(‘연결 확인’ 은 설정의 Blogger 연결에 있다)
        self.assertEqual(sorted(name for name in quoted - buttons if name not in elsewhere), [], "문장이 가리키는 단추가 단추 표에도 다른 화면의 글에도 없다")


# ================================================================================================================================
class KindStepTest(unittest.TestCase):
    def test_a_fresh_wizard_shows_only_the_kind_step_with_three_chips(self):
        wizard, _provider = inline()
        view = wizard.view()
        self.assertEqual([step["id"] for step in view["steps"]], ["kind"])
        self.assertEqual([item["value"] for item in view["actions"]], list(bw.KINDS))
        self.assertTrue(all(item["enabled"] and item["style"] == "chip" and item["why"] == "" for item in view["actions"]))
        self.assertEqual((view["current"], view["kind"], view["working"], view["exit"]), ("kind", "", "", ""))

    def test_a_chip_is_off_with_its_reason_when_the_kind_cannot_be_added_and_pressing_it_is_ignored(self):
        free = {"naver": "naver_a", "blogger": KO, "github": "github_pages"}
        cases = (({"free": {**free, "naver": ""}}, "naver", "blogwiz_kind_full"), ({"connect_open": False}, "blogger", "blogwiz_kind_off"), ({"store_ok": False}, "blogger", "blogwiz_store_down"),
                 ({"input_open": False}, "blogger", "blogwiz_key_input_off"), ({"free": {**free, "blogger": ""}}, "blogger", "blogwiz_kind_full"), ({"free": {**free, "github": ""}}, "github", "blogwiz_kind_full"))
        for kwargs, kind, why in cases:
            with self.subTest(kind=kind, why=why):
                wizard, provider = inline(**kwargs)
                chip = next(item for item in wizard.view()["actions"] if item["value"] == kind)
                self.assertFalse(chip["enabled"])
                self.assertEqual(chip["why"], T[why])
                before = list(provider.calls)
                self.assertEqual(wizard.send(bw.PRESS_CHOOSE_KIND, kind), "ignored")
                self.assertEqual(provider.calls, before)
                others = [item for item in wizard.view()["actions"] if item["value"] in bw.KINDS and item["value"] != kind]
                self.assertTrue(all(item["enabled"] for item in others))

    def test_a_blogger_key_already_stored_keeps_the_chip_on_even_when_key_input_is_closed(self):
        wizard, _provider = inline(input_open=False, keys={KO})
        self.assertTrue(next(item for item in wizard.view()["actions"] if item["value"] == "blogger")["enabled"])

    def test_when_no_kind_can_be_added_the_only_way_out_is_the_leave_button(self):
        wizard, _provider = inline(free={"naver": "", "blogger": "", "github": ""})
        self.assertEqual([(item["id"], item["enabled"]) for item in wizard.view()["actions"]][-1], ("leave", True))
        self.assertFalse(any(item["enabled"] for item in wizard.view()["actions"] if item["id"] == "choose_kind"))
        wizard.send(bw.PRESS_LEAVE)
        self.assertEqual(wizard.view()["exit"], "blogs")

    def test_unknown_values_and_unknown_names_are_ignored_without_touching_the_provider(self):
        wizard, provider = inline()
        before = list(provider.calls)
        for value in ("bogus", None, 3, ["blogger"], ("blogger",), {"blogger"}, "Blogger"):
            self.assertEqual(wizard.send(bw.PRESS_CHOOSE_KIND, value), "ignored", value)
        self.assertEqual(wizard.send("no_such_press"), "unknown")
        self.assertEqual(wizard.send(None), "unknown")
        self.assertEqual(wizard.send(["restart"]), "unknown")
        self.assertEqual(provider.calls, before)
        self.assertEqual(wizard.step, "kind")

    def test_a_kind_that_is_not_blogger_skips_key_and_login(self):
        for kind in ("naver", "github"):
            wizard, _provider = inline()
            fake.play(wizard, (bw.PRESS_CHOOSE_KIND, kind))
            self.assertEqual((wizard.step, wizard.kind), ("address", kind))
            self.assertEqual([step["id"] for step in wizard.view()["steps"]], list(bw.STEPS[kind]))


class KeyStepTest(unittest.TestCase):
    def test_choosing_blogger_without_a_card_stops_at_the_key_step_with_the_make_button_first(self):
        wizard, provider = inline()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual(wizard.step, "key")
        self.assertEqual(action_ids(wizard), ["make_key_card", "back"])
        make = action(wizard, "make_key_card")
        self.assertEqual((make["needs"], make["style"], make["text"]), ("api_card", "primary", T["blogwiz_act_make_key_card"]))
        self.assertEqual(wizard.view()["headline"], T["blogwiz_why_key"])
        self.assertEqual(step_states(wizard), {"kind": "done", "key": "current", "login": "todo", "address": "todo", "fill": "todo", "save": "todo", "done": "todo"})
        self.assertEqual(provider.requests[-1][1], bw.ReadStateRequest("blogger", ""))

    def test_making_a_card_only_opens_the_window_and_saving_moves_on_after_reread(self):
        wizard, provider = inline()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        before = list(provider.calls)
        fake.play(wizard, bw.PRESS_MAKE_KEY_CARD)
        self.assertEqual((wizard.step, notice_text(wizard)), ("key", T["blogwiz_key_card_open"]))
        self.assertEqual(provider.calls, before)                                     # 상태 기계는 키를 저장하지 않는다 — 저장은 카드 입력 창의 '저장' 만 한다
        provider.keys.add(KO)                                                        # 입력 창에서 저장한 것으로 친다
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual(wizard.step, "login")
        self.assertEqual(notice_text(wizard), T["blogwiz_key_ok"])

    def test_choosing_an_existing_card_moves_to_its_slot_and_on(self):
        wizard, provider = inline(keys={EN})                                         # 영문 카드만 있다 — 첫 빈 슬롯은 한글이라 키 단계에 멈춘다
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual((wizard.step, wizard.state.slot), ("key", KO))
        self.assertEqual(action_ids(wizard), ["choose_key_card", "back"])            # 고를 카드가 있으면 만들기 단추는 없다
        choose = action(wizard, "choose_key_card")
        self.assertEqual((choose["value"], choose["text"]), (EN, T["blogwiz_act_choose_key_card"].format(alias="영문")))
        fake.play(wizard, (bw.PRESS_CHOOSE_KEY_CARD, EN))
        self.assertEqual((wizard.step, wizard.state.slot, notice_text(wizard)), ("login", EN, T["blogwiz_key_ok"]))

    def test_a_card_for_an_occupied_slot_is_not_choosable(self):
        wizard, provider = inline(keys={KO, EN}, refs={EN: "7777777777"})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_REDO, "key"))
        self.assertEqual([item["value"] for item in wizard.view()["actions"] if item["id"] == "choose_key_card"], [KO])
        self.assertEqual(wizard.send(bw.PRESS_CHOOSE_KEY_CARD, EN), "ignored")
        self.assertEqual(wizard.send(bw.PRESS_CHOOSE_KEY_CARD, "blogger_xx"), "ignored")
        self.assertEqual(wizard.send(bw.PRESS_MAKE_KEY_CARD), "ignored")             # 고를 카드가 있으면 만들기를 받지 않는다

    def test_back_from_the_key_step_goes_to_the_kind_step_and_choosing_the_same_kind_comes_back(self):
        wizard, _provider = inline()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), bw.PRESS_BACK)
        self.assertEqual((wizard.step, wizard.kind, wizard.state.prev_kind), ("kind", "", "blogger"))
        self.assertEqual([step["id"] for step in wizard.view()["steps"]], ["kind"])
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual((wizard.step, wizard.kind, wizard.state.prev_kind), ("key", "blogger", ""))

    def test_input_closing_while_the_key_step_is_open_stops_the_make_button_and_says_why(self):
        wizard, provider = inline()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        provider.input_open = False
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual(wizard.step, "key")
        self.assertEqual(action_ids(wizard), ["back", "restart"])
        self.assertEqual(notice_text(wizard), T["blogwiz_key_input_off"])
        self.assertEqual(wizard.view()["notice"]["action"], {"id": "go_settings", "text": T["blogwiz_act_go_settings"], "a11y": T["blogwiz_act_go_settings"]})          # 설정 이동 단추(D1-3)
        self.assertEqual(wizard.send(bw.PRESS_MAKE_KEY_CARD), "ignored")

    def test_input_closed_at_the_kind_step_also_offers_the_settings_button(self):
        wizard, _provider = inline(input_open=False)
        notice = wizard.view()["notice"]
        self.assertEqual((wizard.step, notice["text"]), ("kind", T["blogwiz_key_input_off_notice"]))
        self.assertEqual(notice["action"]["id"], "go_settings")

    def test_input_closed_but_a_card_exists_still_lets_the_user_choose_it(self):
        wizard, _provider = inline(keys={EN}, input_open=False)
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual(action_ids(wizard), ["choose_key_card", "back"])
        fake.play(wizard, (bw.PRESS_CHOOSE_KEY_CARD, EN))
        self.assertEqual((wizard.step, wizard.state.slot), ("login", EN))


class LoginStepTest(unittest.TestCase):
    def test_after_the_key_the_login_step_shows_the_key_note_and_the_login_button_needs_an_opener(self):
        wizard, provider = inline()
        to_login(wizard)
        self.assertEqual((wizard.step, notice_text(wizard)), ("login", T["blogwiz_key_ok"]))
        self.assertEqual(action_ids(wizard), ["login", "back"])
        self.assertEqual(action(wizard, "login")["needs"], "open_url")
        self.assertEqual(step_states(wizard)["key"], "done")
        self.assertEqual(wizard.view()["steps"][1]["summary"], T["blogwiz_sum_key"])
        opener = object()
        fake.play(wizard, (bw.PRESS_LOGIN, opener))
        request = next(request for port, request in provider.requests if port == "login")
        self.assertIs(request.open_url, opener)
        self.assertFalse(request.other_account)
        self.assertEqual((wizard.step, notice_text(wizard)), ("address", T["blogwiz_login_ok"]))

    def test_each_login_reason_has_its_sentence_and_the_login_button_comes_back_as_try_again(self):
        for reason in bw.LOGIN_REASONS:
            with self.subTest(reason=reason):
                wizard, provider = inline()
                provider.script("login", bw.LoginResult("failed", reason))
                to_address(wizard)
                self.assertEqual((wizard.step, wizard.state.failure), ("login", "login:" + reason))
                self.assertEqual(notice_text(wizard), T["blogwiz_login_" + reason])
                again = action(wizard, "login")
                self.assertEqual(again["text"], T["blogwiz_act_login_again"])
                self.assertIn("back", action_ids(wizard))

    def test_a_wrong_key_puts_pick_the_key_again_first_and_it_leads_back_to_the_key_step(self):
        wizard, provider = inline()
        provider.script("login", bw.LoginResult("failed", "key_wrong"))
        to_address(wizard)
        first = wizard.view()["actions"][0]
        self.assertEqual((first["id"], first["value"], first["style"], first["text"]), ("redo", "key", "primary", T["blogwiz_act_pick_key_again_card"]))
        fake.play(wizard, (bw.PRESS_REDO, "key"))
        self.assertEqual((wizard.step, wizard.state.forced), ("key", "key"))
        fake.play(wizard, (bw.PRESS_CHOOSE_KEY_CARD, KO), bw.PRESS_LOGIN)
        self.assertEqual((wizard.step, wizard.state.failure), ("address", ""))

    def test_failures_given_as_exceptions_are_sorted_by_reason_then_code(self):
        cases = ((fake.FakeFailure(code="KEY_AUTH_FAILED"), "key_wrong"), (fake.FakeFailure(reason="denied"), "denied"), (fake.FakeFailure(reason="scope", code="KEY_AUTH_FAILED"), "scope"),
                 (fake.FakeFailure(code="NETWORK_TIMEOUT"), "timeout"), (fake.FakeFailure(code="LOGIN_TIMEOUT"), "timeout"), (fake.FakeFailure(code="SOMETHING"), "other"), (fake.FakeFailure(reason="bogus"), "other"),
                 (RuntimeError("raw text"), "other"), (SystemExit(3), "other"))
        for failure, reason in cases:
            with self.subTest(reason=reason, failure=repr(failure)[:40]):
                wizard, provider = inline()
                provider.script("login", failure)
                to_address(wizard)
                self.assertEqual(wizard.state.failure, "login:" + reason)
                self.assertNotIn("raw text", json.dumps(wizard.view(), ensure_ascii=False))

    def test_an_unknown_reason_in_a_failed_result_reads_as_other(self):
        wizard, provider = inline()
        provider.script("login", bw.LoginResult("failed", "bogus"), bw.LoginResult("weird"))
        to_address(wizard)
        self.assertEqual(wizard.state.failure, "login:other")
        fake.play(wizard, bw.PRESS_LOGIN)
        self.assertEqual(wizard.state.failure, "login:other")


class SkipTest(unittest.TestCase):
    def test_a_stored_key_skips_the_key_step_and_says_already(self):
        wizard, _provider = inline(keys={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual(wizard.step, "login")
        self.assertEqual(step_states(wizard)["key"], "skipped")
        self.assertEqual(wizard.view()["steps"][1]["summary"], T["blogwiz_sum_key_skipped"])

    def test_a_stored_key_and_login_skip_both_and_the_address_step_is_next(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual(wizard.step, "address")
        self.assertEqual({key: state for key, state in step_states(wizard).items() if key in ("key", "login")}, {"key": "skipped", "login": "skipped"})
        self.assertEqual([item["summary"] for item in wizard.view()["steps"][1:3]], [T["blogwiz_sum_key_skipped"], T["blogwiz_sum_login_skipped"]])
        self.assertNotIn("save_blog", provider.calls)
        self.assertNotIn("login", provider.calls)

    def test_back_from_the_address_step_jumps_over_skipped_steps_to_the_kind_step(self):
        wizard, _provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), bw.PRESS_BACK)
        self.assertEqual((wizard.step, wizard.kind), ("kind", ""))

    def test_back_goes_to_a_step_the_user_did_themselves_and_keep_moves_on_without_redoing_it(self):
        wizard, provider = inline()
        to_address(wizard)
        fake.play(wizard, bw.PRESS_BACK)
        self.assertEqual((wizard.step, wizard.state.forced), ("login", "login"))
        self.assertEqual(action_ids(wizard), ["login", "keep", "back"])
        calls = list(provider.calls)
        fake.play(wizard, bw.PRESS_KEEP)
        self.assertEqual((wizard.step, wizard.state.forced), ("address", ""))
        self.assertEqual([port for port in provider.calls[len(calls):]], ["reread_state"])
        self.assertEqual(step_states(wizard)["login"], "skipped")                                  # 다시 하지 않고 그대로 쓰기로 했으니 '이미 되어 있어요' 로 접힌다
        self.assertEqual(wizard.view()["steps"][2]["summary"], T["blogwiz_sum_login_skipped"])

    def test_redo_key_with_a_stored_card_stays_on_the_key_step_until_the_card_is_chosen(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_REDO, "key"))
        self.assertEqual((wizard.step, wizard.state.forced), ("key", "key"))
        self.assertEqual(action_ids(wizard), ["choose_key_card", "back"])
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual(wizard.step, "key")                                                   # 다시 읽어도 일부러 돌아온 단계에 머문다
        fake.play(wizard, (bw.PRESS_CHOOSE_KEY_CARD, KO))
        self.assertEqual(wizard.step, "address")                                               # 로그인도 이미 돼 있어 주소 단계로 간다

    def test_keep_is_only_valid_on_a_forced_step_whose_condition_is_already_true(self):
        wizard, _provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual(wizard.send(bw.PRESS_KEEP), "ignored")                                # 주소 단계에서는 받지 않는다
        fake.play(wizard, (bw.PRESS_REDO, "key"))
        wizard.provider.keys.clear()
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual(wizard.send(bw.PRESS_KEEP), "ignored")                                # 키가 없어졌으면 그대로 쓸 수 없다
        self.assertNotIn("choose_key_card", action_ids(wizard))


# ================================================================================================================================
class AddressStepTest(unittest.TestCase):
    def test_the_address_step_shows_the_field_and_keeps_what_was_typed_when_the_address_is_wrong(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        field_ = wizard.view()["fields"]["address"]
        self.assertEqual((field_["visible"], field_["text"], field_["label"], field_["placeholder"]), (True, "", T["blogwiz_address_label"], T["blogwiz_address_placeholder"]))
        self.assertEqual(action(wizard, "submit_address")["needs"], "text")
        bad = "http://192.168.0.1/admin"
        before = list(provider.calls)
        self.assertEqual(wizard.send(bw.PRESS_SUBMIT_ADDRESS, bad), "ok")
        self.assertEqual(provider.calls, before)                                               # 풀 수 없는 주소는 포트를 부르지 않는다
        self.assertEqual((wizard.step, wizard.state.failure, wizard.view()["fields"]["address"]["text"]), ("address", "address:ip", bad))
        self.assertEqual(notice_text(wizard), resolve(bad, want="blogger").text)
        self.assertEqual(action_ids(wizard), ["submit_address", "back"])

    def test_typed_address_is_kept_before_submit_and_only_submit_reads_it(self):
        """제출 전 주소 글도 상태에 있다(결정 D-1161) — 치는 동안은 해석·실패 표시·포트 호출이 없고, 나가기 확인이 그 글을 센다."""
        wizard, provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        before = list(provider.calls)
        self.assertEqual(wizard.leave_check(), "")
        self.assertEqual(wizard.send(bw.PRESS_EDIT_ADDRESS, "example-one.blogspot.com"), "ok")
        self.assertEqual((wizard.step, wizard.state.address_text, wizard.state.address, wizard.state.failure), ("address", "example-one.blogspot.com", None, ""))
        self.assertEqual(wizard.view()["fields"]["address"]["text"], "example-one.blogspot.com")
        self.assertIsNone(wizard.view()["notice"])                                               # 실패 표시는 제출 때만이다
        self.assertEqual(provider.calls, before)                                                 # 치는 동안 포트를 부르지 않는다
        self.assertEqual(wizard.leave_check(), "dirty")                                          # 제출 전 글도 나가기 확인이 센다
        wizard.send(bw.PRESS_EDIT_ADDRESS, "   ")
        self.assertEqual(wizard.leave_check(), "")                                               # 공백뿐이면 친 것으로 치지 않는다
        wizard.send(bw.PRESS_EDIT_ADDRESS, "x" * (bw.TEXT_CAP + 500))
        self.assertEqual(wizard.state.address_text, "x" * bw.TEXT_CAP)                           # 글자 수 상한(TEXT_CAP)이 편집에도 걸린다
        for value in (None, 5, ["example-one.blogspot.com"]):
            self.assertEqual(wizard.send(bw.PRESS_EDIT_ADDRESS, value), "ignored", value)
        self.assertEqual(wizard.state.address_text, "x" * bw.TEXT_CAP)

    def test_typed_address_survives_back_and_redo_but_not_restart_or_a_kind_change(self):
        wizard, _provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_EDIT_ADDRESS, ADDRESS))
        fake.play(wizard, bw.PRESS_BACK)                                                         # 주소 단계에서 뒤로(건너뛴 키·로그인을 넘어 종류로)
        self.assertEqual(wizard.step, "kind")
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))                                     # 같은 종류로 복귀하면 친 글이 그대로다
        self.assertEqual((wizard.step, wizard.view()["fields"]["address"]["text"]), ("address", ADDRESS))
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))                                    # 제출 뒤 동작은 기존과 같다(채움으로)
        self.assertEqual(wizard.step, "fill")
        self.assertEqual(wizard.send(bw.PRESS_EDIT_ADDRESS, "https://other.blogspot.com/"), "ignored")   # 주소 단계가 아니면 받지 않는다
        fake.play(wizard, (bw.PRESS_REDO, "address"))                                            # 다시 하기로 돌아와도 제출한 글이 남는다
        self.assertEqual((wizard.step, wizard.view()["fields"]["address"]["text"]), ("address", ADDRESS))
        fake.play(wizard, bw.PRESS_BACK, (bw.PRESS_CHOOSE_KIND, "naver"))                        # 종류를 바꾸면 지운다
        self.assertEqual((wizard.step, wizard.state.address_text, wizard.view()["fields"]["address"]["text"]), ("address", "", ""))
        fake.play(wizard, (bw.PRESS_EDIT_ADDRESS, "https://blog.naver.com/example_id"), bw.PRESS_RESTART)
        self.assertEqual((wizard.step, wizard.state.address_text, wizard.leave_check()), ("kind", "", ""))   # 처음으로 돌아가면 지운다

    def test_editing_after_a_failed_submit_keeps_the_failure_until_the_next_submit(self):
        wizard, _provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, "http://192.168.0.1/admin"))
        failure, notice = wizard.state.failure, notice_text(wizard)
        wizard.send(bw.PRESS_EDIT_ADDRESS, ADDRESS)
        self.assertEqual((wizard.state.address_text, wizard.state.failure, notice_text(wizard)), (ADDRESS, failure, notice))
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual((wizard.step, wizard.state.failure), ("fill", ""))

    def test_editing_after_a_failed_list_read_withdraws_the_resolved_address_and_retry(self):
        """목록 읽기가 실패한 뒤 주소 글을 고치면 옛 주소로 풀어낸 값과 다시 시도를 거둔다(결정 D-1161 보완) — 보이는 주소와 다른 블로그가 채워져 저장되면 안 된다."""
        wizard, provider = inline(keys={KO}, logins={KO})
        provider.script("list_blogs", fake.FakeFailure("구글이 잠시 응답하지 않아요. 조금 뒤에 다시 해 주세요.", "BLOGGER_SERVER_ERROR"))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual((wizard.step, wizard.state.failure, wizard.state.retry_port), ("address", "list:failed", "list_blogs"))
        self.assertIsNotNone(wizard.state.address)
        self.assertEqual(action_ids(wizard), ["submit_address", "back", "retry"])
        notice = notice_text(wizard)
        wizard.send(bw.PRESS_EDIT_ADDRESS, ADDRESS)                                              # 같은 글을 다시 보내는 편집은 아무것도 거두지 않는다
        self.assertEqual((wizard.state.retry_port, action_ids(wizard)), ("list_blogs", ["submit_address", "back", "retry"]))
        self.assertIsNotNone(wizard.state.address)
        other = "https://example-two.example.org/"
        wizard.send(bw.PRESS_EDIT_ADDRESS, other)                                                # 제출한 글과 달라지면 풀어낸 주소와 다시 시도를 거둔다
        self.assertEqual((wizard.step, wizard.state.address_text, wizard.state.address, wizard.state.retry_port, wizard.state.chosen), ("address", other, None, "", ""))
        self.assertEqual((wizard.state.failure, notice_text(wizard)), ("list:failed", notice))   # 실패 문장은 다음 제출까지 남는다(결정 D-1161)
        self.assertEqual(action_ids(wizard), ["submit_address", "back"])
        self.assertEqual(wizard.send(bw.PRESS_RETRY), "ignored")                                 # 옛 주소로 찾은 블로그가 채워지는 길이 없다
        self.assertEqual(provider.calls.count("list_blogs"), 1)
        wizard.send(bw.PRESS_EDIT_ADDRESS, ADDRESS)                                              # 같은 글로 되돌려도 거둔 값은 되살리지 않는다 — 다시 제출해야 한다
        self.assertEqual((wizard.state.address, wizard.state.retry_port, action_ids(wizard)), (None, "", ["submit_address", "back"]))
        self.assertEqual(wizard.send(bw.PRESS_RETRY), "ignored")
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual((wizard.step, wizard.state.branch, wizard.state.chosen), ("fill", "found", ONE))
        wizard2, provider2 = inline(keys={KO}, logins={KO})                                     # 고친 새 주소를 제출하면 그 주소의 블로그가 채워진다
        provider2.script("list_blogs", fake.FakeFailure("구글이 잠시 응답하지 않아요.", "BLOGGER_SERVER_ERROR"))
        fake.play(wizard2, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS), (bw.PRESS_EDIT_ADDRESS, other), (bw.PRESS_SUBMIT_ADDRESS, other))
        self.assertEqual((wizard2.step, wizard2.state.branch, wizard2.state.chosen, wizard2.view()["fields"]["number"]["text"]), ("fill", "found", TWO, TWO))

    def test_each_bad_address_stops_before_the_port_and_names_its_reason(self):
        table = ("", "   ", "http://127.0.0.1/", "http://localhost/", "https://user:pw@example.blogspot.com/", "javascript:alert(1)", "ftp://example.com/", "https://evil.com\\@a.blogspot.com",
                 "https://abc.blogspot.com:8080/", "https://a.blogspot.com.evil.com/", "https://example-user.github.io/example-repo/", "https://blog.naver.com/example_id", "a b c d e f", "x" * 3000)
        for text in table:
            with self.subTest(text=text[:40]):
                wizard, provider = inline(keys={KO}, logins={KO})
                fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
                before = list(provider.calls)
                wizard.send(bw.PRESS_SUBMIT_ADDRESS, text)
                problem = resolve(text, want="blogger")
                self.assertEqual(wizard.state.failure, "address:" + problem.code)
                self.assertEqual(provider.calls, before)
                self.assertEqual(wizard.view()["fields"]["address"]["text"], text[:bw.TEXT_CAP])
                self.assertEqual(wizard.step, "address")

    def test_non_text_values_are_ignored_by_the_address_press(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        before = list(provider.calls)
        for value in (None, 5, b"https://a.blogspot.com", ["https://a.blogspot.com"]):
            self.assertEqual(wizard.send(bw.PRESS_SUBMIT_ADDRESS, value), "ignored", value)
        self.assertEqual(provider.calls, before)

    def test_a_pasted_public_address_matches_the_blog_with_that_host_and_fills_name_and_number(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, "  <https://example-one.blogspot.com/2020/01/post.html>  "))
        self.assertEqual((wizard.step, wizard.state.branch, wizard.state.chosen), ("fill", "found", ONE))
        view = wizard.view()
        self.assertEqual((view["fields"]["name"]["text"], view["fields"]["number"]["text"]), ("예시 블로그", ONE))
        self.assertEqual(view["notice"]["tone"], "ok")
        self.assertIn(T["blogwiz_fill_found"], view["notice"]["text"])
        self.assertIn(T["blogaddr_notice_path_dropped"], view["notice"]["text"])               # 주소를 고쳐 읽은 일도 알린다
        self.assertEqual(view["steps"][3]["summary"], T["blogwiz_sum_address"].format(host="example-one.blogspot.com"))
        self.assertEqual(provider.calls.count("list_blogs"), 1)
        self.assertEqual(provider.requests[[port for port, _ in provider.requests].index("list_blogs")][1], bw.ListBlogsRequest(KO))

    def test_an_admin_address_is_matched_by_its_number_and_a_number_not_in_the_list_finds_none(self):
        wizard, _provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, "https://www.blogger.com/blog/posts/" + TWO))
        self.assertEqual((wizard.state.branch, wizard.state.chosen, wizard.view()["fields"]["name"]["text"]), ("found", TWO, "예시 블로그 둘"))
        fake.play(wizard, bw.PRESS_BACK, (bw.PRESS_SUBMIT_ADDRESS, "https://www.blogger.com/blog/posts/9999999999"))
        self.assertEqual((wizard.state.branch, wizard.state.chosen, len(wizard.view()["choices"])), ("none", "", 2))

    def test_a_custom_domain_is_matched_by_the_host_the_provider_read_for_that_blog(self):
        wizard, _provider = inline(keys={KO}, logins={KO}, blogs=((ONE, "내 블로그", "blog.example.org"),))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, "https://blog.example.org/"))
        self.assertEqual((wizard.state.branch, wizard.state.chosen), ("found", ONE))
        fake.play(wizard, bw.PRESS_BACK, (bw.PRESS_SUBMIT_ADDRESS, "https://www.blog.example.org/"))
        self.assertEqual((wizard.state.branch, wizard.state.chosen), ("found", ONE))           # `www.` 하나 차이는 같은 호스트로 본다
        fake.play(wizard, bw.PRESS_BACK, (bw.PRESS_SUBMIT_ADDRESS, "https://other.example.org/"))
        self.assertEqual(wizard.state.branch, "none")

    def test_a_blog_without_a_readable_address_is_never_a_match_but_stays_in_the_list(self):
        wizard, _provider = inline(keys={KO}, logins={KO}, blogs=((ONE, "주소 모르는 블로그", None), (TWO, "다른 블로그", "example-two.example.org")))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual((wizard.state.branch, len(wizard.view()["choices"])), ("none", 2))

    def test_two_blogs_with_the_same_address_ask_the_user_to_pick_and_the_pick_decides_the_name(self):
        twins = ((ONE, "첫째", "example-one.blogspot.com"), (TWO, "둘째", "example-one.blogspot.com"), ("3456789012", "셋째", "example-three.blogspot.com"))
        wizard, _provider = inline(keys={KO}, logins={KO}, blogs=twins)
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        view = wizard.view()
        self.assertEqual((wizard.state.branch, wizard.state.chosen, [item["index"] for item in view["choices"]]), ("several", "", [0, 1]))
        self.assertEqual(view["notice"]["text"], T["blogwiz_fill_several"].format(n=2))
        self.assertEqual(view["choices_title"], T["blogwiz_fill_list_title"])
        self.assertEqual(action_ids(wizard), ["back"])                                          # 고르기 전에는 등록 단추가 없다
        for value in (-1, 2, 3, True, "0", None, 1.0):
            self.assertEqual(wizard.send(bw.PRESS_PICK_BLOG, value), "ignored", value)         # 같은 주소 아닌 셋째·범위 밖·자료형이 다른 값은 받지 않는다
        fake.play(wizard, (bw.PRESS_PICK_BLOG, 1))
        self.assertEqual((wizard.state.chosen, wizard.view()["fields"]["name"]["text"], wizard.view()["fields"]["number"]["text"]), (TWO, "둘째", TWO))
        self.assertEqual([item["chosen"] for item in wizard.view()["choices"]], [False, True])
        self.assertEqual(action_ids(wizard), ["register", "back"])

    def test_when_nothing_matches_the_whole_list_is_offered_and_the_user_can_pick_or_sign_in_again(self):
        wizard, _provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, fake.NOT_FOUND_ADDRESS))
        view = wizard.view()
        self.assertEqual((wizard.state.branch, len(view["choices"])), ("none", 2))
        self.assertEqual(view["notice"]["text"], T["blogwiz_fill_none"])
        self.assertEqual(action_ids(wizard), ["back", "other_account"])
        fake.play(wizard, (bw.PRESS_PICK_BLOG, 0))
        self.assertEqual((wizard.state.chosen, action_ids(wizard)), (ONE, ["register", "back", "other_account"]))

    def test_more_than_fifty_blogs_are_cut_and_the_sentence_says_how_many_were_read(self):
        many = tuple((str(1000000000 + number), f"블로그 {number}", f"many-{number}.example.org") for number in range(60))
        wizard, _provider = inline(keys={KO}, logins={KO}, blogs=many)
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, fake.NOT_FOUND_ADDRESS))
        view = wizard.view()
        self.assertEqual((len(wizard.state.blogs), wizard.state.more, len(view["choices"])), (50, True, 50))
        self.assertEqual(view["notice"]["text"], T["blogwiz_fill_none_more"].format(n=50))
        wizard2, _provider2 = inline(keys={KO}, logins={KO}, blogs=SAMPLE_WITH_MORE)
        fake.play(wizard2, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, fake.NOT_FOUND_ADDRESS))
        self.assertEqual(wizard2.view()["notice"]["text"], T["blogwiz_fill_none"])               # 더 있다는 표시가 없으면 평범한 문장

    def test_an_empty_list_asks_for_another_account_as_the_main_button(self):
        wizard, _provider = inline(keys={KO}, logins={KO}, blogs=())
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        view = wizard.view()
        self.assertEqual((wizard.state.branch, view["choices"], view["notice"]["text"]), ("empty", [], T["blogwiz_fill_empty"]))
        self.assertEqual([(item["id"], item["style"]) for item in view["actions"]], [("back", "secondary"), ("other_account", "primary")])
        self.assertEqual(wizard.send(bw.PRESS_REGISTER), "ignored")

    def test_choosing_another_account_goes_to_the_login_step_with_the_flag_and_comes_back_to_the_address(self):
        wizard, provider = inline(keys={KO}, logins={KO}, blogs=())
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS), bw.PRESS_OTHER_ACCOUNT)
        self.assertEqual((wizard.step, wizard.state.other_account, wizard.state.forced), ("login", True, "login"))
        self.assertEqual(wizard.view()["fields"]["address"]["visible"], False)
        self.assertEqual(wizard.state.address_text, ADDRESS)                                   # 친 주소는 남는다
        provider.blogs = SAMPLE_BLOGS_TUPLE
        fake.play(wizard, bw.PRESS_LOGIN)
        request = [request for port, request in provider.requests if port == "login"][-1]
        self.assertTrue(request.other_account)
        self.assertEqual((wizard.step, wizard.state.other_account, wizard.view()["fields"]["address"]["text"]), ("address", False, ADDRESS))
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual(wizard.state.branch, "found")

    def test_a_failed_list_read_keeps_the_address_and_offers_try_again_with_the_providers_easy_sentence(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        provider.script("list_blogs", fake.FakeFailure("구글이 잠시 응답하지 않아요. 조금 뒤에 다시 해 주세요.", "BLOGGER_SERVER_ERROR"))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual((wizard.step, wizard.state.failure, notice_text(wizard)), ("address", "list:failed", "구글이 잠시 응답하지 않아요. 조금 뒤에 다시 해 주세요."))
        self.assertEqual(action_ids(wizard), ["submit_address", "back", "retry"])
        self.assertEqual(wizard.view()["fields"]["address"]["text"], ADDRESS)
        fake.play(wizard, bw.PRESS_RETRY)
        self.assertEqual((wizard.step, wizard.state.branch), ("fill", "found"))
        self.assertEqual(provider.calls.count("list_blogs"), 2)

    def test_a_sentence_from_the_provider_is_masked_and_cut_and_an_empty_one_falls_back_to_ours(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        provider.script("list_blogs", fake.FakeFailure(f"실패했어요 {SECRET} " + "가" * 500, "X"), fake.FakeFailure("", "X"))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        text = notice_text(wizard)
        self.assertNotIn(SECRET, text)
        self.assertLessEqual(len(text), bw.FAILURE_CAP + 40)
        fake.play(wizard, bw.PRESS_RETRY)
        self.assertEqual(notice_text(wizard), T["blogwiz_list_failed"])

    def test_a_login_that_expired_while_reading_the_list_sends_the_user_back_to_the_login_step(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        provider.script("list_blogs", fake.FakeFailure("로그인이 풀렸어요.", "BLOGGER_AUTH_EXPIRED"))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual((wizard.step, wizard.state.forced, notice_text(wizard)), ("login", "login", T["blogwiz_back_login_missing"]))
        self.assertEqual(wizard.state.address_text, ADDRESS)
        self.assertEqual(provider.calls[-2:], ["list_blogs", "reread_state"])

    def test_bad_list_results_are_a_failure_not_a_crash(self):
        for outcome in (None, "oops", BlogList("other_slot", (BlogChoice(ONE, "x", "a.example.org"),)), 5):
            with self.subTest(outcome=repr(outcome)[:30]):
                wizard, provider = inline(keys={KO}, logins={KO})
                provider.script("list_blogs", outcome)
                fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
                self.assertEqual((wizard.step, wizard.state.failure), ("address", "list:failed"))
                self.assertEqual(wizard.internal_errors, 0)

    def test_blog_entries_that_are_not_blogs_are_dropped_and_odd_containers_do_not_break_the_read(self):
        entries = (BlogChoice(ONE, "예시", "example-one.blogspot.com"), BlogChoice("12ab", "숫자가 아님", "x.example.org"), BlogChoice("", "번호 없음", None), "문자열", None, BlogChoice(TWO, None, None))
        wizard, provider = inline(keys={KO}, logins={KO})
        provider.script("list_blogs", BlogList(KO, entries))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, fake.NOT_FOUND_ADDRESS))
        self.assertEqual([blog.blog_id for blog in wizard.state.blogs], [ONE, TWO])
        self.assertEqual(wizard.view()["choices"][1]["text"], T["blogwiz_fill_unnamed"])
        wizard2, provider2 = inline(keys={KO}, logins={KO})
        provider2.script("list_blogs", BlogList(KO, None))
        fake.play(wizard2, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual((wizard2.state.branch, wizard2.internal_errors), ("empty", 0))

    def test_names_from_the_provider_are_masked_and_cut_in_chips_summaries_and_the_name_field(self):
        wizard, _provider = inline(keys={KO}, logins={KO}, blogs=((ONE, f"내 블로그 {SECRET}", "example-one.blogspot.com"), (TWO, "가" * 200, None)))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, fake.NOT_FOUND_ADDRESS))
        dumped = json.dumps(wizard.view(), ensure_ascii=False)
        self.assertNotIn(SECRET, dumped)
        self.assertLessEqual(len(wizard.view()["choices"][1]["text"]), bw.NAME_SHOWN + 3)
        fake.play(wizard, (bw.PRESS_PICK_BLOG, 0))
        self.assertNotIn(SECRET, json.dumps(wizard.view(), ensure_ascii=False))
        self.assertNotIn(SECRET, repr(wizard.state.name))                                      # 구글이 보낸 이름은 상태에 담기 전에 가린다


SAMPLE_BLOGS_TUPLE = fake.SAMPLE_BLOGS
SAMPLE_WITH_MORE = fake.SAMPLE_BLOGS


# ================================================================================================================================
class FillStepTest(unittest.TestCase):
    def found(self, **kw):
        wizard, provider = inline(**kw)
        to_fill(wizard)
        return wizard, provider

    def test_name_rules_block_the_register_button_with_the_reason_until_fixed(self):
        limit = bf.SPEC["display_name"].limit
        cases = (("", "blogwiz_fill_name_empty"), ("   ", "blogwiz_fill_name_empty"), ("가" * (limit + 1), "blogwiz_fill_name_long"), ("<script>x</script>", "blogwiz_fill_name_markup"), ("이름 <b>", "blogwiz_fill_name_markup"))
        for text, key in cases:
            with self.subTest(text=text[:20]):
                wizard, provider = self.found()
                fake.play(wizard, (bw.PRESS_EDIT_NAME, text))
                register = action(wizard, "register")
                self.assertEqual((register["enabled"], register["why"], wizard.view()["fields"]["name"]["error"]), (False, T[key], T[key]))
                before = list(provider.calls)
                self.assertEqual(wizard.send(bw.PRESS_REGISTER), "ignored")
                self.assertEqual(provider.calls, before)
                fake.play(wizard, (bw.PRESS_EDIT_NAME, "고친 이름"))
                self.assertTrue(action(wizard, "register")["enabled"])
                self.assertEqual(wizard.view()["fields"]["name"]["error"], "")

    def test_the_name_sent_to_the_port_is_the_one_line_cleaned_text(self):
        wizard, provider = self.found()
        fake.play(wizard, (bw.PRESS_EDIT_NAME, "  새   이름 \t입니다  "), bw.PRESS_REGISTER)
        request = next(request for port, request in provider.requests if port == "save_blog")
        self.assertEqual((request.slot, request.display_name, request.blog_ref, request.version), (KO, "새 이름 입니다", ONE, "1"))
        self.assertEqual(provider.names[KO], "새 이름 입니다")

    def test_a_long_typed_name_is_cut_in_the_state_and_flagged_not_silently_saved_short(self):
        wizard, _provider = self.found()
        fake.play(wizard, (bw.PRESS_EDIT_NAME, "가" * 1000))
        self.assertEqual(len(wizard.state.name), bw.NAME_CAP)
        self.assertEqual(wizard.view()["fields"]["name"]["error"], T["blogwiz_fill_name_long"])

    def test_the_number_can_be_changed_only_to_digits_and_the_new_number_is_what_is_saved(self):
        for text in ("12a", "", "9" * 26, "１２３", "-5", "1 2"):
            with self.subTest(text=text):
                wizard, _provider = self.found()
                fake.play(wizard, (bw.PRESS_EDIT_NUMBER, text))
                self.assertEqual(wizard.view()["fields"]["number"]["error"], T["blogwiz_number_invalid"])
                self.assertEqual((action(wizard, "register")["enabled"], action(wizard, "register")["why"]), (False, T["blogwiz_number_invalid"]))
        wizard, provider = self.found()
        fake.play(wizard, (bw.PRESS_EDIT_NUMBER, " 987654321 "), bw.PRESS_REGISTER)
        self.assertEqual(provider.refs[KO], "987654321")
        self.assertEqual(wizard.send(bw.PRESS_EDIT_NUMBER, 5), "ignored")

    def test_editing_is_closed_after_saving_and_for_the_other_kinds_the_number_cannot_be_edited(self):
        wizard, _provider = self.found()
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual(wizard.send(bw.PRESS_EDIT_NAME, "늦은 이름"), "ignored")
        self.assertEqual(wizard.send(bw.PRESS_EDIT_NUMBER, "1"), "ignored")
        wizard2, _provider2 = inline()
        fake.play(wizard2, (bw.PRESS_CHOOSE_KIND, "naver"), (bw.PRESS_SUBMIT_ADDRESS, "https://blog.naver.com/example_id"))
        self.assertEqual(wizard2.send(bw.PRESS_EDIT_NUMBER, "1"), "ignored")
        self.assertFalse(wizard2.view()["fields"]["number"]["visible"])
        self.assertEqual(wizard2.send(bw.PRESS_EDIT_NAME, "내 이름"), "ok")

    def test_a_blog_that_is_already_registered_blocks_the_register_button_with_the_dup_sentence(self):
        wizard, provider = self.found(refs={EN: ONE})
        view = wizard.view()
        self.assertEqual((view["notice"]["tone"], view["notice"]["text"]), ("error", T["blogwiz_fill_dup"]))
        register = action(wizard, "register")
        self.assertEqual((register["enabled"], register["why"]), (False, T["blogwiz_fill_dup"]))
        self.assertEqual(wizard.send(bw.PRESS_REGISTER), "ignored")
        self.assertNotIn("save_blog", provider.calls)
        fake.play(wizard, (bw.PRESS_EDIT_NUMBER, TWO))                                         # 다른 번호로 고치면 같은 블로그가 아니다
        self.assertTrue(action(wizard, "register")["enabled"])

    def test_the_dup_check_looks_only_at_blogs_of_the_same_kind(self):
        wizard, provider = inline(refs={KO: "example_id"})                                     # Blogger 슬롯에 저장된 값은 네이버 아이디와 겹쳐도 같은 블로그가 아니다
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "naver"), (bw.PRESS_SUBMIT_ADDRESS, "https://blog.naver.com/example_id"))
        self.assertEqual(action_ids(wizard), ["register", "back"])
        wizard2, provider2 = inline(refs={"naver_b": "EXAMPLE_ID"})
        fake.play(wizard2, (bw.PRESS_CHOOSE_KIND, "naver"), (bw.PRESS_SUBMIT_ADDRESS, "https://blog.naver.com/example_id"))
        self.assertEqual(action_ids(wizard2, enabled_only=False)[:1], ["register"])
        self.assertFalse(action(wizard2, "register")["enabled"])                              # 아이디는 대소문자를 가리지 않는다
        wizard3, _provider3 = inline(refs={"github_pages": "https://example-user.github.io/example-repo"})
        self.assertEqual(wizard3.send(bw.PRESS_CHOOSE_KIND, "github"), "ignored")
        chip = next(item for item in wizard3.view()["actions"] if item["value"] == "github")
        self.assertEqual((wizard3.step, chip["enabled"], chip["why"]), ("kind", False, T["blogwiz_kind_full"]))             # GitHub Pages 자리는 하나뿐이라 차 있으면 종류 칩부터 꺼진다(같은 주소 두 번은 그 앞에서 막힌다)

    def test_going_back_and_choosing_the_same_blog_again_restores_the_edited_name_and_another_blog_does_not(self):
        wizard, _provider = self.found(blogs=((ONE, "예시 블로그", "example-one.blogspot.com"), (TWO, "예시 블로그 둘", "example-one.blogspot.com")))
        fake.play(wizard, (bw.PRESS_PICK_BLOG, 0), (bw.PRESS_EDIT_NAME, "내가 고친 이름"))
        self.assertTrue(wizard.state.name_edited)
        fake.play(wizard, bw.PRESS_BACK)
        self.assertEqual((wizard.step, wizard.state.chosen, wizard.state.name), ("address", "", ""))
        self.assertEqual(wizard.view()["fields"]["address"]["text"], ADDRESS)                  # 친 주소는 남는다
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS), (bw.PRESS_PICK_BLOG, 0))
        self.assertEqual((wizard.view()["fields"]["name"]["text"], wizard.state.name_edited), ("내가 고친 이름", True))
        fake.play(wizard, (bw.PRESS_PICK_BLOG, 1))
        self.assertEqual((wizard.view()["fields"]["name"]["text"], wizard.state.name_edited), ("예시 블로그 둘", False))
        fake.play(wizard, (bw.PRESS_PICK_BLOG, 0))
        self.assertEqual(wizard.view()["fields"]["name"]["text"], "내가 고친 이름")             # 되돌아와도 기억은 사라지지 않았다

    def test_typing_the_original_name_back_forgets_the_edit_and_the_same_text_changes_nothing(self):
        wizard, _provider = self.found()
        fake.play(wizard, (bw.PRESS_EDIT_NAME, "다른 이름"))
        self.assertTrue(wizard.state.name_edited)
        fake.play(wizard, (bw.PRESS_EDIT_NAME, "예시 블로그"))
        self.assertEqual((wizard.state.name_edited, wizard.state.remembered), (False, ()))
        before = wizard.state
        wizard.send(bw.PRESS_EDIT_NAME, "예시 블로그")
        self.assertIs(wizard.state, before) if wizard.state is before else self.assertEqual(wizard.state, before)

    def test_changing_the_kind_forgets_everything_typed_and_choosing_the_same_kind_again_keeps_it(self):
        wizard, _provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS), (bw.PRESS_EDIT_NAME, "내 이름"), bw.PRESS_BACK, bw.PRESS_BACK)
        self.assertEqual((wizard.step, wizard.state.address_text, wizard.state.prev_kind), ("kind", ADDRESS, "blogger"))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual((wizard.step, wizard.state.address_text), ("address", ADDRESS))       # 같은 종류 — 친 글이 남았다
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual(wizard.view()["fields"]["name"]["text"], "내 이름")
        fake.play(wizard, bw.PRESS_BACK, bw.PRESS_BACK, (bw.PRESS_CHOOSE_KIND, "github"))
        self.assertEqual((wizard.state.address_text, wizard.state.remembered, wizard.kind), ("", (), "github"))

    def test_restart_starts_over_and_forgets_everything_but_the_world(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS), (bw.PRESS_EDIT_NAME, "내 이름"))
        generation = wizard.state.generation
        fake.play(wizard, bw.PRESS_RESTART)
        state = wizard.state
        self.assertEqual((state.step, state.kind, state.address_text, state.name, state.remembered, state.generation), ("kind", "", "", "", (), generation + 1))
        self.assertIsNotNone(state.world)

    def test_the_summary_line_of_a_done_step_shows_the_masked_short_text(self):
        wizard, _provider = self.found(blogs=((ONE, f"블로그 {SECRET}", "example-one.blogspot.com"),))
        self.assertEqual(wizard.view()["steps"][4]["state"], "current")
        self.assertNotIn(SECRET, wizard.state.name)                                              # 구글이 준 이름은 상태에 들어오기 전에 가렸다
        fake.play(wizard, bw.PRESS_REGISTER)
        done = wizard.view()["steps"][4]
        self.assertEqual(done["state"], "done")
        self.assertEqual(done["summary"], T["blogwiz_sum_fill"].format(name="블로그 [가림: Google API 키]"))
        wizard2, provider2 = self.found()
        fake.play(wizard2, (bw.PRESS_EDIT_NAME, "가" * 28), bw.PRESS_REGISTER)                   # 저장 한도(30자) 안이지만 요약은 24자에서 줄인다
        self.assertEqual(provider2.names[KO], "가" * 28)
        self.assertEqual(wizard2.view()["steps"][4]["summary"], T["blogwiz_sum_fill"].format(name="가" * 23 + "…"))


# ================================================================================================================================
class SaveStepTest(unittest.TestCase):
    def test_register_saves_then_reads_the_blog_the_user_can_confirm_and_reads_the_state_again(self):
        wizard, provider = inline()
        provider.calls.clear()
        to_fill(wizard)
        provider.calls.clear()
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual(provider.calls, ["save_blog", "check_blog"])
        view = wizard.view()
        self.assertEqual((wizard.step, wizard.state.saved, wizard.state.checked), ("save", True, False))
        self.assertEqual(view["headline"], T["blogwiz_why_check"])
        self.assertEqual(view["confirm"], {"title": T["blogwiz_check_title"], "name": "예시 블로그", "url": "https://example-one.blogspot.com/", "text": T["blogwiz_check_desc"]})
        self.assertEqual(action_ids(wizard), ["confirm_blog", "later_check"])
        self.assertEqual((provider.refs, provider.names), ({KO: ONE}, {KO: "예시 블로그"}))
        self.assertEqual(step_states(wizard)["fill"], "done")
        self.assertFalse(any(step["can_redo"] for step in view["steps"]))                       # 저장한 뒤에는 앞 단계로 돌아가지 않는다

    def test_confirming_finishes_with_a_second_read_that_is_not_cancellable_and_then_the_done_step(self):
        wizard, provider, runner = rig()
        to_confirm(wizard)
        provider.calls.clear()
        wizard.send(bw.PRESS_CONFIRM_BLOG)
        self.assertEqual((wizard.state.working, wizard.state.confirming, action_ids(wizard), wizard.leave_check()), ("check_blog", True, [], "saving"))
        for press in (bw.PRESS_CANCEL, bw.PRESS_RESTART, bw.PRESS_LEAVE, bw.PRESS_BACK, bw.PRESS_REREAD):
            self.assertEqual(wizard.send(press), "busy", press)
        runner.finish_all()
        self.assertEqual(provider.calls, ["check_blog", "reread_state"])
        request = [request for port, request in provider.requests if port == "check_blog"][-1]
        self.assertTrue(request.confirmed)
        view = wizard.view()
        self.assertEqual((wizard.step, wizard.state.checked, view["done"]["checked"], view["done"]["text"]), ("done", True, True, T["blogwiz_done_text"]))
        self.assertEqual(view["steps"][5]["summary"], T["blogwiz_sum_save_checked"])
        self.assertEqual(wizard.leave_check(), "")

    def test_a_later_check_ends_with_the_unchecked_text_and_the_summary_without_the_connection(self):
        wizard, provider = inline()
        to_confirm(wizard)
        provider.calls.clear()
        fake.play(wizard, bw.PRESS_LATER_CHECK)
        view = wizard.view()
        self.assertEqual((wizard.step, provider.calls), ("done", ["reread_state"]))
        self.assertEqual((view["done"]["checked"], view["done"]["text"], view["steps"][5]["summary"]), (False, T["blogwiz_done_text_unchecked"], T["blogwiz_sum_save"]))

    def test_each_save_failure_has_its_sentence_and_only_the_kinds_that_can_succeed_later_offer_try_again(self):
        for kind in (name for name in bw.SAVE_FAILURES if name != "taken"):
            with self.subTest(kind=kind):
                wizard, provider = inline()
                provider.script("save_blog", fake.FakeFailure(kind=kind))
                to_fill(wizard)
                fake.play(wizard, bw.PRESS_REGISTER)
                self.assertEqual((wizard.step, wizard.state.failure, wizard.state.saved), ("save", "save:" + kind, False))
                self.assertEqual(notice_text(wizard), T["blogwiz_save_" + kind])
                again = ["retry"] if kind not in ("invalid", "corrupt") else []
                self.assertEqual(action_ids(wizard), again + ["back"])
                self.assertEqual(provider.refs, {})

    def test_failures_given_by_code_are_sorted_into_the_same_kinds(self):
        table = (("STORE_CONFLICT", "conflict"), ("STORE_LOCKED", "busy"), ("DISK_FULL", "disk"), ("FILE_WRITE_FAILED", "io"), ("FILE_IN_USE", "io"), ("FILE_PATH_TOO_LONG", "io"), ("DATA_DIR_UNSAFE", "io"),
                 ("STORE_CORRUPT", "corrupt"), ("SETTINGS_INVALID", "corrupt"), ("CONTENT_INVALID", "invalid"), ("WHATEVER", "other"), ("", "other"))
        for code, kind in table:
            with self.subTest(code=code):
                wizard, provider = inline()
                provider.script("save_blog", fake.FakeFailure(code=code))
                to_fill(wizard)
                fake.play(wizard, bw.PRESS_REGISTER)
                self.assertEqual(wizard.state.failure, "save:" + kind)

    def test_a_conflict_reads_the_state_again_and_then_try_again_works_with_the_new_version(self):
        wizard, provider = inline()
        provider.script("save_blog", fake.FakeFailure(kind="conflict"))
        to_fill(wizard)
        provider.calls.clear()
        provider.version = 7                                                                      # 다른 곳이 먼저 저장했다 — 판이 달라졌다
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual(provider.calls, ["save_blog", "reread_state"])
        self.assertEqual((wizard.state.failure, wizard.state.world.version), ("save:conflict", "7"))
        fake.play(wizard, bw.PRESS_RETRY)
        retry = [request for port, request in provider.requests if port == "save_blog"][-1]
        self.assertEqual(retry.version, "7")
        self.assertEqual((wizard.state.saved, provider.refs), (True, {KO: ONE}))

    def test_a_conflict_where_another_blog_took_the_slot_never_overwrites_it_and_the_slot_is_chosen_again(self):
        wizard, provider = inline(keys={KO, EN}, logins={KO, EN})
        to_fill(wizard)
        provider.refs[KO] = "5555555555"                                                          # 다른 창이 같은 자리에 다른 블로그를 저장했다
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual((wizard.state.failure, wizard.state.slot, notice_text(wizard)), ("save:taken", "", T["blogwiz_save_taken"]))
        self.assertEqual((action_ids(wizard), provider.refs), (["back"], {KO: "5555555555"}))
        fake.play(wizard, bw.PRESS_BACK)
        self.assertEqual((wizard.step, wizard.state.slot, wizard.state.chosen, wizard.state.failure), ("fill", EN, ONE, ""))   # 채움의 값은 남고 자리만 새로 정했다
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual((wizard.state.saved, provider.refs), (True, {KO: "5555555555", EN: ONE}))

    def test_when_the_next_slot_has_no_key_the_user_goes_back_to_the_key_step_with_the_reason(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        to_fill(wizard)
        provider.refs[KO] = "5555555555"
        fake.play(wizard, bw.PRESS_REGISTER, bw.PRESS_BACK)
        self.assertEqual((wizard.step, wizard.state.slot, notice_text(wizard)), ("key", EN, T["blogwiz_back_key_missing"]))

    def test_a_conflict_whose_refresh_fails_keeps_the_failure_and_try_again(self):
        wizard, provider = inline()
        provider.script("save_blog", fake.FakeFailure(kind="conflict"))
        to_fill(wizard)
        provider.script("reread_state", fake.FakeFailure("읽지 못했어요.", "X"))
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual((wizard.state.failure, wizard.state.working, action_ids(wizard)), ("save:conflict", "", ["retry", "back"]))

    def test_when_the_reread_after_a_taken_slot_fails_the_slot_bound_buttons_are_off_and_try_again_recovers(self):
        wizard, provider = inline(keys={KO, EN}, logins={KO, EN})
        to_fill(wizard)
        provider.refs[KO] = "5555555555"
        fake.play(wizard, bw.PRESS_REGISTER)                                                     # 다른 창이 그 사이 같은 자리를 채웠다 → 자리를 비우고 알린다
        self.assertEqual((wizard.state.failure, wizard.state.slot), ("save:taken", ""))
        provider.script("reread_state", fake.FakeFailure("읽지 못했어요.", "X"))
        fake.play(wizard, bw.PRESS_BACK)
        state = wizard.state
        self.assertEqual((state.step, state.slot, state.failure, state.chosen), ("fill", "", "reread", ONE))
        register = action(wizard, "register")
        self.assertEqual((register["enabled"], register["why"]), (False, T["blogwiz_reread_failed"]))       # 자리를 못 정했으니 저장 단추는 꺼진다
        before = list(provider.calls)
        self.assertEqual(wizard.send(bw.PRESS_REGISTER), "ignored")
        self.assertEqual(provider.calls, before)                                                 # 자리 없는 저장 요청은 만들어지지 않는다
        self.assertIn("retry", action_ids(wizard))
        fake.play(wizard, bw.PRESS_RETRY)
        self.assertEqual((wizard.state.slot, wizard.state.failure), (EN, ""))
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual(provider.refs, {KO: "5555555555", EN: ONE})

    def test_every_slot_bound_press_is_refused_and_its_button_is_off_while_the_slot_is_unknown(self):
        for target, press, value, button in (("key", bw.PRESS_CHOOSE_KEY_CARD, EN, "choose_key_card"), ("login", bw.PRESS_LOGIN, None, "login"), ("address", bw.PRESS_SUBMIT_ADDRESS, ADDRESS, "submit_address")):
            with self.subTest(target=target):
                wizard, provider = inline(keys={KO, EN}, logins={KO, EN})
                to_fill(wizard)
                provider.refs[KO] = "5555555555"
                fake.play(wizard, bw.PRESS_REGISTER)                                             # 그 사이 같은 자리가 찼다 → 자리를 비운다
                provider.script("reread_state", fake.FakeFailure("읽지 못했어요.", "X"))
                fake.play(wizard, (bw.PRESS_REDO, target))                                       # 앞 단계로 돌아가려는 읽기가 실패했다
                state = wizard.state
                self.assertEqual((state.step, state.slot, state.failure), (target, "", "reread"))
                item = action(wizard, button)
                self.assertEqual((item["enabled"], item["why"]), (False, T["blogwiz_reread_failed"]))
                before = list(provider.calls)
                self.assertEqual(wizard.send(press, value), "ignored")
                self.assertEqual(provider.calls, before)
                self.assertTrue({"retry", "back"} <= set(action_ids(wizard)))
                fake.play(wizard, bw.PRESS_RETRY)
                self.assertEqual((wizard.state.failure, wizard.state.slot, wizard.step), ("", EN, target))
                self.assertTrue(action(wizard, button)["enabled"])

    def test_after_saving_the_key_step_has_no_back_button_and_the_flow_comes_back_to_the_check_with_the_saved_number(self):
        wizard, provider = inline()
        provider.script("check_blog", fake.FakeFailure(code="BLOGGER_AUTH_EXPIRED"))
        to_confirm(wizard)
        fake.play(wizard, (bw.PRESS_REDO, "login"))
        provider.keys.clear()                                                                    # 그 사이 키도 지워졌다
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual((wizard.step, wizard.state.saved, notice_text(wizard)), ("key", True, T["blogwiz_back_key_missing"]))
        self.assertEqual((action_ids(wizard), wizard.send(bw.PRESS_BACK)), (["make_key_card", "restart"], "ignored"))     # 저장한 뒤에는 '뒤로' 가 없다
        self.assertEqual((wizard.state.ref, wizard.state.chosen, wizard.state.slot), (ONE, ONE, KO))                          # 저장한 블로그의 번호·자리는 그대로다
        make_card(wizard)
        self.assertEqual(wizard.step, "login")
        fake.play(wizard, bw.PRESS_LOGIN)
        self.assertEqual((wizard.step, action_ids(wizard)), ("save", ["retry", "later_check"]))
        fake.play(wizard, bw.PRESS_RETRY)
        self.assertEqual((wizard.state.failure, wizard.view()["confirm"]["name"]), ("", "예시 블로그"))                          # 저장한 번호로 연결 확인이 이어진다
        fake.play(wizard, bw.PRESS_CONFIRM_BLOG)
        self.assertEqual((wizard.step, wizard.state.checked), ("done", True))

    def test_back_from_a_failed_save_returns_to_the_fill_step_with_everything_still_there(self):
        wizard, provider = inline()
        provider.script("save_blog", fake.FakeFailure(kind="disk"))
        to_fill(wizard)
        fake.play(wizard, (bw.PRESS_EDIT_NAME, "내 이름"), bw.PRESS_REGISTER, bw.PRESS_BACK)
        self.assertEqual((wizard.step, wizard.state.chosen, wizard.state.name, wizard.state.failure), ("fill", ONE, "내 이름", ""))
        self.assertEqual(wizard.view()["choices"], [])
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual((wizard.state.saved, provider.names[KO]), (True, "내 이름"))

    def test_a_bad_save_result_is_a_failure_not_a_crash(self):
        for outcome in (None, "saved", bw.SaveResult("weird"), BlogInfo(KO)):
            with self.subTest(outcome=repr(outcome)[:30]):
                wizard, provider = inline()
                provider.script("save_blog", outcome)
                to_fill(wizard)
                fake.play(wizard, bw.PRESS_REGISTER)
                self.assertEqual((wizard.state.failure, wizard.state.saved, wizard.internal_errors), ("save:other", False, 0))

    def test_an_unchanged_save_result_counts_as_saved(self):
        wizard, provider = inline()
        provider.script("save_blog", bw.SaveResult("unchanged", ""))
        to_fill(wizard)
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual((wizard.state.saved, wizard.state.world.version), (True, "1"))        # 판 번호를 안 주면 읽은 판을 그대로 둔다


class CheckStepTest(unittest.TestCase):
    CODES = (("BLOGGER_AUTH_EXPIRED", "auth"), ("BLOGGER_NOT_CONNECTED", "auth"), ("BLOGGER_PERMISSION_DENIED", "denied"), ("BLOGGER_NOT_FOUND", "not_found"), ("NETWORK_OFFLINE", "offline"),
             ("NETWORK_TIMEOUT", "offline"), ("NET_TLS_FAILED", "offline"), ("BLOGGER_SERVER_ERROR", "server"), ("NET_RESPONSE_INVALID", "server"), ("ELSE", "other"), ("", "other"))

    def test_each_check_failure_has_its_sentence_and_try_again_and_later_stay_available(self):
        for code, kind in self.CODES:
            with self.subTest(code=code):
                wizard, provider = inline()
                provider.script("check_blog", fake.FakeFailure(code=code))
                to_confirm(wizard)
                self.assertEqual((wizard.step, wizard.state.failure, wizard.state.saved), ("save", "check:" + kind, True))
                self.assertEqual(notice_text(wizard), T["blogwiz_check_" + kind])
                self.assertIsNone(wizard.view()["confirm"])
                ids = action_ids(wizard)
                self.assertEqual(ids, ["redo", "retry", "later_check"] if kind == "auth" else ["retry", "later_check"])
                self.assertEqual(wizard.send(bw.PRESS_CONFIRM_BLOG), "ignored")
                self.assertEqual(wizard.send(bw.PRESS_BACK), "ignored")

    def test_try_again_after_a_failed_first_read_shows_the_confirm_card(self):
        wizard, provider = inline()
        provider.script("check_blog", fake.FakeFailure(code="NETWORK_OFFLINE"))
        to_confirm(wizard)
        fake.play(wizard, bw.PRESS_RETRY)
        self.assertEqual((wizard.state.failure, wizard.view()["confirm"]["name"]), ("", "예시 블로그"))
        self.assertEqual([port for port in provider.calls if port == "check_blog"], ["check_blog", "check_blog"])

    def test_a_failed_second_read_retries_the_second_read_not_the_first(self):
        wizard, provider = inline()
        to_confirm(wizard)
        provider.script("check_blog", fake.FakeFailure(code="NETWORK_TIMEOUT"))
        fake.play(wizard, bw.PRESS_CONFIRM_BLOG)
        self.assertEqual((wizard.state.failure, wizard.state.retry_confirm, wizard.step), ("check:offline", True, "save"))
        fake.play(wizard, bw.PRESS_RETRY)
        requests = [request for port, request in provider.requests if port == "check_blog"]
        self.assertEqual([item.confirmed for item in requests], [False, True, True])
        self.assertEqual((wizard.step, wizard.state.checked), ("done", True))

    def test_a_blog_the_provider_reports_with_another_number_is_not_offered_for_confirmation(self):
        wizard, provider = inline()
        provider.script("check_blog", BlogInfo(KO, "5555555555", "다른 블로그", "https://other.example.org/"))
        to_confirm(wizard)
        self.assertEqual((wizard.state.failure, wizard.view()["confirm"]), ("check:not_found", None))
        wizard2, provider2 = inline()
        provider2.script("check_blog", BlogInfo(KO, "", "번호를 안 준 블로그", ""))
        to_confirm(wizard2)
        self.assertEqual((wizard2.state.failure, wizard2.view()["confirm"]["name"]), ("", "번호를 안 준 블로그"))

    def test_a_lost_login_after_saving_goes_to_the_login_step_and_comes_back_to_checking(self):
        wizard, provider = inline()
        provider.script("check_blog", fake.FakeFailure(code="BLOGGER_AUTH_EXPIRED"))
        to_confirm(wizard)
        fake.play(wizard, (bw.PRESS_REDO, "login"))
        self.assertEqual((wizard.step, wizard.state.saved, wizard.state.forced, wizard.state.return_to), ("login", True, "login", "save"))
        self.assertEqual(action_ids(wizard), ["login", "restart"])                                # 저장한 뒤에는 '뒤로' 가 없다
        self.assertEqual(wizard.send(bw.PRESS_BACK), "ignored")
        fake.play(wizard, bw.PRESS_LOGIN)
        self.assertEqual((wizard.step, wizard.state.forced, wizard.state.return_to, notice_text(wizard)), ("save", "", "", T["blogwiz_login_ok"]))
        self.assertEqual(action_ids(wizard), ["retry", "later_check"])
        self.assertEqual(action(wizard, "retry")["text"], T["blogwiz_act_check"])
        fake.play(wizard, bw.PRESS_RETRY)
        self.assertEqual(wizard.view()["confirm"]["name"], "예시 블로그")
        fake.play(wizard, bw.PRESS_CONFIRM_BLOG)
        self.assertEqual((wizard.step, wizard.state.checked), ("done", True))

    def test_keep_is_not_offered_on_the_login_the_check_just_said_is_gone_even_if_a_token_still_exists(self):
        wizard, provider = inline()
        provider.script("check_blog", fake.FakeFailure(code="BLOGGER_AUTH_EXPIRED"))
        to_confirm(wizard)
        fake.play(wizard, (bw.PRESS_REDO, "login"))
        self.assertIn(KO, wizard.state.world.logins)                                             # 보관소에는 로그인 기록이 남아 있다(만료된 토큰)
        self.assertEqual((wizard.step, wizard.send(bw.PRESS_KEEP), "keep" in action_ids(wizard)), ("login", "ignored", False))

    def test_redo_after_saving_is_only_the_login_and_only_when_the_check_said_the_login_is_gone(self):
        wizard, provider = inline()
        provider.script("check_blog", fake.FakeFailure(code="NETWORK_OFFLINE"))
        to_confirm(wizard)
        for step in bw.STEPS["blogger"]:
            self.assertEqual(wizard.send(bw.PRESS_REDO, step), "ignored", step)

    def test_a_bad_check_result_is_a_failure_not_a_crash(self):
        for outcome in (None, "info", bw.SaveResult("saved")):
            with self.subTest(outcome=repr(outcome)[:30]):
                wizard, provider = inline()
                provider.script("check_blog", outcome)
                to_confirm(wizard)
                self.assertEqual((wizard.state.failure, wizard.internal_errors), ("check:other", 0))


class OtherKindsTest(unittest.TestCase):
    def test_github_pages_flows_from_the_address_to_done_without_any_connection_port(self):
        wizard, provider = inline()
        provider.calls.clear()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "github"), (bw.PRESS_SUBMIT_ADDRESS, "https://example-user.github.io/example-repo/"))
        self.assertEqual((wizard.step, wizard.state.chosen, wizard.state.ref, wizard.view()["fields"]["name"]["text"]), ("fill", "example-user/example-repo", "https://example-user.github.io/example-repo/", "example-repo"))
        self.assertEqual(wizard.view()["notice"]["text"], T["blogwiz_fill_github"])
        self.assertFalse(wizard.view()["fields"]["number"]["visible"])
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual((wizard.step, wizard.state.saved, wizard.view()["done"]["checked"], notice_text(wizard)), ("done", True, False, T["blogwiz_save_ok"]))
        self.assertEqual(wizard.view()["done"]["text"], T["blogwiz_done_text"])               # Pages 는 연결 확인이 없으니 '확인 아직' 문장이 아니다
        self.assertEqual(provider.refs, {"github_pages": "https://example-user.github.io/example-repo/"})
        self.assertFalse({"login", "list_blogs", "check_blog"} & set(provider.calls))

    def test_every_github_address_shape_reads_the_same_public_address(self):
        for text in ("https://example-user.github.io/example-repo/", "https://example-user.github.io/example-repo", "http://Example-User.github.io/example-repo/index.html", "https://github.com/example-user/example-repo",
                     "https://github.com/example-user/example-repo.git", "example-user.github.io/example-repo"):
            with self.subTest(text=text):
                wizard, _provider = inline()
                fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "github"), (bw.PRESS_SUBMIT_ADDRESS, text))
                self.assertEqual((wizard.step, wizard.state.ref), ("fill", "https://example-user.github.io/example-repo/"))

    def test_a_user_site_names_the_blog_after_the_owner(self):
        wizard, _provider = inline()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "github"), (bw.PRESS_SUBMIT_ADDRESS, "https://example-user.github.io/"))
        self.assertEqual((wizard.state.ref, wizard.view()["fields"]["name"]["text"]), ("https://example-user.github.io/", "example-user"))

    def test_github_wants_a_github_address_and_says_so_for_other_kinds(self):
        wizard, _provider = inline()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "github"))
        for text, code in ((ADDRESS, "wrong_kind"), ("https://blog.naver.com/example_id", "wrong_kind"), ("https://www.blogger.com/blog/posts/" + ONE, "wrong_kind"), ("https://blog.example.org/", "pages_shape"), ("", "empty")):
            fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, text))
            self.assertEqual((wizard.step, wizard.state.failure), ("address", "address:" + code), text)

    def test_naver_reads_the_id_from_every_known_address_shape(self):
        for text in ("https://blog.naver.com/example_id", "https://blog.naver.com/example_id/223000000000", "https://m.blog.naver.com/example_id", "https://blog.naver.com/PostList.naver?blogId=example_id",
                     "blog.naver.com/example_id"):
            with self.subTest(text=text):
                wizard, provider = inline()
                fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "naver"), (bw.PRESS_SUBMIT_ADDRESS, text))
                self.assertEqual((wizard.step, wizard.state.ref, wizard.view()["fields"]["name"]["text"]), ("fill", "example_id", "example_id"))
                fake.play(wizard, bw.PRESS_REGISTER)
                self.assertEqual((wizard.step, provider.refs), ("done", {"naver_a": "example_id"}))

    def test_naver_uses_the_second_slot_when_the_first_is_taken_and_stops_when_both_are(self):
        wizard, provider = inline(refs={"naver_a": "first_id"})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "naver"), (bw.PRESS_SUBMIT_ADDRESS, "https://blog.naver.com/second_id"), bw.PRESS_REGISTER)
        self.assertEqual(provider.refs, {"naver_a": "first_id", "naver_b": "second_id"})
        wizard.send(bw.PRESS_ADD_ANOTHER)
        fake.play(wizard)
        chip = next(item for item in wizard.view()["actions"] if item["value"] == "naver")
        self.assertEqual((chip["enabled"], chip["why"]), (False, T["blogwiz_kind_full"]))

    def test_blogger_two_slots_fill_in_order_and_the_second_blog_needs_its_own_key_and_login(self):
        wizard, provider = inline()
        to_fill(wizard)
        fake.play(wizard, bw.PRESS_REGISTER, bw.PRESS_CONFIRM_BLOG, bw.PRESS_ADD_ANOTHER)
        self.assertEqual(provider.refs, {KO: ONE})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual((wizard.step, wizard.state.slot), ("key", EN))                       # 둘째 슬롯은 키가 없다
        make_card(wizard)
        fake.play(wizard, bw.PRESS_LOGIN, (bw.PRESS_SUBMIT_ADDRESS, "https://example-two.example.org/"))
        self.assertEqual((wizard.step, wizard.state.chosen), ("fill", TWO))
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertEqual(provider.refs, {KO: ONE, EN: TWO})

    def test_the_done_step_goes_to_write_or_starts_another_registration(self):
        wizard, _provider = inline()
        to_confirm(wizard)
        fake.play(wizard, bw.PRESS_CONFIRM_BLOG)
        self.assertEqual(action_ids(wizard), ["go_write", "add_another"])
        generation = wizard.state.generation
        self.assertEqual(wizard.send(bw.PRESS_GO_WRITE), "ok")
        self.assertEqual(wizard.view()["exit"], "write")
        fake.play(wizard, bw.PRESS_ADD_ANOTHER)
        self.assertEqual((wizard.step, wizard.kind, wizard.view()["exit"], wizard.state.generation), ("kind", "", "", generation + 1))
        self.assertEqual(wizard.send(bw.PRESS_GO_WRITE), "ignored")                           # 끝 단계가 아니면 받지 않는다


# ================================================================================================================================
class WorldChangeTest(unittest.TestCase):
    def test_a_key_removed_in_the_middle_sends_the_user_back_to_the_key_step_with_the_note(self):
        wizard, provider = inline()
        to_fill(wizard)
        provider.keys.clear()
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual((wizard.step, notice_text(wizard)), ("key", T["blogwiz_back_key_missing"]))
        self.assertEqual((wizard.state.chosen, wizard.state.blogs, wizard.state.address_text), ("", (), ADDRESS))
        self.assertEqual(step_states(wizard)["login"], "todo")
        make_card(wizard)
        fake.play(wizard, bw.PRESS_LOGIN, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual((wizard.step, wizard.state.branch), ("fill", "found"))

    def test_a_login_lost_in_the_middle_sends_the_user_back_to_the_login_step_only(self):
        wizard, provider = inline()
        to_fill(wizard)
        provider.logins.clear()
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual((wizard.step, notice_text(wizard)), ("login", T["blogwiz_back_login_missing"]))
        self.assertEqual(step_states(wizard)["key"], "done")

    def test_a_blogger_switch_that_closes_in_the_middle_returns_to_the_kind_step_and_says_why(self):
        for field_, value, key in (("connect_open", False, "blogwiz_kind_off"), ("store_ok", False, "blogwiz_store_down")):
            with self.subTest(field=field_):
                wizard, provider = inline()
                to_fill(wizard)
                setattr(provider, field_, value)
                fake.play(wizard, bw.PRESS_REREAD)
                self.assertEqual((wizard.step, wizard.kind, notice_text(wizard)), ("kind", "", T[key]))

    def test_the_slot_filled_by_another_window_before_saving_moves_the_user_to_the_next_slot_from_the_address_step(self):
        wizard, provider = inline(keys={KO, EN}, logins={KO, EN})
        to_fill(wizard)
        provider.refs[KO] = "5555555555"
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual((wizard.step, wizard.state.slot, wizard.state.chosen, wizard.state.address_text), ("address", EN, "", ADDRESS))
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual(wizard.state.branch, "found")

    def test_when_the_last_free_slot_is_taken_meanwhile_the_user_returns_to_the_kind_step(self):
        wizard, provider = inline(keys={KO}, logins={KO}, refs={EN: "7777777777"})
        to_fill(wizard)
        provider.refs[KO] = "5555555555"
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual((wizard.step, wizard.kind, notice_text(wizard)), ("kind", "", T["blogwiz_kind_full"]))

    def test_reopening_the_screen_reads_the_state_again_at_any_step_without_losing_the_place(self):
        wizard, provider = inline()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        checkpoints = [("key", lambda: None), ("login", lambda: make_card(wizard)), ("address", lambda: fake.play(wizard, bw.PRESS_LOGIN)),
                       ("fill", lambda: fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))), ("save", lambda: fake.play(wizard, bw.PRESS_REGISTER)), ("done", lambda: fake.play(wizard, bw.PRESS_CONFIRM_BLOG))]
        for step, advance in checkpoints:
            advance()
            before = wizard.state
            calls = len(provider.calls)
            fake.play(wizard, bw.PRESS_REREAD)
            self.assertEqual(provider.calls[calls:], ["reread_state"], step)
            self.assertEqual((wizard.step, wizard.state.chosen, wizard.state.saved, wizard.state.address_text), (before.step, before.chosen, before.saved, before.address_text), step)
            self.assertEqual(wizard.view()["current"], step)

    def test_a_failed_reread_keeps_the_place_and_offers_try_again(self):
        wizard, provider = inline(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        provider.script("reread_state", fake.FakeFailure("지금 상태를 읽지 못했어요.", "STORE_CORRUPT"))
        fake.play(wizard, bw.PRESS_REREAD)
        self.assertEqual((wizard.step, wizard.state.failure, notice_text(wizard)), ("address", "reread", "지금 상태를 읽지 못했어요."))
        self.assertEqual(action_ids(wizard), ["submit_address", "back", "retry"])
        fake.play(wizard, bw.PRESS_RETRY)
        self.assertEqual((wizard.step, wizard.state.failure), ("address", ""))

    def test_a_bad_world_value_is_a_failure_not_a_crash(self):
        for outcome in (None, {}, "world", bw.LoginResult("ok")):
            with self.subTest(outcome=repr(outcome)):
                wizard, provider = inline()
                provider.script("reread_state", outcome)
                fake.play(wizard, bw.PRESS_REREAD)
                self.assertEqual((wizard.state.failure, wizard.internal_errors, action_ids(wizard)[-1]), ("reread", 0, "retry"))


# ================================================================================================================================
class CancelAndBusyTest(unittest.TestCase):
    def test_a_second_press_while_a_job_runs_is_refused_and_the_port_is_called_once(self):
        wizard, provider, runner = rig(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual(wizard.send(bw.PRESS_SUBMIT_ADDRESS, ADDRESS), "ok")
        self.assertEqual(wizard.send(bw.PRESS_SUBMIT_ADDRESS, ADDRESS), "busy")
        self.assertEqual(wizard.send(bw.PRESS_BACK), "busy")
        self.assertEqual(wizard.send(bw.PRESS_REREAD), "busy")
        self.assertEqual(len(runner.pending()), 1)
        runner.finish_all()
        self.assertEqual(provider.calls.count("list_blogs"), 1)

    def test_cancel_marks_cancelling_stops_the_actions_and_the_cancelled_result_returns_to_the_step(self):
        wizard, provider, runner = rig()
        to_login(wizard)
        wizard.send(bw.PRESS_LOGIN)
        view = wizard.view()
        self.assertEqual((view["working"], view["working_text"], action_ids(wizard)), ("login", T["blogwiz_working_login"], ["cancel"]))
        self.assertEqual(wizard.send(bw.PRESS_CANCEL), "ok")
        self.assertEqual((wizard.view()["working_text"], action_ids(wizard)), (T["blogwiz_working_cancel"], []))
        self.assertEqual(wizard.send(bw.PRESS_CANCEL), "busy")                                  # 두 번 눌러도 취소는 한 번
        self.assertEqual(runner.cancelled.count(f"blogwiz-{wizard._id}-0"), 1)
        runner.finish_all()
        self.assertEqual((wizard.step, wizard.state.working, notice_text(wizard), action_ids(wizard)), ("login", "", T["blogwiz_cancelled"], ["login", "back"]))
        self.assertNotIn(KO, provider.logins)

    def test_a_result_that_arrives_after_cancel_is_dropped_even_if_the_port_finished_its_work(self):
        wizard, provider, runner = rig()
        to_login(wizard)
        wizard.send(bw.PRESS_LOGIN)
        job = runner.pending()[0]
        outcome = ("done", bw.LoginResult("ok"))
        wizard.send(bw.PRESS_CANCEL)
        job["done"] = True
        provider.logins.add(KO)
        job["callbacks"]["on_done"](outcome[1], job["callbacks"]["payload"])
        self.assertEqual((wizard.step, wizard.state.failure, notice_text(wizard)), ("login", "", T["blogwiz_cancelled"]))

    def test_every_cancellable_job_can_be_cancelled_and_each_lands_on_a_step_with_a_way_forward(self):
        def setup_reread(wizard):
            wizard.send(bw.PRESS_REREAD)

        def setup_login(wizard):
            to_login(wizard)
            wizard.send(bw.PRESS_LOGIN)

        def setup_list(wizard):
            to_address(wizard)
            wizard.send(bw.PRESS_SUBMIT_ADDRESS, ADDRESS)

        def setup_check(wizard):
            to_fill(wizard)
            wizard.send(bw.PRESS_REGISTER)
            wizard.runner.finish()                                                              # 저장은 끝내고
            self.assertEqual(wizard.state.working, "check_blog")

        for name, setup in (("reread", setup_reread), ("login", setup_login), ("list", setup_list), ("check", setup_check)):
            with self.subTest(job=name):
                wizard, _provider, runner = rig()
                setup(wizard)
                self.assertEqual(wizard.send(bw.PRESS_CANCEL), "ok")
                runner.finish_all()
                self.assertEqual((wizard.state.working, notice_text(wizard)), ("", T["blogwiz_cancelled"]))
                self.assertTrue(action_ids(wizard), name)
        wizard, _provider, runner = rig()
        setup_check(wizard)
        wizard.send(bw.PRESS_CANCEL)
        runner.finish_all()
        self.assertEqual((wizard.state.saved, action_ids(wizard)), (True, ["retry", "later_check"]))
        self.assertEqual(action(wizard, "retry")["text"], T["blogwiz_act_check"])
        fake.play(wizard, bw.PRESS_RETRY)
        self.assertEqual(wizard.view()["confirm"]["name"], "예시 블로그")

    def test_cancelling_the_kind_choice_read_returns_to_the_chips_and_cancelling_the_list_read_keeps_the_typed_address(self):
        wizard, _provider, runner = rig()
        wizard.send(bw.PRESS_CHOOSE_KIND, "naver")
        wizard.send(bw.PRESS_CANCEL)
        runner.finish_all()
        self.assertEqual((wizard.step, wizard.kind), ("kind", ""))
        wizard2, _provider2, runner2 = rig(keys={KO}, logins={KO})
        fake.play(wizard2, (bw.PRESS_CHOOSE_KIND, "blogger"))
        wizard2.send(bw.PRESS_SUBMIT_ADDRESS, ADDRESS)
        wizard2.send(bw.PRESS_CANCEL)
        runner2.finish_all()
        self.assertEqual((wizard2.step, wizard2.state.address, wizard2.view()["fields"]["address"]["text"]), ("address", None, ADDRESS))

    def test_cancelling_a_conflict_refresh_keeps_the_save_failure_and_try_again(self):
        wizard, provider, runner = rig()
        provider.script("save_blog", fake.FakeFailure(kind="conflict"))
        to_fill(wizard)
        wizard.send(bw.PRESS_REGISTER)
        runner.finish()                                                                         # 저장이 어긋났다 → 새로 읽기가 돈다
        self.assertEqual((wizard.state.working, wizard.state.refresh), ("reread_state", True))
        wizard.send(bw.PRESS_CANCEL)
        runner.finish_all()
        self.assertEqual((wizard.state.failure, wizard.state.refresh, action_ids(wizard)), ("save:conflict", False, ["retry", "back"]))

    def test_restart_while_a_job_runs_cancels_it_starts_a_new_generation_at_once_and_drops_the_old_result(self):
        wizard, provider, runner = rig()
        to_login(wizard)
        wizard.send(bw.PRESS_LOGIN)
        old_key = f"blogwiz-{wizard._id}-0"
        self.assertEqual(wizard.send(bw.PRESS_RESTART), "ok")
        self.assertEqual((wizard.state.generation, wizard.state.working, runner.cancelled), (1, "reread_state", [old_key]))
        self.assertEqual(len(runner.pending()), 2)                                              # 옛 일감은 끝나기 전이고 새 일감이 바로 시작했다
        runner.finish(runner.pending()[0])                                                      # 옛 일감이 (취소돼) 끝난다 — 낡은 결과
        self.assertEqual((wizard.state.working, wizard.state.generation), ("reread_state", 1))
        runner.finish_all()
        self.assertEqual((wizard.step, wizard.kind, wizard.state.working), ("kind", "", ""))
        self.assertNotIn(KO, provider.logins)

    def test_leave_while_a_job_runs_cancels_it_and_sets_the_exit_and_the_old_result_changes_nothing(self):
        wizard, _provider, runner = rig(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        wizard.send(bw.PRESS_SUBMIT_ADDRESS, ADDRESS)
        self.assertEqual(wizard.send(bw.PRESS_LEAVE), "ok")
        self.assertEqual((wizard.view()["exit"], wizard.state.working, wizard.state.generation), ("blogs", "", 1))
        before = wizard.state
        runner.finish_all()
        self.assertEqual(wizard.state, before)

    def test_making_a_card_is_not_a_write_and_starts_no_job(self):
        wizard, provider, runner = rig()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        before = list(provider.calls)
        self.assertEqual(wizard.send(bw.PRESS_MAKE_KEY_CARD), "ok")
        self.assertEqual((wizard.state.working, wizard.leave_check()), ("", ""))
        self.assertEqual(provider.calls, before)                                     # 저장은 카드 입력 창의 '저장' 만 한다
        self.assertEqual(action_ids(wizard), ["make_key_card", "back"])

    def test_a_save_in_progress_cannot_be_left_or_cancelled(self):
        wizard, provider, runner = rig()
        to_fill(wizard)
        wizard.send(bw.PRESS_REGISTER)
        self.assertEqual((wizard.state.working, wizard.leave_check()), ("save_blog", "saving"))
        for press in (bw.PRESS_CANCEL, bw.PRESS_RESTART, bw.PRESS_LEAVE):
            self.assertEqual(wizard.send(press), "busy", press)
        runner.finish()
        self.assertEqual(provider.refs, {KO: ONE})

    def test_a_result_from_an_old_generation_or_for_another_port_changes_nothing(self):
        state = bw.new_state()
        world = bw.WizardWorld(free={"naver": "naver_a", "blogger": KO, "github": "github_pages"})
        state, effect = bw.reduce(state, bw.Press(bw.PRESS_REREAD))
        for stale in (bw.Result("reread_state", world, generation=effect.generation + 1), bw.Result("login", bw.LoginResult("ok"), generation=effect.generation), bw.Result("reread_state", world, generation=-1)):
            self.assertEqual(bw.reduce(state, stale), (state, None))
        settled, none = bw.reduce(state, bw.Result("reread_state", world, generation=effect.generation))
        self.assertEqual((settled.working, none), ("", None))
        self.assertEqual(bw.reduce(settled, bw.Result("reread_state", world, generation=effect.generation)), (settled, None))          # 일하는 중이 아닐 때 닿은 결과

    def test_garbage_events_change_nothing(self):
        state = bw.new_state()
        for event in (None, 5, "restart", ["reread"], object(), {"name": "reread"}, bw.Effect("reread_state", None)):
            self.assertEqual(bw.reduce(state, event), (state, None), event)


# ================================================================================================================================
class ControllerTest(unittest.TestCase):
    def test_send_answers_with_the_four_words_and_a_closed_wizard_ignores_everything(self):
        wizard, _provider = inline()
        self.assertEqual(wizard.send(bw.PRESS_CHOOSE_KIND, "naver"), "ok")
        self.assertEqual(wizard.send(bw.PRESS_REGISTER), "ignored")
        self.assertEqual(wizard.send("bogus"), "unknown")
        wizard2, _provider2, _runner2 = rig()
        wizard2.send(bw.PRESS_REREAD)
        self.assertEqual(wizard2.send(bw.PRESS_REREAD), "busy")
        self.assertEqual(set(ctl.SEND_RESULTS), {"ok", "busy", "ignored", "unknown"})
        wizard.close()
        self.assertEqual(wizard.send(bw.PRESS_REREAD), "ignored")
        self.assertEqual(wizard.send("bogus"), "ignored")

    def test_the_press_names_the_controller_exports_are_the_rules_press_names(self):
        self.assertEqual(ctl.PRESSES, bw.PRESSES)
        self.assertIs(ctl.WizardProvider, bw.WizardProvider)

    def test_leave_check_says_saving_dirty_or_nothing(self):
        wizard, _provider = inline(keys={KO}, logins={KO})
        self.assertEqual(wizard.leave_check(), "")
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual(wizard.leave_check(), "")                                              # 아직 친 것이 없다
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        self.assertEqual(wizard.leave_check(), "dirty")
        fake.play(wizard, bw.PRESS_BACK, (bw.PRESS_SUBMIT_ADDRESS, "   "))
        self.assertEqual(wizard.leave_check(), "")                                              # 공백뿐인 주소는 친 것으로 치지 않는다
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ADDRESS), bw.PRESS_REGISTER)
        self.assertEqual(wizard.leave_check(), "")                                              # 저장했으면 나가도 된다
        self.assertEqual(set(ctl.LEAVE_RESULTS), {"", "saving", "dirty"})
        wizard2, _provider2 = inline(keys={KO}, logins={KO})
        fake.play(wizard2, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS), (bw.PRESS_EDIT_NAME, "내 이름"))
        self.assertEqual(wizard2.leave_check(), "dirty")

    def test_notify_is_called_only_when_the_view_changed_and_never_for_an_ignored_press(self):
        seen = []
        wizard, _provider = inline(keys={KO}, logins={KO})
        wizard._notify = lambda: seen.append(wizard.view()["current"])
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual(seen, ["address"])                                                      # 스레드 없는 실행기라 연쇄가 한 번에 끝난다 — 마지막 모습으로 한 번
        for press, value in ((bw.PRESS_REGISTER, None), (bw.PRESS_PICK_BLOG, 0), ("bogus", None), (bw.PRESS_EDIT_NAME, "x")):
            wizard.send(press, value)
        self.assertEqual(seen, ["address"])
        fake.play(wizard, (bw.PRESS_SUBMIT_ADDRESS, ""), (bw.PRESS_SUBMIT_ADDRESS, ""))
        self.assertEqual(seen, ["address", "address"])                                          # 같은 오류를 또 받아도 모습이 같으면 다시 알리지 않는다

    def test_notify_follows_a_threadless_job_in_two_steps_when_the_runner_holds_the_job(self):
        seen = []
        wizard, _provider, runner = rig(keys={KO}, logins={KO})
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))
        wizard._notify = lambda: seen.append(wizard.view()["working"])
        wizard.send(bw.PRESS_SUBMIT_ADDRESS, ADDRESS)
        self.assertEqual(seen, ["list_blogs"])                                                  # 누르면 '도는 중' 모습 하나
        runner.finish_all()
        self.assertEqual(seen, ["list_blogs", "reread_state", ""])                              # 목록 → 상태 다시 읽기 → 끝, 모습이 바뀔 때마다 한 번씩

    def test_a_notify_that_raises_is_swallowed_and_remembered_by_name(self):
        wizard, _provider = inline()
        wizard._notify = mock.Mock(side_effect=RuntimeError("view bug"))
        self.assertEqual(wizard.send(bw.PRESS_CHOOSE_KIND, "naver"), "ok")
        self.assertEqual((wizard.notify_error, wizard.step), ("RuntimeError", "address"))
        self.assertNotIn("view bug", wizard.notify_error)

    def test_close_cancels_the_running_job_and_the_result_that_comes_later_changes_nothing(self):
        wizard, _provider, runner = rig()
        to_login(wizard)
        wizard.send(bw.PRESS_LOGIN)
        seen = []
        wizard._notify = lambda: seen.append(1)
        wizard.close()
        wizard.close()
        self.assertEqual(runner.cancelled, [f"blogwiz-{wizard._id}-0"])
        before = wizard.state
        runner.finish_all()
        self.assertEqual((wizard.state, seen), (before, []))

    def test_a_runner_that_cannot_start_the_job_gives_a_try_again_failure_not_a_stuck_wizard(self):
        class Refusing(fake.InlineRunner):
            def start(self, key, work, **callbacks):
                return None

        wizard = ctl.BlogWizard(fake.FakeWizardProvider(), Refusing())
        self.assertEqual(wizard.send(bw.PRESS_REREAD), "ok")
        self.assertEqual((wizard.state.working, wizard.state.failure, wizard.started, action_ids(wizard)[-1]), ("", "reread", 0, "retry"))

    def test_a_rule_that_raises_is_caught_counted_and_never_leaves_the_wizard_working(self):
        wizard, _provider = inline()
        real = bw.reduce
        calls = []

        def broken(state, event):
            calls.append(event)
            if isinstance(event, bw.Press) and event.name == bw.PRESS_CHOOSE_KIND:
                raise RuntimeError("rule bug")
            return real(state, event)

        with mock.patch.object(bw, "reduce", broken):
            self.assertEqual(wizard.send(bw.PRESS_CHOOSE_KIND, "naver"), "ok")
        self.assertEqual((wizard.internal_errors, wizard.state.working, wizard.state.failure, action_ids(wizard)[-1]), (1, "", "reread", "retry"))
        fake.play(wizard, bw.PRESS_RETRY)                                                       # 그 뒤에도 마법사는 계속 일한다
        self.assertEqual(wizard.state.failure, "")

    def test_a_result_the_rule_cannot_digest_does_not_leave_the_wizard_working_forever(self):
        wizard, provider, runner = rig()
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "naver"))
        wizard.send(bw.PRESS_SUBMIT_ADDRESS, "https://blog.naver.com/example_id")
        real = bw.reduce

        def broken(state, event):
            if isinstance(event, bw.Result):
                raise ValueError("late bug")
            return real(state, event)

        with mock.patch.object(bw, "reduce", broken):
            runner.finish_all()
        self.assertEqual((wizard.internal_errors, wizard.state.working), (1, ""))

    def test_the_view_is_a_fresh_dictionary_each_time_and_changing_it_does_not_change_the_wizard(self):
        wizard, _provider = inline()
        first = wizard.view()
        first["actions"].clear()
        first["headline"] = "바꿨어요"
        again = wizard.view()
        self.assertEqual(len(again["actions"]), 3)
        self.assertNotEqual(again["headline"], "바꿨어요")

    def test_properties_follow_the_state(self):
        wizard, _provider, runner = rig()
        self.assertEqual((wizard.step, wizard.kind, wizard.busy), ("kind", "", False))
        wizard.send(bw.PRESS_CHOOSE_KIND, "github")
        self.assertEqual((wizard.kind, wizard.busy, wizard.step), ("github", True, "kind"))
        runner.finish_all()
        self.assertEqual((wizard.busy, wizard.step), (False, "address"))

    def test_two_controllers_on_the_same_runner_use_different_keys(self):
        runner = fake.ManualRunner()
        first = fake.make_wizard(fake.FakeWizardProvider(), runner, start=False)
        second = fake.make_wizard(fake.FakeWizardProvider(), runner, start=False)
        first.send(bw.PRESS_REREAD)
        second.send(bw.PRESS_REREAD)
        self.assertEqual(len(set(runner.started)), 2)
        self.assertEqual(len(runner.pending()), 2)


class RealThreadTest(unittest.TestCase):
    """진짜 `JobRunner`(작업 스레드)로 — 공급자는 화면 스레드가 아닌 곳에서만 불리고 연쇄가 알아서 끝난다."""

    class Recording(fake.FakeWizardProvider):
        def __init__(self, **kw):
            super().__init__(**kw)
            self.threads = {}

        def _next(self, port, request, cancelled):
            self.threads.setdefault(port, []).append(threading.get_ident())
            return super()._next(port, request, cancelled)

    def wait_idle(self, wizard, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            if not wizard.busy:
                return True
            time.sleep(0.005)
        return False

    def test_the_provider_is_only_called_from_job_threads_and_the_chain_finishes_by_itself(self):
        provider = self.Recording(keys={KO})
        runner = JobRunner()
        seen = []
        wizard = ctl.BlogWizard(provider, runner, notify=lambda: seen.append(threading.get_ident()))
        main = threading.get_ident()
        for name, value in ((bw.PRESS_REREAD, None), (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_LOGIN, None), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS), (bw.PRESS_REGISTER, None),
                            (bw.PRESS_CONFIRM_BLOG, None)):
            self.assertEqual(wizard.send(name, value), "ok", name)
            self.assertTrue(self.wait_idle(wizard), name)
        self.assertEqual((wizard.step, wizard.state.checked, wizard.internal_errors), ("done", True, 0))
        self.assertEqual(set(provider.threads), set(bw.PORTS))
        for port, idents in provider.threads.items():
            self.assertNotIn(main, idents, port)
        self.assertTrue(runner.join_all(5.0))
        self.assertTrue(seen)

    def test_a_double_press_while_the_job_thread_runs_calls_the_port_once(self):
        gate = threading.Event()

        class Slow(self.Recording):
            def login(self, request, progress, cancelled):
                gate.wait(5)
                return super().login(request, progress, cancelled)

        provider = Slow(keys={KO})
        runner = JobRunner()
        wizard = ctl.BlogWizard(provider, runner)
        for name, value in ((bw.PRESS_REREAD, None), (bw.PRESS_CHOOSE_KIND, "blogger")):
            wizard.send(name, value)
            self.assertTrue(self.wait_idle(wizard))
        self.assertEqual(wizard.send(bw.PRESS_LOGIN), "ok")
        results = [wizard.send(bw.PRESS_LOGIN) for _ in range(5)]
        self.assertEqual(results, ["busy"] * 5)
        gate.set()
        self.assertTrue(self.wait_idle(wizard))
        self.assertEqual(provider.calls.count("login"), 1)

    def test_cancel_reaches_a_port_that_polls_cancelled_and_the_wizard_lands_on_the_login_step(self):
        started = threading.Event()

        class Polling(self.Recording):
            def login(self, request, progress, cancelled):
                self.calls.append("login")
                started.set()
                end = time.time() + 5
                while time.time() < end:
                    if cancelled():
                        from chanceblog_desktop.ui.core.jobs import JobCancelled
                        raise JobCancelled()
                    time.sleep(0.005)
                return bw.LoginResult("ok")

        provider = Polling(keys={KO})
        wizard = ctl.BlogWizard(provider, JobRunner())
        for name, value in ((bw.PRESS_REREAD, None), (bw.PRESS_CHOOSE_KIND, "blogger")):
            wizard.send(name, value)
            self.assertTrue(self.wait_idle(wizard))
        wizard.send(bw.PRESS_LOGIN)
        self.assertTrue(started.wait(5))
        self.assertEqual(wizard.send(bw.PRESS_CANCEL), "ok")
        self.assertTrue(self.wait_idle(wizard))
        self.assertEqual((wizard.step, notice_text(wizard)), ("login", T["blogwiz_cancelled"]))

    def test_presses_from_several_threads_never_break_the_state(self):
        provider = self.Recording(keys={KO}, logins={KO})
        runner = JobRunner()
        wizard = ctl.BlogWizard(provider, runner)
        wizard.send(bw.PRESS_REREAD)
        self.assertTrue(self.wait_idle(wizard))
        stop = time.time() + 1.5
        names = [name for name in bw.PRESSES if name not in (bw.PRESS_LEAVE,)]
        errors = []

        def hammer(seed):
            import random
            rng = random.Random(seed)
            while time.time() < stop:
                name = rng.choice(names)
                value = rng.choice([None, "blogger", "naver", "github", ADDRESS, "k.json", 0, 1, "key", "login", "fill", "새 이름", "123"])
                try:
                    wizard.send(name, value)
                    wizard.view()
                    self.assertIn(wizard.step, bw.STEPS.get(wizard.kind, ("kind",)))
                except BaseException as error:                                                   # noqa: B902 — 시험 스레드의 예외를 모아 본다
                    errors.append(repr(error))
                    return

        threads = [threading.Thread(target=hammer, args=(seed,)) for seed in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        wizard.send(bw.PRESS_CANCEL)
        self.assertTrue(self.wait_idle(wizard, 15.0))
        self.assertEqual((errors, wizard.internal_errors), ([], 0))
        self.assertIn(wizard.step, bw.STEPS.get(wizard.kind, ("kind",)))
        self.assertTrue(runner.join_all(5.0))


# ================================================================================================================================
class ViewContractTest(unittest.TestCase):
    def test_every_sample_view_has_the_same_fields_and_is_plain_json(self):
        blank = bw.blank_view()
        views = fake.sample_views()
        self.assertEqual(list(views), list(fake.SAMPLE_VIEW_NAMES))
        self.assertEqual(len(set(fake.SAMPLE_VIEW_NAMES)), len(fake.SAMPLE_VIEW_NAMES))
        self.assertGreaterEqual(len(views), 30)
        for name, view in views.items():
            with self.subTest(sample=name):
                self.assertEqual(set(view), set(blank))
                self.assertEqual(set(view["fields"]), set(blank["fields"]))
                for key, spec in blank["fields"].items():
                    self.assertEqual(set(view["fields"][key]), set(spec), key)
                self.assertEqual(json.loads(json.dumps(view, ensure_ascii=False)), view)
                self.assertEqual(view["version"], 1)
                self.assertIn(view["current"], bw.STEPS.get(view["kind"], ("kind",)))
                for item in view["steps"]:
                    self.assertIn(item["state"], bw.STEP_STATES)
                for item in view["actions"]:
                    self.assertEqual(set(item), {"id", "value", "text", "a11y", "enabled", "style", "why", "needs"})
                    self.assertIn(item["id"], bw.PRESSES)
                    self.assertIn(item["style"], bw.STYLES)
                    self.assertIn(item["needs"], bw.NEEDS)
                    self.assertTrue(item["text"] and item["a11y"])
                    self.assertTrue(item["enabled"] or item["why"], "꺼진 단추에는 이유가 있다")

    def test_the_sample_views_land_on_the_step_their_name_says(self):
        expected = {"kind": ("kind", ""), "kind_blocked": ("kind", ""), "kind_working": ("kind", "reread_state"), "key": ("key", ""), "key_failed": ("key", ""), "login": ("login", ""), "login_working": ("login", "login"),
                    "login_denied": ("login", ""), "login_key_wrong": ("login", ""), "address": ("address", ""), "address_problem": ("address", ""), "address_working": ("address", "list_blogs"),
                    "fill_found": ("fill", ""), "fill_several": ("fill", ""), "fill_none": ("fill", ""), "fill_none_more": ("fill", ""), "fill_empty": ("fill", ""), "fill_dup": ("fill", ""),
                    "fill_name_error": ("fill", ""), "fill_number_error": ("fill", ""), "fill_github": ("fill", ""), "fill_naver": ("fill", ""), "save_working": ("save", "save_blog"), "save_conflict": ("save", ""),
                    "save_disk": ("save", ""), "confirm": ("save", ""), "check_auth": ("save", ""), "check_offline": ("save", ""), "done_checked": ("done", ""), "done_unchecked": ("done", ""),
                    "done_github": ("done", ""), "cancelled": ("login", ""), "reread_failed": ("kind", ""), "redo_key": ("key", "")}
        self.assertEqual(set(expected), set(fake.SAMPLE_VIEW_NAMES))
        for name, (step, working) in expected.items():
            view = fake.sample_wizard(name).view()
            self.assertEqual((view["current"], view["working"]), (step, working), name)

    def test_the_lazy_name_gives_a_fresh_copy_and_importing_the_fake_runs_no_rule(self):
        first, second = fake.SAMPLE_VIEWS, fake.SAMPLE_VIEWS
        self.assertEqual(first, second)
        self.assertIsNot(first["kind"], second["kind"])
        with self.assertRaises(AttributeError):
            fake.NO_SUCH_NAME
        probe = ("import sys\nsys.path.insert(0, %r)\nfrom chanceblog_desktop.ui.core import blog_wizard_fake as f, blog_wizard as bw\n"
                 "calls = []\nreal = bw.reduce\nprint(hasattr(f, 'sample_views'), len(f.SAMPLE_VIEW_NAMES))\n" % str(ROOT / "src"))
        self.assertIn("True 34", self._run(probe))

    def _run(self, code):
        import os
        import subprocess
        done = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", code], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONPATH="", PYTHONDONTWRITEBYTECODE="1"), timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        return done.stdout

    def test_every_headline_and_working_text_comes_from_the_table_and_names_no_code(self):
        values = set(T.values())
        for name, view in fake.sample_views().items():
            for text in (view["headline"], view["working_text"], *(item["summary"] for item in view["steps"]), *(item["title"] for item in view["steps"])):
                if text:
                    self.assertTrue(text in values or "·" in text, (name, text))

    def test_the_working_views_show_the_cancel_button_only_for_the_jobs_that_can_be_cancelled(self):
        for name, port in (("kind_working", "reread_state"), ("login_working", "login"), ("address_working", "list_blogs")):
            view = fake.sample_wizard(name).view()
            self.assertEqual([item["id"] for item in view["actions"]], ["cancel"], name)
            self.assertEqual(view["working_text"], T[bw.WORKING_KEYS[port]])
        self.assertEqual(fake.sample_wizard("save_working").view()["actions"], [])
        self.assertIsNone(fake.sample_wizard("save_working").view()["notice"])

    def test_a_secret_shaped_text_never_reaches_any_view_text(self):
        wizard, _provider = inline(keys={KO}, logins={KO}, blogs=((ONE, SECRET, "example-one.blogspot.com"), (TWO, f"b {SECRET}", None)))
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS))
        for press in (None, (bw.PRESS_BACK, None), (bw.PRESS_SUBMIT_ADDRESS, ADDRESS)):
            if press:
                fake.play(wizard, press)
            self.assertNotIn(SECRET, json.dumps(wizard.view(), ensure_ascii=False))
        fake.play(wizard, bw.PRESS_REGISTER)
        self.assertNotIn(SECRET, json.dumps(wizard.view(), ensure_ascii=False))

    def test_the_address_the_user_pasted_is_shown_back_exactly_in_the_field_but_the_summary_uses_the_clean_host(self):
        wizard, _provider = inline(keys={KO}, logins={KO})
        pasted = "  https://Example-One.blogspot.com/2020/01/post.html?m=1  "
        fake.play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_SUBMIT_ADDRESS, pasted))
        self.assertEqual(wizard.state.address_text, pasted)
        self.assertEqual(wizard.view()["steps"][3]["summary"], T["blogwiz_sum_address"].format(host="example-one.blogspot.com"))
        fake.play(wizard, bw.PRESS_BACK)
        self.assertEqual(wizard.view()["fields"]["address"]["text"], pasted)

    def test_the_steps_list_numbers_run_one_to_n_and_exactly_one_step_is_current(self):
        for name, view in fake.sample_views().items():
            numbers = [item["number"] for item in view["steps"]]
            self.assertEqual(numbers, list(range(1, len(numbers) + 1)), name)
            self.assertEqual([item["state"] for item in view["steps"]].count("current"), 1, name)
            self.assertEqual(next(item["id"] for item in view["steps"] if item["state"] == "current"), view["current"], name)

    def test_redo_is_offered_only_on_finished_steps_before_saving_and_each_such_step_is_accepted(self):
        wizard, _provider = inline(keys={KO})
        to_fill(wizard)
        view = wizard.view()
        offered = [item["id"] for item in view["steps"] if item["can_redo"]]
        self.assertEqual(offered, ["kind", "key", "login", "address"])
        for step in offered:
            self.assertEqual(bw.classify_press(wizard.state, bw.Press(bw.PRESS_REDO, step)), "ok", step)
        for step in ("fill", "save", "done"):
            self.assertEqual(bw.classify_press(wizard.state, bw.Press(bw.PRESS_REDO, step)), "ignored", step)


# ================================================================================================================================
class PurityTest(unittest.TestCase):
    PURE = {"blog_wizard.py": {"dataclasses", ".blog_form", ".site_address", ".blog_address", ".blogger", ".text", "__future__"},
            "blog_wizard_text.py": {"__future__"}}
    BANNED = {"os", "sys", "socket", "ssl", "http", "urllib", "subprocess", "threading", "time", "datetime", "random", "shutil", "pathlib", "json", "logging", "asyncio", "concurrent", "importlib", "ctypes",
              "webbrowser", "tempfile", "io", "builtins"}

    def imports(self, name):
        found = set()
        for node in ast.walk(ast.parse((CORE / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    found.add("." * node.level + node.module)
                else:                                                                            # `from . import 이름` — 이름이 곧 가져오는 모듈이다
                    found |= {"." * node.level + alias.name for alias in node.names}
        return found

    def calls(self, name):
        names = set()
        for node in ast.walk(ast.parse((CORE / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                func = node.func
                names.add(func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else "")
        return names

    def test_the_rule_file_and_the_text_file_import_only_the_allowed_pure_modules(self):
        for name, allowed in self.PURE.items():
            with self.subTest(file=name):
                self.assertTrue(self.imports(name) <= allowed, sorted(self.imports(name) - allowed))
                self.assertFalse({item.lstrip(".") for item in self.imports(name)} & self.BANNED)

    def test_the_rule_file_calls_no_file_process_network_or_eval_function(self):
        banned = {"open", "print", "exec", "eval", "compile", "__import__", "input", "system", "popen", "start", "run", "Thread", "Popen", "urlopen", "connect", "sleep", "now", "getenv", "environ"}
        self.assertEqual(self.calls("blog_wizard.py") & banned, set())
        self.assertEqual(self.calls("blog_wizard_text.py") & banned, set())

    def test_the_rule_file_never_calls_a_provider_or_a_runner(self):
        source = (CORE / "blog_wizard.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"\bself\.provider\b|\.runner\b|runner\.start|provider\.")
        tree = ast.parse(source)
        attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertFalse(attributes & set(bw.PORTS) - {"login"}, "규칙 파일이 포트 이름을 메서드처럼 부른다")

    def test_the_controller_imports_only_the_standard_helpers_and_the_rule_file_and_calls_the_provider_in_the_job(self):
        allowed = {"itertools", "threading", ".blog_wizard", "__future__"}
        self.assertTrue(self.imports("blog_wizard_ctl.py") <= allowed, sorted(self.imports("blog_wizard_ctl.py") - allowed))
        source = (CORE / "blog_wizard_ctl.py").read_text(encoding="utf-8")
        self.assertEqual(sorted(set(re.findall(r"self\.provider\.(\w+)\(", source))), sorted(bw.PORTS))
        self.assertEqual(len(re.findall(r"self\.provider\.\w+\(", source)), 5)
        self.assertNotIn("import time", source)

    def test_the_fake_imports_only_pure_ui_modules_and_never_the_service_net_or_files(self):
        allowed = {".blog_form", ".blog_wizard", ".blog_wizard_ctl", ".blogger", ".jobs", ".text", "__future__"}
        self.assertTrue(self.imports("blog_wizard_fake.py") <= allowed, sorted(self.imports("blog_wizard_fake.py") - allowed))
        self.assertFalse({item.lstrip(".") for item in self.imports("blog_wizard_fake.py")} & self.BANNED)

    def test_no_wizard_source_names_a_service_publish_or_net_package(self):
        for name in ("blog_wizard.py", "blog_wizard_ctl.py", "blog_wizard_fake.py", "blog_wizard_text.py"):
            source = (CORE / name).read_text(encoding="utf-8")
            self.assertNotRegex(source, r"from \.\.\.?(service|publish|net|security)\b|import (service|publish|net)\b", name)

    EXAMPLE_HOST = re.compile(r"(?:[a-z0-9-]*example[a-z0-9.-]*|nobody-here\.blogspot\.com|blog\.naver\.com|192\.168\.0\.1)")      # 마지막은 '풀리지 않는 주소' 샘플(집 안 주소 모양 — 글자일 뿐 접속하지 않는다)

    def test_the_wizard_sources_hold_no_url_literal_and_no_secret_shaped_literal(self):
        """규칙·컨트롤러·글자표 파일에는 주소 글자 자체가 없다. 가짜 파일에는 지어낸 예시 주소(example…·nobody-here·네이버 예시)만 있고 그 밖의 호스트는 없다."""
        for name in ("blog_wizard.py", "blog_wizard_ctl.py", "blog_wizard_fake.py", "blog_wizard_text.py"):
            tree = ast.parse((CORE / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    hosts = re.findall(r"[a-z]+://([^/\s'\"]*)", node.value)
                    if name == "blog_wizard_fake.py":
                        for host in filter(None, hosts):                                           # 빈 호스트는 `f"https://{host}/"` 의 앞조각이다
                            self.assertRegex(host.lower(), self.EXAMPLE_HOST, (name, node.value[:60]))
                    else:
                        self.assertEqual(hosts, [], (name, node.value[:60]))
                        self.assertNotIn("://", node.value, (name, node.value[:60]))
                    self.assertNotRegex(node.value, r"AIza[0-9A-Za-z_-]{35}|ya29\.|GOCSPX-", name)


if __name__ == "__main__":
    unittest.main()
