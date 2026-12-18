"""말투 프로필 보관(1단계, 결정 D-1171) — 참고 글 보관함(`service/references.py`)에 등록된 글에서 규칙만으로 뽑은 말투 프로필을
사용자 데이터 폴더 안 `tone_profiles/` 폴더에 **프로필 하나당 파일 하나**로 보관하는 서비스(화면 없음).

규칙(모두 fail closed):
  · **원문은 프로필 파일에 넣지 않는다** — 파일에는 이름·참고 글 번호·숫자 프로필(`content/tone_profile.py`)만 있고 글 제목·본문은 없다.
    참고 글 자체는 기존 보관함이 개인 데이터 폴더에만 두며 저장소로 올라가지 않는다. 이 서비스는 네트워크·AI·하위 프로세스를 쓰지 않는다.
  · **번호는 앱이 만든다** — 영문 소문자·숫자 8자. 사용자가 준 글자는 파일 이름이나 경로가 되지 않는다. 보관함 폴더가 링크(윈도 정션 포함)이거나
    폴더가 아니면 목록·만들기·열기·지우기 모두 거절한다(링크 너머로 읽지도 쓰지도 지우지도 않는다).
  · **한도** — 프로필 최대 `MAX_PROFILES`(20), 이름 1–40자(제어 문자 거절, 저장 직전 키·토큰 모양 검사), 재료 참고 글 1–20개(같은 글 두 번은 거절).
    재료 글이 없으면 아무것도 쓰지 않고 거절한다. 읽기만 하는 길(목록·열기)은 폴더가 없으면 빈 목록이고 아무것도 만들지 않는다.
  · **저장은 원자적이다** — `context.write_json`(임시 파일 → 디스크에 내려보냄 → 이름 바꾸기). 깨진 파일은 목록에서 건너뛰고 개수만 알리며,
    열 때는 거절하되 고치거나 지우지 않는다. 지우기는 확인(`confirmed=True`)이 있어야 하고 그 파일 하나만 정확히 지운다.
  · **이름·경로는 오류에 되풀이하지 않는다** — 없는 프로필 번호는 번호 모양일 때만 되풀이한다(`echo.shown_ref` — 키를 번호 자리에 잘못 쳐도 남지 않게).
알려 둔 한계: 프로필 파일은 암호화하지 않는다(사용자 데이터 폴더 안 평문 JSON — 숫자뿐이라 원문은 없다). 전체 백업에는 담지 않는다(참고 글 보관함과 같은 기본값).
초안 반영(2단계, D-1173)은 부르는 쪽이 `open_profile` 로 읽어 숫자만 넘긴다 — 이 서비스는 만들고·보고·지우는 것까지만 한다.
"""
from __future__ import annotations

import json
import os
import re
import stat
import unicodedata
from dataclasses import dataclass, field

from ..content import tone_profile
from ..echo import shown_ref
from ..errors import AppError
from ..security import scan
from . import own_posts, references
from .context import write_json
from .projects import require_confirmation

SUBJECT = "말투 프로필"
FOLDER = "tone_profiles"                                 # 사용자 데이터 폴더 아래 폴더 이름
FILE_PREFIX, FILE_SUFFIX = "profile-", ".json"
SCHEMA = 1
MAX_PROFILES = 20                                        # 보관할 프로필 수 상한
NAME_MIN, NAME_MAX = 1, 40                               # 이름 글자 수(앞뒤 공백을 걷은 뒤)
MAX_FILE_BYTES = 256 * 1024                              # 프로필 파일 하나의 상한(숫자뿐이라 넉넉하다)

_KEYS = frozenset({"schema", "id", "name", "reference_ids", "profile", "created_at", "updated_at"})
_NAME = re.compile(r"profile-([a-z0-9]{8})\.json")
_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
_BAD_NAME_CATEGORIES = frozenset({"Cc", "Cs", "Zl", "Zp"})
_WHERE = "말투 프로필 폴더"                              # 쓰기 실패 문장에 실제 경로 대신 쓰는 고정 이름

