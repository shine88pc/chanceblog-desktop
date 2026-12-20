"""v1.0 준비 문서 시험(V1DOCS) — 새 clone 시작 안내(`docs/MIGRATION.md` §6·README)·낡은 문장 목록(`docs/V1_RELEASE_CHECKLIST.md`)·릴리스 노트 규칙(`docs/RELEASE.md` 끝 절)·
v1.0 시험지 초안(`docs/PERSONAL_PC_TEST_V1_DRAFT.md`)·이관 노트 틀(`docs/MIGRATION_NOTES_TEMPLATE.md`)이 **사실과 어긋나지 않고 문서 규칙을 지키는지** 본다. 네트워크·키 없이 돈다.
(결정 색인과 그 생성기는 `tests/test_decision_index.py` 가 따로 지킨다.)

지키는 것:
  1) 새 문서와 새로 덧붙인 절에 물결표·웹 주소·이중 중괄호가 없고, 운영자 시험지 초안에는 개발 도구 낱말이 없고, 상대 링크가 실제 파일을 가리키고, README 문서 표에 새 문서가 한 줄씩 있다.
  2) 새 clone 안내가 적은 명령·옵션·파일이 실제 소스에 있다(`--sample`·`--data-dir`·`--check`·`--list`·`--selftest`·`--out-dir`·`--skip-scan`·`--allow-missing-gate`·잠금 파일의 두 줄·도구 표의 파일), 앱 코드가 쓰는 바깥 패키지는 PySide6 하나뿐이다.
  3) 낡은 문장 표가 스스로 맞다 — 줄 모양·번호·상태 낱말·담당 이름이 틀리지 않고, 파일이 있고, `대기`·`고치지 않음` 행의 찾는 조각이 그 파일에 지금도 있고 `고침` 행의 조각은 없으며, 같이 볼 시험 모듈이 실제로 있다.
  4) 릴리스 노트 규칙의 참고 구현(절 고르기)이 실제 CHANGELOG 의 모든 머리 줄을 읽을 수 있고 규칙대로 거절한다. 규칙이 '아직 없다' 고 쓴 스크립트는 정말 없다(생기면 문서를 고치게 한다).
  5) 시험지 초안이 단계·체크 칸·보고 표를 갖추고, 앱 화면 글자와 같은 단추 이름을 부르고, 가짜 키만 쓰고, 승인 전 두 단계를 승인 뒤에만 하라고 적는다.
  6) 이관 노트 틀의 사실이 코드와 같다 — 구조 번호(글 보관함·주제 엔진 보관함)·오류 이름·백업이 담는/담지 않는 파일. 7) 만든 이관 노트(`docs/MIGRATION_NOTES.md`)의 맨 위 절이 틀을 지키고 변경 이력·코드와 같은 사실이다. 8) 실제 변경 이력의 맨 위 절이 정식·후보 버전이면 릴리스 노트 모양 검사(`release_chain.notes_problems`)를 통과한다.

병합 때 빨개질 수 있는 곳(재작업 — 검증 Q R5) — 정당한 변경이면 시험을 약하게 하지 말고 아래 짝을 함께 고친다:
  · 화면 글자·연결 용도 이름을 바꾼 갈래(GUI·NET·BLOGGER) → 시험지 초안(PERSONAL_PC_TEST_V1_DRAFT.md)의 같은 글자(PersonalPcTestDraftTest 의 화면 글자 시험).
  · 잠금 파일·빌드 옵션·시험 조각 수·도구 이름을 바꾼 갈래(INSTALLER·RELEASE) → MIGRATION §6·README 새 PC 절(NewCloneGuideTest — 값은 잠금 파일·ci.yml·소스에서 읽어 견주므로 안내만 같게 고치면 된다).
  · 구조 번호(판)를 올리거나 백업 구성을 바꾼 갈래(UPDATE 등) → 이관 노트 틀 §5 표(MigrationNotesTemplateTest — 표와 코드의 견줌).
  · 점검표의 '대기' 행 문장을 고친 갈래 → 그 행을 '고침' 으로(ChecklistTest), VERSION 을 올리는 DOCS(b) → B01 을 '고침' 으로(버전 사실 시험은 B01 이 '고침' 이면 건너뛴다).
  · 릴리스 워크플로·본문 스크립트·종합 점검 스크립트를 만든 갈래(RELEASE·FINAL) → RELEASE.md 새 절의 표와 '아직 없다' 문장(ReleaseNotesRuleTest).
  · 결정 행을 더한 모든 갈래 → python scripts/gen_decision_index.py 로 색인을 다시 만든다(test_decision_index 의 최신 시험).
"""
import ast
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import store as content_store  # noqa: E402
from chanceblog_desktop.errors import CATALOG  # noqa: E402
from chanceblog_desktop.security import shape  # noqa: E402
from chanceblog_desktop.service import backup_flow, connections  # noqa: E402
from chanceblog_desktop.topicdb import store as topic_store  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

TILDE = chr(0x7E)
DOUBLE_OPEN, DOUBLE_CLOSE = "{" * 2, "}" * 2
URL = re.compile(r"(?i)(https?|ftp)://|www[.]")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
DEV_WORDS = ("python", "pip ", "git ", "PyInstaller", "pyinstaller", "venv")          # 운영자 시험지는 개발 도구 낱말을 쓰지 않는다(test_packaging_docs 와 같은 규칙)

NEW_DOCS = ("docs/DECISIONS_INDEX.md", "docs/V1_RELEASE_CHECKLIST.md", "docs/PERSONAL_PC_TEST_V1_DRAFT.md", "docs/MIGRATION_NOTES_TEMPLATE.md", "docs/MIGRATION_NOTES.md")


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


NEXT_SECTION = chr(10) + "## "                            # 다음 `## ` 절의 머리(앞 줄바꿈 포함)


def part(text, start, end=None):
    """`start` 로 시작하는 줄부터 `end` 로 시작하는 다음 줄 앞(또는 끝)까지. 없으면 시험이 실패한다.
    `end` 가 NEXT_SECTION 이면 다음 `## ` 절 앞까지이고 그런 절이 없으면 문서 끝까지다 — 이 묶음이 끝에 덧붙인 절을 읽을 때 쓴다(다른 갈래가 그 뒤에 새 절을 덧붙여도 그 글은 읽지 않는다)."""
    first = text.index(start)
    if end == NEXT_SECTION:
        lines = text[first:].split(chr(10))
        fenced = False
        for index, line in enumerate(lines):
            if line.lstrip().startswith("```"):                     # 코드 블록 안의 `## ` 줄(틀의 예)은 절의 머리가 아니다
                fenced = not fenced
            elif index > 0 and not fenced and line.startswith("## "):
                return chr(10).join(lines[:index]) + chr(10)
        return text[first:]
    last = text.index(end, first + len(start)) if end else len(text)
    return text[first:last]


def clean(testcase, text, name=""):
    testcase.assertNotIn(TILDE, text, f"{name}: 물결표")
    testcase.assertIsNone(URL.search(text), f"{name}: 웹 주소")
    testcase.assertNotIn(DOUBLE_OPEN, text, f"{name}: 이중 중괄호")
    testcase.assertNotIn(DOUBLE_CLOSE, text, f"{name}: 이중 중괄호")


class HygieneTest(unittest.TestCase):
    ADDED = {
        "README.md 새 PC 절": ("README.md", "## 새 PC 에서 처음부터 — 개발자 시작 순서", NEXT_SECTION),
        "MIGRATION.md §6": ("docs/MIGRATION.md", "## 6. 새 clone 에서 처음부터", NEXT_SECTION),
        "RELEASE.md 릴리스 노트 규칙": ("docs/RELEASE.md", "## 릴리스 노트 규칙", NEXT_SECTION),
    }

    def test_the_new_documents_and_the_added_sections_have_no_tilde_no_web_address_and_no_double_braces(self):
        for rel in NEW_DOCS:
            clean(self, read(rel), rel)
        for label, (rel, start, end) in self.ADDED.items():
            clean(self, part(read(rel), start, end), label)

    def test_relative_links_in_the_new_documents_and_sections_point_at_real_files(self):
        sources = [(rel, read(rel)) for rel in NEW_DOCS] + [(label, part(read(rel), start, end)) for label, (rel, start, end) in self.ADDED.items()]
        base = {label: ROOT / Path(rel).parent for label, (rel, _s, _e) in self.ADDED.items()}
        for name, text in sources:
            folder = base.get(name, ROOT / Path(name).parent)
            for target in LINK.findall(text):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                    continue
                with self.subTest(source=name, link=target):
                    self.assertTrue((folder / target.split("#", 1)[0]).resolve().exists())

    def test_the_readme_documents_table_has_one_well_formed_row_for_each_new_document(self):
        rows = read("README.md").splitlines()
        for rel in NEW_DOCS:
            found = [line for line in rows if f"]({rel})" in line and line.startswith("| ")]
            with self.subTest(doc=rel):
                self.assertEqual(len(found), 1)
                self.assertTrue(found[0].rstrip().endswith("|") and found[0].count(" | ") == 1, found[0])
                self.assertTrue((ROOT / rel).is_file())

    def test_the_operator_sheet_draft_uses_no_developer_tool_words(self):
        text = read("docs/PERSONAL_PC_TEST_V1_DRAFT.md")
        for word in DEV_WORDS:
            self.assertNotIn(word, text, word)
        text = read("docs/MIGRATION_NOTES_TEMPLATE.md")
        for word in DEV_WORDS:
            self.assertNotIn(word, text, word)


