"""새 어댑터 `ui/pages_adapter.py` 가 서비스와 맺는 모든 연결이 허용 목록과 **정확히 같다**(UI1C-PAGES B1, 결정 D-923, 설계서 UI1C 3-3-1·6-6 의 `PagesAdapterShapeTest`·UT-21·UT-22).

B3 의 도우미(`tests/ui_adapter_surface_support.py`)로 본다: 서비스 함수는 **정확히 열**(`pages_connect` 넷 + `pages_flow` 여섯)이고, 서비스 모듈은 모듈마다 한 곳에서 **함수 안에서만** 가져오며(맨 위가 아니다),
쓸 수 있는 컨텍스트 사슬은 `ctx.reading_only` 하나뿐이다. 어댑터는 `capabilities`·`external`·`gitrepo`·`keystore`·`connections`·`naver_flow` 를 가져오지도 이름에 쓰지도 않고, 우회 모양(다른 이름으로 가져오기·별칭 담기·`getattr` ·
꾸러미째·`sys.modules`·컨텍스트를 다른 이름에 담기 …)은 모두 걸린다 — 검사가 헛돌지 않음은 합성 소스로 본다.
"""
import ast
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import ui_adapter_surface_support as support  # noqa: E402

UI = ROOT / "src" / "chanceblog_desktop" / "ui"
SOURCE_PATH = UI / "pages_adapter.py"
SERVICE = "chanceblog_desktop.service"
SERVICE_IMPORTS = {"pages_connect": SERVICE + ".pages_connect", "pages_flow": SERVICE + ".pages_flow", "make_context": SERVICE + ".context.make_context"}
SERVICE_USES = {"pages_connect.read_connection", "pages_connect.connect_folder", "pages_connect.disconnect_folder", "pages_connect.check_access",
                "pages_flow.plan_pages_publish", "pages_flow.run_pages_publish", "pages_flow.merge_check_pages", "pages_flow.abandon_pages_publish", "pages_flow.check_pages_deploy", "pages_flow.cancel_pages_publish"}
CTX_USES = {"ctx.reading_only"}
MODULE_NAMES = ("pages_connect", "pages_flow")
LATE = (SERVICE + ".pages_connect", SERVICE + ".pages_flow")
RULES = dict(service_imports=SERVICE_IMPORTS, service_uses=SERVICE_USES, ctx_uses=CTX_USES, module_names=MODULE_NAMES, late_targets=LATE)
NOT_IMPORTED = ("capabilities", "external", "gitrepo", "keystore", "connections", "SecretFields", "naver_flow", "pages_publish", "check_pages_deploy_now", "backup_flow", "review", "projects")
SOURCE = SOURCE_PATH.read_text(encoding="utf-8")

