"""입력 칸 정리(INPUTS-1)의 '글 받는 부품 고정' 시험 — PySide6 없이 돈다(CI 와 같은 조건). 화면 쪽 소스를 읽기만 한다(파일을 쓰거나 바꾸지 않는다).

운영자 원칙: "이 칸에는 무엇을 키인하라고 놔둔 거지? 어떤 형식으로 적어야 하는 게 맞을까? 라는 고민이 있어서는 안 된다." — 그래서 글을 받는 칸은 결정표(`docs/UI_INPUTS.md` 1절)에 있는 것만 있어야 한다. 누가 칸을 몰래 더하거나 없애면 이 시험이 빨개져 표를 먼저 고치게 한다.

지키는 것:
  1) 화면 쪽 소스(`ui/qt`)에서 글을 받는 부품(한 줄 입력·비밀 입력·글자로 보이는 입력·여러 줄 입력·제목 입력·붙여 넣기 상자·한 줄 고치기 …)을 만드는 곳과 부품 종류를 정의한 곳의 목록(파일·위치·부품·개수)이 문서 3-1 표와 같다.
     Qt 의 글 받는 부품(`QLineEdit`·`QPlainTextEdit`·`QTextEdit`·숫자·날짜·고르기 상자)을 직접 만들거나 그것에서 새 부품 종류를 이어받는 것도 같은 표에 올라야 한다.
  2) 문서 3-2 표(화면 상태마다 글 받는 부품의 이름·처음 보임 여부 — Qt 시험 `test_ui_qt_inputs_pin` 이 실제 화면과 맞춘다)의 칸 번호는 모두 결정표에 있는 번호다(글 검토의 T18–T25 는 INPUTS-2 가 채운다).
  3) 결정표에서 '숨김'·'제거' 로 정한 칸은 3-2 표에서 '처음 보임' 이 없음인 행에만 나온다 — 화면에 칸이 없다.
  4) 결정표의 모든 칸(숨김·제거 포함)은 3-2 표 어딘가에 번호가 있다 — 칸이 어디에 있는지(또는 왜 없는지) 모르는 결정은 없다.
  5) 결정표 1절의 '사용자가 보는 문장' 칸은 앱이 실제로 보이는 글의 한 토막이다(고침 라운드 1 — 칸을 ' / ' 로 나눈 토막마다 글자표 `T`·사진 예시·키 칸 모양 안내의 부분 문자열).
실제 블로그·키 값은 이 시험에 없다.
"""
import ast
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QT_DIR = ROOT / "src" / "chanceblog_desktop" / "ui" / "qt"
DOC = ROOT / "docs" / "UI_INPUTS.md"
QT_BASES = {"QLineEdit", "QPlainTextEdit", "QTextEdit", "QSpinBox", "QDoubleSpinBox", "QComboBox", "QDateEdit", "QTimeEdit", "QDateTimeEdit", "QKeySequenceEdit"}
MODAL_TEXT = {"QInputDialog"}                         # 글을 받는 모달 창 — 앱에는 쓰는 곳이 없다(생기면 결정표(1절)와 3-1 표를 먼저 고쳐요). 파일 고르기(`QFileDialog`)는 글 받는 부품이 아니라 따로 둔다
DEFINE = "정의"                                       # 글 받는 부품의 새 종류를 정의한 곳(Qt 기본 부품을 이어받은 클래스)의 부품 칸 글
WORDS = ("유지", "자동 채움", "고르기로", "접기", "숨김", "제거")       # 결정표의 결정 낱말(문서 머리에 있는 여섯)
HIDDEN_DECISIONS = ("숨김", "제거")                    # 결정표에서 화면에 칸이 없게 한 결정
PART_WORDS = ("한 줄", "비밀 한 줄", "TitleInput", "LineEditor", "TextArea", "PasteBox", "BodyBox")      # 3-2 표의 '부품' 칸에 쓰는 낱말(실제 화면에서 알아볼 수 있는 종류) — 읽기 전용이면 뒤에 '·읽기 전용'
OWNED_BY_INPUTS_2 = {f"T{number}" for number in range(18, 26)}      # 글 검토 화면의 칸 — INPUTS-2 가 맡는다