class NewCloneGuideTest(unittest.TestCase):
    def setUp(self):
        self.guide = part(read("docs/MIGRATION.md"), "## 6. 새 clone 에서 처음부터", NEXT_SECTION)

    def test_the_guide_has_the_five_subsections_and_says_honestly_what_was_not_checked(self):
        for heading in ("### 6-1. 준비물", "### 6-2. 순서", "### 6-3. 지금 상태", "### 6-4. 도구 표", "### 6-5. 막혔을 때"):
            self.assertIn(heading, self.guide, heading)
        for needle in ("이 절을 어떻게 확인했나", "PYTHONPATH", "저장소 **밖**"):               # 확인 상태의 문장 자체('아직 없다'·'확인 못 함')는 점검표 A15·A16 이 고칠 때 바뀌므로 못박지 않는다
            self.assertIn(needle, self.guide, needle)

    def test_every_command_and_option_the_guide_names_exists_in_the_sources(self):
        launcher = read("src/chanceblog_desktop/ui/launcher.py")
        build = read("packaging/build_package.py")
        for option in ("--sample", "--data-dir"):
            self.assertIn(option, launcher)
            self.assertIn(option, self.guide)
        for option in ("--out-dir", "--skip-scan", "--allow-missing-gate"):
            self.assertIn(f'"{option}"', build)
            self.assertIn(option, self.guide)
        self.assertIn("--check", read("scripts/sync_errors.py"))
        self.assertIn("--check", read("scripts/sync_core.py"))
        self.assertIn("--list", read("scripts/ci_shard.py"))
        self.assertIn("--selftest", read("packaging/gui_entry.py"))
        for rel in ("scripts/ci_shard.py", "scripts/sync_errors.py", "scripts/sync_core.py", "scripts/gen_decision_index.py", "scripts/ui_capture.py", "scripts/ui_gallery.py",
                    "scripts/ui_image_check.py", "scripts/ui_bench.py", "scripts/ui_offscreen.py", "packaging/build_package.py", "packaging/gui_entry.py", "packaging/requirements-package.txt"):
            with self.subTest(file=rel):
                self.assertTrue((ROOT / rel).is_file())
                self.assertIn(Path(rel).name, self.guide, "도구 표나 순서에 이 파일 이름이 있어야 한다")

    def test_every_option_word_in_the_guide_and_the_readme_summary_is_a_real_option_of_this_repository_or_of_a_named_outside_tool(self):
        sources = "".join(read(rel) for rel in ("src/chanceblog_desktop/ui/launcher.py", "packaging/build_package.py", "scripts/ci_shard.py", "scripts/sync_errors.py", "scripts/sync_core.py",
                                                  "packaging/gui_entry.py", "scripts/gen_decision_index.py"))
        known = set(re.findall(r'"(--[a-z][a-z-]+)"', sources))
        outside = {"--help", "--require-hashes", "--dry-run", "--short"}          # 이 저장소의 도구가 아니라 pip·git 의 옵션이거나 모든 명령의 도움말
        readme = part(read("README.md"), "## 새 PC 에서 처음부터 — 개발자 시작 순서", NEXT_SECTION)
        for name, text in (("MIGRATION §6", self.guide), ("README 새 PC 절", readme)):
            used = set(re.findall(r"--[a-z][a-z-]+", text))
            self.assertEqual(used - known - outside, set(), f"{name}: 소스에 없는 옵션 이름 — 오타이거나 옵션이 바뀌었다")
        self.assertTrue({"--sample", "--data-dir", "--check", "--list", "--selftest", "--out-dir", "--skip-scan", "--allow-missing-gate"} <= known)

    def test_the_lock_file_has_the_two_runtime_lines_the_guide_names(self):
        lock = read("packaging/requirements-package.txt")
        for package in ("PySide6_Essentials", "shiboken6"):                    # 재작업(검증 Q R5): 버전 숫자를 이 시험에 적지 않고 잠금 파일에서 읽어 안내와 견준다 — 잠금을 올리는 갈래(INSTALLER)가 안내(MIGRATION §6)만 같은 버전으로 고치면 초록이다
            found = re.findall(rf"(?m)^{package}==(\S+)\s*$", lock)
            self.assertEqual(len(found), 1, f"잠금 파일에 {package}== 줄이 정확히 하나여야 한다")
            self.assertIn(f"{package} {found[0]}", self.guide, f"안내가 잠금 파일의 {package} 버전({found[0]})을 그대로 적는다 — 잠금을 올린 갈래(INSTALLER)는 MIGRATION §6 의 같은 버전도 함께 고친다")
        self.assertFalse((ROOT / "requirements-dev.txt").exists(), "가이드가 '없다' 고 적은 파일이 생겼다 — 안내를 고친다(INSTALLER 갈래가 만들었다면 MIGRATION §6·README 새 PC 절)")
        self.assertIn("`requirements-dev.txt` 가 **없다**", self.guide)

    def test_the_only_outside_package_the_app_code_imports_is_pyside6(self):
        std = set(sys.stdlib_module_names)
        local = {"chanceblog_desktop", "pipeline"}
        found = set()
        for path in (ROOT / "src").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module.split(".")[0]]
                else:
                    continue
                found |= {name for name in names if name not in std and name not in local}
        self.assertEqual(found, {"PySide6"}, "앱 코드가 쓰는 바깥 패키지가 달라졌다 — 새 의존성은 T3 이다. 안내(README·MIGRATION §6)도 함께 고친다")
        self.assertIn("앱 코드가 쓰는 바깥 패키지는 PySide6 하나뿐", self.guide)

    def test_the_readme_summary_runs_the_same_steps_as_the_guide(self):
        readme = part(read("README.md"), "## 새 PC 에서 처음부터 — 개발자 시작 순서", NEXT_SECTION)
        for command in ("git clone", "python -m venv ..\\chanceblog-venv", "-m pip install -r packaging/requirements-package.txt", "chanceblog_desktop --help", "scripts/ci_shard.py 1 3",
                        "chanceblog_desktop gui --sample", "packaging/build_package.py"):
            self.assertIn(command, readme, command)
        self.assertIn("docs/MIGRATION.md", readme)

    def test_the_guide_states_no_counts_that_go_stale_and_names_the_places_that_really_hold_the_basic_command(self):
        """재작업(검증 S 참고-4·참고-7·참고-8, Q I3) — 시험 개수·조각별 파일 수는 시험이 늘면 낡아 안내에 적지 않고, 기본 시험 명령의 출처는 그 명령이 실제로 있는 곳이며, gui 는 --help 목록에 없다."""
        self.assertIsNone(re.search(r"\d{1,3},\d{3}\s*개", self.guide), "시험 개수는 시험이 늘면 낡는다 — 안내에 적지 않는다")
        self.assertNotIn("104·106·111", self.guide)
        self.assertIn("(`README.md` 의 '개발 방식' 절과 위 §2 의 'AI 가 하는 일' 4번에 적힌 기본 명령)", self.guide)
        command = "python -m unittest discover -s tests"
        self.assertIn(command, part(read("README.md"), "## 개발 방식", NEXT_SECTION))
        self.assertIn(command, part(read("docs/MIGRATION.md"), "## 2. 새 PC 준비 순서", NEXT_SECTION))
        self.assertIn("`gui` 는 이 목록에 나오지 않는다", self.guide)
        self.assertIn('sys.argv[1] == "gui"', read("src/chanceblog_desktop/__main__.py"))
        self.assertNotIn('"gui"', read("src/chanceblog_desktop/service/cli.py"), "gui 가 명령 목록(--help)에 들어갔다 — 안내의 '목록에 나오지 않는다' 를 고친다")

    @staticmethod
    def command_lines(text):
        """```text 코드 블록 안의 줄 — 빈 줄은 빼고 줄 끝의 '  # 설명' 은 뗀다."""
        lines, fenced = [], False
        for line in text.splitlines():
            if line.strip().startswith("```"):
                fenced = not fenced
            elif fenced and line.strip():
                lines.append(re.sub(r"\s+#\s.*$", "", line.strip()))
        return lines

    def test_every_command_line_names_real_files_a_real_shard_one_python_path_and_the_repository_folder(self):
        """재작업(검증 Q R1) — 새 clone 안내는 1번 완료 기준의 핵심 산출물인데 명령 줄의 오타(조각 번호 `2 4`·잠금 파일 이름·`PYTHONPATH` 값·`cd` 폴더 이름)가 모두 초록이었다(변이 QD04–QD07).
        코드 블록의 모든 줄에서 `scripts/`·`packaging/` 경로와 `-r` 대상이 실제 파일이고, 시험 조각 번호·조각 수가 CI 의 칸 목록(`ci.yml` 의 shard)과 같고, `PYTHONPATH` 아래에 앱 패키지가 있고,
        가상환경 경로가 한 이름으로 이어지고, `cd` 폴더 이름이 저장소 이름(`packaging/make_manifest.py` 의 REPOSITORY)과 같다. 다른 갈래가 CI 조각 수나 도구 이름을 바꾸면
        INSTALLER·RELEASE 갈래가 이 안내(MIGRATION §6·README 새 PC 절)도 함께 고친다 — 아래 실패 글이 어느 줄인지 알려 준다."""
        readme = part(read("README.md"), "## 새 PC 에서 처음부터 — 개발자 시작 순서", NEXT_SECTION)
        shards = [int(number) for number in re.search(r"shard: \[([0-9, ]+)\]", read(".github/workflows/ci.yml")).group(1).split(",")]
        repo_name = re.search(r'REPOSITORY = "[^/"]+/([^"]+)"', read("packaging/make_manifest.py")).group(1)
        by_name = {path.name: path for folder in ("scripts", "packaging") for path in (ROOT / folder).glob("*.py")}
        backslash = chr(92)
        for name, text in (("MIGRATION §6", self.guide), ("README 새 PC 절", readme)):
            lines = self.command_lines(text)
            self.assertGreaterEqual(len(lines), 6, f"{name}: 코드 블록의 명령 줄이 줄었다")
            venvs = {match for line in lines for match in re.findall(r"-m venv (\S+)", line)}
            self.assertEqual(len(venvs), 1, f"{name}: 가상환경 만드는 줄이 하나여야 한다")
            venv = venvs.pop()
            self.assertTrue(any(line.startswith("cd ") for line in lines), f"{name}: cd 줄이 없다")
            for line in lines:
                with self.subTest(source=name, line=line[:70]):
                    for path in re.findall(r"(?<![\w.-])((?:scripts|packaging)/[\w.-]+)", line):
                        self.assertTrue((ROOT / path).is_file(), f"{name}: 없는 파일 {path} — 도구 이름이 바뀌었으면 안내를 고친다(INSTALLER·RELEASE)")
                    for target in re.findall(r"\s-r (\S+)", line):
                        self.assertTrue((ROOT / target).is_file(), f"{name}: 없는 잠금 파일 {target}")
                    for value in re.findall(r'PYTHONPATH = "([^"]*)"', line):
                        self.assertTrue((ROOT / value / "chanceblog_desktop" / "__main__.py").is_file(), f"{name}: PYTHONPATH 값 {value!r} 아래에 앱 패키지가 없다")
                    if "-m chanceblog_desktop" in line:
                        self.assertTrue((ROOT / "src" / "chanceblog_desktop" / "__main__.py").is_file())
                    if "Scripts" in line:
                        self.assertTrue(line.startswith(venv + backslash + "Scripts" + backslash + "python "), f"{name}: 가상환경 경로가 {venv!r} 로 이어지지 않는다")
                    for folder in re.findall(r"^cd (\S+)$", line):
                        self.assertEqual(folder, repo_name, f"{name}: cd 폴더 이름이 저장소 이름과 다르다")
            for number, count in re.findall(r"ci_shard\.py (\d+) (\d+)", text):
                self.assertEqual(int(count), len(shards), f"{name}: 시험 조각 수가 CI 의 칸 목록(shard: {shards})과 다르다")
                self.assertIn(int(number), shards, f"{name}: 시험 조각 번호 {number} 는 CI 의 칸 목록 {shards} 에 없다")
            for test_file in re.findall(r'-p "(test_\w+\.py)"', text):
                self.assertTrue((ROOT / "tests" / test_file).is_file(), f"{name}: 없는 시험 파일 {test_file}")
            for span in lines + re.findall(r"`([^`\n]+)`", text):                 # 코드 블록의 줄과 글 속 백틱 토막 — 옵션을 그 줄이 부르는 도구의 소스와 하나씩 견준다(검증 Q I5: 여러 소스의 합집합이면 한 파일에서 이름이 바뀌어도 통과했다)
                options = [option for option in re.findall(r"(?<![\w-])(--[a-z][a-z-]+)", span) if option != "--help"]
                tools = [by_name[found] for found in re.findall(r"([\w-]+\.py)(?![\w])", span) if found in by_name]
                if "-m chanceblog_desktop gui" in span:
                    tools.append(ROOT / "src" / "chanceblog_desktop" / "ui" / "launcher.py")
                for option in options if tools else ():
                    self.assertTrue(any(f'"{option}"' in tool.read_text(encoding="utf-8") for tool in tools), f"{name}: {span[:60]!r} 의 옵션 {option} 을 {', '.join(tool.name for tool in tools)} 가 모른다")
        listed = {int(number) for number, _count in re.findall(r"ci_shard\.py (\d+) (\d+)\s*$", self.guide, flags=re.M)}
        self.assertEqual(listed, set(shards), "MIGRATION §6 의 시험 줄이 CI 조각을 하나도 빠뜨리지 않는다")


