"""GitHub Pages 공개 주소 만들기 — 순수 규칙 시험(INPUTS-2 A, 운영자 확인 073 ①, 결정 D-1122). PySide6 없이 돈다(CI 와 같은 조건).

글자만 다루는 규칙이라 접속·파일이 없다. 지키는 것:
  1) 소유자 이름은 GitHub 계정 이름 규칙(영문·숫자·하이픈, 39자 이하, 처음·끝·연속 하이픈 없음), 저장소 이름은 영문·숫자·`_-.` 100자 이하(점으로 시작하거나 `.git` 으로 끝나지 않음) — 하나라도 어긋나면 빈 글.
  2) `<소유자>.github.io` 저장소(대소문자 무시)는 맨 위 주소, 그 밖의 저장소는 `…github.io/<저장소>/` 이다. 호스트는 소문자, 저장소 이름은 적힌 대로.
  3) 올리는 곳 주소는 GitHub 의 세 모양(`https`·`git@`·`ssh://`)만 받고, 다른 호스트·`http`·덧붙은 경로·질의·`#`·포트·공백·닮은 글자는 받지 않는다. 앱의 연결 확인 규칙(`gitrepo.EXPECTED_ORIGIN`)이 받는 모양은 모두 받는다.
  4) 만든 주소는 블로그 추가의 'GitHub Pages' 칸 규칙을 그대로 지나고(칸을 거절하는 주소를 미리 채우지 않는다), 앱이 쓰는 사이트 호스트(`pages_site`)와 같은 호스트다.
"""
import ast
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from chanceblog_desktop.net import endpoints  # noqa: E402
from chanceblog_desktop.publish import gitrepo  # noqa: E402
from chanceblog_desktop.ui.core import blog_form, site_address as sa  # noqa: E402

SRC = ROOT / "src" / "chanceblog_desktop" / "ui" / "core"


class SiteAddressTest(unittest.TestCase):
    def test_a_project_repository_gets_the_repository_path_and_a_user_site_gets_the_top_address(self):
        self.assertEqual(sa.site_address("shine88pc", "chanceblog"), "https://shine88pc.github.io/chanceblog/")
        self.assertEqual(sa.site_address("example-owner", "example-owner.github.io"), "https://example-owner.github.io/")
        self.assertEqual(sa.site_address("Example-Owner", "EXAMPLE-owner.GitHub.IO"), "https://example-owner.github.io/", "사용자 사이트 판정은 대소문자를 가리지 않는다")
        self.assertEqual(sa.site_address("Example-Owner", "My_Blog.v2"), "https://example-owner.github.io/My_Blog.v2/", "호스트는 소문자, 저장소 이름은 적힌 대로")
        self.assertEqual(sa.site_address("a", "b"), "https://a.github.io/b/")
        self.assertEqual(sa.site_address("example-owner", "other.github.io"), "https://example-owner.github.io/other.github.io/", "남의 이름의 .github.io 저장소는 사용자 사이트가 아니다")

    def test_every_address_is_https_ends_with_a_slash_and_has_a_lowercase_pages_host(self):
        for owner, repo in (("shine88pc", "chanceblog"), ("A-b", "R"), ("Example-Owner", "example-owner.github.io"), ("x" * 39, "y" * 100)):
            address = sa.site_address(owner, repo)
            self.assertTrue(address.startswith("https://") and address.endswith("/"), address)
            host = address[len("https://"):].split("/")[0]
            self.assertEqual((host, host.endswith(".github.io")), (host.lower(), True))
            self.assertEqual(blog_form.ref_kind_problem("github", address), "", "블로그 추가 칸이 받는 주소다")
            self.assertEqual(blog_form._ref_problem(address), "", "서비스의 블로그 ID 규칙도 지난다")

    def test_owner_rules(self):
        good = ("a", "A", "0", "a-b", "a1-b2-c3", "x" * 39, "Shine88PC")
        bad = ("", "-a", "a-", "a--b", "-", "a_b", "a.b", "a b", " a", "a ", "a/b", "a" + chr(10), "x" * 40, "a" + chr(0xAC00), "a" + chr(0xFF41), "a" + chr(0x212A), "a" + chr(0x17F), "a@b", "a%41", None, 5, ["a"], b"a")
        for owner in good:
            with self.subTest("좋은 소유자", owner=owner):
                self.assertNotEqual(sa.site_address(owner, "repo"), "")
        for owner in bad:
            with self.subTest("나쁜 소유자", owner=owner):
                self.assertEqual(sa.site_address(owner, "repo"), "")

    def test_repository_rules(self):
        good = ("r", "R", "0", "_x", "-x", "a.b", "a..b", "a-b_c.d", "y" * 100, "x.gitx", "x.github")
        bad = ("", ".", "..", ".hidden", ".github", "x.git", "X.GIT", "a b", "a/b", "a?b", "a#b", "a%41", "a" + chr(10), "a" + chr(0xAC00), "y" * 101, "a:b", "a@b", "a" + chr(92) + "b", None, 5, ["a"], b"a")
        for repo in good:
            with self.subTest("좋은 저장소", repo=repo):
                self.assertEqual(sa.site_address("owner", repo), f"https://owner.github.io/{repo}/")
        for repo in bad:
            with self.subTest("나쁜 저장소", repo=repo):
                self.assertEqual(sa.site_address("owner", repo), "")

    def test_the_apps_own_repository_gives_the_host_of_the_site_check_the_app_already_uses(self):
        address = sa.site_address(gitrepo.EXPECTED_OWNER, gitrepo.EXPECTED_REPO)
        self.assertEqual(address, f"https://{gitrepo.EXPECTED_OWNER.lower()}.github.io/{gitrepo.EXPECTED_REPO}/")
        self.assertEqual(address[len("https://"):].split("/")[0], endpoints.ENDPOINTS["pages_site"].host, "앱이 접속할 수 있는 사이트 호스트와 같다")


