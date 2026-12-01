"""화면 어댑터가 서비스와 맺는 모든 연결을 허용 목록과 **정확히 같게** 지키는 검사 도우미(UI1C-BASE B3, 결정 D-948 — Pages·Blogger 어댑터가 함께 쓴다).

글 흐름 어댑터의 검사(`tests/test_ui_posts_core.py` 의 `PostsSourceRulesTest.service_problems`·`qt_write_problems`)를 **복사해 일반화**했다 — 허용 가져오기·허용 사용·허용 컨텍스트 사슬·서비스 모듈 별칭 이름을 인자로 받는다.
기존 시험 파일은 한 글자도 바꾸지 않았고, 복사가 규칙을 약하게 만들지 않았음은 차분 시험(`tests/test_ui_surface_support.py` 의 `SharedHelperMatchesPostsRuleTest` — 같은 도우미에 글 흐름 어댑터와 그 허용 목록을 주면 위반 0 이고
어댑터에 우회를 덧붙이면 기존 시험과 **같은 문장 목록**이 나온다)로 지킨다. 문장은 일부러 글 흐름 시험과 같은 말이다.

검사하는 것(`service_problems`):
  ① 서비스에서 가져오는 이름은 `service_imports` 와 정확히 같다(`from ..service.x import y`·`as` 별칭·`from .. import service`·`*` 도 센다, 절대 가져오기는 금지)
  ② 서비스 모듈 별칭(`module_names`)의 속성 접근은 `service_uses` 와 같고, 별칭을 속성 접근 없이 그냥 쓰는 곳(다른 이름에 담기·인자로 넘기기)이 없다
  ③ 컨텍스트(`ctx`·`self._context(...)` 를 담은 이름)의 속성 사슬은 `ctx_uses` 와 같다 ④ `getattr` 같은 동적 접근 이름이 없다
  ⑤ 컨텍스트의 이름(진짜 `Context` 의 공개 이름 전부)은 받는 변수 이름과 상관없이 허용된 사슬 밖에서 쓰지 않는다 ⑥ 컨텍스트는 `ctx = self._context(...)` 한 모양으로만 만들고 이름 `ctx` 는 속성 접근·호출 인자로만 읽는다
  ⑦ `sys`·`builtins`·`inspect`·`gc`·`importlib` 를 가져오지 않는다
  ⑧ (새로 더함) `late_modules` — 서비스 모듈을 **함수 몸통 안에서만** 가져온다(앱 시작이 접속 부품을 불러오지 않게 — `docs/SECURITY.md` 의 '스위치가 꺼진 동안은 접속 코드를 불러오지도 않는다'). 글 흐름 어댑터는 이 규칙을 쓰지 않는다(빈 목록).
**한계**: 이 검사는 이름과 모양으로 보는 시험 코드이지 실행 때의 방어가 아니다(문서 D-639) — 실제 방어는 서비스 관문·스위치·접속 0 시험이다.
"""
import ast
import dataclasses

DYNAMIC_NAMES = {"getattr", "setattr", "delattr", "vars", "globals", "locals", "__import__", "importlib", "import_module", "eval", "exec", "compile", "modules", "__dict__", "__globals__", "__builtins__"}
BANNED_STDLIB = {"sys", "builtins", "inspect", "gc", "importlib"}
QT_FILE_NAMES = {"QFile", "QSaveFile", "QTemporaryFile", "QTemporaryDir", "QTextStream", "QDataStream", "QDir", "QStandardPaths", "QIODevice", "QIODeviceBase", "QLockFile", "QSettings",
                 "QFileSystemWatcher", "QFileDialog"}
QT_WRITE_WORDS = {"WriteOnly", "ReadWrite", "Append", "Truncate", "NewOnly", "mkpath", "rmpath", "getSaveFileName", "getExistingDirectory"}
SERVICE_PACKAGE = "chanceblog_desktop.service"


def absolute(node, package="chanceblog_desktop.ui"):
    """`from … import` 가 가리키는 모듈의 전체 이름 — 점 하나는 이 파일이 있는 꾸러미, 둘은 그 위 꾸러미다."""
    if node.level == 0:
        return node.module or ""
    parts = package.split(".")
    parts = parts[: len(parts) - (node.level - 1)]
    return ".".join(parts + ([node.module] if node.module else []))