class ChecklistTest(unittest.TestCase):
    ROW = re.compile(r"^\| ([A-F]\d\d) \| `([^`:]+):(\d+)` \| `([^`]+)` \| (.+) \| ([^|]+) \| ([^|]+) \| (대기|고침|고치지 않음) \|$")
    OWNERS = {"DOCS(b)", "FINAL", "GUI", "NET", "PUBPR", "BLOGGER", "UPDATE", "INSTALLER", "RELEASE", "총괄", "—"}
    GROUPS = {"A": "### 2-1.", "B": "### 2-2.", "C": "### 2-3.", "D": "### 2-4.", "E": "### 2-5.", "F": "### 2-6."}

    @classmethod
    def setUpClass(cls):
        cls.text = read("docs/V1_RELEASE_CHECKLIST.md")
        cls.rows = []
        for number, line in enumerate(cls.text.splitlines(), 1):
            if re.match(r"^\| [A-F]\d\d \|", line):
                match = cls.ROW.match(line)
                if not match:
                    raise AssertionError(f"점검표 {number}번째 줄의 모양이 틀렸다(8칸: 번호·파일:줄·찾는 조각·바꿀 문장·같이 볼 시험·담당·상태): {line[:80]!r}")
                cls.rows.append((number, *match.groups()))

    def test_the_table_has_the_six_groups_with_numbered_rows_in_order(self):
        self.assertGreaterEqual(len(self.rows), 59, "행을 지우지 않는다 — 고친 행은 '고침' 으로 바꾼다(재작업: 하한을 40 에서 지금 값 59 로 올렸다 — 검증 Q R2, 마지막 행을 지워도 번호 연속은 그대로라 초록이었다)")
        ids = [row[1] for row in self.rows]
        self.assertEqual(len(ids), len(set(ids)), "번호가 겹친다")
        for letter, heading in self.GROUPS.items():
            mine = [row for row in self.rows if row[1][0] == letter]
            self.assertGreaterEqual(len(mine), 3, letter)
            self.assertEqual([row[1] for row in mine], [f"{letter}{n:02d}" for n in range(1, len(mine) + 1)], f"{letter} 번호는 01 부터 빈틈없이")
            section = part(self.text, heading, "\n### " if letter != "F" else "\n## 3.")
            for row in mine:
                self.assertIn(f"| {row[1]} |", section, f"{row[1]} 는 {heading} 절 안에 있어야 한다")

    def test_every_row_points_at_a_real_file_and_its_fragment_matches_the_status(self):
        for number, label, rel, line_no, fragment, _draft, _tests, _owner, status in self.rows:
            with self.subTest(row=label):
                path = ROOT / rel
                self.assertTrue(path.is_file(), f"{label}: 파일이 없다 {rel}")
                self.assertGreaterEqual(int(line_no), 1)
                body = path.read_text(encoding="utf-8")
                if status == "고침":
                    self.assertNotIn(fragment, body, f"{label}: '고침' 인데 조각이 {rel} 에 아직 있다")
                else:
                    self.assertIn(fragment, body, f"{label}: 조각이 {rel} 에서 사라졌다 — 그 문장을 고쳤다면 이 표의 {label} 상태를 '고침' 으로 바꾼다(그 뒤 조각은 없어야 한다)")

    def test_the_status_words_the_owners_and_the_test_modules_are_real(self):
        for _number, label, _rel, _line, _fragment, _draft, tests, owner, status in self.rows:
            with self.subTest(row=label):
                self.assertIn(status, ("대기", "고침", "고치지 않음"))
                for name in re.findall(r"[·\s(]*test_[a-z0-9_]+", tests):
                    module = name.strip(" ·(")
                    self.assertTrue((ROOT / "tests" / f"{module}.py").is_file(), f"{label}: 같이 볼 시험 {module} 이 없다")
                for name in owner.strip().split("·"):
                    self.assertIn(name.strip(), self.OWNERS, f"{label}: 담당 이름 {name!r}")
        for _number, label, _rel, _line, _fragment, draft, _tests, _owner, status in self.rows:
            if status == "고치지 않음":
                self.assertTrue(any(word in draft for word in ("고치지 않는다", "고치지 않는", "그대로 둔다", "고치지 않음")), f"{label}: 고치지 않는 이유가 적혀야 한다")

    def test_the_non_sentence_table_lists_ten_checks_and_names_a_tool_that_does_not_exist_yet_honestly(self):
        table = part(self.text, "## 3. 문장이 아닌 점검", "## 4.")
        rows = re.findall(r"(?m)^\| (G\d\d) \| (.+) \| (.+) \| (.+) \|$", table)
        self.assertEqual([row[0] for row in rows], [f"G{n:02d}" for n in range(1, 11)])
        exists = (ROOT / "scripts" / "release_check.py").exists()
        says_missing = "`scripts/release_check.py` — 아직 없다" in self.text
        self.assertEqual(exists, not says_missing, "scripts/release_check.py 가 생겼거나 없어졌는데 점검표의 '아직 없다' 문장이 그대로다")

    def test_row_a12_names_no_test_that_does_not_pin_it_and_row_d10_demands_a_one_to_one_comparison_with_the_old_sheet(self):
        """재작업(검증 S 참고-2·참고-5) — A12 의 '같이 볼 시험' 은 그 문장을 못박는 시험이 없어 '—', D10 은 기존 시험지를 새 시험지로 바꾸기 전에 항목을 1:1 로 맞춘 대조표를 요구한다."""
        by_id = {row[1]: row for row in self.rows}
        self.assertEqual(by_id["A12"][6], "—", "A12 의 문장을 못박는 시험이 생겼다면 그 모듈 이름을 적는다")
        self.assertIn("1:1 로 맞춘 대조표", by_id["D10"][5])

    def test_the_commands_in_the_non_sentence_table_name_real_scripts_and_real_options(self):
        """재작업(검증 Q R2 — QD03: G05 의 `--check` 를 `--chek` 로 틀려도 초록이었다) — 3번 표의 백틱 명령은 실제 스크립트와 그 스크립트가 아는 옵션이다."""
        table = part(self.text, "## 3. 문장이 아닌 점검", "## 4.")
        rows = {row[0]: row for row in re.findall(r"(?m)^\| (G\d\d) \| (.+) \| (.+) \| (.+) \|$", table)}
        found = []
        for label, row in rows.items():
            for command in re.findall(r"`(python [^`]+)`", " ".join(row)):
                words = command.split()
                with self.subTest(row=label, command=command):
                    script = ROOT / words[1]
                    self.assertTrue(script.is_file(), f"{label}: 없는 스크립트 {words[1]}")
                    source = script.read_text(encoding="utf-8")
                    for option in words[2:]:
                        self.assertTrue(option.startswith("--"), f"{label}: 옵션이 아닌 낱말 {option}")
                        self.assertIn(f'"{option}"', source, f"{label}: {words[1]} 가 모르는 옵션 {option}")
                found.append(command)
        self.assertGreaterEqual(len(found), 3, "3번 표의 python 명령은 지금 G05 한 개와 G06 두 개다(FINAL 갈래가 명령을 더하는 것은 괜찮고, 줄면 점검이 사라진 것이다)")
        self.assertTrue((ROOT / "src" / "chanceblog_desktop" / "security" / "scan.py").is_file(), "G04 가 훑는다는 security/scan.py 가 없다")
        self.assertIn("`security/scan.py`", rows["G04"][2])

    def test_the_version_facts_the_checklist_relies_on_are_true(self):
        b01_status = next(row[-1] for row in self.rows if row[1] == "B01")
        if b01_status == "대기":                           # 재작업(검증 Q R5): 1.0.0 으로 올리기 전의 사실만 지킨다 — DOCS(b) 가 B01 을 '고침' 으로 바꾸면 건너뛴다('고침' 행은 조각이 없어야 한다는 시험이 대신 지킨다)
            self.assertIn("preview", read("VERSION"), "VERSION 이 미리보기 버전이 아니게 됐다 — 점검표 B01 을 '고침' 으로")
            packaging_support = read("tests/packaging_support.py")
            self.assertIn('VERSION = "0.1.0-preview.1"', packaging_support, "B01 이 말한 시험 상수가 달라졌다")
        changelog_head = re.search(r"^## \[([^\]]+)\]", read("CHANGELOG.md"), re.M).group(1)
        self.assertEqual(changelog_head, read("VERSION").strip())


