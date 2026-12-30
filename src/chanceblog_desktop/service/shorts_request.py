"""블로그 '쇼츠로 보내기' 요청 보관·확인(서비스) — `chanceblog-desktop` 이 이 PC 안의 로컬 폴더에 요청 파일 하나를 원자적으로 쓰고, 크루가 채운 결과를 **믿지 않고 다시 검증**한다.

규칙(모두 fail closed — 의심스러우면 쓰지도 읽지도 않고 고정 문장으로 거절한다):
  · **위치** — 요청 루트(`root_of`)는 `settings.json` 의 `shorts_request_dir` > 환경 변수 `CREW_SHORTS_DIR` > 기본값(윈도는 `D:\\\\CrewShorts`,
    그 밖은 사용자 데이터 폴더 아래 `crew-shorts`)이다. 요청 하나는 `<루트>/<request_id>/` 폴더 하나이고, 그 안 `request.json`(앱이 씀) · `result.json`(크루가 씀)만 본다
    (`out/`·`work/` 폴더는 크루·렌더러가 만든다 — 앱은 만들지도 지우지도 않는다).
    `request_id` 는 정해진 모양(`content/shorts_request.is_request_id`)만 폴더 이름이 된다 — 사용자가 준 글자는 어떤 경우에도 경로가 되지 않는다.
  · **쓰기** — 제목·본문으로 대본 3~14문장을 만들고, 고른 사진·영상은 복사하지 않고 이 PC 의 절대 경로만 싣는다(업로드 0).
    재료마다 모양(`content/shorts_request.material_path_problem`)·보통 파일(링크·정션·클라우드 내려받기 아님)·300MB 이하·전체 1GB 이하를 본다.
    요청 파일은 `security.scan` 으로 제목·대본 문장의 키·토큰 모양을 먼저 검사하고(찾으면 폴더도 만들지 않는다) `context.write_json(unique_temp=True)` 로 원자적으로 쓴다.
    루트·요청 폴더가 링크(윈도의 정션 포함)이거나 폴더가 아니면 거절하고, 쓰기 실패 문장에는 실제 경로 대신 고정 이름 `쇼츠 요청 폴더` 만 쓴다.
  · **읽기** — 요청·결과 파일은 64KB·128KB 상한과 보통 파일(링크·클라우드 내려받기 아님) 여부를 먼저 보고 읽는다(`own_posts._read_prefix` — 읽기 전용, 상한 + 1바이트).
    결과가 없으면 '아직 기다리는 중' 이고, 있으면 `content/shorts_request.validate_result` 로 모양을 엄격히 본다(모르는 칸·모르는 상태·단계·비용 0 아님 거절).
  · **산출물 확인** — 완료 결과의 `out/short.mp4` 가 요청 폴더 바로 아래 `out` 폴더(링크 아님) 안의 보통 파일(링크·클라우드 아님)이고 결과에 적힌 바이트 수와 같은지 본다(내용은 읽지 않는다).
  · **보낸 요청 기억** — 보낼 때 `<사용자 데이터 폴더>/crew-shorts/pending.json` 한 파일(`chanceblog.shorts-pending/1`)에 요청 번호·요청 시각을 원자적으로 쓴다(D-1206).
    앱을 다시 켜면 이 번호로 결과를 이어서 확인한다. 새 요청을 보내면 새 번호로 바뀌고, 그만두기(`clear_pending`)는 이 파일 하나만 지운다.
  · 오류는 기존 `CONTENT_INVALID`·`FILE_WRITE_FAILED`·`DISK_FULL` 의 고정 문장이고 경로·파일 이름·글은 오류·`repr` 에 없다. 네트워크·하위 프로세스·표준 출력 0.
"""
from __future__ import annotations

import json
import os
import secrets
import stat
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..content import shorts_request as sr
from ..errors import AppError
from ..security import scan
from . import own_posts
from .context import write_json

