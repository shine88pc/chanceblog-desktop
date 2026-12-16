"""Blogger '내 블로그 목록' 한 요청(`publish/blogger_blogs.py`) 시험 — INPUTS-2 A(운영자 확인 073 ①, 결정 D-1123·D-1124).

접속 틀의 진짜 클라이언트를 쓰되 소켓은 열리지 않는다 — 전송 자리에 **요청 모양을 엄격히 검사하는 가짜 구글**(`blogger_blogs_support.BlogsGoogle`: 여섯 모양 + 그 파일이 독립으로 적은 일곱째 모양)을 끼운다.
지키는 것:
  1) 요청은 질의·본문이 없는 `GET` 하나(Bearer 하나)이고, 접속 틀의 표에 없는 가까운 길(질의·뒤 빗금·다른 방법·다른 호스트)은 접속하기 전에 거절된다 — 표의 새 길은 정확히 하나다.
  2) 스위치가 꺼져 있으면 관문이 먼저 막아 접속·토큰 사용이 0건이다(첫 문장이 관문, 읽기는 로그인 스위치 하나면 열린다).
  3) 응답은 외부 데이터다 — 모양이 하나라도 틀리면 **목록 전체를 거절**한다(번호는 숫자 25자 이하·이름은 태그·제어 문자를 지운 비어 있지 않은 글·같은 번호가 둘이 아니다·`kind` 가 있으면 `blogger#blogList`).
  4) 화면에 보이는 이름은 80자·블로그는 50개까지(더 있으면 `more`)이고 앱이 쓰지 않는 필드는 읽지도 받아 두지도 않는다 — `url` 은 정규화한 호스트 한 칸만 남고 못 읽으면 그 항목만 호스트 없음이다(UXREG-A, D-1153).
  5) 오류는 카탈로그의 코드로 갈리고 서버의 오류 문장·토큰은 어디에도 없다 — 오류의 연쇄(`__cause__`·`__context__`·메모·속성, `from None` 으로 가린 것까지)에도 토큰·서버 글이 없고 앞선 오류가 달리지 않는다(A-fix3).
"""
import ast
import dataclasses
import json
import sys
import traceback
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import blogger_blogs_support as bgs  # noqa: E402
import blogger_support as bs  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.net import endpoints  # noqa: E402
from chanceblog_desktop.net.errors import NetError  # noqa: E402
from chanceblog_desktop.publish import blogger_auth as auth  # noqa: E402
from chanceblog_desktop.publish import blogger_blogs as blogs  # noqa: E402

SRC = ROOT / "src" / "chanceblog_desktop"
NOW = 1000.0
ROAD = "https://www.googleapis.com/blogger/v3/users/self/blogs"
CRLF = chr(13) + chr(10)


class World(unittest.TestCase):
    """가짜 구글 + 진짜 접속 틀 + 로그인을 마친 접근 토큰. 읽기는 로그인 스위치 하나면 열린다(쓰기 스위치는 필요 없다)."""

    switches = bs.LOGIN_SWITCHES

    def setUp(self):
        self.google = bgs.BlogsGoogle()
        self.env = bs.GoogleHarness(self, self.google, switches=self.switches)
        self.env.__enter__()
        self.addCleanup(self.env.__exit__, None, None, None)
        self.client = self.env.client
        self.token = None
        if "NET_BLOGGER_OAUTH" in self.switches:
            self.token = auth.refresh_access_token(self.client, bs.CLIENT_ID, bs.CLIENT_SECRET, self.google.grant(), now=NOW)
            self.google.requests.clear()

    def fresh(self):
        self.env.usage._state.clear()                                    # 연속 실패 쉬기(`NET_COOLDOWN`)를 비운다 — 한 시험에서 여러 실패를 차례로 본다

    def assertClean(self):
        self.assertEqual(self.google.violations, [], "가짜 서버가 약속과 다른 요청을 받았다")

    def one(self, *items, **kwargs):
        """서버가 이 목록 하나를 답하게 하고 읽는다."""
        self.google.push(bgs.MINE, bs.Reply(200, bgs.blog_list(*items, **kwargs)))
        return blogs.list_my_blogs(self.client, self.token)

    def refused(self, reply):
        """서버의 이 답은 목록 전체를 거절한다 → `NET_RESPONSE_INVALID`."""
        self.fresh()
        self.google.push(bgs.MINE, reply)
        with self.assertRaises(NetError) as caught:
            blogs.list_my_blogs(self.client, self.token)
        self.assertEqual(caught.exception.code, "NET_RESPONSE_INVALID")
        return caught.exception

    def secrets(self):
        """오류 연쇄 어디에도 없어야 하는 값 — 접근 토큰·클라이언트 값·갱신용 값(모두 조립한 `CANARY_` 글)."""
        return ([self.token.reveal()] if self.token is not None else []) + [bs.CLIENT_ID, bs.CLIENT_SECRET, bs.REFRESH]

    def assert_alone(self, error, label):
        """오류 연쇄(A-fix3, 안전 S 검증자 R-6·변이 T13) — 앞선 오류를 하나도 달고 있지 않고(`__cause__` 없음·트레이스백에 찍히는 연쇄는 이 오류 하나) 연쇄 어디에도 비밀·서버 글(`CANARY` 로 시작하는 조립한 글)이 없다.
        가려진 오류(`from None`)는 깨진 본문을 읽다 난 해석 오류뿐이어야 하고 그 안에도 비밀은 없다."""
        self.assertIsNone(error.__cause__, f"{label}: __cause__ 가 달려 있다")
        printed = "".join(traceback.format_exception(type(error), error, error.__traceback__))        # 파이썬이 이 오류를 찍을 때 나가는 글 그대로(연쇄 포함 — 로그·화면에 그대로 나갈 수 있는 글)
        for needle in (*self.secrets(), "CANARY"):
            self.assertNotIn(needle.lower(), printed.lower(), f"{label}: 파이썬이 찍는 트레이스백(연쇄 포함)에 비밀이나 서버 글이 있다")
        self.assertEqual(bgs.visible_chain(error), [error], f"{label}: 트레이스백에 앞선 오류가 함께 찍힌다")
        hidden = {type(item).__name__ for item in bgs.reachable_chain(error)} - {type(error).__name__}
        self.assertLessEqual(hidden, bgs.HIDDEN_BODY_OK, f"{label}: 연쇄에 해석 오류 말고 다른 오류가 숨어 있다")
        self.assertEqual(bgs.chain_problems(error, self.secrets(), ("CANARY",)), [], f"{label}: 연쇄 어딘가에 비밀이나 서버 글이 있다")


