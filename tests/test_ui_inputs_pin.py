"""입력 칸 정리(INPUTS-1)의 '글 받는 부품 고정' 시험 — PySide6 없이 돈다(CI 와 같은 조건). 화면 쪽 소스를 읽기만 한다(파일을 쓰거나 바꾸지 않는다).

운영자 원칙: "이 칸에는 무엇을 키인하라고 놔둔 거지? 어떤 형식으로 적어야 하는 게 맞을까? 라는 고민이 있어서는 안 된다." — 그래서 글을 받는 칸은 결정표(`docs/UI_INPUTS.md` 1절)에 있는 것만 있어야 한다. 누가 칸을 몰래 더하거나 없애면 이 시험이 빨개져 표를 먼저 고치게 한다.

지키는 것:
  1) 화면 쪽 소스(`ui/qt`)에서 글을 받는 부품(한 줄 입력·비밀 입력·글자로 보이는 입력·여러 줄 입력·제목 입력·붙여 넣기 상자·한 줄 고치기 …)을 만드는 곳과 부품 종류를 정의한 곳의 목록(파일·위치·부품·개수)이 문서 3-1 표와 같다.
     Qt 의 글 받는 부품(`QLineEdit`·`QPlainTextEdit`·`QTextEdit`·숫자·날짜·고르기 상자)을 직접 만들거나 그것에서 새 부품 종류를 이어받는 것도 같은 표에 올라야 한다.
  2) 문서 3-2 표(화면 상태마다 글 받는 부품의 이름·처음 보임 여부 — Qt 시험 `test_ui_qt_inputs_pin` 이 실제 화면과 맞춘다)의 칸 번호는 모두 결정표에 있는 번호다(글 검토의 T18–T25 는 INPUTS-2 가 채운다).
  3) 결정표에서 '숨김'·'제거' 로 정한 칸은 3-2 표에서 '처음 보임' 이 없음인 행에만 나온다 — 화면에 칸이 없다.
  4) 결정표의 모든 칸(숨김·제거 포함)은 3-2 표 어딘가에 번호가 있다 — 칸이 어디에 있는지(또는 왜 없는지) 모르는 결정은 없다.
실제 블로그·키 값은 이 시험에 없다.
"""
import ast
import re
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QT_DIR = ROOT / "src" / "chanceblog_desktop" / "ui" / "qt"
DOC = ROOT / "docs" / "UI_INPUTS.md"
QT_BASES = {"QLineEdit", "QPlainTextEdit", "QTextEdit", "QSpinBox", "QDoubleSpinBox", "QComboBox", "QDateEdit", "QTimeEdit", "QDateTimeEdit", "QKeySequenceEdit"}
DEFINE = "정의"                                       # 글 받는 부품의 새 종류를 정의한 곳(Qt 기본 부품을 이어받은 클래스)의 부품 칸 글
WORDS = ("유지", "자동 채움", "고르기로", "접기", "숨김", "제거")       # 결정표의 결정 낱말(문서 머리에 있는 여섯)
HIDDEN_DECISIONS = ("숨김", "제거")                    # 결정표에서 화면에 칸이 없게 한 결정
PART_WORDS = ("한 줄", "비밀 한 줄", "TitleInput", "LineEditor", "TextArea", "PasteBox", "BodyBox")      # 3-2 표의 '부품' 칸에 쓰는 낱말(실제 화면에서 알아볼 수 있는 종류) — 읽기 전용이면 뒤에 '·읽기 전용'
OWNED_BY_INPUTS_2 = {f"T{number}" for number in range(18, 26)}      # 글 검토 화면의 칸 — INPUTS-2 가 맡는다


# ---- 소스 훑기 -----------------------------------------------------------------------------------------------------------------------------
def _base_names(node):
    names = set()
    for base in node.bases:
        if isinstance(base, ast.Name):
            names.add(base.id)
        elif isinstance(base, ast.Attribute):
            names.add(base.attr)
    return names


def _call_name(node):
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    return func.attr if isinstance(func, ast.Attribute) else ""