# ---- 소스 훑기 -----------------------------------------------------------------------------------------------------------------------------
def qt_renames(tree):
    """`from PySide6.… import 이름 as 별명` 의 별명 → 본이름(고침 라운드 1 — Q R6: `QLineEdit as _LE; _LE()` 처럼 별명으로 부르는 길로 센 곳을 피하지 못하게)."""
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("PySide6"):
            found.update({item.asname: item.name for item in node.names if item.asname})
    return found


def _base_names(node, renames=None):
    renames = renames or {}
    names = set()
    for base in node.bases:
        if isinstance(base, ast.Name):
            names.add(renames.get(base.id, base.id))
        elif isinstance(base, ast.Attribute):
            names.add(base.attr)
    return names


def _call_name(node, renames=None):
    func = node.func
    if isinstance(func, ast.Name):
        return (renames or {}).get(func.id, func.id)
    return func.attr if isinstance(func, ast.Attribute) else ""


def scan_sites(directory=QT_DIR):
    """`ui/qt` 의 소스에서 글 받는 부품을 만드는 곳 → {(파일, 위치, 부품): 개수}. 부품 종류를 정의한 곳은 부품 칸이 '정의' 다.
    부품 종류 = Qt 글 받는 기본 부품과, 그것을 (몇 단계를 거쳐서든) 이어받은 클래스, 그리고 본체에서 기본 부품을 만들어 돌려주는 모듈 최상위 함수(`TextInput`·`SecretInput`·`OpenInput`)."""
    trees = {path: ast.parse(path.read_text(encoding="utf-8")) for path in sorted(directory.rglob("*.py"))}
    renames = {path: qt_renames(tree) for path, tree in trees.items()}
    kinds = set(QT_BASES)
    changed = True
    while changed:
        changed = False
        for path, tree in trees.items():
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and _base_names(node, renames[path]) & kinds and node.name not in kinds:
                    kinds.add(node.name)
                    changed = True
    factories = set()
    for path, tree in trees.items():
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and any(isinstance(inner, ast.Call) and _call_name(inner, renames[path]) in QT_BASES for inner in ast.walk(node)):
                factories.add(node.name)
    sites = Counter()
    for path, tree in trees.items():
        relative = path.relative_to(directory).as_posix()
        local = renames[path]

        def visit(node, scope):
            for child in ast.iter_child_nodes(node):
                inner = scope
                if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    inner = scope + [child.name]
                if isinstance(child, ast.ClassDef) and child.name in kinds - QT_BASES:
                    sites[(relative, child.name, DEFINE)] += 1
                if isinstance(child, ast.Call) and _call_name(child, local) in kinds | factories:
                    sites[(relative, ".".join(scope) or "(모듈)", _call_name(child, local))] += 1
                modal = local.get(child.id, child.id) if isinstance(child, ast.Name) else (child.attr if isinstance(child, ast.Attribute) else "")
                if modal in MODAL_TEXT:                                                                # 글을 받는 모달 창은 부르지 않고 이름만 가리켜도(`_QID.getText`)·모듈을 거쳐도(`QtWidgets.QInputDialog`) 센다
                    sites[(relative, ".".join(scope) or "(모듈)", modal)] += 1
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

    def test_a_text_part_made_through_an_import_alias_or_a_modal_text_dialog_is_found_too(self):
        """고침 라운드 1(Q R6) — 가져오기 별명(`QLineEdit as _LE`)으로 만들거나 `QInputDialog` 를 (부르지 않고 가리키기만 해도) 쓰면 목록에 오른다. 앱 CI 는 PySide6 가 없어 이 소스 겹만 부품 수를 지킨다."""
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "alias.py").write_text("from PySide6.QtWidgets import QLineEdit as _LE, QPlainTextEdit as _PT\n"
                                           "class Mine(_PT):\n    pass\n"
                                           "_STRAY = _LE()\n"
                                           "def build():\n    return Mine()\n", encoding="utf-8")
            (root / "modal.py").write_text("from PySide6.QtWidgets import QInputDialog as _QID\n"
                                           "from PySide6 import QtWidgets\n"
                                           "_POINT = _QID.getText\n"
                                           "def ask(parent):\n    return QtWidgets.QInputDialog.getText(parent, 't', 'l')\n"
                                           "def direct():\n    from PySide6.QtWidgets import QInputDialog\n    return QInputDialog.getText(None, 't', 'l')\n", encoding="utf-8")
            found = scan_sites(root)
        self.assertEqual(found[("alias.py", "(모듈)", "QLineEdit")], 1, "별명 `_LE()` 도 QLineEdit 을 만든 곳이다")
        self.assertEqual(found[("alias.py", "Mine", DEFINE)], 1, "별명 `_PT` 를 이어받은 클래스도 새 부품 종류다")
        self.assertEqual(found[("alias.py", "build", "Mine")], 1)
        self.assertEqual(found[("modal.py", "(모듈)", "QInputDialog")], 1, "부르지 않고 `_QID.getText` 로 가리키기만 해도 센다")
        self.assertEqual(found[("modal.py", "direct", "QInputDialog")], 1, "직접 부른 곳도 센다")
        self.assertEqual(found[("modal.py", "ask", "QInputDialog")], 1, "모듈을 거쳐 `QtWidgets.QInputDialog.getText` 로 불러도 센다")
        self.assertEqual(sum(count for key, count in found.items() if key[2] == "QInputDialog"), 3)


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