def text_of(error):
    shown = error.rendered()
    return " ".join([error.code, repr(error.slots), str(error.detail), shown.message, shown.action, repr(error)])


# ---- 요청 ----------------------------------------------------------------------------------------------------------------------------------
class RequestTest(World):
    def test_one_get_with_a_bearer_and_no_query_and_no_body(self):
        found = blogs.list_my_blogs(self.client, self.token)
        self.assertClean()
        self.assertEqual(len(self.google.requests), 1, "요청은 한 건이다")
        request = self.google.requests[0]
        self.assertEqual((request.method, request.host, request.path, request.query_pairs, request.body), ("GET", "www.googleapis.com", "/blogger/v3/users/self/blogs", [], b""))
        self.assertEqual(request.target, "/blogger/v3/users/self/blogs", "주소에 질의도 토큰도 없다")
        self.assertIs(self.google.shape_of(request), bgs.LIST_SHAPE, "시험 도구가 독립으로 적은 일곱째 모양과 같다")
        self.assertEqual(found, blogs.BlogList((blogs.MyBlog(bs.BLOG_EN, "영문 블로그", "english.example.test"), blogs.MyBlog(bs.BLOG_KO, "한글 블로그", "korean.example.test")), False))

    def test_the_request_bytes_are_the_fixed_shape_with_the_token_only_in_the_authorization_header(self):
        blogs.list_my_blogs(self.client, self.token)
        want = ("GET /blogger/v3/users/self/blogs HTTP/1.1", "Host: www.googleapis.com", "User-Agent: ChanceBlogDesktop/" + bs.ns.VERSION, "Accept: application/json", "Accept-Encoding: identity", "Connection: close",
                "Authorization: Bearer " + self.token.reveal())
        self.assertEqual(bytes(self.env.last_socket.sent), (CRLF.join(want) + CRLF + CRLF).encode("ascii"))
        request = self.google.requests[0]
        self.assertEqual(request.bearer, self.token.reveal())
        self.assertNotIn(self.token.reveal(), request.target)
        self.assertClean()

    def test_the_address_comes_from_the_table_and_the_table_has_exactly_this_one_new_road(self):
        self.assertEqual((blogs.USE, blogs.PATH, blogs.KIND, blogs.MAX_BLOGS, blogs.MAX_SHOWN_NAME), ("blogger_read", "/blogger/v3/users/self/blogs", "blogger#blogList", 50, 80))
        self.assertEqual(endpoints.url_for("blogger_read", "GET", blogs.PATH), ROAD)
        endpoint = endpoints.ENDPOINTS["blogger_read"]
        mine = [route for route in endpoint.routes if route.matches(blogs.PATH)]
        self.assertEqual(len(mine), 1)
        self.assertEqual((mine[0].method, mine[0].path, mine[0].shown, mine[0].query, mine[0].bearer, mine[0].content_type, mine[0].max_body, mine[0].download),
                         ("GET", "/blogger/v3/users/self/blogs", "/blogger/v3/users/self/blogs", (), True, "", 0, False))
        self.assertEqual((endpoint.host, len(endpoint.routes)), ("www.googleapis.com", 4), "새 호스트가 없다 — 같은 호스트의 길이 하나 늘었다")
        # 닫힌 목록으로 표 전체를 못박지 않는다(INPUTS-2 A-fix) — 합친 나무에서는 다른 갈래가 먼저 더한 용도(`ai_assist` 등)와 호스트가 있어도 참이어야 한다. 기존 다섯 용도의 호스트와 Blogger 용도의 이름만 이름으로 센다.
        # 표 전체(용도·호스트·방법·이동 설정)를 닫힌 목록으로 못박는 곳은 `tests/test_net_client.py` 의 `HostTableTest` 다 — 용도를 더하는 갈래가 그 표를 줄마다 이유를 적어 고친다(여기는 합친 나무에서도 참인 것만 센다).
        before = {"update_check": "github.com", "pages_site": endpoints.ENDPOINTS["pages_site"].host, "blogger_oauth": "oauth2.googleapis.com", "blogger_read": "www.googleapis.com", "blogger_draft": "www.googleapis.com"}
        self.assertEqual({name: endpoints.ENDPOINTS[name].host for name in before}, before, "기존 다섯 용도의 호스트는 그대로다 — 새 호스트가 없다")
        self.assertEqual(sorted(name for name in endpoints.ENDPOINTS if name.startswith("blogger_")), ["blogger_draft", "blogger_oauth", "blogger_read"], "Blogger 용도는 셋뿐이다 — 새 용도가 없다")
        self.assertEqual(endpoints.table_problems(), [])
        for path in ("/blogger/v3/users/self/blogs/", "/blogger/v3/users/self", "/blogger/v3/users/me/blogs", "/blogger/v3/users/self/blogs/1", "/blogger/v3/users/self/blogs?x=1", "/blogger/v3/users/SELF/blogs",
                     "/blogger/v3/users//blogs", "/blogger/v3/users/self/blogs/../blogs"):
            with self.subTest(path=path), self.assertRaises(KeyError):
                endpoints.url_for("blogger_read", "GET", path)
        for use in ("blogger_read", "blogger_draft", "blogger_oauth"):
            with self.subTest(use=use), self.assertRaises(KeyError):
                endpoints.url_for(use, "POST", blogs.PATH)

    def test_nothing_near_the_new_road_gets_out_before_a_connection_and_the_other_methods_have_no_road(self):
        other = "https://www.googleapis.com/blogger/v3/users/"
        attempts = (
            ("blogger_read", "GET", ROAD + "?maxResults=5", None), ("blogger_read", "GET", ROAD + "?view=ADMIN", None), ("blogger_read", "GET", ROAD + "/", None),
            ("blogger_read", "GET", ROAD + "/1", None), ("blogger_read", "GET", ROAD + "/1/posts", None), ("blogger_read", "GET", other + "me/blogs", None), ("blogger_read", "GET", other + "self", None),
            ("blogger_read", "GET", other + "self/BLOGS", None), ("blogger_read", "GET", other + "%73elf/blogs", None), ("blogger_read", "GET", other + "self/blogs%2f", None), ("blogger_read", "GET", other + "self/blogs/../blogs", None),
            ("blogger_read", "GET", "https://oauth2.googleapis.com/blogger/v3/users/self/blogs", None), ("blogger_read", "GET", "http://www.googleapis.com/blogger/v3/users/self/blogs", None),
            ("blogger_read", "GET", "https://www.googleapis.com.evil.example/blogger/v3/users/self/blogs", None), ("blogger_read", "GET", "https://www.googleapis.com:8443/blogger/v3/users/self/blogs", None),
            ("blogger_read", "POST", ROAD, b"{}"), ("blogger_read", "PUT", ROAD, b"{}"), ("blogger_read", "PATCH", ROAD, b"{}"), ("blogger_read", "DELETE", ROAD, None),
            ("blogger_oauth", "GET", ROAD, None), ("blogger_oauth", "POST", ROAD, b"a=b"),
        )
        for use, method, url, body in attempts:
            with self.subTest(use=use, method=method, url=url[-48:]), self.assertRaises(NetError):
                self.client.request(use, method, url, body=body, bearer=self.token.reveal())
        self.assertEqual(self.google.requests, [], "표에 없는 모양은 가짜 서버에 한 건도 닿지 않았다")
        self.client.request("blogger_read", "GET", ROAD, bearer=self.token.reveal())
        self.assertEqual(len(self.google.requests), 1, "정확히 이 길만 나간다")
        self.assertClean()


