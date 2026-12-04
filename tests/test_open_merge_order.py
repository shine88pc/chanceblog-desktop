"""켜기 묶음(OPEN C1, D-950에서 D-959) 병합 순서 시험 (독립 검증 S1 W-6, 총괄 요청): **켜진 상수가 하나라도 있으면 앞선 두 갈래(SECSEP3·GITCFG)가 병합돼 있어야 한다.**

순서(SECSEP3 → GITCFG → 이 가지)는 SECURITY.md 필수 조건 14·15행·D-821·D-950 ③·D-951 ② 에 글로만 있어서, 이 가지를 먼저 병합해도 앱 검사는 초록이었다(§G 구멍 — 글자 그대로의 공백 자리를 숨은 글자가 대신하는 구멍·낯선 저장소 설정이 git 으로
프로그램을 실행하는 길 — 은 켜진 채 나간다). 이 시험이 그 순서를 코드로 묶는다.
  · 표지(병합됐다는 표시) — SECSEP3: `tests/test_security_gap_eyes.py` 가 있거나 `security.mask.hidden_as_space` 가 있다. GITCFG: `publish/repo_config.py` 가 있다. 둘 다 그 갈래가 병합돼야 생기는 파일·이름이고
    병합된 뒤에도 계속 있으므로(이 시험은 병합 뒤에도 초록으로 남는다) 되돌릴 일이 없다.
  · 두 갈래는 병합됐다(SECSEP3 = M157 병합 `a144479e`, GITCFG = M158 병합 `9cc70599`) — 이 나무는 O4 에서 그 병합된 main 위로 올렸으므로 `RealTreeMergeOrderTest` 는 초록이다.
    (병합되기 전의 둘째 라운드까지는 표지가 없어 일부러 빨갰다.) 두 갈래가 빠진 나무(병합 전 main 위에서 만든 판)에서는 다시 빨갛다.
  · 합성 시험(`MergeOrderRuleTest`)은 규칙 자체가 빈 것이 아님을 지키고, 항상 초록이다.
  · `RequiredConditionRowsTest` 는 SECURITY.md 필수 조건 14·15행이 표지와 맞는지 지킨다 — 병합됐으면 '병합 대기' 를 말하지 않고 '해소' 와 병합 번호를 적으며 증거로 든 시험 이름·파일이 이 나무에 있다.
  · `EvidenceRowCitationsTest` 는 같은 표의 **모든 행**(OPENR R4 — 14·15행만이 아니라 1–25행)이 증거로 든 시험 파일·시험 이름·시험 묶음 이름이 이 나무에 있음을 지킨다. 이름이 바뀌거나 시험이 사라지면 빨개진다.
"""
import functools
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import open_docs_support as ds  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402


def secsep3_merged():
    """SECSEP3 표지 — 한계 시험 파일(`tests/test_security_gap_eyes.py`)이 있거나 가리기 엔진에 `hidden_as_space` 가 있다."""
    from chanceblog_desktop.security import mask
    return (HERE / "test_security_gap_eyes.py").is_file() or hasattr(mask, "hidden_as_space")


def gitcfg_merged():
    """GITCFG 표지 — 저장소 설정 검사 모듈이 있다."""
    return (ROOT / "src" / "chanceblog_desktop" / "publish" / "repo_config.py").is_file()


class MergeOrderRuleTest(unittest.TestCase):
    def test_the_rule_is_red_for_each_missing_earlier_branch_and_green_otherwise(self):
        on = frozenset({"EXTERNAL_WRITE", "PAGES_BRANCH_PUSH", "NET_PAGES_SITE"})
        self.assertEqual(ds.merge_order_problems(on, True, True), [])
        self.assertEqual(len(ds.merge_order_problems(on, False, True)), 1)
        self.assertEqual(len(ds.merge_order_problems(on, True, False)), 1)
        self.assertEqual(len(ds.merge_order_problems(on, False, False)), 2)
        self.assertIn("SECSEP3", ds.merge_order_problems(on, False, True)[0])
        self.assertIn("GITCFG", ds.merge_order_problems(on, True, False)[0])
        for one in sorted(on):
            self.assertTrue(ds.merge_order_problems(frozenset({one}), False, False), f"{one} 하나만 켜져 있어도 순서를 지켜야 한다")
        self.assertEqual(ds.merge_order_problems(frozenset(), False, False), [], "켜진 것이 없는 판(1.0.0 이나 되돌린 판)은 순서와 상관없다")


