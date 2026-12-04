"""켜기 묶음(OPEN C1, D-950에서 D-959) 둘째 라운드 — **되돌리는 길과 문서가 말하는 '지금'** (독립 검증 S2 N-1·N-4·R-3·F-2·F-4·W-1, 시험 렌즈 R-2).

되돌림(전부든 O3 만이든 O2 와 O3 이든)은 상수·출하 표·시험의 표 하나만 바꾸는 일이 아니라 **문서가 판을 말하는 곳**까지 옮기는 한 번의 변경이다. 그 곳은 몇 안 되게 줄였다(줄글은 단계에 의존하지 않게 쓰고,
판에 따라 달라지는 곳만 시험이 소스와 견준다 — `open_docs_support.py`). 이 모듈이 지키는 것:
  1) `RealDocsMatchTheWorldTest` — 지금의 진짜 README·RELEASE 배너·SECURITY 단계 표·Blogger 절 표·시험의 표 넷(`capability_support`)이 켜진 상수의 집합과 같다. 단계 표는 **모든 행**을 그 단계의 진짜 관문·점검 도구와 견준다(표식 행만이 아니다).
  2) `RollbackRehearsalTest` — **합성 되돌리기 연습**: 세 가지 되돌림(모두·O2 와 O3·O3 만)을 문서 글에 글자로 해 보고(되살릴 닫힌 판 문장은 `open_closed_texts.py`) 되돌린 문서가 되돌린 판과 어긋나지 않음을 같은 규칙으로 본다.
     연습이 바꾼 줄이 SECURITY.md '되돌리는 길' 이 적은 곳(README 스위치 두 줄·닫힌 문장 셋·RELEASE 배너·SECURITY 표 셋)뿐임도 지킨다 — 문서가 모자라면 여기서 빨개진다.
  3) `RollbackDocListsEveryPlaceTest` — SECURITY.md '되돌리는 길' 이 위 곳을 모두 적었다(이름으로).
  4) `OperatorOrderTest` — 운영자 시험 순서(D-952)가 O2 에서 R1·R2, O3 에서 R3·R4 를 필수로 적고, 단계마다 정보 카드가 보일 문장을 **진짜 카드가 내는 글자 그대로** 적었다.
  5) `SafetyLinesTest` — '열린 길도 지키는 것' 첫 줄이 읽기성 확인 넷은 확인창이 없다고 사실대로 말하고, README 의 `--yes` 문장(test_docs_entrance)과 같은 사실을 말한다.
  6) `PresentTenseDocsTest` — 지금 상태를 말하는 문서 여덟 곳에서 '완전히 꺼져 있다'·'이 버전은 … 받지 않는다'·'스위치는 모두 꺼진 채' 류의 낡은 현재형이 켜진 이름과 어긋나지 않는다(갈래 역사를 적은 곳은 정정 줄이나 제목의 '그 갈래를 만들 때' 표지가 있어야 한다).
  7) `ReadmeDoctorLineTest` — README 의 `doctor` 설명이 '연결한 저장소가 있으면 이 PC 의 git 으로 읽기 전용 명령만 부른다' 와 '인터넷 접속은 `--online` 일 때만' 을 말한다(S1 W-4).
네트워크·실제 시크릿 없이 돈다.
"""
import difflib
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import capability_support as cs  # noqa: E402
import open_closed_texts as closed  # noqa: E402
import open_docs_support as ds  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.ui.core import settings_view  # noqa: E402


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def real_on():
    return frozenset(name for name in capabilities.SWITCH_NAMES if getattr(capabilities, name) is True)


class RealDocsMatchTheWorldTest(unittest.TestCase):
    def test_the_readme_and_the_release_banner_say_exactly_what_the_world_is(self):
        self.assertEqual(ds.readme_problems(read("README.md"), read("docs/RELEASE.md"), real_on()), [])

    def test_the_stage_table_is_right_in_every_row_and_marks_the_shipped_stage(self):
        """행마다(표식과 상관없이) 누적 이름·출하 표 이름 수·열리는 용도·점검표 5·6번 칸이 그 단계의 진짜 관문(`require_net`)·점검 도구(`release_check`)와 같다 — 되돌릴 때 옮길 표식 행이 믿을 만하다."""
        self.assertEqual(ds.stage_table_problems(read("docs/SECURITY.md"), real_on()), [])

    def test_the_blogger_section_table_has_the_shipped_value_of_every_switch(self):
        self.assertEqual(ds.blogger_table_problems(read("docs/SECURITY.md"), real_on()), [])

    def test_the_four_expected_tables_of_the_test_support_are_what_the_ship_table_implies(self):
        """되돌릴 때 `tests/capability_support.py` 의 표 넷에 옮길 값은 켜진 집합에서 정해진다 — 어긋나면 기대 값을 글자로 보여 준다(옮겨 적을 값)."""
        expected = ds.expected_tables(frozenset(cs.SHIPPED_ON))
        actual = {"SHIPPED_ON": tuple(cs.SHIPPED_ON), "OPEN_USES": tuple(sorted(cs.OPEN_USES)), "RELEASE_ROWS": dict(cs.RELEASE_ROWS), "RELEASE_COUNTS": dict(cs.RELEASE_COUNTS)}
        for key, value in expected.items():
            self.assertEqual(actual[key], value, f"`capability_support.{key}` 는 {value!r} 이어야 한다(켜진 집합 {sorted(cs.SHIPPED_ON)})")

    def test_the_closed_texts_are_the_baseline_texts_and_the_open_lines_are_different(self):
        """되살릴 닫힌 문장 원문이 비어 있지 않고 닫힌 판의 약속(네 문장)을 실제로 담고, 열린 줄과 다르다 — 자료가 빈 껍데기가 아니다."""
        for claim, line in (("이 버전에서는 외부 게시가 꺼져 있습니다", closed.CLOSED_PUBLISH_LINE), ("스위치 열이 모두 꺼진 채 나갑니다", closed.CLOSED_PUBLISH_LINE),
                            ("이 버전에서는 어느 서비스도 실제로 부르지 않습니다", closed.CLOSED_CONNECTIONS_LINE), ("Blogger 로그인 정보(OAuth)는 이 버전이 받지 않습니다", closed.CLOSED_BLOGGER_LINE)):
            self.assertIn(claim, line, claim)
        self.assertNotIn("스위치 아홉이", closed.CLOSED_PUBLISH_LINE, "스위치는 열이다 — 옛 수를 말하는 문장이 되살아나지 않는다(OPENR 의도적 강화)")
        self.assertIn("인터넷 접속·업데이트 스위치가 모두 꺼진 채 나가서", closed.CLOSED_BANNER)
        self.assertNotIn("인터넷 접속·업데이트 스위치가 모두 꺼진 채 나가서", closed.OPEN_BANNER)
        lines = read("README.md").split("\n")
        for spot in ds.README_SPOTS:
            found = [line for line in lines if line.startswith(spot[1]) or line.startswith(spot[2])]
            self.assertEqual(len(found), 1, spot[0])