class RequestWithEverySwitchOnTest(World):
    """쓰기 스위치까지 모두 켠 세계에서도 새 길로는 쓰기 요청이 나가지 않는다 — 관문이 아니라 접속 허용 표가 막는다(`blogger_draft` 의 길은 글 쓰는 길 하나뿐이다)."""

    switches = bs.ALL_SWITCHES

    def test_the_draft_use_has_no_road_to_the_blog_list_even_with_every_switch_on(self):
        for url in (ROAD, ROAD + "?isDraft=true"):
            with self.subTest(url=url[-48:]), self.assertRaises(NetError):
                self.client.request("blogger_draft", "POST", url, body=b"{}", bearer=self.token.reveal())
        self.assertEqual(self.google.requests, [], "표에 없는 모양은 가짜 서버에 한 건도 닿지 않았다")
        self.assertClean()


# ---- 응답 ----------------------------------------------------------------------------------------------------------------------------------
class ResponseTest(World):
    def test_the_shape_google_documents_is_read_and_the_kind_is_optional(self):
        found = self.one(bgs.blog_item("1", "첫째"), bgs.blog_item("22", "둘째 블로그"))
        self.assertEqual(found, blogs.BlogList((blogs.MyBlog("1", "첫째", "blog-1.example.test"), blogs.MyBlog("22", "둘째 블로그", "blog-22.example.test")), False))
        self.assertEqual(self.one(bgs.blog_item("5", "x"), kind=None).blogs, (blogs.MyBlog("5", "x", "blog-5.example.test"),), "kind 는 있을 때만 본다")
        self.assertIsInstance(found.blogs, tuple)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            found.more = True
        self.assertClean()

    def test_an_account_with_no_blog_gives_an_empty_list_not_an_error(self):
        for body in ({"kind": bgs.KIND}, {"kind": bgs.KIND, "items": []}, {"kind": bgs.KIND, "items": None}):
            with self.subTest(body=body):
                self.google.push(bgs.MINE, bs.Reply(200, body))
                self.assertEqual(blogs.list_my_blogs(self.client, self.token), blogs.BlogList((), False))
        self.google.mode[bgs.MINE] = "empty"
        self.assertEqual(blogs.list_my_blogs(self.client, self.token), blogs.BlogList((), False))

    def test_one_bad_item_refuses_the_whole_list(self):
        good = bgs.blog_item("1", "좋은")
        bad_items = {
            "number": 5, "string": "x", "null": None, "list": [], "no id": {"name": "x"}, "numeric id": {"id": 5, "name": "x"}, "empty id": {"id": "", "name": "x"}, "letters": {"id": "abc", "name": "x"},
            "slash": {"id": "1/2", "name": "x"}, "26 digits": {"id": "9" * 26, "name": "x"}, "space": {"id": " 1", "name": "x"}, "fullwidth": {"id": chr(0xFF11), "name": "x"}, "newline": {"id": "1" + chr(10), "name": "x"},
            "negative": {"id": "-1", "name": "x"}, "no name": {"id": "2"}, "numeric name": {"id": "2", "name": 5}, "null name": {"id": "2", "name": None}, "empty name": {"id": "2", "name": ""}, "blank name": {"id": "2", "name": "   "},
            "tags only": {"id": "2", "name": "<b></b>"}, "hidden tags only": {"id": "2", "name": "&lt;b&gt;&lt;/b&gt;"}, "too long": {"id": "2", "name": "가" * 501}, "list name": {"id": "2", "name": ["x"]}, "same number": good,
        }
        for label, bad in bad_items.items():
            with self.subTest(label):
                self.refused(bs.Reply(200, bgs.blog_list(good, bad, bgs.blog_item("3", "뒤"))))
        self.fresh()
        self.assertEqual(len(self.one(good, bgs.blog_item("3", "뒤")).blogs), 2, "전제 — 나쁜 항목이 없으면 받는다")

    def test_every_item_is_checked_even_the_ones_that_would_not_be_shown(self):
        items = [bgs.blog_item(str(number), f"블로그 {number}") for number in range(1, 61)]
        items[57] = {"id": "abc", "name": "x"}
        self.refused(bs.Reply(200, bgs.blog_list(*items)))
        items[57] = bgs.blog_item("1", "같은 번호")
        self.refused(bs.Reply(200, bgs.blog_list(*items)))

    def test_fields_the_app_does_not_use_are_never_read_or_kept(self):
        odd = bgs.blog_item("7", "일곱", url=5, selfLink=["x"], posts="not an object", pages=None, description={"a": 1}, locale=7, published=12, updated=[], kind=9, extra={"deep": [1, 2, 3]})
        found = self.one(odd)
        self.assertEqual(found.blogs, (blogs.MyBlog("7", "일곱"),))
        self.assertEqual([field.name for field in dataclasses.fields(blogs.MyBlog)], ["blog_id", "name", "host"], "호스트 한 칸 말고 주소·설명 같은 것은 받아 두지도 않는다(UXREG-A, D-1153)")
        self.assertEqual([field.name for field in dataclasses.fields(blogs.BlogList)], ["blogs", "more"])

    def test_names_are_plain_one_line_text(self):
        cases = {
            "영문 <b>블로그</b>": "영문 블로그", "&lt;b&gt;굵게&lt;/b&gt;": "굵게", "&amp;lt;i&amp;gt;겹&amp;lt;/i&amp;gt;": "겹", "a" + chr(0) + "b" + chr(9) + "c" + chr(10) + "d": "a b c d", "  앞뒤   공백  ": "앞뒤 공백",
            "a < b": "a b", "a > b": "a b", "<img src=x onerror=alert(1)>이름": "이름", "Tom &amp; Jerry": "Tom & Jerry", "줄" + chr(0x2028) + "바꿈": "줄 바꿈",
        }
        for raw, want in cases.items():
            with self.subTest(raw=raw[:30]):
                shown = self.one(bgs.blog_item("1", raw)).blogs[0].name
                self.assertEqual(shown, want)
                self.assertNotIn("<", shown)
                self.assertNotIn(">", shown)

    def test_a_long_name_is_cut_to_eighty_characters_with_an_ellipsis(self):
        self.assertEqual(self.one(bgs.blog_item("1", "가" * 80)).blogs[0].name, "가" * 80)
        cut = self.one(bgs.blog_item("1", "가" * 81)).blogs[0].name
        self.assertEqual((len(cut), cut[:-1] == "가" * 79, cut[-1]), (80, True, "…"))
        cut = self.one(bgs.blog_item("1", "나" * 500)).blogs[0].name
        self.assertEqual((len(cut), cut[-1]), (80, "…"))

    def test_at_most_fifty_blogs_are_shown_in_the_servers_order_and_more_says_there_are_others(self):
        def make(count):
            return [bgs.blog_item(str(1000 + number), f"블로그 {number}") for number in range(count)]
        for count, shown, more in ((0, 0, False), (1, 1, False), (49, 49, False), (50, 50, False), (51, 50, True), (120, 50, True)):
            with self.subTest(count=count):
                found = self.one(*make(count))
                self.assertEqual((len(found.blogs), found.more), (shown, more))
                self.assertEqual([blog.blog_id for blog in found.blogs], [str(1000 + number) for number in range(shown)], "서버가 준 차례 그대로 앞에서부터")

    def test_the_number_may_have_twenty_five_digits_and_the_name_five_hundred_characters(self):
        """경계의 받는 쪽(A-fix2, 시험 Q 검증자 Q42b) — 거절하는 쪽(26자리·501자)만 있으면 한도를 한 칸 줄여도 시험이 모른다."""
        for number in ("1", "9" * 24, "9" * 25, "1234567890123456789012345"):
            with self.subTest(number=number):
                self.assertEqual(self.one(bgs.blog_item(number, "x")).blogs, (blogs.MyBlog(number, "x", f"blog-{number}.example.test"),))
        found = self.one(bgs.blog_item("1", "가" * 500)).blogs[0].name
        self.assertEqual((len(found), found[-1]), (80, "…"), "500자 이름은 받는다(화면에는 80자까지)")

    def test_the_kind_is_checked_when_it_is_there(self):
        for kind in ("blogger#blog", "blogger#postList", "blogger#blogListX", "", 5, ["blogger#blogList"], {"a": 1}):
            with self.subTest(kind=kind):
                self.refused(bs.Reply(200, bgs.blog_list(bgs.blog_item("1", "x"), kind=kind)))
        self.refused(bs.Reply(200, {"kind": "blogger#blog", "id": "1", "name": "한 블로그 자원"}))

    def test_a_body_that_is_not_one_json_object_with_a_list_is_refused(self):
        for raw in (b"", b"not json", b"[]", b'"x"', b"5", b"null", b"true", b'{"items": [', b'{"items": "x"}', b'{"items": {"id": "1", "name": "x"}}', b'{"items": 5}', b'{"items": [1]}', b"<html>no</html>"):
            with self.subTest(raw=raw[:30]):
                self.refused(bgs.raw_reply(raw))
        self.assertClean()

    def test_a_body_over_the_two_mebibyte_limit_is_refused_not_cut(self):
        items = b",".join(b'{"id": "%d", "name": "x"}' % number for number in range(90000))
        big = b'{"kind": "blogger#blogList", "items": [' + items + b"]}"
        self.assertGreater(len(big), 2 * 1024 * 1024)
        self.refused(bgs.raw_reply(big))


