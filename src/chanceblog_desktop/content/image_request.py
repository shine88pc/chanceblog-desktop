"""크루 이미지 요청·결과의 규격(스키마 `chanceblog.image-request/1`·`chanceblog.image-result/1`)과 검증·상태 규칙 — 순수 파이썬이다(파일·시계·무작위·네트워크·표준 출력 없음).

`chanceblog-desktop`(2단계 초안 작성)이 이 PC 안의 로컬 폴더(`<요청 루트>/<request_id>/`)에 `request.json` 한 파일을 쓰고,
크루가 같은 폴더에 `images/…` 그림 파일과 `result.json` 을 채우면 앱이 **믿지 않고 다시 검증**해 `사진 정리` 목록에 넣는다.
두 앱 사이에 오가는 것은 이 파일들과 그림 파일뿐이고 네트워크 호출·키는 없다.

규격(모두 fail closed — 조금이라도 어긋나면 받지 않는다):
  · 요청(`SCHEMA`) — 칸은 `REQUEST_KEYS` 뿐. `request_id` 는 `^[a-z0-9][a-z0-9-]{7,39}$` 이고 폴더 이름과 같다. `draft_id` 는 `""` 또는 저장한 초안 번호(`dd-` + 16진 20자).
    `count` 는 1..3(대표(썸네일) 1장 + 소제목 그림 최대 2장). `slots[0]` 은 반드시 `thumb`, 나머지는 `section-1`·`section-2` 이며 겹치지 않는다.
    `guidelines_version` 은 `v1.1`, `no_text` 는 참(그림 안에 글자 없이), `style_preset` 은 `PRESETS` 넷 중 하나(기본 `natural_snapshot` 자연광 스냅 사진 — 글 한 편에 한 스타일), `style` 은 옛 칸(`LEGACY_STYLES`, 크루 중계 큐와 맞추는 `PRESET_LEGACY_STYLE`), `tone` 은 `haeyo`·`hapsyo` 다.
    기준 v1.1 의 기본 부정 조건('AI 티' 금지·금지 요소 — `NEGATIVE_RULES`)은 요청 칸이 아니라 기준 판이 정한다(크루 중계 큐의 엄격한 칸 목록에 없는 칸을 넣으면 받지 않는다).
    자리마다 `aspect_ratio`·`target_size` 가 있다 — 대표(썸네일) 1:1(1024x1024), 소제목 그림 16:9(1280x720). 나머지 글칸은 정한 길이 안의 한 줄 글이다.
  · 결과(`RESULT_SCHEMA`) — 칸은 `RESULT_KEYS` 뿐. `status` 는 `queued`·`in_progress`·`completed`·`failed`.
    완료(`completed`)일 때만 `files` 가 있고(요청한 자리마다 하나씩, 겹침 없음) 각 항목은 `images/…` 상대 경로(파일 이름 모양 제한)·가로·세로(자리의 `target_size` 와 같아야 한다: 1024x1024·1280x720)·바이트 수·해시(64자 16진 소문자)·대체 글(필수, 쉬운 한국어 한 줄)이다.
    그 밖의 상태는 `files` 가 빈 목록이다.
  · 상태(`state_of`) — 결과가 아직 없거나 `queued` 이면 요청 시각(`requested_at`)부터, `in_progress` 이면 결과 갱신 시각(`updated_at`)부터 `TIMEOUT_SECONDS`(10분, D-1206)이 지나면 시간 초과(`timeout`)다.
    상태를 바꾸지는 않는다 — 화면이 '다시 요청할 수 있어요' 를 보일 뿐이다.
  · 경로 — 요청 루트는 절대 경로만(인터넷 주소·네트워크 위치·`..`·260자 초과·제어 문자 거절) `directory_problem` 이 본다.
    그림 파일 경로는 결과에 상대 경로로만 적히고(`FILE_PATH`), 실제 파일 검증(링크 아님·크기·해시)은 `service/image_request.py` 가 한다.
  · 실패 기록(`FAILURE_STAGES`·`FAILURE_KINDS`) — 이미지 요청·생성이 실패하면 **실패 단계**(경로 검증·요청 내용 검사·요청 저장·응답 대기·결과 읽기·이미지 생성)와 **오류 종류**·시각만 남긴다.
    문장·경로·요청 글이나 비밀값은 기록에도 화면에도 넣지 않는다(닫힌 목록의 낱말과 시각뿐). `failure_text` 가 화면에 보일 한 줄로 만든다.
"""
from __future__ import annotations

