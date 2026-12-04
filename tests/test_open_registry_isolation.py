"""켜기 묶음(OPEN C1, D-950에서 D-959) 둘째 라운드 — **전역 어댑터 등록부(`service/external.py::_ADAPTERS`)가 시험 파일 사이로 새지 않는다** (시험 렌즈 R-1·R-2·G-2).

앱 검사(CI)는 시험 파일 수백 개를 한 조각 안에서 **한 프로세스**로 돈다. 켜진 출하 판에서는 `make_context()`(명령줄·모든 화면 어댑터의 기본 공장)를 한 번만 불러도 `wiring.register_enabled()` 가 `pages_git`·`blogger` 공장을
등록부에 남기고, 그것을 '비어 있다' 고 가정하는 시험(`test_update_folder`)이나 '기본 backend 는 `LocalOnlyBackend`' 라고 가정하는 시험(`test_service_workspace`)이 **그 조각에서만** 빨갛다 — 파일 하나씩 돌리면 안 보인다.
지키는 것:
  1) `only_open`·`use_world`·`external_write_off()` 가 등록부를 정확히 되돌린다(들어갈 때 비우고, 안에서 꽂힌 것은 나갈 때 거두고, 이미 있던 것은 같은 공장 그대로 되살린다 — 예외로 나가도 같다).
  2) 앞선 시험이 등록부를 더럽혀 둔 **조각 한 프로세스의 모양**에서도 등록부·기본 backend 를 보는 시험 파일이 초록이다(오염을 일부러 만든 뒤 그 시험을 같은 프로세스에서 돌린다).
  3) 등록부를 부르거나 보는 시험 파일 목록은 **허용 목록**이다 — 새 시험 파일이 `make_context()`·`register_enabled()`·`registered_kinds()` 같은 것을 부르면 빨개지고, 보는 쪽은 합성 판 도우미를 쓰는지 본다(12-02 M156 에서 영향 모듈만 돌려 놓친 일과 같은 부류를 막는다).
네트워크·실제 시크릿 없이 돈다.
"""
import ast
import io
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import capability_support as cs  # noqa: E402

from chanceblog_desktop.service import external, wiring  # noqa: E402
from chanceblog_desktop.service.context import make_context  # noqa: E402


def snapshot():
    return {kind: external.adapter_factory(kind) for kind in external.registered_kinds()}


def put_back(saved):
    for kind in external.registered_kinds():
        external.unregister(kind)
    for kind, factory in saved.items():
        external.register(kind, factory)


def leak_a_context():
    """앞선 시험 파일이 켜진 판에서 `make_context()` 를 한 번 부르고 등록부를 남겼다고 가정한다 — 승인한 여섯을 다 연 모양 그대로(되돌린 판에서도 오염이 생겨야 이 시험이 빈 실험이 아니다)."""
    with tempfile.TemporaryDirectory() as tmp, cs.only_open(*cs.APPROVED_OPEN):                 # 단계가 몇까지 켜졌든(되돌린 판이어도) 승인한 여섯을 다 연 모양 — 되돌린 판에서도 오염이 실제로 생기게
        saved = snapshot()
        make_context(data_dir=str(Path(tmp) / "data"), env={})
        leaked = snapshot()
    put_back(saved)                                              # `only_open` 이 나갈 때 거둔 것을 일부러 다시 꽂는다 = 새어 든 등록부
    for kind, factory in leaked.items():
        external.register(kind, factory)
    return leaked


class RegistryCase(unittest.TestCase):
    def setUp(self):
        saved = snapshot()
        self.addCleanup(put_back, saved)                         # 이 파일의 시험이 등록부를 새게 두지 않는다