def scan_sites(directory=QT_DIR):
    """`ui/qt` 의 소스에서 글 받는 부품을 만드는 곳 → {(파일, 위치, 부품): 개수}. 부품 종류를 정의한 곳은 부품 칸이 '정의' 다.
    부품 종류 = Qt 글 받는 기본 부품과, 그것을 (몇 단계를 거쳐서든) 이어받은 클래스, 그리고 본체에서 기본 부품을 만들어 돌려주는 모듈 최상위 함수(`TextInput`·`SecretInput`·`OpenInput`)."""
    trees = {path: ast.parse(path.read_text(encoding="utf-8")) for path in sorted(directory.rglob("*.py"))}
    kinds = set(QT_BASES)
    changed = True
    while changed:
        changed = False
        for tree in trees.values():
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and _base_names(node) & kinds and node.name not in kinds:
                    kinds.add(node.name)
                    changed = True
    factories = set()
    for tree in trees.values():
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and any(isinstance(inner, ast.Call) and _call_name(inner) in QT_BASES for inner in ast.walk(node)):
                factories.add(node.name)
    sites = Counter()
    for path, tree in trees.items():
        relative = path.relative_to(directory).as_posix()

        def visit(node, scope):
            for child in ast.iter_child_nodes(node):
                inner = scope
                if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    inner = scope + [child.name]
                if isinstance(child, ast.ClassDef) and child.name in kinds - QT_BASES:
                    sites[(relative, child.name, DEFINE)] += 1
                if isinstance(child, ast.Call) and _call_name(child) in kinds | factories:
                    sites[(relative, ".".join(scope) or "(모듈)", _call_name(child))] += 1
                visit(child, inner)
        visit(tree, [])
    return sites


# ---- 문서 표 읽기 --------------------------------------------------------------------------------------------------------------------------
def doc_tables(path=DOC):
    """문서의 제목 줄(`#` 뒤의 글) → 그 아래 표의 자료 행(칸 글의 목록). 머리 줄과 구분 줄은 뺀다."""
    tables, heading = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            heading = line.lstrip("# ").strip()
            continue
        if heading is None or not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if set("".join(cells)) <= set("-: "):
            continue
        tables.setdefault(heading, []).append(cells)
    return {key: rows[1:] for key, rows in tables.items()}


def section(tables, prefix):
    found = [rows for heading, rows in tables.items() if heading.startswith(prefix)]
    assert len(found) == 1, f"문서에 '{prefix}' 로 시작하는 표가 하나 있어야 한다({len(found)}개)"
    return found[0]


def decisions(tables):
    """결정표(1절)의 번호 → 결정 낱말(`WORDS` 여섯 중 하나). 칸 글 '유지(이름표를 …)' 처럼 뒤에 설명이 붙은 것은 앞 낱말만 본다 — 여섯 낱말로 시작하지 않는 행이 있으면 시험이 멈춘다."""
    found = {}
    for heading, rows in tables.items():
        if re.match(r"1-\d\.", heading):
            for cells in rows:
                word = next((word for word in WORDS if cells[3].startswith(word)), None)
                assert word, f"결정 낱말이 아닌 결정: {cells[:4]}"
                assert cells[0] not in found, f"번호가 겹친다: {cells[0]}"
                found[cells[0]] = word
    return found


def cited(cell):
    """3-2 표의 '칸' 글 → 번호 낱말들. `T04–T08` 같은 범위는 펼치고, 번호가 아닌 말(괄호 설명)은 건너뛴다."""
    found = []
    for token in re.split(r"[,，]\s*", cell):
        token = token.strip()
        span = re.fullmatch(r"T(\d\d)\s*[–-]\s*T(\d\d)", token)
        if span:
            found += [f"T{number:02d}" for number in range(int(span.group(1)), int(span.group(2)) + 1)]
        elif re.fullmatch(r"(T\d\d(-[가-힣A-Za-z]+)?|U-14|P0\d|\(선호 글 유형\))", token):
            found.append(token)
    return found


def sites_in_doc(tables):
    rows = section(tables, "3-1.")
    table = Counter()
    for cells in rows:
        assert len(cells) == 5, f"3-1 표의 한 행은 칸이 다섯이다: {cells}"
        table[(cells[0], cells[1], cells[2])] += int(cells[3])
    return table