import json
import ntpath
import os
import posixpath
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from ..errors import AppError
from .profiles import clean_line
from .saved_draft import is_draft_id

SCHEMA = "chanceblog.image-request/1"
RESULT_SCHEMA = "chanceblog.image-result/1"
REQUESTER = "chanceblog-desktop"

GUIDELINES_VERSION = "v1.1"
PRESET_NATURAL, PRESET_EDITORIAL, PRESET_DIAGRAM, PRESET_MINIMAL = "natural_snapshot", "editorial_photo", "simple_diagram", "minimal_illustration"
PRESETS = (PRESET_NATURAL, PRESET_EDITORIAL, PRESET_DIAGRAM, PRESET_MINIMAL)       # 기본은 `natural_snapshot`(자연광 스냅 사진) — 글 한 편에 한 스타일
DEFAULT_PRESET = PRESET_NATURAL
NO_TEXT = True
NEGATIVE_RULES = ("스튜디오 조명", "과한 보정과 채도", "CGI·3D·플랫 벡터 광택", "지나치게 완벽한 대칭", "떠 있는 소품과 무중력 느낌",
                  "실제 인물 얼굴", "상표·로고", "워터마크", "실제 화면 캡처처럼 보이는 가짜 화면")       # 기준 v1.1 의 기본 부정 조건('AI 티' 금지 + 금지 요소) — 요청 파일에는 따로 싣지 않는다(크루 중계 큐의 엄격한 요청 칸 목록에 없는 칸이라 넣으면 거절된다 — 기준 판 `v1.1` 이 대신한다)
LEGACY_STYLES = ("photo-real", "illustration", "clean-info", "warm")             # 옛 `style` 칸(크루 중계 큐가 여전히 요구한다 — `style_preset` 과 함께 실어 보낸다)
PRESET_LEGACY_STYLE = {PRESET_NATURAL: "photo-real", PRESET_EDITORIAL: "photo-real", PRESET_DIAGRAM: "clean-info", PRESET_MINIMAL: "illustration"}
TONES = ("haeyo", "hapsyo")
DEFAULT_TONE = "haeyo"
THUMB_ASPECT, THUMB_TARGET = "1:1", "1024x1024"
SECTION_ASPECT, SECTION_TARGET = "16:9", "1280x720"
SLOT_FORMAT = {"thumb": (THUMB_ASPECT, THUMB_TARGET), "section": (SECTION_ASPECT, SECTION_TARGET)}

THUMB_SLOT = "thumb"
SECTION_SLOTS = ("section-1", "section-2")
MAX_SECTIONS = len(SECTION_SLOTS)
MIN_COUNT, MAX_COUNT = 1, 1 + MAX_SECTIONS
LABEL_THUMB = "대표(썸네일)"
LABEL_SECTION = "소제목 그림"

STATUSES = ("queued", "in_progress", "completed", "failed")
SYNC_STATUSES = ("queued", "in_progress")                      # 아직 끝나지 않아 더 기다리는 상태
TIMEOUT_SECONDS = 10 * 60                                     # 크루가 켜져 있으면 보통 1~2분 안에 끝난다 — 크루가 꺼져 있을 때 30분을 기다리는 대신 10분에 멈추고 '크루가 켜져 있는지 확인해 주세요'를 안내한다(D-1206)