# ---- 결정표 문장 ↔ 앱 글자(고침 라운드 1) --------------------------------------------------------------------------------------------------
SAME_AS_ABOVE = "〃"                                   # 위 행과 같다는 표시 — 문장이 아니다


def app_texts():
    """앱이 화면에 보이는 글의 모음 — 글자표 `T` 의 값 전부 + 사진 종류별 예시('이 사진은 무엇인가요?' 칸 안 흐린 글) + 서비스 키 칸의 모양 안내(`모양: …`). 순수 모듈만 읽는다(PySide6 없이 돈다)."""
    source = str(ROOT / "src")
    if source not in sys.path:
        sys.path.insert(0, source)
    from chanceblog_desktop.service import connections
    from chanceblog_desktop.ui.core import photo_rules
    from chanceblog_desktop.ui.core.text import T
    found = [str(value) for value in T.values()]
    found += [T["pho_subject_example"].format(example=example) for example in (*photo_rules.EXAMPLES.values(), photo_rules.EXAMPLE_DEFAULT)]
    found += [T["keys_reg_shape"].format(example=field.example) for purpose in connections.PURPOSES.values() for field in purpose.fields]
    return found


def norm_text(text):
    """대조용 최소 정규화 — 따옴표 모양(‘’ → ')·`{기준 지역}`·글자표의 `{limit}` 같은 칸 자리·숫자·여러 칸 공백만 맞춘다. 낱말이 다르면 같다고 보지 않는다(숫자는 '#' 로 맞추니 숫자 자체는 못 지킨다)."""
    text = text.replace("‘", "'").replace("’", "'").replace("{기준 지역}", "{region}")
    text = re.sub(r"\{(?:limit|count|n|max|min)\}", "#", text)
    text = re.sub(r"\d[\d,]*", "#", text)
    return re.sub(r"\s+", " ", text).strip()


def sentence_pieces(tables):
    """결정표(1절)의 '사용자가 보는 문장' 칸 → [(번호, 조각)]. 조각 = 칸을 ' / ' 로 나눈 토막이고 앞의 '이름표 — ' 는 뗀다. '〃' 와 통째로 괄호인 설명(칸이 없다·보이지 않음·미리 들어 있어요)은 앱 글이 아니라서 뺀다."""
    found = []
    for heading, rows in tables.items():
        if not re.match(r"1-\d\.", heading):
            continue
        for cells in rows:
            sentence = cells[5]
            if sentence == SAME_AS_ABOVE or (sentence.startswith("(") and sentence.endswith(")")):
                continue
            found += [(cells[0], re.sub(r"^[^—]{1,30} — ", "", piece.strip())) for piece in sentence.split(" / ")]
    return found


