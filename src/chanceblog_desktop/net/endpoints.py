"""고정 호스트·길·머리글·한도 표 — 접속 틀의 **소스 상수 표**(NET 설계서 3.6·3.7·3.8, D-724).

호스트는 정확히 일치(ASCII·소문자·점 없음·포트 없음 — 와일드카드·하위 도메인·설정으로 더하기 없음)해야 하고, 길은 정해 둔 모양(정규식 전체 일치)이어야 하며, 질의는 길마다 **고정된 쌍**이어야 한다.
표 밖의 요청은 접속하기 **전에** 거절된다(`client.py` 의 3단계). 이 표를 바꾸는 것은 코드 변경이다 — 시험(`test_net_client.HostTableTest`)이 표가 설계서와 정확히 같음을 지킨다.

용도(use) 이름은 `capabilities.NET_USES` 와 같은 이름이다. `pages_branch` 는 git 이 접속하므로 이 표에 없다. `blogger_read` 와 `blogger_draft` 는 같은 호스트의 다른 방법이라 표가 둘이다.
업데이트 확인(`update_check`)의 길은 UPDATE 갈래가 **확정**했다(D-790): 호스트 `github.com` 한 곳, 길은 앱 저장소(`EXPECTED_OWNER` 한 상수 + 저장소 이름 상수)의 릴리스 길 둘뿐이다 — 최신 릴리스의 매니페스트·서명 파일과 태그가 정해진 릴리스의 자산.
자산은 다른 호스트(`release-assets.githubusercontent.com`)로 넘어가므로 이동을 최대 3번까지 열고 그 호스트 하나만 허용한다. 이 용도만 `User-Agent` 에 버전을 싣지 않는다(`send_version=False` — 제품 이름뿐).
AI 보조(`ai_assist`, AI-2a·D-1110)는 호스트 한 곳(`generativelanguage.googleapis.com`)·길 하나(모델 이름 표에 든 모델의 `generateContent` 한 가지, POST)이고 이동은 거절한다(기본 0).
키는 토큰 자리(`bearer=`)로 받되 `Authorization: Bearer` 가 아니라 길의 `key_header`(허용 목록 `KEY_HEADER_NAMES` — `x-goog-api-key` 하나뿐)로 나간다. 다른 길은 이 칸이 비어 있어 요청 바이트가 한 글자도 달라지지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

from ..publish.gitrepo import EXPECTED_OWNER

KIB = 1024
MIB = 1024 * 1024
# 시간·크기 한도(3.7) — vendor 확인 도구의 `REQUEST_TIMEOUT`(15)·`REQUEST_TOTAL`(30)·`MAX_BYTES`(20 MiB)와 같은 값이다
CONNECT_TIMEOUT = 10.0            # 이름 풀이 + 연결 + 보안 확인(핸드셰이크)
IO_TIMEOUT = 15.0                 # 소켓 작업(보내기·읽기) 한 번
TOTAL_TIMEOUT = 30.0              # 요청 하나의 총 시간 — 마감 감시가 강제한다(소켓 제한은 작업마다라 찔끔 보내는 서버가 붙잡을 수 있다)
MAX_HEADER_BYTES = 64 * KIB       # 받은 머리글 전체의 상한(`http.client` 의 줄 한도·개수 100 위에 더한 우리 쪽 한도)
MAX_URL_CHARS = 500               # 요청 주소(길 + 질의) 길이 상한
MAX_BEARER_CHARS = 4096           # 접근 토큰 글자 수 상한(모양은 영문·숫자와 점·밑줄·더하기·빗금·등호·붙임표 정도 — `client.py` 의 `_BEARER`)
USER_AGENT_NAME = "ChanceBlogDesktop"
USER_AGENT_PREFIX = USER_AGENT_NAME + "/"   # 앱에서 나가는 유일한 값은 이 뒤의 버전 번호다(버전을 싣지 않는 용도 — 업데이트 확인 — 는 제품 이름만 나간다)
RELEASE_REPO = "chanceblog-desktop"          # 앱 저장소 이름(소유자는 글 저장소와 같은 상수 `EXPECTED_OWNER` 에서 온다 — 시험이 둘이 어긋나지 않음을 지킨다)
RELEASE_BASE = f"/{EXPECTED_OWNER}/{RELEASE_REPO}/releases"
MANIFEST_PATH = RELEASE_BASE + r"/latest/download/update-manifest\.json(?:\.sig)?"          # 정규식 글 — 최신 릴리스의 매니페스트와 서명 파일 둘뿐
ASSET_PATH = RELEASE_BASE + r"/download/v[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[1-9][0-9]*)?/[A-Za-z0-9][A-Za-z0-9._-]{0,99}"      # 정규식 글 — 태그가 정해진 릴리스의 자산 하나(이름 규칙은 매니페스트의 파일 이름 규칙과 같다)
RELEASE_ASSET_HOST = "release-assets.githubusercontent.com"    # 릴리스 자산을 실제로 내려주는 호스트(github.com 이 넘겨 준다)
MAX_UPDATE_FILE = 200 * MIB                 # 업데이트 파일 하나의 상한(매니페스트의 `size` 도 같은 상한이다)
UPDATE_DOWNLOAD_SECONDS = 600.0             # 내려받기 전체 시간(10분)
# AI 보조(`ai_assist`, AI-2a, 결정 D-1110·D-1111) — Gemini 에 요청 내용(주제·키워드·적어 둔 사실 등, 글 문장은 넣지 않는다)을 보내 보완 글을 받는 길의 상수들
KEY_HEADER_NAMES = ("x-goog-api-key", "x-ncp-apigw-api-key")      # 키를 `Authorization: Bearer` 대신 실어도 되는 머리글 이름의 허용 목록(소문자 정확히 일치) — 이 하나뿐이다. 표 검사(`table_problems`)와 요청 계획(`client._plan`)이 둘 다 지킨다
AI_ASSIST_HOST = "generativelanguage.googleapis.com"
# 네이버 API HUB(`naver_apihub`, 결정 D-1179) — 검색어 트렌드 조회 한 길. 키 둘은 머리글 둘로만 나가고 주소·본문에 넣지 않는다.
NAVER_APIHUB_HOST = "naverapihub.apigw.ntruss.com"
MAX_NAVER_REQUEST = 16 * KIB
MAX_NAVER_RESPONSE = 256 * KIB
# 모델 이름 표 — 공식 문서(가격·모델 쪽, 읽은 날 2026-12-03)에서 '무료 단계에서 글을 만드는 모델' 가운데 안정(Stable) 표시가 있는 넷에, 안정 표시는 없지만 무료이고 미리보기·폐기 표시도 없는 `gemini-2.5-flash-lite` 를 더해 적었다(설계서의 표는 셋뿐이라 '모델 이름은 공식 가격 문서에서 다시 확인' 하기로 한 대로 이 다섯 모두 공식 문서에서 정했다. 미리보기·별칭·무료가 아닌 모델, 안정 표시가 없고 청구 문구가 모호한 `gemini-4-hydrogen` 은 뺐다 — D-1110). 표 밖 이름은 연결 전에 거절된다.
# 모델 이름이 바뀌면 이 줄과 시험(`test_net_ai_assist_endpoint`)을 함께 고치는 코드 변경이다 — 표가 낡으면 거절되는 쪽(안전한 쪽)으로 어긋난다.
AI_ASSIST_MODELS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite")
AI_ASSIST_PATH = "/v1beta/models/(?:" + "|".join(re.escape(name) for name in AI_ASSIST_MODELS) + "):generateContent"      # 정규식 글 — 표에 든 모델 다섯 중 하나의 `generateContent` 뿐
MAX_AI_REQUEST = 64 * KIB                   # 보내는 본문 상한(요청 내용과 지시)
MAX_AI_RESPONSE = 256 * KIB                 # 받는 본문 상한
AI_ASSIST_TIMEOUT = 90.0                    # 요청 하나의 총 시간 — 글을 만드는 데 걸리는 시간을 감안해 다른 용도(30초)보다 길다(마감 감시가 강제한다)
# 텔레그램 봇(`telegram`, 결정 D-1174) — 호스트 한 곳(`api.telegram.org`), 길 셋(긴 폴링·메시지 보내기·단추 응답, 모두 POST·JSON).
# Bot API 규칙상 봇 토큰이 길(`/bot<토큰>/…`)에 들어가므로 길 모양은 토큰 모양(숫자:영문·숫자·_·-)으로 좁히고, 접속 기록에는 표의 길 이름(자리표시)만 남는다.
TELEGRAM_HOST = "api.telegram.org"
BOT_SEGMENT = r"[0-9]{5,16}:[A-Za-z0-9_-]{20,64}"
TELEGRAM_TIMEOUT = 40.0                     # 긴 폴링 대기(25초)보다 길게 — 요청 하나의 총 시간
MAX_TELEGRAM_REQUEST = 64 * KIB
MAX_TELEGRAM_RESPONSE = 1 * MIB

NUMBER = r"[0-9]{1,25}"           # 블로그·글 번호 — 숫자만
CACHE_BUSTER = re.compile(r"app(?:-[0-9]{1,3})?")      # 공개 사이트 질의 `cb` 의 값 — 설계서는 `app` 고정이었지만 vendor 확인 도구가 시도마다 `app-<시도 번호>` 로 바꿔 보낸다(실측: `f"{token}-{tries}"`)
# 공개 사이트 글 주소(허용 문자 집합): 앞 `/` 로 시작(맨 앞 `//` 는 금지 — 독립 검증 N-4), 길이 500 이하, 퍼센트 부호는 `%XX`, `..` 구간·`%2e`·`%2f`·`%5c`·`%00` 금지(구간 사이·끝의 `//` 와 `./` 는 vendor 확인 도구의 요청 모양이라 허용)
SITE_PATH = re.compile(r"/(?!/)(?!(?:.*/)?\.\.(?:/|$))(?!.*%(?:2[eEfF]|5[cC]|00))(?:%[0-9A-Fa-f]{2}|[A-Za-z0-9._~+/-]){0,498}")


@dataclass(frozen=True)
class Route:
    """허용하는 요청 모양 하나 — 방법 + 길(정규식 전체 일치) + 고정 질의."""
    method: str
    path: object                     # 정확히 같아야 하는 글(고정 길) 또는 전체 일치하는 정규식(번호가 든 길)
    shown: str                       # 접속 기록에 적는 '길 이름'(숫자 ID 는 `<번호>`) — 요청 값이 아니라 표의 글이다
    query: tuple = ()                # 정확히 이 (키, 값) 쌍들만 허용한다(없으면 질의 없음). 값은 글(정확히 같아야 함)이거나 컴파일된 정규식(전체 일치)이다
    bearer: bool = False             # `Authorization: Bearer` 를 붙여도 되는 길
    content_type: str = ""           # 본문이 있는 길의 고정 Content-Type
    max_body: int = 0                # 보내는 본문의 상한(바이트) — 0 이면 본문 없음
    download: bool = False           # `request_to_file` 로 내려받아도 되는 길
    key_header: str = ""             # 비어 있지 않으면 키(`bearer` 자리의 값)를 `Authorization: Bearer` 대신 이 이름의 머리글로 보낸다 — `KEY_HEADER_NAMES` 의 이름만, `bearer=True` 인 길에서만. 비어 있으면 기존 그대로
    key_id_header: str = ""          # 비어 있지 않으면 클라이언트 ID(`key_id` 자리의 값)를 이 이름의 머리글로 보낸다 — 네이버 API HUB 한 길만(D-1179)

    def matches(self, path):
        """요청 길이 이 길과 전체가 같은가(고정 길은 글이 정확히 같고, 모양이 있는 길은 정규식 전체 일치)."""
        return path == self.path if isinstance(self.path, str) else self.path.fullmatch(path) is not None

    def path_text(self):
        return self.path if isinstance(self.path, str) else self.path.pattern


@dataclass(frozen=True)
class Endpoint:
    """용도 하나의 접속 표 — 호스트 한 곳과 허용하는 길들, 머리글·크기·시간·이동 규칙."""
    use: str
    host: str
    routes: tuple
    accept: str                      # 고정 Accept 값
    max_response: int                # 받는 본문 상한(바이트)
    label: str                       # 사용자 문구의 「작업」 이름
    max_redirects: int = 0           # 0 = 이동(3xx) 거절(기본) — 열린 곳이 눈에 보이게
    redirect_hosts: tuple = ()       # 이동을 허용하는 **다른** 호스트(정확히 일치). 같은 호스트 이동은 max_redirects 가 0 이 아닐 때만
    send_version: bool = True        # False 면 `User-Agent` 에 버전을 싣지 않는다(제품 이름뿐) — 업데이트 확인만(UPDATE 설계 질문 Q5)
    cache_control: str = ""          # 붙일 Cache-Control 값(없으면 붙이지 않는다)
    accept_encodings: tuple = ("identity",)   # 허용하는 Accept-Encoding — identity 밖의 값은 본문을 읽지 않는(limit 0) 요청에서만
    total_timeout: float = TOTAL_TIMEOUT      # 요청 하나의 총 시간
    download_timeout: float = 0.0    # `request_to_file` 의 총 시간(0 이면 이 용도는 내려받기를 하지 않는다)
    max_download: int = 0             # `request_to_file` 로 받을 수 있는 파일 크기 상한(바이트)
    keep_headers: tuple = ()          # 기본으로 고르는 머리글(retry-after·content-type·content-length·x-ratelimit-*) 말고 이 용도가 더 고르는 응답 머리글(소문자) — 쓸 것만 고른다
    uncounted_statuses: tuple = (400, 422, 429)   # 연속 실패 계수(쿨다운)에 넣지 않는 HTTP 상태 — 사용자 실수(400·422)와 한도 안내(429). 공개 사이트 확인은 '아직 안 열렸다'(404)가 기다리는 동안의 정상 답이라 더 뺀다


def _routes(*items):
    return tuple(items)


SEGMENT = r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}"      # 길 한 구간 — 첫 글자가 점이 아니다(`.`·`..`·숨은 이름 거절, 독립 검증 G-2)
# 길이 아직 자리표시자인 용도 — 길의 소유자·저장소 구간이 자유로운 용도(없다: UPDATE 갈래가 `update_check` 의 길을 확정하며 비웠다, D-790). 새 용도가 자리표시자로 시작하면 여기에 올리고, 이 용도를 여는 스위치는 길이 확정되기 전에는 출하 표에 오를 수 없다(시험이 지킨다, D-738)
PLACEHOLDER_USES = ()

_PAGES_HOST = f"{EXPECTED_OWNER.lower()}.github.io"        # 글 저장소 소유자 상수 하나에서 만든다(연결한 저장소 확인용 `EXPECTED_ORIGIN` 과 같은 상수 — 시험이 둘이 어긋나지 않음을 확인)
_BLOGGER_POST = f"/blogger/v3/blogs/{NUMBER}/posts"

ENDPOINTS = {
    # 업데이트 확인·내려받기(읽기, 사용자가 누를 때만) — UPDATE 갈래가 확정했다(D-790). 호스트 한 곳(앱 저장소의 릴리스), 길 둘(둘 다 GET, 질의 없음): 최신 릴리스의 매니페스트·서명 파일 /
    # 태그가 정해진 릴리스의 자산(내려받기 길 — 파일은 `request_to_file` 로 받는다). 릴리스 자산은 `release-assets.githubusercontent.com` 으로 넘어가므로 그 호스트 하나만 이동을 허용한다(같은 호스트 이동 포함 최대 3번).
    # 정적 주소라 릴리스 API(비인증 시간당 60회)를 쓰지 않는다. `User-Agent` 는 제품 이름뿐이다(`send_version=False`).
    "update_check": Endpoint(
        use="update_check", host="github.com", accept="*/*", max_response=1 * MIB, label="업데이트 확인", max_redirects=3, redirect_hosts=(RELEASE_ASSET_HOST,), send_version=False,
        download_timeout=UPDATE_DOWNLOAD_SECONDS, max_download=MAX_UPDATE_FILE,
        routes=_routes(Route("GET", re.compile(MANIFEST_PATH), "/(릴리스 최신 매니페스트)"), Route("GET", re.compile(ASSET_PATH), "/(릴리스 자산)", download=True)),
    ),
    # 올린 글의 공개 주소 확인(읽기) — 호스트 한 곳(소유자의 사이트), 같은 호스트 이동 최대 2번, `cb=app` 고정 질의, `Cache-Control: no-cache`(vendor 확인 도구와 같은 요청 모양)
    "pages_site": Endpoint(
        use="pages_site", host=_PAGES_HOST, accept="*/*", max_response=20 * MIB, label="공개 주소 확인", max_redirects=2, cache_control="no-cache",
        accept_encodings=("identity", "gzip", "deflate"), keep_headers=("age", "last-modified", "cache-control", "x-cache"),           # vendor 확인 도구가 CDN 상태를 읽는 진단 머리글 넷
        uncounted_statuses=(400, 404, 422, 429),                                                                                      # 글이 열릴 때까지 404 가 이어지는 것은 정상이다 — 쿨다운에 세지 않는다(세면 12분 기다림 도중 5분을 쉬어 버린다)
        routes=_routes(Route("GET", SITE_PATH, "/(공개 사이트)", query=(("cb", CACHE_BUSTER),))),
    ),
    # Blogger 로그인 서버 — 토큰 받기·갱신·취소(양식 인코딩 본문 4 KiB 이하)
    "blogger_oauth": Endpoint(
        use="blogger_oauth", host="oauth2.googleapis.com", accept="application/json", max_response=1 * MIB, label="Blogger 로그인",
        routes=_routes(Route("POST", "/token", "/token", content_type="application/x-www-form-urlencoded", max_body=4 * KIB),
                       Route("POST", "/revoke", "/revoke", content_type="application/x-www-form-urlencoded", max_body=4 * KIB)),
    ),
    # Blogger API 읽기 — 블로그 확인(A)·같은 제목 초안 찾기(C)·초안인지 확인(D)
    # 넷째 길 `GET /blogger/v3/users/self/blogs` = '내 블로그 가져오기'(INPUTS-2 A, 운영자 확인 073 ①, 결정 D-1123) — 로그인한 계정의 블로그 이름·번호를 읽기만 한다(질의·본문 없음, 새 호스트·새 권한 범위 없음)
    "blogger_read": Endpoint(
        use="blogger_read", host="www.googleapis.com", accept="application/json", max_response=2 * MIB, label="Blogger 읽기",
        routes=_routes(Route("GET", re.compile(rf"/blogger/v3/blogs/{NUMBER}"), "/blogger/v3/blogs/<번호>", bearer=True),
                       Route("GET", re.compile(_BLOGGER_POST), "/blogger/v3/blogs/<번호>/posts", bearer=True,
                             query=(("status", "DRAFT"), ("orderBy", "UPDATED"), ("maxResults", "5"), ("fetchBodies", "false"), ("view", "ADMIN"))),
                       Route("GET", re.compile(rf"{_BLOGGER_POST}/{NUMBER}"), "/blogger/v3/blogs/<번호>/posts/<번호>", bearer=True, query=(("view", "ADMIN"),)),
                       Route("GET", "/blogger/v3/users/self/blogs", "/blogger/v3/users/self/blogs", bearer=True)),
    ),
    # Blogger 초안 저장 — 쓰기 한 가지(`isDraft=true` 고정 질의, JSON 본문 1 MiB 이하)
    "blogger_draft": Endpoint(
        use="blogger_draft", host="www.googleapis.com", accept="application/json", max_response=2 * MIB, label="Blogger 초안 저장",
        routes=_routes(Route("POST", re.compile(_BLOGGER_POST), "/blogger/v3/blogs/<번호>/posts", bearer=True, query=(("isDraft", "true"),),
                             content_type="application/json; charset=UTF-8", max_body=1 * MIB)),
    ),
    # AI 보조(AI-2a, D-1110) — Gemini 에 요청 내용(글 문장은 넣지 않는다)을 보내 보완 글을 받는다(쓰기 한 가지: JSON 본문 64 KiB 이하·답 256 KiB 이하). 이동 거절(기본 0)·자체 재시도 0·총 시간 90초.
    # 키는 `x-goog-api-key` 로 나간다(`Authorization` 이 아니다). 길이 표에 있다고 열리는 것이 아니다 — 스위치 `NET_AI_ASSIST` 가 꺼져 있으면 관문(`require_net`)에서 끝난다(켜는 것은 별도 번호).
    "ai_assist": Endpoint(
        use="ai_assist", host=AI_ASSIST_HOST, accept="application/json", max_response=MAX_AI_RESPONSE, label="AI 보조", total_timeout=AI_ASSIST_TIMEOUT,
        routes=_routes(Route("POST", re.compile(AI_ASSIST_PATH), "/v1beta/models/<모델>:generateContent", bearer=True, key_header="x-goog-api-key",
                             content_type="application/json; charset=UTF-8", max_body=MAX_AI_REQUEST)),
    ),
    # 텔레그램 봇(결정 D-1174·D-1179) — 메서드 넷뿐이다(getMe 연결 시험 포함). 이동 거절(기본 0)·자체 재시도 0. 스위치가 꺼져 있으면 관문에서 끝난다.
    "telegram": Endpoint(
        use="telegram", host=TELEGRAM_HOST, accept="application/json", max_response=MAX_TELEGRAM_RESPONSE, label="텔레그램 연결", total_timeout=TELEGRAM_TIMEOUT,
        routes=_routes(Route("POST", re.compile(rf"/bot{BOT_SEGMENT}/getUpdates"), "/bot<토큰>/getUpdates",
                             content_type="application/json; charset=UTF-8", max_body=MAX_TELEGRAM_REQUEST),
                       Route("POST", re.compile(rf"/bot{BOT_SEGMENT}/sendMessage"), "/bot<토큰>/sendMessage",
                             content_type="application/json; charset=UTF-8", max_body=MAX_TELEGRAM_REQUEST),
                       Route("POST", re.compile(rf"/bot{BOT_SEGMENT}/answerCallbackQuery"), "/bot<토큰>/answerCallbackQuery",
                             content_type="application/json; charset=UTF-8", max_body=MAX_TELEGRAM_REQUEST),
                       Route("POST", re.compile(rf"/bot{BOT_SEGMENT}/getMe"), "/bot<토큰>/getMe",
                             content_type="application/json; charset=UTF-8", max_body=MAX_TELEGRAM_REQUEST)),
    ),
    # 네이버 API HUB 검색어 트렌드(D-1179) — 조회 한 길뿐이다. 응답 원자료는 저장·AI 입력하지 않는다(약관 일반조건의 허용 범위 안 — 연결 시험은 본문을 버린다).
    "naver_apihub": Endpoint(
        use="naver_apihub", host=NAVER_APIHUB_HOST, accept="application/json", max_response=MAX_NAVER_RESPONSE, label="네이버 API HUB 연결",
        routes=_routes(Route("POST", "/search-trend/v1/search", "/search-trend/v1/search", bearer=True, key_header="x-ncp-apigw-api-key",
                             key_id_header="x-ncp-apigw-api-key-id", content_type="application/json; charset=UTF-8", max_body=MAX_NAVER_REQUEST)),
    ),
}

HOST_PATTERN = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+")      # 끝의 점·포트·사용자 정보·비 ASCII·대문자 없음


def valid_host(host):
    """표에 적을 수 있는 호스트 모양인가(ASCII 소문자 이름 · 점으로 나뉜 둘 이상의 토막 · 숫자 IP 아님)."""
    if not isinstance(host, str) or not host.isascii() or HOST_PATTERN.fullmatch(host) is None:
        return False
    return not all(part.isdigit() for part in host.split("."))


def table_problems(table=None):
    """표가 규칙을 지키는지 본다 → 어긴 곳의 글 목록(없으면 빈 목록). 시험이 진짜 표와 합성한 나쁜 표 둘 다에 쓴다."""
    problems = []
    for key, endpoint in (ENDPOINTS if table is None else table).items():
        if key != endpoint.use:
            problems.append(f"{key}: 용도 이름이 표 키와 다르다")
        for host in (endpoint.host,) + tuple(endpoint.redirect_hosts):
            if not valid_host(host):
                problems.append(f"{key}: 호스트 모양이 틀리다")
        if not endpoint.routes:
            problems.append(f"{key}: 허용하는 길이 없다")
        if endpoint.max_redirects < 0 or endpoint.max_redirects > 3:
            problems.append(f"{key}: 이동 횟수 한도가 틀리다")
        if endpoint.redirect_hosts and endpoint.max_redirects == 0:
            problems.append(f"{key}: 이동 호스트가 있는데 이동을 허용하지 않는다")
        if endpoint.max_response <= 0 or endpoint.total_timeout <= 0 or endpoint.total_timeout > 600:
            problems.append(f"{key}: 크기·시간 한도가 틀리다")
        if not all(isinstance(code, int) and 400 <= code <= 499 for code in endpoint.uncounted_statuses) or not {400, 422, 429} <= set(endpoint.uncounted_statuses):
            problems.append(f"{key}: 계수에서 빼는 상태가 틀리다(400·422·429 는 늘 빠지고 4xx 만 더할 수 있다)")
        if "identity" not in endpoint.accept_encodings:
            problems.append(f"{key}: identity 가 없다")
        for route in endpoint.routes:
            if any(not isinstance(key, str) or not (isinstance(value, str) or hasattr(value, "fullmatch")) for key, value in route.query):
                problems.append(f"{key}: 질의 칸의 모양이 틀리다")
            if route.method not in ("GET", "POST"):
                problems.append(f"{key}: 허용하지 않는 방법 {route.method}")
            if route.method == "GET" and (route.max_body or route.content_type):
                problems.append(f"{key}: GET 에 본문 칸이 있다")
            if route.method == "POST" and not (route.max_body and route.content_type):
                problems.append(f"{key}: POST 에 본문 한도·종류가 없다")
            if route.bearer and endpoint.host.endswith(".github.io"):
                problems.append(f"{key}: 공개 사이트에는 토큰을 붙이지 않는다")
            if route.key_header and (route.key_header not in KEY_HEADER_NAMES or not route.bearer or endpoint.host not in (AI_ASSIST_HOST, NAVER_APIHUB_HOST)):
                problems.append(f"{key}: 키 머리글은 허용 목록의 이름이어야 하고 토큰을 붙이는 길의 AI 보조·네이버 API HUB 호스트에서만 쓴다")
            if route.key_id_header and (route.key_id_header != "x-ncp-apigw-api-key-id" or not route.bearer or endpoint.host != NAVER_APIHUB_HOST):
                problems.append(f"{key}: 클라이언트 ID 머리글은 네이버 API HUB 길에서만 쓴다")
            if not route.path_text().startswith("/"):
                problems.append(f"{key}: 길 모양이 / 로 시작하지 않는다")
    return problems


def url_for(use, method, path):
    """표의 길 모양에 맞는 요청 주소를 만든다(질의는 그 길의 고정 쌍) — 어댑터가 주소를 손으로 이어 붙이지 않게 하는 도우미. 표에 없는 길이면 KeyError."""
    endpoint = ENDPOINTS[use]
    for route in endpoint.routes:
        if route.method == method and route.matches(path):
            if any(not isinstance(value, str) for _key, value in route.query):
                raise KeyError(use)                                  # 값이 정규식인 길(공개 사이트)은 호출하는 쪽이 질의를 정한다
            return f"https://{endpoint.host}{path}" + ("?" + urlencode(route.query) if route.query else "")
    raise KeyError(use)


_NUMBER = re.compile(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z][0-9A-Za-z.+-]{0,30})?")      # `ui/core/version.py` 의 번호 모양과 같다


def app_version():
    """앱 버전 번호(저장소 또는 묶음 폴더 맨 위의 `VERSION` 파일) → 읽지 못하거나 모양이 번호가 아니면 `0.0.0`. 요청의 `User-Agent` 에 실리는 유일한 값이다(읽기만 한다)."""
    try:
        text = (Path(__file__).resolve().parents[3] / "VERSION").read_text(encoding="utf-8").lstrip(chr(0xFEFF)).strip()
    except OSError:
        return "0.0.0"
    return text if _NUMBER.fullmatch(text) else "0.0.0"


def user_agent(version, *, versioned=True):
    """앱에서 나가는 `User-Agent` — `ChanceBlogDesktop/<버전>` 뿐이다(버전 번호가 앱에서 나가는 유일한 값). `versioned=False`(업데이트 확인)는 제품 이름 `ChanceBlogDesktop` 뿐이다."""
    return USER_AGENT_PREFIX + str(version) if versioned else USER_AGENT_NAME


__all__ = ["AI_ASSIST_HOST", "AI_ASSIST_MODELS", "AI_ASSIST_PATH", "AI_ASSIST_TIMEOUT", "CACHE_BUSTER", "CONNECT_TIMEOUT", "ENDPOINTS", "Endpoint", "IO_TIMEOUT", "KEY_HEADER_NAMES", "MAX_AI_REQUEST", "MAX_AI_RESPONSE", "MAX_NAVER_REQUEST", "MAX_NAVER_RESPONSE", "NAVER_APIHUB_HOST", "MAX_BEARER_CHARS", "MAX_HEADER_BYTES", "MAX_TELEGRAM_REQUEST", "MAX_TELEGRAM_RESPONSE", "MAX_URL_CHARS", "MANIFEST_PATH", "ASSET_PATH", "MAX_UPDATE_FILE", "PLACEHOLDER_USES", "RELEASE_ASSET_HOST", "RELEASE_BASE", "RELEASE_REPO", "Route", "SEGMENT", "SITE_PATH", "TELEGRAM_HOST", "TELEGRAM_TIMEOUT", "BOT_SEGMENT", "TOTAL_TIMEOUT", "UPDATE_DOWNLOAD_SECONDS", "USER_AGENT_NAME", "USER_AGENT_PREFIX", "app_version", "table_problems", "url_for", "user_agent",
           "valid_host"]
