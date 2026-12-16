"""'내 블로그 가져오기' 시험 도우미(시험이 아니다 — INPUTS-2 A, 운영자 확인 073 ①, 결정 D-1123·D-1124) — 가짜 구글에 **일곱째 모양**을 더한다.

`blogger_support.SHAPES` 는 여섯 모양 그대로 둔다(BLOGGER 갈래가 못박은 표 — 그 갈래 시험이 여섯이라고 센다). 일곱째 모양 `GET /blogger/v3/users/self/blogs`(질의 없음·Bearer 있음·본문 없음)는
이 파일이 **독립으로** 적고(생산 표 `net/endpoints.py` 를 읽어 오지 않는다) `BlogsGoogle` 이 여섯 모양에 이것을 더해 요청 모양을 엄격히 검사한다 — 어긋나면 400 으로 답하고 `violations` 에 적는다.
가짜 값은 `blogger_support` 와 같이 `CANARY_` 를 이어 붙여 만든다. 소켓은 한 번도 열리지 않는다(접속 틀의 `_dial` 자리에 끼운다).
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import blogger_support as bs  # noqa: E402
import key_leak_support as kls  # noqa: E402

LIST_PATH = "/blogger/v3/users/self/blogs"
# 독립으로 적은 일곱째 모양 — (호스트, 방법, 길, 질의(정확히 없음), 본문 종류(없음), Bearer 있음)
LIST_SHAPE = (bs.API_HOST, "GET", re.compile(re.escape(LIST_PATH)), {}, None, True)
SHAPES = (*bs.SHAPES, LIST_SHAPE)
MINE = "mine"                                                         # 가짜 서버의 응답 이름 — `mode[MINE]`·`push(MINE, …)` 가 쓴다
KIND = "blogger#blogList"


def blog_item(blog_id, name, **extra):
    """구글 문서의 `blogger#blog` 항목 모양 — 앱이 읽는 것은 번호·이름과 `url` 의 호스트뿐이고 나머지(`description`·`posts` …)는 읽지도 않는다. `extra` 로 칸을 더하거나 덮어쓴다."""
    item = {"kind": "blogger#blog", "id": blog_id, "name": name, "description": "CANARY_DESCRIPTION <i>x</i>", "published": "2026-01-01T00:00:00-08:00", "updated": "2026-11-01T00:00:00-08:00",
            "url": f"https://blog-{blog_id}.example.test/", "selfLink": f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}", "posts": {"totalItems": 3, "selfLink": "https://x.example.test/p"},
            "pages": {"totalItems": 0}, "locale": {"language": "ko", "country": "KR", "variant": ""}}
    item.update(extra)
    return item


def blog_list(*items, kind=KIND):
    """`blogger#blogList` 본문 — `kind=None` 이면 `kind` 칸이 없다."""
    body = {"items": list(items)}
    if kind is not None:
        body["kind"] = kind
    return body


def raw_reply(raw, status=200, content_type="application/json; charset=UTF-8"):
    """JSON 이 아닌 바이트·깨진 본문도 그대로 돌려주는 답(`bs.Reply(raw=…)`) — 큐에 `push(MINE, raw_reply(b"..."))` 로 넣는다."""
    return bs.Reply(status, raw=bs.ns.http_response(status, "X", (("Content-Type", content_type),), raw))


class BlogsGoogle(bs.FakeGoogle):
    """가짜 구글 + 일곱째 모양. 응답 이름은 `mine` 이고 기본 답은 `self.blogs`(번호 → 이름·주소)로 만든 목록이다(`mode[MINE]`: `ok` · `empty`(블로그가 없는 계정) · `status:<코드>[:사유]`)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mode[MINE] = "ok"

    def shape_of(self, request):
        found = super().shape_of(request)
        if found is not None:
            return found
        host, method, path, query, content_type, bearer = LIST_SHAPE
        same = request.host == host and request.method == method and path.fullmatch(request.path) and request.query == query and len(request.query_pairs) == len(query)
        return LIST_SHAPE if same else None

    @staticmethod
    def route(request):
        if request.host == bs.API_HOST and request.method == "GET" and request.path == LIST_PATH:
            return MINE
        return bs.FakeGoogle.route(request)

    def respond(self, name, request):
        if name != MINE:
            return super().respond(name, request)
        if request.bearer not in self.access_tokens:
            return bs.google_error(401, "authError")
        mode = self.mode[MINE]
        if mode.startswith("status:"):
            status, _, reason = mode[7:].partition(":")
            return bs.google_error(int(status), reason)
        return bs.Reply(200, self.listing(mode))

    def listing(self, mode="ok"):
        if mode == "empty":
            return {"kind": KIND}                                      # 블로그가 하나도 없는 계정은 `items` 칸이 없다(구글 문서의 모양)
        return blog_list(*(blog_item(blog_id, info["name"], url=info["url"]) for blog_id, info in self.blogs.items()))


