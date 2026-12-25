"""고정 레퍼런스 글감 링크(결정 D-1191) — 자주 쓰는 참고 링크를 별칭과 함께 사용자 데이터 폴더 안
`reference_links.json` **파일 하나**에 보관하는 서비스(화면 없음). 프로그램을 닫았다 열어도 남고,
목록·추가·고치기·지우기를 한다. 앱은 그 주소를 열거나 가져오지 않는다 — 글자 그대로 보관하고 보여 줄 뿐이다.

규칙(모두 fail closed — 의심스러우면 쓰지도 읽지도 않고 고정 문장으로 거절한다):
  · **위치** — `ctx.workspace.root`(= `Workspace.resolve` 가 정한 사용자 데이터 폴더, 새 경로 계산을 만들지 않았다) 아래 `reference_links.json`.
    내용은 `schema`·`links` 두 칸뿐이고 `links` 의 한 항목은 `id`·`alias`·`url`·`created_at`·`updated_at` 다섯 칸뿐이다(UTF-8, BOM 없음).
  · **기본으로 들어 있는 링크** — 파일이 아직 없으면 접수된 `쁘띠엘의 작은세상`(`https://m.blog.naver.com/yamyam0429`, 별칭 `쁘띠엘의 작은세상`) 하나를 기본으로 보여 준다.
    **읽기만 하는 길(목록)은 파일을 만들지 않는다**(기본 링크는 메모리에서만 보인다). 사용자가 처음으로 고치거나 지우거나 더하면 그때 파일이 생기고,
    그 뒤에는 파일 내용 그대로다(기본 링크를 지우면 다시 나타나지 않는다 — 빈 목록도 파일로 남는다).
  · **번호는 앱이 만든다** — 영문 소문자·숫자 8자(`references.new_id`, 운영체제의 무작위 값). 사용자가 준 별칭·주소는 파일 이름이나 경로가 되지 않는다.
    고치기·지우기가 받은 번호도 `[a-z0-9]{8}` 모양일 때만 쓰고 아니면 파일을 만지지 않고 거절한다.
  · **한도** — 링크 최대 `MAX_LINKS`(30), 별칭 1–40자(다른 링크와 겹치면 거절), 주소 300자 이하, 같은 주소(방식·사이트 이름 대소문자 무시) 두 번은 거절.
    별칭·주소 모양 규칙은 `content/reference_links.py` 와 같은 함수를 쓴다(작성 선택 입력의 `참고 URL` 칸과 같은 규칙 — http·https 공개 주소만).
  · **저장 직전 키·토큰 모양 검사**(`security/scan.py` — 참고 글 보관함·초안 저장과 같은 검사기)를 별칭에 건다. 찾으면 아무것도 쓰지 않고 위치·종류만 알린다.
  · **저장은 원자적이다** — `context.write_json`(임시 파일에 다 쓰고 디스크에 내려보낸 뒤 이름을 바꿔 넣는다, `unique_temp=True`).
    쓰다 실패(`OSError`)하면 오류는 기존 `FILE_WRITE_FAILED`·`DISK_FULL` 이고 문장의 경로 자리에는 실제 경로 대신 고정 이름 `고정 레퍼런스 파일` 을 쓴다.
  · **저장 파일이 링크(윈도의 정션 포함)이거나 보통 파일이 아니면** 목록·추가·고치기·지우기 **모두** 거절한다(링크 너머로는 읽지도 쓰지도 않는다).
    읽을 수 없는 파일(JSON 불량·칸 모양 틀림·한도 초과·256KB 초과)도 조용히 덮어쓰지 않고 고정 문장으로 거절한다 — 깨진 파일은 고치거나 지우지 않는다.
  · **지우기는 확인(`confirmed=True`)이 있어야 한다**(아니면 아무것도 하지 않고 `CONFIRMATION_REQUIRED`). 지운 링크는 되돌릴 수 없다(백업에 담지 않는다).
  · **별칭·주소·경로는 오류·로그·예외에 되풀이하지 않는다** — 오류는 기존 오류 체계의 `CONTENT_INVALID`·`CONTENT_NOT_FOUND`·`CONFIRMATION_REQUIRED`·`FILE_WRITE_FAILED`·`DISK_FULL` 이고 문장은 고정이다
    (`Link` 의 `repr` 에도 별칭·주소가 없다). OS 오류는 잡아서 버리고 오류는 `except` 밖에서 새로 낸다.
  · 표준 라이브러리와 기존 서비스 함수만 쓴다: 네트워크·하위 프로세스·AI·표준 출력·로그 0. 새 시계를 읽지 않는다(`ctx.stamp()`).
알려 둔 한계: 파일은 암호화하지 않는다(이 PC 의 사용자 데이터 폴더에 평문 JSON 이다). 같은 파일의 동시 저장을 막는 잠금은 없다(앱은 한 번에 하나만 열린다) — 두 프로세스가 동시에 고치면 마지막 쓰기가 이긴다.
"""
from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass, field

