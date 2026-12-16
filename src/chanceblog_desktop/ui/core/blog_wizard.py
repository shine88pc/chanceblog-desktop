"""블로그 추가 단계 상태 기계의 **순수 부분**(UXREG-A 2-3, 결정 D-1150 이후) — 단계 표·사건·상태·한 걸음 규칙(`reduce`)·화면용 뷰모델(`view_of`)·포트(공급자) 자료형. Qt·스레드·서비스를 모른다.

설계(`uxreg/DESIGN.md` 3절): 한 화면에 위에서 아래로 쌓이는 단계 카드 — 종류 → 키 → 로그인 → 주소 → 채움 → 저장·연결 → 완료(Blogger 일곱 단계, GitHub Pages·네이버는 키·로그인 없는 다섯 단계).
끝낸 단계는 접혀 요약 한 줄이 되고, 위 단계로는 `다시 하기` 로만 돌아간다. 이 파일은 그 **순서·건너뜀·돌아가기·실패 이유**를 정하는 규칙이고, 그리는 일은 화면(B 갈래)이 `view_of` 의 뷰모델로 한다.

일하는 방식(엘름식): `reduce(상태, 사건) → (새 상태, 할 일 하나 또는 None)`. **사건**은 사람이 누른 것(`Press`)과 포트가 돌려준 결과(`Result`) 둘이다. **할 일**(`Effect`)은 부를 포트 이름과 요청 자료뿐이고
실제로 부르는 일은 `blog_wizard_ctl.BlogWizard` 가 한다(작업 스레드에서). 그래서 이 파일은 포트를 부르지 않고 접속·파일도 모른다 — 소스 훑기 시험이 `service`·`publish`·`net`·`threading` 을 가져오지 않음을 못박는다.
불변식(시험이 못박는다): ① 사건 하나에서 나오는 할 일은 **많아야 하나** ② 단계가 바뀔 때마다 상태를 다시 읽는다(`reread_state`) ③ `reread_state` 의 결과는 새 할 일을 만들지 않는다
④ 알 수 없는 사건·지금 상태에서 받을 수 없는 누름·낡은 결과는 아무것도 바꾸지 않는다 ⑤ 일하는 중이 아니면 `actions` 에 누를 수 있는 것이 늘 하나 이상 있다(막다른 곳 0) ⑥ 현재 단계는 늘 그 종류의 단계 목록 안에 있다
⑦ 화면에 `enabled` 로 보이는 단추는 `reduce` 가 실제로 받는다(보이는 것과 받는 것이 같다) ⑧ 사용자가 친 글은 제출 전 주소 글까지 되돌아가도 사라지지 않는다(종류를 바꾸거나 처음으로 돌아갈 때만 지운다 — 결정 D-1161). 풀어낸 주소(`address`)는 늘 주소 칸 글(`address_text`)을 풀어낸 값과 같고, 칸 글을 제출한 글과 다르게 고치면 풀어낸 주소와 목록 다시 시도를 거둔다(같은 글로 되돌려도 되살리지 않는다).

규칙:
  · **건너뜀**: 키가 이미 있으면 키 단계를, 이미 로그인이면 로그인 단계를 건너뛴다(요약은 '이미 …'). 다시 읽은 세상이 앞 단계 조건을 깨뜨렸으면(키를 지웠다·로그인이 풀렸다) 그 단계로 돌려보내고 알린다. 저장한 뒤에는 앞 단계 조건을 다시 따지지 않는다.
  · **돌아가기**: `back` 은 건너뛴 단계를 넘어 직전 단계로, `redo` 는 고른 단계로 간다. 그 뒤 단계에서 **풀어낸 값**(읽은 주소·내 블로그 목록·고른 블로그·번호·연결 확인)은 지우고, **사용자가 친 글**(주소 칸의 글·고친 이름)은 남긴다. 고친 이름은
    같은 블로그(같은 번호·아이디·소유자와 저장소)를 다시 고르면 되살리고 다른 블로그를 고르면 버린다. 종류를 바꾸면 친 글도 모두 지운다(같은 종류를 다시 고르면 남는다). 저장에 실패해 '채움' 으로 돌아올 때는 채움의 값도 그대로 남는다.
    다시 하러 돌아온 키·로그인 단계는 조건이 이미 채워져 있어도 거기 머문다 — `keep`(그대로 쓸게요)으로 넘어간다.
  · **취소·처음으로**: 취소할 수 있는 일(상태 읽기·로그인·내 블로그 목록·연결 확인의 첫 읽기)이 도는 중에는 `cancel`·`restart`·`leave` 를 받고 일감에 취소를 알린다(낡은 결과는 세대 번호로 버린다). 쓰는 일(키 저장·블로그 저장·연결 확정)이 도는 중에는 아무것도 받지 않는다.
  · **같은 블로그 두 번·같은 자리 두 번**: 이미 저장된 같은 종류의 블로그와 같은 번호·주소·아이디면 `register` 를 막고 알린다. 저장이 어긋난 뒤 다시 읽었을 때 그 자리에 다른 블로그가 들어 있으면 덮어쓰지 않고 자리를 새로 정한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from . import blog_form as bf
from . import site_address as sa
from .blog_address import KIND_BLOGGER_ADMIN, AddressProblem, resolve, same_blog_host
from .blogger import SLOT_NAMES, BlogChoice, BlogInfo, BlogList, ListBlogsRequest
from .text import T, display_text

KINDS = bf.KINDS                                                               # 사용자가 '블로그 추가' 에서 고르는 종류 — 네이버·Blogger·GitHub Pages(`blog_form.KINDS` 와 같은 순서)

# ---- 단계 표 ---------------------------------------------------------------------------------------------------------------------
STEP_KIND, STEP_KEY, STEP_LOGIN, STEP_ADDRESS, STEP_FILL, STEP_SAVE, STEP_DONE = "kind", "key", "login", "address", "fill", "save", "done"
STEPS = {"blogger": (STEP_KIND, STEP_KEY, STEP_LOGIN, STEP_ADDRESS, STEP_FILL, STEP_SAVE, STEP_DONE),
         "github": (STEP_KIND, STEP_ADDRESS, STEP_FILL, STEP_SAVE, STEP_DONE),
         "naver": (STEP_KIND, STEP_ADDRESS, STEP_FILL, STEP_SAVE, STEP_DONE)}          # 종류별 단계 목록 — 종류를 고르기 전에는 첫 단계(종류)만 보인다
SKIPPABLE = (STEP_KEY, STEP_LOGIN)                                             # 건너뛸 수 있는 단계(키가 이미 있음·이미 로그인) — 건너뛴 단계는 요약에 '이미 …' 로 보인다
STEP_STATES = ("done", "current", "todo", "skipped")                           # 뷰모델 `steps[].state`

# ---- 포트 이름(`WizardProvider` 의 메서드 이름과 같다) -----------------------------------------------------------------------------
PORT_REREAD, PORT_LOGIN, PORT_BLOGS, PORT_SAVE, PORT_CHECK = "reread_state", "login", "list_blogs", "save_blog", "check_blog"
PORTS = (PORT_REREAD, PORT_LOGIN, PORT_BLOGS, PORT_SAVE, PORT_CHECK)
LOCAL_PORTS = (PORT_REREAD, PORT_SAVE)                                         # 구글에 접속하지 않는 포트(이 PC 의 파일·보관소만 읽거나 쓴다). 접속하는 것은 `login`·`list_blogs`·`check_blog` 셋뿐이다. 키 저장은 포트가 아니라 API 카드 입력 창(기존 키 길)이 맡는다(확인 079)
WRITE_PORTS = (PORT_SAVE,)                                                     # 쓰는 포트 — 도는 중에는 취소·처음으로·나가기를 받지 않는다(`check_blog` 의 둘째 읽기도 쓰기다 — `WizardState.confirming`)
CANCELLABLE_PORTS = (PORT_REREAD, PORT_LOGIN, PORT_BLOGS, PORT_CHECK)          # 취소할 수 있는 포트(`check_blog` 는 첫 읽기만)

# ---- 누름(사람이 한 일) — `Press(이름, 값)`. 값은 이름마다 다르다 ----------------------------------------------------------------
PRESS_RESTART = "restart"                    # 같은 메뉴를 다시 눌렀다 — 처음(종류 고르기)으로. 값 없음. 일하는 중이면 취소를 알리고 받는다(쓰는 일은 제외)
PRESS_REREAD = "reread"                      # 값 없음 — 지금 상태를 다시 읽는다(화면을 다시 열었을 때·설정에서 돌아왔을 때). 일하는 중이 아닐 때 어느 단계에서든
PRESS_CHOOSE_KIND = "choose_kind"            # 값: 종류(`KINDS` 중 하나)
PRESS_BACK = "back"                          # 한 단계 앞으로(건너뛴 단계는 넘는다) — 값 없음
PRESS_REDO = "redo"                          # 끝낸 단계로 돌아가 다시 한다(그 뒤 단계의 풀어낸 값은 지운다) — 값: 단계 이름
PRESS_KEEP = "keep"                          # 값 없음 — 다시 하러 돌아온 키·로그인 단계를 '그대로 쓸게요' 로 넘긴다(이미 있는 키·로그인일 때만)
PRESS_CHOOSE_KEY_CARD = "choose_key_card"    # 값: 고른 API 카드의 슬롯(영문·한글) — 카드 고르기만 하고 키 값은 지나가지 않는다
PRESS_MAKE_KEY_CARD = "make_key_card"        # 값 없음 — 고를 카드가 없을 때 같은 API 카드 입력 창을 단계 안에서 연다(화면이 열고, 저장은 그 창의 '저장' 을 눌렀을 때만)
PRESS_LOGIN = "login"                        # 값: 브라우저 여는 함수(화면이 담아 준다) — 없으면 포트가 로그인 실패로 끝낸다
PRESS_EDIT_ADDRESS = "edit_address"          # 값: 주소 칸의 글(제출 전에도 상태에 담는다 — 해석·실패 표시는 제출 때만, 제출한 글과 달라지면 풀어낸 주소·목록 다시 시도를 거둔다, 결정 D-1161)
PRESS_SUBMIT_ADDRESS = "submit_address"      # 값: 붙여 넣은 글
PRESS_PICK_BLOG = "pick_blog"                # 값: `choices[].index`
PRESS_EDIT_NAME = "edit_name"                # 값: 이름 칸의 글(포트를 부르지 않는다 — 같은 글이면 상태가 안 바뀐다)
PRESS_EDIT_NUMBER = "edit_number"            # 값: 번호 글(Blogger 만 — 고급에서 고친다. 모양이 틀리면 `fields.number.error`)
PRESS_REGISTER = "register"                  # 값 없음 — 저장(Blogger 는 이어서 연결 확인)
PRESS_CONFIRM_BLOG = "confirm_blog"          # 값 없음 — 구글이 알려 준 블로그가 맞다(연결 확인의 둘째 읽기)
PRESS_RETRY = "retry"                        # 값 없음 — 방금 실패한(또는 취소한) 일을 한 번 더(요청은 지금 상태에서 다시 만든다)
PRESS_OTHER_ACCOUNT = "other_account"        # 값 없음 — 다른 구글 계정으로 로그인하려고 로그인 단계로
PRESS_LATER_CHECK = "later_check"            # 값 없음 — 저장은 됐고 연결 확인은 나중에(설정에서) 하기로 하고 끝낸다
PRESS_GO_WRITE = "go_write"                  # 값 없음 — 끝 화면의 '글 쓰러 가기'(`view["exit"] == "write"`)
PRESS_ADD_ANOTHER = "add_another"            # 값 없음 — 끝 화면의 '블로그 하나 더 추가'(처음으로)
PRESS_LEAVE = "leave"                        # 값 없음 — 흐름을 떠나 블로그 관리 목록으로(`view["exit"] == "blogs"`)
PRESS_CANCEL = "cancel"                      # 값 없음 — 도는 일(취소할 수 있는 것)에 취소를 알린다
PRESSES = (PRESS_RESTART, PRESS_REREAD, PRESS_CHOOSE_KIND, PRESS_BACK, PRESS_REDO, PRESS_KEEP, PRESS_CHOOSE_KEY_CARD, PRESS_MAKE_KEY_CARD, PRESS_LOGIN, PRESS_EDIT_ADDRESS, PRESS_SUBMIT_ADDRESS, PRESS_PICK_BLOG, PRESS_EDIT_NAME, PRESS_EDIT_NUMBER,
           PRESS_REGISTER, PRESS_CONFIRM_BLOG, PRESS_RETRY, PRESS_OTHER_ACCOUNT, PRESS_LATER_CHECK, PRESS_GO_WRITE, PRESS_ADD_ANOTHER, PRESS_LEAVE, PRESS_CANCEL)

# ---- 실패 이유(고정 이름표 — 문장은 `blog_wizard_text.py`) ---------------------------------------------------------------------------
LOGIN_REASONS = ("key_wrong", "denied", "timeout", "no_window", "busy", "scope", "other")
SAVE_FAILURES = ("conflict", "busy", "invalid", "disk", "io", "corrupt", "other", "taken")                  # 기존 `BlogFailure.kind` 와 같은 이름 + 이 상태 기계가 정하는 `taken`(그 사이 같은 자리에 다른 블로그가 들어왔다)
CHECK_FAILURES = ("auth", "not_found", "denied", "offline", "server", "other")
BRANCHES = ("found", "several", "none", "empty")                                                    # S4 의 네 갈래(없음 중 50개 초과는 `more` 표시로 문장만 달라진다)
EXITS = ("", "write", "blogs")                                                                       # 화면이 해야 할 이동 — 없음 · 글 쓰러 가기 · 블로그 관리 목록으로(처음으로는 상태가 직접 간다)
NOTES = {"key_ok": ("ok", "blogwiz_key_ok"), "key_card_open": ("info", "blogwiz_key_card_open"), "login_ok": ("ok", "blogwiz_login_ok"), "cancelled": ("info", "blogwiz_cancelled"), "kind_full": ("error", "blogwiz_kind_full"), "kind_off": ("error", "blogwiz_kind_off"),
         "store_down": ("error", "blogwiz_store_down"), "key_input_off": ("info", "blogwiz_key_input_off"), "back_key_missing": ("info", "blogwiz_back_key_missing"),
         "back_login_missing": ("info", "blogwiz_back_login_missing"), "saved_blogger": ("ok", "blogwiz_save_ok_blogger"), "saved": ("ok", "blogwiz_save_ok"), "checked": ("ok", "blogwiz_check_ok")}                                  # 한 번 보이는 알림 이름표 → (어조, 글자표 열쇠)
AUTH_LOST_CODES = ("BLOGGER_NOT_CONNECTED", "BLOGGER_AUTH_EXPIRED")                                   # 이 코드로 실패하면 로그인이 풀린 것이다
MAX_BLOGS = 50                                                                                       # 서비스의 목록 한도(`publish/blogger_blogs.MAX_BLOGS`)와 같다 — 더 있으면 '더 있음' 표시만 한다
NAME_SHOWN, FULL_SHOWN = 24, 80                                                                      # 목록 칩 이름의 보이는 길이·전체 이름의 길이(가린 뒤에 줄인다 — `BlogImportController` 와 같다)
TEXT_CAP = 2000                                                                                      # 주소 칸의 글을 상태에 담는 길이 한도(`safe_host.MAX_PASTE_CHARS` 와 같다)
NAME_CAP = 300                                                                                       # 이름 칸의 글을 상태에 담는 길이 한도
NUMBER_CAP = 40                                                                                      # 번호 칸의 글을 상태에 담는 길이 한도(규칙은 25자 — 넘는 글은 모양 오류로 보인다)
FAILURE_CAP = 200                                                                                    # 공급자가 준 쉬운 문장을 가린 뒤 담는 길이 한도(`app_state.clean_failure` 와 같다)


# ---- 포트 요청·결과 자료형 -----------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ReadStateRequest:
    kind: str = ""                                          # 고른 종류(없으면 빈 글 — 종류를 고르기 전의 읽기)
    slot: str = ""                                          # 알고 있는 슬롯(없으면 빈 글)


@dataclass(frozen=True)
class WizardWorld:
    """`reread_state` 가 돌려주는 지금 세상 — 이 PC 의 값만 읽은 것이다(접속 없음). 값(키·시크릿·토큰)은 없고 있는지 없는지만 담는다."""
    free: dict = field(default_factory=dict)                # 종류 → 비어 있는 슬롯(없으면 빈 글 — 더 추가할 자리가 없다)
    free_slots: frozenset = frozenset()                     # 비어 있는 슬롯 전부 — API 카드를 고르면 그 카드의 슬롯으로 옮길 수 있다(비어 있으면 `free` 의 첫 슬롯만 안다)
    keys: frozenset = frozenset()                           # 구글 블로그 연결 API 카드가 있는 슬롯들
    logins: frozenset = frozenset()                         # 구글에 로그인된 슬롯들
    refs: dict = field(default_factory=dict)                # 슬롯 → 저장된 '블로그 ID 또는 주소'(같은 블로그 두 번 등록을 막는 데 쓴다 — 저장된 블로그가 든 모든 슬롯이 있어야 한다)
    store_ok: bool = True                                   # 키 보관소를 열 수 있었나
    connect_open: bool = True                               # Blogger 로그인 스위치가 켜져 있나(`open_state.blogger_login`)
    input_open: bool = True                                 # Blogger 키 입력을 이 빌드가 받나(`open_state.blogger_input`) — 닫혀 있고 키가 없으면 키 단계에서 파일 고르기를 만들지 않는다
    version: str = ""                                       # 블로그 저장소의 판 — 저장할 때 되돌려 준다(다른 곳이 먼저 바꿨는지 보려고)
    sample: bool = False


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
class SaveBlogRequest:
    slot: str
    display_name: str = field(default="", repr=False)       # 사용자가 확인한 이름(한 줄로 다듬은 글 — 저장 규칙은 포트가 한 번 더 거른다)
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
    진짜 공급자(B 갈래의 어댑터)는 기존 공급자(`BloggerProvider`·`BlogsProvider`·키 등록)에 위임하고, 가짜(`blog_wizard_fake.FakeWizardProvider`)는 메모리에서만 일한다.
    `save_blog` 는 요청의 슬롯에 이미 다른 블로그가 들어 있으면 덮어쓰지 말고 `conflict` 로 끝내야 한다(이 상태 기계도 한 번 더 막지만 저장소가 마지막 심판이다)."""
    sample = False

    def reread_state(self, request, progress, cancelled):                  # → WizardWorld (이 PC 의 값만 읽는다 — 접속 없음)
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
    failure: object = field(default=None, repr=False)       # 포트가 낸 실패(`.code`·`.kind`·`.reason` 만 읽는다 — 서버가 보낸 글은 가린 뒤에만 쓴다)
    cancelled: bool = False
    generation: int = 0                                     # 할 일을 시작할 때의 세대 — 처음으로 돌아간 뒤에 닿은 낡은 결과는 버린다


