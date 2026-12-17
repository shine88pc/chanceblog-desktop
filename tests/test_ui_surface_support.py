"""어댑터 표면 검사 도우미(`tests/ui_adapter_surface_support.py`, UI1C-BASE B3, 결정 D-948)의 시험 — PySide6 없이 돈다.

도우미는 글 흐름 어댑터의 '서비스를 부르는 길 정확히 N개' 검사를 **복사해 일반화**한 것이다(기존 시험 파일은 한 글자도 안 바뀐다). 지키는 것:
  1) 차분 — 같은 도우미에 글 흐름 어댑터와 **그 허용 목록**(`SERVICE_IMPORTS`·`SERVICE_USES`·`CTX_USES`)을 주면 위반 0 이고, 어댑터에 우회를 덧붙이면(글 흐름 시험이 쓰는 서른세 모양) 기존 시험과 **같은 문장 목록**이 나온다 —
     복사가 규칙을 약하게 만들지 않았다는 증거다. 거부 목록(동적 이름·Qt 파일 도구·쓰기 낱말)도 기존 시험의 것과 같은 집합이다.
  2) 새 어댑터 모양의 합성 소스(서비스 모듈 둘 + `ctx.reading_only()` 하나)에서 올바른 모양은 위반 0, 우회 스물 안팎은 **모두** 걸린다. 거부 목록의 항목마다 **그 이름 때문에** 걸린다.
  3) 서비스 모듈을 함수 안에서만 가져오는 규칙(`late_targets`)이 맨 위 가져오기를 잡는다.
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import test_ui_posts_core as core  # noqa: E402
import ui_adapter_surface_support as support  # noqa: E402

UI_DIR = ROOT / "src" / "chanceblog_desktop" / "ui"
OLD = core.PostsSourceRulesTest("test_the_files_exist")                                   # 기존 시험의 검사를 그대로 부르려고 만든 본보기(시험은 돌지 않는다)
POSTS_MODULES = ("own_posts", "project_service", "review_service", "history_service", "profile_service", "worklog_service", "gate_service", "blog_profile_service")          # 의도적 갱신(POSTEDIT, D-1060): 글 흐름 어댑터가 관문 모듈 별칭(`gate_service` — 분량 줄의 순수 계산 `readable_chars`·기준표 `LENGTH_MIN` 뿐)을 하나 더 가져왔다 · Pages 분야 칩(UXREG-D1-5, D-1167): 블로그 프로필 모듈 별칭(`blog_profile_service` — 분류 이름 읽기 `pages_categories` 뿐)을 하나 더 가져왔다. 기존 검사(`PostsSourceRulesTest.service_problems`)의 module_names 와 같은 모양으로 맞춘다 — 차분 시험의 뜻(도우미 = 기존 검사)은 그대로다
POSTS = dict(service_imports=core.PostsSourceRulesTest.SERVICE_IMPORTS, service_uses=core.PostsSourceRulesTest.SERVICE_USES, ctx_uses=core.PostsSourceRulesTest.CTX_USES, module_names=POSTS_MODULES)
POSTS_SOURCE = (UI_DIR / "posts_adapter.py").read_text(encoding="utf-8")

# 글 흐름 1a·1b 의 시험(`test_the_surface_check_catches_every_way_around_the_nine_calls`·`test_the_new_service_roads_of_1b_are_closed_the_same_way`)이 쓰는 우회 모양을 그대로 옮겼다.
POSTS_BYPASSES = {
    "함수 이름으로 가져오기": "\nfrom ..service.projects import delete_project\n\n\ndef _extra(ctx):\n    delete_project(ctx, 'x')\n",
    "다른 별칭으로 가져오기": "\nfrom ..service import projects as other_name\n\n\ndef _extra(ctx):\n    other_name.delete_project(ctx, 'x')\n",
    "별칭을 다른 이름에 담기": "\n\ndef _extra(ctx):\n    alias = project_service\n    alias.delete_project(ctx, 'x')\n",
    "별칭을 인자로 넘기기": "\n\ndef _extra(ctx):\n    return list(map(project_service.list_projects, [ctx]))[0], dict(vars=project_service)\n",
    "허용 모듈의 다른 속성": "\n\ndef _extra(ctx):\n    project_service.delete_project(ctx, 'x')\n",
    "getattr 로 부르기": "\n\ndef _extra(ctx):\n    getattr(project_service, 'delete_project')(ctx, 'x')\n",
    "서비스 모듈 하나 더": "\nfrom ..service import backup_flow\n",
    "별표 가져오기": "\nfrom ..service.projects import *\n",
    "꾸러미째 가져오기": "\nfrom .. import service\n\n\ndef _extra(ctx):\n    service.projects.delete_project(ctx, 'x')\n",
    "절대 가져오기": "\nimport chanceblog_desktop.service.projects\n",
    "컨텍스트의 다른 속성": "\n\ndef _extra(ctx):\n    ctx.git.push()\n",
    "컨텍스트를 다른 이름에 담기": "\n\ndef _extra(self):\n    context = self._context('read')\n    context.git.push()\n",
    "컨텍스트를 다른 이름에 대입": "\n\ndef _extra(ctx):\n    ctx2 = ctx\n    ctx2.git.push()\n",
    "컨텍스트 즉석 사슬": "\n\ndef _extra(self):\n    self._context('read').git.push()\n",
    "매개변수 이름 바꾸기": "\n\ndef _helper(c):\n    c.git.push()\n\n\ndef _extra(ctx):\n    _helper(ctx)\n",
    "람다로 풀기": "\n\ndef _extra(ctx):\n    return (lambda c: c.git)(ctx)\n",
    "묶음에 넣어 꺼내기": "\n\ndef _extra(ctx):\n    return [x for x in (ctx,)][0].backend\n",
    "컨텍스트로 저장소 열기": "\n\ndef _extra(ctx):\n    ctx.store().delete_project('x')\n",
    "컨텍스트 만들기를 다른 이름에 담기": "\n\ndef _extra(self):\n    other = self._factory(data_dir='x')\n    other.keystore\n",
    "sys.modules 로 서비스 모듈 찾기": "\nimport sys\n\n\ndef _extra(ctx):\n    sys.modules['chanceblog_desktop.service.projects'].delete_project(ctx, 'x')\n",
    "표준 도구를 별칭으로 가져오기": "\nimport sys as _s\n",
    "승인까지 해 버리는 옛 함수 가져오기": "\nfrom ..service.review import issue_naver_package\n",
    "승인까지 해 버리는 옛 함수를 속성으로": "\n\ndef _extra(ctx):\n    review_service.issue_naver_package(ctx, 'x', 'naver_a')\n",
    "발행 기록 모듈의 다른 속성": "\n\ndef _extra(ctx):\n    history_service.delete_history(ctx)\n",
    "작업 로그를 지우는 길": "\n\ndef _extra(ctx):\n    worklog_service.clear_work_log(ctx)\n",
    "프로필을 쓰는 길": "\n\ndef _extra(ctx):\n    profile_service.save_profile(ctx, 'naver_a', {})\n",
    "설정 파일을 직접 읽던 옛 길": "\n\ndef _extra(ctx):\n    return ctx.settings.naver_profile_dicts()\n",
    "네이버 흐름 모듈 가져오기": "\nfrom ..service import naver_flow\n",
    "서비스 모듈 별칭을 다른 이름에 담기": "\n\ndef _extra(ctx):\n    other = review_service\n    other.mark_naver_copied(ctx, 'x', 'naver_a')\n",
    "발행 기록 모듈을 다른 이름으로 가져오기": "\nfrom ..service import history as other_history\n\n\ndef _extra(ctx):\n    other_history.list_history(ctx)\n",
    "프로필 모듈을 별표로 가져오기": "\nfrom ..service.naver_profiles import *\n",
}
QT_BASE = (UI_DIR / "qt" / "post_parts.py").read_text(encoding="utf-8")
QT_SHAPES = {
    "QFile 쓰기 열기": "\nfrom PySide6.QtCore import QFile, QIODevice\n\n\ndef _extra():\n    QFile('a.txt').open(QIODevice.WriteOnly)\n",
    "QSaveFile": "\nfrom PySide6.QtCore import QSaveFile\n",
    "QTextStream": "\n\ndef _extra(device):\n    return QTextStream(device)\n",
    "꾸러미 속성으로": "\n\ndef _extra(QtCore):\n    return QtCore.QFile('a.txt').open(QtCore.QIODevice.OpenModeFlag.Append)\n",
    "폴더 만들기": "\n\ndef _extra(folder):\n    folder.mkpath('x')\n",
    "저장 대화": "\n\ndef _extra(dialog):\n    return dialog.getSaveFileName(None, 'x')\n",
    "설정 파일": "\nfrom PySide6.QtCore import QSettings\n",
}


class SharedHelperMatchesPostsRuleTest(unittest.TestCase):
    """차분 시험 — 도우미가 글 흐름의 기존 검사와 같은 답을 낸다."""

    def test_the_real_posts_adapter_is_clean_for_both_the_old_check_and_the_shared_helper(self):
        self.assertEqual(OLD.service_problems(POSTS_SOURCE), [])
        self.assertEqual(support.service_problems(POSTS_SOURCE, **POSTS), [])

    def test_every_bypass_the_posts_tests_use_gets_exactly_the_same_sentences_from_both(self):
        for label, change in POSTS_BYPASSES.items():
            with self.subTest(way=label):
                changed = POSTS_SOURCE + change
                old, new = OLD.service_problems(changed), support.service_problems(changed, **POSTS)
                self.assertTrue(old, f"기존 시험이 이 우회를 놓쳤다: {label}")
                self.assertEqual(new, old, "도우미가 기존 시험과 다른 답을 냈다 — 복사가 규칙을 바꿨다")

    def test_dropping_one_allowed_import_gets_the_same_answer_from_both(self):
        changed = POSTS_SOURCE.replace("from ..service.previews import PagesParams\n", "")
        self.assertNotEqual(changed, POSTS_SOURCE)
        old, new = OLD.service_problems(changed), support.service_problems(changed, **POSTS)
        self.assertTrue(old)
        self.assertEqual(new, old)

    def test_the_deny_lists_are_the_same_sets_as_the_posts_test_and_every_old_name_is_still_denied(self):
        self.assertEqual(support.DYNAMIC_NAMES, core.PostsSourceRulesTest.DYNAMIC_NAMES)
        self.assertEqual(support.BANNED_STDLIB, core.PostsSourceRulesTest.BANNED_STDLIB)
        self.assertEqual(support.QT_FILE_NAMES, core.PostsSourceRulesTest.QT_FILE_NAMES)
        self.assertEqual(support.QT_WRITE_WORDS, core.PostsSourceRulesTest.QT_WRITE_WORDS)
        self.assertEqual(support.context_names(), core.PostsSourceRulesTest.context_names())

    def test_the_qt_file_tool_check_gives_the_same_answers_as_the_posts_check(self):
        self.assertEqual(support.qt_write_problems(QT_BASE), OLD.qt_write_problems(QT_BASE))
        self.assertEqual(support.qt_write_problems(QT_BASE), [])
        for label, extra in QT_SHAPES.items():
            with self.subTest(shape=label):
                self.assertEqual(support.qt_write_problems(QT_BASE + extra), OLD.qt_write_problems(QT_BASE + extra))
                self.assertTrue(support.qt_write_problems(QT_BASE + extra), f"Qt 파일 도구가 걸리지 않았다: {label}")

    def test_the_helper_is_a_generalisation_not_a_loosening_a_smaller_allow_list_gives_more_problems(self):
        """허용 목록에서 하나를 빼면(어댑터가 쓰는 길을 허용하지 않으면) 도우미가 그것을 위반으로 센다 — 인자가 규칙을 실제로 정한다."""
        smaller = dict(POSTS, service_uses=set(POSTS["service_uses"]) - {"history_service.list_history"})
        problems = support.service_problems(POSTS_SOURCE, **smaller)
        self.assertTrue([item for item in problems if "속성 사용이 허용 목록과 다르다" in item])
        no_ctx = dict(POSTS, ctx_uses=set())
        self.assertTrue([item for item in support.service_problems(POSTS_SOURCE, **no_ctx) if "컨텍스트의 속성 사슬이 허용 목록과 다르다" in item])
        fewer_imports = dict(POSTS, service_imports={key: value for key, value in POSTS["service_imports"].items() if key != "PagesParams"})
        self.assertTrue([item for item in support.service_problems(POSTS_SOURCE, **fewer_imports) if "가져오는 이름이 허용 목록과 다르다" in item])


# 새 어댑터 모양의 합성 소스 — 서비스 모듈 둘과 `ctx.reading_only()` 하나(Pages·Blogger 어댑터의 모양, 설계서 3-3-1)
NEW_BASE = (
    "from ..service import pages_connect, pages_flow\n"
    "from ..service.context import make_context\n\n\n"
    "class ServicePagesProvider:\n"
    "    def __init__(self, data_dir=None, *, context_factory=None):\n"
    "        self._factory = context_factory or make_context\n"
    "        self._data_dir = data_dir\n\n"
    "    def _context(self, action):\n"
    "        return self._factory(data_dir=self._data_dir)\n\n"
    "    def load(self, progress, cancelled):\n"
    "        ctx = self._context('읽기')\n"
    "        return pages_connect.read_connection(ctx)\n\n"
    "    def plan(self, request, progress, cancelled):\n"
    "        ctx = self._context('계획')\n"
    "        return pages_flow.plan_pages_publish(ctx.reading_only(), request)\n"
)
NEW = dict(service_imports={"pages_connect": "chanceblog_desktop.service.pages_connect", "pages_flow": "chanceblog_desktop.service.pages_flow", "make_context": "chanceblog_desktop.service.context.make_context"},
           service_uses={"pages_connect.read_connection", "pages_flow.plan_pages_publish"}, ctx_uses={"ctx.reading_only"}, module_names=("pages_connect", "pages_flow"))
NEW_BYPASSES = {
    "함수 이름으로 가져오기": "\nfrom ..service.pages_flow import run_pages_publish\n\n\ndef _extra(ctx):\n    run_pages_publish(ctx, 'x')\n",
    "다른 별칭으로 가져오기": "\nfrom ..service import pages_flow as other_name\n\n\ndef _extra(ctx):\n    other_name.run_pages_publish(ctx, 'x')\n",
    "별칭을 다른 이름에 담기": "\n\ndef _extra(ctx):\n    alias = pages_flow\n    alias.run_pages_publish(ctx, 'x')\n",
    "별칭을 인자로 넘기기": "\n\ndef _extra(ctx):\n    return dict(vars=pages_flow)\n",
    "허용 모듈의 다른 속성": "\n\ndef _extra(ctx):\n    pages_flow.run_pages_publish(ctx, 'x')\n",
    "getattr 로 부르기": "\n\ndef _extra(ctx):\n    getattr(pages_flow, 'run_pages_publish')(ctx, 'x')\n",
    "서비스 모듈 하나 더": "\nfrom ..service import backup_flow\n",
    "별표 가져오기": "\nfrom ..service.pages_flow import *\n",
    "꾸러미째 가져오기": "\nfrom .. import service\n\n\ndef _extra(ctx):\n    service.pages_flow.run_pages_publish(ctx, 'x')\n",
    "절대 가져오기": "\nimport chanceblog_desktop.service.pages_flow\n",
    "컨텍스트의 다른 속성": "\n\ndef _extra(ctx):\n    ctx.git.push()\n",
    "컨텍스트를 다른 이름에 담기": "\n\ndef _extra(self):\n    context = self._context('read')\n    context.git.push()\n",
    "컨텍스트를 다른 이름에 대입": "\n\ndef _extra(ctx):\n    ctx2 = ctx\n    ctx2.git.push()\n",
    "컨텍스트 즉석 사슬": "\n\ndef _extra(self):\n    self._context('read').git.push()\n",
    "매개변수 이름 바꾸기": "\n\ndef _helper(c):\n    c.git.push()\n\n\ndef _extra(ctx):\n    _helper(ctx)\n",
    "람다로 풀기": "\n\ndef _extra(ctx):\n    return (lambda c: c.git)(ctx)\n",
    "묶음에 넣어 꺼내기": "\n\ndef _extra(ctx):\n    return [x for x in (ctx,)][0].backend\n",
    "컨텍스트로 저장소 열기": "\n\ndef _extra(ctx):\n    ctx.store().delete_project('x')\n",
    "설정을 직접 만지기": "\n\ndef _extra(ctx):\n    ctx.settings.save_repo_path('x')\n",
    "컨텍스트 만들기를 다른 이름에 담기": "\n\ndef _extra(self):\n    other = self._factory(data_dir='x')\n    other.keystore\n",
    "sys.modules 로 서비스 모듈 찾기": "\nimport sys\n\n\ndef _extra(ctx):\n    sys.modules['chanceblog_desktop.service.pages_flow'].run_pages_publish(ctx, 'x')\n",
    "표준 도구를 별칭으로 가져오기": "\nimport sys as _s\n",
    "허용 가져오기 하나 빼기": "!" + NEW_BASE.replace("from ..service.context import make_context\n", ""),
    "허용 호출 하나 빼기": "!" + NEW_BASE.replace("        return pages_connect.read_connection(ctx)\n", "        return None\n"),
    "컨텍스트 허용 호출 빼기": "!" + NEW_BASE.replace("ctx.reading_only()", "None"),
}


class SurfaceHelperRejectsBypassesTest(unittest.TestCase):
    """새 어댑터 모양(서비스 모듈 둘 + `ctx.reading_only()`)에서 올바른 모양은 통과하고 우회는 모두 걸린다."""

    def test_the_good_shape_has_no_problem(self):
        self.assertEqual(support.service_problems(NEW_BASE, **NEW), [])

    def test_every_bypass_is_caught(self):
        self.assertGreaterEqual(len(NEW_BYPASSES), 20)
        for label, change in NEW_BYPASSES.items():
            with self.subTest(way=label):
                changed = change[1:] if change.startswith("!") else NEW_BASE + change
                self.assertNotEqual(changed, NEW_BASE)
                self.assertTrue(support.service_problems(changed, **NEW), f"우회가 걸리지 않았다: {label}")

    def test_every_name_in_the_dynamic_deny_list_is_flagged_for_that_very_name(self):
        for name in sorted(support.DYNAMIC_NAMES):
            with self.subTest(dynamic=name):
                problems = support.service_problems(NEW_BASE + f"\n\ndef _extra(pages_flow):\n    return {name}\n", **NEW)
                self.assertTrue([item for item in problems if item.startswith(f"동적 접근 이름: {name} ")], f"{name} 이 동적 접근 이름으로 걸리지 않았다: {problems}")

    def test_both_context_makers_are_followed_into_the_name_that_holds_the_context(self):
        for owner in ("_context", "_factory"):
            with self.subTest(owner=owner):
                problems = support.service_problems(NEW_BASE + f"\n\ndef _extra(self):\n    other = self.{owner}('read')\n    other.git.push()\n", **NEW)
                self.assertTrue([item for item in problems if "컨텍스트의 속성 사슬" in item], problems)

    def test_the_context_names_are_the_real_context_and_cover_the_dangerous_ones(self):
        names = support.context_names()
        for name in ("git", "backend", "keystore", "store", "settings", "reading_only"):
            self.assertIn(name, names)
        self.assertEqual(support.service_problems(NEW_BASE + "\n\ndef _extra(ctx):\n    return ctx.git\n", **NEW, names_of_context={"git"}) != [], True)

    def test_every_standard_tool_that_reaches_around_the_imports_is_flagged(self):
        for name in sorted(support.BANNED_STDLIB):
            with self.subTest(module=name):
                problems = support.service_problems(NEW_BASE + f"\nimport {name}\n", **NEW)
                self.assertTrue([item for item in problems if item.startswith("표준 도구 가져오기:") and name in item], problems)
                problems = support.service_problems(NEW_BASE + f"\nimport {name} as other\n", **NEW)
                self.assertTrue([item for item in problems if item.startswith("표준 도구 가져오기:")], problems)
                problems = support.service_problems(NEW_BASE + f"\nfrom {name} import x\n", **NEW)
                self.assertTrue([item for item in problems if item.startswith("표준 도구 가져오기:")], problems)


# 서비스 모듈을 함수 안에서만 가져오는 모양 — 앱 시작이 접속 부품을 불러오지 않게(`blogger_flow` 는 맨 위에서 `net.loopback`→`socket` 을 가져온다)
LATE_BASE = (
    "from ..service.context import make_context\n\n\n"
    "class ServicePagesProvider:\n"
    "    def __init__(self, data_dir=None, *, context_factory=None):\n"
    "        self._factory = context_factory or make_context\n"
    "        self._data_dir = data_dir\n\n"
    "    def _context(self, action):\n"
    "        return self._factory(data_dir=self._data_dir)\n\n"
    "    def load(self, progress, cancelled):\n"
    "        from ..service import pages_connect\n"
    "        ctx = self._context('읽기')\n"
    "        return pages_connect.read_connection(ctx)\n\n"
    "    def plan(self, request, progress, cancelled):\n"
    "        from ..service import pages_flow\n"
    "        ctx = self._context('계획')\n"
    "        return pages_flow.plan_pages_publish(ctx.reading_only(), request)\n"
)
LATE = ("chanceblog_desktop.service.pages_connect", "chanceblog_desktop.service.pages_flow")


class LateServiceImportRuleTest(unittest.TestCase):
    def test_imports_inside_function_bodies_pass_and_the_allow_list_still_holds(self):
        self.assertEqual(support.service_problems(LATE_BASE, **NEW, late_targets=LATE), [])
        self.assertEqual(support.top_level_service_imports(LATE_BASE, LATE), [])

    def test_the_same_imports_at_the_top_are_flagged_when_the_rule_is_on_and_not_when_it_is_off(self):
        self.assertEqual(support.service_problems(NEW_BASE, **NEW), [])
        problems = support.service_problems(NEW_BASE, **NEW, late_targets=LATE)
        self.assertEqual(len([item for item in problems if item.startswith("맨 위에서 가져온다")]), 1)
        self.assertEqual(len(support.top_level_service_imports(NEW_BASE, LATE)), 1)

    def test_every_top_of_module_shape_is_flagged(self):
        shapes = {
            "from … import 모듈": "from ..service import pages_flow\n",
            "from …모듈 import 이름": "from ..service.pages_flow import plan_pages_publish\n",
            "별칭": "from ..service import pages_flow as flow\n",
            "절대 가져오기": "import chanceblog_desktop.service.pages_flow\n",
            "try 안": "try:\n    from ..service import pages_flow\nexcept ImportError:\n    pages_flow = None\n",
            "if 안": "if True:\n    from ..service import pages_connect\n",
            "클래스 몸통": "class A:\n    from ..service import pages_flow\n",
            "with 안": "with open('x') as handle:\n    from ..service import pages_flow\n",
        }
        for label, source in shapes.items():
            with self.subTest(shape=label):
                self.assertTrue(support.top_level_service_imports(source, LATE), f"맨 위 가져오기가 걸리지 않았다: {label}")
        for label, source in {"함수 안": "def f():\n    from ..service import pages_flow\n", "메서드 안": "class A:\n    def f(self):\n        from ..service import pages_flow\n", "다른 모듈": "from ..service import backup_flow\n"}.items():
            with self.subTest(fine=label):
                self.assertEqual(support.top_level_service_imports(source, LATE), [], label)


if __name__ == "__main__":
    unittest.main()