# ---- 실패 기록 — 실패 단계·오류 종류·시각뿐이다(문장·경로·요청 글·비밀값 없음, 결정 D-1218) ----
STAGE_PATH = "path_check"                                      # 경로 검증 — 요청 폴더·경로 확인
STAGE_REQUEST = "request_check"                               # 요청 내용 검사 — 요청 값·비밀값 모양 확인
STAGE_SAVE = "request_save"                                   # 요청 저장 — 폴더 만들기·요청 파일 쓰기
STAGE_WAIT = "response_wait"                                  # 응답 대기 — 10분 안에 응답이 없다
STAGE_RESULT = "result_read"                                  # 결과 읽기 — 결과 파일·그림 파일 확인
STAGE_GENERATE = "image_generate"                             # 이미지 생성 — 크루가 만들지 못했다
STAGE_OTHER = "other"                                         # 모르는 단계(고정 대체값 — 적어도 기록은 남긴다)
FAILURE_STAGES = (STAGE_PATH, STAGE_REQUEST, STAGE_SAVE, STAGE_WAIT, STAGE_RESULT, STAGE_GENERATE, STAGE_OTHER)
STAGE_LABELS = {STAGE_PATH: "경로 검증", STAGE_REQUEST: "요청 내용 검사", STAGE_SAVE: "요청 저장", STAGE_WAIT: "응답 대기", STAGE_RESULT: "결과 읽기", STAGE_GENERATE: "이미지 생성", STAGE_OTHER: "기타"}

KIND_PATH_UNUSABLE = "path_unusable"                          # 요청 폴더를 쓸 수 없음
KIND_CONTENT_INVALID = "content_invalid"                      # 내용이 올바르지 않음
KIND_FILE_WRITE_FAILED = "file_write_failed"                  # 파일을 쓰지 못함
KIND_DISK_FULL = "disk_full"                                  # 저장 공간이 부족함
KIND_NOT_FOUND = "not_found"                                  # 파일을 찾지 못함
KIND_TIMEOUT = "timeout"                                      # 응답 시간 초과
KIND_CREW_FAILED = "crew_failed"                              # 크루가 만들지 못함
KIND_RESULT_INVALID = "result_invalid"                        # 받은 결과가 올바르지 않음
KIND_FILE_MISMATCH = "file_mismatch"                          # 받은 그림이 결과와 다름
KIND_UNEXPECTED = "unexpected"                                # 그 밖의 오류(모르는 오류 코드)
FAILURE_KINDS = (KIND_PATH_UNUSABLE, KIND_CONTENT_INVALID, KIND_FILE_WRITE_FAILED, KIND_DISK_FULL, KIND_NOT_FOUND, KIND_TIMEOUT, KIND_CREW_FAILED, KIND_RESULT_INVALID, KIND_FILE_MISMATCH, KIND_UNEXPECTED)
KIND_LABELS = {KIND_PATH_UNUSABLE: "요청 폴더를 쓸 수 없음", KIND_CONTENT_INVALID: "내용이 올바르지 않음", KIND_FILE_WRITE_FAILED: "파일 쓰기 실패", KIND_DISK_FULL: "저장 공간 부족",
               KIND_NOT_FOUND: "파일을 찾지 못함", KIND_TIMEOUT: "응답 시간 초과", KIND_CREW_FAILED: "크루가 만들지 못함", KIND_RESULT_INVALID: "받은 결과가 올바르지 않음", KIND_FILE_MISMATCH: "받은 그림이 결과와 다름",
               KIND_UNEXPECTED: "알 수 없는 오류"}
FAILURE_TEXT = "실패 단계: {stage} · 오류 종류: {kind} · 시각: {at}"
KST = timezone(timedelta(hours=9))
MAX_FAILURE_AT = 40

MAX_REQUEST_ID = 40
MAX_TITLE = 80
MAX_SUMMARY = 200
MAX_HEADINGS = 12
MAX_HEADING = 60
MAX_KEYWORDS = 8
MAX_KEYWORD = 40
MAX_POST_TYPE = 20
MAX_BLOG = 30
MAX_LABEL = 20
MAX_ALT = 100
MAX_ERROR = 200
MAX_STAMP = 40
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_DIMENSION = 100_000
MAX_REQUEST_BYTES = 16 * 1024
MAX_RESULT_BYTES = 64 * 1024
MAX_DIRECTORY = 260

