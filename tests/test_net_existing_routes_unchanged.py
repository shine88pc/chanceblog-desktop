"""AI-2a — 기존 길 불변 못박기(접속 틀에 `ai_assist` 용도와 '키 머리글' 칸을 더하는 변경 **전·후 모두 초록**이어야 하는 시험).

'기존 길의 동작은 한 바이트도 바뀌지 않는다' 는 약속을 시험으로 고정한다. 기존 다섯 용도(`update_check`·`pages_site`·`blogger_oauth`·`blogger_read`·`blogger_draft`)의 길을 하나도 빠짐없이
(토큰을 붙일 수 있는 길은 붙인 경우와 안 붙인 경우 둘 다) 가짜 전송기로 한 번씩 돌려, **실제로 나가는 요청 바이트 전체**의 sha256 이 변경 전 나무(기준 a8001c3)에서 잰 값과 같음을 확인한다.
머리글 순서·값·본문·줄 끝까지 한 바이트라도 달라지면 빨개진다. 기존 `test_net_client.RequestBytesTest` 는 대표 요청만 손으로 적은 바이트와 견주고, 이 시험은 모든 길의 모든 변형을 해시로 견준다(둘은 겹치되 서로 다른 그물이다).

이 시험은 변경 전에도 초록이다(그래서 `Route` 의 새 칸을 `getattr` 로 읽는다) — 변경 뒤에도 같은 해시가 나와야 한다. 소켓은 한 번도 열리지 않는다(`Harness` 가 전송기를 가짜로 바꾸고 `Tripwire` 가 지킨다).
"""
import collections
import hashlib
import sys
import unittest
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import net_support as ns  # noqa: E402
import outgoing_support as og  # noqa: E402

from chanceblog_desktop.net import endpoints  # noqa: E402
from chanceblog_desktop.publish import gitrepo  # noqa: E402

OLD_USES = ("update_check", "pages_site", "blogger_oauth", "blogger_read", "blogger_draft")          # 이 시험이 지키는 기존 다섯 용도 — 새 용도는 여기 없다
OWNER = gitrepo.EXPECTED_OWNER
SITE = f"{OWNER.lower()}.github.io"
RELEASES = f"https://github.com/{OWNER}/chanceblog-desktop/releases"
GOOGLE = "https://www.googleapis.com/blogger/v3/blogs"
USERS = "https://www.googleapis.com/blogger/v3/users/self/blogs"                                       # INPUTS-2 A-fix: 넷째 읽기 길(내 블로그 목록, 결정 D-1123) — 기준 나무에는 없던 길이라 아래 핀은 그 나무가 아니라 이 길을 더한 나무(INPUTS-2 A)에서 구현이 실제로 만든 요청 바이트로 잰다
BEARER = "CANARY_" + "ROUTE" + "_" + "PIN" + "0123456789"                                              # 조립한 가짜 토큰 — 비밀이 아니다(토큰 모양: 영문·숫자·밑줄)
FORM = b"grant_type=refresh_token&client_id=a&refresh_token=b"
PAYLOAD = '{"kind": "blogger#post", "title": "가짜 제목"}'.encode("utf-8")
OK = ns.http_response(200, headers=[("Content-Type", "application/json")], body=b'{"id": "1"}')
Case = collections.namedtuple("Case", "id use method url kwargs")

CASES = (
    Case("update.manifest", "update_check", "GET", f"{RELEASES}/latest/download/update-manifest.json", {}),
    Case("update.manifest_sig", "update_check", "GET", f"{RELEASES}/latest/download/update-manifest.json.sig", {}),
    Case("update.asset", "update_check", "GET", f"{RELEASES}/download/v1.2.3/ChanceBlogDesktop-Setup-1.2.3.exe", {}),
    Case("pages.site", "pages_site", "GET", f"https://{SITE}/blog/posts.json?cb=app", {}),
    Case("pages.site_try3", "pages_site", "GET", f"https://{SITE}/blog/%ED%95%9C/index.html?cb=app-3", {}),
    Case("pages.site_gzip", "pages_site", "GET", f"https://{SITE}/blog/posts.json?cb=app", {"accept_encoding": "gzip", "limit": 0}),
    Case("oauth.token", "blogger_oauth", "POST", "https://oauth2.googleapis.com/token", {"body": FORM}),
    Case("oauth.revoke", "blogger_oauth", "POST", "https://oauth2.googleapis.com/revoke", {"body": b"token=x"}),
    Case("read.blog", "blogger_read", "GET", f"{GOOGLE}/123456", {}),
    Case("read.blog.bearer", "blogger_read", "GET", f"{GOOGLE}/123456", {"bearer": BEARER}),
    Case("read.posts", "blogger_read", "GET", f"{GOOGLE}/9/posts?status=DRAFT&orderBy=UPDATED&maxResults=5&fetchBodies=false&view=ADMIN", {}),
    Case("read.posts.bearer", "blogger_read", "GET", f"{GOOGLE}/9/posts?status=DRAFT&orderBy=UPDATED&maxResults=5&fetchBodies=false&view=ADMIN", {"bearer": BEARER}),
    Case("read.post", "blogger_read", "GET", f"{GOOGLE}/9/posts/8?view=ADMIN", {}),
    Case("read.post.bearer", "blogger_read", "GET", f"{GOOGLE}/9/posts/8?view=ADMIN", {"bearer": BEARER}),
    Case("read.blogs", "blogger_read", "GET", USERS, {}),
    Case("read.blogs.bearer", "blogger_read", "GET", USERS, {"bearer": BEARER}),
    Case("draft.post", "blogger_draft", "POST", f"{GOOGLE}/9/posts?isDraft=true", {"body": PAYLOAD}),
    Case("draft.post.bearer", "blogger_draft", "POST", f"{GOOGLE}/9/posts?isDraft=true", {"body": PAYLOAD, "bearer": BEARER}),
)

