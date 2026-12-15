"""블로그 주소의 사이트 이름(호스트)을 안전하게 읽는 순수 부품(UXREG-A 2-1, 결정 D-1150 이후) — **글자 처리만 한다**: 접속·파일·환경 변수·시계·무작위가 없다(시험이 소스를 훑어 못박는다).

왜 따로 있나: '내 블로그 목록' 응답의 `url`(`publish/blogger_blogs.py`)과 사용자가 붙여 넣은 주소(`ui/core/blog_address.py`)가 **같은 규칙 한 벌**로 호스트를 읽어야 두 값이 서로 맞는지 비교할 수 있다.
`publish/` 는 `ui/core` 를 가져오지 않고 `ui/core` 는 `publish/` 를 가져오지 않으므로(층 규칙) 둘이 함께 가져오는 중립 자리가 필요하다 — 이 파일이다.

이 파일이 하는 일:
  · `parse(text)` — 붙여 넣은 글을 `Parsed`(방식·호스트·길·질의·# 뒤·알림)로. 안전하지 않으면 `AddressError`(이유 이름표 하나)를 낸다.
  · `blog_host(value)` — 응답의 `url` 같은 값에서 **정규화한 호스트**만 꺼낸다(안 되면 `None`). 응답 값이 이 함수 밖으로 그대로 나가는 일은 없다.

글 다듬기(사용자가 붙여 넣은 글에만 — 응답 값에는 하지 않는다): 앞뒤 공백·줄바꿈·따옴표·괄호·꺾쇠와 끝의 쉼표·마침표를 벗긴다. 공백·줄바꿈으로 나뉜 덩이가 둘 이상이면 주소처럼 보이는 첫 덩이만 쓰고 알린다(`multiple`).
`://` 가 든 덩이를 먼저, 없으면 점이 든 덩이를, 그것도 없으면 첫 덩이를 고른다. 붙여 넣은 글 전체는 `MAX_PASTE_CHARS`, 고른 주소는 `MAX_ADDRESS_CHARS`(500) 자까지다.
제어 문자·0 폭 글자·방향 제어 글자·BOM·줄 구분자·대리쌍·사설 영역 글자는 어디에 있든 거절한다(`control`) — 눈에 안 보이는 글자가 호스트를 속이지 못하게.

호스트 규칙(안전의 핵심, 시험이 표로 못박는다):
  · **ASCII 만** 받는다 — IDN·전각 점(`．` `。`)·닮은 글자·켈빈 기호 같은 것은 `non_ascii` 로 거절한다(소문자로 바꾸기 **전에** 본다). 퓨니코드(`xn--`) 글자는 ASCII 라서 그대로 받는다(알려진 한계: 유니코드 주소는 못 쓴다).
  · 소문자로, 끝 점 하나는 벗긴다. 점 사이 토막은 1–63자의 영문·숫자·`-`(처음·끝 `-` 없음), 전체 253자 이하, 마지막 토막은 영문 2–63자 또는 `xn--` 로 시작.
  · 사용자 정보(`@`)·`%`(퍼센트 부호화된 호스트 — 브라우저는 풀어 읽고 `urllib` 는 안 풀어서 서로 다르게 읽힌다)·백슬래시(브라우저는 `/` 로 읽는다)·대괄호·콜론 둘 이상·이중 방식(`https://https://`)은 거절한다.
  · 포트는 방식의 기본 포트(`https` 443·`http` 80)만 받고 버린다. IP 모양(마지막 토막이 숫자이거나 `0x` 16진수 — 10진·8진·16진 변형 포함)·`localhost`·내부 접미(`INTERNAL_SUFFIXES`)·점 없는 이름은 거절한다.
  · `blogspot` 토막이 든 호스트는 **정확히 `이름.blogspot.<나라 끝>`**(`BLOGSPOT_SUFFIXES` 의 끝)일 때만 받는다 — `a.blogspot.com.evil.com`·`a.b.blogspot.com`·`blogspot.com` 같은 모양은 `blogspot_shape`.
  · 마지막으로 `urllib.parse.urlsplit` 이 읽은 호스트가 이 파일이 읽은 호스트와 같은지 견준다 — 다르면 `confusing`(두 읽기가 어긋나는 주소는 어느 쪽이 맞는지 모르므로 쓰지 않는다).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

MAX_PASTE_CHARS = 2000                                      # 붙여 넣은 글 전체(여러 주소가 든 글까지)의 길이 한도 — 넘으면 보지도 않는다
MAX_ADDRESS_CHARS = 500                                     # 고른 주소 하나의 길이 한도 — 응답 주소의 표시 한도(`net/parse.check_display_url`)와 같다
MAX_HOST_CHARS = 253                                        # 호스트 전체 길이 한도(DNS)
MAX_LABEL_CHARS = 63                                        # 호스트의 점 사이 한 토막 길이 한도(DNS)

# 받을 수 없는 이유 이름표 — 모두 `ui/core/blog_address_text.py` 의 `blogaddr_problem_<이름>` 문장이 하나씩 있다(시험이 전수로 견준다)
PROBLEMS = ("empty", "too_long", "control", "scheme", "no_host", "userinfo", "port", "ip", "local", "no_dot", "non_ascii", "bad_host", "confusing", "blogspot_shape")
# 받았지만 알려 줄 일(하나라도 있으면 화면이 한 줄로 알린다) — `blogaddr_notice_<이름>` 문장이 하나씩 있다. 앞의 셋은 이 파일이, 뒤의 둘은 종류를 아는 `blog_address.resolve` 가 만든다.
NOTICES = ("multiple", "http_upgraded", "scheme_added", "path_dropped", "draft_host")

# 블로그스팟 주소 끝(나라별 `.com` 대신 쓰이는 이름) — 명시한 목록뿐이다(정렬·중복 없음을 시험이 지킨다). 목록에 없는 끝은 `blogspot_shape` 로 거절한다 — 알려진 한계, 더하려면 결정 행이 먼저다.
BLOGSPOT_SUFFIXES = ("ae", "al", "am", "ba", "be", "bg", "bj", "ca", "cf", "ch", "cl", "co.at", "co.id", "co.il", "co.ke", "co.nz", "co.uk", "co.za", "com", "com.ar", "com.au", "com.br", "com.by", "com.co",
                     "com.cy", "com.ee", "com.eg", "com.es", "com.mt", "com.ng", "com.tr", "com.uy", "cv", "cz", "de", "dk", "fi", "fr", "gr", "hk", "hr", "hu", "ie", "in", "is", "it", "jp", "kr", "li", "lt",
                     "lu", "md", "mk", "mx", "my", "na", "nl", "no", "pe", "pt", "qa", "re", "ro", "rs", "ru", "se", "sg", "si", "sk", "sn", "td", "tw", "ug", "vn")
# 사설·내부 이름에 쓰이는 끝 — `localhost`·점 없는 이름과 함께 거절한다(정렬해 둔다)
INTERNAL_SUFFIXES = (".arpa", ".corp", ".home", ".home.arpa", ".internal", ".intranet", ".lan", ".local", ".localdomain", ".localhost", ".private")
# 방식이 아니라 다른 종류의 주소로 읽히는 앞말 — 뒤에 숫자가 와도 `host:port` 로 읽지 않고 방식 오류로 알린다
OTHER_SCHEMES = ("about", "blob", "chrome", "data", "file", "ftp", "ftps", "git", "gopher", "intent", "irc", "javascript", "mailto", "news", "sftp", "sms", "ssh", "tel", "telnet", "view-source", "vbscript", "ws", "wss")

LEAD_STRIP = "\"'`“”‘’<>()[]{}「」『』《》"                    # 앞에서 벗기는 글자(공백 포함 — `strip()` 이 함께 벗긴다)
TRAIL_STRIP = LEAD_STRIP + ",;.。，、…"                              # 끝에서 벗기는 글자 — 문장 끝 쉼표·마침표가 주소에 붙어 오는 일이 흔하다
BAD_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp", "Zs"})      # 거절하는 글자 종류 — 제어·서식(0 폭·방향 제어·BOM)·대리쌍·사설 영역·줄/문단 구분자. 보통 공백(탭·줄바꿈 포함)은 다듬을 때 쓴다
KEEP_CONTROL = frozenset({"\t", "\n", "\r"})
DEFAULT_PORTS = {"http": "80", "https": "443"}

_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*")
_PORT_LIKE = re.compile(r"[0-9]{0,10}(?:[/?#]|$)")
_DOUBLE_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://")
_HOST_CHARS = re.compile(r"[a-z0-9.\-]+")
_LAST_IP = re.compile(r"[0-9]+|0x[0-9a-f]*")
_TLD = re.compile(r"[a-z]{2,63}|xn--[a-z0-9\-]{1,59}")
_PORT_DIGITS = re.compile(r"[0-9]{0,10}")
_ADDRESS_LIKE = re.compile(r"(?://)?[A-Za-z0-9.\-]+\.[A-Za-z]{2,}(?::[0-9]+)?(?:[/?#].*)?")   # 방식 없는 주소처럼 보이는 덩이(여러 개면 혼동으로 거절)


class AddressError(ValueError):
    """주소를 읽을 수 없다 — `code` 는 `PROBLEMS` 중 하나(고정 이름표)이고 입력한 글은 담지 않는다."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Parsed:
    """안전하게 읽은 주소 — 호스트는 소문자·끝 점 없음·ASCII, 방식은 늘 `https`(`http`·방식 없음은 바꿔 읽고 알린다). `path`·`query`·`fragment` 는 입력 그대로(한글 글 경로도 그대로 — 호스트와 달리 ASCII 가 아니어도 된다).
    `notices` 는 `NOTICES` 중 이 파일이 만든 것(순서대로)."""
    scheme: str = "https"
    host: str = ""
    path: str = ""
    query: str = ""
    fragment: str = ""
    notices: tuple = ()


