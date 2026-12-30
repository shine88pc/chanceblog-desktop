"""1c 화면(Pages·Blogger·열린 스위치 읽기)의 **새 UI 파일**이 지켜야 할 소스 규칙(UI1C-BASE B3, 결정 D-948, 설계서 6-6·UT-02·UT-04·UT-06·UT-20) — '허용 목록 새 곳 0' 을 파일마다 못박는다. PySide6 없이 돈다.

새 UI 파일을 **글롭**으로 찾아 시험 안의 **기대 목록과 양방향으로 같음**을 먼저 본다(글롭이 아무것도 못 찾아 조용히 통과하는 길과 새 파일이 규칙 밖에 있는 길을 함께 막는다). 갈래마다 자기 파일을 `EXPECTED` 에 **덧붙이기만** 한다.
그다음 파일마다 `source_problems` 가 아래를 본다: ① 밖으로 나가는 길을 가져오지 않는다(소켓·하위 프로세스·웹 클라이언트 …) ② 브라우저·접속 Qt 이름이 없다 ③ 열기 낱말이 없다(`pages_*` 는 `url_opener` 도) ④ 스위치 상수 이름이 없고
`capabilities` 는 `open_state.py` 만 가져온다 ⑤ 관문 함수를 부르지 않는다 ⑥ 발행 정지 변수 이름이 없다 ⑦ 올리기 인자 글자열(`refs/heads`·`refspec`·`--force`·`:main`)이 없다 ⑧ 링크를 다루는 파일은 열기를 부르지 않는다
⑨ 타이머·`while True`·`time.sleep` 이 없다 ⑩ 이름이 `post` 로 시작하지 않는다 ⑪ Blogger 쪽에 공개·삭제 낱말이 없다 ⑫ 비밀을 받는 `.take(`·`reveal(`·`.into(` 가 없다 ⑬ `ui/core` 는 PySide6·서비스·화면 층을 가져오지 않고 영어 낱말 photo 가 없다
⑭ 내장 `open(`·`print(`·`exec(`·`eval(` 이 없다 ⑮ 파이썬 3.10 문법이다. 검사기가 헛돌지 않음은 합성 소스(규칙마다 걸리는 것 하나 이상)로 본다.
"""
import ast
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import test_source_rules_outgoing as outgoing  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402

UI = ROOT / "src" / "chanceblog_desktop" / "ui"
PATTERNS = ("core/open_state.py", "core/pages*.py", "core/blogger*.py", "pages_adapter.py", "blogger_adapter.py", "qt/pages_*.py", "qt/blogger_*.py")
# 갈래마다 자기 파일을 덧붙인다(UI1C-PAGES: 순수 층·어댑터·Qt, UI1C-BLOGGER: 같은 모양) — 글롭이 찾은 파일 = 이 목록의 합집합
EXPECTED = {
    "UI1C-BASE": ("core/open_state.py",),
    "UI1C-PAGES": ("core/pages.py", "core/pages_fake.py", "core/pages_rules.py", "core/pages_text.py", "core/pages_view.py", "pages_adapter.py", "qt/pages_actions.py", "qt/pages_area.py", "qt/pages_card.py"),
    "UI1C-BLOGGER": ("core/blogger.py", "core/blogger_fake.py", "core/blogger_rules.py", "core/blogger_text.py", "core/blogger_view.py", "blogger_adapter.py", "qt/blogger_actions.py", "qt/blogger_card.py", "qt/blogger_post_card.py"),
}
OPENER_WORDS = {"openUrl", "QDesktopServices", "webbrowser", "startfile", "open_new", "open_new_tab"}
PAGES_OPENER_WORDS = OPENER_WORDS | {"url_opener", "_url_opener", "qt_open_url"}
LINK_OPENERS = {"openUrl", "open_new", "open_new_tab", "startfile", "qt_open_url", "_url_opener", "_opener", "url_opener", "open_url"}      # `tests/test_pages_compare_link.py` 의 `NeverOpenedTest.OPENERS` 와 같다
GATE_FUNCTIONS = {"require_external_write", "require_net", "require_local_ocr", "require_update_apply"}
GIT_STRINGS = ("refs/heads", "refspec", "--force", ":main")
TIMER_NAMES = {"QTimer", "Timer", "sched"}
BLOGGER_WORDS = {"isDraft", "publish", "LIVE", "delete", "patch", "revert", "unpublish", "PUT", "DELETE", "PATCH"}
BUILTIN_CALLS = {"open", "print", "exec", "eval", "compile", "__import__"}
SECRET_CALLS = {"take", "reveal", "into"}
BANNED_MODULES = set(outgoing.OUTGOING_MODULES)
BANNED_QT = set(outgoing.QT_NAMES) | set(outgoing.QT_MODULES) | set(outgoing.PROCESS_NAMES)


