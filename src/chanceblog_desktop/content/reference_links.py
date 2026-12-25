"""고정 레퍼런스 글감 링크(결정 D-1191)의 값 규칙 — 별칭·주소 하나의 모양 검사와 겹침을 가리는 열쇠(순수, 파일·네트워크 없음).

  · **주소는 http·https 공개 주소만 받는다** — 방식이 `http` 또는 `https` 가 아니면 거절하고, 로그인 정보(`사용자:비밀@`)·숫자 IP·내부망·예약된 이름·키·토큰 모양이 든 주소·
    비밀 값을 나르는 질의 인자는 받지 않는다. 규칙은 작성 선택 입력의 `참고 URL` 칸(`content/draft_options.py`)과 **같은 함수**를 쓴다 — 두 곳이 어긋나 한쪽이 더 느슨해지지 않게.
  · **별칭은 1–40자** — 앞뒤 공백은 걷고, 공백이나 눈에 안 보이는 글자뿐이거나 줄 바꿈 같은 제어 문자가 있으면 거절한다.
  · 거절 사유는 사용자에게 보이는 고정 문장이다(별칭·주소·번호는 어떤 문장에도 없다).
"""
from __future__ import annotations

import unicodedata
from urllib.parse import urlsplit

from . import draft_options as options

ALIAS_MIN, ALIAS_MAX = 1, 40
MAX_URL = options.MAX_URL                               # 주소 글자 수 상한 — `참고 URL` 칸과 같은 값
ALLOWED_SCHEMES = ("http", "https")
_BAD_ALIAS_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp"})      # 제어·서식·사용자 지정·줄 구분 — 눈에 안 보이는 글자(ZWSP 등)도 거절한다

# 거절 사유 — 사용자에게 보이는 고정 문장이다(별칭·주소·번호는 어떤 문장에도 없다).
R_ALIAS_EMPTY = "별칭을 적어 주세요"
R_ALIAS_LONG = f"별칭은 {ALIAS_MAX}자까지만 적을 수 있어요"
R_ALIAS_CHARS = "별칭에는 줄 바꿈 같은 제어 문자를 쓸 수 없어요"
R_URL_EMPTY = "주소를 적어 주세요"
R_URL_LONG = f"주소는 {MAX_URL}자 이하여야 해요"
R_URL_CHARS = "주소에 공백·제어 문자·따옴표·꺾쇠·역슬래시·중괄호가 들어 있어요"
R_URL_BAD = "주소 모양이 올바르지 않아요"
R_URL_SCHEME = "http:// 또는 https:// 로 시작하는 주소여야 해요"
R_URL_LOGIN = "주소에 로그인 정보(사용자:비밀번호@)가 들어 있어요"
R_URL_HOST = "누구나 열 수 있는 공개 사이트 주소여야 해요"
R_URL_KEY = "주소에 키·토큰처럼 보이는 글이 들어 있어요 — 그 부분을 빼고 적어 주세요"
R_URL_PARAM = "주소에 토큰이나 인증 값처럼 보이는 인자가 들어 있어요 — 주소에서 ? 뒤를 빼고 적어 주세요"
R_URL_PORT = "포트 번호가 올바르지 않아요"


def alias_reason(alias):
    """이미 앞뒤 공백을 걷은 별칭의 거절 사유 또는 None."""
    if not isinstance(alias, str) or not alias or not any(not ch.isspace() for ch in alias) or len(alias) < ALIAS_MIN:
        return R_ALIAS_EMPTY
    if len(alias) > ALIAS_MAX:
        return R_ALIAS_LONG
    if any(unicodedata.category(ch) in _BAD_ALIAS_CATEGORIES or options._BLANK_LOOKALIKES.match(ch) for ch in alias):
        return R_ALIAS_CHARS
    try:
        alias.encode("utf-8")
    except UnicodeEncodeError:
        return R_ALIAS_CHARS
    return None


def url_reason(url):
    """이미 앞뒤 공백을 걷은 주소의 거절 사유 또는 None — http·https 공개 주소만. `참고 URL` 칸과 같은 검사 함수를 쓴다."""
    if not isinstance(url, str) or not url:
        return R_URL_EMPTY
    if len(url) > MAX_URL:
        return R_URL_LONG
    if any(ch.isspace() or unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co") or ch in options._BAD_URL_CHARS for ch in url):
        return R_URL_CHARS
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return R_URL_BAD
    if parts.scheme.casefold() not in ALLOWED_SCHEMES:
        return R_URL_SCHEME
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return R_URL_LOGIN
    if options._host_problem(host):
        return R_URL_HOST
    if options._has_key_shape(url):                        # 이름과 상관없이 키 모양이 들어 있다(경로·인자·조각 어디든)
        return R_URL_KEY
    if port is not None and not 1 <= port <= 65535:
        return R_URL_PORT
    for form in options._forms(url):                       # 글 그대로와 퍼센트를 푼 글 둘 다
        for name, argument in options._params(form):
            if options._secret_name(name) and options._secret_value(argument):
                return R_URL_PARAM
    return None


def url_key(url):
    """같은 주소인지 가리는 모양 — 방식과 사이트 이름만 대소문자를 무시하고 경로·인자는 구분한다(`참고 URL` 칸의 겹침 규칙과 같다)."""
    parts = urlsplit(url)
    return (parts.scheme.casefold(), parts.netloc.casefold(), parts.path, parts.query, parts.fragment)


def alias_key(alias):
    """같은 별칭인지 가리는 모양 — 호환 문자를 풀고(NFKC) 공백을 없애고 소문자로 한다(`draft_options.squash`)."""
    return options.squash(alias)


def clean(alias, url):
    """별칭·주소 정리·검사 → `(깨끗한 별칭, 깨끗한 주소, None)` 또는 `(None, None, 사유)`."""
    clean_alias = alias.strip() if isinstance(alias, str) else alias
    clean_url = url.strip() if isinstance(url, str) else url
    reason = alias_reason(clean_alias) or url_reason(clean_url)
    if reason is not None:
        return None, None, reason
    return clean_alias, clean_url, None


__all__ = ["alias_key", "alias_reason", "clean", "url_key", "url_reason"]