SUBJECT = "쇼츠 요청"
WHERE = "쇼츠 요청 폴더"
FOLDER_NAME = "crew-shorts"
REQUEST_FILE = "request.json"
RESULT_FILE = "result.json"
PENDING_FILE = "pending.json"
PENDING_SCHEMA = "chanceblog.shorts-pending/1"
MAX_PENDING_BYTES = 4 * 1024
PENDING_KEYS = ("schema", "request_id", "requested_at")
OUTPUT_DIR = "out"
OUTPUT_NAME = "short.mp4"
KST = timezone(timedelta(hours=9))
MAX_MATERIAL_BYTES = 300 * 1024 * 1024
MAX_TOTAL_BYTES = 1024 * 1024 * 1024
MAX_OUTPUT_BYTES = 4 * 1024 * 1024 * 1024

_R_ROOT = sr._R_DIR
_R_SECRET = "키처럼 보이는 글이 들어 있어 쇼츠 요청을 보내지 않았어요. 그 부분을 고친 뒤 다시 해 주세요"
_R_WRITE = "쇼츠 요청 폴더에 쓰지 못했어요. 폴더가 있는지 확인한 뒤 다시 해 주세요"
_R_RESULT = "받은 쇼츠 결과를 확인할 수 없어요"
_R_FORM = "쇼츠 요청 내용이 올바르지 않아요"
_R_MATERIAL = "쇼츠에 보낼 사진·영상 파일을 읽을 수 없어요. 파일이 그대로 있는지 확인해 주세요"
_R_MATERIAL_BIG = "쇼츠에 보낼 사진·영상 파일이 너무 커요(파일마다 300MB, 모두 합쳐 1GB까지)"
_R_OUTPUT = "완성된 쇼츠 영상 파일을 확인할 수 없어요"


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
    """요청 루트 기본값 — 윈도는 `D:\\\\CrewShorts`, 그 밖은 사용자 데이터 폴더 아래 `crew-shorts`(만들지 않는다)."""
    if os.name == "nt":
        return Path("D:\\CrewShorts")
    return Path(ctx.workspace.root) / FOLDER_NAME


def root_of(ctx):
    """지금 요청 루트 — `settings.json` 값 > 환경 변수 `CREW_SHORTS_DIR` > 기본값. 모양이 틀리면 `CONTENT_INVALID`(경로는 문장에 없다)."""
    chosen = ctx.shorts_request_dir()
    if chosen:
        if sr.directory_problem(chosen) is not None:
            raise _refuse(_R_ROOT)
        return Path(chosen)
    return default_root(ctx)


def _now(ctx):
    return ctx.now()


def _kst_iso(ctx):
    return _now(ctx).astimezone(KST).isoformat(timespec="seconds")


def new_request_id(ctx):
    """`vd-<YYYYMMDD-HHMMSS>-<무작위 4자리 16진>` — 한국 시각과 무작위 꼬리로 번호를 만든다."""
    stamp = _now(ctx).astimezone(KST).strftime("%Y%m%d-%H%M%S")
    return f"vd-{stamp}-{secrets.token_hex(2)}"


def pending_path(ctx):
    """보낸 요청 번호를 기억하는 파일 — `<사용자 데이터 폴더>/crew-shorts/pending.json`(D-1206, 사진 글감의 pending.json 과 같은 모양)."""
    return Path(ctx.workspace.root) / FOLDER_NAME / PENDING_FILE


