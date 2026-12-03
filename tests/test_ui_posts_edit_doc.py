"""글 고치기 문서(`docs/UI_POST_FLOW.md` 의 10절)와 결정 기록(D-1060–D-1069)이 **거짓이 되지 않게** 읽어서 확인하는 시험(PySide6 없이 돈다).

지키는 것:
  1) 10-11 표의 모든 줄이 다섯 칸이고 번호가 E01 부터 빠짐없이 이어지며 단계 칸이 `글 고치기` 이고, 줄이 적은 시험 이름(백틱)은 실제로 있는 시험 클래스이며 그 안에 시험이 하나 이상 있다.
  2) 글 고치기의 시험 파일 다섯(순수 둘·어댑터 하나·화면 둘 — 이동 규칙과 만나는 곳의 시험 둘 포함)에 있는 모든 시험 클래스(부품 클래스 `Base` 만 빼고)가 표에 올라 있다 — 표가 시험을 따라간다.
  3) 이 갈래의 결정 D-1060–D-1069 가 문서와 결정 기록에 하나씩 있고 자기 구간을 넘지 않는다.
  4) 문서가 말하는 사실이 코드와 같다: 밖으로 나간 상태 여섯·어댑터가 부르는 서비스 함수 열일곱·병합 접점이라고 적은 셸의 세 줄과 `leave_guard` 한 곳이 실제로 있다·옛 문서 줄이 사실대로 바로잡혔다.
  5) 이동 규칙(NAV)과 만나는 곳(10-12): 길마다 한 줄씩 있고 줄이 적은 시험 이름이 실제로 있는 시험 클래스다.
  6) 10-12 의 '쓰기가 끝나는 곳과의 겹침' 문단(쓰기 세대 번호·도착하는 검토 결과)이 말하는 시험 클래스·컨트롤러 함수·셸 함수·안내 문장이 실제로 있다.
  7) 10-12 의 'NAV 쪽에 더한 곳' 문단과 D-1069 요약이 같은 목록(셸 네 곳·`leave_guard`·`nav`·`nav_root` 다섯 곳)을 말하고 그 이름이 실제 함수다.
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
from chanceblog_desktop.ui.core import post_rules  # noqa: E402

DOC = ROOT / "docs" / "UI_POST_FLOW.md"
LOG = ROOT / "docs" / "DECISIONS.md"
TEST_FILES = ("test_ui_posts_edit_core.py", "test_ui_posts_edit_adapter.py", "test_ui_qt_posts_edit.py", "test_ui_posts_nav_core.py", "test_ui_qt_posts_nav.py")      # 뒤의 둘은 NAV 머리 위로 옮기며 더한 접점 시험(10-12)
OWN = tuple(range(1060, 1070))


def matrix_rows():
    section = DOC.read_text(encoding="utf-8").split("### 10-11.", 1)[1]
    rows = []
    for line in section.splitlines():
        if re.match(r"^\| E\d\d \|", line):
            rows.append([cell.strip() for cell in line.strip().strip("|").split(" | ")])
    return rows


def defined_classes():
    """시험 클래스 이름 → (시험 파일, 그 안의 시험 함수 수)."""
    found = {}
    for name in TEST_FILES:
        tree = ast.parse((ROOT / "tests" / name).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                found[node.name] = (name, sum(1 for item in node.body if isinstance(item, ast.FunctionDef) and item.name.startswith("test_")))
    return found


class PostEditMatrixTest(unittest.TestCase):
    def test_the_matrix_is_there_with_five_columns_and_numbered_without_gaps(self):
        rows = matrix_rows()
        self.assertGreaterEqual(len(rows), 12)
        for row in rows:
            self.assertEqual(len(row), 5, row)
        self.assertEqual([row[0] for row in rows], [f"E{number:02d}" for number in range(1, len(rows) + 1)])

    def test_every_row_has_the_phase_of_this_lane_and_names_tests_that_really_exist(self):
        classes = defined_classes()
        for row in matrix_rows():
            with self.subTest(row=row[0]):
                self.assertEqual(row[3], "글 고치기")
                names = re.findall(r"`([^`]+)`", row[4])
                self.assertTrue(names, "시험 이름이 있어야 한다")
                for name in names:
                    self.assertIn(name, classes, f"{row[0]}: 시험 클래스가 없다 — {name}")
                    self.assertGreaterEqual(classes[name][1], 1, f"{row[0]}: 시험이 하나도 없는 클래스다 — {name}")

    def test_every_test_class_of_the_three_files_is_named_in_the_matrix(self):
        named = {name for row in matrix_rows() for name in re.findall(r"`([^`]+)`", row[4])}
        missing = sorted(name for name, (_file, count) in defined_classes().items() if count and name not in named)
        self.assertEqual(missing, [], "표(10-11)에 올리지 않은 시험 클래스(시험 파일 다섯)")

    def test_the_test_class_names_are_unique_across_the_three_files(self):
        seen = {}
        for name in TEST_FILES:
            tree = ast.parse((ROOT / "tests" / name).read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.ClassDef) and node.name != "Base":
                    self.assertNotIn(node.name, seen, f"{node.name}: {seen.get(node.name)} 와 {name} 에 같은 이름의 시험 클래스가 있다 — 표가 어느 쪽인지 모른다")
                    seen[node.name] = name


class PostEditDecisionsTest(unittest.TestCase):
    def setUp(self):
        self.doc = DOC.read_text(encoding="utf-8")
        self.log = LOG.read_text(encoding="utf-8")

    def test_the_decisions_of_this_lane_are_in_the_document_and_in_the_log_exactly_once(self):
        for number in OWN:
            with self.subTest(decision=number):
                self.assertEqual(len(re.findall(rf"(?m)^- \*\*D-{number} ", self.doc)), 1, f"문서에 D-{number} 정의가 한 번만 있어야 한다")
                self.assertEqual(len(re.findall(rf"(?m)^\| D-{number} \|", self.log)), 1, f"결정 기록에 D-{number} 행이 한 번만 있어야 한다")

    def test_the_decision_rows_stay_in_the_range_of_this_lane_and_say_what_was_not_done(self):
        defined = [int(value) for value in re.findall(r"(?m)^- \*\*D-(\d+)\b", self.doc[self.doc.index("## 10. 글 고치기"):])]
        self.assertEqual(defined, list(OWN))
        for number in OWN:
            row = re.search(rf"(?m)^\| D-{number} \|[^\n]*", self.log).group(0)
            self.assertIn("T2", row, f"D-{number}: 변경 등급이 없다")
        row = re.search(r"(?m)^\| D-1060 \|[^\n]*", self.log).group(0)
        for word in ("2단계", "지우기", "열일곱"):
            self.assertIn(word, row)
        self.assertIn("2단계", re.search(r"(?m)^\| D-1069 \|[^\n]*", self.log).group(0))

    def test_the_new_decision_rows_sit_right_after_the_last_old_row_of_the_big_table(self):
        """결정 행은 큰 결정 표의 마지막 D 행 바로 뒤에 둔다(문서 끝에 새 표를 붙이지 않는다 — 다른 갈래의 행과 합칠 때 같은 자리에서 만난다)."""
        rows = [number for number in re.findall(r"(?m)^\| D-(\d+) \|", self.log)]
        self.assertEqual(rows[-len(OWN):], [str(number) for number in OWN])
        before = re.match(r"\| D-(\d+) \|", self.log.split("| D-1060 |", 1)[0].splitlines()[-1])                  # NAV 머리 위로 옮긴 뒤(on-nav): 바로 앞 줄은 NAV 의 D-1055 다(NAV 가 없는 세계에서는 D-1040) — 어느 쪽이든 같은 큰 표의 D 행이다
        self.assertTrue(before is not None and int(before.group(1)) < 1060, "D-1060 바로 앞 줄은 같은 큰 표의 D 행(1060 보다 작은 번호)이어야 한다")


class PostEditDocumentFactsTest(unittest.TestCase):
    def setUp(self):
        self.doc = DOC.read_text(encoding="utf-8")
        self.section = self.doc[self.doc.index("## 10. 글 고치기"):]

    def test_the_six_states_the_screen_blocks_are_what_the_document_names(self):
        self.assertEqual(post_rules.OUTBOUND, {st.COMMITTED, st.PUSHED, st.MERGE_PENDING, st.PUBLISHED, st.DRAFT_SAVED, st.PUBLISHED_MANUAL})
        table = self.section.split("### 10-2.", 1)[1].split("### 10-3.", 1)[0]
        for phrase in ("이 PC 에 기록함", "병합 기다리는 중", "올림", "공개됨", "직접 발행함", "Blogger 초안 저장됨"):
            self.assertIn(phrase, table)
        for phrase in ("RESET_ON_EDIT", "OUTBOUND"):
            self.assertIn(phrase, table + self.section)

    def test_the_adapter_surface_the_document_names_is_seventeen_functions(self):
        self.assertIn("**열일곱**", self.section)
        import test_ui_posts_core as core
        constants = (".SUBJECT", ".MAX_TEXT_CHARS", ".LENGTH_MIN")
        uses = {item for item in core.PostsSourceRulesTest.SERVICE_USES if not item.endswith(constants)}
        self.assertEqual(len(uses), 17)
        for name in ("projects.edit_project", "gate.readable_chars", "gate.LENGTH_MIN", "own_posts.MAX_TEXT_CHARS", "`run_gates`", "`require_gates`"):
            self.assertIn(name.strip("`").split(".")[-1], self.section, name)

    def test_the_limit_the_document_names_is_the_services(self):
        from chanceblog_desktop.service import own_posts
        self.assertEqual(own_posts.MAX_TEXT_CHARS, 100_000)
        self.assertIn("10만 자", self.section)
        self.assertIn("1,000자까지", self.section)

    def test_the_shell_lines_the_document_calls_the_merge_contact_really_exist_and_are_the_first_statements(self):
        source = (ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / "shell.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        methods = {node.name: node for cls in tree.body if isinstance(cls, ast.ClassDef) and cls.name == "AppShell" for node in cls.body if isinstance(node, ast.FunctionDef)}
        def first_code(name):
            body = methods[name].body
            return ast.unparse(body[1] if isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) else body[0])
        self.assertIn("post_edit_escape", first_code("escape"))
        self.assertIn("post_edit_shortcut", first_code("drf_save_shortcut"))
        self.assertIn("posts_edit", first_code("_show_leave_choices"))
        state = (ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "app_state.py").read_text(encoding="utf-8")
        self.assertIn("edit_leave_dialog", state.split("def leave_guard", 1)[1].split("def close_guard", 1)[0])
        for needle in ("escape()", "drf_save_shortcut()", "_show_leave_choices()", "leave_guard"):
            self.assertIn(needle, self.section + LOG.read_text(encoding="utf-8").split("| D-1069 |", 1)[1])

    def test_the_old_lines_of_the_document_are_corrected_in_place_and_keep_their_place(self):
        self.assertIn("이 빈틈은 글 고치기 갈래(POSTEDIT)가 메웠다(10절)", self.doc)
        self.assertRegex(self.doc, r"\| M04 \| 콘텐츠 수정 \|[^\n]*\| 글 고치기 \|")
        self.assertIn("글 고치기에서 열일곱으로 늘었다", self.doc)
        self.assertIn("열다섯", self.doc, "1b 의 사실(열다섯)은 그 시점의 사실로 그대로 둔다")
        self.assertIn("정확히 아홉", self.doc, "1a 의 사실(아홉)도 그대로 둔다")

    def test_the_contact_section_has_one_row_per_way_out_and_names_real_test_classes(self):
        """10-12 — 나가는 길마다 한 줄이고 줄이 적은 시험 이름은 실제로 있는 시험 클래스다(문서가 지어낸 시험이 없다)."""
        section = self.doc[self.doc.index("### 10-12."):]
        rows = [[cell.strip() for cell in line.strip().strip("|").split(" | ")] for line in section.splitlines() if line.startswith("| ") and not line.startswith("| 길 ")]
        self.assertEqual([row[0] for row in rows], ["다른 메뉴를 누름", "같은 메뉴를 다시 누름", "Esc", "`이어서 보기`", "저장이 도는 중", "저장이 실패함", "그 밖의 직접 호출"])
        classes = defined_classes()
        for row in rows:
            with self.subTest(way=row[0]):
                self.assertEqual(len(row), 4, row)
                names = re.findall(r"`([^`]+)`", row[3])
                self.assertTrue(names)
                for name in names:
                    self.assertIn(name, classes, f"{row[0]}: 시험 클래스가 없다 — {name}")
                    self.assertGreaterEqual(classes[name][1], 1)
        self.assertIn("고친 곳이 저장되지 않았으면 어느 길로 나가려 해도 세 갈래 확인창", section)
        self.assertIn("한 번만 묻는다", section)

    def test_the_write_generation_paragraph_of_the_contact_section_names_real_classes_functions_and_sentences(self):
        """10-12 의 '쓰기가 끝나는 곳과의 겹침' 문단 — 말하는 시험 클래스·컨트롤러 함수·셸 함수·안내 문장이 실제로 있다(문서가 지어낸 이름이 없다)."""
        section = self.doc[self.doc.index("### 10-12."):]
        paragraph = section[section.index("**쓰기가 끝나는 곳과의 겹침.**"):].split("\n\n", 1)[0]
        classes = defined_classes()
        for name in ("PostEditEpochTest", "PostEditNavArrivalTest", "PostEditNavMoveTest", "PostEditNavSourceTest"):
            self.assertIn(f"`{name}`", paragraph)
            self.assertGreaterEqual(classes[name][1], 1, name)
        controller = (ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "posts_view.py").read_text(encoding="utf-8")
        for name in ("apply_write_ok", "apply_write_failed", "apply_write_unexpected"):
            self.assertIn(f"`{name}`", paragraph)
            self.assertIn(f"def {name}(", controller)
        for needle in ("posts.epoch", "navroot_resume_changed", "navroot_review_away", "_on_posts_write_cancelled", "apply_write_failed(None)", "surface_busy", "surface_unsaved"):
            self.assertIn(needle, paragraph)
        self.assertIn("def _on_posts_write_cancelled(", (ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / "post_flow.py").read_text(encoding="utf-8"))
        texts = (ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "nav_text.py").read_text(encoding="utf-8")
        for key in ("navroot_resume_changed", "navroot_review_away"):
            self.assertIn(f'"{key}"', texts)
        resume_row = next(line for line in section.splitlines() if line.startswith("| `이어서 보기` |"))
        self.assertIn("PostEditEpochTest", resume_row, "`이어서 보기` 줄이 세대 번호 시험도 가리킨다")

    def test_the_places_added_on_the_nav_side_are_the_same_list_in_the_paragraph_and_in_the_decision_summary_and_are_real_functions(self):
        """10-12 의 'NAV 쪽에 더한 곳' 문단과 D-1069 요약(10-10)이 NAV 쪽에 더한 곳을 같은 목록으로 말하고 그 이름이 실제 함수다(검증 Q Q2-3 — 문단이 `go()` 한 곳만 적어 두 줄이 서로 다른 목록이 되었었다)."""
        section = self.doc[self.doc.index("### 10-12."):]
        paragraph = section[section.index("**NAV 쪽에 더한 곳"):].split("\n\n", 1)[0]
        summary = next(line for line in self.doc.splitlines() if line.startswith("- **D-1069 "))
        places = {
            "qt/shell.py": ("escape", "drf_save_shortcut", "_show_leave_choices", "go"),
            "core/app_state.py": ("leave_guard", "nav"),
            "core/nav_root.py": ("surface_unsaved", "root_dialog", "park_post", "_posts", "resume_open"),
        }
        for relative, names in places.items():
            source = (ROOT / "src" / "chanceblog_desktop" / "ui" / relative).read_text(encoding="utf-8")
            for name in names:
                pattern = rf"`{re.escape(name)}(\(\))?`"
                with self.subTest(place=name):
                    self.assertRegex(paragraph, pattern, "10-12 의 '더한 곳' 문단에 없다")
                    self.assertRegex(summary, pattern, "D-1069 요약에 없다")
                    self.assertIn(f"def {name}(", source, f"{relative} 에 그런 함수가 없다")

    def test_the_second_stage_design_paragraph_names_the_before_delete_copy_and_the_two_ways(self):
        paragraph = self.section.split("### 10-9.", 1)[1].split("### 10-10.", 1)[0]
        for word in ("before-delete", "백업 목록", "휴지통", "되살리기", "이전 판으로"):
            self.assertIn(word, paragraph)


if __name__ == "__main__":
    unittest.main()
