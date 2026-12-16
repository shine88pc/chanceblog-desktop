"""Blogger 로그인 뒤 '내 블로그 가져오기' 흐름 — INPUTS-2 A(운영자 확인 073 ①, 설계 `docs/UI_INPUTS.md` 2절·4-3절, 결정 D-1125·D-1126, 화면 연결은 D-1127). `blogger_flow.py` 의 `check` 와 같은 모양의 읽기 하나다.

`list_blogs(ctx, slot)` 은 로그인한 계정의 블로그 이름·번호·공개 주소 호스트를 구글에 **한 번** 물어(`GET /blogger/v3/users/self/blogs`, 읽기 전용) 고르는 목록으로 돌려준다 — 값을 칸에 채우거나 저장하는 일은 하지 않는다(화면 층의 몫).
**공개 함수의 첫 문장은 관문이다**(`require_net("blogger_read")`): Blogger 로그인 스위치가 꺼져 있으면 슬롯을 찾기도 전에 멈추고 보관소·접속 클라이언트도 건드리지 않는다. 로그인 전(항목이 없거나 보관소에 갱신용 값이 없음)이면 `BLOGGER_NOT_CONNECTED` 로 멈추고 이때도 접속은 0건이다 —
접속은 로그인이 끝난 항목만 하고, 접근 토큰이 없거나 만료됐으면 갱신 요청 한 번(`blogger_flow._access`)이 앞선다. 모든 요청은 한도 관리(`QuotaGuard.acquire_entry`)를 지나고, 서버가 401 이라고 하면 토큰을 한 번 갱신해 같은 읽기를 한 번 다시 보낸다(읽기라 안전하다 — `blogger_flow._api` 와 같은 유일한 재전송).
영문·한글은 다른 블로그다 — 슬롯의 항목·클라이언트·토큰만 쓰고 다른 슬롯으로 넘기지 않는다. 읽기 실패는 연결 상태 표시를 바꾸지 않는다(연결 확인이 아니다). 토큰·클라이언트 값은 오류·로그·결과 어디에도 없다.

`BloggerAdapter` 에 `list_blogs` 메서드를 덧붙이고 화면에 잇는 일은 B 단계가 한다 — 그때 아래 한 줄(`adapter.client` 로 `publish/blogger_blogs.py` 의 함수를 직접 부르는 곳)이 그 메서드를 부르도록 바뀐다(어댑터의 공개 메서드 목록을 못박은 시험도 그때 같이 고친다).
"""
from __future__ import annotations

from dataclasses import dataclass

from .. import capabilities
from ..publish import blogger_blogs as blogs_api
from . import blogger_flow as flow
from . import external

KIND = "blogger_blogs"                 # 한도 장부에 적히는 호출 종류 이름


@dataclass(frozen=True)
class BlogsResult:
    slot: str
    blogs: tuple                       # `MyBlog`(번호·이름·호스트) 들 — 50개까지
    more: bool                         # 50개를 넘는 블로그가 더 있다

    def to_dict(self):
        return {"slot": self.slot, "blogs": [{"blog_id": item.blog_id, "name": item.name, "host": item.host} for item in self.blogs], "more": self.more}


def list_blogs(ctx, slot, *, keystore=None, adapter=None):
    """로그인한 계정의 블로그 목록을 읽는다(구글에 한 번 — 읽기 전용). 스위치가 꺼져 있거나 로그인 전이면 접속하지 않는다."""
    capabilities.require_net("blogger_read", "Blogger 내 블로그 가져오기")
    slot = flow.slot_key(slot)
    keystore = ctx.get_keystore() if keystore is None else keystore
    entry = flow._require_entry(ctx, slot)
    secrets = flow._credentials(entry, keystore, need_refresh=True)
    adapter = external.blogger_adapter() if adapter is None else adapter
    meter = flow._Meter(ctx, entry)
    found = flow._api(ctx, entry, secrets, adapter, meter, KIND, lambda token: blogs_api.list_my_blogs(adapter.client, token))
    return BlogsResult(slot, found.blogs, found.more)
