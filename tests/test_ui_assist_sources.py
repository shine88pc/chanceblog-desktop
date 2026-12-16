"""AI 글쓰기 길 화면 갈래(AI-1c)의 **소스 훑기 시험** — 새 소스가 하지 않기로 한 것을 소스 글에서 직접 본다(PySide6·접속 없이 돈다 — CI 와 같은 조건).

훑는 범위: `src/chanceblog_desktop/ui/` 아래 이름이 `assist` 로 시작하는 모든 소스(어댑터·계산·코어 상태 기계·가짜·글 합치기·문구·Qt 부품 — 앞으로 생기는 것도 이름만 맞으면 저절로 들어온다)와 `service/assist_prefs.py`.
글 검사는 `ast` 로 한다 — 주석과 설명글(docstring)은 보지 않고 코드에 쓰인 이름·가져오기·글 값만 본다(설명글이 '무엇을 쓰지 않는다' 고 적는 것은 허용).

지키는 것:
  1) 화면 소스는 AI 글을 해석해서 그리지 않는다 — `QTextBrowser`·`setHtml`·`setOpenExternalLinks`·`linkActivated`·`QDesktopServices` 가 코드에 없다(날 글자로만 보인다 — 필수 2).
  2) 켜기 스위치 이름(`NET_AI_ASSIST`·`ai_assist`)은 이 갈래가 읽지도 쓰지도 않는다(켜기는 따로 확인을 받는다).
  3) 화면 소스는 AI 쪽 관문 함수(`check_ai_reply`·`service.reply_gate`)를 가져오지 않는다 — 읽는 일은 `assist.reply.read_answer` 하나로만 한다.
  4) 점검표 상한 숫자(`MAX_PARAGRAPHS_COMPARED`·`MAX_OTHER_POSTS`)는 점검표가 정한다 — 화면 소스는 가져오지도 읽지도 않는다(지시서 필수 15).
  5) 어댑터·계산 소스는 접속·스레드·시계·파일 쓰기·출력을 만들지 않는다 — 접속은 0, 쓰기는 설정 값 셋 한 파일뿐(`service/assist_prefs.py` 가 쓴다).
  6) 재료마다 출처 표(`MATERIAL_SOURCES`·`POST_INFO_SOURCES`·`TABOO_SOURCES`)의 열쇠가 값 객체의 칸 전부와 같다 — 표에 없는 칸은 요청서·점검표에 들어가지 않는다.
  7) 어댑터는 따옴표 짝 표를 갖지 않는다(AI-1b 의 읽기가 정한다) — 글자표에 맞출 때는 지우거나 공백으로 바꾸기만 한다.
  8) 요청서는 `assist.request.build_request` 한 곳에서만 만든다 — 화면 소스는 `Request(...)` 를 만들지도 `replace(요청서, …)` 로 고치지도 않는다(그렇게 만든 요청서는 검사를 건너뛴다 — handoffs H2).
"""
import ast
import dataclasses
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "src" / "chanceblog_desktop"
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import request as req  # noqa: E402
from chanceblog_desktop.content import quality as q  # noqa: E402
from chanceblog_desktop.ui import assist_adapter as aa  # noqa: E402

PURE_PAIR = (SRC / "ui" / "assist_adapter.py", SRC / "ui" / "assist_plan.py")                       # 어댑터와 순수 접착 — `assist/` 를 가져오는 `assist/` 밖 소스 둘
QUOTE_PAIR_CHARS = "«»《》〈〉„“”‘’「」"      # « » 《 》 〈 〉 „ “ ” ‘ ’ 「 」 — AI-1b 의 따옴표 짝 표가 다루는 글자들


def scanned_sources():
    """이 갈래의 화면 소스 — `ui/` 아래 이름이 `assist` 로 시작하는 파이썬 파일 + 설정 값 셋 서비스."""
    found = sorted(path for path in (SRC / "ui").rglob("assist*.py") if "__pycache__" not in path.parts)
    found.append(SRC / "service" / "assist_prefs.py")
    return found