def _bad_char(char):
    if char in KEEP_CONTROL or char == " ":
        return False
    return unicodedata.category(char) in BAD_CATEGORIES


def _strip(text):
    """앞뒤의 공백·따옴표·괄호·꺾쇠(끝은 쉼표·마침표도)를 더 벗길 것이 없을 때까지 벗긴다."""
    while True:
        shorter = text.strip().lstrip(LEAD_STRIP).rstrip(TRAIL_STRIP)
        if shorter == text:
            return shorter
        text = shorter


def _pick(tokens):
    """덩이가 여럿일 때 쓸 하나 — `://` 가 든 첫 덩이, 없으면 점이 든 첫 덩이, 없으면 첫 덩이."""
    for needle in ("://", "."):
        for token in tokens:
            if needle in token:
                return token
    return tokens[0]


def _split_scheme(token):
    """덩이 → `(방식 소문자 또는 None, 나머지)`. 방식이 없으면 None(`abc.blogspot.com` 처럼 붙여 넣은 글 — 호출하는 쪽이 `https` 를 붙인다)."""
    if "://" in token:
        scheme, rest = token.split("://", 1)
        if _SCHEME.fullmatch(scheme) is None:
            raise AddressError("scheme")
        return scheme.lower(), rest
    if token.startswith("//"):
        raise AddressError("scheme")                              # 방식을 뺀 `//호스트` — 어느 방식인지 알 수 없다
    head, colon, tail = token.partition(":")
    if colon:
        if not head or head.lower() in OTHER_SCHEMES or head.lower() in DEFAULT_PORTS or "/" in head or "?" in head or "#" in head:
            raise AddressError("scheme")                          # `javascript:…`·`data:…`·`mailto:…`·`https:/x`·`:x` 같은 것
        if _PORT_LIKE.match(tail) is None:
            raise AddressError("scheme")                          # `호스트:포트` 가 아닌 `앞말:뒷말` — 방식처럼 보이는 다른 글
    return None, token


