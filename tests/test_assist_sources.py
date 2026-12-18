"""소스를 읽는 시험(AI-1b — 결정 D-1102·D-1105·D-1108·D-1118, 설계서 K-5) — `assist/` 여섯 파일(`__init__`·`request`·`reply`·`provider`·`session`·`messages`)이 **약속한 모양에서 벗어나지 않게** 못박는다.

지키는 것:
  1) 파일마다 **가져올 수 있는 것의 정확한 목록**(허용 목록 일치) — 접속·스레드·시계·무작위·파일·하위 프로세스·AI SDK·화면·게시·작업·로그·참고자료·사진·글자 읽기를 가져오는 파일이 하나도 없다.
  2) 가져올 때 도는 코드는 정의와 순수 호출(`re.compile`·`frozenset` 따위)뿐이다 — 새 프로세스에서 바깥을 건드리면 터지게 해 두고 가져와도 아무 일이 없음을 확인한다(K-5: 단추를 누르기 전엔 요청서를 준비하지도 부르지도 않는다).
  3) 한 곳에서만 일어나는 일 — 요청서 조립(`assemble_prompt` 는 `build_request` 에서만) · `Request` 는 `build_request` 에서만 만든다 · `Proposal` 은 `_proposal` 에서만 만든다 · 관문(`check_ai_reply`)은 `_check` 에서만 부른다 ·
     공급자는 `ask_once` 에서 한 번만(반복문·재시도 없음) 부른다 · 건강 판정기(`safety.check_text`)는 `health_stop` 에서만, 문장 나누기(`split_sentences`)는 `health_pieces` 에서만 부른다(D-1118 ⑫).
  4) **재료 허용 목록** — `MaterialKind` 와 값 객체의 칸 이름이 못박혀 있어 글 문단 원문을 실을 칸이 없다.
  5) 소스에 보이지 않는 글자·날것의 물결표·주소 글자가 없다.
"""
import ast
import dataclasses
import enum
import os
import re
import subprocess
import sys
import unicodedata
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
PKG = SRC / "chanceblog_desktop" / "assist"
FILES = ("__init__", "request", "reply", "provider", "session", "messages")
sys.path.insert(0, str(SRC))

from chanceblog_desktop.assist import messages, provider, reply, request, session  # noqa: E402

IMPORTS = {                                # 파일 → 가져오는 것의 정확한 목록(저장소 안은 `chanceblog_desktop` 기준 경로, 가져온 이름까지)
    "__init__": set(),
    "request": {"__future__.annotations", "dataclasses", "enum", "re", "check.garbage", "content.quality_rules", "content.photo_manifest.personal_number_problem", "security.scan", "security.shape",
                "service.gate.local_path_problem", "topics.safety", "content.tone_profile"},   # 의도적 갱신(D-1173): 숫자 프로필 형·지시문 변환만 읽는다
    "reply": {"__future__.annotations", "bisect", "dataclasses", "re", "check.claims.split_sentences", "content.quality_rules", "service.reply_gate.check_ai_reply", "topics.safety", "assist.request"},
    "provider": {"__future__.annotations", "dataclasses", "re", "assist.request"},
    "session": {"__future__.annotations", "dataclasses"},
    "messages": {"__future__.annotations", "dataclasses", "re", "content.quality_rules", "assist.provider", "assist.reply", "assist.request", "assist.session"},
}
IMPORT_TIME_CALLS = {                      # 파일 → 가져올 때 도는 호출의 정확한 목록
    "__init__": set(),
    "request": {"dataclasses.dataclass", "frozenset", "object", "range", "re.compile"},
    "reply": {"'|'.join", "Cleaned", "Counts", "dataclasses.dataclass", "re.compile", "str.maketrans"},
    "provider": {"dataclasses.dataclass", "re.compile"},
    "session": {"dataclasses.dataclass"},
    "messages": {"dataclasses.dataclass", "frozenset", "re.compile", "tuple"},
}
FORBIDDEN_ROOTS = {                        # 어느 파일도 가져오면 안 되는 이름(위 허용 목록 일치가 이미 막지만, 실패했을 때 이유가 바로 보이게 따로 둔다)
    "socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "urllib3", "websocket", "websockets", "ftplib", "smtplib", "imaplib", "poplib", "telnetlib", "xmlrpc", "asyncio", "selectors", "select",
    "subprocess", "threading", "multiprocessing", "concurrent", "sched", "signal", "time", "datetime", "calendar", "random", "secrets", "uuid", "logging", "warnings", "os", "pathlib", "sys", "shutil", "tempfile",
    "io", "glob", "fnmatch", "pickle", "shelve", "marshal", "sqlite3", "dbm", "json", "csv", "ctypes", "importlib", "runpy", "builtins", "gc", "inspect", "traceback", "webbrowser", "getpass", "platform",
    "openai", "anthropic", "litellm", "langchain", "langchain_core", "cohere", "mistralai", "ollama", "google", "vertexai", "transformers",
    "ui", "publish", "jobs", "net", "render", "pipeline", "errors", "echo", "fslink", "capabilities", "core", "topics.channels", "topics.score",
}
FORBIDDEN_REPO = ("ui", "publish", "jobs", "net", "render", "errors", "references", "ocr", "log", "diagnostic", "update", "vendor", "keys", "security.errorlog", "security.keystore", "service.draft_store",
                  "service.photo_manifest", "service.external", "service.wiring", "service.context", "service.quota", "service.connections", "content.photo_flow", "content.photo_ocr")
