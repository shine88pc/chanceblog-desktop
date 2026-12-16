"""글 검토 진행 안내 문서(`docs/UI_POST_FLOW.md` 의 '글 검토의 진행 안내' 절 — 지금은 12절)와 결정 기록(D-1080–D-1089)이 **거짓이 되지 않게** 읽어서 확인하는 시험(PySide6 없이 돈다).

문서의 표 셋(단계·상태·다음 할 일 갈래)은 코드의 표(`ui/core/flow_rules.py`)에서 **이 파일의 함수가 만든 줄 그대로**다 — 문서를 손으로 고치거나 표가 바뀌면 이 시험이 빨개진다.
표를 다시 만들려면: `py -3.12 tests/test_ui_flow_doc.py --print` 가 세 표를 마크다운으로 찍는다(문서의 2절(단계·상태)·3절(갈래)에 붙인다).
절 번호는 제목(`## N. 글 검토의 진행 안내`)에서 찾는다 — 다른 갈래의 절이 먼저 붙어 번호가 밀려도 이 시험은 제목을 따라간다(소절 제목·절 안 참조·D-1080 의 절 번호는 새 번호로 같이 고쳐야 5번 시험이 통과한다).

지키는 것:
  1) 문서 표 셋의 데이터 줄이 코드의 표와 글자까지 같다(단계 표 · 상태 표 — 두 번째 소절 / 다음 할 일 갈래 표 — 세 번째 소절). 새 상태·새 갈래·바뀐 문장은 문서도 고쳐야 통과한다.
  2) 시험 표(아홉 번째 소절)의 모든 줄이 다섯 칸이고 번호가 F01 부터 빠짐없이 이어지며 단계 칸이 `진행 안내` 이고, 줄이 적은 시험 클래스(백틱)는 실제로 있고 그 안에 시험이 하나 이상 있다.
     이 갈래의 시험 파일 여섯(이 파일 포함)의 모든 시험 클래스(부품 클래스 제외)가 표에 올라 있다.
  3) 문서가 말하는 이름이 실제로 있다: 고정 줄이 부르는 셸 메서드(`CALL_TARGETS`)·막다른 길 정리의 셸 메서드·`AppState` 의 메서드·`posts_screen` 첫 줄의 `sync_flow_bar` 한 줄·`_posts_builder` 가 그대로라는 말.
  4) 이 갈래의 결정 D-1080–D-1089 가 문서(열 번째 소절)와 결정 기록에 하나씩 있고 자기 구간을 넘지 않으며 큰 결정 표 안에서 서로 이어진 한 덩어리다.
  5) 문서 안의 번호가 실제 제목과 맞다: 소절 제목 번호가 1부터 빠짐없이 이어지고 제목이 자기 소절이며, 절 안 교차 참조(12-3 같은)가 의도한 소절을 가리키고, 결정 행이 말하는 문서 절 번호가 큰 절 번호다.
"""
import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import flow_rules as fr  # noqa: E402
from chanceblog_desktop.ui.core import post_rules  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

DOC = ROOT / "docs" / "UI_POST_FLOW.md"
LOG = ROOT / "docs" / "DECISIONS.md"
QT_DIR = ROOT / "src" / "chanceblog_desktop" / "ui" / "qt"
TEST_FILES = ("test_ui_flow_rules.py", "test_ui_flow_claims.py", "test_ui_flow_view.py", "test_ui_qt_flow.py", "test_ui_flow_doc.py", "test_qt_typing_guard.py")
OWN = tuple(range(1080, 1090))
FAMILY_NAMES = {fr.PAGES: "GitHub Pages", fr.BLOGGER: "Blogger", fr.NAVER: "네이버"}
TONE_NAMES = {"info": "진행", "warn": "막힘·되돌아감", "ok": "끝남"}
PART_NAMES = {"panel": "검토 카드", "area": "Pages 구역", "package": "복사 패키지 카드", "card": "Blogger 카드", "fix": "막힘 줄 아래 `이 글 고치기`", "nav": "메뉴"}