class WorldHelpersRestoreTheRegistryTest(RegistryCase):
    """시험 렌즈 G-2 — 합성 판 도우미가 시험 파일 열댓 개의 닫힌 판을 책임지는데 '나갈 때 등록부 복원' 자체는 시험되지 않았다(변이 Q13 이 살아남았다)."""

    def plug(self, kind="blogger"):
        marker = lambda **kwargs: kwargs  # noqa: E731
        external.register(kind, marker)
        return marker

    def test_only_open_empties_the_registry_inside_and_puts_back_the_very_same_factories_outside(self):
        first, second = self.plug("blogger"), self.plug("pages_git")
        before = snapshot()
        with cs.only_open("EXTERNAL_WRITE"):
            self.assertEqual(external.registered_kinds(), (), "합성 판은 비어 있는 등록부에서 시작한다 — 새어 든 등록부가 '꺼진 판' 시험을 속이지 않는다")
        after = snapshot()
        self.assertEqual(after, before)
        self.assertIs(after["blogger"], first)
        self.assertIs(after["pages_git"], second)

    def test_what_a_context_plugs_inside_the_world_is_taken_back_on_the_way_out_and_never_survives(self):
        before = snapshot()
        with tempfile.TemporaryDirectory() as tmp, cs.only_open("EXTERNAL_WRITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH"):
            make_context(data_dir=str(Path(tmp) / "data"), env={})
            self.assertEqual(external.registered_kinds(), ("blogger", "pages_git"))
        self.assertEqual(snapshot(), before, "세계 안에서 꽂힌 어댑터 공장은 나갈 때 거둔다")

    def test_the_registry_is_put_back_even_when_the_world_ends_with_an_exception(self):
        self.plug("blogger")
        before = snapshot()
        with self.assertRaises(RuntimeError):
            with cs.only_open("NET_BLOGGER_OAUTH"):
                wiring.register_enabled()
                raise RuntimeError("시험이 일부러 낸 예외")
        self.assertEqual(snapshot(), before)

    def test_use_world_gives_the_registry_back_at_the_end_of_the_test_through_the_cleanup(self):
        outcome = {}

        class Inner(unittest.TestCase):
            def test_body(inner):
                cs.use_world(inner, *cs.APPROVED_OPEN)
                outcome["inside"] = external.registered_kinds()
                wiring.register_enabled()
                outcome["plugged"] = external.registered_kinds()

        self.plug("blogger")
        before = snapshot()
        result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Inner))
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(outcome["inside"], (), "`use_world` 는 시작할 때 등록부를 비운다")
        self.assertTrue(outcome["plugged"], "승인한 여섯을 연 판에서는 `register_enabled()` 가 어댑터를 꽂는다")
        self.assertEqual(snapshot(), before, "시험이 끝나면(cleanup) 시작 때의 등록부 그대로다")

    def test_external_write_off_takes_back_all_three_kinds_a_context_can_plug(self):
        for kind in cs.REGISTRY_KINDS:
            external.register(kind, lambda **kwargs: kwargs)
        self.assertEqual(sorted(external.registered_kinds()), sorted(cs.REGISTRY_KINDS))
        cs.external_write_off()
        self.assertEqual(external.registered_kinds(), (), "`pages_git` 하나만 거두면 앱 검사 한 조각에서 `test_update_folder` 가 빨갰다")

    def test_the_helper_table_names_exactly_the_kinds_the_wiring_can_plug(self):
        self.assertEqual(set(cs.REGISTRY_KINDS), {external.KIND_PAGES_GIT, external.KIND_BLOGGER, external.KIND_UPDATE})
        with tempfile.TemporaryDirectory() as tmp, cs.only_open("EXTERNAL_WRITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_UPDATE_CHECK"):
            make_context(data_dir=str(Path(tmp) / "data"), env={})
            self.assertEqual(set(external.registered_kinds()), set(cs.REGISTRY_KINDS), "스위치가 모두 켜졌을 때 꽂힐 수 있는 종류 전부 — 표와 다르면 거두는 도우미가 모자라다")


class PollutedRegistryDoesNotReddenTheObserversTest(RegistryCase):
    """시험 렌즈 R-1·R-2 의 **조각 한 프로세스 모양** — 오염을 일부러 만든 뒤 등록부·기본 backend 를 보는 시험을 같은 프로세스에서 돌린다."""

    OBSERVERS = ("test_update_folder", "test_service_workspace")

    def run_module(self, name):
        stream = io.StringIO()
        result = unittest.TextTestRunner(stream=stream, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromName(name))
        return result, stream.getvalue()

    def test_a_leaked_registry_from_an_earlier_file_does_not_redden_the_update_folder_and_workspace_tests(self):
        leaked = leak_a_context()
        self.assertTrue(leaked, "오염 만들기가 실제로 등록부를 더럽혔다(그렇지 않으면 이 시험은 빈 실험이다)")
        for name in self.OBSERVERS:
            with self.subTest(module=name):
                result, text = self.run_module(name)
                self.assertEqual((len(result.failures), len(result.errors)), (0, 0), text[-1500:])
                self.assertGreater(result.testsRun, 10, "시험 파일이 비어 돌지 않았다")
                self.assertEqual(snapshot(), leaked, "그 시험 파일이 끝난 뒤에도 오염은 그대로다(시험 파일이 오염을 거두거나 더하지 않는다)")


