"""'GitHub 에 글 올리기'(Pages) 화면이 부르는 연결 서비스 — 저장소 폴더 연결·연결 해제·올리기 권한 점검(UI1C-PAGES B1, 결정 D-921·D-922, 변경 등급 T2).

화면(설정의 'GitHub 저장소' 카드)이 폴더를 연결하고 끊고 올리기 권한을 점검하려면 서비스 함수가 있어야 한다. 그 로직은 지금까지 명령줄 함수(`cmd_connect`·`cmd_disconnect`)와 비공개 점검(`doctor._check_push_access`)
안에만 있었다 — 어댑터가 `ctx.settings`·`ctx.backend` 를 직접 만지면 '어댑터가 부르는 서비스 함수 정확히 N개' 규칙이 무너지므로 같은 일을 하는 공개 함수 **정확히 넷**을 여기에 둔다(서비스 흐름 파일은 한 줄도 바꾸지 않는다).

  · `read_connection(ctx)`    — 화면을 열 때 연결 상태를 **파일만 읽어** 알려 준다(`.git` 폴더의 설정 파일에서 올리는 곳 주소를, `HEAD` 파일에서 가지를 읽는 `external.inspect_folder` — git 하위 프로세스·접속 0).
                                읽기 **전에** 폴더 글의 모양을 먼저 본다 — 설정 칸·환경 변수·`--repo` 어디서 온 글이든 네트워크 경로(UNC)·장치·주소 모양·제어 문자·너무 긴 글이면 폴더를 열어 보지 않고 `FolderRejected` 로 끝낸다
                                (이 PC 가 남의 서버에 접속하면서 윈도 로그인 정보를 보낼 수 있다 — D-922). 연결한 폴더가 없으면 None.
  · `connect_folder(ctx, folder)`   — 폴더 글의 모양을 보고 → 올바른 chanceblog 저장소·main 가지인지 확인하고(`ctx.backend.inspect`) → 설정의 폴더 한 칸에 저장한다(명령줄 `connect` 와 같다).
  · `disconnect_folder(ctx)`  — 설정의 폴더 한 칸만 비운다(명령줄 `disconnect` 와 같다). 저장소 폴더·올려 둔 가지·글·원격은 그대로이고 앱은 Git 로그인을 지우지 못한다.
  · `check_access(ctx)`       — 새 가지를 올릴 수 있는지만 본다(`git push --dry-run` — 실제로는 올리지 않는다·main 은 시도하지 않는다). **첫 문장이 외부 쓰기 관문, 둘째 문장이 좁은 관문**이다(진입점 표 `UI1C_ENTRY_POINTS`).

모양 검사는 복원용으로 이미 있는 `service/backup_flow.py` 의 `_repo_path_problem` 을 **함수 안에서 늦게 가져다 쓴다**(규칙을 두 곳에 적지 않는다 — 그 파일과 그 이름을 직접 부르는 시험은 한 줄도 바꾸지 않는다).
이 모듈은 접속·하위 프로세스를 직접 부르지 않고(git 은 `ctx.backend` 가 부른다) 키·자격 증명을 읽지 않는다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .. import capabilities
from ..errors import AppError
from . import external
from .context import ENV_REPO


@dataclass(frozen=True)
class Connection:
    """연결한 chanceblog 저장소 — 폴더(앱 안의 값 그대로 — 화면이 가려 보인다)·가지·올리는 곳(가린 글)·환경 변수가 폴더를 정했는지."""
    folder: str
    branch: str
    origin: str
    by_environment: bool = False

    def to_dict(self):
        return {"folder": self.folder, "branch": self.branch, "origin": self.origin, "by_environment": self.by_environment}


@dataclass(frozen=True)
class Disconnected:
    """연결 해제의 결과 — `cleared`(설정의 폴더 칸을 비웠나; 연결한 적이 없으면 거짓)·`by_environment`(환경 변수가 폴더를 정해 두어 끊어도 계속 연결된 것으로 보인다)."""
    cleared: bool
    by_environment: bool = False

    def to_dict(self):
        return {"cleared": self.cleared, "by_environment": self.by_environment}


@dataclass(frozen=True)
class AccessReport:
    """올리기 권한 점검의 결과 — 점검이 통과하면(새 가지를 올릴 수 있다) `ok` 가 참이다. 실패는 오류(`AppError`)로 나간다."""
    ok: bool = True

    def to_dict(self):
        return {"ok": self.ok}


class FolderRejected(AppError):
    """폴더 글이 이 PC 의 보통 폴더 모양이 아니라 **열어 보지 않고** 거절했다 — 오류 코드는 `PAGES_LOCAL_REPO_INVALID` 그대로(새 코드를 만들지 않는다), `reason` 은 고정 낱말(`length`·`control`·`network`·`url`)."""

    def __init__(self, reason):
        super().__init__("PAGES_LOCAL_REPO_INVALID", {"사유": reason}, detail=f"연결한 폴더 글이 이 PC 의 보통 폴더 모양이 아니라 열어 보지 않고 거절했다({reason})")
        self.reason = reason


def _require_plain(text):
    """폴더 글이 이 PC 의 보통 폴더 모양이 아니면 `FolderRejected` — 복원용 모양 검사와 **같은 함수**를 쓴다(늦게 가져온다)."""
    from .backup_flow import _repo_path_problem
    reason = _repo_path_problem(text)
    if reason:
        raise FolderRejected(reason)


def _chosen_raw(ctx):
    """고른 폴더의 **원문** — `Context.repo_path()` 와 같은 우선순위(`--repo` > 설정 칸 > 환경 변수). `Path` 로 바뀌면 `://` 같은 겹친 구분자가 지워져 주소 모양이 사라지므로 원문도 본다.
    진짜 환경 변수는 `context.py` 한 곳에서만 읽는다 — 시험이 환경 사전(`ctx.env`)을 줄 때만 여기서 보고, 그 밖에는 `Path` 로 바뀐 글로만 본다(네트워크 경로·장치·제어 문자·긴 글은 그 글에서도 걸린다)."""
    chosen = ctx.repo_override or ctx.settings.repo_path()
    if not chosen and ctx.env is not None:
        chosen = str(ctx.env.get(ENV_REPO) or "")
    return chosen


def _require_chosen(ctx, path):
    """연결해 둔 폴더(원문과 `Path` 로 바뀐 글 둘 다)가 이 PC 의 보통 폴더 모양이 아니면 폴더를 열기 **전에** `FolderRejected`."""
    for text in (_chosen_raw(ctx), str(path)):
        if text:
            _require_plain(text)


def read_connection(ctx):
    """연결 상태를 **파일만 읽어** 돌려준다 → `Connection`, 연결한 폴더가 없으면 None. 폴더 글의 모양이 나쁘면 폴더를 열기 전에 `FolderRejected`, 저장소가 아니거나 main 이 아니면 `PAGES_LOCAL_REPO_INVALID`·`PAGES_LOCAL_REPO_NOT_MAIN`,
    설정 파일이 깨졌으면 `SETTINGS_INVALID`(숨기지 않는다). 하위 프로세스·접속·파일 쓰기가 없다."""
    path = ctx.repo_path_or_none()
    if path is None:
        return None
    _require_chosen(ctx, path)
    info = external.inspect_folder(path, ctx.expected_origin)
    return Connection(str(path), info.branch, info.origin, ctx.repo_set_by_environment())


def connect_folder(ctx, folder):
    """폴더 하나를 연결한다 → `Connection`. 모양이 나쁘거나(`FolderRejected`) 올바른 chanceblog 저장소가 아니거나 main 이 아니면(`PAGES_LOCAL_REPO_*`) 설정을 바꾸지 않고 멈춘다."""
    if not isinstance(folder, str) or not folder.strip():
        raise AppError("PAGES_LOCAL_REPO_INVALID", detail="폴더가 지정되지 않았다")
    _require_plain(folder)
    path = Path(os.path.abspath(os.path.expanduser(folder)))
    _require_plain(str(path))
    info = ctx.backend.inspect(path)
    ctx.settings.save_repo_path(path)
    return Connection(str(path), info.branch, info.origin, ctx.repo_set_by_environment())


def disconnect_folder(ctx):
    """연결을 끊는다 — 설정의 저장소 폴더 위치 **한 칸만** 비운다 → `Disconnected`. 저장소 폴더·올려 둔 가지·글은 건드리지 않는다."""
    cleared = ctx.settings.clear_repo_path()
    return Disconnected(bool(cleared), ctx.repo_set_by_environment())


def check_access(ctx):
    """올리기 권한 점검 — 새 가지를 올릴 수 있는지만 본다(실제로는 올리지 않는다) → `AccessReport`. 꺼진 빌드는 `EXTERNAL_WRITE_DISABLED`·`NETWORK_DISABLED` 로 거절한다."""
    capabilities.require_external_write("올리기 권한 점검")
    capabilities.require_net("pages_branch", "올리기 권한 점검")
    repo = ctx.repo_path()
    _require_chosen(ctx, repo)
    ctx.backend.check_push_access(repo)
    return AccessReport(True)


__all__ = ["AccessReport", "Connection", "Disconnected", "FolderRejected", "check_access", "connect_folder", "disconnect_folder", "read_connection"]
