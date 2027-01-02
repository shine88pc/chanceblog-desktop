"""외부 Write 완전 비활성(PCSEC1 H3, 운영자 결정 2026-11-11)의 관문 시험 — 네 겹 중 앞의 셋(서비스 거절·어댑터 미등록·소스 상수 관문)을 소스와 실제 호출로 확인한다.

지키는 것:
  1) 소스 상수 `capabilities.EXTERNAL_WRITE` 는 False 이고 글자 그대로 True 일 때만 열린다. 켜는 길이 없다 — 설정 파일·환경 변수·명령줄·화면 어디에도 이 상수를 바꾸는 코드가 없고
     (`src/` 어디서도 이름을 쓰지 않는다 — 부르는 것은 관문 함수뿐), 시험만 `mock.patch.object` 로 임시로 켠다. 어댑터를 꽂는 `register` 를 부르는 코드도 `src/` 에 없다.
  2) 외부 Write 가 닿는 모든 진입점(게시 흐름·commit·push·되돌리기·원격 받기·올리기 점검·공개 확인·하위 프로세스를 띄우는 곳)은 첫 줄에서 관문을 지난다.
  3) 꺼진 채 그 진입점을 불러 보면 **하위 프로세스·소켓·HTTP 호출이 한 번도 일어나기 전에** `EXTERNAL_WRITE_DISABLED` 로 거절하고(`Tripwire` 가 센다), 가짜 backend·가짜 git 은 한 번도 불리지 않는다.
  4) `Context` 의 기본 backend 는 파일만 읽는 `LocalOnlyBackend`, 기본 git 실행기는 무엇이든 거절하는 `refusing_git` 이다(이 PC 에 Git 로그인이 있어도 앱은 쓰지 못한다).
  5) 연결한 폴더 확인(`connect`)은 파일만 읽는다(`.git/config` 의 origin·`HEAD` 의 브랜치) — git 을 부르지 않는다. `doctor` 는 '외부 게시: 꺼져 있어요' 를 보이고 `doctor --online` 은 거절한다.
네트워크·실제 git 없이 돈다(진짜 git 로 원격 main 이 안 움직이는 것은 `test_external_write_bare_repo.py`, 모든 부명령·화면 어댑터의 연결·하위 프로세스 0 은 `test_external_write_zero.py`).
"""
import ast
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "packaging"))
import outgoing_support as og  # noqa: E402
import pkgcommon  # noqa: E402
import secret_support as sec  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import CATALOG, AppError  # noqa: E402
from chanceblog_desktop.publish import deploy, gitrepo, pages  # noqa: E402
from chanceblog_desktop.render.pages import PagesPost  # noqa: E402
from chanceblog_desktop.service import cli, connections, doctor, external, pages_flow, projects, wiring  # noqa: E402
from chanceblog_desktop.service.backend import GitBranchBackend  # noqa: E402
from chanceblog_desktop.service.context import Context, Settings, make_context  # noqa: E402

SRC = ss.ROOT / "src" / "chanceblog_desktop"
GATE_NAMES = ("capabilities.require_external_write", "require_external_write")
# 외부 Write 가 닿는 진입점 — (파일, 함수 또는 클래스.메서드). 모두 첫 줄(설명 글 다음 첫 문장)이 관문 호출이다.
ENTRY_POINTS = (
    ("service/pages_flow.py", "plan_pages_publish"), ("service/pages_flow.py", "preview_publish"), ("service/pages_flow.py", "run_pages_publish"),
    ("service/pages_flow.py", "check_pages_deploy"), ("service/pages_flow.py", "cancel_pages_publish"),
    ("publish/pages.py", "commit_post"), ("publish/pages.py", "discard_commit"),
    ("publish/gitrepo.py", "run_command"), ("publish/gitrepo.py", "run_git"), ("publish/gitrepo.py", "sync_latest"), ("publish/gitrepo.py", "check_push_access"),
    ("publish/deploy.py", "check_deployed"),
    ("service/backend.py", "GitBranchBackend.check_push_access"), ("service/backend.py", "GitBranchBackend.discard"), ("service/backend.py", "GitBranchBackend.check_deployed"),
    ("service/cli.py", "cmd_publish_pages"), ("service/cli.py", "cmd_check_deploy"),
)
# Blogger 초안 저장 셋(D-1176) — 첫 문장은 `require_net("blogger_draft")` 관문 하나다. 그 관문이 외부 쓰기 상수 **또는** 앱 토글과 로그인·초안 스위치를 함께 보므로
# 전역 외부 쓰기를 열지 않고도 운영자가 켠 Blogger 초안만 지나고, Pages·공개·AI 는 그대로 막힌다.
BLOGGER_DRAFT_GATES = (("service/blogger_flow.py", "save_draft"), ("publish/blogger.py", "insert_draft"), ("service/cli.py", "cmd_blogger_save_draft"))
# PUBPR(D-740 이후)가 더한 진입점 — 새 가지에만 올리는 어댑터와 흐름. 첫 문장은 옛 관문(`require_external_write`), **둘째 문장은 좁은 관문**(`require_net("pages_branch", …)`)이다(NET 설계서 D-736).
# 옛 `push_commit`·`publish_post`(main 으로 올리던 것)는 없앴다 — 그 이름은 어디에도 없다(`test_pages_branch_policy`).
PUBPR_ENTRY_POINTS = (
    ("publish/pages.py", "build_branch_commit"), ("publish/pages.py", "push_branch"), ("publish/pages.py", "post_on_main"), ("publish/pages.py", "branch_on_remote"),
    ("publish/gitrepo.py", "fetch_main"), ("publish/gitrepo.py", "remote_branch_tip"),
    ("service/pages_flow.py", "merge_check_pages"), ("service/pages_flow.py", "abandon_pages_publish"),
    ("service/backend.py", "GitBranchBackend.build_branch_commit"), ("service/backend.py", "GitBranchBackend.push_branch"), ("service/backend.py", "GitBranchBackend.branch_on_remote"),
    ("service/backend.py", "GitBranchBackend.post_on_main"),
    ("service/cli.py", "cmd_merge_check"), ("service/cli.py", "cmd_abandon"),
)
# 첫 문장이 `if 온라인:` 이고 그 안 첫 문장이 관문인 곳
CONDITIONAL_ENTRY_POINTS = (("service/cli.py", "cmd_doctor"), ("service/doctor.py", "_check_push_access"))
# UI1C-PAGES(B1, D-921)가 더한 진입점 — 설치한 앱 화면의 '올리기 권한 확인' 이 부르는 서비스 함수. 첫 문장은 외부 쓰기 관문, 둘째 문장은 좁은 관문(`require_net("pages_branch", …)`)이다.
UI1C_ENTRY_POINTS = (("service/pages_connect.py", "check_access"),)