def release_section(changelog, version):
    """CHANGELOG 글에서 `version` 의 절을 (머리 줄, 본문)으로 돌려준다 — `docs/RELEASE.md` 의 '릴리스 노트 규칙' 3 의 1·2 를 글자 그대로 옮긴 참고 구현이다(릴리스 갈래가 `scripts/` 로 옮긴다).
    머리 줄은 `## [버전] — YYYY-MM-DD` 이고(옛 절은 뒤에 괄호 설명이 붙는다) 같은 버전이 정확히 하나여야 하며, 절은 다음 `## [` 줄 앞까지다. 본문은 머리 줄을 뺀 글의 앞뒤 빈 줄을 지운 것이다."""
    heading = re.compile(r"^## \[([^\]]+)\] — (\d{4}-\d{2}-\d{2})(?: \(.+\))?$")
    lines = changelog.replace("\r\n", "\n").split("\n")
    heads = [index for index, line in enumerate(lines) if heading.match(line) and heading.match(line).group(1) == version]
    if len(heads) != 1:
        raise ValueError(f"머리 줄이 정확히 하나여야 한다(버전 {version}, 찾은 수 {len(heads)})")
    start = heads[0]
    end = next((index for index in range(start + 1, len(lines)) if lines[index].startswith("## [")), len(lines))
    return lines[start], "\n".join(lines[start + 1:end]).strip("\n")


SAMPLE_CHANGELOG = """# 변경 이력

## [1.0.0-rc.1] — 2026-12-01

### 요약
- 다음 후보.

## [1.0.0] — 2026-12-10

### 요약
- 첫 정식 판.

### 자세히
- 둘째 줄.

## [0.9.0] — 2026-11-30 (옛 모양의 괄호 설명)

- 옛 절이다.

## [0.8.0] 날짜가 없는 머리 줄

- 읽지 않는다.

## [0.7.0] — 2026-10-01

## [0.7.0] — 2026-10-02
"""


class ReleaseNotesRuleTest(unittest.TestCase):
    def setUp(self):
        self.rule = part(read("docs/RELEASE.md"), "## 릴리스 노트 규칙", NEXT_SECTION)

    def test_the_reference_implementation_picks_the_section_the_rule_describes(self):
        head, body = release_section(SAMPLE_CHANGELOG, "1.0.0")
        self.assertEqual(head, "## [1.0.0] — 2026-12-10")
        self.assertEqual(body, "### 요약\n- 첫 정식 판.\n\n### 자세히\n- 둘째 줄.", "머리 줄을 빼고 앞뒤 빈 줄을 지운다 — 소제목(###)에서는 끝나지 않는다")
        self.assertEqual(release_section(SAMPLE_CHANGELOG, "1.0.0-rc.1")[1], "### 요약\n- 다음 후보.", "시험판 이름은 1.0.0 과 따로다")
        self.assertEqual(release_section(SAMPLE_CHANGELOG, "0.9.0")[1], "- 옛 절이다.", "옛 모양(괄호 설명)도 읽는다")
        self.assertEqual(release_section(SAMPLE_CHANGELOG.replace("\n", "\r\n"), "1.0.0")[0], "## [1.0.0] — 2026-12-10", "줄 끝이 CRLF 여도 같다")

    def test_the_reference_implementation_refuses_missing_duplicate_and_dateless_headings(self):
        for version in ("9.9.9", "0.8.0", "0.7.0"):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    release_section(SAMPLE_CHANGELOG, version)
        self.assertEqual(release_section("## [1.0.0] — 2026-12-10\n", "1.0.0")[1], "", "내용이 빈 절도 하나로 읽힌다(모양 검사가 따로 거절한다)")

    def test_every_heading_of_the_real_changelog_can_be_read_by_the_rule_and_the_top_one_by_version(self):
        changelog = read("CHANGELOG.md")
        headings = [line for line in changelog.splitlines() if line.startswith("## [")]
        self.assertGreaterEqual(len(headings), 2)
        readable = re.compile(r"^## \[[^\]]+\] — \d{4}-\d{2}-\d{2}(?: \(.+\))?$")
        for line in headings:
            self.assertRegex(line, readable, "릴리스 노트 규칙이 읽지 못하는 머리 줄이 생겼다")
        head, body = release_section(changelog, read("VERSION").strip())
        self.assertTrue(head.startswith(f"## [{read('VERSION').strip()}] — "))
        self.assertGreater(len(body), 0)

    def test_the_section_states_the_rule_and_marks_every_outside_tool_fact_as_needing_confirmation(self):
        for needle in ("정본은 `CHANGELOG.md` 의 `## [X.Y.Z] — 날짜` 절이다", "### 요약", "### 자세히", "### 이관 노트", "20,000자", "정확히 하나", "**20,000자 이하**", "다음 `## [` 줄 앞까지",
                       "글자 그대로 같아야 한다", "초안 릴리스", "Publish release", "`vX.Y.Z`", "확인 C", "MIGRATION_NOTES_TEMPLATE.md", "V1_RELEASE_CHECKLIST.md"):
            self.assertIn(needle, self.rule, needle)
        self.assertIn("| `VERSION` = `CHANGELOG.md` 맨 위 절의 버전 |", self.rule)

    def test_the_second_sentence_of_the_rule_and_the_draft_only_step_are_pinned(self):
        """재작업(검증 Q R3 — QD09 '손으로 써도 된다'·QD08B '`--publish` 를 쓴다' 로 뒤집어도 초록이었다) — 정본은 CHANGELOG 이고 Release 본문은 만들어 내는 글이며, 공개는 운영자가 직접 하고 고칠 것은 CHANGELOG 를 고친다."""
        first = part(self.rule, "### 1.", "### 2.")
        self.assertIn("Release 본문은 그 절에서 **만들어 내는 글**이고 GitHub 화면에서 손으로 쓰거나 고치지 않는다", first)
        fourth = part(self.rule, "4. **초안으로만**", "### 4.")
        for needle in ("초안 릴리스로 올리고 운영자가 `Publish release` 를 누른다(`--publish` 를 쓰지 않는다)", "**고칠 것이 있으면 Release 화면이 아니라 CHANGELOG 를 고친 새 커밋으로** 다시 만든다"):
            self.assertIn(needle, fourth, needle)
        self.assertEqual(self.rule.count("(`--publish` 를 쓰지 않는다)"), 1, "새 절에 공개 호출을 금지하는 괄호 문장이 하나 있다")

    def test_every_line_that_states_an_outside_tool_fact_says_it_is_not_confirmed(self):
        keywords = ("본문 한도", "본문 길이 한도", "--notes-file", "태그 생성 시점", "불변 릴리스", "자동 생성")
        lines = [line for line in self.rule.splitlines() if any(word in line for word in keywords)]
        self.assertGreaterEqual(len(lines), 5)
        for line in lines:
            self.assertTrue("확인 필요" in line or "원문 대조 필요" in line, f"바깥 도구의 사실을 확인 필요 표시 없이 적었다: {line[:60]}")

    def test_the_four_things_that_must_match_are_either_tested_today_or_marked_as_missing(self):
        table = part(self.rule, "### 4. 같아야 하는 것들", "### 5.")
        rows = [line for line in table.splitlines() if line.startswith("| ") and not line.startswith("| 같아야")]
        self.assertEqual(len(rows), 6)
        for row in rows:
            cells = [cell.strip() for cell in row.strip("|").split("|")]
            self.assertEqual(len(cells), 3, row)
            if "**없음**" in cells[2]:
                self.assertIn("갈래", cells[2], "아직 없는 것은 어느 갈래의 몫인지 적는다")
        self.assertGreaterEqual(len([row for row in rows if "있음" in row]), 1)
        tag_row = next(row for row in rows if "태그 이름" in row)
        notes_row = next(row for row in rows if "Release 본문" in row)
        check_row = next(row for row in rows if "후보 빌드" in row)
        workflows = [path.name.lower() for path in (ROOT / ".github" / "workflows").glob("*.y*ml")]
        self.assertEqual("**없음**" in tag_row, not any("release" in name for name in workflows), "릴리스 워크플로가 생겼거나 없어졌는데 표의 태그 줄이 그대로다 — 워크플로를 만든 갈래(RELEASE)가 RELEASE.md 새 절 4 의 표를 '있음' 으로 고친다")
        self.assertEqual("**없음**" in notes_row, not (ROOT / "scripts" / "release_notes.py").exists(), "본문 만드는 스크립트가 생겼거나 없어졌는데 표의 본문 줄이 그대로다 — 스크립트를 만든 갈래(RELEASE)가 표와 3 의 3 문장을 고친다")
        self.assertEqual("**없음**" in check_row, not (ROOT / "scripts" / "release_check.py").exists(), "종합 점검 스크립트가 생겼거나 없어졌는데 표의 점검 줄이 그대로다 — 만든 갈래(FINAL)가 표와 점검표 3번 표의 '아직 없다' 문장을 고친다")
        self.assertIn("VersionTest", table)
        self.assertTrue((ROOT / "tests" / "test_repo_layout.py").is_file() and "class VersionTest" in read("tests/test_repo_layout.py"))

    def test_the_scripts_the_rule_says_do_not_exist_yet_really_do_not_exist(self):
        exists = (ROOT / "scripts" / "release_notes.py").exists()
        says_missing = "`scripts/release_notes.py` — **아직 없다**" in self.rule
        self.assertEqual(exists, not says_missing, "scripts/release_notes.py 가 생겼거나 없어졌는데 RELEASE.md 의 '아직 없다' 문장이 그대로다")
        exists = (ROOT / "scripts" / "release_check.py").exists()
        says_missing = "`scripts/release_check.py`)가 한 번에 견준다 | **없음**" in self.rule
        self.assertEqual(exists, not says_missing, "scripts/release_check.py 가 생겼거나 없어졌는데 RELEASE.md 의 표가 그대로다")

    def test_the_existing_release_document_still_starts_with_its_banner_and_keeps_its_old_sections(self):
        text = read("docs/RELEASE.md")
        self.assertTrue(text.startswith("# 설치 파일·자동 업데이트·릴리스"))
        for kept in ("## 방식", "## 릴리스 절차", "## 코드 서명", "Velopack", "앞쪽 일곱 절"):          # 의도적 갱신(A7, D-901, 점검표 D01): 옛 배너 문구 '장래 설계(미구현)' 는 사실이 아니게 되어 새 배너의 '앞쪽 일곱 절' 로 바꿨다
            self.assertIn(kept, text, kept)
        self.assertNotIn("장래 설계(미구현)", text, "점검표 D01 은 '고침' 이다 — 옛 배너 문구가 다시 들어오면 안 된다")
        self.assertEqual(text.count("## 릴리스 노트 규칙"), 1)