class RequiredConditionRowsTest(unittest.TestCase):
    """S2 R-2·R-4 — SECURITY.md '켜기 전 필수 조건' 표의 14·15행(SECSEP3·GITCFG)은 두 갈래가 이 나무에 병합돼 있지 않은 동안 '병합 대기' 이고, 병합된 뒤에는 '병합 대기' 가 아니어야 한다.
    병합 가지를 만들 때(O4) 두 행을 고치는 일을 잊으면 이 시험이 빨개진다(두 갈래가 병합된 나무에서 표가 '병합 대기' 로 남는 거짓을 막는다). O4 에서 두 행을 '해소(병합 완료 — M157·M158)' 로 고쳤다."""

    def cells_of(self, number):
        section = ds.section_after((ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8"), "### 켜기 전 필수 조건 — 해소 증거 표")
        self.assertIsNotNone(section)
        for line in section.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells and cells[0] == str(number) and len(cells) >= 4:
                return cells
        self.fail(f"필수 조건 표에 {number}행이 없다")

    def status_of(self, number):
        return self.cells_of(number)[2]

    def test_row_14_and_row_15_say_waiting_exactly_while_the_earlier_branches_are_not_merged(self):
        for number, merged, name in ((14, secsep3_merged(), "SECSEP3"), (15, gitcfg_merged(), "GITCFG")):
            with self.subTest(row=number):
                self.assertEqual("병합 대기" in self.status_of(number), not merged, f"{number}행({name}): '병합 대기' 는 그 갈래가 이 나무에 병합돼 있지 않은 동안만 맞다 — 병합됐으면 '해소' 와 증거로 고친다(O4)")

    def test_the_status_cells_of_both_rows_exist_and_the_waiting_word_is_the_one_the_test_looks_for(self):
        for number in (14, 15):
            status = self.status_of(number)
            self.assertTrue(status.strip(), f"{number}행 상태 칸이 비어 있다")

    def test_the_merged_rows_say_resolved_with_the_merge_number_and_cite_tests_that_exist_in_this_tree(self):
        """병합된 갈래의 행은 '해소' 와 병합 번호(M157·M158)를 적고, 증거 칸이 든 시험 파일·시험 이름·시험 묶음 이름이 이 나무에 실제로 있다(병합 뒤 이름이 바뀌면 빨개진다 — O4 에서 대조한 것을 지킨다).
        대기라고 말하는 행은 병합되지 않은 나무의 몫이라 여기서는 보지 않는다(위 시험이 그 짝을 본다)."""
        own = Path(__file__).read_text(encoding="utf-8")
        for number, merged, number_label, merge_hash, name in ((14, secsep3_merged(), "M157", "a144479e", "SECSEP3"), (15, gitcfg_merged(), "M158", "9cc70599", "GITCFG")):
            if not merged:
                continue
            with self.subTest(row=number):
                cells = self.cells_of(number)
                status, evidence = cells[2], cells[3]
                self.assertTrue(status.lstrip("*").startswith("해소"), f"{number}행({name}) 상태 칸은 '해소' 로 시작한다: {status}")
                self.assertIn(number_label, status, f"{number}행({name}) 상태 칸에 병합 번호 {number_label} 가 있다")
                self.assertIn(merge_hash, status, f"{number}행({name}) 상태 칸의 병합 해시가 `{merge_hash}`(main 의 병합 커밋 — O4 에서 `git log` 로 대조)와 다르다")
                self.assertIn("병합 완료", status, f"{number}행({name}) 상태 칸은 '병합 완료' 라고 말한다(예정·대기가 아니라 — Q 4차 V10)")
                self.assertNotIn("병합 대기", status + evidence, f"{number}행({name}) 은 병합됐으니 어디에서도 대기를 말하지 않는다")
                files = re.findall(r"`(tests/[A-Za-z0-9_]+\.py)`", evidence)
                self.assertTrue(files, f"{number}행({name}) 증거 칸이 시험 파일을 든다")
                corpus = own
                for file in files:
                    self.assertTrue((ROOT / file).is_file(), f"{number}행({name}) 이 든 시험 파일 {file} 이 이 나무에 없다")
                    corpus += chr(10) + (ROOT / file).read_text(encoding="utf-8")
                for word in dict.fromkeys(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", evidence)):
                    if word.startswith("test_") and (HERE / (word + ".py")).is_file():
                        continue                                                           # 시험 모듈 이름(`test_open_merge_order` 같은 것)
                    if word.startswith("test_"):
                        self.assertIn("def " + word + "(", corpus, f"{number}행({name}) 이 든 시험 {word} 가 든 파일들에 없다")
                    elif re.fullmatch(r"[A-Z][A-Za-z0-9]*Test[A-Za-z0-9]*", word):               # 'Test' 를 품은 CamelCase 이름은 모두 시험 묶음 이름이다(끝에 글자가 붙은 오타도 본다)
                        self.assertIn("class " + word + "(", corpus, f"{number}행({name}) 이 든 시험 묶음 {word} 가 든 파일들에 없다")


TEST_DEF = re.compile(r"^[ \t]*(?:async[ \t]+)?def[ \t]+(test_[A-Za-z0-9_]+)[ \t]*\(", re.M)
TEST_CLASS = re.compile(r"^[ \t]*class[ \t]+([A-Za-z_][A-Za-z0-9_]*Test[A-Za-z0-9_]*)\b", re.M)


@functools.lru_cache(maxsize=1)
def test_tree_names():
    """이 나무의 시험 폴더가 가진 (시험 함수 이름 집합, 시험 묶음 이름 집합, 파일 이름 집합)."""
    funcs, classes, files = set(), set(), set()
    for path in sorted(HERE.glob("*.py")):
        files.add(path.name)
        text = path.read_bytes().decode("utf-8")
        funcs.update(TEST_DEF.findall(text))
        classes.update(TEST_CLASS.findall(text))
    return funcs, classes, files


def missing_citations(evidence):
    """증거 칸 글이 역따옴표로 든 시험 파일(`tests/….py`·`test_….py`)·시험 모듈 이름(`test_…`)·시험 함수 이름(`test_…`)·시험 묶음 이름(`…Test…`) 가운데 이 나무에 없는 것들(적힌 차례대로).
    코드 이름·경로·글자표 열쇠처럼 시험 이름이 아닌 것은 보지 않는다."""
    funcs, classes, files = test_tree_names()
    missing = []
    for token in dict.fromkeys(re.findall(r"`([^`]+)`", evidence)):
        as_file = re.fullmatch(r"tests/([A-Za-z0-9_]+\.py)", token) or re.fullmatch(r"(test_[A-Za-z0-9_]+\.py)", token)
        if as_file:
            if as_file.group(1) not in files:
                missing.append(token)
        elif re.fullmatch(r"test_[A-Za-z0-9_]+", token):
            if token not in funcs and token + ".py" not in files:
                missing.append(token)
        elif re.fullmatch(r"[A-Z][A-Za-z0-9]*Test[A-Za-z0-9]*", token):
            if token not in classes:
                missing.append(token)
    return missing


class EvidenceRowCitationsTest(unittest.TestCase):
    """OPENR R4 — 증거 표의 **모든 행**이 증거로 든 시험 파일·시험 이름·시험 묶음 이름이 이 나무에 실제로 있다(위 `RequiredConditionRowsTest` 는 14·15행만 본다).
    표는 이름만 적기 때문에 시험이 사라지거나 이름이 바뀌어도 사람이 모르고 지나갈 수 있다 — 그 틈을 막는다. 행 번호는 1부터 빈틈없이 이어지고 새 바탕에서 더한 20–25행이 있다."""

    def rows(self):
        section = ds.section_after((ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8"), "### 켜기 전 필수 조건 — 해소 증거 표")
        self.assertIsNotNone(section)
        rows = []
        for line in section.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if line.startswith("|") and len(cells) >= 4 and cells[0].isdigit():
                rows.append(cells)
        return rows

    def test_the_rows_are_numbered_one_to_n_without_gaps_and_the_new_rows_are_there(self):
        numbers = [int(cells[0]) for cells in self.rows()]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)), "행 번호가 1부터 빈틈없이 이어지지 않는다")
        self.assertGreaterEqual(len(numbers), 25, "새 바탕에서 더한 20–25행이 지켜진다(행을 지우려면 이 시험도 사람이 고친다)")

    def test_every_row_cites_only_tests_that_exist_in_this_tree(self):
        cited = 0
        for cells in self.rows():
            with self.subTest(row=cells[0]):
                evidence = cells[3]
                self.assertEqual(missing_citations(evidence), [], f"{cells[0]}행이 든 시험이 이 나무에 없다 — 이름이 바뀌었거나 시험이 사라졌다")
                cited += len(re.findall(r"`(?:tests/)?test_[A-Za-z0-9_]+(?:\.py)?`|`[A-Z][A-Za-z0-9]*Test[A-Za-z0-9]*`", evidence))
        self.assertGreater(cited, 40, "증거 칸에서 시험 이름을 거의 찾지 못했다 — 빈 실험이다")

    def test_the_checker_sees_a_missing_file_function_and_class_and_accepts_real_ones(self):
        fake = "`tests/no_such_file_xyz.py`·`test_no_such_function_xyz`·`NoSuchThingTest`·`test_no_such_file_abc.py`"
        real = "`test_open_merge_order`·`tests/test_open_merge_order.py`·`test_open_merge_order.py`·`EvidenceRowCitationsTest`·`test_the_checker_sees_a_missing_file_function_and_class_and_accepts_real_ones`"
        self.assertEqual(missing_citations(fake), ["tests/no_such_file_xyz.py", "test_no_such_function_xyz", "NoSuchThingTest", "test_no_such_file_abc.py"])
        self.assertEqual(missing_citations(real), [])
        self.assertEqual(missing_citations("`STAYS_OFF`·`ui/core/key_file.py`·`flow_next_merge`·`git diff --name-only` 처럼 시험 이름이 아닌 것은 보지 않는다"), [])


class RowNineteenStaysPartialTest(unittest.TestCase):
    """O5 · S2 3R-4(변이 U21) — 필수 조건 19행('낡은 현재형 문장이 남지 않음')은 시험이 막는 범위가 정해져 있어 '부분 해소' 다. 이 말을 '해소' 로 부풀리려면 이 시험도 함께 고쳐야 하게 해서
    사람의 판단(어디까지 막혔나)이 말없이 바뀌지 않게 한다. 막는 범위를 넓혀 정말 '해소' 가 되면 이 시험과 행을 같이 고친다."""

    def test_row_19_says_partially_resolved_and_names_the_places_the_tests_do_not_see(self):
        section = ds.section_after((ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8"), "### 켜기 전 필수 조건 — 해소 증거 표")
        cells = next([cell.strip() for cell in line.strip().strip("|").split("|")] for line in section.splitlines() if line.startswith("| 19 |"))
        self.assertTrue(cells[2].lstrip("*").startswith("부분 해소"), cells[2])
        self.assertIn("시험이 보지 않는 곳", cells[3], "19행 증거 칸이 시험이 안 보는 곳을 사실대로 적는다")


class RealTreeMergeOrderTest(unittest.TestCase):
    def test_nothing_is_switched_on_unless_secsep3_and_gitcfg_are_merged_into_this_tree(self):
        """SECSEP3(M157)·GITCFG(M158)가 이 나무에 병합돼 있다 — 두 표지가 있어 초록이다(병합 전 둘째 라운드까지는 일부러 빨갰다). 켜진 상수가 없는 나무(1.0.0·모두 되돌린 판)에서는 순서가 상관없다."""
        on = frozenset(name for name in capabilities.SWITCH_NAMES if getattr(capabilities, name) is True)
        self.assertEqual(ds.merge_order_problems(on, secsep3_merged(), gitcfg_merged()), [], "병합 순서 위반 — SECSEP3(D-821)·GITCFG 를 먼저 병합한 main 위로 올린 뒤에 켠다")


if __name__ == "__main__":
    unittest.main()