# ---- 코드의 표 → 마크다운 줄 -------------------------------------------------------------------------------------------------------------
def stage_rows():
    """가족마다 단계 이름을 앞에서부터 이은 한 줄."""
    return [f"| {FAMILY_NAMES[family]} | " + " → ".join(T[fr.STAGE_TEXT[key]] for key in keys) + " |" for family, keys in fr.STAGES.items()]


def state_rows():
    """(가족, 상태) 마다 한 줄 — 끝낸 단계 수·어조·글 목록 카드의 구절(Blogger 는 목록 카드에 없다)."""
    rows = []
    for (family, status), row in fr.ROWS.items():
        phrase = T[row.phrase] if row.phrase else "(목록 카드에 없음)"
        rows.append(f"| {FAMILY_NAMES[family]} | `{status}` {post_rules.status_text(status)} | {row.done}/{len(fr.STAGES[family])} | {TONE_NAMES[row.tone]} | {phrase} |")
    return rows


def where_said(step):
    """그 갈래를 말하는 (가족, 상태) 들을 가족별로 모은 글 — 글 고치는 중 갈래는 어느 상태에서든이다."""
    if step == fr.EDITING:
        return "글을 고치는 중(어느 상태든)"
    found = {}
    for (family, status), steps in fr.STEP_OF.items():
        if step in steps:
            found.setdefault(family, []).append(post_rules.status_text(status))
    return " · ".join(f"{FAMILY_NAMES[family]} {'·'.join(names)}" for family, names in found.items())


def step_rows():
    """다음 할 일 갈래마다 한 줄 — 문장·단추(없으면 '없음')·단추를 찾는 곳과 부르는 법·말하는 상태."""
    rows = []
    for step, (key, button) in fr.STEPS.items():
        if button:
            action = fr.ACTIONS[button]
            label = f"`{button}` ({PART_NAMES[action.source]}의 단추) → " + (f"`{action.target}` 를 부른다" if action.mode == "call" else f"`{action.target}` 단추로 데려간다")
        else:
            label = "없음"
        rows.append(f"| `{step}` | {T[key]} | {label} | {where_said(step)} |")
    return rows


def tables():
    return {
        "단계": ("| 가족 | 단계(앞에서부터) |", "|---|---|", stage_rows()),
        "상태": ("| 가족 | 서비스 상태 | 끝낸 단계 | 어조 | 글 목록 카드의 구절 |", "|---|---|---|---|---|", state_rows()),
        "갈래": ("| 갈래 | 문장 | 단추 | 말하는 상태 |", "|---|---|---|---|", step_rows()),
    }


def flow_number():
    """문서에서 이 갈래의 큰 절 번호 — `## N. 글 검토의 진행 안내 …` 제목에서 찾는다(다른 갈래의 절이 먼저 붙어 번호가 밀려도 시험이 제목을 따라간다)."""
    found = re.search(r"(?m)^## (\d+)\. 글 검토의 진행 안내", DOC.read_text(encoding="utf-8"))
    if found is None:
        raise AssertionError("문서에 '## N. 글 검토의 진행 안내' 절이 없다")
    return int(found.group(1))


def section_of(sub):
    """문서에서 `### <N>-<sub>.` 으로 시작하는 소절의 본문(다음 `###`·`##` 앞까지) — N 은 `flow_number()`."""
    heading = f"### {flow_number()}-{sub}."
    text = DOC.read_text(encoding="utf-8")
    start = text.index(heading)
    ends = [index for index in (text.find("\n### ", start + len(heading)), text.find("\n## ", start + len(heading))) if index >= 0]
    return text[start:min(ends) if ends else len(text)]


def data_lines(block, first_cell_pattern):
    """절 본문에서 첫 칸이 `first_cell_pattern` 에 맞는 표 줄만(머리·구분선 제외 — 첫 칸이 다르다)."""
    return [line.rstrip() for line in block.splitlines() if re.match(r"^\| " + first_cell_pattern, line)]


def matrix_rows():
    block = section_of(9)
    rows = []
    for line in block.splitlines():
        if re.match(r"^\| F\d\d \|", line):
            rows.append([cell.strip() for cell in line.strip().strip("|").split(" | ")])
    return rows


