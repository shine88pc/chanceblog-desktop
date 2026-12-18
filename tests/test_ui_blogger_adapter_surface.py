"""Blogger 어댑터(`ui/blogger_adapter.py`)가 서비스와 맺는 모든 연결이 허용 목록과 **정확히 같음**을 못박는 소스 규칙 시험(UI1C-BLOGGER B2, 결정 D-935, 설계서 3-3-1·6-2·UT-21·UT-22) — PySide6·서비스 실행 없이 돈다.
B3 의 검사 도우미(`ui_adapter_surface_support`)에 이 어댑터의 허용 목록을 준다: 서비스 함수 **정확히 열둘**(읽기 넷·쓰기 여덟 — 읽기 넷째는 INPUTS-2 B 의 `blogger_blogs.list_blogs`, 쓰기 여덟째는 앱 토글 D-1176 의 `blogger_switch.set_switch`) · 서비스 모듈은 함수 안에서만 가져옴 · 컨텍스트 사슬은 `ctx.reading_only` 하나 ·
`capabilities`·`external`·`gitrepo`·`keystore`·`connections`·`SecretFields`·`naver_flow`·`pages_flow` 를 가져오지 않음 · 대표 사진(`hero`)을 주지 않음 · 비밀을 받지 않음. 우회 모양은 모두 걸린다.
"""
import ast
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import test_ui_1c_source_rules as source_rules  # noqa: E402
import ui_adapter_surface_support as support  # noqa: E402

UI_DIR = ROOT / "src" / "chanceblog_desktop" / "ui"
SOURCE = (UI_DIR / "blogger_adapter.py").read_text(encoding="utf-8")
SERVICE = "chanceblog_desktop.service."
IMPORTS = {"make_context": SERVICE + "context.make_context", "blogger_flow": SERVICE + "blogger_flow", "blogger_review": SERVICE + "blogger_review", "projects": SERVICE + "projects", "blogger_blogs": SERVICE + "blogger_blogs", "blogger_switch": SERVICE + "blogger_switch"}
USES = {"blogger_flow.status", "blogger_flow.login", "blogger_flow.check", "blogger_flow.disconnect", "blogger_flow.save_draft",
        "blogger_review.read_review", "blogger_review.request_review", "blogger_review.grant_approval", "blogger_review.revoke_approval", "projects.show_project",
        "blogger_blogs.list_blogs", "blogger_switch.set_switch"}                                                                  # 내 블로그 가져오기(INPUTS-2 B, D-1129) — 읽기 전용 접속 하나(서비스 관문이 스위치를 읽는다)
CTX_USES = {"ctx.reading_only"}
MODULES = ("blogger_flow", "blogger_review", "projects", "blogger_blogs", "blogger_switch")
LATE = tuple(SERVICE + name for name in MODULES)
RULES = dict(service_imports=IMPORTS, service_uses=USES, ctx_uses=CTX_USES, module_names=MODULES, late_targets=LATE)
FORBIDDEN_IMPORT_PARTS = {"capabilities", "external", "gitrepo", "keystore", "connections", "SecretFields", "naver_flow", "pages_flow", "pages_connect", "backend", "wiring", "net", "publish", "update", "socket", "subprocess", "webbrowser",
                          "ssl", "urllib", "http", "PySide6"}