def calls_in(path):
    """시험 파일의 문법 나무에서 (부르는 이름들 — `external.registered_kinds` 처럼 앞 이름까지, backend 종류 이름들) 을 모은다."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    called, named = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called.add(ast.unparse(node.func))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in ("LocalOnlyBackend", "GitBranchBackend", "refusing_git"):
            named.add(node.value)
        elif isinstance(node, ast.Attribute) and node.attr in ("LocalOnlyBackend", "GitBranchBackend", "refusing_git"):
            named.add(node.attr)
    return called, named


def ends(called, *tails):
    return {name for name in called if name.split(".")[-1] in tails}


def touches_registry(called):
    """등록부를 부르거나 보는 호출 — 앞 이름이 `external`·`wiring` 인 것과 `register_enabled`·`pages_backend` 처럼 이름만으로 뜻이 분명한 것."""
    own = ends(called, "registered_kinds", "adapter_factory", "register_enabled", "pages_backend")
    external_calls = {name for name in called if name.split(".")[-2:-1] == ["external"] and name.split(".")[-1] in ("register", "unregister", "registered")}
    return own | external_calls


def uses_world(called):
    return bool(ends(called, "use_world", "only_open", "closed_world"))


def unconditional_call_names(function):
    """→ 함수 본문에서 **무조건 실행되는 자리** — 맨 위 줄의 식 문장(`x.f()`)이고 그 앞에 `return`·`raise` 가 없는 것 — 의 호출 이름(끝 낱말)들. `if False:` 같은 죽은 가지·조건·반복문·`try` 안·`return` 뒤의 호출은 세지 않는다
    (이름만 보는 훑기는 `tearDownModule` 의 `external_write_off()` 가 죽은 가지 안으로 옮겨져도 통과했다 — Q 3차 N20)."""
    names = []
    for statement in function.body:
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            names.append(ast.unparse(statement.value.func).split(".")[-1])
        if isinstance(statement, (ast.Return, ast.Raise)):
            break
    return names


MAKE_NAMES = ("make_context",)
# 부르는 쪽 — 켜진 판에서 등록부를 더럽힐 수 있지만 등록부·기본 backend 를 보지 않는다(보는 쪽이 모두 합성 판이라 해롭지 않다). 새 시험 파일이 `make_context()` 를 부르면 여기에 이유와 함께 더한다.
ALLOWED_CALLERS = {
    "draft_store_child.py": "자식 프로세스 스크립트 — 따로 도는 프로세스라 이 프로세스의 등록부를 더럽히지 않는다",
    "test_installer_spike_measure.py": "설치 도구 측정 문서 시험 — 문맥을 만들 뿐 등록부를 보지 않는다",
    "test_pages_repo_config.py": "낯선 저장소 설정 검사(GITCFG, M158)의 진짜 git 시험 — 폴더 연결·권한 확인 시험이 켜진 판의 문맥을 만든다. 모듈이 `setUpModule` 의 `external_write_on()` 으로 열고 `tearDownModule` 의 `external_write_off()` 가 등록부 셋(`pages_git`·`blogger`·`update`)을 거두므로 뒤 시험 파일로 새지 않는다(`test_the_real_git_config_tests_take_the_registry_back_at_the_end_of_their_module` 이 그 두 줄을 지킨다)",
    "test_ui_pages_adapter.py": "Pages 어댑터 시험 — 진짜 서비스 문맥을 쓰고 닫힌 판 시험은 합성 닫힌 판에서 돈다",
    "test_ui_pages_blogger_zero.py": "닫힌 판의 영(0) 시험 — 합성 닫힌 판에서 돈다",
    "test_ui_posts_outside_zero.py": "데이터 폴더 밖 쓰기 0 시험 — 문맥만 쓴다",
}
# 보는 쪽의 도우미 파일 — 합성 판 도우미 자체와 시험 도우미(`switches_on`·`external.registered` 로 꽂고 나갈 때 되돌린다; 쓰는 시험이 합성 판을 정한다).
HELPER_FILES = {"capability_support.py": "합성 판 도우미 자체", "update_flow_support.py": "업데이트 시험 도우미", "blogger_flow_support.py": "Blogger 흐름 시험 도우미 — `external.registered` 로 꽂고 나갈 때 되돌린다"}
# 합성 판 도우미를 직접 부르지 않지만 다른 길로 앞선 오염에 흔들리지 않는 시험 파일 — 길마다 아래 시험이 한 번 더 확인한다.
ISOLATED_OTHERWISE = {
    "references_race_child.py": "자식 프로세스 스크립트 — 따로 도는 프로세스라 이 프로세스의 등록부와 상관없다",
    "test_service_echo.py": "시험 모듈이 시작 때의 등록부를 적어 두었다가 끝날 때 그 밖의 것을 거둔다(`setUpModule`·`tearDownModule` — 앞선 오염은 그대로 두고 자기가 더한 것만 거둔다)",
    "test_update_gap_probes.py": "`FlowCase` 가 `FlowHarness`(= `net_support.Harness`)를 열고 그것이 `cs.only_open` 안에서 돈다 — 업데이트 어댑터 등록 시험은 비어 있는 등록부에서 시작한다",
}


def unisolated_observers(paths):
    """→ (등록부·기본 backend 를 보는데 합성 판 도우미도 `ISOLATED_OTHERWISE` 도 아닌 시험 파일 이름들, 본 것 전부). 훑기의 반복문 한 곳 — 진짜 시험과 합성 시험이 같은 함수를 쓴다(반복문을 끄는 변이를 합성 시험이 잡는다)."""
    missing, seen = [], []
    for path in paths:
        if path.name in HELPER_FILES:
            continue
        called, named = calls_in(path)
        observes = bool(touches_registry(called)) or bool(named)
        if not observes:
            continue
        seen.append(path.name)
        if not uses_world(called) and path.name not in ISOLATED_OTHERWISE:
            missing.append(path.name)
    return missing, seen


def unknown_make_context_callers(paths):
    """→ `make_context()` 를 부르는데 허용 목록(`ALLOWED_CALLERS`)에도 없고 합성 판 도우미도 안 쓰는 시험 파일 이름들."""
    unknown = []
    for path in paths:
        if path.name in HELPER_FILES:
            continue
        called, _named = calls_in(path)
        if ends(called, *MAKE_NAMES) and path.name not in ALLOWED_CALLERS and not uses_world(called):
            unknown.append(path.name)
    return unknown


class RegistryToucherSweepTest(unittest.TestCase):
    """새 시험 파일이 등록부를 부르거나 보면 빨개지는 소스 훑기 — 허용 목록은 이 파일이 쥔다."""

    def files(self):
        return sorted(path for path in HERE.glob("*.py") if path.name != Path(__file__).name)

    def test_every_test_file_that_observes_the_registry_or_the_default_backend_uses_a_world_helper(self):
        missing, seen = unisolated_observers(self.files())
        self.assertEqual(missing, [], "등록부·기본 backend 를 보는 시험 파일은 `cs.use_world(self)`·`cs.only_open(…)`·`cs.closed_world()` 안에서 봐야 한다 — 앞선 시험이 남긴 등록부에 흔들리지 않게")
        self.assertGreaterEqual(len(seen), 8, "훑기가 빈 실험이 아니다 — 보는 쪽 시험 파일이 여럿 있다")

    def test_a_test_file_that_calls_make_context_is_on_the_allowed_list_or_isolates_itself(self):
        unknown = unknown_make_context_callers(self.files())
        self.assertEqual(unknown, [], "새 시험 파일이 `make_context()` 를 부른다 — 켜진 판에서는 전역 등록부를 더럽힌다. 합성 판 도우미 안에서 부르거나 허용 목록(`ALLOWED_CALLERS`)에 이유와 함께 더한다")

    def test_the_real_git_config_tests_take_the_registry_back_at_the_end_of_their_module(self):
        """O4 합친 나무 점검 — GITCFG 의 `test_pages_repo_config.py` 는 `make_context()` 를 부르면서 합성 판 도우미를 쓰지 않고 모듈 앞뒤(`setUpModule`·`tearDownModule`)로 스위치를 열고 닫는다.
        허용 목록의 이유가 거짓이 되지 않게 그 두 줄이 있고 **무조건 실행되는 자리**(맨 위 줄 문장)에 있는지 본다 — 이름만 보면 죽은 가지(`if False:`)·조건·반복문·`try` 안·`return` 뒤의 호출도 통과한다(Q 3차 N20, 아래 합성 시험이 그 모양들을 지목한다).
        `external_write_off` 가 등록부 셋을 거둔다는 사실은 위 `WorldHelpersRestoreTheRegistryTest` 가 지킨다. 병합된 GITCFG 시험 파일은 고치지 않고 이쪽에서 본다."""
        tree = ast.parse((HERE / "test_pages_repo_config.py").read_text(encoding="utf-8"))
        functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
        for name, wanted in (("setUpModule", "external_write_on"), ("tearDownModule", "external_write_off")):
            self.assertIn(name, functions, f"`test_pages_repo_config.py` 에 {name} 이 없다 — 켜진 판의 문맥이 남긴 등록부가 뒤 시험 파일로 샌다(허용 목록의 이유가 거짓이 된다)")
            unconditional = unconditional_call_names(functions[name])
            self.assertIn(wanted, unconditional, f"{name} 이 {wanted}() 를 무조건 실행되는 자리(맨 위 줄 문장)에서 부르지 않는다 — 죽은 가지·조건·반복문·`try` 안·`return` 뒤에서 부르면 이름만 보는 훑기는 통과하는데 등록부는 샌다: {unconditional}")

    def test_the_allowed_list_has_no_stale_entries(self):
        names = {path.name for path in self.files()}
        stale = []
        self.assertEqual(sorted((set(ALLOWED_CALLERS) | set(ISOLATED_OTHERWISE) | set(HELPER_FILES)) - names), [], "허용 목록에 없는 파일이 있다")
        for name in ALLOWED_CALLERS:
            called, _named = calls_in(HERE / name)
            if not ends(called, *MAKE_NAMES):
                stale.append(name)
        self.assertEqual(stale, [], "더는 `make_context()` 를 부르지 않는 파일이 허용 목록에 있다 — 목록에서 뺀다")

    def test_the_other_isolation_paths_really_exist(self):
        harness = (HERE / "net_support.py").read_text(encoding="utf-8")
        self.assertIn("cs.only_open(*self.switches)", harness, "`net_support.Harness` 는 합성 판 안에서 돈다 — `FlowHarness` 가 이것을 이어받는다")
        flow_support = (HERE / "update_flow_support.py").read_text(encoding="utf-8")
        self.assertIn("class FlowHarness(ns.Harness)", flow_support)
        echo = (HERE / "test_service_echo.py").read_text(encoding="utf-8")
        self.assertIn("_KINDS_BEFORE = external.registered_kinds()", echo)
        self.assertIn("def tearDownModule", echo)
        for name in ISOLATED_OTHERWISE:
            called, named = calls_in(HERE / name)
            self.assertTrue(touches_registry(called) or named, f"{name} 은 더는 등록부를 보지 않는다 — 목록에서 뺀다")

    def test_the_sweep_catches_a_synthetic_new_caller_and_a_synthetic_unisolated_observer(self):
        with tempfile.TemporaryDirectory() as tmp:
            caller = Path(tmp) / "test_new_caller.py"
            caller.write_text("from chanceblog_desktop.service.context import make_context\n\ndef test():\n    make_context(data_dir='x')\n", encoding="utf-8")
            observer = Path(tmp) / "test_new_observer.py"
            observer.write_text("from chanceblog_desktop.service import external\n\ndef test():\n    assert external.registered_kinds() == ()\n", encoding="utf-8")
            called, _named = calls_in(caller)
            self.assertTrue(ends(called, *MAKE_NAMES) and not uses_world(called))
            called, _named = calls_in(observer)
            self.assertTrue(touches_registry(called) and not uses_world(called))

    def test_the_two_sweep_loops_flag_synthetic_files_and_let_the_isolated_ones_pass(self):
        """O4 · Q 2차 R2-N2(변이 S16 — 반복문을 끄면 실제 시험 파일이 모두 맞는 지금은 초록이었다): 훑기 반복문 두 함수에 합성 시험 파일을 먹여 틀린 것은 지목하고 맞는 것은 지나가게 한다."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def write(name, body):
                path = folder / name
                path.write_text(body, encoding="utf-8")
                return path

            caller = "from chanceblog_desktop.service.context import make_context\n\ndef test():\n    make_context(data_dir='x')\n"
            world_caller = "import capability_support as cs\n\ndef test():\n    with cs.only_open():\n        make_context(data_dir='x')\n"
            observer = "from chanceblog_desktop.service import external\n\ndef test():\n    assert external.registered_kinds() == ()\n"
            world_observer = "import capability_support as cs\nfrom chanceblog_desktop.service import external\n\ndef test():\n    with cs.closed_world():\n        assert external.registered_kinds() == ()\n"
            (allowed_name, allowed_observer_name), isolated_name, helper_name = list(ALLOWED_CALLERS)[:2], next(iter(ISOLATED_OTHERWISE)), next(iter(HELPER_FILES))
            paths = [write("test_bare_caller.py", caller), write("test_world_caller.py", world_caller), write(allowed_name, caller), write(allowed_observer_name, caller + observer), write(helper_name, caller + observer),
                     write("test_bare_observer.py", observer), write("test_world_observer.py", world_observer), write(isolated_name, observer), write("test_plain.py", "def test():\n    pass\n")]
            self.assertEqual(unknown_make_context_callers(paths), ["test_bare_caller.py"], "허용 목록·합성 판 도우미·도우미 파일은 지나가고 맨몸으로 부르는 파일만 지목한다")
            missing, seen = unisolated_observers(paths)
            self.assertEqual(sorted(missing), sorted(["test_bare_observer.py", allowed_observer_name]), "합성 판 도우미나 `ISOLATED_OTHERWISE` 가 없는 보는 쪽만 지목한다 — 허용 목록(부르는 쪽의 면제)에 있는 파일도 등록부를 맨몸으로 보면 지목한다(Q 3차 N12)")
            self.assertEqual(sorted(seen), sorted(["test_bare_observer.py", "test_world_observer.py", isolated_name, allowed_observer_name]), "보는 쪽은 빠짐없이 센다(평범한 파일·도우미 파일은 세지 않는다)")
            self.assertEqual((unknown_make_context_callers([]), unisolated_observers([])), ([], ([], [])), "빈 입력은 빈 결과다")

    def test_the_unconditional_call_check_does_not_count_calls_in_dead_or_skipped_places(self):
        """O5 추가 지시 2 · Q 3차 N20 — 이름만 보던 훑기는 GITCFG 시험의 `tearDownModule` 이 `external_write_off()` 를 `if False:` 안에서만 불러도 통과했다(등록부는 새는데). 합성 함수로 맨 위 줄 문장만 센다는 것을 본다."""

        def names(source):
            return unconditional_call_names(next(node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)))

        self.assertEqual(names('def tearDownModule():\n    """설명."""\n    cleanup()\n    ss.external_write_off()\n'), ["cleanup", "external_write_off"], "맨 위 줄 문장의 호출은 센다(설명 글은 세지 않는다)")
        for label, body in (("죽은 가지", "if False:\n        ss.external_write_off()"), ("조건 안", "if BOX:\n        ss.external_write_off()"), ("반복문 안", "for _ in ():\n        ss.external_write_off()"),
                            ("try 안", "try:\n        ss.external_write_off()\n    except Exception:\n        pass"), ("return 뒤", "return\n    ss.external_write_off()"),
                            ("raise 뒤", "raise RuntimeError()\n    ss.external_write_off()"), ("부르지 않고 이름만", "ss.external_write_off"), ("문자열일 뿐", "name = 'external_write_off'")):
            with self.subTest(label=label):
                self.assertNotIn("external_write_off", names("def tearDownModule():\n    " + body + "\n"), f"{label} 의 호출은 무조건 실행되는 자리가 아니다")


if __name__ == "__main__":
    unittest.main()
