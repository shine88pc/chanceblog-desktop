"""초안 작성 화면이 아는 값과 공급자의 모양 + 가짜 공급자 — 화면은 이 모양만 안다. 실제 서비스(`service/draft_engine.py`)는 얇은 어댑터(`ui/drafts_adapter.py`)가 같은 모양으로 맞춘다.

초안을 만들고 고치고 복사하는 것은 **아무것도 저장하지 않는다**(복사는 화면 틀이 클립보드에 넣고, 초안은 메모리에만 있다). 저장은 사용자가 `저장` 을 눌렀을 때뿐이다(결정 D-361 — 저장한 초안):
공급자는 읽기 하나(`make_draft`)에 저장 넷(`save_draft`·`list_saved`·`open_saved`·`delete_saved` — 저장 기능이 있는 공급자만 `saving` 이 참이다)을 더했고, 저장은 모두 작업 스레드에서 서비스(`service/draft_store.py`)가 한다.
가짜 공급자(`FakeDraftsProvider` — `--sample`·시험·사진)는 파일·서비스를 부르지 않고 **메모리에서만** 일한다. 가짜 후보(제목·키워드·블로그 이름은 모두 지어낸 예시)로 서비스와 **같은 순수 생성기**(`content/draft_body.build_body`)를 돌려 같은 모양의 초안을 만든다.
`review_health` 는 화면의 **두 번째 방어선**이다 — 후보의 제목·키워드는 서비스가 이미 판정해 '자동 초안 중지' 로 막지만, 서비스가 만든 글·사용자가 적은 선택 입력·고친 글에 건강 효과 단정이 있는지는 아무도 보지 않던 틈(독립 검증 V1·V3)을
메우려고 주제 엔진의 판정기(`topics.safety`)를 글 조각마다 한 번 더 부른다(읽기·계산뿐 — 이 파일이 엔진 패키지를 읽는 이유는 가짜 공급자와 이것이다).
PySide6 도 파일도 모른다. 무거운 모듈(`content/draft_body`·`topics`)은 쓰는 함수 안에서 늦게 가져온다(앱이 열릴 때 정규식을 한꺼번에 만들지 않게).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from functools import lru_cache

from .candidates import PROFILES
from .draft_rules import BLOG_NAMES, HEALTH_STAGES, HEALTH_STOP, PREVIEW, SPOT_LIMIT, HealthReview, build_options, option_labels, shown
from .jobs import JobCancelled, JobFailure
from .text import T, display_text

KINDS_OF_FAILURE = ("stopped", "channel", "notfound", "option", "invalid", "io", "newer", "corrupt", "other", "keyshape", "limit", "conflict", "locked", "record")
SAMPLE_DAY = "2026-11-05"                                                          # 가짜 공급자가 쓰는 '오늘'(시계를 읽지 않는다 — 같은 입력은 늘 같은 초안)
SAMPLE_BLOGS = (("naver_a", "예시 블로그 가", "https://blog.naver.com/example-blog-a"), ("naver_b", "예시 블로그 나", "https://blog.naver.com/example-blog-b"))


class DraftFailure(JobFailure):
    """초안 만들기의 실패 — 쉬운 문장(`user_message`)과 진단용 코드, 그리고 화면이 다르게 다룰 종류: `stopped` 자동 초안 중지 후보 · `channel` 네이버가 아닌 채널 · `notfound` 후보가 보관함에 없다 · `option` 선택 입력의 한 칸이 틀렸다(`field` 가 그 칸) ·
    `invalid` 후보의 글을 초안에 쓸 수 없다 · `io`·`newer`·`corrupt` 읽기 오류 · `other`."""

    def __init__(self, user_message, code="", *, kind="other", field="", retryable=True, reason="", advice="", suggestion="", cause=None):
        super().__init__(user_message, code, retryable)
        self.kind = kind if kind in KINDS_OF_FAILURE else "other"
        self.field = field if isinstance(field, str) else ""
        self.reason = reason if isinstance(reason, str) else ""                       # 저장 한도 실패의 이유 한 구절(서비스가 정한 고정 문장)
        self.advice = advice if isinstance(advice, str) else ""                       # 비밀 모양을 찾았을 때의 안내(위치·종류와 고치는 법 — 찾은 글은 없다)
        self.suggestion = suggestion if isinstance(suggestion, str) else ""           # 이미지 요청 폴더를 쓸 수 없을 때 사용자가 누를 수 있는 대체 폴더(설정은 아직 그대로다)
        self.cause = dict(cause) if isinstance(cause, dict) else {}                   # 크루 이미지 요청 실패의 기록(`stage`·`kind`·`at` — 닫힌 목록의 값과 시각뿐, 비밀값·글·경로 없다) 또는 빈 dict


def option_failure(error):
    """서비스의 `DRAFT_OPTION_INVALID`(칸 이름과 이유가 슬롯에 있다 — 고정 문장이고 입력한 글은 되풀이하지 않는다)를 화면의 한 문장으로 — 어느 칸이 왜 안 되는지. 가린 뒤 줄인다."""
    slots = getattr(error, "slots", None) or {}
    label = str(slots.get("항목", ""))
    found = {text: name for name, text in option_labels().items()}
    reason = shown(str(slots.get("이유", "")), 160)
    where = shown(label, 30)
    message = T["drf_fail_option"].format(field=where, reason=reason) if where and reason else T["drf_fail_option_plain"]
    return DraftFailure(message, code=str(getattr(error, "code", "") or "DRAFT_OPTION_INVALID"), kind="option", field=found.get(label, ""))


@dataclass(frozen=True)
class DraftTarget:
    """초안을 만들 후보 — 번호(엔진 번호 전체)와 보이는 값뿐이다. 초안 내용은 공급자가 번호로 다시 읽어 만든다(화면이 후보 값을 넘기는 길은 없다)."""
    candidate_id: str
    title: str = ""                                          # 보이는 한 줄(비밀 모양을 가린 뒤 줄였다)
    channel: str = ""                                        # 후보의 채널(엔진 이름)
    channel_name: str = ""                                   # 채널의 표시 이름
    stop: bool = False                                       # 자동 초안 중지 후보 — 서비스를 부르지 않고 거절 화면만
    sample: bool = False


@dataclass(frozen=True)
class DraftRequest:
    candidate_id: str
    blog: object = None                                      # `naver_a`·`naver_b` 또는 None(후보 기준)
    post_type: object = None                                 # 다섯 글 유형 중 하나 또는 None(후보 기준)
    options: dict = None                                     # {칸 이름: 글} — 비어 있는 칸은 없다(`draft_rules.options_dict`)
    photos: tuple = ()                                       # 본문에 넣을 사진 — 확정한 것만 담은 `DraftPhoto` 들(경로·파일 이름 없음). 비어 있으면 지금과 같다(사진 연동 3단계)


@dataclass(frozen=True)
class DraftResult:
    """공급자가 돌려주는 초안 — `body` 는 서비스의 `DraftBody` 그대로(제목 후보 셋·본문·키워드·태그·카테고리·요약·확인 권장·복사용 글)."""
    candidate_id: str
    body: object
    blog: str                                                # 만든 네이버 블로그
    post_type: str
    options: dict                                            # 이번에 반영한 선택 입력
    blog_names: tuple = ()                                   # ((`naver_a`, 표시 이름), (`naver_b`, 표시 이름))
    blog_url: str = ""                                       # 프로필의 블로그 주소('' 이면 프로필 없음)
    rejected: bool = False                                   # 후보가 '제외' 상태다(상태는 바꾸지 않았다)
    profile_found: bool = False
    channel_found: bool = False
    sample: bool = False
    address: str = "none"                                    # `blog_url` 의 출처: `profile`·`channel`·`unusable`·`none`(서비스 `EngineBody.address`)
    style_profile: object = None                             # 레퍼런스 문체 프로필(`content/style_profile.StyleProfile`) 또는 None — 있으면 초안 문체 점검을 보여 준다(결정 D-1216)


@dataclass(frozen=True)
class SaveRequest:
    """`저장` 을 눌렀을 때 화면이 서비스에 넘기는 것 — 지금 편집기의 제목·본문과 만든 방법. `draft_id`·`expected_revision` 은 이미 저장한 초안을 고쳐 쓸 때만 있다. 처음 만든 초안(`base`)은 다시 열 때 고친 정도·제목 후보·확인 권장을 되살리는 바탕이다."""
    title: str
    body: str
    core_keywords: tuple = ()
    sub_keywords: tuple = ()
    tags: tuple = ()
    category: str = ""
    summary: str = ""
    candidate_id: str = ""
    topic: str = ""
    blog: str = ""
    post_type_choice: object = None
    post_type: str = ""
    options: dict = None
    base: object = None                                      # {"title", "titles", "body", "checks", "domain", "replaced"} 또는 None
    draft_id: object = None
    expected_revision: object = None
    photos: object = None                                    # 사진 정보(`PhotoManifest`) — None 이면 사진 정보는 건드리지 않는다(사진 정리를 한 번도 안 연 것과 같다)


@dataclass(frozen=True)
class SavedOutcome:
    """저장이 끝났다 — 저장한 초안의 번호·저장 횟수·고친 시각. `photos`: 사진 정보를 함께 저장한 결과 — `none`(건드리지 않았다·사진이 없다) · `saved` · `failed`(초안은 저장했고 사진 정보만 못 저장했다 — `photos_problem` 에 고정 문장)."""
    draft_id: str
    revision: int
    updated_at: str
    photos: str = "none"
    photos_problem: str = ""


@dataclass(frozen=True)
class PreviewRequest:
    """`미리보기 문서 저장` 을 눌렀을 때 화면이 서비스에 넘기는 것 — 지금 편집기의 제목·본문·태그와 첨부한 사진 정보(`PhotoManifest`), 저장할 폴더(빈 글 = 사용자 데이터 폴더 아래 `previews`).
    네이버 임시저장 없이 이미지를 포함한 초안 내용을 운영자가 직접 보고 공유할 수 있게 만드는 HTML 문서다(결정 D-1215)."""
    title: str
    body: str
    tags: tuple = ()
    photos: object = None
    folder: str = ""


@dataclass(frozen=True)
class PreviewSaved:
    """미리보기 문서를 저장했다 — 파일 이름·저장한 폴더·문서에 넣은 사진 수·넣지 못한 사진 번호·문서 바이트 수."""
    file_name: str
    folder: str
    embedded: int = 0
    skipped: tuple = ()
    bytes: int = 0


@dataclass(frozen=True)
class DeletedOutcome:
    """저장한 초안을 지웠다 — 번호와 사진 정보의 처리: `none`(사진 정보가 없었다) · `trash`(되돌릴 사본으로 옮겨 뒀다 — 운영자 확인 024) · `failed`(옮기지 못했다 — 사진 정보 파일은 그대로 남아 있다)."""
    draft_id: str
    photos: str = "none"


@dataclass(frozen=True)
class PhotosRestored:
    """되돌릴 사본에서 사진 정보를 되돌렸다 — 되돌린 사진 정보(`PhotoManifest`)."""
    manifest: object


@dataclass(frozen=True)
class ShortsSpec:
    """`쇼츠로 보내기` 확인 창에서 보내는 값 — 제목·본문과 확인한 사진의 절대 경로 목록, 고른 대본 문장 번호(`selected`, None 이면 전부). 본문·경로는 `repr` 에도 없다."""
    draft_id: str = ""
    title: str = field(default="", repr=False)
    body: str = field(default="", repr=False)
    materials: tuple = field(default=(), repr=False)
    selected: object = None


@dataclass(frozen=True)
class ShortsStarted:
    """쇼츠 요청 파일을 보냈다 — 요청 번호와 쓴 요청 내용(검증된 것), 요청 시각."""
    request_id: str
    request: object
    requested_at: str = ""


@dataclass(frozen=True)
class ShortsCheck:
    """쇼츠 요청 하나를 지금 보니 어떤 상태인가 — `queued`·`in_progress`·`completed`·`failed`·`timeout`·`invalid`."""
    request_id: str
    state: str = "queued"


@dataclass(frozen=True)
class RestoredShorts:
    """앱을 다시 켜서 `pending.json` 으로 찾은 쇼츠 요청 — 요청 내용(검증된 것)과 지금 상태(D-1206)."""
    request: object
    state: str = "queued"


@dataclass(frozen=True)
class ShortsOutput:
    """다시 검증을 통과한 완성 쇼츠 영상 파일 — 경로는 화면에 보이지 않고(`repr`에도 없다), 여는 데만 쓴다(D-1206)."""
    path: str = field(repr=False)
    bytes: int = 0
    duration_sec: float = 0.0
    sha256: str = field(default="", repr=False)


@dataclass(frozen=True)
class ImageRequestSpec:
    """`크루에 이미지 요청` 을 보낼 때 화면이 서비스에 넘기는 값 — 편집 중인 글의 제목·요약·소제목·키워드와 고른 스타일·소제목 그림. 파일 경로는 없다."""
    draft_id: str = ""
    title: str = ""
    summary: str = ""
    headings: tuple = ()
    selected_headings: tuple = ()
    preset: str = ""
    tone: str = ""
    blog: str = ""
    post_type: str = ""
    keywords: tuple = ()


@dataclass(frozen=True)
class ImageRequestStarted:
    """요청 파일을 보냈다 — 요청 번호와 쓴 요청 내용(검증된 것), 요청 시각."""
    request_id: str
    request: object
    requested_at: str = ""


@dataclass(frozen=True)
class ImageRequestCheck:
    """요청 하나를 지금 보니 어떤 상태인가 — `queued`·`in_progress`·`completed`·`failed`·`timeout`·`invalid`, 실패했으면 그 기록(`failure` — `stage`·`kind`·`at`)."""
    request_id: str
    state: str = "queued"
    failure: object = None


@dataclass(frozen=True)
class ImportedImage:
    """검증을 통과한 크루 그림 파일 하나 — 파일 위치(`repr` 과 화면에 나오지 않는다)·자리 이름·소제목·대체 글."""
    path: str = field(repr=False)
    slot: str = ""
    heading: str = field(default="", repr=False)
    alt: str = field(default="", repr=False)
    aspect_ratio: str = ""
    target_size: str = ""


@dataclass(frozen=True)
class ImageImport:
    """완료된 결과에서 검증한 그림 파일들 — 사진 정리(`PhotoBoard.add_requested`)로만 간다."""
    files: tuple = ()


@dataclass(frozen=True)
class RestoredImageRequest:
    """저장한 초안을 다시 열어 찾은 가장 새 크루 이미지 요청 — 요청 내용(검증된 것)과 지금 상태, 실패했으면 그 기록(`failure`)."""
    request: object
    state: str = "queued"
    failure: object = None


@dataclass(frozen=True)
class PhotoDraftSpec:
    """`사진으로 글감 만들기` 확인 창에서 보내는 값 — 제목·메모(선택)·고른 사진 경로(1~8장)·말투 참고 글 번호(0~2편). 파일 이름은 없다."""
    title: str = ""
    memo: str = ""
    photos: tuple = field(default=(), repr=False)             # 사진 절대 경로(상태 메모리에만 — `repr` 에도 없다)
    ref_ids: tuple = ()


@dataclass(frozen=True)
class PhotoDraftStarted:
    """사진 글감 요청 파일을 보냈다 — 요청 번호와 쓴 요청 내용(검증된 것), 요청 시각."""
    request_id: str
    request: object
    requested_at: str = ""


@dataclass(frozen=True)
class PhotoDraftCheck:
    """사진 글감 요청 하나를 지금 보니 어떤 상태인가 — `queued`·`in_progress`·`completed`·`failed`·`rejected`·`timeout`·`invalid`."""
    request_id: str
    state: str = "queued"


@dataclass(frozen=True)
class ImportedPhotoDraftPhoto:
    """검증을 통과한 사진 글감 사진 하나 — 파일 위치(`repr`·화면에 나오지 않는다)·요청 사진 번호·자리·순서·들어갈 곳·설명 글·대체 글·확인 필요 표시."""
    path: str = field(repr=False)
    photo_id: str = ""
    slot: int = 0
    order: int = 0
    section: str = field(default="", repr=False)
    caption: str = field(default="", repr=False)
    alt: str = field(default="", repr=False)
    uncertain_label: bool = False
    uncertain_reason: str = field(default="", repr=False)


@dataclass(frozen=True)
class PhotoDraftImport:
    """완료된 사진 글감 결과에서 검증한 사진들과 초안 글 — ② 초안 작성과 사진 정리(`PhotoBoard.add_photo_draft`)로만 간다."""
    title: str = field(default="", repr=False)
    body: str = field(default="", repr=False)
    warnings: tuple = field(default=(), repr=False)
    photos: tuple = ()
    missing: tuple = ()                                     # 요청 뒤 파일이 달라져 넣지 못한 사진 번호들


@dataclass(frozen=True)
class RestoredPhotoDraft:
    """앱을 다시 켜서 `pending.json` 으로 찾은 사진 글감 요청 — 요청 내용(검증된 것)과 지금 상태."""
    request: object
    state: str = "queued"


@dataclass(frozen=True)
class SavedRow:
    """저장한 초안 목록의 한 줄."""
    draft_id: str
    title: str
    topic: str
    blog: str
    updated_at: str
    chars: int
    revision: int = 1


@dataclass(frozen=True)
class SavedListing:
    """저장한 초안 목록 — 줄들(고친 때가 늦은 것부터)과 읽을 수 없는 초안의 번호들."""
    rows: tuple = ()
    unreadable: tuple = ()                                   # 읽을 수 없는 초안의 번호들

    @property
    def total(self):
        return len(self.rows) + len(self.unreadable)


@dataclass(frozen=True)
class OpenedResult:
    """저장한 초안을 다시 열었다 — 화면이 그릴 초안(`result`)과 저장한 판(번호·저장 횟수·시각), 이어진 후보가 있나(`found`·`missing`·`none`·`unknown`)."""
    result: object
    draft_id: str
    revision: int
    updated_at: str
    candidate: str = "none"
    context_problem: bool = False
    topic: str = ""
    title: str = ""                                          # 저장한 제목(편집기에 그대로 들어간다)
    body: str = ""                                           # 저장한 본문
    post_type_choice: object = None                          # 저장할 때 화면에서 고른 글 유형(None = 후보 기준)
    photos: object = None                                    # 저장한 사진 정보(`PhotoManifest`) — 없거나 못 읽었으면 None
    photos_state: str = "none"                               # `none`(없다) · `ok` · `broken`(깨졌다) · `unreadable`(지금 못 연다)
    photos_trash: bool = False                               # 되돌릴 사본이 있다(`사진 정보 되돌리기` 를 보인다)


@dataclass(frozen=True)
class RestoredBody:
    """저장한 초안을 다시 열었을 때 화면이 읽는 `DraftBody` 의 칸들만 가진 값(블록 구조는 없다) — 저장할 때 함께 둔 '만든 초안' 이 있으면 제목 후보·확인 권장·분야·고친 정도의 바탕이 그것이고, 없으면 저장한 글이 바탕이다."""
    blog: str
    topic: str
    post_type: str
    titles: tuple
    selected_title: str
    body_text: str
    core_keywords: tuple
    sub_keywords: tuple
    tags: tuple
    category: str
    summary: str
    checks: tuple
    domain: str
    replaced: object = None

    @property
    def tags_text(self):
        return " ".join("#" + tag for tag in self.tags)


def restored_result(draft, *, names=(), blog_url="", address="none", profile_found=False, channel_found=False, sample=False, style_profile=None):
    """저장한 기록(`SavedDraft`)과 블로그 정보 → 화면이 그리는 `DraftResult`. 화면의 제목·본문은 컨트롤러가 저장한 글을 따로 넣는다(`apply_loaded`) — 여기의 `body` 는 '만든 초안' 쪽(바탕)이다."""
    base = draft.base
    if base is None:
        titles, selected, body_text, checks, domain, replaced = (draft.title,), draft.title, draft.body, (), "", None
    else:
        titles, selected, body_text, checks, domain, replaced = tuple(base.titles), base.title, base.body, tuple(base.checks), base.domain, base.replaced
    body = RestoredBody(draft.blog, draft.topic, draft.post_type, titles, selected, body_text, tuple(draft.core_keywords), tuple(draft.sub_keywords), tuple(draft.tags), draft.category, draft.summary,
                        checks, domain, replaced)
    return DraftResult(draft.candidate_id, body, draft.blog, draft.post_type, dict(draft.options), tuple(names), blog_url, False, profile_found, channel_found, sample, address,
                       style_profile=style_profile)


def save_failure(error):
    """저장·목록·열기·지우기에서 난 서비스 오류(`AppError` — 코드와 칸만 읽는다) → 화면용 실패. 문장은 종류별로 정해진 쉬운 말이고 오류의 세부·경로·입력한 글은 화면에 나가지 않는다.
    키·토큰 모양을 찾은 실패(`DRAFT_SECRET_FOUND`)는 위치·종류와 고치는 법만 `advice` 에 담는다(찾은 글은 어디에도 없다)."""
    code = str(getattr(error, "code", "") or "")
    slots = getattr(error, "slots", None) or {}
    if code == "DRAFT_SECRET_FOUND":
        findings = tuple(getattr(error, "findings", ()) or ())
        return secret_failure(findings, code)
    kind = SAVE_KIND_OF_CODE.get(code, "other")
    reason = shown_reason(slots.get("이유", "")) if kind == "limit" else ""
    return DraftFailure(T[SAVE_SENTENCE_OF_KIND[kind]].format(reason=reason) if kind == "limit" else T[SAVE_SENTENCE_OF_KIND[kind]], code=code, kind=kind, reason=reason)


PHOTO_EXISTS_REASON = "이미 사진 정보가 있어서 되돌리지 않았어요"                       # 서비스(`service/photo_manifest.py`)의 고정 문장과 같다(시험이 견준다)


def photo_failure(error, fallback_key="pho_restore_fail"):
    """사진 정보를 되돌리거나 사본을 비우다 난 서비스 오류 → 화면용 실패 — 서비스가 정한 고정 이유 문장(경로·글 없음)이 있으면 그것, 없는 사본이면 `되돌릴 사본이 없어요`, 그 밖은 `fallback_key` 의 쉬운 말이다. 오류의 세부는 화면에 나가지 않는다."""
    from .photo_view import reason_of
    code = str(getattr(error, "code", "") or "")
    if code == "CONTENT_NOT_FOUND":
        return DraftFailure(T["pho_restore_missing"], code=code, kind="notfound")
    if code == "CONTENT_INVALID":
        sentence = reason_of(error)
        if sentence != T["pho_fail_other"]:
            return DraftFailure(sentence, code=code, kind="invalid")
    return DraftFailure(T[fallback_key], code=code, kind=SAVE_KIND_OF_CODE.get(code, "other"))


def preview_failure(error):
    """미리보기 문서 저장에서 난 서비스 오류(`AppError` — 코드와 칸만 읽는다) → 화면용 실패. 서비스가 정한 고정 이유 문장(경로·글 없음)이 있으면 그것, 그 밖은 `drf_preview_fail` 의 쉬운 말이다."""
    code = str(getattr(error, "code", "") or "")
    item = str((getattr(error, "slots", None) or {}).get("항목", "")) if code == "CONTENT_INVALID" else ""
    head, separator, reason = item.partition(" — ")
    if separator and head == "미리보기 문서" and reason:
        return DraftFailure(shown_reason(reason), code=code, kind="invalid")
    kind = "io" if code in ("FILE_WRITE_FAILED", "DISK_FULL") else "other"
    return DraftFailure(T["drf_preview_doc_fail"], code=code, kind=kind)


def secret_failure(findings, code="DRAFT_SECRET_FOUND"):
    """키·토큰 모양을 찾았다는 실패 — 안내는 위치(칸·줄)와 종류와 고치는 법뿐이다('만든 초안' 칸에서 찾았으면 전용 문구 — 서비스와 같은 `saved_draft.secret_advice`)."""
    from ...content import saved_draft as sd
    advice = sd.secret_advice(tuple(findings)) if findings else ""
    return DraftFailure(T["drf_savefail_secret_head"], code=code, kind="keyshape", advice=advice)


def shown_reason(value):
    """저장 한도 실패의 이유(서비스가 정한 고정 문장) — 가린 뒤 줄인다(화면 글이 지나가는 한 지점 `display_text` — PCSEC1 H1, D-374)."""
    return display_text(str(value), 120)


SAVE_KIND_OF_CODE = {"DRAFT_LIMIT": "limit", "STORE_CONFLICT": "conflict", "STORE_CORRUPT": "corrupt", "DRAFT_CORRUPT": "record", "STORE_VERSION_UNSUPPORTED": "newer", "STORE_LOCKED": "locked",
                     "DISK_FULL": "io", "FILE_WRITE_FAILED": "io", "FILE_IN_USE": "io", "FILE_PATH_TOO_LONG": "io", "DATA_DIR_UNSAFE": "io", "MIGRATION_BLOCKED": "io", "BACKUP_FAILED": "io",
                     "STORE_RECOVERY_PENDING": "io", "CONTENT_NOT_FOUND": "notfound", "CONTENT_INVALID": "invalid", "CONFIRMATION_REQUIRED": "other"}
SAVE_SENTENCE_OF_KIND = {"io": "drf_savefail_io", "corrupt": "drf_savefail_corrupt", "newer": "drf_savefail_newer", "limit": "drf_savefail_limit", "conflict": "drf_savefail_conflict", "locked": "drf_savefail_locked", "record": "drf_savefail_record",
                         "notfound": "drf_savefail_notfound", "invalid": "drf_savefail_invalid", "other": "drf_savefail_other"}


class DraftsProvider:
    """초안 작성 화면 데이터 공급자 공통 모양 — 모든 메서드는 작업 스레드에서 불린다(화면 스레드가 아니다). 초안 만들기(`make_draft`)는 **읽기뿐이다**(쓰기·저장·후보 상태 바꾸기 없음).
    저장 기능이 있는 공급자(`saving` 이 참)는 사용자가 `저장`·`열기`·`지우기` 를 눌렀을 때만 부르는 넷을 더 가진다 — 목록(`list_saved`)과 열기(`open_saved`)는 읽기뿐이고 쓰는 것은 저장(`save_draft`)·지우기(`delete_saved`)뿐이다."""
    sample = False
    saving = False
    previewing = False                      # 미리보기 문서 저장(HTML)을 맡길 수 있는 공급자인가 — 실서비스·가짜 공급자는 참

    def make_draft(self, request, progress, cancelled):
        raise NotImplementedError

    def save_draft(self, request, progress, cancelled):
        raise NotImplementedError

    def list_saved(self, progress, cancelled):
        raise NotImplementedError

    def open_saved(self, draft_id, progress, cancelled):
        raise NotImplementedError

    def delete_saved(self, draft_id, progress, cancelled):
        raise NotImplementedError

    def restore_photos(self, draft_id, progress, cancelled):
        """되살린 초안에서 `사진 정보 되돌리기` — 되돌릴 사본을 사진 정보로 되돌린다 → `PhotosRestored`."""
        raise NotImplementedError

    def clear_photos_trash(self, draft_id, progress, cancelled):
        """`사진 정보 사본 비우기` — 되돌릴 사본을 지운다."""
        raise NotImplementedError

    def preview_document(self, request, progress, cancelled):
        """`미리보기 문서 저장` — 제목·본문·태그와 첨부한 사진을 한 파일짜리 HTML 로 저장한다(네이버 임시저장 없음) → `PreviewSaved`."""
        raise NotImplementedError

    def create_image_request(self, request, progress, cancelled):
        """크루에 이미지 요청 — 로컬 요청 폴더에 요청 파일 하나를 원자적으로 쓴다 → `ImageRequestStarted`."""
        raise NotImplementedError

    def check_image_request(self, request_id, request, progress, cancelled):
        """보낸 요청의 지금 상태를 본다(읽기뿐) → `ImageRequestCheck`."""
        raise NotImplementedError

    def import_image_request(self, request_id, request, progress, cancelled):
        """완료된 결과의 그림 파일을 다시 검증해 돌려준다 → `ImageImport`(검증에 걸리면 실패)."""
        raise NotImplementedError

    def retry_image_request(self, request, progress, cancelled):
        """같은 초안·같은 값(앞서 보낸 요청)으로 새 이미지 요청을 쓴다 → `ImageRequestStarted`(새 요청 번호 = 새 폴더)."""
        raise NotImplementedError

    def restore_image_request(self, draft_id, progress, cancelled):
        """저장한 초안 번호로 가장 새 요청을 찾는다 → `RestoredImageRequest` 또는 None."""
        raise NotImplementedError

    def switch_image_request_root(self, path, progress, cancelled):
        """사용자가 누른 `이 폴더로 바꾸기` — 대체 폴더를 설정에 저장한다 → 저장한 경로."""
        raise NotImplementedError

    def create_photo_draft(self, request, progress, cancelled):
        """사진으로 글감 만들기 — 로컬 요청 폴더에 요청 파일 하나를 원자적으로 쓴다 → `PhotoDraftStarted`."""
        raise NotImplementedError

    def check_photo_draft(self, request_id, request, progress, cancelled):
        """보낸 사진 글감 요청의 지금 상태를 본다(읽기뿐) → `PhotoDraftCheck`."""
        raise NotImplementedError

    def import_photo_draft(self, request_id, request, progress, cancelled):
        """완료된 결과의 사진들을 다시 검증해 돌려준다 → `PhotoDraftImport`(검증에 걸리면 실패)."""
        raise NotImplementedError

    def restore_photo_draft(self, progress, cancelled):
        """`pending.json` 이 가리키는 보낸 사진 글감 요청을 찾는다(읽기뿐) → `RestoredPhotoDraft` 또는 None."""
        raise NotImplementedError

    def cancel_photo_draft(self, progress, cancelled):
        """보낸 요청 그만두기 — `pending.json` 을 지운다."""
        raise NotImplementedError

    def create_shorts_request(self, request, progress, cancelled):
        """쇼츠로 보내기 — 로컬 요청 폴더에 요청 파일 하나를 원자적으로 쓴다 → `ShortsStarted`."""
        raise NotImplementedError

    def check_shorts_request(self, request_id, request, progress, cancelled):
        """보낸 쇼츠 요청의 지금 상태를 본다(읽기뿐) → `ShortsCheck`."""
        raise NotImplementedError

    def verify_shorts_output(self, request_id, request, progress, cancelled):
        """완료된 쇼츠 결과의 영상 파일을 다시 검증한다 → `ShortsOutput`(없거나 다르면 실패, D-1206)."""
        raise NotImplementedError

    def restore_shorts_request(self, progress, cancelled):
        """`pending.json` 이 가리키는 보낸 쇼츠 요청을 찾는다(읽기뿐) → `RestoredShorts` 또는 None(D-1206)."""
        raise NotImplementedError

    def clear_shorts_pending(self, progress, cancelled):
        """보낸 쇼츠 요청 기억을 그만둔다 — `pending.json` 을 지운다(D-1206)."""
        raise NotImplementedError


@lru_cache(maxsize=4096)
def _stage_of(unit):
    """글 조각 하나의 건강 판정 단계 — 주제 엔진의 판정기 `topics.safety.check_text([조각])` 의 단계(같은 조각은 한 번만 계산한다). 읽기·계산뿐이다."""
    from ...topics import safety
    return safety.check_text([unit]).stage


def review_health(*named_units):
    """((이름, 조각들), …) → `HealthReview` — 조각마다 엔진 판정기를 **따로** 불러(글 전체를 한 덩어리로 넣으면 서로 먼 문장의 낱말이 섞여 정상 글이 중지로 읽힌다) 가장 높은 단계와,
    중지(C) 단계인 조각의 앞부분 미리보기(`이름 — …`, 비밀 모양은 가렸다, 최대 `SPOT_LIMIT` 개)를 돌려준다. 후보의 제목·키워드는 서비스가 이미 판정했고(자동 초안 중지) 이것은 **두 번째 방어선**이다:
    초안 서비스가 만든 글·사용자가 적은 선택 입력·고친 글에 건강 효과 단정이 있으면 복사를 막는다. 파일·네트워크·시계를 쓰지 않는다. 판정기의 낱말·표현 한계는 판정기 쪽 몫이다(여기서 고치지 않는다)."""
    top, places = HEALTH_STAGES[0], []
    for name, units in named_units:
        for unit in units:
            if not isinstance(unit, str) or not unit.strip():
                continue
            stage = _stage_of(unit)
            if HEALTH_STAGES.index(stage) > HEALTH_STAGES.index(top):
                top = stage
            if stage == HEALTH_STOP and len(places) < SPOT_LIMIT:
                places.append(f"{name} — {shown(unit, PREVIEW)}")
    return HealthReview(top, tuple(places))


def _pause(seconds, cancelled):
    end = time.monotonic() + seconds
    while seconds and time.monotonic() < end:
        if cancelled():
            raise JobCancelled()
        time.sleep(min(0.02, max(0.0, end - time.monotonic())))


class FakeDraftsProvider(DraftsProvider):
    """메모리에서만 일하는 가짜 공급자 — 파일·서비스를 부르지 않는다. 후보는 `source`(가짜 후보 공급자가 가진 엔진 후보 `TopicCandidate` 들을 돌려주는 함수)에서 번호 전체가 같은 것을 찾고,
    서비스(`service/draft_engine.py`)와 같은 순서(안전 판정 중지 거절 → 블로그 정하기 → 생성기)로 초안을 만든다. `fail` 은 만들 때 그대로 던질 실패(시험)."""
    sample = True
    previewing = True

    def __init__(self, source=None, delay=0.0, *, fail=None, saving=False, save_fail=None, saved=None, style_profile=None):
        self._source, self.delay, self.fail = source or (lambda: ()), delay, fail
        self.style_profile = style_profile                                            # 레퍼런스 문체 프로필(시험 — 있으면 초안 문체 점검을 보여 준다, D-1216)
        self.calls = []
        self.saving = bool(saving)                                                   # 참이면 `저장`·`저장한 초안` 이 켜진다(메모리에서만 — 앱을 닫으면 사라진다). 기본은 꺼짐
        self.save_fail, self.save_calls, self.saved, self.ticks = save_fail, [], dict(saved or {}), 0
        self.photo_files, self.photo_trash, self.photo_fail = {}, {}, None                  # 사진 정보(메모리에서만) — 초안 번호 → `PhotoManifest`. `photo_fail` 이 있으면 사진 정보 저장만 그 이유로 실패한다
        self.image_requests, self.image_states, self.image_files = [], {}, {}                  # 크루 이미지 요청(메모리에서만) — 보낸 요청들·요청 번호별 상태·요청 번호별 도착 파일
        self.image_failures = {}                                                             # 요청 번호별 실패 기록(`stage`·`kind`·`at`) — 상태 확인이 돌려준다
        self.switched_roots = []                                                             # `이 폴더로 바꾸기` 로 고른 대체 폴더들(메모리에서만)
        self.photo_drafts, self.photo_states, self.photo_imports = [], {}, {}                  # 사진 → 글감(메모리에서만) — 보낸 요청들·요청 번호별 상태·요청 번호별 도착 결과
        self.shorts_requests, self.shorts_states = [], {}                                  # 쇼츠로 보내기(메모리에서만) — 보낸 요청들·요청 번호별 상태
        self.shorts_pending = False                                                        # 보낸 쇼츠 요청을 기억하는가(pending.json 대역, D-1206)
        self.shorts_output_missing = set()                                                 # 완성 영상 파일을 찾지 못하게 할 요청 번호(시험)
        self.shorts_outputs = {}                                                           # 요청 번호별 완성 영상 파일(시험 — 없으면 지어낸 경로)
        self.preview_calls, self.preview_fail, self.preview_skip = [], None, None          # 미리보기 문서 저장(메모리에서만) — 보낸 요청들·실패·넣지 못한 사진 번호(시험)

    def make_draft(self, request, progress, cancelled):
        from ...content import candidates as legacy
        from ...content import draft_body as generator
        from ...errors import AppError
        from ...topics import model, safety
        self.calls.append(request)
        _pause(self.delay, cancelled)
        if self.fail is not None:
            raise self.fail
        engine = next((item for item in self._source() if item.candidate_id == request.candidate_id), None)
        if engine is None:
            raise DraftFailure(T["drf_fail_notfound"], code="TOPIC_CANDIDATE_NOT_FOUND", kind="notfound")
        try:
            options = build_options(request.options or {})
        except AppError as error:
            raise option_failure(error) from None
        try:
            old = legacy.Candidate.new(engine.topic, engine.primary_keyword, (engine.channel,), candidate_id=engine.candidate_id, now=engine.created_at, sub_keywords=tuple(engine.secondary_keywords),
                                       post_type=model.to_post_type(engine.content_type), status=engine.work_status)
        except AppError as error:
            raise DraftFailure(T["drf_fail_invalid"], code=error.code, kind="invalid") from None
        report = safety.check_text([old.topic, old.keyword, *old.sub_keywords])
        if report.stop or safety.assess(engine).stop:
            raise DraftFailure(T["drf_refused_desc"], code="CONTENT_INVALID", kind="stopped")
        blog = request.blog or engine.channel
        if blog not in BLOG_NAMES:
            raise DraftFailure(T["drf_channel_desc"], code="DRAFT_OPTION_INVALID", kind="channel")
        try:
            body = generator.build_body(old, None, options, today=SAMPLE_DAY, blog=blog, post_type=request.post_type, channel=PROFILES[blog], safety=report, photos=request.photos)       # 서비스와 같게: 프로필 파일이 없을 때의 기본 채널 프로필
        except AppError as error:
            raise (option_failure(error) if error.code == "DRAFT_OPTION_INVALID" else DraftFailure(T["drf_fail_invalid"], code=error.code, kind="invalid")) from None
        urls = {key: url for key, _name, url in SAMPLE_BLOGS}
        return DraftResult(engine.candidate_id, body, blog, body.post_type, dict(request.options or {}), tuple((key, name) for key, name, _url in SAMPLE_BLOGS), urls[blog], engine.work_status == legacy.REJECTED, False, False, True,
                           style_profile=self.style_profile)

    # ---- 저장한 초안(메모리에서만) — 서비스(`service/draft_store.py`)와 같은 기록·같은 검사·같은 한도를 쓴다 ----
    def _stamp(self):
        """예시 시각 — 시계를 읽지 않고 저장할 때마다 1분씩 흐른다(같은 입력은 늘 같은 결과)."""
        self.ticks += 1
        return f"{SAMPLE_DAY}T{9 + self.ticks // 60:02d}:{self.ticks % 60:02d}:00Z"

    def save_draft(self, request, progress, cancelled):
        import dataclasses
        from ...content import saved_draft as sd
        from ...errors import AppError
        from ...security import scan
        self.save_calls.append(request)
        _pause(self.delay, cancelled)
        if self.save_fail is not None:
            raise self.save_fail
        stamp = self._stamp()
        try:
            draft_id = request.draft_id or sd.make_draft_id(stamp, request.candidate_id, request.blog, request.title, request.body)
            base = sd.BaseDraft.build(**request.base) if request.base else None
            draft = sd.SavedDraft.build(draft_id=draft_id, revision=1, created_at=stamp, updated_at=stamp, title=request.title, body=request.body, core_keywords=request.core_keywords,
                                        sub_keywords=request.sub_keywords, tags=request.tags, category=request.category, summary=request.summary, candidate_id=request.candidate_id, topic=request.topic,
                                        blog=request.blog, post_type_choice=request.post_type_choice, post_type=request.post_type, options=request.options, base=base)
            found = scan.scan_fields(draft.text_fields()) + scan.scan_fields(draft.base_fields())        # 고친 칸과 만든 초안 칸 어디서든 — 서비스와 같다(D-368)
            if found:
                raise secret_failure(found)
            draft.to_text()
            previous = self.saved.get(draft_id)
            if previous is None and len(self.saved) >= sd.MAX_SAVED:
                raise AppError("DRAFT_LIMIT", {"이유": f"저장한 초안이 {sd.MAX_SAVED}편이에요"})
            if previous is not None and request.expected_revision is not None and previous.revision != request.expected_revision:
                raise AppError("STORE_CONFLICT", {"항목": "저장한 초안"})
            if previous is not None:
                final = dataclasses.replace(draft, revision=previous.revision + 1, created_at=previous.created_at)
                if dataclasses.replace(final, revision=previous.revision, updated_at=previous.updated_at) == previous:
                    final = previous
            elif request.expected_revision is not None:
                final = dataclasses.replace(draft, revision=request.expected_revision + 1)
            else:
                final = draft
        except AppError as error:
            raise save_failure(error) from None
        self.saved[draft_id] = final
        photos, problem = "none", ""
        if request.photos is not None:
            if self.photo_fail is not None:
                photos, problem = "failed", self.photo_fail
            else:
                had = draft_id in self.photo_files
                if request.photos.photos or had:
                    self.photo_files[draft_id] = request.photos
                    photos = "saved"
        return SavedOutcome(final.draft_id, final.revision, final.updated_at, photos, problem)

    def list_saved(self, progress, cancelled):
        from ...content import saved_draft as sd
        _pause(self.delay, cancelled)
        ordered = sorted(self.saved.values(), key=lambda item: (item.updated_at, item.draft_id), reverse=True)
        return SavedListing(tuple(SavedRow(item.draft_id, item.title, item.topic, item.blog, item.updated_at, sd.body_chars(item.body), item.revision) for item in ordered), ())

    def open_saved(self, draft_id, progress, cancelled):
        from ...errors import AppError
        _pause(self.delay, cancelled)
        draft = self.saved.get(draft_id)
        if draft is None:
            raise save_failure(AppError("CONTENT_NOT_FOUND", {"항목": "저장한 초안"}))
        found = bool(draft.candidate_id) and any(item.candidate_id == draft.candidate_id for item in self._source())
        candidate = "none" if not draft.candidate_id else ("found" if found else "missing")
        urls = {key: url for key, _name, url in SAMPLE_BLOGS}
        result = restored_result(draft, names=tuple((key, name) for key, name, _url in SAMPLE_BLOGS), blog_url=urls.get(draft.blog, ""), address="profile", sample=True, style_profile=self.style_profile)
        photos = self.photo_files.get(draft_id)
        return OpenedResult(result, draft.draft_id, draft.revision, draft.updated_at, candidate, False, draft.topic, draft.title, draft.body, draft.post_type_choice, photos, "ok" if photos is not None else "none",
                            draft_id in self.photo_trash)

    def delete_saved(self, draft_id, progress, cancelled):
        from ...errors import AppError
        _pause(self.delay, cancelled)
        if draft_id not in self.saved:
            raise save_failure(AppError("CONTENT_NOT_FOUND", {"항목": "저장한 초안"}))
        del self.saved[draft_id]
        photos = "none"
        if draft_id in self.photo_files:
            kept = self.photo_files.pop(draft_id)
            if kept.photos:                                                                # 사진이 0장인 사진 정보는 사본으로 옮기지 않는다 — 옮기면 앞서 둔 쓸모 있는 사본을 빈 것으로 덮는다(검증 S PS-5, 서비스도 같다)
                self.photo_trash[draft_id] = kept                                          # 완전히 지우지 않고 초안마다 한 벌뿐인 되돌릴 사본으로(확인 024 — 덮어쓴다)
                photos = "trash"
        return DeletedOutcome(draft_id, photos)

    def restore_photos(self, draft_id, progress, cancelled):
        import dataclasses
        from ...errors import AppError
        _pause(self.delay, cancelled)
        if draft_id not in self.photo_trash:
            raise photo_failure(AppError("CONTENT_NOT_FOUND", {"항목": "사진 정보"}))
        live = self.photo_files.get(draft_id)
        if live is not None and live.photos:                                               # 저장해 둔 사진 정보가 있으면 덮어쓰지 않는다 — 사진이 0장인 것은 지킬 것이 없어 덮어쓴다(서비스도 같다)
            raise photo_failure(AppError("CONTENT_INVALID", {"항목": "사진 정보 — " + PHOTO_EXISTS_REASON}))
        restored = self.photo_trash.pop(draft_id)
        if live is not None and live.next_number > restored.next_number:                   # 0장 파일이 쥐고 있던 사진 번호 예약이 사본의 것보다 크면 큰 쪽을 쓴다(서비스도 같다, 검증 S PS-14)
            restored = dataclasses.replace(restored, next_number=live.next_number)
        self.photo_files[draft_id] = restored
        return PhotosRestored(restored)

    def clear_photos_trash(self, draft_id, progress, cancelled):
        from ...errors import AppError
        _pause(self.delay, cancelled)
        if draft_id not in self.photo_trash:
            raise photo_failure(AppError("CONTENT_NOT_FOUND", {"항목": "사진 정보"}))
        del self.photo_trash[draft_id]
        return draft_id

    # ---- 미리보기 문서 저장(메모리에서만) — 서비스 `preview_doc` 과 같은 모양의 답을 돌려준다(실제 파일은 쓰지 않는다) ----
    def preview_document(self, request, progress, cancelled):
        _pause(self.delay, cancelled)
        self.preview_calls.append(request)
        if self.preview_fail is not None:
            raise self.preview_fail
        photos = tuple(getattr(request.photos, "photos", ()) or ()) if request.photos is not None else ()
        if self.preview_skip is not None:
            skipped = tuple(self.preview_skip)
        else:
            skipped = ()
        return PreviewSaved("초안-미리보기-예시.html", request.folder or "예시 폴더", max(0, len(photos) - len(skipped)), skipped, 1024)

    # ---- 크루 이미지 요청(메모리에서만) — 서비스와 같은 규격(`content/image_request.py`)을 쓴다 ----
    def create_image_request(self, request, progress, cancelled):
        from ...content import image_request as ir
        _pause(self.delay, cancelled)
        seq = len(self.image_requests) + 1
        moment = f"{SAMPLE_DAY}T{9 + self.ticks // 60:02d}:{self.ticks % 60:02d}:00+09:00"
        self.ticks += 1
        made = ir.build_request(request_id=f"rq-20261105-09{seq % 100:02d}00-{seq:04x}", draft_id=request.draft_id, title=request.title, summary=request.summary, headings=request.headings,
                                selected_headings=request.selected_headings, style_preset=request.preset or ir.DEFAULT_PRESET, tone=request.tone or ir.DEFAULT_TONE, blog=request.blog,
                                post_type=request.post_type, keywords=request.keywords, requested_at=moment)
        self.image_requests.append(made)
        self.image_states[made["request_id"]] = "queued"
        return ImageRequestStarted(made["request_id"], made, moment)

    def check_image_request(self, request_id, request, progress, cancelled):
        _pause(self.delay, cancelled)
        return ImageRequestCheck(request_id, self.image_states.get(request_id, "queued"), self.image_failures.get(request_id))

    def retry_image_request(self, request, progress, cancelled):
        """같은 초안·같은 값으로 새 요청(새 번호) — 서비스 `retry_request` 와 같은 규칙으로 앞 요청 dict 의 값을 옮긴다."""
        from ...content import image_request as ir
        _pause(self.delay, cancelled)
        seq = len(self.image_requests) + 1
        moment = f"{SAMPLE_DAY}T{9 + self.ticks // 60:02d}:{self.ticks % 60:02d}:00+09:00"
        self.ticks += 1
        chosen = [item["heading"] for item in request.get("slots", ()) if item.get("slot") != ir.THUMB_SLOT and item.get("heading")]
        made = ir.build_request(request_id=f"rq-20261105-09{seq % 100:02d}00-{seq:04x}", draft_id=request.get("draft_id", ""), title=request.get("title", ""), summary=request.get("summary", ""),
                                headings=tuple(request.get("headings", ())), selected_headings=tuple(chosen), style_preset=request.get("style_preset", ir.DEFAULT_PRESET),
                                tone=request.get("tone", ir.DEFAULT_TONE), blog=request.get("blog", ""), post_type=request.get("post_type", ""),
                                keywords=tuple(request.get("keywords", ())), requested_at=moment)
        self.image_requests.append(made)
        self.image_states[made["request_id"]] = "queued"
        return ImageRequestStarted(made["request_id"], made, moment)

    def import_image_request(self, request_id, request, progress, cancelled):
        _pause(self.delay, cancelled)
        if request_id in self.image_files:
            return ImageImport(tuple(self.image_files[request_id]))
        slots = request.get("slots", ()) if isinstance(request, dict) else ()
        files = tuple(ImportedImage(f"C:/example/{request_id}-{item['slot']}.png", item["slot"], item.get("heading", ""), f"시험 그림 {item['slot']}", item.get("aspect_ratio", ""), item.get("target_size", "")) for item in slots)
        return ImageImport(files)

    def restore_image_request(self, draft_id, progress, cancelled):
        _pause(self.delay, cancelled)
        for made in reversed(self.image_requests):
            if made.get("draft_id") == draft_id:
                return RestoredImageRequest(made, self.image_states.get(made["request_id"], "queued"))
        return None

    def switch_image_request_root(self, path, progress, cancelled):
        """`이 폴더로 바꾸기`(메모리에서만) — 고른 대체 폴더를 기억하고 그 경로를 돌려준다."""
        _pause(self.delay, cancelled)
        text = str(path or "")
        self.switched_roots.append(text)
        return text

    # ---- 사진 → 글감(메모리에서만) — 서비스와 같은 규격(`content/photo_draft.py`)을 쓴다 ----
    def create_photo_draft(self, request, progress, cancelled):
        from ...content import photo_draft as pd
        _pause(self.delay, cancelled)
        seq = len(self.photo_drafts) + 1
        moment = f"{SAMPLE_DAY}T{9 + self.ticks // 60:02d}:{self.ticks % 60:02d}:00+09:00"
        self.ticks += 1
        photos = [pd.build_photo(index, path, 100 + index, "a" * 64) for index, path in enumerate(request.photos)]
        refs = [pd.build_style_ref(ref_id, "말투 참고 글", f"{ref_id}의 본문이에요.") for ref_id in request.ref_ids]
        made = pd.build_request(request_id=f"pd-20261105-09{seq % 100:02d}00-{seq:04x}", title=request.title, memo=request.memo, photos=photos, style_references=refs, requested_at=moment)
        self.photo_drafts.append(made)
        self.photo_states[made["request_id"]] = "queued"
        return PhotoDraftStarted(made["request_id"], made, moment)

    def check_photo_draft(self, request_id, request, progress, cancelled):
        _pause(self.delay, cancelled)
        return PhotoDraftCheck(request_id, self.photo_states.get(request_id, "queued"))

    def import_photo_draft(self, request_id, request, progress, cancelled):
        _pause(self.delay, cancelled)
        if request_id in self.photo_imports:
            return self.photo_imports[request_id]
        photos = []
        for item in request.get("photos", ()) if isinstance(request, dict) else ():
            photos.append(ImportedPhotoDraftPhoto(f"C:/example/{item['photo_id']}.jpg", item["photo_id"], item["order"], item["order"], "도입", f"시험 사진 {item['order']} 설명", f"시험 사진 {item['order']}을 찍은 모습이에요"))
        lines = [f"{request.get('title', '')}에 대한 첫 문단이에요."]
        for item in request.get("photos", ()) if isinstance(request, dict) else ():
            lines.append(f"[이미지 {item['order']}]")
        return PhotoDraftImport(request.get("title", ""), "\n\n".join(lines), ("시험 확인 안내",), tuple(photos), ())

    def restore_photo_draft(self, progress, cancelled):
        _pause(self.delay, cancelled)
        for made in reversed(self.photo_drafts):
            if self.photo_states.get(made["request_id"], "queued") in ("queued", "in_progress", "completed"):
                return RestoredPhotoDraft(made, self.photo_states.get(made["request_id"], "queued"))
        return None

    def cancel_photo_draft(self, progress, cancelled):
        _pause(self.delay, cancelled)
        for made in self.photo_drafts:
            self.photo_states[made["request_id"]] = "cancelled"
        return "cancelled"

    # ---- 쇼츠로 보내기(메모리에서만) — 서비스와 같은 규격(`content/shorts_request.py`)을 쓴다 ----
    def create_shorts_request(self, request, progress, cancelled):
        from ...content import shorts_request as sr
        _pause(self.delay, cancelled)
        seq = len(self.shorts_requests) + 1
        moment = f"{SAMPLE_DAY}T{9 + self.ticks // 60:02d}:{self.ticks % 60:02d}:00+09:00"
        self.ticks += 1
        made = sr.build_request(request_id=f"vd-20261105-09{seq % 100:02d}00-{seq:04x}", title=request.title, body=request.body, materials=list(request.materials), requested_at=moment,
                                selected=getattr(request, "selected", None))
        self.shorts_requests.append(made)
        self.shorts_states[made["request_id"]] = "queued"
        self.shorts_pending = True
        return ShortsStarted(made["request_id"], made, moment)

    def check_shorts_request(self, request_id, request, progress, cancelled):
        _pause(self.delay, cancelled)
        return ShortsCheck(request_id, self.shorts_states.get(request_id, "queued"))

    def verify_shorts_output(self, request_id, request, progress, cancelled):
        _pause(self.delay, cancelled)
        if request_id in self.shorts_output_missing or self.shorts_states.get(request_id) != "completed":
            raise DraftFailure(T["shorts_output_missing"], code="CONTENT_INVALID", kind="invalid")
        if request_id in self.shorts_outputs:
            return self.shorts_outputs[request_id]
        return ShortsOutput(f"C:/example/{request_id}/out/short.mp4", 100, 38.4, "a" * 64)

    def restore_shorts_request(self, progress, cancelled):
        _pause(self.delay, cancelled)
        if not self.shorts_pending:
            return None
        for made in reversed(self.shorts_requests):
            state = self.shorts_states.get(made["request_id"], "queued")
            if state in ("queued", "in_progress", "completed", "failed", "timeout", "invalid"):
                return RestoredShorts(made, state)
        return None

    def clear_shorts_pending(self, progress, cancelled):
        _pause(self.delay, cancelled)
        self.shorts_pending = False
        return "cleared"


__all__ = ["DeletedOutcome", "DraftFailure", "DraftRequest", "DraftResult", "DraftTarget", "DraftsProvider", "FakeDraftsProvider", "ImageImport", "ImageRequestCheck", "ImageRequestSpec", "ImageRequestStarted", "ImportedImage", "ImportedPhotoDraftPhoto",
           "KINDS_OF_FAILURE", "OpenedResult", "PHOTO_EXISTS_REASON", "PhotoDraftCheck", "PhotoDraftImport", "PhotoDraftSpec", "PhotoDraftStarted", "PhotosRestored", "RestoredBody", "RestoredImageRequest", "RestoredPhotoDraft", "SaveRequest", "SavedListing", "SavedOutcome", "SavedRow",
           "RestoredShorts", "ShortsCheck", "ShortsOutput", "ShortsSpec", "ShortsStarted", "option_failure", "photo_failure", "restored_result", "review_health", "save_failure", "secret_failure"]
