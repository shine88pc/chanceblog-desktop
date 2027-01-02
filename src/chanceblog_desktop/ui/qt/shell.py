"""앱 틀(AppShell) — 상단 앱 바(`topbar.py`) + 왼쪽 사이드바(`sidebar.py` — 홈·설정 메뉴와 '다음 단계' 목록) + 본문(스크롤) + 겹쳐 뜨는 서랍·대화상자·토스트.

화면 이동·동작은 `AppState`(`ui/core/app_state.py`)가 하고 여기서는 그 결과를 다시 그리기만 한다. 후보 불러오기 같은 긴 일은 작업 스레드(`ui/core/jobs.py`)에서 돌고,
진행·완료·실패·취소는 시그널로 화면 스레드에 넘어온다 — 일하는 중에도 창이 반응한다.
서랍·대화상자가 열려 있는 동안 Tab 은 그 안에서만 돌고, Esc 로 닫으며(대화상자 먼저), 닫으면 열었던 곳으로 포커스가 돌아온다.
어느 메뉴가 어느 화면인지는 `screens.SCREEN_BUILDERS` 표가 정하고 `render()` 는 그 표만 거친다. 설정 화면의 연결 정보도 작업 스레드(`settings-load`)에서 읽고 시그널로 받는다 — 홈 불러오기와 따로다.
"""
from __future__ import annotations

import functools
import hashlib

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog, QFrame, QHBoxLayout, QMainWindow, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from ..core import channel_names, diagnostics, draft_rules, part_rules, photo_preview_cache
from ..core import tokens as K
from ..core.app_state import AppState, report_unexpected
from ..core.backup_view import WRITE_KEY as BACKUPS_WRITE_KEY
from ..core.blogs_view import WRITE_KEY as BLOGS_WRITE_KEY
from ..core.candidates import MakePreview
from ..core.candidates_view import WRITE_KEY as CANDIDATES_WRITE_KEY
from ..core.drafts_view import STORE_KEY
from ..core.open_url import guarded_open, guarded_open_video
from ..core.onboarding import Onboarding
from ..core.seeds_view import WRITE_KEY as SEEDS_WRITE_KEY
from ..core.keys_view import WRITE_KEY as KEYS_WRITE_KEY
from ..core.clock import SystemClock
from ..core.references_view import FakeReferencesProvider, ReferenceLibrary
from ..core.reference_links import FakeReferenceLinksProvider, ReferenceLinksBoard, ReferenceLinksRefusal
from ..core.style_view import StyleStudy
from ..core.text import T
from ..core.version import read_version
from ..style_adapter import ServiceStyleProvider
from . import components as UI
from . import screens as S
from .api_card_parts import ProviderChooser
from .backup_parts import BackupSection
from .key_parts import KeyDialog, RenameForm
from .candidate_parts import DetailPane
from .sidebar import Sidebar
from .references_dialog import DIALOG_WIDTH as REFERENCES_DIALOG_WIDTH
from .references_dialog import ReferencesDialog
from .reference_links_dialog import DIALOG_WIDTH as REF_LINKS_DIALOG_WIDTH
from .reference_links_dialog import ReferenceLinksDialog
from .ocr_runner import OcrRunner
from .photo_screen import DIALOG_WIDTH as PHOTO_DIALOG_WIDTH
from .photo_screen import PhotoSheet
from .pages_actions import PagesActionsMixin
from .nav_flow import NavFlowMixin
from .flow_actions import FlowBarMixin
from .assist_actions import AssistActionsMixin
from .post_flow import PostFlowMixin
from .blog_import_actions import BlogImportActionsMixin
from .blogger_actions import BloggerActionsMixin
from .blog_wizard_actions import BlogWizardActionsMixin
from .post_history_flow import HistoryFlowMixin
from .style_dialog import DIALOG_WIDTH as STYLE_DIALOG_WIDTH
from .telegram_actions import TelegramActionsMixin
from .style_dialog import StyleDialog
from .topbar import TopBar
from .workers import JobBridge


RELAYOUT_AFTER_RESIZE_MS = 30                                                     # 창 크기가 바뀐 뒤 배치를 다시 계산하기까지 기다리는 시간 — 끌어 바꾸는 동안 계속 미루어진다
IMAGE_POLL_MS = 5000                                                              # 크루 이미지 요청이 대기·진행 중일 때만 5초마다 상태를 확인한다(끝나거나 화면을 떠나면 멈춘다)
PHOTO_DRAFT_POLL_MS = 5000                                                        # 사진 글감 요청이 대기·진행 중일 때만 5초마다 상태를 확인한다(끝나거나 그만두면 멈춘다)
SHORTS_POLL_MS = 5000                                                             # 쇼츠 요청이 대기·진행 중일 때만 5초마다 상태를 확인한다(끝나거나 화면을 떠나면 멈춘다)
CHOICE_DIALOG_WIDTH = 560                                                            # 세 갈래 확인창의 폭(논리 픽셀) — 단추 셋(`저장`·`저장 안 하고 나가기`·`계속 고치기`)이 한 줄에 들어간다
WRITE_CLOSE_WAIT = 10.0                                                           # 창을 닫을 때 저장·복제·삭제가 돌고 있으면 끝나기를 기다리는 최대 시간(초) — 쓰기는 중간에 끊을 수 없다
IMAGE_FILTER = "(*.png *.jpg *.jpeg *.webp)"                                       # 이미지 고르기 대화상자의 파일 종류(JPG·JPEG·PNG·WebP)
STARTUP_FIRST_PAINT_MS = 50                                                     # 앱이 열린 뒤 첫 화면을 그린 다음 첫 배경 읽기(홈 불러오기)를 시작할 때까지의 지연(P3)
STARTUP_NEXT_READ_MS = 120                                                     # 배경 읽기 하나와 다음 배경 읽기 사이의 간격(첫 화면 그리기 뒤 차례로 — P3)


class PageStack(QStackedWidget):
    """화면 캐시를 담는 스택(P3 — Track A 성능 개선). 화면 하나가 한 쪽이고 `AppShell.render()` 가 바뀐 화면만 다시 만들어 그 자리를 바꾼다.
    크기 힌트는 **지금 보이는 쪽**만 따른다 — 숨은 쪽의 키가 더 크다고 스크롤 영역이 빈 자리를 만들지 않게."""

    def sizeHint(self):
        current = self.currentWidget()
        return current.sizeHint() if current is not None else super().sizeHint()

    def minimumSizeHint(self):
        current = self.currentWidget()
        return current.minimumSizeHint() if current is not None else super().minimumSizeHint()

    def hasHeightForWidth(self):
        current = self.currentWidget()
        return bool(current is not None and current.hasHeightForWidth())

    def heightForWidth(self, width):
        current = self.currentWidget()
        if current is None:
            return -1
        return current.heightForWidth(width) if current.hasHeightForWidth() else current.sizeHint().height()


def _same_clipboard_text(read, wanted):
    """클립보드에서 읽은 글이 넣으려던 글과 같은가 — 줄바꿈·공백 차이(윈도 줄바꿈 방식 등)는 같은 글로 본다."""
    return isinstance(read, str) and "".join(read.split()) == "".join(wanted.split())


def qt_clipboard_set(text):
    """복사 — Qt 가 시스템 클립보드를 다룬다(줄바꿈은 알아서 윈도 방식으로). **쓴 뒤 다시 읽어 같은지 본다**: 다른 프로그램이 클립보드를 잡고 있어 쓰지 못했으면 False 라서
    화면이 '복사됨' 이 아니라 '복사하지 못했어요' 를 보인다(독립 검증 V7 — 예전에는 쓰지 못해도 늘 True 였다). 실제 윈도 클립보드의 실패 모습은 운영자 PC 에서 확인한다."""
    clipboard = QGuiApplication.clipboard()
    clipboard.setText(text)
    return _same_clipboard_text(clipboard.text(), text)


def qt_clipboard_wipe(texts):
    """클립보드의 글이 `texts` 중 하나와 (줄바꿈·앞뒤 공백을 뺀 뒤) 같으면 클립보드를 비운다 → 비웠으면 True. **붙여 넣은 키가 클립보드에 그대로 남지 않게** 하려는 것이다 — 다른 글(사용자가 따로 복사한 것)은 건드리지 않고 앱이 클립보드에 글을 넣는 일은 없다."""
    clipboard = QGuiApplication.clipboard()
    current = "".join(clipboard.text().splitlines()).strip()
    if current and any(current == "".join(text.splitlines()).strip() for text in texts):
        clipboard.clear()
        return True
    return False


def qt_open_url(url):
    """주소를 기본 브라우저로 연다(`네이버 글쓰기 열기`) — **주소만 연다**(로그인·입력·발행은 하지 않는다). 열었으면 True. 시험·사진은 이 함수 대신 가짜 열기 함수를 넣는다.
    **먼저 `guarded_open` 이 주소 모양을 본다**(`ui/core/open_url.py` — 구글 로그인·네이버 글쓰기·Unsplash 출처 세 모양뿐이고 그 밖은 열지 않고 False) — 호출하는 쪽의 검사에만 기대지 않는다(결정 D-947)."""
    return guarded_open(url, lambda checked: QDesktopServices.openUrl(QUrl(checked)))


def qt_open_local_file(path):
    """검증을 마친 완성 쇼츠 영상 파일 하나를 기본 영상 프로그램으로 연다(D-1206) — **먼저 `guarded_open_video` 가 경로 모양을 본다**(이 PC 안 절대 경로·`.mp4`·이름에 돌아가는 구간 없음).
    파일 내용은 읽지 않고, 서비스 `shorts_request.completed_output` 이 결과의 바이트 수·보통 파일·링크 아님을 다시 본 뒤 돌려준 경로만 온다. 시험은 가짜 열기 함수를 넣는다."""
    return guarded_open_video(path, lambda checked: QDesktopServices.openUrl(QUrl.fromLocalFile(checked)))


def qt_file_picker(parent, title, filter_text):
    """이미지 파일 하나를 고르는 윈도 대화상자 — 고른 파일의 **위치**(고르지 않으면 빈 글). 파일을 읽거나 복사하지 않는다(시험은 이 대화상자 대신 가짜 선택기를 넣는다)."""
    path, _selected = QFileDialog.getOpenFileName(parent, title, "", filter_text)
    return path


def qt_files_picker(parent, title, filter_text):
    """사진 여러 장을 고르는 윈도 대화상자 — 고른 파일들의 **위치 목록**(고르지 않으면 빈 목록). 파일을 읽거나 복사하지 않는다(시험은 이 대화상자 대신 가짜 선택기를 주입한다)."""
    paths, _selected = QFileDialog.getOpenFileNames(parent, title, "", filter_text)
    return list(paths)


def qt_folder_picker(parent, title):
    """저장소 폴더 하나를 고르는 윈도 대화상자 — 고른 폴더의 **위치**(고르지 않으면 빈 글). 폴더 안을 읽거나 바꾸지 않는다(시험은 이 대화상자 대신 가짜 선택기를 넣는다)."""
    return QFileDialog.getExistingDirectory(parent, title, "")