@dataclass(frozen=True)
class Effect:
    port: str
    request: object
    generation: int = 0


@dataclass(frozen=True)
class WizardState:
    """상태 한 장(불변) — 화면은 이것을 직접 읽지 않고 `view_of` 의 뷰모델만 읽는다."""
    kind: str = ""                                          # 고른 종류(`KINDS`) — 아직이면 빈 글
    prev_kind: str = ""                                     # 종류 고르기로 돌아오기 직전의 종류 — 같은 종류를 다시 고르면 친 글을 남긴다
    step: str = STEP_KIND                                   # 지금 단계
    slot: str = ""                                          # 이 흐름이 쓰는 슬롯(종류를 고른 뒤 세상이 알려 준 빈 슬롯)
    world: object = None                                    # 마지막으로 읽은 `WizardWorld`
    generation: int = 0                                     # 처음으로 돌아갈 때마다 오른다 — 낡은 결과를 버리는 데 쓴다
    working: str = ""                                       # 도는 포트(없으면 빈 글)
    confirming: bool = False                                # 도는 일이 `check_blog` 의 둘째 읽기(쓰기)인가
    cancelling: bool = False                                # 취소를 알렸고 일감이 끝나기를 기다린다
    refresh: bool = False                                   # 저장 충돌 뒤의 새로 읽기 — 값만 갱신하고 실패 표시를 지키는 읽기
    failure: str = ""                                       # 지금 단계의 실패 이유표(`login:denied`·`address:no_dot`·`list:failed`·`save:conflict`·`check:auth`·`reread`) — 없으면 빈 글
    failure_text: str = field(default="", repr=False)       # 분류하지 않은 실패의 쉬운 문장(공급자가 준 문장을 가린 뒤 줄인 것)
    problem: object = field(default=None, repr=False)       # `address:` 실패의 `AddressProblem`
    retry_port: str = ""                                    # `retry` 가 다시 부를 포트(없으면 빈 글)
    retry_confirm: bool = False                             # `retry` 가 다시 부를 연결 확인이 둘째 읽기인가
    note: str = ""                                          # 한 번 보이는 알림 이름표(`NOTES`)
    forced: str = ""                                        # 사용자가 일부러 돌아온 단계(key·login) — 조건이 이미 채워져 있어도 거기 머문다
    other_account: bool = False                             # 다른 구글 계정으로 로그인하는 중
    return_to: str = ""                                     # 로그인을 마치면 돌아갈 단계(저장한 뒤 연결 확인이 '로그인 풀림' 이라고 했을 때만 `save`)
    acted: frozenset = frozenset()                          # 이 흐름에서 사용자가 실제로 마친 단계(key·login) — 나머지 건너뛴 단계는 '이미 …'
    address_text: str = field(default="", repr=False)       # 주소 칸에 사용자가 마지막으로 친 글(제출 전에도 `edit_address` 로 담고 뒤로 가도 남긴다)
    address: object = None                                  # 읽은 `Address`
    blogs: tuple = field(default=(), repr=False)            # 내 블로그 목록(`BlogChoice`, 50개까지)
    more: bool = False                                      # 50개를 넘는 블로그가 더 있다
    branch: str = ""                                        # S4 갈래(`BRANCHES`)
    matches: tuple = ()                                     # 주소와 같은 블로그의 `blogs` 위치들
    chosen: str = ""                                        # 고른 블로그의 식별(번호·`소유자/저장소`·아이디)
    source_name: str = field(default="", repr=False)        # 고른 블로그의 원래 이름(목록의 이름·저장소 이름·아이디)
    name: str = field(default="", repr=False)               # 저장할 이름 칸의 글
    name_edited: bool = False                               # 원래 이름과 다르게 고쳤다
    remembered: tuple = field(default=(), repr=False)       # (식별, 고친 이름) — 되돌아갔다 같은 블로그를 다시 고르면 되살린다
    ref: str = ""                                           # 저장할 '블로그 ID 또는 주소'(Blogger 번호·Pages 공개 주소·네이버 아이디)
    ref_error: str = ""                                     # 번호를 고쳤는데 모양이 틀리면 `number_invalid`
    check: object = field(default=None, repr=False)         # 연결 확인 첫 읽기의 `BlogInfo`
    saved: bool = False                                     # 블로그를 이 PC 에 저장했다
    checked: bool = False                                   # 연결 확인을 마쳤다
    exit: str = ""                                          # 화면이 해야 할 이동(`EXITS`)


