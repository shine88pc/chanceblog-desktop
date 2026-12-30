"""실제 서비스 층(`service/`)을 화면의 서비스 인터페이스(`ui/core/services.py`)로 맞추는 얇은 어댑터 — **읽기 전용**이다(보관함을 만들거나 바꾸지 않고 네트워크·로그인을 쓰지 않는다).

화면은 서비스 층을 직접 부르지 않는다. 여기서는 후보 목록(`candidates list` 와 같은 함수)과 글 목록(작성·발행 완료 수)을 읽어 화면용 값(`Topic`·`BlogInfo`·`HomeData`)으로 바꾸기만 한다.
홈의 새 구역(UI-C1c)도 같은 원칙이다 — 주제 엔진의 우수 후보 읽기(`top_candidates`)와 글 목록을 **읽기만** 해서 `BoardData`(채널 A·B 추천 최대 5개·작성 중 초안 최대 5개)로 바꾼다. 구역마다 따로 읽고 따로 실패한다(한 구역의 실패가 홈 전체를 막지 않는다).
가져올 수 없는 값은 `None` 으로 두어 화면이 보이지 않게 한다(지어내지 않는다). 서비스 층의 오류(`AppError`)는 쉬운 문장 + 오류 코드(진단 정보용)의 `ServiceFailure` 로 바꾼다 —
입력한 글이나 비밀이 오류 문구에 들어가지 않는다(오류 문구는 오류 코드 표의 정해진 문장이다). 이 모듈은 PySide6 를 모른다.

**화면에 나갈 글을 자를 때는 가리기가 먼저, 자르기가 나중이다** — 키·토큰은 반쪽으로 잘리면 가림 규칙이 알아보지 못해 앞부분이 그대로 보인다.
그래서 이 모듈은 글을 직접 자르지 않고(후보의 제목·설명·키워드·이유는 값 그대로 넘기고 뷰모델이 `shown` 으로 가린 뒤 줄인다), 꼭 줄여야 하는 블로그 이름도 같은 `shown`(가리기→자르기)을 쓴다.
오류 문구의 값 자리(`「…」`)는 오류 층이 160자에서 자르기 때문에, 자르기 전에 이 모듈이 값을 먼저 가려서 넘긴다.
"""
from __future__ import annotations

import os
import time
from itertools import islice
from pathlib import Path

from ..content import candidates as cd
from ..content import status as st
from ..errors import AppError
from ..errors.render import render
from ..security.mask import mask
from ..service import candidates as candidate_service
from ..service import connections as connection_service
from ..service import draft_store as draft_store_service
from ..service import projects as project_service
from ..service import quota as quota_service
from ..service.context import make_context
from .core.app_state import shown
from .core.jobs import JobCancelled
from .core.services import (HOME_CHANNELS, HOME_LIMIT, INTERESTS, ON_DEMAND, TERMS_PENDING, BlogInfo, BoardData, ChannelRead, ConnectionsData, ConnectionsProvider, DraftRow, EntryInfo, FieldInfo,
                            HomeData, HomeProvider, ListRead, ProviderInfo, PurposeInfo, RecentRow, RecommendRow, SAVED_STAGE, ServiceFailure, Topic, UsageInfo)
from .core.text import T
from .core.timed import call_within

TREND = {"상승": "up", "보합": "flat", "하락": "down"}
ICONS = (("t_spark", "blue"), ("t_bolt", "orange"), ("t_laptop", "purple"), ("t_calc", "green"), ("t_box", "blue"), ("t_droplet", "green"))
BLOG_KEYS = {"naver_a": "A", "naver_b": "B"}
DONE_STATES = frozenset({st.APPROVED, st.READY_TO_COPY, st.COPY_COMPLETED, st.DRAFT_SAVED, st.COMMITTED, st.MERGE_PENDING, st.PUSHED, st.PUBLISHED, st.PUBLISHED_MANUAL})
STATUS = {cd.NEW: "new", cd.REVIEW: "new", cd.SELECTED: "selected", cd.HOLD: "hold"}
NAME_LIMIT = 30                                                                       # 블로그 이름이 오른쪽 패널에 보이는 최대 글자 수(가린 뒤에 줄인다)
WRITE_WORDED_CODES = frozenset({"FILE_WRITE_FAILED", "FILE_IN_USE"})                  # '저장하지 못했다·바꾸지 못했다' 로 말하는 오류 — 읽기만 하는 화면에서는 어색해 '읽지 못했다' 로 바꾼다(코드는 진단 정보에 그대로)
RECENT_TIMEOUT = 1.5                                                                  # 최근 발행: 글 하나를 읽는 데 기다리는 최대 시간(초) — 넘으면 그 글만 '발행일 확인 불가'(실제 읽기는 보통 수십 밀리초 — 합성 글 400개에서 다섯 편 0.2초)
RECENT_BUDGET = 4.0                                                                   # 최근 발행: 다섯 편을 읽는 데 쓰는 전체 시간(초) — 다 쓰면 남은 글은 읽지 않고 '발행일 확인 불가'(홈 전체를 오래 붙잡지 않는다)
CHANNEL_CODES = {key: name for name, key in BLOG_KEYS.items()}                        # 홈의 채널 A·B → 서비스(주제 엔진)의 채널 이름
STORE_REASONS = {"missing": "missing", "empty": "missing", "old_structure": "old"}   # 주제 엔진 보관함 상태 → 화면의 '읽을 보관함이 없다' 이유(없음·0바이트는 '없음', 옛 구조는 '옛 구조') — 그 밖의 상태(`ready`)는 읽는다
STAGE_OF = {st.DRAFT_GENERATED: "generated", st.REVIEW_REQUIRED: "review"}           # 작성 중 초안 = 승인 전(초안 생성됨·검토 필요) — 운영자 2026-11-06 확인 요청 004 의 답 홈 구성
ENGINE_WORDED = {"TOPIC_STORE_CORRUPT": "board_err_store", "CANDIDATE_INVALID": "board_err_store", "TOPIC_STORE_VERSION_UNSUPPORTED": "board_err_newer", "TOPIC_STORE_LOCKED": "board_err_locked",
                 "TOPIC_STORE_RECOVERY_PENDING": "board_err_pending", "TOPIC_FILE_INVALID": "board_err_profiles", "CONTENT_INVALID": "board_err_profiles"}      # 주제 엔진을 읽다 날 수 있는 오류 — 카탈로그 하실 일의 명령줄 글(`topics restore …`)은 꼬리로 나뉘어 카드에 안 나오지만(D-544), 이 코드들은 화면 전용 문장이 더 알맞아 따로 쓴다(코드는 진단 정보에 그대로)


