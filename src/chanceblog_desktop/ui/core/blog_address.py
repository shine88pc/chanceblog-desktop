"""블로그 주소 해석기(UXREG-A 2-1, 결정 D-1150 이후) — 사용자가 붙여 넣은 주소 **하나**에서 어떤 블로그인지(종류·호스트·번호·소유자·저장소·아이디)를 읽는 순수 함수. 글자 처리만 한다.

**주소로 사이트에 접속하지 않는다**: 이 파일은 접속·파일·환경 변수를 모른다(시험이 소스를 훑어 못박는다). 호스트를 안전하게 읽는 일은 중립 부품 `safe_host.py` 가 하고,
이 파일은 그 결과를 블로그 종류(Blogger 관리 화면·Blogger 공개·사용자 지정 도메인·GitHub Pages·네이버)로 나누고 종류마다 값을 뽑는다. Blogger 관리 화면 주소의 번호는 기존 `blog_form.extract_ref` 가 뽑는다(복사하지 않는다).

결과는 둘 중 하나다: `Address`(읽었다 — 종류·호스트·값·알릴 일) 또는 `AddressProblem`(읽을 수 없다 — 이유 이름표 하나와 쉬운 한 문장). 문장은 `blog_address_text.py` 에 있고 `text.py` 의 `T` 에 합쳐 있다.
이 파일의 **뼈대(WIP 1)** 는 공개 이름과 자료형만 있고 `resolve`·`same_blog_host` 의 본문은 WIP 2 에서 채운다.
"""
from __future__ import annotations

from dataclasses import dataclass

from ...safe_host import NOTICES, PROBLEMS
from .text import T

KIND_BLOGGER_ADMIN = "blogger_admin"                           # blogger.com 관리 화면 주소 — 번호를 바로 읽는다
KIND_BLOGGER_PUBLIC = "blogger_public"                         # 이름.blogspot.<나라 끝> — 호스트만 읽는다
KIND_CUSTOM = "custom_domain"                                  # 그 밖의 공개 주소 — Blogger 사용자 지정 도메인일 수 있다(호스트만, 맞는지는 내 블로그 목록과 견줘 본다)
KIND_PAGES = "pages"                                           # 소유자.github.io[/저장소] · github.com/소유자/저장소
KIND_NAVER = "naver"                                           # blog.naver.com/아이디[/글번호] · m.blog.naver.com · PostList.naver?blogId=
ADDRESS_KINDS = (KIND_BLOGGER_ADMIN, KIND_BLOGGER_PUBLIC, KIND_CUSTOM, KIND_PAGES, KIND_NAVER)
FAMILY = {KIND_BLOGGER_ADMIN: "blogger", KIND_BLOGGER_PUBLIC: "blogger", KIND_CUSTOM: "blogger", KIND_PAGES: "github", KIND_NAVER: "naver"}      # 주소 종류 → 사용자가 '블로그 추가' 에서 고르는 종류(`blog_form.KINDS`)
EXTRA_PROBLEMS = ("wrong_kind", "blogger_page", "blogspot_shape", "pages_shape", "naver_shape")        # 종류를 알고 난 뒤의 이유 — 공통 이유(`safe_host.PROBLEMS`)에 더한다
PROBLEM_CODES = tuple(PROBLEMS) + EXTRA_PROBLEMS
NOTICE_CODES = tuple(NOTICES)
KIND_TEXT_KEYS = {"blogger": "blogaddr_kind_blogger", "github": "blogaddr_kind_github", "naver": "blogaddr_kind_naver"}


@dataclass(frozen=True)
class Address:
    """읽은 주소 — 값은 종류가 쓰는 것만 채워진다(`blogger_admin`: 번호 · `pages`: 소유자·저장소 · `naver`: 아이디 · 나머지: 호스트). 호스트는 소문자·`https` 기준으로 정규화한 것이다."""
    kind: str
    host: str = ""
    number: str = ""
    owner: str = ""
    repo: str = ""
    naver_id: str = ""
    notices: tuple = ()                                        # `NOTICE_CODES` 중 있는 것(순서대로)

    @property
    def family(self):
        return FAMILY[self.kind]

    @property
    def notice_texts(self):
        return tuple(T[f"blogaddr_notice_{code}"] for code in self.notices)


@dataclass(frozen=True)
class AddressProblem:
    """읽을 수 없는 이유 — `code` 하나와 그 문장(`text`). `wrong_kind` 만 고정 이름 둘(`found` 읽은 종류 · `wanted` 고른 종류)이 문장에 들어간다."""
    code: str
    found: str = ""
    wanted: str = ""

    @property
    def text(self):
        if self.code == "wrong_kind":
            return T["blogaddr_problem_wrong_kind"].format(found=T[KIND_TEXT_KEYS.get(self.found, "blogaddr_kind_unknown")], wanted=T[KIND_TEXT_KEYS.get(self.wanted, "blogaddr_kind_unknown")])
        return T[f"blogaddr_problem_{self.code}"]


def is_address(result):
    return isinstance(result, Address)


def resolve(text, want=None):
    """붙여 넣은 글 → `Address` 또는 `AddressProblem`(본문은 WIP 2). `want` 는 사용자가 '블로그 추가' 에서 고른 종류(`naver`·`blogger`·`github`) — 다른 종류의 주소면 `wrong_kind` 로 알린다."""
    raise NotImplementedError("uxrega WIP 1 뼈대")


def same_blog_host(first, second):
    """두 주소(글 또는 `Address`)의 블로그가 같은가(본문은 WIP 2) — 정규화한 호스트가 같거나 `www.` 만 다르면 같다. blogspot 은 이름 토막이 같으면 나라 끝이 달라도 같다. 읽을 수 없는 쪽이 있으면 거짓이다."""
    raise NotImplementedError("uxrega WIP 1 뼈대")


__all__ = ["ADDRESS_KINDS", "Address", "AddressProblem", "EXTRA_PROBLEMS", "FAMILY", "KIND_BLOGGER_ADMIN", "KIND_BLOGGER_PUBLIC", "KIND_CUSTOM", "KIND_NAVER", "KIND_PAGES", "NOTICE_CODES", "PROBLEM_CODES", "is_address", "resolve", "same_blog_host"]