# ---- 보낸 요청 번호 기억(D-1206 — 앱을 껐다 켜도 대기·완료 상태를 되살린다) -------------------------------------------------------------
def save_pending(ctx, request_id, requested_at):
    """보낸 요청 번호를 `pending.json` 에 원자적으로 적는다. 링크·폴더처럼 쓸 수 없는 자리면 거절한다."""
    if not sr.is_request_id(request_id):
        raise _refuse(_R_FORM)
    path = pending_path(ctx)
    folder = path.parent
    info = _lstat(folder)
    if info is not None and not _dir_ok(info):
        raise _refuse(_R_ROOT)
    pending_info = _lstat(path)
    if pending_info is not None and not _file_ok(pending_info):
        raise _refuse(_R_ROOT)
    payload = {"schema": PENDING_SCHEMA, "request_id": request_id, "requested_at": requested_at}
    try:
        write_json(path, payload, unique_temp=True)
    except AppError as error:
        code = "DISK_FULL" if error.code == "DISK_FULL" else "FILE_WRITE_FAILED"
        error.__traceback__ = None
        raise AppError(code, {"경로": WHERE}, detail="보낸 요청 번호를 적지 못했다") from None
    return payload


def read_pending(ctx):
    """`pending.json` → `{schema, request_id, requested_at}` 또는 None(없음·모양 틀림·링크·너무 큼)."""
    path = pending_path(ctx)
    info = _lstat(path)
    if not _file_ok(info) or info.st_size > MAX_PENDING_BYTES:
        return None
    data = _read_bytes(path, info, MAX_PENDING_BYTES)
    if data is None:
        return None
    try:
        found = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(found, dict) or set(found) != set(PENDING_KEYS) or found.get("schema") != PENDING_SCHEMA:
        return None
    if not sr.is_request_id(found.get("request_id")) or sr.time_problem(found.get("requested_at")) is not None:
        return None
    return found


def clear_pending(ctx):
    """`pending.json` 을 지운다 → 지웠으면 True. 링크·폴더는 건드리지 않는다(False). 실패하면 고정 문장으로 거절한다."""
    path = pending_path(ctx)
    info = _lstat(path)
    if info is None:
        return False
    if not _file_ok(info):
        return False
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    except OSError:
        raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="보낸 요청 번호를 지우지 못했다") from None
    return True


# ---- 요청 쓰기 --------------------------------------------------------------------------------------------------------------------------------
def _check_materials(paths):
    """고른 재료 경로들을 검사한다 → (`materials[]`, 없으면 고정 문장 오류). 파일은 읽지 않고 상태·크기만 본다."""
    if not isinstance(paths, (list, tuple)):
        raise _refuse(_R_FORM)
    unique = []
    for path in paths:
        if not isinstance(path, str):
            raise _refuse(_R_MATERIAL)
        if path not in unique:
            unique.append(path)
    if len(unique) > sr.MATERIALS_MAX:
        unique = unique[:sr.MATERIALS_MAX]
    total = 0
    for path in unique:
        problem = sr.material_path_problem(path)
        if problem is not None:
            raise _refuse(problem)
        info = _lstat(path)
        if not _file_ok(info) or info.st_size < 1:
            raise _refuse(_R_MATERIAL)
        if info.st_size > MAX_MATERIAL_BYTES:
            raise _refuse(_R_MATERIAL_BIG)
        total += info.st_size
        if total > MAX_TOTAL_BYTES:
            raise _refuse(_R_MATERIAL_BIG)
    return sr.build_materials(unique)


def _secret_reason(request):
    """요청에 실리는 모든 글에서 키·토큰 모양을 찾는다 → 있으면 고정 사유, 없으면 None."""
    fields = {"글 제목": request["title"]}
    for index, item in enumerate(request["script"]):
        fields[f"대본 문장 {index + 1}"] = item["text"]
    return _R_SECRET if scan.scan_fields(fields) else None


