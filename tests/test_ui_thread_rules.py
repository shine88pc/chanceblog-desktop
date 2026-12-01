"""'접속 호출은 화면 스레드가 아니라 작업 스레드' 규칙을 **시험으로 묶는다**(UI1C-BASE B3, 결정 D-948, 설계서 3-3-3·UT-18 — 지금까지는 `docs/SECURITY.md` 의 문서 줄뿐이었다).

규칙(네 겹):
  ① 소스(`ThreadRuleSourceTest`) — 컨트롤러 파일의 모든 `self.provider.<메서드>(…)` 호출은 작업 스레드로 넘기는 일감 안에 있다: 인자가 `(progress, cancelled)` 인 **람다**이거나(그 람다가
     `runner.start(…)`·`self._start(…)` 호출의 인자다) 같은 인자의 **안쪽 함수**(그 이름이 같은 호출에 넘겨진다). 메서드 몸통에서 직접 부르면 화면 스레드에서 도는 것이다.
  ② 소스 — 화면(Qt) 파일은 어댑터 모듈(`…_adapter`·`adapters`)을 가져오지 않는다(예전부터 있던 `shell.py` 의 `style_adapter` 하나만 허용 — 읽기뿐인 어댑터라 접속이 없다).
  ③ 동작(`ThreadRuleBehaviourTest`) — 부른 스레드를 적어 두는 공급자를 컨트롤러에 꽂아 진짜 `JobRunner` 로 돌리면 모든 호출이 **메인 스레드가 아닌 작업 스레드**(`job-…`)에서 불린다.
  ④ 검사기가 빈 검사가 아님 — 합성 소스(우회 모양)는 모두 걸리고 올바른 모양은 걸리지 않으며, 일부러 화면 스레드에서 부르는 합성 컨트롤러는 동작 시험이 잡는다.
컨트롤러 파일(`CONTROLLER_FILES`)과 공급자 클래스는 갈래마다 **덧붙이기만** 한다(UI1C-PAGES: `pages_view.py`·`ui/qt/pages_*.py`, UI1C-BLOGGER: `blogger_view.py`·`ui/qt/blogger_*.py`).
"""
import ast
import re
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import jobs, post_fake, posts, posts_view  # noqa: E402

UI = ROOT / "src" / "chanceblog_desktop" / "ui"
CORE, QT = UI / "core", UI / "qt"
CONTROLLER_FILES = ("posts_view.py", "post_history_view.py", "pages_view.py", "blogger_view.py")                   # 갈래마다 자기 컨트롤러 파일을 덧붙인다(글 흐름의 두 파일이 선례다)
HAND_OFF = ("start", "_start")                                                # 일감을 작업 스레드에 넘기는 호출 이름
ADAPTER_MODULE = re.compile(r"(^|\.)(\w+_adapter|adapters)$")
LEGACY_QT_ADAPTER_IMPORTS = {("shell.py", "style_adapter")}                    # 예전부터 있던 하나 — 읽기뿐인 '문체 참고값' 어댑터(접속 없음)


def parents_of(tree):
    return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


def is_provider_call(node):
    func = node.func if isinstance(node, ast.Call) else None
    return isinstance(func, ast.Attribute) and isinstance(func.value, ast.Attribute) and func.value.attr == "provider" and isinstance(func.value.value, ast.Name) and func.value.value.id == "self"


def hand_off_call(node):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in HAND_OFF


def provider_call_problems(source):
    """`self.provider.<메서드>(…)` 호출 가운데 작업 스레드로 넘기는 일감 안이 아닌 것 → 설명 목록."""
    tree = ast.parse(source)
    parents = parents_of(tree)
    problems = []
    for node in ast.walk(tree):
        if not is_provider_call(node):
            continue
        label = f"{ast.unparse(node.func)} (줄 {node.lineno})"
        current, task, kind = parents.get(node), None, ""
        while current is not None:
            if isinstance(current, ast.Lambda):
                task, kind = current, "lambda"
                break
            if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
                task, kind = current, "def"
                break
            current = parents.get(current)
        if task is None:
            problems.append(f"일감 밖에서 공급자를 부른다: {label}")
            continue
        if [argument.arg for argument in task.args.args] != ["progress", "cancelled"]:
            problems.append(f"일감의 인자가 (progress, cancelled) 가 아니다: {label}")
            continue
        if kind == "lambda":
            holder = parents.get(task)
            holder = parents.get(holder) if isinstance(holder, ast.keyword) else holder
            if not (hand_off_call(holder) and task in list(holder.args) + [keyword.value for keyword in holder.keywords]):
                problems.append(f"람다가 작업 스레드로 넘어가지 않는다(`start`·`_start` 의 인자가 아니다): {label}")
        else:
            outer = parents.get(task)
            while outer is not None and not isinstance(outer, (ast.FunctionDef, ast.AsyncFunctionDef)):
                outer = parents.get(outer)
            if outer is None:
                problems.append(f"메서드 몸통에서 직접 부른다: {label}")
                continue
            passed = [call for call in ast.walk(outer) if hand_off_call(call) and any(isinstance(item, ast.Name) and item.id == task.name for item in call.args)]
            if not passed:
                problems.append(f"안쪽 함수 {task.name} 이 작업 스레드로 넘어가지 않는다: {label}")
    return problems


