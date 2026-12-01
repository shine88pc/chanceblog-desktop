"""`docs/UI_POST_FLOW.md` 4절 매트릭스의 **1c 새 행**(M26 부터)이 거짓이 되지 않게 읽어서 확인하는 시험(UI1C-BASE B3, 결정 D-948, 설계서 7-3·DQ-20·F-14) — PySide6 없이 돈다.

옛 매트릭스 시험(`tests/test_ui_posts_matrix.py`)은 `M\\d\\d` 연속 번호만 읽고 1c 줄은 시험 이름이 **실제로 있는지** 보지 않는다(구멍). 이 시험이 메운다 — M26 이후 행마다:
  1) 여섯 칸이고 번호가 M26 부터 빠짐없이 이어진다(`M21a` 같은 이름은 옛 시험이 읽지 않아 보호를 못 받는다 — 쓰지 않는다)  2) 단계 칸이 `1c` 로 시작한다
  3) 시험 칸의 이름(백틱)은 실제로 있는 시험 클래스이고 그 안에 시험이 하나 이상 있다  4) `Posts…Test` 이름이 없다(옛 시험이 1c 줄에 못 쓰게 한다)
M21 행은 M26 이후 행이 있으면 '이 행은 M26 이후 행으로 풀었다' 로 한 줄만 고친 모양이다(단계 칸은 `1c` 그대로). 새 행은 병합 순서대로 **덧붙이기만** 한다(UI1C-PAGES M28–M32, UI1C-BLOGGER M33–M36).
"""
import ast
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DOC = ROOT / "docs" / "UI_POST_FLOW.md"
FIRST_1C_ROW = 26
M21_NOTE = "이 행은 M26 이후 행으로 풀었다"


def matrix_rows(text):
    section = text.split("## 4. D-18", 1)[1].split("## 5.", 1)[0]
    return [[cell.strip() for cell in line.strip().strip("|").split(" | ")] for line in section.splitlines() if re.match(r"^\| M\d\d \|", line)]


def test_classes(names, folder=HERE):
    """시험 클래스 이름 → 그 안의 시험 함수 수(`tests/*.py` 어디든) — 이름으로 처음 한 줄만 찾고 그 파일만 읽는다."""
    found = {}
    files = sorted(folder.glob("*.py"))
    texts = {path: path.read_text(encoding="utf-8") for path in files}
    for name in names:
        for path, text in texts.items():
            if re.search(rf"^class {re.escape(name)}\(", text, re.MULTILINE):
                tree = ast.parse(text)
                for node in tree.body:
                    if isinstance(node, ast.ClassDef) and node.name == name:
                        found[name] = sum(1 for item in node.body if isinstance(item, ast.FunctionDef) and item.name.startswith("test_"))
                break
    return found


def row_problems(rows, classes_of):
    """M26 이후 행의 문제 → 설명 목록. `classes_of(이름들)` 는 {클래스: 시험 수}."""
    problems = []
    new = [row for row in rows if int(row[0][1:]) >= FIRST_1C_ROW]
    if [row[0] for row in new] != [f"M{number:02d}" for number in range(FIRST_1C_ROW, FIRST_1C_ROW + len(new))]:
        problems.append(f"새 행 번호가 M{FIRST_1C_ROW} 부터 빠짐없이 이어지지 않는다: {[row[0] for row in new]}")
    wanted = sorted({name for row in new if len(row) == 6 for name in re.findall(r"`([^`]+)`", row[5])})
    have = classes_of(wanted)
    for row in new:
        if len(row) != 6:
            problems.append(f"{row[0]}: 여섯 칸이 아니다({len(row)})")
            continue
        if not row[4].startswith("1c"):
            problems.append(f"{row[0]}: 단계 칸이 1c 가 아니다({row[4]})")
        names = re.findall(r"`([^`]+)`", row[5])
        if not names:
            problems.append(f"{row[0]}: 시험 이름이 없다")
        for name in names:
            if re.fullmatch(r"Posts\w+Test", name):
                problems.append(f"{row[0]}: Posts…Test 이름은 1c 줄에 쓰지 않는다({name})")
            elif name not in have:
                problems.append(f"{row[0]}: 시험 클래스가 없다({name})")
            elif have[name] < 1:
                problems.append(f"{row[0]}: 시험이 하나도 없는 클래스다({name})")
    return problems