CANARY = "CANARY_BODY_TEXT_12345"                                              # 서버가 보낸 글을 흉내 낸 표지 — 어떤 오류 글에도 없어야 한다


class ShapeRefusalTest(World):
    """모양이 틀린 답을 거절하는 오류(A-fix2, 안전 S 검증자 S51·S52·S20) — 오류의 세부·`repr`·로그 한 줄·화면 문구 어디에도 서버가 보낸 글도 인증 토큰도 없고, 세부는 '용도:짧은 낱말' 하나뿐이다.
    (HTTP 실패 길에는 있던 이 검사가 모양 거절 길에는 없어, 거절 오류의 세부에 서버 글이나 토큰을 실어도 시험이 모두 초록이었다.)
    `items` 가 목록이 아닌데 값이 거짓처럼 보이는 답(0·false·빈 글·빈 객체)도 빈 목록으로 받지 않고 거절한다."""

    SHAPES = {
        "최상위가 목록": [CANARY], "최상위가 글": CANARY, "items 가 글": {"items": CANARY}, "items 가 객체": {"items": {"id": "1", "name": CANARY}}, "items 가 숫자": {"items": 5}, "items 가 거짓": {"items": False},
        "kind 가 다른 글": {"kind": CANARY, "items": []}, "항목이 글": {"items": [CANARY]}, "항목이 목록": {"items": [[CANARY]]}, "번호가 글자": {"items": [{"id": CANARY, "name": "x"}]},
        "번호가 정수": {"items": [{"id": 5, "name": CANARY}]}, "이름이 정수": {"items": [{"id": "1", "name": 5, "x": CANARY}]}, "이름이 태그뿐": {"items": [{"id": "1", "name": "<b></b>", "x": CANARY}]},
        "같은 번호": {"items": [{"id": "1", "name": CANARY}, {"id": "1", "name": "y"}]},
    }
    SHAPE_DETAIL = "^blogger_read:(object|kind|items|item|duplicate)$"             # 모양 거절의 세부 — 소스(`publish/blogger_blogs.py`)가 내는 낱말 다섯뿐(닫힌 집합 — 낱말 자리에 서버 글이 소문자로 실려도 걸린다)
    RAW = {
        "JSON 이 아닌 글": CANARY.encode("utf-8"), "끊긴 JSON": b'{"items": [' + CANARY.encode("utf-8"), "같은 키 둘": b'{"items": [], "items": ["' + CANARY.encode("utf-8") + b'"]}',
        "NaN": b'{"items": [NaN], "x": "' + CANARY.encode("utf-8") + b'"}', "깨진 글자": b'{"items": "' + CANARY.encode("utf-8") + bytes([0xFF]) + b'"}',
    }

    def check(self, label, reply, pattern):
        before = len(self.google.requests)
        error = self.refused(reply)
        self.assertEqual(len(self.google.requests) - before, 1, f"{label}: 요청은 한 건이다")
        self.assertRegex(str(error.detail), pattern, f"{label}: 세부는 용도와 닫힌 낱말뿐이다")
        shown = " ".join([text_of(error), str(error), error.log_line()])
        for needle in (CANARY, CANARY[:6], self.token.reveal()):                  # 서버 글의 앞 여섯 글자만, 대소문자를 바꿔 실어도 찾는다(시험 Q 최종 Q122 — 변이 D14)
            self.assertNotIn(needle.lower(), shown.lower(), f"{label}: 오류 글에 서버가 보낸 글(앞 여섯 글자·대소문자만 바뀐 것 포함)이나 토큰이 있다")
        self.assert_alone(error, label)                                            # 글만이 아니라 연쇄(`__cause__`·`__context__`·`__notes__`·속성)도 본다(A-fix3, R-6)

    def test_each_shape_refusal_carries_no_server_text_and_no_token_and_a_one_word_detail(self):
        for label, body in self.SHAPES.items():
            with self.subTest(label):
                self.check(label, bgs.raw_reply(json.dumps(body).encode("utf-8")), self.SHAPE_DETAIL)
        self.assertClean()

    def test_a_body_that_does_not_even_parse_is_refused_with_a_fixed_word_and_never_quoted(self):
        for label, raw in self.RAW.items():
            with self.subTest(label):
                self.check(label, bgs.raw_reply(raw), "^blogger_read:json:[a-z0-9_]{1,16}$")
        self.assertClean()

    def test_items_that_are_not_a_list_are_refused_even_when_the_value_looks_empty(self):
        for label, value in (("0", 0), ("0.0", 0.0), ("false", False), ("빈 글", ""), ("빈 객체", {})):
            with self.subTest(label):
                self.refused(bs.Reply(200, {"kind": bgs.KIND, "items": value}))
        for body in ({"kind": bgs.KIND}, {"kind": bgs.KIND, "items": None}, {"kind": bgs.KIND, "items": []}):
            with self.subTest(body=body):
                self.fresh()
                self.google.push(bgs.MINE, bs.Reply(200, body))
                self.assertEqual(blogs.list_my_blogs(self.client, self.token), blogs.BlogList((), False), "대조 — 없음·null·빈 목록만 빈 목록으로 받는다")