def classes_in(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {node.name: sum(1 for item in node.body if isinstance(item, ast.FunctionDef) and item.name.startswith("test_")) for node in tree.body if isinstance(node, ast.ClassDef)}


def own_block_problems(log_text):
    """결정 행 D-1080…D-1089 가 큰 결정 표 안에서 **서로 이어진 한 덩어리**(오름차순·한 번씩·사이에 남의 행 없음)인지 본다. 문제가 있으면 문장 목록을, 없으면 빈 목록을 돌려준다."""
    rows = re.findall(r"(?m)^\| D-(\d+) \|", log_text)
    own = [str(number) for number in OWN]
    places = [index for index, number in enumerate(rows) if number in own]
    if [rows[index] for index in places] != own:
        return ["D-1080…D-1089 가 오름차순으로 한 번씩 있지 않다(빠진 행·겹친 행·순서가 바뀐 행이 있다)"]
    if places != list(range(places[0], places[0] + len(own))):
        return ["사이에 남의 행이 끼어 열 행이 이어져 있지 않다"]
    return []


class DocTablesEqualCodeTest(unittest.TestCase):
    def check(self, name, first_cell_pattern, sub):
        header, _separator, expected = tables()[name]
        block = section_of(sub)
        where = f"{flow_number()}-{sub}"
        self.assertIn(header, block.splitlines(), f"{where} 의 {name} 표 머리 줄이 다르다 — `py -3.12 tests/test_ui_flow_doc.py --print` 로 다시 만든다")
        found = data_lines(block, first_cell_pattern)
        self.assertEqual(found, expected, f"{where} 의 {name} 표가 코드의 표와 다르다 — `py -3.12 tests/test_ui_flow_doc.py --print` 로 다시 만든다")

    def test_the_stage_table_is_the_code_table(self):
        self.check("단계", r"(GitHub Pages|Blogger|네이버) \| [^|]*→", 2)

    def test_the_state_table_is_the_code_table(self):
        self.check("상태", r"(GitHub Pages|Blogger|네이버) \| `[A-Z_]+`", 2)

    def test_the_step_table_is_the_code_table(self):
        self.check("갈래", r"`[a-z_]+` \|", 3)

    def test_every_state_and_every_step_of_the_code_is_in_the_tables(self):
        """표를 만드는 함수가 코드의 모든 칸을 덮는다(문서가 빠뜨릴 수 없다 — 위 셋은 줄이 같아야 하므로)."""
        self.assertEqual(len(state_rows()), len(fr.ROWS))
        self.assertEqual(len(step_rows()), len(fr.STEPS))
        self.assertEqual(len(stage_rows()), len(fr.STAGES))
        every_state = {(family, status) for family, flow in st.FLOWS.items() for status in flow}
        self.assertEqual(set(fr.ROWS), every_state, "서비스의 상태 기계의 모든 (가족, 상태) 에 줄이 있다")
        said = {step for steps in fr.STEP_OF.values() for step in steps} | {fr.EDITING}
        self.assertEqual(said, set(fr.STEPS), "말할 곳이 없는 갈래·표에 없는 갈래가 없다")


class DocMatrixTest(unittest.TestCase):
    def test_every_matrix_row_has_five_cells_and_numbers_run_without_gaps(self):
        rows = matrix_rows()
        self.assertGreaterEqual(len(rows), 10)
        for index, row in enumerate(rows, start=1):
            self.assertEqual(len(row), 5, row)
            self.assertEqual(row[0], f"F{index:02d}", "번호가 F01 부터 빠짐없이 이어진다")
            self.assertEqual(row[3], "진행 안내", f"{row[0]}: 단계 칸은 `진행 안내` 이다")

    def test_every_class_a_row_names_exists_and_has_tests_and_no_class_is_missing(self):
        listed = {}
        for row in matrix_rows():
            for name in re.findall(r"`(\w+)`", row[4]):
                listed.setdefault(name, row[0])
        found = {}
        for filename in TEST_FILES:
            for name, count in classes_in(ROOT / "tests" / filename).items():
                found[name] = count
        for name, row_number in listed.items():
            self.assertIn(name, found, f"{row_number}: 표가 적은 시험 클래스 `{name}` 이 없다")
            self.assertGreater(found[name], 0, f"{row_number}: `{name}` 안에 시험이 없다")
        helpers = {name for name, count in found.items() if count == 0}
        self.assertEqual(sorted(set(found) - set(listed) - helpers), [], "표에 없는 시험 클래스가 있다 — 새 시험 클래스는 표에 올린다")


def method_names(path, class_name):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return {item.name for item in node.body if isinstance(item, ast.FunctionDef)}
    return set()


class DocNamesAreRealTest(unittest.TestCase):
    def test_the_shell_methods_the_bar_may_call_exist_on_the_shell(self):
        """고정 줄 단추가 부를 수 있는 이름(`CALL_TARGETS`)은 모두 셸(`AppShell` 과 섞어 쓰는 묶음들)에 실제로 있는 메서드다."""
        defined = set()
        for path in QT_DIR.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    defined |= {item.name for item in node.body if isinstance(item, ast.FunctionDef)}
        self.assertEqual(sorted(fr.CALL_TARGETS - defined), [], "고정 줄이 부르는 이름이 셸에 없다")

    def test_the_dead_end_methods_the_doc_names_exist(self):
        mixin = method_names(QT_DIR / "flow_actions.py", "FlowBarMixin")
        for name in ("sync_flow_bar", "flow_bar_refresh", "flow_action", "history_open_post", "home_make_draft"):
            self.assertIn(name, mixin, name)
        self.assertIn("home_from_logo", method_names(QT_DIR / "shell.py", "AppShell") | mixin)
        state_path = ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "app_state.py"
        state = method_names(state_path, "AppState")
        for name in ("history_open", "drawer_make"):
            self.assertIn(name, state, name)
        self.assertIn("self.flow = FlowGuide(self)", state_path.read_text(encoding="utf-8"), "`AppState` 가 진행 안내(`FlowGuide`)를 하나 세운다")

    def test_the_posts_screen_syncs_the_bar_in_its_first_line_and_the_builder_is_unchanged(self):
        tree = ast.parse((QT_DIR / "post_screen.py").read_text(encoding="utf-8"))
        function = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "posts_screen"][0]
        body = [node for node in function.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]
        self.assertEqual(ast.unparse(body[0]), "shell.sync_flow_bar(vm.get('flow'))", "글 검토 화면 함수의 첫 줄이 고정 줄을 맞춘다")
        screens = ast.parse((QT_DIR / "screens.py").read_text(encoding="utf-8"))
        builder = [node for node in screens.body if isinstance(node, ast.FunctionDef) and node.name == "_posts_builder"][0]
        self.assertIn("add_resume_row(shell, posts_screen(shell, shell.state.posts_view()))", ast.unparse(builder), "`_posts_builder` 는 NAV 가 못박은 모양 그대로다")