def new_state():
    return WizardState()


class _Refused:
    """일감을 시작하지 못했을 때(같은 열쇠의 일감이 아직 돈다) 컨트롤러가 결과 대신 넣는 실패 — 코드·종류가 없어 '그 밖의 실패' 로 읽힌다."""
    code = ""
    kind = "other"
    reason = ""
    user_message = ""


REFUSED = _Refused()


# ---- 작은 도우미 ---------------------------------------------------------------------------------------------------------------------
def _order(state):
    return STEPS.get(state.kind, (STEP_KIND,))


def _index(state, step):
    order = _order(state)
    return order.index(step) if step in order else 0


def _as_tuple(value):
    try:
        return tuple(value)
    except TypeError:
        return ()


def kind_blocker(world, kind):
    """그 종류 칩이 꺼지는 이유의 글자표 열쇠 — 없으면 빈 글. 세상을 아직 못 읽었으면(None) 막지 않는다."""
    if world is None:
        return ""
    slot = world.free.get(kind, "")
    if not slot:
        return "blogwiz_kind_full"
    if kind == "blogger":
        if not world.connect_open:
            return "blogwiz_kind_off"
        if not world.store_ok:
            return "blogwiz_store_down"
        if not (world.keys & _free_slots(world, kind)) and not world.input_open:
            return "blogwiz_key_input_off"
    return ""


def _free_slots(world, kind="blogger"):
    """비어 있는 슬롯 전부 — 공급자가 전부 알려 주지 않았으면 종류별 첫 빈 슬롯만 안다."""
    if world is None:
        return frozenset()
    known = frozenset(slot for slot in (world.free_slots or ()) if slot in bf.KIND_SLOTS.get(kind, ()))
    first = world.free.get(kind, "")
    return known | ({first} if first else set())


def _choosable_cards(state):
    """키 단계에서 고를 수 있는 API 카드의 슬롯들(영문·한글 순서) — 카드가 있고 그 슬롯이 비어 있을 때만. 저장한 뒤에는 지금 슬롯의 카드만 고른다."""
    world = state.world
    if world is None or state.kind != "blogger":
        return ()
    free = _free_slots(world) | ({state.slot} if state.slot else set())
    return tuple(slot for slot in SLOT_NAMES if slot in world.keys and slot in free and (not state.saved or slot == state.slot))


def _key_blocked(state):
    """고를 카드도 없고 새 카드 입력도 닫혀 있어 키 단계에서 할 일이 없는가."""
    world = state.world
    return world is not None and not _choosable_cards(state) and not world.input_open


def _cancellable(state):
    return state.working in (PORT_REREAD, PORT_LOGIN, PORT_BLOGS) or (state.working == PORT_CHECK and not state.confirming)


SLOT_PRESSES = (PRESS_CHOOSE_KEY_CARD, PRESS_MAKE_KEY_CARD, PRESS_LOGIN, PRESS_SUBMIT_ADDRESS, PRESS_REGISTER, PRESS_CONFIRM_BLOG)      # 요청이 슬롯을 담는 누름 — 슬롯이 비어 있으면(상태 읽기가 실패·취소돼 자리를 아직 못 정했다) 받지 않는다


def _slot_missing(state):
    return bool(state.kind) and not state.slot and state.step != STEP_KIND


def _retryable(state):
    """`retry` 가 받는 상태 — 다시 부를 포트가 있고(슬롯이 필요한 포트는 슬롯도 있고)."""
    return bool(state.retry_port) and (state.retry_port == PORT_REREAD or bool(state.slot))


def _same_ref(kind, mine, theirs):
    if not isinstance(theirs, str) or not theirs:
        return False
    if kind == "blogger":
        return mine == theirs
    return mine.lower().rstrip("/") == theirs.lower().rstrip("/")


def _is_dup(state):
    """이미 저장된 **같은 종류** 블로그와 같은가(네이버 아이디가 숫자뿐이어도 Blogger 번호와 겹치지 않는다)."""
    world = state.world
    if not state.ref or world is None:
        return False
    return any(bf.KIND_KEY.get(slot) == state.kind and _same_ref(state.kind, state.ref, theirs) for slot, theirs in world.refs.items())


def _name_problem(state):
    name = bf.clean_line(state.name)
    problem = bf.problem_of(bf.SPEC["display_name"], name)
    return {"": "", "required": "blogwiz_fill_name_empty", "too_long": "blogwiz_fill_name_long"}.get(problem, "blogwiz_fill_name_markup")


def _ref_problem(state):
    if state.ref_error:
        return "blogwiz_number_invalid"
    if state.kind == "blogger":
        return "" if bf.BLOGGER_NUMBER.fullmatch(state.ref) else "blogwiz_number_invalid"
    if state.kind == "naver":
        return "" if bf.NAVER_ID.fullmatch(state.ref) else "blogwiz_save_invalid"
    return "" if not bf.ref_kind_problem("github", state.ref) and not bf.problem_of(bf.SPEC["blog_ref"], state.ref) else "blogwiz_save_invalid"