# ---- 오류 ----------------------------------------------------------------------------------------------------------------------------------
class ErrorTest(World):
    def test_each_failure_status_becomes_its_catalog_code_with_one_request_and_no_server_text(self):
        cases = (("status:401", "BLOGGER_AUTH_EXPIRED"), ("status:403:forbidden", "BLOGGER_PERMISSION_DENIED"), ("status:403:rateLimitExceeded", "API_RATE_LIMITED"), ("status:403:dailyLimitExceeded", "API_RATE_LIMITED"),
                 ("status:403:accessNotConfigured", "BLOGGER_API_NOT_ENABLED"), ("status:404:notFound", "BLOGGER_NOT_FOUND"), ("status:400:badRequest", "REQUEST_INVALID"), ("status:429", "API_RATE_LIMITED"),
                 ("status:500", "BLOGGER_SERVER_ERROR"), ("status:503", "BLOGGER_SERVER_ERROR"))
        for mode, code in cases:
            self.fresh()
            self.google.requests.clear()
            self.google.mode[bgs.MINE] = mode
            with self.subTest(mode=mode), self.assertRaises(NetError) as caught:
                blogs.list_my_blogs(self.client, self.token)
            self.assertEqual((caught.exception.code, caught.exception.outcome_unknown, len(self.google.requests)), (code, False, 1), mode)
            self.assertNotIn("CANARY_SERVER_MESSAGE", text_of(caught.exception))
            self.assertNotIn(self.token.reveal(), text_of(caught.exception))
        self.assertClean()

    def test_a_redirect_is_refused_and_nothing_follows_it(self):
        self.google.push(bgs.MINE, bs.Reply(302, headers=(("Location", "https://evil.example.test/steal"),)))
        with self.assertRaises(NetError) as caught:
            blogs.list_my_blogs(self.client, self.token)
        self.assertEqual(caught.exception.code, "NET_RESPONSE_INVALID")
        self.assertEqual(len(self.google.requests), 1)
        self.assertEqual({host for host, _address in self.env.dials} - {"oauth2.googleapis.com", "www.googleapis.com"}, set(), "이동 안내가 가리킨 곳으로 연결하지 않았다")

    def test_a_dropped_connection_is_an_error_not_a_partial_list(self):
        self.google.push(bgs.MINE, bs.DISCONNECT)
        with self.assertRaises(NetError) as caught:
            blogs.list_my_blogs(self.client, self.token)
        self.assertEqual(caught.exception.code, "NETWORK_OFFLINE", "끊긴 연결의 오류 이름은 하나다(앞 글자만 보는 둘 중 하나 단언은 둘째 쪽이 첫째에 포함돼 있었다)")