class DocDecisionsTest(unittest.TestCase):
    def test_the_decisions_d1080_to_d1089_are_one_contiguous_block_inside_the_big_table(self):
        self.assertEqual(own_block_problems(LOG.read_text(encoding="utf-8")), [])

    def test_the_synthetic_tables_the_check_must_refuse(self):
        good = "".join(f"| D-{number} | x |\n" for number in range(1075, 1095))
        self.assertEqual(own_block_problems(good), [])
        self.assertTrue(own_block_problems(good.replace("| D-1083 | x |\n", "")), "빠진 행")
        self.assertTrue(own_block_problems(good.replace("| D-1083 | x |\n", "| D-1083 | x |\n| D-2000 | y |\n")), "사이에 끼어든 남의 행")
        swapped = good.replace("| D-1083 | x |\n| D-1084 | x |\n", "| D-1084 | x |\n| D-1083 | x |\n")
        self.assertTrue(own_block_problems(swapped), "순서가 바뀐 행")

    def test_the_doc_summary_lists_every_decision_once(self):
        block = section_of(10)
        for number in OWN:
            self.assertEqual(len(re.findall(rf"D-{number}\b", block)), 1, f"문서 {flow_number()}-10 에 D-{number} 가 한 번만 있다")


TITLE_WORDS = {1: "고정 줄", 2: "단계와 상태", 3: "다음 할 일 갈래", 4: "알림의 정직", 5: "문구 정정", 6: "막다른 길", 7: "글 목록 카드", 8: "알려진 한계", 9: "시험 매트릭스", 10: "결정", 11: "만나는 곳"}
# 문서 12절 안의 절 참조(`12-3` 같은) 전부 — (참조 바로 앞 열 글자[큰 절 번호는 N 으로], 가리키는 소절 번호) 를 문서에 나오는 순서대로. 새 참조를 더하거나 번호를 바꾸면 여기에도 적는다
# (참조가 엉뚱한 소절을 가리키게 바뀌거나 사라지면 이 시험이 빨개진다).
REFERENCES = [
    ("고정 줄 하나**(", 1), ("**(N-1부터 ", 3), ("이게 하는 것**(", 4), (" 것**(N-4·", 5), (" 길 셋 정리**(", 6), ("일' 한 구절**(", 7), ("그대로** 부른다(", 3), ("은 알려진 한계다(", 8),
    ("닫는다 — 뿌리는 ", 8), (" 칩으로 돌아간다(", 1), ("신 누르지 않는다(", 1), ("끝낸 것으로 센다(", 2), ("인 문장만** — ", 4), ("리와 모양** — ", 1), ("단추의 일** — ", 3), ("문구 정정** — ", 5),
    (" 일 구절** — ", 7), ("글 열기`** — ", 6), ("는 홈으로** — ", 6), ("추천 서랍** — ", 6), ("한 판단들** — ", 8),
]


