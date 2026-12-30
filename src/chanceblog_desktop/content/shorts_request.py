"""블로그 '쇼츠로 보내기' 요청·결과의 규격(스키마 `crew.video-request/1`·`crew.video-result/1`)과 검증·상태 규칙 — 순수 파이썬이다(파일·시계·무작위·네트워크·표준 출력 없음).

`chanceblog-desktop`(② 초안 작성)이 이 PC 안의 로컬 폴더(`<요청 루트>/<request_id>/`)에 `request.json` 한 파일을 원자적으로 쓰고,
크루(`agent-hub/video-queue.js`)가 같은 폴더에 `result.json` 을 채우면 앱이 **믿지 않고 다시 검증**해 상태 한 줄로 보여 준다.
두 앱 사이에 오가는 것은 이 파일들뿐이고 네트워크 호출·키는 없다. 규격은 크루 설계안(§3.1~3.3)과 정확히 같다.

규격(모두 fail closed — 조금이라도 어긋나면 받지 않는다):
  · 요청(`SCHEMA`) — 칸은 `REQUEST_KEYS` 12개뿐. `request_id` 는 `^[a-z0-9][a-z0-9-]{7,39}$` 이고 폴더 이름과 같다.
    `source` 는 `blog`·`topic`, `title` 은 0~80자(제어·보이지 않는 글자 없음).
    `script` 는 3~14문장 — 문장마다 `text` 1~24자(한글 한 글자 이상, 줄바꿈·제어·보이지 않는 글자 금지)와
    `visual`(`kind`: auto·own·stock·card, `own` 은 `asset` 필수·나머지는 빈 글, `query` 는 0~60자 영문·한글·숫자·공백)이다.
    `materials` 는 0~20개 — `id`(`m1`… 겹침 없음)·`kind`(image: jpg·jpeg·png·webp / video: mp4·mov·webm·mkv)·이 PC 절대 경로(`path`).
    `stock` 은 `provider`(pixabay·pexels·none)·`fallback`(kenburns), `voice` 는 `provider`(edge·sapi·piper·file)·`name`(≤80)·`rate`(-50~50 정수),
    `captions` 는 `burn: true`·`font: "Malgun Gothic"`, `format` 은 1080×1920·30fps 뿐이다.
    `requested_at` 은 시간대가 있는 ISO 시각, `requester` 는 `crew-ui`·`chanceblog-desktop` 중 하나다.
  · 결과(`RESULT_SCHEMA`) — 칸은 `RESULT_KEYS` 13개뿐. `status` 는 queued·in_progress·completed·failed, `stage` 는 tts·caption·visual·render·verify,
    `progress` 는 0~100 정수, `cost_krw` 는 0(늘 0원), `warnings` 는 20개 이하 각 200자 이하, `error` 는 200자 이하(실패일 때만 비지 않음).
    완료(`completed`)일 때만 `output`(out/short.mp4 · 해상도·fps·길이·바이트 수·SHA-256 · h264/yuv420p/aac 48000Hz 2채널),
    `captions`(out/subtitles.ass·srt·문장 수만큼의 cues·burned true), `audio`(out/voice.wav · edge|sapi · 음성 이름),
    `credits`(장면·제공자·id·작성자·페이지 주소)가 있고, 그 밖의 상태는 셋 다 null 에 `credits` 가 빈 목록이다.
  · 상태(`state_of`) — 결과가 없거나 `queued` 이면 요청 시각(`requested_at`)부터, `in_progress` 이면 결과 갱신 시각(`updated_at`)부터
    `TIMEOUT_SECONDS`(10분, D-1206)이 지나면 시간 초과(`timeout`)다. 상태를 바꾸지는 않는다 — 화면이 '크루가 켜져 있는지 확인해 주세요' 와 `다시 보내기` 를 보일 뿐이다.
  · 대본(`script_from_body`) — 본문을 문장으로 나누고 24자 이하 자막 단위로 다듬어 3~14문장(목표 6~10문장)을 고른다(원문 순서 유지, 지어내기 없음).
  · 경로 — 요청 루트는 절대 경로만(인터넷 주소·네트워크 위치·`..`·260자 초과·제어 문자 거절) `directory_problem` 이 본다.
    재료 파일 검증(링크 아님·크기·값)은 `service/shorts_request.py` 가 한다.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timedelta

from ..errors import AppError

SCHEMA = "crew.video-request/1"
RESULT_SCHEMA = "crew.video-result/1"
REQUESTER = "chanceblog-desktop"
REQUESTERS = ("crew-ui", "chanceblog-desktop")
SOURCES = ("blog", "topic")
DEFAULT_SOURCE = "blog"

VISUAL_KINDS = ("auto", "own", "stock", "card")
MATERIAL_EXTS = {"image": ("jpg", "jpeg", "png", "webp"), "video": ("mp4", "mov", "webm", "mkv")}
STOCK_PROVIDERS = ("pixabay", "pexels", "none")
DEFAULT_STOCK = "pixabay"
STOCK_FALLBACK = "kenburns"
VOICE_PROVIDERS = ("edge", "sapi", "piper", "file")
DEFAULT_VOICE = "edge"
CAPTION_FONT = "Malgun Gothic"
FORMAT = {"width": 1080, "height": 1920, "fps": 30}
STATUSES = ("queued", "in_progress", "completed", "failed")
STAGES = ("tts", "caption", "visual", "render", "verify")
SYNC_STATUSES = ("queued", "in_progress")
TIMEOUT_SECONDS = 10 * 60                                     # 크루가 켜져 있으면 보통 몇 분 안에 끝난다 — 30분 대기 대신 10분에 멈추고 '크루가 켜져 있는지 확인해 주세요'를 안내한다(D-1206)

SCRIPT_MIN, SCRIPT_MAX = 3, 14
SENTENCE_MAX = 24
TARGET_SENTENCES = 10
MAX_TITLE = 80
MAX_QUERY = 60
MAX_VOICE_NAME = 80
MAX_MATERIAL_ID = 16
MATERIALS_MAX = 20
PATH_MAX = 260
MAX_ERROR = 200
MAX_WARNING = 200
MAX_WARNINGS = 20
MAX_AUTHOR = 120
MAX_CREDIT_ID = 64
MAX_PAGE_URL = 300
MAX_REQUEST_BYTES = 64 * 1024
MAX_RESULT_BYTES = 128 * 1024
MAX_DIRECTORY = 260
MAX_DEPTH = 12

REQUEST_KEYS = ("schema", "request_id", "source", "title", "script", "materials", "stock", "voice", "captions", "format", "requested_at", "requester")
SCRIPT_ITEM_KEYS = ("text", "visual")
VISUAL_KEYS = ("kind", "asset", "query")
MATERIAL_KEYS = ("id", "kind", "path")
STOCK_KEYS = ("provider", "fallback")
VOICE_KEYS = ("provider", "name", "rate")
CAPTION_KEYS = ("burn", "font")
FORMAT_KEYS = ("width", "height", "fps")
RESULT_KEYS = ("schema", "request_id", "status", "stage", "progress", "output", "captions", "audio", "credits", "cost_krw", "warnings", "error", "updated_at")
OUTPUT_KEYS = ("path", "width", "height", "fps", "durationSec", "bytes", "sha256", "video_codec", "pix_fmt", "audio_codec", "audio_hz", "channels")
RESULT_CAPTION_KEYS = ("ass", "srt", "cues", "burned")
RESULT_AUDIO_KEYS = ("path", "provider", "voice", "fallback", "fallback_provider", "fallback_voice", "fallback_reason")
CREDIT_KEYS = ("scene", "provider", "id", "author", "page_url")

REQUEST_ID = re.compile(r"[a-z0-9][a-z0-9-]{7,39}")
MATERIAL_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,15}")
SHA256 = re.compile(r"[0-9a-f]{64}")
QUERY = re.compile(r"[A-Za-z0-9\uac00-\ud7a3 ]{0,60}")
HANGUL = re.compile(r"[\uac00-\ud7a3]")
_CREDIT_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PAGE_URL = re.compile(r"https://[A-Za-z0-9.-]+/")
_WIN_ABS = re.compile(r"[A-Za-z]:[\\/]")
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]+:")
_DRIVE = re.compile(r"[A-Za-z]:")
_SEPARATORS = re.compile(r"[\\/]+")
_RESERVED = frozenset({"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {f"{name}{digit}" for name in ("COM", "LPT") for digit in "123456789"})
_BAD_PATH_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp"})
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_PLACEHOLDERS = re.compile(r"\{\{\s*사진\s*\d+\s*\}\}|\[\s*이미지\s*\d+\s*\]")
_LINE_PREFIX = re.compile(r"^\s*(?:#{1,6}\s*|[-*•·]\s+|\d+[.)]\s+|>\s*)")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?。！？…])\s*")

_R_ID = "쇼츠 요청 번호가 올바르지 않아요"
_R_SHAPE = "쇼츠 요청의 모양이 올바르지 않아요"
_R_RESULT_SHAPE = "받은 쇼츠 결과의 모양이 올바르지 않아요"
_R_TEXT = "쇼츠 요청에 쓸 수 없는 글이 있어요"
_R_TITLE = "쇼츠 제목이 올바르지 않아요"
_R_SCRIPT = "쇼츠 대본은 3문장에서 14문장까지여야 해요"
_R_SENTENCE = "쇼츠 문장은 한글 한 글자 이상, 24자 이하의 한 줄이어야 해요"
_R_VISUAL = "쇼츠 장면의 재료 고르기가 올바르지 않아요"
_R_MATERIAL = "쇼츠에 보낼 사진·영상 정보가 올바르지 않아요"
_R_MATERIAL_PATH = "쇼츠에 보낼 사진·영상 위치가 올바르지 않아요. 이 컴퓨터의 절대 경로여야 해요"
_R_MATERIAL_EXT = "쇼츠에 보낼 수 없는 파일 형식이에요"
_R_STOCK = "무료 스톡 설정이 올바르지 않아요"
_R_VOICE = "목소리 설정이 올바르지 않아요"
_R_CAPTIONS = "자막 설정이 올바르지 않아요"
_R_FORMAT = "영상 크기나 프레임 설정이 올바르지 않아요"
_R_TIME = "요청 시각이 올바르지 않아요"
_R_DIR = "쇼츠 요청 폴더 경로가 올바르지 않아요. 이 컴퓨터의 절대 경로로 다시 정해 주세요"
_R_BIG = "쇼츠 요청 정보가 너무 커요"
_R_COST = "쇼츠 비용은 늘 0원이어야 해요"
_R_STATUS = "받은 쇼츠 상태가 올바르지 않아요"
_R_STAGE = "받은 쇼츠 진행 단계가 올바르지 않아요"
_R_OUTPUT = "받은 쇼츠 영상 정보가 올바르지 않아요"
_R_CREDITS = "받은 쇼츠 출처 정보가 올바르지 않아요"
_R_BODY_SHORT = "본문이 짧아 쇼츠로 보내지 못했어요. 본문을 세 문장 이상으로 적어 주세요"
_R_SELECT = "쇼츠 대본은 세 문장 이상 선택해 주세요"


def _invalid(reason):
    return AppError("CONTENT_INVALID", {"항목": f"쇼츠 요청 — {reason}"}, detail=reason)


def is_request_id(value):
    """`request_id` 모양(`^[a-z0-9][a-z0-9-]{7,39}$`)."""
    return isinstance(value, str) and len(value) <= 40 and REQUEST_ID.fullmatch(value) is not None


def material_ext(path):
    """재료 경로의 소문자 확장자(없으면 빈 글)."""
    base = _SEPARATORS.split(str(path))[-1] if isinstance(path, str) and str(path) else ""
    return base.rsplit(".", 1)[1].lower() if "." in base else ""


def material_kind(path):
    """재료 경로의 확장자로 `image`·`video` 를 고른다(모르는 확장자면 빈 글)."""
    ext = material_ext(path)
    for kind, exts in MATERIAL_EXTS.items():
        if ext in exts:
            return kind
    return ""


def material_path_problem(path, *, posix=None):
    """재료(사진·영상) 경로의 모양 검사 → 거절 사유 또는 None. 이 PC 절대 경로만 받고 인터넷 주소·네트워크 위치·`..`·와일드카드·장치 이름·ADS·제어 문자를 거절한다(파일을 만지지 않는다)."""
    if not isinstance(path, str) or not path.strip() or path != path.strip() or any(unicodedata.category(ch) in _BAD_PATH_CATEGORIES for ch in path):
        return _R_MATERIAL_PATH
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return _R_MATERIAL_PATH
    if len(path) > PATH_MAX:
        return _R_MATERIAL_PATH
    if path.replace("/", "\\").startswith("\\\\") or _SCHEME.match(path) or path.startswith("//"):
        return _R_MATERIAL_PATH
    if "*" in path or "?" in path or (path[2:] if _DRIVE.match(path) else path).count(":") or path[-1] in "/\\":
        return _R_MATERIAL_PATH
    posix = (not _WIN_ABS.match(path)) if posix is None else posix
    if not (_WIN_ABS.match(path) or (posix and path.startswith("/"))) or ".." in _SEPARATORS.split(path):
        return _R_MATERIAL_PATH
    name = _SEPARATORS.split(path)[-1]
    if name.split(".", 1)[0].rstrip(" ").upper() in _RESERVED:
        return _R_MATERIAL_PATH
    if not material_kind(path):
        return _R_MATERIAL_EXT
    return None


def directory_problem(path):
    """요청 루트 폴더의 모양 검사 → 거절 사유 또는 None. 이 PC 의 절대 경로만 받고 인터넷 주소·네트워크 위치·`..`·260자 초과·제어 문자를 거절한다(파일을 만지지 않는다)."""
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
    absolute = _WIN_ABS.match(path) is not None or path.startswith("/")
    parts = [part for part in _SEPARATORS.split(path) if part and not _DRIVE.fullmatch(part)]
    if not absolute or ".." in parts:
        return _R_DIR
    return None


def time_problem(value):
    """ISO 8601 시각에 시간대가 있는가 — 없거나 읽을 수 없으면 사유, 괜찮으면 None."""
    if not isinstance(value, str) or not value.strip() or len(value) > 40 or value != value.strip():
        return _R_TIME
    try:
        found = datetime.fromisoformat(value)
    except ValueError:
        return _R_TIME
    if found.tzinfo is None or found.utcoffset() is None:
        return _R_TIME
    return None


def parse_time(value):
    problem = time_problem(value)
    if problem is not None:
        raise _invalid(problem)
    return datetime.fromisoformat(value)


# ---- 본문 → 대본 ----------------------------------------------------------------------------------------------------------------------------
def _clean(value):
    """제어·보이지 않는 글자를 공백으로 바꾸고 공백을 하나로 접는다(BMP 밖 글자는 버린다 — 크루의 UTF-16 길이와 같게)."""
    kept = []
    for ch in str(value).replace("\u00a0", " "):
        if ord(ch) > 0xFFFF:
            continue
        if unicodedata.category(ch) in _BAD_PATH_CATEGORIES:
            kept.append(" ")
            continue
        kept.append(ch)
    return " ".join("".join(kept).split())


def _split_long(text, limit=SENTENCE_MAX):
    """24자가 넘는 문장을 공백 경계에서 자른다(공백이 없으면 24자에서 자른다)."""
    pieces, rest = [], text.strip()
    while len(rest) > limit:
        cut = rest.rfind(" ", 0, limit + 1)
        if cut <= 0:
            cut = limit
        head, rest = rest[:cut].strip(), rest[cut:].strip()
        if head:
            pieces.append(head)
    if rest:
        pieces.append(rest)
    return pieces


def _valid_sentence(text):
    return isinstance(text, str) and 1 <= len(text) <= SENTENCE_MAX and bool(text.strip()) and HANGUL.search(text) is not None and not _INVISIBLE.search(text)


def script_from_body(body, *, title="", limit=TARGET_SENTENCES):
    """초안 본문 → 쇼츠 대본 문장 목록(각 24자 이하, 한글 포함, 원문 순서 유지, 3~14문장).

    본문을 줄과 문장 부호(`. ! ? 。 ！ ？ …`)로 나누고, 사진 자리표시자·마크다운 표지·제어 문자를 지운 뒤 24자 이하로 나눈다.
    제목의 낱말이 든 문장·숫자나 목록 표지가 있는 문장에 점수를 주어 상위 `limit` 문장을 고르되 원문 순서를 지킨다(지어내지 않는다).
    문장이 3개보다 적으면 `CONTENT_INVALID`(쉬운 한 줄 사유)다."""
    if not isinstance(body, str):
        raise _invalid(_R_BODY_SHORT)
    words = [item for item in _clean(title).split() if len(item) >= 2]
    lines = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    candidates, seen = [], set()
    for line in lines:
        line = _PLACEHOLDERS.sub(" ", line)
        line = _LINE_PREFIX.sub("", line).replace("**", "").replace("__", "").replace("`", "")
        line = _clean(line)
        if not line:
            continue
        for sentence in _SENTENCE_SPLIT.split(line):
            sentence = _clean(sentence).strip(" .,·-")
            if not sentence:
                continue
            for piece in _split_long(sentence):
                piece = piece.strip(" .,·-")
                if _valid_sentence(piece) and piece not in seen:
                    seen.add(piece)
                    candidates.append(piece)
    if len(candidates) < SCRIPT_MIN:
        raise _invalid(_R_BODY_SHORT)
    if len(candidates) <= limit:
        return tuple(candidates[:SCRIPT_MAX])
    scored = []
    for index, sentence in enumerate(candidates):
        score = 2 * sum(1 for word in words if word in sentence)
        if index == 0:
            score += 1
        if re.search(r"\d", sentence) or any(marker in sentence for marker in ("가지", "방법", "첫째", "둘째", "셋째", "먼저", "중요")):
            score += 1
        scored.append((score, -index, index))
    chosen = sorted(index for _score, _neg, index in sorted(scored, reverse=True)[:limit])
    return tuple(candidates[index] for index in sorted(chosen)[:SCRIPT_MAX])


# ---- 요청 만들기·검증 -------------------------------------------------------------------------------------------------------------------------
def build_materials(paths, *, posix=None):
    """재료 경로 목록 → `materials[]` 항목들(`id` m1…, `kind`, `path`). 같은 경로는 한 번만, 최대 20개다."""
    if not isinstance(paths, (list, tuple)):
        raise _invalid(_R_MATERIAL)
    found = []
    for path in paths:
        problem = material_path_problem(path, posix=posix)
        if problem is not None:
            raise _invalid(problem)
        if any(item["path"] == path for item in found):
            continue
        if len(found) >= MATERIALS_MAX:
            break
        found.append({"id": f"m{len(found) + 1}", "kind": material_kind(path), "path": path})
    return found


def _clean_title(value):
    title = _clean(value)
    if len(title) > MAX_TITLE:
        title = title[:MAX_TITLE].rstrip()
    return title


def select_sentences(texts, selected=None):
    """추출한 대본 문장(`texts`)에서 보낼 문장만 원문 순서대로 고른다 → tuple. `selected=None` 이면 추출한 문장 전부다.

    `selected` 는 0부터 세는 문장 번호의 나열(예: `(0, 2, 3)`)이다. 번호가 범위 밖이거나 정수가 아니면 `CONTENT_INVALID`,
    고른 문장이 `SCRIPT_MIN`(3)개보다 적으면 `CONTENT_INVALID`(고정 문장)다 — 크루 규격(`crew.video-request/1`)이 대본을 3~14문장으로 받기 때문이다."""
    texts = tuple(texts)
    if selected is None:
        if len(texts) < SCRIPT_MIN:
            raise _invalid(_R_SELECT)
        return texts[:SCRIPT_MAX]
    if isinstance(selected, (str, bytes)) or not isinstance(selected, (list, tuple, set, frozenset)):
        raise _invalid(_R_SHAPE)
    picked, seen = [], set()
    for value in selected:
        if type(value) is not int or not 0 <= value < len(texts):
            raise _invalid(_R_SHAPE)
        if value not in seen:
            seen.add(value)
            picked.append(value)
    if len(picked) < SCRIPT_MIN:
        raise _invalid(_R_SELECT)
    picked.sort()
    return tuple(texts[index] for index in picked[:SCRIPT_MAX])


def build_request(*, request_id, title="", body="", materials=(), requested_at, source=DEFAULT_SOURCE, stock_provider=DEFAULT_STOCK, stock_fallback=STOCK_FALLBACK,
                  voice_provider=DEFAULT_VOICE, voice_name="", voice_rate=0, selected=None):
    """요청 하나를 만들고 `validate_request` 로 검사해 돌려준다. 본문에서 대본 3~14문장을 만들고 `selected`(0부터 세는 문장 번호)가 있으면 그 문장만 원문 순서로 남긴다.
    재료는 남은 문장 순서대로 `own` 으로 배치한다(재료보다 문장이 많으면 남는 문장은 `auto`)."""
    if not is_request_id(request_id):
        raise _invalid(_R_ID)
    if source not in SOURCES:
        raise _invalid(_R_SHAPE)
    texts = select_sentences(script_from_body(body, title=title), selected)
    built = build_materials(materials)
    script = []
    for index, text in enumerate(texts):
        if index < len(built):
            visual = {"kind": "own", "asset": built[index]["path"], "query": ""}
        else:
            visual = {"kind": "auto", "asset": "", "query": ""}
        script.append({"text": text, "visual": visual})
    request = {
        "schema": SCHEMA, "request_id": request_id, "source": source, "title": _clean_title(title), "script": script, "materials": built,
        "stock": {"provider": stock_provider, "fallback": stock_fallback},
        "voice": {"provider": voice_provider, "name": _clean(voice_name)[:MAX_VOICE_NAME], "rate": voice_rate},
        "captions": {"burn": True, "font": CAPTION_FONT}, "format": dict(FORMAT), "requested_at": requested_at, "requester": REQUESTER,
    }
    return validate_request(request)


def _valid_query(query):
    return isinstance(query, str) and len(query) <= MAX_QUERY and QUERY.fullmatch(query) is not None and "  " not in query and query.strip() == query


def _script_problem(item):
    if not isinstance(item, dict) or set(item) != set(SCRIPT_ITEM_KEYS):
        return _R_SCRIPT
    text = item["text"]
    if not _valid_sentence(text):
        return _R_SENTENCE
    visual = item["visual"]
    if not isinstance(visual, dict) or set(visual) != set(VISUAL_KEYS):
        return _R_VISUAL
    if visual["kind"] not in VISUAL_KINDS:
        return _R_VISUAL
    asset, query = visual["asset"], visual["query"]
    if not isinstance(asset, str) or not isinstance(query, str):
        return _R_VISUAL
    if visual["kind"] == "own":
        if not asset or material_path_problem(asset) is not None:
            return _R_VISUAL
    elif asset != "":
        return _R_VISUAL
    if not _valid_query(query):
        return _R_VISUAL
    if visual["kind"] == "stock" and not query.strip():
        return _R_VISUAL
    return None


def _material_problem(raw, seen):
    if not isinstance(raw, dict) or set(raw) != set(MATERIAL_KEYS):
        return _R_MATERIAL
    ident, kind, path = raw["id"], raw["kind"], raw["path"]
    if not isinstance(ident, str) or len(ident) > MAX_MATERIAL_ID or MATERIAL_ID.fullmatch(ident) is None or ident in seen:
        return _R_MATERIAL
    if kind not in MATERIAL_EXTS:
        return _R_MATERIAL
    problem = material_path_problem(path)
    if problem is not None:
        return problem
    if material_kind(path) != kind:
        return _R_MATERIAL_EXT
    return None


def validate_request(data):
    """요청 dict 를 엄격하게 본다 — 칸 이름이 정확히 같고 종류·한도·규칙이 모두 맞아야 한다(아니면 `CONTENT_INVALID`)."""
    if not isinstance(data, dict) or set(data) != set(REQUEST_KEYS):
        raise _invalid(_R_SHAPE)
    if data["schema"] != SCHEMA or data["source"] not in SOURCES or data["requester"] not in REQUESTERS:
        raise _invalid(_R_SHAPE)
    if not is_request_id(data["request_id"]):
        raise _invalid(_R_ID)
    title = data["title"]
    if not isinstance(title, str) or len(title) > MAX_TITLE or any(unicodedata.category(ch) in _BAD_PATH_CATEGORIES for ch in title) or _INVISIBLE.search(title):
        raise _invalid(_R_TITLE)
    script = data["script"]
    if not isinstance(script, list) or not SCRIPT_MIN <= len(script) <= SCRIPT_MAX:
        raise _invalid(_R_SCRIPT)
    for item in script:
        problem = _script_problem(item)
        if problem is not None:
            raise _invalid(problem)
    materials = data["materials"]
    if not isinstance(materials, list) or len(materials) > MATERIALS_MAX:
        raise _invalid(_R_MATERIAL)
    seen = set()
    for raw in materials:
        problem = _material_problem(raw, seen)
        if problem is not None:
            raise _invalid(problem)
        seen.add(raw["id"])
    stock = data["stock"]
    if not isinstance(stock, dict) or set(stock) != set(STOCK_KEYS) or stock["provider"] not in STOCK_PROVIDERS or stock["fallback"] != STOCK_FALLBACK:
        raise _invalid(_R_STOCK)
    voice = data["voice"]
    if not isinstance(voice, dict) or set(voice) != set(VOICE_KEYS) or voice["provider"] not in VOICE_PROVIDERS:
        raise _invalid(_R_VOICE)
    name, rate = voice["name"], voice["rate"]
    if not isinstance(name, str) or len(name) > MAX_VOICE_NAME or any(unicodedata.category(ch) in _BAD_PATH_CATEGORIES for ch in name) or _INVISIBLE.search(name):
        raise _invalid(_R_VOICE)
    if type(rate) is not int or not -50 <= rate <= 50:
        raise _invalid(_R_VOICE)
    captions = data["captions"]
    if not isinstance(captions, dict) or set(captions) != set(CAPTION_KEYS) or captions["burn"] is not True or captions["font"] != CAPTION_FONT:
        raise _invalid(_R_CAPTIONS)
    fmt = data["format"]
    if not isinstance(fmt, dict) or set(fmt) != set(FORMAT_KEYS) or any(type(fmt[key]) is not int or fmt[key] != FORMAT[key] for key in FORMAT_KEYS):
        raise _invalid(_R_FORMAT)
    when = time_problem(data["requested_at"])
    if when is not None:
        raise _invalid(when)
    return data


# ---- 결과 검증 -------------------------------------------------------------------------------------------------------------------------------
def _has_control(text, allow_newline=False):
    for ch in text:
        code = ord(ch)
        if allow_newline and code in (0x0A, 0x09):
            continue
        if code < 0x20 or code == 0x7F:
            return True
    return False


def credit_problem(raw, sentence_count):
    if not isinstance(raw, dict) or set(raw) != set(CREDIT_KEYS):
        return _R_CREDITS
    scene, provider, ident, author, page_url = raw["scene"], raw["provider"], raw["id"], raw["author"], raw["page_url"]
    if type(scene) is not int or not 1 <= scene <= sentence_count:
        return _R_CREDITS
    if provider not in ("pixabay", "pexels"):
        return _R_CREDITS
    if not isinstance(ident, str) or _CREDIT_ID.fullmatch(ident) is None:
        return _R_CREDITS
    if not isinstance(author, str) or not 1 <= len(author) <= MAX_AUTHOR or _has_control(author):
        return _R_CREDITS
    if not isinstance(page_url, str) or len(page_url) > MAX_PAGE_URL or _PAGE_URL.match(page_url) is None:
        return _R_CREDITS
    return None


def _output_problem(output, request):
    if not isinstance(output, dict) or set(output) != set(OUTPUT_KEYS):
        return _R_OUTPUT
    fmt = request["format"] if request is not None else FORMAT
    if output["path"] != "out/short.mp4" or output["width"] != fmt["width"] or output["height"] != fmt["height"] or output["fps"] != fmt["fps"]:
        return _R_OUTPUT
    duration = output["durationSec"]
    if type(duration) not in (int, float) or not 0 < duration <= 600:
        return _R_OUTPUT
    total = output["bytes"]
    if type(total) is not int or not 1 <= total <= 4 * 1024 * 1024 * 1024:
        return _R_OUTPUT
    if not isinstance(output["sha256"], str) or SHA256.fullmatch(output["sha256"]) is None:
        return _R_OUTPUT
    if (output["video_codec"], output["pix_fmt"], output["audio_codec"], output["audio_hz"], output["channels"]) != ("h264", "yuv420p", "aac", 48000, 2):
        return _R_OUTPUT
    return None


def _captions_problem(captions, request):
    if not isinstance(captions, dict) or set(captions) != set(RESULT_CAPTION_KEYS):
        return _R_RESULT_SHAPE
    if captions["ass"] != "out/subtitles.ass" or captions["srt"] != "out/subtitles.srt" or captions["burned"] is not True:
        return _R_RESULT_SHAPE
    cues = captions["cues"]
    if type(cues) is not int or cues < 1 or (request is not None and cues != len(request["script"])):
        return _R_RESULT_SHAPE
    return None


def _audio_problem(audio):
    if not isinstance(audio, dict) or not {"path", "provider", "voice"} <= set(audio) or not set(audio) <= set(RESULT_AUDIO_KEYS):
        return _R_RESULT_SHAPE
    if audio["path"] != "out/voice.wav" or audio["provider"] not in ("edge", "sapi"):
        return _R_RESULT_SHAPE
    voice = audio["voice"]
    if not isinstance(voice, str) or not 1 <= len(voice) <= MAX_VOICE_NAME or _has_control(voice):
        return _R_RESULT_SHAPE
    if "fallback" in audio and type(audio["fallback"]) is not bool:
        return _R_RESULT_SHAPE
    if "fallback_provider" in audio and audio["fallback_provider"] not in ("edge", "sapi"):
        return _R_RESULT_SHAPE
    if "fallback_voice" in audio and (not isinstance(audio["fallback_voice"], str) or len(audio["fallback_voice"]) > MAX_VOICE_NAME):
        return _R_RESULT_SHAPE
    if "fallback_reason" in audio and (not isinstance(audio["fallback_reason"], str) or len(audio["fallback_reason"]) > MAX_ERROR or _has_control(audio["fallback_reason"], True)):
        return _R_RESULT_SHAPE
    return None


def validate_result(data, request=None):
    """결과 dict 를 엄격하게 본다 — 완료면 `output`·`captions`·`audio`·`credits` 가 모두 규격에 맞아야 하고, 그 밖의 상태면 null·빈 목록이어야 한다."""
    if not isinstance(data, dict) or set(data) != set(RESULT_KEYS):
        raise _invalid(_R_RESULT_SHAPE)
    if data["schema"] != RESULT_SCHEMA or not is_request_id(data["request_id"]):
        raise _invalid(_R_RESULT_SHAPE)
    if request is not None and data["request_id"] != request["request_id"]:
        raise _invalid(_R_RESULT_SHAPE)
    status = data["status"]
    if status not in STATUSES:
        raise _invalid(_R_STATUS)
    if data["stage"] not in STAGES:
        raise _invalid(_R_STAGE)
    progress = data["progress"]
    if type(progress) is not int or not 0 <= progress <= 100:
        raise _invalid(_R_RESULT_SHAPE)
    when = time_problem(data["updated_at"])
    if when is not None:
        raise _invalid(when)
    if type(data["cost_krw"]) is not int or data["cost_krw"] != 0:
        raise _invalid(_R_COST)
    warnings = data["warnings"]
    if not isinstance(warnings, list) or len(warnings) > MAX_WARNINGS or any(not isinstance(item, str) or len(item) > MAX_WARNING or _has_control(item, True) for item in warnings):
        raise _invalid(_R_RESULT_SHAPE)
    error = data["error"]
    if not isinstance(error, str) or len(error) > MAX_ERROR or _has_control(error, True):
        raise _invalid(_R_RESULT_SHAPE)
    if status != "completed":
        if status == "failed" and not error.strip():
            raise _invalid(_R_RESULT_SHAPE)
        if status != "failed" and error != "":
            raise _invalid(_R_RESULT_SHAPE)
        if data["output"] is not None or data["captions"] is not None or data["audio"] is not None or data["credits"] != []:
            raise _invalid(_R_RESULT_SHAPE)
        return data
    if error != "" or progress != 100:
        raise _invalid(_R_RESULT_SHAPE)
    for problem in (_output_problem(data["output"], request), _captions_problem(data["captions"], request), _audio_problem(data["audio"])):
        if problem is not None:
            raise _invalid(problem)
    credits = data["credits"]
    sentences = len(request["script"]) if request is not None else SCRIPT_MAX
    if not isinstance(credits, list) or len(credits) > SCRIPT_MAX or any(credit_problem(item, sentences) is not None for item in credits):
        raise _invalid(_R_CREDITS)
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


def _too_deep(value, depth=0):
    if depth > MAX_DEPTH:
        return True
    if isinstance(value, dict):
        return any(_too_deep(item, depth + 1) for item in value.values())
    if isinstance(value, list):
        return any(_too_deep(item, depth + 1) for item in value)
    return False


def _loads(text, limit, big_reason):
    if not isinstance(text, str):
        raise _invalid(_R_SHAPE)
    if len(text) > limit or len(text.encode("utf-8", "surrogatepass")) > limit:
        raise _invalid(big_reason)
    try:
        loaded = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        raise _invalid(_R_SHAPE) from None
    if _too_deep(loaded):
        raise _invalid(_R_SHAPE)
    return loaded


def request_from_text(text):
    """`request.json` 글 → 요청 dict. 64KB 가 넘거나 JSON 이 아니거나 모양이 틀리면 `CONTENT_INVALID`."""
    return validate_request(_loads(text, MAX_REQUEST_BYTES, _R_BIG))


def result_from_text(text, request=None):
    """`result.json` 글 → 결과 dict. 128KB 가 넘거나 JSON 이 아니거나 모양이 틀리면 `CONTENT_INVALID`."""
    return validate_result(_loads(text, MAX_RESULT_BYTES, _R_BIG), request)


def state_of(request, result, now):
    """지금 화면이 보일 상태 — `queued`·`in_progress`·`completed`·`failed`·`timeout`. 결과가 없으면 대기이고, 오래되면 시간 초과다(상태를 바꾸지는 않는다)."""
    limit = timedelta(seconds=TIMEOUT_SECONDS)
    if result is None or result["status"] == "queued":
        requested = parse_time(request["requested_at"])
        return "timeout" if now - requested > limit else "queued"
    if result["status"] == "in_progress":
        updated = parse_time(result["updated_at"])
        return "timeout" if now - updated > limit else "in_progress"
    return result["status"]


__all__ = ["CAPTION_FONT", "CREDIT_KEYS", "DEFAULT_SOURCE", "DEFAULT_STOCK", "DEFAULT_VOICE", "FORMAT", "MATERIALS_MAX", "MATERIAL_EXTS", "MATERIAL_KEYS", "OUTPUT_KEYS", "REQUESTERS", "REQUESTER", "REQUEST_ID",
           "REQUEST_KEYS", "RESULT_AUDIO_KEYS", "RESULT_CAPTION_KEYS", "RESULT_KEYS", "RESULT_SCHEMA", "SCHEMA", "SCRIPT_MAX", "SCRIPT_MIN", "SENTENCE_MAX", "SOURCES", "STAGES", "STATUSES", "STOCK_FALLBACK",
           "STOCK_KEYS", "STOCK_PROVIDERS", "SYNC_STATUSES", "TIMEOUT_SECONDS", "VISUAL_KEYS", "VISUAL_KINDS", "VOICE_KEYS", "VOICE_PROVIDERS", "build_materials", "build_request", "credit_problem", "directory_problem",
           "is_request_id", "material_ext", "material_kind", "material_path_problem", "parse_time", "request_from_text", "result_from_text", "script_from_body", "select_sentences", "state_of", "time_problem", "validate_request", "validate_result"]
