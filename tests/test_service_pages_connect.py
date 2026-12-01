"""새 서비스 조각 `service/pages_connect.py` — 폴더 연결·연결 해제·올리기 권한 점검·연결 읽기(UI1C-PAGES B1, 결정 D-921·D-922, 설계서 UI1C 6-4 의 `PagesConnectServiceTest`·`CheckAccessGateOrderTest`).

진짜 git 과 로컬 bare 저장소(`GitSandbox`)만 쓰고 네트워크·진짜 GitHub 는 한 번도 쓰지 않는다. 스위치는 시험에서만 임시로 연다.
지키는 것: ① 공개 함수는 정확히 넷 ② `read_connection` 은 모든 스위치를 켠 채로도 하위 프로세스·접속 0 이고 폴더 글의 모양이 나쁘면 폴더를 **열기 전에** 거절한다(`inspect_folder` 가 불리지 않는다)
③ 연결은 올바른 저장소·main 가지만, 연결 해제는 설정의 폴더 한 칸만 ④ `check_access` 는 첫 문장이 외부 쓰기 관문·둘째 문장이 좁은 관문이고 실제로는 아무것도 올리지 않는다
⑤ 모양 판정은 `backup_flow._repo_path_problem` 과 **같은 함수**다(규칙을 다시 적지 않았다 — 같은 표본에서 같은 답).
"""
import ast
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402
from test_service_pages_git import GitBase  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import backup_flow, external, pages_connect  # noqa: E402

SERVICE = HERE.parent / "src" / "chanceblog_desktop" / "service"
BS = chr(92)
HOST = "server.example.invalid"


def setUpModule():
    ss.external_write_on()


def tearDownModule():
    ss.external_write_off()


def parsed():
    return ast.parse((SERVICE / "pages_connect.py").read_text(encoding="utf-8"))


def raises(test, code, callable_, *args, **kwargs):
    with test.assertRaises(AppError) as caught:
        callable_(*args, **kwargs)
    test.assertEqual(caught.exception.code, code, caught.exception.detail)
    return caught.exception


BAD_SHAPES = {"network": (BS * 2 + HOST + BS + "share", "//" + HOST + "/share", BS + "??" + BS + "UNC" + BS + HOST + BS + "share", BS * 2 + "?" + BS + "C:" + BS + "x", BS * 2 + "." + BS + "C:", "/./??/UNC/" + HOST + "/share"),
             "url": ("https://" + HOST + "/x",), "control": ("C:" + BS + "x" + chr(10) + "y", "C:" + BS + chr(0) + "y"), "length": ("C:" + BS + "a" * 1100,)}
GOOD_SHAPES = ("C:" + BS + "Users" + BS + "me" + BS + "chanceblog", "D:/work/chanceblog", "relative/chanceblog", "/home/me/chanceblog")


