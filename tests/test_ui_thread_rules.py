"""'접속 호출은 화면 스레드가 아니라 작업 스레드' 규칙을 **시험으로 묶는다**(UI1C-BASE B3, 결정 D-948, 설계서 3-3-3·UT-18 — 지금까지는 `docs/SECURITY.md` 의 문서 줄뿐이었다).

규칙(네 겹):
  ① 소스(`ThreadRuleSourceTest`) — 컨트롤러 파일의 모든 `self.provider.<메서드>(…)` 호출은 작업 스레드로 넘기는 일감 안에 있다: 인자가 `(progress, cancelled)` 인 **람다**이거나(그 람다가
     `runner.start(…)`·`self._start(…)` 호출의 인자다) 같은 인자의 **안쪽 함수**(그 이름이 같은 호출에 넘겨진다). 메서드 몸통에서 직접 부르면 화면 스레드에서 도는 것이다.
  ② 소스 — 화면(Qt) 파일은 어댑터 모듈(`…_adapter`·`adapters`)을 가져오지 않는다(예전부터 있던 `shell.py` 의 `style_adapter` 하나만 허용 — 읽기뿐인 어댑터라 접속이 없다).
  ③ 동작(`ThreadRuleBehaviourTest`) — 부른 스레드를 적어 두는 공급자를 컨트롤러에 꽂아 진짜 `JobRunner` 로 돌리면 모든 호출이 **메인 스레드가 아닌 작업 스레드**(`job-…`)에서 불린다.
  ④ 검사기가 빈 검사가 아님 — 합성 소스(우회 모양)는 모두 걸리고 올바른 모양은 걸리지 않으며, 일부러 화면 스레드에서 부르는 합성 컨트롤러는 동작 시험이 잡는다.
컨트롤러 파일(`CONTROLLER_FILES`)과 공급자 클래스는 갈래마다 **덧붙이기만** 한다(UI1C-PAGES: `pages_view.py`·`ui/qt/pages_*.py`, UI1C-BLOGGER: `blogger_view.py`·`ui/qt/blogger_*.py`).
의도적 갱신(POSTEDIT, D-1063): ① 의 유일한 예외 — 글 컨트롤러가 화면 스레드에서 직접 부르는 **순수 계산 하나**(`measure_body`: 글자만 센다 — 접속·파일·저장소가 없고 10만 자에 약 12밀리초)가 `PURE_PROVIDER_CALLS` 에 있다.
예외가 다른 길을 열지 않는지(이름·인자 모양·실제 몸통이 부르는 것)는 `PureProviderCallTest`, 글 고치기의 길이 나머지 호출을 작업 스레드에서 하는지는 `EditFlowThreadRuleTest` 가 본다.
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
CONTROLLER_FILES = ("posts_view.py", "post_history_view.py", "pages_view.py", "blogger_view.py", "blog_wizard_ctl.py", "assist_view.py", "telegram_view.py")                   # 갈래마다 자기 컨트롤러 파일을 덧붙인다(글 흐름의 두 파일이 선례다)
HAND_OFF = ("start", "_start")                                                # 일감을 작업 스레드에 넘기는 호출 이름
ADAPTER_MODULE = re.compile(r"(^|\.)(\w+_adapter|adapters)$")
LEGACY_QT_ADAPTER_IMPORTS = {("shell.py", "style_adapter")}                    # 예전부터 있던 하나 — 읽기뿐인 '문체 참고값' 어댑터(접속 없음)
PURE_PROVIDER_CALLS = {"posts_view.py": frozenset({"measure_body"})}          # 의도적 갱신(POSTEDIT, D-1063): 화면 스레드에서 바로 불러도 되는 공급자 호출 — 글자만 세는 순수 계산(`measure_body`) 하나, 글 컨트롤러에서만. 이름을 더하려면 `PureProviderCallTest` 의 몸통 검사도 통과해야 한다


def parents_of(tree):
    return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


def is_provider_call(node):
    func = node.func if isinstance(node, ast.Call) else None
    return isinstance(func, ast.Attribute) and isinstance(func.value, ast.Attribute) and func.value.attr == "provider" and isinstance(func.value.value, ast.Name) and func.value.value.id == "self"


def hand_off_call(node):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in HAND_OFF


def provider_call_problems(source, pure=()):
    """`self.provider.<메서드>(…)` 호출 가운데 작업 스레드로 넘기는 일감 안이 아닌 것 → 설명 목록.
    `pure` 에 든 이름(순수 계산 — 의도적 갱신, POSTEDIT D-1063)은 일감 밖에서 불러도 되지만 모양은 '글 하나만 넘기는 호출'이어야 한다(그 밖의 모양은 면제하지 않는다)."""
    tree = ast.parse(source)
    parents = parents_of(tree)
    problems = []
    for node in ast.walk(tree):
        if not is_provider_call(node):
            continue
        label = f"{ast.unparse(node.func)} (줄 {node.lineno})"
        if node.func.attr in pure:
            if len(node.args) != 1 or node.keywords or any(isinstance(argument, ast.Starred) for argument in node.args):
                problems.append(f"순수 계산 호출의 모양이 아니다(인자는 글 하나뿐): {label}")
            continue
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
                self.assertEqual(provider_call_problems(source, pure=PURE_PROVIDER_CALLS.get(name, ())), [])          # 의도적 갱신(POSTEDIT, D-1063): 글 컨트롤러의 순수 계산 하나만 면제(아래 `PureProviderCallTest` 가 면제를 좁게 지킨다)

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


def method_of(source, class_name, method):
    """클래스 안의 메서드 정의(ast) — 없으면 시험이 빨개진다."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method:
                    return item
    raise AssertionError(f"{class_name}.{method} 를 찾지 못했다")


