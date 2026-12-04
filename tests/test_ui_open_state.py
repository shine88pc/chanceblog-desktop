"""화면이 스위치를 읽는 유일한 새 곳 `ui/core/open_state.py`(UI1C-BASE B3, 결정 D-945)의 시험 — PySide6·접속 없이 돈다.

지키는 것:
  1) 관련 상수 여섯(외부 쓰기·가지 올리기·사이트 확인·Blogger 로그인·Blogger 초안·Blogger 입력)의 **64가지 조합마다** `read_open_state()` 의 값이 (가) 이 시험이 따로 적은 진리표와
     (나) 실제 관문(`require_net`·`require_external_write`·`connections.accepts_input`)의 통과·거절과 모두 같다 — 화면의 판정과 서비스 관문이 어긋나면 단추가 켜졌는데 서비스가 거절하거나 그 반대가 된다.
  2) 상수 열의 1,024가지 조합 전부에서 열린 스위치 이름(`names`)이 `capabilities.open_switch_names()` 와 같고 용도 이름(`kinds`)이 이름과 개수가 같다(정보 카드가 거짓이 되지 않게).
  3) 참 비슷한 값(1·'yes' …)은 열림이 아니다 · 부를 때마다 읽는다(캐시 없음) · 값은 읽기 전용이다 · 이 모듈은 관문 함수를 부르지 않는다.
  4) 소스: 읽는 함수 이름만 쓰고 스위치 상수 이름·`= True`·동적 접근·관문 호출이 없고, 가져오는 것은 읽는 함수 모듈 하나뿐이다.
스위치는 `mock.patch.object` 로 임시로만 연다(끝나면 원래대로).
"""
import ast
import contextlib
import dataclasses
import itertools
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import capability_support as cs  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import connections  # noqa: E402
from chanceblog_desktop.ui.core import open_state, services, settings_view  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

SOURCE = ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "open_state.py"
SIX = ("EXTERNAL_WRITE", "PAGES_BRANCH_PUSH", "NET_PAGES_SITE", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "BLOGGER_OAUTH_INPUT")
TEN = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "LOCAL_OCR", "NET_UPDATE_CHECK", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "UPDATE_APPLY", "NET_AI_ASSIST")        # AI-2a 의도적 갱신: 열째 스위치 `NET_AI_ASSIST` 를 더하고 변수 이름을 NINE 에서 TEN 으로 맞췄다
# 스위치 → 그 용도 이름(이 시험이 코드와 따로 적은 표)
KIND_OF = {"PAGES_BRANCH_PUSH": "pages_branch", "NET_PAGES_SITE": "pages_site", "BLOGGER_OAUTH_INPUT": "blogger_input", "NET_BLOGGER_OAUTH": "blogger_oauth", "NET_BLOGGER_DRAFT": "blogger_draft",
           "NET_UPDATE_CHECK": "update_check", "UPDATE_APPLY": "update_apply", "LOCAL_OCR": "local_ocr", "EXTERNAL_WRITE": "external_write", "NET_AI_ASSIST": "ai_assist"}
LOOK_ALIKES = (1, "yes", "True", [1], object(), 2, "1")
READERS = ("external_write_enabled", "pages_branch_push_enabled", "net_pages_site_enabled", "net_blogger_oauth_enabled", "net_blogger_draft_enabled", "blogger_oauth_input_enabled",
           "net_update_check_enabled", "update_apply_enabled", "local_ocr_enabled", "net_ai_assist_enabled")
FIELDS = ["pages_push", "pages_site", "blogger_input", "blogger_login", "blogger_draft", "names", "kinds"]


def opened(names, **extra):
    """켜진 상수 이름들을 한꺼번에 임시로 연다(`with` 로 쓴다) — 나머지는 글자 그대로 False."""
    stack = contextlib.ExitStack()
    for name in TEN:
        stack.enter_context(mock.patch.object(capabilities, name, name in names))
    for name, value in extra.items():
        stack.enter_context(mock.patch.object(capabilities, name, value))
    return stack


