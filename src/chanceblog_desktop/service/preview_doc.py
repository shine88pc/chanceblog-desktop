"""초안 미리보기 문서 저장(서비스) — 결정 D-1215. 테스트 단계에서 네이버 임시저장 없이, 첨부한 사진을 포함한 초안 내용을 운영자가 직접 보고 공유할 수 있게
한 파일짜리 HTML 미리보기 문서를 사용자가 고른 폴더(또는 사용자 데이터 폴더 아래 `previews`)에 원자적으로 쓴다. 화면·네트워크·하위 프로세스 0.

규칙(모두 fail closed — 의심스러우면 쓰지 않고 고정 문장으로 거절한다):
  · **위치** — `folder` 를 주면 이 PC 의 절대 경로(`content/photo_draft.directory_problem` 모양 검사)이고 링크가 아닌 폴더여야 하며 git 저장소·프로그램 폴더 안이면 거절한다(`context.unsafe_reason`).
    주지 않으면 사용자 데이터 폴더 아래 `previews` 폴더를 만든다. 파일 이름은 앱이 만든 시각으로만 정한다(`초안-미리보기-YYYYMMDD-HHMMSS.html`, 같은 이름이 있으면 `-2`…). 사용자가 준 글자는 경로가 되지 않는다.
  · **글 검사** — 저장 직전에 제목·본문·태그·사진 설명 글을 `security/scan.py` 로 검사해 키·토큰 모양이 있으면 아무것도 쓰지 않는다(위치·종류만 알린다).
  · **사진** — 사진 정보(`PhotoManifest`)의 사진마다 경로 모양을 다시 보고, 링크·폴더·내려받지 않은 클라우드 파일·20MB 초과·JPEG·PNG·WebP 표지가 아닌 파일은
    넣지 않고 번호만 `skipped` 에 남긴다(미리보기 문서에도 그 자리를 글로 남긴다 — 조용히 빠지지 않는다). 원본 파일은 읽기만 하고 바꾸지 않는다.
    읽은 바이트는 줄인 그림 없이 그대로 `data:` 주소(밑글 64)로 문서에 담는다 — 문서 한 장만 옮겨도 그림이 함께 보이게(공유용). 합쳐 120MB 를 넘으면 남은 사진은 넣지 않는다.
  · **쓰기** — `context.write_text`(임시 파일 → 디스크에 내려보냄 → 이름 바꾸기) 하나뿐이다. 실패 문장에는 실제 경로 대신 고정 이름 `미리보기 문서 폴더` 를 쓴다.
"""
from __future__ import annotations

import base64
import os
import stat
from dataclasses import dataclass
from datetime import timedelta, timezone
from pathlib import Path

from ..content import photo_draft as pd
from ..content import photo_manifest as pm
from ..content import preview_doc as pdoc
from ..errors import AppError
from ..security import scan
from . import own_posts
from .context import unsafe_reason, write_text

SUBJECT = "미리보기 문서"
WHERE = "미리보기 문서 폴더"
FOLDER_NAME = "previews"
KST = timezone(timedelta(hours=9))
MAX_PHOTO_BYTES = 20 * 1024 * 1024
MAX_TOTAL_BYTES = 120 * 1024 * 1024

_R_FOLDER = "미리보기 문서를 저장할 폴더 경로가 올바르지 않아요. 이 컴퓨터의 폴더를 다시 골라 주세요"
_R_UNSAFE = "그 폴더에는 미리보기 문서를 저장할 수 없어요. 저장소(git)나 프로그램 폴더가 아닌 곳을 골라 주세요"
_R_FOLDER_MISSING = "고른 폴더를 찾지 못했어요. 폴더가 있는지 확인한 뒤 다시 골라 주세요"
_R_SECRET = "키·토큰처럼 보이는 글이 들어 있어 미리보기 문서를 저장하지 않았어요. 그 부분을 지운 뒤 다시 해 주세요"
_R_FORM = "미리보기 문서를 만들 내용이 올바르지 않아요"
_R_WRITE = "미리보기 문서를 저장하지 못했어요. 폴더에 쓸 수 있는지 확인한 뒤 다시 해 주세요"


@dataclass(frozen=True)
class PreviewSaved:
    """미리보기 문서를 저장한 결과 — 파일 이름·저장한 폴더·문서에 넣은 사진 수·넣지 못한 사진 번호·문서 바이트 수. 화면에는 파일 이름과 사진 수만 보인다."""
    file_name: str
    folder: str
    embedded: int = 0
    skipped: tuple = ()
    bytes: int = 0


def _refuse(reason):
    return AppError("CONTENT_INVALID", {"항목": f"{SUBJECT} — {reason}"}, detail=reason)


def _lstat(path):
    try:
        return os.lstat(path)
    except (OSError, ValueError):
        return None


def folder_path(ctx):
    """미리보기 문서를 저장하는 기본 폴더 — 사용자 데이터 폴더 아래 `previews`(만들지 않는다)."""
    return Path(ctx.workspace.root) / FOLDER_NAME