BYPASSES = {
    "함수 이름으로 가져오기": "\nfrom ..service.pages_flow import run_pages_publish\n\n\ndef _extra(ctx):\n    run_pages_publish(ctx, 'x')\n",
    "다른 별칭으로 가져오기": "\nfrom ..service import pages_flow as other_name\n\n\ndef _extra(ctx):\n    other_name.run_pages_publish(ctx, 'x')\n",
    "별칭을 다른 이름에 담기": "\n\ndef _extra(ctx):\n    alias = pages_flow\n    alias.run_pages_publish(ctx, 'x')\n",
    "별칭을 인자로 넘기기": "\n\ndef _extra(ctx):\n    return dict(vars=pages_flow)\n",
    "허용 모듈의 다른 속성": "\n\ndef _extra(ctx):\n    pages_flow.preview_publish(ctx, 'x')\n",
    "허용 모듈의 다른 속성(연결)": "\n\ndef _extra(ctx):\n    pages_connect.read_connection_again(ctx)\n",
    "getattr 로 부르기": "\n\ndef _extra(ctx):\n    getattr(pages_flow, 'run_pages_publish')(ctx, 'x')\n",
    "서비스 모듈 하나 더": "\nfrom ..service import backup_flow\n",
    "별표 가져오기": "\nfrom ..service.pages_flow import *\n",
    "꾸러미째 가져오기": "\nfrom .. import service\n\n\ndef _extra(ctx):\n    service.pages_flow.run_pages_publish(ctx, 'x')\n",
    "절대 가져오기": "\nimport chanceblog_desktop.service.pages_flow\n",
    "컨텍스트의 다른 속성": "\n\ndef _extra(ctx):\n    ctx.git.push()\n",
    "컨텍스트로 설정 만지기": "\n\ndef _extra(ctx):\n    ctx.settings.save_repo_path('x')\n",
    "컨텍스트로 저장소 닿기": "\n\ndef _extra(ctx):\n    ctx.backend.inspect('x')\n",
    "컨텍스트로 보관소 닿기": "\n\ndef _extra(ctx):\n    ctx.keystore\n",
    "컨텍스트를 다른 이름에 담기": "\n\ndef _extra(self):\n    context = self._context('read')\n    context.git.push()\n",
    "컨텍스트를 다른 이름에 대입": "\n\ndef _extra(ctx):\n    ctx2 = ctx\n    ctx2.git.push()\n",
    "컨텍스트 즉석 사슬": "\n\ndef _extra(self):\n    self._context('read').git.push()\n",
    "매개변수 이름 바꾸기": "\n\ndef _helper(c):\n    c.git.push()\n\n\ndef _extra(ctx):\n    _helper(ctx)\n",
    "람다로 풀기": "\n\ndef _extra(ctx):\n    return (lambda c: c.git)(ctx)\n",
    "묶음에 넣어 꺼내기": "\n\ndef _extra(ctx):\n    return [x for x in (ctx,)][0].backend\n",
    "컨텍스트 만들기를 다른 이름에 담기": "\n\ndef _extra(self):\n    other = self._factory(data_dir='x')\n    other.keystore\n",
    "sys.modules 로 서비스 모듈 찾기": "\nimport sys\n\n\ndef _extra(ctx):\n    sys.modules['chanceblog_desktop.service.pages_flow'].run_pages_publish(ctx, 'x')\n",
    "표준 도구를 별칭으로 가져오기": "\nimport sys as _s\n",
    "서비스 모듈을 맨 위에서 가져오기": "\nfrom ..service import pages_flow\n",
    "서비스 모듈을 if 안에서 가져오기": "\nif True:\n    from ..service import pages_connect\n",
    "스위치를 읽는 모듈 가져오기": "\nfrom .. import capabilities\n",
    "관문 함수 가져오기": "\nfrom ..service.pages_flow import check_pages_deploy\n",
    "외부 어댑터 등록부 가져오기": "\nfrom ..service import external\n",
    "Git 실행 모듈 가져오기": "\nfrom ..publish import gitrepo\n",
    "연결 설정 모듈 가져오기": "\nfrom ..service import connections\n",
}