def missing_pieces(pieces, shown):
    """앱 글자 어디에도 부분 문자열로 없는 조각들(번호, 조각). `shown` 은 `norm_text` 를 거친 앱 글자의 목록이다."""
    missing = []
    for number, piece in pieces:
        probe = norm_text(piece)
        if not any(probe in text for text in shown):
            missing.append((number, piece))
    return missing


class DecisionSentenceTest(unittest.TestCase):
    """결정표의 '사용자가 보는 문장' 칸이 앱의 실제 글자와 같은지(S 검증 F1·Q R5 — 표에 적은 문장이 앱에 없던 행이 있었다: P04·T34-Blogger·T27·U-14 …)."""

    def setUp(self):
        self.pieces = sentence_pieces(doc_tables())
        self.texts = [norm_text(text) for text in app_texts()]

    def test_every_piece_of_the_sentence_column_is_a_substring_of_a_real_app_text(self):
        self.assertGreaterEqual(len(self.pieces), 45, "비어 있는 시험이 아니다")
        self.assertEqual(missing_pieces(self.pieces, self.texts), [], "표의 문장이 앱 글자에 없다 — 앱의 글자(`ui/core/*_text.py`)를 그대로 옮겨 적고, 앱 글자를 고쳤다면 표도 같이 고쳐요")

    def test_the_rows_the_s_review_found_wrong_are_in_the_checked_set(self):
        """한때 앱 글자와 달랐던 행이 검사 대상에서 빠지지 않게 못박는다('〃'·괄호 설명으로 바꿔 검사를 피하는 길 막기)."""
        checked = {number for number, _piece in self.pieces}
        for number in ("T12", "T27", "U-14", "P04", "T34-네이버", "T34-Blogger", "T34-GitHub", "T36", "T37", "T38", "T39", "T40", "T42", "T44", "T52", "T53", "T54"):
            self.assertIn(number, checked, f"{number} 의 문장 칸이 검사에서 빠졌다")

    def test_changing_one_sentence_turns_the_check_red(self):
        """시험 자체의 시험 — 어느 조각이든 한 글자만 바꾸면, 앱에 없는 새 문장을 적으면 그 행이 빨강이 된다(항상 초록인 시험이 아니다)."""
        for index, (number, piece) in enumerate(self.pieces):
            changed = list(self.pieces)
            changed[index] = (number, piece[:-1] + ("가" if not piece.endswith("가") else "나"))
            self.assertEqual([found[0] for found in missing_pieces(changed, self.texts)], [number], f"{number} 의 문장을 바꿨는데 빨강이 되지 않았다")
        self.assertEqual(missing_pieces([("T99", "이 문장은 앱 어디에도 없는 문장이에요")], self.texts), [("T99", "이 문장은 앱 어디에도 없는 문장이에요")])

    def test_only_the_quote_shape_digits_and_blanks_are_forgiven_not_words(self):
        """정규화가 너그러워지는 것을 막는다 — 따옴표 모양·숫자·공백은 봐주고 낱말을 빼거나 바꾸면 빨강."""
        shown = [norm_text("이 Seed 에서 만든 후보를 골라요(20개까지). 없으면 ‘직접 추가’ 를 눌러요.")]
        self.assertEqual(missing_pieces([("A", "이 Seed 에서 만든 후보를 골라요(30개까지).  없으면 '직접 추가' 를 눌러요.")], shown), [])
        self.assertNotEqual(missing_pieces([("A", "이 Seed 에서 만든 후보를 골라요(20개까지). 없으면 직접 추가를 눌러요.")], shown), [])
        self.assertNotEqual(missing_pieces([("A", "이 Seed 에서 만든 후보를 골라요(20개까지). 없으면 ‘직접 추가’ 를 눌러요. 끝")], shown), [])


if __name__ == "__main__":
    unittest.main()