def is_folder(path):
    """`--data-dir` 로 받은 경로가 이미 있는 폴더인가(읽기만 한다) — 파일이거나 없으면 아니다. 알 수 없는 경로(널 문자 등)도 아니다. 서비스 층(`Workspace.resolve`)과 같이 `~` 는 사용자 폴더로 푼다."""
    try:
        return Path(os.path.expanduser(str(path))).is_dir()
    except (OSError, ValueError):
        return False


def priority_label(score):
    """콘텐츠 작성 우선도(0~100) → 높음·보통·낮음. 값이 없으면 빈 글(지어내지 않는다)."""
    if score is None:
        return ""
    return "높음" if score >= 70 else "보통" if score >= 40 else "낮음"


def to_topic(candidate, index=0):
    blogs = tuple(key for name, key in BLOG_KEYS.items() if name in candidate.blogs)
    icon, tone = ICONS[index % len(ICONS)]                                          # 장식(분야를 모르므로 돌려 가며 쓴다)
    months = candidate.seasonality
    return Topic(
        id=candidate.candidate_id, title=candidate.topic, blogs=blogs, desc=candidate.reason or candidate.keyword, keywords=(candidate.keyword,) + tuple(candidate.sub_keywords)[:2],
        post_type=candidate.post_type, status=STATUS.get(candidate.status, "new"), priority=priority_label(candidate.priority),
        date=candidate.data_date or str(candidate.created_at)[:10], demand=candidate.search_demand, docs=candidate.related_blog_results, trend=TREND.get(candidate.trend),
        mobile=None if candidate.mobile_share is None else int(candidate.mobile_share), season=None if not months else "·".join(f"{month}월" for month in months),
        written=candidate.duplicate, icon=icon, tone=tone, reason=candidate.reason)


def failure_from(error):
    """서비스 층 오류 → 화면용 실패(쉬운 문장 + 오류 코드). 세부(detail)는 화면에 내지 않는다. 문구의 값 자리는 오류 층이 160자에서 자르기 **전에** 비밀 모양을 가린다(자르기가 먼저면 키가 반쪽이 되어 안 가려진다)."""
    if error.code in WRITE_WORDED_CODES:
        return ServiceFailure(T["data_unreadable"], code=error.code, retryable=True)
    shown_text = render(error.code, {name: mask(value) for name, value in error.slots.items()})
    return ServiceFailure(f"{shown_text.message} {shown_text.card_action}".strip(), code=error.code, retryable=True)             # 카드에는 명령줄 꼬리(`명령줄·개발자 안내:`)를 싣지 않는다(F028)


def engine_failure(error):
    """주제 엔진을 읽다 난 서비스 오류 → 화면용 실패(쉬운 문장 + 오류 코드). 위 표의 오류는 명령 없는 화면 문장으로, 나머지는 홈과 같은 `failure_from` 으로. 세부(detail)는 어느 쪽도 화면에 내지 않는다."""
    wording = ENGINE_WORDED.get(error.code)
    return ServiceFailure(T[wording], code=error.code, retryable=True) if wording else failure_from(error)


def interest_of(status):
    """엔진 후보의 관심도 상태(`rising`·`flat`·`falling`·`insufficient`) → 화면의 관심도. 방향을 말할 수 있는 셋만 그대로 두고 데이터 부족(그 밖의 값 포함)은 None 이다."""
    return status if status in INTERESTS else None


def draft_stage(statuses):
    """한 글의 플랫폼별 상태에서 '작성 중' 단계 — 검토 필요가 하나라도 있으면 `review`, 아니면 초안 생성됨이 있으면 `generated`, 승인 전 상태가 하나도 없으면 None."""
    found = {STAGE_OF[status] for status in statuses.values() if status in STAGE_OF}
    return "review" if "review" in found else "generated" if found else None


def newest_first(rows):
    """글 줄들을 마지막으로 고친 때가 늦은 것부터(같으면 번호가 큰 것부터) — 시각 글(UTC `…Z`)은 글자 순서가 시간 순서다."""
    return sorted(rows, key=lambda row: (str(row.updated_at), row.project_id), reverse=True)


class Counts(tuple):
    """(작성 완료 수, 발행 완료 수) — 두 값으로 풀어 쓸 수 있고, **같은 불러오기 안에서 읽은 글 목록**(`rows`)과 읽지 못한 오류(`error`)를 함께 들고 있어 홈의 작성 중 초안·최근 발행이 글 목록을 다시 읽지 않는다.
    글 목록을 읽지 못했으면 수는 (None, None) 이고 `rows` 는 None, 글 저장소가 아직 없으면 (0, 0) 이고 `rows` 는 빈 목록이다."""

    def __new__(cls, done, published, rows=None, error=None):
        found = super().__new__(cls, (done, published))
        found.rows, found.error = rows, error
        return found


class ServiceEngine:
    """주제 엔진을 **읽기만** 한다 — 서비스의 읽기 함수(우수 후보 `top_candidates`·채널 프로필 읽기)만 부른다(보관함·설정 파일을 만들거나 바꾸지 않고, 파일이 없으면 없는 채로 읽는다).
    서비스 모듈은 함수 안에서 가져온다(주제 엔진 코드를 이 화면이 처음 읽을 때까지 올리지 않는다). 시험은 같은 모양(`top`·`names`)의 가짜로 바꿔 끼운다."""

    def top(self, ctx):
        from ..service import topics as topic_service
        return topic_service.top_candidates(ctx)

    def names(self, ctx):
        """채널 프로필의 표시 이름 `{채널 이름: 이름}` — 설정 파일(`channel_profiles.json`)이 없으면 기본 프로필의 이름이다."""
        from ..service import topic_files
        return {profile.key: profile.display_name for profile in topic_files.load_profiles(topic_files.topic_paths(ctx.workspace)).value}


