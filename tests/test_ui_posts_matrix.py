"""글 흐름 화면 문서(`docs/UI_POST_FLOW.md`)의 'D-18 기능 → 화면 → 시험 매트릭스' 가 **거짓이 되지 않게** 표를 읽어 확인하는 시험(PySide6 없이 돈다).

지키는 것:
  1) 표의 모든 줄이 여섯 칸이고 번호가 M01 부터 빠짐없이 이어지며 단계 칸이 정해진 값 중 하나다(1a·1b·1c·이미 화면·다른 갈래·범위 밖).
  2) 단계가 1a 이거나 '이미 화면' 인 줄이 적은 시험 이름(백틱)은 실제로 있다 — 시험 파일이거나, 새 글 검토 시험 파일 안의 시험 클래스다. 없는 시험을 있다고 쓸 수 없다.
  3) D-18 의 열네 항목이 표에 모두 나온다(하위 기능까지 풀어 25줄).
  4) 문서가 말하는 숫자(미리보기 80블록·20,000자·3,000자·목록 50개·서비스 함수 아홉)가 코드의 값과 같고, 문서에 ASCII 물결표·웹 주소·이중 중괄호가 없으며 DECISIONS.md 에 D-620 이상의 같은 번호 행이 있다.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import post_rules  # noqa: E402

DOC = ROOT / "docs" / "UI_POST_FLOW.md"
PHASES = ("1a", "1b", "1c", "이미 화면", "다른 갈래", "범위 밖", "글 고치기")          # 의도적 갱신(POSTEDIT, D-1068): 단계 값 하나 — M04(글 고쳐 저장)가 1b 에서 글 고치기 갈래로 옮겨 왔다
D18_WORDS = ("작성", "수정", "불러오기", "Markdown", "미리보기", "Pages", "Blogger", "네이버", "복사", "글쓰기 페이지", "이미지", "삽입 위치", "상태", "URL", "예약", "배포", "오류 안내", "작업 로그", "백업", "복구", "버전", "업데이트")
POSTS_TEST_FILES = ("test_ui_posts_core.py", "test_ui_posts_adapter.py", "test_ui_qt_posts.py", "test_ui_posts_matrix.py", "test_ui_posts_edit_core.py", "test_ui_posts_edit_adapter.py", "test_ui_qt_posts_edit.py")          # 의도적 갱신(POSTEDIT, D-1068): 글 고치기의 시험 파일 셋


def matrix_rows():
    text = DOC.read_text(encoding="utf-8")
    section = text.split("## 4. D-18", 1)[1].split("## 5.", 1)[0]
    rows = []
    for line in section.splitlines():
        if re.match(r"^\| M\d\d \|", line):
            rows.append([cell.strip() for cell in line.strip().strip("|").split(" | ")])
    return rows


def defined_classes():
    found = set()
    for name in POSTS_TEST_FILES:
        path = ROOT / "tests" / name
        if path.exists():
            found |= set(re.findall(r"^class (\w+)\(", path.read_text(encoding="utf-8"), re.MULTILINE))
    return found


class MatrixTest(unittest.TestCase):
    def test_the_matrix_is_there_with_six_columns_and_numbered_without_gaps(self):
        rows = matrix_rows()
        self.assertGreaterEqual(len(rows), 25)
        for row in rows:
            self.assertEqual(len(row), 6, row)
        self.assertEqual([row[0] for row in rows], [f"M{number:02d}" for number in range(1, len(rows) + 1)])

    def test_every_row_has_a_known_phase(self):
        for row in matrix_rows():
            with self.subTest(row=row[0]):
                self.assertTrue(any(row[4].startswith(phase) for phase in PHASES), row[4])

    def test_the_tests_named_for_1a_and_existing_screens_really_exist(self):
        classes = defined_classes()
        for row in matrix_rows():
            if not (row[4].startswith("1a") or row[4].startswith("이미 화면") or row[4].startswith("글 고치기")):          # 의도적 갱신(POSTEDIT, D-1068): 글 고치기 줄도 1a 줄처럼 적은 시험이 실제로 있어야 한다(강화)
                continue
            names = re.findall(r"`([^`]+)`", row[5])
            with self.subTest(row=row[0]):
                self.assertTrue(names, "1a·이미 화면 줄에는 시험 이름이 있어야 한다")
                for name in names:
                    if name.startswith("test_"):
                        self.assertTrue((ROOT / "tests" / f"{name}.py").exists(), f"{row[0]}: 시험 파일이 없다 — {name}")
                    else:
                        self.assertIn(name, classes, f"{row[0]}: 시험 클래스가 없다 — {name}")

    def test_the_fourteen_items_of_d18_all_appear(self):
        body = " ".join(row[1] + " " + row[2] for row in matrix_rows())
        for word in D18_WORDS:
            self.assertIn(word, body, f"D-18 항목이 표에 없다: {word}")

    def test_the_1b_and_1c_rows_do_not_claim_a_test_that_does_not_exist_yet(self):
        for row in matrix_rows():
            if row[4].startswith(("1b", "1c")):
                self.assertNotRegex(row[5], r"`Posts\w+Test`", f"{row[0]}: 이 묶음이 만들지 않은 단계의 시험 이름을 적을 수 없다")


class DocumentFactsTest(unittest.TestCase):
    def setUp(self):
        self.doc = DOC.read_text(encoding="utf-8")

    def test_the_numbers_in_the_document_are_the_codes_numbers(self):
        self.assertIn(f"앞 {post_rules.PREVIEW_BLOCKS}개", self.doc)
        self.assertIn(f"{post_rules.PREVIEW_CHARS:,}자", self.doc)
        self.assertIn(f"{post_rules.BLOCK_LIMIT:,}자", self.doc)
        self.assertIn(f"앞 {post_rules.PAGE}개", self.doc)
        self.assertIn("정확히 아홉", self.doc)

    def test_the_document_has_no_tilde_no_web_address_and_no_double_braces(self):
        self.assertNotIn(chr(0x7E), self.doc)
        self.assertIsNone(re.search(r"(?i)(https?|ftp)://|www[.]", self.doc))
        self.assertNotIn("{{", self.doc)

    def test_the_decisions_the_document_names_are_in_the_decision_log(self):
        log = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
        named = sorted(set(re.findall(r"\*\*(D-6\d\d)\b", self.doc)))
        self.assertGreaterEqual(len(named), 14)
        for number in named:
            with self.subTest(decision=number):
                self.assertRegex(log, rf"(?m)^\| {number} \|")

    def test_the_decision_numbers_stay_in_the_range_of_this_lane(self):
        """이 갈래가 **정의한** 결정(문서 7절의 `- **D-6nn` 줄)이 자기 구간 620–659 에 있고 다른 갈래의 번호를 새로 정의하지 않았는지만 본다(독립 검증 Q 권고-6) — 문서 전체의 가장 큰 번호를 못박지 않아
        병합 가지가 다른 갈래와 합쳐져도, 다음 단계(1b)가 이 문서에 자기 구간의 번호를 이어 적어도 빨개지지 않는다. 620 부터 빠짐없이 이어진 부분이 이 갈래 몫이고 그 뒤에 따로 붙은 번호는 보지 않는다."""
        defined = [int(value) for value in re.findall(r"(?m)^- \*\*D-(\d+)\b", self.doc)]
        self.assertTrue(defined, "이 문서가 정의하는 결정이 하나도 없다")
        self.assertEqual(len(defined), len(set(defined)), "같은 번호를 두 번 정의했다")
        self.assertEqual([number for number in defined if number < 620], [], "다른 갈래의 번호(620 미만)를 이 문서가 새로 정의했다")
        own = []
        for number in sorted(defined):
            if number == 620 + len(own):
                own.append(number)
        self.assertEqual(own, list(range(620, 620 + len(own))))
        self.assertGreaterEqual(len(own), 37, "이 갈래의 결정 D-620–D-656 이 모두 있다(독립 검증 Q 2차 권고-4: 하한이 19 일 때는 D-639–D-641 정의 줄을 지워도 초록이었다 — 이번 라운드에 D-642 이상을 더하면 그만큼 올린다) / 의도적 강화(글 흐름 1b, D-654): 하한을 22 에서 37 로 올렸다 — 1b 가 D-642–D-656 열다섯을 더했다")
        self.assertLessEqual(own[-1], 659, "이 갈래의 번호가 자기 구간(620–659)을 넘었다")
        log = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
        for number in own:
            with self.subTest(decision=number):
                self.assertEqual(len(re.findall(rf"(?m)^\| D-{number} \|", log)), 1, f"D-{number} 행이 결정 기록에 한 번만 있어야 한다")


if __name__ == "__main__":
    unittest.main()