class PersonalPcTestDraftTest(unittest.TestCase):
    ROW_IDS = ("0-1", "0-2", "0-3", "0-5", "1-1", "1-2", "1-3", "1-4", "2", "3", "4-1", "4-3", "4-4", "4-5", "4-6", "5-1", "5-2", "5-3", "6-3", "6-4", "6-5", "7-2", "7-4", "7-5",
               "8-1", "8-2", "8-3", "9-4", "9-6", "9-7", "10-1", "10-4", "10-5", "10-6")

    def setUp(self):
        self.text = read("docs/PERSONAL_PC_TEST_V1_DRAFT.md")

    def test_title_and_the_draft_notice_come_first_and_the_old_sheet_is_not_touched(self):
        lines = [line for line in self.text.splitlines() if line.strip()]
        self.assertEqual(lines[0], "# 개인 PC 시험 안내서 — ChanceBlog Desktop 1.0 (초안)")
        self.assertTrue(lines[1].startswith("**초안입니다 —") and "〔확인 필요〕" in lines[1])
        self.assertEqual(self.text.count("〔"), self.text.count("〕"), "〔확인 필요〕 표시의 괄호가 짝이 맞아야 한다(채우면서 지우다 반쪽이 남지 않게)")
        old = read("docs/PERSONAL_PC_TEST.md")
        self.assertTrue(old.startswith("# 개인 PC 제한 시험 안내서 — ChanceBlog Desktop 0.1.0-preview.1"), "기존 시험지는 고치지 않는다")
        self.assertEqual([number for number, _t in re.findall(r"(?m)^## (\d)단계\. (.+)$", old)], [str(n) for n in range(9)])

    def test_the_thirteen_numbered_steps_are_there_in_order_with_the_new_flows(self):
        headings = re.findall(r"(?m)^## (\d+)단계\. (.+)$", self.text)
        self.assertEqual([number for number, _title in headings], [str(n) for n in range(13)])
        for _number, title in headings:
            self.assertGreaterEqual(len(title.strip()), 4)
        titles = {number: title for number, title in headings}
        for number, word in (("1", "설치"), ("4", "업데이트"), ("5", "되돌리기"), ("6", "제거"), ("7", "휴대용"), ("9", "Pages 시험 글"), ("10", "Blogger 초안"), ("11", "결과 보고"), ("12", "지우기")):
            self.assertIn(word, titles[number], number)
        self.assertIn("## 막혔을 때", self.text)
        self.assertIn("## 읽고 시작해 주세요", self.text)
        self.assertIn("**멈추고 바로 알릴 일**", self.text)

    def test_every_step_has_check_boxes_and_the_pass_lines_the_operator_needs(self):
        self.assertGreaterEqual(self.text.count("- [ ] "), 50)
        self.assertGreaterEqual(self.text.count("**통과**") + self.text.count("이렇게 보이면 통과"), 40)
        for step in re.split(r"(?m)^## ", self.text):
            if re.match(r"\d+단계", step) and not step.startswith(("11단계", "12단계")):
                with self.subTest(step=step.splitlines()[0]):
                    self.assertIn("[ ]", step)
                    self.assertTrue("통과" in step)

    def test_the_report_table_has_a_row_for_the_key_checks_and_four_cells_each(self):
        table = part(self.text, "## 11단계. 결과 보고", "## 12단계")
        rows = [line for line in table.splitlines() if re.match(r"^\| (\d+)(-\d+)? \|", line)]
        self.assertEqual([row.split("|")[1].strip() for row in rows], list(self.ROW_IDS))
        for row in rows:
            self.assertEqual(row.count("|"), 5, row)
        self.assertIn("| 번호 | 확인한 것 | 결과 | 적어 둘 말 |", table)
        for needle in ("통과", "실패", "해당 없음", "승인 전", "실패(권한 없음)", "Windows 버전", "화면 배율", "스마트 앱 컨트롤", "Windows` 키 + `Shift` + `S"):
            self.assertIn(needle, table, needle)
        for label in re.findall(r"\*\*(\d+-\d+)\.", self.text):
            self.assertRegex(label, r"^\d+-\d+$")
        for row_id in self.ROW_IDS:
            if "-" in row_id:
                self.assertIn(f"**{row_id}.", self.text, f"보고 표의 {row_id} 에 해당하는 단계 글이 없다")

    def test_the_two_real_service_steps_wait_for_approval_and_login_goes_only_into_the_companys_own_window(self):
        for needle in ("0단계의 릴리스 화면(GitHub", "9단계(GitHub)·10단계(Google)뿐", "번호 있는 요청에서 승인한 뒤에만", "승인 전", "그 회사의 로그인 창에만", "앱·이 시험지·보고·사진·AI 대화창 어디에도 적지 않습니다"):
            self.assertIn(needle, self.text, needle)
        step9 = part(self.text, "## 9단계.", "## 10단계.")
        step10 = part(self.text, "## 10단계.", "## 11단계.")
        for needle in ("운영자가 승인한 뒤에만", "`main` 에 **직접 올리지 않고 별도의 가지에만**", "운영자가 GitHub 화면에서 직접", "제목에 `시험`", "에 직접 올라가지 않았는지", "병합 대기"):
            self.assertIn(needle, step9, needle)
        for needle in ("운영자가 승인한 뒤에만", "초안으로만", "공개하지 않습니다", "브라우저에 뜬 구글의 창에서만", "연결 끊기", "진단 정보 복사"):
            self.assertIn(needle, step10, needle)

    def test_the_update_and_rollback_steps_cover_backup_before_update_data_kept_and_the_newer_data_notice(self):
        step4 = part(self.text, "## 4단계.", "## 5단계.")
        step5 = part(self.text, "## 5단계.", "## 6단계.")
        for needle in ("업데이트 전 백업", "사용자가 단추를 눌렀을 때만", "내 데이터가 그대로인지", "관리자 권한 요구 창이 한 번도 안 뜹니다"):
            self.assertIn(needle, step4, needle)
        for needle in ("앱이 스스로 되돌리는 경우", "사람이 직접 되돌리는 경우", "올리기 전 백업", "더 새로운 버전의 프로그램이 만든", "다시 업데이트"):
            self.assertIn(needle, step5, needle)

    def test_the_removal_and_portable_steps_keep_user_data_and_name_the_decision_they_wait_for(self):
        step6 = part(self.text, "## 6단계.", "## 7단계.")
        step7 = part(self.text, "## 7단계.", "## 8단계.")
        for needle in ("`ChanceblogDesktop` 폴더가 **그대로 있고**", "기본 보존", "다시 설치하면 데이터가 그대로", "자격 증명", "확인 C"):
            self.assertIn(needle, step6, needle)
        for needle in ("`ChanceBlogTest`", "Program Files", "OneDrive", "100글자", "설치형과 데이터 폴더가 같은지", "이미 열려 있거나 열리는 중이에요", "시작 메뉴·레지스트리"):
            self.assertIn(needle, step7, needle)

    def test_the_screen_words_the_draft_tells_the_operator_to_press_are_the_real_app_words(self):
        real = {value for value in T.values() if isinstance(value, str)}
        # 의도적 갱신(INPUTS-1, D-1090·D-1093): 블로그 관리의 칸 이름표가 바뀌었다 — '표시 이름' 은 '블로그 이름' 한 칸에 합쳐졌고 '블로그 ID 또는 주소' 는 종류마다(네이버 '블로그 아이디') 다르다. 시험지 초안도 같은 이름으로 고쳤다.
        labels = ("홈", "주제 후보", "초안 작성", "관심 주제 관리", "블로그 관리", "설정", "새 관심 주제 등록", "승인하기", "후보 만들기", "만들기", "이 주제로 만들기", "키 등록", "삭제", "저장", "정보",
                  "다음", "블로그 이름", "블로그 아이디", "관심 주제 낱말", "대분류", "중분류", "중요도", "대상 유형", "소속", "승인 전으로 등록", "AI 보조", "별칭", "저장된 키", "지금 백업",
                  "복원", "복원하기", "Credential 제외됨", "백업·복원", "연결 관리", "저장한 초안", "계속 고치기", "진단 정보 복사", "네이버 블로그",
                  "연결 안 됨 — 키 없이도 쓸 수 있어요")
        for label in labels:
            with self.subTest(label=label):
                self.assertIn(label, real, f"시험지 초안이 부르는 '{label}' 이 앱의 화면 글자에 없다 — 화면 글자를 바꾼 갈래(GUI·NET·BLOGGER)가 시험지 초안(PERSONAL_PC_TEST_V1_DRAFT.md)의 같은 글자도 함께 고친다")
                self.assertIn(label, self.text, label)
        purpose = connections.PURPOSES["ai_assist"]
        hint = "연결 용도 이름을 바꾼 갈래(NET·BLOGGER)가 시험지 초안의 같은 이름도 함께 고친다"
        self.assertEqual(purpose.label, "AI 보조(선택)", hint)
        self.assertEqual([field.label for field in purpose.fields], ["API 키"], hint)
        self.assertEqual(connections.PURPOSES["naver_apihub"].label, "NAVER API HUB 검색어 트렌드", hint)
        for needle in ("`AI 보조(선택)` 카드", "`API 키`", "NAVER API HUB 검색어 트렌드"):
            self.assertIn(needle, self.text, needle)
        self.assertIn("이미 열려 있거나 열리는 중이에요", read("src/chanceblog_desktop/ui/single_instance.py") + read("src/chanceblog_desktop/ui/launcher.py") + "".join(real))

    def test_the_only_fake_key_is_the_agreed_text_and_the_app_accepts_it(self):
        self.assertEqual(set(re.findall(r"TEST-KEY-NOT-REAL(?:-TEST-KEY-NOT-REAL)?", self.text)), {"TEST-KEY-NOT-REAL", "TEST-KEY-NOT-REAL-TEST-KEY-NOT-REAL"})
        for value in ("TEST-KEY-NOT-REAL", "TEST-KEY-NOT-REAL-TEST-KEY-NOT-REAL"):
            self.assertEqual(shape.value_problem(value, min_len=16, max_len=256), "", value)
            self.assertFalse(shape.looks_secret(value), value)
        pattern = re.compile(r"AIza[0-9A-Za-z_-]{35}|(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-[A-Za-z0-9]{32,}")
        self.assertIsNone(pattern.search(self.text))

    def test_it_sends_trial_builds_away_and_does_not_allow_not_applicable_for_required_lines(self):
        head = part(self.text, "# 개인 PC", "## 읽고 시작해 주세요")
        for needle in ("후보 빌드", "TESTBUILD" if "TESTBUILD" in head else "시험 빌드", "이 시험지로 시험하지 말고"):
            self.assertIn(needle, head + self.text, needle)
        for line in self.text.splitlines():
            if "해당 없음" in line:
                self.assertTrue(any(word in line for word in ("(선택)", "쓸 수 없", "아니라", "경우에만", "않았을 때만")), line)

    def test_the_stop_list_names_all_six_reasons_in_the_operators_own_words(self):
        """재작업(검증 Q R4 — QD12: '④' 를 지워도 초록이었다·S 권고-3: ⑥ 이 더해졌다) — 멈추고 바로 알릴 일 여섯이 모두 있다."""
        stop = next(line for line in self.text.splitlines() if line.startswith("**멈추고 바로 알릴 일**"))
        for needle in ("① 앱을 설치하거나 열거나 쓰는 중에 관리자 권한(UAC", "② 앱이 키·비밀번호·계정을 **앱 안의 칸에** 달라고 함", "③ 앱이 브라우저를 열었는데 안내와 다른 곳임",
                       "④ 화면에 키처럼 보이는 긴 글자가 그대로 보임", "⑤ 업데이트나 되돌리기를 하다 **내 글이 사라진 것처럼 보임**", "아무것도 더 누르지 마세요", "올리기 전에 만든 백업이 있습니다",
                       "⑥ 0-5 에서 이 계정에 진짜로 쓰는 데이터·키가 **이미 있음**"):
            self.assertIn(needle, stop, needle)

    def test_the_undo_and_safety_sentences_of_the_steps_that_touch_files_stay_as_they_are(self):
        """재작업(검증 Q R4 — QD10·QD11·QD14) — 초안이라도 운영자가 따라 하는 글이라 되돌림·안전 문장을 못박는다(바꾸려면 새 사실로 고치고 이 시험을 함께 고친다)."""
        step0 = part(self.text, "## 0단계.", "## 1단계.")
        for needle in ("(관리자 권한으로 열지 않습니다)", "**열지 말고** 이름만 적어 알려 주세요", "풀거나 설치하지 말고 알려 주세요", "**이름에 `TESTBUILD` 가 들어 있으면 시험 빌드이니 여기서 멈추고 알려 주세요.**",
                       "**한 글자도 다르지 않고** 같습니다"):
            self.assertIn(needle, step0, needle)
        step5 = part(self.text, "## 5단계.", "## 6단계.")
        for needle in ("낮은 버전은 높은 버전의 데이터를 열지 않아 데이터를 지킵니다", "이것은 정상입니다", "**4단계의 '올리기 전 백업'** 을 복원합니다"):
            self.assertIn(needle, step5, needle)
        step8 = part(self.text, "## 8단계.", "## 9단계.")
        for needle in ("`계속` 단추가 보여도 **누르지 마세요**", "눌러서 권한을 주면 그 폴더의 접근 권한이 바뀝니다", "폴더가 열려 버리면 **실패**", "'액세스 거부' 가 나오고 안이 열리지 않습니다",
                       "**앱 때문에 생긴 문제가 아닙니다.**", "암호는 Windows 의 그 창에만 넣고", "하나 더** 필요합니다(관리자 계정이면 안 됩니다)"):
            self.assertIn(needle, step8, needle)

    def test_the_real_data_check_comes_before_every_step_that_writes_data_and_the_cleanup_never_deletes_what_may_be_real(self):
        """재작업(검증 S 권고-3·Q R4 — QD13: '지우지 마세요' 가 '지우세요' 로 뒤집혀도 초록이었다) — 이 계정에 진짜 데이터·키가 이미 있는지 1단계 전에 보고, 지우기 단계는 진짜일 수 있는 것을 지우지 않는다."""
        step0 = part(self.text, "## 0단계.", "## 1단계.")
        for needle in ("**0-5. 이 계정에 진짜 데이터·키가 이미 있는지 먼저 확인**", "**1단계 전에** 봅니다", "`ChanceblogDesktop` 폴더가 **이미 있는지**", "`ChanceBlogDesktop:` 로 시작하는 줄이 **이미 있는지**",
                       "**통과**: 둘 다 없습니다", "이 계정에서는 시험을 이어 가지 말고", "시험 전용 표준 계정", "폴더를 통째로 다른 곳에 복사해 둔 뒤", "**지우지 않습니다**"):
            self.assertIn(needle, step0, needle)
        self.assertLess(self.text.index("**0-5."), self.text.index("## 1단계."), "진짜 데이터 확인은 시험 데이터를 만드는 1단계보다 앞에 있다")
        step12 = part(self.text, "## 12단계.", "## 막혔을 때")
        for needle in ("(진짜 블로그·관심 주제·초안이 들어 있다면) 지우지 마세요.**", "0-5 에서 이미 있던 폴더도 마찬가지입니다", "6-6 과 같습니다", "남은 줄이 있으면 **지우지 말고**",
                       "진짜 키가 든 줄일 수 있고", "분명할 때만 `제거` 합니다", "**지우지 말고 그대로 두고**"):
            self.assertIn(needle, step12, needle)
        self.assertNotIn("남았다면 `제거`", step12, "자격 증명을 곧바로 지우라고 시키던 옛 문장이 되살아났다")
        step6_6 = next(line for line in self.text.splitlines() if line.startswith("- [ ] **6-6."))
        self.assertIn("**지우지 말고** 알려 주세요", step6_6)
        for line in self.text.splitlines():
            if "자격 증명" in line and "제거" in line:
                self.assertTrue("지우지 말고" in line, f"자격 증명 줄에 지우지 말라는 말이 있어야 한다: {line[:60]}")

    def test_downloaded_files_are_run_only_after_the_checks_and_the_old_sheet_is_compared_before_it_is_replaced(self):
        """재작업(검증 S 참고-2·참고-3) — 설치·실행·업데이트 앞에 '0-2·0-3 을 통과한 파일만' 이 있고, 이 초안이 기존 시험지를 대신하기 전에 항목을 1:1 로 맞춰 본다."""
        self.assertIn("(**0-2·0-3 을 통과한 파일만**)", part(self.text, "## 1단계.", "## 2단계."))
        self.assertIn("받은 파일은 0-2·0-3 과 같은 검사를 먼저 합니다", part(self.text, "## 5단계.", "## 6단계."))
        self.assertIn("**0-2·0-3 을 통과한 압축 파일**에서 푼 것만", part(self.text, "## 7단계.", "## 8단계."))
        self.assertIn("기존 시험지의 모든 항목(사진 넣기·본문 복사 같은 선택 칸 포함)과 이 초안을 1:1 로 맞춰 보아", self.text)

    def test_the_blogger_consent_screen_step_does_not_assert_a_permission_name_it_could_not_check(self):
        """재작업(검증 S 권고-2) — 10-1 은 Blogger 동의 창의 권한 이름을 단정하지 않고 '확인 필요' 로 표시한 채 창에 적힌 이름을 그대로 적게 한다."""
        step10 = part(self.text, "## 10단계.", "## 11단계.")
        line = next(item for item in step10.splitlines() if item.startswith("- [ ] **10-1."))
        for needle in ("동의 창에 적힌 권한 이름을 그대로 읽어", "'동의 창에 적힌 권한' 칸에 옮겨 적습니다", "〔확인 필요: Blogger 가 실제로 요구하는 권한 이름", "〔확인 필요: BLOGGER 갈래가 정한 권한〕",
                       "계정 전체·삭제처럼 더 넓어 보이면 **누르지 말고** 알려 주세요"):
            self.assertIn(needle, line, needle)
        self.assertNotIn("'글 쓰기(초안)' 범위뿐인지", self.text, "확인하지 못한 Blogger 권한 이름을 단정하던 옛 문장이 되살아났다")

    def test_the_blogger_step_presses_only_words_the_app_really_shows_and_quotes_its_sentences_exactly(self):
        """UI1C-BLOGGER — 10단계가 누르라고 하는 낱말은 앱 글자 표 `T` 의 값과 정확히 같고(부분 일치가 아니다) '보입니다' 라고 따옴표로 옮긴 문장은 실제 화면 문장과 같다. 화면 글을 바꾼 갈래가 시험지도 함께 고친다.
        서비스 용도 표의 이름(`클라이언트 ID`·`클라이언트 시크릿`)은 `T` 의 값이 아니라 용도 표로 견준다(REVIEW W-11)."""
        real = {value for value in T.values() if isinstance(value, str)}
        step10 = part(self.text, "## 10단계.", "## 11단계.")
        # 의도적 갱신(INPUTS-1, D-1093): Blogger 블로그의 칸 이름표가 '블로그 ID 또는 주소' 에서 '블로그 번호' 가 되었다(시험지 10단계도 같은 이름으로 고쳤다).
        words = ("블로그 관리", "블로그 번호", "저장", "설정", "발행·연결", "Blogger", "키 등록", "별칭", "한글", "영문", "다음", "저장된 키", "로그인", "시작", "연결 확인", "맞아요", "연결됨", "Blogger 초안",
                 "Blogger 용으로 검토 시작", "승인하기", "승인", "Blogger 에 초안으로 저장", "초안으로 저장", "연결 끊기", "끊기", "다시 시도", "이 PC 의 값만 지우기", "연결 관리", "정보", "진단 정보 복사")
        for word in words:
            with self.subTest(word=word):
                self.assertIn(word, real, f"시험지 10단계가 부르는 '{word}' 이 앱의 화면 글자에 없다 — 화면 글자를 바꾼 갈래가 시험지도 함께 고친다")
                self.assertIn(f"`{word}`", step10, word)
        purpose = connections.PURPOSES["blogger"]
        hint = "연결 용도 이름을 바꾼 갈래가 시험지 10단계의 같은 이름도 함께 고친다"
        self.assertEqual(purpose.label, "Blogger", hint)
        self.assertEqual([field.label for field in purpose.fields if field.entered], ["클라이언트 ID", "클라이언트 시크릿"], hint + " — 키 등록 대화상자에 값을 넣는 칸은 이 둘뿐이다")
        for label in ("클라이언트 ID", "클라이언트 시크릿"):
            self.assertIn(f"`{label}`", step10, label)
        quoted = (("로그인을 마쳤어요. 갱신용 값은 자격 증명 관리자에만 보관했어요.", "bg_login_done", "start"), ("Blogger 에 초안으로 저장할까요?", "bg_save_title", "equal"),
                  ("공개는 하지 않아요", "bg_save_warn1", "in"), ("초안으로 저장했어요. 공개는 Blogger 의 초안 목록에서 직접 해 주세요.", "bg_saved_done", "equal"),
                  ("연결 확인이 필요해요", "bg_save_need_check", "start"), ("초안이 아니라고 답했어요", "bg_block_not_draft_body", "in"), ("저장됐는지 알 수 없어요", "bg_block_unknown_title", "equal"))
        for sentence, key, how in quoted:
            with self.subTest(sentence=sentence):
                self.assertIn(f"'{sentence}'", step10, "시험지가 따옴표로 옮긴 문장이 사라졌다")
                shown = T[key]
                self.assertTrue({"equal": shown == sentence, "start": shown.startswith(sentence), "in": sentence in shown}[how], f"시험지가 옮긴 문장이 화면 문장({key})과 다르다 — 화면 글을 바꾼 갈래가 시험지도 함께 고친다")
        self.assertIn("'이 버전에서 열려 있는 …'", step10)
        self.assertTrue(T["info_open_some"].startswith("이 버전에서 열려 있는"), "정보 카드의 열려 있는 기능 줄(UI1C-BASE) 첫 말이 시험지가 부르는 말과 같다")
        self.assertTrue(T["info_open_mismatch"].startswith("묶음 정보와 다르게 열려 있어요"))
        self.assertIn("'묶음 정보와 다르게 열려 있어요'", step10)
        examples = "GitHub 에 글 올리기·공개 주소 확인·Blogger 로그인 정보 입력·Blogger 로그인·Blogger 초안 저장·글을 밖으로 보내는 일 허용"
        self.assertIn(examples, step10)
        for name in examples.split(T["info_open_sep"]):
            with self.subTest(open_kind=name):
                self.assertTrue(any(value.startswith(name) for key, value in T.items() if key.startswith("open_kind_")), f"시험지가 예로 든 '{name}' 이 정보 카드의 쉬운 이름이 아니다")
        self.assertIn(T["bg_pair_ko"], step10, "한글 칸 = 블로그 관리의 첫째 Blogger 카드(화면의 짝 안내와 같은 말)")
        self.assertIn("둘째가 `영문`", step10)
        self.assertEqual(T["bg_pair_en"], "블로그 관리의 둘째 Blogger 카드")