def _host_of(authority, scheme):
    """권한 부분(`호스트[:포트]`) → 정규화한 호스트. 안전하지 않으면 `AddressError`."""
    if "@" in authority:
        raise AddressError("userinfo")
    if "[" in authority or "]" in authority or authority.count(":") > 1:
        raise AddressError("ip")                                  # 대괄호(IPv6)·콜론 여럿
    if "%" in authority:
        raise AddressError("confusing")                           # 퍼센트 부호화된 호스트 — 브라우저는 풀어 읽는다
    if not authority.isascii():
        raise AddressError("non_ascii")                           # 소문자로 바꾸기 전에 본다(켈빈 기호·전각 점·IDN)
    host, colon, port = authority.partition(":")
    if host.endswith("."):
        host = host[:-1]                                          # 끝 점 하나(완전한 이름 표기)만 벗긴다
    host = host.lower()
    if not host:
        raise AddressError("no_host")
    if _HOST_CHARS.fullmatch(host) is None:
        raise AddressError("bad_host")
    labels = host.split(".")
    if _LAST_IP.fullmatch(labels[-1]):
        raise AddressError("ip")                                  # 마지막 토막이 숫자·`0x` 16진수 — 브라우저는 이것을 IPv4 주소로 읽는다(10진·8진·16진 변형)
    if host == "localhost" or any(host.endswith(suffix) for suffix in INTERNAL_SUFFIXES):
        raise AddressError("local")
    if len(labels) < 2:
        raise AddressError("no_dot")
    if len(host) > MAX_HOST_CHARS or any(not label or len(label) > MAX_LABEL_CHARS or label[0] == "-" or label[-1] == "-" for label in labels):
        raise AddressError("bad_host")
    if _TLD.fullmatch(labels[-1]) is None:
        raise AddressError("bad_host")
    for label in labels:                                       # 퓨니코드 토막은 실제로 풀리는 것만 받는다(`xn--a` 같은 가짜는 거절)
        if label.startswith("xn--"):
            try:
                label.encode("ascii").decode("idna")
            except (UnicodeError, ValueError):
                raise AddressError("bad_host") from None
    if "blogspot" in labels:
        index = labels.index("blogspot")
        if index != 1 or labels[0] == "www" or ".".join(labels[index + 1:]) not in BLOGSPOT_SUFFIXES:
            raise AddressError("blogspot_shape")
    if colon:
        if _PORT_DIGITS.fullmatch(port) is None:
            raise AddressError("bad_host")
        if port and int(port) != int(DEFAULT_PORTS.get(scheme or "https")):
            raise AddressError("port")
    return host