def create_request(ctx, spec):
    """요청 하나를 만들어 `<루트>/<request_id>/request.json` 에 원자적으로 쓴다 → 정규화한 요청 dict.

    `spec` 은 화면이 정한 값(`draft_id`·`title`·`body`·`materials`(사진·영상 절대 경로 목록)·`source`(선택)·`selected`(선택: 0부터 세는 대본 문장 번호 나열))이다.
    본문에서 대본을 만들지 못하거나 고른 문장이 세 개보다 적거나 키·토큰 모양이 있거나 루트가 링크·파일이면 폴더를 만들지 않고 거절한다. 새 요청은 늘 새 `request_id`(새 폴더)라 앞의 요청·결과를 덮지 않는다."""
    if not isinstance(spec, dict):
        raise _refuse(_R_FORM)
    raw_fields = {"글 제목": spec.get("title", ""), "본문": spec.get("body", "")}          # 대본으로 자르기 전에 원문 전체에서 키·토큰 모양을 먼저 본다(24자로 갈라져도 빠져나가지 않게)
    if all(isinstance(value, str) for value in raw_fields.values()) and scan.scan_fields(raw_fields):
        raise _refuse(_R_SECRET)
    root = root_of(ctx)
    materials = _check_materials(spec.get("materials", ()))
    try:
        request = sr.build_request(request_id=new_request_id(ctx), title=spec.get("title", ""), body=spec.get("body", ""), materials=[item["path"] for item in materials],
                                   requested_at=_kst_iso(ctx), source=spec.get("source", sr.DEFAULT_SOURCE), selected=spec.get("selected"))
    except AppError:
        raise
    reason = _secret_reason(request)
    if reason is not None:
        raise _refuse(reason)
    info = _lstat(root)
    if info is not None and not _dir_ok(info):
        raise _refuse(_R_ROOT)
    try:
        root.mkdir(parents=True, exist_ok=True)                     # 루트·요청 폴더 만들기(허용: 이 함수의 mkdir 하나뿐)
    except OSError:
        raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="쇼츠 요청 폴더를 만들지 못했다") from None
    folder = None
    for _attempt in range(5):
        request = dict(request, request_id=new_request_id(ctx))
        candidate = root / request["request_id"]
        try:
            candidate.mkdir(exist_ok=False)
        except FileExistsError:
            continue
        except OSError:
            raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="쇼츠 요청 폴더를 만들지 못했다") from None
        folder = candidate
        break
    if folder is None:
        raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="쇼츠 요청 폴더 이름을 정하지 못했다")
    written = None
    try:
        write_json(folder / REQUEST_FILE, request, unique_temp=True)
    except AppError as error:
        written = error.code
        error.__traceback__ = None
    if written is not None:
        code = "DISK_FULL" if written == "DISK_FULL" else "FILE_WRITE_FAILED"
        raise AppError(code, {"경로": WHERE}, detail="쇼츠 요청 파일을 쓰지 못했다")
    save_pending(ctx, request["request_id"], request["requested_at"])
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


def _read_result_file(folder, request):
    """`result.json` 을 읽는다 → `(결과 dict 또는 None, 상태)` — 상태는 `none`(파일 없음)·`ok`·`invalid`."""
    path = folder / RESULT_FILE
    info = _lstat(path)
    if info is None:
        return None, "none"
    if not _file_ok(info) or info.st_size > sr.MAX_RESULT_BYTES:
        return None, "invalid"
    data = _read_bytes(path, info, sr.MAX_RESULT_BYTES)
    if data is None:
        return None, "invalid"
    try:
        result = sr.result_from_text(data.decode("utf-8"), request)
    except (AppError, UnicodeDecodeError):
        return None, "invalid"
    return result, "ok"


def check(ctx, request_id, request, now=None):
    """요청 하나의 지금 상태 → `Reply(state, request)`. 상태는 `queued`·`in_progress`·`completed`·`failed`·`timeout`·`invalid`.

    결과 파일이 없거나 아직 `queued`/`in_progress` 면 10분(D-1206) 기준으로 시간 초과를 판정하고, 모양이 틀린 결과·잘못된 요청 번호는 `invalid` 다(파일은 건드리지 않는다)."""
    if not sr.is_request_id(request_id) or not isinstance(request, dict) or request.get("request_id") != request_id:
        return Reply("invalid", None)
    try:
        sr.validate_request(request)
    except AppError:
        return Reply("invalid", None)
    root = root_of(ctx)
    folder, problem = _folder_of(root, request_id)
    if problem == "invalid":
        return Reply("invalid", request)
    if problem == "none":
        result = None
    else:
        result, state = _read_result_file(folder, request)
        if state == "invalid":
            return Reply("invalid", request)
    moment = now if now is not None else _now(ctx)
    try:
        state = sr.state_of(request, result, moment)
    except AppError:
        return Reply("invalid", request)
    return Reply(state, request)


