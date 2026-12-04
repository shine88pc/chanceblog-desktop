"""블로그 관리 '새 GitHub Pages 블로그' 폼의 **공개 주소 미리 채움**(INPUTS-2 B, 운영자 확인 073 ①, 결정 D-1128)의 순수 시험(PySide6 없이 돈다 — CI 와 같은 조건).

지키는 것(미리 채움의 규칙 — 빈 칸·덮어쓰기):
  1) 저장소 연결에서 만든 주소 제안(`BlogsData.site_address`)이 있으면 **새 GitHub 블로그 폼을 여는 그 한 번만, 빈 칸에만** 채운다. 네이버·Blogger 폼과 이미 저장한 블로그는 건드리지 않는다.
  2) 사용자가 쓴 글은 덮어쓰지 않는다 — 칸을 고치면 안내 한 줄이 사라지고, 칸을 비워도 다시 채우지 않으며, 폼이 열려 있는 동안 다시 읽어 제안이 바뀌어도 열린 폼은 그대로다.
  3) 미리 채운 값을 그대로 둔 폼은 사용자가 친 입력이 아니다 — 앱 닫기·첫 화면 확인이 세지 않는다(제안 이름과 같다). 고쳤다면 센다.
  4) 안내 한 줄은 정직하다 — 앱이 주소가 맞는지 확인하지 않고 사용자 지정 도메인이면 고쳐야 한다고 알린다. 저장은 사용자가 눌러야 하고 저장한 값은 칸에 있던 값이다.
  5) 제안을 만드는 어댑터(`site_address_of`)는 **파일만 읽는다**(저장소 연결 설정) — 연결이 없거나 읽을 수 없으면 빈 글이고(화면은 그대로 열린다) 아무것도 쓰지 않으며, 저장소 연결 부품은 함수 안에서 늦게 가져오고 읽기 함수 하나만 부른다.
실제 계정·저장소 이름은 이 시험에 없다(앱이 기대하는 저장소 이름은 상수에서 읽는다).
"""
import ast
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_support as ss  # noqa: E402

from chanceblog_desktop.publish import gitrepo  # noqa: E402
from chanceblog_desktop.ui import blogs_adapter  # noqa: E402
from chanceblog_desktop.ui.core import blog_form as bf  # noqa: E402
from chanceblog_desktop.ui.core import blogs, blogs_view, jobs, text  # noqa: E402
from test_ui_blogs_core import NEVER, SAFE, drive, load, new_controller, start_new  # noqa: E402,I001

T = text.T
ADDRESS = "https://example-owner.github.io/example-repo/"       # 예시 주소(실제 이름 아님)
ELSEWHERE = "https://other-owner.github.io/other-repo/"


def field(controller, name):
    return next(item for section in controller.view()["form"]["sections"] for item in section["fields"] if item["name"] == name)


def github(address=ADDRESS, **kwargs):
    """주소 제안을 알려 주는 가짜 공급자로 읽은 컨트롤러 → (컨트롤러, 새 GitHub 블로그 폼 슬롯)."""
    controller = new_controller("normal", site_address=address, **kwargs)
    return controller, start_new(controller, "github")