def found_files():
    names = set()
    for pattern in PATTERNS:
        names |= {path.relative_to(UI).as_posix() for path in UI.glob(pattern) if path.is_file()}
    return sorted(names)


def expected_files():
    return sorted({name for names in EXPECTED.values() for name in names})


def docstring_nodes(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
            found.add(node.body[0].value)
    return found


def identifiers(tree):
    """코드의 이름들 — (이름 글, 줄): 이름·속성·글자열(설명 글은 뺀다)·가져오는 이름."""
    docs = docstring_nodes(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            yield node.id, node.lineno
        elif isinstance(node, ast.Attribute):
            yield node.attr, node.lineno
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node not in docs:
            yield node.value, node.lineno
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                yield alias.name.split(".")[-1], node.lineno
                yield alias.name, node.lineno


def source_problems(rel, source):
    """새 UI 파일 하나(`rel` 은 `ui/` 아래 상대 경로)가 지키지 않은 규칙 → 설명 목록."""
    name, problems = Path(rel).name, []
    in_core = rel.startswith("core/")
    try:
        tree = ast.parse(source, feature_version=(3, 10))
    except SyntaxError as error:
        return [f"파이썬 3.10 문법이 아니다: {error.msg} (줄 {error.lineno})"]
    names = list(identifiers(tree))
    if name.startswith("post"):
        problems.append("파일 이름이 post 로 시작한다 — 글 흐름 규칙이 자동으로 걸린다(F-12)")
    # ① 밖으로 나가는 길
    for node in ast.walk(tree):
        modules = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            modules = [node.module or ""]
        for module in modules:
            top = module.split(".")[0]
            if top in BANNED_MODULES and not (module == "urllib.parse" or (top == "urllib" and isinstance(node, ast.ImportFrom) and node.module == "urllib.parse")):
                problems.append(f"밖으로 나가는 길을 가져온다: {module} (줄 {node.lineno})")
        if isinstance(node, ast.ImportFrom) and node.level == 0 and (node.module or "") == "urllib":
            problems += [f"밖으로 나가는 길을 가져온다: urllib.{alias.name} (줄 {node.lineno})" for alias in node.names if alias.name != "parse"]
    # ② 브라우저·접속 Qt 이름
    problems += [f"브라우저·접속 Qt 이름: {word} (줄 {line})" for word, line in names if word in BANNED_QT]
    # ③ 열기 낱말
    words = PAGES_OPENER_WORDS if name.startswith("pages") else OPENER_WORDS
    problems += [f"열기 낱말: {word} (줄 {line})" for word, line in names if word in words]
    # ④ 스위치
    problems += [f"스위치 이름을 쓴다: {word} (줄 {line})" for word, line in names if word in capabilities.SWITCH_NAMES]
    if rel != "core/open_state.py":
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                parts = [alias.name for alias in node.names] + ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                if any("capabilities" in piece.split(".") for piece in parts):
                    problems.append(f"스위치를 읽는 모듈을 가져온다 — `open_state` 하나만 가져온다 (줄 {node.lineno})")
    # ⑤ 관문 함수
    problems += [f"관문 함수를 부른다: {word} (줄 {line})" for word, line in names if word in GATE_FUNCTIONS]
    # ⑥ 발행 정지 변수
    if "PIPELINE_PAUSE" in source:
        problems.append("발행 정지 변수 이름이 있다")
    # ⑦ 올리기 인자 글자열
    docs = docstring_nodes(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node not in docs:
            problems += [f"올리기 인자 글자열: {needle} (줄 {node.lineno})" for needle in GIT_STRINGS if needle in node.value]
    # ⑧ 링크와 열기
    handles_link = any(isinstance(node, ast.Name) and node.id == "compare_link" or isinstance(node, ast.Attribute) and node.attr in ("compare_link", "link") for node in ast.walk(tree))
    if handles_link:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                called = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
                if called in LINK_OPENERS or (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "webbrowser"):
                    problems.append(f"링크를 다루는 파일이 열기를 부른다: {called} (줄 {node.lineno})")
    # ⑨ 타이머
    problems += [f"타이머·반복: {word} (줄 {line})" for word, line in names if word in TIMER_NAMES]
    for node in ast.walk(tree):
        if isinstance(node, ast.While) and isinstance(node.test, ast.Constant) and node.test.value is True:
            problems.append(f"타이머·반복: while True (줄 {node.lineno})")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "sleep" and isinstance(node.func.value, ast.Name) and node.func.value.id == "time":
            problems.append(f"타이머·반복: time.sleep (줄 {node.lineno})")
    # ⑪ Blogger 낱말
    if name.startswith("blogger"):
        problems += [f"Blogger 쪽에 공개·삭제 낱말: {word} (줄 {line})" for word, line in names if word in BLOGGER_WORDS]
    # ⑫ 비밀
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
            if called in SECRET_CALLS:
                problems.append(f"비밀을 새 곳에서 받는다: {called}( (줄 {node.lineno})")
    # ⑬ ui/core
    if in_core:
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                pieces = [alias.name for alias in node.names] + ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                parts = {part for piece in pieces for part in piece.split(".")}
                if "PySide6" in parts or "service" in parts or "qt" in parts:
                    problems.append(f"순수 층이 화면 도구·서비스·화면 층을 가져온다 (줄 {node.lineno})")
        if "photo" in source.lower():
            problems.append("ui/core 소스에 영어 낱말 photo 가 있다(`test_ui_photo_core` 의 표)")
    # ⑭ 내장 호출
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in BUILTIN_CALLS:
            problems.append(f"내장 호출: {node.func.id}( (줄 {node.lineno})")
    return problems


def imports_capabilities(tree):
    """이 소스가 `capabilities` 를 가져오나(`from ... import capabilities`·`from ...capabilities import …`·`import …capabilities`)."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            pieces = [alias.name for alias in node.names] + ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            if any("capabilities" in piece.split(".") for piece in pieces):
                return True
    return False


class UiSourceRulesTest(unittest.TestCase):
    def test_the_glob_finds_exactly_the_expected_new_ui_files_in_both_directions(self):
        self.assertEqual(found_files(), expected_files(), "새 UI 파일이 기대 목록과 다르다 — 새 파일은 갈래의 기대 목록(`EXPECTED`)에 덧붙이고, 없어진 파일은 목록에서 뺀다")
        self.assertTrue(found_files(), "글롭이 아무것도 못 찾으면 이 시험은 빈 시험이다")

    def test_every_expected_file_exists_and_follows_every_rule(self):
        for rel in expected_files():
            with self.subTest(file=rel):
                path = UI / rel
                self.assertTrue(path.is_file(), rel)
                self.assertEqual(source_problems(rel, path.read_text(encoding="utf-8")), [])

    def test_only_the_open_state_module_imports_the_switch_reader_among_the_new_files(self):
        importers = [rel for rel in found_files() if imports_capabilities(ast.parse((UI / rel).read_text(encoding="utf-8")))]
        self.assertEqual(importers, ["core/open_state.py"], "스위치를 읽는 새 UI 파일은 `open_state` 하나뿐이다")

    def test_the_existing_readers_of_the_switches_are_the_known_ones_and_the_new_files_add_none(self):
        """새 파일이 아닌 옛 읽는 곳은 늘리지 않았다 — `settings_view` 의 '외부 게시' 판정은 `open_state` 로 옮겼고(설계 검토 W-3) 남은 옛 읽는 곳은 Blogger 입력 칸(`services`)과 글자 읽기(`ocr_*`)뿐이다. 목록이 달라지면 이유와 함께 고친다."""
        readers = sorted(path.relative_to(UI).as_posix() for path in UI.rglob("*.py") if imports_capabilities(ast.parse(path.read_text(encoding="utf-8"))))
        self.assertEqual(readers, ["adapters.py", "core/open_state.py", "core/services.py", "ocr_adapter.py", "ocr_provider.py"])  # D-1202: adapters.assist_provider 가 직접 호출 스위치 읽는 함수(ai_ask_direct_enabled)를 읽는다

    def test_the_patterns_are_the_ones_the_design_names(self):
        self.assertEqual(PATTERNS, ("core/open_state.py", "core/pages*.py", "core/blogger*.py", "pages_adapter.py", "blogger_adapter.py", "qt/pages_*.py", "qt/blogger_*.py"))


class UiSourceRulesCheckerTest(unittest.TestCase):
    """검사기가 헛돌지 않는다 — 규칙마다 걸리는 합성 소스와, 걸리지 않는 평범한 소스."""

    FINE_CORE = "from __future__ import annotations\n\nfrom dataclasses import dataclass\n\n\n@dataclass(frozen=True)\nclass Thing:\n    value: int = 0\n\n\ndef make():\n    return Thing(1)\n"

    def test_a_plain_pure_file_has_no_problem(self):
        self.assertEqual(source_problems("core/pages_rules.py", self.FINE_CORE), [])
        self.assertEqual(source_problems("pages_adapter.py", "import json\nfrom urllib.parse import quote\n\n\ndef f():\n    return json.dumps(quote('x'))\n"), [])

    def test_every_rule_catches_its_shape(self):
        cases = {
            ("core/pages_view.py", "import socket\n"): "밖으로 나가는 길을",
            ("core/pages_view.py", "from subprocess import run\n"): "밖으로 나가는 길을",
            ("core/pages_view.py", "import urllib.request\n"): "밖으로 나가는 길을",
            ("core/pages_view.py", "from urllib import request\n"): "밖으로 나가는 길을",
            ("core/pages_view.py", "import ssl\n"): "밖으로 나가는 길을",
            ("core/pages_view.py", "import http.client\n"): "밖으로 나가는 길을",
            ("qt/pages_actions.py", "from PySide6.QtGui import QDesktopServices\n"): "브라우저·접속 Qt 이름",
            ("qt/pages_actions.py", "from PySide6.QtNetwork import QNetworkAccessManager\n"): "브라우저·접속 Qt 이름",
            ("qt/blogger_actions.py", "from PySide6.QtCore import QProcess\n"): "브라우저·접속 Qt 이름",
            ("qt/pages_actions.py", "def f(url):\n    return qt_open_url(url)\n"): "열기 낱말",
            ("core/pages_view.py", "def f(self):\n    self.url_opener('x')\n"): "열기 낱말",
            ("qt/pages_actions.py", "import webbrowser\n"): "밖으로 나가는 길을",
            ("core/pages_rules.py", "X = 'EXTERNAL_WRITE'\n"): "스위치 이름을 쓴다",
            ("core/pages_rules.py", "def f(c):\n    return c.PAGES_BRANCH_PUSH\n"): "스위치 이름을 쓴다",
            ("core/pages_rules.py", "from ... import capabilities\n"): "스위치를 읽는 모듈을 가져온다",
            ("core/pages_rules.py", "from ...capabilities import external_write_enabled\n"): "스위치를 읽는 모듈을 가져온다",
            ("core/pages_rules.py", "def f():\n    require_net('pages_branch', 'x')\n"): "관문 함수를 부른다",
            ("core/pages_rules.py", "def f(c):\n    c.require_external_write('x')\n"): "관문 함수를 부른다",
            ("core/pages_rules.py", "NAME = 'PIPELINE_PAUSE'\n"): "발행 정지 변수",
            ("core/pages_rules.py", "ARGS = ['push', 'origin', 'HEAD:refs/heads/x']\n"): "올리기 인자 글자열",
            ("core/pages_rules.py", "FORCE = '--force'\n"): "올리기 인자 글자열",
            ("core/pages_rules.py", "REF = 'x:main'\n"): "올리기 인자 글자열",
            ("pages_adapter.py", "def f(x):\n    return x.link\n\n\ndef g(url):\n    return open_url(url)\n"): "링크를 다루는 파일이 열기를 부른다",
            ("pages_adapter.py", "def f(x):\n    compare_link(x)\n    webbrowser.open(x)\n"): "링크를 다루는 파일이 열기를 부른다",
            ("core/pages_view.py", "from PySide6.QtCore import QTimer\n"): "타이머·반복",
            ("core/pages_view.py", "import threading\nt = threading.Timer(1, print)\n"): "타이머·반복",
            ("core/pages_view.py", "def f():\n    while True:\n        pass\n"): "타이머·반복",
            ("core/pages_view.py", "import time\n\n\ndef f():\n    time.sleep(1)\n"): "타이머·반복",
            ("core/post_rules2.py", self.FINE_CORE): "post 로 시작한다",
            ("qt/blogger_post_card.py", "BODY = {'isDraft': False}\n"): "공개·삭제 낱말",
            ("blogger_adapter.py", "def f(c):\n    return c.publish()\n"): "공개·삭제 낱말",
            ("blogger_adapter.py", "def f(c):\n    return c.delete('x')\n"): "공개·삭제 낱말",
            ("blogger_adapter.py", "VERB = 'PATCH'\n"): "공개·삭제 낱말",
            ("core/pages_rules.py", "def f(box):\n    return box.take()\n"): "비밀을 새 곳에서 받는다",
            ("core/pages_rules.py", "def f(box):\n    return reveal(box)\n"): "비밀을 새 곳에서 받는다",
            ("core/pages_rules.py", "def f(box):\n    return box.into()\n"): "비밀을 새 곳에서 받는다",
            ("core/pages_rules.py", "from PySide6.QtWidgets import QLabel\n"): "순수 층이",
            ("core/pages_rules.py", "from ..service import pages_flow\n"): "순수 층이",
            ("core/pages_rules.py", "from ..qt import shell\n"): "순수 층이",
            ("core/pages_rules.py", "PHOTO = 1\n"): "photo",
            ("core/pages_rules.py", "def f():\n    return open('x')\n"): "내장 호출",
            ("qt/pages_actions.py", "def f():\n    print('x')\n"): "내장 호출",
            ("core/pages_rules.py", "def f(x):\n    return eval(x)\n"): "내장 호출",
            ("core/pages_rules.py", "def f(x):\n    return exec(x)\n"): "내장 호출",
            ("core/pages_rules.py", "type X = int\n"): "3.10 문법",
            ("core/pages_rules.py", "def f[T](x: T) -> T:\n    return x\n"): "3.10 문법",
            ("core/pages_rules.py", "try:\n    pass\nexcept* ValueError:\n    pass\n"): "3.10 문법",
        }
        for (rel, source), expected in cases.items():
            with self.subTest(file=rel, source=source[:40]):
                problems = source_problems(rel, source)
                self.assertTrue([item for item in problems if expected in item], f"규칙이 걸리지 않았다({expected}): {problems}")

    def test_rules_that_are_file_specific_do_not_fire_on_other_files(self):
        self.assertEqual(source_problems("blogger_adapter.py", "def f(opener=None):\n    return url_opener\n"), [], "`url_opener` 는 pages 파일에서만 금지다(Blogger 어댑터는 열기 함수를 감싼다)")
        self.assertTrue(source_problems("pages_adapter.py", "def f():\n    return url_opener\n"))
        self.assertEqual(source_problems("pages_adapter.py", "def f(x):\n    return x.publish()\n"), [], "공개·삭제 낱말은 Blogger 파일에서만 금지다")
        self.assertEqual(source_problems("qt/pages_actions.py", "def f():\n    return 1\n"), [])
        self.assertEqual(source_problems("core/open_state.py", "from ... import capabilities\n\n\ndef f():\n    return capabilities.net_pages_site_enabled()\n"), [], "`open_state` 는 읽는 모듈을 가져와도 된다")

    def test_a_docstring_may_name_what_the_file_does_not_do(self):
        self.assertEqual(source_problems("core/pages_rules.py", "'''이 파일은 refs/heads 를 만들지 않고 openUrl·QDesktopServices 를 부르지 않는다.'''\n\n\ndef f():\n    '''--force 가 아니다'''\n    return 1\n"), [])


if __name__ == "__main__":
    unittest.main()
