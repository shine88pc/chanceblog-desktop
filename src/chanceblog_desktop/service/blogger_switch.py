"""Blogger 앱 토글(결정 D-1176) — 운영자가 앱 설정에서 확인창을 거쳐 켜고 끄는 값 하나를 데이터 폴더의 별도 파일 `blogger_switch.json` 에 둔다.

왜 별도 파일인가: 설정 파일(`settings.json`)은 칸 이름이 정확히 정해져 있어 칸을 더하면 옛 앱이 설정을 깨짐으로 읽는다(`assist_prefs.json` 과 같은 이유). 이 파일을 모르는 옛 앱은 그냥 두고 지나가고,
옛 앱에서는 Blogger 가 소스 상수대로 꺼진 채다. 파일에는 비밀도 계정도 주소도 없다 — 모양은 `{"schema": 1, "on": 참/거짓}` 두 칸뿐이다.

규칙(fail-closed):
  · 기본은 꺼짐이다. 파일 없음·읽을 수 없음·너무 큼·깨짐·모양 틀림(칸 이름·판 번호·`on` 이 참/거짓이 아님)은 모두 **꺼짐**으로 읽고 파일을 고치지 않는다.
  · 켜고 끄는 일(`set_switch`)은 확인(`confirmed is True`)이 있어야만 하고, 확인이 없으면 파일도 값도 바꾸지 않는다. 쓰기는 원자적(`context.write_json`)이고
    읽을 수 없거나 모양이 다른 옛 파일은 지우지 않고 `.bak` 으로 옮겨 둔 뒤 새로 쓴다.
  · 이 토글이 여는 것은 Blogger 입력 칸·로그인·읽기·초안 저장뿐이다(`capabilities.py` D-1176). 공개 발행·자동 발행·AI 직접 호출·GitHub Pages 올리기는 열리지 않는다.
  · 저장된 값을 실행 중 값으로 옮기는 곳은 이 파일뿐이다(`apply_saved`·`set_switch` → `capabilities.set_blogger_app_enabled`). 켜면 Blogger 어댑터를 꽂고(`wiring.register_enabled`),
    끄면 관문이 곧바로 막으며 어댑터 등록도 거둔다(소스 상수로 켜진 빌드에서는 거두지 않는다).
이 파일은 백업에 담기지 않는다(복원하면 꺼짐으로 돌아간다 — `assist_prefs.json` 과 같은 알려진 한계).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from .. import capabilities
from ..errors import AppError
from . import own_posts

FILE_NAME = "blogger_switch.json"
SCHEMA = 1
KEYS = frozenset({"schema", "on"})
MAX_FILE_BYTES = 1024                                           # 정상 파일은 100바이트 안쪽이다 — 이보다 크면 읽지 않고 꺼짐으로 본다

_SAVE_LOCK = threading.Lock()                                   # 읽고-바꿔-쓰기 한 덩어리를 한 번에 하나만 돌린다(`assist_prefs` 와 같은 이유)


def switch_path(workspace):
    """이 토글 파일의 위치 — `Workspace`(또는 데이터 폴더 경로) 아래 `blogger_switch.json`."""
    folder = workspace if isinstance(workspace, (str, Path)) else workspace.root
    return Path(folder) / FILE_NAME


def _loaded(path):
    """(켜짐 여부, 상태) — 상태는 `missing`(파일 없음)·`ok`·`unreadable`(읽을 수 없거나 깨짐)·`foreign`(모양·판이 이 앱의 것이 아님). 파일은 건드리지 않고, 켜짐은 모양이 정확하고 `on` 이 글자 그대로 참일 때뿐이다."""
    path = Path(path)
    for _look in range(3):                                                  # 크기를 본 뒤 열기 전에 같은 이름이 새 일반 파일로 바뀌면(다른 프로세스의 정상 저장) 처음부터 다시 본다(`assist_prefs` 와 같다)
        try:
            if not path.exists():
                return False, "missing"
            info = path.stat()
            if info.st_size > MAX_FILE_BYTES:
                return False, "unreadable"
        except OSError:
            return False, "unreadable"
        raw, reason = own_posts._read_prefix(path, MAX_FILE_BYTES + 1, info)    # 서비스 안전 시험이 허락한 읽기 길 — 읽기 전용으로 한도 + 1 바이트까지만 읽는다
        if reason != own_posts._R_CHANGED:
            break
    if reason is not None or len(raw) > MAX_FILE_BYTES:
        return False, "unreadable"
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):                                     # UnicodeDecodeError 는 ValueError 다
        return False, "unreadable"
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != SCHEMA or set(data) != KEYS or type(data["on"]) is not bool:
        return False, "foreign"
    return data["on"] is True, "ok"


def read_on(path):
    """저장된 토글 값 — 없거나 틀리면 꺼짐(False). 파일은 고치지 않고 예외도 내지 않는다."""
    return _loaded(path)[0]


def _apply(on):
    """실행 중 값을 맞추고 어댑터 등록을 따라가게 한다 → 적용된 값."""
    applied = capabilities.set_blogger_app_enabled(on is True)
    from . import external, wiring
    if applied:
        wiring.register_enabled()                                           # Blogger 어댑터만 새로 꽂힌다(다른 스위치는 그대로 꺼져 있다)
    elif not capabilities.net_blogger_oauth_enabled():
        external.unregister(external.KIND_BLOGGER)                          # 소스 상수로 켜진 빌드가 아니면 등록도 거둔다(관문은 이미 막고 있다)
    return applied


def apply_saved(workspace):
    """저장된 값을 읽어 실행 중 값으로 옮긴다 → 켜짐 여부. 앱·명령줄이 컨텍스트를 만들 때 부른다(`service/context.make_context`) — 파일이 없거나 깨졌으면 꺼짐으로 맞춘다(이전 실행·다른 데이터 폴더의 값이 새지 않게)."""
    return _apply(read_on(switch_path(workspace)))


def set_switch(ctx, on, *, confirmed):
    """운영자 확인 뒤 토글을 켜거나 끄고 저장한다 → 저장된 값. 확인이 없으면 아무것도 하지 않는다(`CONFIRMATION_REQUIRED`). `on` 은 참/거짓만 받는다."""
    if confirmed is not True:
        raise AppError("CONFIRMATION_REQUIRED", {"항목": "Blogger 연결 켜기·끄기"})
    if type(on) is not bool:
        raise AppError("CONTENT_INVALID", {"항목": "Blogger 연결 켜짐 여부"})
    from .context import keep_bad_copy, write_json                        # 늦게 가져온다 — `context.make_context` 가 이 모듈을 늦게 가져오는 것과 맞물리지 않게
    path = switch_path(ctx.workspace)
    with _SAVE_LOCK:
        _current, state = _loaded(path)
        if state in ("unreadable", "foreign"):
            keep_bad_copy(path)                                             # 깨진 파일은 지우지 않고 옆으로 옮겨 둔 뒤 새로 쓴다
        write_json(path, {"schema": SCHEMA, "on": on})
        return _apply(on)


__all__ = ["apply_saved", "read_on", "set_switch", "switch_path"]