class PrefillRuleTest(unittest.TestCase):
    def test_a_new_github_form_gets_the_address_in_the_empty_field_with_one_honest_line(self):
        controller, key = github()
        view = field(controller, "blog_ref")
        self.assertEqual((key, view["value"], view["extra"]), ("github_pages", ADDRESS, T["blogs_ref_prefilled"]))
        self.assertEqual(controller.seeded_ref, {key: ADDRESS})
        self.assertEqual(controller.values(key)["blog_ref"], ADDRESS)

    def test_no_address_means_the_field_stays_empty_exactly_as_before(self):
        for empty in ("", None):
            with self.subTest(address=empty):
                controller = new_controller("normal", site_address=empty)
                start_new(controller, "github")
                view = field(controller, "blog_ref")
                self.assertEqual((view["value"], view["extra"], controller.seeded_ref), ("", "", {}))

    def test_the_other_kinds_are_not_touched(self):
        controller = new_controller("empty", site_address=ADDRESS)                            # 처음 모습 — 세 종류 모두 빈 슬롯이 있다
        for kind in ("naver", "blogger"):
            with self.subTest(kind=kind):
                key = start_new(controller, kind)
                view = field(controller, "blog_ref")
                self.assertEqual((view["value"], view["extra"]), ("", ""), "주소 제안은 GitHub 블로그에만 간다")
                self.assertNotIn(key, controller.seeded_ref)
                controller.revert()

    def test_a_saved_github_blog_keeps_its_own_value(self):
        controller = new_controller("normal", site_address=ADDRESS)
        key = start_new(controller, "github")
        controller.edit("blog_ref", ELSEWHERE)
        self.assertEqual(drive(controller, controller.start_save)[1], "ok")
        controller.select(key)
        view = field(controller, "blog_ref")
        self.assertEqual((view["value"], view["extra"]), (ELSEWHERE, ""), "이미 저장한 값 위에 제안을 얹지 않는다")
        self.assertEqual(controller.base_raw(key)["blog_ref"], ELSEWHERE)

    def test_typing_removes_the_line_and_the_users_text_is_never_overwritten(self):
        controller, key = github()
        controller.edit("blog_ref", ELSEWHERE)
        view = field(controller, "blog_ref")
        self.assertEqual((view["value"], view["extra"]), (ELSEWHERE, ""))
        controller.edit("blog_ref", "")
        view = field(controller, "blog_ref")
        self.assertEqual((view["value"], view["extra"]), ("", ""), "비운 칸을 다시 채우지 않는다")
        controller.edit("blog_ref", ADDRESS)
        view = field(controller, "blog_ref")
        self.assertEqual((view["value"], view["extra"]), (ADDRESS, ""), "직접 같은 주소를 쳐도 '미리 채웠어요' 줄은 돌아오지 않는다")

    def test_reading_again_while_the_form_is_open_does_not_change_it(self):
        controller, key = github()
        controller.edit("blog_ref", ELSEWHERE)
        provider = blogs.FakeBlogsProvider("normal", site_address=ADDRESS.replace("example", "changed"))
        load(controller, provider)
        self.assertEqual(controller.site_hint, ADDRESS.replace("example", "changed"))
        self.assertEqual(field(controller, "blog_ref")["value"], ELSEWHERE, "열린 폼의 값은 다시 읽어도 그대로")
        other, _ = github()
        load(other, blogs.FakeBlogsProvider("normal", site_address=""))
        self.assertEqual((field(other, "blog_ref")["value"], other.site_hint), (ADDRESS, ""), "제안이 사라져도 이미 채운 칸은 그대로")

    def test_a_new_form_after_cancelling_is_filled_again_once(self):
        controller, key = github()
        controller.edit("blog_ref", "")
        controller.revert()
        again = start_new(controller, "github")
        self.assertEqual((again, field(controller, "blog_ref")["value"]), (key, ADDRESS))

    def test_an_address_that_is_not_a_good_https_address_is_ignored(self):
        bad = ("http://example-owner.github.io/example-repo/", "https://example-owner.github.io/example repo/", " " + ADDRESS, ADDRESS + " ", "example-owner.github.io", "ftp://x.github.io/", "https://" + "a" * 600 + "/", "\n" + ADDRESS, 12345, ["a"])
        for address in bad:
            with self.subTest(address=address):
                controller = new_controller("normal", site_address=address)
                self.assertEqual(controller.site_hint, "")
                start_new(controller, "github")
                self.assertEqual(field(controller, "blog_ref")["value"], "")

    def test_the_line_says_the_app_does_not_check_the_address_and_it_can_be_edited(self):
        line = T["blogs_ref_prefilled"]
        self.assertIn("확인하지 않아요", line)
        self.assertIn("직접 고쳐", line)
        self.assertIn("미리 채웠어요", line)
        self.assertFalse(any(char.isdigit() for char in line), "숫자 없는 문장 — 문서 사실과 어긋날 숫자가 없다")