class ServiceHomeProvider(HomeProvider):
    sample = False

    def __init__(self, data_dir=None, *, context_factory=None, engine=None, show_project=None, recent_timeout=RECENT_TIMEOUT, recent_budget=RECENT_BUDGET, monotonic=None):
        self._data_dir, self._factory = data_dir, context_factory or make_context
        self._engine = engine or ServiceEngine()                                     # 주제 엔진을 읽는 곳(`top`·`names`) — 시험이 가짜를 끼운다
        self._show = show_project                                                    # 글 하나를 읽는 함수 `(ctx, 글 번호) → 글` — 없으면 서비스의 `show_project`(시험이 느린·실패하는 가짜를 끼운다)
        self._item_timeout, self._budget, self._monotonic = recent_timeout, recent_budget, monotonic or time.monotonic

    def connections_provider(self):
        """설정 화면의 짝 공급자(P4f) — 같은 데이터 폴더를 쓴다(홈과 같은 `--data-dir`). 읽기는 그대로 읽기뿐이고, 키 등록·삭제·상태·별칭·순서·시험은 사용자가 단추를 눌렀을 때만 불린다(`ui/keys_adapter.py` — 이 파일은 쓰는 호출이 없다)."""
        from .keys_adapter import ServiceKeysProvider
        return ServiceKeysProvider(self._data_dir, context_factory=self._factory)

    def update_status(self):
        """업데이트 상태 파일(`update/state.json`)의 마지막 확인 기록 — 읽기만 한다(파일을 만들거나 고치지 않는다). 파일이 없으면 빈 상태(`last_check` 없음), 못 읽거나 깨졌으면 None(설정 화면의 '버전·업데이트' 한눈 카드는 '확인 기록 없음'으로 보여 준다).
        스위치(`NET_UPDATE_CHECK`·`UPDATE_APPLY`)와 상관없이 읽는다 — 이 파일에는 버전·시각·결과 코드뿐이고 키·글·경로가 없다."""
        try:
            from ..update import state as update_state
            chosen = os.path.expanduser(str(self._data_dir)) if self._data_dir is not None else None
            return update_state.read_state(update_state.update_folder(chosen))
        except Exception:                    # noqa: BLE001 - 상태 파일이 없거나 깨졌거나 못 읽어도 카드는 그대로 보인다(확인 기록 없음)
            return None

    def onboarding_done(self):
        """첫 실행 연결 마법사를 이미 마쳤는가(결정 D-1204) — 데이터 폴더의 `onboarding.json` 만 읽는다(읽기뿐, 파일을 만들지 않는다).
        이 공급자(진짜 앱)에만 있는 메서드다 — 가짜 공급자에는 없어서 예시 화면·시험은 마법사를 저절로 열지 않는다. 파일이 없거나 틀리면 '아직 마치지 않음'(거짓)으로 읽고, 경로를 풀지 못하는 낯선 오류에서만 마친 것으로 본다(마법사가 앱 시작을 막지 않게)."""
        try:
            from ..service import onboarding as onboarding_state
            from ..service.context import Workspace
            chosen = os.path.expanduser(str(self._data_dir)) if self._data_dir is not None else None
            return onboarding_state.read_done(onboarding_state.state_path(Workspace.resolve(chosen)))
        except Exception:                    # noqa: BLE001 - 경로·파일을 읽지 못해도 앱은 그대로 열린다(마법사는 설정에서 다시 열 수 있다)
            return True

    def mark_onboarding_done(self):
        """첫 실행 연결 마법사를 마쳤다고 데이터 폴더의 `onboarding.json` 에 적는다(확인은 셸의 `마치기` 단추가 준다) → 적었으면 참. 쓰지 못하면 거짓(앱은 그대로)."""
        try:
            from ..service import onboarding as onboarding_state
            from ..service.context import Workspace
            chosen = os.path.expanduser(str(self._data_dir)) if self._data_dir is not None else None
            return onboarding_state.mark_done(onboarding_state.state_path(Workspace.resolve(chosen)), confirmed=True)
        except Exception:                    # noqa: BLE001 - 저장하지 못해도 앱을 막지 않는다 — 셸이 한 줄로 알린다
            return False

    def seeds_provider(self):
        """Seed 관리 화면의 짝 공급자 — 같은 데이터 폴더를 쓴다. 이 공급자의 쓰기(승인·바꾸기·저장·등록·불러오기)는 사용자가 눌렀을 때만 불린다(홈·설정 읽기는 그대로 읽기뿐)."""
        from .seeds_adapter import ServiceSeedsProvider
        return ServiceSeedsProvider(self._data_dir, context_factory=self._factory)

    def blogs_provider(self):
        """블로그 관리 화면(P4b)의 짝 공급자 — 같은 데이터 폴더를 쓴다. 이 공급자의 쓰기(저장·복제·삭제)는 사용자가 눌렀을 때만 불린다(홈·설정 읽기는 그대로 읽기뿐)."""
        from .blogs_adapter import ServiceBlogsProvider
        return ServiceBlogsProvider(self._data_dir, context_factory=self._factory)

    def backups_provider(self):
        """설정 화면의 백업·복원 카드(BACKUPUI)의 짝 공급자 — 같은 데이터 폴더를 쓴다. 읽기(목록)는 읽기뿐이고, 백업 만들기·복원은 사용자가 단추를 눌렀을 때만 불린다(`ui/backups_adapter.py` — 이 파일은 쓰는 호출이 없다)."""
        from .backups_adapter import ServiceBackupsProvider
        return ServiceBackupsProvider(self._data_dir, context_factory=self._factory)

    def references_provider(self):
        """'참고 글 보관함'(결정 D-490)의 짝 공급자 — 같은 데이터 폴더를 쓴다. 쓰기(올리기·저장·지우기)는 사용자가 단추를 눌렀을 때만 불린다(`ui/references_adapter.py` — 이 앱에서 보관함을 쓰는 유일한 어댑터)."""
        from .references_adapter import ServiceReferencesProvider
        return ServiceReferencesProvider(self._data_dir, context_factory=self._factory)

    def reference_links_provider(self):
        """'고정 레퍼런스 글감 링크'(결정 D-1191)의 짝 공급자 — 같은 데이터 폴더를 쓴다. 읽기(목록)는 읽기뿐이고, 더하기·고치기·지우기는 사용자가 단추를 눌렀을 때만 불린다(`ui/reference_links_adapter.py` — 이 앱에서 고정 레퍼런스를 쓰는 유일한 어댑터)."""
        from .reference_links_adapter import ServiceReferenceLinksProvider
        return ServiceReferenceLinksProvider(self._data_dir, context_factory=self._factory)

    def photos_provider(self):
        """'사진 정리'(사진 연동 2단계, 결정 D-499)의 짝 공급자 — 사진 파일을 **읽기만** 한다(`ui/photo_adapter.py` — 파일을 쓰거나 지우거나 복사하지 않는다. 사진 목록을 초안과 함께 저장·열기·지우기는 3단계(결정 D-501)에서 초안 어댑터 `ui/drafts_adapter.py` 가 하고 이 공급자는 그 일을 하지 않는다)."""
        from .photo_adapter import ServicePhotoProvider
        return ServicePhotoProvider()

    def ocr_provider(self):
        """글자 읽기(선택 기능, 결정 D-513)의 짝 공급자 — `LOCAL_OCR` 가 켜졌고 추가 도구가 설치돼 확인을 통과했을 때만 작업자 어댑터를 돌려주고 아니면 None(화면에 글자 읽기 칸이 붙지 않는다). 이 메서드는 하위 프로세스를 띄우지 않는다(어댑터는 첫 읽기 때 띄운다)."""
        from .ocr_provider import default_provider
        try:
            return default_provider()
        except Exception:                                                      # 무슨 일이 있어도 선택 기능이 앱 시작을 막지 않는다 — 글자 읽기 칸이 없는 앱으로 시작한다
            return None

    def candidates_provider(self):
        """주제 후보 화면(P4d)의 짝 공급자 — 같은 데이터 폴더를 쓴다. 이 공급자의 쓰기(후보 만들기)는 사용자가 확인창에서 `만들기` 를 눌렀을 때만 불린다(홈·설정 읽기는 그대로 읽기뿐)."""
        from .candidates_adapter import ServiceCandidatesProvider
        return ServiceCandidatesProvider(self._data_dir, context_factory=self._factory)

    def drafts_provider(self):
        """초안 작성 화면(P4e)의 짝 공급자 — 같은 데이터 폴더를 쓴다. **읽기뿐이다**(초안을 만들어도 아무것도 저장하지 않는다 — 복사는 화면 틀이 클립보드에 넣는다)."""
        from .drafts_adapter import ServiceDraftsProvider
        return ServiceDraftsProvider(self._data_dir, context_factory=self._factory)

    def posts_provider(self):
        """글 검토 화면(글 흐름 1a, 결정 D-620)의 짝 공급자 — 같은 데이터 폴더를 쓴다. 읽기(목록·글·파일)는 읽기뿐이고, 가져오기·검토 시작·승인·승인 취소는 사용자가 단추를 눌렀을 때만 불린다(`ui/posts_adapter.py` — 글 저장소 한 곳에만 쓰고 외부로는 쓰지 않는다)."""
        from .posts_adapter import ServicePostsProvider
        return ServicePostsProvider(self._data_dir, context_factory=self._factory)

    def pages_provider(self):
        """'GitHub 에 글 올리기'(Pages) 화면(UI1C-PAGES B1, 결정 D-924)의 짝 공급자 — 같은 데이터 폴더를 쓴다. 읽기(연결 정보·올릴 내용)는 하위 프로세스·접속이 없고, 연결·올리기·병합 확인·공개 확인 같은 쓰기는 사용자가 단추를 눌렀을 때만 불린다
        (`ui/pages_adapter.py` — 이 파일의 `AppState` 짝 얻기가 이 메서드를 부른다. 짝이 없으면 가짜가 쓰이므로 진짜 앱에서 짝이 붙는지를 시험이 본다)."""
        from .pages_adapter import ServicePagesProvider
        return ServicePagesProvider(self._data_dir, context_factory=self._factory)

    def blogger_provider(self):
        """설정의 Blogger 연결 구역·글 상세의 'Blogger 초안' 카드(UI1C-BLOGGER, 결정 D-940)의 짝 공급자 — 같은 데이터 폴더를 쓴다. 이 메서드는 어댑터 객체만 만든다(서비스도 접속 부품도 가져오지 않고 파일도 읽지 않는다 — 읽기·쓰기는 스위치가 열려 있고 사용자가 눌렀을 때만 시작한다, `ui/blogger_adapter.py`)."""
        from .blogger_adapter import ServiceBloggerProvider
        return ServiceBloggerProvider(self._data_dir, context_factory=self._factory)

    def telegram_provider(self):
        """설정 텔레그램 카드의 운영 구역(단계 1, 표시 전용)의 짝 공급자 — 같은 데이터 폴더를 쓴다. 이 메서드는 어댑터 객체만 만든다(파일도 접속도 시작하지 않는다 — 읽기는 구역을 그릴 때 한 번만, `ui/telegram_adapter.py`)."""
        from .telegram_adapter import ServiceTelegramProvider
        return ServiceTelegramProvider(self._data_dir, context_factory=self._factory)

    def blog_wizard_provider(self):
        """블로그 추가 단계(UXREG-B)의 짝 공급자 — 같은 데이터 폴더를 쓰고 기존 블로그·Blogger·키 공급자에 위임한다. 객체만 만든다(접속 부품·파일 읽기 0 — `ui/blog_wizard_adapter.py`)."""
        from .blog_wizard_adapter import ServiceWizardProvider
        return ServiceWizardProvider(self._data_dir, context_factory=self._factory)

    def assist_provider(self):
        """AI 글쓰기 길(결정 D-1100–D-1109)의 짝 공급자 — 초안 화면의 'AI 자동 보완' 카드와 글 고치기의 같은 카드가 쓴다. 같은 데이터 폴더를 쓴다. 이 메서드는 어댑터 객체만 만든다(어댑터 모듈이 요청서·점검표·설정 값 모듈을 가져오지만 접속 부품은 불러오지 않고 — `tests/test_ui_import_time.py` — 파일도 읽지 않는다.
        일은 모두 작업 스레드에서 사용자가 화면을 열거나 `보완하기`·`다시 점검` 같은 단추를 눌렀을 때만 시작한다, `ui/assist_adapter.py`).
        앱이 AI 를 직접 부르는 공급자는 소스 스위치 `AI_ASK_DIRECT` 가 켜졌을 때만 붙인다(기본 꺼짐, D-1202) — 꺼져 있으면 `available` 은 거짓이고 복사 길이다. 이 메서드는 스위치 값만 읽고 파일·접속을 시작하지 않는다(`AppState` 짝 얻기가 이 메서드를 부른다 — 짝이 없으면 가짜가 쓰인다)."""
        from .. import capabilities
        from .assist_adapter import ServiceAssistProvider
        assistant = None
        if capabilities.ai_ask_direct_enabled():
            from ..service.gemini_assist import GeminiAssistant
            assistant = GeminiAssistant(data_dir=self._data_dir, context_factory=self._factory)
        return ServiceAssistProvider(self._data_dir, context_factory=self._factory, assistant=assistant)

    def _projects(self, ctx):
        """(작성 완료 수, 발행 완료 수) — 집계할 수 없으면 (None, None). 글 저장소가 없으면 0 이다. 읽은 글 목록(`rows`)과 오류(`error`)도 들고 있다(`Counts`)."""
        try:
            rows = project_service.list_projects(ctx.reading_only())
        except AppError as error:
            return Counts(0, 0, []) if error.code == "CONTENT_NOT_FOUND" else Counts(None, None, None, error)
        done = sum(1 for row in rows if any(status in DONE_STATES for status in row.statuses.values()))
        published = sum(1 for row in rows if any(st.is_published(platform, status) for platform, status in row.statuses.items()))
        return Counts(done, published, rows)

    def _explicit_names(self, ctx):
        """네이버 프로필에 **사용자가 정한** 블로그 이름만 `{A·B: 이름}` — 정하지 않은(또는 가리면 비는) 블로그는 없다. 이름은 **비밀 모양을 가린 뒤에** `NAME_LIMIT` 자로 줄인다
        (`shown` — 가리기 → 자르기. 거꾸로 하면 이름에 든 키의 앞 20여 글자가 오른쪽 패널에 그대로 보인다)."""
        names = {}
        for key, raw in ctx.settings.naver_profile_dicts().items():
            label = BLOG_KEYS.get(key)
            if label and isinstance(raw, dict) and isinstance(raw.get("display_name"), str) and raw["display_name"].strip():
                found = shown(raw["display_name"], NAME_LIMIT)
                if found:                                                              # 가린 뒤 비면(눈에 안 보이는 글자뿐) 정하지 않은 것
                    names[label] = found
        return names

    def _names(self, ctx):
        """블로그 A·B 의 표시 이름 — 네이버 프로필에 정한 이름이 있으면 그것, 없으면 기본 이름. 설정 파일이 깨졌으면 숨기지 않고 오류(SETTINGS_INVALID)로 알린다."""
        return {"A": "블로그 A", "B": "블로그 B", **self._explicit_names(ctx)}

    # ---- 홈의 새 구역(UI-C1c) — 읽기만 하고, 구역마다 따로 실패한다 ----
    def _profile_names(self, ctx):
        """채널 프로필의 표시 이름 — 이름을 보이려고 한 번 더 읽을 뿐이라 못 읽어도(어떤 오류든) 그냥 비운다(그러면 이름은 서비스의 채널 이름이 된다)."""
        try:
            return self._engine.names(ctx)
        except Exception:                                                              # 이름 읽기가 추천 구역을 막지 않는다
            return {}

    def _channels(self, ctx):
        """채널 A·B 의 추천 구역 — 서비스의 우수 후보 읽기를 **한 번만** 부르고, 채널마다 서비스가 고른 앞줄을 `HOME_LIMIT` 개까지만 받는다(전부 읽어 자르지 않는다 — 많이 들어와도 앞의 다섯만 본다).
        다만 서비스의 `top_candidates` 자신이 안에서 후보 전체를 읽어 고른다(합성 후보 천 개에 1.4초 안팎 — 작업 스레드에서 돌아 화면은 안 막힌다. 서비스에 앞줄만 가볍게 읽는 함수가 생기면 빨라진다: 서비스 변경이라 `DEFERRED`).
        표시 이름은 **사용자가 네이버 프로필에 정한 이름 → 채널 프로필의 표시 이름 → 서비스의 채널 이름** 순서로 정한다(모두 가린 뒤에 줄인다). 읽지 못하면 두 채널이 같은 오류 구역이 되고 다른 구역은 그대로다."""
        explicit = self._explicit_names(ctx)
        try:
            result = self._engine.top(ctx)
        except JobCancelled:
            raise
        except AppError as error:
            return self._failed_channels(explicit, engine_failure(error))
        except Exception as error:                                                     # 보관함·파일을 못 읽은 이상한 오류 — 쉬운 문장 + 예외 이름(진단용)만, 내용·경로는 싣지 않는다
            return self._failed_channels(explicit, ServiceFailure(T["data_unreadable"], code=type(error).__name__, retryable=True))
        profile_names = self._profile_names(ctx)
        by_name = {item.channel: item for item in result.channels}
        reason = STORE_REASONS.get(result.store_state)
        channels = []
        for key in HOME_CHANNELS:
            code = CHANNEL_CODES[key]
            top = by_name.get(code)
            name = explicit.get(key) or shown(profile_names.get(code, ""), NAME_LIMIT) or (shown(top.name, NAME_LIMIT) if top is not None else "")
            enabled = None if top is None else top.enabled
            if reason is not None:
                channels.append(ChannelRead(key, name, enabled, "unavailable", reason))
                continue
            rows = () if top is None else tuple(RecommendRow(row.candidate.candidate_id, row.candidate.topic, row.candidate.scores.final, None, interest_of(row.candidate.trend_status))
                                                for row in islice(top.rows, HOME_LIMIT))
            channels.append(ChannelRead(key, name, enabled, "ok", "", rows, 0 if top is None else len(top.problems)))
        return tuple(channels)

    @staticmethod
    def _failed_channels(explicit, failure):
        return tuple(ChannelRead(key, explicit.get(key, ""), None, "failed", "", (), 0, failure) for key in HOME_CHANNELS)

    @staticmethod
    def _drafts(counts):
        """작성 중 초안 — 이미 읽은 글 목록(`counts`)에서 승인 전(초안 생성됨·검토 필요) 단계의 글을 고친 때가 늦은 순으로 최대 `HOME_LIMIT` 개. 글 목록을 못 읽었으면 이 구역만 오류다."""
        if counts.error is not None:
            return ListRead("failed", (), 0, failure_from(counts.error))
        rows = counts.rows or ()
        readable = [row for row in rows if not row.error]
        drafting = [item for item in ((row, draft_stage(row.statuses)) for row in newest_first(readable)) if item[1]]
        found = tuple(DraftRow(row.project_id, row.title, stage, str(row.updated_at)) for row, stage in islice(drafting, HOME_LIMIT))
        return ListRead("ok", found, len(rows) - len(readable), None, len(drafting))

    @staticmethod
    def _saved_drafts(ctx):
        """저장한 초안(초안 작성 화면의 `저장`, D-363) — 서비스의 목록 읽기(읽기만, 파일을 만들지 않는다)로 `(줄들, 전체 수)` 를 얻는다. 읽지 못하면 None — 이 구역은 글 목록의 결과 그대로이고 홈은 그대로다.
        줄은 고친 때가 늦은 것부터 많아야 `HOME_LIMIT` 개이고 전체 수는 줄로 다 보이지 않아도 센 저장한 초안 수다."""
        try:
            listing = draft_store_service.list_drafts(ctx)
        except AppError:
            return None
        rows = tuple(DraftRow(entry.draft_id, entry.title, SAVED_STAGE, entry.updated_at) for entry in islice(listing.entries, HOME_LIMIT))
        return rows, len(listing.entries)

    @staticmethod
    def _with_saved(legacy, saved):
        """작성 중 초안 구역 — 저장한 초안을 앞에, 옛 글 목록(`projects`)의 초안 생성됨·검토 필요 글을 뒤에 둔다(많아야 `HOME_LIMIT` 줄). 머리 개수는 둘의 전체 수의 합이라 옛 글이 없는 PC 에서는 저장한 초안 수와 같다.
        글 목록을 못 읽었으면(구역 오류) 저장한 초안이 하나라도 있을 때만 저장한 초안으로 구역을 채우고, 저장한 초안이 없으면 그 오류를 숨기지 않고 그대로 둔다."""
        rows, total = saved
        if legacy.state != "ok":
            return ListRead("ok", rows, 0, None, total) if rows else legacy
        merged = tuple(islice(rows + tuple(legacy.rows), HOME_LIMIT))
        return ListRead("ok", merged, legacy.skipped, None, total + (legacy.total if isinstance(legacy.total, int) else len(legacy.rows)))

    def _published_at(self, ctx, project_id, left):
        """글 하나의 발행한 때 — 글을 한 번 더 읽어(`show_project`) 발행된 플랫폼들의 `published_at` 중 가장 늦은 것. 제한 시간(`left` 초 안에서 `RECENT_TIMEOUT`) 안에 못 읽거나 읽다 실패하거나 값이 없으면 None('발행일 확인 불가').
        마지막으로 고친 때(`updated_at`)로 대신하지 않는다 — 고친 때는 발행한 때가 아니다."""
        show = self._show or project_service.show_project
        try:
            view = call_within(min(self._item_timeout, left), show, ctx.reading_only(), project_id)
        except JobCancelled:
            raise
        except Exception:                                                              # 시간 초과·읽기 실패·이상한 값 — 이 글만 날짜를 모르고 다른 글과 홈은 그대로다
            return None
        stamps = [variant.published_at for variant in view.variants if st.is_published(variant.platform, variant.status) and isinstance(variant.published_at, str) and variant.published_at]
        return max(stamps) if stamps else None

    def _recent(self, ctx, counts, cancelled):
        """최근 발행(**임시 방식** — 서비스 목록에 발행한 때가 없어 글마다 읽는다, 운영자 2026-11-06 확인 요청 004 의 답 6) — 이미 읽은 글 목록에서 발행한 글을 **고친 때가 늦은 순으로 최대 `HOME_LIMIT` 편만** 골라
        글마다 발행한 때를 읽고(`_published_at` — 글마다 시간 제한, 다섯 편 전체에도 시간 제한), 발행한 때가 늦은 순으로 놓는다(모르는 글은 뒤). 글 하나의 읽기 실패가 구역 전체를 막지 않는다.
        한계: 고르는 기준이 '고친 때' 라 오래전에 발행했지만 최근에 고친 글이 앞설 수 있다 — 서비스 목록에 발행한 때가 생기면 정확해진다(서비스 변경이라 `DEFERRED`)."""
        if counts.error is not None:
            return ListRead("failed", (), 0, failure_from(counts.error))
        rows = counts.rows or ()
        readable = [row for row in rows if not row.error]
        published = (row for row in newest_first(readable) if any(st.is_published(platform, status) for platform, status in row.statuses.items()))
        started, found = self._monotonic(), []
        for row in islice(published, HOME_LIMIT):
            if cancelled():
                raise JobCancelled()
            left = self._budget - (self._monotonic() - started)
            found.append(RecentRow(row.project_id, row.title, self._published_at(ctx, row.project_id, left) if left > 0 else None))
        found.sort(key=lambda item: item.published or "", reverse=True)                  # 발행한 때가 늦은 것부터, 모르는 것은 뒤(같으면 고친 때 순서 그대로 — 정렬은 순서를 지킨다)
        return ListRead("ok", tuple(found), len(rows) - len(readable))

    def _board(self, ctx, counts, cancelled):
        """홈의 새 구역들을 읽는다 — 구역마다 따로 읽고(`_channels`·`_drafts`·`_recent`) 취소는 구역 사이마다 본다."""
        channels = self._channels(ctx)
        if cancelled():
            raise JobCancelled()
        drafts = self._drafts(counts)
        saved = self._saved_drafts(ctx)
        if saved is not None:
            drafts = self._with_saved(drafts, saved)                                    # 저장한 초안을 읽었으면 앞에 둔다(못 읽었으면 글 목록의 결과 그대로)
        if cancelled():
            raise JobCancelled()
        recent = self._recent(ctx, counts, cancelled)
        if cancelled():                                                                # 다섯 편을 읽는 동안 취소했으면 결과를 내놓지 않는다
            raise JobCancelled()
        return BoardData(channels, drafts, recent, False)

    def load_home(self, progress, cancelled):
        if self._data_dir is not None and not is_folder(self._data_dir):                # 직접 정한 데이터 폴더가 없거나 파일이면 빈 화면이 아니라 쉬운 안내(기본 위치는 아직 없어도 빈 화면 — 처음 쓰는 PC)
            raise ServiceFailure(T["data_dir_missing"], code="DATA_DIR_NOT_FOUND", retryable=True)
        try:
            ctx = self._factory(data_dir=self._data_dir)
            result = candidate_service.list_candidates(ctx)
            if cancelled():                                                          # 단계 사이마다 취소를 본다(서비스 함수 하나가 도는 동안은 끊을 수 없다)
                raise JobCancelled()
            counts = self._projects(ctx)
            done, published = counts
            names = self._names(ctx)
        except AppError as error:
            raise failure_from(error) from None
        if cancelled():
            raise JobCancelled()
        topics = tuple(to_topic(row.candidate, index) for index, row in enumerate(row for row in result.rows if row.candidate.status != cd.REJECTED))
        blogs = tuple(BlogInfo(key, names[key], candidates=sum(1 for topic in topics if key in topic.blogs and topic.status != "hold")) for key in ("A", "B"))
        board = self._board(ctx, counts, cancelled)
        return HomeData(topics=topics, blogs=blogs, done=done, pub=published, sample=False, board=board)