class PagesConnectShapeTest(unittest.TestCase):
    """소스 모양 — 공개 함수 넷·규칙을 베끼지 않음·가져오기 시점."""

    def test_the_module_has_exactly_four_public_functions(self):
        names = sorted(node.name for node in parsed().body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"))
        self.assertEqual(names, ["check_access", "connect_folder", "disconnect_folder", "read_connection"])
        self.assertEqual(sorted(pages_connect.__all__), sorted(names + ["AccessReport", "Connection", "Disconnected", "FolderRejected"]))

    def test_the_folder_shape_rule_is_borrowed_late_and_never_copied(self):
        tree = parsed()
        defined = {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
        self.assertFalse(defined & {"_plain_local_shape", "_opened_text", "_repo_path_problem", "_DRIVE_ABSOLUTE", "_NT_NAMESPACE"}, "규칙을 이 파일에 다시 적지 않는다")
        top = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        for node in top:
            names = [alias.name for alias in node.names] + [getattr(node, "module", None) or ""]
            self.assertFalse(any("backup_flow" in name for name in names), "모양 검사는 함수 안에서 늦게 가져온다")
        inner = [node for function in tree.body if isinstance(function, ast.FunctionDef) for node in ast.walk(function) if isinstance(node, ast.ImportFrom) and node.module == "backup_flow"]
        self.assertEqual(len(inner), 1)
        self.assertEqual([alias.name for alias in inner[0].names], ["_repo_path_problem"])

    def test_the_module_imports_no_connection_part_and_names_no_switch_constant(self):
        tree = parsed()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for name in [alias.name for alias in node.names] + [getattr(node, "module", None) or ""]:
                    self.assertNotIn(name.split(".")[0], {"socket", "subprocess", "ssl", "urllib", "http", "requests", "webbrowser", "ctypes"}, name)
        used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertFalse(used & set(capabilities.SWITCH_NAMES))


class CheckAccessGateOrderTest(unittest.TestCase):
    """`check_access` 만 관문을 부르고 첫 문장이 외부 쓰기 관문·둘째 문장이 좁은 관문이다(F-25 — 진입점 표 `UI1C_ENTRY_POINTS`)."""

    def test_check_access_runs_the_external_write_gate_first_and_the_narrow_gate_second(self):
        function = next(node for node in parsed().body if isinstance(node, ast.FunctionDef) and node.name == "check_access")
        body = [node for node in function.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]
        calls = [ast.unparse(node.value.func) for node in body[:2] if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)]
        self.assertEqual(calls, ["capabilities.require_external_write", "capabilities.require_net"])
        self.assertEqual([ast.unparse(arg) for arg in body[1].value.args][:1], ["'pages_branch'"])

    def test_only_check_access_calls_a_gate_and_the_other_three_do_not(self):
        tree = parsed()
        for function in (node for node in tree.body if isinstance(node, ast.FunctionDef)):
            gates = [node for node in ast.walk(function) if isinstance(node, ast.Call) and ast.unparse(node.func).startswith("capabilities.require")]
            self.assertEqual(bool(gates), function.name == "check_access", function.name)

    def test_the_gate_table_lists_the_one_gated_function_the_module_adds(self):
        import test_external_write_gate as gate
        self.assertEqual(gate.UI1C_ENTRY_POINTS, (("service/pages_connect.py", "check_access"),))
        self.assertIn(("service/pages_connect.py", "check_access"), gate.listed_entry_points())


class FolderShapeBase(GitBase):
    """GitSandbox 위의 시험 — 설정 칸에 연결한 폴더가 들어 있고 스위치는 켜져 있다."""

    def settings_bytes(self):
        path = self.ctx.workspace.settings_path
        return path.read_bytes() if path.exists() else b""

    def repo_state(self):
        git_dir = self.work / ".git"
        return {"refs": ss.git(self.work, "for-each-ref", "--format=%(refname) %(objectname)"), "head": (git_dir / "HEAD").read_bytes(), "config": (git_dir / "config").read_bytes(), "origin_main": self.remote_main(),
                "branches": self.remote_branches()}


class PagesConnectServiceTest(FolderShapeBase):
    """연결 서비스 넷을 이어서 — 폴더 연결 → 읽기 → 올리기 권한 확인 → 연결 끊기(설계서 6-4 의 한 장면)."""

    def test_connect_then_read_then_check_then_disconnect_leaves_the_repository_and_the_remote_untouched(self):
        self.ctx.settings.clear_repo_path()
        before = self.repo_state()
        self.assertIsNone(pages_connect.read_connection(self.ctx))
        connected = pages_connect.connect_folder(self.ctx, str(self.work))
        found = pages_connect.read_connection(self.ctx)
        self.assertEqual((found.folder, found.branch, found.by_environment), (connected.folder, connected.branch, connected.by_environment),
                         "폴더·가지는 두 길(진짜 git 으로 읽기·파일로 읽기)이 같다 — 올리는 곳 글(origin)은 로컬 윈도 경로일 때만 git 설정 파일의 역슬래시 겹침 때문에 다르게 읽히므로 따로 견주지 않는다")
        self.assertTrue(pages_connect.check_access(self.ctx).ok)
        self.assertEqual(self.repo_state(), before, "연결·읽기·권한 확인은 저장소와 원격을 한 글자도 바꾸지 않는다")
        self.assertTrue(pages_connect.disconnect_folder(self.ctx).cleared)
        self.assertIsNone(pages_connect.read_connection(self.ctx))
        self.assertEqual(self.repo_state(), before)


class ReadConnectionTest(FolderShapeBase):
    def test_a_connected_sandbox_reads_as_connected_with_the_branch_and_a_masked_origin(self):
        found = pages_connect.read_connection(self.ctx)
        self.assertEqual((found.folder, found.branch, found.by_environment), (str(self.work), "main", False))
        self.assertIn("origin.git", found.origin)
        self.assertEqual(sorted(found.to_dict()), ["branch", "by_environment", "folder", "origin"])

    def test_without_a_connected_folder_it_reads_none_and_creates_nothing(self):
        before = list(self.tmp.rglob("*"))
        self.ctx.settings.clear_repo_path()
        self.assertIsNone(pages_connect.read_connection(self.ctx))
        self.assertEqual(sorted(self.tmp.rglob("*")), sorted(before))

    def test_it_starts_no_process_and_makes_no_outgoing_call_even_with_every_switch_open(self):
        with og.Tripwire() as wire:
            found = pages_connect.read_connection(self.ctx.reading_only())
        self.assertEqual((wire.calls, self.spy.calls), ([], []))
        self.assertEqual(found.branch, "main")

    def test_a_folder_that_is_not_a_repository_or_not_on_main_is_named_by_its_error_code(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        self.ctx.settings.save_repo_path(str(plain))
        raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.read_connection, self.ctx)
        self.ctx.settings.save_repo_path(str(self.work))
        ss.git(self.work, "checkout", "-q", "-b", "other")
        error = raises(self, "PAGES_LOCAL_REPO_NOT_MAIN", pages_connect.read_connection, self.ctx)
        self.assertEqual(error.slots, {"브랜치": "other"})

    def test_a_broken_settings_file_is_reported_and_not_hidden_as_not_connected(self):
        self.ctx.workspace.settings_path.write_text("{ 깨진", encoding="utf-8")
        raises(self, "SETTINGS_INVALID", pages_connect.read_connection, self.ctx)

    def test_every_dangerous_folder_text_in_the_settings_is_refused_before_the_folder_is_opened(self):
        """설정 칸에 이미 든 네트워크 경로·장치·주소·제어 문자·긴 글을 화면이 열 때 읽지 않는다 — `inspect_folder` 가 한 번도 불리지 않는다(DQ-38)."""
        for word, texts in BAD_SHAPES.items():
            for text in texts:
                with self.subTest(word=word, text=text[:24]), mock.patch.object(external, "inspect_folder", side_effect=AssertionError("폴더를 열었다")) as spy:
                    self.ctx.settings.path.write_text(json.dumps({"schema": 1, "repo_path": text, "naver_profiles": {}}), encoding="utf-8")
                    error = raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.read_connection, self.ctx)
                    self.assertIsInstance(error, pages_connect.FolderRejected)
                    self.assertEqual(error.reason, word)
                    self.assertEqual(spy.call_count, 0)

    def test_the_environment_variable_and_the_command_line_folder_are_checked_the_same_way(self):
        self.ctx.settings.clear_repo_path()
        for how in ("env", "override"):
            with self.subTest(how=how), mock.patch.object(external, "inspect_folder", side_effect=AssertionError("폴더를 열었다")):
                if how == "env":
                    self.ctx.env = {"CHANCEBLOG_LOCAL_REPO": BS * 2 + HOST + BS + "share"}
                else:
                    self.ctx.repo_override = BS * 2 + HOST + BS + "share"
                self.assertEqual(raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.read_connection, self.ctx).reason, "network")
            self.ctx.env, self.ctx.repo_override = {}, ""

    def test_the_answer_is_the_same_as_the_restore_check_for_every_sample(self):
        """차분 시험 — 같은 글에서 `backup_flow._repo_path_problem` 과 `read_connection` 의 거절 이유가 같고, 이 PC 의 보통 폴더는 거절하지 않는다."""
        for text in [item for texts in BAD_SHAPES.values() for item in texts] + list(GOOD_SHAPES):
            with self.subTest(text=text[:24]), mock.patch.object(external, "inspect_folder", return_value=mock.Mock(branch="main", origin="x")) as spy:
                self.ctx.repo_override = text
                expected = backup_flow._repo_path_problem(text) or backup_flow._repo_path_problem(str(Path(os.path.expanduser(text))))      # 원문을 먼저, 이어서 `Path` 로 바뀐 글
                if expected:
                    self.assertEqual(raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.read_connection, self.ctx).reason, expected)
                    self.assertEqual(spy.call_count, 0)
                else:
                    pages_connect.read_connection(self.ctx)
                    self.assertEqual(spy.call_count, 1)
        self.ctx.repo_override = ""

    def test_an_environment_chosen_folder_is_marked_so_the_screen_can_say_disconnecting_does_not_end_it(self):
        self.ctx.env = {"CHANCEBLOG_LOCAL_REPO": str(self.work)}
        self.assertTrue(pages_connect.read_connection(self.ctx).by_environment)