_R_NAME_EMPTY = "프로필 이름을 적어 주세요"
_R_NAME_LONG = f"프로필 이름은 {NAME_MAX}자까지만 적을 수 있어요"
_R_NAME_CHARS = "프로필 이름에는 줄 바꿈 같은 제어 문자를 쓸 수 없어요"
_R_FULL = f"말투 프로필은 {MAX_PROFILES}개까지만 보관할 수 있어요. 쓰지 않는 프로필을 지운 뒤 다시 만들어 주세요"
_R_FOLDER = "말투 프로필 폴더가 올바르지 않아요. 바로 가기나 파일이 아닌 폴더여야 해요"
_R_FOLDER_READ = "말투 프로필 폴더를 읽을 수 없어요"
_R_BROKEN = "보관된 프로필 파일이 올바르지 않아 열지 않았어요"
_R_REFS = "재료로 쓸 참고 글을 1개에서 20개까지 골라 주세요"
_R_REFS_DUP = "같은 참고 글을 두 번 골랐어요. 한 번씩만 골라 주세요"
_R_NO_ID = "새 프로필 번호를 만들지 못했어요. 잠시 뒤 다시 해 주세요"
_R_SECRET = "그 부분을 지운 뒤 다시 적어 주세요 — 앱은 이름을 자동으로 지우거나 바꾸지 않아요"


@dataclass(frozen=True)
class StoredProfile:
    """보관한 프로필 하나 — 번호·이름·재료 참고 글 번호들·숫자 프로필·만든 때·고친 때. 이름은 `repr` 에 나오지 않는다."""
    profile_id: str
    name: str = field(repr=False)
    reference_ids: tuple = ()
    profile: tone_profile.ToneProfile = None
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class Entry:
    """목록 한 줄 — 번호·이름·재료 글 수·문장 수·고친 때. 이름은 `repr` 에 나오지 않는다."""
    profile_id: str
    name: str = field(repr=False)
    references: int
    sentences: int
    updated_at: str


@dataclass(frozen=True)
class Listing:
    entries: tuple
    skipped: int = 0


def _refuse(reason):
    return AppError("CONTENT_INVALID", {"항목": f"{SUBJECT} — {reason}"}, detail=reason)


def _not_found(profile_id):
    return AppError("CONTENT_NOT_FOUND", {"항목": f"{SUBJECT} {shown_ref(profile_id)}"}, detail="없는 말투 프로필")


def is_id(profile_id):
    return references.is_id(profile_id)


def folder_path(ctx):
    """프로필 폴더 위치 — 폴더를 만들지도 읽지도 않는다."""
    return ctx.workspace.root / FOLDER


def _file_of(ctx, profile_id):
    return folder_path(ctx) / f"{FILE_PREFIX}{profile_id}{FILE_SUFFIX}"


def _lstat(path):
    try:
        return os.lstat(path)
    except (OSError, ValueError):
        return None


def _folder_problem(folder):
    info = _lstat(folder)
    if info is not None and (not stat.S_ISDIR(info.st_mode) or own_posts._link_like(info)):
        return _refuse(_R_FOLDER)
    return None


def _scan(folder):
    """폴더 안 정확한 이름 모양 파일들의 번호(정렬) → `(번호들, None)` 또는 `(None, 오류 객체)`. 폴더가 없으면 빈 목록이고 아무것도 만들지 않는다."""
    problem = _folder_problem(folder)
    if problem is not None:
        return None, problem
    if _lstat(folder) is None:
        return [], None
    names = None
    try:
        with os.scandir(folder) as entries:
            names = [entry.name for entry in entries]
    except OSError:
        names = None
    if names is None:
        return None, _refuse(_R_FOLDER_READ)
    return sorted(found.group(1) for found in (_NAME.fullmatch(name) for name in names) if found), None


