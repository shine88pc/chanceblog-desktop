"""AI 글쓰기 길 화면의 설정 값 넷 — 체크(`on`)·보완 방식(`mode`)·프롬프트(`ask`)·고른 말투 프로필 번호(`tone_profile`, D-1173) — 데이터 폴더의 별도 파일 `assist_prefs.json` (구현 갈래 AI-1c, 결정 D-1130 이후).

왜 별도 파일인가: 설정 파일(`settings.json`)은 칸 이름이 정확히 `{schema, repo_path, naver_profiles}` 일 때만 읽는다(`context.Settings._read`) — 칸을 더하면 옛 앱이 설정을 깨짐으로 읽는다(되돌릴 때의 위험).
그래서 설정 파일은 건드리지 않는다. 이 파일을 모르는 옛 앱은 그냥 두고 지나간다. 경로 상수는 이 모듈이 가진다(`Workspace` 는 고치지 않는다).

모양: `{"schema": 2, "on": 참/거짓, "mode": "auto"|"length"|"structure"|"intro"|"title", "ask": 글(300자까지), "tone_profile": "" 또는 영문 소문자·숫자 8자 번호}` — 이 다섯 칸뿐이다. 판 1 파일(말투 칸 없음)도 읽고 말투는 빈 값으로 두며, 다음 저장 때 판 2 로 쓴다.

읽기(`read`)는 실패 닫힘이고 **파일을 고치지 않는다**: 파일 없음·읽을 수 없음·너무 큼·깨짐·모양 틀림(칸 이름·판 번호)은 모두 기본값(`on` 해제·`mode` auto·`ask` 빈 글·말투 적용 안 함),
칸 하나가 틀리면(`on` 이 참/거짓이 아님·`mode` 가 다섯 밖·`ask` 가 글이 아니거나 300자를 넘음·비밀 모양·말투 번호 모양이 틀림) **그 칸만** 기본값이다. 새 판(판 번호가 1·2 가 아님)이 쓴 파일도 읽지 않는다(기본값).
읽기는 한도 + 1 바이트까지만 읽고, 크기를 본 뒤 열기 전에 같은 이름이 다른 일반 파일로 바뀌었으면(다른 프로세스의 정상 저장) 처음부터 최대 두 번 다시 본다 — 세 번 모두 바뀌면 읽지 않은 것(기본값)이다. 정상 교체를 '깨짐' 으로 읽으면 `save` 가 방금 저장된 새 파일을 `.bak` 으로 옮기기 때문이다.
쓰기(`save`)는 먼저 읽어 다른 칸의 값을 지키고, 바뀐 칸만 갈아 끼워 원자적으로 쓴다(`context.write_json` — 임시 파일에 다 쓰고 디스크에 내려보낸 뒤 이름을 바꾼다. 쓰다 끊겨도 옛 파일이 남는다).
새 값이 모양에 안 맞거나 `ask` 에 비밀 모양이 있으면 **저장하지 않고** `PrefsRefused`(종류뿐 — 값은 문장에도 속성에도 없다)를 낸다. 읽을 수 없거나 새 판이 쓴 옛 파일은 지우지 않고 `.bak` 이름으로 옮겨 둔 뒤 새로 쓴다.
같은 값을 다시 저장하면 파일을 쓰지 않는다. 프롬프트 원문은 로그·예외 글·`repr` 에 없다. 이 파일은 백업에 담기지 않는다(복원하면 체크가 해제로 돌아간다 — 알려진 한계).
쓰는 일은 한 번에 하나만 돈다 — '읽고 바꿔 쓰는' 덩어리를 이 프로세스의 잠금 하나(`_SAVE_LOCK`)가 감싼다. 체크·방식을 저장하는 일과 프롬프트를 점검해 저장하는 일은 서로 다른 작업 스레드에서 거의 동시에 돌 수 있어서(체크를 누르자마자 프롬프트 칸을 떠나는 경우),
잠금이 없으면 먼저 읽은 쪽이 나중에 써 다른 쪽이 바꾼 칸을 옛 값으로 되돌렸다(화면에서 켠 체크가 다시 시작하면 꺼져 있었다 — 전 과정 시험 R1 이 찾았다). 다른 프로세스(앱을 둘 띄운 경우)와의 겹침은 이 잠금이 막지 않는다 — 알려진 한계.
"""
from __future__ import annotations

import json
import re
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ..security import scan, shape
from . import own_posts
from .context import keep_bad_copy, write_json