class MigrationNotesTemplateTest(unittest.TestCase):
    def setUp(self):
        self.text = read("docs/MIGRATION_NOTES_TEMPLATE.md")

    def test_title_sections_and_the_form_with_all_its_sub_headings(self):
        self.assertTrue(self.text.startswith("# 이관 노트(MIGRATION_NOTES) 틀"))
        for heading in ("## 1. 언제 쓰나", "## 2. 파일의 모양", "## 3. 절의 틀", "## 4. 쓰는 규칙", "## 5. 사용자 데이터가 어디에 있나", "## 6. 사실을 읽는 곳", "## 7. 이 틀이 아직 정하지 못한 것"):
            self.assertIn(heading, self.text, heading)
        form = part(self.text, "```text", "```\n\n## 4.")
        for sub in ("### 한눈에", "### 올리기 전에", "### 데이터가 바뀌는 곳", "### 직접 해야 할 일", "### 올린 뒤에 확인할 것", "### 문제가 생기면", "### 되돌리기", "### 알려 둔 한계", "### 근거"):
            self.assertIn(sub, form, sub)
        self.assertIn("## [「X.Y.Z」] — 「YYYY-MM-DD」", form)
        self.assertEqual(self.text.count("```"), 2, "코드 블록은 틀 하나뿐이다")

    def test_the_schema_numbers_the_template_states_are_the_code_values(self):
        rows = [line for line in part(self.text, "## 5. 사용자 데이터가 어디에 있나", "## 6.").splitlines() if line.startswith("| ")]
        store_row = next(row for row in rows if "`chanceblog.db`" in row)
        engine_row = next(row for row in rows if "`topic_engine/topic_engine.db`" in row)
        for label, row, version in (("글 보관함", store_row, content_store.SCHEMA_VERSION), ("주제 엔진 보관함", engine_row, topic_store.SCHEMA_VERSION)):
            cells = [cell.strip() for cell in row.strip("|").split("|")]
            self.assertEqual(cells[3], str(version), f"{label}: 이관 노트 틀 §5 표의 '지금 판' 이 코드의 구조 번호와 다르다 — 판을 올린 갈래(UPDATE 등)가 표의 이 칸을 같은 번호로 고친다")
            self.assertGreaterEqual(version, 2, f"{label}: 구조 번호가 이 틀을 쓴 때의 2 보다 낮아졌다(내려간 적이 없다)")      # 재작업(검증 Q R5): 위 표-코드 비교와 겹치던 리터럴 (2, 2) 대신 아래쪽 한계만 둔다

    def test_the_error_names_exist_in_the_error_catalog_and_the_troubleshooting_table(self):
        trouble = read("docs/TROUBLESHOOTING.md")
        for code in ("MIGRATION_FAILED", "MIGRATION_BLOCKED", "STORE_VERSION_UNSUPPORTED", "TOPIC_STORE_VERSION_UNSUPPORTED", "STORE_CORRUPT"):
            self.assertIn(code, self.text, code)
            self.assertIn(code, CATALOG, code)
            self.assertIn(f"| `{code}` |", trouble, code)

    def test_every_error_like_name_in_the_template_is_a_real_error_code_or_a_known_file_or_constant_name(self):
        names = set(re.findall(r"(?<![A-Za-z0-9_])[A-Z]{2,}(?:_[A-Z0-9]+)+(?![A-Za-z0-9_])", self.text))
        other = {"MIGRATION_NOTES", "DECISIONS_INDEX", "SCHEMA_VERSION"}            # 파일 이름·소스 상수 이름(오류 코드가 아니다)
        self.assertEqual({name for name in names if name not in other and name not in CATALOG}, set(), "오류 이름의 오타이거나 없어진 코드")
        self.assertTrue({"MIGRATION_FAILED", "MIGRATION_BLOCKED", "STORE_VERSION_UNSUPPORTED", "TOPIC_STORE_VERSION_UNSUPPORTED", "STORE_CORRUPT"} <= names)

    def test_what_the_template_says_the_full_backup_keeps_and_leaves_out_is_what_the_backup_code_does(self):
        table = part(self.text, "## 5. 사용자 데이터가 어디에 있나", "## 6.")
        kept = {component.name for component in backup_flow.COMPONENTS}
        kept_in_table, left_out_in_table = set(), set()
        for row in table.splitlines():
            cells = [cell.strip() for cell in row.strip("|").split("|")]
            if not row.startswith("| ") or len(cells) != 6 or cells[0] in ("데이터", "---"):
                continue
            names = {match for match in re.findall(r"`(?:[^`/]*/)?([^`/]+\.(?:db|json))`", cells[1])}
            if cells[5].startswith("담는다"):
                kept_in_table |= names
            elif cells[5].startswith("담지 않는다"):
                left_out_in_table |= names
        self.assertEqual(kept_in_table, kept, "표가 '담는다' 로 적은 파일이 백업 코드의 목록(COMPONENTS)과 다르다 — 백업 구성을 바꾼 갈래(UPDATE 등)가 이관 노트 틀 §5 표도 함께 고친다")
        self.assertEqual(left_out_in_table & kept, set(), "표가 '담지 않는다' 로 적은 파일을 백업이 담고 있다")
        for name in ("connections.json", "quota_state.json"):
            self.assertIn(name, left_out_in_table, name)
        self.assertIn("`references/`", self.text)
        self.assertNotIn("references", kept)

    def test_it_says_that_a_lower_version_does_not_open_newer_data_and_that_keys_live_outside_the_data(self):
        for needle in ("낮은 버전이 열지 않는다", "올리기 전에 만든 백업을 복원", "Windows 자격 증명 관리자", "Credential 제외됨", "한 바이트도 바꾸지 않는다", "같은 사실"):
            self.assertIn(needle, self.text, needle)
        self.assertIn("STORE_VERSION_UNSUPPORTED", self.text)
        self.assertIn("글 보관함은 `STORE_VERSION_UNSUPPORTED`, 주제 엔진 보관함은 `TOPIC_STORE_VERSION_UNSUPPORTED`", self.text, "열지 않는 규칙은 두 보관함 모두의 것이다(검증 S 참고-6)")
        self.assertIn("이 틀로 **만든 노트**(`docs/MIGRATION_NOTES.md`)는 `tests/test_v1_docs.py` 의 MigrationNotesTest 가 지킨다", self.text)
        self.assertIn('"TOPIC_STORE_VERSION_UNSUPPORTED"', read("src/chanceblog_desktop/topicdb/file.py"), "주제 엔진 보관함이 이 오류를 일으키는 곳")
        self.assertIn('"STORE_VERSION_UNSUPPORTED"', read("src/chanceblog_desktop/content/store.py"), "글 보관함이 이 오류를 일으키는 곳")