def table(on):
    """진리표 — 설계서 3-3-4 의 말을 코드와 따로 적었다. `on` 은 켜진 상수 이름의 집합."""
    external = "EXTERNAL_WRITE" in on
    return {"pages_push": external and "PAGES_BRANCH_PUSH" in on, "pages_site": external and "NET_PAGES_SITE" in on, "blogger_input": "BLOGGER_OAUTH_INPUT" in on,
            "blogger_login": "NET_BLOGGER_OAUTH" in on, "blogger_draft": external and "NET_BLOGGER_OAUTH" in on and "NET_BLOGGER_DRAFT" in on}


def passes(call, *args):
    """관문을 부른다(시험만 부른다) → 통과면 True, 거절이면 False."""
    try:
        call(*args)
    except AppError:
        return False
    return True


def real_gates():
    """같은 순간의 실제 관문 판정 — 화면이 쓰는 다섯 값과 같은 이름으로."""
    return {"pages_push": passes(capabilities.require_external_write, "시험") and passes(capabilities.require_net, "pages_branch", "시험"),
            "pages_site": passes(capabilities.require_external_write, "시험") and passes(capabilities.require_net, "pages_site", "시험"),
            "blogger_input": connections.accepts_input(connections.PURPOSES["blogger"]),
            "blogger_login": passes(capabilities.require_net, "blogger_oauth", "시험") and passes(capabilities.require_net, "blogger_read", "시험"),
            "blogger_draft": passes(capabilities.require_external_write, "시험") and passes(capabilities.require_net, "blogger_draft", "시험")}


def shown(state):
    return {name: getattr(state, name) for name in ("pages_push", "pages_site", "blogger_input", "blogger_login", "blogger_draft")}


def github_card():
    """설정 화면의 'GitHub 저장소' 카드 뷰모델(키를 받지 않는 읽기 카드) — 실제 서비스 표의 용도 그대로."""
    spec = connections.PURPOSES["github_repo"]
    info = services.PurposeInfo("github_repo", label=spec.label, implemented=spec.implemented, takes_keys=spec.takes_keys, max_entries=spec.max_entries, rotation=spec.providers[0].rotation, legacy=bool(spec.legacy_to), status="")
    return settings_view.card_vm(info, False)


