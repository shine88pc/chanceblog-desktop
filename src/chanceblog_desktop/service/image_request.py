"""크루 이미지 요청 보관·확인(서비스) — `chanceblog-desktop` 이 이 PC 안의 로컬 폴더에 요청 파일 하나를 원자적으로 쓰고, 크루가 채운 결과 파일과 그림 파일을 **믿지 않고 다시 검증**한다.

규칙(모두 fail closed — 의심스러우면 쓰지도 읽지도 않고 고정 문장으로 거절한다):
  · **위치** — 요청 루트(`root_of`)는 `settings.json` 의 `image_request_dir` > 환경 변수 `CHANCEBLOG_IMAGES_DIR` > 기본값(윈도는 `E:\\work\\chanceblog-images`, 그 밖은 사용자 데이터 폴더 아래 `image-requests`)이다.
    요청 하나는 `<루트>/<request_id>/` 폴더 하나이고, 그 안 `request.json`(앱이 씀) · `images/…` · `result.json`(크루·에이전트가 씀)만 본다.
    `request_id` 는 정해진 모양(`content/image_request.is_request_id`)만 폴더 이름이 된다 — 사용자가 준 글자는 어떤 경우에도 경로가 되지 않는다.
  · **쓰기** — 요청 파일은 `security.scan` 으로 키·토큰 모양을 먼저 검사하고(찾으면 폴더도 만들지 않는다) `context.write_json(unique_temp=True)` 로 원자적으로 쓴다.
    루트·요청 폴더가 링크(윈도의 정션 포함)이거나 폴더가 아니면 거절하고, 요청 파일 쓰기 실패 문장에는 실제 경로 대신 고정 이름 `이미지 요청 폴더` 만 쓴다.
    다만 폴더 자체를 쓸 수 없을 때(없는 드라이브·쓰기 권한 없음·파일과 이름 겹침)는 사용자가 고칠 수 있게 시도한 경로·이유와 대체 폴더 후보를 문장에 담는다(비밀값은 없다).
    대체 폴더는 추천만 하고 설정을 자동으로 바꾸지 않는다 — 사용자가 고른 뒤 `choose_root` 를 부를 때만 `settings.json` 이 바뀐다.
  · **읽기** — 요청·결과 파일은 16KB·64KB 상한과 보통 파일(링크·클라우드 내려받기 아님) 여부를 먼저 보고 읽는다(`own_posts._read_prefix` — 읽기 전용, 상한 + 1바이트).
    결과가 없으면 '아직 기다리는 중' 이고, 있으면 `content/image_request.validate_result` 로 모양을 엄격히 본다(모르는 칸·겹치는 자리·모르는 상태 거절).
  · **그림 파일 검증** — 완료 결과의 파일마다 상대 경로가 `images/<이름>.<확장자>` 모양인지, 요청 폴더 바로 아래 `images` 폴더(링크 아님) 안의 보통 파일(링크·클라우드 아님)인지,
    크기가 20MB 이하이고 결과에 적힌 바이트 수와 같은지, SHA-256 해시가 결과에 적힌 값과 같은지 본다. 하나라도 걸리면 아무 파일도 넘기지 않고 고정 문장만 낸다.
  · **복원** — 저장한 초안 번호(`dd-…`)와 같은 `draft_id` 를 가진 가장 새 요청을 루트 한 단계 폴더(최대 200개)에서 찾는다(요청 파일만 읽는다 — 그림 파일은 아직 열지 않는다).
  · **실패 기록** — 요청·생성이 실패하면 사용자 데이터 폴더 아래 `image-request-failures.json` 에 `at`(한국 시각)·`stage`(실패 단계)·`kind`(오류 종류)·`request_id` 만 남긴다(최신 먼저 최대 20건, 같은 요청의 같은 상태는 한 번만).
    닫힌 목록의 낱말과 시각뿐이고 오류 문장·경로·요청 글·비밀값은 기록에도 화면으로 나가는 값에도 넣지 않으며, 값은 가림 규칙(`security.mask.mask`)을 한 번 더 거친다. 기록을 쓰지 못해도 본래 요청·오류는 그대로다.
  · 오류는 기존 `CONTENT_INVALID`·`FILE_WRITE_FAILED`·`DISK_FULL` 의 고정 문장이고 경로·파일 이름·글은 오류·`repr` 에 없다. 네트워크·하위 프로세스·표준 출력 0.
"""
from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import secrets
import stat
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..content import image_request as ir
from ..errors import AppError
from ..security import mask, scan
from . import own_posts
from .context import write_json

SUBJECT = "이미지 요청"
WHERE = "이미지 요청 폴더"
FOLDER_NAME = "image-requests"
IMAGES_DIR = "images"
REQUEST_FILE = "request.json"
RESULT_FILE = "result.json"
KST = timezone(timedelta(hours=9))
MAX_SCAN_FOLDERS = 200
FAILURE_FILE = "image-request-failures.json"                 # 사용자 데이터 폴더 아래 — 실패 기록(단계·종류·시각뿐)
FAILURE_SCHEMA = 1
MAX_FAILURES = 20                                            # 기록 파일에 남기는 실패 수(최신 먼저)
KIND_OF_CODE = {"CONTENT_INVALID": ir.KIND_CONTENT_INVALID, "FILE_WRITE_FAILED": ir.KIND_FILE_WRITE_FAILED, "DISK_FULL": ir.KIND_DISK_FULL, "CONTENT_NOT_FOUND": ir.KIND_NOT_FOUND}