class ErrorChainTest(World):
    """오류 연쇄(A-fix3, 안전 S 검증자 R-6·변이 T13) — 앞의 시험들은 오류의 세부·`repr`·로그 한 줄·화면 문구만 봐서, 모양 거절 오류의 `__cause__` 에 인증 토큰을 실어도 모두 초록이었다.
    여기서는 이 요청이 낼 수 있는 모든 실패의 오류에서 연쇄(`__cause__`·`__context__` — `from None` 으로 가린 것까지)·`__notes__`·오류 속성을 따라가며 토큰·클라이언트 값·갱신용 값·서버 글(`CANARY` 로 시작하는 조립한 글)이 없고 앞선 오류를 달고 있지 않음을 본다.
    모양 거절은 `ShapeRefusalTest.check` 가 모든 경우(`SHAPES`·`RAW`)에 같은 도구로 보고, 여기서는 HTTP 실패 상태·이동 안내·끊김·너무 큰 답을 본다. 훑는 도구 자신은 `ChainWalkerTest` 가 점검한다(도구가 눈이 멀었다면 이 시험들은 아무 뜻이 없다)."""

    def test_every_http_failure_stands_alone_with_nothing_secret_in_its_chain(self):
        modes = ("status:401", "status:403:forbidden", "status:403:rateLimitExceeded", "status:403:dailyLimitExceeded", "status:403:accessNotConfigured", "status:404:notFound", "status:400:badRequest", "status:429", "status:500", "status:503")
        for mode in modes:
            self.fresh()
            self.google.mode[bgs.MINE] = mode
            with self.subTest(mode=mode), self.assertRaises(NetError) as caught:
                blogs.list_my_blogs(self.client, self.token)
            self.assert_alone(caught.exception, mode)
        self.assertClean()

    def test_a_redirect_a_dropped_connection_and_an_oversized_answer_stand_alone_too(self):
        items = b",".join(b'{"id": "%d", "name": "x"}' % number for number in range(90000))
        big = b'{"kind": "blogger#blogList", "items": [' + items + b"]}"
        for label, reply in (("이동 안내", bs.Reply(302, headers=(("Location", "https://evil.example.test/steal"),))), ("끊김", bs.DISCONNECT), ("너무 큰 답", bgs.raw_reply(big))):
            self.fresh()
            self.google.push(bgs.MINE, reply)
            with self.subTest(label), self.assertRaises(NetError) as caught:
                blogs.list_my_blogs(self.client, self.token)
            self.assert_alone(caught.exception, label)
        self.assertClean()


class GateChainTest(World):
    switches = ()

    def test_the_gate_refusal_stands_alone_with_nothing_in_its_chain(self):
        with self.assertRaises(AppError) as caught:
            blogs.list_my_blogs(self.client, None)
        self.assertEqual(caught.exception.code, "NETWORK_DISABLED")
        self.assert_alone(caught.exception, "관문")


class ChainWalkerTest(unittest.TestCase):
    """연쇄를 훑는 도구(`blogger_blogs_support.chain_problems`) 자신의 점검(A-fix3) — 비밀을 연쇄의 여러 자리에 일부러 실어 놓고 도구가 하나하나 찾아내는지, 깨끗한 연쇄와 허용한 가려진 해석 오류는 통과시키는지 본다.
    도구가 눈이 멀었다면 '연쇄에 아무것도 없다' 는 시험들은 아무 뜻이 없다 — R-6 은 앞의 시험들이 연쇄를 아예 안 본 것이었다."""

    TOKEN = "ya29." + "CANARY_" + "WALKER_" + "x" * 12
    BODY = "CANARY_BODY_" + "WALKER_text"

    @staticmethod
    def raised(build):
        try:
            build()
        except Exception as error:                                                  # noqa: BLE001 - 어떤 예외든 받아 연쇄를 살핀다
            return error
        raise AssertionError("예외가 나지 않았다")

    def found(self, error):
        return bgs.chain_problems(error, [self.TOKEN], [self.BODY])

    def test_a_value_is_found_in_every_place_of_a_chain(self):
        token = self.TOKEN

        def explicit():
            raise ValueError("모양") from RuntimeError(token)

        def implicit():
            try:
                raise RuntimeError(token)
            except RuntimeError:
                raise ValueError("모양")                                           # noqa: B904 - 묵시 연쇄(`__context__`)를 일부러 만든다

        def hidden():
            try:
                raise RuntimeError(token)
            except RuntimeError:
                raise ValueError("모양") from None

        def deep():
            try:
                raise RuntimeError("가운데") from OSError(token)
            except RuntimeError:
                raise ValueError("모양")                                           # noqa: B904

        noted = ValueError("모양")
        noted.__notes__ = [token]
        attributed = ValueError("모양")
        attributed.doc = token
        errors = {
            "원인(__cause__)": self.raised(explicit), "묵시 연쇄(__context__)": self.raised(implicit), "가려진 연쇄(from None)": self.raised(hidden), "원인의 원인": self.raised(deep),
            "args 둘째 칸": ValueError("모양", token), "args 의 바이트": ValueError("모양", token.encode("utf-8")), "오류 속성": attributed, "__notes__": noted,
            "앱 오류의 세부": NetError("NET_RESPONSE_INVALID", {"이유": "x"}, detail=token), "앱 오류의 칸": NetError("NET_RESPONSE_INVALID", {"이유": token}, detail="x"),
        }
        for label, error in errors.items():
            with self.subTest(label):
                self.assertNotEqual(self.found(error), [], f"{label}: 도구가 연쇄에 실린 비밀을 못 찾는다")

    def test_server_text_is_found_unless_it_sits_in_a_hidden_decode_error(self):
        body = self.BODY

        def hidden_as(make):
            def build():
                try:
                    raise make()
                except Exception:                                                   # noqa: BLE001
                    raise ValueError("모양") from None
            return self.raised(build)

        self.assertNotEqual(self.found(ValueError(body)), [], "보이는 오류의 서버 글")
        self.assertNotEqual(self.found(hidden_as(lambda: RuntimeError(body))), [], "가려진 오류라도 해석 오류가 아니면 서버 글은 안 된다")
        self.assertNotEqual(self.found(json.JSONDecodeError("틀림", body, 0)), [], "해석 오류도 보이는 연쇄에서는 서버 글이 안 된다")
        self.assertEqual(self.found(hidden_as(lambda: json.JSONDecodeError("틀림", body, 0))), [], "가려진 해석 오류(본문 전체를 담는다 — 알려진 한계)는 서버 글을 허용한다")
        self.assertNotEqual(bgs.chain_problems(hidden_as(lambda: json.JSONDecodeError("틀림", self.TOKEN, 0)), [self.TOKEN], [self.BODY]), [], "가려진 해석 오류에도 비밀은 안 된다")

    def test_a_clean_chain_passes_and_the_walk_ends_on_a_cycle(self):
        clean = ValueError("모양")
        clean.__cause__ = RuntimeError("안전한 원인")
        self.assertEqual(self.found(clean), [])
        first, second = ValueError("a"), ValueError("b")
        first.__cause__, second.__cause__ = second, first
        self.assertEqual((len(bgs.visible_chain(first)), len(bgs.reachable_chain(first)), self.found(first)), (2, 2, []))

    def test_the_visible_chain_is_what_python_prints(self):
        def with_cause():
            try:
                raise OSError("a")
            except OSError:
                raise ValueError("b") from KeyError("c")

        def with_context():
            try:
                raise OSError("a")
            except OSError:
                raise ValueError("b")                                              # noqa: B904

        def suppressed():
            try:
                raise OSError("a")
            except OSError:
                raise ValueError("b") from None

        def names(items):
            return [type(item).__name__ for item in items]

        cause, context, hidden = self.raised(with_cause), self.raised(with_context), self.raised(suppressed)
        self.assertEqual((names(bgs.visible_chain(cause)), sorted(names(bgs.reachable_chain(cause)))), (["ValueError", "KeyError"], ["KeyError", "OSError", "ValueError"]), "원인이 있으면 묵시 연쇄는 찍히지 않는다")
        self.assertEqual(names(bgs.visible_chain(context)), ["ValueError", "OSError"])
        self.assertEqual((names(bgs.visible_chain(hidden)), names(bgs.reachable_chain(hidden))), (["ValueError"], ["ValueError", "OSError"]), "`from None` 은 찍히지 않지만 닿을 수는 있다")