from ..content import reference_links as rules
from ..errors import AppError
from ..security import scan
from . import own_posts, references
from .context import write_json
from .projects import require_confirmation

SUBJECT = "고정 레퍼런스"
FILENAME = "reference_links.json"                       # 사용자 데이터 폴더 아래 파일 이름
SCHEMA = 1
MAX_LINKS = 30                                          # 보관할 링크의 개수 상한
ALIAS_MIN, ALIAS_MAX = rules.ALIAS_MIN, rules.ALIAS_MAX   # 별칭 글자 수(앞뒤 공백을 걷은 뒤)
MAX_URL = rules.MAX_URL                                 # 주소 글자 수 상한 — `참고 URL` 칸과 같은 값
MAX_FILE_BYTES = 256 * 1024                             # 보관 파일 하나의 상한
DEFAULT_ID = "seedlink"                                 # 파일이 없을 때 보여 주는 기본 링크의 번호(고정 — 파일을 만들기 전에도 화면이 같은 번호를 쓴다)
DEFAULT_ALIAS = "쁘띠엘의 작은세상"
DEFAULT_URL = "https://m.blog.naver.com/yamyam0429"     # 접수된 고정 레퍼런스(2026-12-25, 총괄 공지)
DEFAULT_STAMP = "2026-12-25T00:00:00Z"

_KEYS = frozenset({"schema", "links"})
_LINK_KEYS = frozenset({"id", "alias", "url", "created_at", "updated_at"})
_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
_WHERE = "고정 레퍼런스 파일"                           # 쓰기 실패 문장에 실제 경로 대신 쓰는 고정 이름

# 거절 사유 — 사용자에게 보이는 고정 문장이다(별칭·주소·경로·번호는 어떤 문장에도 없다). 별칭·주소 모양은 `content/reference_links.py` 와 같은 문장이다.
_R_ID = "고정 레퍼런스 번호가 올바르지 않아요"
_R_ALIAS_DUP = "같은 별칭이 이미 있어요. 다른 별칭을 적어 주세요"
_R_URL_DUP = "같은 주소가 이미 있어요"
_R_FULL = f"고정 레퍼런스는 {MAX_LINKS}개까지만 저장할 수 있어요. 쓰지 않는 링크를 지운 뒤 다시 저장해 주세요"
_R_FILE = "고정 레퍼런스 파일이 올바르지 않아요. 바로 가기나 다른 종류의 파일이 아니어야 해요"
_R_READ = "고정 레퍼런스 파일을 읽을 수 없어요"
_R_BROKEN = "저장한 고정 레퍼런스 파일이 올바르지 않아 읽지 않았어요"
_R_NO_ID = "새 고정 레퍼런스 번호를 만들지 못했어요. 잠시 뒤 다시 해 주세요"
_R_SECRET = "그 부분을 지운 뒤 다시 적어 주세요 — 앱은 별칭을 자동으로 지우거나 바꾸지 않아요"
_NOT_FOUND = "고정 레퍼런스"


