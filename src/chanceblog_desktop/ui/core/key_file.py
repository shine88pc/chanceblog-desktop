"""구글에서 받은 '데스크톱 앱' 클라이언트 JSON 파일로 Blogger 키 칸(클라이언트 ID·클라이언트 시크릿)을 채우는 순수 부품 — INPUTS-2 A(운영자 확인 073 ①, 설계 `docs/UI_INPUTS.md` 2절·4-1절, 결정 D-1120·D-1121).

운영자가 구글 클라우드에서 내려받은 JSON 파일을 **직접 고르면** 그 파일 하나만 읽어 두 값을 칸에 채운다. 이 파일은 화면 도구(PySide6)·서비스 층·키 보관소를 모른다 — 파일을 고르는 대화상자(`pick`)와 칸을 채우는 일(`fill`)은
호출하는 쪽(화면)이 함수로 넘겨 주고, 시험은 가짜 경로 함수와 값을 모으는 가짜 채우기 함수로 돌린다(진짜 대화상자·진짜 칸이 없다).

지키는 것:
  · **고른 경로 하나만 연다.** 앱이 구글 파일을 스스로 찾지 않고, 폴더를 훑지 않고, 고른 파일의 이름·경로를 어디에도 적지 않는다. 파일을 지우거나 고치거나 이름을 바꾸지 않는다(읽기 전용으로만 연다).
  · **크기를 먼저 본다.** 보통 파일이 아니거나(`NOT_FILE`) 64KB(`MAX_BYTES`)를 넘으면 **열지도 않고** 거절한다. 읽을 때도 `MAX_BYTES + 1` 바이트까지만 읽어(읽는 도중 커진 파일도 막는다) 넘으면 거절한다.
  · **글자 읽기는 엄격하다**(`net.parse.read_json` 과 같은 규칙 — UTF-8 엄격·같은 키가 둘이거나 `NaN`·너무 깊거나 큰 숫자는 거절). **BOM 은 하나까지만 받는다**(메모장에서 'UTF-8(BOM 있음)' 으로 저장한 파일을 읽을 수 있게 — 구글이 주는 파일에는 없다). 둘 이상이면 JSON 이 아니다.
  · **모양은 `installed` 하나만 받는다.** 최상위에 `installed`(데스크톱 앱용)가 있고 `web`(웹 앱용)이 없을 때만 그 아래 `client_id`·`client_secret` **두 값만** 꺼낸다(다른 키는 읽어도 바로 버린다). `web` 만 있으면 '데스크톱 앱용이 아니에요',
    `installed` 가 없거나 `web` 과 함께 있거나 그 밖의 모양이면 '모양이 아니에요' 로 안내한다(값 없이). 시크릿이 없거나 비어 있으면 따로 알린다(`NO_SECRET`).
  · **값은 키 칸과 같은 검사를 지나야 한다**(서비스가 나중에 한 번 더 보는 길이·글자 규칙 — `service/connections.py` 의 Blogger 두 칸 — 과 같은 한도를 이 파일 위쪽 상수로 맞춰 두고 시험이 견준다): 글자 종류·길이·눈에 안 보이는 글자·
    아이디 칸의 '비밀 키처럼 보임' 검사까지. **하나라도 틀리면 둘 다 채우지 않는다**(`BAD_VALUE` — 한쪽만 채워진 칸을 만들지 않는다).
  · **값은 되돌려 주지 않는다.** 이 모듈의 공개 함수는 값을 돌려주지 않고, 검사를 모두 지난 **뒤에만** `fill(클라이언트 ID, 클라이언트 시크릿)` 을 **정확히 한 번** 부르며, 돌려주는 결과(`FillResult`)에는 종류와 정해진 문장만 있다.
    파일 내용·읽은 값은 이 함수가 끝나면 어디에도 남지 않는다(캐시·모듈 변수·객체 속성·로그·표준 출력·예외 글 없음). `fill` 이 예외를 내도 그 예외를 되던지지 않고(호출 흔적에 값이 남지 않게) `FILL_FAILED` 로 알린다 —
    `fill` 은 둘을 모두 채우거나 아무것도 안 채우도록 만든다(화면 층의 몫).
  · **저장하지 않는다.** 칸을 채울 뿐이고, 저장은 운영자가 '저장' 을 눌러야 한다(화면 층).
  · 고른 파일에는 시크릿이 들어 있고 **앱은 그 파일을 지우지 않는다** — 안내 문장(`keyfile_stays`)이 이를 사실대로 알린다.

알려진 한계: 구글이 파일 모양을 바꾸면(예: `installed` 아래 키 이름) '모양이 아니에요' 로 거절된다 — 그때는 직접 적는 길이 그대로 남아 있다. 값의 앞뒤 공백·줄바꿈은 고쳐 주지 않고 거절한다(구글 파일에는 없다).
"""
from __future__ import annotations

