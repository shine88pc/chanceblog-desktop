"""화면 상태와 뷰모델 — 순수 파이썬(화면 도구를 모른다). Qt 화면은 여기서 만든 값(딕셔너리)을 그리기만 한다: 목록을 거르거나 문구를 만들거나 어떤 상태인지 정하는 일은 여기서 한다.

계층: View(`ui/qt/`) → AppState(이 파일: 뷰모델·화면 동작) → HomeProvider(`services.py`: 가짜 서비스 또는 실제 서비스 어댑터) / JobRunner(`jobs.py`: 작업 스레드).
화면 상태 여섯: loading · normal · empty · error · partial · offline. 영문 값(상태·추세 코드)과 내부 번호는 뷰모델의 **글**에 없다 — 오류 코드는 `diagnostic_text` 에만(`id` 같은 열쇠는 눌렀을 때 서랍에 넘기는 값이지 글이 아니다).
홈(UI-C1d, D-201)은 KPI 넷·Naver A 추천·Naver B 추천·작성 중 초안·최근 발행·연결 요약을 그린다(`board_view.py` 가 만든 `board`) — 옛 요약 카드·추천 목록(칩·선택)·오른쪽 패널(내 블로그 현황·빠른 작업·활용 팁)은 없어졌고 그 값을 만들던 코드도 지웠다.
"""
from __future__ import annotations

import datetime
import re
import sys

from . import board_view as bv
from . import channel_names
from . import diagnostics as dg
from . import open_state
from . import open_url
from . import settings_view as sv
from . import updates
from . import write_flow
from .assist_fake import FakeAssistProvider
from .assist_view import AssistBoard, DraftHost, PostHost
from .backup_view import BackupController
from .blogger_fake import FakeBloggerProvider
from .blogger_view import BloggerController
from .blogs import FakeBlogsProvider
from .blog_import import BlogImportController
from .blog_wizard_fake import FakeWizardProvider
from .blogs_view import BlogsController
from .candidates import FakeCandidatesProvider
from .candidates_view import CandidatesController
from .drafts import FakeDraftsProvider
from .drafts_view import DraftsController
from .flow_view import FlowGuide
from .telegram_fake import FakeTelegramProvider
from .telegram_view import TelegramController
from .seeds import FakeSeedsProvider
from .seeds_view import SeedsController
from .jobs import JobFailure, JobRunner
from .keys_view import KeysController
from . import nav_root
from .notify import ToastPolicy
from .photo_ocr_panel import OcrPanel
from .photo_ocr_view import OcrBoard
from .pages_fake import FakePagesProvider
from .pages_view import PagesController
from .photo_view import FakePhotoProvider
from .post_fake import FakePostsProvider
from .post_history_view import HistoryController
from .posts import PLATFORMS
from .posts_view import PostsController
from .services import GROUP_ORDER, FakeConnectionsProvider, FakeHomeProvider
from .text import NO_DATA, T, display_text, fmt_demand, fmt_docs

# 화면 열쇠 — 열 수 있는 화면은 모두 여기 있고 `screens.SCREEN_BUILDERS` 에 만드는 함수가 있다(시험이 같은 열쇠인지 지킨다). 메뉴 구조를 바꾸어도 화면 열쇠·기능·라우트는 그대로다.
SCREENS = ("home", "topics", "drafts", "posts", "history", "seed", "blogs", "settings")
# 일상 메뉴 — 사이드바에 보이는 메뉴 넷(메뉴 열쇠, 이름 문구 열쇠, 아이콘).
# 의도적 갱신(Track A P2, D-1186): 화면 여덟을 메뉴 여덟으로 두던 것을 일상 메뉴 넷(오늘 할 일·글쓰기·발행 기록·설정)으로 압축했다 — 홈·주제 후보·글 검토는 `오늘 할 일` 의 탭, 관심 주제(Seed)·블로그 관리는 `설정` 의 `고급` 탭에서 연다. 화면 열쇠(`SCREENS`·`SCREEN_BUILDERS`)는 그대로다.
NAV = (("today", "nav_today", "home"), ("write", "nav_write", "draft"), ("history", "nav_history", "calendar_check"), ("settings", "nav_settings", "settings"))
# 묶음(일상 작업 / 시스템) — (묶음 열쇠, 이름 문구 열쇠, 그 묶음의 실제 메뉴 열쇠들). **묶음 이름은 그 묶음에 실제 메뉴가 있을 때만 보인다**(`nav_groups`).
NAV_GROUPS = (("core", "nav_group_core", ("today", "write", "history")), ("system", "nav_group_system", ("settings",)))
# 메뉴 열쇠 → 그 메뉴가 여는 화면 열쇠들(맨 앞이 그 메뉴의 첫 화면). 오늘 할 일=홈·주제 후보·글 검토, 설정=설정·관심 주제(Seed)·블로그 관리
MENU_SCREENS = {"today": ("home", "topics", "posts"), "write": ("drafts",), "history": ("history",), "settings": ("settings", "seed", "blogs")}
# 화면 열쇠 → 그 화면이 속한 메뉴 열쇠(사이드바의 눌림 표시·메뉴 이동이 쓴다)
SCREEN_MENU = {screen: menu for menu, screens in MENU_SCREENS.items() for screen in screens}
# 같은 메뉴 안의 단계 탭 — 메뉴 열쇠 → (화면 열쇠(탭 열쇠와 같다), 이름 문구 열쇠) 나열. 화면 열쇠를 그대로 탭 열쇠로 쓴다(라우트 변경 없음)
MENU_TABS = {"today": (("home", "nav_home"), ("topics", "nav_topics"), ("posts", "nav_posts"))}
# 설정 탭 — 기본(연결 관리·백업·정보) | 고급(관심 주제 관리·블로그 관리 화면으로 가는 길). 고급 탭에서 여는 화면은 seed·blogs 다
SETTINGS_TABS = (("basic", "nav_settings_basic"), ("advanced", "nav_settings_advanced"))
# '다음 단계' 목록 — 아직 만들지 않은 화면의 **이름만**(열 수 없다: 메뉴·화면 이동·단추가 없다). 화면이 완성되면 여기서 빼고 NAV 에 더한다. (열쇠, 이름 문구 열쇠, 아이콘)
# 의도적 갱신(P4e, D-282): 초안 작성이 실제 메뉴가 되어 발행 기록만 남는다. 글 검토(글 흐름 1a, D-620)도 실제 메뉴가 됐고 발행 기록은 1b 에서 승격한다.
NEXT_STEPS = ()                                                                 # 의도적 갱신(글 흐름 1b, D-651): 발행 기록이 실제 메뉴가 되어 목록이 비었다 — 다음 단계 상자는 그려지지 않는다(사이드바는 목록이 비면 상자를 만들지 않는다)
LIST_STATES = ("loading", "normal", "empty", "error", "partial", "offline")


def nav_groups():
    """보이는 메뉴 묶음 — 실제 메뉴가 하나라도 있는 묶음만 `[(묶음 열쇠, 이름 문구 열쇠, [(메뉴 열쇠, 이름 문구 열쇠, 아이콘), …]), …]`. 비어 있는 묶음은 이름도 보이지 않는다."""
    items = {item[0]: item for item in NAV}
    return [(key, label, [items[menu] for menu in menus]) for key, label, menus in NAV_GROUPS if menus]


def screen_for(key):
    """메뉴 열쇠(오늘 할 일·글쓰기·발행 기록·설정)를 그 메뉴의 첫 화면 열쇠로 바꾼다 — 화면 열쇠와 모르는 열쇠는 그대로 돌려준다(탭·링크는 화면 열쇠로 바로 부른다)."""
    return MENU_SCREENS[key][0] if key in MENU_SCREENS else key


def menu_for_screen(screen):
    """그 화면이 속한 메뉴 열쇠(모르면 None) — 사이드바의 눌림 표시와 메뉴 이동이 쓴다."""
    return SCREEN_MENU.get(screen)


def tabs_for(page, settings_tab="basic"):
    """그 화면 위에 보일 탭 줄 → `{"tabs": [(탭 열쇠, 이름 문구 열쇠), …], "current": 지금 탭 열쇠, "a11y": 읽기용 이름 문구 열쇠}`, 탭이 없는 화면은 None.
    오늘 할 일은 화면 셋(홈·주제 후보·글 검토)이 탭이고, 설정 화면은 `기본`·`고급` 두 탭이다(고급 탭이 관심 주제=seed·블로그 관리=blogs 화면으로 가는 길을 보여 준다).
    관심 주제·블로그 관리 화면 자체에는 탭 줄이 없다 — 그 화면들의 레이아웃(작은 노트북에서 창 안에 딱 맞게)을 그대로 두기 위해서다. 설정 단추를 누르면 설정 화면으로 돌아온다."""
    if page == "settings":
        current = settings_tab if settings_tab in dict(SETTINGS_TABS) else "basic"
        return {"tabs": list(SETTINGS_TABS), "current": current, "a11y": "settings_tabs_a11y"}
    tabs = MENU_TABS.get(SCREEN_MENU.get(page, ""))
    if tabs:
        return {"tabs": list(tabs), "current": page, "a11y": "menu_tabs_a11y"}
    return None
