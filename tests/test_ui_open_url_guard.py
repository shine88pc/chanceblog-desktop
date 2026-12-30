"""브라우저 열기 앞의 주소 검사 `guarded_open`(UI1C-BASE B3, 결정 D-947)의 시험 — PySide6 없이 돈다(Qt 이음 시험 하나만 PySide6 가 있을 때 로컬에서 돈다).

지키는 것:
  1) `guarded_open(url, opener)` 는 `check_open_url` 의 세 모양(구글 로그인·네이버 글쓰기·Unsplash 출처) 가운데 하나일 때만 **같은 글로** 열고 결과(열었나)를 돌려준다. 아니면 열기 함수를 부르지 않고 False 다.
  2) GitHub 의 **비교 링크**(서비스 `publish/pages.py::compare_link` 가 실제로 만드는 주소)는 어느 모양에도 들지 않아 열리지 않는다 — 앱은 그 주소를 글자와 `주소 복사` 로만 보인다(D-743·D-744).
  3) 1c 화면이 다루는 주소들(로그인 주소·비교 링크·저장소·사이트·Blogger 관리 화면·합치기 요청 화면) 가운데 열리는 것은 **구글 로그인 주소뿐**이다.
  4) 소스: 두 열기 함수(`ui/qt/shell.py::qt_open_url`·`ui/qt/components.py` 의 출처 링크 기본 열기)의 모든 `openUrl` 은 `guarded_open(…)` 호출의 **열기 인자 안**에만 있고, 그 함수의 첫 문장이
     `return guarded_open(url, …)` 이다 — 검사기가 우회 모양(직접 호출·바깥 대입·`getattr`·인자 바꾸기·안쪽 함수)을 모두 잡는지 합성 소스로도 본다.
  5) (PySide6 가 있을 때만) 진짜 열기 함수가 모양이 아닌 주소에서 `QDesktopServices.openUrl` 을 부르지 않는다.
"""
import ast
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import blogger_support as bs  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.publish import blogger_auth as auth  # noqa: E402
from chanceblog_desktop.publish import gitrepo, pages  # noqa: E402
from chanceblog_desktop.ui.core import open_url  # noqa: E402

UI = ROOT / "src" / "chanceblog_desktop" / "ui"
SHELL, COMPONENTS = UI / "qt" / "shell.py", UI / "qt" / "components.py"
OWNER, REPO = gitrepo.EXPECTED_OWNER, gitrepo.EXPECTED_REPO
BRANCH = "desktop/post-20261102-103012-3bf91f62"
NAVER_WRITE = "https://blog.naver.com/example-blog?Redirect=Write"
UNSPLASH = "https://unsplash.com/photos/abc123?utm_source=chanceblog_desktop&utm_medium=referral"
HAVE_QT = importlib.util.find_spec("PySide6") is not None


class Recorder:
    """열기 함수 흉내 — 받은 글을 적어 두고 정해 둔 값을 돌려준다."""

    def __init__(self, result=True):
        self.urls, self.result = [], result

    def __call__(self, url):
        self.urls.append(url)
        return self.result


def login_url():
    with mock.patch.object(capabilities, "NET_BLOGGER_OAUTH", True):
        return auth.begin_login(bs.CLIENT_ID, 54321).url