class RollbackRehearsalTest(unittest.TestCase):
    """합성 되돌리기 연습 — 지금의 진짜 문서 글에 세 가지 되돌림을 해 본다. 되돌릴 수 있는 것은 지금 켜진 것의 부분집합뿐이라 지금 판이 이미 되돌려졌다면 더 켜는 연습은 건너뛴다."""

    def scenarios(self):
        for label, keep in ds.SCENARIOS.items():
            if keep <= real_on():
                yield label, keep

    def test_every_rollback_leaves_the_readme_the_banner_and_the_security_tables_true_for_the_rolled_back_world(self):
        readme, release, security = read("README.md"), read("docs/RELEASE.md"), read("docs/SECURITY.md")
        ran = 0
        for label, keep in self.scenarios():
            with self.subTest(rollback=label):
                new_readme, new_release, new_security = ds.rollback_readme(readme, keep), ds.rollback_release(release, keep), ds.rollback_security(security, keep)
                self.assertEqual(ds.readme_problems(new_readme, new_release, keep), [], "되돌린 README·배너가 되돌린 판의 약속과 어긋난다")
                self.assertEqual(ds.stage_table_problems(new_security, keep), [], "되돌린 단계 표가 어긋난다")
                self.assertEqual(ds.blogger_table_problems(new_security, keep), [], "되돌린 Blogger 절 표가 어긋난다")
                tables = ds.expected_tables(keep)
                self.assertEqual(set(tables["SHIPPED_ON"]), set(keep))
                ran += 1
        self.assertGreaterEqual(ran, 1, "연습이 한 번도 돌지 않았다 — '모두 되돌림'(켜진 것 0)은 어느 판에서나 연습할 수 있어야 한다")

    def test_the_rehearsal_changes_only_the_places_the_rollback_section_lists(self):
        """연습이 바꾼 줄이 README 스위치 두 줄·닫힌 문장 셋(줄 하나씩)뿐이고, RELEASE 는 배너 한 줄, SECURITY 는 단계 표·Blogger 절 표의 행뿐이다 — 이 밖의 줄을 고쳐야 한다면 문서와 시험이 모자란 것이다."""
        readme, release, security = read("README.md"), read("docs/RELEASE.md"), read("docs/SECURITY.md")
        spot_heads = tuple(spot[1] for spot in ds.README_SPOTS) + tuple(spot[2] for spot in ds.README_SPOTS)
        for label, keep in self.scenarios():
            with self.subTest(rollback=label):
                changed = [line for line in difflib.unified_diff(readme.split("\n"), ds.rollback_readme(readme, keep).split("\n"), lineterm="", n=0) if line.startswith("-") and not line.startswith("---")]
                for line in changed:
                    body = line[1:]
                    self.assertTrue(body.startswith(("- 켜진 채 나가는 스위치", "- 꺼진 채 나가는 스위치")) or body.startswith(spot_heads), f"README 에서 문서가 적지 않은 줄이 바뀐다: {body[:60]}")
                self.assertLessEqual(len(changed), 2 + len(ds.README_SPOTS))
                released = [line for line in difflib.unified_diff(release.split("\n"), ds.rollback_release(release, keep).split("\n"), lineterm="", n=0) if line.startswith("-") and not line.startswith("---")]
                self.assertLessEqual(len(released), 1)
                secured = [line for line in difflib.unified_diff(security.split("\n"), ds.rollback_security(security, keep).split("\n"), lineterm="", n=0) if line.startswith("-") and not line.startswith("---")]
                for line in secured:
                    self.assertTrue(line[1:].startswith(("| `", "| 1.0.0", "| O1", "| O2", "| O3")), f"SECURITY 에서 문서가 적지 않은 줄이 바뀐다: {line[:60]}")

    def test_a_rehearsal_that_forgets_a_place_is_caught(self):
        """연습이 빈 껍데기가 아니다 — 닫힌 문장 하나를 되살리지 않거나 표식을 옮기지 않으면 같은 규칙이 빨개진다."""
        readme, release, security = read("README.md"), read("docs/RELEASE.md"), read("docs/SECURITY.md")
        on = real_on()
        if on != ds.STAGE_ON["O3"]:
            self.skipTest("출하 모양이 여섯을 모두 켠 판이 아니라(이미 되돌린 판) 되돌릴 것의 대조가 달라진다")
        keep = ds.SCENARIOS["all"]
        good = ds.rollback_readme(readme, keep)
        lines = good.split("\n")
        index = next(i for i, line in enumerate(lines) if line.startswith(ds.README_SPOTS[0][2]))
        lines[index] = lines[index].replace("외부 게시가 꺼져 있습니다", "외부 게시가 켜져 있습니다")
        self.assertTrue(ds.readme_problems("\n".join(lines), ds.rollback_release(release, keep), keep), "닫힌 줄이 원문과 다르면 빨강이어야 한다")
        self.assertTrue(ds.readme_problems(good, release, keep), "배너를 되돌리지 않으면 빨강이어야 한다")
        partly = ds.rollback_security(security, ds.SCENARIOS["o3"])
        self.assertTrue(ds.stage_table_problems(partly, keep), "표식을 1.0.0 행으로 옮기지 않으면 빨강이어야 한다")
        self.assertTrue(ds.blogger_table_problems(security, keep), "Blogger 절 표를 되돌리지 않으면 빨강이어야 한다")