LOAD_KEY = "home-load"
CONN_KEY = "settings-load"                                           # 설정 화면(연결 관리)을 읽는 작업의 이름 — 홈 불러오기와 따로 돈다
CONN_AUTO_KEY = "settings-auto-check"                                # 앱을 열 때 만료된 연결을 자동으로 시험하는 작업의 이름 — 한 번만 돈다
BLOG_NAMES = {"A": "블로그 A", "B": "블로그 B"}
TREND_ICON = {"up": "trend_up", "flat": "trend_flat", "down": "trend_down"}
# 오류 한 줄에서 지울 경로의 시작 모양 넷 — ① 드라이브 경로(`C:\`·`C:/`; 앞이 영숫자면 `https:/` 같은 주소의 한 조각이라 아니다) ② 네트워크 경로(`\\서버\공유`)
# ③ 유닉스식·사용자 폴더 경로(`/home/…`·`경로:/home/…`·`//서버/…`·`~/…`; 앞이 낱말 글자·`./\~<>-` 이면 날짜(`11/04`)·`a/b`·닫는 태그(`</p>`)지 경로가 아니고, `//` 앞이 `:` 이면 주소(`https://…`)다) ④ `file:///home/…`(유닉스식 파일 주소 — 주소 머리 `file://`(대소문자 무관) 바로 뒤의 세 번째 `/` 가 경로의 시작이다; 윈도 `file:///C:/…` 는 ① 이 이미 잡는다)
_PATH_START = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]|\\\\|(?<![\w.:/\\~<>-])//|(?<![\w./\\~<>-])(?:~[\\/]|/(?=[\w.~-]))|(?<=(?<![A-Za-z0-9])(?i:file)://)/(?=[\w.~-])")
_LINE_BREAKS = "\r\n\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"                      # `str.splitlines()` 가 줄을 가르는 글자 — 경로 안에는 있을 수 없다
_PATH_END = {quote: re.compile((re.escape(quote) + "(?![A-Za-z0-9])|" if quote else "") + "[" + _LINE_BREAKS + "]") for quote in ("", "'", '"', "`")}     # 따옴표 뒤가 영숫자면(`O'Brien`) 닫는 따옴표가 아니다


def shown(value, limit=300):
    """화면에 나가는 외부 글(후보 제목·설명·키워드 …)에서 비밀 모양을 가리고 한 줄로 줄인다 — 명령줄 출력과 같은 규칙(`security/mask.py`)."""
    return display_text(value, limit)


def clean_failure(failure):
    """실패의 문장·코드에서 비밀 모양을 가리고 길이를 줄인 사본 — 어떤 값이 와도 예외를 내지 않는다."""
    return JobFailure(display_text(getattr(failure, "user_message", "") or T["job_failed"], 200), code=display_text(getattr(failure, "code", "") or "", 80),
                      retryable=bool(getattr(failure, "retryable", True)))