def register_blocker(state):
    """`register` 를 못 누르는 이유의 글자표 열쇠 — 누를 수 있으면 빈 글."""
    if state.step != STEP_FILL or not state.chosen or state.saved or state.world is None:
        return "blogwiz_save_invalid"
    if not state.slot:                                                          # 자리를 아직 못 정했다(상태 읽기가 실패·취소됐다) — 다시 읽어야 한다
        return "blogwiz_reread_failed"
    return _name_problem(state) or _ref_problem(state) or ("blogwiz_fill_dup" if _is_dup(state) else "")


def _pickable(state):
    """`pick_blog` 이 받는 `blogs` 위치들 — 여럿이면 주소와 같은 것들, 없으면 목록 전체, 찾았거나 비었으면 없음."""
    if state.step != STEP_FILL or state.saved:
        return ()
    if state.branch == "several":
        return state.matches
    if state.branch == "none":
        return tuple(range(len(state.blogs)))
    return ()


def _reset_derived(state):
    """풀어낸 값을 지운다 — 사용자가 친 글(`address_text`·`remembered`)은 남긴다."""
    return replace(state, address=None, problem=None, blogs=(), more=False, branch="", matches=(), chosen="", source_name="", name="", name_edited=False, ref="", ref_error="", check=None, checked=False,
                   failure="", failure_text="", retry_port="", retry_confirm=False, refresh=False)


def _reset_all(state):
    return WizardState(world=state.world, generation=state.generation)


def _code(failure):
    return str(getattr(failure, "code", "") or "")


def _login_reason(failure):
    reason = str(getattr(failure, "reason", "") or "")
    if reason in LOGIN_REASONS:
        return reason
    code = _code(failure)
    if code == "KEY_AUTH_FAILED":
        return "key_wrong"
    return "timeout" if code in ("NETWORK_TIMEOUT", "LOGIN_TIMEOUT") else "other"


def _save_class(failure):
    kind = str(getattr(failure, "kind", "") or "")
    if kind in SAVE_FAILURES and kind != "taken":
        return kind
    return {"STORE_CONFLICT": "conflict", "STORE_LOCKED": "busy", "DISK_FULL": "disk", "FILE_WRITE_FAILED": "io", "FILE_IN_USE": "io", "FILE_PATH_TOO_LONG": "io", "DATA_DIR_UNSAFE": "io",
            "STORE_CORRUPT": "corrupt", "SETTINGS_INVALID": "corrupt", "CONTENT_INVALID": "invalid"}.get(_code(failure), "other")


def _check_class(failure):
    code = _code(failure)
    if code in AUTH_LOST_CODES:
        return "auth"
    if code == "BLOGGER_PERMISSION_DENIED":
        return "denied"
    if code == "BLOGGER_NOT_FOUND":
        return "not_found"
    if code in ("NETWORK_OFFLINE", "NETWORK_TIMEOUT", "NET_TLS_FAILED"):
        return "offline"
    return "server" if code in ("BLOGGER_SERVER_ERROR", "NET_RESPONSE_INVALID") else "other"


def _safe_text(failure):
    """공급자가 준 쉬운 문장 — 비밀 모양을 가리고 줄인다(`text.display_text`, `app_state.clean_failure` 와 같다). 없으면 빈 글."""
    text = getattr(failure, "user_message", "")
    return display_text(text, FAILURE_CAP) if isinstance(text, str) and text else ""


# ---- 누름을 받을 수 있나 -----------------------------------------------------------------------------------------------------------
def _valid(state, press):
    name, value = press.name, press.value
    step, kind = state.step, state.kind
    if name in (PRESS_RESTART, PRESS_LEAVE, PRESS_REREAD):
        return True
    if name == PRESS_CANCEL:
        return False
    if name == PRESS_RETRY:                                                     # 종류를 고르기 전의 첫 읽기가 실패했어도(단계 '종류') 다시 시도는 받는다
        return _retryable(state)
    if name == PRESS_CHOOSE_KIND:
        return step == STEP_KIND and value in KINDS and not kind_blocker(state.world, value)
    if name in (PRESS_GO_WRITE, PRESS_ADD_ANOTHER):
        return step == STEP_DONE
    if kind not in STEPS:
        return False                                                            # 아래는 모두 종류를 고른 뒤의 누름이다
    if name in SLOT_PRESSES and not state.slot:
        return False
    order = STEPS[kind]
    if name == PRESS_BACK:
        return step in order and order.index(step) > 0 and step != STEP_DONE and not state.saved
    if name == PRESS_REDO:
        if value not in order or step not in order or step == STEP_DONE:
            return False
        if state.saved:                                                         # 저장한 뒤에는 연결 확인이 '로그인이 풀렸다' 고 했을 때 로그인으로만 돌아간다
            return value == STEP_LOGIN and state.failure == "check:auth" and kind == "blogger"
        return order.index(value) < order.index(step)
    if name == PRESS_KEEP:                                                      # 연결 확인이 '로그인이 풀렸다' 고 해서 온 로그인(`return_to`)에서는 '그대로 쓸게요' 가 없다 — 방금 그 로그인이 안 통했다
        world = state.world
        return (step in SKIPPABLE and state.forced == step and not state.return_to and world is not None
                and state.slot in (world.keys if step == STEP_KEY else world.logins))
    if name == PRESS_CHOOSE_KEY_CARD:
        return step == STEP_KEY and value in _choosable_cards(state)
    if name == PRESS_MAKE_KEY_CARD:
        return step == STEP_KEY and not _choosable_cards(state) and not _key_blocked(state)
    if name == PRESS_LOGIN:
        return step == STEP_LOGIN
    if name in (PRESS_EDIT_ADDRESS, PRESS_SUBMIT_ADDRESS):
        return step == STEP_ADDRESS and isinstance(value, str)
    if name == PRESS_PICK_BLOG:
        return type(value) is int and value in _pickable(state)
    if name == PRESS_EDIT_NAME:
        return step == STEP_FILL and bool(state.chosen) and not state.saved and isinstance(value, str)
    if name == PRESS_EDIT_NUMBER:
        return step == STEP_FILL and kind == "blogger" and bool(state.chosen) and not state.saved and isinstance(value, str)
    if name == PRESS_REGISTER:
        return register_blocker(state) == ""
    if name == PRESS_CONFIRM_BLOG:
        return step == STEP_SAVE and kind == "blogger" and state.saved and state.check is not None and not state.checked and not state.failure
    if name == PRESS_OTHER_ACCOUNT:
        return step == STEP_FILL and kind == "blogger" and state.branch in ("none", "empty") and not state.saved
    if name == PRESS_LATER_CHECK:
        return step == STEP_SAVE and kind == "blogger" and state.saved and not state.checked
    return False


def classify_press(state, press):
    """누름을 어떻게 다루나 — `unknown`(모르는 이름) · `busy`(일하는 중이라 받지 않는다) · `ignored`(지금 단계에서 받을 수 없다) · `ok`."""
    if not isinstance(press, Press) or press.name not in PRESSES:
        return "unknown"
    if state.working:
        if press.name == PRESS_CANCEL:
            return "ok" if _cancellable(state) and not state.cancelling else "busy"
        if press.name in (PRESS_RESTART, PRESS_LEAVE):
            return "ok" if _cancellable(state) else "busy"
        return "busy"
    return "ok" if _valid(state, press) else "ignored"


# ---- 한 걸음 -----------------------------------------------------------------------------------------------------------------------
def _begin(state, port, request, *, keep_note=False, refresh=False, **changes):
    """포트 하나를 부르려고 일하는 중으로 바꾼다 → `(새 상태, 할 일)`. `refresh` 는 저장 충돌 뒤의 새로 읽기(실패 표시를 지킨다)."""
    base = {"working": port, "confirming": port == PORT_CHECK and bool(getattr(request, "confirmed", False)), "cancelling": False}
    if refresh:
        base["refresh"] = True
    else:
        base.update(failure="", failure_text="", problem=None, retry_port="", retry_confirm=False)
        if not keep_note:
            base["note"] = ""
    new = replace(state, **base, **changes)
    return new, Effect(port, request, new.generation)


def _reread(state, **options):
    return _begin(state, PORT_REREAD, ReadStateRequest(state.kind, state.slot), **options)


def _choose_values(state, ident, source_name, ref, branch):
    name, edited = source_name, False
    if state.remembered and state.remembered[0] == ident:
        name, edited = state.remembered[1], True
    return replace(state, chosen=ident, source_name=source_name, name=name, name_edited=edited, ref=ref, ref_error="", branch=branch)


def _choose(state, index):
    blog = state.blogs[index]
    return _choose_values(state, blog.blog_id, bf.shown(bf.clean_line(blog.name), NAME_CAP), blog.blog_id, state.branch)      # 구글이 준 이름은 상태에 담기 전에 가린다(가리기가 먼저, 줄이기가 나중이다)


def _go_back_to(state, target):
    """앞 단계로 — 그 뒤 단계에서 풀어낸 값을 지우고(`채움` 으로 돌아올 때는 채움의 값을 남긴다) 상태를 다시 읽는다."""
    order = _order(state)
    index = order.index(target)
    acted = frozenset(step for step in state.acted if order.index(step) < index)
    cleared = dict(failure="", failure_text="", problem=None, retry_port="", retry_confirm=False, note="", exit="", forced=target if target in SKIPPABLE else "", other_account=False, return_to="", acted=acted)
    if target == STEP_FILL:                                                     # 저장에 실패해 돌아온다 — 채운 값은 그대로 둔다
        return _reread(replace(state, step=STEP_FILL, check=None, **cleared))
    new = replace(_reset_derived(state), step=target, **cleared)
    if target == STEP_KIND:
        new = replace(new, kind="", slot="", prev_kind=state.kind)
    return _reread(new)