_R_ROOT = ir._R_DIR
_R_SECRET = "키처럼 보이는 글이 들어 있어 요청을 보내지 않았어요. 그 부분을 고친 뒤 다시 해 주세요"
_R_WRITE = "이미지 요청 폴더에 쓰지 못했어요. 폴더가 있는지 확인한 뒤 다시 해 주세요"
_R_READ = "저장된 이미지 요청 정보를 읽을 수 없어요"
_R_RESULT = "받은 이미지 파일을 확인할 수 없어 넣지 않았어요"
_R_FORM = "이미지 요청 내용이 올바르지 않아요"

# 요청 폴더를 쓸 수 없는 이유 — 화면·오류 문장에 쓰는 고정 말(경로는 따로 붙인다)
CAUSE_MISSING_DRIVE = "missing_drive"
CAUSE_NOT_WRITABLE = "not_writable"
CAUSE_NOT_DIRECTORY = "not_directory"
CAUSE_INVALID_PATH = "invalid_path"
CAUSE_CREATE_FAILED = "create_failed"
CAUSE_TEXT = {
    CAUSE_MISSING_DRIVE: "이 컴퓨터에 없는 드라이브({drive})를 가리키고 있어요",
    CAUSE_NOT_WRITABLE: "이 폴더에 쓸 권한이 없어요",
    CAUSE_NOT_DIRECTORY: "같은 이름의 파일이 있어 폴더로 쓸 수 없어요",
    CAUSE_INVALID_PATH: "이 컴퓨터의 절대 경로가 아니어서 쓸 수 없어요",
    CAUSE_CREATE_FAILED: "요청 폴더를 만들지 못했어요",
}


@dataclass(frozen=True)
class Reply:
    """결과를 읽어 본 답 — 상태(`queued`·`in_progress`·`completed`·`failed`·`timeout`·`invalid`)와 요청 dict(모르면 None), 실패했으면 그 기록(`failure` — `at`·`stage`·`kind` 뿐). 경로·파일 이름은 없다."""
    state: str
    request: object = None
    failure: object = None


@dataclass(frozen=True)
class RootDiagnosis:
    """요청 폴더 진단 — `ok`, 시도한 `path`, 고정 사유 `reason`(CAUSE_*), 사람이 읽는 `cause`, 지금 쓸 수 있는 대체 폴더 `suggestions`(문자열 경로들).
    만들지는 않는다 — 폴더 만들기는 `create_request` 의 몫이고, `suggestions` 는 사용자가 `이 폴더로 바꾸기` 를 눌렀을 때만 설정에 저장된다."""
    ok: bool
    path: str = ""
    reason: str = ""
    cause: str = ""
    suggestions: tuple = ()


def _refuse(reason):
    return AppError("CONTENT_INVALID", {"항목": f"{SUBJECT} — {reason}"}, detail=reason)


def _lstat(path):
    """링크를 따라가지 않는 상태 정보 또는 None(없음·권한·잘못된 글자 …). OS 오류의 글에는 경로가 들어 있으므로 버린다."""
    try:
        return os.lstat(path)
    except (OSError, ValueError):
        return None


def _link_like(info):
    return own_posts._link_like(info)


def _dir_ok(info):
    return info is not None and stat.S_ISDIR(info.st_mode) and not _link_like(info)


def _file_ok(info):
    """보통 파일이고 링크·정션이 아니며 이 PC 에 내려받은 파일인가(클라우드의 내려받기 표시가 있으면 거절)."""
    return info is not None and stat.S_ISREG(info.st_mode) and not _link_like(info) and not (getattr(info, "st_file_attributes", 0) & own_posts._NOT_LOCAL)


def _read_bytes(path, info, limit):
    """검사를 마친 파일 하나를 상한 + 1바이트까지만 읽는다 → 바이트 또는 None(못 읽었다)."""
    data, reason = own_posts._read_prefix(path, limit + 1, info)
    if reason is not None:
        return None
    return data


def default_root(ctx):
    """요청 루트 기본값 — 윈도는 `E:\\work\\chanceblog-images`, 그 밖은 사용자 데이터 폴더 아래 `image-requests`(만들지 않는다)."""
    if os.name == "nt":
        return Path("E:\\work\\chanceblog-images")
    return Path(ctx.workspace.root) / FOLDER_NAME


def _drive_root(path):
    """`E:\\work` · `E:/work` → `E:\\` — 윈도 드라이브 경로가 아니면 빈 글."""
    match = re.match(r"^([A-Za-z]):", str(path))
    return f"{match.group(1).upper()}:\\" if match else ""


def _drive_exists(drive):
    """드라이브 뿌리(`E:\\`)가 이 PC 에 있는가 — 시험이 바꿔 끼울 수 있게 작은 함수로 둔다."""
    try:
        return os.path.isdir(drive)
    except OSError:
        return False