def _name_reason(name):
    if not isinstance(name, str) or not own_posts._has_visible(name) or len(name) < NAME_MIN:
        return _R_NAME_EMPTY
    if len(name) > NAME_MAX:
        return _R_NAME_LONG
    if any(unicodedata.category(ch) in _BAD_NAME_CATEGORIES for ch in name):
        return _R_NAME_CHARS
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return _R_NAME_CHARS
    found = scan.scan_fields({"이름": name})
    if found:
        return f"{scan.describe(found[0])}. {_R_SECRET}"
    return None


def _from_raw(raw, profile_id):
    if not isinstance(raw, dict) or set(raw) != _KEYS or type(raw["schema"]) is not int or raw["schema"] != SCHEMA or raw["id"] != profile_id:
        return None
    name, ref_ids, created, updated = raw["name"], raw["reference_ids"], raw["created_at"], raw["updated_at"]
    if not isinstance(name, str) or name != name.strip() or _name_reason(name) is not None:
        return None
    if not isinstance(ref_ids, list) or not 1 <= len(ref_ids) <= tone_profile.MAX_TEXTS or len(set(ref_ids)) != len(ref_ids):
        return None
    if not all(references.is_id(ref_id) for ref_id in ref_ids):
        return None
    if not isinstance(created, str) or not isinstance(updated, str) or _STAMP.fullmatch(created) is None or _STAMP.fullmatch(updated) is None:
        return None
    try:
        profile = tone_profile.ToneProfile.from_dict(raw["profile"])
    except ValueError:
        return None
    if profile.texts != len(ref_ids):
        return None
    return StoredProfile(profile_id, name, tuple(ref_ids), profile, created, updated)


def _read_file(path, profile_id):
    """프로필 파일 하나 → `(StoredProfile, "")` · `(None, "missing")` · `(None, "broken")`."""
    info = _lstat(path)
    if info is None:
        return None, "missing"
    if not stat.S_ISREG(info.st_mode) or own_posts._link_like(info) or info.st_size > MAX_FILE_BYTES:
        return None, "broken"
    data, reason = own_posts._read_prefix(path, MAX_FILE_BYTES + 1, info)
    if reason is not None or len(data) > MAX_FILE_BYTES:
        return None, "broken"
    try:
        raw = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return None, "broken"
    found = _from_raw(raw, profile_id)
    return (found, "") if found is not None else (None, "broken")


def create_profile(ctx, *, name, reference_ids):
    """등록된 참고 글들에서 말투 프로필을 뽑아 보관한다 → `StoredProfile`.
    이름·재료가 한도를 넘거나 재료 글이 없으면 아무것도 쓰지 않고 거절한다. 원문·제목은 프로필 파일에 넣지 않는다."""
    clean = name.strip() if isinstance(name, str) else name
    reason = _name_reason(clean)
    ref_ids = list(reference_ids) if isinstance(reference_ids, (list, tuple)) else []
    if reason is None and not 1 <= len(ref_ids) <= tone_profile.MAX_TEXTS:
        reason = _R_REFS
    if reason is None and len(set(ref_ids)) != len(ref_ids):
        reason = _R_REFS_DUP
    if reason is not None:
        name = None
        raise _refuse(reason)
    problem = _folder_problem(folder_path(ctx))
    if problem is not None:
        raise problem
    texts = []
    for ref_id in ref_ids:                                  # 재료 글은 기존 보관함 규칙으로 읽는다(없으면 CONTENT_NOT_FOUND, 깨졌으면 거절)
        texts.append((references.open_reference(ctx, ref_id).body, "pasted"))
    profile = tone_profile.extract(texts)
    texts = None
    taken, problem = _scan(folder_path(ctx))
    if problem is not None:
        raise problem
    if len(taken) >= MAX_PROFILES:
        raise _refuse(_R_FULL)
    profile_id = None
    for _ in range(references.ID_TRIES):
        candidate = references.new_id()
        if is_id(candidate) and candidate not in taken and _lstat(_file_of(ctx, candidate)) is None:
            profile_id = candidate
            break
    if profile_id is None:
        raise _refuse(_R_NO_ID)
    stamp = ctx.stamp()
    stored = StoredProfile(profile_id, clean, tuple(ref_ids), profile, stamp, stamp)
    data = {"schema": SCHEMA, "id": profile_id, "name": clean, "reference_ids": list(ref_ids),
            "profile": profile.to_dict(), "created_at": stamp, "updated_at": stamp}
    failure = None
    try:
        write_json(_file_of(ctx, profile_id), data, unique_temp=True)
    except AppError as error:
        failure = error.code
        error.__traceback__ = None
    if failure is not None:
        raise AppError("DISK_FULL" if failure == "DISK_FULL" else "FILE_WRITE_FAILED", {"경로": _WHERE}, detail="말투 프로필 파일을 쓰지 못했다")
    return stored