class RollbackDocListsEveryPlaceTest(unittest.TestCase):
    def test_the_rollback_section_names_every_file_table_and_sentence_the_rehearsal_moves(self):
        section = ds.section_after(read("docs/SECURITY.md"), "### 되돌리는 길")
        self.assertIsNotNone(section, "SECURITY.md 에 '되돌리는 길' 소제목이 있어야 한다")
        needles = ["capabilities.py", "`SHIPPED_OPEN_SWITCHES`", "tests/capability_support.py", "`SHIPPED_ON`", "`OPEN_USES`", "`RELEASE_ROWS`", "`RELEASE_COUNTS`", "open_docs_support.py", "`tests/open_closed_texts.py`",
                   "### 스위치 표", "단계 표", "'지금' 표식(◀)", "RELEASE.md", "`켜진 채 나가는 스위치`", "`꺼진 채 나가는 스위치`", "test_open_rollback", "O3 → O2 → O1"]
        needles += [spot[0] for spot in ds.README_SPOTS]
        for needle in needles:
            with self.subTest(needle=needle):
                self.assertIn(needle, section, f"되돌리는 길에 '{needle}' 가 적혀 있어야 한다")
        for name in ("EXTERNAL_WRITE", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT"):
            self.assertIn(f"`{name}`", section, f"단계별로 되돌릴 상수 {name} 이 적혀 있어야 한다")


class OperatorOrderTest(unittest.TestCase):
    """운영자 시험 순서(D-952) — 문서가 D-952 의 병합 조건보다 느슨하지 않고(S1 F-4), 카드 문장이 진짜 카드와 같다(S1 W-1)."""

    def section(self):
        section = ds.section_after(read("docs/SECURITY.md"), "### 운영자 시험 순서")
        self.assertIsNotNone(section)
        return section

    def test_r2_and_r4_are_required_steps_and_the_judgement_sentence_matches_the_decision_row(self):
        section = self.section()
        for needle in ("R1", "R2", "R3", "R4", "구글 계정의 보안 설정에서 앱 접근 목록", "끊으면 칸의 상태가 '로그인 필요' 로 돌아가", "초안이 둘이 되지 않", "R1·R2 둘 다 필수", "R3·R4 둘 다 필수", "병합하지 않기로 했어요", "블로그 사이트에는 영향이 없다", "1–3", "1–4", "1–5", "앞 단계가 실패하면"):
            self.assertIn(needle, section, needle)
        self.assertNotIn("필요하면 연결 끊기", section)
        decision = [line for line in read("docs/DECISIONS.md").split("\n") if line.startswith("| D-952 |")]
        self.assertEqual(len(decision), 1)
        for needle in ("R2", "R4", "병합하지 않기로 했어요", "블로그 사이트 영향 0", "한 번만 만든다"):
            self.assertIn(needle, decision[0], needle)

    def test_each_stage_names_the_exact_sentence_the_info_card_shows(self):
        """단계마다 정보 카드의 '이 버전에서 열려 있는 기능' 줄을 진짜 카드(`settings_view.info_vm`)가 합성 판에서 내는 글자 그대로 적었다."""
        section = self.section()
        for label in ("O1", "O2", "O3"):
            with self.subTest(stage=label), cs.only_open(*sorted(ds.STAGE_ON[label])):
                line = settings_view.info_vm(None, False, None, None)["open_switches"]["text"]
                self.assertIn(line, section, f"{label}: 카드가 보일 문장 '{line}' 이 운영자 시험 순서에 글자 그대로 있어야 한다")


class SafetyLinesTest(unittest.TestCase):
    def test_the_first_safety_line_says_which_four_buttons_have_no_confirmation_dialog(self):
        section = ds.section_after(read("docs/SECURITY.md"), "### 열린 길도 지키는 것")
        first = next(line for line in section.split("\n") if line.startswith("- "))
        for needle in ("읽기성 확인 넷", "올리기 권한 확인", "병합 확인", "공개 주소 확인", "Blogger 연결 확인", "확인창 없이 단추만으로 접속한다", "쓰는 단추(올리기·승인·저장·연결 끊기·로그인)는 확인창을 본 뒤에만", "시작·타이머·화면 열기에는 접속이 없다"):
            self.assertIn(needle, first, needle)
        self.assertNotIn("사용자가 눌렀을 때만, 확인창 뒤에만", first, "모든 접속에 확인창이 있다는 거짓 안심 문장이다")


# 안전 약속 문장 — (파일, 이름, 절 소제목(없으면 파일 전체), 글자 그대로 있어야 하는 낱말 묶음, 그 문장이 있어야 하는 켜진 집합의 조건). 낱말 묶음 하나가 바꿔 쓴 거짓(예: '올리지 않는다' → '올린다')으로 바뀌면 없어져 빨개진다.
PROMISES = (
    ("README.md", "맨 위 상태 줄 — 공개된 1.0.0 의 과거형", None, ("공개된 1.0.0 은 인터넷에 글을 올리는 기능과 새 버전 확인(업데이트)이 모두 꺼진 채 나갔습니다",), lambda on: True),
    ("README.md", "외부 게시 줄 — main 에 올리지 않고 합치는 것은 사람·Blogger 는 초안만", None,
     ("새 가지 하나에만 올리고 main 에는 올리지 않으며 합치는 것은 사람이 GitHub 에서 하고", "Blogger 는 초안만 저장하며 공개는 사람이 Blogger 에서 합니다"), lambda on: "EXTERNAL_WRITE" in on),
    ("docs/SECURITY.md", "열린 길도 지키는 것 — Pages 는 main 에 안 올림·Blogger 는 초안만", "### 열린 길도 지키는 것",
     ("**Pages 는 main 에 올리지 않는다** — 새 가지 하나에만 올리고 합치는 일은 사람이 GitHub 에서 한다", "**Blogger 는 초안만** 저장한다 — 공개·수정·삭제 요청이 코드에도 요청 표에도 없다"), lambda on: True),
    ("docs/BLOGGER_SETUP.md", "1절 — 초안만 저장하고 공개는 사람·켜진 빌드는 눌렀을 때만 로그인", None,
     ("앱은 **초안만** 저장한다. 공개는 사람이 Blogger 의 초안 목록에서 직접 한다. 앱은 공개된 글을 고치거나 지우지 않는다", "켜진 빌드는 사용자가 단추를 눌렀을 때만 Blogger 에 로그인하고"), lambda on: True),
)


class SafetyPromiseWordsTest(unittest.TestCase):
    """O4 · S2 2R-9 — 안전 약속(main 에 올리지 않음·합치는 것은 사람·Blogger 는 초안만·1.0.0 상태 줄의 과거형)과 README 쉬운 말은 줄글이라 낱말 모양 정규식만으로는 바꿔 쓴 거짓을 못 잡았다(변이 T26–T28·T41 초록).
    이 시험은 약속 문장을 글자 그대로의 낱말 묶음으로 못박는다 — 한 곳이라도 바뀌면 어느 문장이 어디서 빠졌는지 보여 준다. README 쉬운 말은 `readme_problems`(이름마다 붙은 쉬운 말까지 글자 그대로) 가 지킨다."""

    def test_every_safety_promise_is_in_the_docs_word_for_word(self):
        on = real_on()
        checked = 0
        for rel, name, heading, words, wanted in PROMISES:
            if not wanted(on):
                continue
            text = read(rel)
            scope = ds.section_after(text, heading) if heading else text
            self.assertIsNotNone(scope, f"{rel}: '{heading}' 소제목이 없다")
            for fragment in words:
                checked += 1
                self.assertIn(fragment, scope, f"{rel} 의 안전 약속 '{name}' 에서 이 낱말 묶음이 빠졌다(바꿔 쓴 거짓은 아닌가): {fragment}")
        self.assertGreaterEqual(checked, 5, "시험이 빈 실험이 아니다 — 약속 낱말 묶음이 여럿 있다")

    def test_the_readme_status_line_never_says_the_current_build_ships_with_everything_off(self):
        """맨 위 상태 줄은 '공개된 1.0.0 은 … 꺼진 채 나갔습니다' 라는 과거 사실이고 현재형('이 버전은 … 꺼진 채 나갑니다')이 아니다 — 출하 판에서 현재형은 거짓이다."""
        line = next(item for item in read("README.md").split("\n") if item.startswith("> **상태:"))
        self.assertNotIn("꺼진 채 나갑니다", line)
        self.assertRegex(line, r"공개된 1\.0\.0 은 [^.]{0,60}꺼진 채 나갔습니다")

    def test_a_rewritten_present_tense_with_a_parenthesis_inside_is_found_too(self):
        """S2 변이 T02('스위치(소스 상수)는 모두 꺼져 있어서') — 낱말 사이에 괄호를 끼워도 같은 낡은 현재형으로 본다. 합성 문서에서 훑기 함수가 실제로 잡는지 본다."""
        probe = PresentTenseDocsTest()
        on = frozenset({"EXTERNAL_WRITE", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH"})
        for text in ("스위치(소스 상수)는 모두 꺼져 있어서 로그인하지 않고", "스위치(소스 상수)가 모두 꺼진 채 나간다", "이 빌드는 스위치는 모두 꺼져 있다"):
            with self.subTest(text=text):
                self.assertTrue(probe.scan("가짜.md", "# 제목\n" + text + "\n", on), "낡은 현재형을 못 잡았다")
        self.assertEqual(probe.scan("가짜.md", "# 제목\n업데이트 스위치(소스 상수)는 모두 꺼져 있다\n", on), [], "업데이트 스위치는 켜지 않는 것이라 맞는 말이다")


def corrupt_stage_cell(security, label, column, new):
    """진짜 SECURITY.md 단계 표에서 `label` 행의 `column` 번째 칸(0 부터: 단계·켜는 상수·이름 수·열리는 용도·화면·점검표 5·6번·지금)만 `new` 로 바꾼 글."""
    section = ds.section_after(security, ds.STAGE_HEADING)
    lines = section.split("\n")
    for index, line in enumerate(lines):
        cells = line.strip().strip("|").split("|")
        if len(cells) == 7 and cells[0].strip().startswith(label):
            cells[column] = " " + new + " "
            lines[index] = "|" + "|".join(cells) + "|"
            return security.replace(section, "\n".join(lines), 1)
    raise AssertionError(f"단계 표에 {label} 행이 없다")


class CheckersCatchWrongTablesTest(unittest.TestCase):
    """O4 · Q 2차 R2-N2 — 검사기를 끄는 변이(단계 표 검사기의 칸·배너 문장 방향·되돌리기 연습 가지 정의)는 실제 문서가 맞는 지금은 안 걸렸다(검사기에 틀린 표를 먹이는 시험이 없었다).
    진짜 문서에서 한 칸·한 문장만 틀리게 만들어 검사기에 먹이고, 어긋남을 **그 칸의 이름으로** 지목하는지 본다."""

    def test_every_checked_column_of_the_stage_table_flags_a_wrong_cell(self):
        security, on = read("docs/SECURITY.md"), real_on()
        self.assertEqual(ds.stage_table_problems(security, on), [], "시작점 — 진짜 표는 맞다")
        cases = (("O2", 1, "더하기 `BLOGGER_OAUTH_INPUT`", "켜는 상수 이름 누적"), ("O3", 1, "더하기 `NET_BLOGGER_DRAFT`·`LOCAL_OCR`", "켜는 상수 이름 누적"),
                 ("O2", 2, "4", "출하 표 이름 수"), ("O3", 2, "7", "출하 표 이름 수"), ("1.0.0", 2, "1", "출하 표 이름 수"),
                 ("O2", 3, "더하기 `blogger_oauth`", "열리는 용도 누적"), ("O1", 3, "`pages_branch`", "열리는 용도 누적"),
                 ("O2", 5, "수동 · 수동", "점검표 5·6번 칸"), ("1.0.0", 5, "수동 · 수동", "점검표 5·6번 칸"), ("O3", 5, "아직 · 아직", "점검표 5·6번 칸"))
        for label, column, value, word in cases:
            with self.subTest(label=label, column=column):
                problems = ds.stage_table_problems(corrupt_stage_cell(security, label, column, value), on)
                self.assertTrue(any(problem.startswith(label + ":") and word in problem for problem in problems), f"{label} {column}번 칸을 틀리게 해도 검사기가 지목하지 않았다: {problems}")

    def test_the_now_marker_is_checked_for_count_and_place(self):
        security, on = read("docs/SECURITY.md"), real_on()
        current = ds.STAGE_LABELS[on]
        other = next(label for label, _steps in ds.STAGE_STEPS if label != current)
        double = corrupt_stage_cell(security, other, 6, "◀")
        self.assertTrue(any("한 행에만" in problem for problem in ds.stage_table_problems(double, on)), "표식이 두 행에 있으면 지목한다")
        moved = corrupt_stage_cell(corrupt_stage_cell(security, current, 6, ""), other, 6, "◀")
        self.assertTrue(any("'지금' 표식이" in problem and other in problem for problem in ds.stage_table_problems(moved, on)), "표식이 켜진 집합과 다른 행에 있으면 지목한다")
        none = corrupt_stage_cell(security, current, 6, "")
        self.assertTrue(any("한 행에만" in problem for problem in ds.stage_table_problems(none, on)), "표식이 하나도 없으면 지목한다")

    def test_the_release_banner_check_works_in_both_directions(self):
        """변이 S06 — 배너의 닫힌 문장은 닫힌 판에서만, 열린 문장은 열린 판에서만. 한쪽 방향을 꺼도 진짜 문서가 맞는 지금은 초록이었다."""
        readme, release = read("README.md"), read("docs/RELEASE.md")

        def with_banner(opened):
            return release.replace(closed.CLOSED_BANNER, closed.OPEN_BANNER, 1) if opened else release.replace(closed.OPEN_BANNER, closed.CLOSED_BANNER, 1)

        self.assertNotEqual(with_banner(True), with_banner(False), "열린 배너와 닫힌 배너가 다른 글이다(빈 실험이 아니다)")
        ran = 0
        for label, keep in (("닫힌 판", ds.SCENARIOS["all"]), ("O1 만 열린 판", ds.SCENARIOS["o23"]), ("O2 까지 열린 판", ds.SCENARIOS["o3"])):
            if not keep <= real_on():
                continue                                                              # 지금 판보다 더 켜진 판은 되돌림 연습으로 만들 수 없다(이미 되돌린 나무 — 연습 시험과 같은 규칙)
            ran += 1
            with self.subTest(world=label):
                opened = bool(keep)
                synthetic = ds.rollback_readme(readme, keep)                          # 그 판에 맞게 고친 README — 배너만 틀리게 하려고 README 는 맞는 것을 쓴다
                self.assertEqual(ds.readme_problems(synthetic, with_banner(opened), keep), [], "그 판에 맞는 배너는 문제가 없다")
                problems = ds.readme_problems(synthetic, with_banner(not opened), keep)
                self.assertTrue(any("배너의 닫힌 문장이 판과 어긋난다" in problem for problem in problems) and any("배너의 열린 문장이 판과 어긋난다" in problem for problem in problems), f"틀린 배너({'닫힌' if opened else '열린'} 문장)를 두 방향 모두 지목해야 한다: {problems}")
        self.assertGreaterEqual(ran, 1, "'닫힌 판' 은 어느 나무에서나 돌아야 한다")

    def test_the_three_rehearsal_scenarios_keep_exactly_the_stages_their_names_say(self):
        """변이 S22 — 연습 가지 `o3`(O3 만 되돌림)가 O2 대신 O1 을 켜 두어도 연습 자체는 그 가지 안에서 맞아 초록이었다. 이름이 말하는 켜진 집합을 글자로 못박는다."""
        o1 = frozenset({"EXTERNAL_WRITE", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH"})
        o2 = o1 | frozenset({"BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH"})
        o3 = o2 | frozenset({"NET_BLOGGER_DRAFT"})
        self.assertEqual(ds.SCENARIOS, {"all": frozenset(), "o23": o1, "o3": o2}, "all = 아무것도 안 켬 · o23 = O1 만 · o3 = O1·O2")
        self.assertEqual(ds.STAGE_ON, {"1.0.0": frozenset(), "O1": o1, "O2": o2, "O3": o3}, "단계는 누적이다")
        self.assertEqual(set(ds.STAGE_ON["O3"]), set(cs.APPROVED_OPEN), "O3 은 운영자가 승인한 여섯 전부다")

    def test_the_readme_easy_word_check_flags_a_wrong_gloss_on_either_line(self):
        """변이 U17 — `readme_problems` 의 쉬운 말 견주기를 끄면 틀린 쉬운 말이 초록이었다. 켜진 줄·꺼진 줄의 쉬운 말을 하나씩 틀리게 먹여 어긋남을 그 줄 이름으로 지목하는지 본다."""
        readme, release, on = read("README.md"), read("docs/RELEASE.md"), real_on()
        self.assertEqual(ds.readme_problems(readme, release, on), [], "시작점 — 진짜 README 는 맞다")
        checked = 0
        for label in ("켜진 채 나가는 스위치", "꺼진 채 나가는 스위치"):
            line = next(item for item in readme.split("\n") if item.startswith("- " + label + ":"))
            names = ds.NAME.findall(line)
            if not names:
                continue                                                                      # 모두 되돌린 판의 켜진 줄은 '없음' 이라 쉬운 말이 없다
            wrong = line.replace(ds.GLOSS[names[0]], "엉뚱한 말", 1)
            self.assertNotEqual(wrong, line)
            problems = ds.readme_problems(readme.replace(line, wrong, 1), release, on)
            self.assertTrue(any(label in problem and "쉬운 말" in problem for problem in problems), f"'{label}' 줄의 쉬운 말이 틀려도 검사기가 지목하지 않았다: {problems}")
            checked += 1
        self.assertGreaterEqual(checked, 1, "꺼진 줄은 어느 판에서나 이름이 있다")


# 사실이 아니게 된 옛 문장 — (파일, 옛 글 조각, 왜 틀린가). 되돌린 판에서도 켠 판에서도 거짓이라 어느 나무에서나 없어야 한다(닫힌 판의 원문 문장 셋과 겹치지 않음을 확인했다).
STALE = (
    ("docs/SECURITY.md", "켜기 묶음 O1 이 Pages 올리기와 함께 켰다", "Blogger 절 표 풀이 칸 — 되돌린 판에서 값은 False 인데 '켰다' 로 남는다(S2 2R-2, 변이 U16)"),
    ("docs/BLOGGER_SETUP.md", "(이 가지는 셋을 모두 켠 모양이다)", "이 가지가 사라진 판(되돌린 판·병합 뒤)에서 거짓(S2 2R-2, 변이 U23)"),
    ("docs/ARCHITECTURE.md", "③ 어느 용도도 아직 실제 API 를 부르지 않는다", "켜기 묶음이 연 판의 Blogger 는 실제 API 를 부른다(S2 2R-3, 변이 U24)"),
    ("docs/ARCHITECTURE.md", "| Google — 한도 미확인 | 준비 중 |", "용도 표의 Blogger '준비' 칸 — 로그인이 열린 판은 호출 코드가 있다(S2 2R-3)"),
    ("README.md", "그 서비스의 접속 스위치는 꺼져 있고", "그 서비스에는 접속 스위치 자체가 없다(S2 P-4·2R-3)"),
    ("README.md", "지금은 어느 서비스도 연결 시험 기능이 없어 '준비 중' 으로 꺼져 있습니다", "로그인이 열린 판의 Blogger 는 '준비 중' 이 아니다(S2 3R-3)"),
    ("docs/SECURITY.md", "(지금 어느 용도도 호출 코드가 없다)", "로그인이 열린 판의 Blogger 에는 호출 코드가 있다(S2 3R-3)"),
    ("docs/SECURITY.md", "화면은 '연결한 폴더가 chanceblog 저장소가 아니에요' 일반 문장을 보인다", "켜기 묶음(D-955) 이후 화면은 사유 config 에 전용 문장을 말한다(S1 R3-2·S2 3R-2)"),
    ("docs/SECURITY.md", "전용 문장은 화면 글자표(`ui/`) 변경이라 이 갈래 밖이다", "그 전용 문장은 D-955 가 이미 더했다(S1 R3-2·S2 3R-2)"),
)
# 고친 글이 있어야 하는 곳 — 옛 글을 지우기만 하고 새 글을 잃어도 빨강
REPLACED = (
    ("docs/SECURITY.md", "연결 시험 함수가 없어 시험 단추는 꺼져 있다"),
    ("docs/SECURITY.md", "켜기 묶음(D-955)이 화면의 실패 알림을 사유 `config` 일 때 전용 문장"),
    ("docs/SECURITY.md", "켜기 묶음 O1(Pages 올리기)의 상수다"),
    ("docs/BLOGGER_SETUP.md", "(SECURITY.md 단계 표의 O3 이 셋을 모두 켠 모양이다)"),
    ("docs/ARCHITECTURE.md", "켜기 묶음(D-950)이 로그인·초안 저장을 연 판의 Blogger 는"),
    ("README.md", "'연결 시험' 단추는 꺼져 있습니다"),
)


class StaleSentencesAreGoneTest(unittest.TestCase):
    """O5 · S2 3R-4(변이 U16·U23·U24)·3R-3 — 2차·3차가 고친 줄글(되돌린 판에서 낡아지는 글, 켠 판에서 틀리게 읽히는 글)은 사람이 고친 채로만 남아 있었다. 옛 글 그대로 되살리면 빨개지게 하고, 고친 글이 지워지면 그것도 빨개지게 한다."""

    def test_the_old_sentences_that_became_wrong_are_not_back(self):
        for rel, fragment, why in STALE:
            with self.subTest(file=rel, fragment=fragment[:30]):
                self.assertNotIn(fragment, read(rel), f"{rel}: 옛 문장이 되살아났다 — {why}")

    def test_the_replacement_sentences_are_still_there(self):
        for rel, fragment in REPLACED:
            with self.subTest(file=rel, fragment=fragment[:30]):
                self.assertIn(fragment, read(rel), f"{rel}: 고친 문장이 없다: {fragment}")


class ReadmeDoctorLineTest(unittest.TestCase):
    def test_the_readme_doctor_line_says_it_reads_the_connected_repository_with_the_local_git_and_connects_only_with_online(self):
        """S1 W-4 — `doctor` 는 읽기만 하지만 연결한 저장소가 있으면 이 PC 의 git 으로 읽기 전용 명령(`rev-parse`·`rev-list` 등)을 부른다. 인터넷 접속은 `--online` 일 때만이다."""
        line = next(item for item in read("README.md").split("\n") if item.startswith("python -m chanceblog_desktop doctor"))
        for needle in ("읽기만 합니다", "연결한 저장소가 있으면 이 PC 의 git 으로 읽기 전용 명령만 부릅니다", "인터넷 접속은 `--online` 일 때만"):
            self.assertIn(needle, line, needle)


# 지금 상태를 말하는 문서 — 갈래 시점의 설계·시험지·점검표(UI_*.md·PERSONAL_PC_TEST*.md·V1_RELEASE_CHECKLIST.md)는 그때의 사실이라 이 훑기에서 뺀다(문서 `SECURITY.md` 필수 조건 19행이 이 범위를 밝힌다)
PRESENT_DOCS = ("README.md", "docs/SECURITY.md", "docs/ARCHITECTURE.md", "docs/MIGRATION.md", "docs/PACKAGE.md", "docs/RELEASE.md", "docs/BLOGGER_SETUP.md", "docs/TROUBLESHOOTING.md")
# (낡은 현재형 정규식, 켜져 있으면 그 문장이 거짓이 되는 상수, 표 행에도 적용하는가)
PRESENT_PATTERNS = ((r"완전히 꺼져 있", "EXTERNAL_WRITE", True), (r"이 (시험 )?버전은 [^.\n]{0,30}받지 않", "BLOGGER_OAUTH_INPUT", True), (r"EXTERNAL_WRITE_DISABLED[^.\n]{0,12} ?(로|으로) (멈춘|멈춤)", "EXTERNAL_WRITE", True),
                    (r"(?<!업데이트 )스위치(\([^)\n]{0,30}\))?(는|가) 모두 꺼진 채", "EXTERNAL_WRITE", True), (r"(?<!업데이트 )스위치(\([^)\n]{0,30}\))?(는|가) 모두 꺼져 있", "EXTERNAL_WRITE", False), (r"이 (시험 )?버전에서는[^.\n]{0,40}꺼져 있", "EXTERNAL_WRITE", False))
# 이 문장이 낡은 현재형이 아니라 **조건을 말하거나 역사를 말하거나 화면 문구를 인용**한다는 표지(같은 줄에 있으면 건너뛴다)
HISTORY = re.compile(r"1\.0\.0|그때|만들 때|정정|옛 |당시|꺼져 있으면|꺼진 판|닫혀 있으면|닫힌 판|꺼지면|스위치가 꺼진|꺼져 있는 동안|꺼진 빌드")
# 화면 문구를 인용하는 줄(오류 안내 읽는 법) — 그 문구는 그 기능이 닫힌 판에서 보이는 글이라 조건 없이 맞다
QUOTED = ("'이 버전에서는 이 기능이 꺼져 있어요'",)


class PresentTenseDocsTest(unittest.TestCase):
    """S2 N-4 — 필수 조건 19행 '낡은 현재형 문장이 남지 않음' 의 근거를 정규식 다섯과 README 넷에서 넓혔다. 켜진 판에서 거짓이 되는 현재형 낱말을 문서 여덟 곳에서 찾는다."""

    @staticmethod
    def sections(text):
        """(제목 줄, 줄 번호 → 줄) 묶음 — 제목이 '그 갈래를 만들 때' 표지를 달았거나 절 안에 '> **정정(켜기 묶음' 줄이 있으면 그 절은 역사로 본다."""
        result, current, lines = [], None, []
        for number, line in enumerate(text.split("\n"), 1):
            if line.startswith("#"):
                if current is not None:
                    result.append((current, lines))
                current, lines = line, []
            else:
                lines.append((number, line))
        if current is not None:
            result.append((current, lines))
        return result

    def scan(self, rel, text, on):
        found = []
        for heading, lines in self.sections(text):
            history_section = "그 갈래를 만들 때" in heading or any(line.startswith("> **정정(켜기 묶음") for _number, line in lines)
            for number, line in lines:
                if history_section or any(quote in line for quote in QUOTED):
                    continue
                is_table_row = line.startswith("| ")
                # 역사·조건 표지는 **같은 문장 안에** 있어야 면제다 — 줄 어딘가에 '꺼져 있으면' 이 있다고 앞 문장의 거짓까지 면제되면 안 된다(변이 R22 가 보인 틈)
                for segment in (part for cell in line.split("|") for part in re.split(r"(?<=[.!?])\s+", cell)):
                    if HISTORY.search(segment):
                        continue
                    hit = next((True for pattern, switch, in_tables in PRESENT_PATTERNS if switch in on and (in_tables or not is_table_row) and re.search(pattern, segment)), False)
                    if hit:
                        found.append(f"{rel}:{number}: {segment.strip()[:90]}")
                        break
        return found

    def test_no_document_that_describes_the_present_calls_a_switch_off_that_is_on(self):
        on = real_on()
        found = []
        for rel in PRESENT_DOCS:
            found += self.scan(rel, read(rel), on)
        self.assertEqual(found, [], "켜진 판에서 거짓이 되는 현재형 문장이 있다 — 조건을 붙이거나(꺼져 있으면…) 역사로 표시한다(그 갈래를 만들 때)")

    def test_the_scan_is_not_an_empty_one_it_catches_each_stale_pattern(self):
        on = ds.STAGE_ON["O3"]
        samples = ("외부 게시는 완전히 꺼져 있다", "이 버전은 이 칸들을 받지 않는다", "하면 `EXTERNAL_WRITE_DISABLED` 로 멈춘다", "그 갈래의 스위치는 모두 꺼진 채 나간다", "여기서는 스위치가 모두 꺼져 있다", "지금은 스위치는 모두 꺼져 있어서 아무것도 안 한다", "이 버전에서는 외부로 올리는 기능이 꺼져 있어요")
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertTrue(self.scan("synthetic.md", "# 제목\n\n" + sample, on), sample)
                self.assertFalse(self.scan("synthetic.md", "# 제목\n\n" + sample, frozenset()), "닫힌 판에서는 같은 문장이 사실이라 잡지 않는다")
        self.assertFalse(self.scan("synthetic.md", "# 제목(그 갈래를 만들 때의 사실)\n\n" + samples[0], on), "역사 절은 건너뛴다")
        self.assertFalse(self.scan("synthetic.md", "# 제목\n\n> **정정(켜기 묶음 D-950):** 닫힌 판의 설명이다.\n\n" + samples[0], on), "정정 줄이 있는 절은 건너뛴다")
        self.assertFalse(self.scan("synthetic.md", "# 제목\n\n스위치가 꺼져 있으면 이 기능은 완전히 꺼져 있다", on), "조건을 말하는 문장은 건너뛴다")

    def test_every_historic_branch_heading_carries_the_correction_marker(self):
        """S2 R-5 — '스위치는 모두 꺼진 채' 를 제목에 단 갈래 절 일곱은 '그 갈래를 만들 때' 표지를 달았다(제목만 읽어도 지금 상태로 읽히지 않는다)."""
        text = read("docs/SECURITY.md")
        headings = [line for line in text.split("\n") if line.startswith("#") and "스위치는 모두 꺼진 채" in line and "업데이트 스위치는 모두 꺼진 채" not in line]
        self.assertGreaterEqual(len(headings), 7, "갈래 절 제목 일곱이 있어야 한다(없으면 이 시험이 빈 것이다)")
        for heading in headings:
            self.assertIn("그 갈래를 만들 때", heading, heading[:70])


if __name__ == "__main__":
    unittest.main()