def number_problems(doc_text, log_text):
    """문서의 이 갈래 절 안 번호 문제 목록(없으면 빈 목록) — ① 소절 제목 번호가 큰 절 번호로 시작해 1부터 빠짐없이 이어지고 제목이 자기 소절이다 ② 절 안의 모든 참조(`N-k`)가 `REFERENCES` 와 같고
    가리키는 소절이 있다 ③ 결정 행 D-1080…D-1089 가 말하는 `docs/UI_POST_FLOW.md N절` 이 큰 절 번호이고 D-1080 이 그 말을 한다."""
    problems = []
    found = re.search(r"(?m)^## (\d+)\. 글 검토의 진행 안내[^\n]*\n", doc_text)
    if found is None:
        return ["문서에 '## N. 글 검토의 진행 안내' 절이 없다"]
    number = found.group(1)
    following = re.search(r"(?m)^## ", doc_text[found.end():])
    section = doc_text[found.start():found.end() + following.start()] if following else doc_text[found.start():]
    headings = re.findall(r"(?m)^### (\d+)-(\d+)\. ([^\r\n]*)", section)
    if [(big, int(sub)) for big, sub, _title in headings] != [(number, sub) for sub in range(1, len(headings) + 1)]:
        problems.append(f"소절 제목 번호가 {number}-1 부터 빠짐없이 이어지지 않는다: " + ", ".join(f"{big}-{sub}" for big, sub, _title in headings))
    titles = {int(sub): title for _big, sub, title in headings}
    for sub, word in TITLE_WORDS.items():
        if word not in titles.get(sub, ""):
            problems.append(f"{number}-{sub} 소절의 제목에 '{word}' 이 없다: {titles.get(sub)!r}")
    if len(titles) != len(TITLE_WORDS):
        problems.append(f"소절이 {len(TITLE_WORDS)}개가 아니다: {len(titles)}")
    pattern = re.compile(r"(?<![\d.\-])" + number + r"-(\d{1,2})(?!\d|-\d)")
    refs = []
    for line in section.split("\n"):
        if line.startswith("#"):
            continue
        for match in pattern.finditer(line):
            refs.append((line[max(0, match.start() - 10):match.start()].replace(number + "-", "N-"), int(match.group(1))))
    if refs != REFERENCES:
        problems.append(f"절 안 참조가 의도한 목록과 다르다 — 더 있거나 번호·자리가 바뀌었다: {[item for item in refs if item not in REFERENCES]} / 빠진 것 {[item for item in REFERENCES if item not in refs]}")
    for _left, sub in refs:
        if sub not in titles:
            problems.append(f"{number}-{sub} 를 가리키는 참조가 있는데 그 소절이 없다")
    said = {}
    for match in re.finditer(r"(?m)^\| D-(\d+) \|[^\n]*", log_text):
        if int(match.group(1)) in OWN:
            said[int(match.group(1))] = re.findall(r"UI_POST_FLOW\.md`\s*(\d+)절", match.group(0))
    for decision, numbers in said.items():
        for wrong in (item for item in numbers if item != number):
            problems.append(f"D-{decision} 이 문서 {wrong}절이라고 하는데 이 갈래의 절은 {number}절이다")
    if number not in said.get(1080, []):
        problems.append("D-1080 이 문서의 절 번호를 말하지 않는다(`docs/UI_POST_FLOW.md` N절)")
    return problems