def _writable(path):
    """쓸 수 있는 폴더인가 — 사전 검사일 뿐이고, 실제 실패는 `mkdir`·쓰기의 OSError 로도 거른다."""
    try:
        return os.access(str(path), os.W_OK)
    except OSError:
        return False


def _nearest_existing(path):
    """가장 가까운 이미 있는 상위 폴더(또는 파일) → `(경로, lstat 정보)` — 하나도 없으면 `(None, None)`."""
    probe = Path(path)
    for _step in range(12):
        info = _lstat(probe)
        if info is not None:
            return probe, info
        parent = probe.parent
        if parent == probe:
            break
        probe = parent
    return None, None


def _is_drive_root(path):
    drive = _drive_root(path)
    return bool(drive) and str(path).rstrip("\\/").casefold() == drive.rstrip("\\/").casefold()


def diagnose_root_path(path, *, check_shape=True):
    """요청 폴더 하나를 만들지 않고 살펴본다 → `RootDiagnosis`(대체 폴더 `suggestions` 는 비어 있다 — `diagnose_root`·`suggest_roots` 가 채운다).
    없는 윈도 드라이브·파일과 이름이 겹침·쓸 권한 없음·일반 오류를 구분하고, 아직 없어도 만들 수 있는 경로는 `ok` 다.
    `check_shape=False` 는 기본값 경로(따로 검사를 거치지 않는 값)에만 쓴다."""
    text = str(path)
    if check_shape and ir.directory_problem(text) is not None:
        return RootDiagnosis(False, text, CAUSE_INVALID_PATH, CAUSE_TEXT[CAUSE_INVALID_PATH])
    drive = _drive_root(text)
    if drive and not _drive_exists(drive):
        letter = drive[:2]
        return RootDiagnosis(False, text, CAUSE_MISSING_DRIVE, CAUSE_TEXT[CAUSE_MISSING_DRIVE].format(drive=letter))
    info = _lstat(text)
    if info is not None:
        if not _dir_ok(info):
            return RootDiagnosis(False, text, CAUSE_NOT_DIRECTORY, CAUSE_TEXT[CAUSE_NOT_DIRECTORY])
        if not _writable(text):
            return RootDiagnosis(False, text, CAUSE_NOT_WRITABLE, CAUSE_TEXT[CAUSE_NOT_WRITABLE])
        return RootDiagnosis(True, text)
    ancestor, ancestor_info = _nearest_existing(text)
    if ancestor_info is None:
        return RootDiagnosis(False, text, CAUSE_CREATE_FAILED, CAUSE_TEXT[CAUSE_CREATE_FAILED])
    if not _dir_ok(ancestor_info):
        return RootDiagnosis(False, text, CAUSE_NOT_DIRECTORY, CAUSE_TEXT[CAUSE_NOT_DIRECTORY])
    if not _is_drive_root(ancestor) and not _writable(ancestor):
        return RootDiagnosis(False, text, CAUSE_NOT_WRITABLE, CAUSE_TEXT[CAUSE_NOT_WRITABLE])
    return RootDiagnosis(True, text)


def _os_error_reason(error):
    """`mkdir` 의 OSError → `CAUSE_*` — 쓰기 권한·디스크 가득·이름 겹침·모름을 나눈다."""
    number = getattr(error, "errno", None)
    winerror = getattr(error, "winerror", None)
    if number in (errno.EACCES, errno.EPERM, errno.EROFS) or winerror == 5:
        return CAUSE_NOT_WRITABLE
    if number == errno.ENOSPC or winerror == 112:
        return "disk_full"
    if number in (errno.ENOTDIR, errno.EEXIST) or winerror in (3, 15, 183):
        return CAUSE_NOT_DIRECTORY
    return CAUSE_CREATE_FAILED


def suggest_roots(ctx, failed=""):
    """지금 쓸 수 있는 대체 요청 폴더 후보 → 문자열 경로 tuple — 존재하는 드라이브·쓸 수 있는 상위 폴더 기준이고 만들지는 않는다.
    홈 폴더 아래 `chanceblog-images`, 윈도는 시스템 드라이브의 `work\\chanceblog-images`, 그 밖에는 사용자 데이터 폴더 아래 `image-requests` 순서다."""
    candidates = []
    try:
        home = Path.home()
    except (RuntimeError, OSError):
        home = None
    if home is not None:
        candidates.append(home / "chanceblog-images")
    if os.name == "nt":
        system_drive = (getattr(home, "drive", "") if home is not None else "") or "C:"
        system_drive = system_drive.rstrip("\\/") or "C:"
        candidates.append(Path(f"{system_drive}\\work\\chanceblog-images"))
    workspace_root = getattr(getattr(ctx, "workspace", None), "root", "")
    if workspace_root:
        candidates.append(Path(workspace_root) / FOLDER_NAME)
    blocked = os.path.normcase(str(failed)) if failed else ""
    found = []
    seen = set()
    for candidate in candidates:
        text = str(candidate)
        key = os.path.normcase(text)
        if key in seen or (blocked and key == blocked):
            continue
        if ir.directory_problem(text) is not None or not diagnose_root_path(text).ok:
            continue
        seen.add(key)
        found.append(text)
    return tuple(found[:3])


