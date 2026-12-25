"""어댑터 파일이 '바깥 호출 0' 훑기에서 **조용히 빠지지 않게** 하는 시험(UI1C-BASE B3, 결정 D-948, 설계서 D3·F-13).

`tests/test_external_write_zero.py` 의 훑기 시험(`test_the_sweep_names_every_public_provider_method`)은 어댑터 파일 이름을 **손으로 적은 표**로 정한다 — 그 표에 없는 새 어댑터 파일은 표에 안 더해도 빨개지지 않는다
(이 나무에서 서비스 공급자 클래스(`Service…`)를 가진 어댑터 파일은 열하나인데 표에는 일곱뿐이다). 이 시험은 `ui/*_adapter.py`·`ui/adapters.py` 를 **글롭으로 찾아** 그런 파일이 아래 셋 가운데 **정확히 한 곳**에 있게 한다:
  ① 훑기 표(`test_external_write_zero.py` — 파일을 소스에서 읽어 온다)  ② 별도 시험이 맡는 표(`OTHER_SWEEPS` — 시험 파일·시험 클래스가 실제로 있어야 한다)
  ③ 읽기·이 PC 안 계산뿐인 어댑터 표(`LOCAL_ONLY` — 이유 한 줄과, 그 파일이 접속·관문 모듈을 **가져오지 않는다**는 소스 확인)
새 어댑터(Pages·Blogger)는 ① 에 자기 줄을 덧붙인다. 표에서 파일이 없어졌거나 `Service…` 클래스가 사라진 낡은 줄도 빨갛다.
"""
import ast
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UI = ROOT / "src" / "chanceblog_desktop" / "ui"
SWEEP_TEST = HERE / "test_external_write_zero.py"
SWEEP_FUNCTION = "test_the_sweep_names_every_public_provider_method"

# 별도 시험이 맡는 어댑터 — 파일 → (시험 파일, 시험 클래스). 글 흐름 어댑터는 자기 시험에서 바깥 호출 0 을 본다.
OTHER_SWEEPS = {"posts_adapter.py": ("test_ui_posts_1b_adapter.py", "PostsAdapterOutsideZeroTest")}
# 읽기·이 PC 안 계산뿐인 어댑터 — 파일 → 이유. 이 시험이 그 파일의 가져오기에 아래 `GATE_MODULES` 가 없음을 소스로 확인한다.
LOCAL_ONLY = {
    "photo_adapter.py": "사진 파일을 읽기만 하는 '사진 정리' 공급자(결정 D-499) — 파일을 만들거나 쓰지 않고 접속 코드가 없다",
    "references_adapter.py": "'참고 글 보관함' 공급자(결정 D-490) — 이 PC 의 데이터 폴더 안 파일만 읽고 쓴다(접속·git 없음)",
    "reference_links_adapter.py": "'고정 레퍼런스 글감 링크' 공급자(결정 D-1191) — 이 PC 의 데이터 폴더 안 파일 하나만 읽고 쓴다(접속·git 없음)",
    "style_adapter.py": "'내 글 문체 참고값 보기' 공급자 — 읽기 기반 서비스와 순수 계산뿐이고 컨텍스트도 가져오지 않는다",
}
# 이 어댑터들이 가져오면 안 되는 이름(경로 조각) — 바깥에 닿는 길을 여는 관문·접속·git·발행 흐름
GATE_MODULES = {"capabilities", "external", "net", "gitrepo", "backend", "wiring", "doctor", "pages_flow", "pages_connect", "blogger_flow", "blogger_review", "naver_flow", "publish", "update", "check_pages_deploy"}


def service_provider_files(ui_dir):
    """`ui/*_adapter.py`·`ui/adapters.py` 가운데 서비스 공급자 클래스(`Service…`, 서비스 엔진 `ServiceEngine` 은 아니다)를 가진 파일 이름들."""
    found = []
    for path in sorted(list(Path(ui_dir).glob("*_adapter.py")) + [Path(ui_dir) / "adapters.py"]):
        if not path.is_file():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(node, ast.ClassDef) and node.name.startswith("Service") and node.name != "ServiceEngine" for node in ast.walk(tree)):
            found.append(path.name)
    return sorted(set(found))