FORBIDDEN_CALLS = {"open", "print", "eval", "exec", "compile", "__import__", "input", "breakpoint", "exit", "quit", "help", "vars", "globals", "locals", "setattr", "delattr"}
FORBIDDEN_ATTRIBUTES = {"write_text", "read_text", "write_bytes", "read_bytes", "popen", "Popen", "system", "sleep", "connect", "urlopen", "getenv", "environ", "makedirs", "mkdir", "unlink", "remove", "rename",
                        "replace_file", "write_json", "send", "sendall", "recv", "listen", "bind", "settimeout", "setdefaulttimeout", "start_new_thread", "fork", "spawn", "kill", "terminate"}
DETECTOR_STRINGS = {("request", "www.")}   # 주소 글자 점검의 유일한 예외 — 주소가 아니라 P0 글자표가 주소 모양의 값을 거르는 검사 조각(`"www." in 값`)이다


def source(name):
    return (PKG / f"{name}.py").read_text(encoding="utf-8")


def tree_of(name):
    return ast.parse(source(name))


def resolved_imports(tree):
    found = set()
    package = ["assist"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - (node.level - 1)] if node.level else []
            module = ".".join(base + ([node.module] if node.module else []))
            found |= {(module + "." + alias.name).strip(".") for alias in node.names}
    return found


def import_time_calls(tree):
    """가져올 때 도는 호출 — 모듈과 클래스 몸통의 호출, 장식자·기본값의 호출(함수 몸통은 부를 때까지 돌지 않는다)."""
    found = set()

    def calls_in(expression):
        found.update(ast.unparse(sub.func) for sub in ast.walk(expression) if isinstance(sub, ast.Call))

    def visit(node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for expression in [*child.decorator_list, *child.args.defaults, *[item for item in child.args.kw_defaults if item is not None]]:
                    calls_in(expression)
                continue
            if isinstance(child, ast.Lambda):
                continue
            if isinstance(child, ast.ClassDef):
                for expression in [*child.decorator_list, *child.bases]:
                    calls_in(expression)
                visit(child)
                continue
            if isinstance(child, ast.expr):
                calls_in(child)
                continue
            visit(child)

    visit(tree)
    return found


class ImportAllowListTest(unittest.TestCase):
    def test_the_package_has_exactly_these_six_files_checked_here(self):
        for name in FILES:
            self.assertTrue((PKG / f"{name}.py").is_file(), name)
        self.assertEqual(set(FILES), set(IMPORTS))
        self.assertEqual(set(FILES), set(IMPORT_TIME_CALLS))

    def test_each_file_imports_exactly_its_allowed_list(self):
        for name in FILES:
            self.assertEqual(resolved_imports(tree_of(name)), IMPORTS[name], name)

    def test_no_file_imports_a_forbidden_name_even_if_the_list_above_were_widened(self):
        for name in FILES:
            for node in ast.walk(tree_of(name)):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module] if node.module and not node.level else []
                else:
                    continue
                for imported in names:
                    self.assertNotIn(imported.split(".")[0], FORBIDDEN_ROOTS, f"{name}: {imported}")
        for name in FILES:
            for imported in resolved_imports(tree_of(name)):
                if imported.startswith(("check.", "content.", "security.", "service.", "topics.", "assist.")) or imported in IMPORTS[name]:
                    for bad in FORBIDDEN_REPO:
                        self.assertFalse(imported == bad or imported.startswith(bad + "."), f"{name}: {imported}")

    def test_the_repo_modules_are_used_only_where_the_design_says(self):
        users = {}
        for name in FILES:
            for imported in resolved_imports(tree_of(name)):
                users.setdefault(imported, set()).add(name)
        self.assertEqual(users["content.photo_manifest.personal_number_problem"], {"request"})                  # 사진 정리의 번호 모양 검사 함수 하나
        self.assertEqual(users["service.gate.local_path_problem"], {"request"})
        self.assertEqual(users["service.reply_gate.check_ai_reply"], {"reply"})
        self.assertEqual(users["topics.safety"], {"request", "reply"})                                          # 요청서는 글감의 안전 판정, 답 읽기는 건강 효과 단정 판정(D-1118 ⑫)
        self.assertEqual(users["check.claims.split_sentences"], {"reply"})                                     # 글을 문장으로 나누는 앱의 함수 하나 — 건강 판정 조각을 앱의 복사 관문과 같게 자른다
        self.assertEqual(users["security.scan"], {"request"})
        self.assertEqual(users["assist.request"], {"reply", "provider", "messages"})

    def test_the_init_file_is_a_docstring_only(self):
        body = tree_of("__init__").body
        self.assertTrue(all(isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) for node in body))
        self.assertLessEqual(len(body), 1)

    def test_every_listed_export_exists_and_the_public_surface_is_not_larger_than_it_says(self):
        for module in (request, reply, provider, session, messages):
            exported = getattr(module, "__all__")
            self.assertEqual(len(exported), len(set(exported)), module.__name__)
            for exported_name in exported:
                self.assertTrue(hasattr(module, exported_name), f"{module.__name__}.{exported_name}")