# ---- 시험 ----------------------------------------------------------------------------------------------------------------------------------
class SourceSitesTest(unittest.TestCase):
    def test_the_places_that_make_text_receiving_parts_are_exactly_the_ones_in_the_doc_table(self):
        found = scan_sites()
        listed = sites_in_doc(doc_tables())
        self.assertGreaterEqual(sum(found.values()), 25, "훑기가 비어 있지 않다")
        self.assertEqual({key: count for key, count in found.items() if listed.get(key) != count}, {}, "소스에는 있는데 표에 없거나 개수가 다른 곳 — 글 받는 부품을 더하려면 결정표(1절)와 3-1 표를 먼저 고쳐요")
        self.assertEqual({key: count for key, count in listed.items() if found.get(key) != count}, {}, "표에는 있는데 소스에 없거나 개수가 다른 곳 — 없앴다면 표에서도 지워요")

    def test_a_text_part_made_somewhere_new_is_found_even_through_a_derived_class_or_a_factory(self):
        """훑는 규칙 자체의 시험 — 가짜 소스로 새 곳을 만들면 목록에 오른다(이어받은 클래스·만들어 돌려주는 함수·직접 만들기 세 길)."""
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "one.py").write_text("from PySide6.QtWidgets import QLineEdit, QPlainTextEdit\n"
                                         "class Mine(QPlainTextEdit):\n    pass\n"
                                         "class Deeper(Mine):\n    pass\n"
                                         "def Make(label):\n    return QLineEdit()\n"
                                         "class Screen:\n    def build(self):\n        a = Mine()\n        b = Deeper()\n        c = Make('x')\n        d = QLineEdit()\n", encoding="utf-8")
            found = scan_sites(root)
        self.assertEqual(found, Counter({("one.py", "Mine", DEFINE): 1, ("one.py", "Deeper", DEFINE): 1, ("one.py", "Make", "QLineEdit"): 1,
                                         ("one.py", "Screen.build", "Mine"): 1, ("one.py", "Screen.build", "Deeper"): 1, ("one.py", "Screen.build", "Make"): 1, ("one.py", "Screen.build", "QLineEdit"): 1}))


class DecisionTableTest(unittest.TestCase):
    def setUp(self):
        self.tables = doc_tables()
        self.decided = decisions(self.tables)
        self.screens = section(self.tables, "3-2.")

    def test_the_screen_table_has_five_cells_per_row_and_each_part_word_and_visibility_word_is_a_known_one(self):
        self.assertGreaterEqual(len(self.screens), 40)
        classes = {kind for _file, _scope, kind in sites_in_doc(self.tables)}
        for cells in self.screens:
            self.assertEqual(len(cells), 5, cells)
            part = cells[1].split("·")[0]
            self.assertTrue(part in PART_WORDS or cells[1] == "(부품 없음)", f"모르는 부품 낱말: {cells}")
            self.assertTrue(part not in PART_WORDS[2:] or part in classes, f"소스에 없는 부품 종류: {cells}")
            self.assertTrue(cells[1] == "(부품 없음)" or cells[1] == part or cells[1] == part + "·읽기 전용", cells)
            self.assertIn(cells[3], ("보임", "접힘", "없음"), cells)
            self.assertTrue(cells[3] != "없음" or cells[1] == "(부품 없음)" or cells[2].startswith("("), f"없는 부품은 이름 칸에 까닭을 괄호로 적는다: {cells}")

    def test_every_cited_number_is_in_the_decision_table_except_the_review_screen_owned_by_inputs_2(self):
        for cells in self.screens:
            for number in cited(cells[4]):
                if number in OWNED_BY_INPUTS_2:
                    continue
                self.assertIn(number, self.decided, f"{number} 은 결정표(1절)에 없다: {cells}")

    def test_a_field_decided_hidden_or_removed_never_appears_as_a_part_on_screen(self):
        for cells in self.screens:
            for number in cited(cells[4]):
                if self.decided.get(number) in HIDDEN_DECISIONS:
                    self.assertEqual(cells[3], "없음", f"{number}({self.decided[number]}) 인데 화면에 있다: {cells}")

    def test_every_decided_field_is_placed_somewhere_in_the_screen_table(self):
        placed = {number for cells in self.screens for number in cited(cells[4])}
        self.assertEqual(sorted(set(self.decided) - placed), [], "결정표에 있는데 3-2 표 어디에도 없는 칸")

    def test_the_decision_words_are_the_six_the_doc_names_and_each_is_used(self):
        self.assertEqual(set(self.decided.values()), set(WORDS))
        self.assertGreaterEqual(len(self.decided), 56, "범위 칸 전부가 결정표에 있다(T01–T17·T26–T57·갈라진 번호·U-14·P04)")


if __name__ == "__main__":
    unittest.main()