@dataclass(frozen=True)
class Link:
    """보관한 링크 하나 — 번호·별칭·주소·만든 때·고친 때(`2026-12-25T00:00:00Z` 꼴의 UTC). 불변이고 별칭과 주소는 `repr` 에 나오지 않는다."""
    link_id: str
    alias: str = field(repr=False)
    url: str = field(repr=False)
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class Listing:
    """보관한 링크들(넣은 순서) + 저장 파일이 아직 없어 기본 링크를 보여 주는지(`seeded`)."""
    links: tuple
    seeded: bool = False


def _refuse(reason):
    """기존 오류 체계(`CONTENT_INVALID`)의 고정 문장 오류 — 별칭·주소·경로·번호는 문장에도 세부에도 없다."""
    return AppError("CONTENT_INVALID", {"항목": f"{SUBJECT} — {reason}"}, detail=reason)


def _not_found():
    return AppError("CONTENT_NOT_FOUND", {"항목": _NOT_FOUND}, detail="없는 고정 레퍼런스")


def is_id(link_id):
    """번호 모양(`[a-z0-9]{8}` 의 글)인가 — 고치기·지우기가 받는 번호는 이것뿐이다."""
    return references.is_id(link_id)


def default_link():
    """파일이 아직 없을 때 보여 주는 기본 링크 — `쁘띠엘의 작은세상`(접수된 고정 레퍼런스)."""
    return Link(DEFAULT_ID, DEFAULT_ALIAS, DEFAULT_URL, DEFAULT_STAMP, DEFAULT_STAMP)


def file_path(ctx):
    """보관 파일의 위치(`<사용자 데이터 폴더>/reference_links.json`) — 만들지도 읽지도 않는다."""
    return ctx.workspace.root / FILENAME


def _lstat(path):
    """링크를 따라가지 않는 상태 정보 또는 None(없음·권한·잘못된 글자 …). OS 오류의 글에는 경로가 들어 있으므로 버린다."""
    try:
        return os.lstat(path)
    except (OSError, ValueError):
        return None


def _file_problem(path):
    """보관 파일이 링크(윈도의 정션 포함)이거나 보통 파일이 아니면 **아직 내지 않은** 오류 객체, 아니면 None(아직 없어도 None)."""
    info = _lstat(path)
    if info is not None and (not stat.S_ISREG(info.st_mode) or own_posts._link_like(info)):
        return _refuse(_R_FILE)
    return None


# ---- 검사 -----------------------------------------------------------------------------------------------------------------------------
def _clean(alias, url):
    """별칭·주소 정리·검사(`content/reference_links.py` — `참고 URL` 칸과 같은 함수) → `(깨끗한 별칭, 깨끗한 주소, None)` 또는 `(None, None, 사유)`."""
    clean_alias, clean_url, reason = rules.clean(alias, url)
    if reason is None:                                     # 저장 직전 키·토큰 모양 검사 — 참고 글 보관함·초안 저장과 같은 검사기다(찾으면 아무것도 쓰지 않고, 위치와 유형만 알린다)
        found = scan.scan_fields({"별칭": clean_alias})
        if found:
            reason = f"{scan.describe(found[0])}. {_R_SECRET}"
    if reason is not None:
        return None, None, reason
    return clean_alias, clean_url, None