def _fill_local(state):
    address = state.address
    if state.kind == "github":
        ref = sa.site_address(address.owner, address.repo)
        if not ref:
            return replace(state, failure="address:pages_shape", problem=AddressProblem("pages_shape")), None
        name = address.owner if address.repo.lower() == address.host else address.repo
        ident = f"{address.owner}/{address.repo}".lower()
    else:
        name, ref, ident = address.naver_id, address.naver_id, address.naver_id.lower()
    return _reread(replace(_choose_values(state, ident, bf.shown(name, NAME_CAP), ref, "found"), step=STEP_FILL), keep_note=True)


def _p_restart(state, press):
    return _begin(replace(_reset_all(state), generation=state.generation + 1), PORT_REREAD, ReadStateRequest("", ""))


def _p_leave(state, press):
    generation = state.generation + 1 if state.working else state.generation
    return replace(state, exit="blogs", generation=generation, working="", confirming=False, cancelling=False, refresh=False), None


def _p_reread(state, press):
    return _reread(state, keep_note=state.note == "key_card_open")               # 카드 입력 창에서 저장하고 돌아온 다시 읽기 — 안내를 이어 간다


def _p_choose_kind(state, press):
    kind = press.value
    if kind in (state.kind, state.prev_kind):                                   # 같은 종류를 다시 골랐다 — 친 글은 남긴다
        base = replace(state, kind=kind, prev_kind="", slot="", step=STEP_KIND)
    else:
        base = replace(_reset_all(state), kind=kind)
    return _begin(base, PORT_REREAD, ReadStateRequest(kind, ""))


def _p_back(state, press):
    order = _order(state)
    index = order.index(state.step) - 1
    while index > 0 and order[index] in SKIPPABLE and order[index] not in state.acted:
        index -= 1
    return _go_back_to(state, order[index])


def _p_redo(state, press):
    if state.saved:
        new = replace(state, step=STEP_LOGIN, forced=STEP_LOGIN, acted=frozenset(step for step in state.acted if step != STEP_LOGIN), return_to=STEP_SAVE, check=None, note="", failure="", failure_text="",
                      retry_port="", retry_confirm=False)
        return _reread(new)
    return _go_back_to(state, press.value)


def _p_keep(state, press):
    return _reread(replace(state, forced="", other_account=False, failure="", failure_text="", note=""))


def _p_choose_key_card(state, press):
    """API 카드를 골랐다 — 그 카드의 슬롯으로 옮기고 상태를 다시 읽는다(키 값은 지나가지 않는다)."""
    return _reread(replace(state, slot=press.value, acted=state.acted | {STEP_KEY}, forced="" if state.forced == STEP_KEY else state.forced,
                           failure="", failure_text="", problem=None, retry_port="", retry_confirm=False, note="key_ok"), keep_note=True)


def _p_make_key_card(state, press):
    """고를 카드가 없어 같은 API 카드 입력 창을 단계 안에서 연다 — 창을 여는 일은 화면이 하고, 저장이 끝나면 화면이 다시 읽기를 보낸다."""
    return replace(state, acted=state.acted | {STEP_KEY}, failure="", failure_text="", problem=None, retry_port="", retry_confirm=False, note="key_card_open"), None


def without_key_card_note(state):
    """카드 입력 창을 열지 못했을 때 화면이 부른다 — '입력 창을 열었어요' 안내만 거둔다(다른 안내는 그대로)."""
    return replace(state, note="") if state.note == "key_card_open" else state


def _p_login(state, press):
    return _begin(state, PORT_LOGIN, WizardLoginRequest(state.slot, press.value, state.other_account))


def _p_edit_address(state, press):
    """제출 전 주소 글도 상태에 담는다 — 해석·실패 표시·알림은 제출 때만 정한다(뒤로·다시 하기·화면 다시 그리기에 글이 남는다).

    다만 글이 제출한 글과 달라지면 그 글로 풀어낸 주소와 목록 다시 시도(`retry`)는 거둔다 — 목록 읽기가 실패한 뒤 주소를 고치고 `retry` 를 누르면 보이는 주소와 다른(옛 주소로 찾은) 블로그가 채워져 그대로 저장될 수 있기 때문이다(결정 D-1161 보완).
    실패 문장은 다음 제출까지 남고, 같은 글로 되돌려도 거둔 값은 되살리지 않는다(다시 제출해야 한다). 같은 글을 다시 보내는 편집(화면 다시 그리기 등)은 아무것도 거두지 않는다."""
    text = press.value[:TEXT_CAP]
    if text == state.address_text:
        return replace(state, address_text=text), None
    retry_port = "" if state.retry_port == PORT_BLOGS else state.retry_port   # 목록 다시 시도만 옛 주소에 묶여 있다 — 상태 다시 읽기(`reread`) 다시 시도는 주소와 무관해 남긴다
    return replace(state, address_text=text, address=None, retry_port=retry_port, retry_confirm=False if not retry_port else state.retry_confirm), None


def _p_submit_address(state, press):
    found = resolve(press.value, want=state.kind)                               # 긴 글은 여기서 거절된다(`too_long`) — 자르기 전의 글로 읽어야 잘린 조각이 다른 주소로 읽히지 않는다
    base = replace(_reset_derived(state), address_text=press.value[:TEXT_CAP], note="")
    if isinstance(found, AddressProblem):
        return replace(base, failure="address:" + found.code, problem=found), None
    base = replace(base, address=found)
    if state.kind == "blogger":
        return _begin(base, PORT_BLOGS, ListBlogsRequest(state.slot))
    return _fill_local(base)


def _p_pick_blog(state, press):
    return _choose(state, press.value), None


def _p_edit_name(state, press):
    text = press.value[:NAME_CAP]
    edited = bf.clean_line(text) != state.source_name
    if edited:
        remembered = (state.chosen, text)
    else:
        remembered = () if state.remembered and state.remembered[0] == state.chosen else state.remembered
    return replace(state, name=text, name_edited=edited, remembered=remembered), None


def _p_edit_number(state, press):
    ref = press.value.strip()[:NUMBER_CAP]
    return replace(state, ref=ref, ref_error="" if bf.BLOGGER_NUMBER.fullmatch(ref) else "number_invalid"), None


def _p_register(state, press):
    request = SaveBlogRequest(state.slot, bf.clean_line(state.name), state.ref, state.world.version)
    return _begin(replace(state, step=STEP_SAVE), PORT_SAVE, request)


def _p_confirm_blog(state, press):
    return _begin(state, PORT_CHECK, WizardCheckRequest(state.slot, True))


def _p_retry(state, press):
    port = state.retry_port
    if port == PORT_BLOGS:
        return _begin(state, PORT_BLOGS, ListBlogsRequest(state.slot))
    if port == PORT_SAVE:
        return _begin(state, PORT_SAVE, SaveBlogRequest(state.slot, bf.clean_line(state.name), state.ref, state.world.version if state.world is not None else ""))
    if port == PORT_CHECK:
        return _begin(state, PORT_CHECK, WizardCheckRequest(state.slot, state.retry_confirm))
    return _reread(state)


def _p_other_account(state, press):
    acted = frozenset(step for step in state.acted if step != STEP_LOGIN)
    return _reread(replace(_reset_derived(state), step=STEP_LOGIN, forced=STEP_LOGIN, other_account=True, acted=acted, return_to="", note=""))


def _p_later_check(state, press):
    return _reread(replace(state, step=STEP_DONE, checked=False, check=None, failure="", failure_text="", retry_port="", retry_confirm=False, note=""))


def _p_go_write(state, press):
    return replace(state, exit="write"), None


def _p_cancel(state, press):
    return replace(state, cancelling=True), None


PRESS_HANDLERS = {PRESS_RESTART: _p_restart, PRESS_REREAD: _p_reread, PRESS_CHOOSE_KIND: _p_choose_kind, PRESS_BACK: _p_back, PRESS_REDO: _p_redo, PRESS_KEEP: _p_keep, PRESS_CHOOSE_KEY_CARD: _p_choose_key_card, PRESS_MAKE_KEY_CARD: _p_make_key_card,
                  PRESS_LOGIN: _p_login, PRESS_EDIT_ADDRESS: _p_edit_address, PRESS_SUBMIT_ADDRESS: _p_submit_address, PRESS_PICK_BLOG: _p_pick_blog, PRESS_EDIT_NAME: _p_edit_name, PRESS_EDIT_NUMBER: _p_edit_number,
                  PRESS_REGISTER: _p_register, PRESS_CONFIRM_BLOG: _p_confirm_blog, PRESS_RETRY: _p_retry, PRESS_OTHER_ACCOUNT: _p_other_account, PRESS_LATER_CHECK: _p_later_check,
                  PRESS_GO_WRITE: _p_go_write, PRESS_ADD_ANOTHER: _p_restart, PRESS_LEAVE: _p_leave, PRESS_CANCEL: _p_cancel}