def qt_adapter_import_problems(source, file_name, legacy=LEGACY_QT_ADAPTER_IMPORTS):
    """화면(Qt) 파일 소스가 어댑터 모듈을 가져오는 곳 → 설명 목록(허용한 옛 하나는 뺀다)."""
    problems = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""] + [f"{node.module or ''}.{alias.name}".strip(".") for alias in node.names]
        else:
            continue
        for name in names:
            if ADAPTER_MODULE.search(name) and (file_name, name.rsplit(".", 1)[-1]) not in legacy:
                problems.append(f"화면 파일이 어댑터를 가져온다: {name} (줄 {node.lineno})")
    return problems


class ThreadRuleSourceTest(unittest.TestCase):
    def test_every_provider_call_of_the_controllers_is_inside_a_job_handed_to_the_runner(self):
        for name in CONTROLLER_FILES:
            with self.subTest(file=name):
                source = (CORE / name).read_text(encoding="utf-8")
                self.assertIn("self.provider.", source, "공급자를 부르는 컨트롤러 파일이어야 이 시험이 빈 시험이 아니다")
                self.assertEqual(provider_call_problems(source), [])

    def test_no_screen_file_imports_an_adapter_module_except_the_one_old_read_only_one(self):
        importing = set()
        for path in sorted(QT.glob("*.py")):
            source = path.read_text(encoding="utf-8")
            self.assertEqual(qt_adapter_import_problems(source, path.name), [], path.name)
            if qt_adapter_import_problems(source, path.name, legacy=()):
                importing.add(path.name)
        self.assertEqual(importing, {name for name, _module in LEGACY_QT_ADAPTER_IMPORTS}, "어댑터를 가져오는 화면 파일은 허용한 옛 하나뿐이다 — 없어지면 이 허용도 지운다")

    def test_the_screen_files_of_the_post_flow_never_name_an_adapter_module(self):
        for path in sorted(QT.glob("post*.py")):
            with self.subTest(file=path.name):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                names = [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names] + [(node.module or "") for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
                self.assertEqual([name for name in names if "adapter" in name], [])

    def test_the_checker_catches_every_way_to_call_the_provider_on_the_screen_thread(self):
        good = ("class C:\n    def start(self):\n        return self.runner.start('k', lambda progress, cancelled: self.provider.load(progress, cancelled))\n\n"
                "    def other(self):\n        def work(progress, cancelled):\n            return self.provider.read(progress, cancelled)\n        return self.runner.start('k', work)\n\n"
                "    def write(self):\n        return self._start('w', {}, lambda progress, cancelled: self.provider.save(1, progress, cancelled), {})\n")
        self.assertEqual(provider_call_problems(good), [])
        bypasses = {
            "메서드 몸통에서 직접": "class C:\n    def go(self):\n        return self.provider.load(None, None)\n",
            "일감 밖에서 한 번 먼저": "class C:\n    def go(self):\n        first = self.provider.load(None, None)\n        return self.runner.start('k', lambda progress, cancelled: first)\n",
            "인자가 없는 람다": "class C:\n    def go(self):\n        return self.runner.start('k', lambda: self.provider.load())\n",
            "인자 이름이 다른 람다": "class C:\n    def go(self):\n        return self.runner.start('k', lambda p, c: self.provider.load(p, c))\n",
            "넘기지 않고 그 자리에서 부르는 람다": "class C:\n    def go(self):\n        return (lambda progress, cancelled: self.provider.load(progress, cancelled))(None, None)\n",
            "다른 함수에 넘기는 람다": "class C:\n    def go(self):\n        return self.helper(lambda progress, cancelled: self.provider.load(progress, cancelled))\n",
            "넘기지 않는 안쪽 함수": "class C:\n    def go(self):\n        def work(progress, cancelled):\n            return self.provider.load(progress, cancelled)\n        return work(None, None)\n",
            "안쪽 함수 인자가 다름": "class C:\n    def go(self):\n        def work():\n            return self.provider.load()\n        return self.runner.start('k', work)\n",
            "모듈 함수에서": "def go(self):\n    return self.provider.load(None, None)\n",
            "클래스 몸통": "class C:\n    first = self.provider.load(None, None)\n",
            "조건식 안": "class C:\n    def go(self):\n        return self.provider.load(None, None) if self.ready else None\n",
        }
        for label, source in bypasses.items():
            with self.subTest(way=label):
                self.assertTrue(provider_call_problems(source), f"우회가 걸리지 않았다: {label}")

    def test_the_adapter_import_checker_catches_every_shape(self):
        for label, source in {"형제 어댑터": "from ..pages_adapter import ServicePagesProvider\n", "어댑터 꾸러미": "from .. import adapters\n", "점 하나 더": "from ...ui import blogger_adapter\n",
                              "절대 가져오기": "import chanceblog_desktop.ui.pages_adapter\n", "별칭": "from ..posts_adapter import ServicePostsProvider as Real\n"}.items():
            with self.subTest(shape=label):
                self.assertTrue(qt_adapter_import_problems(source, "pages_actions.py"), label)
        self.assertEqual(qt_adapter_import_problems("from ..core import jobs\nfrom . import components\n", "pages_actions.py"), [])
        self.assertEqual(qt_adapter_import_problems("from ..style_adapter import ServiceStyleProvider\n", "shell.py"), [])
        self.assertTrue(qt_adapter_import_problems("from ..style_adapter import ServiceStyleProvider\n", "pages_actions.py"), "옛 허용은 `shell.py` 한 곳뿐이다")


def recording_class(base):
    """`base` 공급자의 공개 메서드마다 부른 스레드를 적어 두는 하위 클래스."""
    namespace = {}
    for name in dir(posts.PostsProvider):
        if name.startswith("_") or not callable(getattr(posts.PostsProvider, name)):
            continue

        def make(method):
            def call(self, *args, **kwargs):
                self.threads.setdefault(method, []).append(threading.current_thread())
                return getattr(base, method)(self, *args, **kwargs)
            return call
        namespace[name] = make(name)
    namespace["threads"] = None
    return type("Recording" + base.__name__, (base,), namespace)


SAFE = lambda *args: None  # noqa: E731
NEVER = lambda: False  # noqa: E731


class ThreadRuleBehaviourTest(unittest.TestCase):
    def make(self):
        provider = recording_class(post_fake.FakePostsProvider)("normal")
        provider.threads = {}
        controller = posts_view.PostsController(provider, jobs.JobRunner())
        controller.apply_loaded(post_fake.FakePostsProvider.load_posts(provider, SAFE, NEVER))      # 처음 목록은 기록 없이(시험 준비)
        provider.threads.clear()
        return provider, controller

    @staticmethod
    def run_job(starter):
        results = {}
        status, job = starter(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        if status != "started":
            raise AssertionError(f"일이 시작되지 않았다: {status}")
        job.join(10)
        return results

    def test_every_call_the_controller_makes_runs_on_a_job_thread_and_never_on_the_main_thread(self):
        provider, controller = self.make()
        project_id = provider.add_post("글", "본문")
        controller.start_load(on_done=lambda result, _payload: controller.apply_loaded(result), on_error=lambda *a: None).join(10)
        status, job = controller.start_open(project_id, on_done=lambda *a: None, on_error=lambda *a: None)
        self.assertEqual(status, "started")
        job.join(10)
        controller.open_import()
        self.run_job(lambda **callbacks: controller.start_import("제목", "# 본문\n내용", **callbacks))
        self.assertTrue(provider.threads, "공급자가 한 번도 불리지 않았다 — 시험이 헛돈다")
        self.assertEqual(sorted(provider.threads), ["import_post", "load_post", "load_posts"])
        for method, found in provider.threads.items():
            for thread in found:
                with self.subTest(method=method):
                    self.assertIsNot(thread, threading.main_thread(), "화면 스레드에서 공급자를 불렀다")
                    self.assertTrue(thread.name.startswith("job-"), thread.name)
                    self.assertTrue(thread.daemon, "작업 스레드는 데몬이라 앱을 닫아도 막지 않는다")

    def test_a_controller_that_calls_the_provider_directly_is_caught_by_the_same_recording(self):
        """검사가 헛돌지 않는다 — 일부러 화면 스레드에서 부르는 합성 컨트롤러는 기록이 메인 스레드를 가리킨다."""
        provider = recording_class(post_fake.FakePostsProvider)("normal")
        provider.threads = {}

        class Bad:
            def __init__(self, inner):
                self.provider = inner

            def start_load(self):
                return self.provider.load_posts(SAFE, NEVER)

        Bad(provider).start_load()
        self.assertEqual([thread is threading.main_thread() for thread in provider.threads["load_posts"]], [True])

    def test_the_recording_provider_wraps_every_public_method_of_the_provider_interface(self):
        public = sorted(name for name in dir(posts.PostsProvider) if not name.startswith("_") and callable(getattr(posts.PostsProvider, name)))
        self.assertGreaterEqual(len(public), 10)
        wrapped = recording_class(post_fake.FakePostsProvider)
        for name in public:
            self.assertIn(name, wrapped.__dict__, name)


if __name__ == "__main__":
    unittest.main()
