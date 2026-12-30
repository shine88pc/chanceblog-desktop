"""크루 이미지 요청 보관·확인(서비스) — `chanceblog-desktop` 이 이 PC 안의 로컬 폴더에 요청 파일 하나를 원자적으로 쓰고, 크루가 채운 결과 파일과 그림 파일을 **믿지 않고 다시 검증**한다.

규칙(모두 fail closed — 의심스러우면 쓰지도 읽지도 않고 고정 문장으로 거절한다):
  · **위치** — 요청 루트(`root_of`)는 `settings.json` 의 `image_request_dir` > 환경 변수 `CHANCEBLOG_IMAGES_DIR` > 기본값(윈도는 `E:\\work\\chanceblog-images`, 그 밖은 사용자 데이터 폴더 아래 `image-requests`)이다.
    요청 하나는 `<루트>/<request_id>/` 폴더 하나이고, 그 안 `request.json`(앱이 씀) · `images/…` · `result.json`(크루·에이전트가 씀)만 본다.
    `request_id` 는 정해진 모양(`content/image_request.is_request_id`)만 폴더 이름이 된다 — 사용자가 준 글자는 어떤 경우에도 경로가 되지 않는다.
  · **쓰기** — 요청 파일은 `security.scan` 으로 키·토큰 모양을 먼저 검사하고(찾으면 폴더도 만들지 않는다) `context.write_json(unique_temp=True)` 로 원자적으로 쓴다.
    루트·요청 폴더가 링크(윈도의 정션 포함)이거나 폴더가 아니면 거절하고, 쓰기 실패 문장에는 실제 경로 대신 고정 이름 `이미지 요청 폴더` 만 쓴다.
  · **읽기** — 요청·결과 파일은 16KB·64KB 상한과 보통 파일(링크·클라우드 내려받기 아님) 여부를 먼저 보고 읽는다(`own_posts._read_prefix` — 읽기 전용, 상한 + 1바이트).
    결과가 없으면 '아직 기다리는 중' 이고, 있으면 `content/image_request.validate_result` 로 모양을 엄격히 본다(모르는 칸·겹치는 자리·모르는 상태 거절).
  · **그림 파일 검증** — 완료 결과의 파일마다 상대 경로가 `images/<이름>.<확장자>` 모양인지, 요청 폴더 바로 아래 `images` 폴더(링크 아님) 안의 보통 파일(링크·클라우드 아님)인지,
    크기가 20MB 이하이고 결과에 적힌 바이트 수와 같은지, SHA-256 해시가 결과에 적힌 값과 같은지 본다. 하나라도 걸리면 아무 파일도 넘기지 않고 고정 문장만 낸다.
  · **복원** — 저장한 초안 번호(`dd-…`)와 같은 `draft_id` 를 가진 가장 새 요청을 루트 한 단계 폴더(최대 200개)에서 찾는다(요청 파일만 읽는다 — 그림 파일은 아직 열지 않는다).
  · 오류는 기존 `CONTENT_INVALID`·`FILE_WRITE_FAILED`·`DISK_FULL` 의 고정 문장이고 경로·파일 이름·글은 오류·`repr` 에 없다. 네트워크·하위 프로세스·표준 출력 0.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..content import image_request as ir
from ..errors import AppError
from ..security import scan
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

_R_ROOT = ir._R_DIR
_R_SECRET = "키처럼 보이는 글이 들어 있어 요청을 보내지 않았어요. 그 부분을 고친 뒤 다시 해 주세요"
_R_WRITE = "이미지 요청 폴더에 쓰지 못했어요. 폴더가 있는지 확인한 뒤 다시 해 주세요"
_R_READ = "저장된 이미지 요청 정보를 읽을 수 없어요"
_R_RESULT = "받은 이미지 파일을 확인할 수 없어 넣지 않았어요"
_R_FORM = "이미지 요청 내용이 올바르지 않아요"


@dataclass(frozen=True)
class Reply:
    """결과를 읽어 본 답 — 상태(`queued`·`in_progress`·`completed`·`failed`·`timeout`·`invalid`)와 요청 dict(모르면 None). 경로·파일 이름은 없다."""
    state: str
    request: object = None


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


def root_of(ctx):
    """지금 요청 루트 — `settings.json` 값 > 환경 변수 > 기본값. 모양이 틀리면 `CONTENT_INVALID`(경로는 문장에 없다)."""
    chosen = ctx.image_request_dir()
    if chosen:
        if ir.directory_problem(chosen) is not None:
            raise _refuse(_R_ROOT)
        return Path(chosen)
    return default_root(ctx)


def _now(ctx):
    return ctx.now()


def _kst_iso(ctx):
    return _now(ctx).astimezone(KST).isoformat(timespec="seconds")


def new_request_id(ctx):
    """`rq-<YYYYMMDD-HHMMSS>-<무작위 4자리 16진>` — 한국 시각과 무작위 꼬리로 번호를 만든다."""
    stamp = _now(ctx).astimezone(KST).strftime("%Y%m%d-%H%M%S")
    return f"rq-{stamp}-{secrets.token_hex(2)}"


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
    키·토큰 모양이 있거나 루트가 링크·파일이면 폴더를 만들지 않고 거절한다. 새 요청은 늘 새 `request_id`(새 폴더)라 앞의 요청·결과를 덮지 않는다."""
    if not isinstance(spec, dict):
        raise _refuse(_R_FORM)
    root = root_of(ctx)
    try:
        request = ir.build_request(request_id=new_request_id(ctx), draft_id=spec.get("draft_id", ""), title=spec.get("title", ""), summary=spec.get("summary", ""),
                                   headings=spec.get("headings", ()), selected_headings=spec.get("selected_headings", ()), style_preset=spec.get("style_preset", ir.DEFAULT_PRESET),
                                   tone=spec.get("tone", ir.DEFAULT_TONE), blog=spec.get("blog", ""), post_type=spec.get("post_type", ""), keywords=spec.get("keywords", ()),
                                   requested_at=_kst_iso(ctx))
    except AppError:
        raise
    reason = _secret_reason(request)
    if reason is not None:
        raise _refuse(reason)
    info = _lstat(root)
    if info is not None and not _dir_ok(info):
        raise _refuse(_R_ROOT)
    failed = ""
    try:
        root.mkdir(parents=True, exist_ok=True)                     # 루트·요청 폴더 만들기(허용: 이 함수의 mkdir 하나뿐)
    except OSError:
        failed = "root"
    if failed:
        raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="이미지 요청 폴더를 만들지 못했다")
    folder = None
    for _attempt in range(5):
        request = dict(request, request_id=new_request_id(ctx))
        candidate = root / request["request_id"]
        try:
            candidate.mkdir(exist_ok=False)
        except FileExistsError:
            continue
        except OSError:
            raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="이미지 요청 폴더를 만들지 못했다") from None
        folder = candidate
        break
    if folder is None:
        raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="이미지 요청 폴더 이름을 정하지 못했다")
    written = None
    try:
        write_json(folder / REQUEST_FILE, request, unique_temp=True)
    except AppError as error:
        written = error.code
        error.__traceback__ = None
    if written is not None:
        code = "DISK_FULL" if written == "DISK_FULL" else "FILE_WRITE_FAILED"
        raise AppError(code, {"경로": WHERE}, detail="이미지 요청 파일을 쓰지 못했다")
    return request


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
    """요청 하나의 지금 상태 → `Reply(state, request)`. 상태는 `queued`·`in_progress`·`completed`·`failed`·`timeout`·`invalid`.

    결과 파일이 없거나 아직 `queued`/`in_progress` 면 10분(D-1206) 기준으로 시간 초과를 판정하고, 모양이 틀린 결과·잘못된 요청 번호는 `invalid` 다(파일은 건드리지 않는다)."""
    if not ir.is_request_id(request_id) or not isinstance(request, dict) or request.get("request_id") != request_id:
        return Reply("invalid", None)
    try:
        ir.validate_request(request)
    except AppError:
        return Reply("invalid", None)
    root = root_of(ctx)
    folder, problem = _folder_of(root, request_id)
    if problem == "invalid":
        return Reply("invalid", request)
    if problem == "none":
        result = None
    else:
        result, state = _read_result_file(folder, request_id, request)
        if state == "invalid":
            return Reply("invalid", request)
    moment = now if now is not None else _now(ctx)
    try:
        state = ir.state_of(request, result, moment)
    except AppError:
        return Reply("invalid", request)
    return Reply(state, request)