class OpenStateTruthTableTest(unittest.TestCase):
    def test_the_released_build_reads_everything_closed(self):
        """(이름은 옛 것 — 사라진 id 0) 1.0.0 은 스위치가 모두 꺼진 채였다 — 합성 닫힌 판(아홉 상수를 모두 False 로 패치)에서 읽은 값도 모두 닫힘이고 이름·용도 이름이 없다.
        켜기 묶음(D-950)을 켠 판은 그 단계의 출하 모양 표(`capability_support.SHIPPED_ON`)에서 나온 진리표와 같다 — 이 시험을 켜는 갈래가 함께 바꾸라고 적어 둔 자리다."""
        with opened(set()):
            state = open_state.read_open_state()
            self.assertEqual(state, open_state.OpenState())
            self.assertEqual((state.pages_push, state.pages_site, state.blogger_input, state.blogger_login, state.blogger_draft, state.names, state.kinds), (False, False, False, False, False, (), ()))
        real = open_state.read_open_state()
        self.assertEqual(shown(real), table(set(cs.SHIPPED_ON)))
        self.assertEqual(real.names, cs.SHIPPED_ON)

    def test_the_64_combinations_of_the_six_switches_match_the_table_and_the_real_gates(self):
        """설계서 DQ-4 — 여섯 상수의 64가지 조합 전부에서 읽은 다섯 값 = 이 시험의 진리표 = 실제 관문의 통과·거절."""
        ran = 0
        for bits in itertools.product((False, True), repeat=len(SIX)):
            on = {name for name, bit in zip(SIX, bits) if bit}
            with self.subTest(on=sorted(on)), opened(on):
                state = open_state.read_open_state()
                self.assertEqual(shown(state), table(on), "읽은 값이 진리표와 다르다")
                self.assertEqual(shown(state), real_gates(), "읽은 값이 실제 관문의 통과·거절과 다르다 — 단추가 켜졌는데 서비스가 거절하거나 그 반대다")
                ran += 1
        self.assertEqual(ran, 64)

    def test_the_github_card_wording_follows_pages_push_in_all_64_combinations_so_opening_blogger_first_does_not_make_the_card_lie(self):
        """설계 검토 W-3 — 켜짐 판정이 둘로 갈리면(카드는 외부 쓰기 하나만, 화면은 `pages_push`) Blogger 초안(외부 쓰기를 쓴다)을 Pages 보다 먼저 켰을 때 'GitHub 저장소' 카드가
        '컴퓨터의 Git 로그인을 써요' 라고 거짓을 말한다. 카드는 `pages_push` 를 따른다 — 64가지 조합 어디서든 올리는 길이 닫혀 있으면 닫힌 문장 그대로다."""
        with opened(set()):                                                       # 합성 닫힌 판 — 출하 판이 열려 있어도 닫힌 문장의 기준을 본다
            closed = github_card()
        self.assertEqual((closed["desc"], closed["note"]), (T["purpose_github_repo_off"], T["nokey_note_off"]))
        opened_card = None
        for bits in itertools.product((False, True), repeat=len(SIX)):
            on = {name for name, bit in zip(SIX, bits) if bit}
            with self.subTest(on=sorted(on)), opened(on):
                card = github_card()
                if table(on)["pages_push"]:
                    opened_card = card
                    self.assertEqual((card["desc"], card["note"]), (T["purpose_github_repo"], T["nokey_note"]))
                else:
                    self.assertEqual(card, closed, "GitHub 에 올리는 길이 닫혀 있는데 카드가 닫힌 모양이 아니다")
        self.assertIsNotNone(opened_card)
        self.assertNotEqual(opened_card, closed)
        with opened({"EXTERNAL_WRITE", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT"}):
            self.assertEqual(github_card(), closed, "O3(Blogger 초안)만 먼저 열려도 GitHub 카드는 닫힌 문장 그대로다")
        with opened({"EXTERNAL_WRITE"}):
            self.assertEqual(github_card(), closed, "외부 쓰기만 열려도 닫힌 문장 그대로다")

    def test_every_value_is_a_real_boolean_so_it_can_be_used_as_a_switch_for_a_button(self):
        for bits in itertools.product((False, True), repeat=len(SIX)):
            with opened({name for name, bit in zip(SIX, bits) if bit}):
                state = open_state.read_open_state()
                for name in ("pages_push", "pages_site", "blogger_input", "blogger_login", "blogger_draft"):
                    self.assertIs(type(getattr(state, name)), bool, name)

    def test_names_and_kinds_follow_every_one_of_the_512_combinations_of_all_nine_switches(self):
        """정보 카드가 거짓이 되지 않게 — 열린 스위치 이름은 `open_switch_names()` 와 같고, 용도 이름은 열린 스위치마다 하나씩 `KINDS` 의 순서로 나온다.
        (AI-2a 의도적 갱신: 스위치가 열이 되어 조합이 512가지에서 1,024가지로 늘었다 — 시험 이름은 id 를 지키려고 옛 글 그대로다.)"""
        ran = 0
        for bits in itertools.product((False, True), repeat=len(TEN)):
            on = {name for name, bit in zip(TEN, bits) if bit}
            with self.subTest(on=sorted(on)), opened(on):
                state = open_state.read_open_state()
                self.assertEqual(state.names, capabilities.open_switch_names())
                self.assertEqual(state.names, tuple(name for name in capabilities.SWITCH_NAMES if name in on))
                wanted = {KIND_OF[name] for name in on}
                self.assertEqual(state.kinds, tuple(kind for kind in open_state.KINDS if kind in wanted))
                self.assertEqual(len(state.kinds), len(state.names), "열린 스위치 하나에 용도 이름 하나")
                self.assertEqual(shown(state), table(on))
                ran += 1
        self.assertEqual(ran, 1024)

    def test_the_kind_table_covers_every_switch_exactly_once(self):
        self.assertEqual(sorted(TEN), sorted(capabilities.SWITCH_NAMES), "스위치가 늘었다 — 용도 이름 표와 이 시험의 표를 함께 늘린다")
        self.assertEqual(sorted(KIND_OF), sorted(capabilities.SWITCH_NAMES))
        self.assertEqual(sorted(KIND_OF.values()), sorted(open_state.KINDS))
        self.assertEqual(len(set(open_state.KINDS)), len(open_state.KINDS))
        self.assertEqual(open_state.KINDS, ("pages_branch", "pages_site", "blogger_input", "blogger_oauth", "blogger_draft", "update_check", "update_apply", "local_ocr", "external_write", "ai_assist"),
                         "카드에 보이는 순서가 바뀌었다 — 일부러 바꿨다면 이 시험의 글도 고친다")
        for kind in open_state.KINDS:
            self.assertNotIn(kind, capabilities.SWITCH_NAMES, "용도 이름은 스위치 이름과 겹치지 않는다")

    def test_look_alike_values_never_read_as_open_even_when_everything_else_is_open(self):
        everything = {name: True for name in TEN}
        with opened(set(TEN)):
            state = open_state.read_open_state()
            self.assertEqual((shown(state), state.names), (table(set(TEN)), capabilities.SWITCH_NAMES))
        for name in TEN:
            for value in LOOK_ALIKES:
                with self.subTest(name=name, value=repr(value)[:20]), opened(set(TEN), **{name: value}):
                    on = set(everything) - {name}
                    state = open_state.read_open_state()
                    self.assertEqual(shown(state), table(on), f"{name}={value!r}")
                    self.assertNotIn(name, state.names)
                    self.assertNotIn(KIND_OF[name], state.kinds)

    def test_it_reads_each_time_and_keeps_nothing(self):
        """캐시 없음 — 같은 프로세스에서 값이 바뀌면 다음에 읽는 값도 바뀐다(시험이 `mock.patch.object` 로 바꿀 수 있어야 한다)."""
        with opened(set()):
            first = open_state.read_open_state()
        with opened({"EXTERNAL_WRITE", "PAGES_BRANCH_PUSH"}):
            second = open_state.read_open_state()
            self.assertTrue(second.pages_push)
        with opened(set()):
            third = open_state.read_open_state()
        self.assertEqual((first.pages_push, third.pages_push), (False, False))
        self.assertEqual(first, third)
        self.assertEqual(open_state.read_open_state(), open_state.read_open_state(), "바깥(합성 판 밖)에서는 소스의 출하 값을 매번 같게 읽는다")

    def test_the_state_is_read_only_and_equal_by_value(self):
        state = open_state.read_open_state()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            state.pages_push = True
        with self.assertRaises(dataclasses.FrozenInstanceError):
            state.names = ("EXTERNAL_WRITE",)
        self.assertEqual([field.name for field in dataclasses.fields(open_state.OpenState)], FIELDS)
        self.assertEqual(open_state.OpenState(), open_state.OpenState(pages_push=False))
        self.assertNotEqual(open_state.OpenState(), open_state.OpenState(pages_push=True))
        self.assertEqual(hash(open_state.OpenState()), hash(open_state.OpenState()))

    def test_reading_never_calls_a_gate_or_changes_a_switch(self):
        """화면은 관문을 부르지 않는다(관문을 부르는 함수는 진입점 표에 올라야 한다) — 읽기에는 관문 함수가 한 번도 불리지 않고 상수는 그대로다."""
        boom = mock.Mock(side_effect=AssertionError("관문을 불렀다"))
        before = {name: getattr(capabilities, name) for name in TEN}
        with mock.patch.object(capabilities, "require_external_write", boom), mock.patch.object(capabilities, "require_net", boom), mock.patch.object(capabilities, "require_local_ocr", boom), \
                mock.patch.object(capabilities, "require_update_apply", boom), opened(set(TEN)):
            state = open_state.read_open_state()
        self.assertEqual(boom.call_count, 0)
        self.assertEqual({name: getattr(capabilities, name) for name in TEN}, before)
        self.assertTrue(state.pages_push and state.blogger_draft)


class OpenStateSourceTest(unittest.TestCase):
    """소스를 읽어 확인한다 — 이 파일이 읽는 함수 이름만 쓰고 스위치를 켜는 길·상수 이름·관문 호출이 없다."""

    def setUp(self):
        self.tree = ast.parse(SOURCE.read_text(encoding="utf-8"))

    def test_it_imports_the_reader_module_and_two_standard_helpers_and_nothing_else(self):
        found = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                found += [(None, alias.name, 0) for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                found += [(node.module, alias.name, node.level) for alias in node.names]
        self.assertEqual(sorted(found, key=str), sorted([("__future__", "annotations", 0), ("dataclasses", "dataclass", 0), (None, "capabilities", 3)], key=str))

    def test_only_reader_functions_of_capabilities_are_used_and_every_reader_is_used(self):
        used = [node.attr for node in ast.walk(self.tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "capabilities"]
        self.assertEqual(sorted(set(used)), sorted(READERS + ("open_switch_names",)))
        for name in used:
            self.assertTrue(name.endswith("_enabled") or name == "open_switch_names", name)
        bare = [node.id for node in ast.walk(self.tree) if isinstance(node, ast.Name) and node.id == "capabilities"]
        self.assertEqual(len(bare), len(used), "capabilities 를 속성 접근 없이 쓰는 곳(다른 이름에 담기·인자로 넘기기)이 없다")

    def test_no_switch_name_no_true_assignment_no_gate_call_no_dynamic_access(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotIn(node.value, TEN, "스위치 이름을 글자로 쓰지 않는다")
            if isinstance(node, (ast.Name, ast.Attribute)):
                name = node.id if isinstance(node, ast.Name) else node.attr
                self.assertNotIn(name, TEN, "스위치 이름을 이름으로 쓰지 않는다")
                self.assertFalse(name.startswith("require_"), "관문 함수를 부르지 않는다")
                self.assertNotIn(name, {"SWITCH_NAMES", "NET_USES", "getattr", "setattr", "vars", "globals", "locals", "eval", "exec", "__import__", "open", "environ", "getenv"}, name)
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Constant):
                self.assertIsNot(node.value.value, True, "참 값을 넣는 곳이 없다")
            self.assertNotIsInstance(node, (ast.Global, ast.Nonlocal))

    def test_the_public_surface_is_one_function_and_one_read_only_class(self):
        functions = [node.name for node in self.tree.body if isinstance(node, ast.FunctionDef)]
        classes = [node for node in self.tree.body if isinstance(node, ast.ClassDef)]
        self.assertEqual(functions, ["read_open_state"])
        self.assertEqual([node.name for node in classes], ["OpenState"])
        decorator = classes[0].decorator_list[0]
        self.assertIsInstance(decorator, ast.Call)
        self.assertEqual((decorator.func.id, [(keyword.arg, keyword.value.value) for keyword in decorator.keywords]), ("dataclass", [("frozen", True)]))
        self.assertEqual(open_state.__all__, ["KINDS", "OpenState", "read_open_state"])

    def test_the_module_keeps_no_cache_and_no_state(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.FunctionDef):
                self.assertEqual(node.decorator_list, [], "캐시 장식자가 없다")
        names = {node.targets[0].id for node in self.tree.body if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
        self.assertEqual(names, {"KIND_PAGES_BRANCH", "KIND_PAGES_SITE", "KIND_BLOGGER_INPUT", "KIND_BLOGGER_OAUTH", "KIND_BLOGGER_DRAFT", "KIND_UPDATE_CHECK", "KIND_UPDATE_APPLY", "KIND_LOCAL_OCR",
                                 "KIND_EXTERNAL_WRITE", "KIND_AI_ASSIST", "KINDS", "__all__"}, "모듈 맨 위에 읽은 값을 담아 두는 변수가 없다(용도 이름 표뿐)")

    def code_only(self):
        """설명 글(머리글)을 뺀 코드 — 설명이 금지 낱말을 '쓰지 않는다' 고 말해도 걸리지 않게 이름·글자열만 본다."""
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
        return ast.unparse(tree)

    def test_the_pure_layer_rules_hold_for_this_file(self):
        text = SOURCE.read_text(encoding="utf-8")
        code = self.code_only()
        for word in ("PySide6", "chanceblog_desktop.service", "PIPELINE_PAUSE", "subprocess", "socket", "environ", "getenv", "open("):
            self.assertNotIn(word, code, word)
        self.assertNotIn("photo", text.lower(), "ui/core 소스에는 영어 낱말 photo 가 없다(`test_ui_photo_core` 의 표)")
        self.assertNotIn(chr(0x7E), text)
        self.assertNotIn("://", text)


if __name__ == "__main__":
    unittest.main()