class GuardedOpenCoreTest(unittest.TestCase):
    def test_a_login_address_is_opened_with_the_very_same_text_and_the_result_is_returned(self):
        url = login_url()
        for answer, wanted in ((True, True), (False, False), (None, False), (1, True), ("yes", True), (0, False), ("", False)):
            with self.subTest(answer=answer):
                opener = Recorder(answer)
                self.assertIs(open_url.guarded_open(url, opener), wanted)
                self.assertEqual(len(opener.urls), 1)
                self.assertIs(opener.urls[0], url, "검사한 글과 여는 글이 같은 글이다")

    def test_the_two_other_shapes_open_too_and_everything_else_is_not_opened(self):
        for url in (NAVER_WRITE, UNSPLASH):
            opener = Recorder()
            self.assertTrue(open_url.guarded_open(url, opener), url)
            self.assertEqual(opener.urls, [url])
        refused = ("file:///C:/Windows/System32/calc.exe", "javascript:alert(1)", "ms-settings:privacy", "data:text/html;base64,AAAA", "\\\\server\\share\\x", "//evil.test/x", "https://evil.test/",
                   "http://blog.naver.com/example-blog?Redirect=Write", "https://m.blog.naver.com/example-blog?Redirect=Write", "https://unsplash.com.evil.test/x", "https://api.unsplash.com/photos",
                   "https://accounts.google.com/", "https://accounts.google.com/o/oauth2/auth", "", " ", "x" * 2001)
        for url in refused:
            with self.subTest(url=url[:40]):
                opener = Recorder()
                self.assertIs(open_url.guarded_open(url, opener), False)
                self.assertEqual(opener.urls, [], "모양이 아니면 열기 함수를 부르지 않는다")

    def test_a_login_address_with_one_thing_changed_is_not_opened(self):
        good = login_url()
        variants = {"하나 더": good + "&login_hint=a%40b.example", "하나 빠짐": good.replace("&prompt=consent", ""), "겹침": good + "&state=x", "포트": good.replace("accounts.google.com", "accounts.google.com:8443"),
                    "사용자 정보": good.replace("https://", "https://u:p@", 1), "조각": good + "#x", "http": good.replace("https:", "http:", 1), "길": good.replace("/v2/auth", "/v1/auth"),
                    "호스트": good.replace("accounts.google.com", "accounts.google.org"), "공백": good.replace("prompt=consent", "prompt=con sent"), "하위 호스트": good.replace("accounts.google.com", "evil.accounts.google.com")}
        for label, url in variants.items():
            with self.subTest(label=label):
                opener = Recorder()
                self.assertIs(open_url.guarded_open(url, opener), False)
                self.assertEqual(opener.urls, [])

    def test_values_that_are_not_plain_text_are_not_opened_even_when_they_look_right(self):
        class Sneaky(str):
            """글처럼 보이지만 `str` 이 아닌 하위 클래스 — 검사와 열기 사이에 다른 글이 될 길을 두지 않는다."""

        for value in (None, 5, 5.0, True, b"https://unsplash.com/x", ["https://unsplash.com/x"], ("https://unsplash.com/x",), object(), Sneaky(UNSPLASH), Sneaky(NAVER_WRITE)):
            with self.subTest(value=repr(value)[:30]):
                opener = Recorder()
                self.assertIs(open_url.guarded_open(value, opener), False)
                self.assertEqual(opener.urls, [])

    def test_an_exception_from_the_opener_is_not_swallowed_because_the_callers_already_handle_it(self):
        def broken(_url):
            raise RuntimeError("브라우저를 못 연다")

        with self.assertRaises(RuntimeError):
            open_url.guarded_open(UNSPLASH, broken)
        self.assertIs(open_url.guarded_open("https://evil.test/", broken), False, "모양이 아니면 열기 함수는 아예 불리지 않으므로 예외도 없다")

    def test_the_check_runs_before_the_opener_every_time_and_the_table_is_the_one_in_open_url(self):
        order = []
        real = open_url.check_open_url

        def spy(url):
            order.append("check")
            return real(url)

        with mock.patch.object(open_url, "check_open_url", spy):
            open_url.guarded_open(UNSPLASH, lambda url: order.append("open") or True)
            open_url.guarded_open("https://evil.test/", lambda url: order.append("open") or True)
        self.assertEqual(order, ["check", "open", "check"])
        with mock.patch.object(open_url, "check_open_url", lambda url: None):
            opener = Recorder()
            self.assertIs(open_url.guarded_open(UNSPLASH, opener), False, "표가 거절하면 모양이 맞아 보여도 열지 않는다")
            self.assertEqual(opener.urls, [])

    def test_the_function_is_public_in_the_pure_module_that_has_no_qt(self):
        self.assertIn("guarded_open", open_url.__all__)
        self.assertEqual(open_url.check_open_url(login_url()), open_url.KIND_LOGIN)
        tree = ast.parse((UI / "core" / "open_url.py").read_text(encoding="utf-8"))
        imported = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names} | {(node.module or "").split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level == 0}
        self.assertEqual(imported & {"PySide6", "socket", "ssl", "http", "subprocess", "webbrowser", "os", "requests"}, set())


