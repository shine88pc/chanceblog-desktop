"""블로그 주소 해석기 전체 표(UXREG-A WIP3, 결정 D-1150 이후) — `safe_host.py`(호스트를 안전하게 읽는 중립 부품)와
`ui/core/blog_address.py`(종류 판정)·`ui/core/blog_address_text.py`(쉬운 문장)의 시험이다.

지키는 것:
  1) 정상 주소 다섯 종류(관리 화면·blogspot 공개·사용자 지정 도메인·GitHub Pages·네이버)가 종류·값·알림까지 정확히 읽힌다.
  2) 혼동·위험 주소는 이유 이름표와 함께 거절된다 — 방식 속임·자격증명(@)·IP·내부 이름·유니코드 닮은 글자·
     위장 호스트(`blogger.com.evil.com` 등)·길과 질의가 서로 다른 식별자를 말하는 주소·마크다운 링크.
  3) 주소로 사이트에 접속하지 않는다 — 세 파일은 접속·파일·환경 변수를 가져오지 않는다(순수성, 소스 훑기).
  4) 문구 키는 이유·알림 이름표와 하나씩 짝이고, 금지 표현이 없고, 사용자 입력이 문장에 들어가지 않는다.
  5) 응답 `url` 에서 호스트만 꺼내는 `blog_host` 는 못 읽으면 `None` 이고 원래 글을 내보내지 않는다(WIP4 의 응답 표와 짝).
접속·파일·창 없이 돈다.
"""
import ast
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop import safe_host as sh  # noqa: E402
from chanceblog_desktop.ui.core import blog_address as ba  # noqa: E402
from chanceblog_desktop.ui.core.blog_address_text import BLOG_ADDRESS_T  # noqa: E402
from chanceblog_desktop.ui.core.text import FORBIDDEN, T  # noqa: E402

SRC = ROOT / "src" / "chanceblog_desktop"