BYPASSES = {
    "함수 이름으로 가져오기": "\nfrom ..service.blogger_flow import forget\n\n\ndef _extra(ctx):\n    forget()\n",
    "다른 별칭으로 가져오기": "\nfrom ..service import blogger_flow as other_name\n\n\ndef _extra(ctx):\n    other_name.forget()\n",
    "별칭을 다른 이름에 담기": "\n\ndef _extra(ctx):\n    alias = blogger_flow\n    alias.forget()\n",
    "별칭을 인자로 넘기기": "\n\ndef _extra(ctx):\n    return dict(vars=blogger_review)\n",
    "허용 모듈의 다른 속성(흐름)": "\n\ndef _extra(ctx):\n    blogger_flow.forget()\n",
    "허용 모듈의 다른 속성(검토)": "\n\ndef _extra(ctx):\n    blogger_review.preview_blogger(ctx, 'x', 'en')\n",
    "허용 모듈의 다른 속성(글)": "\n\ndef _extra(ctx):\n    projects.new_project(ctx, 'x', 'y')\n",
    "허용 모듈의 다른 속성(블로그 목록)": "\n\ndef _extra(ctx):\n    blogger_blogs.fetch_blogs(ctx, 'blogger_en')\n",
    "블로그 목록 함수 이름으로 가져오기": "\nfrom ..service.blogger_blogs import list_blogs\n\n\ndef _extra(ctx):\n    list_blogs(ctx, 'blogger_en')\n",
    "블로그 목록 별칭을 다른 이름에 담기": "\n\ndef _extra(ctx):\n    alias = blogger_blogs\n    alias.list_blogs(ctx, 'blogger_en')\n",
    "getattr 로 부르기": "\n\ndef _extra(ctx):\n    getattr(blogger_flow, 'forget')()\n",
    "서비스 모듈 하나 더": "\nfrom ..service import pages_flow\n",
    "별표 가져오기": "\nfrom ..service.blogger_flow import *\n",
    "꾸러미째 가져오기": "\nfrom .. import service\n\n\ndef _extra(ctx):\n    service.blogger_flow.forget()\n",
    "절대 가져오기": "\nimport chanceblog_desktop.service.blogger_flow\n",
    "컨텍스트의 다른 속성": "\n\ndef _extra(ctx):\n    ctx.git.push()\n",
    "컨텍스트의 보관소": "\n\ndef _extra(ctx):\n    ctx.get_keystore()\n",
    "컨텍스트의 글 저장소": "\n\ndef _extra(ctx):\n    ctx.store().delete_project('x')\n",
    "컨텍스트를 다른 이름에 담기": "\n\ndef _extra(self):\n    context = self._context('read')\n    context.git.push()\n",
    "컨텍스트를 다른 이름에 대입": "\n\ndef _extra(ctx):\n    ctx2 = ctx\n    ctx2.git.push()\n",
    "컨텍스트 즉석 사슬": "\n\ndef _extra(self):\n    self._context('read').keystore.get('x')\n",
    "컨텍스트 만들기를 다른 이름에 담기": "\n\ndef _extra(self):\n    other = self._factory(data_dir='x')\n    other.keystore\n",
    "sys.modules 로 서비스 모듈 찾기": "\nimport sys\n\n\ndef _extra(ctx):\n    sys.modules['chanceblog_desktop.service.blogger_flow'].forget()\n",
    "표준 도구를 별칭으로 가져오기": "\nimport sys as _s\n",
    "맨 위에서 흐름 가져오기": "\nfrom ..service import blogger_flow as early\n",
}


def imported_parts(source):
    parts = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            parts |= {piece for alias in node.names for piece in alias.name.split(".")}
        elif isinstance(node, ast.ImportFrom):
            parts |= set((node.module or "").split(".")) | {alias.name for alias in node.names}
    return parts