class GuardedOpenRejectsCompareLinkTest(unittest.TestCase):
    """PT-31 의 짝 — 서비스가 실제로 만드는 비교 링크를 열기 함수의 안쪽 검사가 거절한다(변이: 표를 넓혀 비교 링크 모양을 받아들이면 이 시험이 빨개진다)."""

    TITLES = (None, "에너지 절약 습관", "제목&body=스팸", "제목#fragment", "javascript:alert(1)", "한" * 120, "😀 이모지")

    def test_the_compare_link_the_service_makes_is_not_one_of_the_three_shapes_and_is_never_opened(self):
        for title in self.TITLES:
            with self.subTest(title=(title or "")[:16]):
                link = pages.compare_link(BRANCH) if title is None else pages.compare_link(BRANCH, title)
                self.assertTrue(link.startswith(f"https://github.com/{OWNER}/{REPO}/compare/main...{BRANCH}"), "서비스가 실제로 만드는 비교 링크의 모양이다")
                self.assertIsNone(open_url.check_open_url(link))
                opener = Recorder()
                self.assertIs(open_url.guarded_open(link, opener), False)
                self.assertEqual(opener.urls, [], "비교 링크는 열기 함수에 닿지 않는다")

    def test_the_service_flow_builds_its_link_with_that_same_function(self):
        """시험 속 링크가 가짜가 아님을 — 합치기 요청 화면의 주소를 만드는 곳은 서비스 흐름의 `pages.compare_link` 한 곳이다."""
        tree = ast.parse((ROOT / "src" / "chanceblog_desktop" / "service" / "pages_flow.py").read_text(encoding="utf-8"))
        aliases = {alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module == "publish" and node.level == 2 for alias in node.names if alias.name == "pages"}
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "compare_link"]
        self.assertEqual(aliases, {"publish_pages"}, "서비스 흐름은 `publish/pages.py` 를 이 이름으로 가져온다")
        self.assertTrue(calls, "서비스 흐름이 비교 링크를 만드는 곳이 있다")
        self.assertTrue(all(isinstance(call.func.value, ast.Name) and call.func.value.id in aliases for call in calls), "비교 링크를 만드는 곳은 그 모듈의 `compare_link` 뿐이다")

    def test_the_other_github_addresses_of_this_repository_are_not_opened_either(self):
        base = f"https://github.com/{OWNER}/{REPO}"
        for url in (base, base + "/", base + "/pulls", base + "/pull/12", base + "/pull/new/" + BRANCH, base + "/tree/" + BRANCH, base + "/blob/main/README.md", base + "/actions", base + "/issues/1",
                    f"https://{OWNER}.github.io/{REPO}/", f"https://{OWNER}.github.io/", "https://github.com/", "https://www.github.com/" + OWNER, "https://api.github.com/repos/" + OWNER + "/" + REPO):
            with self.subTest(url=url[-40:]):
                opener = Recorder()
                self.assertIs(open_url.guarded_open(url, opener), False)
                self.assertEqual(opener.urls, [])


class GuardedOpenAllowsLoginOnlyTest(unittest.TestCase):
    """1c(Pages·Blogger 화면)가 다루는 주소들 가운데 브라우저가 여는 것은 구글 로그인 주소 하나뿐이다 — 나머지(비교 링크·저장소·사이트·Blogger 관리 화면)는 글자로만 보인다."""

    def test_only_the_google_login_address_is_opened_among_the_addresses_the_1c_screens_deal_with(self):
        candidates = {
            "구글 로그인 주소": (login_url(), True),
            "GitHub 비교 링크": (pages.compare_link(BRANCH, "제목"), False),
            "GitHub 저장소 첫 화면": (f"https://github.com/{OWNER}/{REPO}", False),
            "합치기 요청 화면": (f"https://github.com/{OWNER}/{REPO}/pull/3", False),
            "올린 가지 화면": (f"https://github.com/{OWNER}/{REPO}/tree/{BRANCH}", False),
            "공개 사이트": (f"https://{OWNER}.github.io/{REPO}/", False),
            "Blogger 관리 화면": ("https://www.blogger.com/blog/posts/1234567890", False),
            "Blogger 글 주소": ("https://example.blogspot.com/2026/12/post.html", False),
            "구글 계정 화면": ("https://myaccount.google.com/permissions", False),
            "구글 토큰 서버": ("https://oauth2.googleapis.com/token", False),
            "Blogger 읽기 서버": ("https://www.googleapis.com/blogger/v3/blogs/1", False),
            "로컬 창구": ("http://127.0.0.1:54321/callback?code=x&state=y", False),
        }
        self.assertEqual(sum(1 for _url, opens in candidates.values() if opens), 1)
        for label, (url, opens) in candidates.items():
            with self.subTest(label=label):
                opener = Recorder()
                self.assertIs(open_url.guarded_open(url, opener), opens)
                self.assertEqual(opener.urls, [url] if opens else [])

    def test_the_login_address_the_service_makes_is_the_address_the_table_calls_a_login(self):
        self.assertEqual(open_url.check_open_url(login_url()), open_url.KIND_LOGIN)