def completed_output(ctx, request_id, request):
    """완료된 결과의 영상 파일 정보를 **다시 검증**해 `{"path", "bytes", "durationSec", "sha256"}` 로 돌려준다 — 없거나 완료가 아니거나 파일이 다르면 `CONTENT_INVALID`(고정 문장).

    결과가 완료이고 `out/short.mp4` 가 요청 폴더 바로 아래 `out` 폴더(링크 아님) 안의 보통 파일(링크·클라우드 아님)이며 크기가 결과의 바이트 수와 같은지 본다(내용은 읽지 않는다)."""
    if not sr.is_request_id(request_id) or not isinstance(request, dict):
        raise _refuse(_R_RESULT)
    try:
        sr.validate_request(request)
    except AppError:
        raise _refuse(_R_RESULT) from None
    folder, problem = _folder_of(root_of(ctx), request_id)
    if problem != "ok":
        raise _refuse(_R_RESULT)
    result, state = _read_result_file(folder, request)
    if state != "ok" or result["status"] != "completed":
        raise _refuse(_R_RESULT)
    out_dir = folder / OUTPUT_DIR
    if not _dir_ok(_lstat(out_dir)):
        raise _refuse(_R_OUTPUT)
    path = out_dir / OUTPUT_NAME
    info = _lstat(path)
    output = result["output"]
    if not _file_ok(info) or info.st_size < 1 or info.st_size > MAX_OUTPUT_BYTES or info.st_size != output["bytes"]:
        raise _refuse(_R_OUTPUT)
    return {"path": str(path), "bytes": output["bytes"], "durationSec": output["durationSec"], "sha256": output["sha256"]}


# ---- 복원(D-1206 — 앱을 껐다 켜도 보낸 요청을 이어서 확인한다) -------------------------------------------------------------------------------
def _read_request_file(path):
    """`request.json` 하나를 읽는다 → 요청 dict 또는 None(없음·모양 틀림·너무 큼·링크)."""
    info = _lstat(path)
    if not _file_ok(info) or info.st_size > sr.MAX_REQUEST_BYTES:
        return None
    data = _read_bytes(path, info, sr.MAX_REQUEST_BYTES)
    if data is None:
        return None
    try:
        return sr.request_from_text(data.decode("utf-8"))
    except (AppError, UnicodeDecodeError):
        return None


def load_request(ctx, request_id):
    """요청 번호로 `request.json` 을 읽는다 → 요청 dict 또는 None(없음·모양 틀림·링크·폴더 아님)."""
    if not sr.is_request_id(request_id):
        return None
    folder, problem = _folder_of(root_of(ctx), request_id)
    if problem != "ok":
        return None
    found = _read_request_file(folder / REQUEST_FILE)
    return found if found is not None and found["request_id"] == request_id else None


def pending_request(ctx):
    """`pending.json` 이 가리키는 요청 → `(요청 dict, 상태)` 또는 None. 요청 파일이 없거나 모양이 틀리면 None."""
    pending = read_pending(ctx)
    if pending is None:
        return None
    request = load_request(ctx, pending["request_id"])
    if request is None:
        return None
    reply = check(ctx, request["request_id"], request)
    if reply.state == "invalid":
        return None
    return request, reply.state


__all__ = ["Reply", "check", "clear_pending", "completed_output", "create_request", "default_root", "load_request", "new_request_id", "pending_path", "pending_request", "read_pending", "root_of", "save_pending"]