LEDGER_SPANS = ("오늘", "이번 달")                                                      # 장부 제공자(NAVER API HUB)의 한도 줄 — 하루·한 달 시도 수(하루 줄 이름표는 장부가 주고 첫 값은 그 기본이다 — AI 보조는 '최근 24시간')
LIMIT_STOPS = ("blocked", "exhausted")                                                 # 서비스가 '한도에 실제로 닿아' 새 조회를 멈춘 때의 코드 — 서비스의 고정 멈춤 문구는 이때만 화면에 낸다(인증이 아직 확실하지 않은 처음 모습에는 내지 않는다)
SETTINGS_WORDED = {"CONNECTIONS_FILE_INVALID": "conn_file_invalid", "DATA_DIR_UNSAFE": "conn_dir_unsafe"}      # 설정 화면을 읽다 날 수 있는 오류 — 카탈로그 하실 일의 명령줄 글(`keys add`·`.bak` 이름)은 꼬리로 나뉘어 카드에 안 나오지만(D-544), 이 코드들은 화면 전용 문장이 더 알맞아 따로 쓴다(코드는 진단 정보에 그대로)


def settings_failure(error):
    """설정 화면을 읽다 난 서비스 오류 → 화면용 실패(쉬운 문장 + 오류 코드). 위 표의 오류는 명령 없는 화면 문장으로, 나머지는 홈과 같은 `failure_from` 으로. 세부(detail)는 어느 쪽도 화면에 내지 않는다."""
    wording = SETTINGS_WORDED.get(error.code)
    return ServiceFailure(T[wording], code=error.code, retryable=True) if wording else failure_from(error)


