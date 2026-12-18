"""설정의 'Blogger 연결 구역'과 글 상세의 'Blogger 초안' 카드(UI1C-BLOGGER, 결정 D-935에서 D-940)가 아는 값과 공급자의 모양 — 화면은 이 모양만 안다.
실제 서비스(`service/blogger_flow.py`·`blogger_review.py`)는 얇은 어댑터(`ui/blogger_adapter.py`)가 같은 모양으로 맞추고, 메모리에서만 일하는 가짜(`blogger_fake.py`)가 예시·시험을 맡는다.

규칙:
  · **비밀을 받지 않는다** — 클라이언트 ID·시크릿은 기존 키 등록 대화상자가 맡는다. 이 값들에는 로그인 값·끝 글자·길이가 어디에도 없다(블로그 이름·주소는 응답 글이라 `repr` 에 나오지 않는다).
  · 공급자의 모든 메서드는 **작업 스레드**에서만 불린다(끝 두 인자는 `progress, cancelled`). 화면 스레드는 공급자를 부르지 않는다.
  · 읽기(`load_state`·`load_post_state`)는 파일도 폴더도 만들지 않고 접속하지 않는다. 쓰기는 사용자가 단추를 눌렀을 때만 불린다.
  · `list_blogs`(내 블로그 가져오기, INPUTS-2 B)는 읽기 전용 접속 하나다 — 로그인한 뒤 사용자가 단추를 눌렀을 때만 구글에 한 번 묻고 아무것도 쓰지 않는다(칸에 채우는 일은 화면 층이 사용자가 고른 뒤 한다).
  · 24시간 규칙은 **서비스가 준 슬롯 상태**(`state`)만 믿는다 — 이 파일은 시각을 다루지 않는다(화면 시계는 지역 시각이고 서비스 기록은 UTC 글이다, DQ-41).
PySide6 도 서비스도 파일도 모른다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .jobs import JobFailure

SLOTS = ("blogger_en", "blogger_ko")                                     # 서비스 `blogger_flow.SLOTS` 와 같다(시험이 견준다)
SLOT_NAMES = {"blogger_en": "영문", "blogger_ko": "한글"}                    # 서비스 `SLOT_NAME` 과 같다(시험이 견준다) — 키 등록 대화의 별칭과도 같다
STATE_NOT_CONNECTED, STATE_LOGIN_NEEDED, STATE_NEEDS_CHECK, STATE_CONNECTED = "not_connected", "login_needed", "needs_check", "connected"
LOGIN_SECONDS = 180                                                      # 로그인 창구가 코드를 기다리는 전체 시간(초) — 서비스 `net/loopback.py` 의 값과 같다(시험이 견준다)
STATES = (STATE_NOT_CONNECTED, STATE_LOGIN_NEEDED, STATE_NEEDS_CHECK, STATE_CONNECTED)       # 서비스 `blogger_flow.STATE_*` 와 같다(시험이 견준다)
KINDS_OF_FAILURE = ("retry", "wait", "fix_post", "fix_setup", "operator", "internal", "state", "off", "info", "notfound", "locked", "disk", "io", "corrupt", "newer", "needs_check", "secret", "check", "image")
OUTCOMES = ("logged_in", "checked", "disconnected", "reviewed", "approved", "revoked", "saved", "switched")
BLOCKING_CODES = ("BLOGGER_NOT_DRAFT", "BLOGGER_DRAFT_UNKNOWN")           # 알림 줄이 아니라 **한 단추 확인창**으로 막아 세우는 실패(공개로 샐 수 있거나 저장 여부를 모르는 경우)


class BloggerFailure(JobFailure):
    """Blogger 화면의 실패 — 쉬운 문장(`user_message`)과 진단용 코드, 화면이 다르게 다룰 종류(`kind`). 문장에 들어가는 값은 고정 이름뿐이고 입력한 글·주소·계정은 없다."""

    def __init__(self, user_message, code="", *, kind="internal", retryable=True):
        super().__init__(user_message, code, retryable)
        self.kind = kind if kind in KINDS_OF_FAILURE else "internal"

    @property
    def blocking(self):
        return self.code in BLOCKING_CODES


# ---- 연결 상태 ---------------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class SlotState:
    """슬롯(영문·한글) 하나의 연결 상태 — 서비스 `SlotStatus` 에서 상태 글자와 켜짐 여부만 옮긴 것(값·시각·갱신용 값은 없다)."""
    slot: str
    state: str = STATE_NOT_CONNECTED
    has_entry: bool = False
    logged_in: bool = False
    blog_id_ok: bool = False                                 # 블로그 관리의 '블로그 ID 또는 주소' 칸에 숫자가 있나
    store_ok: bool = True                                    # 키 보관소(윈도 자격 증명 관리자)를 열 수 있었나

    @property
    def name(self):
        return SLOT_NAMES.get(self.slot, "")


@dataclass(frozen=True)
class BloggerData:
    slots: tuple = ()                                        # SlotState × `SLOTS` 순서
    sample: bool = False
    epoch: object = None                                     # 컨트롤러가 읽기를 시작할 때 붙이는 세대 번호 — 그 뒤에 쓰기가 끝났으면 낡은 것이라 버린다(공급자는 비워 둔다)

    def slot(self, key):
        return next((item for item in self.slots if item.slot == key), None)


# ---- 요청(눌렀을 때만 만들어진다) ----------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class LoginRequest:
    slot: str
    open_url: object = field(default=None, repr=False)       # 브라우저 열기 함수 — 컨트롤러가 호출 때 담아 넘기고 **기본값이 없다**(비면 어댑터가 열지 않고 서비스가 로그인 실패로 끝낸다, DQ-40)
    confirmed: bool = False                                  # 컨트롤러가 설명 상자를 보인 뒤에만 참으로 만든다 — 어댑터는 `is True` 가 아니면 서비스를 부르지 않는다(둘째 겹)


@dataclass(frozen=True)
class CheckRequest:
    slot: str
    confirmed: bool = False                                  # 사람이 '이 블로그가 맞아요' 를 눌렀다(두 번째 읽기)


@dataclass(frozen=True)
class DisconnectRequest:
    slot: str
    this_pc_only: bool = False                               # 구글 쪽 취소 없이 이 PC 의 값만 지움(두 확인 뒤에만 참)
    understood: bool = False
    confirmed: bool = False                                  # 확인창을 보인 뒤에만 참 — 어댑터는 `is True` 가 아니면 서비스를 부르지 않는다


@dataclass(frozen=True)
class ReviewRequest:
    project_id: str
    slot: str
    tags: tuple = field(default=(), repr=False)              # 라벨(쉼표로 나눈 칸의 글을 컨트롤러가 정리한 것) — 검토 때와 저장 때 같은 값이 간다


@dataclass(frozen=True)
class ApproveRequest:
    project_id: str
    slot: str
    revision: int = 0                                        # 확인창을 보인 판 — 어댑터가 승인 직전에 다시 읽어 다르면 승인하지 않는다
    confirmed: bool = False                                  # 승인 확인창을 보인 뒤에만 참


@dataclass(frozen=True)
class RevokeRequest:
    project_id: str
    slot: str


@dataclass(frozen=True)
class SaveRequest:
    project_id: str
    slot: str
    revision: int = 0                                        # 확인창을 보인 판 — `hero` 와 라벨은 요청에 없다(대표 사진은 주지 않고 라벨은 검토 때 것을 어댑터가 읽어 넘긴다)
    confirmed: bool = False                                  # 저장 확인창을 보인 뒤에만 참 — 어댑터는 `is True` 가 아니면 서비스를 부르지 않는다


@dataclass(frozen=True)
class SwitchRequest:
    """Blogger 앱 토글(D-1176) 요청 — 켜짐 여부와 확인 표식뿐이다. 확인창을 보인 뒤에만 `confirmed` 가 참이 되고, 어댑터는 참이 아니면 서비스를 부르지 않는다."""
    on: bool = False
    confirmed: bool = False


@dataclass(frozen=True)
class ListBlogsRequest:
    """'내 블로그 가져오기' 요청 — 슬롯 하나뿐이다. 읽기 전용이라 확인 표식이 없다(칸에 채우는 것도 저장하는 것도 이 요청이 아니다)."""
    slot: str


# ---- 글 상세의 Blogger 모습 --------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ReviewSummary:
    """검토 때 저장된 요약 — 제목·라벨·본문 크기·알림 수뿐이다(본문은 없다). 제목·라벨은 `repr` 에 나오지 않는다."""
    title: str = field(default="", repr=False)
    labels: tuple = field(default=(), repr=False)
    html_chars: int = 0
    notes: int = 0


@dataclass(frozen=True)
class SlotPost:
    """글 하나의 슬롯 하나 — 상태와 (검토 중 이상일 때) 저장된 요약."""
    slot: str
    status: str = "NOT_STARTED"
    rendered_revision: object = None
    error_code: str = ""
    summary: object = None                                   # ReviewSummary 또는 None


@dataclass(frozen=True)
class BloggerPost:
    project_id: str
    title: str = field(default="", repr=False)
    revision: int = 1
    slots: tuple = ()                                        # SlotPost × `SLOTS` 순서
    health: object = None                                    # 건강 효과 단정 판정(`post_rules.health_of`) — 검토 중·승인됨 슬롯이 있을 때만
    spots: tuple = ()                                        # 키·토큰 모양을 찾은 위치((칸, 줄, 유형), …) — 위치·유형뿐이다
    images: int = 0                                          # 이 PC 의 사진 자리 수(사진이 든 글은 검토에서 막힌다 — 알림용)
    hangul: int = -1                                         # 글에서 한글이 차지하는 비율(%) — 읽은 글자가 너무 적으면 -1(저장 확인창의 언어 경고를 하지 않는다)
    epoch: object = None

    def slot(self, key):
        return next((item for item in self.slots if item.slot == key), None)


# ---- 결과 ---------------------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class BlogInfo:
    """연결 확인이 읽은 블로그 — 이름·주소는 응답 글이라 `repr` 에 나오지 않고 화면은 가린 뒤 줄여 글자로만 그린다."""
    slot: str
    blog_id: str = ""
    name: str = field(default="", repr=False)
    url: str = field(default="", repr=False)
    confirmed: bool = False


@dataclass(frozen=True)
class BlogChoice:
    """'내 블로그 가져오기' 가 찾은 블로그 하나 — 번호와 이름(+ 덤으로 주소의 호스트). 이름은 구글이 보낸 글이라 `repr` 에 나오지 않고 화면은 가린 뒤 줄여 글자로만 그린다.
    `url` 은 **정규화한 호스트 글 또는 None**(UXREG-A 2-2 — 구글이 보낸 원래 주소는 어디에도 없다. 없거나 못 읽는 항목은 None 이고 그래도 목록은 그대로다). 블로그 추가 단계가 '붙여 넣은 주소와 같은 블로그' 를 찾는 데만 쓴다."""
    blog_id: str
    name: str = field(default="", repr=False)
    url: object = field(default=None, repr=False)


@dataclass(frozen=True)
class BlogList:
    """'내 블로그 가져오기' 의 결과 — 그 슬롯 계정의 블로그들(50개까지)과 더 있는지."""
    slot: str
    blogs: tuple = ()                                        # BlogChoice
    more: bool = False                                       # 50개를 넘는 블로그가 더 있다


@dataclass(frozen=True)
class BloggerOutcome:
    kind: str                                                # `OUTCOMES` 중 하나
    slot: str = ""
    state: object = None                                     # SlotState — 연결 계열은 쓴 뒤에 상태를 **다시 읽은 값**이다(늦게 닿은 취소·낡은 문장을 막는다, DQ-42)
    blog: object = None                                      # BlogInfo (연결 확인)
    post: object = None                                      # BloggerPost — 글 계열은 쓴 뒤에 다시 읽은 모습
    flags: tuple = ()                                        # 고정 낱말만: replaced·notes·adopted·unverified·revoked — 서비스 문장은 내지 않는다(DQ-12)


class BloggerProvider:
    """공급자 공통 모양 — 모든 메서드는 작업 스레드에서 불리고 끝 두 인자는 `progress, cancelled` 다. 읽기는 접속하지 않는다."""
    sample = False

    def load_state(self, progress, cancelled):
        raise NotImplementedError

    def load_post_state(self, project_id, progress, cancelled):
        raise NotImplementedError

    def login(self, request, progress, cancelled):
        raise NotImplementedError

    def check_blog(self, request, progress, cancelled):
        raise NotImplementedError

    def disconnect(self, request, progress, cancelled):
        raise NotImplementedError

    def review(self, request, progress, cancelled):
        raise NotImplementedError

    def approve(self, request, progress, cancelled):
        raise NotImplementedError

    def revoke(self, request, progress, cancelled):
        raise NotImplementedError

    def save_draft(self, request, progress, cancelled):
        raise NotImplementedError

    def list_blogs(self, request, progress, cancelled):
        raise NotImplementedError

    def set_switch(self, request, progress, cancelled):
        raise NotImplementedError


__all__ = ["BLOCKING_CODES", "LOGIN_SECONDS", "BlogChoice", "BlogInfo", "BlogList", "BloggerData", "BloggerFailure", "BloggerOutcome", "BloggerPost", "BloggerProvider", "CheckRequest", "DisconnectRequest", "ListBlogsRequest", "LoginRequest", "ReviewRequest",
           "ReviewSummary", "RevokeRequest", "SLOTS", "SLOT_NAMES", "SaveRequest", "SlotPost", "SlotState", "STATES", "ApproveRequest", "SwitchRequest"]