def list_profiles(ctx):
    """보관한 프로필 목록(고친 때가 늦은 것부터) — 읽기만 한다. 읽을 수 없는 파일은 건너뛰고 개수만 알린다."""
    found, problem = _scan(folder_path(ctx))
    if problem is not None:
        raise problem
    entries, skipped = [], max(0, len(found) - MAX_PROFILES)
    for profile_id in found[:MAX_PROFILES]:
        stored, _problem = _read_file(_file_of(ctx, profile_id), profile_id)
        if stored is None:
            skipped += 1
            continue
        entries.append(Entry(stored.profile_id, stored.name, len(stored.reference_ids), stored.profile.sentences, stored.updated_at))
    entries.sort(key=lambda entry: (entry.updated_at, entry.profile_id), reverse=True)
    return Listing(tuple(entries), skipped)


def open_profile(ctx, profile_id):
    """보관한 프로필 하나를 읽는다. 번호 모양이 틀리거나 없으면 `CONTENT_NOT_FOUND`(친 번호는 번호 모양일 때만 되풀이), 깨진 파일이면 거절한다(고치거나 지우지 않는다)."""
    if not is_id(profile_id):
        raise _not_found(profile_id)
    problem = _folder_problem(folder_path(ctx))
    if problem is not None:
        raise problem
    stored, problem = _read_file(_file_of(ctx, profile_id), profile_id)
    if problem == "missing":
        raise _not_found(profile_id)
    if stored is None:
        raise _refuse(_R_BROKEN)
    return stored


def delete_profile(ctx, profile_id, *, confirmed):
    """보관한 프로필 하나를 지운다 — 번호가 정한 파일 하나만 정확히 지운다(확인 필요, 되돌릴 수 없다). 재료 참고 글은 지우지 않는다.
    없는 번호는 확인을 묻기 전에 알린다(다른 명령도 번호를 먼저 풀어 '찾을 수 없습니다' 를 말한다)."""
    if not is_id(profile_id):
        raise _not_found(profile_id)
    problem = _folder_problem(folder_path(ctx))
    if problem is not None:
        raise problem
    path = _file_of(ctx, profile_id)
    info = _lstat(path)
    if info is None:
        raise _not_found(profile_id)
    if not stat.S_ISREG(info.st_mode) or own_posts._link_like(info):
        raise _refuse(_R_BROKEN)
    require_confirmation(confirmed, "말투 프로필 지우기")
    state = "gone"
    try:
        path.unlink()
        state = "done"
    except FileNotFoundError:
        state = "gone"
    except OSError:
        state = "failed"
    if state == "gone":
        raise _not_found(profile_id)
    if state == "failed":
        raise AppError("FILE_WRITE_FAILED", {"경로": _WHERE}, detail="말투 프로필 파일을 지우지 못했다")


__all__ = ["Entry", "Listing", "StoredProfile", "create_profile", "delete_profile", "folder_path",
           "is_id", "list_profiles", "open_profile"]