def _with_suggestions(ctx, diagnosis):
    if diagnosis.ok:
        return diagnosis
    return RootDiagnosis(False, diagnosis.path, diagnosis.reason, diagnosis.cause, suggest_roots(ctx, diagnosis.path))


def diagnose_root(ctx):
    """지금 설정·기본값이 가리키는 요청 루트 진단 → `RootDiagnosis` — 쓸 수 없으면 경로·이유와 대체 폴더 `suggestions`."""
    chosen = ctx.image_request_dir()
    if chosen:
        if ir.directory_problem(chosen) is not None:
            return RootDiagnosis(False, str(chosen), CAUSE_INVALID_PATH, CAUSE_TEXT[CAUSE_INVALID_PATH], suggest_roots(ctx, str(chosen)))
        root = Path(chosen)
        return _with_suggestions(ctx, diagnose_root_path(root))
    return _with_suggestions(ctx, diagnose_root_path(default_root(ctx), check_shape=False))


def _root_failure(diagnosis):
    """쓸 수 없는 요청 폴더 → 화면이 그대로 보일 오류 — 시도한 경로·이유, 그리고 있으면 대체 폴더를 문장에 담는다(비밀값 없음)."""
    path_text = diagnosis.path
    message = f"이미지 요청 폴더 {path_text} 를 쓸 수 없어요: {diagnosis.cause}"
    suggestion = diagnosis.suggestions[0] if diagnosis.suggestions else ""
    if suggestion:
        message += f". 대신 {suggestion} 폴더를 쓸 수 있어요"
    slots = {"항목": f"{SUBJECT} — {message}", "경로": path_text, "이유": diagnosis.reason}
    if suggestion:
        slots["제안"] = suggestion
    return AppError("CONTENT_INVALID", slots, detail=f"요청 폴더를 쓸 수 없다({diagnosis.reason})")


def root_of(ctx):
    """지금 요청 루트 — `settings.json` 값 > 환경 변수 > 기본값. 모양이 틀리면 `CONTENT_INVALID`(경로는 문장에 없다).
    쓸 수 없는 폴더(없는 드라이브·파일과 겹침·쓰기 권한 없음)면 시도한 경로·이유·대체 폴더를 화면 문장에 담아 `CONTENT_INVALID` 로 거절한다."""
    chosen = ctx.image_request_dir()
    if chosen:
        if ir.directory_problem(chosen) is not None:
            raise _refuse(_R_ROOT)
        diagnosis = diagnose_root_path(Path(chosen))
    else:
        diagnosis = diagnose_root_path(default_root(ctx), check_shape=False)
    if not diagnosis.ok:
        raise _root_failure(_with_suggestions(ctx, diagnosis))
    return Path(diagnosis.path)


def choose_root(ctx, path):
    """사용자가 누른 `이 폴더로 바꾸기` — 고른 대체 폴더를 `settings.json` 의 `image_request_dir` 에 저장하고 그 경로를 돌려준다.
    자동으로는 절대 부르지 않는다: 지금 저장된 값은 사용자가 이 동작을 누를 때만 바뀐다."""
    text = str(path or "").strip()
    diagnosis = diagnose_root_path(text) if text else RootDiagnosis(False, text, CAUSE_INVALID_PATH, CAUSE_TEXT[CAUSE_INVALID_PATH])
    if not diagnosis.ok:
        raise _fail(ctx, _root_failure(_with_suggestions(ctx, diagnosis)), ir.STAGE_PATH, ir.KIND_PATH_UNUSABLE)
    ctx.settings.save_image_request_dir(text)
    return text


def _now(ctx):
    return ctx.now()


def _kst_iso(ctx):
    return _now(ctx).astimezone(KST).isoformat(timespec="seconds")


def new_request_id(ctx):
    """`rq-<YYYYMMDD-HHMMSS>-<무작위 4자리 16진>` — 한국 시각과 무작위 꼬리로 번호를 만든다."""
    stamp = _now(ctx).astimezone(KST).strftime("%Y%m%d-%H%M%S")
    return f"rq-{stamp}-{secrets.token_hex(2)}"


# ---- 실패 기록 --------------------------------------------------------------------------------------------------------------------------
def failure_path(ctx):
    """실패 기록 파일 위치 — `<사용자 데이터 폴더>/image-request-failures.json`. 요청 폴더(쓸 수 없는 곳일 수 있다)와 따로 둔다."""
    return Path(ctx.workspace.root) / FAILURE_FILE


def _clean_token(value, allowed, fallback):
    """닫힌 목록의 값만 남긴다 — 다른 값은 고정 대체값이고 남는 글은 가림 규칙을 한 번 더 거친다(비밀값이 어떤 길로도 기록에 들어오지 않는다)."""
    text = value if isinstance(value, str) and value in allowed else fallback
    return mask.mask(text)