class UnsavedAndSaveTest(unittest.TestCase):
    def test_an_untouched_prefilled_form_is_not_unsaved_input_but_a_changed_one_is(self):
        controller, key = github()
        self.assertFalse(controller.has_unsaved())
        self.assertFalse(controller.surface_unsaved())
        self.assertIsNone(controller.close_dialog())
        controller.edit("blog_ref", ELSEWHERE)
        self.assertTrue(controller.has_unsaved())
        self.assertTrue(controller.surface_unsaved())
        controller.edit("blog_ref", ADDRESS)
        self.assertFalse(controller.has_unsaved(), "처음 채운 값과 같아지면 사용자가 친 입력으로 세지 않는다")
        controller.edit("display_name", "내가 정한 이름")
        self.assertTrue(controller.has_unsaved())

    def test_saving_a_prefilled_form_stores_the_address_the_field_showed(self):
        controller, key = github()
        status, outcome, _ = drive(controller, controller.start_save)
        self.assertEqual((status, outcome), ("started", "ok"))
        self.assertEqual(controller.base_raw(key)["blog_ref"], ADDRESS)
        self.assertEqual((controller.seeded_ref, controller.ref_notes), ({}, {}), "저장하면 미리 채운 표시도 없어진다")

    def test_cancelling_a_new_form_forgets_the_prefill(self):
        controller, key = github()
        controller.revert()
        self.assertEqual((controller.seeded_ref, controller.ref_notes), ({}, {}))
        self.assertNotIn(key, controller.drafts)


class AdapterReadTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def ctx(self, repo="chanceblog"):
        return ss.make_ctx(str(self.tmp), repo=repo)

    def connect(self, ctx, origin=None, head="ref: refs/heads/main"):
        folder = Path(ctx.repo_path())
        origin = origin or f"https://github.com/{gitrepo.EXPECTED_OWNER}/{gitrepo.EXPECTED_REPO}.git"
        (folder / ".git").mkdir(parents=True, exist_ok=True)
        (folder / ".git" / "config").write_text(f'[core]\n\tbare = false\n[remote "origin"]\n\turl = {origin}\n', encoding="utf-8")
        (folder / ".git" / "HEAD").write_text(head + "\n", encoding="utf-8")

    def expected(self):
        return f"https://{gitrepo.EXPECTED_OWNER.lower()}.github.io/{gitrepo.EXPECTED_REPO}/"

    def test_a_connected_repository_gives_the_project_site_address(self):
        ctx = self.ctx()
        self.connect(ctx)
        self.assertEqual(blogs_adapter.site_address_of(ctx), self.expected())

    def test_every_way_the_connection_cannot_be_read_gives_an_empty_text_and_no_error(self):
        self.assertEqual(blogs_adapter.site_address_of(self.ctx(repo=None)), "", "저장소를 연결하지 않았다")
        self.assertEqual(blogs_adapter.site_address_of(self.ctx()), "", "연결은 했지만 폴더에 올리는 곳 설정(.git/config)이 없다")

    def test_another_origin_or_another_branch_or_a_broken_settings_file_gives_an_empty_text(self):
        for label, change in (("another origin", {"origin": "https://github.com/someone-else/another-repo.git"}), ("not on the main branch", {"head": "ref: refs/heads/other-branch"})):
            with self.subTest(label), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                self.tmp = Path(folder)
                ctx = self.ctx()
                self.connect(ctx, **change)
                self.assertEqual(blogs_adapter.site_address_of(ctx), "")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            self.tmp = Path(folder)
            ctx = self.ctx()
            self.connect(ctx)
            Path(ctx.workspace.settings_path).write_text("{ 깨진 설정", encoding="utf-8")
            self.assertEqual(blogs_adapter.site_address_of(ctx), "", "설정 파일이 깨졌어도 블로그 관리 화면은 열린다 — 제안만 없다")

    def test_reading_the_address_writes_nothing_and_the_provider_hands_it_over_on_a_read_only(self):
        ctx = self.ctx()
        self.connect(ctx)
        provider = blogs_adapter.ServiceBlogsProvider(context_factory=lambda data_dir=None: ctx)
        before = ss.tree_snapshot(Path(ctx.workspace.root).parent)
        data = provider.load_blogs(SAFE, NEVER)
        self.assertEqual(data.site_address, self.expected())
        self.assertEqual(ss.tree_snapshot(Path(ctx.workspace.root).parent), before, "읽기는 파일도 폴더도 만들지 않는다")
        controller = blogs_view.BlogsController(provider, jobs.JobRunner())
        controller.apply_loaded(data)
        controller.open_picker()
        controller.start_adding("github")
        self.assertEqual(field(controller, "blog_ref")["value"], self.expected())

    def test_the_provider_without_a_connection_loads_as_before_with_an_empty_hint(self):
        ctx = self.ctx(repo=None)
        provider = blogs_adapter.ServiceBlogsProvider(context_factory=lambda data_dir=None: ctx)
        data = provider.load_blogs(SAFE, NEVER)
        self.assertEqual((data.site_address, data.state), ("", "missing"))

    def test_a_write_does_not_read_the_connection_and_its_data_has_an_empty_hint(self):
        ctx = self.ctx()
        self.connect(ctx)
        provider = blogs_adapter.ServiceBlogsProvider(context_factory=lambda data_dir=None: ctx)
        data = provider.load_blogs(SAFE, NEVER)
        outcome = provider.save_blog("naver_a", {"display_name": "예시 블로그", "blog_ref": "example-blog"}, data.version, SAFE, NEVER)
        self.assertEqual(outcome.data.site_address, "")


