"""블로그 '사진 → 글감' 요청·결과의 규격(스키마 `chanceblog.photo-draft-request/1`·`chanceblog.photo-draft-result/1`)과 검증·상태 규칙 — 순수 파이썬이다(파일·시계·무작위·네트워크·표준 출력 없음).

`chanceblog-desktop`(① 주제·레퍼런스)이 이 PC 안의 로컬 폴더(`<요청 루트>/<request_id>/`)에 `request.json` 한 파일을 쓰고(사진은 경로만 가리킨다 — 업로드 0),
크루(중계 큐 `photo-draft-queue.js`)와 담당 에이전트가 같은 폴더에 `result.json`(초안·배치·캡션·대체 글)을 채우면 앱이 **믿지 않고 다시 검증**해 ② 초안 작성과 `사진 정리`에 넣는다.
네트워크 호출·키는 없다. 기존 이미지 요청(`content/image_request.py`, `chanceblog.image-request/1`)과 루트·스키마·요청 번호 앞글자(`pd-`)가 모두 달라 섞이지 않는다.

규격(모두 fail closed — 조금이라도 어긋나면 받지 않는다):
  · 요청(`SCHEMA`) — 칸은 `REQUEST_KEYS` 11개뿐. `request_id` 는 `^[a-z0-9][a-z0-9-]{7,39}$`.
    `count` 는 1..8, `photos` 는 `count` 장(사진마다 `photo_id`=`p001`~`p999` 겹침 없음 · `order`=index+1 · 이 PC 절대 경로 · `ext`(jpg·jpeg·png·webp) · `bytes`(1..20MB, 전체 100MB 이하) · `sha256` 64자).
    `title` 1~80자, `memo` 0~300자·최대 2줄(선택, 빈 글 허용).
    `style_references` 는 0..2편 — 참고 글 보관함의 본문이 있는 글만(`ref_id` 8자 · `title` ≤80자 · `usage`: `style_only` · `body`: 앞 4,000자 · `chars`: 원문 글자 수 · `truncated`: 잘렸나).
    `rules` 는 정확히 7칸(문체만 참고·내용 복사 금지·지어내기 금지·불확실 표시 `확인 필요`·캡션 확인 필수·자동 발행 금지·한국어).
  · 결과(`RESULT_SCHEMA`) — 칸은 `RESULT_KEYS` 7개뿐. `status` 는 `queued`·`in_progress`·`completed`·`failed`·`rejected`.
    완료(`completed`)일 때만 `draft`(`title` ≤80자 · `body` ≤8,000자, `[이미지 N]` 이 1..count 각각 정확히 한 번, `{{`·`}}` 금지 · `warnings` ≤20개 각 ≤200자)와
    `placements`(`count` 개 — `photo_id`·`slot`(1..count 각각 한 번)·`section`(`도입` 또는 본문의 소제목 줄 그대로)·`caption`(≤100자, 사진 설명 글 규칙)·`alt`(≤100자 한국어 한 줄)·`uncertain_label`·`uncertain_reason`)가 있다.
    그 밖의 상태는 `draft` 가 `null`, `placements` 가 빈 목록이다.
  · 상태(`state_of`) — 결과가 없거나 `queued` 이면 요청 시각(`requested_at`)부터, `in_progress` 이면 결과 갱신 시각(`updated_at`)부터 `TIMEOUT_SECONDS`(10분, D-1206)이 지나면 시간 초과(`timeout`).
    상태를 바꾸지는 않는다 — 화면이 '다시 요청할 수 있어요' 를 보일 뿐이다.
  · 경로 — 요청 루트는 절대 경로만(인터넷 주소·네트워크 위치·`..`·260자 초과·제어 문자 거절) `directory_problem` 이 본다.
    사진 파일 검증(링크 아님·크기·해시)은 `service/photo_draft.py` 가 한다.
  · 자리 바꾸기(`converted_body`) — 결과 `placements[].slot`(N) → `photo_id` → 사진 정리의 사진 번호 K 로 `[이미지 N]` 을 `{{사진 K}}` 로 바꾼다(앱의 본문 자리 표시 규칙).
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timedelta

from ..errors import AppError
from . import photo_manifest as pm
from .profiles import clean_line

SCHEMA = "chanceblog.photo-draft-request/1"
RESULT_SCHEMA = "chanceblog.photo-draft-result/1"
REQUESTER = "chanceblog-desktop"
GUIDELINES_VERSION = "photo-draft-v1"

MIN_COUNT, MAX_COUNT = 1, 8
MAX_REQUEST_ID = 40
MAX_TITLE = 80
MAX_MEMO = 300
MAX_MEMO_LINES = 2
MAX_STYLE_REFS = 2
MAX_STYLE_TITLE = 80
MAX_STYLE_BODY = 4000
MAX_STYLE_CHARS = 100_000
MAX_DRAFT_TITLE = 80
MAX_DRAFT_BODY = 8000
MAX_WARNINGS = 20
MAX_WARNING = 200
MAX_SECTION = 60
MAX_CAPTION = 100
MAX_ALT = 100
MAX_REASON = 100
MAX_ERROR = 200
MAX_STAMP = 40
MAX_PHOTO_BYTES = 20 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
MAX_REQUEST_BYTES = 64 * 1024
MAX_RESULT_BYTES = 128 * 1024
MAX_DIRECTORY = 260
EXTS = ("jpg", "jpeg", "png", "webp")
STYLE_USAGE = "style_only"
INTRO_SECTION = "도입"
UNCERTAIN_MARKER = "확인 필요"

RULES = {"language": "ko", "style_only": True, "no_content_copy": True, "no_invented_facts": True, "uncertain_marker": UNCERTAIN_MARKER,
         "caption_review_required": True, "no_auto_publish": True}
STATUSES = ("queued", "in_progress", "completed", "failed", "rejected")
SYNC_STATUSES = ("queued", "in_progress")                      # 아직 끝나지 않아 더 기다리는 상태
TIMEOUT_SECONDS = 10 * 60                                     # 크루가 켜져 있으면 보통 1~2분 안에 끝난다 — 30분 대기 대신 10분에 멈추고 '크루가 켜져 있는지 확인해 주세요'를 안내한다(D-1206)

REQUEST_KEYS = ("schema", "request_id", "guidelines_version", "count", "title", "memo", "photos", "style_references", "rules", "requested_at", "requester")
PHOTO_KEYS = ("photo_id", "order", "path", "ext", "bytes", "sha256")
STYLE_REF_KEYS = ("ref_id", "title", "usage", "body", "chars", "truncated")
RULE_KEYS = ("language", "style_only", "no_content_copy", "no_invented_facts", "uncertain_marker", "caption_review_required", "no_auto_publish")
RESULT_KEYS = ("schema", "request_id", "status", "draft", "placements", "error", "updated_at")
DRAFT_KEYS = ("title", "body", "warnings")
PLACEMENT_KEYS = ("photo_id", "slot", "section", "caption", "alt", "uncertain_label", "uncertain_reason")

REQUEST_ID = re.compile(r"[a-z0-9][a-z0-9-]{7,39}")
PHOTO_ID = re.compile(r"p[0-9]{3}")
REF_ID = re.compile(r"[a-z0-9]{8}")
SHA256 = re.compile(r"[0-9a-f]{64}")
IMAGE_TOKEN = re.compile(r"\[이미지 ([1-9][0-9]*)\]")
_WIN_ABS = re.compile(r"[A-Za-z]:[\\/]")
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]+:")
_DRIVE = re.compile(r"[A-Za-z]:")
_SEPARATORS = re.compile(r"[\\/]+")
_BAD_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp"})

_R_ID = "사진 글감 요청 번호가 올바르지 않아요"
_R_SHAPE = "사진 글감 요청의 모양이 올바르지 않아요"
_R_RESULT_SHAPE = "받은 사진 글감 결과의 모양이 올바르지 않아요"
_R_TEXT = "사진 글감 요청에 쓸 수 없는 글이 있어요"
_R_TITLE = "제목은 한 줄로 1~80자여야 해요"
_R_MEMO = "메모는 300자까지 두 줄 안으로 적어 주세요"
_R_GUIDELINE = "사진 글감 기준 판이 올바르지 않아요"
_R_RULES = "사진 글감 요청 규칙이 올바르지 않아요"
_R_COUNT = "사진은 한 번에 1장에서 8장까지 보낼 수 있어요"
_R_PHOTO = "사진 정보가 올바르지 않아요"
_R_PHOTO_BYTES = "사진은 장당 20MB, 모두 합쳐 100MB까지 보낼 수 있어요"
_R_PHOTO_PATH = "사진 파일 위치가 올바르지 않아요. 이 컴퓨터에 저장된 사진을 골라 주세요"
_R_PHOTO_EXT = "지원하지 않는 사진 형식이에요. JPG·PNG·WebP 사진만 쓸 수 있어요"
_R_PHOTO_SHA = "사진 파일 정보가 올바르지 않아요"
_R_STYLE_REF = "말투 참고 글이 올바르지 않아요"
_R_STYLE_COUNT = "말투 참고 글은 최대 2편까지 고를 수 있어요"
_R_TIME = "요청 시각이 올바르지 않아요"
_R_DIR = "사진 글감 요청 폴더 경로가 올바르지 않아요. 이 컴퓨터의 절대 경로로 다시 정해 주세요"
_R_STATUS = "받은 사진 글감 상태가 올바르지 않아요"
_R_DRAFT = "받은 초안의 모양이 올바르지 않아요"
_R_BODY = "받은 초안 본문이 올바르지 않아요"
_R_SLOT = "받은 초안의 사진 자리 표시가 올바르지 않아요"
_R_PLACEMENT = "받은 사진 배치 정보가 올바르지 않아요"
_R_SECTION = "받은 사진의 들어갈 곳이 올바르지 않아요"
_R_CAPTION = "받은 사진 설명 글이 올바르지 않아요"
_R_ALT = "받은 대체 글이 올바르지 않아요"
_R_UNCERTAIN = "받은 확인 필요 표시가 올바르지 않아요"
_R_WARNINGS = "받은 확인 안내 글이 올바르지 않아요"
_R_ERROR = "받은 실패 이유가 올바르지 않아요"
_R_BIG = "사진 글감 정보가 너무 커요"


def _invalid(reason):
    """기존 오류 체계(`CONTENT_INVALID`)의 고정 문장 오류 — 글·경로·파일 이름은 문장에도 세부에도 없다."""
    return AppError("CONTENT_INVALID", {"항목": f"사진 글감 요청 — {reason}"}, detail=reason)


def is_request_id(value):
    """`request_id` 모양(`^[a-z0-9][a-z0-9-]{7,39}$`)."""
    return isinstance(value, str) and len(value) <= MAX_REQUEST_ID and REQUEST_ID.fullmatch(value) is not None


def is_photo_id(value):
    return isinstance(value, str) and PHOTO_ID.fullmatch(value) is not None and int(value[1:]) >= 1


def is_ref_id(value):
    return isinstance(value, str) and REF_ID.fullmatch(value) is not None


def _is_int(value):
    return type(value) is int


def _no_control(value, allow_newline=False):
    for ch in value:
        code = ord(ch)
        if allow_newline and ch in ("\n", "\t"):
            continue
        if code < 0x20 or code == 0x7f:
            return False
    return True


def _one_line(value, limit, *, required=False, reason=_R_TEXT):
    """한 줄 글 검사 — 줄바꿈·제어 문자 없음, 다듬은 길이 `limit` 이하(필수면 비어 있지 않음). 그대로 돌려준다."""
    if not isinstance(value, str) or len(value) > limit * 4 or not _no_control(value):
        raise _invalid(reason)
    text = clean_line(value)
    if len(text) > limit or (required and not text):
        raise _invalid(reason)
    return text


def _multiline(value, limit, lines, *, reason=_R_TEXT):
    """여러 줄 글 검사 — 줄바꿈·탭 말고 다른 제어 문자 없음, 줄 수 `lines` 이하, 길이 `limit` 이하. 그대로 돌려준다."""
    if not isinstance(value, str) or len(value) > limit * 4 or not _no_control(value, True):
        raise _invalid(reason)
    if len(value.split("\n")) > lines or len(value) > limit:
        raise _invalid(reason)
    return value


def time_problem(value):
    """ISO 8601 시각에 시간대가 있는가 — 없거나 읽을 수 없으면 사유, 괜찮으면 None."""
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_STAMP or value != value.strip():
        return _R_TIME
    try:
        found = datetime.fromisoformat(value)
    except ValueError:
        return _R_TIME
    if found.tzinfo is None or found.utcoffset() is None:
        return _R_TIME
    return None


def parse_time(value):
    """ISO 8601 시각 → 시간대가 있는 `datetime`(없거나 틀리면 `CONTENT_INVALID`)."""
    problem = time_problem(value)
    if problem is not None:
        raise _invalid(problem)
    return datetime.fromisoformat(value)


def directory_problem(path):
    """사진 글감 요청 루트 폴더의 모양 검사 → 거절 사유 또는 None. 이 PC 의 절대 경로만 받고 인터넷 주소·네트워크 위치·`..`·260자 초과·제어 문자를 거절한다(파일을 만지지 않는다)."""
    if not isinstance(path, str) or not path.strip() or path != path.strip() or any(unicodedata.category(ch) in _BAD_CATEGORIES for ch in path):
        return _R_DIR
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return _R_DIR
    if len(path) > MAX_DIRECTORY:
        return _R_DIR
    if path.replace("/", "\\").startswith("\\\\") or _SCHEME.match(path):
        return _R_DIR
    if "*" in path or "?" in path or (path[2:] if _DRIVE.match(path) else path).count(":"):
        return _R_DIR
    absolute = _WIN_ABS.match(path) is not None or path.startswith("/")          # 드라이브 절대 경로 또는 맨 앞 슬래시(윈도의 현재 드라이브 뿌리 포함)
    parts = [part for part in _SEPARATORS.split(path) if part and not _DRIVE.fullmatch(part)]
    if not absolute or ".." in parts:
        return _R_DIR
    return None


def is_korean_alt(value):
    """대체 글 규칙 — 비어 있지 않은 쉬운 한국어 한 줄: 줄바꿈·제어 문자 없음, 100자 이하, 한글 한 글자 이상(크루 중계 큐와 같은 규칙)."""
    if not isinstance(value, str) or len(value) > MAX_ALT or not _no_control(value):
        return False
    if any(unicodedata.category(ch) in _BAD_CATEGORIES for ch in value):
        return False
    text = value.strip()
    if not text or len(text) > MAX_ALT:
        return False
    if any(ch in text for ch in ("{{", "}}")):
        return False
    return any("가" <= ch <= "힣" for ch in text)


def _caption_problem(value):
    """사진 설명 글 — 사진 정보 규칙(`photo_manifest.check_text('caption')`)과 `{{ }}` 금지."""
    if not isinstance(value, str) or "{{" in value or "}}" in value:
        return _R_CAPTION
    clean, reason = pm.check_text("caption", value)
    if reason is not None or not clean or clean != value or len(clean) > MAX_CAPTION:
        return _R_CAPTION
    return None


def _alt_problem(value):
    """대체 글 — 한국어 한 줄 + 사진 정보 글칸 규칙(비밀·주민번호·결과 약속 표현·보이지 않는 글자 거절)."""
    if not is_korean_alt(value):
        return _R_ALT
    clean, reason = pm.check_text("caption", value)
    if reason is not None or clean != value:
        return _R_ALT
    return None


def photo_ext(path):
    """사진 경로의 확장자(소문자, 점 없음) — 지원하는 확장자가 아니면 빈 글."""
    if not isinstance(path, str):
        return ""
    name = _SEPARATORS.split(path)[-1]
    if "." not in name:
        return ""
    ext = name.rsplit(".", 1)[1].lower()
    return ext if ext in EXTS else ""


def build_photo(index, path, size, digest):
    """사진 하나(순서 `index`, 0부터) → 요청의 `photos[]` 항목. 확장자는 경로에서 읽는다."""
    if not _is_int(index) or not 0 <= index < MAX_COUNT:
        raise _invalid(_R_COUNT)
    ext = photo_ext(path)
    if not ext:
        raise _invalid(_R_PHOTO_EXT)
    return {"photo_id": f"p{index + 1:03d}", "order": index + 1, "path": path, "ext": ext, "bytes": size, "sha256": digest}


def build_style_ref(ref_id, title, body):
    """말투 참고 글 하나 → 요청의 `style_references[]` 항목. 본문은 앞 `MAX_STYLE_BODY`(4,000)자까지만 싣는다."""
    if not is_ref_id(ref_id):
        raise _invalid(_R_STYLE_REF)
    if not isinstance(title, str) or not isinstance(body, str):
        raise _invalid(_R_STYLE_REF)
    head = clean_line(title)
    if len(head) > MAX_STYLE_TITLE or not _no_control(title):
        raise _invalid(_R_STYLE_REF)
    chars = len(body)
    if chars < 1 or chars > MAX_STYLE_CHARS:
        raise _invalid(_R_STYLE_REF)
    if not _no_control(body, True):
        raise _invalid(_R_STYLE_REF)
    return {"ref_id": ref_id, "title": head, "usage": STYLE_USAGE, "body": body[:MAX_STYLE_BODY], "chars": chars, "truncated": chars > MAX_STYLE_BODY}


def build_request(*, request_id, title, memo="", photos=(), style_references=(), requested_at):
    """요청 하나를 만들고 `validate_request` 로 검사해 돌려준다. 사진 1~8장, 말투 참고 0~2편."""
    if not is_request_id(request_id):
        raise _invalid(_R_ID)
    if len(photos) < MIN_COUNT or len(photos) > MAX_COUNT:
        raise _invalid(_R_COUNT)
    if len(style_references) > MAX_STYLE_REFS:
        raise _invalid(_R_STYLE_COUNT)
    when = time_problem(requested_at)
    if when is not None:
        raise _invalid(when)
    request = {
        "schema": SCHEMA, "request_id": request_id, "guidelines_version": GUIDELINES_VERSION, "count": len(photos),
        "title": _one_line(title, MAX_TITLE, required=True, reason=_R_TITLE),
        "memo": _multiline(str(memo), MAX_MEMO, MAX_MEMO_LINES, reason=_R_MEMO),
        "photos": list(photos), "style_references": list(style_references), "rules": dict(RULES),
        "requested_at": requested_at, "requester": REQUESTER,
    }
    return validate_request(request)


def _photo_problem(raw, index):
    if not isinstance(raw, dict) or set(raw) != set(PHOTO_KEYS):
        return _R_PHOTO
    photo_id = raw["photo_id"]
    if not is_photo_id(photo_id) or int(photo_id[1:]) < 1:
        return _R_PHOTO
    if not _is_int(raw["order"]) or raw["order"] != index + 1:
        return _R_PHOTO
    path = raw["path"]
    if not isinstance(path, str) or pm.path_problem(path) is not None:
        return _R_PHOTO_PATH
    ext = raw["ext"]
    if not isinstance(ext, str) or ext not in EXTS or photo_ext(path) != ext:
        return _R_PHOTO_EXT
    size = raw["bytes"]
    if not _is_int(size) or not 1 <= size <= MAX_PHOTO_BYTES:
        return _R_PHOTO_BYTES
    digest = raw["sha256"]
    if not isinstance(digest, str) or SHA256.fullmatch(digest) is None:
        return _R_PHOTO_SHA
    return None


def _style_ref_problem(raw):
    if not isinstance(raw, dict) or set(raw) != set(STYLE_REF_KEYS):
        return _R_STYLE_REF
    if not is_ref_id(raw["ref_id"]):
        return _R_STYLE_REF
    title = raw["title"]
    if not isinstance(title, str) or len(title) > MAX_STYLE_TITLE or not _no_control(title):
        return _R_STYLE_REF
    if raw["usage"] != STYLE_USAGE:
        return _R_STYLE_REF
    body = raw["body"]
    if not isinstance(body, str) or len(body) > MAX_STYLE_BODY or not _no_control(body, True):
        return _R_STYLE_REF
    chars = raw["chars"]
    if not _is_int(chars) or not 0 <= chars <= MAX_STYLE_CHARS:
        return _R_STYLE_REF
    if type(raw["truncated"]) is not bool:
        return _R_STYLE_REF
    return None


def _rules_problem(raw):
    if not isinstance(raw, dict) or set(raw) != set(RULE_KEYS):
        return _R_RULES
    for name in RULE_KEYS:
        expected = RULES[name]
        if type(expected) is bool:
            if raw[name] is not expected:
                return _R_RULES
        elif raw[name] != expected:
            return _R_RULES
    return None


def validate_request(data):
    """요청 dict 를 엄격하게 본다 — 칸 이름이 정확히 같고 종류·한도·규칙이 모두 맞아야 한다(아니면 `CONTENT_INVALID`)."""
    if not isinstance(data, dict) or set(data) != set(REQUEST_KEYS):
        raise _invalid(_R_SHAPE)
    if data["schema"] != SCHEMA:
        raise _invalid(_R_SHAPE)
    if data["guidelines_version"] != GUIDELINES_VERSION:
        raise _invalid(_R_GUIDELINE)
    if not is_request_id(data["request_id"]):
        raise _invalid(_R_ID)
    count = data["count"]
    if not _is_int(count) or not MIN_COUNT <= count <= MAX_COUNT:
        raise _invalid(_R_COUNT)
    if not isinstance(data["title"], str) or len(data["title"]) > MAX_TITLE or not data["title"].strip() or not _no_control(data["title"]):
        raise _invalid(_R_TITLE)
    memo = data["memo"]
    if not isinstance(memo, str) or len(memo) > MAX_MEMO or not _no_control(memo, True) or len(memo.split("\n")) > MAX_MEMO_LINES:
        raise _invalid(_R_MEMO)
    photos = data["photos"]
    if not isinstance(photos, list) or len(photos) != count:
        raise _invalid(_R_COUNT)
    seen_ids, total = [], 0
    for index, raw in enumerate(photos):
        problem = _photo_problem(raw, index)
        if problem is not None:
            raise _invalid(problem)
        if raw["photo_id"] in seen_ids:
            raise _invalid(_R_PHOTO)
        seen_ids.append(raw["photo_id"])
        total += raw["bytes"]
    if total > MAX_TOTAL_BYTES:
        raise _invalid(_R_PHOTO_BYTES)
    refs = data["style_references"]
    if not isinstance(refs, list) or len(refs) > MAX_STYLE_REFS:
        raise _invalid(_R_STYLE_COUNT)
    seen_refs = []
    for raw in refs:
        problem = _style_ref_problem(raw)
        if problem is not None:
            raise _invalid(problem)
        if raw["ref_id"] in seen_refs:
            raise _invalid(_R_STYLE_REF)
        seen_refs.append(raw["ref_id"])
    problem = _rules_problem(data["rules"])
    if problem is not None:
        raise _invalid(problem)
    when = time_problem(data["requested_at"])
    if when is not None:
        raise _invalid(when)
    if data["requester"] != REQUESTER:
        raise _invalid(_R_SHAPE)
    return data


def _body_problem(body, count):
    """초안 본문 — 1~8,000자, `{{`·`}}` 금지, `[이미지 N]` 이 1..count 각각 정확히 한 번."""
    if not isinstance(body, str) or not 1 <= len(body) <= MAX_DRAFT_BODY or not _no_control(body, True):
        return _R_BODY
    if "{{" in body or "}}" in body:
        return _R_BODY
    seen = set()
    for found in IMAGE_TOKEN.finditer(body):
        number = int(found.group(1))
        if not 1 <= number <= count or number in seen:
            return _R_SLOT
        seen.add(number)
    if IMAGE_TOKEN.sub("", body).find("[이미지") != -1:
        return _R_SLOT
    if len(seen) != count:
        return _R_SLOT
    return None


def _draft_problem(draft, count):
    if not isinstance(draft, dict) or set(draft) != set(DRAFT_KEYS):
        return _R_DRAFT
    title = draft["title"]
    if not isinstance(title, str) or not 1 <= len(title) <= MAX_DRAFT_TITLE or not title.strip() or not _no_control(title):
        return _R_DRAFT
    problem = _body_problem(draft["body"], count)
    if problem is not None:
        return problem
    warnings = draft["warnings"]
    if not isinstance(warnings, list) or len(warnings) > MAX_WARNINGS:
        return _R_WARNINGS
    for line in warnings:
        if not isinstance(line, str) or len(line) > MAX_WARNING or not _no_control(line, True):
            return _R_WARNINGS
    return None


def _section_problem(section, lines):
    if not isinstance(section, str) or not 1 <= len(section) <= MAX_SECTION or not _no_control(section):
        return _R_SECTION
    if section == INTRO_SECTION:
        return None
    normalized = " ".join(section.split())
    if normalized not in lines:
        return _R_SECTION
    return None


def _placement_problem(raw, count, lines, allowed_ids, seen_ids, slots):
    if not isinstance(raw, dict) or set(raw) != set(PLACEMENT_KEYS):
        return _R_PLACEMENT
    photo_id = raw["photo_id"]
    if not is_photo_id(photo_id) or (allowed_ids is not None and photo_id not in allowed_ids) or photo_id in seen_ids:
        return _R_PLACEMENT
    slot = raw["slot"]
    if not _is_int(slot) or not 1 <= slot <= count or slot in slots:
        return _R_PLACEMENT
    seen_ids.add(photo_id)
    slots.add(slot)
    problem = _section_problem(raw["section"], lines)
    if problem is not None:
        return problem
    if _caption_problem(raw["caption"]) is not None:
        return _R_CAPTION
    if _alt_problem(raw["alt"]) is not None:
        return _R_ALT
    label, reason = raw["uncertain_label"], raw["uncertain_reason"]
    if type(label) is not bool:
        return _R_UNCERTAIN
    if not isinstance(reason, str) or len(reason) > MAX_REASON or not _no_control(reason):
        return _R_UNCERTAIN
    if label and not reason.strip():
        return _R_UNCERTAIN
    if not label and reason != "":
        return _R_UNCERTAIN
    return None


def validate_result(data, request=None):
    """결과 dict 를 엄격하게 본다 — 완료면 `draft`·`placements` 가 요청과 정확히 맞아야 하고, 그 밖의 상태면 `null`·빈 목록이어야 한다."""
    if not isinstance(data, dict) or set(data) != set(RESULT_KEYS):
        raise _invalid(_R_RESULT_SHAPE)
    if data["schema"] != RESULT_SCHEMA or not is_request_id(data["request_id"]):
        raise _invalid(_R_RESULT_SHAPE)
    if request is not None and data["request_id"] != request["request_id"]:
        raise _invalid(_R_RESULT_SHAPE)
    status = data["status"]
    if status not in STATUSES:
        raise _invalid(_R_STATUS)
    when = time_problem(data["updated_at"])
    if when is not None:
        raise _invalid(when)
    error = data["error"]
    if not isinstance(error, str) or len(error) > MAX_ERROR or not _no_control(error, True):
        raise _invalid(_R_ERROR)
    if status not in ("failed", "rejected") and error != "":
        raise _invalid(_R_ERROR)
    placements = data["placements"]
    if not isinstance(placements, list) or len(placements) > MAX_COUNT:
        raise _invalid(_R_PLACEMENT)
    if status != "completed":
        if data["draft"] is not None or placements:
            raise _invalid(_R_DRAFT)
        return data
    if error != "":
        raise _invalid(_R_ERROR)
    allowed_ids = {item["photo_id"] for item in request["photos"]} if request is not None else None
    count = request["count"] if request is not None else len(placements)
    if count < MIN_COUNT or count > MAX_COUNT or len(placements) != count:
        raise _invalid(_R_PLACEMENT)
    problem = _draft_problem(data["draft"], count)
    if problem is not None:
        raise _invalid(problem)
    lines = {" ".join(line.split()) for line in data["draft"]["body"].split("\n")}
    slots, seen = set(), set()
    for raw in placements:
        problem = _placement_problem(raw, count, lines, allowed_ids, seen, slots)
        if problem is not None:
            raise _invalid(problem)
    if slots != set(range(1, count + 1)):
        raise _invalid(_R_PLACEMENT)
    return data


class _Duplicate(ValueError):
    """JSON 객체에 같은 키가 두 번 있다."""


def _no_duplicates(pairs):
    found = {}
    for name, value in pairs:
        if name in found:
            raise _Duplicate()
        found[name] = value
    return found


def _no_constant(_name):
    raise ValueError("NaN·Infinity 는 받지 않는다")


def _loads(text, limit, big_reason):
    if not isinstance(text, str):
        raise _invalid(_R_SHAPE)
    if len(text) > limit or len(text.encode("utf-8", "surrogatepass")) > limit:
        raise _invalid(big_reason)
    try:
        return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        raise _invalid(_R_SHAPE) from None


def request_from_text(text):
    """`request.json` 글 → 요청 dict. 64KB 가 넘거나 JSON 이 아니거나 모양이 틀리면 `CONTENT_INVALID`."""
    return validate_request(_loads(text, MAX_REQUEST_BYTES, _R_BIG))


def result_from_text(text, request=None):
    """`result.json` 글 → 결과 dict. 128KB 가 넘거나 JSON 이 아니거나 모양이 틀리면 `CONTENT_INVALID`."""
    return validate_result(_loads(text, MAX_RESULT_BYTES, _R_BIG), request)


def state_of(request, result, now):
    """지금 화면이 보일 상태 — `queued`·`in_progress`·`completed`·`failed`·`rejected`·`timeout`. 결과가 없으면 대기이고, 오래되면 시간 초과다(상태를 바꾸지는 않는다)."""
    limit = timedelta(seconds=TIMEOUT_SECONDS)
    if result is None:
        requested = parse_time(request["requested_at"])
        return "timeout" if now - requested > limit else "queued"
    status = result["status"]
    if status == "queued":
        requested = parse_time(request["requested_at"])
        return "timeout" if now - requested > limit else "queued"
    if status == "in_progress":
        updated = parse_time(result["updated_at"])
        return "timeout" if now - updated > limit else "in_progress"
    return status


def placeholder_map(result, numbers):
    """결과의 `placements` → 본문 자리 표시 바꾸기 표 `{slot N: 사진 번호 K}`.

    `numbers` 는 `photo_id` → 사진 정리의 사진 번호(넣지 못한 사진은 없거나 None — 그때는 `photo_id` 의 숫자를 쓴다).
    """
    found = {}
    for item in (result or {}).get("placements", ()):
        photo_id = item.get("photo_id", "")
        number = numbers.get(photo_id) if isinstance(numbers, dict) else None
        if not number:
            number = int(photo_id[1:]) if is_photo_id(photo_id) else 0
        slot = item.get("slot")
        if isinstance(slot, int) and number:
            found[slot] = number
    return found


def converted_body(body, mapping):
    """본문의 `[이미지 N]` 을 `{{사진 K}}` 로 바꾼다(`mapping`: `{N: K}`). 표에 없는 자리는 그대로 둔다."""
    if not isinstance(body, str):
        return body
    return IMAGE_TOKEN.sub(lambda found: f"{{{{사진 {mapping[int(found.group(1))]}}}}}" if int(found.group(1)) in mapping else found.group(0), body)


__all__ = ["DRAFT_KEYS", "EXTS", "GUIDELINES_VERSION", "IMAGE_TOKEN", "INTRO_SECTION", "MAX_ALT", "MAX_CAPTION", "MAX_COUNT", "MAX_DRAFT_BODY", "MAX_DRAFT_TITLE", "MAX_ERROR", "MAX_MEMO",
           "MAX_MEMO_LINES", "MAX_PHOTO_BYTES", "MAX_REASON", "MAX_REQUEST_BYTES", "MAX_RESULT_BYTES", "MAX_SECTION", "MAX_STYLE_BODY", "MAX_STYLE_CHARS", "MAX_STYLE_REFS",
           "MAX_STYLE_TITLE", "MAX_TITLE", "MAX_TOTAL_BYTES", "MAX_WARNINGS", "MAX_WARNING", "MIN_COUNT", "PHOTO_KEYS", "PLACEMENT_KEYS", "REQUESTER", "REQUEST_KEYS", "RESULT_KEYS",
           "RESULT_SCHEMA", "RULES", "RULE_KEYS", "SCHEMA", "STATUSES", "STYLE_REF_KEYS", "STYLE_USAGE", "SYNC_STATUSES", "TIMEOUT_SECONDS", "UNCERTAIN_MARKER", "build_photo",
           "build_request", "build_style_ref", "converted_body", "directory_problem", "is_korean_alt", "is_photo_id", "is_ref_id", "is_request_id", "parse_time", "photo_ext",
           "placeholder_map", "request_from_text", "result_from_text", "state_of", "time_problem", "validate_request", "validate_result"]