def parse(rel):
    return ast.parse((SRC / rel).read_text(encoding="utf-8"), filename=rel)


def function_node(tree, qualified):
    scope = tree
    for part in qualified.split("."):
        scope = next(node for node in ast.iter_child_nodes(scope) if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == part)
    return scope


def statements(function):
    return [node for node in function.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]            # 설명 글(docstring) 제외


def is_gate_call(node):
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) in GATE_NAMES


def is_branch_gate_call(node):
    """둘째 문장 — `capabilities.require_net('pages_branch', …)`."""
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "capabilities.require_net" and bool(node.value.args) and ast.unparse(node.value.args[0]) == "'pages_branch'"


def src_files():
    return sorted(path for path in SRC.rglob("*.py") if "__pycache__" not in path.parts)


class ConstantTest(unittest.TestCase):
    def test_the_shipped_constants_are_off(self):
        self.assertIs(capabilities.EXTERNAL_WRITE, False)
        self.assertIs(capabilities.BLOGGER_OAUTH_INPUT, False)
        self.assertFalse(capabilities.external_write_enabled())
        self.assertFalse(capabilities.blogger_oauth_input_enabled())
        # NET 설계서 E5(D-720) — 대상이 `SWITCH_NAMES` 전체(여덟)로 늘었고 '모두 꺼짐' 이 '출하 표와 같음' 으로 일반화됐다(켜진 채 내보내도 되는 것은 출하 표의 이름뿐 — 지금은 빈 표)
        bool_constants = [name for name in dir(capabilities) if name.isupper() and isinstance(getattr(capabilities, name), bool)]
        self.assertEqual(sorted(capabilities.SWITCH_NAMES), sorted(bool_constants), "표가 소스의 참·거짓 대문자 상수와 정확히 같다(개수를 못박지 않고 이름으로 견준다 — 스위치가 늘어도 같은 규칙, UPDATE 갈래가 UPDATE_APPLY 를 더하며 8 → 계산으로 강화)")
        self.assertGreaterEqual(len(capabilities.SWITCH_NAMES), 8)
        for name in capabilities.SWITCH_NAMES:
            self.assertIsInstance(getattr(capabilities, name), bool, name)
        self.assertEqual({name for name in capabilities.SWITCH_NAMES if getattr(capabilities, name) is True}, set(pkgcommon.SHIPPED_OPEN_SWITCHES))
        self.assertEqual(pkgcommon.SHIPPED_OPEN_SWITCHES, ("NET_AI_ASSIST", "NET_TELEGRAM", "NET_NAVER_APIHUB"), "D-1179 로 켜진 채 내보내는 스위치는 셋뿐이다")

    def test_the_gate_refuses_with_the_catalog_code_and_names_the_operation(self):
        with self.assertRaises(AppError) as caught:
            capabilities.require_external_write("시험 작업")
        error = caught.exception
        self.assertEqual(error.code, "EXTERNAL_WRITE_DISABLED")
        self.assertEqual(error.slots, {"작업": "시험 작업"})
        shown = error.rendered()
        self.assertIn("시험 작업", shown.message)
        self.assertIn("꺼져", shown.message)
        self.assertEqual(shown.retry_kind, "no")

    def test_only_the_literal_true_opens_the_gate(self):
        for value in (1, "yes", "True", [1], object(), 2, "1"):
            with self.subTest(value=repr(value)[:20]), mock.patch.object(capabilities, "EXTERNAL_WRITE", value):
                self.assertFalse(capabilities.external_write_enabled())
                with self.assertRaises(AppError):
                    capabilities.require_external_write("x")
        with mock.patch.object(capabilities, "EXTERNAL_WRITE", True):
            self.assertTrue(capabilities.external_write_enabled())
            capabilities.require_external_write("x")                             # 예외 없음
        self.assertIs(capabilities.EXTERNAL_WRITE, False, "시험의 임시 켜기는 끝나면 원래대로다")

    def test_the_catalog_row_exists_with_every_column(self):
        info = CATALOG["EXTERNAL_WRITE_DISABLED"]
        self.assertTrue(info.when and info.message and info.action)
        self.assertEqual(info.slots, ("작업",))
        self.assertEqual(info.retry_kind, "no")