def _failures_from(raw):
    """읽은 JSON → 기록 목록(최신 먼저, 모양이 틀린 항목은 건너뜀)."""
    if not isinstance(raw, dict) or raw.get("schema") != FAILURE_SCHEMA or not isinstance(raw.get("failures"), list):
        return []
    found = []
    for item in raw["failures"][:MAX_FAILURES]:
        if not isinstance(item, dict):
            continue
        record = ir.failure_record(item.get("stage"), item.get("kind"), item.get("at"))
        if record is None:
            continue
        request_id = item.get("request_id", "")
        record["request_id"] = request_id if ir.is_request_id(request_id) else ""
        found.append(record)
    return found


def read_failures(ctx):
    """기록한 실패 목록(최신 먼저, 최대 `MAX_FAILURES`) — 항목은 `at`·`stage`·`kind`·`request_id` 뿐이다(비밀값·글·경로 없음). 없거나 깨진 파일이면 빈 tuple, 읽기만 한다."""
    path = failure_path(ctx)
    try:
        info = os.lstat(path)
    except OSError:
        return ()
    if not _file_ok(info) or info.st_size > 64 * 1024:
        return ()
    data = _read_bytes(path, info, 64 * 1024)
    if data is None:
        return ()
    try:
        raw = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return ()
    return tuple(_failures_from(raw))


def record_failure(ctx, *, stage, kind, request_id="", once=False):
    """실패 하나를 기록한다 → 기록 dict(`at`·`stage`·`kind`·`request_id` 뿐 — 비밀값·오류 문장·글·경로는 없다) 또는 None(기록을 쓰지 못했다 — 본래 일을 막지 않는다).
    단계·종류는 `content/image_request` 의 닫힌 목록의 값만 남기고 모르는 값은 고정 대체값(`other`·`unexpected`)으로 바꾼다. `at` 은 지금 한국 시각(초까지)이다.
    `once=True` — 같은 요청의 같은 단계·종류가 이미 맨 앞에 있으면 또 적지 않는다(5초마다 되풀이되는 상태 확인이 기록을 불리지 않게).
    기록을 만들다·읽다·쓰다 무엇이 걸려도 None 만 돌려준다(부른 쪽의 본래 오류를 바꾸지 않는다)."""
    try:
        record = ir.failure_record(_clean_token(stage, ir.FAILURE_STAGES, ir.STAGE_OTHER), _clean_token(kind, ir.FAILURE_KINDS, ir.KIND_UNEXPECTED), _kst_iso(ctx))
        if record is None:
            return None
        key = request_id if ir.is_request_id(request_id) else ""
        entry = {"at": record["at"], "stage": record["stage"], "kind": record["kind"], "request_id": key}
        failures = list(read_failures(ctx))
        if once and failures and (failures[0]["stage"], failures[0]["kind"], failures[0]["request_id"]) == (entry["stage"], entry["kind"], entry["request_id"]):
            return failures[0]
        write_json(failure_path(ctx), {"schema": FAILURE_SCHEMA, "failures": [entry, *failures[:MAX_FAILURES - 1]]}, unique_temp=True)
    except (AppError, OSError, ValueError, TypeError):
        return None
    return entry


def _fail(ctx, error, stage, kind, request_id="", once=False):
    """서비스 오류에 실패 기록을 달아 돌려준다 — `error.image_failure` 가 그 기록이다(어댑터가 화면에 보일 실패 원인을 읽는 곳). 기록을 못 써도 본래 오류는 그대로 낸다."""
    record = record_failure(ctx, stage=stage, kind=kind, request_id=request_id, once=once)
    if record is not None:
        error.image_failure = record
    return error


def _kind_of(error, stage):
    """서비스 오류 → 닫힌 오류 종류. 경로 검증 단계의 `CONTENT_INVALID` 는 '요청 폴더를 쓸 수 없음'이다."""
    code = str(getattr(error, "code", "") or "")
    if code == "CONTENT_INVALID" and stage == ir.STAGE_PATH:
        return ir.KIND_PATH_UNUSABLE
    return KIND_OF_CODE.get(code, ir.KIND_UNEXPECTED)


# ---- 요청 쓰기 --------------------------------------------------------------------------------------------------------------------------------
def _secret_reason(request):
    """요청에 실리는 모든 글에서 키·토큰 모양을 찾는다 → 있으면 고정 사유, 없으면 None."""
    fields = {"글 제목": request["title"], "한 줄 요약": request["summary"], "글 유형": request["post_type"], "블로그": request["blog"]}
    for index, heading in enumerate(request["headings"]):
        fields[f"소제목 {index + 1}"] = heading
    for index, keyword in enumerate(request["keywords"]):
        fields[f"키워드 {index + 1}"] = keyword
    for item in request["slots"]:
        fields[f"그림 자리 {item['slot']} 이름"] = item["label"]
        if item["heading"]:
            fields[f"그림 자리 {item['slot']} 소제목"] = item["heading"]
    found = scan.scan_fields(fields)
    return _R_SECRET if found else None