def docstring_ids(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def code_words(path):
    """코드에 쓰인 이름·속성·가져오기 경로·설명글이 아닌 글 값 — 주석과 설명글은 빼고 (종류, 글) 쌍으로."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = docstring_ids(tree)
    words = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            words.append(("name", node.id))
        elif isinstance(node, ast.Attribute):
            words.append(("attr", node.attr))
        elif isinstance(node, ast.alias):
            words.append(("import", node.name))
        elif isinstance(node, ast.ImportFrom):
            words.append(("import", (node.module or "") + "." + ",".join(alias.name for alias in node.names)))
        elif isinstance(node, ast.arg):
            words.append(("name", node.arg))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            words.append(("name", node.name))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            words.append(("string", node.value))
    return words


def hits(paths, forbidden, kinds=("name", "attr", "import", "string"), exact=False):
    """`paths` 의 코드에서 `forbidden` 글이 든(`exact` 면 같은) 이름·가져오기·글 값 → ['파일: 종류 글', …]."""
    found = []
    for path in paths:
        for kind, word in code_words(path):
            if kind in kinds and any((item == word) if exact else (item in word) for item in forbidden):
                found.append(f"{label(path)}: {kind} {word[:60]!r}")
    return found


def label(path):
    try:
        return path.relative_to(SRC).as_posix()
    except ValueError:
        return path.name


def request_rewrites(path):
    """요청서를 `build_request` 밖에서 만들거나 고치는 곳 → ['파일:줄 …'] — `Request(...)` 를 직접 부르거나, 첫 인자가 요청서를 가리키는 `replace(...)`(`dataclasses.replace` 포함)를 부르는 곳.
    `dataclasses.replace` 로 고친 요청서는 요청서를 만들 때의 검사(번호·토큰 모양)를 다시 받지 않는다(AI-1b 독립 검증 N8) — 요청서는 `assist.request.build_request` 한 곳에서만 만든다(WIP 9 가 handoffs H2 를 닫으려고 더했다)."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        first = ast.unparse(node.args[0]).lower() if node.args else ""
        if name == "Request" or (name == "replace" and "request" in first):
            found.append(f"{label(path)}:{node.lineno} {name}({first[:40]}…)")
    return found


class ScanScopeTest(unittest.TestCase):
    def test_the_scan_covers_the_known_sources_and_every_file_exists(self):
        names = {path.relative_to(SRC).as_posix() for path in scanned_sources()}
        self.assertTrue({"ui/assist_adapter.py", "ui/assist_plan.py", "ui/core/assist_view.py", "ui/core/assist_fake.py", "ui/core/assist_merge.py", "ui/core/assist_text.py", "service/assist_prefs.py"} <= names, sorted(names))
        for path in scanned_sources():
            self.assertTrue(path.is_file(), path)

    def test_the_word_finder_sees_code_and_skips_comments_and_docstrings(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "assist_sample.py"
            sample.write_text('"""QTextBrowser 를 쓰지 않는다."""\nimport socket  # setHtml 은 쓰지 않는다\n\n\ndef f():\n    """linkActivated 설명."""\n    return "ai_assist" + QDesktopServices.openUrl\n', encoding="utf-8")
            words = code_words(sample)
        self.assertIn(("import", "socket"), words)
        self.assertIn(("string", "ai_assist"), words)
        self.assertIn(("attr", "openUrl"), words)
        self.assertIn(("name", "QDesktopServices"), words)
        joined = " ".join(word for _kind, word in words)
        for skipped in ("QTextBrowser", "setHtml", "linkActivated"):
            self.assertNotIn(skipped, joined)


class ForbiddenNamesTest(unittest.TestCase):
    def test_each_scan_catches_a_planted_use_in_a_sample_source(self):
        """검사가 헛돌지 않는다 — 금지한 이름을 코드에 심은 표본 소스는 걸리고, 같은 말을 설명글·주석에만 적은 표본은 걸리지 않는다."""
        import tempfile
        planted = {
            "html": ("from PySide6.QtWidgets import QTextBrowser\n", ("QTextBrowser", "setHtml")),
            "html_call": ("def show(view, text):\n    view.setHtml(text)\n", ("QTextBrowser", "setHtml")),
            "links": ("def wire(view):\n    view.setOpenExternalLinks(True)\n", ("setOpenExternalLinks",)),
            "switch_name": ("KEY = \"ai_assist\"\n", ("NET_AI_ASSIST", "ai_assist")),
            "switch_constant": ("def f(env):\n    return env.get(NET_AI_ASSIST)\n", ("NET_AI_ASSIST", "ai_assist")),
            "gate": ("from ..service import reply_gate\n", ("check_ai_reply", "reply_gate")),
            "gate_call": ("def f(text):\n    return check_ai_reply(text)\n", ("check_ai_reply", "reply_gate")),
            "caps": ("from ..content.quality import MAX_PARAGRAPHS_COMPARED\n", ("MAX_PARAGRAPHS_COMPARED", "MAX_OTHER_POSTS")),
            "caps_read": ("def f(q):\n    return q.MAX_OTHER_POSTS\n", ("MAX_PARAGRAPHS_COMPARED", "MAX_OTHER_POSTS")),
        }
        quiet = '"""QTextBrowser·setHtml·NET_AI_ASSIST·reply_gate·MAX_OTHER_POSTS 를 쓰지 않는다."""\n# check_ai_reply 도 쓰지 않는다\n\n\ndef f():\n    """ai_assist 설명."""\n    return 1\n'
        with tempfile.TemporaryDirectory() as tmp:
            for name, (source, words) in planted.items():
                path = Path(tmp) / f"assist_{name}.py"
                path.write_text(source, encoding="utf-8")
                with self.subTest(planted=name):
                    self.assertTrue(hits([path], words), name)
            path = Path(tmp) / "assist_quiet.py"
            path.write_text(quiet, encoding="utf-8")
            self.assertEqual(hits([path], ("QTextBrowser", "setHtml", "NET_AI_ASSIST", "ai_assist", "reply_gate", "check_ai_reply", "MAX_OTHER_POSTS")), [])

    def test_no_screen_source_renders_ai_text_as_html_or_opens_links(self):
        found = hits(scanned_sources(), ("QTextBrowser", "setHtml", "setOpenExternalLinks", "linkActivated", "QDesktopServices", "setMarkdown", "anchorClicked", "openExternalLinks"))
        self.assertEqual(found, [], "AI 글은 날 글자로만 보인다 — 해석해서 그리거나 링크를 여는 부품을 쓰지 않는다")

    def test_no_screen_source_reads_or_writes_the_switch_names(self):
        found = hits(scanned_sources(), ("NET_AI_ASSIST", "ai_assist"))
        self.assertEqual(found, [], "켜기 스위치 이름은 이 갈래가 쓰지 않는다(켜기는 따로 확인을 받는다)")

    def test_the_production_pairing_names_no_fake(self):
        found = hits(PURE_PAIR + (SRC / "ui" / "adapters.py",), ("FakeAssist", "assist_fake", "FAKE_MODES", "_FakeDenied"))
        self.assertEqual(found, [], "운영 짝(홈 공급자의 `assist_provider()` 와 어댑터·계산)에는 가짜가 없다 — 가짜는 `ui/core/app_state.py` 의 기본값과 시험뿐이다")

    def test_no_screen_source_imports_the_reply_gate(self):
        found = hits(scanned_sources(), ("check_ai_reply", "reply_gate"))
        self.assertEqual(found, [], "답 읽기는 `assist.reply.read_answer` 하나뿐이다 — 관문 함수를 따로 부르지 않는다")

    def test_no_screen_source_imports_or_reads_the_quality_caps(self):
        found = hits(scanned_sources(), ("MAX_PARAGRAPHS_COMPARED", "MAX_OTHER_POSTS"))
        self.assertEqual(found, [], "점검표 상한 숫자는 점검표가 정한다")

    def test_no_screen_source_builds_or_edits_a_request_outside_build_request(self):
        found = [item for path in scanned_sources() for item in request_rewrites(path)]
        self.assertEqual(found, [], "요청서는 `assist.request.build_request` 한 곳에서만 만든다 — `Request(...)`·`replace(요청서, …)` 는 요청서 검사를 건너뛴다")

    def test_the_request_scan_catches_a_planted_rebuild_and_skips_other_replaces(self):
        """검사가 헛돌지 않는다 — 요청서를 `replace` 로 고치거나 `Request(...)` 로 만드는 표본은 걸리고, 다른 값(조각·글)에 쓰는 `replace` 는 걸리지 않는다."""
        import tempfile
        planted = {
            "dataclasses_replace": "import dataclasses\n\n\ndef f(request):\n    return dataclasses.replace(request, text='x')\n",
            "bare_replace_of_an_item": "from dataclasses import replace\n\n\ndef f(spec):\n    return replace(spec['request'], text='x')\n",
            "direct_construction": "from ..assist.request import Request\n\n\ndef f():\n    return Request(pieces=())\n",
            "attribute_construction": "def f(req):\n    return req.Request(pieces=())\n",
        }
        harmless = "import dataclasses\n\n\ndef f(piece, text):\n    return dataclasses.replace(piece, problems=()), text.replace('a', 'b'), isinstance(piece, Request)\n"
        with tempfile.TemporaryDirectory() as tmp:
            for name, source in planted.items():
                path = Path(tmp) / f"assist_{name}.py"
                path.write_text(source, encoding="utf-8")
                with self.subTest(planted=name):
                    self.assertTrue(request_rewrites(path), name)
            path = Path(tmp) / "assist_harmless.py"
            path.write_text(harmless, encoding="utf-8")
            self.assertEqual(request_rewrites(path), [])

    @staticmethod
    def imports_assist(word):
        """가져오기 글(`모듈.이름`)이 `assist/` 꾸러미를 가리키나 — 상대 가져오기(`from ..assist import …`)와 절대 가져오기를 모두 본다."""
        parts = word.lstrip(".").split(".")
        return parts[0] == "assist" or parts[:2] == ["chanceblog_desktop", "assist"]

    def test_the_import_finder_sees_relative_and_absolute_forms_and_skips_look_alikes(self):
        for word in ("assist.messages", "assist.request.Improvement", ".assist.messages", "chanceblog_desktop.assist", "chanceblog_desktop.assist.request"):
            self.assertTrue(self.imports_assist(word), word)
        for word in ("assist_plan.card_of", "core.assist_merge", "service.assist_prefs", ".assist_plan", "chanceblog_desktop.service.assist_prefs", "assistant.x"):
            self.assertFalse(self.imports_assist(word), word)

    def test_only_the_adapter_and_the_plan_import_the_assist_package_outside_it(self):
        offenders = set()
        for path in sorted(SRC.rglob("*.py")):
            relative = path.relative_to(SRC).as_posix()
            if relative.startswith("assist/") or "__pycache__" in path.parts:
                continue
            if any(kind == "import" and self.imports_assist(word) for kind, word in code_words(path)):
                offenders.add(relative)
        self.assertEqual(sorted(offenders), sorted(path.relative_to(SRC).as_posix() for path in PURE_PAIR), "`assist/` 를 가져오는 `assist/` 밖 소스는 어댑터와 순수 접착 둘뿐이다(문서 알람 (b)와 같다)")


class NoOutsideCallsTest(unittest.TestCase):
    CONNECTION_MODULES = ("socket", "ssl", "http", "urllib", "requests", "subprocess", "threading", "multiprocessing", "asyncio", "webbrowser", "time", "datetime", "os", "shutil", "tempfile", "sqlite3", "random", "secrets", "logging")

    def test_the_adapter_and_the_plan_import_no_connection_thread_clock_or_file_module(self):
        found = []
        for path in PURE_PAIR:
            for kind, word in code_words(path):
                if kind == "import" and word.split(".")[0] in self.CONNECTION_MODULES:
                    found.append(f"{path.name}: {word}")
        self.assertEqual(found, [], "접속·스레드·시계·파일을 이 두 파일이 만들지 않는다 — 시계는 서비스의 `today_kst`, 쓰기는 `assist_prefs` 가 한다")

    def test_the_adapter_and_the_plan_do_not_open_files_print_or_log(self):
        found = hits(PURE_PAIR, ("print", "open", "write_text", "write_bytes", "mkdir", "unlink", "rename", "rmdir", "touch", "logging", "logger", "getLogger", "stdout", "stderr"), kinds=("name", "attr"), exact=True)
        self.assertEqual(found, [], "글·요청서·붙인 답·키를 출력·기록에 싣지 않는다")

    def test_the_adapter_keeps_no_quote_pair_table(self):
        found = []
        for path in PURE_PAIR:
            for kind, word in code_words(path):
                if kind == "string" and any(char in word for char in QUOTE_PAIR_CHARS):
                    found.append(f"{path.name}: {word[:40]!r}")
        self.assertEqual(found, [], "따옴표 짝은 AI-1b 의 읽기가 정한다 — 이 파일들은 글자표 밖 글자를 공백으로 바꿀 뿐 짝을 따지지 않는다")


class TimerTest(unittest.TestCase):
    """직접 길 진행 표시의 1초 단발 틱 — 화면 틀(Qt) 쪽에 하나뿐이고(지시서 §4-2 `QTimer ≤ 1`), 순수 층·어댑터·계산에는 시계가 없다."""
    WORDS = ("QTimer", "QBasicTimer", "startTimer", "singleShot", "setInterval")

    @staticmethod
    def qt_sources():
        return sorted((SRC / "ui" / "qt").glob("assist*.py"))

    @staticmethod
    def calls_named(path, name):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if (isinstance(func, ast.Name) and func.id == name) or (isinstance(func, ast.Attribute) and func.attr == name):
                    found.append(node)
        return found

    def test_the_counter_sees_constructions_and_calls_and_skips_look_alikes(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "assist_sample.py"
            sample.write_text('"""QTimer(self) 는 설명글이다."""\nfrom PySide6.QtCore import QTimer\n\n\ndef f(self):\n    one = QTimer(self)\n    two = QTimer()\n    QTimer.singleShot(0, f)\n    one.setSingleShot(True)\n    return two\n', encoding="utf-8")
            self.assertEqual(len(self.calls_named(sample, "QTimer")), 2)
            self.assertEqual(len(self.calls_named(sample, "singleShot")), 1)
            self.assertEqual(len(self.calls_named(sample, "setSingleShot")), 1)
            self.assertEqual(len(self.calls_named(sample, "NotThere")), 0)

    def test_the_pure_and_adapter_sources_have_no_timer_at_all(self):
        pure = [path for path in scanned_sources() if path not in self.qt_sources()]
        self.assertEqual(hits(pure, self.WORDS), [], "순수 층·어댑터·계산·설정 값 서비스에는 시계가 없다 — 초 세기는 화면 틀이 보드의 `tick()` 을 부른다")

    def test_the_qt_sources_construct_exactly_one_timer_and_it_is_a_single_shot_tick(self):
        sources = self.qt_sources()
        self.assertTrue({"assist_actions.py", "assist_parts.py"} <= {path.name for path in sources}, [path.name for path in sources])
        built = [(label(path), node.lineno) for path in sources for node in self.calls_named(path, "QTimer")]
        self.assertEqual(len(built), 1, f"이 갈래의 타이머는 진행 표시의 틱 하나뿐이다: {built}")
        for name in ("singleShot", "QBasicTimer", "startTimer"):
            self.assertEqual([(label(path), node.lineno) for path in sources for node in self.calls_named(path, name)], [], f"{name} 은 쓰지 않는다")
        single = [node for path in sources for node in self.calls_named(path, "setSingleShot")]
        self.assertEqual(len(single), 1)
        self.assertTrue(isinstance(single[0].args[0], ast.Constant) and single[0].args[0].value is True, "틱은 단발이다 — 도는 호출이 끝나면 저절로 멈추고 반복하지 않는다")


class SourceTablesTest(unittest.TestCase):
    def check(self, table, fields, name):
        self.assertEqual(set(table), {field.name for field in dataclasses.fields(fields)}, f"{name} 의 열쇠가 {fields.__name__} 의 칸과 다르다")
        for key, text in table.items():
            with self.subTest(table=name, field=key):
                self.assertTrue(isinstance(text, str) and len(text) >= 8, "칸마다 출처 문장이 있다")

    def test_every_field_of_the_materials_the_post_info_and_the_taboo_has_a_source_line(self):
        self.check(aa.MATERIAL_SOURCES, q.Materials, "MATERIAL_SOURCES")
        self.check(aa.POST_INFO_SOURCES, req.PostInfo, "POST_INFO_SOURCES")
        self.check(aa.TABOO_SOURCES, req.Taboo, "TABOO_SOURCES")

    def test_the_fields_without_a_way_to_reach_this_screen_say_so_in_the_table(self):
        unsourced = {name for name, text in aa.MATERIAL_SOURCES.items() if text.startswith("못 찾음")}
        self.assertEqual(unsourced, {"own_styles", "other_posts", "season_months"}, "이 화면까지 재료를 건네 주는 길이 없는 칸 — 그 지표(9·11·12)는 '재지 못함' 으로 남는다")

    def test_the_structure_and_facts_sources_are_named(self):
        for text in (aa.STRUCTURE_SOURCE, aa.FACTS_SOURCE):
            self.assertTrue(isinstance(text, str) and len(text) >= 20)


if __name__ == "__main__":
    unittest.main()
