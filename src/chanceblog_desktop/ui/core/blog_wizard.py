"""블로그 추가 단계 상태 기계의 **순수 부분**(UXREG-A 2-3, 결정 D-1150 이후) — 단계 표·사건·상태·한 걸음 규칙(`reduce`)·화면용 뷰모델(`view_of`)·포트(공급자) 자료형. Qt·스레드·서비스를 모른다.

설계(`uxreg/DESIGN.md` 3절): 한 화면에 위에서 아래로 쌓이는 단계 카드 — 종류 → 키 → 로그인 → 주소 → 채움 → 저장·연결 → 완료(Blogger 일곱 단계, GitHub Pages·네이버는 키·로그인 없는 다섯 단계).
끝낸 단계는 접혀 요약 한 줄이 되고, 위 단계로는 `다시 하기` 로만 돌아간다. 이 파일은 그 **순서·건너뜀·돌아가기·실패 이유**를 정하는 규칙이고, 그리는 일은 화면(B 갈래)이 `view_of` 의 뷰모델로 한다.

일하는 방식(엘름식): `reduce(상태, 사건) → (새 상태, 할 일 하나 또는 None)`. **사건**은 사람이 누른 것(`Press`)과 포트가 돌려준 결과(`Result`) 둘이다. **할 일**(`Effect`)은 부를 포트 이름과 요청 자료뿐이고
실제로 부르는 일은 `blog_wizard_ctl.BlogWizard` 가 한다(작업 스레드에서). 그래서 이 파일은 포트를 부르지 않고 접속·파일도 모른다 — 소스 훑기 시험이 `service`·`publish`·`net`·`threading` 을 가져오지 않음을 못박는다.
불변식(시험): 사건 하나에서 나오는 할 일은 **많아야 하나**, 단계가 바뀔 때마다 상태를 다시 읽는다(`reread_state` — 같은 누름이 이미 다른 포트를 불렀다면 그 결과를 받을 때), `reread_state` 의 결과는 새 할 일을 만들지 않는다,
알 수 없는 사건은 아무것도 바꾸지 않는다, 실패 뒤에도 다음에 할 일(`actions`)이 비지 않는다.

이 파일의 **뼈대(WIP 1)** 는 공개 이름·자료형·단계 표만 있고 `reduce`·`view_of` 의 본문은 WIP 4 에서 채운다(`blank_view` 는 뷰모델의 칸 이름 전체를 보여 주는 빈 모양이다).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import blog_form as bf
from .blogger import BlogChoice, BlogInfo, ListBlogsRequest                   # noqa: F401  (포트 자료형 — 기존 것을 다시 쓴다)

KINDS = bf.KINDS                                                               # 사용자가 '블로그 추가' 에서 고르는 종류 — 네이버·Blogger·GitHub Pages(`blog_form.KINDS` 와 같은 순서)

# ---- 단계 표 ---------------------------------------------------------------------------------------------------------------------
STEP_KIND, STEP_KEY, STEP_LOGIN, STEP_ADDRESS, STEP_FILL, STEP_SAVE, STEP_DONE = "kind", "key", "login", "address", "fill", "save", "done"
STEPS = {"blogger": (STEP_KIND, STEP_KEY, STEP_LOGIN, STEP_ADDRESS, STEP_FILL, STEP_SAVE, STEP_DONE),
         "github": (STEP_KIND, STEP_ADDRESS, STEP_FILL, STEP_SAVE, STEP_DONE),
         "naver": (STEP_KIND, STEP_ADDRESS, STEP_FILL, STEP_SAVE, STEP_DONE)}          # 종류별 단계 목록 — 종류를 고르기 전에는 첫 단계(종류)만 보인다
SKIPPABLE = (STEP_KEY, STEP_LOGIN)                                             # 건너뛸 수 있는 단계(키가 이미 있음·이미 로그인) — 건너뛴 단계는 요약에 '이미 …' 로 보인다
STEP_STATES = ("done", "current", "todo", "skipped")                           # 뷰모델 `steps[].state`

# ---- 포트 이름(`WizardProvider` 의 메서드 이름과 같다) -----------------------------------------------------------------------------
PORT_REREAD, PORT_KEY, PORT_LOGIN, PORT_BLOGS, PORT_SAVE, PORT_CHECK = "reread_state", "register_key", "login", "list_blogs", "save_blog", "check_blog"
PORTS = (PORT_REREAD, PORT_KEY, PORT_LOGIN, PORT_BLOGS, PORT_SAVE, PORT_CHECK)
LOCAL_PORTS = (PORT_REREAD, PORT_KEY, PORT_SAVE)                               # 구글에 접속하지 않는 포트(이 PC 의 파일·보관소만 읽거나 쓴다). 접속하는 것은 `login`·`list_blogs`·`check_blog` 셋뿐이다

# ---- 누름(사람이 한 일) — `Press(이름, 값)`. 값은 이름마다 다르다 ----------------------------------------------------------------
PRESS_RESTART = "restart"                    # 같은 메뉴를 다시 눌렀다 — 처음(종류 고르기)으로. 값 없음
PRESS_CHOOSE_KIND = "choose_kind"            # 값: 종류(`KINDS` 중 하나)
PRESS_BACK = "back"                          # 한 단계 앞으로 — 값 없음
PRESS_REDO = "redo"                          # 끝낸 단계로 돌아가 다시 한다(그 뒤 단계 값은 지운다) — 값: 단계 이름
PRESS_PICK_KEY_FILE = "pick_key_file"        # 값: 사용자가 고른 파일 경로(화면이 파일 창을 열어 받는다 — 상태에 담지 않는다)
PRESS_LOGIN = "login"                        # 값: 브라우저 여는 함수(화면이 담아 준다) — 없으면 포트가 로그인 실패로 끝낸다
PRESS_SUBMIT_ADDRESS = "submit_address"      # 값: 붙여 넣은 글
PRESS_PICK_BLOG = "pick_blog"                # 값: `choices[].index`
PRESS_EDIT_NAME = "edit_name"                # 값: 이름 칸의 글
PRESS_REGISTER = "register"                  # 값 없음 — 저장(Blogger 는 이어서 연결 확인)
PRESS_CONFIRM_BLOG = "confirm_blog"          # 값 없음 — 구글이 알려 준 블로그가 맞다(연결 확인의 둘째 읽기)
PRESS_RETRY = "retry"                        # 값 없음 — 방금 실패한 일을 같은 요청으로 한 번 더
PRESS_OTHER_ACCOUNT = "other_account"        # 값 없음 — 다른 구글 계정으로 로그인하려고 로그인 단계로
PRESS_LATER_CHECK = "later_check"            # 값 없음 — 저장은 됐고 연결 확인은 나중에(설정에서) 하기로 하고 끝낸다
PRESS_GO_WRITE = "go_write"                  # 값 없음 — 끝 화면의 '글 쓰러 가기'(`view["exit"] == "write"`)
PRESS_ADD_ANOTHER = "add_another"            # 값 없음 — 끝 화면의 '블로그 하나 더 추가'(처음으로)
PRESS_LEAVE = "leave"                        # 값 없음 — 흐름을 떠나 블로그 관리 목록으로(`view["exit"] == "blogs"`) — 저장 중이면 무시한다
PRESSES = (PRESS_RESTART, PRESS_CHOOSE_KIND, PRESS_BACK, PRESS_REDO, PRESS_PICK_KEY_FILE, PRESS_LOGIN, PRESS_SUBMIT_ADDRESS, PRESS_PICK_BLOG, PRESS_EDIT_NAME, PRESS_REGISTER, PRESS_CONFIRM_BLOG,
           PRESS_RETRY, PRESS_OTHER_ACCOUNT, PRESS_LATER_CHECK, PRESS_GO_WRITE, PRESS_ADD_ANOTHER, PRESS_LEAVE)

# ---- 실패 이유(고정 이름표 — 문장은 `blog_wizard_text.py`) ---------------------------------------------------------------------------
KEY_KINDS = ("ok", "cancelled", "too_big", "not_file", "unreadable", "not_json", "web_app", "wrong_shape", "no_secret", "bad_value", "fill_failed", "store_failed")     # `key_file` 결과 종류 + 보관 실패
LOGIN_REASONS = ("key_wrong", "denied", "timeout", "no_window", "busy", "scope", "other")
SAVE_FAILURES = ("conflict", "busy", "invalid", "disk", "io", "corrupt", "other")                       # 기존 `BlogFailure.kind` 와 같은 이름
CHECK_FAILURES = ("auth", "not_found", "denied", "offline", "server", "other")
BRANCHES = ("found", "several", "none", "empty")                                                    # S4 의 네 갈래(없음 중 50개 초과는 `more` 표시로 문장만 달라진다)
EXITS = ("", "write", "again", "blogs")                                                              # 화면이 해야 할 이동 — 없음 · 글 쓰러 가기 · 처음으로(하나 더) · 블로그 관리 목록으로


# ---- 포트 요청·결과 자료형 -----------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ReadStateRequest:
    kind: str = ""                                          # 고른 종류(없으면 빈 글 — 종류를 고르기 전의 읽기)
    slot: str = ""                                          # 알고 있는 슬롯(없으면 빈 글)


@dataclass(frozen=True)
class WizardWorld:
    """`reread_state` 가 돌려주는 지금 세상 — 이 PC 의 값만 읽은 것이다(접속 없음). 값(키·시크릿·토큰)은 없고 있는지 없는지만 담는다."""
    free: dict = field(default_factory=dict)                # 종류 → 비어 있는 슬롯(없으면 빈 글 — 더 추가할 자리가 없다)
    keys: frozenset = frozenset()                           # 구글 앱 키가 저장된 슬롯들
    logins: frozenset = frozenset()                         # 구글에 로그인된 슬롯들
    refs: dict = field(default_factory=dict)                # 슬롯 → 저장된 '블로그 ID 또는 주소'(같은 블로그 두 번 등록을 막는 데 쓴다)
    store_ok: bool = True                                   # 키 보관소를 열 수 있었나
    connect_open: bool = True                               # Blogger 로그인 스위치가 켜져 있나(`open_state.blogger_login`)
    version: str = ""                                       # 블로그 저장소의 판 — 저장할 때 되돌려 준다(다른 곳이 먼저 바꿨는지 보려고)
    sample: bool = False


@dataclass(frozen=True)
class KeyRequest:
    slot: str
    path: str = field(default="", repr=False)               # 고른 키 파일 경로 — 요청에만 있고 상태·기록에 남지 않는다


@dataclass(frozen=True)
class KeyResult:
    kind: str                                               # `KEY_KINDS` 중 하나 — 키·시크릿의 값은 결과에 없다


@dataclass(frozen=True)
class WizardLoginRequest:
    slot: str
    open_url: object = field(default=None, repr=False)      # 브라우저 여는 함수(화면이 담는다)
    other_account: bool = False                             # 이미 로그인돼 있어도 다른 계정으로 다시 로그인한다


@dataclass(frozen=True)
class LoginResult:
    kind: str                                               # ok · failed
    reason: str = ""                                        # kind 가 failed 일 때 `LOGIN_REASONS` 중 하나


@dataclass(frozen=True)
class SaveRequest:
    slot: str
    display_name: str = field(default="", repr=False)       # 사용자가 확인한 이름(가린 뒤가 아니라 쓴 그대로 — 저장 규칙은 포트가 한 번 더 거른다)
    blog_ref: str = ""                                      # Blogger 는 번호, GitHub Pages 는 공개 주소, 네이버는 아이디
    version: str = ""                                       # `WizardWorld.version`


@dataclass(frozen=True)
class SaveResult:
    kind: str                                               # saved · unchanged
    version: str = ""


@dataclass(frozen=True)
class WizardCheckRequest:
    slot: str
    confirmed: bool = False                                 # 거짓: 구글이 알려 줄 블로그 이름·주소를 읽기만(첫 읽기) · 참: 사람이 맞다고 누른 뒤 확정(둘째 읽기)


class WizardProvider:
    """포트 공통 모양 — 모든 메서드는 작업 스레드에서 불리고(화면 스레드가 아니다) 끝 두 인자는 `progress, cancelled` 다. 요청은 위의 자료형이고 결과도 위의 자료형이다.
    실패는 기존 방식대로 `JobFailure` 계열(`BloggerFailure`·`BlogFailure` — `.user_message`·`.code`·`.kind`, 선택으로 `.reason`)을 내면 되고, 기대할 수 있는 실패(키 파일 모양·로그인 이유)는 결과 값으로 돌려줘도 된다.
    진짜 공급자(B 갈래의 어댑터)는 기존 공급자(`BloggerProvider`·`BlogsProvider`·키 등록)에 위임하고, 가짜(`blog_wizard_fake.FakeWizardProvider`)는 메모리에서만 일한다."""
    sample = False

    def reread_state(self, request, progress, cancelled):                  # → WizardWorld (이 PC 의 값만 읽는다 — 접속 없음)
        raise NotImplementedError

    def register_key(self, request, progress, cancelled):                  # → KeyResult (Blogger 만 — 고른 키 파일을 읽어 저장. 비밀 값은 이 경계를 넘지 않는다)
        raise NotImplementedError

    def login(self, request, progress, cancelled):                         # → LoginResult (Blogger 만 — 구글 로그인, 브라우저를 연다)
        raise NotImplementedError

    def list_blogs(self, request, progress, cancelled):                    # → blogger.BlogList (Blogger 만 — 기존 '내 블로그 목록 읽기', 로그인 뒤 한 번)
        raise NotImplementedError

    def save_blog(self, request, progress, cancelled):                     # → SaveResult (이 PC 의 블로그 저장소에만 쓴다)
        raise NotImplementedError

    def check_blog(self, request, progress, cancelled):                    # → blogger.BlogInfo (Blogger 만 — 연결 확인, 두 번 읽기: confirmed 거짓 → 참)
        raise NotImplementedError


# ---- 사건·할 일 ---------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Press:
    name: str
    value: object = field(default=None, repr=False)


@dataclass(frozen=True)
class Result:
    port: str                                               # `PORTS` 중 하나
    value: object = field(default=None, repr=False)         # 포트가 돌려준 값
    failure: object = field(default=None, repr=False)       # 포트가 낸 실패(`.code`·`.kind`·`.reason` 만 읽는다 — 글은 읽지 않는다)
    cancelled: bool = False
    generation: int = 0                                     # 할 일을 시작할 때의 세대 — 처음으로 돌아간 뒤에 닿은 낡은 결과는 버린다


@dataclass(frozen=True)
class Effect:
    port: str
    request: object
    generation: int = 0


@dataclass(frozen=True)
class WizardState:
    """상태 한 장(불변) — 화면은 이것을 직접 읽지 않고 `view_of` 의 뷰모델만 읽는다. 값 칸은 WIP 4 에서 채운다."""
    kind: str = ""
    step: str = STEP_KIND
    slot: str = ""
    world: object = None
    generation: int = 0
    working: str = ""
    failure: str = ""
    exit: str = ""


def new_state():
    return WizardState()


def reduce(state, event):
    """한 걸음 — `(새 상태, 할 일 또는 None)`(본문은 WIP 4)."""
    raise NotImplementedError("uxrega WIP 1 뼈대")


def blank_view():
    """뷰모델의 칸 이름 전체(빈 값) — 화면이 어떤 상태에서도 같은 칸을 읽을 수 있게 한다. 칸의 뜻은 `uxreg/a/handoffs.md` 의 표."""
    return {"version": 1, "kind": "", "steps": [], "current": STEP_KIND, "headline": "", "working": "", "working_text": "", "notice": None,
            "fields": {"address": {"text": "", "label": "", "placeholder": "", "visible": False}, "name": {"text": "", "label": "", "visible": False, "editable": False},
                       "number": {"text": "", "label": "", "help": "", "visible": False}},
            "choices": [], "choices_title": "", "confirm": None, "actions": [], "exit": ""}


def view_of(state):
    """상태 → 뷰모델 사전(본문은 WIP 4)."""
    view = blank_view()
    view.update(kind=state.kind, current=state.step, working=state.working, exit=state.exit)
    return view


__all__ = ["BRANCHES", "CHECK_FAILURES", "EXITS", "Effect", "KEY_KINDS", "KINDS", "KeyRequest", "KeyResult", "LOCAL_PORTS", "LOGIN_REASONS", "LoginResult", "PORTS", "PORT_BLOGS", "PORT_CHECK", "PORT_KEY", "PORT_LOGIN",
           "PORT_REREAD", "PORT_SAVE", "PRESSES", "Press", "ReadStateRequest", "Result", "SAVE_FAILURES", "SKIPPABLE", "STEPS", "STEP_ADDRESS", "STEP_DONE", "STEP_FILL", "STEP_KEY", "STEP_KIND", "STEP_LOGIN",
           "STEP_SAVE", "STEP_STATES", "SaveRequest", "SaveResult", "WizardCheckRequest", "WizardLoginRequest", "WizardProvider", "WizardState", "WizardWorld", "blank_view", "new_state", "reduce", "view_of"]
