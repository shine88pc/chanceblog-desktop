"""브라우저가 열 수 있는 주소의 **모양 표**(BLOGGER 설계서 3.9, 결정 D-776) — 순수 함수(PySide6 를 모른다).

앱이 시스템 기본 브라우저로 여는 주소는 **네 가지 모양뿐**이다. 열기 함수(`ui/qt/shell.py::qt_open_url`·`ui/qt/components.py` 의 출처 링크 열기)는 `guarded_open` 을 **먼저** 지나서 연다 —
호출하는 쪽의 검사에만 기대지 않고 열기 함수 안쪽에서도 한 번 더 본다(UI1C-BASE B3, 결정 D-947). 두 열기 함수 모두 `QDesktopServices.openUrl` 호출을 `guarded_open` 의 열기 인자 안에만 두고, 소스 시험이 그것을 지킨다. 허용하는 모양:
  · **구글 로그인**(`KIND_LOGIN`) — https · 호스트 `accounts.google.com` · 포트 없음 또는 443 · 길 `/o/oauth2/v2/auth` · 사용자 정보·조각 없음 · 2,000자 이하 · 공백·제어 문자·비 ASCII 없음 ·
    질의 키는 `client_id`·`redirect_uri`·`response_type`·`scope`·`state`·`code_challenge`·`code_challenge_method`·`access_type`·`prompt` 아홉 가지가 **각각 한 번**.
  · **네이버 글쓰기**(`KIND_NAVER_WRITE`) — `draft_rules.naver_write_url` 이 만드는 모양(https · 호스트 `blog.naver.com` · 길은 아이디 한 토막 · 질의는 글쓰기 표시 하나)과 글자까지 같다.
  · **이미지 출처 링크**(`KIND_UNSPLASH`) — `attribution.check_url` 이 받는 Unsplash 의 https 주소.
  · **공개 릴리스 페이지**(`KIND_RELEASE`) — 이 앱 저장소의 공개 릴리스 페이지(`release_page_url()` — https · 호스트 `github.com` · 길 `/<소유자>/<저장소>/releases` · 질의·조각·사용자 정보 없음)와 글자까지 같다(D-1203 — 버전·업데이트 한눈 카드의 `릴리스 페이지 열기`).
그 밖은 전부 거절한다: `file:`·`javascript:`·`ms-settings:`·평문 http·다른 호스트·UNC(`\\\\서버`)·너무 긴 글·공백이나 제어 문자가 든 글. 이 표는 로그인 주소를 만드는 쪽(`publish/blogger_auth.py` 의 `check_auth_url`)과 **따로 적었다** — 두 곳이 같은 말을 해야 열린다(시험이 견준다).
GitHub 의 비교 링크(합치기 요청을 만드는 화면의 주소)는 네 모양 어디에도 들지 않아 **열리지 않는다** — 앱은 그 주소를 글자와 `주소 복사` 로만 보인다(D-743·D-744, 시험 `GuardedOpenRejectsCompareLinkTest`).
릴리스 저장소의 다른 주소(`/pull/…`·`/tree/…`·`/issues/…`·저장소 첫 화면 …)도 열리지 않는다 — 열리는 것은 공개 릴리스 페이지 하나뿐이다.
"""
from __future__ import annotations

from urllib.parse import parse_qsl, urlsplit

from . import attribution, draft_rules

KIND_LOGIN, KIND_NAVER_WRITE, KIND_UNSPLASH, KIND_RELEASE = "login", "naver_write", "unsplash", "release"
KINDS = (KIND_LOGIN, KIND_NAVER_WRITE, KIND_UNSPLASH, KIND_RELEASE)
MAX_URL = 2000
LOGIN_HOST = "accounts.google.com"
LOGIN_PATH = "/o/oauth2/v2/auth"
LOGIN_KEYS = ("client_id", "redirect_uri", "response_type", "scope", "state", "code_challenge", "code_challenge_method", "access_type", "prompt")
# 공개 릴리스 페이지 — 이 앱 저장소(공개)의 릴리스 화면 하나뿐이다. 소유자·저장소 이름은 `publish/gitrepo.py` 의 EXPECTED_OWNER·`net/endpoints.py` 의 RELEASE_REPO 와 같다(시험이 견준다).
RELEASE_HOST = "github.com"
RELEASE_OWNER = "shine88pc"
RELEASE_REPO = "chanceblog-desktop"
RELEASE_PATH = f"/{RELEASE_OWNER}/{RELEASE_REPO}/releases"


def release_page_url():
    """`릴리스 페이지 열기` 가 여는 공개 릴리스 페이지 주소 하나 — 이 글자 그대로만 연다."""
    return f"https://{RELEASE_HOST}{RELEASE_PATH}"


def _plain(url):
    """열기 전 공통 검사 — 글이고 비어 있지 않고 2,000자 이하이며 ASCII 만, 공백·제어 문자 없음."""
    return isinstance(url, str) and 0 < len(url) <= MAX_URL and url.isascii() and not any(ch <= " " or ch == "\x7f" for ch in url)