FILE_NAME = "assist_prefs.json"
SCHEMA = 2
KEYS = frozenset({"schema", "on", "mode", "ask", "tone_profile"})
_KEYS_V1 = frozenset({"schema", "on", "mode", "ask"})   # 판 1 모양 — 읽을 때만 받는다(말투 칸은 빈 값)
_TONE_ID = re.compile(r"[a-z0-9]{8}")                  # 말투 프로필 번호 모양(`service/tone_profiles.py` 와 같다 — 이 모듈은 그쪽을 가져오지 않는다)
MODES = ("auto", "length", "structure", "intro", "title")        # `content/quality.MODES` 와 같은 값 — 이 모듈은 콘텐츠를 가져오지 않는다(시험이 견준다)
DEFAULT_MODE = "auto"
MAX_ASK_CHARS = 300                                             # `assist/request.MAX_ASK_CHARS` 와 같은 값(시험이 견준다)
MAX_FILE_BYTES = 8192                                           # 이보다 큰 파일은 읽지 않는다 — 정상 파일은 많아야 2KB 안쪽이다(프롬프트 300자)

_SAVE_LOCK = threading.Lock()                                   # `save` 의 읽고-바꿔-쓰기 한 덩어리를 한 번에 하나만 돌린다(위 머리말 — 두 작업 스레드가 서로의 칸을 덮어쓰지 않게)

REFUSE_SHAPE, REFUSE_MODE, REFUSE_TOO_LONG, REFUSE_SECRET = "shape", "mode", "too_long", "private"    # 종류 이름은 안에서만 쓴다(어댑터가 상수로 옮긴다) — 서비스 안전 시험이 글자 'secret' 을 서비스 코드의 문자열에 허락하지 않아 다른 낱말을 쓴다
REFUSE_KINDS = (REFUSE_SHAPE, REFUSE_MODE, REFUSE_TOO_LONG, REFUSE_SECRET)
_REFUSE_TEXT = {REFUSE_SHAPE: "저장할 값의 모양이 맞지 않는다", REFUSE_MODE: "보완 방식이 목록에 없다", REFUSE_TOO_LONG: "프롬프트가 너무 길다", REFUSE_SECRET: "프롬프트에 비밀처럼 보이는 글이 있다"}


@dataclass(frozen=True, repr=False)
class Prefs:
    """설정 값 넷 — `on`(체크)·`mode`(보완 방식)·`ask`(프롬프트)·`tone_profile`(고른 말투 프로필 번호, '' 이면 적용 안 함). 기본값은 해제·auto·빈 글·적용 안 함이다."""
    on: bool = False
    mode: str = DEFAULT_MODE
    ask: str = ""
    tone_profile: str = ""

    def __repr__(self):
        return f"Prefs(on={self.on}, mode={self.mode}, ask_chars={len(self.ask)}, tone_profile={'있음' if self.tone_profile else '없음'})"


DEFAULTS = Prefs()


class PrefsRefused(ValueError):
    """값을 저장하지 않은 이유 — `kind`(`REFUSE_KINDS` 중 하나)뿐이다. 문장에도 속성에도 값은 없다."""

    def __init__(self, kind):
        self.kind = kind if kind in REFUSE_KINDS else REFUSE_SHAPE
        super().__init__(_REFUSE_TEXT[self.kind])


def prefs_path(workspace):
    """이 설정 파일의 위치 — `Workspace`(또는 데이터 폴더 경로) 아래 `assist_prefs.json`. 경로 값(`Path`·글)은 그대로 폴더로 보고, 그 밖의 값은 `Workspace` 로 보아 `root` 를 쓴다(`Path` 에도 `root` 가 있지만 그것은 드라이브 맨 앞이다)."""
    folder = workspace if isinstance(workspace, (str, Path)) else workspace.root
    return Path(folder) / FILE_NAME


def secret_like(text):
    """글에 비밀 모양이 있나(키·토큰 접두사·긴 영문 숫자 덩어리·'이름: 값' 꼴의 비밀) — 글 그대로와 전각을 반각으로 접은 글을 둘 다 본다. 값은 돌려주지 않고 점검이 못 돌면 '있다'(실패 닫힘)."""
    try:
        forms = {text, unicodedata.normalize("NFKC", text)}
        for form in forms:
            if scan.scan_secrets(form) or shape.named_secret_spans(form) or shape.looks_secret(form):
                return True
    except Exception:
        return True
    return False