def guard_problems(source):
    """소스에서 `openUrl` 속성을 쓰는 곳 가운데 `guarded_open(url, <여기>)` 의 **열기 인자 안**(람다만 사이에 낄 수 있다)이 아닌 곳 → 설명 목록. `getattr(…, 'openUrl')` 같은 글자도 걸린다."""
    tree = ast.parse(source)
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value == "openUrl":
            problems.append(f"글자 'openUrl' (줄 {node.lineno})")
        if not (isinstance(node, ast.Attribute) and node.attr == "openUrl"):
            continue
        child, current, guarded = node, parents.get(node), False
        while current is not None and not isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
            if isinstance(current, ast.Call) and isinstance(current.func, ast.Name) and current.func.id in ("guarded_open", "guarded_open_video"):        # D-1206: 완성 쇼츠 영상 파일 열기(guarded_open_video)도 같은 규칙이다
                openers = ([current.args[1]] if len(current.args) > 1 else []) + [keyword.value for keyword in current.keywords if keyword.arg == "opener"]
                guarded = any(child is item for item in openers)
                break
            child, current = current, parents.get(current)
        if not guarded:
            problems.append(f"`openUrl` 이 guarded_open 의 열기 인자 밖에 있다 (줄 {node.lineno})")
    return problems


def wrapper_problems(source, name, guard="guarded_open"):
    """모듈 맨 위 함수 `name` 의 첫 문장(머리글 다음)이 `return <guard>(<그 함수의 첫 인자>, …)` 하나뿐인가."""
    tree = ast.parse(source)
    found = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    if len(found) != 1:
        return [f"함수 {name} 이 정확히 하나가 아니다({len(found)})"]
    func = found[0]
    body = func.body[1:] if func.body and isinstance(func.body[0], ast.Expr) and isinstance(func.body[0].value, ast.Constant) and isinstance(func.body[0].value.value, str) else func.body
    if len(body) != 1 or not isinstance(body[0], ast.Return) or not isinstance(body[0].value, ast.Call):
        return [f"{name} 의 첫 문장이 `return {guard}(…)` 하나가 아니다"]
    call = body[0].value
    if not (isinstance(call.func, ast.Name) and call.func.id == guard and call.args and isinstance(call.args[0], ast.Name) and call.args[0].id == func.args.args[0].arg):
        return [f"{name} 이 `{guard}(<첫 인자>, …)` 로 시작하지 않는다"]
    return []