def denied(source):
    """가져오지도 이름에 쓰지도 않는 것(`NOT_IMPORTED`) 가운데 이 소스가 쓰는 것 — 서비스 밖에서 오는 이름(스위치를 읽는 모듈·Git 실행 모듈)은 도우미가 보지 않으므로 여기서 본다."""
    tree = ast.parse(source)
    used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}         | {alias.name.split(".")[-1] for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
    return sorted(used & set(NOT_IMPORTED))


def pairs_of(source):
    """서비스에서 가져오는 (지역 이름, 전체 이름) — 시험이 쓰는 도우미 규칙과 같은 방식으로 센다."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            base = support.absolute(node)
            for alias in node.names:
                if base == SERVICE or base.startswith(SERVICE + "."):
                    found.append((alias.asname or alias.name, f"{base}.{alias.name}"))
    return found


class PagesAdapterShapeTest(unittest.TestCase):
    def test_the_real_source_has_no_problem_with_the_exact_ten_service_functions(self):
        self.assertEqual(support.service_problems(SOURCE, **RULES), [])

    def test_there_are_exactly_ten_service_functions_four_from_the_connection_part_and_six_from_the_flow(self):
        self.assertEqual(len(SERVICE_USES), 10)
        self.assertEqual(sorted(item.split(".")[0] for item in SERVICE_USES), ["pages_connect"] * 4 + ["pages_flow"] * 6)

    def test_each_service_module_is_imported_in_exactly_one_place_and_only_inside_a_function(self):
        found = pairs_of(SOURCE)
        self.assertEqual(sorted(found), sorted(SERVICE_IMPORTS.items()))
        self.assertEqual(support.top_level_service_imports(SOURCE, LATE), [])
        tree = ast.parse(SOURCE)
        inside = [node for function in ast.walk(tree) if isinstance(function, ast.FunctionDef) for node in ast.walk(function) if isinstance(node, ast.ImportFrom) and (node.module or "") == "service"]
        self.assertEqual(sorted(alias.name for node in inside for alias in node.names), ["pages_connect", "pages_flow"])

    def test_the_adapter_never_names_the_things_that_belong_to_the_service_gate_and_the_switches(self):
        self.assertEqual(denied(SOURCE), [])
        for word in NOT_IMPORTED:
            with self.subTest(word=word):
                self.assertEqual(denied(SOURCE + f"\n\ndef _extra():\n    return {word}\n"), [word], "검사가 헛돌지 않는다")

    def test_every_public_method_of_the_provider_interface_is_implemented_with_the_last_two_arguments_progress_and_cancelled(self):
        from chanceblog_desktop.ui.core.pages import PagesProvider
        from chanceblog_desktop.ui.pages_adapter import ServicePagesProvider
        interface = sorted(name for name in dir(PagesProvider) if not name.startswith("_") and callable(getattr(PagesProvider, name)))
        self.assertEqual(len(interface), 10)
        tree = ast.parse(SOURCE)
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ServicePagesProvider")
        found = {item.name: [arg.arg for arg in item.args.args][-2:] for item in cls.body if isinstance(item, ast.FunctionDef) and not item.name.startswith("_")}
        self.assertEqual(sorted(found), interface)
        for name, last in found.items():
            self.assertEqual(last, ["progress", "cancelled"], name)
        self.assertTrue(issubclass(ServicePagesProvider, PagesProvider))

    def test_the_adapter_never_opens_a_link_or_starts_a_process_or_a_connection(self):
        tree = ast.parse(SOURCE)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [alias.name for alias in node.names] + [getattr(node, "module", None) or ""]
                for name in names:
                    self.assertNotIn(name.split(".")[0], {"socket", "subprocess", "ssl", "urllib", "http", "requests", "webbrowser", "ctypes", "PySide6"}, name)
        words = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertFalse(words & {"openUrl", "QDesktopServices", "startfile", "open_new", "open_new_tab", "url_opener", "_url_opener", "qt_open_url", "open_url", "guarded_open", "check_open_url"})
        sleeps = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "sleep" and isinstance(node.func.value, ast.Name) and node.func.value.id == "time"]
        self.assertEqual(sleeps, [], "기다림은 취소 신호를 보며 쪼개 기다린다 — 통째로 자는 호출이 없다")

    def test_every_bypass_is_caught_with_the_same_checker(self):
        self.assertGreaterEqual(len(BYPASSES), 30)
        for label, change in BYPASSES.items():
            with self.subTest(way=label):
                changed = SOURCE + change
                self.assertNotEqual(changed, SOURCE)
                self.assertTrue(support.service_problems(changed, **RULES) or denied(changed), f"우회가 걸리지 않았다: {label}")

    def test_dropping_or_adding_one_allowed_name_is_caught_in_both_directions(self):
        fewer = {"service_imports": {key: value for key, value in SERVICE_IMPORTS.items() if key != "pages_connect"}, "module_names": ("pages_flow",)}
        self.assertTrue(support.service_problems(SOURCE, **{**RULES, **fewer}))
        smaller = {"service_uses": SERVICE_USES - {"pages_flow.cancel_pages_publish"}}
        self.assertTrue(support.service_problems(SOURCE, **{**RULES, **smaller}))
        bigger = {"service_uses": SERVICE_USES | {"pages_flow.preview_publish"}}
        self.assertTrue(support.service_problems(SOURCE, **{**RULES, **bigger}))
        wider = {"ctx_uses": CTX_USES | {"ctx.settings"}}
        self.assertTrue(support.service_problems(SOURCE, **{**RULES, **wider}))

    def test_replacing_a_flow_call_with_another_service_function_changes_the_answer(self):
        changed = SOURCE.replace("pages_flow.merge_check_pages(ctx, project_id)", "pages_flow.preview_publish(ctx, project_id)")
        self.assertNotEqual(changed, SOURCE)
        self.assertTrue(support.service_problems(changed, **RULES))
        changed = SOURCE.replace("pages_connect.check_access(ctx)", "pages_connect.disconnect_folder(ctx)")
        self.assertNotEqual(changed, SOURCE)
        self.assertTrue(support.service_problems(changed, **RULES), "`check_access` 를 더는 부르지 않으면 허용 목록과 달라진다")

    def test_every_service_function_is_called_from_exactly_one_place(self):
        tree = ast.parse(SOURCE)
        calls = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id in MODULE_NAMES:
                calls.setdefault(f"{node.func.value.id}.{node.func.attr}", []).append(node.lineno)
        self.assertEqual(sorted(calls), sorted(SERVICE_USES))
        for name, lines in calls.items():
            self.assertEqual(len(lines), 1, f"{name} 을 부르는 곳이 하나가 아니다: {lines}")

    def test_no_rule_the_new_files_have_to_follow_is_broken_by_the_adapter_source(self):
        import test_ui_1c_source_rules as rules
        self.assertEqual(rules.source_problems("pages_adapter.py", SOURCE), [])


if __name__ == "__main__":
    unittest.main()
