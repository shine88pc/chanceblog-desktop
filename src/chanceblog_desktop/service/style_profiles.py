"""레퍼런스 문체 프로필 보관(서비스, 결정 D-1216) — 등록한 참고 글 2~3편에서 규칙만으로 뽑은 문체 프로필(`content/style_profile.py`)을
사용자 데이터 폴더 아래 `style_profiles/style-profile.json` 한 파일로 보관한다. 화면·네트워크·하위 프로세스 0.

규칙:
  · **원문은 어디에도 남기지 않는다** — 저장하는 것은 숫자·참/거짓·None 과 고정 목록의 표현(종결어미·리액션 토큰·금지 상투구)뿐이다(프로필 자체에 원문이 없다).
    참고 글은 기존 보관함(`service/references.py`)에서 읽기만 하고 고치거나 지우지 않는다.
  · **자동 추출** — 등록된 참고 글이 2편 이상이면 `extract_from_references` 가 최근 고친 글 최대 3편(또는 지정한 번호들)에서 프로필을 뽑는다.
    2편 미만이면 프로필을 만들지 않고 None(0 이 아니다). `refresh_profile` 은 뽑아서 파일로 저장하고, `profile_for_draft` 는 저장한 것이 있으면 그것을, 없으면 저장하지 않고 메모리에서만 뽑아 돌려준다(초안 만들기·열기는 읽기뿐이다).
  · **저장은 원자적** — `context.write_json` 하나뿐이다. 깨진 파일·모양이 틀린 파일은 없는 것으로 보고 고치거나 지우지 않는다.
  · **보조 기능이다** — 참고 글 보관함을 읽지 못해 실패해도 초안 만들기·저장·미리보기는 그대로이고 문체 점검만 건너뛴다(오류를 초안 화면으로 번지게 하지 않는다).
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from ..content import style_profile as sp
from ..errors import AppError
from . import references
from .context import write_json

FOLDER = "style_profiles"                                # 사용자 데이터 폴더 아래 폴더 이름
FILE_NAME = "style-profile.json"                         # 프로필 파일 이름(앱이 정한다 — 사용자 글자는 파일 이름이 되지 않는다)
SCHEMA = 1
MAX_REFS = 3                                             # 프로필 재료로 읽는 참고 글 수 상한(원문 2~3편 기준)
MAX_FILE_BYTES = 64 * 1024                               # 프로필 파일 하나의 상한(숫자뿐이라 넉넉하다)


def profile_path(ctx):
    """프로필 파일 위치 — 폴더를 만들지도 읽지도 않는다."""
    return Path(ctx.workspace.root) / FOLDER / FILE_NAME


def _reference_ids(ctx, reference_ids=None):
    """재료 참고 글 번호들 — 지정하면 모양이 맞는 번호만 앞의 `MAX_REFS` 개, 아니면 목록(최근 고친 순)의 앞의 `MAX_REFS` 개."""
    if reference_ids is not None:
        values = [item for item in list(reference_ids) if references.is_id(item)]
        return values[:MAX_REFS]
    listing = references.list_references(ctx)
    return [entry.ref_id for entry in listing.entries[:MAX_REFS]]


def _photo_count(ref):
    """참고 글의 사진 수 — 보관 구조(`service/references.py` 의 `Reference.photo_count`, 정수 0 이상)에 사진 수가 있으면 그 값, 없으면(구버전 파일·사진 수 없는 글) None."""
    count = getattr(ref, "photo_count", None)
    if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
        return count
    return None


def extract_from_references(ctx, reference_ids=None):
    """등록된 참고 글 2~3편에서 문체 프로필을 뽑는다(읽기만 — 저장하지 않는다) → `StyleProfile` 또는 None(글이 2편 미만).
    참고 글에 사진 수(`photo_count` — 보관 파일의 선택 칸, 정수 0 이상 또는 None)가 있으면 `extract_style_profile(texts, photo_counts=…)` 로 그대로 넘겨
    사진 1장당 글자 수와 사진 자리 문단 구획 기준을 실제 사진 수로 계산한다. 사진 수가 없는 글(구버전 파일·모름)은 None 으로 넘어가 그 글만 사진 관련 계산에서 빠진다(모두 없으면 사진 관련 칸은 None — 미확인).
    참고 글 보관함을 읽지 못하면 None(보조 기능이라 초안 흐름을 막지 않는다)."""
    try:
        ids = _reference_ids(ctx, reference_ids)
        if len(ids) < sp.MIN_REFERENCE_TEXTS:
            return None
        refs = [references.open_reference(ctx, ref_id) for ref_id in ids]
        texts = [ref.body for ref in refs]
        counts = [_photo_count(ref) for ref in refs]
        photo_counts = counts if any(count is not None for count in counts) else None
        return sp.extract_style_profile(texts, photo_counts=photo_counts)
    except (AppError, ValueError):
        return None


def read_profile(ctx):
    """저장한 문체 프로필을 읽는다 → `StyleProfile` 또는 None(없거나 깨졌거나 모양이 틀리면 None — 고치거나 지우지 않는다)."""
    path = profile_path(ctx)
    try:
        info = os.lstat(path)
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA or set(raw) != {"schema", "profile"}:
        return None
    try:
        return sp.StyleProfile.from_dict(raw["profile"])
    except ValueError:
        return None


def save_profile(ctx, profile, *, unique_temp=True):
    """문체 프로필을 사용자 데이터 폴더에 원자적으로 저장한다 → `profile`. `StyleProfile` 이 아니면 `ValueError`."""
    if not isinstance(profile, sp.StyleProfile):
        raise ValueError("프로필이 올바르지 않다")
    write_json(profile_path(ctx), {"schema": SCHEMA, "profile": profile.to_dict()}, unique_temp=unique_temp)
    return profile


def refresh_profile(ctx, reference_ids=None):
    """등록된 참고 글에서 프로필을 다시 뽑아 저장한다 → `StyleProfile` 또는 None(글이 2편 미만이면 저장하지 않는다)."""
    profile = extract_from_references(ctx, reference_ids)
    if profile is None:
        return None
    return save_profile(ctx, profile)


def profile_for_draft(ctx):
    """초안 화면이 쓸 프로필 — 저장한 것이 있으면 그것, 없으면 저장하지 않고 등록된 참고 글에서 뽑아 돌려준다 → `StyleProfile` 또는 None.
    초안 만들기·열기에서 불리므로 파일을 만들지 않는다(읽기뿐)."""
    saved = read_profile(ctx)
    if saved is not None:
        return saved
    return extract_from_references(ctx)


__all__ = ["extract_from_references", "profile_for_draft", "profile_path", "read_profile", "refresh_profile", "save_profile"]