def create_request(ctx, spec):
    """요청 하나를 만들어 `<루트>/<request_id>/request.json` 에 원자적으로 쓴다 → 정규화한 요청 dict.

    `spec` 은 화면이 정한 값(`draft_id`·`title`·`summary`·`headings`·`selected_headings`·`style`·`tone`·`blog`·`post_type`·`keywords`)이다.
    키·토큰 모양이 있거나 루트가 링크·파일이면 폴더를 만들지 않고 거절한다. 새 요청은 늘 새 `request_id`(새 폴더)라 앞의 요청·결과를 덮지 않는다.
    실패하면 실패 단계(`경로 검증`·`요청 내용 검사`·`요청 저장`)와 오류 종류를 기록하고 그 기록을 오류에 달아 낸다."""
    if not isinstance(spec, dict):
        raise _fail(ctx, _refuse(_R_FORM), ir.STAGE_REQUEST, ir.KIND_CONTENT_INVALID)
    try:
        root = root_of(ctx)
    except AppError as error:
        raise _fail(ctx, error, ir.STAGE_PATH, _kind_of(error, ir.STAGE_PATH)) from None
    try:
        request = ir.build_request(request_id=new_request_id(ctx), draft_id=spec.get("draft_id", ""), title=spec.get("title", ""), summary=spec.get("summary", ""),
                                   headings=spec.get("headings", ()), selected_headings=spec.get("selected_headings", ()), style_preset=spec.get("style_preset", ir.DEFAULT_PRESET),
                                   tone=spec.get("tone", ir.DEFAULT_TONE), blog=spec.get("blog", ""), post_type=spec.get("post_type", ""), keywords=spec.get("keywords", ()),
                                   requested_at=_kst_iso(ctx))
    except AppError as error:
        raise _fail(ctx, error, ir.STAGE_REQUEST, _kind_of(error, ir.STAGE_REQUEST)) from None
    reason = _secret_reason(request)
    if reason is not None:
        raise _fail(ctx, _refuse(reason), ir.STAGE_REQUEST, ir.KIND_CONTENT_INVALID)
    info = _lstat(root)
    if info is not None and not _dir_ok(info):
        raise _fail(ctx, _root_failure(_with_suggestions(ctx, RootDiagnosis(False, str(root), CAUSE_NOT_DIRECTORY, CAUSE_TEXT[CAUSE_NOT_DIRECTORY]))), ir.STAGE_SAVE, ir.KIND_PATH_UNUSABLE)
    try:
        root.mkdir(parents=True, exist_ok=True)                     # 루트·요청 폴더 만들기(허용: 이 함수의 mkdir 하나뿐)
    except OSError as error:
        reason = _os_error_reason(error)
        if reason == "disk_full":
            raise _fail(ctx, AppError("DISK_FULL", {"경로": WHERE}, detail="이미지 요청 폴더를 만들지 못했다"), ir.STAGE_SAVE, ir.KIND_DISK_FULL) from None
        cause = CAUSE_TEXT.get(reason, CAUSE_TEXT[CAUSE_CREATE_FAILED])
        raise _fail(ctx, _root_failure(_with_suggestions(ctx, RootDiagnosis(False, str(root), reason, cause))), ir.STAGE_SAVE, ir.KIND_PATH_UNUSABLE) from None
    folder = None
    for _attempt in range(5):
        request = dict(request, request_id=new_request_id(ctx))
        candidate = root / request["request_id"]
        try:
            candidate.mkdir(exist_ok=False)
        except FileExistsError:
            continue
        except OSError as error:
            reason = _os_error_reason(error)
            if reason == "disk_full":
                raise _fail(ctx, AppError("DISK_FULL", {"경로": WHERE}, detail="이미지 요청 폴더를 만들지 못했다"), ir.STAGE_SAVE, ir.KIND_DISK_FULL) from None
            cause = CAUSE_TEXT.get(reason, CAUSE_TEXT[CAUSE_CREATE_FAILED])
            raise _fail(ctx, _root_failure(_with_suggestions(ctx, RootDiagnosis(False, str(root), reason, cause))), ir.STAGE_SAVE, ir.KIND_PATH_UNUSABLE) from None
        folder = candidate
        break
    if folder is None:
        raise _fail(ctx, AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="이미지 요청 폴더 이름을 정하지 못했다"), ir.STAGE_SAVE, ir.KIND_FILE_WRITE_FAILED)
    written = None
    try:
        write_json(folder / REQUEST_FILE, request, unique_temp=True)
    except AppError as error:
        written = error.code
        error.__traceback__ = None
    if written is not None:
        code = "DISK_FULL" if written == "DISK_FULL" else "FILE_WRITE_FAILED"
        kind = ir.KIND_DISK_FULL if code == "DISK_FULL" else ir.KIND_FILE_WRITE_FAILED
        raise _fail(ctx, AppError(code, {"경로": WHERE}, detail="이미지 요청 파일을 쓰지 못했다"), ir.STAGE_SAVE, kind)
    return request