def _parse_token(token, bare_ok):
    """다듬은 덩이 하나 → `Parsed`. `bare_ok` 가 거짓이면 방식 없는 글을 거절한다(응답 값은 늘 방식이 있다)."""
    if len(token) > MAX_ADDRESS_CHARS:
        raise AddressError("too_long")
    if "](" in token:
        raise AddressError("confusing")                           # 마크다운 링크 `[보이는 글](실제 주소)` — 보이는 것과 가는 곳이 다를 수 있다
    if "\\" in token:
        raise AddressError("confusing")                           # 브라우저는 `\` 를 `/` 로 읽는다 — `evil.com\@a.blogspot.com` 처럼 두 읽기가 갈린다
    scheme, rest = _split_scheme(token)
    notices = []
    if scheme is None:
        if not bare_ok:
            raise AddressError("scheme")
        notices.append("scheme_added")
    elif scheme not in DEFAULT_PORTS:
        raise AddressError("scheme")
    elif scheme == "http":
        notices.append("http_upgraded")
    if rest.startswith("/"):
        raise AddressError("no_host")                             # `https:///x`
    ends = [index for index in (rest.find("/"), rest.find("?"), rest.find("#")) if index >= 0]
    end = min(ends) if ends else len(rest)
    authority, remainder = rest[:end], rest[end:]
    if not authority:
        raise AddressError("no_host")
    if _DOUBLE_SCHEME.match(rest):
        raise AddressError("confusing")                           # `https://https://…` — 주소 둘이 붙었다
    host = _host_of(authority, scheme)
    try:                                                          # 둘째 읽기 — 표준 라이브러리가 읽은 호스트와 같아야 한다
        shown = urlsplit("https://" + rest).hostname
    except ValueError:
        raise AddressError("confusing") from None
    if (shown or "").rstrip(".") != host:
        raise AddressError("confusing")
    before, _hash, fragment = remainder.partition("#")
    for segment in before.partition("?")[0].split("/"):          # 브라우저는 길의 `.`·`..` 구간을 지우고 읽는다 — 두 읽기가 갈리므로 거절한다
        if segment.lower().replace("%2e", ".") in (".", ".."):
            raise AddressError("confusing")
    if "://" in before.partition("?")[0]:
        raise AddressError("confusing")                           # 길 속에 주소가 또 있다 — 어느 블로그인지 가릴 수 없다(질의 속 주소는 호스트가 분명해 받는다)
    path, _mark, query = before.partition("?")
    return Parsed("https", host, path, query, fragment, tuple(notices))