# ---- 관문 ----------------------------------------------------------------------------------------------------------------------------------
class GateTest(World):
    switches = ()

    def test_with_the_switches_off_nothing_connects_and_the_token_is_never_touched(self):
        class Untouchable:
            def reveal(self):
                raise AssertionError("토큰을 꺼내 쓰면 안 된다")
        for token in (None, Untouchable()):
            with self.subTest(token=type(token).__name__), self.assertRaises(AppError) as caught:
                blogs.list_my_blogs(self.client, token)
            self.assertEqual(caught.exception.code, "NETWORK_DISABLED")
        self.assertEqual((self.google.requests, self.env.dials), ([], []))

    def test_the_write_and_other_switches_do_not_open_the_read(self):
        for name in ("EXTERNAL_WRITE", "NET_BLOGGER_DRAFT", "NET_PAGES_SITE", "NET_UPDATE_CHECK", "BLOGGER_OAUTH_INPUT"):
            with self.subTest(switch=name), mock.patch.object(capabilities, name, True), self.assertRaises(AppError) as caught:
                blogs.list_my_blogs(self.client, None)
            self.assertEqual(caught.exception.code, "NETWORK_DISABLED", name)
        self.assertEqual((self.google.requests, self.env.dials), ([], []))

    def test_the_login_switch_alone_opens_the_read(self):
        with mock.patch.object(capabilities, "NET_BLOGGER_OAUTH", True):
            token = auth.refresh_access_token(self.client, bs.CLIENT_ID, bs.CLIENT_SECRET, self.google.grant(), now=NOW)
            self.google.requests.clear()
            self.assertEqual(len(blogs.list_my_blogs(self.client, token).blogs), 2)
        self.assertEqual(len(self.google.requests), 1)


# ---- 소스 ----------------------------------------------------------------------------------------------------------------------------------
class UrlHostTest(World):
    """응답 `url` 한 칸의 표(UXREG-A WIP4, 결정 D-1153) — 정규화한 호스트만 남고, 못 읽으면 그 항목만 호스트 없음이며 목록은 산다.
    원래 주소·길·질의·사용자 정보는 결과·`repr` 어디에도 없다."""

    def test_the_url_table(self):
        cases = (
            ("https://example-one.blogspot.com/", "example-one.blogspot.com"),
            ("https://www.example.org/some/post?x=1#y", "www.example.org"),
            ("http://example-one.blogspot.kr/", "example-one.blogspot.kr"),
            ("https://EXAMPLE-ONE.BLOGSPOT.COM./", "example-one.blogspot.com"),
            ("https://example-one.blogspot.com:443/", "example-one.blogspot.com"),
            (None, None), (5, None), ("", None), ("example-one.blogspot.com", None),
            ("https://user:pw@example-one.blogspot.com/", None), ("https://example-one.blogspot.com:8080/", None),
            ("http://127.0.0.1/", None), ("https://printer.local/", None), ("https://한글.blogspot.com/", None),
            ("https://a.blogspot.com.evil.example/", None), (" https://example-one.blogspot.com/", None),
        )
        for url, want in cases:
            with self.subTest(url=repr(url)[:60]):
                item = bgs.blog_item("7", "일곱", url=url)
                found = self.one(item)
                self.assertEqual(found.blogs[0].host, want)
                self.assertNotIn("example-one.blogspot.com/", repr(found), "원래 주소 글은 남지 않는다")

    def test_a_missing_url_field_is_only_a_missing_host(self):
        item = bgs.blog_item("7", "일곱")
        del item["url"]
        self.assertEqual(self.one(item).blogs, (blogs.MyBlog("7", "일곱", None),))

    def test_a_bad_core_field_still_refuses_the_whole_list_even_with_a_good_url(self):
        good = bgs.blog_item("1", "첫째")
        bad = bgs.blog_item("abc", "둘째", url="https://example-two.blogspot.com/")
        self.refused(bs.Reply(200, bgs.blog_list(good, bad)))