def context_names():
    """진짜 `Context`(서비스의 컨텍스트)의 공개 이름 전부 — 필드와 메서드(`git`·`backend`·`keystore`·`store`·`settings` …). 컨텍스트가 늘면 자동으로 넓어진다."""
    from chanceblog_desktop.service.context import Context
    return {field.name for field in dataclasses.fields(Context)} | {name for name in dir(Context) if not name.startswith("_")}


def allowed_context_attribute(node, parents, calls):
    """어댑터가 컨텍스트에서 쓰는 모양은 `ctx.<허용한 이름>()` — 허용한 이름(`calls`)은 `ctx_uses` 에서 온다(글 흐름은 `reading_only` 하나)."""
    parent = parents.get(node)
    if not (isinstance(node.value, ast.Name) and node.value.id == "ctx"):
        return False
    return node.attr in calls and isinstance(parent, ast.Call) and parent.func is node


def allowed_context_call(node, parents):
    """컨텍스트를 만드는 호출은 `ctx = self._context("…")`(대입 대상이 `ctx` 하나) 뿐이고, `self._factory(…)` 는 `_context` 함수 안에서만 부른다."""
    parent = parents.get(node)
    if node.func.attr == "_context":
        return isinstance(parent, ast.Assign) and len(parent.targets) == 1 and isinstance(parent.targets[0], ast.Name) and parent.targets[0].id == "ctx"
    current = parent
    while current is not None and not isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
        current = parents.get(current)
    return current is not None and current.name == "_context"


def allowed_ctx_load(node, parents):
    """이름 `ctx` 를 읽는 곳은 속성 접근(`ctx.x`)이거나 호출의 위치 인자(`f(ctx, …)`)뿐이다."""
    parent = parents.get(node)
    return (isinstance(parent, ast.Attribute) and parent.value is node) or (isinstance(parent, ast.Call) and node in parent.args)


def top_level_service_imports(source, late_targets, package="chanceblog_desktop.ui"):
    """모듈 맨 위(함수 몸통 안은 뺀다 — 클래스 몸통·`if`·`try` 안은 가져올 때 돌므로 센다)에서 `late_targets`(전체 이름) 가운데 하나를 가져오는 문장 → 설명 목록."""
    found = []

    def hits(name):
        return any(name == target or name.startswith(target + ".") for target in late_targets)

    def visit(nodes):
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if isinstance(node, ast.Import):
                found.extend(f"맨 위에서 가져온다: {ast.unparse(node)} (줄 {node.lineno})" for alias in node.names if hits(alias.name))
            elif isinstance(node, ast.ImportFrom):
                base = absolute(node, package)
                if hits(base) or any(hits(f"{base}.{alias.name}") for alias in node.names):
                    found.append(f"맨 위에서 가져온다: {ast.unparse(node)} (줄 {node.lineno})")
            else:
                for field in ("body", "orelse", "finalbody", "handlers"):
                    visit(getattr(node, field, []) or [])

    visit(ast.parse(source).body)
    return found