REQUEST_KEYS = ("schema", "request_id", "draft_id", "count", "slots", "title", "summary", "headings", "style", "style_preset", "no_text", "guidelines_version", "tone", "blog", "post_type", "keywords", "requested_at", "requester")
SLOT_KEYS = ("slot", "label", "heading", "aspect_ratio", "target_size")
RESULT_KEYS = ("schema", "request_id", "status", "files", "error", "updated_at")
FILE_KEYS = ("slot", "path", "width", "height", "bytes", "sha256", "alt")

REQUEST_ID = re.compile(r"[a-z0-9][a-z0-9-]{7,39}")
FILE_PATH = re.compile(r"images/[a-z0-9][a-z0-9-]{0,39}\.(?:png|jpg|jpeg|webp)")
SHA256 = re.compile(r"[0-9a-f]{64}")
_WIN_ABS = re.compile(r"[A-Za-z]:[\\/]")
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]+:")
_DRIVE = re.compile(r"[A-Za-z]:")
_SEPARATORS = re.compile(r"[\\/]+")
_BAD_PATH_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp"})

_R_ID = "이미지 요청 번호가 올바르지 않아요"
_R_DRAFT_ID = "초안 번호가 올바르지 않아요"
_R_SHAPE = "이미지 요청의 모양이 올바르지 않아요"
_R_RESULT_SHAPE = "받은 이미지 결과의 모양이 올바르지 않아요"
_R_TEXT = "이미지 요청에 쓸 수 없는 글이 있어요"
_R_STYLE = "고른 그림 스타일이 올바르지 않아요"
_R_GUIDELINE = "그림 기준 판이 올바르지 않아요"
_R_NO_TEXT = "그림에 글자를 넣지 않는 설정이어야 해요"
_R_STYLE_LEGACY = "옛 그림 스타일 값이 올바르지 않아요"
_R_ALT = "대체 글이 올바르지 않아요"
_R_FORMAT = "그림 자리의 비율이나 크기가 올바르지 않아요"
_R_TONE = "글의 말투 값이 올바르지 않아요"
_R_TIME = "요청 시각이 올바르지 않아요"
_R_DIR = "이미지 요청 폴더 경로가 올바르지 않아요. 이 컴퓨터의 절대 경로로 다시 정해 주세요"
_R_COUNT = "이미지는 한 번에 1장에서 3장까지 요청할 수 있어요"
_R_SLOT = "그림 자리 이름이 올바르지 않아요"
_R_HEADING = "소제목은 요청에 넣을 수 있는 소제목 목록에 있어야 해요"
_R_FILE = "받은 이미지 파일의 정보가 올바르지 않아요"
_R_STATUS = "받은 이미지 상태가 올바르지 않아요"
_R_BIG = "이미지 요청 정보가 너무 커요"


def _invalid(reason):
    """기존 오류 체계(`CONTENT_INVALID`)의 고정 문장 오류 — 글·경로·파일 이름은 문장에도 세부에도 없다."""
    return AppError("CONTENT_INVALID", {"항목": f"이미지 요청 — {reason}"}, detail=reason)


def is_request_id(value):
    """`request_id` 모양(`^[a-z0-9][a-z0-9-]{7,39}$`)."""
    return isinstance(value, str) and len(value) <= MAX_REQUEST_ID and REQUEST_ID.fullmatch(value) is not None


def slot_names(request):
    """요청의 그림 자리 이름들(순서대로) — `thumb` 다음에 `section-1`…"""
    return tuple(item["slot"] for item in request["slots"])


def _slot_at(index):
    return SECTION_SLOTS[index] if 0 <= index < MAX_SECTIONS else ""


def _text(value, limit, *, required=False, reason=_R_TEXT):
    if not isinstance(value, str):
        raise _invalid(reason)
    text = clean_line(value)
    if len(text) > limit or (required and not text):
        raise _invalid(reason)
    return text


def _check_text(value, limit, *, required=False, reason=_R_TEXT):
    return _text(value, limit, required=required, reason=reason)