# ---- 읽기·쓰기 -------------------------------------------------------------------------------------------------------------------------
def _from_raw(raw):
    """읽은 JSON → 링크 하나 또는 None(깨진 파일). 칸 이름이 정확히 다섯 개이고 값이 정해진 모양일 때만."""
    if not isinstance(raw, dict) or set(raw) != _LINK_KEYS:
        return None
    link_id, alias, url, created, updated = raw["id"], raw["alias"], raw["url"], raw["created_at"], raw["updated_at"]
    if not is_id(link_id) or not all(isinstance(value, str) for value in (alias, url, created, updated)):
        return None
    if _STAMP.fullmatch(created) is None or _STAMP.fullmatch(updated) is None:
        return None
    if rules.alias_reason(alias) is not None or rules.url_reason(url) is not None:
        return None
    return Link(link_id, alias, url, created, updated)


def _parse(data):
    """읽은 바이트 → 링크 목록 또는 None(깨진 파일)."""
    try:
        raw = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(raw, dict) or set(raw) != _KEYS or type(raw["schema"]) is not int or raw["schema"] != SCHEMA:
        return None
    rows = raw["links"]
    if not isinstance(rows, list) or len(rows) > MAX_LINKS:
        return None
    links, ids, aliases, urls = [], set(), set(), set()
    for row in rows:
        found = _from_raw(row)
        if found is None or found.link_id in ids or rules.alias_key(found.alias) in aliases or rules.url_key(found.url) in urls:
            return None
        ids.add(found.link_id)
        aliases.add(rules.alias_key(found.alias))
        urls.add(rules.url_key(found.url))
        links.append(found)
    return tuple(links)


def _load(ctx):
    """보관 파일을 읽는다 → `Listing`. 파일이 없으면 기본 링크 하나(`seeded=True`), 링크가 하나도 없게 저장된 파일은 빈 목록이다. 깨졌으면 거절한다."""
    path = file_path(ctx)
    problem = _file_problem(path)
    if problem is not None:
        raise problem
    info = _lstat(path)
    if info is None:
        return Listing((default_link(),), True)
    if info.st_size > MAX_FILE_BYTES:
        raise _refuse(_R_BROKEN)
    data, reason = own_posts._read_prefix(path, MAX_FILE_BYTES + 1, info)       # 읽기 전용 `rb` 로 상한 + 1 바이트까지만(`own_posts` 의 읽기 규칙 그대로)
    if reason is not None or len(data) > MAX_FILE_BYTES:
        raise _refuse(_R_READ if reason is not None else _R_BROKEN)
    links = _parse(data)
    if links is None:
        raise _refuse(_R_BROKEN)
    return Listing(links, False)


def _save(ctx, links):
    """링크 목록을 원자적으로 쓴다(`context.write_json`) → 성공이면 None, 실패면 **아직 내지 않은** 오류 객체(경로 없는 고정 이름의 `FILE_WRITE_FAILED`·`DISK_FULL`)."""
    data = {"schema": SCHEMA, "links": [{"id": link.link_id, "alias": link.alias, "url": link.url, "created_at": link.created_at, "updated_at": link.updated_at} for link in links]}
    failure = None
    try:
        write_json(file_path(ctx), data, unique_temp=True)
    except AppError as error:
        failure = error.code
        error.__traceback__ = None                         # 호출 흔적이 붙드는 별칭·주소·경로를 놓는다
    finally:
        data = None
    if failure is None:
        return None
    return AppError("DISK_FULL" if failure == "DISK_FULL" else "FILE_WRITE_FAILED", {"경로": _WHERE}, detail="고정 레퍼런스 파일을 쓰지 못했다")


def _free_id(links):
    """겹치지 않는 새 번호(`references.new_id`). 겹치면 정해진 횟수까지 다시 만들고 그래도 못 찾으면 None(부른 쪽이 거절한다)."""
    taken = {link.link_id for link in links}
    for _ in range(references.ID_TRIES):
        candidate = references.new_id()
        if is_id(candidate) and candidate not in taken:
            return candidate
    return None


# ---- 공개 함수 --------------------------------------------------------------------------------------------------------------------------
def list_links(ctx):
    """보관한 링크 목록(넣은 순서) → `Listing`. 읽기만 한다(파일이 없으면 기본 링크 하나를 보여 줄 뿐 파일을 만들지 않는다)."""
    return _load(ctx)