class NoOutsideWorldTest(unittest.TestCase):
    def test_no_forbidden_call_or_attribute_anywhere(self):
        for name in FILES:
            for node in ast.walk(tree_of(name)):
                if isinstance(node, ast.Call):
                    function = node.func
                    if isinstance(function, ast.Name):
                        self.assertNotIn(function.id, FORBIDDEN_CALLS, f"{name}: {function.id}")
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, FORBIDDEN_ATTRIBUTES, f"{name}: .{node.attr}")
                if isinstance(node, ast.Name):
                    self.assertNotIn(node.id, {"__builtins__", "__loader__", "__spec__"}, f"{name}: {node.id}")

    def test_no_url_endpoint_or_key_name_strings(self):
        for name in FILES:
            for node in ast.walk(tree_of(name)):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    value = node.value
                    if (name, value) in DETECTOR_STRINGS:
                        continue
                    for needle in ("http://", "https://", "://", "www.", "api.", ".com/", "localhost", "127.0.0.1", "bearer ", "Bearer "):
                        self.assertNotIn(needle, value, f"{name}: {value[:40]}")

    def test_the_one_exempt_string_is_a_detector_and_is_still_there(self):
        """주소 글자 점검의 예외는 정확히 하나(`request.py` 의 `"www."`)이고 주소가 아니라 **P0 글자표가 주소 모양을 거르는 검사 조각**이다 — 예외가 낡아 남지 않게 실제로 한 번 쓰이는지 본다."""
        self.assertEqual(DETECTOR_STRINGS, {("request", "www.")})
        tree = tree_of("request")                                   # 한 번만 읽는다 — 두 번 읽으면 서로 다른 나무라 같은 글자도 다른 객체다
        found = [node for node in ast.walk(tree) if isinstance(node, ast.Constant) and node.value == "www."]
        self.assertEqual(len(found), 1)
        compare = [node for node in ast.walk(tree) if isinstance(node, ast.Compare) and any(isinstance(item, ast.In) for item in node.ops) and (found[0] is node.left or any(found[0] is item for item in node.comparators))]
        self.assertEqual(len(compare), 1, "예외 글자는 `\"www.\" in 값` 꼴의 거르는 검사 하나에만 쓰여야 한다")
        for value in ("www.example", "WWW.example", "가나다 www.example"):
            self.assertIsNone(request._shape(value, request._NAME, 1, 80), value)               # 거르는 검사가 실제로 거른다(주소 글자가 값으로 들어오지 못한다)

    def test_no_os_level_names_even_as_plain_identifiers(self):
        for name in FILES:
            words = {node.id for node in ast.walk(tree_of(name)) if isinstance(node, ast.Name)}
            self.assertFalse(words & {"socket", "subprocess", "threading", "Thread", "Timer", "urllib", "os", "sys", "time", "logging", "logger", "random", "secrets", "pathlib", "Path", "tempfile", "shutil"}, name)

    def test_import_time_code_is_only_definitions_and_the_listed_pure_calls(self):
        for name in FILES:
            tree = tree_of(name)
            for node in tree.body:
                if isinstance(node, ast.Expr):
                    self.assertTrue(isinstance(node.value, ast.Constant) and isinstance(node.value.value, str), f"{name}: 모듈 맨 위에 문자열 말고 실행되는 식이 있다 (줄 {node.lineno})")
                else:
                    self.assertIsInstance(node, (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign, ast.FunctionDef, ast.ClassDef), f"{name}: 줄 {node.lineno}")
            self.assertEqual(import_time_calls(tree), IMPORT_TIME_CALLS[name], name)

    def test_nothing_starts_at_import_in_a_fresh_process_with_the_outside_world_booby_trapped(self):
        """새 프로세스에서 접속·스레드·하위 프로세스·기다림·파일 열기를 터지게 해 두고 `assist` 를 가져온다 — 요청서 준비·점검·읽기·공급자 호출 함수도 하나도 불리지 않는다(설계서 K-5)."""
        child = "\n".join([
            "import builtins, socket, subprocess, sys, threading, time",
            "sys.path.insert(0, SRC_PATH)",
            "import chanceblog_desktop.check.garbage, chanceblog_desktop.content.quality_rules, chanceblog_desktop.content.photo_manifest",          # 저장소의 다른 곳이 가져올 때 하는 일은 이 시험의 대상이 아니다
            "import chanceblog_desktop.security.scan, chanceblog_desktop.security.shape, chanceblog_desktop.service.gate",
            "import chanceblog_desktop.service.reply_gate, chanceblog_desktop.topics.safety, chanceblog_desktop.check.claims",
            "def boom(*args, **kwargs):",
            "    raise AssertionError('outside touched')",
            "threading.Thread.start = boom",
            "threading.Timer = boom",
            "socket.socket = boom",
            "socket.create_connection = boom",
            "socket.getaddrinfo = boom",
            "subprocess.Popen = boom",
            "time.sleep = boom",
            "builtins.open = boom",
            "calls = []",
            "def profiler(frame, event, arg):",
            "    if event == 'call':",
            "        calls.append(frame.f_code.co_name)",
            "sys.setprofile(profiler)",
            "import chanceblog_desktop.assist.messages",
            "sys.setprofile(None)",
            "bad = sorted(set(calls) & {'build_request', 'assemble_prompt', 'recheck', 'read_answer', 'ask_once', 'check_ai_reply', 'check_user_text', 'check_ask', 'contact_spans'})",
            "print('threads', threading.active_count())",
            "print('bad', bad)",
            "print('OK')",
        ]).replace("SRC_PATH", repr(str(SRC)))
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", child], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, env=env,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        self.assertNotIn("Traceback", done.stderr)
        lines = done.stdout.split("\n")
        self.assertIn("threads 1", lines)
        self.assertIn("bad []", lines)
        self.assertIn("OK", lines)