def _photo_checked(path):
    """사진 파일 하나를 읽기 전에 본다 → `(Path, 상태 정보)` 또는 `(None, None)` — 경로 모양·경로 위 링크·보통 파일·클라우드 아님·20MB 이하."""
    if pm.path_problem(path) is not None:
        return None, None
    pure = Path(path)
    info = None
    current = Path(pure.parts[0])
    for part in pure.parts[1:]:
        current = current / part
        info = _lstat(current)
        if info is None or own_posts._link_like(info):
            return None, None
    if info is None or not stat.S_ISREG(info.st_mode) or own_posts._link_like(info):
        return None, None
    if getattr(info, "st_file_attributes", 0) & own_posts._NOT_LOCAL:
        return None, None
    if info.st_size <= 0 or info.st_size > MAX_PHOTO_BYTES:
        return None, None
    return pure, info


def _photo_source(path, info):
    """사진 파일 하나 → `data:` 주소(읽기만 한다 — 원본은 그대로). 읽지 못하거나 JPEG·PNG·WebP 표지가 아니면 빈 글."""
    data, reason = own_posts._read_prefix(Path(path), int(info.st_size) + 1, info)
    if reason is not None or not data or len(data) > MAX_PHOTO_BYTES:
        return ""
    mime = pdoc.sniff_mime(data[:12])
    if not mime:
        return ""
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def _folder_problem(folder):
    if pd.directory_problem(folder) is not None:
        return _R_FOLDER
    try:
        if unsafe_reason(folder):
            return _R_UNSAFE
    except OSError:
        return _R_FOLDER
    return None


def _target_folder(ctx, folder):
    """저장할 폴더 → `(Path, 새로 만들어야 하나)`. 거절은 고정 문장 오류."""
    if folder is None or folder == "":
        return folder_path(ctx), True
    problem = _folder_problem(folder)
    if problem is not None:
        raise _refuse(problem)
    target = Path(folder)
    info = _lstat(target)
    if info is None or not stat.S_ISDIR(info.st_mode) or own_posts._link_like(info):
        raise _refuse(_R_FOLDER_MISSING if info is None else _R_FOLDER)
    return target, False


def _unique_name(folder, base_name):
    """폴더 안에 겹치지 않는 파일 이름 — 이미 있으면 이름 끝에 `-2`·`-3`… 을 붙인다."""
    stem, dot, suffix = base_name.rpartition(".")
    candidate = base_name
    for number in range(2, 100):
        if _lstat(folder / candidate) is None:
            return candidate
        candidate = f"{stem}-{number}{dot}{suffix}"
    return candidate


def _moment(ctx):
    return ctx.now().astimezone(KST).strftime("%Y%m%d-%H%M%S")


def save_preview(ctx, *, title, body, tags=(), manifest=None, folder=None):
    """초안 미리보기 HTML 문서를 저장한다 → `PreviewSaved`. 제목·본문은 글이어야 하고 본문이 비면 거절한다.
    `folder` 는 사용자가 고른 폴더(`""`·`None` 이면 데이터 폴더 아래 `previews`). 사진 정보(`manifest`)의 사진을 문서에 담고, 넣지 못한 사진은 번호만 알린다."""
    if not isinstance(title, str) or not isinstance(body, str) or not body.strip():
        raise _refuse(_R_FORM)
    if isinstance(tags, (str, bytes)) or not isinstance(tags, (tuple, list)):
        raise _refuse(_R_FORM)
    tags = tuple(tag for tag in tags if isinstance(tag, str))
    photos = tuple(getattr(manifest, "photos", ()) or ()) if manifest is not None else ()
    fields = {"제목": title, "본문": body, "태그": "\n".join(tags)}
    for photo in photos:
        caption = getattr(photo, "caption", "")
        if isinstance(caption, str) and caption:
            fields[f"사진 {getattr(photo, 'number', '')} 설명 글"] = caption
    if scan.scan_fields(fields):
        raise _refuse(_R_SECRET)
    target, create = _target_folder(ctx, folder)
    images, skipped, total = [], [], 0
    for photo in sorted(photos, key=lambda item: (getattr(item, "display_order", 0), getattr(item, "number", 0))):
        number = getattr(photo, "number", 0)
        path = getattr(photo, "local_path", "")
        caption = getattr(photo, "caption", "") if isinstance(getattr(photo, "caption", ""), str) else ""
        pure, info = _photo_checked(path) if isinstance(path, str) else (None, None)
        if pure is None:
            skipped.append(number)
            images.append(pdoc.PreviewImage(number, "", caption or f"사진 {number}", caption))
            continue
        source = _photo_source(pure, info)
        if not source or total + len(source) > MAX_TOTAL_BYTES:
            skipped.append(number)
            images.append(pdoc.PreviewImage(number, "", caption or f"사진 {number}", caption))
            continue
        total += len(source)
        images.append(pdoc.PreviewImage(number, source, caption or f"사진 {number}", caption))
    document = pdoc.build_document(title=title, body=body, tags=tags, images=tuple(images))
    payload = document.encode("utf-8")
    if create:
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise _refuse(_R_WRITE) from None
    name = _unique_name(target, pdoc.file_name(_moment(ctx)))
    try:
        write_text(target / name, document)
    except AppError as error:
        if error.code in ("FILE_WRITE_FAILED", "DISK_FULL"):
            raise AppError(error.code, {"경로": WHERE}, detail="write failed") from None
        raise
    return PreviewSaved(name, str(target), len(images) - len(skipped), tuple(skipped), len(payload))


__all__ = ["PreviewSaved", "folder_path", "save_preview"]