class BloggerAdapterShapeTest(unittest.TestCase):
    def test_the_real_adapter_follows_the_allow_list_exactly(self):
        self.assertEqual(support.service_problems(SOURCE, **RULES), [])

    def test_the_allow_list_is_exactly_ten_service_functions(self):
        self.assertEqual(len(USES - {"blogger_blogs.list_blogs", "blogger_switch.set_switch"}), 10)                                  # 이름은 그대로 — UI1C-BLOGGER 가 정한 열 가지는 지금도 정확히 열이다(INPUTS-2 B 가 읽기 하나를 더했다 — 바로 아래 '열하나' 시험)
        self.assertEqual({item.split(".")[0] for item in USES}, set(MODULES))

    def test_the_allow_list_is_exactly_twelve_service_functions(self):
        self.assertEqual(len(USES), 12)                                                                  # 열 가지 + 내 블로그 가져오기(INPUTS-2 B, D-1129) + 앱 토글 `blogger_switch.set_switch`(D-1176)
        self.assertIn("blogger_blogs.list_blogs", USES)
        self.assertIn("blogger_switch.set_switch", USES)

    def test_every_service_module_is_imported_inside_a_function_only(self):
        self.assertEqual(support.top_level_service_imports(SOURCE, LATE), [])
        names = [node.name for node in ast.walk(ast.parse(SOURCE)) if isinstance(node, ast.FunctionDef)]
        for helper in ("_flow", "_review", "_project", "_blogs", "_switch"):
            self.assertIn(helper, names)

    def test_the_adapter_never_imports_the_switch_reader_the_secret_store_or_a_connection_part(self):
        found = imported_parts(SOURCE) & FORBIDDEN_IMPORT_PARTS
        self.assertEqual(found, set(), "스위치는 서비스 관문이 읽고 비밀은 서비스가 쓴다 — 어댑터는 오류 코드만 본다")

    def test_the_adapter_receives_no_secret_and_has_no_secret_call(self):
        for node in ast.walk(ast.parse(SOURCE)):
            if isinstance(node, ast.Call):
                called = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
                self.assertNotIn(called, {"take", "reveal", "into", "getattr", "setattr", "eval", "exec"}, called)

    def test_the_adapter_never_hands_a_hero_picture_to_the_service(self):
        """승인한 요약에는 대표 사진이 없어 주면 승인한 글과 다른 글이 나간다(A4 한계) — 어떤 호출도 `hero` 낱말 인자를 주지 않는다."""
        for node in ast.walk(ast.parse(SOURCE)):
            if isinstance(node, ast.Call):
                self.assertNotIn("hero", [keyword.arg for keyword in node.keywords])
        self.assertNotIn("hero=", SOURCE.replace("`hero`", "").split('"""', 2)[2])

    def test_the_save_call_hands_over_the_labels_of_the_review_and_a_true_confirmation(self):
        calls = [node for node in ast.walk(ast.parse(SOURCE)) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_flow" and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == "save_draft"]
        self.assertEqual(len(calls), 1)
        keywords = {keyword.arg: keyword.value for keyword in calls[0].keywords}
        self.assertEqual(set(keywords), {"confirmed", "tags"})
        self.assertIsInstance(keywords["confirmed"], ast.Constant)
        self.assertIs(keywords["confirmed"].value, True)
        self.assertIn("reviewed.tags", ast.unparse(keywords["tags"]))

    def test_every_provider_method_is_public_with_the_job_signature(self):
        tree = ast.parse(SOURCE)
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ServiceBloggerProvider")
        public = [item for item in cls.body if isinstance(item, ast.FunctionDef) and not item.name.startswith("_")]
        self.assertEqual([item.name for item in public], ["load_state", "load_post_state", "login", "check_blog", "list_blogs", "disconnect", "review", "approve", "revoke", "set_switch", "save_draft"])
        for item in public:
            self.assertEqual([arg.arg for arg in item.args.args][-2:], ["progress", "cancelled"], item.name)


class BloggerAdapterBypassesAreCaughtTest(unittest.TestCase):
    def test_every_bypass_gets_a_problem(self):
        for label, extra in BYPASSES.items():
            with self.subTest(way=label):
                self.assertTrue(support.service_problems(SOURCE + extra, **RULES), f"우회가 걸리지 않았다: {label}")

    def test_the_new_file_source_rules_catch_the_switch_reader_a_gate_call_and_a_publish_word_in_this_file(self):
        """서비스 가져오기 검사 도우미가 아니라 새 UI 파일 소스 규칙(`UiSourceRulesTest`)이 맡는 우회 — 스위치 읽는 모듈 가져오기·관문 함수 부르기·공개 낱말·열기 낱말."""
        self.assertEqual(source_rules.source_problems("blogger_adapter.py", SOURCE), [])
        for label, extra in {"스위치 읽는 모듈": "\nfrom .. import capabilities\n", "관문 함수": "\n\ndef _extra(ctx):\n    require_net('x', 'y')\n", "공개 낱말": "\n\ndef _extra(ctx):\n    return ctx.publish()\n",
                             "열기 낱말": "\nfrom PySide6.QtGui import QDesktopServices\n"}.items():
            with self.subTest(way=label):
                self.assertTrue(source_rules.source_problems("blogger_adapter.py", SOURCE + extra), label)

    def test_dropping_one_allowed_use_or_import_is_caught_too(self):
        smaller_uses = dict(RULES, service_uses=USES - {"blogger_review.read_review"})
        self.assertTrue([item for item in support.service_problems(SOURCE, **smaller_uses) if "속성 사용이 허용 목록과 다르다" in item])
        fewer_imports = dict(RULES, service_imports={key: value for key, value in IMPORTS.items() if key != "projects"}, module_names=("blogger_flow", "blogger_review", "blogger_blogs"))
        self.assertTrue([item for item in support.service_problems(SOURCE, **fewer_imports) if "가져오는 이름이 허용 목록과 다르다" in item])
        no_ctx = dict(RULES, ctx_uses=set())
        self.assertTrue([item for item in support.service_problems(SOURCE, **no_ctx) if "컨텍스트의 속성 사슬이 허용 목록과 다르다" in item])


if __name__ == "__main__":
    unittest.main()