def service_problems(source, *, service_imports, service_uses, ctx_uses, module_names, late_targets=(), package="chanceblog_desktop.ui", names_of_context=None):
    """어댑터 소스가 서비스 층과 맺는 모든 연결이 허용 목록과 **정확히 같은지** 본다 → 어긋난 곳의 설명 목록(없으면 비어 있다).
    `service_imports` 는 {지역 이름: 전체 이름}, `module_names` 는 그 가운데 서비스 **모듈**인 지역 이름들(속성 접근을 따라가는 것), `service_uses` 는 `별칭.속성` 글 집합, `ctx_uses` 는 `ctx.이름` 글 집합이다."""
    tree, problems = ast.parse(source), []
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    pairs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            problems += [f"절대 가져오기는 쓰지 않는다: {alias.name}" for alias in node.names if alias.name.split(".")[0] == "chanceblog_desktop"]
        elif isinstance(node, ast.ImportFrom):
            base = absolute(node, package)
            for alias in node.names:
                target = f"{base}.{alias.name}"
                if base == SERVICE_PACKAGE or base.startswith(SERVICE_PACKAGE + ".") or target == SERVICE_PACKAGE:
                    pairs.append((alias.asname or alias.name, target))
    if sorted(pairs) != sorted(service_imports.items()):
        problems.append(f"서비스에서 가져오는 이름이 허용 목록과 다르다: {sorted(set(pairs) ^ set(service_imports.items()))}")
    module_targets = {service_imports[name] for name in module_names}
    aliases = {local for local, target in pairs if target in module_targets}
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in aliases and isinstance(node.ctx, ast.Load):
            parent = parents.get(node)
            if isinstance(parent, ast.Attribute) and parent.value is node:
                used.add(f"{node.id}.{parent.attr}")
            else:
                problems.append(f"서비스 모듈 별칭을 속성 접근 없이 쓴다: {node.id} (줄 {node.lineno})")
    if used != set(service_uses):
        problems.append(f"서비스 모듈의 속성 사용이 허용 목록과 다르다: {sorted(used ^ set(service_uses))}")
    roots = {"ctx"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) and node.value.func.attr in ("_context", "_factory"):
            roots |= {target.id for target in node.targets if isinstance(target, ast.Name)}
    chains = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and not isinstance(parents.get(node), ast.Attribute):
            names, current = [], node
            while isinstance(current, ast.Attribute):
                names.append(current.attr)
                current = current.value
            if isinstance(current, ast.Name) and current.id in roots:
                chains.add("ctx." + ".".join(reversed(names)))
    if chains != set(ctx_uses):
        problems.append(f"컨텍스트의 속성 사슬이 허용 목록과 다르다: {sorted(chains ^ set(ctx_uses))}")
    for node in ast.walk(tree):
        name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""
        if name in DYNAMIC_NAMES:
            problems.append(f"동적 접근 이름: {name} (줄 {node.lineno})")
    allowed_calls = {chain.split(".")[1] for chain in ctx_uses if chain.count(".") == 1}
    known = context_names() if names_of_context is None else names_of_context
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in known and not allowed_context_attribute(node, parents, allowed_calls):
            problems.append(f"컨텍스트의 이름이 허용된 두 사슬 밖에서 쓰였다: {node.attr} (줄 {node.lineno})")        # 글 흐름 시험과 같은 문장('두' 는 옛 말 그대로 — 차분 시험이 문장까지 견준다)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("_context", "_factory") and not allowed_context_call(node, parents):
            problems.append(f"컨텍스트는 `ctx = self._context(...)` 한 모양으로만 만든다 (줄 {node.lineno})")
        elif isinstance(node, ast.Name) and node.id == "ctx" and isinstance(node.ctx, ast.Load) and not allowed_ctx_load(node, parents):
            problems.append(f"컨텍스트 이름 ctx 를 속성 접근이나 호출 인자 밖에서 쓴다: 다른 이름에 담거나 묶음에 넣을 수 없다 (줄 {node.lineno})")
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            problems += [f"표준 도구 가져오기: {name} (줄 {node.lineno})" for name in modules if name.split(".")[0] in BANNED_STDLIB]
    if late_targets:
        problems += top_level_service_imports(source, late_targets, package)
    return problems


def qt_write_problems(source):
    """화면 층 소스의 Qt 파일 쓰기·경로 도구(`QFile` 열기 모드 쓰기·`QSaveFile`·`QTextStream`·`mkpath` …)를 이름으로 찾는다 → 설명 목록(없으면 비어 있다). 가져오기·이름·속성(`QtCore.QFile`)을 모두 본다."""
    problems = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            problems += [f"Qt 파일 도구 가져오기: {alias.name} (줄 {node.lineno})" for alias in node.names if alias.name.split(".")[-1] in QT_FILE_NAMES]
        elif isinstance(node, ast.Name) and node.id in QT_FILE_NAMES:
            problems.append(f"Qt 파일 도구 이름: {node.id} (줄 {node.lineno})")
        elif isinstance(node, ast.Attribute) and (node.attr in QT_FILE_NAMES or node.attr in QT_WRITE_WORDS):
            problems.append(f"Qt 파일 도구·쓰기 모드: {node.attr} (줄 {node.lineno})")
    return problems