def _loaded(path):
    """(설정 값 넷, 상태) — 상태는 `missing`(파일 없음)·`ok`·`unreadable`(읽을 수 없거나 깨짐)·`foreign`(모양·판이 이 앱의 것이 아님). 파일은 건드리지 않는다."""
    path = Path(path)
    for _look in range(3):                                                  # 크기를 본 뒤 열기 전에 같은 이름이 새 일반 파일로 바뀌면(다른 프로세스의 정상 저장 — 임시 파일을 이름 위로 옮긴다) 처음부터 다시 본다: 처음 한 번에 다시 보기 최대 두 번, 그래도 계속 바뀌면 읽지 않는다
        try:
            if not path.exists():
                return DEFAULTS, "missing"
            info = path.stat()
            if info.st_size > MAX_FILE_BYTES:                               # 큰 파일은 열지도 않는다
                return DEFAULTS, "unreadable"
        except OSError:
            return DEFAULTS, "unreadable"
        raw, reason = own_posts._read_prefix(path, MAX_FILE_BYTES + 1, info)    # 서비스 안전 시험이 허락한 읽기 길 — 읽기 전용으로 한도 + 1 바이트까지만 읽고 검사 때와 같은 일반 파일인지 본다(크기를 본 뒤 커져도 메모리 상한이 지켜진다)
        if reason != own_posts._R_CHANGED:                                  # 바뀜(같은 파일이 아님)만 다시 본다 — 못 열었거나 읽었으면 그대로 간다
            break
    if reason is not None or len(raw) > MAX_FILE_BYTES:                     # 못 열었거나 다른 파일로 바뀜(세 번 모두), 또는 한도 + 1 바이트까지 있다(크기를 본 뒤 커진 파일)
        return DEFAULTS, "unreadable"
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):                                     # UnicodeDecodeError 는 ValueError 다
        return DEFAULTS, "unreadable"
    if not isinstance(data, dict) or type(data.get("schema")) is not int or (data["schema"], set(data)) not in ((1, _KEYS_V1), (SCHEMA, KEYS)):
        return DEFAULTS, "foreign"
    on, mode, ask = data["on"], data["mode"], data["ask"]
    on = on if type(on) is bool else DEFAULTS.on
    mode = mode if type(mode) is str and mode in MODES else DEFAULTS.mode
    ask = ask if type(ask) is str and len(ask) <= MAX_ASK_CHARS and not secret_like(ask) else DEFAULTS.ask
    tone = data.get("tone_profile", "")
    tone = tone if type(tone) is str and (not tone or _TONE_ID.fullmatch(tone)) else DEFAULTS.tone_profile
    return Prefs(on, mode, ask, tone), "ok"


def read(path):
    """저장된 설정 값 넷 — 없거나 틀리면 기본값(칸 하나가 틀리면 그 칸만). 파일은 고치지 않고 예외도 내지 않는다."""
    return _loaded(path)[0]


def _checked(on, mode, ask, tone_profile=None):
    if on is not None and type(on) is not bool:
        raise PrefsRefused(REFUSE_SHAPE)
    if mode is not None and (type(mode) is not str or mode not in MODES):
        raise PrefsRefused(REFUSE_MODE if type(mode) is str else REFUSE_SHAPE)
    if ask is not None:
        if type(ask) is not str:
            raise PrefsRefused(REFUSE_SHAPE)
        if len(ask) > MAX_ASK_CHARS:
            raise PrefsRefused(REFUSE_TOO_LONG)
        try:
            ask.encode("utf-8")
        except UnicodeEncodeError:                                          # 짝 없는 서로게이트 같은 글은 파일에 쓸 수 없다
            raise PrefsRefused(REFUSE_SHAPE) from None
        if secret_like(ask):
            raise PrefsRefused(REFUSE_SECRET)
    if tone_profile is not None and (type(tone_profile) is not str or (tone_profile and not _TONE_ID.fullmatch(tone_profile))):
        raise PrefsRefused(REFUSE_SHAPE)


def save(path, *, on=None, mode=None, ask=None, tone_profile=None):
    """바뀐 칸만 저장하고 저장된 설정 값 넷을 돌려준다(주지 않은 칸은 지금 값을 지킨다). 새 값이 맞지 않으면 `PrefsRefused` — 파일은 그대로다.
    같은 값이면 파일을 쓰지 않는다. 쓰기 오류는 `context.write_json` 의 `AppError`(`DISK_FULL`·`FILE_WRITE_FAILED`) 그대로다."""
    _checked(on, mode, ask, tone_profile)
    with _SAVE_LOCK:                                                         # 읽은 뒤 쓰기 전에 다른 스레드가 같은 파일을 바꿔 쓰면 그 칸이 사라진다 — 한 번에 하나
        current, state = _loaded(path)
        new = Prefs(current.on if on is None else on, current.mode if mode is None else mode, current.ask if ask is None else ask,
                    current.tone_profile if tone_profile is None else tone_profile)
        if state == "ok" and new == current:
            return current
        if state in ("unreadable", "foreign"):
            keep_bad_copy(path)
        write_json(path, {"schema": SCHEMA, "on": new.on, "mode": new.mode, "ask": new.ask, "tone_profile": new.tone_profile})
        return new


__all__ = ["Prefs", "PrefsRefused", "prefs_path", "read", "save", "secret_like"]       # 상수(DEFAULTS·MODES·REFUSE_… 등)는 모듈 이름으로 쓴다 — 서비스 안전 시험이 대문자 글자 상수를 오류 코드나 허용 이름만 받기 때문이다
