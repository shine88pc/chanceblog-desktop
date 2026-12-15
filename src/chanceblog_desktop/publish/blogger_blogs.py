"""Blogger API 의 다섯째 요청(읽기 길로는 넷째) — '내 블로그 목록'(INPUTS-2 A, 운영자 확인 073 ①, 설계 `docs/UI_INPUTS.md` 2절·4-3절, 결정 D-1123·D-1124). `blogger.py` 가 만드는 네 요청과 같은 방식이고 같은 용도(`blogger_read`)다.

`GET /blogger/v3/users/self/blogs`(질의 없음) 한 번으로 로그인한 계정의 블로그 이름·번호·공개 주소의 호스트를 받는다 — 읽기 전용이고 같은 호스트(`www.googleapis.com`)·같은 권한 범위(`auth/blogger` 하나)라 새 호스트도 새 권한도 없다.
길은 접속 틀의 소스 표(`net/endpoints.py`)가 정하고 여기서는 `url_for` 로만 주소를 만든다. 공개 함수의 첫 문장은 관문(`require_net("blogger_read")`)이다 — 로그인이 꺼져 있으면 아무것도 보내지 않는다.

**응답은 외부 데이터다**(NET R3 — 쓰기 전에 모양을 본다): 객체인가 · `kind` 가 있으면 `blogger#blogList` 인가 · `items` 는 없거나 목록인가 · 목록의 **모든** 항목이 객체이고 번호(`id`)는 숫자 25자 이하의 글이고 같은 번호가 둘이 아니고
이름(`name`)은 태그·제어 문자를 지운 비어 있지 않은 글(500자 이하)인가. **하나라도 틀리면 목록 전체를 거절한다**(`NET_RESPONSE_INVALID` — 일부만 골라 보여 주지 않는다). `url` 은 한 칸만 읽어 정규화한 호스트로 바꾸고 원래 글은 버린다(못 읽으면 그 항목만 호스트 없음 — 목록 전체를 거절하지 않는다). 그 밖의 모르는 필드는 읽지도 않고 버린다(`description`·`posts` 등).
화면에 보이는 이름은 80자까지(넘으면 `…`)이고, 보이는 블로그는 50개까지다(`more` 가 참이면 더 있다). 서버가 보낸 오류 문장은 읽지 않는다(`blogger.failure` 가 사유 낱말만 본다).

**알려진 한계**: 구글이 실제로 돌려주는 응답의 모양은 실제 로그인 뒤에야 확실히 알 수 있다 — 가짜 서버 시험은 구글 문서의 알려진 모양과 틀린 모양들로만 한다. 실제 응답 확인은 Blogger 로그인을 켜는 시험 때 운영자 PC 에서 한 번 한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import capabilities
from ..safe_host import blog_host
from ..net.endpoints import url_for
from ..net.errors import REASON_SHAPE, invalid
from . import blogger as api

USE = api.USE_READ
PATH = "/blogger/v3/users/self/blogs"
KIND = "blogger#blogList"
MAX_BLOGS = 50                  # 보이는 블로그 수 상한 — 더 있으면 `more`
MAX_SHOWN_NAME = 80             # 화면에 보이는 이름의 길이 상한(넘으면 끝을 `…` 로)


@dataclass(frozen=True)
class MyBlog:
    blog_id: str                # 숫자 25자 이하
    name: str = field(repr=False)   # 태그·제어 문자를 지운 글자(80자까지) — 응답 글이라 repr 에 나오지 않는다
    host: object = field(default=None, repr=False)   # 응답 `url` 에서 정규화한 호스트만(없거나 못 읽으면 None — 원래 주소·길·질의는 어디에도 남지 않는다)


@dataclass(frozen=True)
class BlogList:
    blogs: tuple                # `MyBlog` 들(50개까지)
    more: bool                  # 50개를 넘는 블로그가 더 있다(보이지 않는다)


def _shape(phase):
    return invalid(USE, REASON_SHAPE, phase=phase)


def _shorten(name):
    return name if len(name) <= MAX_SHOWN_NAME else name[:MAX_SHOWN_NAME - 1] + "…"


def _item(item):
    if not isinstance(item, dict):
        raise _shape("item")
    blog_id, name = item.get("id"), api.plain_text(item.get("name"))
    if not isinstance(blog_id, str) or api.NUMBER.fullmatch(blog_id) is None or not name:
        raise _shape("item")
    return MyBlog(blog_id, _shorten(name), blog_host(item.get("url")))


def list_my_blogs(client, token):
    """`GET /blogger/v3/users/self/blogs` → `BlogList`(블로그가 없으면 빈 목록). 응답이 이상하면 목록 전체를 거절한다(`NET_RESPONSE_INVALID`)."""
    capabilities.require_net(USE, "Blogger 내 블로그 가져오기")
    response = client.request(USE, "GET", url_for(USE, "GET", PATH), bearer=token.reveal())
    if not response.ok:
        raise api.failure(response, write=False)
    data = response.json()
    if not isinstance(data, dict):
        raise _shape("object")
    if data.get("kind") is not None and data.get("kind") != KIND:
        raise _shape("kind")
    items = data.get("items")
    if items is None:
        return BlogList((), False)
    if not isinstance(items, list):
        raise _shape("items")
    found, seen = [], set()
    for item in items:
        blog = _item(item)
        if blog.blog_id in seen:
            raise _shape("duplicate")
        seen.add(blog.blog_id)
        found.append(blog)
    return BlogList(tuple(found[:MAX_BLOGS]), len(found) > MAX_BLOGS)


__all__ = ["BlogList", "KIND", "MAX_BLOGS", "MAX_SHOWN_NAME", "MyBlog", "PATH", "list_my_blogs"]