# ---- 결과를 받는다 -----------------------------------------------------------------------------------------------------------------
def _to_kind(state, note):
    """종류 고르기로 되돌린다(자리가 없다·스위치가 닫혔다·보관소를 열 수 없다) — 세상 값은 남기고 나머지는 지운다."""
    return replace(_reset_all(state), note=note)


def _settle_refresh(base, world):
    """저장이 어긋난 뒤의 새로 읽기 — 판 번호만 새로 받는다. 그 사이 같은 자리에 **다른 블로그**가 들어왔으면 덮어쓰지 않고 자리를 비워 둔다(다시 읽을 때 새로 정한다)."""
    other = world.refs.get(base.slot) if base.slot else None
    if isinstance(other, str) and other and not _same_ref(base.kind, base.ref, other):
        return replace(base, refresh=False, slot="", failure="save:taken", failure_text="", retry_port="", retry_confirm=False)
    return replace(base, refresh=False)


def _settle(state, world):
    """상태를 다시 읽은 결과를 받아 지금 서야 할 단계를 정한다 — 이 함수는 새 할 일을 만들지 않는다."""
    base = replace(state, world=world, working="", confirming=False, cancelling=False)
    if state.refresh:
        return _settle_refresh(base, world)
    kind = base.kind
    if not kind:
        return replace(base, step=STEP_KIND, failure="", failure_text="", problem=None, retry_port="", retry_confirm=False)
    if base.saved:                                                              # 저장한 뒤에는 앞 단계 조건을 다시 따지지 않는다 — 세상 값만 새로 받는다
        if not base.forced:
            if base.return_to == STEP_SAVE:                                      # 로그인이 풀려 다녀왔다 — 연결 확인을 다시 할 수 있게 한다
                return replace(base, step=STEP_SAVE, return_to="", failure="", failure_text="", problem=None, retry_port=PORT_CHECK, retry_confirm=False, check=None, note="login_ok")
            return base
        slot = base.slot
    else:
        slot = base.slot if base.slot in _free_slots(world, kind) else world.free.get(kind, "")      # 고른 API 카드의 슬롯이 비어 있으면 그 자리를 지킨다
        if not slot:
            return _to_kind(base, "kind_full")
        if base.slot and slot != base.slot:                                      # 쓰던 자리가 그 사이 찼다 — 새 자리로 주소 단계부터 다시 한다(자리마다 키·로그인이 다르다)
            first = min(_index(base, base.step), _index(base, STEP_ADDRESS))
            base = replace(_reset_derived(base), step=_order(base)[first])
    if kind == "blogger" and not world.connect_open:
        return _to_kind(base, "kind_off")
    if kind == "blogger" and not world.store_ok:
        return _to_kind(base, "store_down")
    base = replace(base, slot=slot, failure="", failure_text="", retry_port="", retry_confirm=False, problem=None)
    if base.note == "key_card_open" and slot in world.keys:                      # 단계 안에서 만든 카드가 저장돼 돌아왔다
        base = replace(base, note="key_ok", acted=base.acted | {STEP_KEY})
    order = STEPS[kind]
    current = base.step if base.step in order else STEP_KIND
    need = ""
    if kind == "blogger":
        if base.forced == STEP_KEY or slot not in world.keys:
            need = STEP_KEY
        elif base.forced == STEP_LOGIN or slot not in world.logins:
            need = STEP_LOGIN
    if need:
        if order.index(current) > order.index(need):                            # 앞 조건이 사라졌다 — 거기로 돌려보낸다
            acted = frozenset(step for step in base.acted if order.index(step) < order.index(need))
            note = "" if base.forced == need else ("back_key_missing" if need == STEP_KEY else "back_login_missing")
            if base.saved:                                                      # 저장한 블로그의 번호·자리는 그대로 둔다(로그인을 마치면 연결 확인이 그 번호로 이어진다)
                base = replace(base, acted=acted, note=note, check=None, failure="", failure_text="", problem=None, retry_port="", retry_confirm=False)
            else:
                base = replace(_reset_derived(base), acted=acted, note=note)
        if need == STEP_KEY and _key_blocked(replace(base, slot=slot)):
            base = replace(base, note="key_input_off")
        return replace(base, step=need)
    if current in (STEP_KIND, STEP_KEY, STEP_LOGIN):
        return replace(base, step=STEP_ADDRESS)
    return base


def _fill_from_list(state, value):
    blogs = tuple(item for item in _as_tuple(getattr(value, "blogs", ())) if isinstance(item, BlogChoice) and isinstance(item.blog_id, str) and bf.BLOGGER_NUMBER.fullmatch(item.blog_id))
    more = bool(getattr(value, "more", False)) or len(blogs) > MAX_BLOGS
    blogs = blogs[:MAX_BLOGS]
    address = state.address
    if address.kind == KIND_BLOGGER_ADMIN:
        matches = tuple(index for index, item in enumerate(blogs) if item.blog_id == address.number)
    else:
        matches = tuple(index for index, item in enumerate(blogs) if isinstance(item.url, str) and same_blog_host(address, item.url))
    branch = "empty" if not blogs else "found" if len(matches) == 1 else "several" if matches else "none"
    new = replace(state, working="", blogs=blogs, more=more, matches=matches, branch=branch, step=STEP_FILL, chosen="", source_name="", name="", name_edited=False, ref="", ref_error="")
    if branch == "found":
        new = _choose(new, matches[0])
    return _reread(new, keep_note=True)


def _on_failure(state, port, failure):
    base = replace(state, working="", confirming=False, cancelling=False, refresh=False)
    if port == PORT_REREAD:
        if state.refresh:
            return base, None                                                   # 충돌 뒤 새로 읽기가 실패했다 — 저장 실패 표시를 그대로 둔다
        return replace(base, failure="reread", failure_text=_safe_text(failure), retry_port=PORT_REREAD), None
    if port == PORT_LOGIN:
        return replace(base, failure="login:" + _login_reason(failure)), None
    if port == PORT_BLOGS:
        if _code(failure) in AUTH_LOST_CODES and STEP_LOGIN in _order(base):    # 목록을 읽으려는데 로그인이 풀려 있다 — 로그인 단계로 돌려보낸다
            acted = frozenset(step for step in base.acted if step != STEP_LOGIN)
            lost = replace(_reset_derived(base), step=STEP_LOGIN, forced=STEP_LOGIN, acted=acted, note="back_login_missing")
            return _reread(lost, keep_note=True)
        return replace(base, failure="list:failed", failure_text=_safe_text(failure), retry_port=PORT_BLOGS), None
    if port == PORT_SAVE:
        kind = _save_class(failure)
        new = replace(base, failure="save:" + kind, retry_port="" if kind in ("invalid", "corrupt") else PORT_SAVE)
        return _reread(new, refresh=True) if kind == "conflict" else (new, None)
    return replace(base, failure="check:" + _check_class(failure), retry_port=PORT_CHECK, retry_confirm=state.confirming), None


def _bad_value(state, port):
    return _on_failure(state, port, REFUSED)


def _on_value(state, port, value):
    if port == PORT_REREAD:
        return (_settle(state, value), None) if isinstance(value, WizardWorld) else _bad_value(state, port)
    if port == PORT_LOGIN:
        kind = getattr(value, "kind", "")
        if kind == "ok":
            new = replace(state, working="", acted=state.acted | {STEP_LOGIN}, forced="" if state.forced == STEP_LOGIN else state.forced, other_account=False, failure="", note="login_ok")
            return _reread(new, keep_note=True)
        reason = getattr(value, "reason", "")
        return replace(state, working="", failure="login:" + (reason if reason in LOGIN_REASONS else "other")), None
    if port == PORT_BLOGS:
        if not isinstance(value, BlogList) or value.slot != state.slot:
            return _bad_value(state, port)
        return _fill_from_list(state, value)
    if port == PORT_SAVE:
        if not isinstance(value, SaveResult) or value.kind not in ("saved", "unchanged") or state.world is None:
            return _bad_value(state, port)
        refs = dict(state.world.refs)
        refs[state.slot] = state.ref
        world = replace(state.world, refs=refs, version=value.version or state.world.version)
        new = replace(state, working="", world=world, saved=True, failure="", note="saved_blogger" if state.kind == "blogger" else "saved")
        if state.kind == "blogger":
            return _begin(new, PORT_CHECK, WizardCheckRequest(state.slot, False), keep_note=True)
        return _reread(replace(new, step=STEP_DONE), keep_note=True)
    if not isinstance(value, BlogInfo):
        return _bad_value(state, port)
    if state.confirming:                                                        # 둘째 읽기 — 맞다고 확정했다
        return _reread(replace(state, working="", confirming=False, checked=True, check=value, step=STEP_DONE, failure="", note="checked"), keep_note=True)
    if value.blog_id and value.blog_id != state.ref:                            # 저장한 번호와 다른 블로그를 알려 줬다 — 확인 상자를 만들지 않는다
        return replace(state, working="", failure="check:not_found", retry_port=PORT_CHECK, retry_confirm=False), None
    return replace(state, working="", check=value, failure="", note=""), None


def _after_cancel(state):
    port = state.working
    if state.refresh:                                                           # 저장 충돌 뒤의 새로 읽기를 취소했다 — 저장 실패 표시와 '다시 시도' 는 그대로 둔다
        return replace(state, working="", confirming=False, cancelling=False, refresh=False)
    new = replace(state, working="", confirming=False, cancelling=False, note="cancelled", failure="", failure_text="", problem=None, retry_port="", retry_confirm=False)
    if port == PORT_BLOGS:
        return replace(new, address=None)                                        # 목록을 읽다 말았다 — 읽은 주소만 버리고 친 글은 남긴다
    if port == PORT_CHECK:
        return replace(new, retry_port=PORT_CHECK)                               # 저장은 됐다 — 연결 확인을 다시 할 수 있게 한다
    if port == PORT_REREAD:
        if new.step == STEP_KIND and new.kind:
            return replace(new, kind="", slot="")                                # 종류를 고르다 취소했다 — 종류 칩으로
        return replace(new, retry_port=PORT_REREAD)
    return new