class NoWayToTurnItOnTest(unittest.TestCase):
    """켜는 길이 없다 — 소스에서 직접 확인한다(설정 파일·환경 변수·명령줄·화면·등록)."""

    def test_nothing_in_src_stores_to_the_constant_except_the_one_false_in_capabilities(self):
        for switch in capabilities.SWITCH_NAMES:                         # NET 설계서 E6 — 스위치 여덟 전부(예전에는 EXTERNAL_WRITE 하나)
            stores = []
            for path in src_files():
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    targets = []
                    if isinstance(node, ast.Assign):
                        targets = node.targets
                    elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
                        targets = [node.target]
                    for target in targets:
                        for item in ast.walk(target):
                            if (isinstance(item, ast.Name) and item.id == switch) or (isinstance(item, ast.Attribute) and item.attr == switch):
                                stores.append((path.relative_to(SRC).as_posix(), node.lineno, ast.unparse(node.value) if getattr(node, "value", None) is not None else ""))
            self.assertEqual(len(stores), 1, f"소스 상수에 값을 넣는 곳은 capabilities.py 한 곳뿐이다")
            self.assertEqual((stores[0][0], stores[0][2]), ("capabilities.py", "True" if switch in pkgcommon.SHIPPED_OPEN_SWITCHES else "False"), switch)

    def test_no_other_module_even_names_the_constant_and_no_code_sets_it_by_string(self):
        found = []
        names = set(capabilities.SWITCH_NAMES)                           # NET 설계서 E6 — 스위치 여덟 전부
        for path in src_files():
            if path.name == "capabilities.py":
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (isinstance(node, ast.Name) and node.id in names) or (isinstance(node, ast.Attribute) and node.attr in names) or (isinstance(node, ast.Constant) and node.value in names):          # 이름을 글자로 쓰는 길(setattr·환경 변수 이름)도 없다
                    found.append((path.relative_to(SRC).as_posix(), getattr(node, "lineno", 0)))
        self.assertEqual(found, [], "capabilities.py 밖에서는 상수 이름을 쓰지 않는다 — 부르는 것은 관문 함수뿐이다")

    def test_the_capabilities_module_reads_nothing_from_outside(self):
        text = (SRC / "capabilities.py").read_text(encoding="utf-8")
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        tree = ast.parse(text)
        body = "\n".join(ast.unparse(node) for node in tree.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)))
        for word in ("environ", "getenv", "argv", "settings", "json", "open(", "read_text", "import os", "import sys", "argparse"):
            self.assertNotIn(word, body, f"capabilities.py 는 바깥에서 값을 읽지 않는다: {word}")
        self.assertIn("EXTERNAL_WRITE = False", code)
        for switch in capabilities.SWITCH_NAMES:                         # NET 설계서 E6 — 스위치 전부, 출하 표의 셋만 True(D-1179)
            self.assertIn(f"{switch} = {'True' if switch in pkgcommon.SHIPPED_OPEN_SWITCHES else 'False'}", code, switch)

    def test_the_settings_file_has_no_field_for_it_and_still_refuses_unknown_fields(self):
        text = (SRC / "service" / "context.py").read_text(encoding="utf-8")
        for word in ("external_publish", "allow_publish", "external_write", "EXTERNAL_WRITE"):
            self.assertNotIn(word, text, word)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"schema": 1, "repo_path": "", "naver_profiles": {}, "external_publish": true}', encoding="utf-8")
            with self.assertRaises(AppError) as caught:
                Settings(path).repo_path()
            self.assertEqual(caught.exception.code, "SETTINGS_INVALID", "설정 파일에 그런 칸을 넣어도 읽지 않는다 — 켜지지 않는다")

    def test_the_command_line_has_no_switch_or_settings_command(self):
        parser = cli.build_parser()
        options, commands = set(), set()
        stack = [parser]
        while stack:
            current = stack.pop()
            for action in current._actions:
                options.update(action.option_strings)
                choices = getattr(action, "choices", None)
                if isinstance(choices, dict):
                    for name, child in choices.items():
                        commands.add(name)
                        stack.append(child)
        for word in options | commands:
            self.assertIsNone(re.search(r"(?i)external|allow|enable|switch|unlock", word), f"켜는 길처럼 보이는 명령·옵션: {word}")
        self.assertNotIn("settings", commands)

    def test_the_environment_variables_the_service_reads_are_only_the_two_locations(self):
        text = (SRC / "service" / "context.py").read_text(encoding="utf-8")
        # `CHANCEBLOG_IMAGES_DIR`·`CHANCEBLOG_PHOTO_DRAFTS_DIR`·`CREW_SHORTS_DIR` 는 크루 이미지 요청·사진 글감 요청·쇼츠 요청 폴더 자리(결정 D-1199·D-1200·D-1201)를 가리키는 자리값뿐이다 — 밖으로 내보내기·발행 같은 스위치가 아니다(네트워크·외부 쓰기 0)
        # `CHANCEBLOG_TELEGRAM_BOT_USERNAME` 은 기대 텔레그램 봇 사용자 이름(공개 이름)이다 — 설정된 경우에만 발송 전 봇 이름을 확인하고, 무엇을 여는 스위치가 아니다(2027-01-03 밤샘 00:52)
        self.assertEqual(sorted(set(re.findall(r'ENV_[A-Z_]+ = "([A-Z_]+)"', text))), ["CHANCEBLOG_DESKTOP_DATA", "CHANCEBLOG_IMAGES_DIR", "CHANCEBLOG_LOCAL_REPO", "CHANCEBLOG_PHOTO_DRAFTS_DIR", "CHANCEBLOG_TELEGRAM_BOT_USERNAME", "CREW_SHORTS_DIR"])

    def test_no_code_in_src_registers_an_adapter(self):
        """NET 설계서 E4(D-733) — 옛 단언 '`register` 호출 0' 은 '호출은 새 파일 `service/wiring.py` 한 곳뿐이고 모두 스위치를 읽는 함수의 `if` 안에 있으며 `registered_kinds()` 는 켜진 스위치에 해당하는 종류와 정확히 같다' 로 바뀌었다.
        기본 빌드(스위치 모두 꺼짐)에서는 지금과 똑같이 아무것도 꽂히지 않는다. 양쪽 방향(켜졌는데 등록 안 됨·켜지지 않았는데 등록됨)은 `test_net_zero.RegistrationFollowsSwitchesTest` 가 확인한다."""
        calls = []
        for path in src_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    name = ast.unparse(node.func)
                    if name in ("external.register", "register", "external.registered", "registered") and path.name != "external.py":
                        guarded, cursor = False, node
                        while cursor in parents:
                            cursor = parents[cursor]
                            if isinstance(cursor, ast.If) and re.search(r"capabilities\.\w+_enabled\(\)", ast.unparse(cursor.test)):
                                guarded = True
                        calls.append((path.relative_to(SRC).as_posix(), name, guarded))
        self.assertEqual(calls, [("service/wiring.py", "external.register", True)] * 6, "어댑터를 꽂는 코드는 wiring.py 의 스위치 `if` 안 여섯 줄뿐이다(D-1179 가 ai_assist·naver_apihub 두 줄을 더했다)(시험은 `external.registered` 로 꽂는다)")
        wiring.register_enabled()
        self.assertEqual(external.registered_kinds(), ("ai_assist", "naver_apihub", "telegram"), "D-1179 로 켜진 셋만 꽂힌다")

    def test_the_registry_only_knows_three_kinds_and_a_test_can_plug_one_temporarily(self):
        # 이름의 '셋' 은 옛 이름이다 — 시험 id 를 없애지 않으려고 그대로 두었다. UPDATE 갈래가 `update` 종류를 더해 지금은 넷이다(아래 단언이 계산이 아닌 손으로 적은 목록으로 견준다).
        self.assertEqual(external.KINDS, ("pages_git", "blogger", "naver_publish", "update", "telegram", "ai_assist", "naver_apihub"))
        with self.assertRaises(ValueError):
            external.register("unknown_kind", lambda **parts: None)
        with self.assertRaises(ValueError):
            external.register("pages_git", "not callable")
        wiring.register_enabled()
        marker = object()
        with external.registered(external.KIND_PAGES_GIT, lambda **parts: marker):
            self.assertEqual(external.registered_kinds(), ("ai_assist", "naver_apihub", "pages_git", "telegram"))
            self.assertIs(external.pages_backend(), marker)
        self.assertEqual(external.registered_kinds(), ("ai_assist", "naver_apihub", "telegram"))
        self.assertIsInstance(external.pages_backend(), external.LocalOnlyBackend)