def retry_request(ctx, request):
    """같은 초안·같은 값으로 새 이미지 요청을 보낸다 → 새 요청 dict(새 `request_id` = 새 폴더, 앞 요청 폴더는 그대로 남는다).
    `request` 는 앞서 보낸(또는 불러온) 요청 dict다 — 모양이 틀리면 `CONTENT_INVALID`, 실패 단계·종류는 `create_request` 와 같다."""
    if not isinstance(request, dict):
        raise _fail(ctx, _refuse(_R_FORM), ir.STAGE_REQUEST, ir.KIND_CONTENT_INVALID)
    try:
        ir.validate_request(request)
    except AppError as error:
        raise _fail(ctx, error, ir.STAGE_REQUEST, _kind_of(error, ir.STAGE_REQUEST)) from None
    chosen = [item["heading"] for item in request["slots"] if item["slot"] != ir.THUMB_SLOT and item["heading"]]
    spec = {"draft_id": request["draft_id"], "title": request["title"], "summary": request["summary"], "headings": tuple(request["headings"]), "selected_headings": tuple(chosen),
            "style_preset": request["style_preset"], "tone": request["tone"], "blog": request["blog"], "post_type": request["post_type"], "keywords": tuple(request["keywords"])}
    return create_request(ctx, spec)


# ---- 결과 읽기·검증 ----------------------------------------------------------------------------------------------------------------------------
def _folder_of(root, request_id):
    """요청 폴더 상태 → `(경로, 문제)` — 문제는 `없음`·`ok`·`invalid`."""
    info = _lstat(root)
    if info is None:
        return None, "none"
    if not _dir_ok(info):
        return None, "invalid"
    folder = root / request_id
    folder_info = _lstat(folder)
    if folder_info is None:
        return None, "none"
    if not _dir_ok(folder_info):
        return None, "invalid"
    return folder, "ok"


def _read_result_file(folder, request_id, request):
    """`result.json` 을 읽는다 → `(결과 dict 또는 None, 상태)` — 상태는 `none`(파일 없음)·`ok`·`invalid`."""
    path = folder / RESULT_FILE
    info = _lstat(path)
    if info is None:
        return None, "none"
    if not _file_ok(info) or info.st_size > ir.MAX_RESULT_BYTES:
        return None, "invalid"
    data = _read_bytes(path, info, ir.MAX_RESULT_BYTES)
    if data is None:
        return None, "invalid"
    try:
        result = ir.result_from_text(data.decode("utf-8"), request)
    except (AppError, UnicodeDecodeError):
        return None, "invalid"
    return result, "ok"


def check(ctx, request_id, request, now=None):
    """요청 하나의 지금 상태 → `Reply(state, request, failure)`. 상태는 `queued`·`in_progress`·`completed`·`failed`·`timeout`·`invalid`.

    결과 파일이 없거나 아직 `queued`/`in_progress` 면 10분(D-1206) 기준으로 시간 초과를 판정하고, 모양이 틀린 결과·잘못된 요청 번호는 `invalid` 다(파일은 건드리지 않는다).
    `failed`(크루가 만들지 못함)·`timeout`(응답 대기)·`invalid`(결과 읽기)면 그 실패를 기록하고 `Reply.failure` 로 돌려준다(같은 요청의 같은 상태는 한 번만 기록)."""
    if not ir.is_request_id(request_id) or not isinstance(request, dict) or request.get("request_id") != request_id:
        return Reply("invalid", None, record_failure(ctx, stage=ir.STAGE_REQUEST, kind=ir.KIND_CONTENT_INVALID, once=True))
    try:
        ir.validate_request(request)
    except AppError:
        return Reply("invalid", None, record_failure(ctx, stage=ir.STAGE_REQUEST, kind=ir.KIND_CONTENT_INVALID, request_id=request_id, once=True))
    try:
        root = root_of(ctx)
    except AppError as error:
        raise _fail(ctx, error, ir.STAGE_PATH, _kind_of(error, ir.STAGE_PATH), request_id=request_id) from None
    folder, problem = _folder_of(root, request_id)
    if problem == "invalid":
        return Reply("invalid", request, record_failure(ctx, stage=ir.STAGE_RESULT, kind=ir.KIND_RESULT_INVALID, request_id=request_id, once=True))
    if problem == "none":
        result = None
    else:
        result, state = _read_result_file(folder, request_id, request)
        if state == "invalid":
            return Reply("invalid", request, record_failure(ctx, stage=ir.STAGE_RESULT, kind=ir.KIND_RESULT_INVALID, request_id=request_id, once=True))
    moment = now if now is not None else _now(ctx)
    try:
        state = ir.state_of(request, result, moment)
    except AppError:
        return Reply("invalid", request, record_failure(ctx, stage=ir.STAGE_RESULT, kind=ir.KIND_RESULT_INVALID, request_id=request_id, once=True))
    failure = None
    if state == "timeout":
        failure = record_failure(ctx, stage=ir.STAGE_WAIT, kind=ir.KIND_TIMEOUT, request_id=request_id, once=True)
    elif state == "failed":
        failure = record_failure(ctx, stage=ir.STAGE_GENERATE, kind=ir.KIND_CREW_FAILED, request_id=request_id, once=True)
    return Reply(state, request, failure)