class OpenUrlSourceRuleTest(unittest.TestCase):
    OPEN_FUNCTIONS = {SHELL: ("qt_open_url", "guarded_open"), COMPONENTS: ("_open_in_browser", "guarded_open")}
    # 의도적 갱신(D-1206): shell.py 에 완성 쇼츠 영상 파일을 여는 `qt_open_local_file`(guarded_open_video)이 생겨 openUrl 호출이 둘이다
    OPEN_CALLS = {SHELL: 2, COMPONENTS: 1}
    IMPORTS = {SHELL: [("core.open_url", 2, ["guarded_open", "guarded_open_video"])], COMPONENTS: [("core.open_url", 2, ["guarded_open"])]}

    def test_every_open_call_in_the_two_allowed_files_is_inside_the_opener_argument_of_guarded_open(self):
        for path in (SHELL, COMPONENTS):
            with self.subTest(file=path.name):
                source = path.read_text(encoding="utf-8")
                self.assertEqual(guard_problems(source), [])
                count = sum(1 for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Attribute) and node.attr == "openUrl")
                self.assertEqual(count, self.OPEN_CALLS[path], "허용 목록의 열기 곳 — 열기 호출을 더하려면 허용 목록 시험과 이 시험을 함께 고친다")

    def test_the_open_function_of_each_file_starts_with_the_guard(self):
        for path, (name, guard) in self.OPEN_FUNCTIONS.items():
            with self.subTest(file=path.name, function=name):
                self.assertEqual(wrapper_problems(path.read_text(encoding="utf-8"), name, guard), [])
        self.assertEqual(wrapper_problems(SHELL.read_text(encoding="utf-8"), "qt_open_local_file", "guarded_open_video"), [], "완성 쇼츠 영상 열기도 경로 모양 검사로 시작한다(D-1206)")

    def test_no_other_ui_file_uses_an_open_call_and_both_files_import_guarded_open_from_the_pure_table(self):
        users = sorted(path.relative_to(UI).as_posix() for path in UI.rglob("*.py") if any(isinstance(node, ast.Attribute) and node.attr == "openUrl" for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))))
        self.assertEqual(users, ["qt/components.py", "qt/shell.py"], "화면 층에서 `openUrl` 을 쓰는 파일은 허용 목록의 두 곳뿐이다")
        for path in (SHELL, COMPONENTS):
            imports = [(node.module, node.level, [alias.name for alias in node.names]) for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(node, ast.ImportFrom) and node.module == "core.open_url"]
            self.assertEqual(imports, self.IMPORTS[path], path.name)

    def test_the_qt_files_keep_the_old_promises_that_other_tests_pin(self):
        """`tests/test_blogger_input_open.py` 는 화면(Qt) 파일에 `check_open_url` 글자가 없음을, `tests/test_pages_compare_link.py` 는 링크를 다루는 파일(`compare_link`·속성 `link`)이 열기 호출을 같이 가지지 않음을 지킨다."""
        for path in (SHELL, COMPONENTS):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("check_open_url", text, path.name)
            tree = ast.parse(text)
            self.assertEqual([node.lineno for node in ast.walk(tree) if (isinstance(node, ast.Attribute) and node.attr in ("compare_link", "link")) or (isinstance(node, ast.Name) and node.id == "compare_link")], [], path.name)
            self.assertNotIn("webbrowser", text)
            self.assertNotIn("startfile", text)

    def test_the_default_opener_of_the_source_link_row_is_the_guarded_function_and_not_an_inline_call(self):
        tree = ast.parse(COMPONENTS.read_text(encoding="utf-8"))
        row = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "AttributionRow")
        init = next(node for node in row.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
        assigned = [node for node in ast.walk(init) if isinstance(node, ast.Assign) and any(isinstance(target, ast.Attribute) and target.attr == "_opener" for target in node.targets)]
        self.assertEqual(len(assigned), 1)
        self.assertEqual(ast.unparse(assigned[0].value), "opener or _open_in_browser")

    def test_no_label_or_browser_widget_opens_a_link_by_itself_and_link_signals_are_hooked_in_one_place(self):
        """`guarded_open` 을 돌아서 열리는 길 — 글자 위젯의 `setOpenExternalLinks(True)`(Qt 가 스스로 `QDesktopServices` 로 연다)·`QTextBrowser`·`setOpenLinks` 와, 링크 시그널(`linkActivated`·`anchorClicked`)을 걸어 열기를 부르는 곳이
        출처 링크 줄(`components.py` 의 `AttributionRow`) 하나뿐이어야 한다 — 새 화면(Pages·Blogger)이 링크 글자 위젯을 만들어도 몰래 열리지 않는다."""
        hooks = {}
        for path in sorted(UI.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            rel = path.relative_to(UI).as_posix()
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("setOpenExternalLinks", "setOpenLinks"):
                    self.assertTrue(len(node.args) == 1 and isinstance(node.args[0], ast.Constant) and node.args[0].value is False, f"{rel}:{node.lineno} 링크를 스스로 여는 설정이 거짓 하나가 아니다")
                if isinstance(node, (ast.Name, ast.Attribute)) and (node.id if isinstance(node, ast.Name) else node.attr) in ("QTextBrowser", "QWebEngineView", "QDesktopServices") and rel not in ("qt/shell.py", "qt/components.py"):
                    self.fail(f"{rel}:{node.lineno} 링크를 열 수 있는 위젯·서비스를 쓴다")
                if isinstance(node, ast.Attribute) and node.attr in ("linkActivated", "anchorClicked", "linkHovered"):
                    hooks.setdefault(rel, []).append(node.lineno)
        self.assertEqual(sorted(hooks), ["qt/components.py"], "링크 시그널을 거는 곳은 출처 링크 줄 하나뿐이다 — 새 곳이 생기면 열기 함수(`guarded_open`)를 지나는지 보고 이 시험을 함께 고친다")
        self.assertEqual(len(hooks["qt/components.py"]), 1)

    def test_the_checker_catches_every_way_around_the_guard(self):
        """이 검사 자체를 합성 소스로 — 우회는 모두 걸리고 올바른 모양은 걸리지 않는다(변이 MU-04: 열기 함수가 검사를 건너뛴다)."""
        good = "def qt_open_url(url):\n    '''x'''\n    return guarded_open(url, lambda checked: QDesktopServices.openUrl(QUrl(checked)))\n"
        self.assertEqual(guard_problems(good), [])
        self.assertEqual(wrapper_problems(good, "qt_open_url"), [])
        nested = "def f(url):\n    return guarded_open(url, lambda u: (lambda v: QDesktopServices.openUrl(QUrl(v)))(u))\n"
        self.assertEqual(guard_problems(nested), [], "람다 안의 람다는 같은 열기 인자 안이다")
        bypasses = {
            "직접 호출": "def qt_open_url(url):\n    return bool(QDesktopServices.openUrl(QUrl(url)))\n",
            "검사 뒤에 따로 호출": "def f(url):\n    guarded_open(url, print)\n    return QDesktopServices.openUrl(QUrl(url))\n",
            "다른 이름에 담아 넘기기": "def f(url):\n    open_it = QDesktopServices.openUrl\n    return guarded_open(url, open_it)\n",
            "or 로 이어 부르기": "def f(url):\n    return guarded_open(url, lambda u: 1) or QDesktopServices.openUrl(QUrl(url))\n",
            "인자 자리 바꾸기": "def f(url):\n    return guarded_open(QDesktopServices.openUrl, url)\n",
            "getattr 로 부르기": "def f(url):\n    g = getattr(QDesktopServices, 'openUrl')\n    return g(url)\n",
            "안쪽 함수 정의": "def f(url):\n    def inner(u):\n        return QDesktopServices.openUrl(QUrl(u))\n    return guarded_open(url, inner)\n",
            "클래스 몸통": "class A:\n    go = QDesktopServices.openUrl\n",
            "모듈 맨 위 대입": "OPEN = QDesktopServices.openUrl\n",
            "열기 인자가 아닌 첫 인자 자리": "def f(url):\n    return guarded_open(lambda u: QDesktopServices.openUrl(QUrl(u)), url)\n",
        }
        for label, source in bypasses.items():
            with self.subTest(way=label):
                self.assertTrue(guard_problems(source), f"우회가 걸리지 않았다: {label}")
        for label, source in {"검사 없이 바로 반환": "def qt_open_url(url):\n    return bool(QDesktopServices.openUrl(QUrl(url)))\n",
                              "검사를 둘째 문장에": "def qt_open_url(url):\n    ok = True\n    return guarded_open(url, lambda u: 1)\n",
                              "다른 글을 검사": "def qt_open_url(url):\n    return guarded_open('x', lambda u: 1)\n",
                              "머리글 없이 다른 반환": "def qt_open_url(url):\n    return url\n",
                              "함수 이름이 없음": "def other(url):\n    return guarded_open(url, lambda u: 1)\n"}.items():
            with self.subTest(wrapper=label):
                self.assertTrue(wrapper_problems(source, "qt_open_url"), f"첫 문장 규칙이 걸리지 않았다: {label}")


class GuardedOpenVideoCoreTest(unittest.TestCase):
    """D-1206 — 완성 쇼츠 영상 파일 열기 앞의 경로 모양 검사(이 PC 안 절대 경로·`.mp4`·돌아가는 구간 없음)."""

    def test_only_a_plain_local_mp4_absolute_path_is_opened(self):
        good = [r'C:\\Users\\tester\\CrewShorts\\vd-20261230-140012-ab12\\out\\short.mp4', "/home/tester/crew-shorts/vd-20261230-140012-ab12/out/short.mp4"]
        for path in good:
            with self.subTest(path=path):
                self.assertIsNone(open_url.local_video_path_problem(path))
                seen = Recorder()
                self.assertTrue(open_url.guarded_open_video(path, seen))
                self.assertEqual(seen.urls, [path], "검사한 경로를 그대로 연다")
        bad = ["", "short.mp4", "out/short.mp4", "\\\\server\\share\\short.mp4", "//server/share/short.mp4", "C:/x/../short.mp4", "C:/x/short.exe", "C:/x/short.mp4\n",
               "file:///C:/x/short.mp4", "https://example.test/short.mp4", "C:/x/" + "a" * 300 + ".mp4", None, 5, b"C:/x/short.mp4"]
        for path in bad:
            with self.subTest(path=str(path)[:40]):
                self.assertIsNotNone(open_url.local_video_path_problem(path))
                seen = Recorder()
                self.assertIs(open_url.guarded_open_video(path, seen), False)
                self.assertEqual(seen.urls, [], "모양이 아니면 열기 함수를 부르지 않는다")


@unittest.skipUnless(HAVE_QT, "PySide6 가 없다 — 진짜 열기 함수를 부르는 시험은 로컬(Qt 있는 환경)에서만 돈다")
class OpenUrlQtWiringTest(unittest.TestCase):
    """진짜 `qt_open_url`·출처 링크 기본 열기에 모양이 아닌 주소를 주면 `QDesktopServices.openUrl` 이 한 번도 불리지 않고, 모양이면 같은 글로 한 번 불린다."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "scripts"))
        import ui_offscreen
        ui_offscreen.prepare_environment()
        from PySide6.QtCore import QUrl
        from chanceblog_desktop.ui.qt import components, shell
        cls.QUrl = QUrl
        cls.modules = (shell, components)
        cls.opener = {shell: shell.qt_open_url, components: components._open_in_browser}

    def fake_desktop(self, module, answer=True):
        fake = mock.Mock()
        fake.openUrl = mock.Mock(return_value=answer)
        return fake, mock.patch.object(module, "QDesktopServices", fake)

    def test_a_shape_that_is_not_allowed_never_reaches_the_desktop_service(self):
        link = pages.compare_link(BRANCH, "제목")
        for module in self.modules:
            for url in (link, "file:///C:/Windows/System32/calc.exe", "https://evil.test/", "javascript:alert(1)", "", None, 5):
                with self.subTest(module=module.__name__.rsplit(".", 1)[-1], url=str(url)[:30]):
                    fake, patched = self.fake_desktop(module)
                    with patched:
                        self.assertIs(self.opener[module](url), False)
                    self.assertEqual(fake.openUrl.call_count, 0)

    def test_the_shorts_video_opener_refuses_other_paths_and_opens_a_local_mp4_as_a_file_url(self):
        from chanceblog_desktop.ui.qt import shell
        fake, patched = self.fake_desktop(shell)
        with patched:
            for path in ("https://evil.test/x.mp4", "C:/x/out/short.exe", "short.mp4"):
                self.assertIs(shell.qt_open_local_file(path), False)
            self.assertEqual(fake.openUrl.call_count, 0)
            self.assertIs(shell.qt_open_local_file("C:/shorts/out/short.mp4"), True)
            self.assertEqual(fake.openUrl.call_count, 1)
            self.assertEqual(fake.openUrl.call_args.args[0], self.QUrl.fromLocalFile("C:/shorts/out/short.mp4"))

    def test_an_allowed_shape_is_opened_once_with_the_same_text_and_the_answer_comes_back(self):
        for module in self.modules:
            for url in (login_url(), NAVER_WRITE, UNSPLASH):
                for answer in (True, False):
                    with self.subTest(module=module.__name__.rsplit(".", 1)[-1], url=url[:30], answer=answer):
                        fake, patched = self.fake_desktop(module, answer)
                        with patched:
                            self.assertIs(self.opener[module](url), answer)
                        self.assertEqual(fake.openUrl.call_count, 1)
                        self.assertEqual(fake.openUrl.call_args.args[0], self.QUrl(url), "열기 함수에 넘어간 주소가 검사한 글 그대로다")


if __name__ == "__main__":
    unittest.main()