class EntryPointGateTest(unittest.TestCase):
    def test_every_entry_point_passes_the_gate_as_its_first_statement(self):
        for rel, name in ENTRY_POINTS + PUBPR_ENTRY_POINTS:
            with self.subTest(entry=f"{rel}:{name}"):
                body = statements(function_node(parse(rel), name))
                self.assertTrue(body and is_gate_call(body[0]), f"{rel}:{name} 의 첫 문장이 관문이 아니다 — {ast.unparse(body[0])[:70] if body else '(비었다)'}")

    def test_every_blogger_draft_entry_point_passes_the_blogger_gate_first(self):
        """D-1176 — 초안 저장 셋의 첫 문장은 Blogger 관문 하나이고 전역 외부 쓰기 관문은 부르지 않는다(앱 토글이 전역을 열지 않게)."""
        for rel, name in BLOGGER_DRAFT_GATES:
            with self.subTest(entry=f"{rel}:{name}"):
                body = statements(function_node(parse(rel), name))
                first = ast.unparse(body[0])
                self.assertTrue(first.startswith("capabilities.require_net(") and ("'blogger_draft'" in first or "USE_DRAFT" in first), first[:80])
                self.assertFalse(any("require_external_write" in ast.unparse(node) for node in body), "초안 저장은 전역 관문을 부르지 않는다")

    def test_every_pubpr_entry_point_passes_the_narrow_gate_as_its_second_statement(self):
        """PUBPR 이 더한 진입점은 첫 문장이 옛 관문, 둘째 문장이 `require_net("pages_branch", …)` 다(`run_pages_publish` 만 확인(`require_confirmation`) 다음인 셋째 문장). 그래서 `EXTERNAL_WRITE` 만 켠 채로는 아무것도 하지 않는다."""
        for rel, name in PUBPR_ENTRY_POINTS:
            with self.subTest(entry=f"{rel}:{name}"):
                body = statements(function_node(parse(rel), name))
                self.assertTrue(len(body) > 1 and is_branch_gate_call(body[1]), f"{rel}:{name} 의 둘째 문장이 좁은 관문이 아니다 — {ast.unparse(body[1])[:80] if len(body) > 1 else '(없다)'}")
        body = statements(function_node(parse("service/pages_flow.py"), "run_pages_publish"))
        self.assertTrue(is_gate_call(body[0]) and ast.unparse(body[1].value.func) == "require_confirmation" and is_branch_gate_call(body[2]), "올리기: 관문 → 확인 → 좁은 관문")

    def test_the_git_runner_asks_for_the_narrow_gate_before_any_network_command_and_the_old_main_pushing_names_are_gone(self):
        """네트워크 명령은 `run_git` 한 곳에서 인자 표(`network_shape`)를 지난 뒤 좁은 관문을 한 번 더 지난다. main 으로 올리던 `push_commit`·`publish_post` 는 어디에도 없다."""
        run_git = function_node(parse("publish/gitrepo.py"), "run_git")
        text = ast.unparse(run_git)
        self.assertLess(text.index("network_shape(args)"), text.index("require_net('pages_branch'"), "인자 표가 먼저, 좁은 관문이 그다음")
        self.assertLess(text.index("require_net('pages_branch'"), text.index("run_command("), "하위 프로세스를 띄우기 전에")
        for path in src_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            names = {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
            self.assertFalse(names & {"push_commit", "publish_post", "_rebase", "PushInfo"}, path.name)

    def test_the_two_online_entry_points_pass_the_gate_first_inside_their_online_branch(self):
        for rel, name in CONDITIONAL_ENTRY_POINTS:
            with self.subTest(entry=f"{rel}:{name}"):
                body = statements(function_node(parse(rel), name))
                first = body[0]
                self.assertIsInstance(first, ast.If)
                self.assertIn("online", ast.unparse(first.test))
                self.assertTrue(is_gate_call(first.body[0]), ast.unparse(first.body[0])[:70])

    def test_the_publish_flow_gate_comes_before_the_confirmation_and_before_any_store_or_git_use(self):
        for name in ("run_pages_publish", "cancel_pages_publish"):
            body = statements(function_node(parse("service/pages_flow.py"), name))
            self.assertTrue(is_gate_call(body[0]))
            self.assertEqual(ast.unparse(body[1].value.func), "require_confirmation", name)

    def test_the_only_subprocess_launcher_is_the_gated_run_command(self):
        launches = []
        for path in src_files():
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and ast.unparse(node.func) in ("subprocess.Popen", "subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output", "subprocess.getoutput", "subprocess.getstatusoutput", "os.system", "os.popen"):
                    launches.append((path.relative_to(SRC).as_posix(), ast.unparse(node.func)))
        self.assertEqual(sorted(launches), [("publish/gitrepo.py", "subprocess.Popen"), ("publish/gitrepo.py", "subprocess.run"), ("ui/ocr_adapter.py", "subprocess.Popen"), ("ui/ocr_adapter.py", "subprocess.run"), ("update/apply.py", "subprocess.Popen")],
                         "하위 프로세스를 띄우는 곳은 gitrepo.py 의 run_command(외부 쓰기 관문 안)와 시간 초과 때 그 자식을 끄는 taskkill, 글자 읽기 작업자(이 PC 안 계산, LOCAL_OCR 관문 안 — 결정 D-512)와 그 트리를 끄는 taskkill, 그리고 검증된 설치 도구(Inno Setup)를 끊어서 띄우는 update/apply.py 의 launch_setup(UPDATE_APPLY 관문 안 — 결정 D-850 이상) 뿐이다")
        adapter = parse("ui/ocr_adapter.py")
        launch = statements(function_node(adapter, "OcrAdapter._launch"))
        self.assertEqual(ast.unparse(launch[0].value.func), "capabilities.require_local_ocr", "글자 읽기 작업자를 띄우는 함수의 첫 문장은 LOCAL_OCR 관문이다")
        setup_launch = statements(function_node(parse("update/apply.py"), "launch_setup"))
        self.assertEqual(ast.unparse(setup_launch[0].value.func), "capabilities.require_update_apply", "설치 도구를 띄우는 함수의 첫 문장은 UPDATE_APPLY 관문이다")
        self.assertIn("taskkill", ast.unparse(function_node(adapter, "kill_tree")))
        tree = parse("publish/gitrepo.py")
        for node in ast.walk(function_node(tree, "run_command")):
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "subprocess.Popen":
                break
        else:
            self.fail("run_command 안에 Popen 이 있어야 한다")
        kill_tree = ast.unparse(function_node(tree, "_kill_tree"))
        self.assertIn("taskkill", kill_tree)


def gate_callers():
    """소스 전체에서 외부 쓰기 관문(`require_external_write`)을 **부르는** 함수들 `(파일, 한정 이름)` — `capabilities.py`(관문을 정의하는 곳)는 뺀다. 클래스 안 메서드는 `클래스.메서드` 로 센다."""
    found = set()
    for path in src_files():
        rel = path.relative_to(SRC).as_posix()
        if rel == "capabilities.py":
            continue
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            owners = []
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                owners = [(node.name, node)]
            elif isinstance(node, ast.ClassDef):
                owners = [(f"{node.name}.{member.name}", member) for member in node.body if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))]
            for name, owner in owners:
                if any(isinstance(call, ast.Call) and ast.unparse(call.func) in GATE_NAMES for call in ast.walk(owner)):
                    found.add((rel, name))
    return found