import os
import stat
from dataclasses import dataclass

from . import key_rules as rules
from .imagerules import read_head
from .key_file_text import KEY_FILE_T

MAX_BYTES = 64 * 1024                      # 읽는 파일의 최대 크기 — 이보다 크면 열지 않는다(운영자 확인 073 ①)
BOM = b"\xef\xbb\xbf"                      # 맨 앞의 UTF-8 BOM — 하나까지만 받는다
CLIENT_ID_MIN, CLIENT_ID_MAX = 20, 128     # 서비스(`service/connections.py`)의 Blogger `client_id` 칸과 같다 — 시험이 견준다
SECRET_MAX = 128                           # 서비스의 `client_secret` 칸 최대 길이(최소는 `key_rules.SECRET_MIN`)

FILLED, CANCELLED, TOO_BIG, NOT_FILE, UNREADABLE = "filled", "cancelled", "too_big", "not_file", "unreadable"
NOT_JSON, WEB_APP, WRONG_SHAPE, NO_SECRET, BAD_VALUE, FILL_FAILED = "not_json", "web_app", "wrong_shape", "no_secret", "bad_value", "fill_failed"
KINDS = (FILLED, CANCELLED, TOO_BIG, NOT_FILE, UNREADABLE, NOT_JSON, WEB_APP, WRONG_SHAPE, NO_SECRET, BAD_VALUE, FILL_FAILED)
TEXT_KEY = {kind: f"keyfile_{kind}" for kind in KINDS if kind != CANCELLED}      # 종류 → 문구 열쇠(`key_file_text.KEY_FILE_T`) — 고르지 않고 닫은 것(CANCELLED)은 보일 글이 없다


@dataclass(frozen=True)
class FillResult:
    """채우기 한 번의 결과 — 종류(`KINDS`)와 사용자에게 보일 정해진 문장(없으면 빈 글). 값·경로·파일 이름은 어디에도 없다."""
    kind: str
    text: str = ""

    @property
    def filled(self):
        return self.kind == FILLED

    def to_dict(self):
        return {"kind": self.kind, "text": self.text}


def _result(kind):
    return FillResult(kind, KEY_FILE_T[TEXT_KEY[kind]] if kind in TEXT_KEY else "")


def _bad_value(value, *, min_len, max_len, open_field):
    """칸에 넣을 수 없는 값인가 — 키 등록 칸(`keys_view.field_problems`)과 서비스(`connections.check_fields`)가 보는 것과 같은 순서: 글인가 · 길이 · 눈에 안 보이는 글자·너무 짧음 · 글자 종류 · (아이디 칸만) 비밀 키처럼 보임.
    이유는 알리지 않는다(한 문장으로 안내) — 값은 어디에도 싣지 않는다."""
    from ...security import shape
    if not isinstance(value, str) or not value or len(value) > max_len:
        return True
    if rules.secret_problem(value) or shape.value_problem(value, min_len=min_len, max_len=max_len):
        return True
    return bool(open_field and rules.open_field_problem(value))