def _on_result(state, result):
    if not state.working or result.generation != state.generation or result.port != state.working:
        return state, None                                                      # 낡은 결과·뜻밖의 결과 — 아무것도 바꾸지 않는다
    if state.cancelling or result.cancelled:
        return _after_cancel(state), None
    if result.failure is not None:
        return _on_failure(state, result.port, result.failure)
    return _on_value(state, result.port, result.value)


def reduce(state, event):
    """한 걸음 — `(새 상태, 할 일 또는 None)`. 받을 수 없는 누름·낡은 결과·모르는 사건은 상태를 그대로 돌려준다."""
    if isinstance(event, Press):
        if classify_press(state, event) != "ok":
            return state, None
        return PRESS_HANDLERS[event.name](state, event)
    if isinstance(event, Result):
        return _on_result(state, event)
    return state, None


def stuck_recovery(state):
    """`reduce` 가 예외를 냈을 때(있어서는 안 된다 — 시험이 무작위 사건으로 못박는다) 컨트롤러가 '영원히 일하는 중' 에 빠지지 않게 하는 마지막 안전판 — 일하는 중을 풀고 '다시 시도' 를 준다."""
    return replace(state, working="", confirming=False, cancelling=False, refresh=False, failure="reread", failure_text="", retry_port=PORT_REREAD)


# ---- 뷰모델 -------------------------------------------------------------------------------------------------------------------------
WORKING_KEYS = {PORT_REREAD: "blogwiz_working_reread", PORT_LOGIN: "blogwiz_working_login", PORT_BLOGS: "blogwiz_working_blogs", PORT_SAVE: "blogwiz_working_save",
                PORT_CHECK: "blogwiz_working_check"}
STYLES = ("primary", "secondary", "chip", "link")
NEEDS = ("", "api_card", "open_url", "text")                                   # 누름이 화면에서 받아 와야 하는 값 — 없음 · API 카드 입력 창 열기 · 브라우저 여는 함수 · 글


def blank_view():
    """뷰모델의 칸 이름 전체(빈 값) — 화면이 어떤 상태에서도 같은 칸을 읽을 수 있게 한다. 칸의 뜻은 `uxreg/a/handoffs.md` 의 표."""
    return {"version": 1, "kind": "", "steps": [], "current": STEP_KIND, "headline": "", "working": "", "working_text": "", "notice": None,
            "fields": {"address": {"text": "", "label": "", "placeholder": "", "visible": False}, "name": {"text": "", "label": "", "visible": False, "editable": False, "error": ""},
                       "number": {"text": "", "label": "", "help": "", "visible": False, "editable": False, "error": ""}},
            "choices": [], "choices_title": "", "confirm": None, "done": None, "actions": [], "exit": ""}


def _act(press, text_key, *, value=None, needs="", style="secondary", enabled=True, why_key="", text=None):
    shown = text if text is not None else T[text_key]
    return {"id": press, "value": value, "text": shown, "a11y": shown, "enabled": enabled, "style": style, "why": T[why_key] if why_key else "", "needs": needs}


def _chips(state):
    out = []
    for kind in KINDS:
        blocker = kind_blocker(state.world, kind)
        out.append({"id": PRESS_CHOOSE_KIND, "value": kind, "text": T["blogwiz_kind_" + kind], "a11y": T["blogwiz_kind_" + kind + "_a11y"], "enabled": not blocker, "style": "chip", "why": T[blocker] if blocker else "", "needs": ""})
    if not any(item["enabled"] for item in out):
        out.append(_act(PRESS_LEAVE, "blogwiz_act_leave", style="primary"))
    return out


def _failure_text(state):
    kind, _colon, detail = state.failure.partition(":")
    if kind == "address":
        return state.problem.text if isinstance(state.problem, AddressProblem) else T["blogaddr_problem_bad_host"]
    if kind == "login":
        return T["blogwiz_login_" + detail]
    if kind == "list":
        return state.failure_text or T["blogwiz_list_failed"]
    if kind == "save":
        return T["blogwiz_save_" + detail]
    if kind == "check":
        return T["blogwiz_check_" + detail]
    return state.failure_text or T["blogwiz_reread_failed"]


def _fill_notice(state):
    """S4 의 알림 — 같은 블로그 두 번 > 갈래 문장. 주소를 고쳐 읽은 일(`notices`)은 뒤에 덧붙인다."""
    parts, tone = [], "info"
    if state.chosen and _is_dup(state):
        parts, tone = [T["blogwiz_fill_dup"]], "error"
    elif state.kind != "blogger":
        parts = [T["blogwiz_fill_" + state.kind]]
    elif state.branch == "found" and state.chosen:
        parts, tone = [T["blogwiz_fill_found"]], "ok"
    elif state.branch == "several" and not state.chosen:
        parts = [T["blogwiz_fill_several"].format(n=len(state.matches))]
        if state.more:
            parts.append(T["blogwiz_fill_more"].format(n=len(state.blogs)))
    elif state.branch == "none" and not state.chosen:
        parts = [T["blogwiz_fill_none_more"].format(n=len(state.blogs)) if state.more else T["blogwiz_fill_none"]]
    elif state.branch == "empty":
        parts = [T["blogwiz_fill_empty"]]
    if parts and state.address is not None:
        parts.extend(state.address.notice_texts)
    return {"tone": tone, "text": " ".join(parts)} if parts else None


def _notice(state):
    # 키 입력이 닫혀 막힌 경우(종류 단계 칩·키 단계 알림)에는 설정으로 가는 이동 단추를 함께 준다(D1-3) — 이동은 셸 몫이라 누름(press)은 늘지 않는다
    go_settings = {"id": "go_settings", "text": T["blogwiz_act_go_settings"], "a11y": T["blogwiz_act_go_settings"]}
    if state.failure:
        return {"tone": "error", "text": _failure_text(state), "action": None}
    if state.step == STEP_FILL and not state.working:
        found = _fill_notice(state)
        if found is not None:
            return {**found, "action": None}
    if state.note in NOTES:
        tone, key = NOTES[state.note]
        return {"tone": tone, "text": T[key], "action": go_settings if state.note == "key_input_off" else None}
    if state.step == STEP_KIND and kind_blocker(state.world, "blogger") == "blogwiz_key_input_off":
        return {"tone": "warning", "text": T["blogwiz_key_input_off_notice"], "action": go_settings}          # 칩 아래 이유 문장과 겹치지 않게 짧게
    if state.step == STEP_ADDRESS and state.address is not None and state.address.notices:
        return {"tone": "info", "text": " ".join(state.address.notice_texts), "action": None}
    return None


def _address_label(address):
    if address is None:
        return ""
    if address.kind == KIND_BLOGGER_ADMIN:
        return "blogger.com"
    if address.kind == "naver":
        return f"{address.host}/{address.naver_id}"
    if address.kind == "pages" and address.repo.lower() != address.host:
        return f"{address.host}/{address.repo}"
    return address.host


def _summary(state, step):
    if step == STEP_KIND:
        return T["blogwiz_sum_kind"].format(kind=T["blogwiz_kind_" + state.kind]) if state.kind else ""
    if step == STEP_KEY:
        return T["blogwiz_sum_key"] if step in state.acted else T["blogwiz_sum_key_skipped"]
    if step == STEP_LOGIN:
        return T["blogwiz_sum_login"] if step in state.acted else T["blogwiz_sum_login_skipped"]
    if step == STEP_ADDRESS:
        return T["blogwiz_sum_address"].format(host=bf.shown(_address_label(state.address), FULL_SHOWN) or bf.shown(state.address_text, NAME_SHOWN))
    if step == STEP_FILL:
        return T["blogwiz_sum_fill"].format(name=bf.shown(state.name, NAME_SHOWN))
    if step == STEP_SAVE:
        return T["blogwiz_sum_save_checked"] if state.checked else T["blogwiz_sum_save"]
    return ""


def _steps_view(state):
    order = _order(state)
    current = _index(state, state.step)
    out = []
    for position, step in enumerate(order):
        if position < current:
            status = "skipped" if step in SKIPPABLE and step not in state.acted else "done"
        else:
            status = "current" if position == current else "todo"
        title_key = "blogwiz_step_save_blogger" if step == STEP_SAVE and state.kind == "blogger" else "blogwiz_step_" + step
        out.append({"id": step, "number": position + 1, "title": T[title_key], "state": status, "summary": _summary(state, step) if status in ("done", "skipped") else "",
                    "can_redo": status in ("done", "skipped") and not state.working and not state.saved and step != STEP_DONE})
    return out


def _choices_view(state):
    if state.step != STEP_FILL or state.working:
        return []
    out = []
    for index in _pickable(state):
        blog = state.blogs[index]
        text = blog.name if isinstance(blog.name, str) else ""
        name, full = bf.shown(text, NAME_SHOWN), bf.shown(text, FULL_SHOWN)
        label = name or T["blogwiz_fill_unnamed"]
        out.append({"index": index, "text": label, "full": full if full and full != name else "", "a11y": T["blogwiz_choice_a11y"].format(name=full or label, blog_id=blog.blog_id), "chosen": state.chosen == blog.blog_id})
    return out