# (붙여 넣은 글, 종류, 호스트, 번호, 소유자, 저장소, 네이버 아이디, 알림들)
OK = (
    ("https://www.blogger.com/blog/posts/1234567890", "blogger_admin", "www.blogger.com", "1234567890", "", "", "", ()),
    ("https://blogger.com/blog/settings/1234567890?hl=ko", "blogger_admin", "www.blogger.com", "1234567890", "", "", "", ()),
    ("https://draft.blogger.com/blog/posts/1234567890", "blogger_admin", "www.blogger.com", "1234567890", "", "", "", ("draft_host",)),
    ("https://www.blogger.com/blog/post/edit/1234567890/555", "blogger_admin", "www.blogger.com", "1234567890", "", "", "", ()),
    ("https://www.blogger.com/blog/page/edit/1234567890/555", "blogger_admin", "www.blogger.com", "1234567890", "", "", "", ()),
    ("https://www.blogger.com/blogger.g?blogID=987654321#allposts", "blogger_admin", "www.blogger.com", "987654321", "", "", "", ()),
    ("https://www.blogger.com/blog/posts/123?blogID=123", "blogger_admin", "www.blogger.com", "123", "", "", "", ()),
    ("https://www.blogger.com/blog/posts/0123", "blogger_admin", "www.blogger.com", "123", "", "", "", ()),   # 앞 0 은 떼고 읽는다(목록 번호와 맞추기 위해)
    ("https://example-one.blogspot.com/", "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),
    ("https://example-one.blogspot.kr/2026/01/post.html", "blogger_public", "example-one.blogspot.kr", "", "", "", "", ("path_dropped",)),
    ("example-one.blogspot.co.uk", "blogger_public", "example-one.blogspot.co.uk", "", "", "", "", ("scheme_added",)),
    ("http://example-one.blogspot.com/", "blogger_public", "example-one.blogspot.com", "", "", "", "", ("http_upgraded",)),
    ("HTTPS://EXAMPLE-ONE.BLOGSPOT.COM./", "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),
    ("https://example-one.blogspot.com:443/", "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),
    ("https://example-one.blogspot.com:0443/", "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),   # 포트는 값으로 본다
    ("https://blog.example.org/", "custom_domain", "blog.example.org", "", "", "", "", ()),
    ("https://www.example.org/some/post", "custom_domain", "www.example.org", "", "", "", "", ("path_dropped",)),
    ("https://xn--bcher-kva.example/", "custom_domain", "xn--bcher-kva.example", "", "", "", "", ()),   # 실제로 풀리는 퓨니코드는 받는다
    ("https://owner.github.io/", "pages", "owner.github.io", "", "owner", "owner.github.io", "", ()),
    ("https://owner.github.io/my-repo/", "pages", "owner.github.io", "", "owner", "my-repo", "", ()),
    ("https://owner.github.io/my-repo.git", "pages", "owner.github.io", "", "owner", "my-repo", "", ()),
    ("https://owner.github.io/my-repo/some/post", "pages", "owner.github.io", "", "owner", "my-repo", "", ("path_dropped",)),
    ("https://github.com/Owner/My-Repo", "pages", "owner.github.io", "", "Owner", "My-Repo", "", ()),
    ("https://www.github.com/owner/my-repo.git", "pages", "owner.github.io", "", "owner", "my-repo", "", ()),
    ("https://blog.naver.com/example-blog", "naver", "blog.naver.com", "", "", "", "example-blog", ()),
    ("https://blog.naver.com/example-blog/223456789", "naver", "blog.naver.com", "", "", "", "example-blog", ("path_dropped",)),
    ("https://m.blog.naver.com/example-blog", "naver", "m.blog.naver.com", "", "", "", "example-blog", ()),
    ("https://blog.naver.com/PostList.naver?blogId=example-blog&categoryNo=3", "naver", "blog.naver.com", "", "", "", "example-blog", ()),
    ("https://blog.naver.com/example-blog?blogId=EXAMPLE-BLOG", "naver", "blog.naver.com", "", "", "", "example-blog", ()),
    # 다듬기 — 앞뒤 공백·꺾쇠·괄호·따옴표·문장 끝 부호
    ("  https://example-one.blogspot.com/  ", "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),
    ("<https://example-one.blogspot.com/>", "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),
    ("(https://example-one.blogspot.com/)", "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),
    ('"https://example-one.blogspot.com/"', "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),
    ("https://example-one.blogspot.com。", "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),
    ("내 블로그는 https://example-one.blogspot.com/ 입니다", "blogger_public", "example-one.blogspot.com", "", "", "", "", ("multiple",)),
    ("https://example-one.blogspot.com?redirect=https://evil.example/", "blogger_public", "example-one.blogspot.com", "", "", "", "", ()),   # 질의 속 주소는 호스트가 분명하다
)

# (붙여 넣은 글, 이유 이름표)
BAD = (
    ("", "empty"), ("   ", "empty"), (None, "empty"), (123, "empty"),
    ("x" * 2001, "too_long"), ("https://" + "a" * 493 + ".com/", "too_long"),
    ("https://example-one.blogspot.com/\u200b", "control"), ("https://exa\ufeffmple.com/", "control"),
    ("https://example-one.blogspot.com\u00a0https://evil.example/", "control"),   # 유니코드 공백으로 조각내지 않는다
    ("https://example-one.blogspot.com\u3000", "control"),
    ("javascript:alert(1)", "scheme"), ("data:text/html,hi", "scheme"), ("file:///etc/passwd", "scheme"),
    ("ftp://example.com/", "scheme"), ("mailto:a@example.com", "scheme"), ("view-source:https://example.com/", "scheme"),
    ("//example-one.blogspot.com/", "scheme"), ("https:/example-one.blogspot.com", "scheme"), ("https:example-one.blogspot.com", "scheme"),
    ("git@github.com:owner/repo.git", "scheme"),
    ("https://", "no_host"), ("https:///blog/posts/123", "no_host"),
    ("https://user:pw@example-one.blogspot.com/", "userinfo"), ("https://example-one.blogspot.com@evil.example/", "userinfo"),
    ("https://example-one.blogspot.com:8080/", "port"), ("http://example-one.blogspot.com:443/", "port"),
    ("https://example.com:123456/", "port"),
    ("http://127.0.0.1/", "ip"), ("http://127.1/", "ip"), ("http://2130706433/", "ip"), ("http://0x7f000001/", "ip"),
    ("http://0177.0.0.1/", "ip"), ("http://[::1]/", "ip"), ("https://example.123/", "ip"),
    ("http://localhost/", "local"), ("https://printer.local/", "local"), ("https://metadata.google.internal/", "local"),
    ("https://nas.home.arpa/", "local"), ("https://intranet.corp/", "local"),
    ("https://example/", "no_dot"), ("example", "no_dot"),
    ("https://한글.blogspot.com/", "non_ascii"), ("https://example-one。blogspot.com/", "non_ascii"),
    ("https://exаmple.com/", "non_ascii"),   # 키릴 а 닮은 글자
    ("https://-example.com/", "bad_host"), ("https://example-.com/", "bad_host"), ("https://exa_mple.com/", "bad_host"),
    ("https://example..com/", "bad_host"), ("https://example.c/", "bad_host"), ("https://" + "a" * 64 + ".com/", "bad_host"),
    ("https://example.com../", "bad_host"), ("https://xn--a.blogspot.com/", "bad_host"),
    ("https://https://example-one.blogspot.com/", "confusing"),
    ("https://evil.example\\@example-one.blogspot.com", "confusing"),
    ("https://example%2eone.blogspot.com/", "confusing"),
    ("[https://example-one.blogspot.com/](https://evil.example/)", "confusing"),   # 마크다운 링크 — 보이는 글과 가는 곳이 다르다
    ("https://example-one.blogspot.com/https://evil.example/", "confusing"),       # 길 속에 주소가 또 있다
    ("https://a.blogspot.com.evil.example/", "blogspot_shape"), ("https://a.b.blogspot.com/", "blogspot_shape"),
    ("https://blogspot.com/", "blogspot_shape"), ("https://a.blogspot.xyz/", "blogspot_shape"),
    ("https://www.blogspot.com/", "blogspot_shape"),
    ("https://a.blogspot.co.kr/", "blogspot_shape"),   # 알려진 한계 — 나라 끝 목록에 `co.kr` 이 없다(더하려면 결정 행이 먼저)
    ("https://www.blogger.com/", "blogger_page"), ("https://www.blogger.com/blog/posts/abc", "blogger_page"),
    ("https://www.blogger.com/foo/blog/posts/123", "blogger_page"),   # 관리 화면 모양은 맨 앞에서만 읽는다
    ("https://www.blogger.com/blog/posts/123?blogID=999", "blogger_page"),   # 길과 질의가 다른 번호를 말한다
    ("https://www.blogger.com/blog/posts/123?blogID=999&blogId=888", "blogger_page"),
    ("https://foo.blogger.com/blog/posts/123", "blogger_page"),   # 위장 호스트
    ("https://www.blogger.com.evil.example/blog/posts/123", "blogger_page"),
    ("https://blogger.com.evil.example/blog/posts/123", "blogger_page"),
    ("https://github.io/", "pages_shape"), ("https://a.b.github.io/repo", "pages_shape"),
    ("https://gist.github.com/owner/abc", "pages_shape"), ("https://api.github.com/repos/owner/repo", "pages_shape"),
    ("https://github.com/owner", "pages_shape"), ("https://owner.github.io.evil.example/repo", "pages_shape"),
    ("https://naver.com/example-blog", "naver_shape"), ("https://cafe.naver.com/example-blog", "naver_shape"),
    ("https://blog.naver.com/", "naver_shape"), ("https://blog.naver.com/PostList.naver?blogId=", "naver_shape"),
    ("https://blog.naver.com/my-id?blogId=other-id", "naver_shape"),   # 길과 질의가 다른 아이디를 말한다
    ("https://blog.naver.com.evil.example/my-id", "naver_shape"),
    ("https://www.blogger.com/blog/posts/123/../999", "confusing"),   # 브라우저는 `..` 구간을 지우고 읽는다 — 두 읽기가 갈린다
    ("https://www.blogger.com/blog/posts/123/%2e%2e/999", "confusing"),
    ("https://blog.naver.com/my-id/../other-id", "confusing"),
    ("https://github.com/owner/repo/../other-repo", "confusing"),
    ("https://www.blogger.com/blog/posts/12\t3", "control"),   # 브라우저는 주소 속 탭을 지우고 읽는다
    ("https://a.blogspot.com\t@evil.example/", "control"),
    ("a.blogspot.com https://evil.example/", "confusing"),
    ("https://example-one.blogspot.com/post](x", "confusing"),   # 마크다운 링크 모양만으로도 거절한다
    ("https://www.blogger.com/blog/posts/123/..", "confusing"),   # 끝의 `/..` 도 다듬기에 지워지기 전에 거절한다
    ("https://blog.naver.com/other-id/..", "confusing"),
    ("https://a.blogspot.com/ evil.example:443", "confusing"),
    ('https://www.blogger.com/blog/posts/123/.."', "confusing"),   # 다듬기 문자(따옴표·。) 뒤의 `/..` 도 거절한다
    ("https://www.blogger.com/blog/posts/123/..。", "confusing"),
    ('https://blog.naver.com/other-id/.."', "confusing"),   # 서로 다른 주소가 둘 이상이면 어느 것인지 가릴 수 없다
)


class ResolveOkTest(unittest.TestCase):
    def test_the_table(self):
        for text, kind, host, number, owner, repo, naver_id, notices in OK:
            with self.subTest(text=text):
                found = ba.resolve(text)
                self.assertIsInstance(found, ba.Address, found)
                self.assertEqual((found.kind, found.host, found.number, found.owner, found.repo, found.naver_id, found.notices),
                                 (kind, host, number, owner, repo, naver_id, notices))
                self.assertEqual(len(found.notice_texts), len(notices))

    def test_every_notice_is_reachable_from_the_table(self):
        seen = {notice for row in OK for notice in row[7]}
        self.assertEqual(seen, set(ba.NOTICE_CODES))


class ResolveBadTest(unittest.TestCase):
    def test_the_table(self):
        for text, code in BAD:
            with self.subTest(text=repr(text)[:60]):
                found = ba.resolve(text)
                self.assertIsInstance(found, ba.AddressProblem, found)
                self.assertEqual(found.code, code)
                self.assertTrue(found.text)

    def test_every_problem_code_is_reachable_from_the_table(self):
        self.assertEqual({code for _text, code in BAD} | {"wrong_kind"}, set(ba.PROBLEM_CODES))

    def test_resolve_never_raises(self):
        for value in (None, 0, 1.5, b"https://a.blogspot.com", ["x"], {"a": 1}, object()):
            self.assertIsInstance(ba.resolve(value), ba.AddressProblem)


class WantTest(unittest.TestCase):
    def test_wrong_kind_names_both_kinds(self):
        found = ba.resolve("https://blog.naver.com/example-blog", want="blogger")
        self.assertEqual((found.code, found.found, found.wanted), ("wrong_kind", "naver", "blogger"))
        self.assertIn("네이버 블로그", found.text)
        self.assertIn("Blogger 블로그", found.text)

    def test_custom_domain_is_shape_for_github_and_naver(self):
        self.assertEqual(ba.resolve("https://blog.example.org/", want="github").code, "pages_shape")
        self.assertEqual(ba.resolve("https://blog.example.org/", want="naver").code, "naver_shape")
        self.assertIsInstance(ba.resolve("https://blog.example.org/", want="blogger"), ba.Address)

    def test_matching_and_unknown_want_pass(self):
        self.assertIsInstance(ba.resolve("https://owner.github.io/repo", want="github"), ba.Address)
        self.assertIsInstance(ba.resolve("https://owner.github.io/repo", want="모르는종류"), ba.Address)
        self.assertIsInstance(ba.resolve("https://owner.github.io/repo"), ba.Address)


class SameBlogHostTest(unittest.TestCase):
    def test_the_table(self):
        cases = (
            ("https://example-one.blogspot.com/", "example-one.blogspot.kr", True),    # blogspot 나라 끝은 달라도 같은 블로그
            ("https://example-one.blogspot.com/", "https://example-two.blogspot.com/", False),
            ("https://www.example.org/", "https://example.org/", True),
            ("https://www.a.example.org/", "https://a.example.org/", True),
            ("https://blog.example.org/", "https://example.org/", False),
            ("https://www.blogger.com/blog/posts/123", "https://www.blogger.com/blog/posts/123", True),
            ("https://www.blogger.com/blog/posts/123", "https://www.blogger.com/blog/posts/999", False),
            ("https://www.blogger.com/blog/posts/123", "https://example-one.blogspot.com/", False),   # 관리 화면과 공개 주소는 호스트만으로 견주지 않는다
            ("https://blog.naver.com/My-Id", "https://m.blog.naver.com/my-id", True),
            ("https://blog.naver.com/my-id", "https://blog.naver.com/other", False),
            ("https://owner.github.io/My-Repo", "https://github.com/owner/my-repo", True),
            ("https://owner.github.io/repo-a", "https://owner.github.io/repo-b", False),
            ("https://example-one.blogspot.com/", "https://blog.example.org/", False),
            ("읽을 수 없는 글", "https://example-one.blogspot.com/", False),
            (None, "https://example-one.blogspot.com/", False),
            (123, 456, False),
        )
        for first, second, want in cases:
            with self.subTest(first=first, second=second):
                self.assertEqual(ba.same_blog_host(first, second), want)


class BlogHostTest(unittest.TestCase):
    """응답 `url` → 호스트 한 칸(WIP4). 못 읽으면 `None` — 그 항목만 호스트가 없고 목록은 산다."""

    def test_the_table(self):
        cases = (
            ("https://example-one.blogspot.com/", "example-one.blogspot.com"),
            ("https://example-one.blogspot.com/2026/01/post.html?x=1#y", "example-one.blogspot.com"),
            ("http://www.example.org/", "www.example.org"),
            ("https://EXAMPLE-ONE.BLOGSPOT.COM./", "example-one.blogspot.com"),
            ("https://example-one.blogspot.com:443/", "example-one.blogspot.com"),
            (None, None), (5, None), ("", None), ("example-one.blogspot.com", None),   # 응답 값은 다듬지 않는다 — 방식이 없으면 못 읽는다
            (" https://example-one.blogspot.com/", None), ("https://example-one.blogspot.com/ ", None),
            ("https://user:pw@example-one.blogspot.com/", None), ("https://example-one.blogspot.com:8080/", None),
            ("http://127.0.0.1/", None), ("https://printer.local/", None), ("https://한글.blogspot.com/", None),
            ("https://a.blogspot.com.evil.example/", None), ("javascript:alert(1)", None),
            ("https://" + "a" * 500 + ".com/", None),
        )
        for value, want in cases:
            with self.subTest(value=repr(value)[:60]):
                self.assertEqual(sh.blog_host(value), want)


class TextTableTest(unittest.TestCase):
    def test_keys_pair_one_to_one_with_the_codes(self):
        want = {f"blogaddr_problem_{code}" for code in ba.PROBLEM_CODES}
        want |= {f"blogaddr_notice_{code}" for code in ba.NOTICE_CODES}
        want |= {"blogaddr_kind_blogger", "blogaddr_kind_github", "blogaddr_kind_naver", "blogaddr_kind_unknown"}
        self.assertEqual(set(BLOG_ADDRESS_T), want)
        for key in want:
            self.assertEqual(T[key], BLOG_ADDRESS_T[key], "글자표 `T` 에 합쳐져 있다")

    def test_no_forbidden_words_and_only_wrong_kind_has_places(self):
        for key, text in BLOG_ADDRESS_T.items():
            for word in FORBIDDEN:
                self.assertNotIn(word, text, key)
            if key != "blogaddr_problem_wrong_kind":
                self.assertNotIn("{", text, key)
        self.assertEqual(BLOG_ADDRESS_T["blogaddr_problem_wrong_kind"].count("{"), 2)


class ListAndPurityTest(unittest.TestCase):
    def test_suffix_lists_are_sorted_without_duplicates(self):
        self.assertEqual(list(sh.BLOGSPOT_SUFFIXES), sorted(set(sh.BLOGSPOT_SUFFIXES)))
        self.assertEqual(list(sh.INTERNAL_SUFFIXES), sorted(set(sh.INTERNAL_SUFFIXES)))
        self.assertIn("kr", sh.BLOGSPOT_SUFFIXES)
        self.assertIn("co.uk", sh.BLOGSPOT_SUFFIXES)

    def test_the_three_files_import_nothing_that_touches_the_world(self):
        allowed = {
            "safe_host.py": {"__future__", "re", "unicodedata", "dataclasses", "urllib.parse"},
            "blog_address.py": {"__future__", "dataclasses", "urllib.parse"},
            "blog_address_text.py": {"__future__"},
        }
        paths = {"safe_host.py": SRC / "safe_host.py", "blog_address.py": SRC / "ui" / "core" / "blog_address.py",
                 "blog_address_text.py": SRC / "ui" / "core" / "blog_address_text.py"}
        for name, path in paths.items():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            found = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    found |= {alias.name for alias in node.names}
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    found.add(node.module)
            self.assertLessEqual(found, allowed[name], name)


if __name__ == "__main__":
    unittest.main()
