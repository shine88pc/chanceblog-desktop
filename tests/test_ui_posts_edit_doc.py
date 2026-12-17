"""글 고치기 문서(`docs/UI_POST_FLOW.md` 의 10절)와 결정 기록(D-1060–D-1069)이 **거짓이 되지 않게** 읽어서 확인하는 시험(PySide6 없이 돈다).

지키는 것:
  1) 10-11 표의 모든 줄이 다섯 칸이고 번호가 E01 부터 빠짐없이 이어지며 단계 칸이 `글 고치기` 이고, 줄이 적은 시험 이름(백틱)은 실제로 있는 시험 클래스이며 그 안에 시험이 하나 이상 있다.
  2) 글 고치기의 시험 파일 다섯(순수 둘·어댑터 하나·화면 둘 — 이동 규칙과 만나는 곳의 시험 둘 포함)에 있는 모든 시험 클래스(부품 클래스 `Base` 만 빼고)가 표에 올라 있다 — 표가 시험을 따라간다.
  3) 이 갈래의 결정 D-1060–D-1069 가 문서와 결정 기록에 하나씩 있고 자기 구간을 넘지 않는다.
  4) 문서가 말하는 사실이 코드와 같다: 밖으로 나간 상태 여섯·어댑터가 부르는 서비스 함수 열일곱·병합 접점이라고 적은 셸의 세 줄과 `leave_guard` 한 곳이 실제로 있다·옛 문서 줄이 사실대로 바로잡혔다.
  5) 이동 규칙(NAV)과 만나는 곳(10-12): 길마다 한 줄씩 있고 줄이 적은 시험 이름이 실제로 있는 시험 클래스다.
  6) 10-12 의 '쓰기가 끝나는 곳과의 겹침' 문단(쓰기 세대 번호·도착하는 검토 결과)이 말하는 시험 클래스·컨트롤러 함수·셸 함수·안내 문장이 실제로 있다.
  7) 10-12 의 'NAV 쪽에 더한 곳' 문단과 D-1069 요약이 같은 목록(셸 네 곳·`leave_guard`·`nav`·`nav_root` 다섯 곳)을 말하고 그 이름이 실제 함수다.
  8) 10-9 의 알려진 한계 줄(저장이 겹치는 틈·검토 결과의 틈·`edit_ask`·멈춘 `pending`)의 핵심 문구와 그 줄이 가리키는 시험이 실제로 있다.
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


def read_doc():
    """문서에서 글 고치기(10절)까지 — 10절 뒤에 다른 갈래의 큰 절이 붙어도 이 시험은 자기 절만 본다(절의 끝은 다음 `## ` 제목 앞). 10절이 문서의 끝이면 문서 전체와 같다(FLOW: 이 절 뒤에 12절이 붙어 '문서 끝까지' 를 읽던 단언 둘이 남의 표·결정 줄을 세던 것을 바로잡는다 — 단언은 그대로)."""
    text = DOC.read_text(encoding="utf-8")
    end = text.find("\n## ", text.index("## 10. 글 고치기") + 1)
    return text if end < 0 else text[:end + 1]


def own_block_problems(log_text):
    """결정 행 D-1060…D-1069 가 큰 결정 표 안에서 **서로 이어진 한 덩어리**(오름차순·한 번씩·사이에 남의 행 없음)인지만 본다 — 행을 번호로 찾고, 덩어리가 표의 어디에 있는지와 앞뒤 이웃 행의 번호는 따지지 않는다(재바탕 N10).
    문제가 있으면 문장 목록을, 없으면 빈 목록을 돌려준다(시험 둘이 같은 판정을 쓴다 — 진짜 표와 합성 표)."""
    rows = re.findall(r"(?m)^\| D-(\d+) \|", log_text)
    own = [str(number) for number in OWN]
    places = [index for index, number in enumerate(rows) if number in own]
    if [rows[index] for index in places] != own:
        return ["D-1060…D-1069 가 오름차순으로 한 번씩 있지 않다(빠진 행·겹친 행·순서가 바뀐 행이 있다)"]
    if places != list(range(places[0], places[0] + len(own))):
        return ["사이에 남의 행이 끼어 열 행이 이어져 있지 않다"]
    return []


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
        self.doc = read_doc()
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
        """결정 행 D-1060…D-1069 는 큰 결정 표 안에서 **서로 이어진 한 덩어리**여야 한다 — 오름차순이고 사이에 남의 행이 끼지 않고 각 행이 한 번씩만 있다. 덩어리가 표의 어디에 있는지와 앞뒤 이웃 행의 번호는 따지지 않는다.
        왜 위치를 안 보나(재바탕 N10): 처음에는 '표의 마지막 열 행이고 바로 앞 행이 1060 보다 작다' 고 못박았지만, 다른 갈래의 행(INPUTS D-1090대·AI D-1100대)이 같은 표 끝에 붙으면 어느 순서로 합쳐도 이 단언이 거짓이 된다 —
        이 시험이 지키려던 것은 '새 표를 문서 끝에 따로 붙이지 않았다·행이 흩어지거나 겹치지 않았다' 였다. (이름은 옛 모양 그대로 둔다 — 시험 번호를 안 바꾸려고.)"""
        self.assertEqual(own_block_problems(self.log), [], "D-1060…D-1069 가 오름차순으로 한 번씩 있고 사이에 남의 행이 끼지 않는다(빠진 행·겹친 행·순서가 바뀐 행·끼어든 행이 없다)")

    def test_rows_of_other_lanes_around_the_block_change_nothing_but_a_missing_renumbered_split_doubled_or_swapped_row_does(self):
        """합성 결정 표로 위 판정(`own_block_problems`)의 힘을 못박는다(재바탕 N10 을 이 갈래에서 닫는다 — 합칠 때 빨갛지 않고, 그렇다고 약해지지도 않았다).
        진짜 표에 다른 갈래(NAV·INPUTS D-1090대·AI D-1100대)의 행이 열 행 앞·뒤·표 끝에 붙은 모습을 흉내 내면 초록이고(번호 이웃·덩어리의 위치를 안 본다),
        열 행에서 하나가 빠지거나 번호가 바뀌거나 사이에 남의 행이 끼거나 겹치거나 순서가 바뀌면 빨강이다 — 위치를 안 보는 만큼 이 빨강들이 판정의 힘이다."""
        lines = self.log.split("\n")
        first = next(index for index, line in enumerate(lines) if line.startswith("| D-1060 |"))
        last = next(index for index, line in enumerate(lines) if line.startswith("| D-1069 |"))
        self.assertEqual(last - first, len(OWN) - 1, "진짜 표에서 열 행은 이어져 있다(합성의 바탕)")
        block = lines[first:last + 1]
        foreign = lambda number: f"| D-{number} | 2026-12-03 | 다른 갈래의 행(합성) | x |"
        join = lambda parts: "\n".join(parts)
        others = [foreign(number) for number in (*range(1090, 1100), *range(1100, 1119))]
        green = {
            "표 끝에 INPUTS·AI 행이 붙는다": join(lines[:last + 1] + lines[last + 1:] + others),
            "열 행 앞에 번호가 작은 남의 행·큰 남의 행이 붙는다": join(lines[:first] + [foreign(1058), foreign(1059), foreign(1999)] + lines[first:]),
            "열 행 바로 뒤에 남의 행이 붙는다": join(lines[:last + 1] + [foreign(1070), foreign(1090)] + lines[last + 1:]),
            "열 행이 표 끝으로 옮겨진다": join(lines[:first] + lines[last + 1:] + others + block),
        }
        for name, text in green.items():
            with self.subTest(green=name):
                self.assertEqual(own_block_problems(text), [], name)
        red = {}
        for position in range(len(OWN)):
            red[f"{OWN[position]} 행이 빠진다"] = join(lines[:first + position] + lines[first + position + 1:])
            if position < len(OWN) - 1:                                     # 마지막 행(D-1069) 뒤에 붙는 남의 행은 덩어리 밖이라 초록(위 green)이다
                red[f"{OWN[position]} 행 뒤에 남의 행이 끼어든다"] = join(lines[:first + position + 1] + [foreign(1999)] + lines[first + position + 1:])
            red[f"{OWN[position]} 행이 두 번 있다"] = join(lines[:first + position + 1] + [lines[first + position]] + lines[first + position + 1:])
            red[f"{OWN[position]} 행 번호가 {OWN[position] + 100} 이 된다"] = join(lines[:first + position] + [lines[first + position].replace(f"| D-{OWN[position]} |", f"| D-{OWN[position] + 100} |", 1)] + lines[first + position + 1:])
        for position in range(len(OWN) - 1):
            swapped = list(block)
            swapped[position], swapped[position + 1] = swapped[position + 1], swapped[position]
            red[f"{OWN[position]} 와 {OWN[position + 1]} 행의 순서가 바뀐다"] = join(lines[:first] + swapped + lines[last + 1:])
        red["열 행이 모두 없다"] = join(lines[:first] + lines[last + 1:])
        red["열 행이 둘로 갈라져 표 앞뒤에 있다"] = join(block[:5] + lines[:first] + lines[last + 1:] + block[5:])
        self.assertGreater(len(red), 40)
        for name, text in red.items():
            with self.subTest(red=name):
                self.assertNotEqual(own_block_problems(text), [], name)


class PostEditDocumentFactsTest(unittest.TestCase):
    def setUp(self):
        self.doc = read_doc()
        self.section = self.doc[self.doc.index("## 10. 글 고치기"):]

    def test_the_six_states_the_screen_blocks_are_what_the_document_names(self):
        self.assertEqual(post_rules.OUTBOUND, {st.COMMITTED, st.PUSHED, st.MERGE_PENDING, st.PUBLISHED, st.DRAFT_SAVED, st.PUBLISHED_MANUAL})
        table = self.section.split("### 10-2.", 1)[1].split("### 10-3.", 1)[0]
        for phrase in ("이 PC 에 기록함", "병합 기다리는 중", "올림", "공개됨", "직접 발행함", "Blogger 초안 저장됨"):
            self.assertIn(phrase, table)
        for phrase in ("RESET_ON_EDIT", "OUTBOUND"):
            self.assertIn(phrase, table + self.section)

    def test_the_adapter_surface_the_document_names_is_seventeen_functions(self):
        # 이름의 seventeen 은 글 고치기 시점의 옛 이름이다 — Pages 분야 칩(UXREG-D1-5, D-1167)이 읽기 하나를 더해 지금은 열여덟이고 문서가 둘 다 말한다
        self.assertIn("**열일곱**", self.section)
        self.assertIn("지금 **열여덟**이다(읽기 열·쓰기 여덟)", self.section)
        import test_ui_posts_core as core
        constants = (".SUBJECT", ".MAX_TEXT_CHARS", ".LENGTH_MIN")
        uses = {item for item in core.PostsSourceRulesTest.SERVICE_USES if not item.endswith(constants)}
        self.assertEqual(len(uses), 18)
        self.assertIn("blog_profile_service.pages_categories", uses)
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
        section = self.doc[self.doc.index("### 10-12."):].split("\n## ", 1)[0]       # BRIDGE, D-1070 — 문서 끝에 11절(표가 있다)이 생겨 '문서 끝까지' 가 더는 10-12 만이 아니다: 다음 `## ` 절 제목 앞까지만 읽는다(읽는 표·기대 줄은 그대로)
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

    def test_the_known_limit_lines_of_the_save_say_what_the_pure_tests_pin(self):
        """10-9 의 알려진 한계 줄이 말하는 모양이 거짓이 되지 않게(검증 S S3-3 — 줄만 거짓으로 바꾼 변이 MD01·MD02 가 살아남았었다): 줄마다 핵심 문구가 있고, 줄이 가리키는 시험 클래스(`PostEditSaveGapTest`)에
        그 모양을 코드로 못박는 시험이 실제로 있다. 줄의 말을 바꾸면 이 시험이, 줄이 말하는 동작을 바꾸면 그 시험이 빨개진다."""
        limits = self.section.split("### 10-9.", 1)[1].split("### 10-10.", 1)[0].splitlines()

        def line(start):
            found = [item for item in limits if item.startswith(start)]
            self.assertEqual(len(found), 1, f"10-9 에 '{start}' 로 시작하는 줄이 하나여야 한다")
            return found[0]
        expected = {
            "- 저장이 도는 중에 읽기 슬롯이": ("`pending_edit()` 가 잠깐 거짓", "함께 풀리고", "결과가 정상으로 적용되고", "`busy` 가 새 일을 막으며", "`PostEditSaveGapTest`"),
            "- 검토 일감이 끝난 뒤": ("`start_edit` 는 `busy` 만 보고", "승인은 열리지 않고(`start_approve` 는 `unconfirmed`)", "저장이 검토를 풀므로 안전하다", "`PostEditSaveGapTest`"),
            "- **저장 막의 남은 틈": ("`PostsController.edit_save_unfinished()`", "묻는 곳은 `start_edit_save` 와 셸의 `post_edit_save` 둘뿐이다", "'다른 일을 하는 중이에요. 끝난 뒤 다시 눌러 주세요.' 안내만 하고 저장하지 않는다", "편집 카드·친 글은 그대로", "벗어나는 길", "`PostEditSaveGapTest`"),
            "- `edit_ask`(": ("읽는 곳이 없다", "`PostEditSaveGapTest`"),
        }
        for start, phrases in expected.items():
            text = line(start)
            for phrase in phrases:
                self.assertIn(phrase, text, f"10-9 의 '{start}' 줄에 문구가 없다")
        tests = ast.parse((ROOT / "tests" / "test_ui_posts_edit_core.py").read_text(encoding="utf-8"))
        names = [item.name for node in tests.body if isinstance(node, ast.ClassDef) and node.name == "PostEditSaveGapTest" for item in node.body if isinstance(item, ast.FunctionDef)]
        for keyword in ("second_save_in_the_gap", "read_slot_error_during_a_save", "review_that_ended_before", "never_reaches_the_controller", "edit_ask_is_written", "gap_question_is_asked", "each_way_a_save_can_end"):
            self.assertTrue(any(keyword in name for name in names), f"{keyword}: 줄이 가리키는 시험이 없다")

    def test_the_second_stage_design_paragraph_names_the_before_delete_copy_and_the_two_ways(self):
        paragraph = self.section.split("### 10-9.", 1)[1].split("### 10-10.", 1)[0]
        for word in ("before-delete", "백업 목록", "휴지통", "되살리기", "이전 판으로"):
            self.assertIn(word, paragraph)


if __name__ == "__main__":
    unittest.main()