class DocNumbersTest(unittest.TestCase):
    """문서 안의 번호가 실제 제목과 맞는다 — 소절 번호(12-5 같은)·절 안 교차 참조(12-3 같은)·결정 행의 `UI_POST_FLOW.md 12절`. 이 셋을 틀리게 바꿔도 다른 시험이 빨개지지 않던 틈을 막는다.
    번호는 큰 절 제목(`## N. 글 검토의 진행 안내`)에서 찾으므로 다른 갈래의 절이 먼저 붙어 N 이 밀려도 그대로 돈다."""

    def test_the_numbers_in_the_doc_match_the_real_titles(self):
        self.assertEqual(number_problems(DOC.read_text(encoding="utf-8"), LOG.read_text(encoding="utf-8")), [])

    def test_the_check_refuses_wrong_numbers(self):
        """검사 함수 자체를 문서의 사본에서 고장 내 본다 — 소절 번호를 바꾸고 · 교차 참조를 엉뚱한 소절로 돌리고 · 결정 행의 절 번호를 바꾸면 각각 문제가 나온다(고장 내지 않은 사본은 문제가 없다)."""
        doc, log = DOC.read_text(encoding="utf-8"), LOG.read_text(encoding="utf-8")
        number = flow_number()
        self.assertEqual(number_problems(doc, log), [])

        def once(text, old, new):
            self.assertEqual(text.count(old), 1, old)
            return text.replace(old, new)

        self.assertTrue(number_problems(once(doc, f"### {number}-5. ", f"### {number}-6. "), log), "소절 번호를 바꿈(빠지고 겹침)")
        self.assertTrue(number_problems(once(doc, f"### {number}-5. 문구 정정", f"### {number}-5. 다른 제목"), log), "소절 제목이 자기 소절이 아님")
        self.assertTrue(number_problems(once(doc, f"그대로** 부른다({number}-3)", f"그대로** 부른다({number}-5)"), log), "교차 참조가 엉뚱한 소절을 가리킴")
        self.assertTrue(number_problems(once(doc, f"({number}-4·{number}-5)", f"({number}-4·{number}-9)"), log), "참조의 번호가 바뀜")
        self.assertTrue(number_problems(doc, once(log, f"`docs/UI_POST_FLOW.md` {number}절", f"`docs/UI_POST_FLOW.md` {number - 1}절")), "결정 행의 절 번호가 바뀜")
        self.assertTrue(number_problems(doc, once(log, f"`docs/UI_POST_FLOW.md` {number}절", "`docs/UI_POST_FLOW.md` 절")), "결정 행이 절 번호를 말하지 않음")


if __name__ == "__main__":
    if "--print" in sys.argv:
        for title, (header, separator, rows) in tables().items():
            print(f"[{title}]")
            print(header)
            print(separator)
            print("\n".join(rows))
            print()
    else:
        unittest.main()