def parse(text):
    """붙여 넣은 글 → `Parsed`. 어디가 틀렸는지는 `AddressError.code` 하나로만 알린다(입력한 글은 담지 않는다)."""
    if not isinstance(text, str):
        raise AddressError("empty")
    if len(text) > MAX_PASTE_CHARS:
        raise AddressError("too_long")
    if any(_bad_char(char) for char in text):
        raise AddressError("control")
    if re.search(r"/(?:\.|%2e){2}(?=$|[\s" + re.escape(TRAIL_STRIP.replace(".", "")) + "])", text, re.IGNORECASE):
        raise AddressError("confusing")                           # 끝의 `/..` 는 문장부호 다듬기에 지워지기 전에 본다(브라우저는 앞 구간을 지우고 읽는다)
    stripped = _strip(text).replace("\r\n", "\n")            # 줄 구분 CRLF 는 줄바꿈 하나로 본다
    if "\t" in stripped or "\r" in stripped:
        raise AddressError("control")                           # 브라우저는 주소 속 탭·CR 을 지우고 읽는다 — 덩이를 잇는 글자는 받지 않는다
    tokens = [piece for piece in (_strip(token) for token in stripped.split()) if piece]
    if not tokens:
        raise AddressError("empty")
    address_like = {token.lower() for token in tokens if "://" in token or _ADDRESS_LIKE.fullmatch(token)}
    if len(address_like) > 1:
        raise AddressError("confusing")                           # 서로 다른 주소가 둘 이상이면 어느 것인지 가릴 수 없다
    parsed = _parse_token(_pick(tokens), True)
    if len(tokens) > 1:
        parsed = Parsed(parsed.scheme, parsed.host, parsed.path, parsed.query, parsed.fragment, ("multiple",) + parsed.notices)
    return parsed


def blog_host(value):
    """응답 속 `url` 같은 값 → 정규화한 호스트 글, 안 되면 `None`(그 항목만 — 목록 전체를 거절하지 않는다). 응답 값은 다듬지 않는다 — 공백·따옴표·방식 없음은 모두 `None`.
    이 함수가 돌려주는 것은 호스트뿐이다(원래 글·길·질의는 어디로도 나가지 않는다)."""
    if not isinstance(value, str) or not value or len(value) > MAX_ADDRESS_CHARS or "://" not in value:
        return None
    if any(char.isspace() or _bad_char(char) for char in value):
        return None
    try:
        return _parse_token(value, False).host
    except AddressError:
        return None


__all__ = ["AddressError", "BLOGSPOT_SUFFIXES", "INTERNAL_SUFFIXES", "MAX_ADDRESS_CHARS", "MAX_HOST_CHARS", "MAX_LABEL_CHARS", "MAX_PASTE_CHARS", "NOTICES", "OTHER_SCHEMES", "PROBLEMS", "Parsed", "blog_host", "parse"]