# 변경 전 나무(a8001c3)에서 잰 요청 바이트 전체의 sha256 — 이 값이 바뀌면 기존 길의 요청이 달라진 것이다(고치는 것은 이 값이 아니라 코드다).
PINNED = {
    "update.manifest": "d753921f95c225050d584828b2dba3b65fdcd97634c73b185a9f8898b33e4671",
    "update.manifest_sig": "8340d53e8c36a9162a3d704b79b8cd1b18d08191ed2973a9baa9fc1348a149ad",
    "update.asset": "bbce2586955dcc942ec3e4e84a8f5a537b36286c59524785e66e5ea14254801c",
    "pages.site": "9c6d483a6da73e372d953fa85fa726b030f76e033386b5b32d325e06707a05fd",
    "pages.site_try3": "1c8f2a59f90aadd34a1ce222f1b2c1f1be57a39f6507610271ecfef4b50df0f9",
    "pages.site_gzip": "1ee9016e666e54a946b176a5d6e7e1988df72dd59950e8ced447592dc6870f8b",
    "oauth.token": "d925a7e5cd5d72610187801029b45d7272354ebb3c03e08f60004c33199ae116",
    "oauth.revoke": "4caddbf18825c3e30c8be2f2a627d6a33036f06dd68f9e298ce304f0ef4106ad",
    "read.blog": "c52741abe7a20800d9d1a26e263f51067acd34e453da79eb197423588081aca1",
    "read.blog.bearer": "75943bc27c2d6e60378baba24f810e9d2c3625c60bc429fa8a08d049041382d4",
    "read.posts": "0e5b65c4cb752109e3d2048081b1c174b80b25cf04c9a356b6e8442959779a59",
    "read.posts.bearer": "eaaf34edc601ecf238ad209ae3f65f4bb6e0a74c7e16546cea0e28a70ae807a3",
    "read.post": "d10524952cc4ab75626a394bab5634e9e45678f3bf3cdc9e1b3e4fab3760fdcb",
    "read.post.bearer": "e8bdb514f36087f5ab556bcf194e9dc6bb4aa5ce11000dfb80409fa076e765cc",
    "read.blogs": "db37843e8848b507d01e199215a8f80659ae7af2d9f43e5648809bf4f8332ddb",              # INPUTS-2 A-fix: 이 길을 더한 나무에서 잰 값(읽기 전용 GET·질의 없음·본문 없음·토큰 없음)
    "read.blogs.bearer": "384ed6e23882d4c1118f6238b333ed210403ae78af9808da16da06993cddc258",       # 같은 요청에 `Authorization` 한 줄만 더 붙은 값
    "draft.post": "60630c0d59d4e8a65a9aef9c3a3d429f069db0a7d01df68281a34d9384941f19",
    "draft.post.bearer": "9c7bbbe223ed16c427896c356f1fdb59536548bc2954fc4343018ccc7005a0af",
}


def sent_bytes(case, test=None):
    """가짜 전송기로 요청 하나를 돌려 실제로 나간 바이트 전체와 막힌 바깥 호출 목록을 돌려준다."""
    env = ns.Harness(test, OK, switches=ns.USE_SWITCHES[case.use])
    with env, og.Tripwire() as wire:
        env.client.request(case.use, case.method, case.url, **case.kwargs)
    return bytes(env.last_socket.sent), wire.calls


def snapshot():
    """모든 경우의 (요청 줄, sha256) — 변경 전·후 나무에서 같은 표를 만들어 보고서의 '전후 바이트 비교표' 로 쓴다."""
    table = {}
    for case in CASES:
        sent, calls = sent_bytes(case)
        assert calls == [], case.id
        table[case.id] = (sent.split(b"\r\n", 1)[0].decode("ascii"), hashlib.sha256(sent).hexdigest())
    return table