def _extract(data):
    """파일 바이트 → (종류, (클라이언트 ID, 클라이언트 시크릿) 또는 None). 값이 나가는 길은 이 반환값 하나이고 `FILLED` 일 때만 값이 있다."""
    from ...net.parse import ParseError, read_json               # 늦게 — 접속 틀의 순수 읽기 도구(소켓·`http`·`ssl` 을 가져오지 않는다)
    if data[:3] == BOM:
        data = data[3:]
    try:
        root = read_json(data)
    except ParseError:
        return NOT_JSON, None
    if not isinstance(root, dict):
        return WRONG_SHAPE, None
    if "web" in root and "installed" not in root:
        return WEB_APP, None
    installed = root.get("installed")
    if "web" in root or not isinstance(installed, dict) or "client_id" not in installed:
        return WRONG_SHAPE, None
    client_id, client_secret = installed.get("client_id"), installed.get("client_secret")
    if client_secret is None or client_secret == "":
        return NO_SECRET, None
    if _bad_value(client_id, min_len=CLIENT_ID_MIN, max_len=CLIENT_ID_MAX, open_field=True) or _bad_value(client_secret, min_len=rules.SECRET_MIN, max_len=SECRET_MAX, open_field=False):
        return BAD_VALUE, None
    return FILLED, (client_id, client_secret)


def _read_values(pick):
    """고른 파일 하나를 검사해 읽는다 → (종류, 값 쌍 또는 None). 파일 바이트는 이 함수가 끝나면 사라진다."""
    try:
        chosen = pick()
    except Exception:                                            # noqa: BLE001 - 파일 고르기 도구가 어떤 예외를 내도 앱이 멈추지 않는다 — 예외 글은 버리고 '읽지 못함' 하나로 알린다
        return UNREADABLE, None
    if chosen is None or (isinstance(chosen, str) and not chosen.strip()):
        return CANCELLED, None                                   # 고르지 않고 닫았다 — 아무것도 열지 않는다
    if not isinstance(chosen, (str, os.PathLike)) or not isinstance(os.fspath(chosen), str):
        return UNREADABLE, None
    try:
        info = os.stat(chosen)                                   # 열기 전에 크기·종류부터 본다
    except (OSError, ValueError):
        return UNREADABLE, None
    if not stat.S_ISREG(info.st_mode):
        return NOT_FILE, None
    if info.st_size > MAX_BYTES:
        return TOO_BIG, None
    try:
        data = read_head(chosen, MAX_BYTES + 1)                  # 읽기 전용으로 열어 한도 + 1 바이트까지만 읽고 닫는다(읽는 사이에 커진 파일도 막는다)
    except (OSError, ValueError):
        return UNREADABLE, None
    if len(data) > MAX_BYTES:
        return TOO_BIG, None
    return _extract(data)


def fill_from_file(pick, fill):
    """파일을 고르게 하고(`pick()` → 경로 글·경로 객체, 고르지 않고 닫으면 None 이나 빈 글) 안의 두 값을 `fill(클라이언트 ID, 클라이언트 시크릿)` 으로 칸에 채운다 → `FillResult`.
    모든 검사를 지난 뒤에만 `fill` 을 정확히 한 번 부르고, 어떤 실패에도 `fill` 은 불리지 않는다. 값은 돌려주지 않는다."""
    kind, values = _read_values(pick)
    if kind != FILLED:
        return _result(kind)
    failed = False
    try:
        fill(values[0], values[1])
    except Exception:                                            # noqa: BLE001 - 채우는 함수가 어떤 예외를 내도 그 예외(와 호출 흔적의 값)를 밖으로 내보내지 않는다 — '채우지 못함' 하나로 알린다
        failed = True
    values = None
    return _result(FILL_FAILED if failed else FILLED)
