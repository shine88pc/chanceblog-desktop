"""블로그 주소의 사이트 이름(호스트)을 안전하게 읽는 순수 부품(UXREG-A, 결정 D-1150 이후) — **글자 처리만 한다**: 접속·파일·환경 변수·시계·무작위가 없다(시험이 소스를 훑어 못박는다).

왜 따로 있나: '내 블로그 목록' 응답의 `url`(`publish/blogger_blogs.py`)과 사용자가 붙여 넣은 주소(`ui/core/blog_address.py`)가 **같은 규칙 한 벌**로 호스트를 읽어야 두 값이 서로 맞는지 비교할 수 있다.
`publish/` 는 `ui/core` 를 가져오지 않고 `ui/core` 는 `publish/` 를 가져오지 않으므로(층 규칙) 둘이 함께 가져오는 중립 자리가 필요하다 — 이 파일이다.

이 파일이 하는 일(WIP 1 뼈대 — 본문은 WIP 2 에서 채운다):
  · `parse(text)` — 붙여 넣은 글 한 줄을 `Parsed`(방식·호스트·길·질의·#뒤)로. 호스트가 안전하지 않으면 `AddressError`(이유 이름표 하나)를 낸다.
  · `blog_host(value)` — 응답의 `url` 같은 값에서 **정규화한 호스트**만 꺼낸다(안 되면 `None`). 응답 값이 이 함수 밖으로 그대로 나가는 일은 없다.
호스트 규칙의 핵심: ASCII 만 받는다(IDN·전각 점·닮은 글자는 거절 — 알려진 한계), 소문자·끝 점 제거, 사용자 정보·포트·IP·점 없는 이름·내부 접미 거절, `\\`·`#`·`?`·`%` 가 호스트 자리에 끼는 모양 거절,
`urllib.parse` 가 읽은 호스트와 이 파일이 읽은 호스트가 다르면 거절(두 읽기가 어긋나는 주소는 어느 쪽이 맞는지 모르므로 쓰지 않는다).
"""
from __future__ import annotations

from dataclasses import dataclass

MAX_ADDRESS_CHARS = 500                                     # 붙여 넣은 주소(한 줄)의 길이 한도 — 응답 주소의 표시 한도(`net/parse.check_display_url`)와 같다
MAX_HOST_CHARS = 253                                        # 호스트 전체 길이 한도(DNS)
MAX_LABEL_CHARS = 63                                        # 호스트의 점 사이 한 토막 길이 한도(DNS)

# 받을 수 없는 이유 이름표 — 모두 `ui/core/blog_address_text.py` 의 `blogaddr_problem_<이름>` 문장이 하나씩 있다(시험이 전수로 견준다)
PROBLEMS = ("empty", "too_long", "control", "scheme", "no_host", "userinfo", "port", "ip", "local", "no_dot", "non_ascii", "bad_host", "confusing")
# 받았지만 알려 줄 일(하나라도 있으면 화면이 한 줄로 알린다) — `blogaddr_notice_<이름>` 문장이 하나씩 있다
NOTICES = ("multiple", "http_upgraded", "scheme_added", "path_dropped", "draft_host")

# 블로그스팟 주소 끝(나라별 .com 대신 쓰이는 이름) — 명시한 목록뿐이다(정렬·중복 없음을 시험이 지킨다). 본문은 WIP 2.
BLOGSPOT_SUFFIXES: tuple = ()
# 사설·내부 이름에 쓰이는 끝 — 점 없는 이름·`localhost` 와 함께 거절한다
INTERNAL_SUFFIXES = (".home.arpa", ".internal", ".lan", ".local", ".localdomain")


class AddressError(ValueError):
    """주소를 읽을 수 없다 — `code` 는 `PROBLEMS` 중 하나(고정 이름표)이고 입력한 글은 담지 않는다."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Parsed:
    """안전하게 읽은 주소 — 호스트는 소문자·끝 점 없음·ASCII. `path`·`query`·`fragment` 는 입력 그대로(한글 글 경로를 그대로 둔다). `notices` 는 `NOTICES` 중 있는 것(순서대로)."""
    scheme: str = "https"
    host: str = ""
    path: str = ""
    query: str = ""
    fragment: str = ""
    notices: tuple = ()


def parse(text):
    """붙여 넣은 글 → `Parsed` — 본문은 WIP 2. 어디가 틀렸는지는 `AddressError.code` 하나로만 알린다."""
    raise NotImplementedError("uxrega WIP 1 뼈대")


def blog_host(value):
    """응답 속 `url` 같은 값 → 정규화한 호스트 글, 안 되면 `None`(그 항목만 — 목록 전체를 거절하지 않는다). 본문은 WIP 2."""
    raise NotImplementedError("uxrega WIP 1 뼈대")


__all__ = ["AddressError", "BLOGSPOT_SUFFIXES", "INTERNAL_SUFFIXES", "MAX_ADDRESS_CHARS", "MAX_HOST_CHARS", "MAX_LABEL_CHARS", "NOTICES", "PROBLEMS", "Parsed", "blog_host", "parse"]