def verified_files(ctx, request_id, request, now=None):
    """완료된 결과의 그림 파일들을 **다시 검증**해 `(파일 정보 dict, …)` 로 돌려준다 — 항목은 `path`(절대 경로)·`slot`·`heading`·`alt`.

    결과가 없거나 완료가 아니면 `CONTENT_INVALID`. 파일마다 상대 경로 모양·`images` 폴더 안 보통 파일(링크·클라우드 아님)·20MB 이하·바이트 수 일치·SHA-256 일치를 본다.
    하나라도 걸리면 아무것도 돌려주지 않고 `받은 이미지 파일을 확인할 수 없어 넣지 않았어요` 로 거절한다."""
    if not ir.is_request_id(request_id) or not isinstance(request, dict):
        raise _refuse(_R_RESULT)
    try:
        ir.validate_request(request)
    except AppError:
        raise _refuse(_R_RESULT) from None
    root = root_of(ctx)
    folder, problem = _folder_of(root, request_id)
    if problem != "ok":
        raise _refuse(_R_RESULT)
    result, state = _read_result_file(folder, request_id, request)
    if state != "ok" or result["status"] != "completed":
        raise _refuse(_R_RESULT)
    images = folder / IMAGES_DIR
    if not _dir_ok(_lstat(images)):
        raise _refuse(_R_RESULT)
    by_slot = {item["slot"]: item for item in result["files"]}
    order = {slot: index for index, slot in enumerate(ir.slot_names(request))}
    found = []
    for slot in sorted(by_slot, key=lambda name: order[name]):
        raw = by_slot[slot]
        relative = raw["path"]
        if ir.FILE_PATH.fullmatch(relative) is None or not relative.startswith(IMAGES_DIR + "/"):
            raise _refuse(_R_RESULT)
        name = relative[len(IMAGES_DIR) + 1:]
        if "/" in name or "\\" in name or name in (".", ".."):
            raise _refuse(_R_RESULT)
        path = images / name
        info = _lstat(path)
        if not _file_ok(info) or info.st_size > ir.MAX_FILE_BYTES or info.st_size != raw["bytes"]:
            raise _refuse(_R_RESULT)
        data = _read_bytes(path, info, raw["bytes"])
        if data is None or len(data) != raw["bytes"] or hashlib.sha256(data).hexdigest() != raw["sha256"]:
            raise _refuse(_R_RESULT)
        chosen = next(item for item in request["slots"] if item["slot"] == slot)
        found.append({"path": str(path), "slot": slot, "heading": chosen["heading"], "alt": raw["alt"], "aspect_ratio": chosen["aspect_ratio"], "target_size": chosen["target_size"]})
    if len(found) != len(ir.slot_names(request)):
        raise _refuse(_R_RESULT)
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
    root = root_of(ctx)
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


__all__ = ["Reply", "check", "create_request", "default_root", "find_latest_for_draft", "new_request_id", "root_of", "verified_files"]