class ConnectFolderTest(FolderShapeBase):
    def setUp(self):
        super().setUp()
        self.ctx.settings.clear_repo_path()

    def test_the_sandbox_is_connected_and_only_the_one_settings_field_changes(self):
        found = pages_connect.connect_folder(self.ctx, str(self.work))
        self.assertEqual((found.folder, found.branch), (str(self.work), "main"))
        saved = json.loads(self.settings_bytes())
        self.assertEqual(sorted(saved), ["naver_profiles", "repo_path", "schema"])
        self.assertEqual(saved["repo_path"], str(self.work))
        self.assertEqual(pages_connect.read_connection(self.ctx).folder, str(self.work))

    def test_a_relative_folder_is_made_absolute_before_it_is_saved(self):
        winding = str(self.work / "x" / "..")
        (self.work / "x").mkdir()
        found = pages_connect.connect_folder(self.ctx, winding)
        self.assertEqual(found.folder, os.path.abspath(winding))
        self.assertEqual(json.loads(self.settings_bytes())["repo_path"], os.path.abspath(winding))

    def test_every_dangerous_text_is_refused_before_the_repository_is_looked_at_and_the_settings_stay(self):
        before = self.settings_bytes()
        for word, texts in BAD_SHAPES.items():
            for text in texts:
                with self.subTest(word=word, text=text[:24]), mock.patch.object(self.ctx.backend, "inspect", side_effect=AssertionError("저장소를 열었다")):
                    error = raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.connect_folder, self.ctx, text)
                    self.assertEqual(error.reason, word)
        self.assertEqual(self.settings_bytes(), before)

    def test_empty_or_not_text_folders_are_refused(self):
        before = self.settings_bytes()
        for value in ("", "   ", None, 7, b"x", ["C:" + BS + "x"]):
            with self.subTest(value=value):
                raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.connect_folder, self.ctx, value)
        self.assertEqual(self.settings_bytes(), before)

    def test_a_folder_that_is_not_the_blog_repository_or_not_on_main_changes_nothing(self):
        before = self.settings_bytes()
        plain = self.tmp / "plain"
        plain.mkdir()
        raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.connect_folder, self.ctx, str(plain))
        raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.connect_folder, self.ctx, str(self.tmp / "없는 폴더"))
        ss.git(self.work, "checkout", "-q", "-b", "other")
        raises(self, "PAGES_LOCAL_REPO_NOT_MAIN", pages_connect.connect_folder, self.ctx, str(self.work))
        self.assertEqual(self.settings_bytes(), before)

    def test_connecting_starts_no_network_call(self):
        with og.Tripwire(allow=("subprocess",)) as wire:                                    # 이 PC 안의 git 읽기(하위 프로세스)는 켜진 판의 연결 점검이다 — 바깥으로 나가는 호출만 센다
            pages_connect.connect_folder(self.ctx, str(self.work))
        self.assertEqual([call for call in self.spy.calls if call[0] in ("fetch", "push", "ls-remote", "pull", "clone")], [])
        self.assertEqual(wire.calls, [])