def diagnostic_text(failure, when=None):
    """오류 상태의 '진단 정보'(기본 화면에는 안 보이고 펼칠 때만) — 오류 코드와 시각뿐이다. 입력한 글·키는 담지 않고 비밀 모양은 가린다."""
    stamp = (when or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    code = display_text(getattr(failure, "code", "") or "UNKNOWN", 80)
    return f"{T['diag_code']}: {code}\n{T['diag_when']}: {stamp}"


def erase_paths(text):
    """글 속 절대 경로를 `(경로)` 로 바꾼다(드라이브·네트워크·유닉스식·`~` 경로). **경로에는 공백이 들어 있을 수 있어**(사용자 이름 `Jane Doe` 나 `Program Files` 폴더처럼) 공백에서 끊으면 이름 조각(`Doe`)이 남는다 —
    따옴표로 연 경로는 짝이 되는 따옴표 앞까지, 아니면 그 줄 끝까지 지운다(어디서 끝나는지 알 수 없을 때는 더 많이 지우는 쪽이 안전하다). 같은 글에 경로가 여럿이어도 한 번 훑는다(글 길이에 선형)."""
    pieces, pos = [], 0
    while True:
        found = _PATH_START.search(text, pos)
        if found is None:
            break
        start = found.start()
        quote = text[start - 1] if start and text[start - 1] in "'\"`" else ""
        end = _PATH_END[quote].search(text, found.end())
        pieces += [text[pos:start], "(경로)"]
        pos = end.start() if end else len(text)
    pieces.append(text[pos:])
    return "".join(pieces)


def unexpected_line(kind, value):
    """처리하지 못한 예외 하나를 표준 오류에 남길 **한 줄**로 — 예외 이름 + 비밀 모양을 가리고 경로를 지운 짧은 글. 추적(traceback)은 내지 않는다(경로·값이 들어 있다). 어떤 값이 와도 예외를 내지 않는다."""
    name = getattr(kind, "__name__", "") or "Exception"
    try:
        from ...security.mask import _strip_invisible                                  # 경로 시작을 보이지 않는 글자로 쪼개 지우기를 피하는 것을 막는다(`C:\u200b\Users\…`)
        text = str(value)
        for separator in _LINE_BREAKS:                                            # 줄을 가르는 글자는 경로가 끝나는 곳 — 보이지 않는 글자 지우기(이 중 일부도 지운다)보다 먼저 줄바꿈 하나로 통일한다
            text = text.replace(separator, "\n")
        detail = shown(erase_paths(_strip_invisible(text)), 120)                              # 경로를 지운 뒤 가리고(→) 줄인다 — 가리기가 자르기보다 먼저(줄 끝까지 지우므로 줄바꿈이 한 칸으로 합쳐지기 전에 지운다)
    except Exception:
        detail = ""
    return f"{T['unexpected_line']} ({name})" + (f": {detail}" if detail else "")


def report_unexpected(kind, value, stream=None):
    """처리하지 못한 예외를 `unexpected_line` 한 줄로 표준 오류에 남긴다(조용한 실패 금지 — 원인이 어디에도 안 남지 않게). 남겼으면 True. 표준 오류를 쓸 수 없어도 예외를 내지 않는다(이 함수는 오류를 처리하는 중에 불린다).
    **표준 오류가 없는 실행**(`pythonw`·창 없는 exe — `sys.stderr` 가 None)에서는 표준 오류에 남길 곳이 없어 False 를 돌려준다(`print(file=None)` 은 표준 출력으로 가므로 그대로 두면 아무것도 안 남았는데 True 가 된다) — 대신 **작은 오류 기록 파일**(`security/errorlog.py` — 화면 진입점이 켰을 때만,
    오류 이름과 코드 위치뿐, AP14·D-488)에 한 줄이 남는다. 그 파일을 쓰지 못해도 이 함수의 한 줄 출력과 앱은 그대로다."""
    try:
        from ...security import errorlog                                                   # 늦게 — 오류를 처리하는 중에만 필요하다. 표준 오류가 없어도 파일에는 남긴다
        errorlog.record_exception("slot", kind, value)
    except Exception:                                                                       # 기록이 안 돼도 아래 한 줄 출력과 앱은 그대로다(이 함수는 오류를 처리하는 중에 불린다)
        pass
    target = stream if stream is not None else sys.stderr
    if target is None:
        return False
    try:
        print(unexpected_line(kind, value), file=target)
        return True
    except Exception:
        return False


def trend_vm(topic):
    if topic.trend not in TREND_ICON:
        return {"key": "none", "label": NO_DATA, "icon": None}
    return {"key": topic.trend, "label": T["trend_" + topic.trend], "icon": TREND_ICON[topic.trend]}


class AppState:
    def __init__(self, provider=None, *, runner=None, connections=None, version=None, blogs=None, seeds=None, candidates=None, drafts=None, backups=None, photos=None, ocr=None, posts=None, pages=None, blogger=None, blog_wizard=None, assist=None, telegram=None):
        self.provider = provider or FakeHomeProvider()
        self.runner = runner or JobRunner()
        self.version = version                                       # 앱이 이미 읽어 둔 버전(`VersionInfo`) — 설정 화면의 '정보' 묶음이 보인다. 이 순수 상태는 파일을 읽지 않는다(못 받으면 '개발 버전')
        self.toasts = ToastPolicy()
        self.page = "home"
        self.write_step = 1                                           # 글쓰기 화면의 단일 스텝 단계(① 주제·레퍼런스 → ② 초안 작성 → ③ 검토·수정 → ④ 발행) — 같은 화면 안에서만 바뀐다
        self.write_saved_open = False                                 # ① 단계에서 ‘저장한 초안에서 이어서’ 목록을 펼쳤나(기억만 한다)
        self.settings_tab = "basic"                                   # 설정 화면의 탭(기본·고급) — 화면을 옮길 때마다 기본으로 돌아온다. 관심 주제(seed)·블로그 관리(blogs) 화면은 늘 고급 탭이다
        self.resume = None                                           # 글 검토를 떠날 때 열려 있던 글(`nav_root.ResumePost`) — 돌아오면 목록부터 보이고 목록 위 한 줄로 이어서 본다(NAV, D-1050)
        self.list_state = "loading"
        self.data = None
        self.failure = None
        self.failed_at = None
        self.drawer_id = None
        self.load_count = 0                                          # 불러오기를 시작한 횟수(시험·진단용)
        # 설정 화면(연결 관리) — 홈과 따로 읽고 따로 상태를 가진다(같은 여섯 상태 틀)
        paired = getattr(self.provider, "connections_provider", None)
        self.conn_provider = connections if connections is not None else (paired() if paired else FakeConnectionsProvider())
        self.conn_state = "loading"
        self.conn_data = None
        self.conn_failure = None
        self.conn_failed_at = None
        self.conn_loaded_at = None
        self.conn_open = None                                        # 펼친 묶음 이름들 — None 이면 아직 정하지 않았다(처음 받은 데이터로 정한다). 화면을 껐다 켜도 기억할 뿐 파일에는 쓰지 않는다
        self.conn_load_count = 0
        self.conn_auto_started = False                               # 앱을 연 뒤 자동 연결 시험을 시작했나 — 한 번만 돈다(중복 실행 없음)
        self.conn_auto_summary = None                                # 마지막 자동 연결 시험 결과(`AutoCheckSummary`) — 시험하지 않았으면 None
        self.conn_auto_notice = ""                                   # 자동 시험이 실패했을 때만 남는 경고 글 — 성공하면 빈 글
        # 블로그 관리 화면(P4b) — 읽기와 쓰기를 가르는 상태는 `BlogsController`(순수)가 들고 있다. 처음 파일에 쓰는 화면이라 홈·설정 상태와 섞지 않는다
        paired_blogs = getattr(self.provider, "blogs_provider", None)
        self.blogs_provider = blogs if blogs is not None else (paired_blogs() if paired_blogs else FakeBlogsProvider())
        self.blogs = BlogsController(self.blogs_provider, self.runner)
        channel_names.use(None)                                                       # 다른 화면이 쓰는 채널 이름은 블로그 관리가 읽은 별명으로 정해진다 — 아직 못 읽었으면 별명 없는 기본 이름(옛 고정 이름이 아니다)
        # Seed 관리 화면 — 두 번째로 파일에 쓰는 화면이라 같은 틀(`SeedsController`)을 쓴다. 쓰는 일은 승인·바꾸기·저장·등록·불러오기를 눌렀을 때만이다
        paired_seeds = getattr(self.provider, "seeds_provider", None)
        self.seeds_provider = seeds if seeds is not None else (paired_seeds() if paired_seeds else FakeSeedsProvider())
        self.seeds = SeedsController(self.seeds_provider, self.runner)
        # 키 연결(P4f) — 설정 화면의 연결 카드에 키 행동을 더한다. 쓰는 공급자(`KeysWriter`)일 때만 켜지고 아니면 카드는 읽기 전용 그대로다. 비밀이 아닌 상태만 들고 있다(키 글은 입력 칸에서 `SecretBox` 로만 간다)
        self.keys = KeysController(self.conn_provider, self.runner, lambda: self.conn_data)
        # 설정 화면의 백업·복원 카드(BACKUPUI) — 읽기(목록)와 쓰기(지금 백업·복원)를 가르는 상태는 `BackupController`(순수)가 들고 있다. 쓰는 공급자(`BackupsWriter`)일 때만 단추가 켜지고, 쓰는 일은 단추를 눌렀을 때뿐이다
        paired_backups = getattr(self.provider, "backups_provider", None)
        self.backups_provider = backups if backups is not None else (paired_backups() if paired_backups else None)
        self.backups = BackupController(self.backups_provider, self.runner) if self.backups_provider is not None else None     # 짝 공급자가 없으면 카드도 없다(D-391)
        # 주제 후보 화면(P4d) — 읽기와 쓰기를 가르는 상태는 `CandidatesController`(순수)가 들고 있다. 쓰는 일은 `후보 만들기` 확인창에서 `만들기` 를 눌렀을 때 하나뿐이다
        paired_candidates = getattr(self.provider, "candidates_provider", None)
        self.candidates_provider = candidates if candidates is not None else (paired_candidates() if paired_candidates else FakeCandidatesProvider())
        self.candidates = CandidatesController(self.candidates_provider, self.runner)
        # 초안 작성 화면(P4e) — 읽기뿐이다(아무것도 저장하지 않는다). 초안은 메모리에만 있고 화면을 떠나면 사라진다. 가짜 공급자는 가짜 후보 공급자가 가진 후보에서 번호 전체가 같은 것으로 초안을 만든다
        paired_drafts = getattr(self.provider, "drafts_provider", None)
        self.drafts_provider = drafts if drafts is not None else (paired_drafts() if paired_drafts else FakeDraftsProvider(lambda: tuple(getattr(self.candidates_provider, "candidates", ()))))
        self.drafts = DraftsController(self.drafts_provider, self.runner)
        # 글 검토(글 흐름 1a, D-620) — 가져온 글을 안전하게 미리 보고 검토·승인하는 화면. 읽기와 쓰기를 가르는 상태는 `PostsController`(순수)가 들고 있고 쓰는 일은 가져오기·검토 시작·승인·승인 취소를 눌렀을 때뿐이다(글 저장소 한 곳 — 외부로는 쓰지 않는다)
        paired_posts = getattr(self.provider, "posts_provider", None)
        self.posts_provider = posts if posts is not None else (paired_posts() if paired_posts else FakePostsProvider())
        self.posts = PostsController(self.posts_provider, self.runner)
        self.posts.detail_closed = self._drop_resume                 # 글 상세를 일부러 닫으면 '이어서 보기' 한 줄을 거둔다(NAV, 검증 S F1)
        # Blogger 연결 구역·'Blogger 초안' 카드(UI1C-BLOGGER, D-935에서 D-940) — 공급자는 주입값 → 홈 공급자의 짝(`blogger_provider`) → 가짜 순서로 정한다(진짜 앱에는 짝이 있어 가짜가 붙지 않는다 — 시험이 지킨다, D-940).
        # 짝을 만드는 것만으로는 아무것도 읽지 않고(파일·접속 0) 읽기·쓰기는 스위치가 열려 있고 사용자가 눌렀을 때만 시작한다
        paired_blogger = getattr(self.provider, "blogger_provider", None)
        self.blogger_provider = blogger if blogger is not None else (paired_blogger() if paired_blogger else FakeBloggerProvider())
        self.blogger = BloggerController(self.blogger_provider, self.runner)
        # 텔레그램 운영 구역(단계 1, 표시 전용) — 공급자는 주입값 → 홈 공급자의 짝(`telegram_provider`) → 가짜 순서다. 짝을 만드는 것만으로는 아무것도 읽지 않고, 읽기는 구역을 그릴 때 한 번만 시작한다
        paired_telegram = getattr(self.provider, "telegram_provider", None)
        self.telegram_provider = telegram if telegram is not None else (paired_telegram() if paired_telegram else FakeTelegramProvider())
        self.telegram = TelegramController(self.telegram_provider, self.runner)
        self.blog_import = BlogImportController(self.blogger_provider, self.runner)                    # 블로그 폼의 '내 블로그 가져오기'(INPUTS-2 B, D-1129) — Blogger 공급자의 읽기 하나(`list_blogs`)를 쓴다. 상자는 로그인 스위치가 열리고 로그인한 슬롯에만 있다
        self.blogs.import_view = lambda slot, ref=None: self.blog_import.view(slot, self.blogger, ref)
        self.blogs.import_forget = self.blog_import.forget                                             # 폼의 입력이 사라지면(저장·되돌리기) 그 슬롯의 고른 블로그 표시도 거둔다
        # 블로그 추가 단계(UXREG-B) — 공급자는 주입값 → 홈 공급자의 짝(`blog_wizard_provider`) → 가짜 순서다. 컨트롤러는 셸이 들고(작업 결과 알림이 Qt 신호라서) 여기서는 공급자만 정한다. 짝을 만드는 것만으로는 아무것도 읽지 않는다
        paired_wizard = getattr(self.provider, "blog_wizard_provider", None)
        self.blog_wizard_provider = blog_wizard if blog_wizard is not None else (paired_wizard() if paired_wizard else FakeWizardProvider())
        # 발행 기록(글 흐름 1b, D-649·D-650) — 글 검토와 같은 공급자의 읽기 둘(목록·작업 로그)만 쓴다. 읽기뿐이라 쓰기 틈새(`save_gate`)가 필요 없다
        self.history = HistoryController(self.posts_provider, self.runner)
        # 'GitHub 에 글 올리기'(Pages, UI1C-PAGES B1, 결정 D-920–D-929) — 공급자는 **주입값 → 홈 공급자의 짝(`pages_provider()`) → 가짜** 순서로 정한다(진짜 앱은 짝이 있어 가짜가 보이지 않는다 — D-924, `PagesProductionWiringTest`).
        # 쓰는 일은 사용자가 단추를 눌렀을 때만이고 글 흐름과 같은 작업 열쇠(`posts-write`)를 쓴다. 닫힌 판에서는 단추가 없고 공급자를 부르지 않는다
        paired_pages = getattr(self.provider, "pages_provider", None)
        self.pages_provider = pages if pages is not None else (paired_pages() if paired_pages else FakePagesProvider())
        self.pages = PagesController(self.pages_provider, self.runner)
        self.pages.posts_changed = self._posts_epoch_up
        # 글 검토의 진행 안내(FLOW, 결정 D-1080) — 컨트롤러 셋에 짧은 걸이를 이어 준다: 글에 대한 쓰기가 시작되면 세 곳의 지난 알림을 거두고, 칩·Blogger 카드를 만지면 고정 줄이 따라갈 채널을 바꾸고, 알림은 지금 상태에서 참일 때만 그린다
        self.flow = FlowGuide(self)
        self.posts.write_started = self.pages.write_started = self.blogger.write_started = self.flow.write_started
        self.posts.chosen = self.flow.chosen
        self.blogger.touched = self.flow.touched
        self.pages.notice_guard = self.flow.guard_pages
        self.blogger.notice_guard = self.flow.guard_blogger
        # 사진 정리(사진 연동 2단계, D-499) — 사진 파일을 읽기만 하는 짝 공급자(`ui/photo_adapter.py`). 사진 목록은 초안 컨트롤러(`self.drafts.photos`)가 들고 있고 저장한 초안을 저장·열기·지우기할 때 초안 공급자가 함께 다룬다(3단계). 짝이 없으면(예시 화면·시험) 파일을 읽지 않는 가짜다
        paired_photos = getattr(self.provider, "photos_provider", None)
        self.drafts.photos.provider = photos if photos is not None else (paired_photos() if paired_photos else FakePhotoProvider())
        # 복원 중 저장 겹침 막기(F030, D-534) — 복원이 도는 동안은 저장 길을, 저장 길이 도는 동안은 복원을 시작하지 않는다(`save_gate.py`). 지금 백업(만들기)은 읽기만 해서 막지 않는다
        for controller in (self.blogs, self.seeds, self.candidates, self.drafts, self.posts, self.pages, self.blogger):
            controller.save_gate = self.save_blocked
        self.blog_import.save_gate = self.save_blocked
        if self.backups is not None:
            self.backups.restore_gate = self.writers_busy
            self.backups.posts_changed = self._posts_epoch_up                       # 복원·되돌리기는 시작할 때와 끝날 때 글 쓰기 세대 번호를 올린다(Pages 쓰기는 끝날 때만 — NAV 고침 라운드 2·3, D-1054)

        # 글자 읽기(선택 기능, D-513) — 짝 공급자(`ui/ocr_provider.py`)는 `LOCAL_OCR` 가 켜졌고 추가 도구가 확인을 통과했을 때만 만들어진다. 없으면(기본·시험) 컨트롤러도 화면 규칙도 만들지 않아 사진 정리 창은 지금과 같다
        paired_ocr = getattr(self.provider, "ocr_provider", None)
        reader = ocr if ocr is not None else (paired_ocr() if paired_ocr else None)
        self.ocr = OcrBoard(self.drafts.photos, reader) if reader is not None else None
        self.ocr_panel = OcrPanel(self.ocr) if self.ocr is not None else None

        # AI 글쓰기 길(AI-1c) — 초안 화면의 점검표 카드·`AI 자동 보완` 체크·`보완하기` 를 이끄는 보드. 공급자는 **주입값 → 홈 공급자의 짝(`assist_provider()`) → 가짜** 순서로 정한다(진짜 앱은 짝이 있어 가짜가 보이지 않는다 — 시험이 지킨다).
        # 짝을 만드는 것만으로는 아무것도 읽지 않고(파일·접속·AI 0) 요청서를 만들거나 AI 를 부르는 일은 `보완하기`·`추가 보완` 단추를 눌렀을 때뿐이다
        paired_assist = getattr(self.provider, "assist_provider", None)
        self.assist_provider = assist if assist is not None else (paired_assist() if paired_assist else FakeAssistProvider())
        self.assist = AssistBoard(self.assist_provider, self.runner, hosts={"draft": DraftHost(self.drafts), "post": PostHost(self.posts)})

    # ---- 메뉴 ----
    def leave_guard(self, key):
        """초안 작성 화면에서 다른 메뉴로 가려 할 때 고친 내용이 사라지면 확인창의 글(없으면 None) — 화면 틀이 `nav` 보다 먼저 부른다.
        글 검토에서 글을 고치던 중이고 고친 곳이 저장되지 않았으면 그 세 갈래 확인창이다(POSTEDIT, D-1060)."""
        if self.page == "posts" and key != "posts" and key in SCREENS:
            dialog = self.assist.annotate_leave(self.posts.edit_leave_dialog("leave"))         # 되돌릴 AI 반영이 있으면 본문 끝에 한 줄(AI-1c — 단추·흐름은 그대로)
            if dialog is not None:
                return dialog
        if self.page == "drafts" and key != "drafts" and key in SCREENS:
            if self.write_step >= 3 and self.posts.edit_dirty:                                       # 글을 고치던 중이고 고친 곳이 저장되지 않았다(단일 스텝 ③·④ — 글 검토 화면의 같은 질문)
                dialog = self.assist.annotate_leave(self.posts.edit_leave_dialog("leave"))
                if dialog is not None:
                    return dialog
            return self.assist.annotate_leave(self.drafts.leave_dialog("leave"))                  # 되돌릴 AI 반영이 있으면 본문 끝에 한 줄(AI-1c — 단추·흐름은 그대로)
        return None

    def close_guard(self):
        """앱을 닫을 때 초안의 고친 내용이나 블로그 관리·Seed 관리의 저장하지 않은 입력이 사라지면 확인창의 글(없으면 None) — 초안이 먼저, 이어서 블로그 관리, 마지막이 Seed 관리다(F025, D-535).
        앞의 확인을 넘기면 셸이 남은 입력을 같은 차례로 이어서 묻는다(`_close_next`). 화면 이동(`leave_guard`)은 초안과 저장하지 않은 고친 글(글 고치기)만 묻는다 — 블로그·Seed 입력은 컨트롤러에 남아 이동에 사라지지 않는다."""
        dialog = self.drafts.leave_dialog("close")
        if dialog is not None:
            return self.assist.annotate_leave(dialog)                                         # 되돌릴 AI 반영이 있으면 본문 끝에 한 줄(AI-1c)
        dialog = self.blogs.close_dialog()
        return dialog if dialog is not None else self.seeds.close_dialog()

    def save_blocked(self):
        """복원(또는 안전 사본으로 되돌리기)이 도는 중이라 다른 화면의 저장·복제·삭제·승인·등록·후보 만들기를 시작하면 안 되나(F030, D-534) — 복원이 파일을 통째로 바꾸는 사이에 같은 파일에 쓰면 서로 덮어쓴다. 각 컨트롤러의 `save_gate` 이다."""
        return self.backups is not None and self.backups.restoring

    def _posts_epoch_up(self):
        """Pages 쓰기가 끝났거나 백업 복원(멈춘 복원 되돌리기 포함)이 시작했거나 끝났다 — 그 전에 시작한 글 목록·글 읽기는 쓰기 전 모습이라 받지 않고, 떠난 사이 따로 둔 검토 결과도 되돌리지 않는다(글 흐름 컨트롤러의 세대 번호를 올린다, NAV D-1054).
        원칙: 글 보관함의 본문을 바꾸는 쓰기(지금은 복원)는 시작과 끝에 올린다 — 도는 동안·결과를 넣기 전의 틈에 누른 `이어서 보기` 도 시작 전에 따로 둔 결과를 되돌리지 못한다(고침 라운드 3, 검증 S S3-1)."""
        self.posts.epoch += 1

    def post_rewrite_running(self):
        """글 보관함의 글을 통째로 바꾸는 쓰기(백업 복원·멈춘 복원 되돌리기)가 **시작해서 결과를 받기 전**인가(NAV 고침 라운드 3, 검증 S 의 '떠남이 시작보다 늦은' 변형) — `BackupController.pending` 의 종류가 `restore` 인 동안이다.
        쓰기 세대 번호는 시작에서 올라 시작 전에 따로 둔 검토는 이미 거절되지만, **시작한 뒤에** 따로 둔 검토(열린 글과 검토가 화면에 남은 채 컨트롤러가 복원을 시작하고 그 뒤에 떠난 장면 — 복원은 설정 화면의 확인창을 거쳐서만 시작돼
        이 앱의 화면에서는 닿지 않는다)는 번호가 시작 뒤의 값이라 도는 중에 돌아오면 번호가 같다. 그 결과를 되돌리면 복원이 끝나 번호가 올라도 이미 들어온 검토를 버리는 곳이 없다 — `nav_root.resume_open` 은 이 질의가 참인 동안
        검토를 되돌리지 않고 한 줄로 알린다(복원이 끝나면 끝의 번호 올림으로 어차피 거절될 결과를 앞당겨 거절할 뿐이다).
        '도는 중' 을 작업이 아니라 **결과를 받을 때까지**로 본다(`BackupController.restoring`·`busy` 는 쓰지 않는다): 작업은 끝나면 곧바로 '안 도는 중' 이 되는데(`jobs.Job._finish`) 결과를 받아 번호를 올리는 일(화면 스레드의 슬롯)은 그 뒤다 — 그 틈에는 둘 다 거짓이다.
        지금 백업(만들기)은 세지 않는다(글 보관함을 바꾸지 않는다). 글 컨트롤러 쓰기가 도는 중에는 예전처럼 되돌린다(끝난 결과가 같은 컨트롤러로 들어와 열린 글의 검토를 갈아 끼우거나 버린다). Pages 쓰기가 도는 중에도 예전처럼 되돌린다(낡은 검토가 남지만 글 내용·판은 같다 — 시험이 못박는다).
        본문을 바꾸는데 결과가 검토 칸으로 들어오지 않는 새 쓰기가 생기면 이 질의 한 곳에 이어 준다."""
        backups = self.backups
        return backups is not None and (backups.pending or {}).get("kind") == "restore"

    def _drop_resume(self):
        """글 상세를 닫았다(`목록으로`·Esc·같은 메뉴 다시 누르기·글이 없어졌다·예상 못 한 오류) — 일부러 열고 닫은 뒤에는 따로 둔 글이 있어도 낡은 `이어서 보기` 한 줄을 거둔다(NAV, 검증 S F1).
        메뉴를 떠나며 따로 두는 길(`nav_root.park_post`)은 상세를 닫은 **뒤에** 새 한 줄을 둔다 — 그 한 줄은 이 신호가 지우지 않는다."""
        self.resume = None
        self.flow.reset()                                            # 고정 줄이 따라가던 Blogger 칸도 글과 함께 놓는다(FLOW)

    def writers_busy(self):
        """복원이 바꾸는 파일(글 보관함·주제 보관함·채널 프로필·Seed)에 쓰는 일이 도는 중인가 — 그런 일이 도는 동안은 복원을 시작하지 않는다(`BackupController.restore_gate`). 저장한 초안은 목록·열기도 같은 작업 이름이라 함께 센다(잠깐이라 조심하는 쪽이다)."""
        return bool(self.blogs.busy or self.seeds.busy or self.candidates.busy or self.drafts.store_busy or self.posts.busy or self.pages.busy or self.blogger.busy)

    def nav(self, key, force=False):
        """화면을 옮긴다. 초안 작성 화면을 떠날 때 고친 내용이 있으면 `force`(확인창에서 `그래도 이동` 을 눌렀다)가 아니면 옮기지 않는다 — 그리고 떠나면 초안은 메모리에서 지운다(저장하지 않는다).
        **지금 보는 메뉴를 다시 누른 것(`nav_kind` 가 `same`)은 옮기는 일이 아니라 늘 False 다** — 그 메뉴의 첫 화면으로 가는 길은 `to_root` 가 따로 맡는다(NAV, D-1050). 글 검토를 떠날 때는 열려 있던 글을 따로 두고 상세를 닫는다.
        글을 고치던 중이고 고친 곳이 저장되지 않았으면 이것도 `force` 가 아니면 옮기지 않는다(POSTEDIT, D-1065 — 묻는 것은 `leave_guard` 다)."""
        if key not in SCREENS or key == self.page:
            return False
        if self.page == "drafts":
            if self.write_step >= 3 and self.posts.edit_dirty and not force:
                return False                                         # 고치던 글이 저장되지 않았다 — 묻는 것은 화면 틀(`leave_guard`)의 몫이다
            if self.drafts.has_unsaved() and not force:
                return False
            self.drafts.leave()
            self.assist.leave()                                      # 보완 세션·점검표는 글과 함께 버린다(도는 일은 끊는다 — AI-1c)
            if self.posts.open_id is not None:                        # 단일 스텝 ③·④에서 연 글 — 떠나며 닫는다
                self.posts.close_post(force=True)
            self.write_step, self.write_saved_open = 1, False
        if self.page == "posts":
            if self.posts.edit_dirty and not force:
                return False                                         # 고치던 글이 저장되지 않았다 — 묻는 것은 화면 틀(`leave_guard`)의 몫이고, 묻지 않고 부르는 길이 있어도 고친 글은 사라지지 않는다(POSTEDIT, D-1065)
            nav_root.park_post(self)                                 # 글 검토를 떠난다 — 열려 있던 글은 따로 두고 상세는 닫는다(돌아오면 목록부터 보이고 목록 위 한 줄로 이어서 본다, NAV D-1050)
            self.assist.leave()                                      # 보완 세션·점검표는 고치던 글과 함께 버린다(도는 일은 끊는다 — AI-1c). 따로 두기 **뒤**에 둔다 — 고친 곳 확인 → 따로 두기, 두 줄의 차례는 `test_ui_posts_nav_core` 가 못박는다
        self.page = key
        self.drawer_id = None
        self.seeds.close_drawer()                                    # Seed 서랍은 다른 화면으로 가면 닫는다(고친 값·새로 쓰던 값은 지우지 않는다)
        self.candidates.hide_detail()                                # 주제 후보의 서랍도 닫는다(고른 후보는 그대로 — 돌아오면 같은 카드가 골라져 있다)
        return True

    # ---- 같은 메뉴를 다시 누르기(NAV, D-1050) — `nav` 의 약속(옮겼나)은 그대로 두고 같은 화면 신호·첫 화면 규칙은 아래가 맡는다 ----
    def resolve_key(self, key):
        """사이드바가 넘기는 메뉴 열쇠(오늘 할 일·글쓰기·발행 기록·설정)를 화면 열쇠로 바꾼다 — 화면 열쇠는 그대로 돌려준다(탭·링크·시험은 화면 열쇠로 바로 부른다).
        `오늘 할 일` 은 그 탭(홈·주제 후보·글 검토)을 보고 있으면 지금 화면 그대로다 — 다시 누르면 그 화면의 첫 화면으로 돌아간다(`nav_kind == same`, NAV D-1050). 아니면 첫 화면(홈)으로 간다.
        `설정` 은 늘 설정 화면으로 — 관심 주제(seed)·블로그 관리(blogs) 화면에서 설정을 누르면 설정 화면(기본 탭)으로 돌아온다."""
        if key == "today":
            return self.page if self.page in MENU_SCREENS["today"] else "home"
        return screen_for(key)

    def menu_key(self):
        """지금 화면이 속한 메뉴 열쇠(모르면 None) — 사이드바의 눌림 표시가 쓴다."""
        return menu_for_screen(self.page)

    def set_settings_tab(self, tab):
        """설정 화면의 탭(기본·고급)을 고른다 → 골랐으면 True(모르는 탭은 False). 화면은 옮기지 않는다."""
        if tab not in dict(SETTINGS_TABS):
            return False
        self.settings_tab = tab
        return True

    def nav_kind(self, key):
        """사이드바 메뉴를 눌렀을 때 무슨 일이 되나 — `move`(다른 화면으로) · `same`(지금 보는 메뉴를 다시 눌렀다: 그 화면의 첫 화면으로) · `unknown`(없는 메뉴). 이 함수는 아무것도 바꾸지 않는다."""
        key = self.resolve_key(key)                              # 메뉴 열쇠로 불러도 `go` 가 먼저 바꿔 넘기는 것과 같은 화면으로 견준다
        if key not in nav_root.RESETS:
            return "unknown"
        return "same" if key == self.page else "move"

    def root_guard(self, key):
        """지금 보는 메뉴를 다시 눌러 첫 화면으로 가려 할 때, 가면 사라지는 입력(고친 초안·열린 Seed 서랍·열린 블로그 폼·저장하지 않은 고친 글)이 있으면 확인창의 글(없으면 None) — 화면 틀이 `to_root` 보다 먼저 부른다.
        다른 메뉴로 가는 질문(`leave_guard`)과 따로다: Seed·블로그 입력은 다른 메뉴로 가면 컨트롤러에 남지만 첫 화면으로 가며 서랍·폼을 닫을 때는 버릴 수 있어 묻는다.
        고치던 글은 어느 길로 떠나도 사라지므로 두 질문이 같은 세 갈래 확인창이고, 한 번의 누름에는 둘 중 하나만 묻는다(`go` 는 `leave_guard` 가 없을 때만 이것을 본다 — POSTEDIT)."""
        if self.nav_kind(key) != "same":
            return None
        dialog = nav_root.root_dialog(self, key)
        return self.assist.annotate_leave(dialog) if key in ("drafts", "posts") else dialog          # 되돌릴 AI 반영이 있으면 본문 끝에 한 줄(AI-1c — 글 고치기의 세 갈래 확인창도 같다)

    def to_root(self, key=None, force=False):
        """지금 보는 메뉴의 첫 화면으로 간다 → 갔으면 True. 가면 사라지는 입력이 있는데 `force`(확인창에서 `저장 안 하고 나가기` 를 눌렀거나 방금 저장했다)가 아니면 가지 않는다(False) — 그리고 `force` 로 가면 눈앞의 서랍·폼·초안의 입력은 버려진다.
        초안을 만드는 중(`nav_root.surface_busy`)에도 `force` 가 아니면 가지 않는다 — 같은 메뉴를 다시 눌렀다고 만들기를 끊지 않는다.
        지금 화면이 아닌 메뉴·모르는 메뉴는 False. 메뉴마다 첫 화면은 `nav_root.RESETS` 가 정한다."""
        key = key or self.page
        if self.nav_kind(key) != "same":
            return False
        if not force and nav_root.surface_unsaved(self, key):         # 확인창의 글을 만들지 않고 입력만 본다(글을 만들면 '확인창을 보였다' 표시가 남는다)
            return False
        if not force and nav_root.surface_busy(self, key):            # 초안을 만드는 중에 같은 메뉴를 다시 눌렀다 — 만들기를 끊지 않고 그대로 둔다(검증 S F4)
            return False
        return nav_root.reset_to_root(self, key)

    def resume_view(self):
        """글 검토 목록 위 `이어서 보기` 한 줄의 뷰모델(없으면 None) — 다른 메뉴에 갔다 돌아왔고 방금 보던 글이 목록에 아직 있을 때만(`nav_root.resume_view`)."""
        return nav_root.resume_view(self)

    def resume_open(self, **callbacks):
        """글 검토 목록 위 `이어서 보기` 를 눌렀다 — 방금 보던 글을 열고 받아 둔 검토 결과·고른 플랫폼을 되돌린다 → `(상태, 작업)`(`nav_root.resume_open`)."""
        return nav_root.resume_open(self, **callbacks)

    def history_open(self, key):
        """발행 기록 줄의 `글 열기`(FLOW U-16) — 그 줄의 글을 글 검토에서 `이어서 보기` 와 **같은 길**로 열 준비를 한다: 따로 둔 글(`resume`)을 그 줄의 글·플랫폼으로 놓는다 → 열 글의 번호(줄이 없으면 None — 아무것도 안 바꾼다).
        화면은 옮기지 않는다 — 셸이 글 검토로 옮기고 목록이 읽히면 `resume_open`(NAV)으로 연다. 받아 둔 검토 결과는 없다(`review` 없음 — 늘 읽기 모양의 상세). 새 이동 길이 아니라 NAV 가 다른 메뉴로 떠날 때 따로 두는 것(`nav_root.park_post`)과 같은 값이다."""
        target = self.history.open_target(key)
        if target is None:
            return None
        project_id, platform = target
        self.resume = nav_root.ResumePost(project_id, platform if platform in PLATFORMS else "", None, self.posts.epoch)
        return project_id

    # ---- 불러오기(작업 스레드) ----
    @property
    def loading(self):
        return self.runner.running(LOAD_KEY)

    def start_load(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """홈 데이터를 작업 스레드에서 불러온다. 이미 불러오는 중이면(중복 클릭) None 을 돌려주고 아무것도 하지 않는다. 콜백은 **작업 스레드에서** 불린다 — 화면은 시그널로 받아 `apply_*` 를 부른다."""
        job = self.runner.start(LOAD_KEY, self.provider.load_home, on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return None
        self.load_count += 1
        self.list_state = "loading"
        return job

    def cancel_load(self):
        self.runner.cancel(LOAD_KEY)

    @staticmethod
    def _state_for(data):
        if data is None or not data.topics:
            return "empty"
        return "offline" if data.offline else "partial" if data.partial else "normal"

    def apply_home(self, data):
        """불러온 데이터를 받아 상태를 정한다(화면 스레드에서 부른다)."""
        self.data, self.failure = data, None
        self.list_state = self._state_for(data)

    def apply_failure(self, failure, when=None):
        """불러오기가 실패했다 — 이전에 보이던 데이터는 지우지 않는다(다시 시도하면 이어서 쓸 수 있다). 상태에는 **비밀 모양을 가린 글**만 남긴다(키·입력한 글이 상태·화면에 남지 않게)."""
        self.failure, self.failed_at = clean_failure(failure), when
        self.list_state = "error"

    def apply_unexpected(self, error, when=None):
        """화면 스레드의 슬롯 안에서 예상하지 못한 예외가 났다(예: 이상한 데이터로 목록을 만들다가) — '불러오는 중' 에 멈추지 않고 오류 상태로 바꾼다.
        받아 둔 값이 이상해서 난 것일 수 있어 버리고(다시 불러오면 새로 받는다), 쉬운 문장 + 예외 이름(진단 정보용)만 남긴다 — 예외의 내용(값·경로)은 남기지 않는다."""
        self.data, self.drawer_id = None, None
        self.failure, self.failed_at = clean_failure(JobFailure(T["job_failed"], code=type(error).__name__)), when
        self.list_state = "error"

    def apply_cancelled(self):
        """불러오기를 취소했다 — 이미 받은 데이터가 있으면 그 모습으로 돌아가고, 없으면 '비어 있음'."""
        self.list_state = self._state_for(self.data)

    # ---- 홈 ----
    def _topics(self):
        return list(self.data.topics) if self.data else []

    def by_id(self, topic_id):
        """옛 후보 저장소의 후보 하나(번호로) — 없으면 None."""
        return next((topic for topic in self._topics() if topic.id == topic_id), None)

    def drawer_topic(self, topic_id):
        """상세 서랍이 그릴 후보 — 옛 후보 저장소의 후보이거나, 홈의 **추천 줄**(주제 엔진 후보 — `board_view.drawer_topic` 이 서랍의 기존 칸에 맞춰 이 줄이 아는 값만 채운다). 둘 다 아니면 None."""
        topic = self.by_id(topic_id)
        return topic if topic is not None else bv.drawer_topic(self.data, topic_id)

    @staticmethod
    def _banner(data, state):
        """홈 위쪽 안내 띠 — 오프라인·일부 지표 없음. 읽는 중·오류에는 띠가 없고(그 상태가 자기 안내를 가진다), 옛 후보가 하나도 없어도(`empty`) 띠는 데이터가 말하는 대로 보인다(추천 구역은 옛 후보와 별개다)."""
        if data is None or state in ("loading", "error"):
            return None
        if data.offline:
            return ("cloud_off", T["offline"])
        if data.partial:
            return ("alert", T["partial"])
        return None

    def home_view(self):
        """홈 뷰모델 — 제목·설명·상태·안내 띠·읽는 중·오류·다시 불러오기와 새 구역(`board`: KPI 넷·추천 둘·작성 중 초안·최근 발행·연결 요약). 구역마다 따로 상태를 가진다(`board_view.py`)."""
        data, state = self.data, self.list_state
        return {
            "title": T["home_title"], "sub": "", "sample": bool(data and data.sample), "sample_tag": T["sample_tag"], "state": state,
            "fetched": T["last_fetch"].format(when=data.fetched) if data and data.fetched else "", "refresh": T["refresh"], "banner": self._banner(data, state),
            "loading": {"text": T["loading"], "cancel": T["load_cancel"], "a11y": T["loading_a11y"]},
            "error": {"title": T["error_title"], "desc": T["error_desc"], "button": T["retry"], "diag": diagnostic_text(self.failure, self.failed_at) if self.failure else "",
                      "user": getattr(self.failure, "user_message", "") if self.failure else ""},
            "board": bv.build_board_view(data, state, conn_data=self.conn_data, conn_state=self.conn_state, conn_loading=self.conn_loading),
        }

    def kpi_go_target(self, key):
        """홈 KPI 카드를 눌렀을 때 갈 화면 열쇠 — 모르는 열쇠면 None(2026-12-29 KPI 카드 클릭 이동). 가는 곳은 `board_view.kpi_target` 이 정한다.
        주제 후보로 가는 카드(추천 주제·저장된 아이디어)는 거르기를 먼저 맞춘다 — 남은 거르기를 모두 풀어 카드가 센 전체 수와 같은 목록을 보이고, 저장된 아이디어는 `보류` 만 거른다.
        화면을 옮기는 일은 하지 않는다(그 일은 화면 틀 `shell.go` 의 몫) — 화면을 보내기 전에 거르기만 맞춰 둔다."""
        target = bv.kpi_target(key)
        if target is None:
            return None
        if target["reset_filters"]:
            self.candidates.reset_filters()
            if target["status"]:
                self.candidates.set_status(target["status"])
        return target["screen"]

    def drawer_view(self):
        topic = self.drawer_topic(self.drawer_id) if self.drawer_id else None
        if topic is None:
            return None
        split = NO_DATA if topic.mobile is None else T["split_value"].format(pc=100 - topic.mobile, mobile=topic.mobile)
        written = None if topic.written is None else (T["written_yes"] if topic.written else T["written_no"])
        trend = trend_vm(topic)
        fields = [(T["d_demand"], fmt_demand(topic.demand)), (T["d_split"], split), (T["d_docs"], fmt_docs(topic.docs)), (T["d_trend"], trend["label"]),
                  (T["d_season"], shown(topic.season, 80) if topic.season else NO_DATA), (T["d_written"], written or NO_DATA), (T["d_sub"], shown(", ".join(topic.keywords)) or NO_DATA),
                  (T["d_date"], shown(topic.date, 40) or NO_DATA)]
        first = topic.blogs[0] if topic.blogs else ""
        blog_label = channel_names.short_home_label(first) if first else ""
        view = {"id": topic.id, "title": T["drawer_title"], "topic": shown(topic.title, 200), "blog_label": blog_label, "priority": topic.priority or NO_DATA,
                "reason_title": T["d_reason"], "reason": shown(topic.reason) or NO_DATA, "fields": [{"label": a, "value": b, "missing": b == NO_DATA} for a, b in fields],
                "make": self.drawer_make(topic), "close": T["drawer_close"], "sample": bool(self.data and self.data.sample), "sample_tag": T["sample_tag"]}      # 가짜 단추 셋(`… 초안`·`보류`·`더보기` — 눌러도 '다음 단계에서 열려요' 뿐)을 없애고 실제 길 하나로(FLOW U-10)
        if blog_label and first in channel_names.HOME_KEYS:
            cut = channel_names.full_if_cut(channel_names.HOME_KEYS[first], blog_label)
            if cut:
                view["blog_tip"] = cut                                                                   # 줄인 이름일 때만 더하는 칸 — 기본 이름처럼 안 줄이면 뷰모델은 그대로다
        return view

    def drawer_make(self, topic):
        """홈 서랍의 `이 주제로 초안 만들기`(FLOW U-10) — 주제 후보 화면의 `이 주제로 만들기` 와 **같은 길**(후보를 고르고 → 초안 화면을 열어 → 초안을 만든다, 읽기뿐)이라 못 켜는 까닭도 같은 규칙이다
        (안전 판정으로 중지된 후보·만드는 중 — `CandidatesController.draft_vm`). 후보를 아직 읽지 않았으면 켜 두고 누를 때 읽는다(읽기만). 읽어 둔 목록에 이 주제가 없으면(예시·옛 보관함 주제) 꺼 두고 까닭을 말한다."""
        candidates = self.candidates
        row = candidates.by_id().get(topic.id)
        if row is not None:
            why = candidates.draft_vm(row)["reason"]
        elif candidates.busy:
            why = T["drf_make_why_wait"]
        elif candidates.data is not None and not candidates.loading:
            why = T["flow_drawer_gone"]
        else:
            why = ""
        return {"text": T["flow_drawer_make"], "enabled": not why, "why": why, "tip": why or T["flow_drawer_make_tip"], "a11y": T["flow_drawer_make_a11y"], "focus_key": "drawer-make"}

    def open_drawer(self, topic_id):
        if self.drawer_topic(topic_id) is None:
            return False
        self.drawer_id = topic_id
        return True

    def close_drawer(self, silent=False):
        """서랍(홈 상세·Seed·주제 후보 상세)을 닫는다 — 닫은 것의 열쇠(포커스를 돌려줄 곳)를 돌려준다. `silent`(화면을 옮길 때)면 주제 후보의 고른 후보는 풀지 않는다(닫기·Esc 일 때만 푼다)."""
        opened, self.drawer_id = self.drawer_id, None
        seed_drawer = self.seeds.close_drawer()
        picked = self.candidates.close_detail() if (self.page == "topics" and not silent) else None
        return opened or (("seed:" + (seed_drawer[1] or "new")) if seed_drawer is not None else None) or (("cand:" + picked) if picked else None)

    # ---- 설정 화면(연결 관리) — 읽기만 한다 ----
    @property
    def conn_loading(self):
        return self.runner.running(CONN_KEY) or self.runner.running(CONN_AUTO_KEY)

    @property
    def conn_auto_running(self):
        return self.runner.running(CONN_AUTO_KEY)

    def auto_check_wanted(self, data):
        """앱을 열 때 자동 연결 시험을 시작해야 하나 — 아직 시작하지 않았고, 읽은 데이터에 만료·미시험 후보(`auto_check`)가 있고, 공급자가 자동 시험을 할 줄 알아야 한다.
        아직 만료 전(`연결됨`)이면 후보가 없어 거짓이다 — 불필요하게 다시 시험하지 않는다."""
        check = getattr(self.conn_provider, "auto_check_connections", None)
        return bool(not self.conn_auto_started and callable(check) and data is not None and getattr(data, "auto_check", ()))

    def start_auto_conn_check(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """만료된 연결을 작업 스레드에서 **한 번** 자동으로 시험한다 — 앱 시작을 막지 않는다. 이미 시작했거나 공급자가 자동 시험을 하지 않으면 None. 콜백은 작업 스레드에서 불린다."""
        if self.conn_auto_started:
            return None
        check = getattr(self.conn_provider, "auto_check_connections", None)
        if not callable(check):
            return None
        job = self.runner.start(CONN_AUTO_KEY, check, on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return None
        self.conn_auto_started = True
        return job

    def apply_auto_check(self, summary):
        """자동 연결 시험 결과를 받는다 — 시험이 실제로 실패한 항목이 있을 때만 경고 글을 남긴다(성공하면 빈 글). → 남긴 경고 글"""
        self.conn_auto_started = True
        self.conn_auto_summary = summary
        failed = bool(summary is not None and getattr(summary, "failed", 0))
        self.conn_auto_notice = T["conn_auto_warn"] if failed else ""
        return self.conn_auto_notice

    def start_conn_load(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """연결 정보(키 항목의 이름·상태, 사용량 기록)를 작업 스레드에서 읽는다 — 보관소 읽기도 여기서 한다(화면 스레드를 막지 않는다). 이미 읽는 중이면(중복 클릭) None 을 돌려주고 아무것도 하지 않는다.
        처음이거나 오류 뒤에는 '읽는 중' 모습이 되고, 이미 보이는 내용이 있으면 그대로 둔 채 새 값이 오면 바꾼다. 콜백은 **작업 스레드에서** 불린다."""
        job = self.runner.start(CONN_KEY, self.conn_provider.load_connections, on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return None
        self.conn_load_count += 1
        if self.conn_data is None or self.conn_state == "error":
            self.conn_state = "loading"
        return job

    @staticmethod
    def _conn_state_for(data):
        if data is None or not data.purposes:
            return "empty"
        return "offline" if data.offline else "partial" if data.partial else "normal"

    def apply_connections(self, data, when=None):
        """읽은 연결 정보를 받아 상태를 정한다(화면 스레드에서 부른다). 처음 받을 때 처음 펼칠 묶음(문제가 있는 첫 묶음, 없으면 '데이터')을 정하고, 그 뒤에는 사용자가 펴고 접은 대로 둔다."""
        self.conn_data, self.conn_failure, self.conn_loaded_at = data, None, when
        self.keys.reloading = False                                  # 쓴 뒤의 새 값을 받았다 — 키 단추가 다시 켜진다
        self.conn_state = self._conn_state_for(data)
        if self.conn_open is None:
            self.conn_open = {sv.default_open(data.purposes)}

    def apply_conn_failure(self, failure, when=None):
        """읽기가 실패했다 — 이전에 보이던 정보는 지우지 않는다. 상태에는 **비밀 모양을 가린 글**만 남긴다."""
        self.conn_failure, self.conn_failed_at = clean_failure(failure), when
        self.keys.reloading = False
        self.conn_state = "error"

    def apply_conn_unexpected(self, error, when=None):
        """화면 스레드의 슬롯 안에서 예상하지 못한 예외가 났다 — 받아 둔 값을 버리고 오류 상태로(쉬운 문장 + 예외 이름만 진단 정보에)."""
        self.conn_data = None
        self.conn_failure, self.conn_failed_at = clean_failure(JobFailure(T["job_failed"], code=type(error).__name__)), when
        self.keys.reloading = False
        self.conn_state = "error"

    def apply_conn_cancelled(self):
        self.keys.reloading = False
        self.conn_state = self._conn_state_for(self.conn_data)

    def set_group_open(self, key, opened):
        """접이식 묶음을 펴거나 접는다(기억만 하고 파일에는 쓰지 않는다 — 읽기 전용). 묶음은 용도 묶음 넷과 '아직 앱이 쓰지 않는 연결'(`sv.PREP_GROUP`)·'정보'(`sv.INFO_GROUP`) 여섯이고, 모르는 묶음 이름은 False."""
        if key not in GROUP_ORDER and key not in (sv.INFO_GROUP, sv.PREP_GROUP):
            return False
        keep = set(self.conn_open or ())
        if opened:
            keep.add(key)
        else:
            keep.discard(key)
        self.conn_open = keep
        return True

    def settings_view(self):
        """설정 화면 뷰모델 — 만드는 일은 `settings_view.py`(순수)가 한다. 오류 상태의 진단 정보는 홈과 같은 규칙(오류 코드·시각뿐)이다."""
        diag = diagnostic_text(self.conn_failure, self.conn_failed_at) if self.conn_failure else ""
        view = sv.build_settings_view(self.conn_data, self.conn_state, failure=self.conn_failure, error_diag=diag, loaded_at=self.conn_loaded_at, open_groups=self.conn_open, version=self.version, keys=self.keys)
        view["about"] = self.about_view()                                             # 설정 화면 맨 위 '버전·업데이트' 한눈 카드(D-1203) — 연결 정보를 못 읽어도 늘 보인다
        view["backup"] = self.backups_view()                                          # 백업·복원 카드 — 연결 정보와 따로 읽고 따로 상태를 가진다(연결 정보를 못 읽어도 백업은 할 수 있다)
        view["blogger"] = self.blogger.connection_view()                              # Blogger 연결 구역(UI1C-BLOGGER) — 로그인 스위치가 닫혀 있으면 단추 없이 꺼짐 한 줄(입력 스위치도 닫혀 있으면 구역이 없다)
        view["telegram"] = self.telegram.connection_view(self.conn_data)               # 텔레그램 운영 구역(단계 1, 표시 전용) — 토큰 등록 여부는 연결 데이터 재사용, 숫자 둘만 읽는다
        view["tab"] = self.settings_tab                                                # 설정 화면의 탭(기본·고급) — 고급 탭은 관심 주제·블로그 관리 화면으로 가는 길이다(D-1186)
        return view

    def about_view(self):
        """설정 화면 맨 위 '버전·업데이트' 한눈 카드(D-1203) — 지금 버전·마지막으로 확인한 최신 릴리스·이 버전에 들어 있는 기능·해시·서명 확인 상태·릴리스 페이지 주소.
        읽기만 한다(접속·파일 쓰기 0). 마지막 확인 기록은 공급자가 있으면 그쪽에서 읽어 넘긴다(없으면 '확인 기록 없음')."""
        reader = getattr(self.provider, "update_status", None)
        try:
            status = reader() if callable(reader) else None
        except Exception:                                                                # noqa: BLE001 — 확인 기록을 못 읽어도 카드는 그대로 보인다(확인 기록 없음)
            status = None
        last_check = getattr(status, "last_check", None) if status is not None else None
        notice = getattr(status, "notice", "") if status is not None else ""
        return updates.overview_view(version=self.version, open_state=open_state.read_open_state(), last_check=last_check, notice=notice, release_url=open_url.release_page_url())

    def backups_view(self):
        """백업·복원 카드 뷰모델 — 만드는 일은 `BackupController.view`(순수)가 한다. 읽기 오류의 진단 정보는 홈과 같은 규칙(오류 코드·시각뿐)이다."""
        if self.backups is None:
            return None                                                               # 짝 공급자가 없다 — 설정 화면은 카드를 그리지 않는다
        failure = self.backups.failure
        return self.backups.view(diagnostic_text(failure, self.backups.failed_at) if failure else "")

    def seeds_view(self):
        """Seed 관리 화면 뷰모델 — 만드는 일은 `SeedsController.view`(순수)가 한다. 읽기 오류의 진단 정보는 홈과 같은 규칙(오류 코드·시각뿐)이다."""
        failure = self.seeds.failure
        return self.seeds.view(diagnostic_text(failure, self.seeds.failed_at) if failure else "")

    def seeds_drawer_view(self):
        return self.seeds.drawer_view() if self.page == "seed" else None

    def candidates_view(self):
        """주제 후보 화면 뷰모델 — 만드는 일은 `CandidatesController.view`(순수)가 한다. 읽기 오류의 진단 정보는 홈과 같은 규칙(오류 코드·시각뿐)이다."""
        failure = self.candidates.failure
        return self.candidates.view(diagnostic_text(failure, self.candidates.failed_at) if failure else "")

    def candidates_drawer_view(self):
        """서랍 방식일 때 열려 있어야 하는 후보 상세 — 그 화면이 아니거나 서랍이 필요 없으면 None."""
        return self.candidates.detail_view() if self.page == "topics" and self.candidates.drawer_wanted() else None

    def drafts_view(self):
        """글쓰기 화면 뷰모델 — 초안 컨트롤러의 뷰모델에 단일 스텝 정보(지금 단계·단계 막대·단계별 내용)를 얹는다.
        ① 주제·레퍼런스: 후보 목록 뷰모델(`topics`)·고른 후보의 초안 단추(`topics_pick`)·저장한 초안 목록(`saved`).
        ③·④: 글 검토 뷰모델(`post`)·발행 준비(네이버 글쓰기 열기 `publish`)를 얹는다."""
        failure = self.drafts.failure
        vm = self.drafts.view(diagnostic_text(failure, self.drafts.failed_at) if failure else "")
        step = self.write_step
        vm.update(self.write_view_meta())
        if step == 1:
            vm["topics"] = self.candidates_view()
            row = self.candidates.selected_row()
            vm["topics_pick"] = self.candidates.draft_vm(row) if row is not None else None
            vm["photo_draft"] = self.drafts.photo_draft_card()                 # ①의 `사진으로 글감 만들기` 카드(사진 → 글감, 결정 D-1200)
            vm["saved_open"] = bool(self.write_saved_open)
            vm["saved_toggle"] = bool(self.drafts.can_save)
            vm["saved"] = self.drafts.saved_section_vm() if self.drafts.can_save and self.write_saved_open else None
            vm["back"] = {"text": T["drf_back"], "a11y": T["drf_back_a11y"]}
        elif step == 2:
            vm["back"] = {"text": T["drf_wf_go_step1"], "a11y": T["drf_wf_go_step1_a11y"], "step": 1}
        else:
            post_vm = self.posts_view()
            vm["post"] = post_vm
            detail = post_vm.get("detail") if post_vm.get("mode") == "detail" else None
            state = self.posts.detail.platform(self.posts.platform) if self.posts.detail is not None else None
            publish_ready = bool(detail is not None and state is not None and write_flow.publish_ready(state.status))
            vm["publish"] = {"ready": publish_ready, "title": T["drf_wf_publish_title"], "note": T["drf_wf_publish_note"], "hint": T["drf_wf_publish_naver_hint"],
                             "open": self.drafts.open_button_vm(), "no_draft": T["drf_wf_publish_no_draft"],
                             "platform": self.posts.platform, "naver": self.posts.platform in ("naver_a", "naver_b")}
            vm["empty_post"] = write_flow.empty_hint(step, has_draft=self.drafts.result is not None, has_post=self.posts.open_id is not None)
            if self.posts.open_id is None:
                vm["post"] = None
        return vm

    # ---- 단일 스텝 글쓰기 ----
    def write_step_available(self, step):
        """그 단계를 누를 수 있나 — ①은 늘, ②는 초안이 있거나 만드는 중일 때, ③은 검토할 글이 열려 있을 때, ④는 그 글이 승인되어 발행 준비가 됐을 때."""
        if step == 1:
            return True
        if step == 2:
            return self.drafts.result is not None or self.drafts.target is not None or self.drafts.state in ("loading", "refused", "notfound", "error")
        if step == 3:
            return self.posts.open_id is not None
        if step == 4:
            detail = self.posts.detail
            if self.posts.open_id is None or detail is None:
                return False
            state = detail.platform(self.posts.platform)
            return bool(state is not None and write_flow.publish_ready(state.status))
        return False

    def write_view_meta(self):
        """단일 스텝 막대의 뷰모델 — 지금 단계·단계별 표시(✓ 끝남 · ● 지금 · ○ 아직)·누를 수 있나·단계 안내 한 줄."""
        step = self.write_step
        available = [number for number in write_flow.STEPS if self.write_step_available(number)]
        return {"step": step, "steps": write_flow.step_items(step, available), "step_title": write_flow.step_title(step), "step_desc": write_flow.step_desc(step),
                "step_hint": write_flow.current_hint(step), "stepbar_a11y": T["drf_wf_stepbar_a11y"], "write_title": T["drf_wf_title"], "write_sub": T["drf_wf_sub"]}

    def write_step_go(self, step):
        """단일 스텝의 단계를 바꾼다 → 바꿨으면 True. 갈 수 없는 단계는 그대로 둔다(화면을 옮기지 않는다 — 같은 화면 안에서 단계만 바뀐다)."""
        if step not in write_flow.STEPS or not self.write_step_available(step):
            return False
        if step == self.write_step:
            return False
        self.write_step = step
        return True

    def write_sync_after_posts(self, outcome_kind):
        """글 검토 쓰기 결과를 받은 뒤 단일 스텝의 단계를 맞춘다 — 승인·복사·기록이면 4(발행), 승인이 풀리면 3(검토·수정). 바뀌었으면 새 단계."""
        if self.page != "drafts" or self.write_step < 3 or self.posts.detail is None:
            return self.write_step
        state = self.posts.detail.platform(self.posts.platform)
        if state is None:
            return self.write_step
        step = write_flow.step_after_write(outcome_kind, state.status)
        if step == self.write_step:
            return step
        self.write_step = step
        return step

    def posts_view(self):
        """글 검토 화면 뷰모델 — 만드는 일은 `PostsController.view`(순수)가 한다. 읽기 오류의 진단 정보는 홈과 같은 규칙(오류 코드·시각뿐)이다."""
        failure = self.posts.detail_failure if self.posts.detail_state == "error" else self.posts.failure
        failed_at = self.posts.detail_failed_at if self.posts.detail_state == "error" else self.posts.failed_at
        return self.flow.apply(self.posts.view(diagnostic_text(failure, failed_at) if failure else ""))       # 윗 알림은 지금 상태에서 참인 것만, 글 상세 위 고정 줄은 `flow` 로(FLOW, D-1080)

    def history_view(self):
        """발행 기록 화면 뷰모델 — 만드는 일은 `HistoryController.view`(순수)가 한다. 읽기 오류(목록·작업 로그)의 진단 정보는 홈과 같은 규칙(오류 코드·시각뿐)이다."""
        failure, log_failure = self.history.failure, self.history.log_failure
        return self.history.view(diagnostic_text(failure, self.history.failed_at) if failure else "", diagnostic_text(log_failure, self.history.log_failed_at) if log_failure else "")

    def blogs_view(self):
        """블로그 관리 화면 뷰모델 — 만드는 일은 `BlogsController.view`(순수)가 한다. 읽기 오류의 진단 정보는 홈과 같은 규칙(오류 코드·시각뿐)이다."""
        failure = self.blogs.failure
        return self.blogs.view(diagnostic_text(failure, self.blogs.failed_at) if failure else "")

    def refresh_names(self):
        """블로그 관리가 읽은 자료로 다른 화면의 채널 이름(별명)을 다시 정한다 → 바뀌었는가(바뀌었으면 화면이 다시 그려야 한다). 규칙은 `channel_names`(순수)."""
        return channel_names.use(channel_names.labels(channel_names.entries(self.blogs.data, self.blogs.adding)))

    # ---- 진단 정보 복사(L3, 결정 D-539 에서 D-541) ----
    def last_error_code(self):
        """지금 화면 상태가 들고 있는 **가장 최근 실패의 오류 코드** — 홈·설정·주제 후보·초안·Seed·블로그·백업이 각자 들고 있는 **읽기(불러오기·초안 만들기) 실패**(`failure`), 초안 작성이 따로 들고 있는 저장한 초안 목록의 읽기 실패(`list_failure`),
        홈 새 구역 중 따로 읽지 못한 구역의 실패 가운데 남아 있는 것들에서 시각(`failed_at`)이 가장 늦은 것(목록·구역 실패는 시각이 없어 시각이 있는 실패가 있으면 그쪽이 먼저다). 남은 실패가 하나도 없으면 None(나아져서 지워진 실패는 없다).
        **저장·복원·키 등록·삭제처럼 단추를 눌러 하는 일의 실패와 대화상자(참고 글·문체 참고값)의 실패는 코드를 상태로 들고 있지 않아(화면에 안내 줄·고정 문장만 남는다) 여기에 없다** — 그 일이 막힌 뒤에도 None 일 수 있다(한계는 D-541). 코드만 쓰고 실패의 안내 문장(`user_message`)은 읽지 않는다."""
        slots = [(self.failure, self.failed_at), (self.conn_failure, self.conn_failed_at)]
        for controller in (self.candidates, self.drafts, self.seeds, self.blogs, self.backups, self.posts, self.history, self.blogger):
            if controller is not None:                                                       # 백업은 짝 공급자가 없으면 없다
                slots.append((getattr(controller, "failure", None), getattr(controller, "failed_at", None)))
        slots.append((self.posts.detail_failure, self.posts.detail_failed_at))                # 글 검토에서 글 하나를 읽지 못한 실패(목록의 실패와 따로 쥔다)
        slots.append((self.pages.conn_failure, None))                                         # Pages 연결 정보를 읽지 못한 실패(글 상세 구역의 쓰기 실패는 알림 줄뿐이라 코드를 들고 있지 않다)
        slots.append((self.history.log_failure, self.history.log_failed_at))                   # 발행 기록의 작업 로그를 읽지 못한 실패(목록의 실패와 따로 쥔다)
        slots.append((self.blogger.post_failure, self.blogger.post_failed_at))                 # 글 상세의 Blogger 모습을 읽지 못한 실패(연결 상태의 실패와 따로 쥔다)
        if getattr(self.drafts, "list_state", "") == "error":                                  # 저장한 초안 목록을 못 읽은 것 — 초안 작성이 따로 들고 있는 읽기 실패(목록 자리의 오류·`다시 시도`)이고 시각은 없다
            slots.append((getattr(self.drafts, "list_failure", None) or object(), None))        # 실패 값이 비었으면 코드를 모르는 실패(빈 값)로 센다
        slots.extend((failure, None) for failure in self._board_failures())
        return dg.latest_failure_code(slots)

    def _board_failures(self):
        """홈 새 구역(추천 채널 둘·작성 중 초안·최근 발행) 중 **따로** 읽지 못한 구역의 실패들 — 구역마다 따로 성공·실패해서 홈 전체의 `failure` 는 None 이다(`services.BoardData`). 구역을 읽지 못했는데 실패 값이 비었으면
        코드를 모르는 실패(빈 값)로 센다. 홈을 아직 못 읽었거나 새 구역을 읽지 않는 공급자(`board` 없음)면 빈 목록."""
        board = getattr(self.data, "board", None)
        sections = list(getattr(board, "channels", None) or ()) + [getattr(board, "drafts", None), getattr(board, "recent", None)]
        return [getattr(section, "failure", None) or object() for section in sections if section is not None and getattr(section, "state", "") == "failed"]

    def diagnostic_report(self, windows_build=None, scale_percent=None):
        """`진단 정보 복사` 가 클립보드에 쓸 글 — 앱 버전·빌드 커밋(이 상태가 받아 둔 `VersionInfo`)·윈도 빌드 번호·화면 배율·마지막 오류 코드뿐이다(규칙은 `diagnostics.py`, 순수).
        윈도 빌드 번호와 화면 배율은 윈도·Qt 를 아는 앱 틀이 읽어 넘긴다 — 이 순수 상태는 읽지 않고, 못 받으면 글에 `unknown` 이다."""
        return dg.build_report(self.version, windows_build, scale_percent, self.last_error_code())