class PureProviderCallTest(unittest.TestCase):
    """글 고치기(POSTEDIT, D-1063) — 컨트롤러가 화면 스레드에서 직접 부르는 공급자 호출은 글자만 세는 `measure_body` 하나뿐이고, 그것이 정말 글자만 세는지를 몸통에서 못박는다(면제가 다른 길을 열지 않게)."""

    PURE = frozenset({"measure_body"})
    FORBIDDEN_NAMES = {"open", "ctx", "subprocess", "socket", "os", "Path", "urllib", "requests", "threading", "time"}
    BODIES = (                                   # (소스 폴더, 파일, 클래스, 몸통이 부르는 것의 정확한 집합) — 서비스의 세는 함수·기준표만이다
        (UI, "posts_adapter.py", "ServicePostsProvider", {"isinstance", "len", "BodyMeasure", "gate_service.readable_chars", "tuple", "gate_service.LENGTH_MIN.items"}),
        (CORE, "post_fake.py", "FakePostsProvider", {"isinstance", "len", "BodyMeasure", "fake_readable_chars", "tuple", "LENGTH_MIN.items"}),
    )

    def test_the_exemption_is_one_name_in_one_controller_and_that_controller_calls_it_in_one_shape(self):
        self.assertEqual(PURE_PROVIDER_CALLS, {"posts_view.py": self.PURE})
        for name in CONTROLLER_FILES:
            if name != "posts_view.py":
                self.assertEqual(PURE_PROVIDER_CALLS.get(name, ()), (), f"{name} 에는 면제가 없다")
        source = (CORE / "posts_view.py").read_text(encoding="utf-8")
        calls = [node for node in ast.walk(ast.parse(source)) if is_provider_call(node) and node.func.attr in self.PURE]
        self.assertGreaterEqual(len(calls), 1, "면제를 쓰는 호출이 없으면 표에서 지운다")
        for node in calls:
            self.assertEqual((len(node.args), len(node.keywords)), (1, 0), "글 하나만 넘긴다")
        self.assertEqual(provider_call_problems(source, pure=self.PURE), [])
        self.assertTrue(provider_call_problems(source), "면제가 없으면 같은 소스가 걸린다 — 면제가 빈 면제가 아니다")

    def test_the_exemption_hides_no_other_call_and_no_other_shape(self):
        caught = {
            "다른 메서드를 직접": "class C:\n    def go(self):\n        return self.provider.load_posts(None, None)\n",
            "순수 이름에 인자 둘": "class C:\n    def go(self, t):\n        return self.provider.measure_body(t, 2)\n",
            "순수 이름에 키워드": "class C:\n    def go(self, t):\n        return self.provider.measure_body(t, extra=1)\n",
            "순수 이름에 별표 인자": "class C:\n    def go(self, t):\n        return self.provider.measure_body(*t)\n",
            "순수 이름에 인자 없음": "class C:\n    def go(self):\n        return self.provider.measure_body()\n",
            "이름만 닮은 다른 메서드": "class C:\n    def go(self, t):\n        return self.provider.measure_body_and_save(t)\n",
            "저장을 직접": "class C:\n    def go(self, request):\n        return self.provider.edit_post(request, None, None)\n",
            "원고 읽기를 직접": "class C:\n    def go(self, pid):\n        return self.provider.load_source(pid, None, None)\n",
        }
        for label, source in caught.items():
            with self.subTest(way=label):
                self.assertTrue(provider_call_problems(source, pure=self.PURE), f"면제가 이 길을 열었다: {label}")
        good = "class C:\n    def go(self, t):\n        return self.provider.measure_body(t)\n"
        self.assertEqual(provider_call_problems(good, pure=self.PURE), [])
        self.assertTrue(provider_call_problems(good), "면제 없이는 같은 호출도 걸린다")
        self.assertEqual(sorted(name for name in dir(posts.PostsProvider) if name.startswith("measure")), ["measure_body"], "순수 계산 이름은 공급자 약속에 하나뿐이다")

    def test_the_real_and_the_fake_body_of_the_pure_count_call_nothing_but_the_counting_functions(self):
        for folder, file_name, class_name, allowed in self.BODIES:
            with self.subTest(file=file_name):
                function = method_of((folder / file_name).read_text(encoding="utf-8"), class_name, "measure_body")
                called = {ast.unparse(node.func) for node in ast.walk(function) if isinstance(node, ast.Call)}
                self.assertEqual(called, allowed, "몸통이 세는 함수 밖의 것을 부른다")
                names = {node.id for node in ast.walk(function) if isinstance(node, ast.Name)}
                self.assertEqual(names & self.FORBIDDEN_NAMES, set(), "접속·파일·프로세스·컨텍스트를 가리키는 이름이 몸통에 있다")
                self.assertEqual([node for node in ast.walk(function) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self"], [], "몸통이 self(컨텍스트·저장소가 달린 곳)를 쓴다")
                self.assertEqual([node for node in ast.walk(function) if isinstance(node, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.With, ast.Try))], [], "몸통에 가져오기·전역·파일 열기·예외 삼키기가 없다")

    def test_a_count_of_the_longest_text_the_screen_accepts_stays_fast_enough_for_a_keystroke(self):
        """10만 자(받아 주는 가장 긴 글)도 한 번 세는 데 걸리는 시간이 키 한 번 사이에 들어온다 — 한참 느려지면(규칙이 바뀌면) 이 면제를 다시 생각해야 한다는 신호다. 느린 PC 에서 가짜 빨강이 나지 않게 한도는 넉넉하다(0.5초)."""
        import time
        from chanceblog_desktop.ui import posts_adapter
        text = ("에너지 절약은 작은 습관에서 시작돼요. " * 5000)[:100000]
        provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: None)          # 세기는 컨텍스트를 쓰지 않는다 — 없어도 돈다
        started = time.perf_counter()
        measure = provider.measure_body(text)
        elapsed = time.perf_counter() - started
        self.assertIsNotNone(measure.chars)
        self.assertLess(elapsed, 0.5, f"한 번 세는 데 {elapsed:.3f}초")