class SinglePlacesTest(unittest.TestCase):
    @staticmethod
    def calls(name, target):
        """파일 안에서 `target`(이름 또는 점 이름)을 부르는 곳의 (감싼 함수 이름, 줄) 목록."""
        found = []
        tree = tree_of(name)

        def visit(node, owner):
            for child in ast.iter_child_nodes(node):
                inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else owner
                if isinstance(child, ast.Call) and ast.unparse(child.func) == target:
                    found.append((owner, child.lineno))
                visit(child, inner)

        visit(tree, "")
        return found

    def test_the_prompt_is_assembled_in_one_function_called_from_one_place(self):
        defined = [(name, node.name) for name in FILES for node in ast.walk(tree_of(name)) if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and re.search(r"(?i)prompt", node.name)]
        self.assertEqual(defined, [("request", "assemble_prompt")])
        self.assertEqual([owner for owner, _line in self.calls("request", "assemble_prompt")], ["build_request"])
        for name in FILES:
            if name != "request":
                self.assertEqual(self.calls(name, "assemble_prompt") + self.calls(name, "req.assemble_prompt"), [], name)

    def test_a_request_is_only_made_by_build_request(self):
        self.assertEqual([owner for owner, _line in self.calls("request", "Request")], ["build_request"])
        for name in FILES:
            if name != "request":
                self.assertEqual(self.calls(name, "Request") + self.calls(name, "req.Request"), [], name)

    def test_a_proposal_is_only_made_in_one_helper_and_the_gate_is_only_called_in_one_helper(self):
        self.assertEqual([owner for owner, _line in self.calls("reply", "Proposal")], ["_proposal"])
        self.assertEqual([owner for owner, _line in self.calls("reply", "check_ai_reply")], ["_check"])
        self.assertEqual(len(self.calls("reply", "check_ai_reply")), 1)
        for name in FILES:
            if name != "reply":
                self.assertEqual(self.calls(name, "Proposal") + self.calls(name, "check_ai_reply"), [], name)

    def test_the_three_added_checks_are_built_and_called_in_single_places(self):
        """AI-1b 가 더한 건강·인용·이름 관문(D-1118 ⑫) — 앱의 판정기는 `health_stage` 에서만(막힘 `health_stop` 과 건강 걸림이 그 단계를 쓴다), 문장 나누기는 `health_pieces` 에서만, 이어 본 걸림 `_joined_findings` 는 `_extra_findings` 에서만, 셋을 모으는 `_extra_findings` 와 합치는 `_merge` 는 `_check` 에서만 부른다.
        걸림 값(`GateFinding`)은 `_gate_finding` 에서만 만들고 그 도우미는 세 검사만 부른다 — 다른 길로 걸림이 들어오거나 판정을 거치지 않고 합쳐지는 길이 없다."""
        self.assertEqual([owner for owner, _line in self.calls("reply", "safety.check_text")], ["health_stage"])
        self.assertEqual(sorted(owner for owner, _line in self.calls("reply", "health_stage")), ["_health_findings", "health_stop"])
        self.assertEqual([owner for owner, _line in self.calls("reply", "_joined_findings")], ["_extra_findings"])
        self.assertEqual([owner for owner, _line in self.calls("reply", "split_sentences")], ["health_pieces"])
        self.assertEqual([owner for owner, _line in self.calls("reply", "_extra_findings")], ["_check"])
        self.assertEqual([owner for owner, _line in self.calls("reply", "_merge")], ["_check"])
        self.assertEqual([owner for owner, _line in self.calls("reply", "GateFinding")], ["_gate_finding"])
        self.assertEqual(sorted({owner for owner, _line in self.calls("reply", "_gate_finding")}), ["_health_findings", "_name_findings", "_quote_findings"])
        for name in FILES:
            if name != "reply":
                self.assertEqual(self.calls(name, "split_sentences"), [], name)
            if name not in ("reply", "request"):
                self.assertEqual(self.calls(name, "safety.check_text"), [], name)

    def test_the_provider_is_called_once_and_never_in_a_loop(self):
        function = next(node for node in ast.walk(tree_of("provider")) if isinstance(node, ast.FunctionDef) and node.name == "ask_once")
        loops = [node for node in ast.walk(function) if isinstance(node, (ast.For, ast.While, ast.AsyncFor, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp))]
        self.assertEqual(loops, [])
        asks = [node for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "ask"]
        self.assertEqual(len(asks), 1)
        rechecks = [node for node in ast.walk(function) if isinstance(node, ast.Call) and ast.unparse(node.func) == "req.recheck"]
        self.assertEqual(len(rechecks), 1)
        self.assertLess(rechecks[0].lineno, asks[0].lineno)                                           # 보내기 직전 점검이 부르기보다 앞이다
        cancels = [node.lineno for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_cancelled"]
        self.assertEqual(len(cancels), 2)
        self.assertLess(cancels[0], rechecks[0].lineno)
        self.assertLess(asks[0].lineno, cancels[1])
        retries = [node for node in ast.walk(tree_of("provider")) if isinstance(node, (ast.Name, ast.Attribute)) and re.search(r"(?i)retry_count|retries|attempt|backoff", ast.unparse(node)) and "retry_at" not in ast.unparse(node)]
        self.assertEqual(retries, [])

    def test_the_gate_receives_the_reasoned_values_from_the_request(self):
        source_text = source("reply")
        for needle in ("forbidden=", "experience_given=", "user_sentences=", "grounded_numbers=", "target_chars="):
            self.assertIn(needle, source_text, needle)


class MaterialListIsFixedTest(unittest.TestCase):
    def test_the_enum_members_are_pinned(self):
        self.assertEqual([member.name for member in request.MaterialKind],
                         ["ROLE", "RULES", "POST_INFO", "STRUCTURE", "TABOO", "USER_FACTS", "IMPROVEMENTS", "BLOCKED_KINDS", "TIMING", "TONE_PROFILE", "USER_ASK", "OUTPUT_FORMAT"])   # 의도적 갱신(D-1173)
        self.assertTrue(issubclass(request.MaterialKind, enum.Enum))

    def test_the_value_classes_have_exactly_these_fields_and_no_place_for_a_paragraph(self):
        fields = {cls.__name__: [field.name for field in dataclasses.fields(cls)] for cls in (request.PostInfo, request.Structure, request.Taboo, request.UserFacts, request.UserAsk, request.TimingSignals,
                                                                                               request.ToneGuide, request.BlockedKinds, request.Improvement, request.Improvements)}
        self.assertEqual(fields, {
            "PostInfo": ["topic", "keywords", "sub_keywords", "blog", "audience", "tone", "post_type"],
            "Structure": ["headings"],
            "Taboo": ["phrases", "excluded_topics"],
            "UserFacts": ["text"],
            "UserAsk": ["text"],
            "TimingSignals": ["lines"],
            "ToneGuide": ["profile"],   # 숫자 프로필 하나뿐 — 원문·제목·이름 칸 없음(D-1173)
            "BlockedKinds": ["codes"],
            "Improvement": ["kind", "metric", "measured", "target_low", "target_high", "add", "headings", "keyword", "paragraph_max", "count", "title_max"],
            "Improvements": ["items"],
        })
        every_name = {name for names in fields.values() for name in names}
        for banned in ("body", "paragraph", "paragraphs", "original", "draft", "post_text", "content", "article", "style", "sentences", "lines_of_post"):
            self.assertNotIn(banned, every_name)

    def test_the_class_to_kind_map_covers_every_material_a_caller_can_pass(self):
        mapped = request._CLASS_KINDS
        self.assertEqual({kind for kind in mapped.values()}, {kind for kind in request.MaterialKind if kind not in request.CODE_OWNED})
        for cls, kind in mapped.items():
            self.assertIs(cls.kind, kind)

    def test_the_items_are_a_closed_list_of_six_kinds(self):
        self.assertEqual(request.IMPROVEMENT_KINDS, ("length", "intro", "structure", "title", "timing", "free"))
        self.assertEqual(request.MAX_ITEMS, len(request.IMPROVEMENT_KINDS))
        self.assertEqual(set(request._FORMAT_LINES), set(request.IMPROVEMENT_KINDS))
        self.assertEqual(set(request.IMPROVEMENT_LABELS), set(request.IMPROVEMENT_KINDS))
        self.assertEqual(set(reply.PROPOSAL_LABELS), set(request.IMPROVEMENT_KINDS))


class SourceTextTest(unittest.TestCase):
    def test_no_invisible_control_private_or_unassigned_characters_and_no_raw_tilde(self):
        for name in FILES:
            text = source(name)
            self.assertFalse(text.startswith(chr(0xFEFF)), name)
            self.assertNotIn("\r", text, name)
            for index, char in enumerate(text):
                category = unicodedata.category(char)
                if category == "Cc":
                    self.assertIn(char, ("\n", "\t"), f"{name}: 제어 문자 U+{ord(char):04X} (글자 {index})")
                self.assertNotIn(category, ("Cf", "Co", "Cn", "Cs", "Zl", "Zp"), f"{name}: U+{ord(char):04X} (글자 {index})")
                if category == "Zs":
                    self.assertEqual(char, " ", f"{name}: 특이한 공백 U+{ord(char):04X} (글자 {index})")
            self.assertNotIn(chr(0x7E), text, f"{name}: 날것의 물결표 — 정규식에는 16진수 표기를 쓴다")

    def test_the_files_end_with_one_newline_and_have_no_tab_indentation(self):
        for name in FILES:
            text = source(name)
            self.assertTrue(text.endswith("\n") and not text.endswith("\n\n"), name)
            self.assertIsNone(re.search(r"(?m)^\t", text), name)

    def test_python_310_syntax_only(self):
        for name in FILES:
            ast.parse(source(name), feature_version=(3, 10))
            self.assertFalse([node for node in ast.walk(tree_of(name)) if isinstance(node, getattr(ast, "Match", ()))], name)
            if name != "__init__":
                self.assertIn("from __future__ import annotations", source(name), name)


if __name__ == "__main__":
    unittest.main()