class MigrationNotesTest(unittest.TestCase):
    """만든 이관 노트(`docs/MIGRATION_NOTES.md`) — 맨 위 절이 틀을 지키고 변경 이력·코드와 같은 사실이다(틀 §4 의 7: 같은 버전의 변경 이력 '이관 노트' 줄과 같은 사실).
    다음 버전의 절이 '달라지는 것 없음' 이어도(표에 글 보관함 줄이 없어도) 돌도록 만들었다 — 구조 번호가 나오는 줄이 있으면 그 줄이 코드와 같아야 한다."""
    SUBHEADINGS = ("### 한눈에", "### 올리기 전에", "### 데이터가 바뀌는 곳", "### 직접 해야 할 일", "### 올린 뒤에 확인할 것", "### 문제가 생기면", "### 되돌리기", "### 알려 둔 한계", "### 근거")

    def setUp(self):
        self.text = read("docs/MIGRATION_NOTES.md")
        match = re.search(r"(?m)^## \[([^\]]+)\] — (\d{4}-\d{2}-\d{2}) \((.+) 에서 올릴 때\)$", self.text)
        self.assertIsNotNone(match, "맨 위 절의 머리 줄이 `## [X.Y.Z] — YYYY-MM-DD (이전 버전 에서 올릴 때)` 꼴이 아니다")
        self.version, self.date, self.previous = match.groups()
        self.section = part(self.text, match.group(0), NEXT_SECTION)
        table = part(self.section, "### 데이터가 바뀌는 곳", "### 직접 해야 할 일")
        self.rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in table.splitlines() if line.startswith("| ") and "---" not in line and not line.startswith("| 데이터 ")]
        self.store_row = next((row for row in self.rows if "`chanceblog.db`" in row[1]), None)
        self.topic_row = next((row for row in self.rows if "`topic_engine/topic_engine.db`" in row[1]), None)

    def test_the_top_section_is_the_changelog_top_section_and_the_version_file(self):
        headings = re.findall(r"(?m)^## \[([^\]]+)\] — (\d{4}-\d{2}-\d{2})", self.text)
        self.assertEqual(headings[0], (self.version, self.date))
        self.assertEqual(len({heading[0] for heading in headings}), len(headings), "같은 버전의 절이 둘이다")
        top = re.search(r"(?m)^## \[([^\]]+)\] — (\d{4}-\d{2}-\d{2})", read("CHANGELOG.md"))
        self.assertEqual((top.group(1), top.group(2)), (self.version, self.date), "이관 노트 맨 위 절과 변경 이력 맨 위 절의 버전·날짜가 같다")
        self.assertEqual(read("VERSION").strip(), self.version)
        self.assertTrue(self.text.startswith("# 이관 노트(MIGRATION_NOTES) — "))

    def test_the_section_has_every_sub_heading_of_the_template_in_order_and_each_one_is_filled(self):
        positions = [self.section.index(sub) for sub in self.SUBHEADINGS]
        self.assertEqual(positions, sorted(positions), "소제목 차례가 틀과 다르다")
        for sub, following in zip(self.SUBHEADINGS, self.SUBHEADINGS[1:] + (None,)):
            body = part(self.section, sub, following).split(chr(10), 1)[1]
            self.assertTrue(body.strip(), f"{sub} 가 비었다")

    def test_the_structure_numbers_and_the_copy_name_in_the_table_are_the_code_values(self):
        for row, current, label in ((self.store_row, content_store.SCHEMA_VERSION, "글 보관함"), (self.topic_row, topic_store.SCHEMA_VERSION, "주제 엔진 보관함")):
            if row is None:
                continue                                          # 이 버전이 그 보관함을 건드리지 않아 표에 줄이 없다
            self.assertEqual((len(row), row[3]), (6, f"판 {current}"), f"{label}: 표의 '이 버전 모양' 이 코드의 구조 번호와 다르다")
            if row[2] != row[3]:
                old = int(row[2].split()[-1])
                self.assertTrue(1 <= old < current, f"{label}: 이전 모양 {row[2]}")
                if row is self.store_row:
                    self.assertEqual(row[5], f"`chanceblog.db.v{old}.bak`", "남기는 사본의 이름이 코드(`<파일>.v<번호>.bak`)와 다르다")
                    self.assertIn(f"구조 번호를 {old} 에서 {current} 으로", part(self.section, "### 한눈에", "### 올리기 전에"))
        self.assertEqual(set(content_store.MIGRATIONS), set(range(1, content_store.SCHEMA_VERSION)), "글 보관함 판 올리기 단계가 현재 판까지 이어지지 않는다 — 이관 노트의 설명을 다시 읽는다")

    def test_every_error_like_name_is_a_real_error_code_the_troubleshooting_table_knows_or_a_known_file_name(self):
        names = set(re.findall(r"(?<![A-Za-z0-9_])[A-Z]{2,}(?:_[A-Z0-9]+)+(?![A-Za-z0-9_])", self.text))
        other = {"MIGRATION_NOTES", "MIGRATION_NOTES_TEMPLATE"}            # 파일 이름(오류 코드가 아니다)
        self.assertEqual({name for name in names if name not in other and name not in CATALOG}, set(), "오류 이름의 오타이거나 없어진 코드")
        trouble = read("docs/TROUBLESHOOTING.md")
        for code in ("MIGRATION_FAILED", "MIGRATION_BLOCKED", "STORE_VERSION_UNSUPPORTED", "TOPIC_STORE_VERSION_UNSUPPORTED", "STORE_CORRUPT"):
            self.assertIn(code, self.text, code)
            self.assertIn(f"| `{code}` |", trouble, code)

    def test_it_says_that_a_lower_version_does_not_open_newer_data_and_how_to_go_back(self):
        for needle in ("올리기 전에 만든 백업을 복원", "낮은 버전이 열지 않는다", "한 바이트도 바꾸지 않는다", "Credential 제외됨", "Windows 자격 증명 관리자"):
            self.assertIn(needle, self.section, needle)

    def test_the_changelog_migration_line_says_the_same_facts_and_points_here(self):
        _heading, notes = release_section(read("CHANGELOG.md"), self.version)
        block = part(notes, "### 이관 노트", None)
        self.assertIn("docs/MIGRATION_NOTES.md", block)
        if self.store_row is not None and self.store_row[2] != self.store_row[3]:
            old, new = int(self.store_row[2].split()[-1]), int(self.store_row[3].split()[-1])
            for needle in (f"{old} 에서 {new}", f"chanceblog.db.v{old}.bak", self.previous, "백업을 복원"):
                self.assertIn(needle, block, needle)
        else:
            self.assertIn("달라지는 것 없음", block, "이관 노트가 글 보관함의 구조가 바뀐다고 하지 않으면 변경 이력의 이관 노트 줄도 '달라지는 것 없음' 이어야 한다")