class DocsFactTest(unittest.TestCase):
    """문서의 사실이 소스와 같다(A-fix2, 안전 S 검증자 S43) — 보안 문서의 접속 표에 넷째 읽기 길이 정확히 한 줄 적혀 있고, 그 줄은 새 호스트·새 권한이 없다고 말한다."""

    def test_the_security_table_names_the_fourth_read_road_once_and_says_no_new_host_or_scope(self):
        text = (ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8")
        rows = [line for line in text.splitlines() if line.startswith("|") and blogs.PATH in line]
        self.assertEqual(len(rows), 1, "접속 표에 이 길은 정확히 한 줄이다")
        cells = [cell.strip() for cell in rows[0].strip().strip("|").split("|")]
        self.assertEqual(len(cells), 5, "표의 칸 다섯(용도·호스트·길·질의·출처)")
        self.assertIn("`" + blogs.USE + "`", cells[0])
        self.assertIn("새 호스트 없음", cells[1])
        self.assertIn("GET", cells[2])
        self.assertIn("`auth/blogger`", cells[2])
        self.assertIn("질의가 붙으면 거절", cells[3])
        self.assertIn("D-1123", cells[4])
        self.assertEqual(endpoints.ENDPOINTS[blogs.USE].host, "www.googleapis.com", "문서가 말하는 '새 호스트 없음' — 호스트는 기존 읽기 길과 같다")

    def test_the_numbers_the_docs_give_for_the_list_are_the_numbers_in_the_source(self):
        """결정 행 D-1124 의 제목과 설계 문서 4절이 말하는 숫자(이름 N자·블로그 N개·번호 N자리)가 소스의 상수와 같다(A-fix2, 시험 Q 검증자의 문서 숫자 변이 Q82·Q86)."""
        import re
        rows = [line for line in (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8").splitlines() if line.startswith("| D-1124 |")]
        self.assertEqual(len(rows), 1)
        self.assertEqual(re.findall(r"이름 (\d+)자·블로그 (\d+)개 상한", rows[0]), [(str(blogs.MAX_SHOWN_NAME), str(blogs.MAX_BLOGS))], "결정 행 제목의 숫자는 하나뿐이고 소스의 상수와 같다")
        design = (ROOT / "docs" / "UI_INPUTS.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"걷어 내 (\d+)자까지만 보이며, 블로그는 (\d+)개까지만 보이고", design), [(str(blogs.MAX_SHOWN_NAME), str(blogs.MAX_BLOGS))], "설계 문서의 숫자는 하나뿐이고 소스의 상수와 같다")
        digits = re.fullmatch(r"\[0-9\]\{1,(\d+)\}", blogs.api.NUMBER.pattern)
        self.assertIsNotNone(digits, "번호 규칙의 모양이 바뀌었다 — 이 시험도 고친다")
        self.assertEqual(re.findall(r"번호가 숫자 (\d+)자 이하 글이 아님", design), [digits.group(1)], "설계 문서의 번호 자릿수는 소스의 규칙과 같다")


class SourceTest(unittest.TestCase):
    TREE = ast.parse((SRC / "publish" / "blogger_blogs.py").read_text(encoding="utf-8"))

    def test_the_gate_is_the_first_statement_and_the_module_makes_exactly_one_get(self):
        functions = {node.name: node for node in self.TREE.body if isinstance(node, ast.FunctionDef)}
        body = [ast.unparse(node) for node in functions["list_my_blogs"].body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]
        self.assertEqual(body[0], "capabilities.require_net(USE, 'Blogger 내 블로그 가져오기')")
        calls = [node for node in ast.walk(self.TREE) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "request"]
        self.assertEqual([[ast.unparse(arg) for arg in node.args[:2]] for node in calls], [["USE", "'GET'"]], "접속은 `GET` 한 번의 요청 호출뿐이다")
        self.assertEqual(ast.unparse(calls[0].args[2]), "url_for(USE, 'GET', PATH)", "주소는 표의 `url_for` 로만 만든다")

    def test_the_module_only_reads_and_imports_nothing_that_connects_or_writes(self):
        imported = {(node.level, node.module) for node in ast.walk(self.TREE) if isinstance(node, ast.ImportFrom)} | {(0, alias.name) for node in ast.walk(self.TREE) if isinstance(node, ast.Import) for alias in node.names}
        self.assertEqual(imported, {(0, "__future__"), (0, "dataclasses"), (2, None), (2, "net.endpoints"), (2, "net.errors"), (2, "safe_host"), (1, None)})  # 의도적 갱신(UXREG-A, D-1153): 호스트 정규화는 중립 부품 `safe_host` 한 벌을 쓴다
        banned = {"publish", "revert", "delete", "update", "patch", "unpublish", "remove", "put", "post", "insert", "write", "save", "create", "send", "set"}
        defined = {node.name.lower().strip("_") for node in ast.walk(self.TREE) if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
        self.assertEqual(defined & banned, set())
        called = {node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id for node in ast.walk(self.TREE) if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))}
        self.assertEqual(called & {"open", "print", "read_text", "read_bytes", "write_text", "write_bytes", "urlopen", "socket", "getenv", "system"}, set())

    def test_the_road_text_is_written_only_in_the_table_and_in_this_module(self):
        hits = []
        for path in sorted(SRC.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            docstrings = {id(node.body[0].value) for node in ast.walk(tree) if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body
                          and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and "users/self" in node.value and id(node) not in docstrings:
                    hits.append(path.relative_to(SRC).as_posix())
        self.assertEqual(sorted(hits), ["net/endpoints.py", "net/endpoints.py", "publish/blogger_blogs.py"])


if __name__ == "__main__":
    unittest.main()