def _keyword_list(values):
    if not isinstance(values, (list, tuple)) or len(values) > MAX_KEYWORDS:
        raise _invalid(_R_TEXT)
    found = []
    for value in values:
        text = _text(value, MAX_KEYWORD)
        if text and text not in found:
            found.append(text)
    return found


def _heading_list(values):
    if not isinstance(values, (list, tuple)) or len(values) > MAX_HEADINGS:
        raise _invalid(_R_TEXT)
    found = []
    for value in values:
        text = _text(value, MAX_HEADING)
        if text and text not in found:
            found.append(text)
    return found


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
    """이미지 요청 루트 폴더의 모양 검사 → 거절 사유 또는 None. 이 PC 의 절대 경로만 받고 인터넷 주소·네트워크 위치·`..`·260자 초과·제어 문자를 거절한다(파일을 만지지 않는다)."""
    if not isinstance(path, str) or not path.strip() or path != path.strip() or any(unicodedata.category(ch) in _BAD_PATH_CATEGORIES for ch in path):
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


def slot_format(slot):
    """자리 이름 → `(aspect_ratio, target_size)` — 대표(썸네일)는 1:1(1024x1024), 소제목 그림은 16:9(1280x720)."""
    key = "thumb" if slot == THUMB_SLOT else "section"
    return SLOT_FORMAT[key]


def target_dimensions(target_size):
    """`1024x1024` → `(1024, 1024)`(모르는 모양이면 None)."""
    if not isinstance(target_size, str) or target_size.count("x") != 1:
        return None
    low, high = target_size.split("x")
    if not low.isdigit() or not high.isdigit():
        return None
    return int(low), int(high)


def build_slots(selected_headings):
    """고른 소제목들(0~2개) → 자리 목록. 첫 자리는 늘 `thumb`(대표(썸네일)), 다음은 고른 소제목 차례대로 `section-1`·`section-2`.
    자리마다 비율·크기(`aspect_ratio`·`target_size`)를 싣는다 — 대표는 1:1(1024x1024), 소제목은 16:9(1280x720)."""
    chosen = list(selected_headings or ())
    if len(chosen) > MAX_SECTIONS:
        raise _invalid(_R_COUNT)
    aspect, target = slot_format(THUMB_SLOT)
    slots = [{"slot": THUMB_SLOT, "label": LABEL_THUMB, "heading": "", "aspect_ratio": aspect, "target_size": target}]
    for index, heading in enumerate(chosen):
        aspect, target = slot_format(SECTION_SLOTS[index])
        slots.append({"slot": _slot_at(index), "label": LABEL_SECTION, "heading": _text(heading, MAX_HEADING, required=True, reason=_R_TEXT), "aspect_ratio": aspect, "target_size": target})
    return slots


def build_request(*, request_id, draft_id="", title, summary="", headings=(), selected_headings=(), style_preset=DEFAULT_PRESET, tone=DEFAULT_TONE, blog="", post_type="", keywords=(), requested_at):
    """요청 하나를 만들고 `validate_request` 로 검사해 돌려준다. 고른 소제목은 `headings` 안에 있어야 하고 서로 달라야 한다.
    블로그 이미지 생성 기준 v1(`guidelines_version: v1`, `no_text: true`, 스타일 1종 유지)을 함께 싣는다."""
    if not is_request_id(request_id):
        raise _invalid(_R_ID)
    if not isinstance(draft_id, str) or (draft_id and not is_draft_id(draft_id)):
        raise _invalid(_R_DRAFT_ID)
    known = _heading_list(headings)
    chosen = []
    for value in (selected_headings or ()):
        text = _text(value, MAX_HEADING, required=True)
        if text not in known or text in chosen:
            raise _invalid(_R_HEADING)
        chosen.append(text)
    if len(chosen) > MAX_SECTIONS:
        raise _invalid(_R_COUNT)
    if style_preset not in PRESETS:
        raise _invalid(_R_STYLE)
    if tone not in TONES:
        raise _invalid(_R_TONE)
    when = time_problem(requested_at)
    if when is not None:
        raise _invalid(when)
    slots = build_slots(chosen)
    request = {
        "schema": SCHEMA, "request_id": request_id, "draft_id": draft_id, "count": len(slots), "slots": slots,
        "title": _text(title, MAX_TITLE, required=True), "summary": _text(summary, MAX_SUMMARY), "headings": known,
        "style": PRESET_LEGACY_STYLE[style_preset], "style_preset": style_preset, "no_text": NO_TEXT, "guidelines_version": GUIDELINES_VERSION, "tone": tone,
        "blog": _text(blog, MAX_BLOG), "post_type": _text(post_type, MAX_POST_TYPE), "keywords": _keyword_list(keywords),
        "requested_at": requested_at, "requester": REQUESTER,
    }
    return validate_request(request)