class ExistingRoutesUnchangedTest(unittest.TestCase):
    def test_every_old_route_sends_exactly_the_pinned_request_bytes(self):
        """모든 기존 길(토큰 있음·없음)의 요청 바이트 전체가 변경 전 해시와 같다 — 머리글 순서·값·본문·줄 끝 한 바이트까지."""
        for case in CASES:
            with self.subTest(case=case.id):
                sent, calls = sent_bytes(case, self)
                self.assertEqual(calls, [], "진짜 바깥 호출이 일어났다")
                self.assertEqual(hashlib.sha256(sent).hexdigest(), PINNED[case.id], sent.decode("latin-1"))

    def test_the_pins_cover_exactly_the_cases_and_the_cases_cover_every_old_route(self):
        """핀 표와 경우 표가 같은 목록이고, 기존 용도의 길이 하나도 빠지지 않았다(길이 늘면 이 시험이 빨개져 핀도 함께 늘리게 한다). 토큰을 붙일 수 있는 길은 붙인 경우와 안 붙인 경우를 둘 다 가진다."""
        self.assertEqual(sorted(PINNED), sorted(case.id for case in CASES))
        self.assertEqual(len({case.id for case in CASES}), len(CASES), "경우 이름이 겹친다")
        for use in OLD_USES:
            for number, route in enumerate(endpoints.ENDPOINTS[use].routes):
                with self.subTest(use=use, route=number):
                    hits = [case for case in CASES if case.use == use and case.method == route.method and route.matches(urlsplit(case.url).path)]
                    self.assertTrue(hits, f"{use} 의 {route.shown} 길을 핀으로 못박은 경우가 없다")
                    if route.bearer:
                        self.assertTrue(any("bearer" in case.kwargs for case in hits) and any("bearer" not in case.kwargs for case in hits), f"{route.shown}: 토큰을 붙인 경우와 안 붙인 경우가 둘 다 있어야 한다")

    def test_no_old_route_carries_a_key_header_and_none_ever_sends_one(self):
        """기존 길은 '키 머리글' 칸이 비어 있고(칸이 아직 없던 변경 전 나무에서도 같은 뜻 — `getattr`), 어떤 기존 요청에도 `x-goog-api-key` 머리글이 없다. `Authorization` 은 토큰을 붙인 경우에만 나간다."""
        for use in OLD_USES:
            for route in endpoints.ENDPOINTS[use].routes:
                self.assertEqual(getattr(route, "key_header", ""), "", f"{use}: {route.shown}")
        for case in CASES:
            with self.subTest(case=case.id):
                sent, _calls = sent_bytes(case, self)
                names = [line.split(":", 1)[0].lower() for line in sent.split(b"\r\n\r\n")[0].decode("ascii").split("\r\n")[1:]]
                self.assertNotIn("x-goog-api-key", names)
                self.assertEqual("authorization" in names, "bearer" in case.kwargs)

    def test_the_old_uses_are_still_in_the_table_and_the_token_is_never_echoed_outside_the_header(self):
        """기존 다섯 용도가 표에 그대로 있고, 토큰 값은 요청 안에서 `Authorization` 줄 한 곳에만 나온다(본문·요청 줄·다른 머리글에 새지 않는다)."""
        self.assertTrue(set(OLD_USES) <= set(endpoints.ENDPOINTS))
        for case in CASES:
            if "bearer" in case.kwargs:
                with self.subTest(case=case.id):
                    sent, _calls = sent_bytes(case, self)
                    self.assertEqual(sent.count(BEARER.encode("ascii")), 1)
                    self.assertIn(b"\r\nAuthorization: Bearer " + BEARER.encode("ascii") + b"\r\n", sent)

    def test_the_blog_list_road_is_a_bodyless_get_and_the_token_goes_in_one_header_only(self):
        """INPUTS-2 A-fix — 넷째 읽기 길(`GET /blogger/v3/users/self/blogs`, 결정 D-1123)의 핀이 해시만이 아니라 모양도 드러낸다: 읽기 전용 `GET` 하나·질의 없음·본문 없음(`Content-Length`·`Content-Type` 도 없다)·
        토큰은 `Authorization` 한 줄뿐(토큰을 붙이지 않은 경우에는 그 줄도 없다). 표 쪽도 같다 — 이 길은 `GET`·질의 없음·본문 한도 0 이다."""
        road = "/blogger/v3/users/self/blogs"
        mine = [route for route in endpoints.ENDPOINTS["blogger_read"].routes if route.matches(road)]
        self.assertEqual(len(mine), 1)
        self.assertEqual((mine[0].method, mine[0].query, mine[0].max_body, mine[0].bearer), ("GET", (), 0, True))
        cases = {case.id: case for case in CASES}
        for case_id, token in (("read.blogs", False), ("read.blogs.bearer", True)):
            with self.subTest(case=case_id):
                sent, calls = sent_bytes(cases[case_id], self)
                self.assertEqual(calls, [], "진짜 바깥 호출이 일어났다")
                head, separator, body = sent.partition(b"\r\n\r\n")
                self.assertEqual((separator, body), (b"\r\n\r\n", b""), "본문이 없다")
                lines = head.decode("ascii").split("\r\n")
                self.assertEqual(lines[0], "GET " + road + " HTTP/1.1", "읽기 전용 GET 하나 — 질의도 없다")
                names = [line.split(":", 1)[0].lower() for line in lines[1:]]
                self.assertEqual(names.count("authorization"), 1 if token else 0)
                self.assertTrue({"content-length", "content-type", "transfer-encoding", "x-goog-api-key"}.isdisjoint(names), names)


if __name__ == "__main__":
    unittest.main()
