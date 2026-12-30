"""첫 실행 연결 마법사를 마쳤는지 기억하는 값 하나(결정 D-1204) — 데이터 폴더의 별도 파일 `onboarding.json`.

왜 별도 파일인가: 설정 파일(`settings.json`)은 칸 이름이 정확히 정해져 있어 칸을 더하면 옛 앱이 설정을 깨짐으로 읽는다(`blogger_switch.json`·`assist_prefs.json` 과 같은 이유).
이 파일을 모르는 옛 앱은 그냥 두고 지나간다. 파일에는 비밀이나 계정도 없다 — 모양은 `{"schema": 1, "done": true}` 두 칸뿐이고 `done` 은 참만 저장한다(마법사를 마쳤다는 사실만).

규칙(fail-closed):
  · 파일 없음·읽을 수 없음·너무 큼·깨짐·모양 틀림(칸 이름·판 번호·`done` 이 참/거짓이 아님)은 모두 **아직 마치지 않음**(거짓)으로 읽고 파일을 고치지 않는다.
  · 마침을 적는 일(`mark_done`)은 확인(`confirmed is True`)이 있어야만 하고, 확인이 없으면 파일도 값도 바꾸지 않는다. 쓰기는 원자적(`context.write_json`)이고
    읽을 수 없거나 모양이 다른 옛 파일은 지우지 않고 `.bak` 으로 옮겨 둔 뒤 새로 쓴다. 이미 마쳤으면 파일을 다시 쓰지 않는다.
  · 이 값은 마법사를 **저절로 다시 보일지만** 정한다 — 연결·키·스위치는 하나도 바꾸지 않는다. 설정에서 다시 열기는 이 값을 보지 않고 화면이 여는 일이라 이 파일을 건드리지 않는다.
이 파일은 백업에 담기지 않는다(복원하면 마법사가 다시 보일 수 있다 — `assist_prefs.json` 과 같은 알려진 한계).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from ..errors import AppError
from . import own_posts

FILE_NAME = "onboarding.json"
SCHEMA = 1
KEYS = frozenset({"schema", "done"})
MAX_FILE_BYTES = 1024                                           # 정상 파일은 40바이트 안쪽이다 — 이보다 크면 읽지 않고 아직 마치지 않음으로 본다

_SAVE_LOCK = threading.Lock()                                   # 읽고-바꿔-쓰기 한 덩어리를 한 번에 하나만 돌린다(`blogger_switch` 와 같은 이유)


def state_path(workspace):
    """이 파일의 위치 — `Workspace`(또는 데이터 폴더 경로) 아래 `onboarding.json`. 경로 값(`Path`·글)은 그대로 폴더로 본다."""
    folder = workspace if isinstance(workspace, (str, Path)) else workspace.root
    return Path(folder) / FILE_NAME


def _loaded(path):
    """(마쳤나, 상태) — 상태는 `missing`(파일 없음)·`ok`·`unreadable`(읽을 수 없거나 깨짐)·`foreign`(모양·판이 이 앱의 것이 아님). 파일은 건드리지 않는다."""
    path = Path(path)
    for _look in range(3):                                                  # 크기를 본 뒤 열기 전에 같은 이름이 새 일반 파일로 바뀌면(다른 프로세스의 정상 저장) 처음부터 다시 본다
        try:
            if not path.exists():
                return False, "missing"
            info = path.stat()
            if info.st_size > MAX_FILE_BYTES:                               # 큰 파일은 열지도 않는다
                return False, "unreadable"
        except OSError:
            return False, "unreadable"
        raw, reason = own_posts._read_prefix(path, MAX_FILE_BYTES + 1, info)    # 서비스 안전 시험이 허락한 읽기 길 — 한도 + 1 바이트까지만 읽는다
        if reason != own_posts._R_CHANGED:
            break
    if reason is not None or len(raw) > MAX_FILE_BYTES:
        return False, "unreadable"
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):                                     # UnicodeDecodeError 는 ValueError 다
        return False, "unreadable"
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != SCHEMA or set(data) != KEYS or type(data["done"]) is not bool:
        return False, "foreign"
    return data["done"] is True, "ok"


def read_done(path):
    """저장된 값 — 없거나 틀리면 거짓(아직 마치지 않음). 파일은 고치지 않고 예외도 내지 않는다."""
    return _loaded(path)[0]


def mark_done(path, *, confirmed):
    """마쳤다고 적는다 → 마침 상태면 참(이미 마쳤으면 파일을 다시 쓰지 않고 참). 확인이 없으면 `CONFIRMATION_REQUIRED`."""
    if confirmed is not True:
        raise AppError("CONFIRMATION_REQUIRED", {"항목": "첫 실행 연결 마법사 마침"})
    from .context import keep_bad_copy, write_json                        # 늦게 가져온다 — `context` 가 이 모듈을 늦게 가져오는 것과 맞물리지 않게
    path = Path(path)
    with _SAVE_LOCK:
        current, state = _loaded(path)
        if current:
            return True
        if state in ("unreadable", "foreign"):
            keep_bad_copy(path)                                             # 깨진 파일은 지우지 않고 옆으로 옮겨 둔 뒤 새로 쓴다
        write_json(path, {"schema": SCHEMA, "done": True})
        return True


__all__ = ["mark_done", "read_done", "state_path"]
