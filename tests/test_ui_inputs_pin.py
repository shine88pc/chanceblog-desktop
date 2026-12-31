"""입력 칸 정리(INPUTS-1)의 '글 받는 부품 고정' 시험 — PySide6 없이 돈다(CI 와 같은 조건). 화면 쪽 소스를 읽기만 한다(파일을 쓰거나 바꾸지 않는다).

운영자 원칙: "이 칸에는 무엇을 키인하라고 놔둔 거지? 어떤 형식으로 적어야 하는 게 맞을까? 라는 고민이 있어서는 안 된다." — 그래서 글을 받는 칸은 결정표(`docs/UI_INPUTS.md` 1절)에 있는 것만 있어야 한다. 누가 칸을 몰래 더하거나 없애면 이 시험이 빨개져 표를 먼저 고치게 한다.

지키는 것:
  1) 화면 쪽 소스(`ui/qt`)에서 글을 받는 부품(한 줄 입력·비밀 입력·글자로 보이는 입력·여러 줄 입력·제목 입력·붙여 넣기 상자·한 줄 고치기 …)을 만드는 곳과 부품 종류를 정의한 곳의 목록(파일·위치·부품·개수)이 문서 3-1 표와 같다.
     Qt 의 글 받는 부품(`QLineEdit`·`QPlainTextEdit`·`QTextEdit`·숫자·날짜·고르기 상자)을 직접 만들거나 그것에서 새 부품 종류를 이어받는 것도 같은 표에 올라야 한다.
  2) 문서 3-2 표(화면 상태마다 글 받는 부품의 이름·처음 보임 여부 — Qt 시험 `test_ui_qt_inputs_pin` 이 실제 화면과 맞춘다)의 칸 번호는 모두 결정표에 있는 번호다.
  3) 결정표에서 '숨김'·'제거' 로 정한 칸은 3-2 표에서 '처음 보임' 이 없음인 행에만 나온다 — 화면에 칸이 없다.
  4) 결정표의 모든 칸(숨김·제거 포함)은 3-2 표 어딘가에 번호가 있다 — 칸이 어디에 있는지(또는 왜 없는지) 모르는 결정은 없다.
  5) 결정표 1절의 '사용자가 보는 문장' 칸은 앱이 실제로 보이는 글의 한 토막이다(고침 라운드 1 — 칸을 ' / ' 로 나눈 토막마다 글자표 `T`·사진 예시·키 칸 모양 안내의 부분 문자열).
  6) 그 토막은 부분 문자열로 봐주지 않는다 — 앱이 **그 행의 칸에** 보이는 글과 숫자까지 똑같다(고침 라운드 2 — 문서가 짧아져도·다른 행의 글을 적어도·글자 수가 달라져도 빨강). 채울 자리({limit}·{count})가 든 안내 글은 앱이 칸 정보로 채워 그리는 그대로와 견준다.
  7) 3-2 표 아래 문장과 결정 기록(D-1090·D-1097·D-1099)이 말로 적은 숫자(상태 31곳·부품 있는 27곳·보임 64·접힘 63·결정표 74행·3-1 37행)는 표를 센 값과 같고, D-1099 ③ 의 시험 개수(전체·코어·Qt·모듈별·id)는 서로 맞는다.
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

    def test_every_cited_number_is_in_the_decision_table(self):
        for cells in self.screens:
            for number in cited(cells[4]):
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
        self.assertGreaterEqual(len(self.decided), 66, "범위 칸 전부가 결정표에 있다(T01–T65·갈라진 번호·U-14·P04·글 검토 T18–T25·글 고치기 카드 T58·T59·블로그 추가 단계 T60–T62·AI 자동 보완 카드 T63–T65)")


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


# ---- 결정표 문장 ↔ 앱 글자: 숫자까지 똑같고 그 행의 글인가(고침 라운드 2 — Q 검증 G1·S 참고 5) ----------------------------------------------------------------
# 위의 `DecisionSentenceTest` 는 '조각이 앱 글자의 부분 문자열이고 숫자는 # 로 봐준다' 까지만 본다 — 문서 문장이 앱 글자보다 짧아져도·다른 행의 진짜 앱 글자를 적어도·글자 수가 달라져도 초록이다.
# 아래는 그 틈을 막는 더 엄격한 시험이다(위 시험은 그대로 두었다): 조각이 앱이 **그 행의 칸에** 보이는 글과 숫자까지 똑같아야 한다.
DECISIONS_DOC = ROOT / "docs" / "DECISIONS.md"
BLANK = re.compile(r"\{([A-Za-z_]+)\}")
# 결정표 번호 → 그 행의 문장 토막이 나오는 글자표 열쇠들(한 토막에 열쇠 하나씩 짝 — 토막 순서는 상관없다). `|` 로 이은 것은 같은 글을 쓰는 열쇠들 중 아무거나다.
# 새 행을 더하거나 앱 글자의 열쇠를 바꾸면 여기도 고쳐요(시험이 빨개져 알려 준다).
ROW_KEYS = {
    "T01": ("cand_search_placeholder",), "T02": ("drf_title_input_a11y",), "T03": ("drf_body_a11y",),
    "T04": ("drf_hint_message",), "T05": ("drf_hint_experience",), "T06": ("drf_hint_opinion",), "T07": ("drf_hint_conclusion",), "T08": ("drf_hint_audience_given",),
    "T09": ("drf_hint_must_include",), "T10": ("drf_hint_price_date",), "T11": ("drf_hint_urls",),
    "T12": ("pho_subject_example",), "T13": ("pho_note_example",), "T14": ("pho_caption_example",),
    "T26": ("seeds_search_placeholder",), "T27": ("sf_hint_keyword", "sf_placeholder_keyword"), "T28": ("sf_hint_major",), "T29": ("sf_hint_minor",),
    "T30": ("sf_hint_excluded_keywords",), "T31": ("sf_hint_priority_keywords",), "T32": ("sf_hint_reason",), "U-14": ("seeds_info_region",), "P04": ("seeds_import", "seeds_new"),  # D-1182: 부제 대신 단추 이름
    "T33": ("bf_hint_display_name",), "T34-네이버": ("bf_ref_help_naver",), "T34-Blogger": ("bf_ref_help_blogger",), "T34-GitHub": ("bf_ref_help_github",),
    "T36": ("bf_hint_channel_role",), "T37": ("bf_need_one", "bf_warn_topics_naver"), "T38": ("bf_hint_audience",), "T39": ("bf_hint_tone",), "T40": ("bf_hint_categories",),
    "T42": ("blogs_sec_topic_desc",), "P05": ("bf_hint_cover_image|bf_hint_profile_image",),
    "T44": ("bg_alias_hint",), "T45": ("conn_prep_desc",), "T52": ("keys_reg_shape", "keys_note_blogger_client_id", "keys_reg_open_hint"), "T53": ("keys_reg_shape", "keys_reg_field_hint"),
    "T54": ("bg_alias_hint", "bg_alias_taken"), "T55": ("style_paste_label",), "T56": ("ref_title_hint",), "T57": ("ref_body_hint",),
    "T58": ("post_edit_title_hint",), "T59": ("post_edit_body_hint",),
    "T60": ("blogwiz_address_placeholder",), "T61": ("blogwiz_name_label",), "T62": ("blogwiz_number_help",),      # 블로그 추가 단계(UXREG-B, D-1155) — 주소 칸 흐린 글·이름 칸 이름표·번호 칸 안내(출시된 1.1.0 번호를 유지한다)
    "T63": ("assist_ask_hint", "assist_ask_warn"), "T64": ("assist_mode_hint",), "T65": ("assist_paste_label",),      # AI-1c(D-1130) — 프롬프트 칸 아래 안내와 경고(글자 수 줄 `assist_ask_count` 는 칸 값으로 채우는 틀이라 표 문장에 넣지 않는다)·보완 방식 안내·붙여 넣기 칸 이름. 병합에서 블로그 추가 단계가 T60–T62 를 차지해 T63–T65 로 옮겼다(문서 표도 같은 번호여야 한다)
    "T18": ("post_pv_category_hint_chips", "post_pv_category_hint"), "T19": ("post_pv_image_hint_chips", "post_pv_image_hint"), "T20": ("post_pv_tags_hint",),   # 분야 칩(UXREG-D1-5, D-1167)·대표 이미지 칩(UXREG-D1-6, D-1168): 후보가 있으면 고르기 안내, 없으면 기존 안내
    "T21": ("post_pv_advanced_show", "post_pv_desc_hint"), "T22": ("post_im_title_hint",), "T23": ("post_im_body_hint",),
    "T24": ("post_rec_hint",), "T25": ("bg_labels_label", "bg_labels_hint"),
    "T66": ("bf_hint_home_regions",), "T67": ("bf_hint_day_trip_regions",), "T68": ("assist_tone_hint",),      # 말투 프로필 고르기(D-1173)      # 지역 칸(UXREG-D1-7, D-1169)      # 글 검토(UXREG-D1-4, D-1166) — Pages 검토 값·가져오기·발행 주소 기록·Blogger 라벨 칸의 안내(설명 칸은 고급 접힘 단추 글과 칸 안내)
    "T69": ("reflink_alias_hint",), "T70": ("reflink_url_hint",),      # 고정 레퍼런스 관리(D-1191) — 별칭·주소 칸 안내
    "T71": ("cand_manual_hint",),      # 직접 주제 입력(D-1210) — 준비 안내 카드의 안내
}


def literal_text(text):
    """엄격한 대조용 정규화 — 따옴표 모양(‘’ → ')·`{기준 지역}`·여러 칸 공백만 맞춘다. `norm_text` 와 달리 **숫자를 `#` 로 뭉개지 않는다**(`30개` 와 `31개` 는 다른 글이다)."""
    text = text.replace("‘", "'").replace("’", "'").replace("{기준 지역}", "{region}")
    return re.sub(r"\s+", " ", text).strip()


def strip_label(piece):
    """조각 앞의 '이름표 — ' 를 뗀다(`sentence_pieces` 와 같은 규칙)."""
    return re.sub(r"^[^—]{1,30} — ", "", piece)


def labelled_pieces(tables):
    """결정표(1절)의 '사용자가 보는 문장' 칸 → [(번호, 조각)] — `sentence_pieces` 와 같되 앞의 '이름표 — ' 를 떼지 않은 글이다(앱 글자에 이름표가 들어 있는 행도 있다 — `제목 입력 — 직접 고칠 수 있어요`)."""
    found = []
    for heading, rows in tables.items():
        if not re.match(r"1-\d\.", heading):
            continue
        for cells in rows:
            sentence = cells[5]
            if sentence == SAME_AS_ABOVE or (sentence.startswith("(") and sentence.endswith(")")):
                continue
            found += [(cells[0], piece.strip()) for piece in sentence.split(" / ")]
    return found


def rendered_texts():
    """글자표 열쇠 → 앱이 그 열쇠로 화면에 보이는 글들. 채울 자리({limit}·{count} …)가 없는 글은 글 그대로, 있는 글은 앱이 칸 정보(진짜 한도)로 채워 그리는 길 그대로 채운 것이다 —
    블로그·Seed 칸의 안내는 `FieldSpec.hint()`(두 화면 모델이 쓰는 그 함수), 초안 선택 칸의 안내는 `DraftsController._fields()`, 사진 예시·키 칸 모양 안내는 예시 값을 넣은 글. `{region}` 은 화면에 글자 그대로 보이는 자리라 채우지 않는다."""
    source = str(ROOT / "src")
    if source not in sys.path:
        sys.path.insert(0, source)
    from chanceblog_desktop.service import connections
    from chanceblog_desktop.ui.core import blog_form, draft_rules, drafts, drafts_view, jobs, photo_rules, seed_form
    from chanceblog_desktop.ui.core.text import T
    found = {key: [str(value).replace("{region}", "{기준 지역}")] for key, value in T.items() if set(BLANK.findall(str(value))) <= {"region"}}
    for prefix, specs in (("bf_hint_", blog_form.FIELDS), ("sf_hint_", (*seed_form.CREATE_FIELDS, *seed_form.EDIT_FIELDS))):
        for spec in specs:
            if spec.hint():
                found.setdefault(prefix + spec.name, []).append(spec.hint())
    controller = drafts_view.DraftsController(drafts.FakeDraftsProvider(lambda: []), jobs.JobRunner())
    for row in controller._fields():
        found.setdefault("drf_hint_" + row["name"], []).append(row["hint"])
    count, limit = draft_rules.option_limits()["audience"]
    found["drf_hint_audience_given"] = [T["drf_hint_audience_given"].format(limit=f"{limit:,}", count=count)]                 # 미리 넣은 독자가 있을 때의 안내 — `DraftsController._fields` 가 같은 글자표 글을 같은 모양으로 채운다
    found["pho_subject_example"] = [T["pho_subject_example"].format(example=example) for example in (*photo_rules.EXAMPLES.values(), photo_rules.EXAMPLE_DEFAULT)]
    found["keys_reg_shape"] = [T["keys_reg_shape"].format(example=field.example) for purpose in connections.PURPOSES.values() for field in purpose.fields]
    return found


def row_problems(pieces, row_keys, rendered):
    """결정표 조각이 그 행에 묶인 글자표 열쇠의 글과 한 쌍씩 숫자까지 똑같은지 본 결과 → [(번호, 무엇이 문제인지)]. 이름표를 떼지 않은 글과 뗀 글 둘 중 하나가 앱 글과 똑같으면 맞다.
    묶인 열쇠가 없는 행·조각이 없는 행·짝이 없는 조각·짝이 없는 열쇠가 모두 문제다."""
    by_row = {}
    for number, piece in pieces:
        by_row.setdefault(number, []).append(piece)
    found = [(number, "묶인 열쇠가 없는 행") for number in by_row if number not in row_keys]
    found += [(number, "표에 문장이 없는 행") for number in row_keys if number not in by_row]
    for number, row_pieces in by_row.items():
        if number not in row_keys:
            continue
        slots = list(row_keys[number])
        for piece in row_pieces:
            probes = {literal_text(piece), literal_text(strip_label(piece))}
            hit = next((slot for slot in slots if probes & {literal_text(text) for key in slot.split("|") for text in rendered.get(key, ())}), None)
            if hit is None:
                found.append((number, piece))
            else:
                slots.remove(hit)
        found += [(number, "이 열쇠의 글이 표에 없다: " + slot) for slot in slots]
    return found


def replaced(pieces, number, new, nth=0):
    """`pieces` 에서 그 번호의 `nth` 번째 조각만 `new` 로 바꾼 목록."""
    seen, out = -1, []
    for item_number, piece in pieces:
        if item_number == number:
            seen += 1
            piece = new if seen == nth else piece
        out.append((item_number, piece))
    return out


class DecisionSentenceExactTest(unittest.TestCase):
    """결정표의 '사용자가 보는 문장' 은 앱이 그 행의 칸에 보이는 글과 **숫자까지 똑같다**(부분 문자열로 봐주지 않는다 — Q 검증 G1·S 참고 5)."""

    def setUp(self):
        self.tables = doc_tables()
        self.pieces = labelled_pieces(self.tables)
        self.rendered = rendered_texts()

    def first(self, number):
        return next(piece for item_number, piece in self.pieces if item_number == number)

    def test_every_sentence_of_the_table_is_exactly_the_text_the_app_shows_for_its_own_row(self):
        self.assertGreaterEqual(len(self.pieces), 45, "비어 있는 시험이 아니다")
        self.assertEqual(row_problems(self.pieces, ROW_KEYS, self.rendered), [], "표의 문장이 그 행의 앱 글자와 똑같지 않다 — 앱의 글자(`ui/core/*_text.py`)를 그대로(숫자·마침표까지) 옮겨 적고, 앱 글자를 고쳤다면 표도 같이 고쳐요. 새 행이면 `ROW_KEYS` 에 열쇠도 적어요")

    def test_the_two_ways_of_cutting_the_cells_into_pieces_agree_and_every_row_is_bound(self):
        """`labelled_pieces` 가 `sentence_pieces` 와 같은 행·같은 조각을 본다(이름표만 다르다) — 한쪽 규칙만 바뀌어 어긋나지 않게. 결정표의 문장이 있는 행은 모두 `ROW_KEYS` 에 있고 그 반대도 같다."""
        self.assertEqual([(number, strip_label(piece)) for number, piece in self.pieces], sentence_pieces(self.tables))
        self.assertEqual(sorted({number for number, _piece in self.pieces}), sorted(ROW_KEYS))
        self.assertEqual(sum(len(keys) for keys in ROW_KEYS.values()), len(self.pieces), "조각 하나에 열쇠 하나")

    def test_every_bound_key_is_a_text_the_app_really_has_and_no_blank_is_left_in_what_it_shows(self):
        for number, keys in ROW_KEYS.items():
            for slot in keys:
                texts = [text for key in slot.split("|") for text in self.rendered.get(key, ())]
                self.assertTrue(texts, f"{number}: 앱에 없는 글자표 열쇠 {slot}")
                for text in texts:
                    self.assertEqual(set(BLANK.findall(text.replace("{기준 지역}", ""))), set(), f"{number}: 채울 자리가 남은 글 {slot}")

    def test_changing_one_sentence_in_any_of_the_ways_the_old_check_missed_turns_the_row_red(self):
        """시험 자체의 시험 — 짧아진 문장·숫자 하나·이름표나 끝 마침표가 떨어진 글·다른 행의 진짜 앱 글·두 행이 서로 바뀐 글은 모두 그 행이 빨강이다(옛 시험은 모두 초록이었다)."""
        self.assertEqual(row_problems(self.pieces, ROW_KEYS, self.rendered), [], "바꾸기 전에는 문제가 없다")
        cases = {
            "끝 예시를 뺀 문장(T34-네이버)": ("T34-네이버", self.first("T34-네이버").replace(" 예) example-blog", "")),
            "빠진 끝 문장(T32 `안 적어도 돼요.`)": ("T32", self.first("T32").replace(" 안 적어도 돼요.", "")),
            "글자 수 하나(T36 60자 → 99자)": ("T36", self.first("T36").replace("(60자까지)", "(99자까지)")),
            "개수 하나(T40 30개 → 31개)": ("T40", self.first("T40").replace("(30개까지)", "(31개까지)")),
            "천 단위 쉼표(T05 1,000자 → 1000자)": ("T05", self.first("T05").replace("1,000자", "1000자")),
            "앞 이름표를 뗀 글(T02)": ("T02", strip_label(self.first("T02"))),
            "끝 마침표를 뗀 글(T56)": ("T56", self.first("T56").rstrip(".")),
            "낱말 하나를 바꾼 글(T01)": ("T01", self.first("T01").replace("키워드", "낱말")),
            "다른 행의 진짜 앱 글(T39 에 T38 의 문장)": ("T39", self.first("T38")),
            "숫자만 다른 짝 행의 글(T29 에 T28 의 문장)": ("T29", self.first("T28")),
        }
        for what, (number, new) in cases.items():
            self.assertNotEqual(new, self.first(number), what + " — 바꾸기가 아무것도 바꾸지 않았다")
            self.assertEqual({found[0] for found in row_problems(replaced(self.pieces, number, new), ROW_KEYS, self.rendered)}, {number}, what)
        swapped = replaced(replaced(self.pieces, "T38", self.first("T39")), "T39", self.first("T38"))
        self.assertEqual({found[0] for found in row_problems(swapped, ROW_KEYS, self.rendered)}, {"T38", "T39"}, "두 행의 문장이 서로 바뀌었다")
        self.assertEqual([found[0] for found in row_problems([piece for piece in self.pieces if piece[0] != "T55"], ROW_KEYS, self.rendered)], ["T55"], "행의 문장이 통째로 빠졌다")
        self.assertEqual([found[0] for found in row_problems([*self.pieces, ("T99", "묶인 열쇠가 없는 새 행")], ROW_KEYS, self.rendered)], ["T99"], "새 행은 열쇠를 적어야 한다")

    def test_a_number_the_old_check_forgave_is_now_a_difference_but_the_quote_shape_and_blanks_are_still_forgiven(self):
        self.assertEqual(literal_text("골라요(30개까지).  없으면 ‘직접 추가’ 를 눌러요."), "골라요(30개까지). 없으면 '직접 추가' 를 눌러요.")
        self.assertNotEqual(literal_text("골라요(30개까지)."), literal_text("골라요(31개까지)."))
        self.assertEqual(literal_text("낱말에 {기준 지역} 을"), "낱말에 {region} 을")


class DocNumbersTest(unittest.TestCase):
    """표 아래 문장과 결정 기록이 말로 적은 숫자는 표를 센 값과 같다(고침 라운드 2 — Q 검증 G1, 변이 RD05: 문장의 `23곳` 을 `24곳` 으로 바꿔도 초록이던 틈)."""

    def setUp(self):
        self.tables = doc_tables()
        self.screens = section(self.tables, "3-2.")
        self.doc = DOC.read_text(encoding="utf-8")
        self.decisions = DECISIONS_DOC.read_text(encoding="utf-8")

    def counted(self):
        states = list(dict.fromkeys(cells[0] for cells in self.screens))
        with_parts = [state for state in states if any(cells[0] == state and cells[3] in ("보임", "접힘") for cells in self.screens)]
        return {"states": len(states), "with_parts": len(with_parts), "without_parts": len(states) - len(with_parts),
                "shown": sum(1 for cells in self.screens if cells[3] == "보임"), "folded": sum(1 for cells in self.screens if cells[3] == "접힘"),
                "decision_rows": len(decisions(self.tables)), "source_rows": len(section(self.tables, "3-1."))}

    def decision_row(self, number):
        found = re.findall(rf"^\| {number} \|.*$", self.decisions, re.M)
        self.assertEqual(len(found), 1, f"{number} 행이 결정 기록에 하나 있어야 한다")
        return found[0]

    def claim(self, text, pattern, what):
        found = re.findall(pattern, text)
        self.assertEqual(len(found), 1, f"'{what}' 문장을 하나 찾지 못했다({len(found)}개) — 문장 모양을 바꿨다면 이 시험의 식도 같이 고쳐요")
        return tuple(int(number) for number in (found[0] if isinstance(found[0], tuple) else (found[0],)))

    def test_the_sentence_under_the_screen_table_counts_the_states_the_parts_and_the_sums_of_the_table(self):
        counted = self.counted()
        self.assertEqual(self.claim(self.doc, r"3-2 표의 상태는 (\d+)곳이고 그중 글 받는 부품이 있는 상태가 (\d+)곳이다\(나머지 (\d+)곳은", "3-2 표의 상태 수"),
                         (counted["states"], counted["with_parts"], counted["without_parts"]), "3-2 표 아래 문장의 상태 수가 표를 센 값과 다르다")
        self.assertEqual(self.claim(self.doc, r"부품 합계\(보임 (\d+)·접힘 (\d+)\)", "부품 합계"), (counted["shown"], counted["folded"]), "3-2 표 아래 문장의 부품 합계가 표를 센 값과 다르다")

    def test_the_decision_records_say_the_same_counts_as_the_tables(self):
        counted = self.counted()
        self.assertEqual(self.claim(self.decision_row("D-1099"), r"71/21 → (\d+)/(\d+)", "D-1099 ① 의 부품 합계"), (counted["shown"], counted["folded"]), "D-1099 ① 의 보임/접힘 합계가 3-2 표를 센 값과 다르다")
        self.assertEqual(self.claim(self.decision_row("D-1097"), r"결정표 (\d+)행", "D-1097 ① 의 결정표 행 수"), (counted["decision_rows"],), "D-1097 ① 의 결정표 행 수가 1절을 센 값과 다르다")
        self.assertEqual(self.claim(self.decision_row("D-1097"), r"개수 (\d+)행", "D-1097 ① 의 3-1 행 수"), (counted["source_rows"],), "D-1097 ① 의 3-1 표 행 수가 표를 센 값과 다르다")
        self.assertEqual(self.claim(self.decision_row("D-1090"), r"범위 칸 (\d+)곳", "D-1090 의 범위 칸 수"), (counted["decision_rows"],), "D-1090 ① 의 범위 칸 수가 1절을 센 값과 다르다")

    def test_the_numbers_of_the_new_tests_in_the_decision_record_add_up(self):
        """D-1099 ③ 의 시험 개수는 서로 맞는다 — 전체 = 코어 + Qt 화면, 코어·Qt 화면은 모듈별 개수의 합, 새 id 수 = 새 기준 − 옛 기준 = 전체(고침 라운드 2 — Q 검증 RD04: 숫자 하나만 바꿔도 초록이던 틈).
        잰 값 자체(시험 id 를 바탕과 견준 수)는 id 목록을 만들어야만 알 수 있어 이 시험이 다시 재지는 않는다 — '서로 맞는가' 만 본다."""
        row = self.decision_row("D-1099")
        total = self.claim(row, r"③ 새 시험 (\d+)개", "D-1099 ③ 의 새 시험 수")[0]
        parts = re.findall(r"(코어|Qt 화면) (\d+)\(([^)]*)\)", row)
        self.assertEqual([name for name, _count, _inner in parts], ["코어", "Qt 화면"], "D-1099 ③ 에 '코어 N(…)' 과 'Qt 화면 N(…)' 이 하나씩 있어야 한다")
        for name, count, inner in parts:
            modules = [int(number) for number in re.findall(r"`test_[A-Za-z0-9_.]+` (\d+)", inner)]
            self.assertTrue(modules, f"D-1099 ③ 의 {name} 에 모듈별 개수가 없다")
            self.assertEqual(sum(modules), int(count), f"D-1099 ③ 의 {name} {count} 가 모듈별 개수의 합 {sum(modules)} 과 다르다")
        self.assertEqual(sum(int(count) for _name, count, _inner in parts), total, "D-1099 ③ 의 새 시험 수가 코어 + Qt 화면의 합과 다르다")
        ids = re.findall(r"기준 ([\d,]+)개 → ([\d,]+)개이고 사라진 id 는 (\d+), 새 id 는 (\d+)", row)
        self.assertEqual(len(ids), 1, "D-1099 ③ 의 '기준 A개 → B개이고 사라진 id 는 G, 새 id 는 N' 문장을 하나 찾지 못했다")
        base, mine, _gone, new = (int(number.replace(",", "")) for number in ids[0])
        self.assertEqual((mine - base, new), (total, total), "D-1099 ③ 의 시험 id 수(새 기준 − 옛 기준·새 id)가 새 시험 수와 다르다")

    def test_the_counted_values_are_the_ones_the_old_sentences_said_so_the_check_is_not_an_empty_one(self):
        self.assertEqual(self.counted(), {"states": 33, "with_parts": 29, "without_parts": 4, "shown": 70, "folded": 60, "decision_rows": 78, "source_rows": 45})      # 의도적 갱신(2026-12-31, D-1210): 준비 안내 카드의 직접 주제 입력 한 칸(T71 — 결정표 1행·3-1 1행·3-2 상태 하나·보임 1 늘어 33 상태·78행·45행·70 보임;      # 의도적 갱신: 사진 → 글감 확인 창의 제목·선택 메모 두 칸(photo_draft_form.py, D-1200 — 3-1 행 둘 늘어 42→44, D-1097·D-1198 의 3-1 행 수도 함께 고침; 앞선 갱신: 고정 레퍼런스 관리 대화상자의 두 칸(T69·T70, D-1191 — 상태 하나, 보임 2)을 더한 값이다(앞선 갱신: 블로그 추가 단계·AI 자동 보완 카드(결정 D-1130)에 글 검토 네 상태(T18–T25, UXREG-D1-4·D-1166 — 자리 표시 한 상태가 실제 네 상태로 바뀌고 설명 칸이 접힘)를 더했다)


if __name__ == "__main__":
    unittest.main()