def listed_entry_points():
    """진입점 표 — 이름이 `ENTRY_POINTS` 로 끝나는 이 파일의 표 모두(조건부 표 포함). 갈래마다 자기 표(예: 따로 만든 `…_ENTRY_POINTS`)를 더해도 합쳐서 본다."""
    found = []
    for name, value in sorted(globals().items()):
        if name.endswith("ENTRY_POINTS") and isinstance(value, tuple):
            found += [tuple(item) for item in value]
    return found


class EntryPointTableIsCompleteTest(unittest.TestCase):
    """재작업 1 참고(안전 검증 S 의 S-M14) — 위 표는 '표에 적힌 곳이 관문을 가졌는지' 만 보고 '관문을 가진 곳이 표에 다 있는지' 는 보지 않아서 표의 줄을 지워도 시험이 빨개지지 않았다.
    이제 소스에서 관문을 부르는 함수를 모두 찾아 표(조건부 둘 포함)와 **정확히 같음**을 본다 — 새 진입점은 표에 올려야 하고 표의 줄을 지우면 빨개진다."""

    def test_every_function_that_calls_the_gate_is_in_the_table_and_the_table_has_nothing_else(self):
        self.assertEqual(sorted(gate_callers()), sorted(set(listed_entry_points())),
                         "외부 쓰기 관문을 부르는 함수가 진입점 표와 다르다 — 새 진입점은 `ENTRY_POINTS` 에 올리고(첫 문장이 관문이어야 한다) 낡은 줄은 지운다")

    def test_the_tables_have_no_duplicate_rows_and_do_not_overlap_each_other(self):
        rows = listed_entry_points()
        self.assertEqual(len(rows), len(set(rows)), "같은 줄이 표에 두 번 있거나 두 표에 걸쳐 있다")
        self.assertTrue(set(ENTRY_POINTS) <= set(rows) and set(CONDITIONAL_ENTRY_POINTS) <= set(rows))

    def test_the_finder_would_see_a_new_gated_function_and_a_method(self):
        """대조 — 찾는 함수가 헛돌지 않는다: 합성 소스에서 같은 방식으로 찾아 본다."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "m.py").write_text("from . import capabilities\n\n\ndef writes():\n    capabilities.require_external_write('x')\n\n\nclass Box:\n    def push(self):\n        if True:\n            capabilities.require_external_write('y')\n\n    def other(self):\n        return 1\n\n\ndef quiet():\n    return capabilities.require_net('a', 'b')\n", encoding="utf-8")
            with mock.patch.object(sys.modules[__name__], "SRC", root):
                self.assertEqual(sorted(gate_callers()), [("m.py", "Box.push"), ("m.py", "writes")])


class RefusalWithoutOutgoingCallsTest(unittest.TestCase):
    """꺼진 채 불러 보면 하위 프로세스·소켓·HTTP 를 한 번도 부르기 전에 거절한다 — 가짜 backend·가짜 git 도 한 번도 불리지 않는다."""

    def setUp(self):
        self.assertIs(capabilities.EXTERNAL_WRITE, False, "이 시험은 관문을 켜지 않은 그대로 돈다")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.backend = ss.FakeBackend()
        self.ctx = ss.make_ctx(self.tmp, backend=self.backend)
        self.project_id = ss.make_approved(self.ctx)
        self.backend.calls.clear()
        self.post = PagesPost(ss.KO_PATH, ss.ko_text(), "경제·일", "ko")
        self.spy_calls = []

        def spy_git(cwd, args, timeout=0, input_bytes=None):
            self.spy_calls.append(list(args))
            return gitrepo.GitResult(0, "", "")

        self.spy_git = spy_git

    def refused(self, label, call):
        with og.Tripwire() as wire:
            with self.assertRaises(AppError, msg=label) as caught:
                call()
        self.assertEqual(caught.exception.code, "EXTERNAL_WRITE_DISABLED", label)
        self.assertEqual(wire.calls, [], f"{label}: 하위 프로세스·소켓·HTTP 호출이 일어났다")

    def test_the_low_level_git_and_publish_modules_refuse_before_any_outgoing_call(self):
        repo = self.tmp / "chanceblog"
        info = pages.CommitInfo(ss.KO_PATH, "c" * 40, "b" * 40)
        cases = {
            "run_command": lambda: gitrepo.run_command(["git", "--version"]),
            "run_git": lambda: gitrepo.run_git(self.tmp, ["--version"]),
            "run_git(fetch)": lambda: gitrepo.run_git(self.tmp, ["fetch", "origin"]),
            "run_git(push)": lambda: gitrepo.run_git(self.tmp, ["push", "origin", "main"]),
            "sync_latest": lambda: gitrepo.sync_latest(repo, self.spy_git),
            "check_push_access": lambda: gitrepo.check_push_access(repo, self.spy_git),
            "commit_post": lambda: pages.commit_post(repo, self.post, git=self.spy_git),
            "discard_commit": lambda: pages.discard_commit(repo, info, git=self.spy_git),
            "check_deployed": lambda: deploy.check_deployed(repo, self.post.path, self.post.text),
            # PUBPR — 새 가지에 올리는 길의 저수준 함수도 꺼진 채에는 하위 프로세스를 한 번도 띄우지 않는다
            "fetch_main": lambda: gitrepo.fetch_main(repo, self.spy_git),
            "remote_branch_tip": lambda: gitrepo.remote_branch_tip(repo, "desktop/post-20261102-103012-3bf91f62", self.spy_git),
            "build_branch_commit": lambda: pages.build_branch_commit(repo, self.post, git=self.spy_git),
            "push_branch": lambda: pages.push_branch(repo, pages.BranchCommit(self.post.path, "desktop/post-20261102-103012-3bf91f62", "c" * 40, "b" * 40), self.post, git=self.spy_git),
            "post_on_main": lambda: pages.post_on_main(repo, self.post, git=self.spy_git),
            "branch_on_remote": lambda: pages.branch_on_remote(repo, "desktop/post-20261102-103012-3bf91f62", git=self.spy_git),
        }
        for label, call in cases.items():
            with self.subTest(label=label):
                self.refused(label, call)
        self.assertEqual(self.spy_calls, [], "가짜 git 도 한 번도 불리지 않았다")

    def test_the_publish_flow_refuses_before_it_touches_the_store_or_the_backend(self):
        cases = {
            "plan_pages_publish": lambda: pages_flow.plan_pages_publish(self.ctx, self.project_id),
            "preview_publish": lambda: pages_flow.preview_publish(self.ctx, self.project_id),
            "run_pages_publish": lambda: pages_flow.run_pages_publish(self.ctx, self.project_id, confirmed=True),
            "run_pages_publish(no wait)": lambda: pages_flow.run_pages_publish(self.ctx, self.project_id, confirmed=True, wait=False),
            "check_pages_deploy": lambda: pages_flow.check_pages_deploy(self.ctx, self.project_id),
            "cancel_pages_publish": lambda: pages_flow.cancel_pages_publish(self.ctx, self.project_id, confirmed=True),
            "merge_check_pages": lambda: pages_flow.merge_check_pages(self.ctx, self.project_id),
            "abandon_pages_publish": lambda: pages_flow.abandon_pages_publish(self.ctx, self.project_id, confirmed=True),
        }
        for label, call in cases.items():
            with self.subTest(label=label):
                self.refused(label, call)
        self.assertEqual(self.backend.calls, [], "가짜 backend 는 한 번도 불리지 않았다(승인·확인이 모두 있어도)")
        self.assertEqual(ss.status_of(self.ctx, self.project_id), "APPROVED", "글의 상태도 그대로다")

    def test_a_git_backend_refuses_its_write_and_network_methods_before_calling_git(self):
        backend = GitBranchBackend(git=self.spy_git, expected_origin=ss.LOCAL_ORIGIN)
        info = pages.CommitInfo(ss.KO_PATH, "c" * 40, "b" * 40)
        built = pages.BranchCommit(ss.KO_PATH, "desktop/post-20261102-103012-3bf91f62", "c" * 40, "b" * 40)
        repo = self.tmp / "chanceblog"
        cases = {"check_push_access": lambda: backend.check_push_access(repo), "build_branch_commit": lambda: backend.build_branch_commit(repo, self.post, "제목"),
                 "push_branch": lambda: backend.push_branch(repo, built, self.post), "branch_on_remote": lambda: backend.branch_on_remote(repo, built.branch),
                 "post_on_main": lambda: backend.post_on_main(repo, self.post), "discard": lambda: backend.discard(repo, info), "check_deployed": lambda: backend.check_deployed(repo, self.post, ss.NOW, 1, 1)}
        for label, call in cases.items():
            with self.subTest(label=label):
                self.refused(label, call)
        self.assertEqual(self.spy_calls, [])

    def test_the_command_line_commands_refuse_whatever_the_flags_say(self):
        argvs = (["publish-pages", self.project_id], ["publish-pages", self.project_id, "--yes"], ["publish-pages", self.project_id, "--yes", "--no-wait"],
                 ["publish-pages", self.project_id, "--cancel", "--yes"], ["check-deploy", self.project_id], ["doctor", "--online"], ["merge-check", self.project_id], ["abandon", self.project_id, "--yes"])
        for argv in argvs:
            with self.subTest(argv=" ".join(argv[:1] + argv[2:])), og.Tripwire() as wire:
                out, err = io.StringIO(), io.StringIO()
                code = cli.main(argv, out=out, err=err, ctx=self.ctx, env={})
                self.assertEqual(code, 1)
                self.assertIn("EXTERNAL_WRITE_DISABLED", err.getvalue())
                self.assertEqual(out.getvalue(), "")
                self.assertEqual(wire.calls, [])
        self.assertEqual(self.backend.calls, [])


class DefaultsTest(unittest.TestCase):
    def test_context_defaults_refuse_git_and_make_a_local_only_backend(self):
        self.assertIs(Context.__dataclass_fields__["git"].default, external.refusing_git)
        with tempfile.TemporaryDirectory() as tmp:
            ctx = make_context(data_dir=str(Path(tmp) / "data"), env={})
            self.assertIs(ctx.git, external.refusing_git)
            self.assertIsInstance(ctx.backend, external.LocalOnlyBackend)
            self.assertIs(ctx.backend.git, external.refusing_git)
            with og.Tripwire() as wire:
                with self.assertRaises(AppError) as caught:
                    ctx.git(tmp, ["rev-parse", "HEAD"])
            self.assertEqual((caught.exception.code, wire.calls), ("EXTERNAL_WRITE_DISABLED", []))

    def test_the_context_module_no_longer_names_the_real_git_runner(self):
        text = (SRC / "service" / "context.py").read_text(encoding="utf-8")
        self.assertNotIn("run_git", text, "Context 가 기본으로 실제 git 실행기를 참조하지 않는다")
        self.assertNotIn("GitPagesBackend", text)

    def test_the_local_only_backend_answers_what_it_can_from_files_and_refuses_the_rest(self):
        backend = external.LocalOnlyBackend()
        repo = Path("not-used")
        post = PagesPost(ss.KO_PATH, ss.ko_text(), "경제·일", "ko")
        self.assertIsNone(backend.unpushed_count(repo))
        self.assertEqual(backend.unpushed_made_by_app(repo), 0)
        self.assertFalse(backend.on_remote(repo, ss.KO_PATH))
        self.assertFalse(backend.post_in_head(repo, ss.KO_PATH))
        self.assertIsNone(backend.orphan_commit(repo, "x", "경제·일", "ko"))
        self.assertIsNone(backend.progress)
        for label, call in {"head_commit": lambda: backend.head_commit(repo), "current_commit": lambda: backend.current_commit(repo, ss.KO_PATH), "check_push_access": lambda: backend.check_push_access(repo),
                            "build_branch_commit": lambda: backend.build_branch_commit(repo, post, "제목"), "push_branch": lambda: backend.push_branch(repo, None, post),
                            "branch_on_remote": lambda: backend.branch_on_remote(repo, "desktop/post-20261102-103012-3bf91f62"), "post_on_main": lambda: backend.post_on_main(repo, post),
                            "discard": lambda: backend.discard(repo, None), "check_deployed": lambda: backend.check_deployed(repo, post, ss.NOW, 1, 1)}.items():
            with self.subTest(label=label), self.assertRaises(AppError) as caught:
                call()
            self.assertEqual(caught.exception.code, "EXTERNAL_WRITE_DISABLED")

    def test_the_local_only_backend_scans_the_posts_folder_without_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "_posts" / "경제·일").mkdir(parents=True)
            text = ss.ko_text()
            (repo / ss.KO_PATH).write_text(text, encoding="utf-8", newline="\n")
            (repo / "_posts" / "다른분야").mkdir()
            (repo / "_posts" / "다른분야" / "2026-11-02-KR-103012.markdown").write_text("다른 글", encoding="utf-8")
            backend = external.LocalOnlyBackend()
            post = PagesPost(ss.KO_PATH, text, "경제·일", "ko")
            with og.Tripwire() as wire:
                self.assertEqual(backend.duplicates(repo, post), ["_posts/경제·일/2026-11-02-KR-103012.md", "_posts/다른분야/2026-11-02-KR-103012.markdown"])
                self.assertEqual(backend.same_content(repo, text), [ss.KO_PATH])
                self.assertEqual(backend.same_content(repo, text + "다름"), [])
            self.assertEqual(wire.calls, [])


class InspectFolderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "chanceblog"
        (self.root / ".git").mkdir(parents=True)

    def write(self, config=None, head="ref: refs/heads/main\n"):
        if config is not None:
            (self.root / ".git" / "config").write_text(config, encoding="utf-8")
        if head is not None:
            (self.root / ".git" / "HEAD").write_text(head, encoding="utf-8")

    GOOD = '[core]\n\tbare = false\n[remote "origin"]\n\turl = https://github.com/shine88pc/chanceblog.git\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n[branch "main"]\n\tremote = origin\n'

    def test_a_proper_checkout_is_read_from_files_only(self):
        self.write(self.GOOD)
        with og.Tripwire() as wire:
            info = external.inspect_folder(self.root)
        self.assertEqual((info.branch, info.origin, info.head), ("main", "https://github.com/shine88pc/chanceblog.git", ""))
        self.assertEqual(wire.calls, [])

    def test_credentials_in_the_origin_address_are_hidden_in_the_result(self):
        self.write(self.GOOD.replace("https://github.com/", "https://user:pw12345@github.com/"))
        info = external.inspect_folder(self.root)
        sec.assert_no_secret(self, "pw12345", info.origin, "연결 결과의 origin")
        self.assertIn("***@", info.origin)

    def test_the_wrong_origin_the_missing_origin_and_the_second_wrong_url_are_refused(self):
        cases = {"다른 저장소": self.GOOD.replace("shine88pc/chanceblog", "someone/else"), "origin 없음": "[core]\n\tbare = false\n",
                 "올리는 주소만 다름": self.GOOD.replace("\tfetch = ", "\tpushurl = https://github.com/someone/else.git\n\tfetch = "), "다른 호스트": self.GOOD.replace("github.com", "example.test")}
        for label, config in cases.items():
            with self.subTest(label=label):
                self.write(config)
                with self.assertRaises(AppError) as caught:
                    external.inspect_folder(self.root)
                self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")

    def test_a_branch_other_than_main_and_a_detached_head_are_refused_with_the_branch_name(self):
        self.write(self.GOOD, head="ref: refs/heads/work\n")
        with self.assertRaises(AppError) as caught:
            external.inspect_folder(self.root)
        self.assertEqual((caught.exception.code, caught.exception.slots), ("PAGES_LOCAL_REPO_NOT_MAIN", {"브랜치": "work"}))
        self.write(self.GOOD, head="0123456789012345678901234567890123456789\n")
        with self.assertRaises(AppError) as caught:
            external.inspect_folder(self.root)
        self.assertEqual((caught.exception.code, caught.exception.slots), ("PAGES_LOCAL_REPO_NOT_MAIN", {"브랜치": "(분리된 HEAD)"}))

    def test_missing_folders_unset_paths_a_git_file_and_unreadable_config_are_refused(self):
        for label, path in (("지정 안 함", None), ("빈 글", "  "), ("없는 폴더", self.root.parent / "nope")):
            with self.subTest(label=label), self.assertRaises(AppError) as caught:
                external.inspect_folder(path)
            self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")
        other = self.root.parent / "worktree"
        other.mkdir()
        (other / ".git").write_text("gitdir: ../elsewhere\n", encoding="utf-8")
        with self.assertRaises(AppError) as caught:
            external.inspect_folder(other)
        self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")
        self.write(None)                                                                      # .git 은 있는데 config 가 없다
        with self.assertRaises(AppError) as caught:
            external.inspect_folder(self.root)
        self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")

    def test_the_origin_reader_handles_quotes_comments_other_sections_and_case(self):
        text = '[REMOTE "origin"]\n  URL = "https://github.com/shine88pc/chanceblog"\n[remote "upstream"]\n\turl = https://example.test/x.git\n[remote "origin"]\n\tpushurl = git@github.com:shine88pc/chanceblog.git\n'
        self.assertEqual(external._origin_urls(text), ["https://github.com/shine88pc/chanceblog", "git@github.com:shine88pc/chanceblog.git"])
        self.assertEqual(external._origin_urls("[core]\nurl = x\n"), [])


class DoctorAndConnectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.ctx = make_context(data_dir=str(self.tmp / "data"), env={})

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with og.Tripwire() as wire:
            code = cli.main(list(argv), out=out, err=err, ctx=self.ctx, env={})
        self.assertEqual(wire.calls, [], f"{argv}: 바깥으로 나가는 호출이 일어났다")
        return code, out.getvalue(), err.getvalue()

    def test_doctor_says_the_external_write_is_off_and_skips_git(self):
        code, out, err = self.run_main("doctor")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("[정상] 외부 게시 — 꺼져 있어요", out)
        self.assertIn("[건너뜀] git — 이 시험 버전은 git 을 쓰지 않아요", out)
        self.assertIn("올리기 권한 — 점검하지 않았습니다", out)
        self.assertNotIn("doctor --online", out, "이 빌드는 글을 올리지 않으므로 거절되는 `doctor --online` 을 권하지 않는다(PCSEC1V D7)")
        self.assertIn("이 시험 버전은 글을 GitHub 에 올리지 않아요", out)

    def test_the_keys_purposes_note_for_github_says_nothing_is_published_while_the_gate_is_closed(self):
        """PCSEC1V D7: `keys purposes` 의 GitHub 안내가 'Git 로그인을 쓴다·터미널에서 git push 를 한다' 였다 — 이 빌드는 글을 올리지 않으므로 사실대로 말한다."""
        code, out, err = self.run_main("keys", "purposes")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(connections.GITHUB_OFF_NOTE, out)
        for stale in ("git push", "Git 자격 증명 관리자)을 씁니다", "터미널에서"):
            self.assertNotIn(stale, out)
        code, out, err = self.run_main("--json", "keys", "purposes")                       # `--json` 도 같은 문장이다(화면이 읽는 형태)
        self.assertEqual((code, err), (0, ""), out)
        purposes = {item["purpose"]: item for item in json.loads(out)["data"]["purposes"]}
        self.assertEqual(purposes["github_repo"]["note"], connections.GITHUB_OFF_NOTE)
        self.assertNotIn("git push", out)

    def test_the_old_note_comes_back_only_when_a_test_opens_the_gate_and_the_other_purposes_keep_theirs(self):
        spec = connections.PURPOSES["github_repo"]
        self.assertEqual(connections.purpose_note(spec), connections.GITHUB_OFF_NOTE)
        with mock.patch.object(capabilities, "EXTERNAL_WRITE", True):
            self.assertEqual(connections.purpose_note(spec), spec.note)
            self.assertIn("Git 로그인", connections.purpose_note(spec))
        self.assertLessEqual(len(connections.GITHUB_OFF_NOTE), 160, "오류 문구 칸을 넘지 않는다")
        for other in connections.PURPOSES.values():
            if other.key != "github_repo":
                self.assertEqual(connections.purpose_note(other), other.note)
        with self.assertRaises(AppError) as caught:
            connections.add_entry(self.ctx, "github_repo", name="x", fields={})
        self.assertEqual(caught.exception.slots["이유"], connections.GITHUB_OFF_NOTE)

    def test_the_doctor_check_turns_into_a_warning_when_a_test_opens_the_gate(self):
        with mock.patch.object(capabilities, "EXTERNAL_WRITE", True):
            check = doctor._check_external_write()
        self.assertEqual(check.status, "warn")
        self.assertIn("켜져 있습니다", check.message)

    def test_connect_reads_files_only_and_says_nothing_is_published(self):
        repo = self.tmp / "chanceblog"
        (repo / ".git").mkdir(parents=True)
        (repo / ".git" / "config").write_text(InspectFolderTest.GOOD, encoding="utf-8")
        (repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        code, out, err = self.run_main("connect", str(repo))
        self.assertEqual((code, err), (0, ""), err)
        self.assertIn("연결했습니다", out)
        self.assertIn("이 시험 버전은 글을 올리지 않습니다", out)
        self.assertNotIn("doctor --online", out)
        self.assertEqual(self.ctx.settings.repo_path(), str(repo))

    def test_connect_refuses_a_folder_that_is_not_the_chanceblog_checkout(self):
        folder = self.tmp / "plain"
        folder.mkdir()
        code, out, err = self.run_main("connect", str(folder))
        self.assertEqual(code, 1)
        self.assertIn("PAGES_LOCAL_REPO_INVALID", err)
        self.assertFalse(self.ctx.workspace.settings_path.exists(), "거절하면 설정을 바꾸지 않는다")

    def test_preview_of_a_pages_post_still_works_without_git(self):
        repo = self.tmp / "chanceblog"
        (repo / ".git").mkdir(parents=True)
        (repo / ".git" / "config").write_text(InspectFolderTest.GOOD, encoding="utf-8")
        (repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (repo / "_config.yml").write_text(ss.CONFIG, encoding="utf-8")
        self.assertEqual(self.run_main("connect", str(repo))[0], 0)
        code, out, err = self.run_main("new", "--title", "미리 보기 글", "--text", ss.ko_text())
        self.assertEqual((code, err), (0, ""), err)
        project_id = projects.list_projects(self.ctx)[0].project_id
        code, out, err = self.run_main("preview", project_id, "--platform", "pages", "--category", "경제·일", "--lang", "ko", "--image-url", "https://images.example.invalid/a.jpg")
        self.assertEqual((code, err), (0, ""), err)
        self.assertIn("공개 주소", out)


if __name__ == "__main__":
    unittest.main()