class RealChangelogTopSectionTest(unittest.TestCase):
    """실제 변경 이력의 맨 위 절이 정식·후보 버전이면 릴리스 노트 모양을 지킨다 — 릴리스 워크플로의 사전 점검 4번과 후보 목록 만들기(`release_chain.py assemble`)가 같은 검사를 하므로
    모양이 틀린 채 병합되면 첫 실행이 거기서 멈춘다. 병합 전에 잡는다(빌드 잡 예행연습 F1, 2026-11-30). 미리보기 버전(`0.1.0-preview.1` 꼴)은 옛 모양이라 검사하지 않는다."""

    def setUp(self):
        packaging = str(ROOT / "packaging")
        if packaging not in sys.path:
            sys.path.insert(0, packaging)
        import release_chain
        self.rc = release_chain
        self.version = read("VERSION").strip()
        self.changelog = read("CHANGELOG.md")
        if self.rc.version_kind(self.version) is None:
            self.skipTest("VERSION 이 정식(X.Y.Z)·후보(X.Y.Z-rc.N) 모양이 아니다 — 이 검사는 그런 버전부터 돈다")

    def test_the_top_section_is_the_version_and_passes_the_release_notes_shape_check(self):
        rc = self.rc
        self.assertEqual(rc.top_changelog_version(self.changelog), self.version)
        heading, notes = rc.notes_section(self.changelog, self.version)
        self.assertEqual([rc.describe(problem) for problem in rc.notes_problems(heading, notes, self.version)], [], "릴리스 노트 모양이 틀리다 — 첫 실행의 사전 점검 4번이 멈춘다")

    def test_the_summary_fits_the_manifest_notes_field_and_the_release_body_is_the_section(self):
        rc = self.rc
        _heading, notes = rc.notes_section(self.changelog, self.version)
        summary = rc.summary_of(notes)
        self.assertTrue(rc.MIN_SUMMARY_LINES <= len(summary.split(chr(10))) <= rc.MAX_SUMMARY_LINES, summary)
        self.assertLessEqual(len(summary), rc.MAX_SUMMARY_CHARS)
        body = rc.release_body(self.changelog, self.version)
        self.assertTrue(rc.body_matches_changelog(body, self.changelog, self.version))
        self.assertTrue(body.startswith(notes.split(chr(10))[0]))


class PersonalPcTestPagesStepTest(unittest.TestCase):
    """UI1C-PAGES(B1) — 시험지 초안 9단계가 누르라고 하는 화면 낱말이 앱의 글자 표 `T` 의 값과 **정확히 같다**(부분 일치가 아니다). 낱말 목록을 새 시험으로 덧붙인다(위의 `labels` 줄은 다른 갈래와 겹치지 않게 그대로 둔다 — REVIEW W-11)."""
    LABELS = ("글 검토", "글 가져오기", "글 종류", "Markdown 글", "제목", "본문", "가져오기", "GitHub Pages", "GitHub Pages 검토 값", "분야", "언어", "대표 이미지 주소", "검토 시작", "승인하기", "승인", "발행·연결", "설정",
              "폴더 연결", "올리기 권한 확인", "연결 끊기", "끊기", "GitHub 에 올리기", "올리기", "취소", "병합했는지 확인", "병합하지 않기로 했어요", "공개 주소 확인", "주소 복사", "중단",
              "병합 기다리는 중", "올림(공개 확인 전)", "공개됨", "승인됨", "실패")

    def setUp(self):
        self.text = read("docs/PERSONAL_PC_TEST_V1_DRAFT.md")
        self.step9 = part(self.text, "## 9단계.", "## 10단계.")

    def test_every_screen_word_the_ninth_step_tells_the_operator_to_press_or_read_is_a_real_app_word_and_is_written_in_the_step(self):
        real = {value for value in T.values() if isinstance(value, str)}
        for label in self.LABELS:
            with self.subTest(label=label):
                self.assertIn(label, real, f"9단계가 부르는 '{label}' 이 앱의 화면 글자에 없다 — 화면 글자를 바꾼 갈래가 시험지 초안 9단계의 같은 글자도 함께 고친다")
                self.assertIn(label, self.step9, label)

    def test_the_connection_card_name_is_the_name_of_the_connection_purpose_and_not_a_screen_table_value(self):
        self.assertEqual(connections.PURPOSES["github_repo"].label, "GitHub 저장소", "연결 용도 이름을 바꾼 갈래가 시험지 초안의 같은 이름도 함께 고친다")
        self.assertIn("`GitHub 저장소` 카드", self.step9)

    def test_the_step_keeps_both_halves_the_two_new_checks_and_the_safety_sentences_about_the_compare_link(self):
        for needle in ("**1부 — 공개 영향 없음(병합하지 않습니다)**", "**2부 — 글이 공개됩니다(1부가 통과한 뒤, 번호 있는 확인을 한 번 더 받습니다)**", "**9-4a. ", "**9-4b. ", "앱이 브라우저로 열지 않습니다",
                       "`취소` 가 처음부터 선택돼 있어 Enter 만 쳐서는 올라가지 않습니다", "**글자로**", "앱은 올라간 글을 지우지 않으므로"):
            self.assertIn(needle, self.step9, needle)

    def test_the_overview_row_and_the_report_rows_carry_the_new_times_and_questions(self):
        for needle in ("45분(추정 — 1부 25분·2부 20분, 공개 확인 기다림 별도)", "앱이 비교 주소를 브라우저로 열었나(예/아니요):", "합치기 요청(PR)의 자동 검사 결과(초록/빨강):", "배포 뒤 열리기까지 걸린 시간(대략):"):
            self.assertIn(needle, self.text, needle)
        report = part(self.text, "## 11단계. 결과 보고", "## 12단계")
        for row_id in ("9-4", "9-6", "9-7"):
            self.assertEqual(len([line for line in report.splitlines() if line.startswith(f"| {row_id} |")]), 1, row_id)


if __name__ == "__main__":
    unittest.main()