def _slot_problem(raw, index):
    if not isinstance(raw, dict) or set(raw) != set(SLOT_KEYS):
        return _R_SLOT
    slot, label, heading = raw["slot"], raw["label"], raw["heading"]
    if not isinstance(slot, str):
        return _R_SLOT
    if index == 0:
        if slot != THUMB_SLOT or heading != "":
            return _R_SLOT
    elif slot not in SECTION_SLOTS or not isinstance(heading, str) or not clean_line(heading) or len(clean_line(heading)) > MAX_HEADING:
        return _R_SLOT
    if not isinstance(label, str) or not label.strip() or len(label) > MAX_LABEL or label != clean_line(label):
        return _R_SLOT
    if (raw["aspect_ratio"], raw["target_size"]) != slot_format(slot):
        return _R_FORMAT
    return None


def validate_request(data):
    """요청 dict 를 엄격하게 본다 — 칸 이름이 정확히 같고 종류·한도·자리 규칙이 모두 맞아야 한다(아니면 `CONTENT_INVALID`)."""
    if not isinstance(data, dict) or set(data) != set(REQUEST_KEYS):
        raise _invalid(_R_SHAPE)
    if data["schema"] != SCHEMA:
        raise _invalid(_R_SHAPE)
    if data["guidelines_version"] != GUIDELINES_VERSION:
        raise _invalid(_R_GUIDELINE)
    if data["no_text"] is not NO_TEXT or type(data["no_text"]) is not bool:
        raise _invalid(_R_NO_TEXT)
    if data["style"] not in LEGACY_STYLES:
        raise _invalid(_R_STYLE_LEGACY)
    if not is_request_id(data["request_id"]):
        raise _invalid(_R_ID)
    draft_id = data["draft_id"]
    if not isinstance(draft_id, str) or (draft_id and not is_draft_id(draft_id)):
        raise _invalid(_R_DRAFT_ID)
    count = data["count"]
    if type(count) is not int or not MIN_COUNT <= count <= MAX_COUNT:
        raise _invalid(_R_COUNT)
    slots = data["slots"]
    if not isinstance(slots, list) or len(slots) != count:
        raise _invalid(_R_COUNT)
    seen_slots = []
    for index, raw in enumerate(slots):
        if _slot_problem(raw, index) is not None:
            raise _invalid(_R_SLOT)
        seen_slots.append(raw["slot"])
    if len(set(seen_slots)) != len(seen_slots) or seen_slots[0] != THUMB_SLOT or tuple(seen_slots[1:]) != SECTION_SLOTS[:count - 1]:
        raise _invalid(_R_SLOT)
    headings = _heading_list(data["headings"])
    if len(headings) > MAX_HEADINGS:
        raise _invalid(_R_TEXT)
    _text(data["title"], MAX_TITLE, required=True)
    _text(data["summary"], MAX_SUMMARY)
    if data["style_preset"] not in PRESETS:
        raise _invalid(_R_STYLE)
    if data["style"] != PRESET_LEGACY_STYLE[data["style_preset"]]:
        raise _invalid(_R_STYLE_LEGACY)
    if data["tone"] not in TONES:
        raise _invalid(_R_TONE)
    _text(data["blog"], MAX_BLOG)
    _text(data["post_type"], MAX_POST_TYPE)
    _keyword_list(data["keywords"])
    when = time_problem(data["requested_at"])
    if when is not None:
        raise _invalid(when)
    if data["requester"] != REQUESTER:
        raise _invalid(_R_SHAPE)
    return data


