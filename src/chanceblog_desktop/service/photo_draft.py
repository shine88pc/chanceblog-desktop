"""블로그 '사진 → 글감' 요청 보관·확인(서비스) — `chanceblog-desktop` 이 이 PC 안의 로컬 폴더에 요청 파일 하나를 원자적으로 쓰고, 크루·담당 에이전트가 채운 결과를 **믿지 않고 다시 검증**한다.

규칙(모두 fail closed — 의심스러우면 쓰지도 읽지도 않고 고정 문장으로 거절한다):
  · **위치** — 요청 루트(`root_of`)는 `settings.json` 의 `photo_draft_dir` > 환경 변수 `CHANCEBLOG_PHOTO_DRAFTS_DIR` > 기본값(윈도는 `E:\\\\work\\\\chanceblog-photo-drafts`,
    그 밖은 사용자 데이터 폴더 아래 `photo-drafts`)이다. 요청 하나는 `<루트>/<request_id>/` 폴더 하나이고, 그 안 `request.json`(앱이 씀) · `result.json`(크루·담당 에이전트가 씀)만 본다.
    `request_id` 는 정해진 모양(`content/photo_draft.is_request_id`)만 폴더 이름이 된다 — 사용자가 준 글자는 어떤 경우에도 경로가 되지 않는다.
  · **보낸 요청 기억** — 보낼 때 `<사용자 데이터 폴더>/photo-drafts/pending.json` 한 파일(`chanceblog.photo-draft-pending/1`)에 요청 번호·요청 시각을 원자적으로 쓴다.
    불러오기·취소 때 지운다. 앱을 다시 켜면 이 번호로 결과를 이어서 확인한다.
  · **쓰기** — 사진은 복사하지 않고 이 PC 의 절대 경로만 싣는다(업로드 0). 사진마다 모양(`photo_manifest.path_problem`)·보통 파일(링크·정션·클라우드 내려받기 아님)·20MB 이하·전체 100MB 이하를 보고
    한 번 읽어 바이트 수와 SHA-256 을 적는다. 말투 참고 글은 참고 글 보관함(`service/references.open_reference`)에서 본문을 읽어 앞 4,000자만 싣는다(본문이 있는 글만 — 주소만 있는 고정 레퍼런스는 싣지 않는다).
    요청 파일은 `security.scan` 으로 제목·메모·말투 참고 제목·본문의 키·토큰 모양을 먼저 검사하고(찾으면 폴더도 만들지 않는다) `context.write_json(unique_temp=True)` 로 원자적으로 쓴다.
    루트·요청 폴더가 링크(윈도의 정션 포함)이거나 폴더가 아니면 거절하고, 쓰기 실패 문장에는 실제 경로 대신 고정 이름 `사진 글감 요청 폴더` 만 쓴다.
  · **읽기** — 요청·결과 파일은 64KB·128KB 상한과 보통 파일(링크·클라우드 내려받기 아님) 여부를 먼저 보고 읽는다(`own_posts._read_prefix` — 읽기 전용, 상한 + 1바이트).
    결과가 없으면 '아직 기다리는 중' 이고, 있으면 `content/photo_draft.validate_result` 로 모양을 엄격히 본다(모르는 칸·자리 표시·겹치는 배치·모르는 상태 거절).
  · **사진 재확인** — 불러오기 직전 완료 결과의 배치마다 요청 사진 경로가 그대로인지, 링크·클라우드가 아닌 보통 파일인지, 크기·SHA-256 이 요청과 같은지 다시 본다.
    하나라도 달라진 사진은 넣지 않고 `missing` 으로 돌려준다(넣을 수 있는 사진은 캡션·들어갈 곳까지 넣는다).
  · **결과 글 검사** — 불러오기 전 결과 글 전체(제목·본문·캡션·대체 글·안내 글)에 키·토큰 모양이 있으면 불러오지 않고 거절한다.
  · 오류는 기존 `CONTENT_INVALID`·`FILE_WRITE_FAILED`·`DISK_FULL` 의 고정 문장이고 경로·파일 이름·글은 오류·`repr` 에 없다. 네트워크·하위 프로세스·표준 출력 0.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import stat
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..content import photo_draft as pd
from ..content import photo_manifest as pm
from ..errors import AppError
from ..security import scan
from . import own_posts, references
from .context import write_json

SUBJECT = "사진 글감 요청"
WHERE = "사진 글감 요청 폴더"
FOLDER_NAME = "photo-drafts"
REQUEST_FILE = "request.json"
RESULT_FILE = "result.json"
PENDING_FILE = "pending.json"
PENDING_SCHEMA = "chanceblog.photo-draft-pending/1"
MAX_PENDING_BYTES = 4 * 1024
KST = timezone(timedelta(hours=9))
MAX_SCAN_FOLDERS = 200
PENDING_KEYS = ("schema", "request_id", "requested_at")

_R_ROOT = pd._R_DIR
_R_SECRET = "키처럼 보이는 글이 들어 있어 사진 글감 요청을 보내지 않았어요. 그 부분을 고친 뒤 다시 해 주세요"
_R_WRITE = "사진 글감 요청 폴더에 쓰지 못했어요. 폴더가 있는지 확인한 뒤 다시 해 주세요"
_R_READ = "저장된 사진 글감 요청 정보를 읽을 수 없어요"
_R_RESULT = "받은 사진 글감 결과를 확인할 수 없어 불러오지 않았어요"
_R_FORM = "사진 글감 요청 내용이 올바르지 않아요"
_R_PHOTO = "고른 사진 파일을 읽을 수 없어요. 파일이 그대로 있는지 확인해 주세요"
_R_STYLE = "고른 말투 참고 글을 읽을 수 없어요. 참고 글 보관함에서 확인해 주세요"


@dataclass(frozen=True)
class Reply:
    """결과를 읽어 본 답 — 상태(`queued`·`in_progress`·`completed`·`failed`·`rejected`·`timeout`·`invalid`)와 요청 dict(모르면 None). 경로·파일 이름은 없다."""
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
    """요청 루트 기본값 — 윈도는 `E:\\\\work\\\\chanceblog-photo-drafts`, 그 밖은 사용자 데이터 폴더 아래 `photo-drafts`(만들지 않는다)."""
    if os.name == "nt":
        return Path("E:\\work\\chanceblog-photo-drafts")
    return Path(ctx.workspace.root) / FOLDER_NAME


def root_of(ctx):
    """지금 요청 루트 — `settings.json` 값 > 환경 변수 > 기본값. 모양이 틀리면 `CONTENT_INVALID`(경로는 문장에 없다)."""
    chosen = ctx.photo_draft_dir()
    if chosen:
        if pd.directory_problem(chosen) is not None:
            raise _refuse(_R_ROOT)
        return Path(chosen)
    return default_root(ctx)


def pending_path(ctx):
    """보낸 요청 번호를 기억하는 파일 — `<사용자 데이터 폴더>/photo-drafts/pending.json`."""
    return Path(ctx.workspace.root) / FOLDER_NAME / PENDING_FILE


def _now(ctx):
    return ctx.now()


def _kst_iso(ctx):
    return _now(ctx).astimezone(KST).isoformat(timespec="seconds")


def new_request_id(ctx):
    """`pd-<YYYYMMDD-HHMMSS>-<무작위 4자리 16진>` — 한국 시각과 무작위 꼬리로 번호를 만든다."""
    stamp = _now(ctx).astimezone(KST).strftime("%Y%m%d-%H%M%S")
    return f"pd-{stamp}-{secrets.token_hex(2)}"


# ---- 보낸 요청 번호 기억 ------------------------------------------------------------------------------------------------------------------------
def save_pending(ctx, request_id, requested_at):
    """보낸 요청 번호를 `pending.json` 에 원자적으로 적는다. 링크·폴더처럼 쓸 수 없는 자리면 거절한다."""
    if not pd.is_request_id(request_id):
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
    if not pd.is_request_id(found.get("request_id")) or pd.time_problem(found.get("requested_at")) is not None:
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
def _secret_reason(request):
    """요청에 실리는 모든 글에서 키·토큰 모양을 찾는다 → 있으면 고정 사유, 없으면 None."""
    fields = {"글 제목": request["title"], "메모": request["memo"]}
    for index, item in enumerate(request["style_references"]):
        fields[f"말투 참고 제목 {index + 1}"] = item["title"]
        fields[f"말투 참고 본문 {index + 1}"] = item["body"]
    return _R_SECRET if scan.scan_fields(fields) else None


def _photo_entry(path, index):
    """사진 파일 하나를 검사하고 읽어 `photos[]` 항목을 만든다 — 링크·정션·클라우드·폴더·없음·20MB 초과는 거절한다."""
    problem = pm.path_problem(path)
    if problem is not None:
        raise _refuse(problem)
    ext = pd.photo_ext(path)
    if not ext:
        raise _refuse(pd._R_PHOTO_EXT)
    info = _lstat(path)
    if not _file_ok(info) or not 1 <= info.st_size <= pd.MAX_PHOTO_BYTES:
        raise _refuse(_R_PHOTO)
    data = _read_bytes(path, info, info.st_size)
    if data is None or len(data) != info.st_size:
        raise _refuse(_R_PHOTO)
    return pd.build_photo(index, path, info.st_size, hashlib.sha256(data).hexdigest())


def _style_ref(ref_id):
    """고른 참고 글 하나를 보관함에서 읽어 `style_references[]` 항목으로 — 본문이 있는 글만이다."""
    try:
        found = references.open_reference(_STYLE_CTX[0], ref_id)
    except AppError as error:
        code = error.code
        error.__traceback__ = None
        if code in ("CONTENT_INVALID", "CONTENT_NOT_FOUND"):
            raise _refuse(_R_STYLE) from None
        raise
    try:
        return pd.build_style_ref(found.ref_id, found.title, found.body)
    except AppError:
        raise _refuse(_R_STYLE) from None


_STYLE_CTX = [None]


def create_request(ctx, spec):
    """요청 하나를 만들어 `<루트>/<request_id>/request.json` 에 원자적으로 쓰고 `pending.json` 에 번호를 기억한다 → 정규화한 요청 dict.

    `spec` 은 화면이 정한 값(`title`·`memo`·`photos`(사진 절대 경로 목록)·`ref_ids`(말투 참고 글 번호 목록))이다.
    키·토큰 모양이 있거나 루트가 링크·파일이면 폴더를 만들지 않고 거절한다. 새 요청은 늘 새 `request_id`(새 폴더)라 앞의 요청·결과를 덮지 않는다.
    """
    if not isinstance(spec, dict):
        raise _refuse(_R_FORM)
    paths = spec.get("photos", ())
    ref_ids = spec.get("ref_ids", ())
    if not isinstance(paths, (list, tuple)) or not isinstance(ref_ids, (list, tuple)):
        raise _refuse(_R_FORM)
    if not pd.MIN_COUNT <= len(paths) <= pd.MAX_COUNT:
        raise _refuse(pd._R_COUNT)
    if len(ref_ids) > pd.MAX_STYLE_REFS:
        raise _refuse(pd._R_STYLE_COUNT)
    root = root_of(ctx)
    photos, total = [], 0
    for index, path in enumerate(paths):
        if not isinstance(path, str):
            raise _refuse(_R_PHOTO)
        entry = _photo_entry(path, index)
        total += entry["bytes"]
        if total > pd.MAX_TOTAL_BYTES:
            raise _refuse(pd._R_PHOTO_BYTES)
        photos.append(entry)
    _STYLE_CTX[0] = ctx
    try:
        refs = [_style_ref(ref_id) for ref_id in ref_ids]
    finally:
        _STYLE_CTX[0] = None
    if len({item["ref_id"] for item in refs}) != len(refs):
        raise _refuse(pd._R_STYLE_REF)
    try:
        request = pd.build_request(request_id=new_request_id(ctx), title=spec.get("title", ""), memo=spec.get("memo", ""), photos=photos, style_references=refs,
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
        raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="사진 글감 요청 폴더를 만들지 못했다")
    folder = None
    for _attempt in range(5):
        request = dict(request, request_id=new_request_id(ctx))
        candidate = root / request["request_id"]
        try:
            candidate.mkdir(exist_ok=False)
        except FileExistsError:
            continue
        except OSError:
            raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="사진 글감 요청 폴더를 만들지 못했다") from None
        folder = candidate
        break
    if folder is None:
        raise AppError("FILE_WRITE_FAILED", {"경로": WHERE}, detail="사진 글감 요청 폴더 이름을 정하지 못했다")
    written = None
    try:
        write_json(folder / REQUEST_FILE, request, unique_temp=True)
    except AppError as error:
        written = error.code
        error.__traceback__ = None
    if written is not None:
        code = "DISK_FULL" if written == "DISK_FULL" else "FILE_WRITE_FAILED"
        raise AppError(code, {"경로": WHERE}, detail="사진 글감 요청 파일을 쓰지 못했다")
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
    if not _file_ok(info) or info.st_size > pd.MAX_RESULT_BYTES:
        return None, "invalid"
    data = _read_bytes(path, info, pd.MAX_RESULT_BYTES)
    if data is None:
        return None, "invalid"
    try:
        result = pd.result_from_text(data.decode("utf-8"), request)
    except (AppError, UnicodeDecodeError):
        return None, "invalid"
    return result, "ok"


def check(ctx, request_id, request, now=None):
    """요청 하나의 지금 상태 → `Reply(state, request)`. 상태는 `queued`·`in_progress`·`completed`·`failed`·`rejected`·`timeout`·`invalid`.

    결과 파일이 없거나 아직 `queued`/`in_progress` 면 10분(D-1206) 기준으로 시간 초과를 판정하고, 모양이 틀린 결과·잘못된 요청 번호는 `invalid` 다(파일은 건드리지 않는다).
    """
    if not pd.is_request_id(request_id) or not isinstance(request, dict) or request.get("request_id") != request_id:
        return Reply("invalid", None)
    try:
        pd.validate_request(request)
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
        state = pd.state_of(request, result, moment)
    except AppError:
        return Reply("invalid", request)
    return Reply(state, request)


def _result_secret(result):
    """결과 글 전체(제목·본문·캡션·대체 글·안내 글)에서 키·토큰 모양을 찾는다 → 있으면 True."""
    fields = {"제목": result["draft"]["title"], "본문": result["draft"]["body"]}
    for index, line in enumerate(result["draft"]["warnings"]):
        fields[f"안내 {index + 1}"] = line
    for item in result["placements"]:
        fields[f"캡션 {item['slot']}"] = item["caption"]
        fields[f"대체 글 {item['slot']}"] = item["alt"]
    return bool(scan.scan_fields(fields))


def verified_photos(ctx, request_id, request, now=None):
    """완료된 결과의 사진들을 **다시 검증**해 `(넣을 수 있는 사진 목록, 넣지 못한 사진 목록)` 으로 돌려준다.

    넣을 수 있는 사진 항목은 `photo_id`·`slot`·`order`·`path`(절대 경로)·`section`·`caption`·`alt`·`uncertain_label`·`uncertain_reason` 이다.
    넣지 못한 사진 항목은 `photo_id`·`slot`·`order` 뿐이다(경로 없음). 결과가 없거나 완료가 아니거나 모양이 틀리면 `CONTENT_INVALID`(고정 문장).
    """
    result = completed_result(ctx, request_id, request)
    if _result_secret(result):
        raise _refuse(_R_RESULT)
    by_id = {item["photo_id"]: item for item in request["photos"]}
    verified, missing = [], []
    for placement in sorted(result["placements"], key=lambda item: item["slot"]):
        photo = by_id[placement["photo_id"]]
        base = {"photo_id": placement["photo_id"], "slot": placement["slot"], "order": photo["order"]}
        path = photo["path"]
        info = _lstat(path)
        ok = _file_ok(info) and info.st_size == photo["bytes"] and info.st_size <= pd.MAX_PHOTO_BYTES
        if ok:
            data = _read_bytes(path, info, photo["bytes"])
            ok = data is not None and len(data) == photo["bytes"] and hashlib.sha256(data).hexdigest() == photo["sha256"] and pd.photo_ext(path) == photo["ext"]
        if not ok:
            missing.append(dict(base))
            continue
        verified.append(dict(base, path=path, section=placement["section"], caption=placement["caption"], alt=placement["alt"],
                             uncertain_label=placement["uncertain_label"], uncertain_reason=placement["uncertain_reason"]))
    if len(verified) + len(missing) != request["count"]:
        raise _refuse(_R_RESULT)
    return tuple(verified), tuple(missing)


def completed_result(ctx, request_id, request):
    """검증을 마친 완료 결과 dict 를 읽는다(읽기뿐) — 없거나 완료가 아니거나 모양이 틀리면 `CONTENT_INVALID`(고정 문장)."""
    if not pd.is_request_id(request_id) or not isinstance(request, dict):
        raise _refuse(_R_RESULT)
    try:
        pd.validate_request(request)
    except AppError:
        raise _refuse(_R_RESULT) from None
    folder, problem = _folder_of(root_of(ctx), request_id)
    if problem != "ok":
        raise _refuse(_R_RESULT)
    result, state = _read_result_file(folder, request)
    if state != "ok" or result["status"] != "completed":
        raise _refuse(_R_RESULT)
    return result


def draft_from_result(result, numbers=None):
    """완료 결과 → 화면에 넣을 초안 `{"title", "body", "warnings"}`. 본문의 `[이미지 N]` 은 `numbers`(`photo_id` → 사진 정리 번호)로 `{{사진 K}}` 로 바꾼다."""
    draft = result["draft"]
    mapping = pd.placeholder_map(result, numbers or {})
    return {"title": draft["title"], "body": pd.converted_body(draft["body"], mapping), "warnings": tuple(draft["warnings"])}


# ---- 복원 --------------------------------------------------------------------------------------------------------------------------------------
def _read_request_file(path):
    """`request.json` 하나를 읽는다 → 요청 dict 또는 None(없음·모양 틀림·너무 큼·링크)."""
    info = _lstat(path)
    if not _file_ok(info) or info.st_size > pd.MAX_REQUEST_BYTES:
        return None
    data = _read_bytes(path, info, pd.MAX_REQUEST_BYTES)
    if data is None:
        return None
    try:
        return pd.request_from_text(data.decode("utf-8"))
    except (AppError, UnicodeDecodeError):
        return None


def load_request(ctx, request_id):
    """요청 번호로 `request.json` 을 읽는다 → 요청 dict 또는 None(없음·모양 틀림·링크·폴더 아님)."""
    if not pd.is_request_id(request_id):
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


__all__ = ["Reply", "check", "clear_pending", "completed_result", "create_request", "default_root", "draft_from_result", "load_request", "new_request_id", "pending_path", "pending_request", "read_pending",
           "root_of", "save_pending", "verified_photos"]