def add_link(ctx, *, alias, url):
    """별칭·주소로 링크 하나를 더한다 → `Link`. 검사에 걸리거나 한도(30개)를 넘거나 별칭·주소가 겹치면 아무것도 쓰지 않고 `CONTENT_INVALID`(고정 문장).
    새 번호·만든 때는 이 함수가 정한다."""
    clean_alias, clean_url, reason = _clean(alias, url)
    alias = url = None
    if reason is not None:
        raise _refuse(reason)
    listing = _load(ctx)
    links = list(listing.links)
    if len(links) >= MAX_LINKS:
        raise _refuse(_R_FULL)
    if any(rules.alias_key(link.alias) == rules.alias_key(clean_alias) for link in links):
        raise _refuse(_R_ALIAS_DUP)
    if any(rules.url_key(link.url) == rules.url_key(clean_url) for link in links):
        raise _refuse(_R_URL_DUP)
    link_id = _free_id(links)
    if link_id is None:
        raise _refuse(_R_NO_ID)
    stamp = ctx.stamp()
    added = Link(link_id, clean_alias, clean_url, stamp, stamp)
    problem = _save(ctx, [*links, added])
    if problem is not None:
        raise problem
    return added


def update_link(ctx, link_id, *, alias, url):
    """보관한 링크의 별칭·주소를 덮어쓴다(원자적) → 고친 `Link`(만든 때는 그대로, 고친 때만 바뀐다). 바뀐 것이 없으면 아무것도 쓰지 않고 있던 링크를 돌려준다.
    한도를 넘거나 겹치면 아무것도 쓰지 않는다(옛 값이 그대로). 없는 링크는 `CONTENT_NOT_FOUND`, 깨진 파일은 덮어쓰지 않고 `CONTENT_INVALID`."""
    if not is_id(link_id):
        link_id = alias = url = None
        raise _refuse(_R_ID)
    clean_alias, clean_url, reason = _clean(alias, url)
    alias = url = None
    if reason is not None:
        raise _refuse(reason)
    links = list(_load(ctx).links)
    index = next((number for number, link in enumerate(links) if link.link_id == link_id), None)
    if index is None:
        raise _not_found()
    others = [link for number, link in enumerate(links) if number != index]
    if any(rules.alias_key(link.alias) == rules.alias_key(clean_alias) for link in others):
        raise _refuse(_R_ALIAS_DUP)
    if any(rules.url_key(link.url) == rules.url_key(clean_url) for link in others):
        raise _refuse(_R_URL_DUP)
    old = links[index]
    if old.alias == clean_alias and old.url == clean_url:
        return old
    changed = Link(old.link_id, clean_alias, clean_url, old.created_at, ctx.stamp())
    links[index] = changed
    problem = _save(ctx, links)
    if problem is not None:
        raise problem
    return changed


def delete_link(ctx, link_id, *, confirmed):
    """보관한 링크 하나를 지운다 — 확인(`confirmed=True`)이 있어야 하고, 아니면 아무것도 하지 않고 `CONFIRMATION_REQUIRED`. 없는 링크는 `CONTENT_NOT_FOUND`.
    기본 링크를 지우면 빈 목록을 저장해 다시 나타나지 않게 한다. 되돌릴 수 없다."""
    require_confirmation(confirmed, "고정 레퍼런스 지우기")
    if not is_id(link_id):
        link_id = None
        raise _refuse(_R_ID)
    links = list(_load(ctx).links)
    remaining = [link for link in links if link.link_id != link_id]
    if len(remaining) == len(links):
        raise _not_found()
    problem = _save(ctx, remaining)
    if problem is not None:
        raise problem


__all__ = ["Link", "Listing", "add_link", "default_link", "delete_link", "file_path", "is_id", "list_links", "update_link"]