# ---- 예외 연쇄(A-fix3 — 안전 S 검증자 R-6, 변이 T13) -------------------------------------------------------------------------------------------
# 오류의 세부·`repr`·로그 한 줄·화면 문구만 보면, 예외에 붙은 앞선 오류(`__cause__`·`__context__`)나 `__notes__`·속성에 토큰·서버 글을 실어도 시험이 모른다 — 연쇄를 따라가며 본다.
HIDDEN_BODY_OK = frozenset({"ParseError", "JSONDecodeError", "UnicodeDecodeError", "StopIteration"})      # 깨진 본문을 읽다 난 해석 오류 — `raise … from None` 이 가려 트레이스백·로그에는 찍히지 않는다(알려진 한계: 본문 전체를 담고 있다)


def visible_chain(error):
    """파이썬이 트레이스백·로그에 찍는 연쇄 → 오류 목록 — `__cause__` 가 있으면 그것, 없고 숨김 표시(`from None`)가 없으면 `__context__`. 고리가 있어도 한 번씩만."""
    found, seen = [], set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        found.append(error)
        error = error.__cause__ if error.__cause__ is not None else (None if error.__suppress_context__ else error.__context__)
    return found


def reachable_chain(error):
    """오류에서 `__cause__`·`__context__` 로 닿는 모든 오류 — `from None` 으로 가린 것까지(트레이스백에는 안 보이지만 프로그램은 닿을 수 있다). 고리가 있어도 한 번씩만."""
    found, seen, stack = [], set(), [error]
    while stack:
        current = stack.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        found.append(current)
        stack += [current.__cause__, current.__context__]
    return found


def chain_problems(error, secrets, server=()):
    """오류 연쇄에서 비밀(`secrets`)·서버 글(`server`)이 나온 곳의 설명 목록(비어 있어야 한다).
    · 트레이스백·로그에 찍히는 연쇄(`visible_chain`)의 모든 오류 — 비밀도 서버 글도 없어야 한다.
    · `from None` 으로 가려진 오류 — 비밀은 없어야 하고, 서버 글은 깨진 본문을 읽다 난 해석 오류(`HIDDEN_BODY_OK`)에만 허용한다(그 글은 트레이스백·로그에 찍히지 않는다).
    글(종류 이름·`str`·`repr`·`args`·`__notes__`·앱 오류의 세부·칸·사용자 문구·로그 줄)뿐 아니라 오류 객체의 속성(`vars` — 예: `JSONDecodeError.doc`)과 `args` 안의 글·바이트도 본다."""
    visible = {id(item) for item in visible_chain(error)}
    found = []
    for item in reachable_chain(error):
        name, shown = type(item).__name__, id(item) in visible
        probes = [*secrets, *server] if shown or name not in HIDDEN_BODY_OK else list(secrets)
        texts = [name, *kls.error_texts(item), *[str(note) for note in getattr(item, "__notes__", ())]]
        hits = [f"{name} 글: {probe}" for text in texts for probe in kls.text_hits(text, probes)]
        hits += [f"{name} 속성·args: {hit}" for hit in kls.graph_hits([dict(vars(item)), item.args], probes)]
        found += [("보이는 연쇄 " if shown else "가려진 연쇄 ") + hit for hit in hits]
    return found