def _file_problem(raw):
    if not isinstance(raw, dict) or set(raw) != set(FILE_KEYS):
        return _R_FILE
    if not isinstance(raw["slot"], str) or not isinstance(raw["path"], str) or FILE_PATH.fullmatch(raw["path"]) is None:
        return _R_FILE
    for name in ("width", "height"):
        value = raw[name]
        if type(value) is not int or not 1 <= value <= MAX_DIMENSION:
            return _R_FILE
    total = raw["bytes"]
    if type(total) is not int or not 1 <= total <= MAX_FILE_BYTES:
        return _R_FILE
    if not isinstance(raw["sha256"], str) or SHA256.fullmatch(raw["sha256"]) is None:
        return _R_FILE
    alt = raw["alt"]
    if not is_korean_alt(alt):
        return _R_ALT
    return None


def is_korean_alt(value):
    """대체 글 규칙 — 비어 있지 않은 쉬운 한국어 한 줄: 줄바꿈·제어 문자 없음, 다듬은 길이 100자 이하, 한글 한 글자 이상(크루 중계 큐와 같은 규칙)."""
    if not isinstance(value, str) or len(value) > MAX_ALT:
        return False
    if any(unicodedata.category(ch) in _BAD_PATH_CATEGORIES for ch in value):
        return False
    text = value.strip()
    if not text or len(text) > MAX_ALT:
        return False
    return any("가" <= ch <= "힣" for ch in text)


def validate_result(data, request=None):
    """결과 dict 를 엄격하게 본다 — 완료면 `files` 가 요청한 자리마다 하나씩(겹침 없음)이어야 하고, 그 밖의 상태면 빈 목록이어야 한다."""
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
    if not isinstance(error, str) or len(error) > MAX_ERROR:
        raise _invalid(_R_RESULT_SHAPE)
    files = data["files"]
    if not isinstance(files, list) or len(files) > MAX_COUNT:
        raise _invalid(_R_FILE)
    if status != "completed":
        if files:
            raise _invalid(_R_FILE)
        return data
    if not files:
        raise _invalid(_R_FILE)
    seen = []
    for raw in files:
        if _file_problem(raw) is not None:
            raise _invalid(_R_FILE)
        seen.append(raw["slot"])
    if len(set(seen)) != len(seen):
        raise _invalid(_R_FILE)
    if request is not None:
        expected = set(slot_names(request))
        if set(seen) != expected:
            raise _invalid(_R_FILE)
        formats = {item["slot"]: (item["aspect_ratio"], item["target_size"]) for item in request["slots"]}
        for raw in files:
            dims = target_dimensions(formats[raw["slot"]][1])
            if dims is None or (raw["width"], raw["height"]) != dims:
                raise _invalid(_R_FORMAT)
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
    """`request.json` 글 → 요청 dict. 16KB 가 넘거나 JSON 이 아니거나 모양이 틀리면 `CONTENT_INVALID`."""
    return validate_request(_loads(text, MAX_REQUEST_BYTES, _R_BIG))


def result_from_text(text, request=None):
    """`result.json` 글 → 결과 dict. 64KB 가 넘거나 JSON 이 아니거나 모양이 틀리면 `CONTENT_INVALID`."""
    return validate_result(_loads(text, MAX_RESULT_BYTES, _R_BIG), request)


def state_of(request, result, now):
    """지금 화면이 보일 상태 — `queued`·`in_progress`·`completed`·`failed`·`timeout`. 결과가 없으면 대기이고, 오래되면 시간 초과다(상태를 바꾸지는 않는다)."""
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