class DisconnectFolderTest(FolderShapeBase):
    def test_only_the_one_folder_field_is_cleared_and_the_repository_is_byte_for_byte_the_same(self):
        ss.naver_profiles(self.ctx)
        before_settings = json.loads(self.settings_bytes())
        before_repo = self.repo_state()
        found = pages_connect.disconnect_folder(self.ctx)
        self.assertEqual((found.cleared, found.by_environment), (True, False))
        after_settings = json.loads(self.settings_bytes())
        self.assertEqual(after_settings["repo_path"], "")
        self.assertEqual({key: value for key, value in after_settings.items() if key != "repo_path"}, {key: value for key, value in before_settings.items() if key != "repo_path"})
        self.assertTrue(after_settings["naver_profiles"], "다른 칸(블로그 프로필)은 그대로다")
        self.assertEqual(self.repo_state(), before_repo)
        self.assertEqual(self.spy.calls, [])

    def test_disconnecting_when_nothing_is_connected_changes_nothing_and_creates_no_settings_file(self):
        self.ctx.workspace.settings_path.unlink()
        found = pages_connect.disconnect_folder(self.ctx)
        self.assertEqual((found.cleared, found.by_environment), (False, False))
        self.assertFalse(self.ctx.workspace.settings_path.exists())

    def test_an_environment_chosen_folder_keeps_looking_connected_and_the_result_says_so(self):
        self.ctx.env = {"CHANCEBLOG_LOCAL_REPO": str(self.work)}
        found = pages_connect.disconnect_folder(self.ctx)
        self.assertEqual((found.cleared, found.by_environment), (True, True))
        self.assertEqual(pages_connect.read_connection(self.ctx).folder, str(self.work))