def usage_of(spec, view):
    """서비스의 사용량(`UsageView`) → 화면용 한도 줄. 사용량 기록을 못 읽었거나 믿을 수 없으면(`notice`·확인 불가 멈춤) 숫자를 싣지 않고 `readable=False` 로 알린다 — 깨진 파일을 절반으로 가정한 값은 실제 값이 아니다.
    장부 제공자는 시도(실패한 호출도 센다)와 콘솔 한도·한도 단계 안내·멈춤 문구를 함께 준다. 다른 제공자는 첫 항목의 한도 창을 요청 수로 보이고, 한도를 모르는 용도는 숫자가 없다(쉬는 중이면 다시 열리는 때만)."""
    if view is None:
        return None
    ledger = view.ledger
    closed = any(item.fail_closed for item in spec.providers)
    if ledger is not None:
        if view.notice or ledger.stop_code == "unverifiable":
            return UsageInfo(readable=False, fail_closed=closed, stop_cause=ledger.stop_cause)
        stop_text = ledger.stop_text if ledger.stop_code in LIMIT_STOPS else ""            # 고정 문구('…사용할 수 없습니다')는 한도에 실제로 닿았을 때만 — 처음 상태(인증 확인 전)에는 고장 난 것처럼 읽힌다
        spans = ((ledger.day_span, ledger.day_attempts, ledger.day_limit),) + (((LEDGER_SPANS[1], ledger.month_attempts, ledger.month_limit),) if ledger.month_limit is not None else ())       # 하루 줄 이름표는 장부가 준다('오늘' 또는 AI 보조의 '최근 24시간'). 월 창이 없는 제공자는 이번 달 줄을 싣지 않는다 — 없는 값을 0 이나 '확인할 수 없어요' 로 그리지 않게
        return UsageInfo(spans, True, ledger.console_limit or 0,
                         "" if ledger.stopped else ledger.stage_text, stop_text, ledger.stop_cause, view.resume_text if view.blocked else "", True, closed)       # 멈춘 때는 사유 한 줄(단계 안내가 곧 사유일 수 있다)
    if not view.entries:                                                                 # 키 항목이 없으면 셀 것도 없다(기록 파일이 깨졌어도 말할 것이 없다)
        return None
    if view.notice:
        return UsageInfo(readable=False, fail_closed=closed)
    first = view.rows[0].entry if view.rows else None
    rows = tuple((row.span, row.used, row.limit) for row in view.rows if row.entry == first and row.limit > 0)             # 첫 항목의 한도 창만 — 항목마다 같은 줄이 되풀이되지 않게
    resume = view.resume_text if view.blocked else ""
    return UsageInfo(rows, resume_text=resume) if rows or resume else None