def sweep_table(path=SWEEP_TEST):
    """`test_external_write_zero.py` 의 훑기 표(`for name, prefix in ((파일, 접두어), …)`)를 소스에서 읽어 {파일: 접두어}."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    function = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == SWEEP_FUNCTION)
    for node in ast.walk(function):
        if isinstance(node, ast.For) and isinstance(node.iter, ast.Tuple) and node.iter.elts and all(isinstance(item, ast.Tuple) and len(item.elts) == 2 for item in node.iter.elts):
            return dict(ast.literal_eval(node.iter))
    raise AssertionError("훑기 표를 찾지 못했다 — `test_external_write_zero.py` 의 모양이 바뀌었다")


def account(ui_dir, swept, other, local):
    """(어디에도 없는 파일들, 둘 이상에 든 파일들)."""
    files = service_provider_files(ui_dir)
    missing = [name for name in files if name not in swept and name not in other and name not in local]
    twice = [name for name in files if sum(name in table for table in (swept, other, local)) > 1]
    return missing, twice


def imported_parts(path):
    parts = set()
    for node in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            parts |= {piece for alias in node.names for piece in alias.name.split(".")}
        elif isinstance(node, ast.ImportFrom):
            parts |= set((node.module or "").split(".")) | {alias.name for alias in node.names}
    return parts


class AdapterFilesAreAllSweptTest(unittest.TestCase):
    def test_every_adapter_file_with_a_service_provider_is_in_exactly_one_table(self):
        swept = sweep_table()
        missing, twice = account(UI, swept, OTHER_SWEEPS, LOCAL_ONLY)
        self.assertEqual(missing, [], "서비스 공급자를 가진 어댑터 파일이 어느 표에도 없다 — `test_external_write_zero.py` 의 훑기 표에 더한다(공개 메서드 이름도 `expected` 에)")
        self.assertEqual(twice, [], "한 파일이 표 둘 이상에 있다")

    def test_the_glob_finds_at_least_the_eleven_known_adapter_files_so_it_is_not_an_empty_check(self):
        """느슨하게 — 개수를 못박지 않는다(Pages·Blogger 어댑터가 더해져도 이 시험은 그대로다). 알려진 열한 파일이 찾아지는지만 본다."""
        files = set(service_provider_files(UI))
        known = {"adapters.py", "backups_adapter.py", "blogs_adapter.py", "candidates_adapter.py", "drafts_adapter.py", "keys_adapter.py", "photo_adapter.py", "posts_adapter.py", "references_adapter.py",
                 "seeds_adapter.py", "style_adapter.py"}
        self.assertLessEqual(known, files, "알려진 어댑터 파일을 글롭이 못 찾았다 — 검사가 비어 간다")
        self.assertNotIn("ocr_adapter.py", files, "글자 읽기 어댑터는 `OcrAdapter` 라 이 규칙 밖이다(자기 관문 `LOCAL_OCR` 와 시험이 있다)")

    def test_no_table_line_is_stale(self):
        files = set(service_provider_files(UI))
        for name in sorted(set(sweep_table()) | set(OTHER_SWEEPS) | set(LOCAL_ONLY)):
            with self.subTest(file=name):
                self.assertIn(name, files, "표에 적힌 파일이 없어졌거나 `Service…` 클래스를 잃었다 — 낡은 줄을 지운다")

    def test_the_separately_swept_adapter_has_its_named_test_and_that_test_blocks_the_outside(self):
        for name, (test_file, test_class) in OTHER_SWEEPS.items():
            with self.subTest(file=name):
                text = (HERE / test_file).read_text(encoding="utf-8")
                tree = ast.parse(text)
                classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
                self.assertIn(test_class, classes, f"{test_file} 에 {test_class} 가 없다")
                body = ast.get_source_segment(text, classes[test_class]) or ""
                self.assertGreaterEqual(sum(1 for node in classes[test_class].body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")), 1)
                for word in ("socket", "Popen"):
                    self.assertIn(word, body, f"{test_class} 가 {word} 를 막지 않는다")

    def test_the_local_only_adapters_import_no_gate_connection_or_publish_module_and_have_a_reason(self):
        for name, reason in LOCAL_ONLY.items():
            with self.subTest(file=name):
                self.assertGreater(len(reason), 20)
                self.assertEqual(sorted(imported_parts(UI / name) & GATE_MODULES), [], "읽기·로컬뿐이라고 올린 어댑터가 접속·관문 모듈을 가져온다 — 훑기 표로 옮긴다")
                text = (UI / name).read_text(encoding="utf-8")
                for word in ("subprocess", "socket", "urllib", "webbrowser"):
                    self.assertNotIn(f"import {word}", text)

    def test_the_sweep_table_is_read_from_the_real_file_and_has_the_old_seven(self):
        old_seven = {"adapters.py": "home", "blogs_adapter.py": "blogs", "candidates_adapter.py": "candidates", "drafts_adapter.py": "drafts", "seeds_adapter.py": "seeds", "keys_adapter.py": "keys",
                     "backups_adapter.py": "backups"}
        table = sweep_table()
        self.assertEqual({name: table.get(name) for name in old_seven}, old_seven, "옛 일곱 줄은 그대로다(새 어댑터는 줄을 덧붙이기만 한다)")

    def test_the_detector_finds_a_new_adapter_file_that_is_in_no_table_and_ignores_files_without_a_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "adapters.py").write_text("class ServiceEngine:\n    pass\n\n\nclass ServiceHomeProvider:\n    pass\n", encoding="utf-8")
            (root / "new_adapter.py").write_text("class ServiceNewProvider:\n    def go(self, progress, cancelled):\n        pass\n", encoding="utf-8")
            (root / "plain_adapter.py").write_text("class Helper:\n    pass\n\n\nclass ServiceEngine:\n    pass\n", encoding="utf-8")
            (root / "both_adapter.py").write_text("class ServiceBothProvider:\n    pass\n", encoding="utf-8")
            self.assertEqual(service_provider_files(root), ["adapters.py", "both_adapter.py", "new_adapter.py"])
            missing, twice = account(root, {"adapters.py": "home"}, {}, {})
            self.assertEqual((missing, twice), (["both_adapter.py", "new_adapter.py"], []))
            missing, twice = account(root, {"adapters.py": "home", "both_adapter.py": "x"}, {"both_adapter.py": ("t.py", "T")}, {"new_adapter.py": "이유"})
            self.assertEqual((missing, twice), ([], ["both_adapter.py"]))

    def test_the_detector_sees_the_gate_import_in_a_local_only_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            for label, source in {"관문": "from .. import capabilities\n", "서비스 흐름": "from ..service import pages_flow\n", "접속 틀": "from ..net import client\n", "git": "from ..publish import gitrepo\n", "일반": "import json\nfrom ..errors import AppError\n"}.items():
                path = Path(tmp) / "x.py"
                path.write_text(source, encoding="utf-8")
                found = imported_parts(path) & GATE_MODULES
                self.assertEqual(bool(found), label != "일반", label)


if __name__ == "__main__":
    unittest.main()