class CheckAccessTest(FolderShapeBase):
    def test_an_open_build_checks_the_permission_and_leaves_the_remote_untouched(self):
        before = (self.remote_main(), self.remote_branches(), self.head())
        found = pages_connect.check_access(self.ctx)
        self.assertTrue(found.ok)
        self.assertEqual((self.remote_main(), self.remote_branches(), self.head()), before, "점검은 아무것도 올리지 않는다")
        pushes = [call for call in self.spy.calls if call[0] == "push"]
        self.assertEqual(len(pushes), 1)
        self.assertIn("--dry-run", pushes[0])
        self.assertFalse([call for call in pushes if any(part.endswith(":main") or part == "main" for part in call)], "main 은 시도하지 않는다")

    def test_a_closed_build_refuses_before_any_git_call_with_each_gate_naming_its_own_code(self):
        with mock.patch.object(capabilities, "EXTERNAL_WRITE", False):
            raises(self, "EXTERNAL_WRITE_DISABLED", pages_connect.check_access, self.ctx)
        with mock.patch.object(capabilities, "PAGES_BRANCH_PUSH", False):
            raises(self, "NETWORK_DISABLED", pages_connect.check_access, self.ctx)
        self.assertEqual(self.spy.calls, [])

    def test_without_a_connected_folder_it_stops_before_git(self):
        self.ctx.settings.clear_repo_path()
        raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.check_access, self.ctx)
        self.assertEqual(self.spy.calls, [])

    def test_a_dangerous_folder_text_is_refused_before_git_is_run(self):
        self.ctx.settings.path.write_text(json.dumps({"schema": 1, "repo_path": BS * 2 + HOST + BS + "share", "naver_profiles": {}}), encoding="utf-8")
        self.assertEqual(raises(self, "PAGES_LOCAL_REPO_INVALID", pages_connect.check_access, self.ctx).reason, "network")
        self.assertEqual(self.spy.calls, [])

    def test_a_refused_permission_is_reported_by_the_service_code_and_still_uploads_nothing(self):
        self.use(ss.Spy(fail=("push",)))
        self.ctx.settings.save_repo_path(str(self.work))
        before = (self.remote_main(), self.remote_branches())
        error = raises(self, "GIT_PUSH_NETWORK", pages_connect.check_access, self.ctx)
        self.assertTrue(error.code)
        self.assertEqual((self.remote_main(), self.remote_branches()), before)


if __name__ == "__main__":
    unittest.main()