class ServiceConnectionsProvider(ConnectionsProvider):
    """설정 화면(연결 관리)의 실제 공급자 — 서비스 층(`service/connections.py`·`quota.py`)을 **읽기만** 한다(파일을 만들거나 바꾸지 않고 네트워크·로그인을 쓰지 않는다).

    **키 값을 꺼내지 않는다** — 보관소(윈도 자격 증명 관리자)에는 '이 항목의 키가 있나' 만 묻고(`secret_present` → `exists`), `keystore.get` 도 부르지 않는다(키의 끝 4자 같은 일부 글자를 만들던 길은 PCSEC1 H2 에서 없앴다). 항목 이름·상태·사용량 숫자만 화면 값(`PurposeInfo`)이 된다.
    보관소 읽기는 작업 스레드에서 돈다(홈 불러오기처럼). 보관소를 못 열면 키가 있는지만 모르는 채로('연결 확인 필요') 나머지를 보이고(`partial`), 연결 설정 파일이 깨졌으면 숨기지 않고 오류로 알린다(`CONNECTIONS_FILE_INVALID` — 쉬운 문장 + 진단 정보의 코드)."""
    sample = False

    def __init__(self, data_dir=None, *, context_factory=None, registry=None, keystore=None):
        self._data_dir, self._factory = data_dir, context_factory or make_context
        self._registry = registry                                                     # 시험이 호출 코드가 있는 용도가 든 가짜 레지스트리를 끼운다(`None` 이면 실제 서비스 표)
        self._keystore = keystore                                                     # 시험이 가짜 보관소를 끼운다(`None` 이면 컨텍스트의 보관소)

    def _can_test(self, spec):
        """연결 시험을 할 수 있는 용도인가 — 읽기 전용 공급자는 늘 거짓이다(쓰는 공급자가 이 자리를 채운다: `ui/keys_adapter.py`)."""
        return False

    def _open_keystore(self, ctx, partial):
        if self._keystore is not None:
            return self._keystore
        try:
            return ctx.get_keystore()
        except AppError:                                                              # 보관소를 못 열어도 나머지는 보인다 — 키가 있는지만 모른다
            partial.append("keystore")
            return None

    def load_connections(self, progress, cancelled):
        if self._data_dir is not None and not is_folder(self._data_dir):               # 직접 정한 데이터 폴더가 없거나 파일이면 빈 화면이 아니라 쉬운 안내(홈과 같다)
            raise ServiceFailure(T["data_dir_missing"], code="DATA_DIR_NOT_FOUND", retryable=True)
        registry = self._registry or connection_service.PURPOSES
        partial, infos = [], []
        try:
            ctx = self._factory(data_dir=self._data_dir)
            data = connection_service.load(ctx, registry)
            if cancelled():
                raise JobCancelled()
            store = self._open_keystore(ctx, partial)
            guard = quota_service.QuotaGuard(ctx, registry=registry)
            try:
                usages = {view.purpose: view for view in guard.usage()}
            except AppError:                                                          # 사용량 기록만 못 읽었다 — 나머지는 그대로 보인다
                usages = {}
                partial.append("usage")
            for key in connection_service.listed_purposes(data, registry):             # 옛 용도는 항목이 남아 있을 때만
                if cancelled():
                    raise JobCancelled()
                spec = registry[key]
                entries = []
                for entry in data.of_purpose(key):
                    found = connection_service.secret_present(ctx, entry, store)        # True·False, 못 물었으면 None — 값은 꺼내지 않는다
                    if found is None and store is not None and "keystore" not in partial:
                        partial.append("keystore")
                    entries.append(EntryInfo(entry.name, entry.state, found, entry.entry_id, entry.provider, entry.last_ok_at, entry.check_result, entry.order, entry.created_at, entry.checked_at))        # 행동의 대상·표시용 값뿐(비밀 칸에서 만든 값 없음 — 등록·시험 시각은 메타데이터 그대로다)
                accepts = connection_service.accepts_input(spec)                         # 이 빌드가 새 키 입력을 받는 용도인가(Blogger 는 꺼져 있다 — 입력 칸·단추가 없다)
                status = guard.purpose_status(key, keystore=store) if accepts and not spec.legacy_to else ""
                providers = tuple(ProviderInfo(item.key, item.label, spec.entry_cap(item.key), item.second_key_needs_terms) for item in spec.providers) if accepts else ()
                fields = tuple(FieldInfo(item.name, item.label, item.min_len, item.secret, item.example) for item in spec.entered_fields()) if accepts else ()          # 비밀 여부·모양 안내도 함께(INPUTS-1) — 값은 없다
                infos.append(PurposeInfo(key, spec.label, connection_service.is_implemented(spec), accepts, spec.max_entries, spec.providers[0].rotation, bool(spec.legacy_to), status, tuple(entries),
                                         usage_of(spec, usages.get(key)), key in ON_DEMAND, providers, fields, self._can_test(spec), "terms" if key in TERMS_PENDING else "",
                                         tuple(connection_service.BLOGGER_SLOT_NAMES) if (key == connection_service.BLOGGER_PURPOSE and accepts) else ()))
        except AppError as error:
            raise settings_failure(error) from None
        if cancelled():
            raise JobCancelled()
        if "usage" not in partial and any(info.usage is not None and not info.usage.readable for info in infos):      # 사용량 기록을 못 읽은 용도가 있다 — 그 줄은 숫자 대신 '확인할 수 없어요' 이고 화면 위에 안내가 붙는다
            partial.append("usage")
        auto = connection_service.auto_check_candidates(data, now=ctx.now(), registry=registry, keystore=store) if store is not None else ()
        auto_check = tuple((entry.purpose, entry.entry_id) for entry in auto if self._can_test(registry[entry.purpose]))      # 앱을 열 때 자동으로 시험해 볼 후보 — 읽기만 해서 고른다
        return ConnectionsData(purposes=tuple(infos), sample=False, partial=tuple(partial), store_ready=store is not None, fake_store=bool(getattr(store, "is_fake", False)), auto_check=auto_check)
