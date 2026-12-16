"""블로그 주소 해석기(UXREG-A 2-1, 결정 D-1150 이후) — 사용자가 붙여 넣은 주소 **하나**에서 어떤 블로그인지(종류·호스트·번호·소유자·저장소·아이디)를 읽는 순수 함수. 글자 처리만 한다.

**주소로 사이트에 접속하지 않는다**: 이 파일은 접속·파일·환경 변수를 모른다(시험이 소스를 훑어 못박는다). 호스트를 안전하게 읽는 일은 중립 부품 `safe_host.py` 가 하고,
이 파일은 그 결과를 블로그 종류(Blogger 관리 화면·Blogger 공개·사용자 지정 도메인·GitHub Pages·네이버)로 나누고 종류마다 값을 뽑는다. Blogger 관리 화면 주소의 번호와 네이버 아이디는 기존 `blog_form.extract_ref` 가 뽑는다(복사하지 않는다 —
`extract_ref` 가 모르는 `draft.blogger.com`·`/blog/post/edit/번호/글번호` 모양은 이 파일이 `www.blogger.com/blog/posts/번호` 로 고쳐 읽은 뒤 `extract_ref` 에 넘긴다). GitHub 소유자·저장소 규칙은 `site_address.OWNER`·`REPO` 를 그대로 쓴다.

결과는 둘 중 하나다: `Address`(읽었다 — 종류·호스트·값·알릴 일) 또는 `AddressProblem`(읽을 수 없다 — 이유 이름표 하나와 쉬운 한 문장). 문장은 `blog_address_text.py` 에 있고 `text.py` 의 `T` 에 합쳐 있다.

종류를 가르는 순서(앞의 것이 먼저): ① 호스트가 `blogger.com`·`www.blogger.com`·`draft.blogger.com` → 관리 화면(번호 필요) ② `naver.com` 계열 → 네이버(`blog.naver.com`·`m.blog.naver.com` 만 아이디를 읽는다) ③ `github.com`·`*.github.io`·`*.github.com` → GitHub Pages
④ `이름.blogspot.<나라 끝>` → Blogger 공개 주소(호스트만) ⑤ 그 밖 → 사용자 지정 도메인(호스트만 — Blogger 인지는 '내 블로그 목록' 의 `url` 과 견줘 본다). `want` 가 있으면 사용자가 고른 종류와 다른 주소를 `wrong_kind` 로 알린다
(사용자 지정 도메인은 어느 종류인지 글자만으로 알 수 없어서 GitHub·네이버를 골랐을 때는 `pages_shape`·`naver_shape` 로 알린다).
**알려진 한계**: `소유자.github.io/첫토막` 의 첫 토막은 저장소로 읽는다(사용자 사이트의 하위 쪽 주소도 저장소처럼 보인다 — 만든 공개 주소는 등록 표시용이고 이름 칸에서 고칠 수 있다). 사용자 지정 도메인의 GitHub Pages 는 소유자·저장소를 알 수 없다.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import parse_qs

from ...safe_host import NOTICES, PROBLEMS, AddressError, parse
from . import blog_form as bf
from . import site_address as sa
from .text import T

KIND_BLOGGER_ADMIN = "blogger_admin"                           # blogger.com 관리 화면 주소 — 번호를 바로 읽는다
KIND_BLOGGER_PUBLIC = "blogger_public"                         # 이름.blogspot.<나라 끝> — 호스트만 읽는다
KIND_CUSTOM = "custom_domain"                                  # 그 밖의 공개 주소 — Blogger 사용자 지정 도메인일 수 있다(호스트만, 맞는지는 내 블로그 목록과 견줘 본다)
KIND_PAGES = "pages"                                           # 소유자.github.io[/저장소] · github.com/소유자/저장소
KIND_NAVER = "naver"                                           # blog.naver.com/아이디[/글번호] · m.blog.naver.com · PostList.naver?blogId=
ADDRESS_KINDS = (KIND_BLOGGER_ADMIN, KIND_BLOGGER_PUBLIC, KIND_CUSTOM, KIND_PAGES, KIND_NAVER)
FAMILY = {KIND_BLOGGER_ADMIN: "blogger", KIND_BLOGGER_PUBLIC: "blogger", KIND_CUSTOM: "blogger", KIND_PAGES: "github", KIND_NAVER: "naver"}      # 주소 종류 → 사용자가 '블로그 추가' 에서 고르는 종류(`blog_form.KINDS`)
EXTRA_PROBLEMS = ("wrong_kind", "blogger_page", "pages_shape", "naver_shape")        # 종류를 알고 난 뒤의 이유 — 공통 이유(`safe_host.PROBLEMS`)에 더한다
PROBLEM_CODES = tuple(PROBLEMS) + EXTRA_PROBLEMS
NOTICE_CODES = tuple(NOTICES)
KIND_TEXT_KEYS = {"blogger": "blogaddr_kind_blogger", "github": "blogaddr_kind_github", "naver": "blogaddr_kind_naver"}
BLOGGER_ADMIN_HOSTS = ("blogger.com", "www.blogger.com", "draft.blogger.com")
ADMIN_HOST = "www.blogger.com"                                 # 관리 화면 주소의 정규화한 호스트 — `draft.` 도 이쪽으로 고쳐 읽는다
GITHUB_HOSTS = ("github.com", "www.github.com")
EDITOR_PAGES = ("post", "page")                                # `/blog/post/edit/번호/글번호` · `/blog/page/edit/번호/쪽번호` — 관리 화면에서 글·쪽을 고치는 주소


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


def _segments(path):
    return [piece for piece in path.split("/") if piece]


def _rebuilt(host, pieces, query):
    """`extract_ref` 에 넘길 주소 글 — 고쳐 읽은 호스트와 길·질의."""
    return f"https://{host}/" + "/".join(pieces) + (f"?{query}" if query else "")


def _query_ids(query, pattern):
    """질의 속 `blogID`·`blogId` 값들 → `(모양이 맞는 값들, 모양이 틀린 값이 있나)`. 대소문자가 다른 이름도 같은 인자로 본다."""
    values = [value for name, items in parse_qs(query).items() if name.lower() == "blogid" for value in items if value]
    return [value for value in values if pattern.fullmatch(value)], any(pattern.fullmatch(value) is None for value in values)


def _blogger_admin(parsed, segments, notices):
    if parsed.host == "draft.blogger.com":
        notices.append("draft_host")
    pieces = list(segments)
    if len(pieces) >= 4 and pieces[0] == "blog" and pieces[1] in EDITOR_PAGES and pieces[2] == "edit":
        pieces = ["blog", "posts", pieces[3]]                  # 글·쪽을 고치는 화면 `blog/post/edit/번호/…` → `blog/posts/번호`(맨 앞 모양만)
    path_number = ""
    if len(pieces) >= 3 and pieces[0] == "blog" and pieces[1] in bf.BLOGGER_PAGES and bf.BLOGGER_NUMBER.fullmatch(pieces[2]):
        path_number = pieces[2]
    query_numbers, bad_query = _query_ids(parsed.query, bf.BLOGGER_NUMBER)
    numbers = {value.lstrip("0") or "0" for value in ([path_number] if path_number else []) + query_numbers}
    if bad_query or len(numbers) != 1:                         # 길과 질의가 서로 다른 번호를 말하면 어느 블로그인지 가릴 수 없어 거절한다
        return AddressProblem("blogger_page")
    return Address(KIND_BLOGGER_ADMIN, host=ADMIN_HOST, number=numbers.pop(), notices=tuple(notices))


def _naver(parsed, segments, notices):
    if parsed.host not in bf.NAVER_HOSTS:
        return AddressProblem("naver_shape")
    path_id, found = bf.extract_ref("naver", _rebuilt(parsed.host, segments, ""))
    query_ids, bad_query = _query_ids(parsed.query, bf.NAVER_ID)
    ids = {value.lower() for value in ([path_id] if found else []) + query_ids}
    if bad_query or len(ids) != 1:                             # 길과 질의가 서로 다른 아이디를 말하면 거절한다
        return AddressProblem("naver_shape")
    naver_id = path_id if found else query_ids[0]
    if len(segments) > 1 and segments[0] == naver_id:          # 아이디가 길에 있고 뒤에 글번호 같은 것이 더 붙어 있다 — 쓰지 않았다
        notices.append("path_dropped")
    return Address(KIND_NAVER, host=parsed.host, naver_id=naver_id, notices=tuple(notices))


def _pages(parsed, segments, notices):
    host = parsed.host
    if host in GITHUB_HOSTS:
        if len(segments) < 2:
            return AddressProblem("pages_shape")
        owner, repo = segments[0], segments[1]
        if repo.lower().endswith(".git"):
            repo = repo[:-4]
        if sa.OWNER.fullmatch(owner) is None or sa.REPO.fullmatch(repo) is None:
            return AddressProblem("pages_shape")
        if len(segments) > 2:
            notices.append("path_dropped")
        return Address(KIND_PAGES, host=owner.lower() + sa.PAGES_SUFFIX, owner=owner, repo=repo, notices=tuple(notices))
    labels = host.split(".")
    if not host.endswith(sa.PAGES_SUFFIX) or len(labels) != 3:
        return AddressProblem("pages_shape")                   # `github.io` 만·`a.b.github.io`·`gist.github.com`·`api.github.com` 같은 것
    owner = labels[0]
    if sa.OWNER.fullmatch(owner) is None:
        return AddressProblem("pages_shape")
    if not segments:
        return Address(KIND_PAGES, host=host, owner=owner, repo=host, notices=tuple(notices))        # 사용자 사이트 — 저장소 이름이 곧 `소유자.github.io`
    repo = segments[0]
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if sa.REPO.fullmatch(repo) is None:
        return AddressProblem("pages_shape")
    if len(segments) > 1:
        notices.append("path_dropped")
    return Address(KIND_PAGES, host=host, owner=owner, repo=repo, notices=tuple(notices))


def _classify(parsed):
    host, notices, segments = parsed.host, list(parsed.notices), _segments(parsed.path)
    if host in BLOGGER_ADMIN_HOSTS:
        return _blogger_admin(parsed, segments, notices)
    if host == "naver.com" or host.endswith(".naver.com"):
        return _naver(parsed, segments, notices)
    if host in GITHUB_HOSTS or host == "github.io" or host.endswith(sa.PAGES_SUFFIX) or host.endswith(".github.com"):
        return _pages(parsed, segments, notices)
    labels = host.split(".")
    pairs = list(zip(labels, labels[1:]))
    if ("blogger", "com") in pairs:
        return AddressProblem("blogger_page")                  # `foo.blogger.com`·`blogger.com.evil.com` — 관리 화면도 공개 주소도 아닌 위장 모양
    if ("naver", "com") in pairs:
        return AddressProblem("naver_shape")                   # `blog.naver.com.evil.com` 같은 위장 모양
    if ("github", "com") in pairs or ("github", "io") in pairs:
        return AddressProblem("pages_shape")                   # `owner.github.io.evil.com` 같은 위장 모양
    if segments:
        notices.append("path_dropped")
    kind = KIND_BLOGGER_PUBLIC if labels[1:2] == ["blogspot"] else KIND_CUSTOM
    return Address(kind, host=host, notices=tuple(notices))


def resolve(text, want=None):
    """붙여 넣은 글 → `Address` 또는 `AddressProblem`. `want` 는 사용자가 '블로그 추가' 에서 고른 종류(`naver`·`blogger`·`github`) — 다른 종류의 주소면 `wrong_kind` 로 알린다(모르는 값은 `None` 과 같다).
    입력이 무엇이든 예외를 내지 않는다."""
    try:
        parsed = parse(text)
    except AddressError as error:
        return AddressProblem(error.code)
    found = _classify(parsed)
    if isinstance(found, AddressProblem) or want not in bf.KINDS or found.family == want:
        return found
    if found.kind == KIND_CUSTOM and want in ("github", "naver"):
        return AddressProblem("pages_shape" if want == "github" else "naver_shape")
    return AddressProblem("wrong_kind", found=found.family, wanted=want)


def _address_of(value):
    if isinstance(value, Address):
        return value
    found = resolve(value) if isinstance(value, str) else None
    return found if isinstance(found, Address) else None


def _blogspot_name(host):
    labels = host.split(".")
    return labels[0] if len(labels) >= 3 and labels[1] == "blogspot" else ""


def _bare(host):
    return host[4:] if host.startswith("www.") and host.count(".") >= 2 else host


def same_blog_host(first, second):
    """두 주소(글 또는 `Address`)의 블로그가 같은가 — 정규화한 호스트가 같거나 `www.` 만 다르면 같다. blogspot 은 이름 토막이 같으면 나라 끝이 달라도 같다(블로그스팟은 방문한 나라에 따라 끝을 바꿔 보낸다).
    예외(호스트만으로는 같은 블로그인지 알 수 없는 종류): 관리 화면 주소는 번호가 같아야 하고 · 네이버는 아이디(대소문자 무시)가 같아야 하고 · GitHub Pages 는 호스트와 저장소가 같아야 한다.
    종류가 서로 다르거나 읽을 수 없는 쪽이 있으면 거짓이다."""
    one, two = _address_of(first), _address_of(second)
    if one is None or two is None:
        return False
    if KIND_BLOGGER_ADMIN in (one.kind, two.kind):
        return one.kind == two.kind and one.number == two.number
    if KIND_NAVER in (one.kind, two.kind):
        return one.kind == two.kind and one.naver_id.lower() == two.naver_id.lower()
    if KIND_PAGES in (one.kind, two.kind):
        return one.kind == two.kind and one.host == two.host and one.repo.lower() == two.repo.lower()
    names = _blogspot_name(one.host), _blogspot_name(two.host)
    if names[0] and names[1]:
        return names[0] == names[1]
    if names[0] or names[1]:
        return False
    return _bare(one.host) == _bare(two.host)


__all__ = ["ADDRESS_KINDS", "Address", "AddressProblem", "EXTRA_PROBLEMS", "FAMILY", "KIND_BLOGGER_ADMIN", "KIND_BLOGGER_PUBLIC", "KIND_CUSTOM", "KIND_NAVER", "KIND_PAGES", "NOTICE_CODES", "PROBLEM_CODES", "is_address",
           "resolve", "same_blog_host"]