# ---- 실패 기록(순수 규칙) ----------------------------------------------------------------------------------------------------------
def failure_record(stage, kind, at):
    """실패 기록 하나 → `{"stage", "kind", "at"}` 또는 None(시각이 틀렸다). 단계·종류는 닫힌 목록의 값만 남기고 모르는 값은 고정 대체값(`other`·`unexpected`)으로 바꾼다.
    글·경로·오류 메시지·비밀값이 들어올 자리는 없다 — 시각은 시간대가 있는 ISO 8601(`2027-01-02T23:58:12+09:00`)만 받는다."""
    stage = stage if isinstance(stage, str) and stage in STAGE_LABELS else STAGE_OTHER
    kind = kind if isinstance(kind, str) and kind in KIND_LABELS else KIND_UNEXPECTED
    if time_problem(at) is not None:
        return None
    return {"stage": stage, "kind": kind, "at": at}


def failure_time(at):
    """실패 시각 → 한국 시각 글(`2027-01-02 23:58:12`). 읽을 수 없으면 빈 글."""
    if not isinstance(at, str) or len(at) > MAX_FAILURE_AT:
        return ""
    try:
        moment = datetime.fromisoformat(at)
    except ValueError:
        return ""
    if moment.tzinfo is None or moment.utcoffset() is None:
        return ""
    return moment.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S")


def failure_text(record):
    """실패 기록 → 화면에 보일 한 줄(`실패 단계: 요청 저장 · 오류 종류: 파일 쓰기 실패 · 시각: 2027-01-02 23:58:12`). 모양이 틀리면 빈 글."""
    if not isinstance(record, dict):
        return ""
    stage, kind = record.get("stage"), record.get("kind")
    when = failure_time(record.get("at"))
    if stage not in STAGE_LABELS or kind not in KIND_LABELS or not when:
        return ""
    return FAILURE_TEXT.format(stage=STAGE_LABELS[stage], kind=KIND_LABELS[kind], at=when)


__all__ = ["DEFAULT_PRESET", "DEFAULT_TONE", "FAILURE_KINDS", "FAILURE_STAGES", "FAILURE_TEXT", "FILE_KEYS", "FILE_PATH", "GUIDELINES_VERSION", "KIND_CONTENT_INVALID", "KIND_CREW_FAILED", "KIND_DISK_FULL", "KIND_FILE_MISMATCH",
           "KIND_FILE_WRITE_FAILED", "KIND_LABELS", "KIND_NOT_FOUND", "KIND_PATH_UNUSABLE", "KIND_RESULT_INVALID", "KIND_TIMEOUT", "KIND_UNEXPECTED", "LABEL_SECTION", "LABEL_THUMB", "MAX_ALT", "MAX_BLOG", "MAX_COUNT", "MAX_DIMENSION", "MAX_ERROR",
           "MAX_FILE_BYTES", "MAX_HEADING", "MAX_HEADINGS", "MAX_KEYWORD", "MAX_KEYWORDS", "MAX_LABEL", "MAX_POST_TYPE", "MAX_REQUEST_BYTES", "MAX_RESULT_BYTES", "MAX_SECTIONS", "MAX_SUMMARY", "MAX_TITLE", "MIN_COUNT", "NEGATIVE_RULES", "LEGACY_STYLES", "NO_TEXT", "PRESETS", "PRESET_DIAGRAM",
           "PRESET_EDITORIAL", "PRESET_LEGACY_STYLE", "PRESET_MINIMAL", "PRESET_NATURAL", "REQUESTER", "REQUEST_KEYS", "RESULT_KEYS", "RESULT_SCHEMA", "SECTION_ASPECT", "SECTION_SLOTS", "SECTION_TARGET", "SHA256", "SLOT_FORMAT", "SLOT_KEYS", "STAGE_GENERATE",
           "STAGE_LABELS", "STAGE_OTHER", "STAGE_PATH", "STAGE_REQUEST", "STAGE_RESULT", "STAGE_SAVE", "STAGE_WAIT", "STATUSES", "SYNC_STATUSES", "THUMB_ASPECT", "THUMB_SLOT", "THUMB_TARGET", "TIMEOUT_SECONDS", "TONES", "build_request", "build_slots", "directory_problem", "failure_record", "failure_text",
           "failure_time", "is_korean_alt", "is_request_id", "parse_time", "request_from_text", "result_from_text", "slot_format", "slot_names", "state_of", "target_dimensions", "time_problem", "validate_request", "validate_result"]