def _is_login(url):
    try:
        parts = urlsplit(url)
        port = parts.port
        pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        return False
    if parts.scheme != "https" or parts.hostname != LOGIN_HOST or port not in (None, 443) or parts.username is not None or parts.password is not None or "@" in parts.netloc or parts.fragment:
        return False
    return parts.path == LOGIN_PATH and sorted(key for key, _value in pairs) == sorted(LOGIN_KEYS)


def _is_naver_write(url):
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme != "https" or parts.hostname != "blog.naver.com" or "@" in parts.netloc:
        return False
    return draft_rules.naver_write_url(f"https://blog.naver.com{parts.path}") == url


def _is_unsplash(url):
    try:
        return attribution.check_url(url) == url
    except attribution.CreditError:
        return False


def _is_release(url):
    """공개 릴리스 페이지와 글자까지 같을 때만 — 질의·조각·사용자 정보·포트·끝 슬래시가 붙은 것은 받지 않는다."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != "https" or parts.hostname != RELEASE_HOST or port not in (None, 443) or parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return False
    return parts.path == RELEASE_PATH and not parts.query and not parts.fragment and url == release_page_url()


def check_open_url(url):
    """주소 → 허용 모양의 이름(`KIND_*`), 허용하지 않으면 None."""
    if not _plain(url):
        return None
    if _is_login(url):
        return KIND_LOGIN
    if _is_naver_write(url):
        return KIND_NAVER_WRITE
    if _is_unsplash(url):
        return KIND_UNSPLASH
    if _is_release(url):
        return KIND_RELEASE
    return None


# ---- 완성 쇼츠 영상 파일 열기(D-1206) — 브라우저 주소가 아니라 이 PC 안의 영상 파일 하나만 연다 ----
MAX_LOCAL_PATH = 260

def local_video_path_problem(path):
    """이 PC 안 완성 쇼츠 영상 파일 경로 하나의 모양 검사 — 절대 경로(드라이브 문자 또는 `/`로 시작, UNC·네트워크 아님)이고 `.mp4` 로 끝나며 `..` 구간·제어 문자·260자 초과가 아니다. 문제 없으면 None."""
    if type(path) is not str or not path:
        return "경로가 글이 아니에요"
    if len(path) > MAX_LOCAL_PATH:
        return "경로가 너무 길어요"
    if any(ord(ch) < 32 or ch == "\x7f" for ch in path):
        return "경로에 쓸 수 없는 글자가 있어요"
    if path.startswith(("\\\\", "//")):
        return "네트워크 위치는 열지 않아요"
    parts = path.replace("\\", "/").split("/")
    if ".." in parts or "." in parts:
        return "경로에 돌아가는 구간이 있어요"
    if not ((len(path) >= 3 and path[0].isalpha() and path[1] == ":" and path[2] in "\\/") or path.startswith("/")):
        return "이 PC 안의 절대 경로가 아니에요"
    if not path.lower().endswith(".mp4"):
        return "영상 파일(.mp4)만 열 수 있어요"
    return None


def guarded_open_video(path, opener):
    """완성 쇼츠 영상 열기 함수의 **안쪽 첫 문장** — `local_video_path_problem` 을 통과한 경로일 때만 같은 경로를 `opener(path)` 로 연다(D-1206).
    실제 파일이 결과의 바이트 수와 같은지·링크가 아닌지는 부르기 전에 서비스 `shorts_request.completed_output` 이 다시 검증한다. 모양이 아니면 열기 함수를 부르지 않고 거짓이다."""
    if type(path) is not str or local_video_path_problem(path) is not None:
        return False
    return bool(opener(path))


def guarded_open(url, opener):
    """브라우저 열기 함수의 **안쪽 첫 문장**(결정 D-947) — 주소가 글(`str`)이고 `check_open_url` 의 네 모양(구글 로그인·네이버 글쓰기·Unsplash 출처·공개 릴리스 페이지) 가운데 하나일 때만 **같은 글을** `opener(url)` 로 연다.
    열었는지(`opener` 의 결과)를 참·거짓으로 돌려준다. 모양이 아니면 **열기 함수를 부르지 않고** 거짓이다(비교 링크·`file:`·다른 호스트 …). `opener` 가 내는 예외는 삼키지 않는다(부르는 쪽이 이미 처리한다).
    글이 아닌 값·`str` 의 하위 클래스도 거절한다 — 검사한 글과 여는 글이 다를 길을 두지 않는다."""
    if type(url) is not str or check_open_url(url) is None:
        return False
    return bool(opener(url))


__all__ = ["KINDS", "KIND_LOGIN", "KIND_NAVER_WRITE", "KIND_RELEASE", "KIND_UNSPLASH", "LOGIN_KEYS", "MAX_LOCAL_PATH", "RELEASE_HOST", "RELEASE_OWNER", "RELEASE_PATH", "RELEASE_REPO", "check_open_url", "guarded_open", "guarded_open_video", "local_video_path_problem", "release_page_url"]