class OriginTest(unittest.TestCase):
    OWNER, REPO = "example-owner", "example-repo"
    WANT = "https://example-owner.github.io/example-repo/"

    def test_the_three_github_forms_give_the_same_address(self):
        forms = (
            "https://github.com/example-owner/example-repo", "https://github.com/example-owner/example-repo.git", "https://github.com/example-owner/example-repo/", "https://github.com/example-owner/example-repo.git/",
            "https://user@github.com/example-owner/example-repo.git", "https://user:token@github.com/example-owner/example-repo", "https://***@github.com/example-owner/example-repo.git",
            "git@github.com:example-owner/example-repo", "git@github.com:example-owner/example-repo.git", "git@github.com:example-owner/example-repo.git/",
            "ssh://git@github.com/example-owner/example-repo", "ssh://git@github.com/example-owner/example-repo.git", "HTTPS://GitHub.com/example-owner/example-repo", "https://GITHUB.COM/example-owner/example-repo.GIT",
        )
        for origin in forms:
            with self.subTest(origin):
                self.assertEqual(sa.address_from_origin(origin), self.WANT)

    def test_a_user_site_repository_in_an_origin_gives_the_top_address(self):
        self.assertEqual(sa.address_from_origin("https://github.com/example-owner/example-owner.github.io.git"), "https://example-owner.github.io/")

    def test_everything_the_connection_check_accepts_is_accepted_here_with_the_same_address(self):
        owner, repo = gitrepo.EXPECTED_OWNER, gitrepo.EXPECTED_REPO
        forms = (f"https://github.com/{owner}/{repo}", f"https://github.com/{owner}/{repo}.git", f"https://github.com/{owner}/{repo}/", f"https://someone@github.com/{owner}/{repo}.git",
                 f"git@github.com:{owner}/{repo}.git", f"ssh://git@github.com/{owner}/{repo}.git")
        for origin in forms:
            with self.subTest(origin):
                self.assertTrue(gitrepo.EXPECTED_ORIGIN.match(origin), "전제 — 앱의 연결 확인이 받는 모양")
                self.assertEqual(sa.address_from_origin(origin), sa.site_address(owner, repo))

    def test_other_hosts_schemes_paths_and_lookalikes_are_not_accepted(self):
        base = "example-owner/example-repo"
        bad = (
            "", " ", None, 5, ["https://github.com/" + base], b"https://github.com/" + base.encode(),
            "http://github.com/" + base, "ftp://github.com/" + base, "file:///c:/" + base, "github.com/" + base, "//github.com/" + base, "git+https://github.com/" + base, "https:/github.com/" + base,
            "https://gitlab.com/" + base, "https://github.com.evil.example/" + base, "https://evilgithub.com/" + base, "https://github.com@evil.example/" + base, "https://evil@github.com.evil.example/" + base,
            "https://www.github.com/" + base, "https://github.com:443/" + base, "https://g" + chr(0x131) + "thub.com/" + base, "https://github" + chr(0x2024) + "com/" + base,
            "https://github.com/example-owner", "https://github.com/" + base + "/extra", "https://github.com/" + base + "/tree/main", "https://github.com/" + base + "?x=1", "https://github.com/" + base + "#top",
            "https://github.com//" + base, "https://github.com/" + base + ".git.git", "https://github.com/" + base + ".git?x", " https://github.com/" + base, "https://github.com/" + base + " ", "https://github.com/" + base + chr(10),
            "https://github.com/ex ample/" + "example-repo", "https://github.com/-owner/example-repo", "https://github.com/owner-/example-repo", "https://github.com/own--er/example-repo", "https://github.com/" + chr(0x212A) + "/example-repo",
            "git@github.com/" + base, "git@gitlab.com:" + base, "git@github.com:" + base + "/extra", "ssh://git@github.com:22/" + base, "ssh://github.com/" + base, "ssh://user@github.com/" + base,
            "https://github.com/" + "o" * 40 + "/example-repo", "https://github.com/example-owner/" + "r" * 101, "https://" + "u" * 400 + "@github.com/" + base, "x" * 301,
        )
        for origin in bad:
            with self.subTest(origin=repr(origin)[:80]):
                self.assertEqual(sa.address_from_origin(origin), "")

    def test_the_origin_length_limit_is_exactly_three_hundred_characters(self):
        """한도(300자)의 경계(A-fix2, 시험 Q 검증자 Q35) — 사용자 정보를 길게 붙인 올바른 모양으로 잰다: 한도 그대로는 받고 한 글자라도 넘으면 안 받는다.
        (위 '받지 않는 모양' 의 301자 글은 모양이 틀려서 한도와 상관없이 거절되므로 한도 경계를 못 보았다.)"""
        tail = "@github.com/example-owner/example-repo.git"

        def padded(length):
            return "https://" + "u" * (length - len("https://") - len(tail)) + tail

        self.assertEqual(sa.MAX_ORIGIN, 300)
        for length, want in ((299, self.WANT), (300, self.WANT), (301, ""), (302, ""), (350, ""), (351, "")):
            with self.subTest(length=length):
                origin = padded(length)
                self.assertEqual(len(origin), length)
                self.assertEqual(sa.address_from_origin(origin), want)

    def test_a_masked_user_part_that_hides_the_whole_origin_is_not_guessed(self):
        self.assertEqual(sa.address_from_origin("(가려짐)"), "")
        self.assertEqual(sa.address_from_origin("https://github.com/***/***"), "")


class SourceTest(unittest.TestCase):
    def test_the_file_imports_only_re_and_calls_nothing_that_connects_or_reads_files(self):
        tree = ast.parse((SRC / "site_address.py").read_text(encoding="utf-8"))
        imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        imported |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertEqual(sorted(imported), ["__future__", "re"])
        called = {node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))}
        self.assertEqual(called & {"open", "print", "read_text", "read_bytes", "urlopen", "socket", "getenv"}, set())


if __name__ == "__main__":
    unittest.main()