def _retry_action(state, *, style="secondary"):
    key = "blogwiz_act_check" if state.retry_port == PORT_CHECK and not state.failure else "blogwiz_act_retry"
    return _act(PRESS_RETRY, key, style=style)


def _actions(state):
    step, kind = state.step, state.kind
    if state.working:
        return [_act(PRESS_CANCEL, "blogwiz_act_cancel", style="link")] if _cancellable(state) and not state.cancelling else []
    out = []
    if step == STEP_KIND:
        out = _chips(state)
    elif step == STEP_KEY:
        cards = _choosable_cards(state)
        for slot in cards:                                                                                 # 카드 고르기만 한다 — 값 입력은 단계에 없다
            out.append(_act(PRESS_CHOOSE_KEY_CARD, "blogwiz_act_choose_key_card", value=slot, style="primary",
                            text=T["blogwiz_act_choose_key_card"].format(alias=SLOT_NAMES[slot])))
        if not cards and not _key_blocked(state):                                                          # 고를 카드가 없으면 같은 API 카드 입력 창을 단계 안에서 연다
            out.append(_act(PRESS_MAKE_KEY_CARD, "blogwiz_act_make_key_card", needs="api_card", style="primary"))
        out.append(_act(PRESS_BACK if not state.saved else PRESS_RESTART, "blogwiz_act_back" if not state.saved else "blogwiz_act_restart"))      # 저장한 뒤에는 '뒤로' 가 없다(저장은 되돌리지 않는다)
        if _key_blocked(state) and not state.saved:
            out.append(_act(PRESS_RESTART, "blogwiz_act_restart"))
    elif step == STEP_LOGIN:
        key_wrong = state.failure == "login:key_wrong" and not state.saved                  # 같은 키로 다시 로그인해도 같은 일이 되풀이된다 — 키 다시 고르기가 첫째 길이다
        if key_wrong:
            out.append(_act(PRESS_REDO, "blogwiz_act_pick_key_again_card", value=STEP_KEY, style="primary"))
        out.append(_act(PRESS_LOGIN, "blogwiz_act_login_again" if state.failure.startswith("login:") else "blogwiz_act_login", needs="open_url", style="secondary" if key_wrong else "primary"))
        if _valid(state, Press(PRESS_KEEP)):
            out.append(_act(PRESS_KEEP, "blogwiz_act_keep"))
        out.append(_act(PRESS_BACK if not state.saved else PRESS_RESTART, "blogwiz_act_back" if not state.saved else "blogwiz_act_restart"))
    elif step == STEP_ADDRESS:
        out.append(_act(PRESS_SUBMIT_ADDRESS, "blogwiz_act_submit_address", needs="text", style="primary"))
        out.append(_act(PRESS_BACK, "blogwiz_act_back"))
    elif step == STEP_FILL:
        if state.chosen:
            blocker = register_blocker(state)
            out.append(_act(PRESS_REGISTER, "blogwiz_act_register", style="primary", enabled=not blocker, why_key=blocker))
        out.append(_act(PRESS_BACK, "blogwiz_act_back"))
        if kind == "blogger" and state.branch in ("none", "empty"):
            out.append(_act(PRESS_OTHER_ACCOUNT, "blogwiz_act_other_account", style="primary" if state.branch == "empty" else "link"))
    elif step == STEP_SAVE:
        if not state.saved:
            if _retryable(state):
                out.append(_retry_action(state, style="primary"))
            out.append(_act(PRESS_BACK, "blogwiz_act_back"))
        else:
            if state.failure == "check:auth":                                              # 로그인이 풀렸다 — 다시 로그인이 첫째 길이고 같은 확인을 다시 해 보는 것은 보조다
                out.append(_act(PRESS_REDO, "blogwiz_act_login_again", value=STEP_LOGIN, style="primary"))
                out.append(_retry_action(state))
            elif state.check is not None and not state.failure:
                out.append(_act(PRESS_CONFIRM_BLOG, "blogwiz_act_confirm_blog", style="primary"))
            elif _retryable(state):
                out.append(_retry_action(state, style="primary"))
            out.append(_act(PRESS_LATER_CHECK, "blogwiz_act_later_check", style="link"))
    elif step == STEP_DONE:
        out = [_act(PRESS_GO_WRITE, "blogwiz_act_go_write", style="primary"), _act(PRESS_ADD_ANOTHER, "blogwiz_act_add_another")]
    if _retryable(state) and not any(item["id"] == PRESS_RETRY for item in out):
        out.append(_retry_action(state))
    if _slot_missing(state):                                                               # 자리를 아직 못 정했다 — 슬롯이 필요한 단추는 꺼 두고 이유를 보인다(다시 시도·뒤로·처음부터 다시는 그대로)
        for item in out:
            if item["id"] in SLOT_PRESSES and item["enabled"]:
                item["enabled"], item["why"] = False, T["blogwiz_reread_failed"]
    return out


def view_of(state):
    """상태 → 뷰모델 사전. 모든 글은 `T` 에서 온다(사용자 글은 가린 뒤 줄인 것뿐). 어느 상태에서도 `blank_view()` 와 같은 칸을 가진다."""
    view = blank_view()
    step, kind = state.step, state.kind
    view["kind"], view["current"], view["exit"] = kind, step, state.exit
    view["steps"] = _steps_view(state)
    why = ("check" if state.saved else "save_blogger") if step == STEP_SAVE and kind == "blogger" else step           # 저장한 뒤의 Blogger 저장 단계는 '연결 확인만 남았다' 는 한 줄이다
    view["headline"] = T["blogwiz_why_" + why]
    if state.working:
        view["working"] = state.working
        view["working_text"] = T["blogwiz_working_cancel"] if state.cancelling else T[WORKING_KEYS[state.working]]
    else:
        view["notice"] = _notice(state)
    fields = view["fields"]
    if step == STEP_ADDRESS:
        fields["address"] = {"text": state.address_text, "label": T["blogwiz_address_label"], "placeholder": T["blogwiz_address_placeholder"], "visible": True}
    if step == STEP_FILL and state.chosen:
        problem = _name_problem(state)
        editable = not state.saved and not state.working
        fields["name"] = {"text": state.name, "label": T["blogwiz_name_label"], "visible": True, "editable": editable, "error": T[problem] if problem else ""}
        if kind == "blogger":
            fields["number"] = {"text": state.ref, "label": T["blogwiz_number_label"], "help": T["blogwiz_number_help"], "visible": True, "editable": editable,
                                "error": T["blogwiz_number_invalid"] if state.ref_error else ""}
    view["choices"] = _choices_view(state)
    if view["choices"]:
        view["choices_title"] = T["blogwiz_fill_list_title"]
    if step == STEP_SAVE and state.check is not None and not state.checked and not state.working and not state.failure:
        info = state.check
        view["confirm"] = {"title": T["blogwiz_check_title"], "name": bf.shown(getattr(info, "name", ""), NAME_SHOWN), "url": bf.shown(getattr(info, "url", ""), FULL_SHOWN), "text": T["blogwiz_check_desc"]}
    if step == STEP_DONE:
        view["done"] = {"title": T["blogwiz_done_title"], "text": T["blogwiz_done_text"] if state.checked or kind != "blogger" else T["blogwiz_done_text_unchecked"], "checked": bool(state.checked)}
    view["actions"] = _actions(state)
    return view


__all__ = ["AUTH_LOST_CODES", "BRANCHES", "CANCELLABLE_PORTS", "CHECK_FAILURES", "EXITS", "Effect", "KINDS", "LOCAL_PORTS", "LOGIN_REASONS", "LoginResult", "NEEDS", "NOTES",
           "PORTS", "PORT_BLOGS", "PORT_CHECK", "PORT_LOGIN", "PORT_REREAD", "PORT_SAVE", "PRESSES", "PRESS_ADD_ANOTHER", "PRESS_BACK", "PRESS_CANCEL", "PRESS_CHOOSE_KEY_CARD", "PRESS_CHOOSE_KIND", "PRESS_CONFIRM_BLOG",
           "PRESS_EDIT_ADDRESS", "PRESS_EDIT_NAME", "PRESS_EDIT_NUMBER", "PRESS_GO_WRITE", "PRESS_KEEP", "PRESS_LATER_CHECK", "PRESS_LEAVE", "PRESS_LOGIN", "PRESS_MAKE_KEY_CARD", "PRESS_OTHER_ACCOUNT", "PRESS_PICK_BLOG",
           "PRESS_REDO", "PRESS_REGISTER", "PRESS_REREAD", "PRESS_RESTART", "PRESS_RETRY", "PRESS_SUBMIT_ADDRESS", "Press", "REFUSED", "ReadStateRequest", "Result", "SAVE_FAILURES", "SKIPPABLE", "STEPS",
           "STEP_ADDRESS", "STEP_DONE", "STEP_FILL", "STEP_KEY", "STEP_KIND", "STEP_LOGIN", "STEP_SAVE", "STEP_STATES", "STYLES", "SaveBlogRequest", "SaveResult", "WRITE_PORTS", "WizardCheckRequest",
           "WizardLoginRequest", "WizardProvider", "WizardState", "WizardWorld", "blank_view", "classify_press", "kind_blocker", "new_state", "reduce", "register_blocker", "stuck_recovery", "view_of",
           "without_key_card_note"]