def verified_files(ctx, request_id, request, now=None):
    """완료된 결과의 그림 파일들을 **다시 검증**해 `(파일 정보 dict, …)` 로 돌려준다 — 항목은 `path`(절대 경로)·`slot`·`heading`·`alt`.

    결과가 없거나 완료가 아니면 `CONTENT_INVALID`. 파일마다 상대 경로 모양·`images` 폴더 안 보통 파일(링크·클라우드 아님)·20MB 이하·바이트 수 일치·SHA-256 일치를 본다.
    하나라도 걸리면 아무것도 돌려주지 않고 `받은 이미지 파일을 확인할 수 없어 넣지 않았어요` 로 거절한다. 거절하면 실패 단계(`결과 읽기`)와 오류 종류(결과 모양이 틀림·받은 그림이 결과와 다름)를 기록하고 오류에 단다."""
    key = request_id if ir.is_request_id(request_id) else ""

    def refuse(kind):
        return _fail(ctx, _refuse(_R_RESULT), ir.STAGE_RESULT, kind, request_id=key)

    if not ir.is_request_id(request_id) or not isinstance(request, dict):
        raise refuse(ir.KIND_RESULT_INVALID)
    try:
        ir.validate_request(request)
    except AppError:
        raise refuse(ir.KIND_RESULT_INVALID) from None
    try:
        root = root_of(ctx)
    except AppError as error:
        raise _fail(ctx, error, ir.STAGE_PATH, _kind_of(error, ir.STAGE_PATH), request_id=key) from None
    folder, problem = _folder_of(root, request_id)
    if problem != "ok":
        raise refuse(ir.KIND_RESULT_INVALID)
    result, state = _read_result_file(folder, request_id, request)
    if state != "ok" or result["status"] != "completed":
        raise refuse(ir.KIND_RESULT_INVALID)
    images = folder / IMAGES_DIR
    if not _dir_ok(_lstat(images)):
        raise refuse(ir.KIND_RESULT_INVALID)
    by_slot = {item["slot"]: item for item in result["files"]}
    order = {slot: index for index, slot in enumerate(ir.slot_names(request))}
    found = []
    for slot in sorted(by_slot, key=lambda name: order[name]):
        raw = by_slot[slot]
        relative = raw["path"]
        if ir.FILE_PATH.fullmatch(relative) is None or not relative.startswith(IMAGES_DIR + "/"):
            raise refuse(ir.KIND_RESULT_INVALID)
        name = relative[len(IMAGES_DIR) + 1:]
        if "/" in name or "\\" in name or name in (".", ".."):
            raise refuse(ir.KIND_RESULT_INVALID)
        path = images / name
        info = _lstat(path)
        if not _file_ok(info) or info.st_size > ir.MAX_FILE_BYTES or info.st_size != raw["bytes"]:
            raise refuse(ir.KIND_FILE_MISMATCH)
        data = _read_bytes(path, info, raw["bytes"])
        if data is None or len(data) != raw["bytes"] or hashlib.sha256(data).hexdigest() != raw["sha256"]:
            raise refuse(ir.KIND_FILE_MISMATCH)
        chosen = next(item for item in request["slots"] if item["slot"] == slot)
        found.append({"path": str(path), "slot": slot, "heading": chosen["heading"], "alt": raw["alt"], "aspect_ratio": chosen["aspect_ratio"], "target_size": chosen["target_size"]})
    if len(found) != len(ir.slot_names(request)):
        raise refuse(ir.KIND_RESULT_INVALID)
    return tuple(found)


# ---- 복원 --------------------------------------------------------------------------------------------------------------------------------------
def _read_request_file(path):
    """`request.json` 하나를 읽는다 → 요청 dict 또는 None(없음·모양 틀림·너무 큼·링크)."""
    info = _lstat(path)
    if not _file_ok(info) or info.st_size > ir.MAX_REQUEST_BYTES:
        return None
    data = _read_bytes(path, info, ir.MAX_REQUEST_BYTES)
    if data is None:
        return None
    try:
        return ir.request_from_text(data.decode("utf-8"))
    except (AppError, UnicodeDecodeError):
        return None


def find_latest_for_draft(ctx, draft_id):
    """저장한 초안 번호와 같은 `draft_id` 를 가진 가장 새 요청(요청 dict) 또는 None. 루트 한 단계 폴더만, 최대 200개, 링크 폴더는 건너뛴다."""
    if not isinstance(draft_id, str) or not draft_id or not ir.is_draft_id(draft_id):
        return None
    try:
        root = root_of(ctx)
    except AppError as error:
        raise _fail(ctx, error, ir.STAGE_PATH, _kind_of(error, ir.STAGE_PATH)) from None
    if not _dir_ok(_lstat(root)):
        return None
    names = []
    try:
        with os.scandir(root) as entries:
            for entry in entries:
                if ir.is_request_id(entry.name) and entry.is_dir(follow_symlinks=False):
                    names.append(entry.name)
    except OSError:
        return None
    names.sort(reverse=True)
    for name in names[:MAX_SCAN_FOLDERS]:
        request = _read_request_file(root / name / REQUEST_FILE)
        if request is not None and request["request_id"] == name and request["draft_id"] == draft_id:
            return request
    return None


__all__ = ["FAILURE_FILE", "MAX_FAILURES", "Reply", "RootDiagnosis", "check", "choose_root", "create_request", "default_root", "diagnose_root", "diagnose_root_path", "failure_path", "find_latest_for_draft", "new_request_id", "read_failures", "record_failure",
           "retry_request", "root_of", "suggest_roots", "verified_files"]