class EditFlowThreadRuleTest(unittest.TestCase):
    """글 고치기의 길도 같은 규칙을 지킨다 — 원고 읽기·고쳐 저장(과 목록·상세 읽기)은 작업 스레드(`job-…`)에서, 순수 분량 세기만 화면 스레드에서 불린다."""

    def test_the_edit_road_calls_the_provider_on_job_threads_except_the_pure_count(self):
        provider = recording_class(post_fake.FakePostsProvider)("normal")
        provider.threads = {}
        controller = posts_view.PostsController(provider, jobs.JobRunner())
        project_id = provider.add_post("글", "본문 한 줄이에요. " * 20)
        controller.apply_loaded(post_fake.FakePostsProvider.load_posts(provider, SAFE, NEVER))
        provider.threads.clear()
        results = {}

        def run(starter, key):
            status, job = starter(on_done=lambda result, _payload: results.setdefault(key, result), on_error=lambda failure, _payload: results.setdefault(key + "-failed", failure))
            self.assertEqual(status, "started", key)
            job.join(10)
            self.assertIn(key, results, results)
            return results[key]

        controller.apply_detail(run(lambda **cb: controller.start_open(project_id, **cb), "detail"))
        kind, _source = controller.apply_source(run(lambda **cb: controller.start_edit("body_start", **cb), "source"))
        self.assertEqual(kind, "edit")
        controller.edit_text_changed("글", "본문 한 줄이에요. " * 20 + "더 썼어요")
        self.assertIn("amount", controller.view()["detail"]["editor"], "분량 줄을 그리는 길 — 순수 세기가 화면 스레드에서 불린다")
        controller.apply_write_ok(run(lambda **cb: controller.start_edit_save("글", controller.edit_body, **cb), "saved"))
        self.assertEqual(controller.edit_mode, "", "저장이 끝나 편집 모드가 끝났다")
        self.assertTrue({"load_post", "load_source", "edit_post", "measure_body"} <= set(provider.threads), sorted(provider.threads))
        for method, found in provider.threads.items():
            for thread in found:
                with self.subTest(method=method):
                    if method in PURE_PROVIDER_CALLS["posts_view.py"]:
                        self.assertIs(thread, threading.main_thread(), "순수 세기는 화면 스레드에서 직접 부른다")
                    else:
                        self.assertIsNot(thread, threading.main_thread(), "화면 스레드에서 공급자를 불렀다")
                        self.assertTrue(thread.name.startswith("job-"), thread.name)


if __name__ == "__main__":
    unittest.main()