class AdapterSourceTest(unittest.TestCase):
    SOURCE = (ROOT / "src" / "chanceblog_desktop" / "ui" / "blogs_adapter.py").read_text(encoding="utf-8")

    def test_the_connection_part_is_imported_late_and_only_its_read_function_is_called(self):
        tree = ast.parse(self.SOURCE)
        top = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        names = {alias.name for node in top for alias in node.names} | {node.module or "" for node in top if isinstance(node, ast.ImportFrom)}
        self.assertFalse({name for name in names if "pages_connect" in name}, "저장소 연결 부품은 맨 위에서 가져오지 않는다(앱 시작이 불러오지 않게)")
        inside = [node for function in ast.walk(tree) if isinstance(function, ast.FunctionDef) for node in ast.walk(function) if isinstance(node, ast.ImportFrom) and any(alias.name == "pages_connect" for alias in node.names)]
        self.assertEqual(len(inside), 1)
        used = sorted({f"{node.value.id}.{node.attr}" for node in ast.walk(tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "pages_connect"})
        self.assertEqual(used, ["pages_connect.read_connection"])

    def test_the_provider_still_calls_exactly_the_four_service_functions_of_the_profile_file(self):
        tree = ast.parse(self.SOURCE)
        used = sorted({f"{node.value.id}.{node.attr}" for node in ast.walk(tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "service"})
        self.assertEqual(used, ["service.ProfileProblems", "service.clear_slot", "service.clone_slot", "service.read_snapshot", "service.save_slot"])

    def test_the_hint_is_checked_by_the_same_rule_the_field_uses(self):
        spec = bf.SPEC["blog_ref"]
        self.assertEqual((bf.problem_of(spec, ADDRESS), bf.ref_kind_problem("github", ADDRESS)), ("", ""))
        self.assertEqual(blogs_view.BlogsController._clean_hint(ADDRESS), ADDRESS)
        self.assertEqual(blogs_view.BlogsController._clean_hint("http://a.github.io/"), "")


if __name__ == "__main__":
    unittest.main()