def _marks_follow_screen(method):
    """메뉴를 옮기는 함수가 어느 길로 끝나든(그리다 예외가 나도) 사이드바의 선택 표시를 지금 화면에 맞춘다(NAV, 검증 S F5) — 예외는 삼키지 않고 그대로 올라간다."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        finally:
            self._sync_nav_checks()
    return wrapper


class AppShell(PagesActionsMixin, BloggerActionsMixin, TelegramActionsMixin, BlogImportActionsMixin, BlogWizardActionsMixin, HistoryFlowMixin, PostFlowMixin, NavFlowMixin, FlowBarMixin, AssistActionsMixin, QMainWindow):
    def __init__(self, provider=None, *, connections=None, clipboard=None, runner=None, clock=None, version_info=None, autoload=True, blogs=None, file_picker=None, seeds=None, clipboard_wipe=None, candidates=None, drafts=None, url_opener=None, file_opener=None, style=None, backups=None, references=None, files_picker=None, photos=None, photo_preview_maker=None, environment=None, ocr=None, ocr_options=None, posts=None, folder_picker=None, pages=None, blogger=None, blog_wizard=None, assist=None, telegram=None, ref_links=None):
        super().__init__()
        self.version_info = version_info or read_version()                                # 사이드바 아래에 보일 버전(`v0.0.0` 또는 `개발 버전`)
        self.clock = clock or SystemClock()                                              # 시계는 주입한다(시험·사진은 가짜 시계) — 위젯이 `datetime.now()` 를 직접 부르지 않는다
        self._relayout_timer = QTimer(self)                                              # 다시 그린 뒤·창 크기를 바꾼 뒤 한 번, 화면의 배치를 처음부터 다시 계산한다(굳어 버린 행 높이를 푼다 — `screens.relayout_screen`)
        self._relayout_timer.setSingleShot(True)
        self._relayout_timer.timeout.connect(self._relayout)
        self.state = AppState(provider, runner=runner, connections=connections, version=self.version_info, blogs=blogs, seeds=seeds, candidates=candidates, drafts=drafts, backups=backups, photos=photos, ocr=ocr, posts=posts, pages=pages, blogger=blogger, blog_wizard=blog_wizard, assist=assist, telegram=telegram)           # 설정 화면의 '정보' 묶음이 사이드바와 같은 버전을 보인다
        self.ocr_runner = OcrRunner(self.state.ocr_panel, parent=self, **(ocr_options or {})) if self.state.ocr_panel is not None else None      # 글자 읽기(선택 기능, D-513) — 도구가 없거나 `LOCAL_OCR` 가 꺼져 있으면 없다(사진 정리 창은 지금과 같다)
        self._clipboard = clipboard or qt_clipboard_set
        self._environment = environment or self._read_environment                        # 진단 정보 복사에 넣을 이 PC 의 값(윈도 빌드 번호·화면 배율 — `{"windows_build": 정수, "scale_percent": 정수}`)을 읽는 함수(시험은 가짜를 주입한다)
        self._url_opener = url_opener or qt_open_url                                     # 네이버 글쓰기 주소를 여는 함수(시험·사진은 가짜 열기 함수를 주입한다 — 주소만 연다)
        self._file_opener = file_opener or qt_open_local_file                            # 완성 쇼츠 영상 파일을 여는 함수(시험은 가짜 열기 함수를 주입한다, D-1206)
        self._copy_timers = {}                                                           # 복사 단추의 `✓ … 복사됨` 모양을 되돌리는 시간 재개(복사한 항목마다 하나)
        self._close_confirmed = False                                                    # 앱을 닫을 때 고친 내용이 사라진다는 확인창에서 `그래도 닫기` 를 눌렀다
        self._onboarding = None                                                           # 열려 있는 첫 실행 연결 마법사(결정 D-1204) — 마치지 않았을 때만 앱 시작에 저절로 열린다
        self._drafts_side = None                                                         # 초안 화면을 그릴 때의 두 칸 배치 여부(창 논리 폭이 문턱을 넘으면 다시 그린다)
        self._file_picker = file_picker or qt_file_picker                                 # 이미지 위치를 고르는 대화상자(시험·사진은 가짜 선택기를 주입한다)
        self._folder_picker = folder_picker or qt_folder_picker                            # 저장소 폴더 위치를 고르는 대화상자('GitHub 저장소' 카드의 `폴더 연결` — 시험은 가짜 선택기를 주입한다)
        self._files_picker = files_picker or qt_files_picker                              # 사진 여러 장의 위치를 고르는 대화상자('사진 정리' — 시험은 가짜 선택기를 주입한다)
        self.photo_form = None                                                            # 열려 있는 '사진 정리' 창의 안쪽 부품(없으면 None)
        self.photo_preview_maker = photo_preview_maker                                    # 사진 미리보기를 만드는 함수(시험은 가짜를 주입한다 — 없으면 `imagecheck` 로 메모리에서만 만든다)
        self._clipboard_wipe = clipboard_wipe or qt_clipboard_wipe                        # 붙여 넣은 키가 클립보드에 남지 않게 비우는 함수(시험은 가짜를 주입한다)
        self.setWindowTitle(T["window_title"])
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._topbar())
        middle = QHBoxLayout()
        middle.setSpacing(0)
        middle.addWidget(self._sidebar())
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)          # 가로 스크롤 없음 — 좁으면 배치를 바꾼다
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setFocusPolicy(Qt.NoFocus)                                      # Tab 정거장이 아니다 — 포커스가 간 단추가 보이도록 스크롤은 Qt 가 해 준다
        self.scroll.setAccessibleName(T["body_area"])
        self.screen_pages = PageStack()                                                  # 화면 캐시(P3) — 화면 열쇠마다 한 쪽, 바뀐 화면만 다시 만든다
        self.screen_pages.setObjectName("screens")
        self.scroll.setWidget(self.screen_pages)
        self._screen_cache = {}                                                          # 화면 열쇠 → {row, screen, fingerprint, layout, refresh_button, cancel_button}
        column = QVBoxLayout()                                                           # 본문 열 — 글 상세 위의 진행 안내 고정 줄(`flow_bar.py`)이 스크롤 영역 **바로 위**에 붙는다(스크롤해도 움직이지 않는다). 글 상세가 아니면 자리째 숨는다
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        flow_host = QWidget()
        flow_layout = QVBoxLayout(flow_host)
        flow_layout.setContentsMargins(0, 0, 0, 0)
        flow_layout.setSpacing(0)
        self._init_flow_bar(flow_host, flow_layout)
        column.addWidget(flow_host)
        column.addWidget(self.scroll, 1)
        middle.addLayout(column, 1)
        self.detail_pane = DetailPane()                                                  # 주제 후보 화면의 고정 상세 창 — 본문 오른쪽에 붙고 논리 폭 1366 이상일 때만 보인다(그보다 좁으면 서랍)
        middle.addWidget(self.detail_pane)
        outer.addLayout(middle, 1)
        self.toast = UI.Toast(root)
        self.drawer = UI.Drawer(root)
        self.drawer.close_requested = self.close_drawer
        self.dialog = UI.Dialog(root)
        self.screen_widget = None
        self.refresh_button = self.cancel_button = self.drawer_close = None
        self._dialog_return = self._drawer_return = None
        self._dialog_on_cancel = None                                                   # 대화상자를 확인 없이 닫을 때(취소·Esc) 부를 함수 — 일괄 변경·제안 파일의 '확인창을 보였다' 표시를 거둔다
        self._key_click = (None, "")                                                     # 마지막으로 누른 키 행 단추(항목 번호, 행동) — 쓰기가 끝나 다시 그린 뒤 포커스를 돌려줄 곳
        self._key_focus_wanted = None                                                    # 쓰기가 끝났고 새 값을 받으면 포커스를 돌려줘야 한다: (일 종류, 용도, 누른 단추)
        self._api_card_wizard_slot = ""                                                  # 블로그 추가 단계에서 API 카드 만들기를 기다리는 슬롯(연결 정보를 새로 읽은 뒤 입력 창을 연다)
        self._api_card_wizard_open = False                                               # 블로그 추가 단계에서 연 카드 입력 창의 저장 결과를 단계에 알려야 한다
        self._outside_focus = {}
        self._detail_layout = None                                                      # 주제 후보 화면을 그릴 때의 상세 창 방식·열 수(창 폭이 문턱을 넘으면 다시 그린다)
        self.detail_close = None
        self._cancel_released = False                                                   # 취소를 눌러 화면을 먼저 풀고 안내했다 — 돌고 있던 일이 나중에 끝나며 보낼 신호 하나를 무시하려고(그 일의 끝 신호가 오면 꺼진다)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.escape)
        self.bridge = JobBridge(self)
        self.bridge.loaded.connect(self._on_loaded)
        self.bridge.failed.connect(self._on_failed)
        self.bridge.cancelled.connect(self._on_cancelled)
        self.conn_bridge = JobBridge(self)                                              # 설정 화면(연결 관리)을 읽는 작업의 다리 — 홈 불러오기와 따로 돈다
        self.conn_bridge.loaded.connect(self._on_conn_loaded)
        self.conn_bridge.failed.connect(self._on_conn_failed)
        self.conn_bridge.cancelled.connect(self._on_conn_cancelled)
        self.auto_bridge = JobBridge(self)                                              # 앱을 열 때 만료된 연결을 한 번 자동으로 시험하는 작업의 다리 — 앱 시작을 막지 않는다
        self.auto_bridge.loaded.connect(self._on_auto_loaded)
        self.auto_bridge.failed.connect(self._on_auto_failed)
        self.auto_bridge.cancelled.connect(self._on_auto_cancelled)
        self._pending_conn = None                                                       # 자동 시험을 기다리는 동안 잠시 붙잡아 둔 연결 정보 (data, 시각) — 경고를 먼저 보이지 않는다
        self.blogs_bridge = JobBridge(self)                                             # 블로그 관리 화면을 읽는 작업의 다리(P4b) — 홈·설정 읽기와 따로 돈다
        self.blogs_bridge.loaded.connect(self._on_blogs_loaded)
        self.blogs_bridge.failed.connect(self._on_blogs_failed)
        self.blogs_bridge.cancelled.connect(self._on_blogs_cancelled)
        self.blogs_write_bridge = JobBridge(self)                                       # 저장·복제·삭제(파일에 쓰는 일)의 다리 — 사용자가 단추를 눌렀을 때만 시작한다
        self.blogs_write_bridge.loaded.connect(self._on_blogs_written)
        self.blogs_write_bridge.failed.connect(self._on_blogs_write_failed)
        self.blogs_write_bridge.cancelled.connect(self._on_blogs_write_cancelled)
        self.seeds_bridge = JobBridge(self)                                             # Seed 관리 화면을 읽는 작업의 다리 — 홈·설정·블로그 읽기와 따로 돈다
        self.seeds_bridge.loaded.connect(self._on_seeds_loaded)
        self.seeds_bridge.failed.connect(self._on_seeds_failed)
        self.seeds_bridge.cancelled.connect(self._on_seeds_cancelled)
        self.seeds_write_bridge = JobBridge(self)                                       # 승인·바꾸기·저장·등록·불러오기(파일에 쓰는 일)와 제안 파일 미리 보기의 다리 — 사용자가 단추를 눌렀을 때만 시작한다
        self.seeds_write_bridge.loaded.connect(self._on_seeds_written)
        self.seeds_write_bridge.failed.connect(self._on_seeds_write_failed)
        self.seeds_write_bridge.cancelled.connect(self._on_seeds_write_cancelled)
        self.keys_bridge = JobBridge(self)                                              # 키 등록·삭제·상태·별칭·순서·시험(P4f)의 다리 — 사용자가 단추를 눌렀을 때만 시작한다
        self.keys_bridge.loaded.connect(self._on_keys_written)
        self.keys_bridge.failed.connect(self._on_keys_failed)
        self.keys_bridge.cancelled.connect(self._on_keys_cancelled)
        self.backups_bridge = JobBridge(self)                                           # 백업 목록을 읽는 작업의 다리(BACKUPUI) — 다른 화면의 읽기와 따로 돈다
        self.backups_bridge.loaded.connect(self._on_backups_loaded)
        self.backups_bridge.failed.connect(self._on_backups_failed)
        self.backups_bridge.cancelled.connect(self._on_backups_cancelled)
        self.backups_write_bridge = JobBridge(self)                                     # 지금 백업·복원(파일에 쓰는 일)의 다리 — 사용자가 단추를 눌렀을 때만 시작한다. 진행은 시그널로 화면 스레드에 온다
        self.backups_write_bridge.progress.connect(self._on_backups_progress)
        self.backups_write_bridge.loaded.connect(self._on_backups_written)
        self.backups_write_bridge.failed.connect(self._on_backups_failed_write)
        self.backups_write_bridge.cancelled.connect(self._on_backups_cancelled_write)
        self.cand_bridge = JobBridge(self)                                              # 주제 후보를 읽는 작업의 다리 — 홈·설정·블로그·Seed 읽기와 따로 돈다
        self.cand_bridge.loaded.connect(self._on_cand_loaded)
        self.cand_bridge.failed.connect(self._on_cand_failed)
        self.cand_bridge.cancelled.connect(self._on_cand_cancelled)
        self.cand_write_bridge = JobBridge(self)                                        # 만들 후보 미리 보기(읽기뿐)와 후보 만들기(파일에 쓰는 일 하나)의 다리 — 사용자가 단추를 눌렀을 때만 시작한다
        self.cand_write_bridge.loaded.connect(self._on_cand_written)
        self.cand_write_bridge.failed.connect(self._on_cand_write_failed)
        self.cand_write_bridge.cancelled.connect(self._on_cand_write_cancelled)
        self.drafts_bridge = JobBridge(self)                                            # 초안 만들기(읽기뿐 — 아무것도 저장하지 않는다)의 다리 — 후보 화면의 `이 주제로 만들기` 와 `다시 만들기` 를 눌렀을 때만 시작한다
        self.drafts_bridge.loaded.connect(self._on_drafts_made)
        self.drafts_bridge.failed.connect(self._on_drafts_failed)
        self.drafts_bridge.cancelled.connect(self._on_drafts_cancelled)
        self.store_bridge = JobBridge(self)                                             # 저장한 초안(D-361)의 저장·목록·열기·지우기 작업의 다리 — 사용자가 눌렀을 때만 시작하고 한 번에 하나만 돈다
        self.store_bridge.loaded.connect(self._on_store_done)
        self.store_bridge.failed.connect(self._on_store_failed)
        self.store_bridge.cancelled.connect(self._on_store_cancelled)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.drf_save_shortcut)
        self.garbage_bridge = JobBridge(self)                                           # 글 모양 점검(N-2)의 다리 — 작업 스레드가 돌려준 결과 값(걸린 글 없음)을 화면 스레드로 넘긴다. 초안 만들기와 따로 돈다
        self.garbage_bridge.loaded.connect(self._drf_garbage_arrived)
        self.garbage_bridge.failed.connect(self._drf_garbage_failed)
        self.garbage_bridge.cancelled.connect(self._drf_garbage_cancelled)
        self.image_bridge = JobBridge(self)                                             # 크루 이미지 요청(2단계 초안 작성)의 다리 — 요청 쓰기·상태 확인·가져오기·복원을 작업 스레드에서 하고 화면 스레드로 넘긴다
        self.image_bridge.loaded.connect(self._on_image_request_done)
        self.image_bridge.failed.connect(self._on_image_request_failed)
        self.image_bridge.cancelled.connect(self._on_image_request_cancelled)
        self.preview_bridge = JobBridge(self)                                           # 미리보기 문서 저장(테스트 단계 — 사진 포함 HTML, 네이버 임시저장 없음, D-1215)의 다리
        self.preview_bridge.loaded.connect(self._on_preview_done)
        self.preview_bridge.failed.connect(self._on_preview_failed)
        self.preview_bridge.cancelled.connect(self._on_preview_cancelled)
        self.image_request_form = None                                                  # 열려 있는 크루 이미지 요청 확인 창의 안쪽 부품(없으면 None)
        self._image_timer = QTimer(self)                                                # 대기·진행 중일 때만 5초마다 상태를 확인한다(화면을 떠나거나 끝나면 멈춘다)
        self._image_timer.setInterval(IMAGE_POLL_MS)
        self._image_timer.timeout.connect(self.drf_image_request_tick)
        self.photo_draft_bridge = JobBridge(self)                                       # 사진으로 글감 만들기(① 주제·레퍼런스)의 다리 — 요청 쓰기·상태 확인·가져오기·복원·그만두기를 작업 스레드에서 하고 화면 스레드로 넘긴다
        self.photo_draft_bridge.loaded.connect(self._on_photo_draft_done)
        self.photo_draft_bridge.failed.connect(self._on_photo_draft_failed)
        self.photo_draft_bridge.cancelled.connect(self._on_photo_draft_cancelled)
        self.photo_draft_form = None                                                    # 열려 있는 사진으로 글감 만들기 확인 창의 안쪽 부품(없으면 None)
        self._photo_draft_timer = QTimer(self)                                          # 대기·진행 중일 때만 5초마다 상태를 확인한다(끝나거나 그만두면 멈춘다)
        self._photo_draft_timer.setInterval(PHOTO_DRAFT_POLL_MS)
        self._photo_draft_timer.timeout.connect(self.drf_photo_draft_tick)
        self.shorts_bridge = JobBridge(self)                                             # 쇼츠로 보내기(② 초안 작성)의 다리 — 요청 쓰기·상태 확인을 작업 스레드에서 하고 화면 스레드로 넘긴다
        self.shorts_bridge.loaded.connect(self._on_shorts_done)
        self.shorts_bridge.failed.connect(self._on_shorts_failed)
        self.shorts_bridge.cancelled.connect(self._on_shorts_cancelled)
        self._shorts_timer = QTimer(self)                                                # 대기·진행 중일 때만 5초마다 상태를 확인한다(끝나거나 화면을 떠나면 멈춘다)
        self._shorts_timer.setInterval(SHORTS_POLL_MS)
        self._shorts_timer.timeout.connect(self.drf_shorts_tick)
        self.style = StyleStudy(style or ServiceStyleProvider())                         # 내 글 문체 참고값 보기(N-3a)의 상태 — 앱이 사는 동안 하나이고 열 때 비우고 닫을 때 버린다(세대 번호가 이어 올라 옛 계산이 새 창에 섞이지 않는다)
        self.style_form = None                                                           # 열려 있는 대화상자의 안쪽 부품(없으면 None)
        self.style_bridge = JobBridge(self)                                              # 문체 숫자 계산(읽기뿐 — 아무것도 저장하지 않는다)의 다리 — `계산하기` 를 눌렀을 때만 시작한다
        self.style_bridge.loaded.connect(self._style_arrived)
        self.style_bridge.failed.connect(self._style_failed)
        self.style_bridge.cancelled.connect(self._style_cancelled)
        paired_references = getattr(self.state.provider, "references_provider", None)      # 참고 글 보관함(결정 D-490) — 홈 공급자의 짝(같은 데이터 폴더)이 있으면 그것을, 예시 화면 같은 짝이 없으면 메모리 예시를 쓴다
        self.references = ReferenceLibrary(references or (paired_references() if paired_references else FakeReferencesProvider()))
        self.references_form = None                                                      # 열려 있는 보관함 대화상자의 안쪽 부품(없으면 None)
        paired_links = getattr(self.state.provider, "reference_links_provider", None)       # 고정 레퍼런스 글감 링크(결정 D-1191) — 홈 공급자의 짝(같은 데이터 폴더)이 있으면 그것을, 예시 화면 같은 짝이 없으면 메모리 예시를 쓴다
        self.ref_links = ReferenceLinksBoard(ref_links if ref_links is not None else (paired_links() if paired_links else FakeReferenceLinksProvider()))
        self.ref_links_form = None                                                       # 열려 있는 '고정 레퍼런스 관리' 대화상자의 안쪽 부품(없으면 None)
        self._init_posts()                                                               # 글 검토 화면(글 흐름 1a, 결정 D-620)의 작업 다리와 대화상자 자리 — 동작은 `post_flow.py` 의 `PostFlowMixin` 이 한다
        self._init_pages()                                                                # 'GitHub 에 글 올리기'(Pages) 화면(UI1C-PAGES B1, 결정 D-920)의 작업 다리 — 동작은 `pages_actions.py` 의 `PagesActionsMixin` 이 한다. 쓰기는 사용자가 단추를 눌렀을 때만이다
        self._init_blogger()                                                             # 설정의 Blogger 연결 구역·글 상세의 'Blogger 초안' 카드(UI1C-BLOGGER, 결정 D-935)의 작업 다리 셋과 브라우저 열기 이음 — 동작은 `blogger_actions.py` 의 `BloggerActionsMixin` 이 한다
        self._init_telegram()                                                            # 설정 텔레그램 카드의 운영 구역(단계 1, 표시 전용) 작업 다리 하나 — 동작은 `telegram_actions.py`의 `TelegramActionsMixin`이 한다
        self._init_blog_import()                                                         # 블로그 관리 Blogger 폼의 '내 블로그 가져오기'(INPUTS-2 B, 결정 D-1129)의 작업 다리 하나 — 동작은 `blog_import_actions.py` 의 `BlogImportActionsMixin` 이 한다. 읽기는 단추를 눌렀을 때만이다
        self._init_blog_wizard()                                                         # 블로그 추가 단계(UXREG-B)의 컨트롤러와 바뀜 알림 이음 — 동작은 `blog_wizard_actions.py` 의 `BlogWizardActionsMixin` 이 한다
        self._init_assist()                                                              # 초안 화면의 점검표 카드·`AI 자동 보완`(AI-1c)의 작업 다리 — 동작은 `assist_actions.py` 의 `AssistActionsMixin` 이 한다. 요청서·AI 는 `보완하기`·`추가 보완`·`복사`·`답 읽기` 단추를 눌렀을 때만 시작한다
        self._init_history()                                                             # 발행 기록 화면(글 흐름 1b, 결정 D-649)의 작업 다리 둘(목록·작업 로그) — 동작은 `post_history_flow.py` 의 `HistoryFlowMixin` 이 한다. 읽기뿐이다
        self._init_nav()                                                                 # 같은 메뉴를 다시 눌렀을 때의 첫 화면 규칙(NAV, 결정 D-1050) — 동작은 `nav_flow.py` 의 `NavFlowMixin` 이 한다(Seed·블로그 쓰기 다리가 위에서 만들어진 뒤라야 한다)
        self.setMinimumSize(*K.LAYOUT["window_min"])
        self.resize(*self.default_size())
        self.render()
        self._startup_step = 0 if autoload else None                                          # 시작 배경 읽기(P3) — 첫 화면을 그린 뒤 하나씩 차례로 시작한다
        self._startup_timer = QTimer(self)
        self._startup_timer.setSingleShot(True)
        self._startup_timer.timeout.connect(self._startup_next_read)
        if autoload:
            self._startup_timer.start(STARTUP_FIRST_PAINT_MS)
            if self.onboarding_needed():                                                  # 첫 실행 연결 마법사 — 아직 마치지 않았을 때만(진짜 공급자에만 있는 메서드다 — 예시·시험은 열리지 않는다)
                QTimer.singleShot(0, self.show_onboarding)

    def _startup_next_read(self):
        """시작 배경 읽기(P3) — 첫 화면을 그린 뒤 홈 불러오기 → 블로그 별명 → 연결 상태 순서로 간격을 두고 하나씩 시작한다.
        처음에는 셋을 `QTimer.singleShot(0, …)` 으로 한꺼번에 걸어 첫 화면이 그려지기 전에 화면을 다시 그리고 작업 스레드를 띄웠다."""
        step, self._startup_step = self._startup_step, (self._startup_step or 0) + 1
        if step is None or step > 2:
            return
        if step == 0:
            self.reload()
            self._start_photo_draft_restore()                                                 # 앱을 다시 켰다 — 보낸 사진 글감 요청(pending.json)이 있으면 이어서 확인한다(없으면 아무 일도 없다)
            self._start_shorts_restore()                                                      # 앱을 다시 켰다 — 보낸 쇼츠 요청(pending.json)이 있으면 대기·완료 상태를 되살린다(D-1206)
        elif step == 1:
            self._load_blog_names()                                                           # 다른 화면이 사용자가 정한 별명으로 블로그를 부르도록 블로그 정보도 앱이 열릴 때 한 번 읽는다(읽기만)
        else:
            self.read_connections()                                                           # 앱이 열릴 때 홈의 `연결 상태` 한 줄이 값을 갖도록 설정 화면과 같은 읽기를 한 번 한다(UI-C1d, D-203)
        if step < 2:
            self._startup_timer.start(STARTUP_NEXT_READ_MS)

    @staticmethod
    def default_size():
        """기본 창 크기 — 1440×900 근처, 화면이 작으면 화면에 맞춘다."""
        screen = QGuiApplication.primaryScreen()
        width, height = K.LAYOUT["window"]
        if screen is not None:
            area = screen.availableGeometry()
            width, height = min(width, int(area.width() * 0.96)), min(height, int(area.height() * 0.94))
        return max(width, K.LAYOUT["window_min"][0]), max(height, K.LAYOUT["window_min"][1])

    # ---- 틀 ----
    def _topbar(self):
        """상단 앱 바 — 잎·이름·한 줄 소개·날짜·시간(`qt/topbar.py`). 설정 아이콘은 없다(사이드바 '설정' 과 겹친다)."""
        self.topbar = TopBar(self.clock, on_home=self.home_from_logo)              # 로고·이름을 누르면 홈으로(FLOW U-16 — 앱 바는 화면 이동을 직접 부르지 않고 이 셸 함수만 부른다)
        return self.topbar

    def _sidebar(self):
        """왼쪽 사이드바 — 묶음 메뉴(홈·설정)·'다음 단계' 목록·브랜드와 버전(`qt/sidebar.py`). 화면으로 가는 길은 `self.go` 하나뿐이다."""
        self.sidebar = Sidebar(self.go, self.version_info)
        self.nav_buttons = self.sidebar.nav_buttons
        return self.sidebar

    # ---- 그리기 ----
    def _focus_key(self):
        widget = QApplication.focusWidget()
        while widget is not None and not widget.property("focus_key"):
            widget = widget.parentWidget()
        return widget.property("focus_key") if widget is not None else None

    def _restore_focus(self, key):
        if not key:
            return
        for widget in self.centralWidget().findChildren(QWidget):
            if widget.property("focus_key") == key and widget.isVisibleTo(self) and widget.isEnabled() and widget.focusPolicy() != Qt.NoFocus:
                widget.setFocus(Qt.OtherFocusReason)
                return

    def _page_view_model(self, page):
        """그 화면의 뷰모델 — 화면을 다시 만들지 않아도 되는지 견주는 지문에 쓴다(SCREEN_BUILDERS 가 쓰는 것과 같은 함수)."""
        state = self.state
        getters = {"home": state.home_view, "topics": state.candidates_view, "drafts": state.drafts_view, "posts": state.posts_view,
                   "history": state.history_view, "seed": state.seeds_view, "blogs": state.blogs_view, "settings": state.settings_view}
        getter = getters.get(page)
        return getter() if getter is not None else None

    def _page_extra_state(self, page):
        """그 화면을 그릴 때 뷰모델 사전 밖에서 직접 읽는 가벼운 상태 — 화면 캐시 지문에 함께 넣는다(Track D 후속, M2).
        blogs 는 `blog_wizard_open` 과 단계 판 뷰모델, settings 는 `pages.connection_view()`(GitHub 저장소 연결 카드), posts 는 `resume_view()`(이어서 보기 줄)와
        `pages.band_view()`(병합 기다리는 글 띠)다. 모두 순수 계산이라 직렬화 예외나 무거운 호출이 없다. 그 밖의 화면은 None."""
        state = self.state
        if page == "blogs":
            wizard = getattr(self, "blog_wizard", None)
            opened = bool(getattr(self, "blog_wizard_open", False))
            return (opened, wizard.view() if opened and wizard is not None else None)
        if page == "settings":
            pages = getattr(state, "pages", None)
            return pages.connection_view() if pages is not None else None
        if page == "posts":
            pages = getattr(state, "pages", None)
            posts = getattr(state, "posts", None)
            rows = posts.data.rows if posts is not None and posts.data is not None else ()
            return (state.resume_view(), pages.band_view(rows) if pages is not None else None)
        return None

    def _view_fingerprint(self, page):
        """뷰모델 지문 — 값이 그대로면(낡음·바뀜 없음) 화면 캐시를 그대로 쓴다. 못 내면 None(다시 그린다).
        뷰모델 밖의 상태(`_page_extra_state`)도 함께 넣어, 그 값만 바뀐 뒤 돌아왔을 때 옛 캐시 위젯을 쓰지 않게 한다(Track D 후속, M2)."""
        vm = self._page_view_model(page)
        if vm is None:
            return None
        extra = self._page_extra_state(page)
        text = repr(vm) if extra is None else repr((vm, extra))
        return hashlib.blake2b(text.encode("utf-8", "replace"), digest_size=16).digest()

    def _forget_cached_fingerprint(self, page):
        """지금 화면 위젯을 다시 만들지 않고 제자리에서 바꿨을 때 — 캐시 지문을 지워 다음에 돌아올 때 새로 그리게 한다(옛 모습이 남지 않게, M2)."""
        cached = self._screen_cache.get(page)
        if cached is not None and cached["screen"] is self.screen_widget:
            cached["fingerprint"] = None

    def _finish_render(self, key):
        """화면을 바꾼 뒤 공통 마무리 — 사이드바 선택 표시·상세 창·서랍/대화상자·포커스 복원·다음 차례 배치."""
        menu = self.state.menu_key()                                             # 사이드바에는 일상 메뉴 넷만 있다 — 지금 화면이 속한 메뉴가 눌린다(오늘 할 일의 탭이면 `today`, 설정의 하위 화면이면 `settings`)
        for nav_key, button in self.nav_buttons.items():
            button.setChecked(nav_key == menu)
        self._sync_detail()
        self._sync_overlays(key)
        if key and self._modal() is None:
            self._restore_focus(key)

    def _show_cached_page(self, cached, key):
        """다시 만들지 않고 캐시한 화면 쪽을 보인다(P3 — 화면 캐시). 화면 위젯·단추 참조만 캐시에서 되살린다. 돌아온 화면은 맨 위에서 시작한다(Track D 후속, L1 — 새로 그리는 경로와 같다)."""
        updates_were_enabled = self.scroll.updatesEnabled()
        if updates_were_enabled:
            self.scroll.setUpdatesEnabled(False)                                   # 화면을 바꾸는 동안 중간 그리기를 막고, 마지막 한 번만 다시 그린다
        try:
            self.screen_widget = cached["screen"]
            self.refresh_button, self.cancel_button = cached["refresh_button"], cached["cancel_button"]
            self.screen_pages.setCurrentWidget(cached["row"])
            self.screen_pages.updateGeometry()
            self.scroll.verticalScrollBar().setValue(0)
            self._rendered_page = self.state.page
            self._finish_render(key)
        finally:
            if updates_were_enabled:
                self.scroll.setUpdatesEnabled(True)
        self._relayout_timer.start(0)                                         # 새 위젯이 보이고 글꼴이 입혀진 다음 한 번 더 배치를 맞춘다

    def render(self):
        """뷰모델로 본문을 다시 만든다. 포커스가 있던 곳(`focus_key`)과 스크롤 위치를 지켜서, 키보드로 칩을 눌러도 자리를 잃지 않는다.
        화면 캐시(P3): 다른 화면에서 돌아왔을 때 그 화면의 뷰모델 지문이 지난번과 같으면(바뀐 것 없음) `screen_pages`(QStackedWidget)에 둔 지난 위젯을 다시 만들지 않고 보인다.
        같은 화면의 다시 그리기와 바뀐 화면은 그대로 `SCREEN_BUILDERS` 로 전부 새로 만든다(전체 재생성 경로 유지)."""
        state = self.state
        page = state.page
        if page == "drafts":
            self._ref_links_sync()                                                # 초안 화면의 고정 레퍼런스 칩 — 저장한 링크를 읽어 둔다(읽기뿐 — 파일이 없으면 기본 링크만 보인다)
        key, previous = self._focus_key(), self.scroll.verticalScrollBar().value()
        previous_page = getattr(self, "_rendered_page", None)
        same_page = previous_page == page
        self._detail_layout = self.detail_layout() if state.page == "topics" else None   # 주제 후보 화면은 창의 논리 폭이 상세 창 방식(고정·서랍)과 카드 열 수를 정한다 — 고른 후보는 방식이 바뀌어도 컨트롤러에 그대로 있다
        if self._detail_layout is not None:
            state.candidates.set_layout(self._detail_layout.mode)
        self._drafts_side = draft_rules.side_by_side(self.width()) if state.page == "drafts" else None        # 초안 화면은 창의 논리 폭이 오른쪽 칸을 옆에 둘지 아래로 내릴지 정한다
        if state.page != "posts":
            self.sync_flow_bar(None)                                          # 글 상세 위 고정 줄은 글 검토에서만 있다 — 다른 화면에서는 줄을 치우고 자리를 숨긴다(글 검토는 아래 화면 만드는 함수가 본문보다 먼저 맞춘다)
        layout_key = (self._detail_layout, self._drafts_side) if page in ("topics", "drafts") else None
        cached = self._screen_cache.get(page)
        if cached is not None and previous_page is not None and not same_page and cached["layout"] == layout_key:
            fingerprint = self._view_fingerprint(page)
            if fingerprint is not None and fingerprint == cached["fingerprint"]:         # 바뀐 것 없음(dirty 아님) → 지난 화면을 그대로 쓴다
                self._show_cached_page(cached, key)
                return
        self.refresh_button = self.cancel_button = None
        widget = S.SCREEN_BUILDERS[state.page](self)                          # 화면 → 화면 만드는 함수 표(`screens.SCREEN_BUILDERS`)
        holder = QWidget()                                                    # 넓은 창에서는 본문 폭을 제한하고 가운데에 둔다
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        tabs = S.menu_tabs(self, state.page, state.settings_tab)              # 일상 메뉴의 탭 줄(D-1186) — 오늘 할 일(홈·주제 후보·글 검토) / 설정(기본·고급). 탭이 없는 화면은 None
        if tabs is not None:
            column.addWidget(tabs)
        column.addWidget(widget, 1)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        row.addWidget(holder, 1000)
        row.addStretch(1)
        page_row = QWidget()
        page_row.setLayout(row)
        holder.setMaximumWidth(K.LAYOUT["content_max"] + 2 * K.LAYOUT["page_margin"])
        old_cached = self._screen_cache.get(page)
        updates_were_enabled = self.scroll.updatesEnabled()
        if updates_were_enabled:
            self.scroll.setUpdatesEnabled(False)                               # 화면을 바꾸는 동안 중간 그리기를 막고, 마지막 한 번만 다시 그린다
        try:
            self.screen_widget = widget
            self.screen_pages.addWidget(page_row)
            self.screen_pages.setCurrentWidget(page_row)
            self.screen_pages.updateGeometry()
            if old_cached is not None and old_cached["row"] is not page_row: # 옛 화면은 바로 지우지 않고 다음 차례에 지운다 — 눌린 단추가 자기 눌림 처리 안에서 지워지면 안 된다
                self.screen_pages.removeWidget(old_cached["row"])
                old_cached["row"].setParent(None)                             # 스택의 자식에서 떼어 `findChildren`·레이아웃에 옛 화면이 남지 않게(Qt 는 removeWidget 만으로 부모를 떼지 않는다)
                old_cached["row"].deleteLater()
            self.scroll.verticalScrollBar().setValue(previous if same_page else 0)
            self._rendered_page = page
            self._screen_cache[page] = {"row": page_row, "screen": widget, "fingerprint": self._view_fingerprint(page), "layout": layout_key,
                                        "refresh_button": self.refresh_button, "cancel_button": self.cancel_button}
            self._finish_render(key)
        finally:
            if updates_were_enabled:
                self.scroll.setUpdatesEnabled(True)
        self._relayout_timer.start(0)                                         # 새 위젯이 보이고 글꼴이 입혀진 다음 한 번 더 배치를 맞춘다

    def _relayout(self):
        S.relayout_screen(self.screen_pages.currentWidget())

    def detail_layout(self):
        """창의 **논리 폭**(Qt 가 윈도 배율을 이미 나눈 값 — 물리 해상도가 아니다)이 정하는 상세 창 방식(고정·서랍)과 카드 열 수 — 규칙은 `part_rules.detail_layout`(운영자 결정 2026-11-06 확인 요청 004)."""
        return part_rules.detail_layout(max(1, self.width()))

    def _sync_detail(self):
        """주제 후보 화면의 고정 상세 창 — 고정 방식일 때만 보이고(고른 후보의 상세 또는 비었을 때의 안내), 서랍 방식이거나 다른 화면이면 숨는다."""
        layout = self._detail_layout
        if self.state.page != "topics" or layout is None or layout.mode != "fixed" or not self.state.candidates.pane_visible():
            self.detail_pane.dismiss()
            self.detail_close = None
            return
        from .candidate_screen import detail_content, detail_footer, pane_placeholder
        view = self.state.candidates.detail_view()
        if view is None:
            self.detail_pane.set_content(pane_placeholder(self.state.candidates.pane_empty()), focusable=False)
            self.detail_close = None
        else:
            content, self.detail_close = detail_content(self, view)
            self.detail_pane.set_content(content, footer=detail_footer(self, view))                    # 아래 고정 행동 줄(P4e) — `이 주제로 만들기`
        self.detail_pane.present(layout.detail_width)
        ui = getattr(self.screen_widget, "cand_ui", None)                          # Tab 순서: 본문(거르기 → 카드) 다음에 상세 창(스크롤 → 닫기 → 번호 복사)
        body = ui.grid.stops() if ui is not None and ui.grid is not None else []
        last = body[-1] if body else (ui.reset if ui is not None else None)
        chain = [widget for widget in (last, *self.detail_pane.stops()) if widget is not None]
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

    # ---- 겹쳐 뜨는 것(서랍·대화상자) ----
    def _modal(self):
        return self.dialog if self.dialog.is_open else self.drawer if self.drawer.is_open else None

    def _trap_focus(self, on, modal=None):
        """서랍·대화상자가 열려 있는 동안은 그 밖의 위젯에 Tab 이 가지 않게 한다. 다시 그려서 새로 생긴 위젯도 잡도록 여러 번 불러도 된다."""
        if on:
            for widget in self.centralWidget().findChildren(QWidget):
                if widget not in self._outside_focus and widget.focusPolicy() != Qt.NoFocus and widget is not modal and not modal.isAncestorOf(widget):
                    self._outside_focus[widget] = widget.focusPolicy()
                    widget.setFocusPolicy(Qt.NoFocus)
        else:
            for widget, policy in self._outside_focus.items():
                try:
                    widget.setFocusPolicy(policy)
                except RuntimeError:                                              # 다시 그리면서 이미 지워진 위젯
                    pass
            self._outside_focus.clear()

    def _sync_overlays(self, key=None):
        state = self.state
        view = state.drawer_view() if state.page == "home" else None
        seed_view = state.seeds_drawer_view()                                     # Seed 관리 화면의 서랍(상세·새 Seed) — 그 화면에서만 있다
        cand_view = state.candidates_drawer_view()                                # 주제 후보의 서랍 방식 상세(창 논리 폭 1366 미만) — 그 화면에서만 있다
        if seed_view is not None and view is None and not self.dialog.is_open:
            from .seed_screen import seed_drawer
            content, self.drawer_close, footer, self.seeds_drawer_ui = seed_drawer(self, seed_view)
            self.drawer.set_content(content, footer)
            self.drawer.setAccessibleName(seed_view["a11y"])                       # 서랍 틀의 읽기용 이름도 이 내용의 것이다(공통 틀의 '주제 상세' 가 아니다)
            self.drawer.scroll.setAccessibleName(seed_view["a11y"])                # 스크롤 영역도 Tab 정거장이라 이름이 있어야 한다
            if not self.drawer.is_open:
                self._drawer_return = self._drawer_return or QApplication.focusWidget()
                self.drawer.open()
            self._trap_focus(True, self.drawer)
            if key:
                self._restore_focus(key)                                           # 다시 그리기 전에 포커스가 있던 칸·단추(열쇠가 같으면)로 돌아간다
            if not self.drawer.isAncestorOf(QApplication.focusWidget()):
                self.drawer_close.setFocus(Qt.OtherFocusReason)
        elif cand_view is not None and view is None and seed_view is None and not self.dialog.is_open:
            from .candidate_screen import detail_content, detail_footer
            content, self.drawer_close = detail_content(self, cand_view)
            self.drawer.set_content(content, detail_footer(self, cand_view))                              # 서랍 방식에도 같은 아래 고정 행동 줄(P4e)
            self.drawer.setAccessibleName(cand_view["a11y"])                       # 서랍 틀의 읽기용 이름도 이 내용의 것이다
            self.drawer.scroll.setAccessibleName(cand_view["a11y"])
            if not self.drawer.is_open:
                self._drawer_return = self._drawer_return or QApplication.focusWidget()
                self.drawer.open()
            self._trap_focus(True, self.drawer)
            if not self.drawer.scroll.isAncestorOf(QApplication.focusWidget()):
                self.drawer_close.setFocus(Qt.OtherFocusReason)
        elif view is not None and not self.dialog.is_open:
            content, self.drawer_close = S.drawer_content(self, view)
            self.drawer.set_content(content)
            self.drawer.setAccessibleName(T["drawer_title"])                       # 홈의 주제 상세로 돌아오면 공통 이름으로 되돌린다(Seed 서랍이 바꿔 둔 이름을 남기지 않는다)
            self.drawer.scroll.setAccessibleName(T["drawer_title"])
            if not self.drawer.is_open:
                self._drawer_return = self._drawer_return or QApplication.focusWidget()
                self.drawer.open()
            self._trap_focus(True, self.drawer)
            if not self.drawer.scroll.isAncestorOf(QApplication.focusWidget()):
                self.drawer_close.setFocus(Qt.OtherFocusReason)
        elif view is None and seed_view is None and cand_view is None and self.drawer.is_open:
            self.drawer.dismiss()
            if not self.dialog.is_open:
                self._trap_focus(False)

    def close_drawer(self):
        opened = self.state.close_drawer()
        if opened is None:
            return
        self.render()
        target = self._drawer_return
        self._drawer_return = None
        self._restore_focus(opened if opened.startswith(("seed:", "cand:")) else "detail:" + opened)
        if QApplication.focusWidget() is None and target is not None:
            target.setFocus(Qt.OtherFocusReason)

    def open_drawer(self, topic_id):
        if self.state.open_drawer(topic_id):
            self._drawer_return = QApplication.focusWidget()
            self.render()

    def show_dialog(self, title, body, ok=None, cancel=None, on_ok=None, danger=False, safe_focus=False, on_cancel=None):
        """가운데 대화상자 — 제목·본문·단추. 처음 포커스는 기본 단추에 있고 Esc·취소로 닫는다. `danger` 면 확인 단추가 위험 단추(최종 삭제 확인 — 빨간 배경)이고, `safe_focus` 면 처음 포커스가 취소에 있다(Enter 를 잘못 눌러도 지워지지 않는다).
        열린 확인창을 다른 대화상자로 **바꿀 때**는 옛 확인창이 확인 없이 닫힌 셈이라 옛 `on_cancel` 을 먼저 부른다('확인창을 보였다' 표시를 거둔다 — 안 그러면 표시가 남아 확인 없이 쓰기가 시작될 수 있다). 새 대화상자가 같은 `on_cancel`(같은 표시)을 이어받으면 부르지 않는다 — 방금 켠 표시를 거두지 않으려고."""
        previous, self._dialog_on_cancel = self._dialog_on_cancel, None
        if previous is not None and previous != on_cancel:
            previous()
        self.dialog.clear()
        self.dialog.setAccessibleName(title)
        self.dialog.layout_.addWidget(UI.label(title, "h2", wrap=True))
        self.dialog.layout_.addWidget(UI.DialogBody(body))                          # 본문은 창에 다 들어가면 그대로, 낮은 창에서만 스크롤(검증 Q PQ-16)
        row = QHBoxLayout()
        row.addStretch(1)
        no = None
        if cancel:
            no = UI.Button("secondary", cancel, focus_key="dialog-cancel")
            no.clicked.connect(lambda _=False: self.close_dialog())
            row.addWidget(no)
        self._dialog_on_cancel = on_cancel
        yes = UI.Button("danger" if danger else "primary", ok or T["ok"], focus_key="dialog-ok")
        yes.clicked.connect(lambda: (self.close_dialog(confirmed=True), on_ok() if on_ok else None))
        row.addWidget(yes)
        self.dialog.layout_.addLayout(row)
        self._dialog_return = QApplication.focusWidget()
        self.dialog.present()
        self._trap_focus(True, self.dialog)
        first = no if (safe_focus and no is not None) else yes
        first.setFocus(Qt.OtherFocusReason)
        self.dialog_default = first

    def show_choice_dialog(self, title, body, choices, *, first="", on_cancel=None):
        """여러 갈래 확인창(떠나기·앱 닫기 앞의 `저장 / 저장 안 하고 나가기 / 계속 고치기`) — `choices` 는 `(열쇠, 글, 종류, 함수)` 의 나열이고 종류는 `primary`·`secondary`·`danger` 다. 단추를 누르면 창이 닫히고 그 단추의 함수가 불린다
        (함수가 None 인 단추 — `계속 고치기` — 는 취소·Esc 와 같아 `on_cancel` 이 불린다). 처음 포커스는 `first` 열쇠의 단추다. 열린 확인창을 바꿀 때 옛 `on_cancel` 을 먼저 부르는 규칙은 `show_dialog` 와 같다."""
        previous, self._dialog_on_cancel = self._dialog_on_cancel, None
        if previous is not None and previous != on_cancel:
            previous()
        self.dialog.clear()
        self.dialog.setAccessibleName(title)
        self.dialog.layout_.addWidget(UI.label(title, "h2", wrap=True))
        self.dialog.layout_.addWidget(UI.DialogBody(body))                          # 본문은 창에 다 들어가면 그대로, 낮은 창에서만 스크롤(검증 Q PQ-16)
        row = QHBoxLayout()
        row.addStretch(1)
        buttons = {}
        for key, label, kind, handler in choices:
            button = UI.Button(kind, label, focus_key="dialog-" + key)
            if handler is None:
                button.clicked.connect(lambda _=False: self.close_dialog())
            else:
                button.clicked.connect(lambda _=False, handler=handler: (self.close_dialog(confirmed=True), handler()))
            buttons[key] = button
            row.addWidget(button)
        self._dialog_on_cancel = on_cancel
        self.dialog.layout_.addLayout(row)
        self._dialog_return = QApplication.focusWidget()
        self.dialog.present(width=CHOICE_DIALOG_WIDTH)
        self._trap_focus(True, self.dialog)
        target = buttons.get(first) or next(iter(buttons.values()))
        target.setFocus(Qt.OtherFocusReason)
        self.dialog_default = target

    def close_dialog(self, confirmed=False):
        if not self.dialog.is_open:
            return
        callback, self._dialog_on_cancel = self._dialog_on_cancel, None
        self.dialog.dismiss()
        self._trap_focus(False)
        if self.drawer.is_open:                                                   # 홈 서랍만이 아니라 Seed·후보 서랍이 열려 있어도 확인창을 닫으면 다시 서랍 안에 가둔다
            self._trap_focus(True, self.drawer)
        target, self._dialog_return = self._dialog_return, None
        if target is not None:
            try:
                target.setFocus(Qt.OtherFocusReason)
            except RuntimeError:
                pass
        if callback is not None and not confirmed:                                    # 취소·Esc 로 닫았다 — 확인 없이 닫았음을 알린다
            callback()

    def show_sample_info(self, screen="home"):
        """'예시 데이터' 설명 — 화면마다 보이는 것이 달라 설명도 그 화면 것이다(홈은 주제·숫자, 설정은 키 이름·사용량 숫자)."""
        self.show_dialog(T["sample_dialog_title"], {"settings": T["conn_sample_dialog_body"], "blogs": T["blogs_sample_dialog_body"], "seed": T["seeds_sample_dialog_body"], "topics": T["cand_sample_dialog_body"], "posts": T["post_sample_dialog_body"], "history": T["hist_sample_dialog_body"], "drafts": T["drf_sample_dialog_body"]}.get(screen, T["sample_dialog_body"]))

    # ---- 첫 실행 연결 마법사 (결정 D-1204) ----
    def _onboarding_provider(self):
        """첫 실행 마법사를 기억하는 공급자 — 진짜 앱(`ServiceHomeProvider`)에만 `onboarding_done` 이 있다. 가짜 공급자·예시 화면은 None 이라 저절로 열리지 않는다."""
        provider = self.state.provider
        return provider if callable(getattr(provider, "onboarding_done", None)) else None

    def onboarding_needed(self):
        """앱을 열 때 마법사를 저절로 보여야 하나 — 아직 마치지 않았을 때만 참. 공급자를 읽지 못하면 거짓(앱 시작을 막지 않는다)."""
        provider = self._onboarding_provider()
        if provider is None:
            return False
        try:
            return not provider.onboarding_done()
        except Exception:                                                              # noqa: BLE001 - 마법사를 못 정해도 앱은 그대로 연다(설정에서 다시 열 수 있다)
            return False

    def show_onboarding(self, step=0):
        """첫 실행 연결 마법사를 연다 — 앱을 처음 켰을 때와 설정의 `연결 마법사 다시 열기` 가 같은 길로 들어온다(마친 뒤에도 다시 보인다)."""
        self._onboarding = Onboarding(step)
        self._onboarding_step()

    def _onboarding_step(self):
        """지금 단계를 기존 확인창 틀(`show_choice_dialog`)에 그린다 — 단추는 `이전`·`건너뛰기`·바로 갈 화면·`다음`(마지막은 `마치기`)."""
        onboarding = getattr(self, "_onboarding", None)
        if onboarding is None:
            return
        vm = onboarding.view()
        choices = [(button["key"], button["text"], button["kind"], functools.partial(self._onboarding_pressed, button["key"])) for button in vm["buttons"]]
        self.show_choice_dialog(vm["title"], vm["body"], choices, first="finish" if vm["last"] else "next", on_cancel=self._onboarding_closed)
        self.dialog.setAccessibleName(vm["a11y"])

    def _onboarding_closed(self):
        """Esc·취소로 닫혔다 — 저장하지 않고 마법사 자리만 거둔다(건너뛰기와 같다)."""
        self._onboarding = None

    def _onboarding_pressed(self, key):
        """마법사 단추 — `이전`·`다음`은 같은 확인창 틀을 다시 그리고, `건너뛰기`는 저장 없이 닫고(이미 닫혔다), `마치기`는 공급자에 적고, 바로 갈 화면은 그 화면으로 옮긴다."""
        onboarding = getattr(self, "_onboarding", None)
        if onboarding is None:
            return
        if key == "prev":
            if onboarding.back():
                self._onboarding_step()
        elif key == "next":
            if onboarding.advance():
                self._onboarding_step()
        elif key == "action":
            action = onboarding.action()
            self._onboarding = None
            if action["screen"] in ("blogs", "settings"):
                self.go(action["screen"])
        elif key == "finish":
            self._onboarding = None
            if onboarding.finish():
                provider = self._onboarding_provider()
                try:
                    saved = bool(provider is not None and provider.mark_onboarding_done())
                except Exception:                                                      # noqa: BLE001 - 저장 실패는 한 줄로만 알린다
                    saved = False
                if not saved:
                    self.notify(T["onb_save_failed"])
        else:                                                                           # 건너뛰기 — 저장하지 않는다(다음에 앱을 열면 다시 보인다)
            self._onboarding = None

    def escape(self):
        if self.post_edit_escape():                                               # 글 검토에서 글을 고치는 중이면 Esc 는 `취소` 와 같다(고친 곳이 있으면 세 갈래 확인창 — POSTEDIT, D-1060). 확인창·대화가 떠 있으면 아래의 창 닫기가 먼저다
            return
        if self.dialog.is_open:
            if self.post_pages_form is not None:                                  # 글 검토의 Pages 값 대화는 Esc 가 `취소` 와 같다
                self.post_pages_cancel()
                return
            if self.post_record_form is not None:                                 # 글 검토의 발행 주소 기록 대화도 Esc 가 `취소` 와 같다(글 흐름 1b)
                self.post_record_cancel()
                return
            if self.post_import_form is not None:                                 # 글 가져오기 대화는 Esc 도 `취소` 단추와 같은 확인을 거친다(입력한 글을 조용히 버리지 않는다)
                self.post_import_escape()
                return
            if self.references_form is not None:                                  # 참고 글 보관함은 Esc 도 닫기 단추와 같은 확인을 거친다(저장 안 한 변경을 조용히 버리지 않는다)
                self.references_escape()
                return
            if self.ref_links_form is not None:                                   # 고정 레퍼런스 관리도 Esc 는 닫기 단추와 같다(지우기 확인이 있으면 그만둔다)
                self.reflinks_escape()
                return
            if self.photo_form is not None:                                       # 사진 정리는 Esc 도 닫기 단추와 같다(확인 줄이 있으면 먼저 그것을 그만둔다)
                self.photos_escape()
                return
            if self.image_request_form is not None:                              # 크루 이미지 요청 확인 창은 Esc 도 그만두기와 같다
                self.close_dialog()
                return
            if self.photo_draft_form is not None:                                  # 사진으로 글감 만들기 확인 창은 Esc 도 그만두기와 같다
                self.close_dialog()
                return
            self.close_dialog()
        elif self.drawer.is_open or not self._escape_page():                          # 서랍이 열려 있으면 서랍이 먼저고, 아니면 그 화면의 한 단계 위(글 상세 → 목록·블로그 종류 고르기 → 닫기)다(NAV, D-1050)
            self.close_drawer()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout_timer.start(RELAYOUT_AFTER_RESIZE_MS)                  # 끌어 바꾸는 동안은 미루고 멈춘 뒤 한 번만
        if self.state.page == "topics" and self._detail_layout is not None and self.detail_layout() != self._detail_layout:
            self.render()                                                      # 상세 창 방식·카드 열 수가 바뀌는 문턱(논리 폭 1600·1366)을 넘었다 — 고른 후보는 컨트롤러가 들고 있어 그대로다
        elif self.state.page == "drafts" and self._drafts_side is not None and draft_rules.side_by_side(self.width()) != self._drafts_side:
            self.render()                                                      # 오른쪽 칸을 옆에 둘지 아래로 내릴지 바뀌는 문턱(논리 폭 1280)을 넘었다 — 제목·본문·고친 내용은 컨트롤러가 들고 있어 그대로 다시 놓인다
        self.drawer.place()
        if self.dialog.is_open:
            self.dialog.place()
        if self.toast.isVisible():
            self.toast.place()

    # ---- 동작 ----
    def notify(self, message, level=None):
        """안내(토스트)를 보인다 — `level` 이 `info`·`warning`·`error` 면 토스트에 그 상태색 줄이 함께 보인다(POLISH-1 PQ-25). 그 밖에는 예전 모양이다."""
        if message:
            self.toast.show_message(message, level)

    def _notify_restoring(self):
        """복원(또는 안전 사본으로 되돌리기)이 도는 동안 저장을 시작하지 못했다 — 한 줄로만 알린다(F030). 입력한 내용은 그대로이고 복원이 끝난 뒤에 다시 누르면 된다."""
        self.notify(T["backup_blocks_save"])

    def _sync_nav_checks(self):
        """사이드바 메뉴 단추의 눌림 표시를 지금 화면에 맞춘다(눌렀지만 확인창에서 막혔을 때 누른 단추가 눌린 채로 남지 않게). 지금 화면이 속한 메뉴 단추 하나만 눌린다."""
        menu = self.state.menu_key()
        for nav_key, button in self.nav_buttons.items():
            button.setChecked(nav_key == menu)

    def open_settings_tab(self, tab):
        """설정 탭(기본·고급)을 연다 — 설정 화면 위 탭 줄의 단추가 이리로 온다(D-1186). 탭 줄은 설정 화면에만 있다.
        기본 탭을 고르면 기본 내용을, 고급 탭을 고르면 고급 내용(관심 주제·블로그 관리 화면으로 가는 길)을 보인다. 다시 누르면 그 탭을 맨 위에서 다시 그린다."""
        if self.state.page != "settings" or not self.state.set_settings_tab(tab):
            return
        self._rendered_page = None                                                      # 탭을 바꾸었거나 다시 눌렀다 — 스크롤은 맨 위부터
        self.render()
        self._sync_nav_checks()

    @_marks_follow_screen
    def go(self, key, force=False, arrive=None):
        """화면을 옮긴다. 초안 작성 화면에서 고친 내용이 사라지는 이동이면 확인창이 먼저다(처음 포커스는 취소 — `그래도 이동` 을 눌러야 `force` 로 옮긴다). 고친 곳이 없으면 바로 옮기고 초안은 메모리에서 지운다.
        `arrive` 는 옮겨 **도착한 뒤에만** 한 번 부르는 선택 함수다(BRIDGE, D-1070 — 초안 화면의 `글 검토로 보내기` 가 글 검토에서 채워진 가져오기 창을 여는 데 쓴다). 확인창·`root_guard`·`RESETS` 의 길은 그대로 지나가고(`arrive` 는 확인창의 `그래도 이동`·`저장 안 하고 나가기`·`저장` 뒤의 이동에도 함께 실린다),
        `계속 고치기`·취소·막힘으로 옮기지 못하면 부르지 않으며 어디에도 남지 않는다(상태로 두지 않아 낡은 `arrive` 가 다음 이동에 끼어들 수 없다).
        **지금 보는 메뉴를 다시 누르면 그 메뉴의 첫 화면으로 간다**(NAV, D-1050 — `_go_root`). 그때도 가면 사라지는 입력(고친 초안·열린 Seed 서랍·열린 블로그 폼)이 있으면 확인창이 먼저고(`root_guard`),
        사이드바의 선택 표시는 어느 길로 끝나든 늘 지금 화면과 같다(맨 끝의 `_sync_nav_checks` 와, 그리다 예외가 나도 부르는 `_marks_follow_screen`).
        글 고치기 저장이 도는 중이면(POSTEDIT, D-1065) 어느 메뉴도 — 같은 메뉴도 — 옮기지 않고 안내만 한다(끝난 뒤 다시 누른다. 확인창의 `저장` 으로 시작한 저장은 끝나면 스스로 이어서 옮긴다).
        사이드바는 일상 메뉴 넷(오늘 할 일·글쓰기·발행 기록·설정)의 열쇠를 넘긴다 — 메뉴 열쇠는 화면 열쇠로 바꿔 부른다(`AppState.resolve_key`, D-1186: 오늘 할 일은 지금 보는 탭 그대로라 다시 누르면 그 화면의 첫 화면으로, 설정은 늘 설정 화면으로). 탭·링크는 화면 열쇠를 그대로 넘긴다."""
        if not force and self.state.page == "posts" and self.state.posts.pending_edit():
            self.notify(T["post_busy"])
            return                                                                    # 선택 표시는 `_marks_follow_screen` 이 이 길에서도 지금 화면에 맞춘다
        if not force and self.state.page == "blogs" and getattr(self, "blog_wizard_open", False):
            if key == "blogs":                                                    # 같은 메뉴 다시 누르기 — 단계 판은 첫 단계부터(쓴 내용이 사라지면 확인창이 먼저다, UXREG-B)
                def restart_wizard():
                    self.blog_wizard.send("restart")
                    self.render()
                    self._sync_nav_checks()
                self._wizard_guard(restart_wizard)
                self._sync_nav_checks()
                return
            if key != "blogs":                                                    # 블로그 관리를 떠난다 — 단계 입력이 사라지면 확인창이 먼저다
                if not self._wizard_guard(lambda: self.go(key, force=True, arrive=arrive)):
                    self._sync_nav_checks()
                    return
                return
        key = self.state.resolve_key(key)                                           # 메뉴 열쇠 → 그 메뉴의 첫 화면 열쇠(화면 열쇠는 그대로, D-1186). 위의 저장 중·블로그 단계 판은 글자 그대로의 화면 열쇠만 본다
        if not force:
            self._photos_flush()                                                  # 떠나기 질문이 사진 정리 창을 치우기 전에 치는 중인 글을 넘긴다(취소해도 글이 남게 — 검증 S U-10)
        dialog = None if force else self.state.leave_guard(key)
        if dialog is None and not force:
            dialog = self.state.root_guard(key)                                   # 같은 메뉴를 다시 눌렀을 때만 있다 — 첫 화면으로 가면 사라지는 입력이 있으면 확인창이 먼저다
        if dialog is not None:
            self._sync_nav_checks()
            leave_now = lambda: self.go(key, force=True, arrive=arrive)               # 두 갈래의 `그래도 이동` 과 세 갈래의 `저장 안 하고 나가기`·`저장` 뒤의 이동이 함께 쓰는 한 곳(`arrive` 도 함께 실린다)
            if "root" in dialog:                                                       # Seed 서랍·블로그 폼의 세 갈래(저장 / 저장 안 하고 나가기 / 계속 쓰기) — 초안 작성의 확인창은 아래 그대로다
                self._show_root_choices(dialog, leave_now)
            elif "choices" in dialog:                                                  # 저장 기능이 있으면 세 갈래(저장 / 저장 안 하고 나가기 / 계속 고치기)
                self._show_leave_choices(dialog, ("leave", leave_now))
            else:
                self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=leave_now, safe_focus=True, on_cancel=self.state.drafts.discard_leave)
            return
        if self.state.nav_kind(key) == "same":                                      # 지금 보는 메뉴를 다시 눌렀다 — 반응 없이 두지 않고 그 메뉴의 첫 화면으로 간다
            if self._go_root(key, force=force) and arrive is not None:
                arrive()
            self._sync_nav_checks()
            return
        previous_page = self.state.page
        if self.state.nav(key, force=force):
            self.close_drawer_silently()
            if key == "settings":                                                     # 설정 화면은 열 때마다 읽는다(이미 읽는 중이면 그대로 둔다) — 읽기는 작업 스레드에서. 백업 목록도 따로 읽는다(읽기만 — 폴더를 만들지 않는다)
                self.state.set_settings_tab("basic")                                  # 설정에 들어오면 늘 기본 탭부터(고급 탭은 탭을 눌러 연다, D-1186)
                self.state.start_conn_load(**self.conn_bridge.callbacks())
                if self.state.backups is not None:
                    self.state.backups.start_load(**self.backups_bridge.callbacks())
                self._pages_opened()                                                      # 'GitHub 저장소' 카드의 연결 구역이 쓸 연결 정보(파일만 읽는다 — 올리기 스위치가 닫힌 판은 읽지 않는다)
            elif key == "blogs":                                                      # 블로그 관리 화면도 열 때마다 읽는다(읽기만 — 파일도 폴더도 만들지 않는다). 쓰는 중이면 읽지 않는다
                self.blog_wizard_menu_entered()                                       # 다시 들어오면 단계 판은 첫 단계부터, 등록한 블로그가 없으면 단계 판을 연다(UXREG-B)
                self.state.blogs.start_load(**self.blogs_bridge.callbacks())
                self.blogger_state_wanted()                                               # Blogger 폼의 '내 블로그 가져오기' 가 로그인 여부를 알려면 연결 상태가 필요하다 — 스위치가 열려 있고 아직 읽지 않았으면 파일만 읽는다(접속 0)
            elif key == "seed":                                                       # Seed 관리 화면도 열 때마다 읽는다(읽기만). 쓰는 중이면 읽지 않는다
                self.state.seeds.start_load(**self.seeds_bridge.callbacks())
            elif key == "topics":                                                     # 주제 후보 화면도 열 때마다 읽는다(읽기만 — 열기만으로는 아무것도 만들지 않는다). 만드는 중이면 읽지 않는다
                self.state.candidates.start_load(**self.cand_bridge.callbacks())
            elif key == "posts":                                                      # 글 검토 화면도 열 때마다 목록(과 열어 둔 글)을 읽는다(읽기만 — 파일도 폴더도 만들지 않는다). 쓰는 중이면 읽지 않는다
                self._posts_opened()
                self._pages_opened()                                                      # 'GitHub 에 올리기' 구역과 병합 기다리는 띠가 쓸 연결 정보(파일만 읽는다 — 올리기 스위치가 닫힌 판은 읽지 않는다)
            elif key == "history":                                                    # 발행 기록 화면도 열 때마다 목록(과 펼쳐 둔 작업 로그)을 읽는다(읽기만 — 파일도 폴더도 만들지 않는다)
                self._history_opened()
            elif key == "drafts":                                                     # 글쓰기 화면을 열면 후보·목록·저장한 초안을 읽는다(읽기만 — 저장 기능이 있는 공급자만). 단일 스텝 ① 주제·레퍼런스부터
                if self.state.candidates.data is None and not self.state.candidates.loading:
                    self.state.candidates.start_load(**self.cand_bridge.callbacks())
                if self.state.posts.data is None and not self.state.posts.loading:
                    self.state.posts.start_load(**self.posts_bridge.callbacks())
                if self.state.drafts.state == "empty":
                    self._start_saved_list(render=False)
            if previous_page == "blogs" and key != "blogs":
                self.blog_wizard_menu_left()
            self.render()
            if key == "drafts":
                self._resume_crew_polling()                                           # 글쓰기 화면에 다시 들어왔다 — 대기·진행 중인 크루 요청의 5초 확인을 다시 켠다(D-1206)
            if arrive is not None:                                                    # 도착했다 — 도착한 화면에서 할 일(가져오기 창 열기)은 화면을 그린 뒤에 한다
                arrive()
        self._sync_nav_checks()                                                       # 어느 길로 끝나든(옮겼다·막혔다·모르는 메뉴) 선택 표시는 지금 화면과 같다

    def close_drawer_silently(self):
        self.state.close_drawer(silent=True)
        self.drawer.dismiss()
        self._trap_focus(False)

    def copy(self, text):
        """클립보드에 복사하고 성공 여부를 돌려준다(실패하면 안내만 하고 앱은 계속된다)."""
        try:
            return bool(self._clipboard(text))
        except Exception:                                                         # 클립보드를 못 쓰는 환경 — 입력한 글은 오류에 담지 않는다
            return False

    def copy_credit(self, credit):
        """사진 출처 두 줄 복사 + `출처 복사됨` 안내."""
        if self.copy(credit.copy_text()):
            self.notify(T["credit_copied"])
        else:
            self.notify(T["credit_failed"])

    def _read_environment(self):
        """진단 정보에 넣을 이 PC 의 값 둘 — Windows 빌드 번호와 **이 창이 놓인 화면**의 배율(%, Qt 의 `devicePixelRatio`). 읽기만 하고 못 읽으면 None(글에는 `unknown`) — 어떤 실패도 복사를 막지 않는다."""
        try:
            screen = self.screen() or QGuiApplication.primaryScreen()
            ratio = screen.devicePixelRatio() if screen is not None else None
        except Exception:                                                              # 화면을 알 수 없는 환경 — 배율만 빠진다
            ratio = None
        return {"windows_build": diagnostics.windows_build_number(), "scale_percent": diagnostics.scale_percent(ratio)}

    def copy_diagnostics(self):
        """`진단 정보 복사`(설정 > 정보 카드, 설정 화면이 오류일 때 오류 카드 아래의 정보 카드; L3, D-539) — 앱 버전·빌드 정보·윈도 빌드 번호·화면 배율·마지막 오류 코드뿐인 글(`ui/core/diagnostics.py`)을
        **기존 복사 길**(`copy`)로 클립보드에 쓰고 알린다 → 복사했으면 True. 글은 누르는 순간에 만든다(마지막 오류 코드가 그때의 것이게). 새 파일 쓰기·외부 접속은 없다. 클립보드를 못 쓰면 `복사하지 못했어요` 안내만 하고 앱은 계속된다."""
        try:
            read = dict(self._environment() or {})
        except Exception:                                                              # 값을 못 읽으면 그 칸만 `unknown` 이다
            read = {}
        copied = self.copy(self.state.diagnostic_report(read.get("windows_build"), read.get("scale_percent")))
        if copied:
            self.notify(T["diag_copy_done"])
        else:
            self.notify(T["diag_copy_failed"], "error")
        return copied

    # ---- 불러오기(작업 스레드) ----
    def reload(self, *_):
        job = self.state.start_load(**self.bridge.callbacks())
        if job is None:
            self.notify(T["load_busy"])
            return False
        self.render()
        return True

    def cancel_load(self):
        """불러오기를 취소한다 — 서비스 호출 하나가 도는 동안은 끊을 수 없어 일은 끝까지 가지만(늦게 끝난 결과는 작업 쪽이 버린다), 화면은 **바로** 보이던 모습으로 돌아간다(몇 초 동안 '불러오는 중' 에 멈춰 있지 않게).
        그렇게 먼저 풀고 안내했으면 일이 나중에 끝나며 보내는 취소 신호는 무시한다(`_on_cancelled`) — 안 그러면 몇 초 뒤에 같은 안내가 다시 뜨고 화면이 한 번 더 그려진다. 같은 일에 또 눌러도 안내는 한 번뿐이다."""
        self.state.cancel_load()
        if self.state.loading and not self._cancel_released:
            self._cancel_released = True
            self._guarded(self._show_cancelled)

    # 작업 스레드가 보내 온 결과를 받는 화면 스레드 슬롯 셋 — 안에서 예외가 나도(이상한 데이터 …) '불러오는 중' 에 멈추지 않고 오류 상태로 바꾼다(`_guarded`)
    def _on_loaded(self, data):
        self._cancel_released = False                                                  # 일이 끝났다(취소 신호는 이제 오지 않는다)
        self._guarded(self._show_loaded, data)

    def _on_failed(self, failure):
        self._cancel_released = False
        self._guarded(self._show_failed, failure)

    def _on_cancelled(self):
        released, self._cancel_released = self._cancel_released, False
        if not released:                                                               # 취소를 눌렀을 때 이미 화면을 풀고 안내했으면 늦게 끝난 일의 취소 신호는 무시한다(안내·다시 그리기를 두 번 하지 않는다)
            self._guarded(self._show_cancelled)

    def _show_loaded(self, data):
        self.state.apply_home(data)
        self.render()

    def _show_failed(self, failure):
        self.state.apply_failure(failure, self.clock.now())
        self.render()

    def _show_cancelled(self):
        self.state.apply_cancelled()
        self.render()
        self.notify(T["load_cancelled"])

    # ---- 설정 화면(연결 관리) 읽기 — 홈 불러오기와 같은 틀(작업 스레드·시그널·슬롯 보호), 이름만 따로다 ----
    def read_connections(self):
        """앱이 열릴 때(`autoload`) **한 번** — 설정 화면이 쓰는 것과 같은 읽기(`ConnectionsProvider.load_connections`, 읽기 전용: 모든 보관함 상태에서 전후 파일이 같다 — `test_ui_c1d_core`)를 작업 스레드에서 해
        홈의 `연결 상태` 한 줄이 값을 갖게 한다. 이미 읽는 중이면 아무것도 하지 않고 안내도 하지 않는다. 읽지 못하면 그 한 줄만 `연결 상태를 읽지 못했어요.` 가 되고 홈의 나머지는 그대로다.
        홈의 다시 불러오기는 연결 정보를 다시 읽지 않는다(설정 화면을 열 때마다 새로 읽는다 — 한계는 D-203)."""
        return self.state.start_conn_load(**self.conn_bridge.callbacks()) is not None

    def reload_connections(self, *_):
        """설정 화면의 연결 정보를 다시 읽는다(작업 스레드 — 보관소 읽기도 거기서). 이미 읽는 중이면(중복 클릭) 안내만 한다. 키를 쓰는 중에는 읽지 않는다(쓰는 도중의 파일을 읽어 낡은 값이 남지 않게)."""
        if self.state.keys.busy:
            self.notify(T["keys_busy"])
            return False
        job = self.state.start_conn_load(**self.conn_bridge.callbacks())
        if job is None:
            self.notify(T["load_busy"])
            return False
        self.render()
        return True

    def set_group_open(self, key, opened):
        """접이식을 펴고 접은 것을 기억한다(파일에는 쓰지 않는다). 화면은 이미 바뀌었으므로 다시 그리지 않는다."""
        self.state.set_group_open(key, opened)

    def _on_conn_loaded(self, data):
        self._guarded(self._show_conn_loaded, data, recover=self._recover_conn)

    def _on_conn_failed(self, failure):
        self._guarded(self._show_conn_failed, failure, recover=self._recover_conn)

    def _on_conn_cancelled(self):
        self._guarded(self._show_conn_cancelled, recover=self._recover_conn)

    # ---- 앱을 열 때 만료된 연결 자동 시험 — 작업 스레드에서 한 번, 시작을 막지 않는다 ----
    def _hold_for_auto_check(self, data):
        """앱을 열 때 읽은 연결 정보에 자동 시험할 후보(만료·미시험)가 있으면 **잠시 붙잡고** 자동 시험을 시작한다 — 시험이 실제로 실패하기 전에는 경고를 보이지 않게 한다.
        시험이 끝나 연결 정보를 다시 읽으면 그 결과를 반영한다. 시험이 도는 동안 들어온 다른 읽기 결과도 그때까지 붙잡아 둔다. → 붙잡았으면 True"""
        if self._startup_step is None:                                                 # 시험·예시처럼 자동으로 열리지 않은 창은 하지 않는다(앱 시작 때 한 번)
            return False
        if self.state.conn_auto_running:
            self._pending_conn = (data, self.clock.now())
            return True
        if not self.state.auto_check_wanted(data):
            return False
        job = self.state.start_auto_conn_check(**self.auto_bridge.callbacks())
        if job is None:
            return False
        self._pending_conn = (data, self.clock.now())
        self._render_connections()
        return True

    def _on_auto_loaded(self, summary):
        self._guarded(self._show_auto_done, summary, recover=self._recover_auto)

    def _on_auto_failed(self, failure):
        self._guarded(self._show_auto_failed, failure, recover=self._recover_auto)

    def _on_auto_cancelled(self):
        self._guarded(self._show_auto_cancelled, recover=self._recover_auto)

    def _show_auto_done(self, summary):
        pending, self._pending_conn = self._pending_conn, None
        notice = self.state.apply_auto_check(summary)
        if notice:                                                                     # 실제 시험 실패일 때만 경고를 보인다 — 성공하면 조용히 갱신한다
            self.notify(notice, "warning")
        if summary is not None and getattr(summary, "tested", ()):                     # 시험이 항목을 바꿨다 — 새 상태를 읽어 `연결됨`/경고로 갱신한다
            job = self.state.start_conn_load(**self.conn_bridge.callbacks())
            if job is None and pending is not None:
                self.state.apply_connections(pending[0], pending[1])
            self._render_connections()
            return
        if pending is not None:                                                        # 시험한 항목이 없으면 붙잡아 둔 값을 그대로 반영한다
            self.state.apply_connections(pending[0], pending[1])
        self._render_connections()

    def _show_auto_failed(self, failure):
        pending, self._pending_conn = self._pending_conn, None
        self.state.conn_auto_started = True
        self.state.conn_auto_notice = T["conn_auto_warn"]
        if pending is not None:
            self.state.apply_connections(pending[0], pending[1])
        self._render_connections()
        self.notify(T["conn_auto_warn"], "warning")

    def _show_auto_cancelled(self):
        pending, self._pending_conn = self._pending_conn, None
        self.state.conn_auto_started = True
        if pending is not None:
            self.state.apply_connections(pending[0], pending[1])
        self._render_connections()

    def _recover_auto(self, error):
        report_unexpected(type(error), error)
        pending, self._pending_conn = self._pending_conn, None
        self.state.conn_auto_started = True
        if pending is not None:
            self.state.apply_connections(pending[0], pending[1])
        try:
            self._render_connections()
        except Exception:
            self.notify(T["job_failed"])

    def _render_connections(self):
        """연결 정보를 받은 뒤 다시 그린다 — 그 값을 쓰는 화면(설정, 그리고 홈의 `연결 상태` 한 줄 — UI-C1d)을 보는 중일 때만. 설정 화면에서 홈으로 빨리 돌아와도 읽는 중이던 홈의 한 줄이 '읽고 있어요' 에 멈추지 않는다."""
        if self.state.page in ("settings", "home"):
            self.render()

    def _show_conn_loaded(self, data):
        if self._hold_for_auto_check(data):
            return
        self.state.apply_connections(data, self.clock.now())
        self._reload_after_keys()                                                     # 쓰기가 끝났을 때 이미 돌고 있던 읽기였다면 그 읽기는 쓰기 전 값일 수 있어 한 번 더 읽는다
        self._render_connections()
        self._give_key_focus()
        self._api_card_wizard_ready()                                                 # 블로그 추가 단계가 카드 만들기를 기다렸으면 새 값으로 입력 창을 연다

    def _show_conn_failed(self, failure):
        self.state.apply_conn_failure(failure, self.clock.now())
        self._reload_after_keys()
        self._render_connections()
        self._give_key_focus()
        self._api_card_wizard_abandon()

    def _show_conn_cancelled(self):
        self.state.apply_conn_cancelled()
        self._reload_after_keys()
        self._render_connections()
        self._give_key_focus()
        self._api_card_wizard_abandon()

    def _recover_conn(self, error):
        """설정 화면의 슬롯에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 오류 상태로(예외 이름만 진단 정보에). 오류 화면마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)
        self.state.apply_conn_unexpected(error, self.clock.now())
        self._api_card_wizard_abandon()                                              # 단계가 카드 만들기를 기다렸으면 여기서 접는다 — 슬롯이 남아 다음 읽기 성공 때 뒤늦게 창이 열리지 않게
        try:
            self._render_connections()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 블로그 관리 화면(P4b) — 읽기는 작업 스레드, 쓰기(저장·복제·삭제)는 사용자가 눌렀을 때만 따로 시작하는 작업. 고르기·고치기는 파일에 닿지 않는다 ----
    def reload_blogs(self, *_):
        """프로필을 다시 읽는다(읽기만). 이미 읽는 중이거나 쓰는 중이면 안내만 한다."""
        job = self.state.blogs.start_load(**self.blogs_bridge.callbacks())
        if job is None:
            self.notify(T["load_busy"])
            return False
        self.render()
        return True

    def _render_blogs(self):
        if self.state.page == "blogs":                                               # 다른 화면을 보는 중이면 값만 받아 두고 다시 그리지 않는다
            self.render()

    def _live_blogs(self):
        """칸을 고친 뒤 — 화면을 다시 그리지 않고 오류 글·단추·카드 표시만 바꾼다(입력 중이던 커서·한글 조합이 사라지지 않게)."""
        if self.state.page == "blogs" and self.screen_widget is not None:
            from .blog_screen import update_blogs_live
            update_blogs_live(self.screen_widget, self.state.blogs_view())

    def blog_select(self, key):
        def select():
            self.blog_wizard_open = False
            if self.state.blogs.select(key):
                self.render()
                self._restore_focus("slot:" + key)
            else:
                self._render_blogs()
        self._wizard_guard(select)

    def blog_add_open(self):
        """기존 방식(fallback) — 연결할 사이트(종류) 고르기를 연다. 단계 판이 열려 있으면 확인을 거쳐 판을 닫고 연다(진입점은 단계 화면이다, UXREG-B)."""
        if getattr(self, "blog_wizard_open", False):
            self.blog_wizard_fallback()
            return
        if self.state.blogs.open_picker():
            self.render()
            self._restore_focus("slot:add")

    def blog_add_close(self):
        """종류 고르기를 닫고 카드로 돌아간다."""
        if self.state.blogs.close_picker():
            self.render()
            self._restore_focus("slot:" + str(self.state.blogs.selected))

    def blog_add_kind(self, kind):
        """종류를 골랐다 — 같은 종류의 빈 슬롯을 새 블로그 폼으로 연다(파일에 닿지 않는다). 처음 포커스는 아직 비어 있는 주소 칸이다(이름은 '종류 번호' 가 미리 들어 있다 — INPUTS-1). 좁은 창에서 폼이 목록 아래에 걸려 있어도 그 칸이 보이게 페이지를 내린다."""
        self.blog_wizard_open = False                                             # 기존 방식의 새 블로그 폼이다 — 단계 판은 닫는다(UXREG-B)
        self._wizard_fallback = True
        if self.state.blogs.start_adding(kind) is not None:
            self.render()
            self._restore_focus("blogs:field:blog_ref")
            self._reveal_focus_in_page()

    def _reveal_focus_in_page(self):
        """포커스를 받은 칸이 보이는 영역 안에 오게 페이지(바깥 스크롤)를 내린다 — 배치가 끝난 다음 차례에(최소 창에서는 폼이 목록 아래라 포커스만 가면 칸이 화면 밖이다)."""
        def reveal():
            widget = QApplication.focusWidget()
            page = self.screen_pages.currentWidget()
            try:
                if widget is not None and page is not None and page.isAncestorOf(widget):
                    self.scroll.ensureWidgetVisible(widget, 0, K.SPACE["5"])
            except RuntimeError:                                                     # 그 사이 화면이 다시 그려져 부품이 사라졌다
                pass
        QTimer.singleShot(0, reveal)

    def blog_edit(self, name, value):
        if self.state.blogs.edit(name, value):
            self._live_blogs()
            if name == "blog_ref":                                                    # 고른 블로그 번호를 사용자가 고쳤다 — '고른 블로그' 표시와 '채웠어요' 한 줄을 거둔다(같은 모습이면 상자는 그대로 둔다)
                self._render_blog_import()

    def blog_toggle_choice(self, name, value):
        """여럿 고르는 칩(협찬 가능 분야·선호 글 유형·낱말 제안) 하나를 켜고 끈다 — 고치는 것뿐이라 파일에 닿지 않는다. 못 켜는 경우(한도·겹침)에도 칩 표시를 뷰모델에 다시 맞춘다."""
        self.state.blogs.toggle_choice(name, value)
        self._live_blogs()

    def blog_pick_option(self, name, value):
        """보기 하나를 고른다(채널 역할·대상 독자·문체) — 이미 고른 보기를 다시 누르면 비운다. 고치는 것뿐이라 파일에 닿지 않는다."""
        self.state.blogs.choose_option(name, value)
        self._live_blogs()

    def blog_open_custom(self, name):
        """'직접 입력' — 그 칸의 입력 칸을 열고 포커스를 준다."""
        if self.state.blogs.open_custom(name):
            self._live_blogs()
            ui = getattr(self.screen_widget, "blogs_ui", None)
            view = ui.fields.get(name) if ui is not None else None
            if view is not None and view.edit is not None:
                view.edit.setFocus(Qt.OtherFocusReason)

    def blog_fold(self, section, opened):
        """'고급' 처럼 접어 둔 구역을 펼치거나 접었다 — 펼침만 기억한다(화면은 단추가 이미 바꿨고 파일에 닿지 않는다)."""
        self.state.blogs.set_fold(section, bool(opened))

    def blog_use_suggestion(self, name):
        """제안 문장을 입력 칸에 넣는다(저장은 따로 — 사용자가 고쳐서 저장한다)."""
        if self.state.blogs.apply_suggestion(name):
            self._live_blogs()

    def blog_pick_image(self, name):
        """이미지 위치 고르기 — 선택기가 준 **위치**만 칸에 넣는다(파일을 읽거나 복사하거나 올리지 않는다)."""
        path = self._file_picker(self, T["bf_pick_title"].format(label=T["bf_label_" + name]), f"{T['bf_pick_filter']} {IMAGE_FILTER}")
        if path:
            self.blog_edit(name, str(path))

    def blog_action(self, key):
        {"save": self.blog_save, "revert": self.blog_revert, "clone": self.blog_clone, "delete": self.blog_delete}.get(key, lambda: None)()

    def _focus_first_blog_error(self):
        ui = getattr(self.screen_widget, "blogs_ui", None)
        view = ui.fields.get(ui.first_error) if ui is not None and ui.first_error else None
        if view is not None and view.controls:
            view.controls[0].setFocus(Qt.OtherFocusReason)
            if ui.form_scroll is not None:                                           # 칸 이름·입력·안내·오류 문장이 한 덩어리로 보이게(배치가 끝난 다음 차례에) — 작은 창에서 오류 문장이 행동 줄 뒤로 반쯤 숨지 않게
                QTimer.singleShot(0, lambda scroll=ui.form_scroll, target=view: self._reveal_blog_field(scroll, target))

    @staticmethod
    def _reveal_blog_field(scroll, view):
        try:
            for part in view.reveal_parts(scroll.viewport().height()):               # 칸 전체가 들어가면 칸 전체, 칩 줄 때문에 보이는 영역보다 높은 칸은 입력 칸과 오류 문장을 함께 보인다
                scroll.ensureWidgetVisible(part, 0, 12)
        except RuntimeError:                                                         # 그 사이 화면이 다시 그려져 부품이 사라졌다
            pass

    def blog_save(self):
        """저장 — 칸에 문제가 있으면 서비스를 부르지 않고 문제 칸을 보인다. 아니면 쓰기 작업을 시작한다(쓰는 동안 칸·단추는 꺼진다)."""
        status, _detail = self.state.blogs.start_save(**self.blogs_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "invalid":
            self.render()
            self._focus_first_blog_error()
        elif status == "nothing":
            self.notify(T["blogs_save_nothing"])
        elif status == "restoring":
            self._notify_restoring()
        else:
            self.notify(T["load_busy"])
        return status                                                                # 세 갈래 확인창의 `저장` 이 시작됐는지 알아야 한다(NAV, D-1050)

    def blog_revert(self):
        """되돌리기(새 블로그 폼이면 `취소`) — 키보드로 눌러도 포커스가 맨 위 메뉴로 튀지 않게 선택 카드로(카드가 없으면 `블로그 추가` 카드로) 돌려 준다."""
        if self.state.blogs.revert():
            self.render()
            selected = self.state.blogs.selected
            self._restore_focus("slot:" + selected if selected else "slot:add")

    def blog_clone(self):
        status, _detail = self.state.blogs.start_clone(**self.blogs_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "unavailable":
            self.notify(self.state.blogs.clone_info()[1] or T["blogs_clone_no_target"])
        elif status == "restoring":
            self._notify_restoring()
        else:
            self.notify(T["load_busy"])

    def blog_delete(self):
        """삭제 — 확인창이 먼저다(무엇이 지워지는지·되돌릴 수 없다는 것·후보·초안·발행 기록은 지워지지 않는다는 것). '지우기' 를 눌러야 쓰기가 시작된다(처음 포커스는 취소)."""
        blogs = self.state.blogs
        if self.state.save_blocked():                                                # 복원이 도는 동안은 지울 수 없는 일을 묻지 않는다(F030)
            self._notify_restoring()
            return
        if blogs.busy or not blogs.can_clear():
            self.notify(T["load_busy"] if blogs.busy else T["blogs_delete_empty"])
            return
        dialog = blogs.delete_dialog()
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.blog_delete_confirmed, danger=True, safe_focus=True)

    def blog_delete_confirmed(self):
        status, _detail = self.state.blogs.start_clear(**self.blogs_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "restoring":                                                  # 확인창이 떠 있는 사이에 복원이 시작됐다
            self._notify_restoring()

    def _on_blogs_loaded(self, data):
        self._guarded(self._show_blogs_loaded, data, recover=self._recover_blogs)

    def _on_blogs_failed(self, failure):
        self._guarded(self._show_blogs_failed, failure, recover=self._recover_blogs)

    def _on_blogs_cancelled(self):
        self._guarded(self._show_blogs_cancelled, recover=self._recover_blogs)

    def _load_blog_names(self):
        """앱이 열릴 때 블로그 정보를 조용히 읽는다(읽기만 — 화면을 다시 그리지 않는다). 읽으면 `_names_changed` 가 다른 화면의 채널 이름(별명)을 바꾼다."""
        self.state.blogs.start_load(**self.blogs_bridge.callbacks())

    def _typing_would_be_lost(self):
        """다시 그리면 입력 중인 칸이 사라지는 화면인가 — 고친 초안이 있는 초안 작성 화면, 입력이 든 Seed 서랍(새 Seed·고치는 중), 포커스가 글 검색 칸에 있는 Seed 관리·주제 후보 화면(다시 그리면 새 칸이 만들어져 조합 중인 한글·커서가 끊긴다 — POLISH-1 S3-3). 이름은 다음에 그릴 때 바뀐다(검증 S2-6 — 시작 직후 늦게 도착한 읽기가 입력을 끊지 않게)."""
        if (self.state.page, self._focus_key()) in (("seed", "seeds-query"), ("topics", "cand-query")):
            return True
        if self.state.page == "drafts":
            return self.state.drafts.has_unsaved()
        if self.state.page == "seed" and self.state.seeds.drawer is not None:
            kind, seed_id = self.state.seeds.drawer
            return self.state.seeds.new_dirty() if kind == "new" else self.state.seeds.is_dirty(seed_id)
        return False

    def _names_changed(self):
        """블로그 관리가 읽거나 쓴 자료로 다른 화면의 채널 이름(별명)을 다시 정한다 — 바뀌었고 그 화면을 보는 중이면 다시 그린다(입력 중인 칸이 있으면 입력을 지키려고 다음에 그릴 때 바뀐다)."""
        if self.state.refresh_names() and self.state.page != "blogs" and not self._typing_would_be_lost():
            self.render()

    def _show_blogs_loaded(self, data):
        self.state.blogs.apply_loaded(data)
        self._names_changed()
        self.blog_wizard_maybe_auto_open()                                        # 등록한 블로그가 없으면 종류 고르기 대신 단계 판이 처음 화면이다(UXREG-B)
        self._render_blogs()

    def _show_blogs_failed(self, failure):
        self.state.blogs.apply_load_failed(failure, self.clock.now())
        self._render_blogs()

    def _show_blogs_cancelled(self):
        self.state.blogs.apply_cancelled()
        self._render_blogs()

    def _on_blogs_written(self, outcome):
        self._guarded(self._show_blogs_written, outcome, recover=self._recover_blogs_write)

    def _on_blogs_write_failed(self, failure):
        self._guarded(self._show_blogs_write_failed, failure, recover=self._recover_blogs_write)

    def _on_blogs_write_cancelled(self):
        self._guarded(self._show_blogs_write_failed, None, recover=self._recover_blogs_write)

    def _show_blogs_written(self, outcome):
        self.state.blogs.apply_write_ok(outcome)
        self._names_changed()
        self._render_blogs()
        selected = self.state.blogs.selected
        self._restore_focus("slot:" + selected if selected else "slot:add")                  # 마지막 블로그를 지우면 카드가 없다 — 포커스는 '블로그 추가' 카드로

    def _show_blogs_write_failed(self, failure):
        reload = self.state.blogs.apply_write_failed(failure)
        self._render_blogs()
        if reload:                                                                   # 다른 곳이 먼저 바꿨다 — 최신 내용을 다시 읽는다(읽기만, 입력은 그대로)
            self.reload_blogs()
        else:
            self._focus_first_blog_error()

    def _recover_blogs(self, error):
        """블로그 관리 슬롯에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 오류 상태로(예외 이름만 진단 정보에). 오류 화면마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)
        self.state.blogs.apply_unexpected(error, self.clock.now())
        try:
            self._render_blogs()
        except Exception:
            self.notify(T["job_failed"])

    def _recover_blogs_write(self, error):
        report_unexpected(type(error), error)
        self.state.blogs.apply_write_unexpected(error)
        try:
            self._render_blogs()
        except Exception:
            self.notify(T["job_failed"])

    # ---- Seed 관리 화면 — 읽기는 작업 스레드, 쓰기(승인·바꾸기·저장·등록·불러오기)는 사용자가 눌렀을 때만 따로 시작하는 작업. 거르기·찾기·고르기·서랍 열기·칸 고치기는 파일에 닿지 않는다 ----
    def reload_seeds(self, *_):
        """Seed 를 다시 읽는다(읽기만). 이미 읽는 중이거나 쓰는 중이면 안내만 한다."""
        job = self.state.seeds.start_load(**self.seeds_bridge.callbacks())
        if job is None:
            self.notify(T["load_busy"])
            return False
        self.render()
        return True

    def _render_seeds(self):
        if self.state.page == "seed":                                                # 다른 화면을 보는 중이면 값만 받아 두고 다시 그리지 않는다
            self.render()

    def _live_seeds(self):
        """상자를 고른 뒤 — 화면을 다시 그리지 않고 줄의 고름 표시와 일괄 변경 줄만 바꾼다."""
        if self.state.page == "seed" and self.screen_widget is not None:
            from .seed_screen import update_seeds_live
            update_seeds_live(self.screen_widget, self.state.seeds_view())

    def _live_seed_drawer(self):
        """서랍의 칸을 고친 뒤 — 서랍을 다시 그리지 않고 오류 글·단추만 바꾼다(입력 중이던 커서·한글 조합이 사라지지 않게)."""
        ui, view = getattr(self, "seeds_drawer_ui", None), self.state.seeds_drawer_view()
        if ui is not None and view is not None:
            from .seed_screen import update_seed_drawer_live
            update_seed_drawer_live(ui, view)

    def seed_status(self, key):
        if self.state.seeds.set_status(key):
            self.render()

    def seed_scope(self, key):
        if self.state.seeds.set_scope(key):
            self.render()

    def seed_importance(self, key):
        if self.state.seeds.set_importance(key):
            self.render()

    def seed_query(self, text):
        """글 검색 — 줄 목록만 새로 짓는다(검색 칸은 그대로라 커서가 안 튄다)."""
        if self.state.seeds.set_query(text) and self.state.page == "seed" and self.screen_widget is not None:
            from .seed_screen import refilter_seeds_live
            refilter_seeds_live(self.screen_widget, self.state.seeds_view())

    def seed_toggle_filters(self):
        self.state.seeds.toggle_more_filters()
        self.render()

    def seed_reset_filters(self):
        self.state.seeds.reset_filters()
        self.render()

    def seed_more(self):
        self.state.seeds.show_more()
        self.render()

    def seed_check(self, seed_id):
        if self.state.seeds.toggle_check(seed_id):
            self._live_seeds()

    def seed_select_all(self):
        if self.state.seeds.select_found():
            self._live_seeds()

    def seed_clear_checks(self):
        if self.state.seeds.clear_checks():
            self._live_seeds()

    def seed_open(self, seed_id):
        """줄을 눌러 상세 서랍을 연다(읽기뿐). 닫으면 이 줄로 포커스가 돌아온다."""
        returning = QApplication.focusWidget()
        if self.state.seeds.open_detail(seed_id):
            self._drawer_return = returning
            self.render()

    def seed_open_new(self):
        returning = QApplication.focusWidget()
        if self.state.seeds.open_new():
            self._drawer_return = returning
            self.render()

    def _after_seed_edit(self, result):
        if result == "structural":                                                   # 칸 구성이 바뀌었다(소속·중요도) — 서랍을 다시 그린다
            self.render()
        elif result:
            self._live_seed_drawer()

    def seed_edit(self, name, value):
        self._after_seed_edit(self.state.seeds.edit(name, value))

    def seed_toggle_channel(self, code):
        self._after_seed_edit(self.state.seeds.toggle_channel(code))

    def _after_seed_choice(self, result):
        """칩을 눌렀다 — 칸 구성이 바뀌었으면 서랍을 다시 그리고, 아니면(못 켠 경우도) 칩 표시를 뷰모델에 다시 맞춘다(Qt 가 먼저 바꿔 놓은 표시를 되돌린다)."""
        if result == "structural":
            self.render()
        else:
            self._live_seed_drawer()

    def seed_toggle_choice(self, name, value):
        """칩 하나를 켜고 끈다(허용 채널·우선/제외 키워드 제안) — 고치는 것뿐이라 파일에 닿지 않는다. 못 켜는 경우(한도·겹침)에도 칩 표시를 뷰모델에 다시 맞춘다."""
        self._after_seed_choice(self.state.seeds.toggle_choice(name, value))

    def seed_pick_option(self, name, value):
        """대분류·중분류 칩 하나를 고른다 — 이미 고른 칩을 다시 누르면 비운다. 중분류의 칩은 고른 대분류에 따라 달라진다."""
        self._after_seed_choice(self.state.seeds.choose_option(name, value))

    def seed_open_custom(self, name):
        """'새로 적기'·'직접 추가' — 그 칸의 입력 칸을 열고 포커스를 준다."""
        if self.state.seeds.open_custom(name):
            self._live_seed_drawer()
            ui = getattr(self, "seeds_drawer_ui", None)
            view = ui.fields.get(name) if ui is not None else None
            if view is not None and view.edit is not None:
                view.edit.setFocus(Qt.OtherFocusReason)

    def seed_fold(self, opened):
        """'더 적기(선택)' 를 펼치거나 접었다 — 펼침만 기억한다(화면은 단추가 이미 바꿨고 파일에 닿지 않는다)."""
        self.state.seeds.set_fold(bool(opened))

    def seed_action(self, key):
        {"save": self.seed_save, "revert": self.seed_revert, "create": self.seed_create, "cancel": self.close_drawer,
         "approve": lambda: self.seed_state("approve"), "rest": lambda: self.seed_state("rest"), "resume": lambda: self.seed_state("resume")}.get(key, lambda: None)()

    def _focus_first_seed_error(self):
        ui = getattr(self, "seeds_drawer_ui", None)
        view = ui.fields.get(ui.first_error) if ui is not None and ui.first_error else None
        if view is not None and view.controls:
            view.controls[0].setFocus(Qt.OtherFocusReason)
            QTimer.singleShot(0, lambda scroll=self.drawer.scroll, target=view: self._reveal_blog_field(scroll, target))

    def seed_save(self):
        """저장 — 칸에 문제가 있으면 서비스를 부르지 않고 문제 칸을 보인다. 아니면 쓰기 작업을 시작한다(쓰는 동안 칸·단추는 꺼진다)."""
        status, _detail = self.state.seeds.start_save(**self.seeds_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "invalid":
            self.render()
            self._focus_first_seed_error()
        elif status == "nothing":
            self.notify(T["seeds_act_nothing"])
        elif status == "restoring":
            self._notify_restoring()
        else:
            self.notify(T["load_busy"])
        return status                                                                # 세 갈래 확인창의 `저장` 이 시작됐는지 알아야 한다(NAV, D-1050)

    def seed_revert(self):
        if self.state.seeds.revert():
            self.render()

    def seed_state(self, action):
        """승인하기·쉬게 하기·다시 쓰기 — 씨앗 하나는 확인창 없이 저장한다(저장하지 않은 변경이 있으면 먼저 저장하게 한다)."""
        status, _detail = self.state.seeds.start_state(action, **self.seeds_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "unsaved":
            self.notify(T["seeds_act_unsaved"])
        elif status == "restoring":
            self._notify_restoring()
        elif status == "busy":
            self.notify(T["load_busy"])

    def seed_create(self):
        status, _detail = self.state.seeds.start_create(**self.seeds_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "invalid":
            self.render()
            self._focus_first_seed_error()
        elif status == "restoring":
            self._notify_restoring()
        elif status == "busy":
            self.notify(T["load_busy"])
        return status                                                                # 세 갈래 확인창의 `저장` 이 시작됐는지 알아야 한다(NAV, D-1050)

    def seed_bulk(self, kind):
        """여러 개를 한꺼번에 바꾸기 — 확인창이 먼저다(개수·처음 몇 개 이름·되돌릴 수 있다는 것·바꾼 뒤 채널별 수). '바꾸기' 를 눌러야 쓰기가 시작된다(처음 포커스는 취소)."""
        seeds = self.state.seeds
        if self.state.save_blocked():                                                # 복원이 도는 동안은 바꿀 수 없는 일을 묻지 않는다(F030)
            self._notify_restoring()
            return
        dialog = seeds.bulk_dialog(kind)
        if dialog is None:
            self.notify(T["load_busy"] if seeds.busy else seeds.bulk_info(kind)[1])
            return
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=lambda: self.seed_bulk_confirmed(kind), safe_focus=True, on_cancel=seeds.discard_bulk)

    def seed_bulk_confirmed(self, kind):
        status, _detail = self.state.seeds.start_bulk(kind, **self.seeds_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "restoring":                                                  # 확인창이 떠 있는 사이에 복원이 시작됐다 — '확인창을 보였다' 표시도 거둔다(다음에는 확인창이 먼저다)
            self.state.seeds.discard_bulk()
            self._notify_restoring()

    def seed_import(self):
        """제안 파일 불러오기 — 파일 고르기(위치만) → 읽어 보기(읽기뿐) → 확인창 → 등록. 고르지 않으면 아무 일도 없다."""
        path = self._file_picker(self, T["seeds_pick_title"], f"{T['seeds_pick_filter']} (*.json)")
        if not path:
            return
        status, _detail = self.state.seeds.start_import_preview(path, **self.seeds_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "busy":
            self.notify(T["load_busy"])

    def _show_import_dialog(self):
        seeds = self.state.seeds
        dialog = seeds.import_dialog()
        if dialog is None:
            return
        if dialog["can_apply"]:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.seed_import_confirmed, safe_focus=True, on_cancel=seeds.discard_import)
        else:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=None, on_ok=seeds.discard_import, on_cancel=seeds.discard_import)

    def seed_import_confirmed(self):
        status, _detail = self.state.seeds.start_import_apply(**self.seeds_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "restoring":                                                  # 읽어 보는 사이에 복원이 시작됐다 — 등록은 복원이 끝난 뒤에 다시 불러오게 한다
            self.state.seeds.discard_import()
            self._notify_restoring()

    def _on_seeds_loaded(self, data):
        self._guarded(self._show_seeds_loaded, data, recover=self._recover_seeds)

    def _on_seeds_failed(self, failure):
        self._guarded(self._show_seeds_failed, failure, recover=self._recover_seeds)

    def _on_seeds_cancelled(self):
        self._guarded(self._show_seeds_cancelled, recover=self._recover_seeds)

    def _show_seeds_loaded(self, data):
        self.state.seeds.apply_loaded(data)
        self._render_seeds()

    def _show_seeds_failed(self, failure):
        self.state.seeds.apply_load_failed(failure, self.clock.now())
        self._render_seeds()

    def _show_seeds_cancelled(self):
        self.state.seeds.apply_cancelled()
        self._render_seeds()

    def _on_seeds_written(self, outcome):
        self._guarded(self._show_seeds_written, outcome, recover=self._recover_seeds_write)

    def _on_seeds_write_failed(self, failure):
        self._guarded(self._show_seeds_write_failed, failure, recover=self._recover_seeds_write)

    def _on_seeds_write_cancelled(self):
        self._guarded(self._show_seeds_write_failed, None, recover=self._recover_seeds_write)

    def _show_seeds_written(self, outcome):
        self.state.seeds.apply_write_ok(outcome)
        self._render_seeds()
        if outcome.kind == "preview":
            self._show_import_dialog()

    def _show_seeds_write_failed(self, failure):
        reload = self.state.seeds.apply_write_failed(failure)
        self._render_seeds()
        if reload:                                                                   # 다른 곳이 먼저 바꿨다 — 최신 내용을 다시 읽는다(읽기만, 입력은 그대로)
            self.reload_seeds()
        else:
            self._focus_first_seed_error()

    def _recover_seeds(self, error):
        """Seed 관리 슬롯에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 오류 상태로(예외 이름만 진단 정보에). 오류 화면마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)
        self.state.seeds.apply_unexpected(error, self.clock.now())
        try:
            self._render_seeds()
        except Exception:
            self.notify(T["job_failed"])

    def _recover_seeds_write(self, error):
        report_unexpected(type(error), error)
        self.state.seeds.apply_write_unexpected(error)
        try:
            self._render_seeds()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 주제 후보 화면 — 읽기는 작업 스레드, 쓰기(후보 만들기)는 확인창에서 `만들기` 를 눌렀을 때만 따로 시작하는 작업 하나. 거르기·찾기·고르기·상세·창 크기 바꾸기는 파일에 닿지 않는다 ----
    def reload_candidates(self, *_):
        """후보를 다시 읽는다(읽기만). 이미 읽는 중이거나 만드는 중이면 안내만 한다."""
        job = self.state.candidates.start_load(**self.cand_bridge.callbacks())
        if job is None:
            self.notify(T["load_busy"])
            return False
        self.render()
        return True

    def _render_candidates(self):
        if self.state.page == "topics" or (self.state.page == "drafts" and self.state.write_step == 1):    # 다른 화면을 보는 중이면 값만 받아 두고 다시 그리지 않는다 — 글쓰기 ① 단계는 같은 후보 목록을 보여 준다
            self.render()

    def cand_channel(self, key):
        if self.state.candidates.set_channel(key):
            self.render()

    def cand_status(self, key):
        if self.state.candidates.set_status(key):
            self.render()

    def cand_band(self, key):
        if self.state.candidates.set_band(key):
            self.render()

    def cand_cluster(self, key):
        if self.state.candidates.set_cluster(key):
            self.render()

    def cand_query(self, text):
        """글 검색 — 카드 격자만 새로 놓는다(검색 칸은 그대로라 커서·한글 조합이 안 튄다). 친 글은 메모리에만 있다."""
        if self.state.candidates.set_query(text) and self.state.page == "topics" and self.screen_widget is not None:
            from .candidate_screen import refilter_candidates_live
            refilter_candidates_live(self.screen_widget, self.state.candidates_view())

    def cand_reset_filters(self):
        self.state.candidates.reset_filters()
        self.render()

    def cand_delete(self, candidate_id):
        """카드의 `삭제` — 확인창이 먼저다(처음 포커스는 취소). 이 후보 하나만 지우고 확인창 전에는 아무것도 지우지 않는다."""
        controller = self.state.candidates
        if self.state.save_blocked():
            self._notify_restoring()
            return
        dialog = controller.delete_dialog(candidate_id)
        if dialog is not None:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.cand_delete_confirmed, danger=True, safe_focus=True, on_cancel=controller.discard_delete)

    def cand_delete_confirmed(self):
        status, _detail = self.state.candidates.start_delete(**self.cand_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "restoring":
            self.state.candidates.discard_delete()
            self._notify_restoring()
        elif status == "busy":
            self.notify(T["load_busy"])

    def cand_clear(self):
        """`후보 정리` — 거른 후보·전체 후보 가운데 지울 대상을 고르는 확인창(처음 포커스는 취소). 고른 뒤에만 지운다."""
        controller = self.state.candidates
        if self.state.save_blocked():
            self._notify_restoring()
            return
        dialog = controller.clear_dialog()
        if dialog is None:
            return
        handlers = {choice["key"]: (None if choice["key"] == "cancel" else (lambda key=choice["key"]: self.cand_clear_confirmed(key))) for choice in dialog["choices"]}
        self.show_choice_dialog(dialog["title"], dialog["body"], [(choice["key"], choice["text"], choice["kind"], handlers[choice["key"]]) for choice in dialog["choices"]], first=dialog["first"], on_cancel=controller.discard_clear)

    def cand_clear_confirmed(self, scope):
        status, _detail = self.state.candidates.start_clear(scope, **self.cand_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "restoring":
            self.state.candidates.discard_clear()
            self._notify_restoring()
        elif status == "busy":
            self.notify(T["load_busy"])

    def cand_recover(self, *_):
        """후보 보관함의 정리 못 한 저장(저널) 복구(D1-7) — 오류 화면 단추를 눌렀을 때만 정리하고, 끝나면 목록을 다시 읽는다."""
        status, _detail = self.state.candidates.start_recover(**self.cand_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "busy":
            self.notify(T["load_busy"])
        else:
            self.reload_candidates()

    def cand_go_blogs(self):
        """후보가 점수 불일치로 모두 빠졌을 때의 `블로그 관리 열기` — 블로그 관리로 간다(이동 전용, D1-3)."""
        self.go("blogs")

    def cand_more(self):
        self.state.candidates.show_more()
        self.render()

    def cand_open(self, candidate_id):
        """카드를 눌러 상세를 연다(읽기뿐) — 고정 방식이면 오른쪽 창에, 서랍 방식이면 서랍에. 서랍을 닫으면 이 카드로 포커스가 돌아온다."""
        returning = QApplication.focusWidget()
        if self.state.candidates.select(candidate_id):
            self._drawer_return = returning
            self.render()

    def cand_copy(self, number):
        """후보 번호(짧은 번호만)를 클립보드에 복사하고 안내한다 — 클립보드에는 번호만 간다."""
        self.notify(number["copied"] if self.copy(number["ref"]) else number["failed"])

    def cand_make(self):
        """`후보 만들기` — 먼저 만들 후보를 미리 본다(읽기뿐). 미리 보기가 끝나면 새 후보가 있을 때만 확인창이 뜬다(`_show_cand_written`). 이 단계에서는 아무것도 쓰지 않는다."""
        status, _detail = self.state.candidates.start_preview(**self.cand_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "busy":
            self.notify(T["load_busy"])
        else:
            self.notify(self.state.candidates.make_info()[1])

    def _show_make_dialog(self):
        """미리 본 결과의 확인창 — 처음 포커스는 취소(Enter 를 잘못 눌러도 만들지 않는다). `만들기` 를 눌러야 쓰기가 시작되고, 취소·Esc 로 닫으면 '확인창을 보였다' 표시도 거둔다."""
        candidates = self.state.candidates
        dialog = candidates.make_dialog()
        if dialog is None:
            return
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.cand_make_confirmed, safe_focus=True, on_cancel=candidates.discard_make)

    def cand_make_confirmed(self):
        status, _detail = self.state.candidates.start_make(**self.cand_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "restoring":                                                  # 미리 보는 사이에 복원이 시작됐다 — 만들기는 복원이 끝난 뒤에 다시 누르게 한다
            self.state.candidates.discard_make()
            self._notify_restoring()

    def cand_manual_make(self, text):
        """준비 안내 카드의 `이 주제로 후보 만들기` — 입력한 주제 낱말로 확인창을 먼저 띄운다(쓰기는 확인한 뒤에만, D-1210).
        낱말이 비었거나 60자를 넘으면 컨트롤러가 알림 줄만 남기고 확인창을 띄우지 않는다."""
        controller = self.state.candidates
        if self.state.save_blocked():
            self._notify_restoring()
            return
        dialog = controller.manual_dialog(text)
        if dialog is not None:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.cand_manual_confirmed, safe_focus=True, on_cancel=controller.discard_manual)
        else:
            self._render_candidates()

    def cand_manual_confirmed(self):
        status, _detail = self.state.candidates.start_manual(**self.cand_write_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "restoring":
            self.state.candidates.discard_manual()
            self._notify_restoring()
        elif status == "unconfirmed":
            self.render()

    def cand_prep_action(self, key):
        """준비 안내 카드의 단추 — 이미 있는 화면(Seed 관리·블로그 관리)으로 가거나 카드를 닫는다. 새 화면·쓰기는 없다."""
        if key == "close":
            self.state.candidates.close_preview()
            self.render()
        elif key in ("seed", "blogs"):
            self.state.candidates.close_preview()
            self.go(key)

    def _on_cand_loaded(self, data):
        self._guarded(self._show_cand_loaded, data, recover=self._recover_cand)

    def _on_cand_failed(self, failure):
        self._guarded(self._show_cand_failed, failure, recover=self._recover_cand)

    def _on_cand_cancelled(self):
        self._guarded(self._show_cand_cancelled, recover=self._recover_cand)

    def _show_cand_loaded(self, data):
        self.state.candidates.apply_loaded(data)
        self._render_candidates()
        self._flow_after_cand_loaded()                                            # 홈 서랍의 `이 주제로 초안 만들기` 가 목록이 읽히기를 기다렸다면 이어서 한다(FLOW U-10)

    def _show_cand_failed(self, failure):
        self.state.candidates.apply_load_failed(failure, self.clock.now())
        self._render_candidates()
        self._flow_after_cand_failed(True)

    def _show_cand_cancelled(self):
        self.state.candidates.apply_cancelled()
        self._render_candidates()
        self._flow_after_cand_failed(False)

    def _on_cand_written(self, result):
        self._guarded(self._show_cand_written, result, recover=self._recover_cand_write)

    def _on_cand_write_failed(self, failure):
        self._guarded(self._show_cand_write_failed, failure, recover=self._recover_cand_write)

    def _on_cand_write_cancelled(self):
        self._guarded(self._show_cand_write_failed, None, recover=self._recover_cand_write)

    def _show_cand_written(self, result):
        self.state.candidates.apply_write_ok(result)
        self._render_candidates()
        if isinstance(result, MakePreview):
            self._show_make_dialog()                                              # 미리 보기가 끝났다 — 새 후보가 있으면 확인창(없으면 준비 안내 카드가 이미 그려졌다)
        else:
            self.reload_candidates()                                              # 만들었다 — 목록을 다시 읽는다(읽기만)

    def _show_cand_write_failed(self, failure):
        self.state.candidates.apply_write_failed(failure)
        self._render_candidates()

    def _recover_cand(self, error):
        """주제 후보 슬롯에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 오류 상태로(예외 이름만 진단 정보에). 오류 화면마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)
        self.state.candidates.apply_unexpected(error, self.clock.now())
        try:
            self._render_candidates()
        except Exception:
            self.notify(T["job_failed"])

    def _recover_cand_write(self, error):
        report_unexpected(type(error), error)
        self.state.candidates.apply_write_unexpected(error)
        try:
            self._render_candidates()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 초안 작성 화면(P4e) — **아무것도 저장하지 않는다**(읽기·고치기·복사뿐). 초안 만들기는 작업 스레드에서 읽기만 하고, 클립보드에는 사용자가 단추를 눌러 복사 전 관문(`copy_decision`)을 지났을 때만 쓴다. 글을 칠 때는 화면 전체를 다시 그리지 않는다 ----
    def cand_make_draft(self):
        """후보 상세의 `이 주제로 만들기` — 고른 후보로 초안 화면을 열고 초안을 만든다(읽기뿐 — 후보 상태·보관함은 바뀌지 않는다). 안전 판정 중지 후보는 단추가 꺼져 있고 이 길에서도 화면 상태가 공급자를 부르지 않고 거절한다."""
        view = self.state.candidates.detail_view()
        if view is None:
            return
        if not view["draft"]["enabled"]:                                             # 꺼 둔 단추(중지 후보·네이버가 아닌 채널·만드는 중)를 코드로 불러도 초안 화면을 열지 않는다 — 까닭만 알린다
            self.notify(view["draft"]["reason"])
            return
        target = self.state.candidates.draft_target()
        if target is None:
            return
        if self.state.page == "drafts" and self.state.drafts.result is not None:       # 단일 스텝 ①에서 다른 주제로 새 초안을 만들며 고친 초안이 사라지면 세 갈래 확인창이 먼저다
            dialog = self.state.drafts.leave_dialog("leave")
            if dialog is not None:
                self._show_leave_choices(dialog, ("make", target))
                return
        self._write_make_force(target)

    def _write_make_force(self, target):
        """고른 후보로 ② 초안 작성 단계를 열고 초안을 만든다(확인창을 지난 뒤) — 같은 화면 안에서 ①→②."""
        if self.state.posts.open_id is not None:                                   # 단일 스텝 ③·④에서 보던 이전 글은 놓는다(새 초안의 검토 단계는 새 글이다)
            self.state.posts.close_post(force=True)
        self.state.drafts.leave_asked = None
        self.state.write_step, self.state.write_saved_open = 2, False
        self.state.drafts.open_target(target, keep_urls=True)                       # ①에서 적은 참고 URL 을 ②의 참고 URL 칸과 초안 `참고한 자료` 절로 그대로 잇는다
        if self.state.page != "drafts":
            self.go("drafts")
            self._start_draft()
        else:                                                                       # ① 주제·레퍼런스 단계에서 바로 ② 초안 작성으로 — 같은 화면 안
            self._start_draft()

    def _start_draft(self):
        status, _job = self.state.drafts.start_make(**self.drafts_bridge.callbacks())
        if status == "busy":
            self.notify(T["load_busy"])
        self.render()                                                              # 읽는 중(또는 거절) 모습으로 다시 그린다

    def drf_retry(self):
        """오류 화면의 `다시 만들기` — 같은 후보로 처음부터 다시 만든다."""
        self._start_draft()

    def drf_to_topics(self):
        """초안 화면의 `← 주제 후보`·`주제 후보로 가기` — 이미 있는 주제 후보 화면으로 간다(고친 내용이 있으면 `go` 가 확인창을 먼저 띄운다). 화면 부품은 화면 이동을 직접 부르지 않고 이 함수로 요청한다."""
        self.go("topics")

    def history_go_posts(self, *_):
        """발행 기록의 빈 화면 `글 검토로 가기`(글 흐름 1b) — 이미 있는 글 검토 화면(실제 메뉴)으로 간다. 화면 부품은 화면 이동을 직접 부르지 않고 이 셸 함수만 부른다(`go` 를 부르는 곳은 사이드바와 셸뿐이다).
        발행 기록 줄의 `글 열기`(FLOW U-16 — `flow_actions.history_open_post`)도 글을 따로 둔 뒤 이 함수로 옮긴다."""
        self.go("posts")

    def home_from_logo(self, *_):
        """위 앱 바의 로고·이름을 눌렀다(FLOW U-16) — 이미 있는 홈 화면으로 간다. 사이드바 `홈` 과 같은 길이라 `go` 의 모든 확인·규칙(고친 초안·글 고치기 질문, 같은 메뉴면 첫 화면으로)을 그대로 거친다. 앱 바는 화면 이동을 직접 부르지 않고 이 셸 함수만 부른다."""
        self.go("home")

    def _render_drafts(self):
        if self.state.page == "drafts":                                          # 다른 화면을 보는 중이면 값만 받아 둔다(떠난 뒤에 온 답은 컨트롤러가 버린다)
            self.render()
            self._resume_crew_polling()                                            # 대기·진행 중인 크루 요청이 있으면 5초 확인을 다시 켠다(D-1206)

    def _on_drafts_made(self, result):
        self._guarded(self._show_drafts_made, result, recover=self._recover_drafts)

    def _on_drafts_failed(self, failure):
        self._guarded(self._show_drafts_failed, failure, recover=self._recover_drafts)

    def _on_drafts_cancelled(self):
        self._guarded(self._show_drafts_cancelled, recover=self._recover_drafts)

    def _show_drafts_made(self, result):
        self.state.drafts.apply_made(result)
        self._render_drafts()

    def _show_drafts_failed(self, failure):
        self.state.drafts.apply_make_failed(failure, self.clock.now())
        self._render_drafts()

    def _show_drafts_cancelled(self):
        self.state.drafts.apply_cancelled()
        self._render_drafts()

    def _recover_drafts(self, error):
        """초안 슬롯에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 오류 상태로(예외 이름만 진단 정보에). 오류 화면마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)
        self.state.drafts.apply_unexpected(error, self.clock.now())
        try:
            self._render_drafts()
        except Exception:
            self.notify(T["job_failed"])

    def _drafts_screen(self):
        """지금 그려진 초안 화면(그 자리에서 고칠 부품을 들고 있는 것) — 다른 화면이면 None."""
        page = self.screen_widget
        return page if self.state.page == "drafts" and page is not None and hasattr(page, "drf_ui") else None

    def _live_drafts(self, *, picks=False, status=False, inspect=False, options=False, garbage=False, save=False, shorts=False):
        """글을 고친 뒤 — 화면을 다시 그리지 않고 글자 수·고친 정도·제목 후보 표시·검사 카드·글 모양 점검 카드(`본문이 변경됨`)·만드는 방법 칸·쇼츠 카드만 그 자리에서 바꾼다(입력 중이던 커서·한글 조합이 사라지지 않게)."""
        page = self._drafts_screen()
        if page is None:
            return
        from . import draft_screen as ds
        controller = self.state.drafts
        if status:
            ds.refresh_editor_status(page, controller.editor_status())
        if picks:
            ds.refresh_picks(page, controller.title_picks())
        if inspect:
            ds.refresh_inspection(page, controller.inspect_card())
        if garbage:
            ds.refresh_garbage(page, controller.garbage_card())
        if options:
            ds.refresh_options(page, controller.options_vm())
        if save:
            ds.refresh_save(page, controller.save_vm())
            ds.refresh_completeness(page, controller.completeness_vm())       # 사진 정보·저장 상태가 바뀔 때 — 초안 완성도 한 줄도 그 자리에서(결정 D-1205)
        if shorts:
            ds.refresh_shorts(page, controller.shorts_card())

    def drf_title_edited(self, text):
        self.state.drafts.set_title(text)
        self._live_drafts(picks=True, status=True, inspect=True, garbage=True, shorts=True)
        self._assist_text_changed()                                              # 점검표 카드는 '낡음' 표시만 켠다(AI-1c — 다시 재지 않고 아무것도 시작하지 않는다)

    def drf_body_edited(self, text):
        self.state.drafts.set_body(text)
        self._live_drafts(status=True, inspect=True, garbage=True, shorts=True)
        self._assist_text_changed()

    def drf_option_edited(self, name, text):
        if self.state.drafts.set_option(name, text):
            if name == "urls":                                                     # 참고 URL 은 본문 끝 ‘참고한 자료’ 절에 바로 반영된다 — 편집기·검사 카드도 그 자리에서 맞춘다
                page = self._drafts_screen()
                controller = self.state.drafts
                if page is not None and controller.result is not None:
                    from . import draft_screen as ds
                    ds.show_text(page, controller.title, controller.body)
                    self._live_drafts(picks=True, status=True, inspect=True, garbage=True, options=True)
                else:
                    self._live_reference()
            else:
                self._live_drafts(options=True)

    def _live_reference(self):
        """단일 스텝 ①·② 화면의 레퍼런스 카드만 그 자리에서 맞춘다(참고 URL·고정 레퍼런스 칩). 초안이 아직 없으면 레퍼런스 카드만 만든다."""
        page = self.screen_widget
        if self.state.page != "drafts" or page is None:
            return
        from . import draft_screen as ds
        controller = self.state.drafts
        options = controller.options_vm() if controller.result is not None and controller.state == "normal" else {"reference": controller.reference_vm()}
        ds.refresh_reference_only(page, options)

    # ---- 단일 스텝 글쓰기(① 주제·레퍼런스 → ② 초안 작성 → ③ 검토·수정 → ④ 발행) — 같은 화면 안에서 단계만 바꿘다 ----
    def write_step_go(self, step):
        """단계 막대의 단계 칩 — 같은 화면 안에서 그 단계로 옮긴다(갈 수 없는 단계는 그대로 둔다). 옮겼으면 렌더한다."""
        if self.state.write_step_go(step):
            self._rendered_page = None                                                 # 단계가 바뀌었 — 단계 맨 위부터
            self.render()
            self._restore_focus(f"wstep:{step}")
            return True
        return False

    def write_toggle_saved(self):
        """① 단계의 `저장한 초안에서 이어서` — 목록을 펼치거나 접는다(읽기만)."""
        self.state.write_saved_open = not self.state.write_saved_open
        if self.state.write_saved_open and self.state.drafts.listing is None:
            self._start_saved_list(render=False)
        self.render()

    def write_go_topics(self):
        """① 주제·레퍼런스로 돌아가며 후보 목록이 낡았으면 다시 읽는다(읽기만)."""
        if self.state.write_step_go(1):
            if self.state.candidates.data is None and not self.state.candidates.loading:
                self.state.candidates.start_load(**self.cand_bridge.callbacks())
            self._rendered_page = None
            self.render()

    def drf_pick(self, index):
        """제목 후보를 고른다 — 고친 제목이 있으면 사라지므로 확인창이 먼저다(처음 포커스는 취소)."""
        controller = self.state.drafts
        status = controller.pick_title(index)
        if status == "ok":
            self._show_picked_title()
        elif status == "confirm":
            dialog = controller.pick_dialog()
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.drf_pick_confirmed, safe_focus=True, on_cancel=controller.discard_pick)

    def drf_pick_confirmed(self):
        if self.state.drafts.confirm_pick():
            self._show_picked_title()

    def _show_picked_title(self):
        page = self._drafts_screen()
        if page is not None:
            from . import draft_screen as ds
            ds.show_title(page, self.state.drafts.title)
        self._live_drafts(picks=True, status=True, inspect=True)

    def drf_inspect(self):
        """`검사하기` — 편집기의 제목·본문을 훑는다(읽기뿐). 결과는 검사 카드에 보이고 파일·클립보드는 바뀌지 않는다. 글 모양 점검도 이 단추로만 시작한다(**글 모양 점검은** 작업 스레드 — 결과는 따로 선 카드에 나중에 채워지고
        그동안 이 단추는 `검사 중…` 으로 꺼진다). 글을 치는 동안이나 복사할 때는 부르지 않는다. 같은 단추의 기존 검사(`inspect()`)는 아직 화면 스레드에서 동기로 돈다 — 수천 자는 순식간이지만 10만 자는 4초 안팎이다(M036 부터 있던 것, 같은 길로 옮기는 일은 후속 — D-320)."""
        controller = self.state.drafts
        controller.inspect()
        controller.start_garbage(**self.garbage_bridge.callbacks())
        self._live_drafts(inspect=True, garbage=True)

    def _drf_garbage_arrived(self, result):
        self._guarded(self._drf_garbage_show, result, recover=self._drf_garbage_recover)

    def _drf_garbage_show(self, result):
        if self.state.drafts.apply_garbage(result):                                  # 세대가 다른(새 초안·떠난 뒤의) 결과는 받지 않는다
            self._live_drafts(garbage=True)

    def _drf_garbage_failed(self, failure):
        self._guarded(self._drf_garbage_fail_show, failure, recover=self._drf_garbage_recover)

    def _drf_garbage_fail_show(self, failure):
        if self.state.drafts.apply_garbage_failed(failure):
            self._live_drafts(garbage=True)

    def _drf_garbage_cancelled(self):
        self.state.drafts.apply_garbage_cancelled()

    def _drf_garbage_recover(self, error):
        """결과를 그리다 예외가 났다 — 먼저 한 번 다시 그려 본다(한 번만 난 예외면 결과가 그대로 보인다). 또 실패하면 이 카드만 `점검을 끝내지 못했어요` 로 두고(`abandon()` — 도는 중으로 남지 않는다) 초안 화면은 그대로다(글 모양 점검은 경고뿐이라 다른 것을 멈추지 않는다).
        실패 카드를 그리는 코드까지 예외를 내면 안내 한 줄만 띄운다."""
        report_unexpected(type(error), error)
        try:
            self._live_drafts(garbage=True)
        except Exception:
            self.state.drafts.garbage.abandon()
            try:
                self._live_drafts(garbage=True)
            except Exception:
                self.notify(T["job_failed"])

    def drf_garbage_ignore(self, key):
        """`무시` — 그 경고(같은 지문은 모두)를 이 화면의 메모리에서만 숨긴다. 글·복사·파일은 바뀌지 않는다."""
        page = self._drafts_screen()
        from . import draft_screen as ds
        index = ds.garbage_button_index(page, key) if page is not None else -1
        if self.state.drafts.ignore_garbage(key):
            self._live_drafts(garbage=True)
            if page is not None:
                ds.focus_garbage(page, index)

    def drf_garbage_ignore_all(self):
        if self.state.drafts.ignore_all_garbage():
            self._live_drafts(garbage=True)
            page = self._drafts_screen()
            if page is not None:
                from . import draft_screen as ds
                ds.focus_garbage(page, 0)

    def drf_garbage_restore(self):
        if self.state.drafts.restore_garbage():
            self._live_drafts(garbage=True)
            page = self._drafts_screen()
            if page is not None:
                from . import draft_screen as ds
                ds.focus_garbage(page, 0)

    def drf_toggle_options(self):
        self.state.drafts.toggle_options()
        self._live_drafts(options=True)

    def drf_blog(self, key):
        if self.state.drafts.set_blog(key):
            self._live_drafts(options=True)

    def drf_ref_toggle(self, link_id):
        """고정 레퍼런스 칩 하나를 누르면 — 그 링크의 주소를 이번 글의 `참고 URL` 칸에 넣거나 뺀다(저장하지 않는다 — 초안 메모리에만, 미선택이면 칸 그대로). 본문 끝 ‘참고한 자료’ 절에도 바로 반영한다."""
        if self.state.drafts.toggle_ref_link(link_id) != "missing":
            page = self._drafts_screen()
            controller = self.state.drafts
            if page is not None and controller.result is not None:
                from . import draft_screen as ds
                ds.show_text(page, controller.title, controller.body)
                self._live_drafts(picks=True, status=True, inspect=True, garbage=True, options=True)
            else:
                self._live_reference()

    def _ref_links_sync(self):
        """초안 화면의 고정 레퍼런스 칩 — 저장한 링크 목록을 읽어 컨트롤러에 넣는다(읽기뿐 — 파일이 없으면 기본 링크를 보여 줄 뿐 파일을 만들지 않는다). 읽지 못하면 빈 목록이다."""
        try:
            links = tuple(self.ref_links.provider.list_links())
        except ReferenceLinksRefusal:
            links = ()
        self.state.drafts.set_ref_links(links)
        return links

    def _drf_refs_changed(self):
        """고정 레퍼런스 목록이 바뀌었다 — 초안 컨트롤러에 다시 넣고 지금 초안 화면(①·②)의 고르기 칩을 그 자리에서 맞춘다."""
        self._ref_links_sync()
        page = self._drafts_screen()
        if page is not None and self.state.drafts.result is not None:
            from . import draft_screen as ds
            ds.refresh_options(page, self.state.drafts.options_vm())
        else:
            self._live_reference()

    def drf_ref_manage(self):
        """`고정 레퍼런스 관리` — 대화상자를 연다(다른 대화상자가 열려 있으면 열지 않는다). 어느 길로든 닫히면 목록·칸을 모두 버린다."""
        if self.dialog.is_open:
            return None
        previous_focus = QApplication.focusWidget()
        self.ref_links.begin()
        form = ReferenceLinksDialog(self, self.ref_links)
        self.dialog.clear()
        self.dialog.cleanups.append(self._ref_links_discard)
        self.dialog.setAccessibleName(T["reflink_title"])
        self.dialog.layout_.addWidget(form)
        form.show()
        if previous_focus is not None:
            self._dialog_return = previous_focus
        self.dialog.present(REF_LINKS_DIALOG_WIDTH)
        self._trap_focus(True, self.dialog)
        form.refresh()
        form.focus_start()
        self.ref_links_form = form
        return form

    def _ref_links_discard(self):
        """대화상자가 닫히거나 바뀔 때 — 편집 칸·목록을 비우고 목록이 바뀌었으면 초안 화면의 칩을 다시 맞춘다. 여러 번 불러도 같다."""
        form, self.ref_links_form = self.ref_links_form, None
        if form is not None:
            form.discard()
        self.ref_links.close()
        self._drf_refs_changed()

    def _ref_links_live(self):
        """열려 있는 '고정 레퍼런스 관리' 대화상자의 안쪽 부품(없으면 None)."""
        form = self.ref_links_form
        return form if form is not None and self.dialog.is_open else None

    def reflinks_close(self):
        if self._ref_links_live() is None:
            return None
        self.close_dialog()
        return "closed"

    def reflinks_escape(self):
        if self._ref_links_live() is None:
            return None
        if self.ref_links.deleting is not None:                                       # 지우기 확인이 있으면 먼저 그것을 그만둔다
            self.ref_links.cancel_delete()
            form = self._ref_links_live()
            if form is not None:
                form.refresh()
            return "cancel_delete"
        self.close_dialog()
        return "closed"

    def reflinks_new(self):
        form = self._ref_links_live()
        if form is None:
            return None
        self.ref_links.start_new()
        form.fill("", "")
        form.refresh()
        form.focus_start()

    def reflinks_edit(self, link_id):
        form = self._ref_links_live()
        if form is None:
            return None
        link = self.ref_links.start_edit(link_id)
        if link is not None:
            form.fill(link.alias, link.url)
            form.focus_start()
        form.refresh()

    def reflinks_save(self):
        form = self._ref_links_live()
        if form is None:
            return None
        saved = self.ref_links.save(form.alias_text(), form.url_text())
        form.refresh()
        if saved:
            self._drf_refs_changed()
        return saved

    def reflinks_delete(self, link_id):
        form = self._ref_links_live()
        if form is None:
            return None
        if self.ref_links.ask_delete(link_id):
            form.refresh()
            form.focus_confirm()

    def reflinks_delete_yes(self):
        form = self._ref_links_live()
        if form is None:
            return None
        done = self.ref_links.delete_confirmed()
        if done:
            form.fill("", "")                                                           # 지운 링크를 고치던 중이었으면 편집 칸을 비운다
        form.refresh()
        if done:
            self._drf_refs_changed()
        form.focus_start()
        return done

    def reflinks_delete_no(self):
        form = self._ref_links_live()
        if form is None:
            return None
        self.ref_links.cancel_delete()
        form.refresh()
        form.focus_start()

    def drf_post_type(self, key):
        if self.state.drafts.set_post_type(key):
            self._live_drafts(options=True)

    def drf_toggle_image(self):
        self.state.drafts.toggle_image()
        page = self._drafts_screen()
        if page is not None:
            from . import draft_screen as ds
            ds.refresh_image(page, self.state.drafts.view()["normal"]["side"]["image"])

    def drf_checks_toggled(self, key, opened):
        """확인 권장의 펼침·접힘을 기억만 한다(다시 그리지 않는다) — 모든 글 공통 묶음만 기억한다."""
        if key == "common":
            self.state.drafts.set_common_open(opened)

    def drf_remake(self):
        """`다시 만들기` — 고친 제목·본문이 사라지면 확인창이 먼저다(처음 포커스는 취소). 바꾼 블로그·글 유형·선택 입력으로 새 초안을 만든다(읽기뿐)."""
        controller = self.state.drafts
        dialog = controller.regen_dialog()
        if dialog is not None:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.drf_remake_confirmed, safe_focus=True, on_cancel=controller.discard_regen)
            return
        self.drf_remake_confirmed()

    def drf_remake_confirmed(self):
        status, _job = self.state.drafts.start_regenerate(**self.drafts_bridge.callbacks())
        if status in ("started", "photos"):
            self.render()                                                          # 만드는 중 모습(또는 사진 정보 검사가 막았다는 알림 줄)으로 다시 그린다
        elif status == "busy":
            self.notify(T["load_busy"])

    def drf_action(self, key):
        """아래 고정 행동 줄의 단추(`더보기 ⋮` 로 접힌 것 포함) — `네이버 글쓰기 열기` 는 주소만 열고, `글 검토로 보내기` 는 글 검토로 옮기며(BRIDGE, D-1070) 나머지는 복사다."""
        if key == "open":
            self.drf_open()
        elif key == "save":
            self.drf_save()
        elif key == "bridge":
            self.drf_bridge()
        else:
            self.drf_copy(key)

    def drf_bridge(self):
        """`검토로 보내기`(단일 스텝 글쓰기 ②→③) — 지금 편집기의 제목·본문(저장하지 않고 고친 곳도 함께)을 그 자리에서 글 검토에 넘기고,
        다른 탭으로 옮기지 않고 같은 화면의 ③ 검토·수정 단계로 간다. 사전 채운 `글 가져오기` 대화상자는 띄우지 않는다.
        같은 제목·본문의 글이 이미 있으면 그 글을 열어 ③ 으로 간다(새 글을 늘리지 않는다). 실패하면 초안은 그대로 두고 한 줄로 알린다."""
        sent = self.state.drafts.bridge_text()
        if sent is None:
            self.notify(T["drf_bridge_why_making"])
            return
        posts = self.state.posts
        if posts.busy or posts.import_open:
            self.notify(T["post_busy"])
            return
        title, body = sent
        if not posts.open_bridge():
            self.notify(T["post_busy"])
            return
        status, _job = posts.start_import(title, body, **self.posts_write_bridge.callbacks())
        if status == "started":
            self.state.write_step = 3
            self.render()
            return
        posts.close_import()
        self.notify(T["post_fail_input_plain"] if status == "invalid" else T["post_approve_why_restoring"] if status == "restoring" else T["drf_wf_send_failed"])
        return status

    def drf_copy(self, item):
        """복사 단추 — **복사 전 관문**을 지난 글만 클립보드에 쓴다: 키·토큰 모양이면 막고(안내창), 이 글에만 해당하는 확인 권장·분야 못 읽음·점검 걸림·거의 안 고침이 있으면 확인창이 먼저다(처음 포커스는 취소).
        클립보드에 쓰는 곳은 `_drf_do_copy` 하나이고 그곳은 관문이 '복사해도 된다' 고 한 글이나 확인창의 `그래도 복사` 를 거친 글만 받는다."""
        controller = self.state.drafts
        kind, payload = controller.copy_decision(item)
        if kind == "copy":
            self._drf_do_copy(item, payload)
        elif kind == "blocked":
            self.show_dialog(payload["title"], payload["body"], ok=payload["ok"], cancel=None)
        elif kind == "confirm":
            self.show_dialog(payload["title"], payload["body"], ok=payload["ok"], cancel=payload["cancel"], on_ok=lambda: self.drf_copy_confirmed(item), safe_focus=True, on_cancel=controller.discard_copy)

    def drf_copy_confirmed(self, item):
        text = self.state.drafts.confirm_copy(item)
        if text is None:
            self.notify(T["drf_copy_failed"])
            return
        self._drf_do_copy(item, text)

    def _drf_do_copy(self, item, text):
        if not self.copy(text):
            self.notify(T["drf_copy_failed"])
            return
        controller = self.state.drafts
        controller.mark_copied(item)
        self._show_copy_look(item, True)
        timer = self._copy_timers.get(item)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda item=item: self._clear_copy_look(item))
            self._copy_timers[item] = timer
        timer.start(K.COPY_FEEDBACK_MS)                                              # 1.5~2초(C-Type §10.6) 동안 `✓ 본문 복사됨` — 성공색과 글자가 함께 바뀐다

    def _show_copy_look(self, item, copied):
        page = self._drafts_screen()
        if page is not None:
            from . import draft_screen as ds
            ds.show_copy(page, item, self.state.drafts.copied_text(item), copied)

    def _clear_copy_look(self, item):
        self.state.drafts.clear_copied(item)
        self._show_copy_look(item, False)

    def drf_open(self):
        """`네이버 글쓰기 열기` — **주소만 연다**(자동 로그인·입력·발행 없음). 프로필의 블로그 주소가 `https://blog.naver.com/<아이디>` 모양이 아니면 단추가 꺼져 있고 이 길에서도 열지 않는다."""
        url, why = self.state.drafts.open_info()
        if not url.startswith("https://blog.naver.com/"):
            self.notify(why or T["drf_open_why_profile"])
            return
        try:
            opened = self._url_opener(url)
        except Exception:                                                            # 브라우저를 못 여는 환경 — 주소는 오류에 담지 않는다
            opened = False
        if not opened:
            self.notify(T["drf_open_failed"])

    def open_release_page(self, url="", *_):
        """`릴리스 페이지 열기`(버전·업데이트 한눈 카드, D-1203) — 공개 릴리스 페이지 주소만 기본 브라우저로 연다(설치·접속·로그인 없음).
        주소는 기존 브라우저 열기 이음(`_url_opener` — `guarded_open` 을 먼저 지난다)으로 열고, 모양이 아니거나 못 열면 한 줄로 알린다."""
        try:
            opened = self._url_opener(url) if url else False
        except Exception:                                                            # 브라우저를 못 여는 환경 — 주소는 오류에 담지 않는다
            opened = False
        if not opened:
            self.notify(T["upd_overview_release_failed"])

    # ---- 저장한 초안(D-361) — 저장·목록·열기·지우기는 사용자가 눌렀을 때만 시작하는 작업이다(한 번에 하나, 작업 스레드). 서비스·보관함·파일은 컨트롤러와 공급자가 맡는다(이 함수들은 직접 부르지 않는다) ----
    def drf_save_shortcut(self):
        """Ctrl+S — 초안 작성 화면에 초안이 열려 있고 확인창이 없을 때만 저장한다(그 밖의 화면·상태에서는 아무 일도 하지 않는다). 글 검토에서 글을 고치는 중이면 그 글을 저장한다(POSTEDIT, D-1060 — `post_edit_shortcut`)."""
        if self.post_edit_shortcut():
            return
        if self.state.page == "drafts" and not self.dialog.is_open and self._drafts_screen() is not None:
            self.drf_save()

    def drf_save(self, after=None):
        """`저장` — 지금 편집기의 글을 저장한다(작업 스레드). 키·토큰 모양이 있으면 저장하지 않고 위치·종류만 알린다. 저장이 안 돼도 복사·편집은 그대로 쓸 수 있다. `after` 는 저장이 끝난 뒤 이어서 할 일(확인창에서 `저장` 을 골랐을 때)이다."""
        if after is None and self.assist_save_confirm():                                # 사용자가 직접 누른 저장 — AI 로 고친 글을 되돌릴 수 있는 동안엔 저장하면 되돌릴 수 없다고 먼저 묻는다(AI-1c)
            return
        status, _job = self.state.drafts.start_save(**self.store_bridge.callbacks(), after=after)
        if status == "started":
            self._live_drafts(save=True)
        elif status == "busy":
            self.notify(T["drf_save_why_busy"])
        elif status == "making":
            self.notify(T["drf_save_why_making"])
        elif status == "restoring":                                                   # 복원이 도는 동안은 저장하지 않는다 — 나가기·닫기를 이어 하지도 않는다(고친 내용이 그대로 남는다)
            self._notify_restoring()

    def _on_store_done(self, result):
        self._guarded(self._show_store_done, result, recover=self._recover_store)

    def _on_store_failed(self, failure):
        self._guarded(self._show_store_failed, failure, recover=self._recover_store)

    def _on_store_cancelled(self):
        self.state.drafts.store_pending = None

    def _show_store_done(self, result):
        controller = self.state.drafts
        op = (controller.store_pending or {}).get("op")
        if op == "save":
            status, after = controller.apply_saved(result)
            self._after_save(status, after)
        elif op == "list":
            if controller.apply_listing(result):
                self._render_drafts()
        elif op == "open":
            if controller.apply_opened(result):
                if self.state.page == "drafts":                                  # 저장한 초안을 열었다 — 단일 스텝 ② 초안 작성으로 이어서
                    if self.state.posts.open_id is not None:
                        self.state.posts.close_post(force=True)
                    self.state.write_step = 2
                self._render_drafts()
                self._start_image_request_restore()                               # 저장한 초안이면 같은 초안 번호의 가장 새 크루 이미지 요청을 찾아 상태를 되살린다
                self._start_shorts_restore()                                      # 보낸 쇼츠 요청(pending.json)이 있으면 대기·완료 상태를 되살린다(D-1206)
        elif op == "delete":
            if controller.apply_deleted(result):
                self._start_saved_list()
        elif op == "restore_photos":
            if controller.apply_photos_restored(result):
                self._photos_after_store()
        elif op == "clear_photos_trash":
            if controller.apply_trash_cleared(result):
                self._photos_after_store()

    def _show_store_failed(self, failure):
        controller = self.state.drafts
        op = (controller.store_pending or {}).get("op")
        if op == "save":
            kind, after = controller.apply_save_failed(failure)
            self._after_save_failed(controller.take_save_problem(), kind, after)
        elif op == "list":
            if controller.apply_list_failed(failure):
                self._render_drafts()
        elif op == "open":
            kind = controller.apply_open_failed(failure)
            self._render_drafts()
            if kind == "notfound":
                self._start_saved_list()
        elif op == "delete":
            if controller.apply_delete_failed(failure):
                self._start_saved_list()
        elif op == "restore_photos":
            if controller.apply_restore_photos_failed(failure) != "left":
                self._photos_after_store()
        elif op == "clear_photos_trash":
            if controller.apply_clear_trash_failed(failure) != "left":
                self._photos_after_store()

    def _after_save(self, status, after):
        """저장이 끝났다 — 저장 상태 줄·단추를 그 자리에서 바꾸고 알림(저장했어요 · 시각)을 띄운다. 확인창에서 `저장` 을 골랐다면 이어서 나가거나 닫는다. 단 **사진 정보만** 저장하지 못했으면(`photos_failed`) 나가지 않고 글 저장 실패와
        같은 경고창을 먼저 띄운다(저장 안 하고 나가기 / 계속 고치기 — 그냥 나가면 고친 사진 정보가 사라진다)."""
        if status == "photos_failed":
            self.photos_card_refresh()
            self._after_save_failed(self.state.drafts.take_save_problem(), "photos", after)
            return
        if status != "saved":
            return
        controller = self.state.drafts
        self._live_drafts(save=True)
        self._assist_saved()                                                         # 저장했으니 AI 반영의 되돌리기 스냅샷과 단추를 지운다(`AI 반영함` 칩은 남는다)
        self.photos_card_refresh()                                                    # 사진 정보도 함께 저장했으면 카드의 '고쳤어요' 안내가 사라진다
        self.notify(controller.notice[1] if controller.notice else "", controller.notice[0] if controller.notice else None)          # 사진 정보는 저장하지 않았다는 안내(info)는 토스트에도 그 색 줄이 보인다(POLISH-1 PQ-25) — 평소 저장 알림(ok)은 예전 모양 그대로
        if after is not None:
            self._continue_after(after)

    def _after_save_failed(self, problem, kind, after):
        """저장하지 못했다 — 키·토큰 모양이면 위치·종류를 알리는 창(확인 하나), 그 밖은 알림 줄. 확인창에서 `저장` 을 골랐다면 **나가기를 막지 않되 경고**하는 창이다(저장 안 하고 나가기 / 계속 고치기, 처음 포커스는 계속 고치기)."""
        controller = self.state.drafts
        if kind == "left" or problem is None:
            return
        self._live_drafts(save=True)
        dialog = controller.save_failure_dialog(problem, after)
        if dialog is None:
            self.notify(problem.user_message)
        elif after is None:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=None)
        else:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=lambda: self._continue_after(after), safe_focus=True, on_cancel=controller.discard_leave)

    def _continue_after(self, after):
        """저장한 뒤(또는 저장 안 하고) 하려던 일 — 화면 옮기기·저장한 초안 목록 보기·앱 닫기·다른 주제로 새 초안."""
        kind, payload = after
        if kind == "leave":
            payload()                                                                  # `go` 가 만들어 둔 이동 함수(`go(key, force=True)`)
        elif kind == "list":
            self._drf_show_saved_now()
        elif kind == "close":
            self._close_after_drafts()
        elif kind == "make":
            self._write_make_force(payload)

    def _show_leave_choices(self, dialog, after):
        """떠나기·앱 닫기 앞의 세 갈래 확인창 — `저장`(처음 포커스) / `저장 안 하고 나가기`(위험 단추) / `계속 고치기`(취소·Esc 와 같다)."""
        if dialog.get("posts_edit"):                                              # 글 검토에서 고치던 글이 저장되지 않았다 — 같은 세 갈래이지만 저장·버리기가 글 고치기의 것이다(POSTEDIT, D-1060)
            self._post_edit_leave_choices(dialog, after)
            return
        controller = self.state.drafts
        handlers = {"save": lambda: self.drf_save(after=after), "discard": lambda: self._continue_after(after), "stay": None}
        self.show_choice_dialog(dialog["title"], dialog["body"], [(choice["key"], choice["text"], choice["kind"], handlers[choice["key"]]) for choice in dialog["choices"]], first=dialog["first"],
                                on_cancel=controller.discard_leave)

    def _recover_store(self, error):
        """저장 작업의 답을 받다 예외가 났다 — 쉬운 안내만 하고 초안·편집은 그대로 둔다(저장 실패가 다른 기능을 막지 않는다). 예외 이름만 표준 오류에 남긴다."""
        report_unexpected(type(error), "")
        self.state.drafts.store_pending = None
        self.notify(T["drf_savefail_other"])
        try:
            self._live_drafts(save=True)
        except Exception:
            self.notify(T["job_failed"])

    def _start_saved_list(self, render=True):
        """저장한 초안 목록을 읽는다(읽기만) — 저장 기능이 없는 공급자거나 다른 저장 작업이 도는 중이면 아무것도 하지 않는다."""
        status, _job = self.state.drafts.start_list(**self.store_bridge.callbacks())
        if status == "started" and render:
            self._render_drafts()

    def drf_show_saved(self):
        """머리의 `저장한 초안` — 저장한 초안 목록으로 간다(열려 있던 초안은 떠난다: 고친 내용이 저장되지 않았으면 세 갈래 확인창이 먼저)."""
        controller = self.state.drafts
        dialog = controller.leave_dialog("leave")
        if dialog is None:
            self._drf_show_saved_now()
        elif "choices" in dialog:
            self._show_leave_choices(dialog, ("list", None))
        else:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self._drf_show_saved_now, safe_focus=True, on_cancel=controller.discard_leave)

    def _drf_show_saved_now(self):
        self.state.drafts.leave()
        self._start_saved_list(render=False)
        self.render()

    def home_go_settings(self):
        """홈 연결 상태의 `설정으로 가기` — 설정 화면으로 간다(이동 전용, D1-3)."""
        self.go("settings")

    def home_recommend(self, screen):
        """홈의 빈 추천 구역에 붙은 바로 할 일 단추 — 주제 후보·블로그 관리 화면으로만 간다(이동 전용, 결정 D-1204)."""
        if screen in ("topics", "blogs"):
            self.go(screen)

    def home_saved_drafts(self):
        """홈의 `저장한 초안 보기` — 초안 작성 화면의 저장한 초안 목록으로 간다(이미 있는 완성된 화면으로 가는 길 하나 — D-364). 초안이 열려 있지 않으면 `go` 가 목록을 읽는다."""
        self.go("drafts")

    def home_kpi(self, key):
        """홈 KPI 카드를 눌렀을 때 — 그 카드가 가리키는 화면/탭으로 옮긴다(가는 곳은 `board_view.kpi_target` 이 정하고, 주제 후보 거르기는 `AppState.kpi_go_target` 이 맞춘다). 모르는 열쇠면 아무것도 하지 않는다."""
        screen = self.state.kpi_go_target(key)
        if screen is not None:
            self.go(screen)

    def drf_saved_retry(self):
        self._start_saved_list()

    def drf_saved_open(self, draft_id):
        """목록의 `열기` — 저장한 초안을 연다(읽기만). 열리는 동안은 읽는 중 모습이다."""
        status, _job = self.state.drafts.start_open_saved(draft_id, **self.store_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "busy":
            self.notify(T["load_busy"])

    def drf_saved_delete(self, draft_id):
        """목록의 `지우기` — 확인창이 먼저다(처음 포커스는 취소). 지우기 직전 상태는 서비스가 백업해 둔다."""
        controller = self.state.drafts
        if self.state.save_blocked():                                                 # 복원이 도는 동안은 지울 수 없는 일을 묻지 않는다(F030)
            self._notify_restoring()
            return
        dialog = controller.delete_dialog(draft_id)
        if dialog is not None:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self._drf_delete_confirmed, danger=True, safe_focus=True, on_cancel=controller.discard_delete)

    def _drf_delete_confirmed(self):
        status, _job = self.state.drafts.start_delete(**self.store_bridge.callbacks())
        if status == "started":
            self._render_drafts()
        elif status == "restoring":                                                   # 확인창이 떠 있는 사이에 복원이 시작됐다 — '확인창을 보였다' 표시도 거둔다
            self.state.drafts.discard_delete()
            self._notify_restoring()
        elif status == "busy":
            self.notify(T["load_busy"])

    def _guarded(self, work, *args, recover=None):
        try:
            work(*args)
        except Exception as error:
            (recover or self._recover)(error)

    def _recover(self, error):
        """화면 스레드에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 오류 상태로(예외 이름만 진단 정보에, 내용·경로는 싣지 않는다). 오류 화면마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)                                           # 원인은 한 줄(예외 이름 + 가리고 경로를 지운 글)로 표준 오류에 남긴다 — 화면에는 쉬운 문장뿐이라 조용한 실패가 되지 않게
        self.state.apply_unexpected(error, self.clock.now())
        try:
            self.render()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 키 연결(P4f) — 설정 화면의 연결 카드. 읽기는 위의 연결 읽기 그대로, 쓰기는 사용자가 단추를 눌렀을 때만 시작하는 작업(작업 스레드)이다 ----
    def wipe_clipboard(self, texts):
        """붙여 넣은 키와 같은 글이 클립보드에 있으면 비운다(없으면 아무것도 안 한다). 클립보드를 못 다뤄도 앱은 계속된다."""
        try:
            return bool(self._clipboard_wipe(texts))
        except Exception:                                                         # 클립보드를 못 쓰는 환경 — 입력한 글은 오류에 담지 않는다
            return False

    def _keys(self):
        return self.state.keys

    def _after_key_start(self, status, detail=None):
        """쓰기를 시작한 결과 — 시작했으면 쓰는 동안 단추가 꺼진 모습으로 다시 그린다. 이미 쓰는 중이면 안내만(두 번째 클릭은 아무 일도 하지 않는다). 바뀐 것이 없으면 그 안내(위 띠)를 보인다."""
        if status == "started":
            self.render()
        elif status == "busy":
            self.notify(T["keys_busy"])
        elif status == "nothing":
            self.render()
        else:
            self.notify(T["keys_fail_other"])
        return status

    def api_card_create(self):
        """설정 '새 API 카드 만들기' — 제공처 고르기 창을 연다(다섯 제공처만, 못 고르는 것은 까닭과 함께 꺼져 있다)."""
        from ..core.api_cards import choices_vm
        form = ProviderChooser(choices_vm(self.state.conn_data, self._keys()), self)
        self.dialog.clear()
        self.dialog.setAccessibleName(T["apicard_choose_title"])
        self.dialog.layout_.addWidget(form)
        form.show()
        self._dialog_return = QApplication.focusWidget()
        self.dialog.present()
        self._trap_focus(True, self.dialog)
        form.focus_start()
        self.api_card_chooser = form
        return form

    def api_card_choose(self, purpose):
        """제공처를 골랐다 — 같은 카드 입력 창(기존 키 등록 대화상자)을 연다. 직접 붙여 넣기와 구글 JSON 파일 고르기는 그 창 안에 있다."""
        self.close_dialog(confirmed=True)
        return self.key_register(purpose)

    def api_card_make_from_wizard(self, slot):
        """블로그 추가 단계의 키 단계에서 'API 카드 만들기' — 연결 정보를 새로 읽은 뒤 구글 블로그 연결 카드 입력 창을 단계 안에서 연다(설정으로 오가지 않는다).
        저장하면 단계가 다시 읽어 다음 단계로 가고, 취소하면 단계에 그대로 남는다. 읽는 동안 뒤로 가거나 종류를 바꾸면 읽기가 끝나도 창을 열지 않는다(`_api_card_wizard_ready` 가 지금 단계·슬롯·안내를 확인한다)."""
        self._api_card_wizard_slot = slot
        if self.state.conn_loading:
            return True                                                              # 이미 읽는 중이다 — 끝나면 `_api_card_wizard_ready` 가 연다
        job = self.state.start_conn_load(**self.conn_bridge.callbacks())
        if job is None:
            self._api_card_wizard_ready()                                            # 읽기를 시작하지 못했다 — 지금 값으로라도 열어 본다
        return True

    def _api_card_wizard_ready(self):
        slot, self._api_card_wizard_slot = self._api_card_wizard_slot, ""
        if not slot:
            return
        wizard = getattr(self, "blog_wizard", None)
        state = wizard.state if wizard is not None else None
        if (self.state.page != "blogs" or not getattr(self, "blog_wizard_open", False)
                or state is None or state.step != "key" or state.slot != slot or state.note != "key_card_open"):
            if wizard is not None:                                                   # 읽는 동안 뒤로 갔거나 종류·슬롯이 바뀌었다 — 취소한 줄 알았던 창을 뒤늦게 열지 않고 조용히 버린다(같은 슬롯 키 단계로 돌아왔어도 뒤로 가기·종류 변경이 안내를 지웠으므로 여기서 걸린다)
                wizard.withdraw_key_card_note()
            return
        from ..core.blogger import SLOT_NAMES
        self._api_card_wizard_open = True
        try:
            opened = self.key_register("blogger", alias=SLOT_NAMES.get(slot))
        except Exception:
            self._api_card_wizard_open = False                                       # 예외로 열지 못했다 — 슬롯은 이미 소비돼 읽기 예외 복구의 abandon 이 닿지 않으므로 여기서 거둔다(남으면 다음 키 쓰기 성공 때 엉뚱한 다시 읽기가 간다)
            wizard.withdraw_key_card_note()                                          # '입력 창을 열었어요' 안내도 함께 거둔다
            raise                                                                    # 예외 자체는 부른 쪽 복구(`_recover_conn`)가 알린다 — 숨기지 않는다
        if opened is None:
            self._api_card_wizard_open = False                                       # 열지 못했다(까닭은 key_register 가 알렸다) — 단계에 그대로 남는다
            wizard.withdraw_key_card_note()                                          # '입력 창을 열었어요' 안내가 사실과 어긋나지 않게 거둔다

    def _api_card_wizard_abandon(self):
        if self._api_card_wizard_slot:
            self._api_card_wizard_slot = ""
            wizard = getattr(self, "blog_wizard", None)
            if wizard is not None:
                wizard.withdraw_key_card_note()                                      # 열지 못했으므로 '입력 창을 열었어요' 안내를 거둔다
            self.notify(T["keys_fail_other"])

    def key_register(self, purpose, alias=None):
        """'키 등록' — 대화상자를 연다(쓰는 중이거나 저장소를 못 쓰거나 자리가 없으면 까닭을 알리고 열지 않는다)."""
        keys = self._keys()
        draft = keys.open_register(purpose, alias=alias)
        if draft is None:
            info = keys.info(purpose)
            register = keys.register_vm(info) if info is not None else None
            self.notify(register["reason"] if register and register["reason"] else T["keys_fail_other"])
            return None
        self.show_key_dialog(draft)
        return draft

    def show_key_dialog(self, draft):
        """키 등록 대화상자를 보인다 — 닫히거나 다른 대화상자로 바뀔 때 어느 길로든 입력 칸을 비우도록 정리 훅을 건다."""
        form = KeyDialog(draft, self)
        self.dialog.clear()
        draft.submitted = False
        self.dialog.cleanups.append(form.wipe)
        self.dialog.cleanups.append(lambda: self._drop_draft(draft))                    # 저장 말고 어느 길로든 닫히면(Esc·X·취소·다른 대화상자) 초안도 버린다 — 확인 단계에서 닫았다가 빈 칸으로 다시 열리지 않게
        self.dialog.setAccessibleName(draft.vm()["a11y"])
        self.dialog.layout_.addWidget(form)
        form.show()                                                                      # 이미 열려 있는 대화상자의 안쪽을 바꿔 끼울 때 새 부품은 다음 차례에야 보여서 높이 계산에서 빠진다 — 바로 보인다고 알려 둔다
        self._dialog_return = QApplication.focusWidget()
        self.dialog.present()
        self._trap_focus(True, self.dialog)
        form.focus_start()
        self.key_form = form
        return form

    def _drop_draft(self, draft):
        keys = self._keys()
        if keys.draft is draft and not draft.submitted:
            keys.close_register()
            self._api_card_wizard_open = False                                       # 단계에서 연 창을 저장 없이 닫았다 — 단계에 그대로 남는다

    def key_add(self, draft, box):
        """저장 — 키는 통(`SecretBox`)에 담겨 컨트롤러로 간다. 시작하지 못하면(문제·쓰는 중) 통은 비워지고 문제가 있으면 대화상자를 다시 열어 칸 옆에 보인다(별칭은 남고 키는 다시 입력)."""
        status, detail = self._keys().start_add(draft.purpose, draft.provider, draft.alias, box, draft.terms, **self.keys_bridge.callbacks())
        if status == "invalid":
            draft.step = "input"
            self.show_key_dialog(draft)
            return status
        if status != "started":
            self._keys().close_register()                                             # 시작하지 못했다(쓰는 중·쓸 수 없음) — 대화상자는 닫혔으니 초안도 버린다
            self._api_card_wizard_open = False
        return self._after_key_start(status, detail)

    def key_cancel(self):
        """등록 취소·Esc·닫기 — 입력 칸을 비우고(정리 훅) 초안을 버린다."""
        self.close_dialog()
        self._keys().close_register()
        self._api_card_wizard_open = False

    def key_file_path(self):
        """'구글에서 받은 파일로 채우기' 의 파일 고르기 — 고른 파일의 **위치만** 돌려준다(고르지 않으면 빈 글). 읽는 일은 `ui/core/key_file.py` 가 한다. 진짜 윈도 대화상자는 `qt_file_picker` 한 곳뿐이고 시험은 가짜 선택기(`file_picker=`)를 넣는다."""
        return self._file_picker(self, T["keyfile_dialog_title"], T["keyfile_dialog_filter"])

    def key_action(self, purpose, ref, action):
        """행 단추 — 삭제·별칭은 먼저 대화상자, 나머지는 바로 쓰기 작업을 시작한다."""
        keys = self._keys()
        callbacks = self.keys_bridge.callbacks()
        self._key_click = (ref, action)                                           # 쓰기가 끝나 다시 그린 뒤 포커스를 돌려줄 곳
        if action == "delete":
            return self.key_delete(purpose, ref)
        if action == "rename":
            return self.key_rename_dialog(purpose, ref)
        if action == "test":
            return self._after_key_start(*keys.start_test(purpose, ref, **callbacks))
        if action in ("up", "down"):
            return self._after_key_start(*keys.start_move(purpose, ref, -1 if action == "up" else 1, **callbacks))
        if action.startswith("state:"):
            return self._after_key_start(*keys.start_state(purpose, ref, action.split(":", 1)[1], **callbacks))
        return None

    def key_delete(self, purpose, ref):
        """삭제 — 확인창이 먼저다(무엇이 지워지는지·되돌릴 수 없다는 것, 처음 포커스는 취소). '지우기' 를 눌러야 쓰기가 시작된다."""
        keys = self._keys()
        info, entry = keys.info(purpose), keys.entry(purpose, ref)
        if info is None or entry is None or keys.busy:
            self.notify(T["keys_busy"] if keys.busy else T["keys_fail_notfound"])
            return None
        dialog = keys.delete_dialog(info, entry)
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=lambda: self.key_delete_confirmed(purpose, ref), danger=True, safe_focus=True)
        return dialog

    def key_delete_confirmed(self, purpose, ref):
        return self._after_key_start(*self._keys().start_remove(purpose, ref, **self.keys_bridge.callbacks()))

    def key_rename_dialog(self, purpose, ref):
        keys = self._keys()
        info, entry = keys.info(purpose), keys.entry(purpose, ref)
        if info is None or entry is None or keys.busy:
            self.notify(T["keys_busy"] if keys.busy else T["keys_fail_notfound"])
            return None
        form = RenameForm(keys.rename_dialog(info, entry), purpose, ref, self)
        self.dialog.clear()
        self.dialog.setAccessibleName(T["keys_ren_title"])
        self.dialog.layout_.addWidget(form)
        form.show()
        self._dialog_return = QApplication.focusWidget()
        self.dialog.present()
        self._trap_focus(True, self.dialog)
        form.focus_target().setFocus(Qt.OtherFocusReason)
        self.key_rename_form = form
        return form

    def key_rename(self, purpose, ref, name):
        """별칭 바꾸기 '바꾸기' — 문제가 있으면 대화상자에 남아 칸 옆에 문장이 보이고(입력은 남는다), 아니면 대화상자를 닫고 쓰기를 시작한다."""
        status, detail = self._keys().start_rename(purpose, ref, name, **self.keys_bridge.callbacks())
        if status == "invalid":
            return status, detail
        self.close_dialog()
        self._after_key_start(status, detail)
        return status, detail

    def _on_keys_written(self, outcome):
        self._guarded(self._show_keys_written, outcome, recover=self._recover_keys)

    def _on_keys_failed(self, failure):
        self._guarded(self._show_keys_failed, failure, recover=self._recover_keys)

    def _on_keys_cancelled(self):
        self._guarded(self._show_keys_failed, None, recover=self._recover_keys)

    def _reload_after_keys(self):
        """키 쓰기가 끝나 파일이 바뀌었다 — 연결 정보를 다시 읽는다(읽기 작업, 작업 스레드). 이미 읽는 중이면 그 읽기가 끝난 뒤의 값이 새 값이라 안내 없이 둔다."""
        keys = self._keys()
        if not keys.reload_wanted:
            return
        if self.state.conn_loading:                                                   # 이미 읽는 중이다 — 쓰기 전에 시작했을 수 있다: 그 읽기가 끝난 뒤(`_show_conn_*`) 한 번 더 읽는다
            keys.reloading = True
            return
        keys.reload_wanted = False
        job = self.state.start_conn_load(**self.conn_bridge.callbacks())          # 시작하지 못하면 단추를 꺼 두지 않는다(켜 둘 새 값이 영영 안 온다)
        keys.reloading = job is not None                                             # 새 값을 받을 때까지 단추는 꺼져 있다(`apply_connections` 가 켠다)

    def _want_key_focus(self):
        work = self._keys().pending or {}
        self._key_focus_wanted = (work.get("kind", ""), work.get("purpose", ""), self._key_click)

    def _show_keys_written(self, outcome):
        keys = self._keys()
        self._want_key_focus()
        keys.apply_write_ok(outcome)
        self._reload_after_keys()
        if self.state.page in ("settings", "home"):
            self.render()
        self._give_key_focus()                                                        # 새 값을 읽는 중이면 아직 안 된다 — 받은 뒤(`_show_conn_loaded`)에 돌려준다
        keys.focus_after = None
        if self._api_card_wizard_open:                                                # 블로그 추가 단계에서 만든 카드다 — 단계가 다시 읽어 다음 단계로 간다(카드가 설정 목록에도 나타난다)
            self._api_card_wizard_open = False
            if getattr(outcome, "kind", "") == "added" and self.state.page == "blogs" and getattr(self, "blog_wizard_open", False):
                self.blog_wizard.send("reread")
                self._wizard_refresh()

    def _give_key_focus(self):
        """쓰기가 끝나고 새 값으로 다시 그린 뒤 포커스를 돌려준다 — API 카드 구역의 단추(`apicard:`)를 먼저 보고 없으면 기존 용도 카드(fallback)의 행 단추로 간다. 행 단추는 방금 누른 단추(없어졌거나 꺼졌으면 반대쪽·다른 단추), 만들기·지우기는 '새 API 카드 만들기'(못 누르면 그 카드의 '키 등록', 그것도 못 누르면 아무 데도 두지 않는다).
        아직 쓰는 중이거나 새 값을 읽는 중이면 나중에, 다른 대화상자가 열려 있거나 설정 화면이 아니면 하지 않는다(대화상자·다른 화면의 포커스를 뺏지 않는다)."""
        wanted = self._key_focus_wanted
        if wanted is None or self._keys().busy:
            return
        self._key_focus_wanted = None
        if self.state.page != "settings" or self.dialog.is_open:
            return
        kind, purpose, (ref, action) = wanted
        if kind in ("add", "remove") or not ref:
            candidates = ("apicard:create", f"key-register:{purpose}")
        else:
            names = {"up": ("up", "down"), "down": ("down", "up")}.get(action, (action, "test", "rename"))
            candidates = tuple(f"apicard:{purpose}:{ref}:{name}" for name in names) + tuple(f"key:{ref}:{name}" for name in names)
        for key in candidates:
            for widget in self.centralWidget().findChildren(QWidget):
                if widget.property("focus_key") == key and widget.isEnabled() and widget.isVisibleTo(self):
                    widget.setFocus(Qt.OtherFocusReason)
                    return

    def _show_keys_failed(self, failure):
        keys = self._keys()
        work = (keys.pending or {}).get("kind", "")
        self._want_key_focus()
        kind = keys.apply_write_failed(failure)
        draft = keys.draft if work == "add" else None                                  # 등록이 아닌 쓰기의 실패는 등록 대화상자와 상관없다
        self._reload_after_keys()
        if self.state.page in ("settings", "home"):
            self.render()
        if draft is not None and kind in ("invalid", "duplicate", "terms") and (self.state.page == "settings" or self._api_card_wizard_open):
            self._key_focus_wanted = None
            self.show_key_dialog(draft)                                               # 고칠 수 있는 입력 문제 — 별칭은 남고 키는 다시 입력, 문제는 칸 옆에(단계에서 연 창도 단계 안에서 다시 연다)
        else:
            self._api_card_wizard_open = False
            self._give_key_focus()

    def _recover_keys(self, error):
        """키 쓰기 슬롯에서 예외가 났다 — 쉬운 문장만 알리고(예외 이름·내용은 화면에 없다) 화면은 그대로 둔다. 표준 오류에도 **예외 이름만** 남긴다(내용은 싣지 않는다 — 키 입력과 닿는 곳이라 어떤 글도 새지 않게)."""
        report_unexpected(type(error), "")
        self._key_focus_wanted = None
        self._keys().apply_unexpected(error)
        try:
            if self.state.page in ("settings", "home"):
                self.render()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 내 글 문체 참고값 보기(N-3a) — 설정 화면 맨 아래 카드가 여는 **읽기 전용** 대화상자. 저장·AI·네트워크가 없고 프로필·설정·보관함을 읽지도 쓰지도 않는다. 읽기는 작업 스레드, 결과는 닫으면 모두 버려진다 ----
    def style_open(self):
        """카드의 `열기` — 대화상자를 연다(다른 대화상자가 열려 있으면 열지 않는다). 열 때마다 새 세대로 시작하고, 어느 길로든 닫히면 입력 칸·고른 글·결과를 모두 버린다."""
        if self.dialog.is_open:
            return None
        self.style.open()
        form = StyleDialog(self, self.style)
        self.dialog.clear()
        self.dialog.cleanups.append(self._style_discard)                                 # 단추·Esc·다른 대화상자로 바뀜·앱 닫기 — 어느 길로든 부른다
        self.dialog.setAccessibleName(T["style_title"])
        self.dialog.layout_.addWidget(form)
        form.show()                                                                      # 이미 열려 있던 대화상자 안쪽을 바꿔 끼울 때 새 부품이 높이 계산에서 빠지지 않게 바로 보인다고 알린다
        self._dialog_return = QApplication.focusWidget()
        self.dialog.present(STYLE_DIALOG_WIDTH)
        self._trap_focus(True, self.dialog)
        form.focus_start()
        self.style_form = form
        return form

    def _style_discard(self):
        """대화상자가 닫히거나 바뀔 때 — 입력 칸·고른 글·결과 표를 비우고 도는 계산의 답은 앞으로 받지 않는다(세대가 달라진다). 여러 번 불러도 같다."""
        form, self.style_form = self.style_form, None
        if form is not None:
            form.discard()
        self.style.close()

    def style_close(self):
        """`닫기` — 모두 버리고 닫는다(정리는 `_style_discard`)."""
        self.close_dialog()

    def style_pick(self):
        """`파일 고르기` — 파일 선택 창(위치만 준다)에서 글 파일 하나를 고른다. 취소하면(빈 위치) 읽지 않는다. 거절 문장은 대화상자 안에 보이고 경로·파일 이름은 어디에도 되풀이하지 않는다."""
        study, form = self.style, self.style_form
        if form is None or not study.is_open or not study.view(form.pasted_chars())["pick"]["enabled"]:
            return None
        path = self._file_picker(self, T["style_pick_title"], f"{T['style_pick_filter']} (*.txt *.md)")
        status = study.add_file(path, form.pasted_chars())
        form.refresh()
        if status != "cancelled":
            form.focus_after_pick()
        return status

    def style_remove(self, index):
        """고른 파일 하나를 뺀다."""
        form = self.style_form
        if form is not None and self.style.remove_file(index):
            form.refresh()
            form.focus_after_pick()

    def style_compute(self):
        """`계산하기` — 고른 글을 작업 스레드에서 읽고 센다(읽기뿐). 입력 칸의 글은 이때 한 번 읽어 값으로 넘기고, 숫자가 돌아오면 칸을 비운다."""
        study, form = self.style, self.style_form
        if form is None or not study.is_open:
            return None
        status, _job = study.start(form.pasted_text(), **self.style_bridge.callbacks())
        form.refresh()
        if status in ("refused", "nothing", "toomany"):
            form.focus_after_pick()
        return status

    def style_again(self):
        """`다른 글로 다시 하기` — 결과와 고른 글을 모두 버리고 고르기 모습으로."""
        study, form = self.style, self.style_form
        if form is None or not study.is_open:
            return
        study.reset()
        form.wipe_paste()
        form.refresh()
        form.focus_start()

    def _style_arrived(self, outcome):
        self._guarded(self._style_show, outcome, recover=self._style_recover)

    def _style_show(self, outcome):
        form = self.style_form
        if self.style.apply(outcome) and form is not None:                               # 세대가 다른(닫은 뒤·다시 한 뒤에 온) 결과는 받지 않는다
            form.wipe_paste()                                                            # 숫자를 센 뒤 입력 칸을 비운다
            form.refresh()
            form.focus_result()

    def _style_failed(self, failure):
        self._guarded(self._style_fail_show, failure, recover=self._style_recover)

    def _style_fail_show(self, failure):
        form = self.style_form
        if self.style.apply_failed(failure) and form is not None:
            form.refresh()
            form.focus_after_pick()

    def _style_cancelled(self):
        self.style.apply_cancelled()

    def _style_recover(self, error):
        """화면 스레드에서 예외가 났다 — 쉬운 문장만 알리고(예외 내용은 어디에도 없다) 고르기 모습으로 돌아간다. 표준 오류에도 **예외 이름만** 남긴다(글이 닿는 곳이라 내용은 싣지 않는다)."""
        report_unexpected(type(error), "")
        self.style.apply_unexpected()
        try:
            if self.style_form is not None:
                self.style_form.refresh()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 참고 글 보관함(결정 D-490) — '내 글 문체 참고값 보기' 대화상자 안의 단추가 여는 대화상자. 글 하나가 파일 하나로 사용자 데이터 폴더의 `references/` 에 남고(어댑터가 서비스를 부른다), 고르기·고치기·지우기를 한다.
    # 서비스 호출은 빠른 파일 읽기·쓰기라 곧바로 부르고 곧바로 받는다(규칙은 core 의 `ReferenceLibrary` — 세대 번호로 늦게 온 결과를 버릴 수 있다). 저장 안 한 변경은 닫기 단추·Esc·창 닫기(X·Alt+F4)·다른 글 열기·새 글이 모두 같은 확인을 거친다.
    def references_open(self):
        """`참고 글 보관함 열기` — 대화상자를 연다(문체 보기 대화상자가 열려 있으면 그것을 닫고 바꿔 연다). 다른 대화상자가 열려 있으면 열지 않는다. 어느 길로든 닫히면 편집 칸·목록을 모두 버린다."""
        if self.dialog.is_open and self.style_form is None:
            return None
        previous_focus = None if self.dialog.is_open else QApplication.focusWidget()
        self.references.open()
        form = ReferencesDialog(self, self.references)
        self.dialog.clear()                                                              # 열려 있던 문체 보기가 있으면 정리 훅(`_style_discard`)이 불린다
        self.dialog.cleanups.append(self._references_discard)
        self.dialog.setAccessibleName(T["ref_title"])
        self.dialog.layout_.addWidget(form)
        form.show()
        if previous_focus is not None:
            self._dialog_return = previous_focus
        self.dialog.present(REFERENCES_DIALOG_WIDTH)
        self._trap_focus(True, self.dialog)
        form.refresh()
        form.focus_start()
        self.references_form = form
        return form

    def _references_discard(self):
        """대화상자가 닫히거나 바뀔 때 — 편집 칸·목록을 비우고 늦게 오는 결과는 받지 않는다(세대가 달라진다). 여러 번 불러도 같다."""
        form, self.references_form = self.references_form, None
        if form is not None:
            form.discard()
        self.references.close()

    def _references_live(self):
        """열려 있는 보관함 대화상자의 안쪽 부품(없으면 None)."""
        form = self.references_form
        return form if form is not None and self.references.is_open else None

    def references_close(self):
        """`닫기` — 저장 안 한 변경이 있으면 먼저 버릴지 묻는다. 없으면 닫는다."""
        form = self._references_live()
        if form is None:
            return None
        if self.references.leave("close") == "ask":
            form.refresh()
            form.focus_confirm()
            return "ask"
        self.close_dialog()
        return "closed"

    def references_escape(self):
        """Esc — 규칙은 core(`ReferenceLibrary.escape`): 지우기 확인이 있으면 그만두고, 버릴지 묻는 중이면 계속 고치고, 저장 안 한 변경이 있으면 닫기 전에 묻고, 아니면 닫는다."""
        form = self._references_live()
        if form is None:
            return None
        action = self.references.escape()
        if action == "cancel_delete":
            self.references_delete_cancel()
        elif action == "keep_editing":
            self.references_discard_no()
        elif action == "ask_close":
            form.refresh()
            form.focus_confirm()
        elif action == "close":
            self.close_dialog()
        return action

    def references_guard_quit(self):
        """창 닫기(X·Alt+F4)가 왔다 — 보관함에 저장 안 한 변경이 있으면 닫지 않고 버릴지 묻는다 → 막았으면 True. 변경이 없으면 False(그대로 닫는다)."""
        form = self._references_live()
        if form is None or self.references.leave("quit") != "ask":
            return False
        form.refresh()
        form.focus_confirm()
        return True

    def references_select(self, ref_id, discard=False):
        """목록의 `열기` — 글을 열어 편집 칸에 채운다. 저장 안 한 변경이 있으면 버릴지 먼저 묻는다."""
        form = self._references_live()
        if form is None:
            return None
        status, opened = self.references.select(ref_id, discard=discard)
        if opened is not None:
            form.fill(opened.title, opened.body)
            opened = None
        form.refresh()
        if status == "dirty":
            form.focus_confirm()
        elif status == "opened":
            form.reveal_editor()                                                         # 목록이 길어도 편집 칸이 보이게
        return status

    def references_reload(self):
        """`다시 읽기` — 목록을 못 읽었을 때만 보이는 단추. 앞 거절 문장을 거두고 목록을 다시 읽는다(성공하면 포커스는 제목 칸, 또 실패하면 이 단추에 남는다)."""
        form = self._references_live()
        if form is None:
            return None
        status = self.references.reload()
        form.refresh()
        if status == "loaded":
            form.focus_start()
        return status

    def references_new(self, discard=False):
        """`새 글` — 편집 칸을 비우고 새 글 모습으로. 저장 안 한 변경이 있으면 버릴지 먼저 묻는다."""
        form = self._references_live()
        if form is None:
            return None
        status = self.references.new_post(discard=discard)
        if status == "ready":
            form.fill("", "")
        form.refresh()
        if status == "dirty":
            form.focus_confirm()
        return status

    def references_discard_yes(self):
        """'버리고 …' — 기다리던 일(다른 글 열기·새 글·닫기·프로그램 닫기)을 변경을 버리고 한다."""
        form = self._references_live()
        pending = self.references.take_pending() if form is not None else None
        if pending is None:
            return None
        if pending[0] == "select":
            return self.references_select(pending[1], discard=True)
        if pending[0] == "new":
            return self.references_new(discard=True)
        self.close_dialog()                                                              # 정리 훅이 편집 칸을 비운다
        if pending[0] == "quit":
            self.close()                                                                 # 보관함은 이제 없으므로 앞의 `closeEvent` 가 막지 않는다(초안 확인은 그대로 거친다)
        return pending[0]

    def references_discard_no(self):
        """'계속 고치기' — 기다리던 일을 그만두고 편집을 이어 간다."""
        form = self._references_live()
        if form is not None:
            self.references.keep_editing()
            form.refresh()
            form.focus_start()

    def references_save(self):
        """`저장` — 새 글이면 보관, 열린 글이면 덮어쓰기. 편집 칸의 글은 이때 한 번 읽어 값으로 넘기고, 거절되면 칸은 그대로 둔다."""
        form = self._references_live()
        if form is None:
            return None
        status = self.references.save(form.title_text(), form.body_text())
        form.refresh()
        return status

    def references_pick(self):
        """`파일에서 올리기` — 파일 선택 창(위치만 준다)에서 글 파일 하나를 골라 보관한다. 취소하면(빈 위치) 읽지 않는다. 거절 문장은 대화상자 안에 보이고 경로·파일 이름은 어디에도 되풀이하지 않는다."""
        form = self._references_live()
        if form is None:
            return None
        path = self._file_picker(self, T["ref_pick_title"], f"{T['ref_pick_filter']} (*.txt *.md)")
        status = self.references.add_file(path)
        path = None
        form.refresh()
        return status

    def references_delete(self):
        """`지우기` — 열려 있는 글을 지우려 한다(1단계 확인을 보인다)."""
        form = self._references_live()
        if form is None:
            return None
        status = self.references.ask_delete()
        form.refresh()
        if status == "step1":
            form.focus_confirm()
        return status

    def references_delete_next(self):
        """확인의 `계속`·`지우기` — 1단계면 2단계로, 2단계면 지운다(지우면 편집 칸을 비운다)."""
        form = self._references_live()
        if form is None:
            return None
        status = self.references.advance_delete()
        if status == "deleted":
            form.fill("", "")
        form.refresh()
        if status == "step2":
            form.focus_confirm()
        elif status in ("deleted", "refused"):
            form.focus_start()
        return status

    def references_delete_cancel(self):
        """`그만두기` — 지우지 않고 그만둔다."""
        form = self._references_live()
        if form is not None:
            self.references.cancel_delete()
            form.refresh()
            form.delete_button.setFocus(Qt.OtherFocusReason)

    # ---- 사진 정리(사진 연동 2단계, 결정 D-499) — 초안 작성 화면의 '사진 넣기(선택)' 줄과 '사진' 카드가 여는 창. 사진 목록은 초안 컨트롤러의 `photos`(`PhotoBoard`)가 메모리에서 고치고, 초안을 `저장` 할 때 저장한 판과 다르면 사진 정보도 함께 저장한다(3단계 — 아래 `_after_save`·되돌릴 사본). 사진 파일은 읽기만 한다 ----
    def photos_open(self, _checked=False):
        """`사진 정리 열기`·`사진 넣기` — 창을 연다. 다른 대화상자가 열려 있으면 열지 않는다. 어느 길로든 닫히면 칸·미리보기·대기열을 비운다(사진 목록은 남는다)."""
        if self.dialog.is_open:
            return None
        board = self.state.drafts.photos
        previous_focus = QApplication.focusWidget()
        board.open()
        form = PhotoSheet(self, board)
        self.dialog.clear()
        self.dialog.cleanups.append(self._photos_discard)
        self.dialog.setAccessibleName(T["pho_title"])
        self.dialog.layout_.addWidget(form)
        form.show()
        if previous_focus is not None:
            self._dialog_return = previous_focus
        self.dialog.present(PHOTO_DIALOG_WIDTH)
        self._trap_focus(True, self.dialog)
        self.photo_form = form
        form.refresh()
        form.focus_start()
        return form

    def _photos_discard(self):
        """대화상자가 닫히거나 바뀔 때 — 줄·그림을 비우고 컨트롤러를 닫힌 상태로 둔다(한도를 넘긴 글은 버린다). 여러 번 불러도 같다."""
        form, self.photo_form = self.photo_form, None
        if form is not None:
            form.discard()
        self.state.drafts.photos.shutdown()
        if self.ocr_runner is not None:
            self.ocr_runner.sync()                                                    # 창을 닫으면 기다리는·읽는 중인 글자 읽기 요청은 취소된다 — 읽는 쪽에 알린다
        self.photos_card_refresh()

    def _photos_live(self):
        form = self.photo_form
        return form if form is not None and self.state.drafts.photos.is_open else None

    def _photos_flush(self):
        """사진 정리 창이 열려 있으면 칸에 치는 중인 글(Enter·Tab 전)을 먼저 규칙에 넘긴다 — 앱 닫기·떠나기 질문이 뜨며 창을 치우기 전에 부른다(질문에서 취소해도 글이 남게 — 검증 S U-10). 창이 없으면 아무것도 하지 않는다."""
        form = self._photos_live()
        if form is not None:
            form.flush()

    def photos_close(self):
        """`닫기` — 아직 규칙에 넘기지 않은 글을 마지막으로 넘기고, 한도를 넘겨 반영하지 못한 글이 남았으면 처음 한 번은 닫지 않고 알린다."""
        form = self._photos_live()
        if form is None:
            return None
        form.flush()
        if self.state.drafts.photos.close() != "closed":
            form.refresh()
            return "warned"
        self.close_dialog()
        return "closed"

    def photos_escape(self):
        """Esc — 한꺼번에 확인의 확인 줄이 있으면 그것을 그만두고, 아니면 닫기와 같다."""
        form = self._photos_live()
        if form is None:
            return None
        board = self.state.drafts.photos
        if board.confirm_all_asked:
            form.act("cancel_confirm_all")
            return "cancel_confirm"
        if form.escape_ocr():                                                         # 글자 읽기 칸에서 할 일이 있으면(고치기·확인 줄·읽는 중 취소) 그것을 하고 창은 닫지 않는다
            return "cancel_ocr"
        return self.photos_close()

    def photos_pick(self):
        """`사진 추가` — 파일 선택 창(위치만 준다)에서 사진 여러 장을 골라 넣는다. 취소하면(빈 목록) 아무것도 하지 않는다. 못 넣은 파일은 창 안에 이름과 이유로 보이고 경로는 어디에도 남지 않는다."""
        form = self._photos_live()
        if form is None:
            return None
        paths = self._files_picker(self, T["pho_pick_title"], f"{T['pho_pick_filter']} {IMAGE_FILTER}")
        result = self.state.drafts.photos.add_paths(paths)
        paths = None
        form.refresh()
        return result

    def photos_relink(self, photo_id):
        """`다시 찾기` — 파일 선택 창에서 같은 사진의 새 위치를 골라 이어 붙인다."""
        form = self._photos_live()
        if form is None:
            return None
        path = self._file_picker(self, T["pho_relink_title"], f"{T['pho_pick_filter']} {IMAGE_FILTER}")
        status = self.state.drafts.photos.relink(photo_id, path)
        path = None
        form.refresh()
        return status

    def photos_card_refresh(self):
        """초안 작성 화면의 '사진' 카드와 '만드는 방법' 칸의 줄을 지금 사진 수에 맞춘다(화면 전체를 다시 그리지 않는다)."""
        page = self._drafts_screen()
        if page is not None:
            from . import draft_screen as ds
            ds.refresh_photos(page, self.state.drafts.photos_card())
            self._live_drafts(save=True)                                              # 사진 정보를 고치면 저장 상태 줄도 '고친 내용이 있어요' 로 바뀐다

    # ---- 미리보기 문서 저장(테스트 단계) — 네이버 임시저장 없이 사진을 포함한 초안을 한 파일 HTML 문서로 저장한다(D-1215). 저장은 작업 스레드의 서비스가 하고 여기서는 폴더 고르기·알림만 한다 ----
    def drf_preview_doc(self, _checked=False):
        """`미리보기 문서 저장` — 저장할 폴더를 고르게 하고(취소하면 아무 일도 없다) 작업 스레드에서 HTML 문서를 저장한다. 저장 결과는 `_on_preview_done` 이 알린다."""
        controller = self.state.drafts
        if not controller.preview_vm()["enabled"]:
            return "unavailable"
        folder = self._folder_picker(self, T["drf_preview_doc_pick_title"])
        if not folder:
            return "cancelled"
        status, _job = controller.start_preview_document(folder, **self.preview_bridge.callbacks())
        if status != "started":
            self.notify(T["drf_preview_doc_busy"])
        self.photos_card_refresh()
        return status

    def _on_preview_done(self, result):
        status = self.state.drafts.apply_preview_saved(result)
        self.photos_card_refresh()
        if status in ("saved", "failed"):
            self._preview_notice()

    def _on_preview_failed(self, failure):
        status = self.state.drafts.apply_preview_failed(failure)
        self.photos_card_refresh()
        if status != "left":
            self._preview_notice()

    def _on_preview_cancelled(self):
        self.state.drafts.apply_preview_cancelled()
        self.photos_card_refresh()

    def _preview_notice(self):
        controller = self.state.drafts
        if controller.notice:
            self.notify(controller.notice[1], controller.notice[0])
            controller.notice = None

    # ---- 크루에 이미지 요청(2단계 초안 작성) — 사진 카드의 `크루에 이미지 요청` 확인 창과, 대기·진행 중일 때만 5초마다 도는 상태 확인. 요청 파일은 이 컴퓨터 안의 폴더에만 쓴다(네트워크 호출 없음) ----
    def drf_image_request_open(self, _checked=False):
        """`크루에 이미지 요청`·`다시 요청` — 확인 창을 연다(다른 대화상자가 열려 있으면 열지 않는다). 어느 길로든 닫히면 고르기를 버린다."""
        if self.dialog.is_open or self._drafts_screen() is None:
            return None
        vm = self.state.drafts.image_request_dialog()
        if vm is None:
            return None
        from . import draft_screen as ds
        previous_focus = QApplication.focusWidget()
        form = ds.ImageRequestForm(self, vm)
        self.dialog.clear()
        self.dialog.cleanups.append(self._image_request_discard)
        self.dialog.setAccessibleName(vm["title"])
        self.dialog.layout_.addWidget(form)
        form.show()
        if previous_focus is not None:
            self._dialog_return = previous_focus
        self.dialog.present(ds.IMAGE_REQUEST_DIALOG_WIDTH)
        self._trap_focus(True, self.dialog)
        form.refresh()
        form.focus_start()
        self.image_request_form = form
        return form

    def _image_request_discard(self):
        """확인 창이 닫히거나 바뀔 때 — 고르기를 버린다(보낸 요청 상태는 그대로다)."""
        form, self.image_request_form = self.image_request_form, None
        if form is not None:
            form.discard()
        self.state.drafts.image_request_cancel()

    def _image_request_live(self):
        form = self.image_request_form
        return form if form is not None and self.dialog.is_open else None

    def drf_image_request_preset(self, preset):
        """그림 스타일 칩 — 고른 스타일 하나만 켜진다(글 한 편에 한 스타일)."""
        form = self._image_request_live()
        if form is None:
            return None
        status = self.state.drafts.image_request_set_preset(preset)
        form.refresh()
        return status

    def drf_image_request_heading(self, index):
        """소제목용 그림 고르기(최대 2장) — 고르면 요청할 장수가 2~3장으로 바뀐다."""
        form = self._image_request_live()
        if form is None:
            return None
        status = self.state.drafts.image_request_toggle_heading(index)
        form.refresh()
        return status

    def drf_image_request_cancel_dialog(self):
        if self._image_request_live() is None:
            return None
        self.close_dialog()
        return "closed"

    def drf_image_request_dismiss(self, _checked=False):
        """`닫기` — 시간이 지난 이미지 요청 상태를 치운다(D-1206)."""
        status = self.state.drafts.image_request_dismiss()
        if status == "ok":
            self._image_request_after("done")
        return status

    def drf_image_request_switch(self, _checked=False):
        """`이 폴더로 바꾸기` — 사용자가 누르면 제안받은 대체 폴더를 요청 폴더로 저장한다(설정 파일은 이때만 바뀌다)."""
        controller = self.state.drafts
        if not controller.image_request.root_fix:
            return None
        status, _job = controller.start_image_request_switch(**self.image_bridge.callbacks())
        if status != "started":
            self.notify(T["pho_crew_waiting_why"] if status == "busy" else T["pho_crew_send_failed"])
        self.photos_card_refresh()
        return status

    def drf_image_request_retry(self, _checked=False):
        """`바로 다시 시도` — 확인 창 없이 같은 초안의 같은 값으로 새 요청을 보낸다(새 요청 번호 = 새 폴더, 앞 요청은 그대로)."""
        controller = self.state.drafts
        status, _job = controller.start_image_request_retry(**self.image_bridge.callbacks())
        if status != "started":
            self.notify(T["pho_crew_waiting_why"] if status == "busy" else T["pho_crew_send_failed"])
            self.photos_card_refresh()
            return status
        self.photos_card_refresh()
        self._image_timer.start(IMAGE_POLL_MS)
        return status

    def drf_image_request_send(self):
        """`요청 보내기` — 요청 파일을 작업 스레드에서 쓴다. 시작하면 창을 닫고 사진 카드를 맞춘 뒤 5초 확인을 시작한다."""
        if self._image_request_live() is None:
            return None
        controller = self.state.drafts
        status, _job = controller.start_image_request(**self.image_bridge.callbacks())
        if status != "started":
            self.notify(T["pho_crew_waiting_why"] if status == "busy" else T["pho_crew_send_failed"])
            return status
        self.close_dialog(confirmed=True)
        self.photos_card_refresh()
        self._image_timer.start(IMAGE_POLL_MS)
        return status

    def _start_image_request_restore(self):
        """저장한 초안을 열었다 — 같은 초안 번호의 가장 새 요청을 찾는다(없으면 아무 일도 없다)."""
        status, _job = self.state.drafts.start_image_request_restore(**self.image_bridge.callbacks())
        return status

    def _image_request_after(self, status):
        """크루 이미지 요청 작업의 답이 왔다 — 사진 카드를 맞추고 이어서 할 일(가져오기·계속 확인·멈춤)을 한다."""
        controller = self.state.drafts
        self.photos_card_refresh()
        if status == "import":
            started, _job = controller.start_image_request_import(**self.image_bridge.callbacks())
            if started == "started":
                return started
            status = "done"
        if status == "poll":
            if controller.can_poll_image_request() and not self._image_timer.isActive():
                self._image_timer.start(IMAGE_POLL_MS)
        elif status in ("done", "failed", "left") and not controller.can_poll_image_request():
            self._image_timer.stop()
        if controller.notice:
            self.notify(controller.notice[1], controller.notice[0])
            controller.notice = None
        return status

    def _on_image_request_done(self, result):
        self._guarded(self._show_image_request_done, result, recover=self._recover_image_request)

    def _show_image_request_done(self, result):
        status = self.state.drafts.apply_image_request_result(result)
        self._image_request_after(status)

    def _on_image_request_failed(self, failure):
        self._guarded(self._show_image_request_failed, failure, recover=self._recover_image_request)

    def _show_image_request_failed(self, failure):
        status = self.state.drafts.apply_image_request_error(failure)
        if status != "left":
            self._image_request_after(status)

    def _on_image_request_cancelled(self):
        self.state.drafts.apply_image_request_cancelled()
        self._image_request_after("left")

    def _recover_image_request(self, error):
        """크루 이미지 요청 작업의 답을 받다 예외가 났다 — 쉬운 안내만 하고 카드를 맞춘다."""
        report_unexpected(type(error), "")
        self.state.drafts.image_pending = None
        self.notify(T["pho_crew_send_failed"])

    def drf_image_request_tick(self):
        """5초마다 — 대기·진행 중이면 지금 화면과 상관없이 상태를 확인하고, 끝났으면 타이머를 멈춘다(D-1206)."""
        controller = self.state.drafts
        if not controller.can_poll_image_request():
            self._image_timer.stop()
            return None
        status, _job = controller.start_image_request_check(**self.image_bridge.callbacks())
        return status

    # ---- 사진으로 글감 만들기(① 주제·레퍼런스) — 카드·확인 창·대기 중 5초 확인·덮어쓰기 확인. 요청 파일은 이 컴퓨터 안의 폴더에만 쓴다(네트워크 호출 없음) ----
    def _photo_draft_references(self):
        """말투 참고로 고를 수 있는 참고 글 보관함의 글 목록(`(번호, 제목)`) — 읽기뿐이고 못 읽으면 빈 목록이다."""
        rows = []
        try:
            listing = self.references.provider.list_rows()
            rows = [(row.ref_id, row.title) for row in listing.rows]
        except Exception:                                                    # 보관함을 못 읽어도 확인 창은 열린다(말투 참고만 비어 있다)
            rows = []
        return tuple(rows)

    def drf_photo_draft_open(self, _checked=False):
        """`사진으로 글감 만들기`·`다시 요청` — 확인 창을 연다(① 주제·레퍼런스 화면, 다른 대화상자가 열려 있으면 열지 않는다). 어느 길로든 닫히면 고르기를 버린다."""
        page = self.screen_widget
        if self.dialog.is_open or self.state.page != "drafts" or page is None or getattr(page, "write_ui", None) is None:
            return None
        vm = self.state.drafts.photo_draft_dialog(self._photo_draft_references())
        if vm is None:
            return None
        from . import photo_draft_form as pdf
        previous_focus = QApplication.focusWidget()
        form = pdf.PhotoDraftForm(self, vm)
        self.dialog.clear()
        self.dialog.cleanups.append(self._photo_draft_discard)
        self.dialog.setAccessibleName(vm["title"])
        self.dialog.layout_.addWidget(form)
        form.show()
        if previous_focus is not None:
            self._dialog_return = previous_focus
        self.dialog.present(pdf.PHOTO_DRAFT_DIALOG_WIDTH)
        self._trap_focus(True, self.dialog)
        form.refresh()
        form.focus_start()
        self.photo_draft_form = form
        return form

    def _photo_draft_discard(self):
        """확인 창이 닫히거나 바뀔 때 — 고르기를 버린다(보낸 요청 상태는 그대로다)."""
        form, self.photo_draft_form = self.photo_draft_form, None
        if form is not None:
            form.discard()
        self.state.drafts.photo_draft_cancel()

    def _photo_draft_live(self):
        form = self.photo_draft_form
        return form if form is not None and self.dialog.is_open else None

    def drf_photo_draft_pick(self):
        """`사진 고르기` — 파일 선택 창에서 사진을 골라 8장까지 넣는다(못 넣은 파일은 이름과 이유만 보인다)."""
        form = self._photo_draft_live()
        if form is None:
            return None
        paths = self._files_picker(self, T["pdr_photos_title"], f"{T['pho_pick_filter']} {IMAGE_FILTER}")
        result = self.state.drafts.photo_draft_add_paths(paths)
        paths = None
        form.refresh()
        return result

    def drf_photo_draft_move(self, index, delta):
        """고른 사진의 순서를 위(-1)·아래(+1)로 옮긴다."""
        form = self._photo_draft_live()
        if form is None:
            return None
        status = self.state.drafts.photo_draft_move(index, delta)
        form.refresh()
        return status

    def drf_photo_draft_remove(self, index):
        """고른 사진 하나를 뺀다."""
        form = self._photo_draft_live()
        if form is None:
            return None
        status = self.state.drafts.photo_draft_remove(index)
        form.refresh()
        return status

    def drf_photo_draft_title(self, text):
        """제목 칸 — 글을 칠 때는 사진 줄을 다시 그리지 않고 개수·단추만 맞춘다."""
        form = self._photo_draft_live()
        if form is None:
            return None
        status = self.state.drafts.photo_draft_set_title(text)
        form.refresh_controls()
        return status

    def drf_photo_draft_memo(self, text):
        """메모 칸 — 두 줄·300자까지만 둔다(넘는 줄·글자는 버린다)."""
        form = self._photo_draft_live()
        if form is None:
            return None
        stored = self.state.drafts.photo_draft_set_memo(text)
        if isinstance(stored, str) and stored != text:
            form.sync_memo(stored)
        form.refresh_controls()
        return "ok"

    def drf_photo_draft_ref(self, ref_id):
        """말투 참고 글 체크 — 2편이 차면 나머지는 꺼진다."""
        form = self._photo_draft_live()
        if form is None:
            return None
        status = self.state.drafts.photo_draft_toggle_ref(ref_id)
        form.refresh()
        return status

    def drf_photo_draft_cancel_dialog(self):
        if self._photo_draft_live() is None:
            return None
        self.close_dialog()
        return "closed"

    def drf_photo_draft_send(self):
        """`요청 보내기` — 요청 파일을 작업 스레드에서 쓴다. 시작하면 창을 닫고 카드를 맞춘 뒤 5초 확인을 시작한다."""
        if self._photo_draft_live() is None:
            return None
        controller = self.state.drafts
        status, _job = controller.start_photo_draft(**self.photo_draft_bridge.callbacks())
        if status != "started":
            self.notify(T["pdr_photos_need"] if status == "unready" else (T["pdr_waiting_why"] if status == "busy" else T["pdr_send_failed"]))
            return status
        self.close_dialog(confirmed=True)
        self._photo_draft_card_refresh()
        self._photo_draft_timer.start(PHOTO_DRAFT_POLL_MS)
        return status

    def drf_photo_draft_cancel_request(self, _checked=False):
        """① 카드의 `요청 그만두기` — 대기·진행 중인 요청을 그만둔다(`pending.json` 을 지운다, 늦게 온 완료는 무시한다)."""
        controller = self.state.drafts
        status, _job = controller.start_photo_draft_cancel(**self.photo_draft_bridge.callbacks())
        if status != "started":
            self.notify(T["pdr_waiting_why"] if status == "busy" else T["pdr_send_failed"])
        return status

    def _start_photo_draft_restore(self):
        """앱을 다시 켰다 — 보낸 사진 글감 요청(pending.json)이 있으면 찾는다(없으면 아무 일도 없다)."""
        status, _job = self.state.drafts.start_photo_draft_restore(**self.photo_draft_bridge.callbacks())
        return status

    def _photo_draft_card_refresh(self):
        """① 화면의 사진 글감 카드만 지금 상태로 맞춘다."""
        page = self.screen_widget if self.state.page == "drafts" else None
        if page is not None and getattr(page, "write_ui", None) is not None:
            from . import write_screen as ws
            ws.refresh_photo_draft(page, self.state.drafts.photo_draft_card())

    def _photo_draft_after(self, status):
        """사진 글감 작업의 답이 왔다 — 카드를 맞추고 이어서 할 일(가져오기·계속 확인·멈춤·덮어쓰기 확인·②로 이동)을 한다."""
        controller = self.state.drafts
        self._photo_draft_card_refresh()
        if status == "import":
            started, _job = controller.start_photo_draft_import(**self.photo_draft_bridge.callbacks())
            if started == "started":
                return started
            status = "done"
        if status == "confirm_overwrite":
            dialog = controller.photo_draft_overwrite_dialog()
            if dialog is not None:
                self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self._photo_draft_overwrite_confirmed,
                                 safe_focus=True, on_cancel=controller.discard_photo_draft_overwrite)
            return status
        if status == "poll":
            if controller.can_poll_photo_draft() and not self._photo_draft_timer.isActive():
                self._photo_draft_timer.start(PHOTO_DRAFT_POLL_MS)
        elif status in ("done", "failed", "left", "cancelled") and not controller.can_poll_photo_draft():
            self._photo_draft_timer.stop()
        if controller.notice:
            self.notify(controller.notice[1], controller.notice[0])
            controller.notice = None
        if controller.photo_draft.state == "completed" and controller.result is not None and controller.result.post_type == "사진 글감":
            self._photo_draft_entered()
        return status

    def _photo_draft_overwrite_confirmed(self):
        """덮어쓰기 확인 창에서 `바꾸기` — 받아 둔 글감으로 지금 초안을 바꾸고 ② 초안 작성으로 옮긴다."""
        controller = self.state.drafts
        status = controller.confirm_photo_draft_overwrite()
        if status == "done":
            self._photo_draft_timer.stop()
            self._photo_draft_after("done")
        return status

    def _photo_draft_entered(self):
        """글감이 ② 초안 작성으로 들어왔다 — 단계를 ②로 옮기고 화면을 다시 그린다."""
        if self.state.write_step != 2:
            self.state.write_step = 2
        self._render_drafts()

    def _on_photo_draft_done(self, result):
        self._guarded(self._show_photo_draft_done, result, recover=self._recover_photo_draft)

    def _show_photo_draft_done(self, result):
        status = self.state.drafts.apply_photo_draft_result(result)
        self._photo_draft_after(status)

    def _on_photo_draft_failed(self, failure):
        self._guarded(self._show_photo_draft_failed, failure, recover=self._recover_photo_draft)

    def _show_photo_draft_failed(self, failure):
        status = self.state.drafts.apply_photo_draft_error(failure)
        if status != "left":
            self._photo_draft_after(status)

    def _on_photo_draft_cancelled(self):
        self.state.drafts.apply_photo_draft_cancelled()
        self._photo_draft_after("left")

    def _recover_photo_draft(self, error):
        """사진 글감 작업의 답을 받다 예외가 났다 — 쉬운 안내만 하고 카드를 맞춘다."""
        report_unexpected(type(error), "")
        self.state.drafts.photo_draft_pending = None
        self.notify(T["pdr_send_failed"])

    def drf_photo_draft_tick(self):
        """5초마다 — 대기·진행 중이면 지금 화면과 상관없이 상태를 확인하고, 끝났으면 타이머를 멈춘다(D-1206)."""
        controller = self.state.drafts
        if not controller.can_poll_photo_draft():
            self._photo_draft_timer.stop()
            return None
        status, _job = controller.start_photo_draft_check(**self.photo_draft_bridge.callbacks())
        return status

    # ---- 쇼츠로 보내기(② 초안 작성) — 확인 창(중앙 팝업, 취소 기본 초점)과 대기·진행 중일 때만 5초마다 도는 상태 확인. 요청 파일은 이 컴퓨터 안의 폴더에만 쓴다(네트워크 호출 없음) ----
    def drf_shorts_open(self, _checked=False):
        """`쇼츠로 보내기`·`다시 보내기` — 확인 창을 연다(다른 대화상자가 열려 있으면 열지 않는다). 처음 포커스는 취소다."""
        if self.dialog.is_open or self._drafts_screen() is None:
            return None
        controller = self.state.drafts
        vm = controller.shorts_dialog()
        if vm is None:
            if controller.notice:
                self.notify(controller.notice[1], controller.notice[0])
                controller.notice = None
            return None
        self._show_shorts_dialog(vm)
        return vm

    def _show_shorts_dialog(self, vm):
        """`쇼츠로 보낼까요?` 확인 창 — 대본 문장마다 체크 상자로 포함/제외를 고르고 고른 문장과 사진 배치를 미리 본다(처음 포커스 취소·Esc 는 취소)."""
        controller = self.state.drafts
        on_cancel = controller.shorts_cancel
        previous, self._dialog_on_cancel = self._dialog_on_cancel, None
        if previous is not None and previous != on_cancel:
            previous()
        self.dialog.clear()
        self.dialog.setAccessibleName(vm["title"])
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(UI.label(vm["title"], "h2", wrap=True))
        body = UI.label(vm["body"], "body", wrap=True)
        column.addWidget(body)
        column.addWidget(UI.label(vm["list_title"], "small", wrap=True))
        boxes = []
        for item in vm["sentences"]:
            line = QHBoxLayout()
            line.setSpacing(8)
            box = UI.CheckBox(item["a11y"])
            box.setChecked(bool(item["checked"]))
            box.toggled.connect(lambda checked, index=item["i"]: self._shorts_toggled(index, checked))
            line.addWidget(box)
            line.addWidget(UI.label(item["text"], "body", wrap=True), 1)
            column.addLayout(line)
            boxes.append(box)
        column.addWidget(UI.label(vm["preview_title"], "small", wrap=True))
        preview_holder = QWidget()
        preview_layout = QVBoxLayout(preview_holder)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.setSpacing(4)
        column.addWidget(preview_holder)
        column.addWidget(UI.label(vm["preview_note"], "caption", wrap=True))
        why = UI.label(vm["why"], "caption", wrap=True)
        why.setVisible(bool(vm["why"]))
        column.addWidget(why)
        column.addStretch(1)
        self.dialog.layout_.addWidget(UI.DialogPanel(holder, accessible=vm["title"]))
        row = QHBoxLayout()
        row.addStretch(1)
        no = UI.Button("secondary", vm["cancel"], focus_key="dialog-cancel")
        no.clicked.connect(lambda _=False: self.close_dialog())
        row.addWidget(no)
        self._dialog_on_cancel = on_cancel
        yes = UI.Button("primary", vm["ok"], focus_key="dialog-ok")
        yes.setEnabled(bool(vm["can_send"]))
        yes.clicked.connect(lambda: (self.close_dialog(confirmed=True), self._shorts_confirmed()))
        row.addWidget(yes)
        self.dialog.layout_.addLayout(row)
        self._dialog_return = QApplication.focusWidget()
        self._shorts_dialog = {"body": body, "why": why, "yes": yes, "preview_layout": preview_layout}
        self._fill_shorts_preview(vm)
        self.dialog.present()
        self._trap_focus(True, self.dialog)
        no.setFocus(Qt.OtherFocusReason)
        self.dialog_default = no

    def _fill_shorts_preview(self, vm):
        """확인 창의 `사진 배치 미리보기` 줄을 지금 고른 문장에 맞춰 다시 채운다."""
        layout = self._shorts_dialog["preview_layout"]
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        for item in vm["preview"]:
            layout.addWidget(UI.label(item["line"], "small", wrap=True))

    def _shorts_toggled(self, index, checked):
        """확인 창의 대본 문장 체크 상자가 바뀌었다 — 요약·배치 미리보기·`보내기` 가능 여부를 바로 맞춘다."""
        controller = self.state.drafts
        parts = getattr(self, "_shorts_dialog", None)
        if not self.dialog.is_open or parts is None:
            return
        vm = controller.shorts_toggle(index, checked)
        if vm is None:
            return
        parts["body"].set_text(vm["body"])
        parts["why"].set_text(vm["why"])
        parts["why"].setVisible(bool(vm["why"]))
        parts["yes"].setEnabled(bool(vm["can_send"]))
        self._fill_shorts_preview(vm)
        self.dialog.place()

    def _shorts_confirmed(self):
        """확인 창에서 `보내기` — 요청 파일을 작업 스레드에서 쓴다. 시작하면 카드를 맞추고 5초 확인을 시작한다."""
        controller = self.state.drafts
        status, _job = controller.start_shorts_request(**self.shorts_bridge.callbacks())
        if status != "started":
            if status == "unconfirmed" and controller.notice:
                self.notify(controller.notice[1], controller.notice[0])
                controller.notice = None
            else:
                self.notify(T["shorts_waiting_why"] if status == "busy" else T["shorts_send_failed"])
            return status
        self.shorts_card_refresh()
        self._shorts_timer.start(SHORTS_POLL_MS)
        return status

    def shorts_card_refresh(self):
        """초안 작성 화면의 `쇼츠로 보내기` 카드를 지금 상태에 맞춘다(화면 전체를 다시 그리지 않는다)."""
        page = self._drafts_screen()
        if page is not None:
            from . import draft_screen as ds
            ds.refresh_shorts(page, self.state.drafts.shorts_card())

    def _shorts_after(self, status):
        """쇼츠 요청 작업의 답이 왔다 — 카드를 맞추고 이어서 할 일(영상 파일 검증·열기·계속 확인·멈춤)을 한다."""
        controller = self.state.drafts
        self.shorts_card_refresh()
        if status == "verify":
            started, _job = controller.start_shorts_verify(**self.shorts_bridge.callbacks())
            if started == "started":
                return started
            status = "done"
        elif status == "open":
            path, controller.shorts_open_path = controller.shorts_open_path, ""
            if not (path and self._file_opener(path)):
                self.notify(T["shorts_open_failed"])
        if status == "poll":
            if controller.can_poll_shorts() and not self._shorts_timer.isActive():
                self._shorts_timer.start(SHORTS_POLL_MS)
        elif status in ("done", "failed", "left", "open") and not controller.can_poll_shorts():
            self._shorts_timer.stop()
        if controller.notice:
            self.notify(controller.notice[1], controller.notice[0])
            controller.notice = None
        return status

    def drf_shorts_open_file(self, _checked=False):
        """`완성 영상 열기` — 여는 직전에 영상 파일을 다시 검증하고 통과하면 기본 영상 프로그램으로 연다(D-1206)."""
        controller = self.state.drafts
        status, _job = controller.start_shorts_open(**self.shorts_bridge.callbacks())
        if status != "started" and status != "busy":
            return status
        if status == "busy":
            self.notify(T["shorts_send_failed"])
        return status

    def drf_shorts_dismiss(self, _checked=False):
        """`닫기` — 끝난 쇼츠 요청 상태와 `pending.json` 을 지운다(D-1206)."""
        controller = self.state.drafts
        status, _job = controller.start_shorts_dismiss(**self.shorts_bridge.callbacks())
        if status == "busy":
            self.notify(T["shorts_send_failed"])
        return status

    def _start_shorts_restore(self):
        """앱을 다시 켰다·저장한 초안을 열었다 — `pending.json` 이 가리키는 보낸 쇼츠 요청이 있으면 이어서 확인한다(없으면 아무 일도 없다, D-1206)."""
        status, _job = self.state.drafts.start_shorts_restore(**self.shorts_bridge.callbacks())
        return status

    def _resume_crew_polling(self):
        """글쓰기 화면에 다시 들어왔다 — 대기·진행 중인 크루 요청이 있으면 5초 확인 타이머를 다시 켠다(D-1206)."""
        controller = self.state.drafts
        for can_poll, timer, interval in ((controller.can_poll_image_request, self._image_timer, IMAGE_POLL_MS),
                                          (controller.can_poll_photo_draft, self._photo_draft_timer, PHOTO_DRAFT_POLL_MS),
                                          (controller.can_poll_shorts, self._shorts_timer, SHORTS_POLL_MS)):
            if can_poll() and not timer.isActive():
                timer.start(interval)

    def _on_shorts_done(self, result):
        self._guarded(self._show_shorts_done, result, recover=self._recover_shorts)

    def _show_shorts_done(self, result):
        status = self.state.drafts.apply_shorts_result(result)
        self._shorts_after(status)

    def _on_shorts_failed(self, failure):
        self._guarded(self._show_shorts_failed, failure, recover=self._recover_shorts)

    def _show_shorts_failed(self, failure):
        status = self.state.drafts.apply_shorts_error(failure)
        if status != "left":
            self._shorts_after(status)

    def _on_shorts_cancelled(self):
        self.state.drafts.apply_shorts_cancelled()
        self._shorts_after("left")

    def _recover_shorts(self, error):
        """쇼츠 요청 작업의 답을 받다 예외가 났다 — 쉬운 안내만 하고 카드를 맞춘다."""
        report_unexpected(type(error), "")
        self.state.drafts.shorts_pending = None
        self.notify(T["shorts_send_failed"])

    def drf_shorts_tick(self):
        """5초마다 — 대기·진행 중이면 지금 화면과 상관없이 상태를 확인하고, 끝났으면 타이머를 멈춘다(D-1206)."""
        controller = self.state.drafts
        if not controller.can_poll_shorts():
            self._shorts_timer.stop()
            return None
        status, _job = controller.start_shorts_check(**self.shorts_bridge.callbacks())
        return status

    # ---- 되돌릴 사본(사진 연동 3단계, 운영자 확인 024) — 저장한 초안을 지울 때 남긴 사진 정보 사본을 되돌리거나 비운다. 둘 다 사용자가 단추를 눌렀을 때만 시작하는 작업이다(사진 파일은 건드리지 않는다) ----
    def photos_restore(self, _checked=False):
        """`사진 정보 되돌리기` — 되돌릴 사본을 사진 정보로 되돌린다(지금 사진이 있으면 덮어쓰지 않으므로 단추가 꺼져 있다)."""
        status, _job = self.state.drafts.start_restore_photos(**self.store_bridge.callbacks())
        if status == "started":
            self.photos_card_refresh()                                                # 작업이 도는 동안 두 단추를 끈다(저장·목록·열기·지우기와 한 번에 하나)
        elif status == "busy":
            self.notify(T["load_busy"])
        return status

    def photos_trash_clear(self, _checked=False):
        """`사진 정보 사본 비우기` — 확인창이 먼저다(처음 포커스는 취소). 비우면 되돌릴 수 없다. 사진 파일은 그대로다."""
        controller = self.state.drafts
        dialog = controller.trash_clear_dialog()
        if dialog is not None:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self._photos_trash_clear_confirmed, danger=True, safe_focus=True, on_cancel=controller.discard_trash_clear)
        return dialog

    def _photos_trash_clear_confirmed(self):
        status, _job = self.state.drafts.start_clear_trash(**self.store_bridge.callbacks())
        if status == "started":
            self.photos_card_refresh()
        elif status == "busy":
            self.notify(T["load_busy"])

    def _photos_after_store(self):
        """되돌리기·사본 비우기가 끝났다(성공이든 실패든) — 카드를 지금 상태로 바꾸고 결과 문장을 알린다. 열려 있는 사진 정리 창은 없다(카드의 단추는 창 밖에 있다)."""
        controller = self.state.drafts
        self.photos_card_refresh()
        self.notify(controller.notice[1] if controller.notice else "")

    # ---- 설정 화면의 백업·복원 카드(BACKUPUI) — 읽기(목록)는 작업 스레드, 쓰기(지금 백업·복원)는 사용자가 단추를 눌렀을 때만 따로 시작하는 작업이다. 복원은 확인창이 먼저다 ----
    def _backups(self):
        return self.state.backups

    def _backup_section(self):
        """지금 그려진 백업·복원 카드(설정 화면이 아니거나 아직 안 그렸으면 None) — 진행 줄을 제자리에서 바꾸고 포커스를 돌려줄 때 찾는다."""
        if self.state.page != "settings" or self.screen_widget is None:
            return None
        return self.screen_widget.findChild(BackupSection)

    def _render_backups(self):
        if self.state.page == "settings":
            self.render()

    def reload_backups(self, *_):
        """백업 목록을 다시 읽는다(읽기만). 이미 읽는 중이거나 쓰는 중이면 안내만 한다."""
        backups = self._backups()
        if backups is None:
            return False                                                              # 이 화면에는 백업 카드가 없다(짝 공급자 없음)
        job = backups.start_load(**self.backups_bridge.callbacks())
        if job is None:
            self.notify(T["backup_busy"] if backups.busy else T["load_busy"])
            return False
        self._render_backups()
        return True

    def _after_backup_start(self, status):
        """쓰기를 시작한 결과 — 시작했으면 쓰는 동안 단추가 꺼진 모습으로 다시 그린다. 이미 쓰는 중이면 안내만(두 번째 클릭은 아무 일도 하지 않는다)."""
        if status == "started":
            self._render_backups()
        elif status == "busy":
            self.notify(T["backup_busy"])
        elif status == "writing":                                                     # 다른 화면의 저장이 도는 중이라 복원을 시작하지 않았다(F030) — 저장이 끝난 뒤에 다시 누르게 한다
            self.notify(T["backup_wait_save"])
        elif status in ("unavailable",):
            self.notify(T["backup_fail_other"])
        return status

    def backup_now(self):
        """`지금 백업` — 쓰는 일을 시작한다(작업 스레드). 화면은 멈추지 않고 진행 줄이 보인다."""
        backups = self._backups()
        if backups is None:
            return "unavailable"
        status, _job = backups.start_create(**self.backups_write_bridge.callbacks())
        return self._after_backup_start(status)

    def backup_restore(self, name):
        """`복원` — **확인창이 먼저다**(무엇이 바뀌는지·안전 사본 위치·되돌리는 법, 처음 포커스는 취소 — Enter 를 잘못 눌러도 복원하지 않는다). `복원하기` 를 눌러야 쓰기가 시작된다."""
        backups = self._backups()
        if backups is None:
            return None
        if backups.writing_elsewhere():                                               # 저장이 도는 동안은 시작할 수 없는 일을 묻지 않는다(F030)
            self.notify(T["backup_wait_save"])
            return None
        dialog = backups.restore_dialog(name)
        if dialog is None:
            self.notify(T["backup_busy"] if backups.busy else T["backup_restore_broken"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=lambda: self.backup_restore_confirmed(name), safe_focus=True)
        return dialog

    def backup_restore_confirmed(self, name):
        backups = self._backups()
        if backups is None:
            return "unavailable"
        status, _job = backups.start_restore(name, confirmed=True, **self.backups_write_bridge.callbacks())
        return self._after_backup_start(status)

    def backup_revert(self):
        """`안전 사본으로 되돌리기`(복원이 중간에 멈췄을 때만 보이는 단추) — 복원처럼 **확인창이 먼저다**(처음 포커스는 취소). `되돌리기` 를 눌러야 쓰는 일이 시작된다."""
        backups = self._backups()
        if backups is None:
            return None
        if backups.writing_elsewhere():                                               # 저장이 도는 동안은 시작할 수 없는 일을 묻지 않는다(F030)
            self.notify(T["backup_wait_save"])
            return None
        dialog = backups.revert_dialog()
        if dialog is None:
            self.notify(T["backup_busy"] if backups.busy else T["backup_fail_other"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.backup_revert_confirmed, safe_focus=True)
        return dialog

    def backup_revert_confirmed(self):
        backups = self._backups()
        if backups is None:
            return "unavailable"
        status, _job = backups.start_revert(confirmed=True, **self.backups_write_bridge.callbacks())
        return self._after_backup_start(status)

    def _on_backups_loaded(self, data):
        self._guarded(self._show_backups_loaded, data, recover=self._recover_backups)

    def _on_backups_failed(self, failure):
        self._guarded(self._show_backups_failed, failure, recover=self._recover_backups)

    def _on_backups_cancelled(self):
        self._guarded(self._show_backups_cancelled, recover=self._recover_backups)

    def _show_backups_loaded(self, data):
        self._backups().apply_loaded(data)
        self._render_backups()

    def _show_backups_failed(self, failure):
        self._backups().apply_load_failed(failure, self.clock.now())
        self._render_backups()

    def _show_backups_cancelled(self):
        self._backups().apply_load_cancelled()
        self._render_backups()

    def _on_backups_progress(self, fraction, text):
        self._guarded(self._show_backups_progress, fraction, text, recover=self._recover_backups)

    def _show_backups_progress(self, fraction, text):
        """진행을 받았다 — 카드 전체를 다시 그리지 않고 진행 줄(글과 막대)만 제자리에서 바꾼다."""
        backups = self._backups()
        backups.apply_progress(fraction, text)
        section = self._backup_section()
        vm = backups.progress_vm()
        if section is not None and section.progress is not None and vm is not None:
            section.progress.set_progress(vm)

    def _on_backups_written(self, result):
        self._guarded(self._show_backups_written, result, recover=self._recover_backups)

    def _on_backups_failed_write(self, failure):
        self._guarded(self._show_backups_write_failed, failure, recover=self._recover_backups)

    def _on_backups_cancelled_write(self):
        self._guarded(self._show_backups_write_failed, None, recover=self._recover_backups)

    def _reload_after_backups(self):
        """쓰기가 끝났다 — 목록을 다시 읽는다(읽기 작업). 시작하지 못하면(이미 읽는 중) 그 읽기가 끝난 뒤의 값이 새 값이다."""
        backups = self._backups()
        if not backups.reload_wanted:
            return
        backups.reload_wanted = False
        backups.start_load(**self.backups_bridge.callbacks())

    def _give_backup_focus(self):
        """쓰기가 끝나고 다시 그린 뒤 포커스를 `지금 백업` 단추로 돌려준다 — 다른 대화상자가 열려 있거나 설정 화면이 아니면 하지 않는다(다른 곳의 포커스를 뺏지 않는다)."""
        backups = self._backups()
        if not backups.focus_after:
            return
        backups.focus_after = False
        if self.state.page == "settings" and not self.dialog.is_open:
            self._restore_focus("backup-create")

    def _show_backups_written(self, result):
        backups = self._backups()
        backups.apply_write_ok(result)
        self._reload_after_backups()
        if getattr(result, "action", "") == "restored":
            self.reload()                                                             # 복원이 데이터를 바꿨다 — 홈이 읽어 둔 값을 새로 읽는다(다른 화면은 열 때마다 읽는다)
            self._load_blog_names()                                                   # 복원은 블로그 프로필 파일도 바꾼다 — 다른 화면(Seed·후보·초안·홈)의 채널 이름(별명)도 새로 읽는다(검증 Q2-2)
        self._render_backups()
        self._give_backup_focus()

    def _show_backups_write_failed(self, failure):
        backups = self._backups()
        backups.apply_write_failed(failure)
        self._reload_after_backups()
        self._render_backups()
        self._give_backup_focus()

    def _recover_backups(self, error):
        """백업·복원 슬롯에서 예외가 났다 — 쉬운 문장만 알리고(예외 이름·내용은 화면에 없다) 화면은 그대로 둔다. 표준 오류에도 **예외 이름만** 남긴다."""
        report_unexpected(type(error), "")
        self._backups().apply_unexpected(error)
        try:
            self._render_backups()
        except Exception:
            self.notify(T["job_failed"])

    def _close_after_wizard(self):
        """단계 판 확인을 넘겼다 — 나머지 닫기 확인(초안·블로그·Seed)은 평소 차례대로 이어서 묻는다."""
        self._wizard_close_confirmed = True
        self.close()

    def _close_after_confirm(self):
        self._close_confirmed = True
        self.close()

    def _close_after_drafts(self):
        """초안 확인(저장·저장 안 하고 닫기·그래도 닫기)이 끝난 뒤의 닫기 — 저장하지 않은 블로그 입력이 같이 있으면 블로그 확인창이, 이어서 Seed 입력이 있으면 Seed 확인창이 뜬다(없으면 바로 닫는다).
        초안 확인 하나가 블로그·Seed 입력을 알림 없이 버리지 않게(검증 T-1, F025)."""
        self._close_next(("blogs", "seeds"))

    def _close_after_blogs(self):
        """블로그 확인(`닫기`)이 끝난 뒤의 닫기 — 저장하지 않은 Seed 입력이 있으면 Seed 확인창이 이어서 뜬다(없으면 바로 닫는다)."""
        self._close_next(("seeds",))

    def _close_next(self, kinds):
        """남은 확인(`kinds` 순서 — 블로그 → Seed) 중 지금도 물을 입력이 있는 첫 확인창을 띄운다. 그 확인을 넘기면 그 뒤의 것을 이어서 묻고, 물을 것이 없으면 닫는다. 처음 포커스는 취소(계속 고치기)다."""
        asks = {"blogs": self.state.blogs.close_dialog, "seeds": self.state.seeds.close_dialog}
        for index, kind in enumerate(kinds):
            dialog = asks[kind]()
            if dialog is None:
                continue
            rest = kinds[index + 1:]
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=(lambda rest=rest: self._close_next(rest)) if rest else self._close_after_confirm, safe_focus=True)
            return
        self._close_after_confirm()

    def closeEvent(self, event):
        # 윈도가 종료·로그오프 중이면 확인창으로 붙잡지 않는다(저장하지 않은 고친 내용은 사라진다 — D-281, 저장해 둔 초안은 남는다: D-363). 참고(독립 검증 V10): 실제 윈도 Qt 6.12 는 종료 질의에 `commitDataRequest` 만 내고 곧바로 종료를 허용해서
        # 이 `closeEvent` 는 종료 때 아예 불리지 않는다 — 확인창이 종료를 붙잡지 않는 결과는 같고, 아래 분기는 세션 종료 중에 창 닫기가 오는 다른 길(플랫폼·Qt 판 차이)을 위한 보험이다. 동작은 그대로다.
        if not self._close_confirmed:
            self._photos_flush()                                                  # 사진 정리 창에서 치는 중인 글을 먼저 넘긴다 — 아래 질문(참고 글 보관함·초안)이 창을 치우므로 취소해도 글이 남게(검증 S U-10)
        if not self._close_confirmed and not QGuiApplication.instance().isSavingSession() and self.posts_guard_quit():
            event.ignore()                                                        # 글 가져오기 대화에 입력이 있다 — 창 닫기(X·Alt+F4)도 같은 확인(그래도 닫기·계속 쓰기)이 먼저다
            return
        if not self._close_confirmed and not QGuiApplication.instance().isSavingSession() and self.references_guard_quit():
            event.ignore()                                                        # 참고 글 보관함에 저장 안 한 변경이 있다 — 창 닫기(X·Alt+F4)도 같은 확인(버리고 닫기·계속 고치기)이 먼저다
            return
        wizard_confirmed = getattr(self, "_wizard_close_confirmed", False)
        self._wizard_close_confirmed = False                                 # 단계 확인 통과는 같은 닫기 차례에서 한 번만 유효하다 — 뒤 확인에서 취소하면 다음 닫기에서 다시 묻는다
        if not self._close_confirmed and not QGuiApplication.instance().isSavingSession() and not wizard_confirmed:
            wizard_check = self.blog_wizard_close_check()                         # 단계 판의 저장 안 한 입력이 사라지면 확인창이 먼저다(저장 중이면 기다린다, UXREG-B)
            if wizard_check == "saving":
                event.ignore()
                self.notify(T["blogwiz_leave_saving"])
                return
            if wizard_check == "dirty":
                event.ignore()
                self.blog_wizard_close_dialog(self._close_after_wizard)
                return
        if not self._close_confirmed and not QGuiApplication.instance().isSavingSession():
            dialog = self.state.close_guard()                                     # 초안의 고친 내용이 저장되지 않아 앱을 닫으면 사라진다 — 확인창이 먼저다(저장 기능이 있으면 세 갈래, 없으면 처음 포커스가 취소인 두 갈래)
            if dialog is not None:
                event.ignore()
                if "choices" in dialog:
                    self._show_leave_choices(dialog, ("close", None))
                else:
                    after = self._close_after_confirm if dialog.get("seeds") else self._close_after_blogs if dialog.get("blogs") else self._close_after_drafts       # 어느 확인이냐에 따라 그 뒤에 이어 물을 확인이 다르다(초안 → 블로그 → Seed)
                    self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=after, safe_focus=True, on_cancel=self.state.drafts.discard_leave)
                return
        channel_names.use(None)                                                   # 닫는 창의 채널 이름(별명)을 켜 둔 채 두지 않는다
        photo_preview_cache.clear_shared()                                        # 사진 미리보기 공유 LRU 캐시를 비운다(메모리 해제 — P3, 결정 D-1188)
        self.hide()                                                               # 창은 바로 사라지게 — 끝나지 않은 작업을 잠깐(최대 1초) 기다리는 동안 멈춘 창처럼 보이지 않게
        self.dialog.dismiss()                                                     # 열려 있는 키 입력 대화상자의 칸을 비운다(정리 훅)
        if self.state.backups is not None and self.state.backups.busy:            # 백업·복원은 끝나기를 기다린다 — 복원은 중간에 끊으면 안전 사본으로 되돌리는 길을 타므로 마치게 두는 것이 가장 안전하다
            job = self.state.runner.job(BACKUPS_WRITE_KEY)
            if job is not None:
                job.join(WRITE_CLOSE_WAIT)
        if self.state.keys.busy:                                                  # 키 쓰기도 중간에 끊을 수 없다 — 끝나기를 기다린다(보관소·파일 쓰기를 마치게)
            job = self.state.runner.job(KEYS_WRITE_KEY)
            if job is not None:
                job.join(WRITE_CLOSE_WAIT)
        if self.state.blogs.busy:                                                 # 저장·복제·삭제는 중간에 끊을 수 없다 — 끝나기를 기다린다(파일은 이름 바꾸기 한 번이라 온전하지만 사본·잠금 정리까지 마치게)
            job = self.state.runner.job(BLOGS_WRITE_KEY)
            if job is not None:
                job.join(WRITE_CLOSE_WAIT)
        if self.state.seeds.busy:                                                 # 승인·바꾸기·저장·등록도 중간에 끊을 수 없다 — 끝나기를 기다린다
            job = self.state.runner.job(SEEDS_WRITE_KEY)
            if job is not None:
                job.join(WRITE_CLOSE_WAIT)
        self._pages_close_cancel()                                                # 지금 도는 일이 취소할 수 있는 일(Pages 공개 주소 확인)일 때만 취소 신호를 먼저 보낸다(나머지 쓰기에는 보내지 않는다 — D-927)
        self._blogger_close_cancel()                                              # 도는 일이 취소 신호를 받는 로그인일 때만 취소 신호를 먼저 보낸다(끝난 일이 '취소' 로 바뀌지 않게 — DQ-44)
        self._posts_close_wait()                                                  # 글 쓰기(가져오기·검토·승인)도 중간에 끊을 수 없다(한 트랜잭션) — 끝나기를 기다린다
        if self.state.candidates.busy:                                            # 후보 만들기도 중간에 끊을 수 없다(한 트랜잭션) — 끝나기를 기다린다
            job = self.state.runner.job(CANDIDATES_WRITE_KEY)
            if job is not None:
                job.join(WRITE_CLOSE_WAIT)
        if self.state.drafts.store_busy:                                          # 초안을 저장하는 중이면(저장·지우기는 한 트랜잭션이라 중간에 끊을 수 없다) 끝나기를 기다린다 — 닫는 순간에도 반쯤 쓴 저장이 없다
            job = self.state.runner.job(STORE_KEY)
            if job is not None:
                job.join(WRITE_CLOSE_WAIT)
        if self.ocr_runner is not None:
            self.ocr_runner.shutdown()                                            # 글자 읽기 작업자도 끝낸다(오래 걸려도 화면을 붙잡지 않는다 — 마지막 안전망은 Job 개체)
        self.state.drafts.shutdown()                                              # 도는 글 모양 점검의 답은 버린다 — 작업자 종료를 기다리지 않는다(끝난 스레드의 답은 어디에도 보이지 않는다)
        self.blog_wizard_shutdown()                                              # 단계 작업의 늦은 결과는 버린다(취소할 수 있는 일만 취소 신호를 받는다, UXREG-B)
        self.state.runner.cancel_all()
        self.state.runner.join_all(1.0)
        super().closeEvent(event)