class UiMatrixTest(unittest.TestCase):
    def setUp(self):
        self.rows = matrix_rows(DOC.read_text(encoding="utf-8"))

    def test_the_new_1c_rows_follow_the_rules_with_real_test_classes(self):
        self.assertEqual(row_problems(self.rows, test_classes), [])

    def test_the_old_rows_are_numbered_without_gaps_and_the_new_rows_continue_after_m25(self):
        numbers = [int(row[0][1:]) for row in self.rows]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        self.assertGreaterEqual(len(numbers), 25)

    def test_the_m21_row_points_to_the_new_rows_when_there_are_new_rows_and_keeps_its_phase(self):
        m21 = next(row for row in self.rows if row[0] == "M21")
        self.assertTrue(m21[4].startswith("1c"), m21[4])
        has_new = any(int(row[0][1:]) >= FIRST_1C_ROW for row in self.rows)
        self.assertEqual(M21_NOTE in m21[5], has_new, "M26 이후 행이 있으면 M21 의 시험 칸이 그것을 가리킨다(없으면 옛 말 그대로)")
        self.assertNotRegex(m21[5], r"`\w+Test`", "M21 은 시험 이름을 직접 가지지 않는다 — 풀어 쓴 행이 가진다")

    def test_no_row_is_named_with_a_letter_suffix(self):
        text = DOC.read_text(encoding="utf-8")
        section = text.split("## 4. D-18", 1)[1].split("## 5.", 1)[0]
        self.assertEqual(re.findall(r"^\| (M\d\d[a-z]) \|", section, re.MULTILINE), [], "`M21a` 같은 이름은 옛 매트릭스 시험이 읽지 않아 보호를 못 받는다 — M26 부터 이어 번호를 쓴다")

    def test_the_document_rules_hold_for_the_new_rows(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertNotIn(chr(0x7E), text)
        self.assertIsNone(re.search(r"(?i)(https?|ftp)://|www[.]", text))
        self.assertNotIn("{" * 2, text)


class RowCheckerTest(unittest.TestCase):
    """검사기가 헛돌지 않는다 — 합성 행."""

    CLASSES = {"AlphaTest": 3, "BetaTest": 1, "EmptyTest": 0}

    def check(self, *rows):
        return row_problems([row.split(" | ") if isinstance(row, str) else row for row in rows], lambda names: {name: self.CLASSES[name] for name in names if name in self.CLASSES})

    def test_good_rows_have_no_problem(self):
        self.assertEqual(self.check(["M25", "x", "y", "z", "다른 갈래(UPDATE)", "`test_ui_core`"], ["M26", "a", "b", "c", "1c", "`AlphaTest` `BetaTest`"], ["M27", "a", "b", "c", "1c", "`AlphaTest`"]), [])

    def test_every_kind_of_wrong_row_is_caught(self):
        wrong = {
            "번호가 건너뜀": [["M26", "a", "b", "c", "1c", "`AlphaTest`"], ["M28", "a", "b", "c", "1c", "`AlphaTest`"]],
            "번호가 M27 부터": [["M27", "a", "b", "c", "1c", "`AlphaTest`"]],
            "단계가 다름": [["M26", "a", "b", "c", "1b", "`AlphaTest`"]],
            "시험 이름이 없음": [["M26", "a", "b", "c", "1c", "(나중에)"]],
            "없는 클래스": [["M26", "a", "b", "c", "1c", "`NoSuchTest`"]],
            "시험이 없는 클래스": [["M26", "a", "b", "c", "1c", "`EmptyTest`"]],
            "Posts 이름": [["M26", "a", "b", "c", "1c", "`PostsRulesTest`"]],
            "칸이 모자람": [["M26", "a", "b", "1c", "`AlphaTest`"]],
        }
        for label, rows in wrong.items():
            with self.subTest(wrong=label):
                self.assertTrue(self.check(*rows), f"걸리지 않았다: {label}")

    def test_rows_before_m26_are_not_judged_here(self):
        self.assertEqual(self.check(["M21", "a", "b", "c", "1c(꺼짐 안내)", "(1c — 외부 쓰기 0 시험이 지킨다)"], ["M25", "a", "b", "c", "다른 갈래", "`test_ui_core`"]), [])

    def test_the_class_finder_reads_real_classes_and_counts_their_tests(self):
        found = test_classes(["GuardedOpenRejectsCompareLinkTest", "OpenStateTruthTableTest", "NoSuchClassAnywhereTest"])
        self.assertGreaterEqual(found["GuardedOpenRejectsCompareLinkTest"], 1)
        self.assertGreaterEqual(found["OpenStateTruthTableTest"], 1)
        self.assertNotIn("NoSuchClassAnywhereTest", found)


if __name__ == "__main__":
    unittest.main()
