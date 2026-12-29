"""글 검토 화면(글 흐름 1a, 결정 D-620 이후)의 상태·동작·뷰모델 — 순수 파이썬(화면 도구를 모른다). Qt 화면은 `view()` 가 만든 딕셔너리를 그리기만 한다: 어떤 상태인지·어느 단추를 켤지·어떤 문장을 보일지는 여기서 정한다.

흐름과 규칙:
  · **읽기와 쓰기를 가른다**: 화면을 열고(`start_load`) 글을 열고(`start_open`) 파일을 읽고(`start_read_file`) 플랫폼을 고르고 대화상자를 여닫는 것은 파일에 닿지 않는다. 파일에 쓰는 일은 `start_import`·`start_review`·`start_approve`·`start_revoke` 넷뿐이고
    사용자가 가져오기·검토 시작·승인·승인 취소를 눌렀을 때만 불린다(공급자의 쓰기 메서드 — 작업 스레드에서). 쓰기는 **한 번에 하나**(`posts-write`)이고 복원이 도는 동안은 시작하지 않는다(`save_gate.py`).
  · **승인은 구조로 막는다**(`approval`): 이 앱을 연 뒤 **이 글·이 플랫폼·이 판**의 검토 결과를 받았고, 그 플랫폼 상태가 '검토 중' 이고, 막힘(발행 전 검사·건강 효과 단정·비밀 모양·네이버 유사도)이 없을 때만 켜진다.
    켜져도 **확인창이 먼저**다 — `approve_dialog` 를 부르지 않고(= 확인창을 보이지 않고) `start_approve` 를 부르면 아무것도 하지 않는다(`unconfirmed`).
  · **입력은 지워지지 않는다**: 가져오기·Pages 값 대화의 글은 칸(위젯)에만 있다. 실패해도 대화는 그대로 열려 있고 칸의 글도 그대로다(이유만 대화 안에 보인다). 컨트롤러는 '입력이 있나' 만 안다.
  · 목록은 한 번에 `PAGE` 개만 그린다(`더 보기`). 모든 동적 글(제목·사유)은 **가린 뒤에 줄인다**. 오류 코드는 접힌 진단 정보에만 있고 문장은 종류별로 정해진 쉬운 말이다.
  · **앱을 닫을 때** 가져오기 대화에 입력이 있으면 같은 대화 안의 확인 줄이 먼저다(`request_quit`). 화면을 옮겨도 열린 글·고른 플랫폼은 컨트롤러에 남는다.
  · **낡은 읽기 결과는 받지 않는다**: 쓰기가 끝날 때마다 세대 번호(`epoch`)가 오르고, 그 전에 시작한 읽기의 결과는 쓰기 전 모습이라 버린다(`is_stale` — 셸이 다시 읽는다). 낡은 읽기의 실패도 다른 글·닫은 글에는 닿지 않는다.
  · **Pages 값**: 대화를 닫으면(어느 길로든) 칸의 값을 이 앱을 연 동안만 기억해 다시 열 때 채워 준다. 키·토큰 모양이 든 값은 기억하지 않는다(`remember_pages`).
  · **글 고치기**(POSTEDIT, D-1060): 글 상세 안의 편집 모드다(대화상자가 아니다). 원고는 작업 스레드가 글 그대로 읽고(`start_edit`), 고치는 동안의 제목·본문은 이 컨트롤러가 쥔다(화면을 다시 그려도 칸에 다시 채워 고친 글이 사라지지 않는다 — 글은 어디에도
    쓰지 않고 `repr` 에도 나오지 않는다). 저장은 쓰기 하나(`start_edit_save` — `posts-write`)이고 **서비스 규칙 그대로** 판이 오르고 검토·승인한 플랫폼이 '글 만듦' 으로 돌아가므로, 돌아가는 플랫폼이 있으면 확인창이 먼저다(`edit_save_dialog` 를 부르지 않고
    저장을 시작하면 `unconfirmed`). 저장이 끝나면 **승인 쪽 상태(검토 결과·승인 확인 표시)를 버려** 옛 결과로 승인할 수 없다. 이미 밖으로 나간 글(`post_rules.OUTBOUND`)은 고치지 않고 `복제해서 새 글로 가져오기` 만 있다. 고친 곳이 있는 채로 나가려 하면 세 갈래 확인창(`edit_leave_dialog`).
실제 글 제목·본문은 이 코드에 없다(받은 값을 가려서 보이기만 한다).
"""
from __future__ import annotations

from dataclasses import replace

from ...content import status as st
from ...content.model import MAX_TITLE
from . import flow_rules
from . import post_rules as rules
from . import post_practice
from . import write_flow
from .jobs import JobFailure
from .open_state import read_open_state
from .posts import (KINDS, LANGS, NAVER_PLATFORMS, PAGES, PLATFORMS, ApproveRequest, CopiedRequest, EditRequest, ImportRequest, RecordRequest, ReviewRequest, RevokeRequest)
from .save_gate import blocked_while_restoring
from .text import PLATFORM_GUIDE, T

LOAD_KEY = "posts-load"                                      # 글 목록을 읽는 작업의 이름(다른 화면의 읽기와 따로 돈다)
DETAIL_KEY = "posts-detail"                                  # 글 하나를 읽는 작업
FILE_KEY = "posts-file"                                      # 가져올 파일을 읽는 작업(읽기뿐)
WRITE_KEY = "posts-write"                                    # 가져오기·검토 시작·승인·승인 취소·글 고치기 저장 — 한 번에 하나(중복 누름은 거절)
SOURCE_KEY = "posts-source"                                  # 고칠 글의 원고(제목·본문)를 글 그대로 읽는 작업(읽기뿐) — 글 고치기와 `복제해서 새 글로 가져오기` 가 쓴다(D-1060)
LIST_STATES = ("loading", "normal", "empty", "error", "partial", "offline")
DETAIL_STATES = ("none", "loading", "normal", "error")
RELOAD_KINDS = ("stale", "notfound", "state")                # 이 실패 뒤에는 화면이 글 상태를 다시 읽는다
BADGE = {"pass": ("ok", "post_badge_pass"), "block": ("danger", "post_badge_block"), "check": ("warning", "post_badge_check"), "info": ("muted", "post_badge_info")}
HEALTH_TEXT = {"general": "post_health_general", "mark": "post_health_mark", "evidence": "post_health_evidence", "stop": "post_health_stop"}
HEALTH_BADGE = {"general": "pass", "mark": "info", "evidence": "check", "stop": "block"}
SIMILARITY_TEXT = {"ok": "post_naver_similarity_ok", "warn": "post_naver_similarity_warn", "high": "post_naver_similarity_high"}
SIMILARITY_BADGE = {"ok": "pass", "warn": "check", "high": "block"}
COPY_KINDS = ("title", "body", "tags", "all")                # 복사 단추 넷(글 흐름 1b) — 제목·본문·태그·전체
COPY_TEXT = {"title": ("post_pkg_copy_title", "post_pkg_copy_title_a11y", "post_pkg_copied_title"), "body": ("post_pkg_copy_body", "post_pkg_copy_body_a11y", "post_pkg_copied_body"),
             "tags": ("post_pkg_copy_tags", "post_pkg_copy_tags_a11y", "post_pkg_copied_tags"), "all": ("post_pkg_copy_all", "post_pkg_copy_all_a11y", "post_pkg_copied_all")}      # 종류 → (단추 글, 접근 이름, 복사한 뒤 안내)
RECORD_PROBLEM_TEXT = {"empty": "post_rec_p_empty", "space": "post_rec_p_space", "long": "post_rec_p_long", "secret": "post_rec_p_secret", "scheme": "post_rec_p_scheme", "host": "post_rec_p_host", "path": "post_rec_p_path"}
RECORD_KEPT_KINDS = ("address", "secret", "input", "other", "locked", "disk", "io")   # 발행 주소 대화를 열어 둔 채 이유만 보이는 실패 종류(주소 칸은 그대로다)


PAGES_FIELDS = ("category", "lang", "image_url", "tags", "description")      # Pages 값 칸의 이름들
KEPT_OPEN_KINDS = ("input", "check", "secret", "other", "locked", "disk", "io")   # Pages 값 대화를 열어 둔 채 이유만 보이는 실패 종류(값은 칸에 그대로다)


def _publish_open(platform):
    """열린 판(가지 올리기가 열려 있다)의 Pages 글이면 참 — 그때만 '이 앱은 글을 어디에도 올리지 않아요' 대신 새 문장(`_open` 열쇠)을 쓴다(F-26, D-928). 닫힌 판과 네이버 글은 옛 문장 그대로다."""
    return platform == PAGES and read_open_state().pages_push


def _failure_text(failure):
    """실패의 문장 — 어댑터·가짜가 종류별로 만든 고정 문장이고, 어떤 값이 와도 비밀 모양을 가린 뒤 줄여 낸다."""
    from .app_state import clean_failure
    return clean_failure(failure).user_message


def _stamped(item, epoch):
    """읽은 값에 세대 번호를 붙인다(값 객체는 바꿀 수 없어 새로 만든다) — 세대 번호 칸이 없는 값은 그대로 둔다."""
    return replace(item, epoch=epoch) if hasattr(item, "epoch") else item


class PostsController:
    save_gate = None                                         # 복원이 도는 중이면 참을 돌려주는 함수 — `AppState` 가 이어 준다(F030: 복원 중에는 쓰기를 시작하지 않는다)
    write_started = None                                     # 쓰기를 시작했을 때 부르는 함수 — `AppState` 의 진행 안내가 세 곳(윗 알림·Pages 구역·Blogger 카드)의 지난 알림을 거두게 이어 준다(FLOW, D-1080)
    chosen = None                                            # 플랫폼 칩을 골랐을 때 부르는 함수 — 진행 안내가 윗 알림·Blogger 따라가기를 거둔다(FLOW)
    detail_closed = None                                     # 열려 있던 글 상세를 닫았을 때 부르는 함수 — `AppState` 가 이어 준다(NAV, 검증 S F1: 일부러 닫으면 목록 위 '이어서 보기' 한 줄을 거둔다)

    def __init__(self, provider, runner):
        self.provider, self.runner = provider, runner
        # 목록
        self.state = "loading"
        self.data = None
        self.failure = None
        self.failed_at = None
        self.limit = rules.PAGE
        self.load_count = 0
        # 열린 글
        self.open_id = None
        self.detail = None
        self.detail_state = "none"
        self.detail_failure = None
        self.detail_failed_at = None
        self.platform = PAGES
        self.review = None                                   # 이 앱을 연 뒤 받은 가장 최근 검토 결과(글 하나·플랫폼 하나) — 승인 조건의 한 축이다
        self.pages_raw = {}                                  # 글 번호 → Pages 값 칸 글(이 앱을 연 동안만 기억하고 파일에는 쓰지 않는다)
        self.notice = None                                   # (수준, 글) — 마지막 동작의 결과
        self.pending = None                                  # 돌고 있는 쓰기: {"kind", …}
        self.approve_asked = None                            # 확인창을 보인 승인 (글 번호, 플랫폼, 판) — 이것과 같은 승인만 시작한다
        self.epoch = 0                                       # 쓰기가 끝날 때마다 오른다 — 그 전에 시작한 읽기의 결과는 낡은 것이라 받지 않는다. 새 쓰기(글 고치기 저장 포함)는 끝날 때 올려야 이어서 보기 방어가 선다(`nav_root.py`·D-1054). 본문을 바꾸는 쓰기(글 고치기 저장)는 시작에서도 올린다(D-1054 ⑩ — `start_edit_save`)
        # 대화상자
        self.import_open = False
        self.import_kind = "markdown"
        self.import_dirty = False                            # 가져오기 칸에 입력이 있나(글은 칸에만 있다)
        self.import_message = ""
        self.import_note = ""
        self.import_ask = False                              # 닫기 전 '입력이 사라져요' 확인 줄을 보이는 중
        self.import_quit = False                             # 그 확인 줄이 앱 닫기(X)를 기다리는 중 — `그래도 닫기` 를 누르면 앱도 닫힌다(확인 줄이 거두어지면 함께 내려간다)
        self.import_origin = ""                              # 가져오기 대화를 연 길(BRIDGE, D-1070) — "" 글 가져오기·복제 · "bridge" 초안 화면의 `글 검토로 보내기`. 같은 글 검사는 "bridge" 일 때만 켜진다
        self.import_same = None                              # 방금 보내려던 글과 제목·본문이 같은 글의 줄(`PostRow`) — 있으면 대화 안에 확인 줄(`그 글 열기`·`그래도 새 글로 가져오기`)이 보인다
        self.import_again = False                            # 확인 줄에서 `그래도 새 글로 가져오기` 를 골랐다 — 이번 가져오기는 같은 글 검사를 건너뛴다
        self.practice_seen = 0                                 # 이 실행에서 만든 연습용 글의 마지막 번호 — 방금 만든 글이 목록에 아직 안 보이는 틈에도 같은 번호가 또 나가지 않게
        self.pages_open = False
        self.pages_problems = {}
        self.pages_message = ""
        self.record_open = False                             # 발행 주소 대화(글 흐름 1b) — 칸의 글은 위젯에만 있고 컨트롤러는 문제 열쇠·이유 문장만 안다
        self.record_problem = ""
        self.record_message = ""
        # 글 고치기(POSTEDIT, D-1060) — 고치는 글(제목·본문)은 화면을 다시 그려도 칸에 다시 채우려고 **여기 쥔다**(어디에도 쓰지 않고 `repr` 에 나오지 않는다)
        self.edit_mode = ""                                  # "" · "reading"(원고를 읽는 중) · "editing"(고치는 중)
        self.edit_purpose = ""                               # 읽는 까닭: "edit"(고치기) · "copy"(복제해서 새 글로)
        self.edit_id = None                                  # 고치는 글 번호
        self.edit_revision = 0                               # 읽은 원고의 판 — 저장 때 이 판이 아니면 저장하지 않는다
        self.edit_original = None                            # (제목, 본문) 읽은 그대로 — '고친 곳이 있나'·`처음 상태로` 의 기준
        self.edit_title = ""                                 # 지금 칸의 제목
        self.edit_body = ""                                  # 지금 칸의 본문
        self.edit_message = ""                               # 저장하지 못한 이유(고친 글은 칸에 그대로다)
        self.edit_ask = False                                # 세 갈래 확인창을 보이는 중
        self.edit_confirm = None                             # 저장 전 확인창을 보인 표시 (글 번호, 판) — 이것과 같은 저장만 시작한다
        self.edit_focus = "body_start"                       # 처음 포커스: title · body_start · body_end

    # ---- 읽기(파일·폴더를 만들지 않는다) ----
    @property
    def loading(self):
        return self.runner.running(LOAD_KEY)

    @property
    def busy(self):
        return self.runner.running(WRITE_KEY)

    @property
    def reading_file(self):
        return self.runner.running(FILE_KEY)

    def restoring(self):
        return self.save_gate is not None and bool(self.save_gate())

    def profiles(self):
        return tuple(self.data.profiles) if self.data is not None else ()

    def start_load(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """글 목록을 작업 스레드에서 읽는다 — 이미 읽는 중이거나 쓰는 중이면 None. 처음이거나 오류 뒤에는 '읽는 중' 모습이 되고, 보이는 내용이 있으면 그대로 둔 채 새 값이 오면 바꾼다."""
        if self.busy:
            return None
        epoch = self.epoch
        job = self.runner.start(LOAD_KEY, lambda progress, cancelled: _stamped(self.provider.load_posts(progress, cancelled), epoch), on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return None
        self.load_count += 1
        if self.data is None or self.state == "error":
            self.state = "loading"
        return job

    @staticmethod
    def _state_for(data):
        if data is None or not data.rows:
            return "empty"
        if data.offline:
            return "offline"
        return "partial" if any(row.error for row in data.rows) else "normal"

    def is_stale(self, item):
        """읽는 동안 쓰기가 끝났나 — 세대 번호가 붙은 읽기 결과가 지금 세대와 다르면 쓰기 전 모습이다(번호가 없는 값은 낡았다고 보지 않는다)."""
        stamp = getattr(item, "epoch", None)
        return stamp is not None and stamp != self.epoch

    def apply_loaded(self, data):
        """읽은 목록을 받는다 → 받았으면 True. 읽는 동안 쓰기가 끝났으면(쓰기 전 목록이라) 버리고 False — 셸이 다시 읽는다."""
        if self.is_stale(data):
            return False
        self.data, self.failure = data, None
        self.state = self._state_for(data)                   # 열어 둔 글이 그 사이 사라졌는지는 목록이 아니라 그 글을 다시 읽을 때 안다(늦게 온 옛 목록이 방금 가져온 글을 닫지 않게)
        return True

    def apply_load_failed(self, failure, when=None):
        """읽기가 실패했다 — 이전에 보이던 내용은 지우지 않는다(다시 읽으면 이어서 쓴다). 상태에는 비밀 모양을 가린 글만 남긴다."""
        from .app_state import clean_failure
        self.failure, self.failed_at = clean_failure(failure), when
        self.state = "error"

    def apply_unexpected(self, error, when=None):
        """화면 스레드의 슬롯에서 예상하지 못한 예외가 났다 — 받아 둔 값을 버리고 오류 상태로(쉬운 문장 + 예외 이름만 진단 정보에). 대화상자의 입력은 칸에 남는다.
        **고친 곳이 있는 편집은 지우지 않는다**(글 고치기, 고침 라운드 1 의 M-2 — 오류 화면이 '입력한 내용은 그대로 남아 있어요' 라고 말하므로 사실이어야 한다): 편집과 받아 둔 글은 그대로 두고 상세만 오류 상태로 둔다.
        `다시 시도`(그 글을 다시 읽기)가 편집 카드와 친 글을 되돌린다 — 정상적인 읽기 실패(`apply_detail_failed`)·쓰기 슬롯의 예외(`apply_write_unexpected`)와 같다. 고친 곳이 없는 편집은 잃을 글이 없어 글과 함께 닫는다."""
        from .app_state import clean_failure
        self.data, self.pending = None, None
        self.epoch += 1                                      # 받아 둔 값을 모두 버렸다 — 아직 오고 있는 읽기 결과도 받지 않는다
        self.close_record()
        failure = clean_failure(JobFailure(T["job_failed"], code=type(error).__name__))
        if self.edit_dirty:
            self.review, self.approve_asked = None, None
            self.detail_failure, self.detail_failed_at, self.detail_state = failure, when, "error"
        else:
            self.close_post(force=True)
        self.failure, self.failed_at = failure, when
        self.state = "error"

    def apply_cancelled(self):
        self.state = self._state_for(self.data) if self.data is not None else "error"

    def show_more(self):
        self.limit += rules.PAGE
        return True

    def row(self, project_id):
        return next((item for item in (self.data.rows if self.data is not None else ()) if item.project_id == project_id), None)

    # ---- 글 열기·닫기 ----
    def _default_platform(self, project_id):
        found = self.row(project_id)
        for key, status in (found.statuses if found is not None else ()):
            if status != st.NOT_STARTED:
                return key
        return PAGES

    def start_open(self, project_id, on_progress=None, on_done=None, on_error=None, on_cancel=None, *, known=False):
        """글을 열고 그 글을 작업 스레드에서 읽는다 → `(상태, 작업)`: `("unknown", None)` 목록에 없거나 읽을 수 없는 글 · `("busy", None)` 이미 읽는 중 · `("started", 작업)`.
        `known` — 번호를 서비스가 방금 알려 준 글이다(같은 글 확인 줄의 `그 글 열기`): 화면의 목록이 낡았거나(그 글이 목록을 읽은 뒤에 생겼다) 아예 없어도(목록 읽기가 실패했다) 그 번호로 읽는다 —
        읽지 못하면 읽기 실패 알림·오류 카드가 말한다(말없이 아무것도 안 여는 길이 없다). 목록에서 줄을 눌러 여는 길(`known` 아님)은 그대로 목록에 있는 글만 연다(BRIDGE 고침 R1)."""
        found = self.row(project_id)
        if not known and (found is None or found.error):
            return "unknown", None
        if self.open_id != project_id:
            self.platform, self.review, self.approve_asked = self._default_platform(project_id), None, None
            if self.edit_mode and not self.edit_dirty:
                self.edit_reset()                            # 다른 글을 열었다 — 고친 곳이 없던 편집 모드는 함께 끝난다(고친 곳이 있었다면 부른 쪽이 먼저 물었어야 한다)
        return self._start_detail(project_id, {"on_progress": on_progress, "on_done": on_done, "on_error": on_error, "on_cancel": on_cancel})

    def _start_detail(self, project_id, callbacks, keep_notice=False):
        """그 글을 작업 스레드에서 읽는다 — 목록에 그 글이 있는지는 보지 않는다(방금 가져온 글은 목록이 아직 모른다). 읽기를 시작할 때의 세대 번호를 결과·실패에 붙인다.
        글을 새로 열 때는 지난 알림을 거두고, 실패·낡음 뒤 **같은 글을 다시 읽을 때는 알림을 남긴다**(왜 다시 읽는지 알리는 안내가 곧바로 사라지지 않게)."""
        epoch = self.epoch

        def work(progress, cancelled):
            try:
                return _stamped(self.provider.load_post(project_id, progress, cancelled), epoch)
            except JobFailure as failure:
                failure.read_of = (project_id, epoch)        # 어느 글을 어느 세대에 읽다가 실패했나 — 늦게 온 실패가 다른 글에 닿지 않게
                raise

        job = self.runner.start(DETAIL_KEY, work, **callbacks)
        if job is None:
            return "busy", None
        self.open_id = project_id
        if not keep_notice:
            self.notice = None
        if self.detail is None or self.detail.project_id != project_id or self.detail_state == "error":
            self.detail, self.detail_state = None, "loading"
        return "started", job

    def reload_detail(self, keep_notice=False, **callbacks):
        """열린 글을 다시 읽는다(쓰기 뒤·낡음 뒤). 열린 글이 없으면 None. `keep_notice` — 방금 실패·낡음을 알린 안내를 남긴 채 읽는다(그냥 다시 읽을 때는 지난 알림을 거둔다)."""
        if self.open_id is None:
            return None
        return self._start_detail(self.open_id, {"on_progress": None, "on_done": None, "on_error": None, "on_cancel": None} | callbacks, keep_notice)[1]

    def apply_detail(self, detail):
        """읽은 글을 받는다 — 그 사이 다른 글을 열었거나 닫았으면(늦게 온 결과) 버리고, 읽는 동안 쓰기가 끝났어도(쓰기 전 모습이라) 버린다."""
        if detail is None or detail.project_id != self.open_id or self.is_stale(detail):
            return False
        self.detail, self.detail_state, self.detail_failure = detail, "normal", None
        return True

    def apply_detail_failed(self, failure, when=None):
        """글 읽기가 실패했다 → `"gone"`(글이 없다 — 목록으로 돌아가 다시 읽어야 한다) · `"error"` · `"stale"`(읽는 동안 쓰기가 끝났다 — 셸이 그 글을 다시 읽는다) ·
        `"ignored"`(그 글을 이미 닫았거나 다른 글을 열었다 — 늦게 온 실패는 아무것도 바꾸지 않는다)."""
        from .app_state import clean_failure
        read_of = getattr(failure, "read_of", None)
        if self.open_id is None or (read_of is not None and read_of[0] != self.open_id):
            return "ignored"
        if read_of is not None and read_of[1] != self.epoch:
            return "stale"
        if getattr(failure, "kind", "") == "notfound":
            self.close_post(force=True)
            self.notice = ("warning", T["post_detail_gone"])
            return "gone"
        self.detail_failure, self.detail_failed_at = clean_failure(failure), when
        self.detail_state = "error"
        return "error"

    def close_post(self, force=False):
        """열린 글을 닫고 목록으로 — 닫은 글 번호(포커스를 돌려줄 곳)를 돌려준다. 검토 결과·승인 확인 표시는 버린다. **고친 곳이 저장되지 않았으면 닫지 않고** None 을 돌려준다(`force` 가 아니면 — 조용히 버리지 않는다:
        어느 길로 불러도 고친 글이 사라지지 않는다). 그때는 왜 안 닫혔는지 안내를 남기고, 확인창(`edit_leave_dialog`)은 부른 쪽이 띄운다."""
        if self.edit_dirty and not force:
            self.edit_ask = True
            self.notice = ("warning", T["post_edit_unsaved_notice"])
            return None
        closed = self.open_id
        self.open_id, self.detail, self.detail_state, self.detail_failure = None, None, "none", None
        self.review, self.approve_asked = None, None
        self.edit_reset()                                    # 글을 닫으면 고치던 원고도 함께 닫힌다
        self.close_record()                                  # 열린 발행 주소 대화는 그 글과 함께 닫힌다(대화 부품은 셸이 컨트롤러를 보고 닫는다)
        if closed is not None and self.detail_closed is not None:
            self.detail_closed()                             # `목록으로`·Esc·같은 메뉴 다시 누르기 어느 길이든 일부러 닫았다 — 낡은 '이어서 보기' 한 줄이 다시 보이지 않게(NAV, 검증 S F1)
        return closed

    def select_platform(self, key):
        if key not in PLATFORMS:
            return False
        self.platform, self.approve_asked = key, None
        if self.chosen is not None:
            self.chosen()
        return True

    # ---- 가져오기 대화(칸의 글은 위젯에만 있다) ----
    def open_import(self):
        if self.busy or self.import_open:
            return False
        self.import_open, self.import_dirty, self.import_message, self.import_note, self.import_ask, self.import_quit = True, False, "", "", False, False
        self.import_kind = "markdown"
        self.import_origin, self.import_same, self.import_again = "", None, False
        return True

    def open_bridge(self):
        """초안 화면의 `글 검토로 보내기`(BRIDGE, D-1070) — 가져오기 대화를 연다(제목·본문은 셸이 칸에 채운다) → 열었으면 True. 안내 한 줄('초안 화면에서 보낸 글이에요 …')과 '다리에서 열렸다' 표시가 함께 서고,
        같은 제목·같은 본문의 글을 또 보내지 않게 하는 검사(`ImportRequest.check_same`)는 이 표시일 때만 켜진다 — 붙여 넣기·파일·`복제해서 새 글로 가져오기` 는 예전 그대로다."""
        if not self.open_import():
            return False
        self.import_origin, self.import_note = "bridge", T["post_bridge_note"]
        return True

    def set_import_kind(self, kind):
        if kind not in KINDS or self.busy:
            return False
        self.import_kind = kind
        return True

    def import_edited(self, dirty):
        """칸을 고쳤다 — 입력이 있는지만 안다(글은 받지 않는다). 고치면 이전 거절 문장·확인 줄·앱 닫기 기다림은 거둔다."""
        self.import_dirty, self.import_message, self.import_ask, self.import_quit = bool(dirty), "", False, False
        self.import_same, self.import_again = None, False                 # 글이 바뀌면 '같은 글이 있어요' 확인 줄과 '그래도 새 글로' 선택은 거둔다(바뀐 글은 다시 견준다)
        return True

    def request_close_import(self):
        """대화를 닫으려 한다 → `"closed"`(닫았다) · `"ask"`(입력이 있어 확인 줄을 보인다 — **`그래도 닫기`(`close_import`) 를 눌러야 닫힌다**. 확인 줄이 떠 있을 때 `취소` 를 또 눌러도 닫지 않는다) · `"busy"`(가져오는 중에는 닫지 않는다).
        이 길은 대화만 닫으려는 뜻이라 앱 닫기를 기다리던 것이 있어도 거둔다."""
        if not self.import_open:
            return "closed"
        if self.busy:
            return "busy"
        if self.import_dirty:
            self.import_ask, self.import_quit = True, False
            return "ask"
        return self.close_import()

    def request_quit(self):
        """창 닫기(X·Alt+F4)가 왔다 → `"none"`(가져오는 글이 없어 그대로 닫는다) · `"busy"`(가져오는 중이라 닫지 않는다) · `"ask"`(같은 대화 안에 확인 줄을 보이고 앱 닫기를 기다린다 — `그래도 닫기` 가 앱도 닫는다).
        기다림 표시(`import_quit`)는 확인 줄이 거두어지는 모든 길(`계속 쓰기`·입력·`취소`·닫힘·새 가져오기)에서 함께 내려간다."""
        if not self.has_unsaved():
            return "none"
        if self.busy:
            return "busy"
        if self.edit_dirty:                                  # 고치던 글이 저장되지 않았다 — 가져오기 확인 줄이 아니라 세 갈래 확인창이다(`edit_leave_dialog("close")` — 셸이 띄운다)
            self.edit_ask = True
            return "edit"
        self.import_ask, self.import_quit = True, True
        return "ask"

    def close_import(self):
        self.import_open = self.import_dirty = self.import_ask = self.import_quit = False
        self.import_message = self.import_note = ""
        self.import_origin, self.import_same, self.import_again = "", None, False
        return "closed"

    def keep_import(self):
        """`계속 쓰기` — 확인 줄과 앱 닫기 기다림을 거둔다."""
        self.import_ask = self.import_quit = False
        return True

    def has_unsaved(self):
        """저장하지 않은 입력이 있나 — 가져오기 대화에 입력이 있거나(칸의 글) 고치던 글에 고친 곳이 있다(글 고치기, D-1060)."""
        return bool(self.import_open and self.import_dirty) or self.edit_dirty

    def close_dialog(self):
        """앱 닫기 확인창의 글(없으면 None) — 가져오기 대화에 입력이 있을 때(`posts` 표시 — 셸이 다른 확인과 가른다)나 고치던 글에 고친 곳이 있을 때(세 갈래, `posts_edit` 표시)다."""
        if self.edit_dirty:
            return self.edit_leave_dialog("close")
        if not (self.import_open and self.import_dirty):
            return None
        return {"title": T["post_close_title"], "body": T["post_close_body"], "ok": T["post_close_ok"], "cancel": T["post_close_cancel"], "posts": True}

    def start_read_file(self, path, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """고른 파일을 작업 스레드에서 읽는다(읽기뿐) → `(상태, 작업)`: `("busy", None)` 쓰는 중이거나 이미 읽는 중 · `("started", 작업)`."""
        if self.busy or self.reading_file or not self.import_open or self.import_kind != "markdown":
            return "busy", None
        job = self.runner.start(FILE_KEY, lambda progress, cancelled: self.provider.read_import_file(path, progress, cancelled), on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return "busy", None
        self.import_message, self.import_note = "", ""
        return "started", job

    def apply_file(self, outcome, replaced=False):
        """읽은 파일을 받는다 → `ImportFile`(셸이 칸에 채우고 버린다). 글은 이 컨트롤러가 쥐지 않는다. `replaced` — 본문 칸에 글이 이미 있어 바꾸게 됐다(되돌리려면 Ctrl+Z 라고 알린다)."""
        file = outcome.file
        note = T["post_im_cp949"] if file.encoding == "cp949" else T["post_im_read_ok"]
        self.import_note = note + " " + T["post_im_replaced"] if replaced else note
        self.import_message = ""
        return file

    def apply_file_failed(self, failure):
        self.import_message, self.import_note = _failure_text(failure), ""

    @blocked_while_restoring
    def start_import(self, title, body, **callbacks):
        """`가져오기` — `(상태, 내용)`: `("busy", None)` · `("invalid", None)` 제목이나 본문이 비었다 · `("started", 작업)`."""
        if self.busy or not self.import_open:
            return "busy", None
        if not isinstance(title, str) or not title.strip() or not isinstance(body, str) or not body.strip():
            self.import_message = T["post_fail_input_plain"]
            return "invalid", None
        references = write_flow.reference_urls(body) if self.import_origin == "bridge" else ()      # 초안 화면에서 보낸 글 — 본문 끝 `참고한 자료` 절의 주소를 글의 출처로 들고 간다(③ 미리보기 `출처 N개`)
        request = ImportRequest(self.import_kind, title, body, check_same=self.import_origin == "bridge" and not self.import_again, references=references)
        self.import_message, self.import_note, self.import_ask, self.import_quit, self.import_same = "", "", False, False, None
        return self._start("import", {}, lambda progress, cancelled: self.provider.import_post(request, progress, cancelled), callbacks)

    def open_same_post(self):
        """확인 줄의 `그 글 열기` — 이미 있는 같은 글의 번호를 돌려주고 대화를 닫는다(두 글이 같아서 입력한 글을 잃지 않는다). 확인 줄이 없으면 None.
        이 번호는 서비스가 방금 알려 준 것이라 화면의 목록이 낡았거나 없어도 `start_open(번호, known=True)` 로 연다 — 목록에 없다고 말없이 창만 닫지 않는다(BRIDGE 고침 R1)."""
        found, project_id = self.import_same, None
        if found is not None and self.import_open and not self.busy:
            project_id = found.project_id
            self.close_import()
        return project_id

    def again_import(self):
        """확인 줄의 `그래도 새 글로 가져오기` — 이번 가져오기는 같은 글 검사를 건너뛴다(글을 고치기 전까지) → 시작할 수 있으면 True. 막지 않는다 — 일부러 또 보낼 수 있다."""
        if self.import_same is None or not self.import_open or self.busy:
            return False
        self.import_again, self.import_same = True, None
        return True

    # ---- 연습용 글(BRIDGE, D-1070) — 글 검토 목록의 `연습용 글 만들기`. 실제 가져오기 서비스를 한 번 부른다 ----
    @blocked_while_restoring
    def start_practice(self, **callbacks):
        """`연습용 글 만들기` → `(상태, 내용)`: `("busy", None)` 다른 쓰기가 도는 중이거나 가져오기 대화가 열려 있거나 글 목록을 아직 읽지 못했다(번호를 셀 수 없다 — 단추도 꺼져 있다) · `("editing", None)` 글을 고치는 중 · `("started", 작업)`.
        제목은 `[시험] 연습용 글 N`(`post_practice.next_number`), 본문은 코드 안의 고정 글이다. 가져오기와 같은 쓰기 열쇠(`posts-write`)를 쓰므로 연타해도 글은 하나만 만들어진다(둘째 누름은 `busy`) —
        작업 스레드가 이미 끝났어도 그 결과를 아직 받지 않았다면(`pending`) 새 번호를 정하지 않는다(받기 전에는 방금 만든 글이 목록에도 `practice_seen` 에도 없어 같은 번호가 또 나갈 수 있다)."""
        if self.busy or self.import_open or self.pending is not None or self.data is None:        # 목록을 읽기 전에는 번호를 셀 수 없다 — 이미 있는 번호를 또 고르지 않게 단추(`_practice_ready`)처럼 규칙도 거절한다
            return "busy", None
        number = post_practice.next_number(self.data.rows if self.data is not None else (), self.practice_seen)
        request = ImportRequest("markdown", post_practice.title_for(number), post_practice.BODY)
        return self._start("practice", {"n": number}, lambda progress, cancelled: self.provider.import_post(request, progress, cancelled), callbacks)

    # ---- Pages 검토 값 대화 ----
    def open_pages(self):
        """Pages 값 대화를 연다 → 처음 값(지난번에 쓴 칸 글, 없으면 빈 값 + 한국어) — 열 수 없으면 None."""
        if self.detail is None or self.busy or self.pages_open or self.restoring():
            return None
        self.pages_open, self.pages_problems, self.pages_message = True, {}, ""
        return dict(self.pages_raw.get(self.open_id) or rules.pages_raw_of(None))

    def close_pages(self, raw=None):
        """Pages 값 대화를 닫는다 — `raw`(닫을 때 칸에 있던 값)가 있으면 이 앱을 연 동안 다시 열 때 채워 주려고 기억한다(`remember_pages`)."""
        if raw is not None:
            self.remember_pages(raw)
        self.pages_open, self.pages_problems, self.pages_message = False, {}, ""
        return True

    def remember_pages(self, raw):
        """쓰던 Pages 값을 이 앱을 연 동안만 기억한다(파일에 쓰지 않는다) → 기억했으면 True. **키·토큰 모양이 든 값은 기억하지 않는다**(거절된 글이 다음에 열 때 칸에 다시 채워지지 않게) —
        저장 검사기가 아는 여섯 유형(`secret_spots`)뿐 아니라 가리기 엔진이 가리는 모든 모양(`would_be_masked`: Slack·Stripe·OpenAI·Anthropic 키·주소 속 사용자 정보 …)이면 기억하지 않는다. 열린 글이 없으면 기억하지 않는다."""
        if self.open_id is None or not isinstance(raw, dict):
            return False
        values = {name: str(raw.get(name) or "") for name in PAGES_FIELDS}
        joined = "\n".join(values[name] for name in ("category", "image_url", "tags", "description"))
        if rules.secret_spots("", joined) or rules.would_be_masked(joined):
            return False
        self.pages_raw[self.open_id] = values
        return True

    # ---- 검토·승인·승인 취소(쓰기) ----
    def _start(self, kind, payload, work, callbacks):
        if self.edit_mode and kind != "edit":                # 글을 고치는 동안에는 다른 쓰기를 시작하지 않는다(저장하거나 취소한 뒤에) — 화면이 단추를 끄지만 구조로도 막는다
            return "editing", None
        job = self.runner.start(WRITE_KEY, work, **callbacks)
        if job is None:
            return "busy", None
        self.pending = {"kind": kind, **payload}
        self.notice = None
        if self.write_started is not None:
            self.write_started()
        return "started", job

    @blocked_while_restoring
    def start_review(self, platform, raw=None, **callbacks):
        """`검토 시작`·`다시 검토` — `(상태, 내용)`: `("busy", None)` · `("state", None)` 이 상태에서는 시작하지 않는다(올라간 글 …) · `("invalid", 문제들)` Pages 값에 문제가 있어 서비스를 부르지 않음 · `("started", 작업)`.
        Pages 는 `raw`(분야·언어·대표 이미지 주소·태그·한 줄 설명 칸 글)가 있어야 한다."""
        detail = self.detail
        if detail is None or self.open_id is None or self.busy:
            return "busy", None
        state = detail.platform(platform) if platform in PLATFORMS else None
        if state is None or state.status not in rules.REVIEWABLE:
            return "state", None
        pages = None
        if platform == PAGES:
            problems = rules.pages_problems(raw or {})
            self.pages_problems = problems
            if problems:
                return "invalid", problems
            pages = rules.pages_values_of(raw)
            self.remember_pages(raw)                         # 값은 칸에 그대로 있고, 컨트롤러는 키 모양이 없을 때만 다시 열 때 쓸 값을 기억한다
        request = ReviewRequest(detail.project_id, platform, pages)
        self.platform, self.approve_asked = platform, None
        self.pages_message = ""
        return self._start("review", {"id": detail.project_id, "platform": platform, "revision": detail.revision}, lambda progress, cancelled: self.provider.review_post(request, progress, cancelled), callbacks)

    def approval(self):
        """지금 고른 플랫폼의 `승인하기` 를 켤 수 있나 → (가능한가, 이유 문구 열쇠). 규칙은 `post_rules.approval_state` 한 곳이다."""
        return rules.approval_state(self.review, self.detail, self.platform, busy=self.busy, restoring=self.restoring())

    def approve_dialog(self):
        """승인 확인창의 글 — 승인할 수 있을 때만 있고(아니면 None), 이 글을 **보였다는 표시**를 남긴다. 이 표시가 없으면 `start_approve` 는 시작하지 않는다."""
        ok, _why = self.approval()
        if not ok:
            return None
        detail = self.detail
        self.approve_asked = (detail.project_id, self.platform, detail.revision)
        return {"title": T["post_confirm_title"], "body": T["post_confirm_body_open" if _publish_open(self.platform) else "post_confirm_body"].format(name=rules.platform_text(self.platform), revision=detail.revision), "ok": T["post_confirm_ok"], "cancel": T["post_confirm_cancel"]}

    def similarity_approval(self):
        """`그래도 승인하기`(두 블로그 글이 많이 비슷한 것을 알고도 승인 — 글 흐름 1b, D-646)를 켤 수 있나 → (가능한가, 이유 열쇠). 규칙은 `post_rules.approval_state(allow_similarity=True)` 한 곳이다:
        승인할 수 있는 조건이 모두 맞고 막힘이 **정확히 유사도 하나뿐**이어야 한다. 네이버가 아니면 늘 안 된다."""
        if self.platform not in NAVER_PLATFORMS:
            return False, "post_approve_why_state"
        return rules.approval_state(self.review, self.detail, self.platform, busy=self.busy, restoring=self.restoring(), allow_similarity=True)

    def similarity_dialog(self):
        """`그래도 승인하기` 의 센 확인창 글 — 켤 수 있을 때만 있고(아니면 None), 이 확인창을 **보였다는 표시**(일반 승인의 표시와 다른 모양)를 남긴다. 이 표시가 없으면 `start_approve(similarity=True)` 는 시작하지 않는다."""
        ok, _why = self.similarity_approval()
        if not ok:
            return None
        detail, info = self.detail, self.review.similarity
        self.approve_asked = (detail.project_id, self.platform, detail.revision, "similarity")
        reasons = "\n".join(rules.shown(reason, 200) for reason in info.reasons[:3])
        body = T["post_sim_body"].format(name=rules.platform_text(self.platform), revision=detail.revision, percent=f"{round(info.overall * 100)}")
        return {"title": T["post_sim_title"], "body": body + ("\n\n" + reasons if reasons else ""), "ok": T["post_sim_ok"], "cancel": T["post_sim_cancel"]}

    def discard_approve(self):
        self.approve_asked = None

    @blocked_while_restoring
    def start_approve(self, similarity=False, **callbacks):
        """확인창에서 `승인` 을 눌렀다 — `(상태, 내용)`: `("refused", 이유 열쇠)` 승인할 수 없다 · `("unconfirmed", None)` 확인창을 보이지 않았다 · `("started", 작업)`.
        `similarity` 가 참이면 `그래도 승인하기` 의 센 확인창에서 누른 것이다 — 일반 승인 확인창을 본 것으로는 시작하지 않고(표시 모양이 다르다), 서비스에 `similarity_approved` 가 이 길에서만 참으로 간다."""
        ok, why = self.similarity_approval() if similarity else self.approval()
        if not ok:
            self.approve_asked = None
            return "refused", why
        detail = self.detail
        asked = (detail.project_id, self.platform, detail.revision) + (("similarity",) if similarity else ())
        if self.approve_asked != asked:
            return "unconfirmed", None
        self.approve_asked = None
        request = ApproveRequest(asked[0], asked[1], asked[2], bool(similarity), self.review.pages if self.review is not None else None)
        return self._start("approve", {"id": asked[0], "platform": asked[1], "revision": asked[2], "similarity": bool(similarity)}, lambda progress, cancelled: self.provider.approve_post(request, progress, cancelled), callbacks)

    # ---- 복사용 패키지·복사 표시·발행 주소(글 흐름 1b) ----
    def package(self):
        """지금 고른 네이버 블로그의 복사용 패키지(`NaverPackageInfo`) — **그 블로그의 것만**이고(A 와 B 는 각자 따로 담겨 있다) 복사 준비됨·복사함일 때만 있다. 아니면 None."""
        detail, platform = self.detail, self.platform
        if detail is None or platform not in NAVER_PLATFORMS:
            return None
        state = detail.platform(platform)
        if state is None or state.status not in rules.COPYABLE:
            return None
        package = detail.package(platform)
        return package if package is not None and package.platform == platform else None

    def copy_payload(self, kind):
        """복사 단추(`title`·`body`·`tags`·`all`)나 `주소 복사`(`url`)를 눌렀을 때 클립보드에 쓸 글 → (글, 이유 열쇠). 글이 없으면 (None, 이유). **상태를 바꾸지 않는다** — 복사만으로 '복사함' 이 되지 않는다(D-643).
        키·토큰 모양이 든 글(패키지가 만들어질 때 미리 검사한 표시 — 주소는 여기서 바로)은 내지 않는다."""
        if kind == "url":
            detail, state = self.detail, (self.detail.platform(self.platform) if self.detail is not None else None)
            url = state.published_url if state is not None and self.platform in NAVER_PLATFORMS and state.status == st.PUBLISHED_MANUAL else ""
            if not url:
                return None, "post_pkg_copy_none"
            return (None, "post_pkg_copy_blocked") if rules.copy_blocked(url) else (url, "")
        package = self.package()
        if kind not in COPY_KINDS or package is None:
            return None, "post_pkg_copy_none"
        if kind in package.blocked:
            return None, "post_pkg_copy_blocked"
        text = {"title": package.title, "body": package.body, "tags": package.tags, "all": package.copy_text}[kind]
        if not isinstance(text, str) or not text.strip():
            return None, "post_pkg_copy_none"
        return text, ""

    @blocked_while_restoring
    def start_copied(self, copied=True, **callbacks):
        """`복사했어요`(copied 참 — 복사 준비됨 → 복사함)·`복사 표시 취소`(거짓 — 복사함 → 복사 준비됨) — `(상태, 내용)`: `("busy", None)` · `("state", None)` 이 상태에서는 하지 않는다 · `("started", 작업)`.
        사람이 이 단추를 눌러야만 시작한다(복사 단추는 이 길을 부르지 않는다). 되돌리기가 아닌 표시는 패키지를 읽어 둔 때만이다."""
        detail = self.detail
        if detail is None or self.open_id is None or self.busy:
            return "busy", None
        state = detail.platform(self.platform) if self.platform in NAVER_PLATFORMS else None
        wanted = st.READY_TO_COPY if copied else st.COPY_COMPLETED
        if state is None or state.status != wanted or (copied and self.package() is None):
            return "state", None
        request = CopiedRequest(detail.project_id, self.platform, bool(copied))
        return self._start("copied" if copied else "uncopied", {"id": detail.project_id, "platform": self.platform}, lambda progress, cancelled: self.provider.mark_copied(request, progress, cancelled), callbacks)

    def open_record(self):
        """`발행 주소 기록` 대화를 연다 → 열었으면 True. 복사함일 때만이고 쓰는 중·복원 중에는 열지 않는다(D-645)."""
        detail = self.detail
        state = detail.platform(self.platform) if detail is not None and self.platform in NAVER_PLATFORMS else None
        if state is None or state.status != st.COPY_COMPLETED or self.busy or self.restoring() or self.record_open:
            return False
        self.record_open, self.record_problem, self.record_message = True, "", ""
        return True

    def close_record(self):
        self.record_open, self.record_problem, self.record_message = False, "", ""
        return True

    @blocked_while_restoring
    def start_record(self, url, **callbacks):
        """대화의 `기록` — 칸의 주소 글을 이때 한 번 받아 검사한다 → `("busy", None)` · `("state", None)` · `("invalid", 문제 열쇠)`(서비스를 부르지 않는다 — 이유가 칸 옆에 보인다) · `("started", 작업)`.
        주소 글은 이 컨트롤러가 쥐지 않는다(요청에만 담겨 간다)."""
        detail = self.detail
        if not self.record_open or detail is None or self.busy:
            return "busy", None
        state = detail.platform(self.platform) if self.platform in NAVER_PLATFORMS else None
        if state is None or state.status != st.COPY_COMPLETED:
            return "state", None
        problem = rules.naver_url_problem(url)
        self.record_problem, self.record_message = problem, ""
        if problem:
            return "invalid", problem
        request = RecordRequest(detail.project_id, self.platform, url.strip())
        return self._start("record", {"id": detail.project_id, "platform": self.platform}, lambda progress, cancelled: self.provider.record_published(request, progress, cancelled), callbacks)

    def record_view(self, chars=0):
        """발행 주소 대화의 뷰모델 — 칸의 글자 수만 받는다(주소 글은 받지 않는다)."""
        busy = self.busy
        return {"title": T["post_rec_title"], "intro": T["post_rec_intro"], "a11y": T["post_rec_title"], "label": T["post_rec_label"], "input_a11y": T["post_rec_a11y"], "hint": T["post_rec_hint"],
                "problem": T[RECORD_PROBLEM_TEXT[self.record_problem]] if self.record_problem in RECORD_PROBLEM_TEXT else "", "message": self.record_message,
                "start": {"text": T["post_rec_start"], "a11y": T["post_rec_start_a11y"], "enabled": chars > 0 and not busy}, "cancel": {"text": T["post_rec_cancel"], "a11y": T["post_rec_cancel_a11y"], "enabled": not busy},
                "working": T["post_rec_working"] if busy else ""}

    @blocked_while_restoring
    def start_revoke(self, **callbacks):
        """`승인 취소` — `(상태, 내용)`: `("busy", None)` · `("state", None)` 승인된 상태가 아니다 · `("started", 작업)`. 되돌릴 수 있는 일이라 확인창은 없다."""
        detail = self.detail
        state = detail.platform(self.platform) if detail is not None else None
        if self.busy:
            return "busy", None
        if state is None or state.status not in rules.APPROVED_NOW:
            return "state", None
        request = RevokeRequest(detail.project_id, self.platform)
        return self._start("revoke", {"id": detail.project_id, "platform": self.platform}, lambda progress, cancelled: self.provider.revoke_post(request, progress, cancelled), callbacks)

    # ---- 글 고치기(POSTEDIT, D-1060 이후) — 원고 읽기 → 고치기 → 저장(또는 취소·나가기 확인) ----
    @property
    def editing(self):
        return self.edit_mode != ""

    @property
    def edit_dirty(self):
        """고친 곳이 있나 — 지금 칸의 글이 읽은 그대로의 글과 **저장하면 달라지는** 글이다(`rules.edit_same` — 제목은 앞뒤 공백을 뗀 글로, 본문은 그대로 견준다. 저장할 때의 '바뀐 곳 없음' 과 같은 견줌)."""
        return self.edit_mode == "editing" and self.edit_original is not None and not rules.edit_same((self.edit_title, self.edit_body), self.edit_original)

    def pending_edit(self):
        """글 고치기 저장 **일감이** 도는 중인가 — 일감은 끝났지만 그 결과를 아직 못 받은 틈에는 거짓이다(그 틈까지 보려면 `edit_save_unfinished`)."""
        return self.busy and self.pending is not None and self.pending.get("kind") == "edit"

    def edit_save_unfinished(self):
        """글 고치기 저장이 **끝나지 않았나**(검증 S S3-1) — 일감이 도는 중이거나, 일감은 끝났지만 그 결과를 컨트롤러가 아직 받지 않은 틈이다. 작업은 끝나면 곧바로 '안 도는 중' 이 되고(`jobs.Job._finish` 가 콜백보다 먼저 `running` 을 거짓으로 둔다)
        결과를 받아 `pending` 을 비우는 일은 화면 스레드의 슬롯(`apply_write_*`)이라 그 뒤다 — 그 틈에는 `busy`·`pending_edit()` 가 모두 거짓이라 둘째 저장이 시작될 수 있었다(첫 저장의 이어서 할 일을 지우고 성공한 저장 뒤에 '그 사이에 바뀌어서 저장하지 않았어요' 를 틀리게 말했다).
        둘째 저장을 막는 곳은 `start_edit_save` 와 셸의 저장 막(`post_edit_save`) 둘이고 둘 다 이 하나만 본다(조건을 흩지 않는다). `pending` 이 비는 길은 `apply_write_ok`·`apply_write_failed`(취소 포함)·`apply_write_unexpected` 와 읽기 슬롯의 예상 못 한 오류(`apply_unexpected`) 넷뿐이다.
        `pending_edit()` 를 읽는 나머지 여섯 곳(`edit_reset_text`·`edit_view`·`request_cancel_edit`·셸의 `_posts_opened`·창 닫기·`go`)은 그대로 일감 기준이다 — 그 틈에는 함께 풀린다(알려진 한계, `docs/UI_POST_FLOW.md` 10-9)."""
        return self.busy or (self.pending is not None and self.pending.get("kind") == "edit")

    def edit_reset(self):
        """고치던 글의 상태를 모두 지운다 — 읽는 중이었으면 읽기도 그만둔다(늦게 온 결과는 받지 않는다)."""
        if self.edit_mode == "reading":
            self.runner.cancel(SOURCE_KEY)
        self.edit_mode = self.edit_purpose = self.edit_title = self.edit_body = self.edit_message = ""
        self.edit_id, self.edit_original, self.edit_confirm = None, None, None
        self.edit_revision, self.edit_ask, self.edit_focus = 0, False, "body_start"

    def _hold_edit_text(self, title, body):
        self.edit_title = title if isinstance(title, str) else ""
        self.edit_body = body if isinstance(body, str) else ""

    def start_edit(self, focus="body_start", copy=False, **callbacks):
        """`글 고치기`·`이 글 고치기`(`copy` 가 거짓)·`복제해서 새 글로 가져오기`(`copy` 가 참) — 고칠 글의 원고(제목·본문)를 작업 스레드에서 글 그대로 읽는다(읽기뿐). → `(상태, 작업)`:
        `("state", None)` 열린 글이 없다 · `("locked", None)` 이미 밖으로 나간 글이라 고치지 않는다(복제만 된다) · `("editing", None)` 이미 고치는 중이다 · `("busy", None)` 다른 일을 하는 중이다 · `("started", 작업)`."""
        detail = self.detail
        if detail is None or self.open_id is None or self.detail_state != "normal" or detail.project_id != self.open_id:
            return "state", None
        if self.edit_mode:
            return "editing", None
        if self.busy:
            return "busy", None
        if not copy and not rules.edit_state(detail)["allowed"]:
            return "locked", None
        project_id = self.open_id
        job = self.runner.start(SOURCE_KEY, lambda progress, cancelled: self.provider.load_source(project_id, progress, cancelled), **callbacks)
        if job is None:
            return "busy", None
        self.edit_reset()
        self.edit_mode, self.edit_purpose, self.edit_id = "reading", "copy" if copy else "edit", project_id
        self.edit_focus = focus if focus in ("title", "body_start", "body_end") else "body_start"
        self.notice = None
        return "started", job

    def apply_source(self, source):
        """읽은 원고를 받는다 → `("edit", 원고)`(고치기 — 셸이 칸에 채운다) · `("copy", 원고)`(복제 — 셸이 가져오기 창에 채운다) · `("ignored", None)`(그 사이 그만두었거나 다른 글을 열었다 — 늦게 온 결과는 버린다)."""
        if self.edit_mode != "reading" or source is None or source.project_id != self.edit_id or source.project_id != self.open_id:
            return "ignored", None
        if self.edit_purpose == "copy":
            self.edit_reset()
            return "copy", source
        self.edit_mode, self.edit_revision = "editing", source.revision
        body = source.body.replace("\r\n", "\n").replace("\r", "\n")      # 칸(평문 편집기)은 줄 끝을 한 가지(줄바꿈)로 돌려준다 — 명령줄로 만든 글의 윈도 줄 끝이 있어도 처음부터 '고친 곳이 있다' 가 되지 않게 읽은 글을 같은 모양으로 맞춘다
        self.edit_original = (source.title, body)
        self._hold_edit_text(source.title, body)
        return "edit", source

    def apply_source_failed(self, failure):
        """원고를 읽지 못했다 → `"gone"`(글이 없다 — 목록으로 돌아가 다시 읽는다) · `"error"`(안내만 하고 글 상세는 그대로) · `"ignored"`(그 사이 그만두었다 — 아무것도 바꾸지 않는다)."""
        if self.edit_mode != "reading":
            return "ignored"
        self.edit_reset()
        if failure is None:
            return "error"
        if getattr(failure, "kind", "") == "notfound":
            self.close_post(force=True)
            self.notice = ("warning", T["post_detail_gone"])
            return "gone"
        self.notice = ("error", _failure_text(failure))
        return "error"

    def edit_text_changed(self, title, body):
        """칸의 글이 바뀌었다 — 글을 받아 둔다(화면을 다시 그려도 칸에 다시 채우려고). 이전 실패 문장과 '확인창을 보였다' 표시는 거둔다."""
        if self.edit_mode != "editing":
            return False
        self._hold_edit_text(title, body)
        self.edit_message, self.edit_confirm = "", None
        return True

    def edit_adopt_readback(self, title, body):
        """칸에 읽은 글을 채운 **직후** 칸에서 다시 읽은 글을 '고친 곳' 의 기준으로 삼는다 → 기준이 바뀌었으면 True. 칸(평문 편집기)은 글을 조금 바꿔 돌려준다(줄바꿈이 아닌 공백 글자는 공백으로,
        줄 구분 글자는 줄바꿈으로, 맨 앞의 보이지 않는 글자는 없앤다) — 기준을 읽은 글 그대로 두면 한 글자도 안 쳤는데 '고친 곳 있음' 이 되어 저장 단추가 켜지고 저장하면 새 판이 오른다.
        아직 고치지 않았을 때만 바꾼다(받아 둔 글이 기준 그대로일 때 — 이미 친 글이 있으면 기준은 건드리지 않는다). 칸이 돌려준 글이 곧 저장되는 글이므로 한 글자라도 고치면 이 변환은 저장되는 글에도 그대로 남는다."""
        if self.edit_mode != "editing" or self.edit_original is None or not isinstance(title, str) or not isinstance(body, str):
            return False
        if (self.edit_title, self.edit_body) != self.edit_original or (title, body) == self.edit_original:
            return False
        self.edit_original = (title, body)
        self._hold_edit_text(title, body)
        return True

    def edit_reset_text(self):
        """`처음 상태로` — 읽은 그대로의 (제목, 본문)으로 되돌린다(셸이 칸을 바꾼다). 고치는 중이 아니거나 저장 중이면 None."""
        if self.edit_mode != "editing" or self.edit_original is None or self.pending_edit():
            return None
        self._hold_edit_text(*self.edit_original)
        self.edit_message, self.edit_confirm = "", None
        return self.edit_original

    def _pages_lang(self):
        """분량 줄이 쓸 Pages 언어 — 이 앱을 연 동안 이 글의 검토 값에서 고른 언어(기억해 둔 값), 없으면 한국어."""
        lang = (self.pages_raw.get(self.edit_id or self.open_id) or {}).get("lang")
        return lang if lang in LANGS else "ko"

    def edit_view(self):
        """편집 카드의 뷰모델(없으면 None) — 읽는 중이면 자리 표시, 고치는 중이면 칸에 채울 제목·본문(글 그대로)·분량 줄·상태·단추. 분량은 공급자의 `measure_body`(서비스의 계산)가 잰다."""
        if not self.edit_mode:
            return None
        base = {"mode": self.edit_mode, "title": T["post_edit_title"], "a11y": T["post_edit_a11y"], "focus": self.edit_focus}
        if self.edit_mode == "reading":
            return {**base, "loading": {"text": T["post_edit_reading"], "a11y": T["post_edit_reading_a11y"]}, "cancel": {"text": T["post_edit_cancel"], "a11y": T["post_edit_cancel_a11y"], "enabled": True}}
        saving = self.pending_edit()
        measure = self.provider.measure_body(self.edit_body)          # 순수 계산(글자만 센다) — 화면 스레드 규칙의 유일한 예외(`test_ui_thread_rules.PURE_PROVIDER_CALLS`)
        amount = rules.amount_line(measure, self.platform, self._pages_lang())
        dirty = self.edit_dirty
        empty = not (self.edit_title.strip() and self.edit_body.strip())
        why = "post_edit_why_restoring" if self.restoring() else "post_edit_why_busy" if (self.busy and not saving) else "post_edit_why_clean" if not dirty else "post_edit_why_empty" if empty else "post_edit_why_long" if measure.chars is None else ""
        return {**base, "intro": T["post_edit_intro"], "title_label": T["post_edit_title_label"], "title_a11y": T["post_edit_title_a11y"], "title_hint": T["post_edit_title_hint"], "title_max": MAX_TITLE,
                "body_label": T["post_edit_body_label"], "body_a11y": T["post_edit_body_a11y"], "body_hint": T["post_edit_body_hint"], "title_value": self.edit_title, "body_value": self.edit_body,
                "amount": dict(amount, a11y=T["post_edit_amount_a11y"], note=T["post_edit_amount_for"].format(name=rules.platform_text(self.platform))), "dirty": dirty,
                "state_text": T["post_edit_state_dirty"] if dirty else T["post_edit_state_clean"], "message": self.edit_message, "saving": T["post_edit_saving"] if saving else "", "readonly": bool(saving),
                "save": {"text": T["post_edit_save"], "a11y": T["post_edit_save_a11y"], "enabled": not why and not saving, "why": T[why] if why and why != "post_edit_why_clean" else "", "primary": True},
                "cancel": {"text": T["post_edit_cancel"], "a11y": T["post_edit_cancel_a11y"], "enabled": not saving},
                "reset": {"text": T["post_edit_reset"], "a11y": T["post_edit_reset_a11y"], "enabled": dirty and not saving}}

    def edit_save_dialog(self):
        """저장 전 확인창의 글 — **저장하면 '글 만듦' 으로 돌아가는 플랫폼이 있을 때만** 있고(없으면 None — 물을 것이 없다), 이 확인창을 보였다는 표시를 남긴다(이 표시가 없으면 그 경우의 저장은 시작하지 않는다)."""
        if self.edit_mode != "editing" or self.detail is None:
            return None
        resets = rules.edit_state(self.detail)["resets"]
        if not resets:
            return None
        self.edit_confirm = (self.edit_id, self.edit_revision)
        approved = any(status in rules.APPROVAL_STATES for _key, status in resets)
        return {"title": T["post_edit_save_title_approved" if approved else "post_edit_save_title_review"],
                "body": T["post_edit_save_body"].format(lines="\n".join(rules.status_lines(resets)), before=self.edit_revision, after=self.edit_revision + 1), "ok": T["post_edit_save_ok"], "cancel": T["post_edit_save_cancel"]}

    def discard_edit_confirm(self):
        self.edit_confirm = None

    @blocked_while_restoring
    def start_edit_save(self, title, body, **callbacks):
        """`저장`(Ctrl+S) — 칸의 글을 이때 한 번 받아 서비스가 고쳐 저장한다 → `(상태, 내용)`: `("busy", None)` 저장이 끝나지 않았다(`edit_save_unfinished` — 도는 중이거나 일감은 끝났지만 결과를 아직 못 받은 틈) · `("state", None)` 고치는 중이 아니다 · `("unchanged", None)` 고친 곳이 없다 · `("invalid", None)` 제목이나 본문이 비었다 ·
        `("unconfirmed", None)` 돌아가는 플랫폼이 있는데 확인창을 보이지 않았다 · `("started", 작업)`. 어느 경우에도 칸의 글은 그대로다.
        **본문을 바꾸는 쓰기라 쓰기 세대 번호를 시작에서도 올린다**(NAV, D-1054 ⑩ — 끝날 때 한 번 더는 `apply_write_*`): 실제로 시작한 때만이고 위의 거절된 시작에는 오르지 않는다."""
        if self.edit_mode != "editing" or self.detail is None or self.open_id != self.edit_id:
            return "state", None
        if self.edit_save_unfinished():                      # 도는 중이거나 일감은 끝났지만 결과를 아직 못 받은 틈 — 둘째 저장을 시작하지 않는다(S3-1)
            return "busy", None
        self._hold_edit_text(title, body)
        if not self.edit_dirty:
            return "unchanged", None
        if not (self.edit_title.strip() and self.edit_body.strip()):
            self.edit_message = T["post_edit_why_empty"]
            return "invalid", None
        if rules.edit_state(self.detail)["resets"] and self.edit_confirm != (self.edit_id, self.edit_revision):
            return "unconfirmed", None
        self.edit_confirm, self.edit_message, self.edit_ask = None, "", False
        request = EditRequest(self.edit_id, self.edit_revision, self.edit_title, self.edit_body)
        status, job = self._start("edit", {"id": self.edit_id, "revision": self.edit_revision, "platform": self.platform}, lambda progress, cancelled: self.provider.edit_post(request, progress, cancelled), callbacks)
        if status == "started":
            self.epoch += 1                                  # 글 보관함의 본문을 바꾸는 쓰기는 시작과 끝에 번호를 올린다(NAV, D-1054 ⑩) — 실제로 시작된 때만(거절된 시작에는 올리지 않는다). 시작 전에 따로 둔 검토 결과·시작 전에 읽기 시작한 목록·글은 저장이 도는 동안과 끝난 뒤에도 낡은 것이다
        return status, job

    def request_cancel_edit(self):
        """`취소`·Esc·`목록으로` — `"none"`(고치는 중이 아니다) · `"busy"`(저장 중이라 지금은 그만둘 수 없다) · `"ask"`(고친 곳이 있어 세 갈래 확인창이 먼저다) · `"closed"`(고친 곳이 없어 바로 그만두었다)."""
        if not self.edit_mode:
            return "none"
        if self.pending_edit():
            return "busy"
        if self.edit_dirty:
            self.edit_ask = True
            return "ask"
        self.edit_reset()
        return "closed"

    def edit_leave_dialog(self, kind="cancel"):
        """고친 곳이 저장되지 않았을 때의 세 갈래 확인창 글(없으면 None) — `save` 저장(처음 포커스) · `discard` 저장 안 하고 나가기(닫기) · `stay` 계속 고치기(Esc). `kind`: `cancel`(취소·Esc·목록으로) · `leave`(다른 화면으로) · `close`(앱 닫기).
        저장하면 '글 만듦' 으로 돌아가는 플랫폼이 있으면 이 글에 그 결과도 적는다(그래서 `저장` 은 확인창을 한 번 더 띄우지 않는다)."""
        if not self.edit_dirty:
            return None
        self.edit_ask = True
        resets = rules.edit_state(self.detail)["resets"] if self.detail is not None else ()
        body = T["post_edit_leave_body"] + (T["post_edit_leave_effect"].format(lines=" · ".join(rules.status_lines(resets))) if resets else "")
        discard = T["post_edit_choice_close" if kind == "close" else "post_edit_choice_leave"]
        return {"title": T["post_edit_leave_title"], "body": body, "ok": T["post_edit_choice_save"], "cancel": T["post_edit_choice_stay"],
                "choices": [{"key": "save", "text": T["post_edit_choice_save"], "kind": "primary"}, {"key": "discard", "text": discard, "kind": "danger"}, {"key": "stay", "text": T["post_edit_choice_stay"], "kind": "secondary"}],
                "first": "save", "after": kind, "posts_edit": True}

    def discard_edit_leave(self):
        """세 갈래 확인창을 `계속 고치기`·Esc 로 닫았다 — 확인창을 보였다는 표시만 거둔다(고친 글은 그대로)."""
        self.edit_ask = False

    def edit_discard(self):
        """`저장 안 하고 나가기`(닫기) — 고친 글을 버린다."""
        self.edit_reset()

    def open_copy(self):
        """`복제해서 새 글로 가져오기` — 가져오기 대화를 연다(원래 글은 그대로라는 안내 한 줄과 함께) → 열었으면 True."""
        if not self.open_import():
            return False
        self.import_note = T["post_copy_new_note"]
        return True

    def _edit_done_text(self, result):
        if result is None or not result.changed:
            return T["post_edit_done_same"]
        text = T["post_edit_done"].format(before=result.before, after=result.after)
        if any(status in rules.APPROVAL_STATES for _key, status in result.reset):
            return text + T["post_edit_done_approved"]
        return text + T["post_edit_done_review"] if result.reset else text

    def apply_write_ok(self, outcome):
        """쓰기가 끝났다 — 새 모습을 받는다 → 셸이 할 일(`{"reload_list": 참}` — 목록의 상태 글이 바뀌었다)."""
        work, self.pending = self.pending or {"kind": ""}, None
        self.epoch += 1                                      # 이제 이 쓰기 전에 시작한 읽기는 낡은 것이다
        detail = outcome.detail
        if outcome.kind == "same":                           # 초안 화면에서 보낸 글과 제목·본문이 같은 글이 이미 있다 — 새 글은 만들지 않았다. 대화에 확인 줄(`그 글 열기`·`그래도 새 글로 가져오기`)을 띄운다(BRIDGE, D-1070)
            self.import_same, self.import_message, self.import_note = outcome.same, "", ""
            return {}
        if outcome.kind == "imported":
            self.close_import()
            self.open_id, self.detail, self.detail_state, self.detail_failure = detail.project_id, detail, "normal", None
            self.platform, self.review, self.approve_asked = PAGES, None, None
            practice = work["kind"] == "practice"            # 연습용 글(BRIDGE) — 만든 번호를 기억해 다음 번호가 겹치지 않게 하고, 알림만 다르다(상세는 가져오기와 같이 곧바로 열린다)
            if practice:
                self.practice_seen = max(self.practice_seen, int(work.get("n") or 0))
            self.notice = ("ok", T["post_practice_done" if practice else "post_im_done"].format(title=rules.shown(detail.title, 60) or T["post_untitled"]))
            return {"reload_list": True}
        if detail is not None and detail.project_id == self.open_id:
            self.detail, self.detail_state = detail, "normal"
        if outcome.kind == "reviewed":
            self.close_pages()
            if self.open_id is not None and getattr(outcome.review, "project_id", None) == self.open_id:
                self.review = outcome.review
                self.notice = ("ok", T["post_done_review"])
            else:                                            # 보던 글을 떠난 사이 검사가 끝났다(메뉴를 떠남·목록으로 옴·다른 글을 엶) — 결과를 보일 글 상세가 없다: 받아 두지 않고(어느 화면에도 안 붙은 결과가 남지 않게) 그대로 알린다(NAV, 검증 S F1·F2)
                self.notice = ("info", T["navroot_review_away"])
        elif outcome.kind == "approved":
            self.notice = ("ok", T["post_done_approved_similarity"] if work.get("similarity") else T["post_done_approved_open"] if _publish_open(work.get("platform")) else T["post_done_approved"])
        elif outcome.kind == "revoked":
            self.notice = ("ok", T["post_done_revoked"])
        elif outcome.kind == "copied":
            self.notice = ("ok", T["post_done_copied"])
        elif outcome.kind == "uncopied":
            self.notice = ("ok", T["post_done_uncopied"])
        elif outcome.kind == "recorded":
            self.close_record()
            self.notice = ("ok", T["post_done_recorded"])
        elif outcome.kind == "edited":
            self.edit_reset()                                # 고친 글을 저장했다 — 편집 모드를 끝내고 상세로 돌아간다
            self.review, self.approve_asked = None, None     # 승인 쪽 상태를 버린다 — 서비스가 승인·검토를 풀었으니 옛 검토 결과로 승인할 수 없다(승인을 우회하는 길이 없다)
            self.close_pages()
            self.notice = ("ok", self._edit_done_text(outcome.edit))
        return {"reload_list": True}

    def apply_write_failed(self, failure):
        """쓰기가 실패했다 — 입력은 그대로다. 글이 바뀌었거나 사라졌거나 상태가 달라졌으면 `{"reload": 참}` 을 돌려줘 화면이 최신 상태를 다시 읽게 한다. 문장은 종류별로 정해진 쉬운 말뿐이다."""
        work, self.pending = self.pending or {"kind": ""}, None
        self.epoch += 1                                      # 실패해도 쓰기가 끝났다 — 그 전에 시작한 읽기 말고 지금부터 읽은 것만 믿는다
        kind = getattr(failure, "kind", "other")
        text = _failure_text(failure) if failure is not None else T["post_fail_other"]
        if work["kind"] == "import":
            self.import_message = text
            return {}
        if work["kind"] == "edit" and self.edit_mode == "editing":
            if kind == "notfound":                           # 고치던 글이 그 사이 사라졌다 — 글을 닫고 목록을 다시 읽는다
                self.close_post(force=True)
                self.notice = ("error", text)
                return {"reload_list": True}
            self.edit_message = text                         # 고친 글은 칸에 그대로 두고 이유만 편집 카드 안에 보인다. 글이 바뀌었거나(STALE)·밖으로 나갔으면(STATUS) 최신 모습을 다시 읽는다
            return {"reload": True} if kind in ("stale", "state") else {}
        if work["kind"] == "review" and self.pages_open and kind in KEPT_OPEN_KINDS:
            self.pages_message = text                        # Pages 값 대화는 열어 둔 채 이유만 보인다 — 값은 칸에 그대로다(키 모양이 든 값은 컨트롤러가 기억하지 않는다)
            return {}
        if work["kind"] == "record" and self.record_open and kind in RECORD_KEPT_KINDS:
            self.record_message = text                       # 발행 주소 대화도 열어 둔 채 이유만 보인다 — 칸의 글은 그대로다(글 흐름 1b, D-645)
            return {}
        self.close_pages()
        self.close_record()
        self.notice = ("error", text)
        if kind in RELOAD_KINDS:
            self.review = None
            return {"reload": True}
        if work["kind"] == "approve" and kind in ("gate", "similarity"):
            self.review = None                               # 서비스가 승인 순간에 다시 검사해 거절했다 — 옛 검토 결과는 더 믿지 않는다(다시 검토해야 승인할 수 있다)
        return {}

    def apply_write_unexpected(self, error):
        was_edit = (self.pending or {}).get("kind") == "edit"
        self.pending = None
        self.epoch += 1
        self.close_pages()
        self.close_record()
        if was_edit and self.edit_mode == "editing":         # 글 고치기 저장 중 예상하지 못한 일이 났다 — 고친 글은 칸에 그대로 두고 이유만 카드 안에 보인다
            self.edit_message = T["post_fail_other"]
            return
        self.notice = ("error", T["post_fail_other"])

    # ---- 뷰모델 ----
    def _row_view(self, row, opened=None):
        meta = T["post_row_meta"].format(revision=row.revision, when=rules.when_text(row.updated_at) or "-")
        title = rules.shown(row.title, rules.TITLE_SHOWN) or T["post_untitled"]
        if row.error:
            return {"id": row.project_id, "title": T["post_row_unreadable"], "meta": "", "status_lines": [], "next_line": "", "unreadable": True, "a11y": T["post_row_unreadable"],
                    "open": None, "focus_key": f"post:row:{row.project_id}"}
        lines = [T["post_platform_line"].format(name=rules.platform_text(key), status=rules.status_text(status)) for key, status in row.statuses if status != st.NOT_STARTED]
        lines = lines or [T["post_row_none"]]
        next_line = flow_rules.row_phrase(row.statuses, opened)                           # 상태 줄 옆의 '다음 할 일: …' 한 구절(표 `flow_rules.ROWS` 에서 — 칩이 있는 플랫폼의 상태만 세고, 스위치가 닫힌 일은 '꺼짐' 이라고 말한다)
        return {"id": row.project_id, "title": title, "meta": meta, "status_lines": lines, "next_line": next_line, "unreadable": False,
                "a11y": T["post_row_open_a11y"].format(title=title, meta=meta + ". " + " · ".join(lines) + (". " + next_line if next_line else "")),
                "open": {"text": T["post_row_open"], "a11y": T["post_row_open_a11y"].format(title=title, meta=meta)}, "focus_key": f"post:row:{row.project_id}"}

    def _list_view(self):
        rows = list(self.data.rows) if self.data is not None else []
        shown_rows = rows[:self.limit]
        opened = read_open_state()                                                         # 줄마다 읽지 않고 한 번 — 같은 순간의 열림으로 모든 줄을 만든다
        return {"count": T["post_count"].format(n=len(rows)) if rows else "", "rows": [self._row_view(row, opened) for row in shown_rows], "a11y": T["post_list_a11y"],
                "more": {"text": T["post_more"], "a11y": T["post_more_a11y"]} if len(rows) > len(shown_rows) else None,
                "empty": {"title": T["post_empty_title"], "desc": T["post_empty_desc"], "button": T["post_import"]}}

    @staticmethod
    def _section(key, title, badge, lines=(), details=(), fix=None):
        tone, text_key = BADGE[badge]
        return {"key": key, "title": title, "badge": {"tone": tone, "text": T[text_key]}, "lines": [rules.shown(line, 600) for line in lines], "details": [rules.shown(line, 400) for line in details],
                "a11y": T["post_section_a11y"].format(title=title, badge=T[text_key]), "fix": fix}

    def _fix_action(self, length=False):
        """막힘 줄 아래의 `이 글 고치기` — 글을 고쳐야 풀리는 막힘이고 이 글을 고칠 수 있을 때만(올라간 글은 문장이 `복제해서 새 글로 가져오기` 를 가리킨다). 분량 때문이면 편집기의 끝으로 바로 간다."""
        detail = self.detail
        if detail is None or self.edit_mode or not rules.edit_state(detail)["allowed"]:
            return None
        return {"text": T["post_edit_fix"], "a11y": T["post_edit_fix_a11y"], "focus": "body_end" if length else "body_start", "enabled": not self.busy}

    def _sections(self, review):
        sections = []
        fix = rules.fix_key(self.detail) if self.detail is not None else "post_fix_edit"       # 걸린 글의 안내 끝 — 고칠 수 있는 글은 '이 글 고치기', 올라간 글은 '복제해서 새 글로 가져오기'
        needs = rules.needs_text_fix(review)
        if review.platform == PAGES:
            if review.gate_ok:
                sections.append(self._section("gates", T["post_sec_gates"], "pass", [T["post_gate_pass"]], review.gate_details if review.gate_details else ()))
            else:
                lines = [T["post_gate_blocked"].format(n=len(review.gate_codes))] + [rules.gate_sentence_fixed(code, fix) for code in review.gate_codes]
                sections.append(self._section("gates", T["post_sec_gates"], "block", lines, review.gate_details, self._fix_action(needs["length"]) if needs["gates"] else None))
        if review.warnings:
            sections.append(self._section("warnings", T["post_naver_warnings"] if review.platform in NAVER_PLATFORMS else T["post_gate_warn"], "info", review.warnings))
        health = review.health
        if health is not None:
            first = T[HEALTH_TEXT.get(health.stage, "post_health_general")]
            lines = [rules.with_fix(first, fix) if health.stage == "stop" else first]
            if health.places:
                lines += [T["post_health_places"] + ": " + place for place in health.places]
            sections.append(self._section("health", T["post_sec_health"], HEALTH_BADGE.get(health.stage, "check"), lines, fix=self._fix_action() if needs["health"] else None))
        if review.spots:
            where = ", ".join(f"{name} {line}번째 줄" for name, line, _kind in review.spots[:3]) + (f" 외 {len(review.spots) - 3}건" if len(review.spots) > 3 else "")
            kinds = "·".join(dict.fromkeys(kind for _name, _line, kind in review.spots))
            sections.append(self._section("secret", T["post_sec_secret"], "block", [rules.with_fix(T["post_secret_found"].format(where=where, kinds=kinds), fix)], fix=self._fix_action() if needs["secret"] else None))
        else:
            sections.append(self._section("secret", T["post_sec_secret"], "pass", [T["post_secret_none"]]))
        if review.platform in NAVER_PLATFORMS:
            info = review.similarity
            if info is None:
                sections.append(self._section("naver", T["post_sec_naver"], "info", [T["post_naver_similarity_none"]]))
            else:
                percent = f"{round(info.overall * 100)}"
                lines = [T[SIMILARITY_TEXT.get(info.level, "post_naver_similarity_warn")].format(percent=percent)] + list(info.reasons)
                sections.append(self._section("naver", T["post_sec_naver"], SIMILARITY_BADGE.get(info.level, "check"), lines))
        if review.summary:
            sections.append(self._section("summary", T["post_sec_summary"], "info", review.summary))
        guide = PLATFORM_GUIDE["pages" if review.platform == PAGES else "naver"]
        sections.append(self._section("guide", T["pho_platform_title"], "info", [T[key] for key in guide]))
        return sections

    def _result_view(self, detail, state):
        review = self.review
        mine = review is not None and review.project_id == detail.project_id and review.platform == self.platform
        running = self.pending is not None and self.pending.get("kind") == "review" and self.pending.get("platform") == self.platform and self.busy
        if running:
            return {"state": "running", "text": T["post_res_running"], "sections": [], "title": T["post_res_title"], "a11y": T["post_res_a11y"]}
        if not mine:
            lost = state.status == st.REVIEW_REQUIRED
            first = state.status in (st.NOT_STARTED, st.DRAFT_GENERATED)                                # 첫 검토만 단추 글이 '검토 시작' 이다 — 그 뒤로는 '다시 검토'(안내가 실제 단추 글과 같게)
            later = state.status not in rules.REVIEWABLE                                                # 검토 단추가 없는 상태(올림·병합·공개·복사함·직접 발행함·옛 기록) — 없는 단추를 부르지 않는 문장(FLOW: 화면에 없는 '다시 검토' 를 누르라고 하던 틈)
            return {"state": "lost" if lost else "none", "text": T["post_res_lost"] if lost else T["post_res_none"] if first else T["flow_res_none_later"] if later else T["flow_res_none_again"], "sections": [], "title": T["post_res_title"], "a11y": T["post_res_a11y"]}
        stale = review.revision != detail.revision
        return {"state": "stale" if stale else "ready", "text": T["post_res_stale"] if stale else T["post_res_for"].format(name=rules.platform_text(self.platform), revision=review.revision),
                "sections": [] if stale else self._sections(review), "title": T["post_res_title"], "a11y": T["post_res_a11y"]}

    def _panel_view(self, detail):
        platform = self.platform
        state = detail.platform(platform)
        name = rules.platform_text(platform)
        profile_missing = platform in NAVER_PLATFORMS and platform not in self.profiles()
        status = state.status if state is not None else st.NOT_STARTED
        reviewable = status in rules.REVIEWABLE
        revokable = status in rules.APPROVED_NOW
        restoring, busy = self.restoring(), self.busy
        can_approve, why = self.approval()
        again = status != st.NOT_STARTED and status != st.DRAFT_GENERATED
        review_enabled = reviewable and not busy and not restoring          # 등록 안 된 네이버 블로그도 기본값으로 검토할 수 있다(profile_missing 은 안내만)
        approve_visible = status == st.REVIEW_REQUIRED
        primary = "approve" if (approve_visible and can_approve) else "review" if (reviewable and review_enabled and not revokable) else ""
        approve_why = "" if can_approve else T[why] if (approve_visible and why) else ""
        naver = platform in NAVER_PLATFORMS
        review = self.review
        mine = review is not None and review.project_id == detail.project_id and review.platform == platform and review.revision == detail.revision
        similarity_visible = naver and approve_visible and mine and rules.review_blocks(review) == ("similarity",)          # 막힘이 유사도 하나뿐일 때만 보조 단추가 보인다(D-646)
        similarity_ok, similarity_why = self.similarity_approval()
        after = flow_rules.after_text(flow_rules.family_of(platform), status, read_open_state()) if state is not None else ""     # 상태마다 그 상태에서 참인 문장(표 `flow_rules._AFTER` — 낡은 '다음 단계에서 열려요' 한 문장을 대신한다)
        return {
            "platform": platform, "name": name, "status": status, "status_line": T["post_status_line"].format(status=rules.status_text(status)),
            "profile_missing": T["post_naver_profile_missing"] if profile_missing else "",
            "review": {"visible": reviewable, "enabled": review_enabled, "text": T["post_review_again"] if again else T["post_review_start"],
                       "a11y": (T["post_review_again_a11y"] if again else T["post_review_start_a11y"]).format(name=name), "note": T["post_review_again_note"] if revokable else "", "primary": primary == "review"},
            "approve": {"visible": approve_visible, "enabled": can_approve, "text": T["post_approve"], "a11y": T["post_approve_a11y"].format(name=name), "why": approve_why, "primary": primary == "approve"},
            "revoke": {"visible": revokable, "enabled": revokable and not busy and not restoring, "text": T["post_revoke"], "a11y": T["post_revoke_a11y"].format(name=name)},
            "approve_similarity": {"visible": similarity_visible, "enabled": similarity_visible and similarity_ok, "text": T["post_sim_button"], "a11y": T["post_sim_button_a11y"].format(name=name),
                                   "why": "" if similarity_ok or not similarity_visible else T[similarity_why] if similarity_why else "", "note": T["post_sim_note"] if similarity_visible else ""},
            "package": self._package_view(state, name) if naver else None,
            "after": after,
            "result": self._result_view(detail, state if state is not None else None) if state is not None else None,
        }

    def _package_view(self, state, name):
        """복사용 패키지 카드(글 흐름 1b, D-643) — 네이버 블로그 하나의 복사 준비됨·복사함에서는 패키지 요약과 복사 단추 넷·상태 단추, 직접 발행함에서는 기록한 주소. 다른 상태에서는 None.
        글은 모두 가린 뒤에 줄인다. 복사 단추는 눌러도 상태가 바뀌지 않고 상태 단추(`복사했어요`·`발행 주소 기록`·`복사 표시 취소`)가 사람이 눌러야 하는 단계다."""
        if state is None:
            return None
        busy, restoring = self.busy, self.restoring()
        if state.status == st.PUBLISHED_MANUAL:
            url, when = rules.shown(state.published_url, 300), rules.when_text(state.published_at)
            lines = ([T["post_published_url"].format(url=url)] if url else []) + ([T["post_published_when"].format(when=when)] if when else [])
            blocked = bool(state.published_url) and rules.copy_blocked(state.published_url)
            return {"mode": "published", "title": T["post_published_title"], "a11y": T["post_pkg_a11y"].format(name=name), "lines": lines, "copies": [],
                    "copy_url": {"visible": bool(state.published_url), "enabled": bool(state.published_url) and not blocked, "text": T["post_published_copy"], "a11y": T["post_published_copy_a11y"].format(name=name), "focus_key": "post:copy:url"},
                    "copied": None, "uncopy": None, "record": None, "checklist": [], "warnings": [], "reread": None}
        if state.status not in rules.COPYABLE:
            return None
        package = self.package()
        if package is None:
            return {"mode": "missing", "title": T["post_pkg_title"], "a11y": T["post_pkg_a11y"].format(name=name), "lines": [T["post_pkg_missing"]], "copies": [], "copy_url": None, "copied": None, "uncopy": None, "record": None,
                    "checklist": [], "warnings": [], "reread": {"text": T["post_retry"], "a11y": T["post_pkg_reread_a11y"].format(name=name)}}
        lines = [T["post_pkg_line_title"].format(title=rules.shown(package.title, 120)), T["post_pkg_line_size"].format(chars=f"{package.chars:,}", paragraphs=package.paragraphs, images=package.images),
                 T["post_pkg_line_tags"].format(tags=rules.shown(package.tags, 200) or "-")]
        if package.category:
            lines.append(T["post_pkg_line_category"].format(category=rules.shown(package.category, 80)))
        copies = [{"kind": kind, "text": T[COPY_TEXT[kind][0]], "a11y": T[COPY_TEXT[kind][1]].format(name=name), "enabled": kind not in package.blocked, "focus_key": "post:copy:" + kind} for kind in COPY_KINDS]
        ready, copied = state.status == st.READY_TO_COPY, state.status == st.COPY_COMPLETED
        free = not busy and not restoring
        return {"mode": "copied" if copied else "ready", "title": T["post_pkg_title"], "sub": T["post_pkg_sub"], "a11y": T["post_pkg_a11y"].format(name=name), "lines": lines, "copies": copies, "copy_url": None,
                "blocked": T["post_pkg_copy_blocked"] if package.blocked else "",
                "copied": {"visible": ready, "enabled": ready and free, "text": T["post_copied"], "a11y": T["post_copied_a11y"].format(name=name), "note": T["post_copied_note"], "primary": True},
                "uncopy": {"visible": copied, "enabled": copied and free, "text": T["post_uncopy"], "a11y": T["post_uncopy_a11y"].format(name=name)},
                "record": {"visible": copied, "enabled": copied and free, "text": T["post_record"], "a11y": T["post_record_a11y"].format(name=name), "note": T["post_record_note"], "primary": True},
                "checklist": [rules.shown(item, 300) for item in package.checklist], "warnings": [rules.shown(item, 300) for item in package.warnings], "reread": None}

    def _detail_view(self, diag):
        if self.detail_state == "loading":
            return {"state": "loading", "loading": {"text": T["post_detail_loading"], "a11y": T["post_detail_loading_a11y"]}, "back": self._back()}
        if self.detail_state == "error" or self.detail is None:
            return {"state": "error", "back": self._back(), "error": {"title": T["post_detail_error_title"], "desc": getattr(self.detail_failure, "user_message", "") or T["post_fail_read"], "button": T["post_retry"], "diag": diag}}
        detail = self.detail
        preview = detail.preview
        blocks = [{"kind": block.kind, "label": T[rules.KIND_LABEL.get(block.kind, "post_block_paragraph")], "text": block.text} for block in (preview.blocks if preview is not None else ())]
        chips = []
        for key in PLATFORMS:
            state = detail.platform(key)
            name, status = rules.platform_text(key), rules.status_text(state.status if state is not None else st.NOT_STARTED)
            chips.append({"key": key, "name": name, "text": T["post_chip"].format(name=name, status=status), "a11y": T["post_chip_a11y"].format(name=name, status=status), "selected": key == self.platform})
        return {
            "state": "normal", "back": self._back(), "title": rules.shown(detail.title, rules.TITLE_SHOWN) or T["post_untitled"],
            "meta": T["post_detail_meta"].format(revision=detail.revision, created=rules.when_text(detail.created_at) or "-", updated=rules.when_text(detail.updated_at) or "-"),
            "preview": {"title": T["post_preview_title"], "note": T["post_preview_note"], "a11y": T["post_preview_a11y"], "blocks": blocks, "empty": T["post_preview_empty"] if not blocks else "",
                        "info": T["post_preview_info"].format(chars=f"{preview.chars:,}", blocks=preview.total, images=preview.images, refs=preview.refs) if preview is not None else "",
                        "cut": T["post_preview_cut"].format(total=preview.total, shown=preview.shown) if preview is not None and preview.cut else ""},
            "review": {"title": T["post_review_title"], "sub": T["post_review_sub"], "pick_a11y": T["post_platform_pick_a11y"], "chips": chips, "panel": self._panel_view(detail),
                       "editing": {"note": T["post_edit_review_wait"]} if self.edit_mode else None},
            "edit_row": self._edit_row(detail), "editor": self.edit_view(),
        }

    def _edit_row(self, detail):
        """글 상세 제목 줄의 단추 — 고칠 수 있는 글에는 `글 고치기`(고치는 동안은 숨는다), 이미 밖으로 나간 글에는 `글 고치기` 대신 `복제해서 새 글로 가져오기` 와 이유 한 줄. 눌러도 되는지(`enabled`)는 다른 일이 도는 중인지로 정한다."""
        state = rules.edit_state(detail)
        locked = not state["allowed"]
        free = not self.busy
        return {"edit": {"visible": state["allowed"] and not self.edit_mode, "enabled": free, "text": T["post_edit_open"], "a11y": T["post_edit_open_a11y"], "why": "" if free else T["post_busy"]},
                "copy": {"visible": locked and not self.edit_mode, "enabled": free, "text": T["post_copy_new"], "a11y": T["post_copy_new_a11y"], "why": "" if free else T["post_busy"]},
                "note": T["post_edit_locked"].format(names=rules.status_names(state["locked"])) if locked else ""}

    @staticmethod
    def _back():
        return {"text": T["post_back"], "a11y": T["post_back_a11y"]}

    def import_view(self, title_chars=0, body_chars=0, title=""):
        """가져오기 대화의 뷰모델 — 칸의 글자 수만 받는다(글은 쥐지 않는다). `title` 은 같은 제목의 글이 이미 있는지만 보는 데 쓰고 어디에도 담지 않는다."""
        busy = self.busy or self.reading_file
        ready = title_chars > 0 and body_chars > 0 and not busy
        working = T["post_im_importing"] if self.busy else T["post_im_reading"] if self.reading_file else ""
        return {"title": T["post_im_title"], "intro": T["post_im_intro"], "a11y": T["post_im_a11y"], "kind": self.import_kind, "kind_label": T["post_im_kind"], "kind_a11y": T["post_im_kind_a11y"],
                "kinds": [{"key": key, "text": T["post_im_kind_" + key], "selected": key == self.import_kind} for key in KINDS], "kind_note": T["post_im_html_note"] if self.import_kind == "html" else "",
                "title_label": T["post_im_title_label"], "title_hint": T["post_im_title_hint"], "body_label": T["post_im_body_label"], "body_hint": T["post_im_body_hint"],
                "count": T["post_im_chars"].format(n=f"{body_chars:,}"), "count_a11y": T["post_im_chars_a11y"].format(n=f"{body_chars:,}"),
                "pick": {"text": T["post_im_pick"], "a11y": T["post_im_pick_a11y"], "visible": self.import_kind == "markdown", "enabled": not busy},
                "start": {"text": T["post_im_start"], "a11y": T["post_im_start_a11y"], "enabled": ready and self.import_same is None}, "cancel": {"text": T["post_im_cancel"], "a11y": T["post_im_cancel_a11y"], "enabled": not self.busy},
                "state": T["post_im_state_dirty"] if self.import_dirty and not working else "", "working": working, "message": self.import_message, "note": self.import_note,
                "same_title": "" if self.import_same is not None else rules.same_title_note(title, self.data.rows if self.data is not None else ()), "same": self._same_view(busy),
                "discard": {"open": self.import_ask, "question": T["post_im_discard_q"], "yes": {"text": T["post_im_discard_yes"], "a11y": T["post_im_discard_yes_a11y"]},
                            "no": {"text": T["post_im_discard_no"], "a11y": T["post_im_discard_no_a11y"]}}}

    def _same_view(self, busy):
        """초안 화면에서 보낸 글과 제목·본문이 같은 글이 이미 있을 때 가져오기 대화 안에 붙는 확인 줄(없으면 None) — **안내 문장은 글 고치기(POSTEDIT)가 만든 같은 제목 안내(`rules.same_title_note`)를 그대로 쓰고**
        새 문구 표를 따로 두지 않는다. 더하는 것은 단추 둘(`그 글 열기` — 이미 있는 글의 상세로 · `그래도 새 글로 가져오기` — 일부러 하나 더)뿐이다. 버릴지 묻는 확인 줄이 떠 있는 동안에는 숨는다(확인 줄이 둘 겹치지 않게)."""
        found = self.import_same
        if found is None or self.import_ask:
            return None
        rows = list(self.data.rows) if self.data is not None else []
        if all(row.project_id != found.project_id for row in rows):
            rows.insert(0, found)                            # 목록이 아직 낡았다 — 방금 찾은 글을 더해서 안내가 비지 않게
        return {"note": rules.same_title_note(found.title, rows),
                "open": {"text": T["post_im_same_open"], "a11y": T["post_im_same_open_a11y"], "enabled": not busy},
                "again": {"text": T["post_im_same_again"], "a11y": T["post_im_same_again_a11y"], "enabled": not busy}}

    def _practice_ready(self, state):
        """`연습용 글 만들기` 를 누를 수 있나 — 목록을 읽은 뒤(번호를 세려면 목록이 있어야 한다)이고 다른 쓰기(결과를 아직 못 받은 틈 포함)·가져오기 대화·글 고치기가 없을 때."""
        return self.data is not None and state not in ("loading", "error") and not self.busy and self.pending is None and not self.import_open and not self.edit_mode

    def pages_view(self):
        """Pages 값 대화의 뷰모델 — 칸 글은 위젯이 쥐고 있고 여기서는 문장·문제·단추만 정한다.
        분야 칸 아래에는 GitHub Pages 블로그 프로필 분류 칩(`category_chips`)이 붙는다(UXREG-D1-5, D-1167) —
        칩을 누르면 칸에 그 이름이 들어가고, 칩에 없는 분야는 칸에 직접 적는다(직접 입력은 늘 남는다).
        분류를 못 읽었거나 적어 둔 분류가 없으면 칩이 없고 안내도 예시 문장으로 돌아간다. 대표 이미지 칸 아래에는
        이 글 본문에 있는 https 이미지 주소 칩(`image_chips`)이 붙는다(UXREG-D1-6, D-1168) — 본문 글에서 주소만 뽑고
        이미지를 내려받지 않으며, 후보가 없으면 칩 없이 직접 적는 칸만 남는다."""
        busy = self.busy
        chips = rules.pages_category_chips(self.data.pages_categories if self.data is not None else ())
        preview = self.detail.preview if self.detail is not None else None
        image_urls = rules.pages_image_urls([(None, url) for url in (getattr(preview, "image_urls", ()) or ())])
        image_labels = rules.pages_image_chips(image_urls)
        return {"title": T["post_pv_title"], "intro": T["post_pv_intro"], "a11y": T["post_pv_title"], "message": self.pages_message,
                "category_chips": [{"text": name, "a11y": T["post_pv_category_chip_a11y"].format(name=name)} for name in chips],
                "image_chips": [{"text": label, "value": url, "a11y": T["post_pv_image_chip_a11y"].format(n=index, name=label)}
                                for index, (label, url) in enumerate(zip(image_labels, image_urls), 1)],
                "fields": [{"name": "category", "label": T["post_pv_category"], "a11y": T["post_pv_category_a11y"],
                            "hint": T["post_pv_category_hint_chips"] if chips else T["post_pv_category_hint"]},
                           {"name": "image_url", "label": T["post_pv_image"], "a11y": T["post_pv_image_a11y"],
                            "hint": T["post_pv_image_hint_chips"] if image_urls else T["post_pv_image_hint"]},
                           {"name": "tags", "label": T["post_pv_tags"], "a11y": T["post_pv_tags_a11y"], "hint": T["post_pv_tags_hint"]},
                           {"name": "description", "label": T["post_pv_desc"], "a11y": T["post_pv_desc_a11y"], "hint": T["post_pv_desc_hint"]}],
                "lang": {"label": T["post_pv_lang"], "a11y": T["post_pv_lang_a11y"], "options": [{"key": "ko", "text": T["post_lang_ko"]}, {"key": "en", "text": T["post_lang_en"]}]},
                "problems": {name: T[key] for name, key in self.pages_problems.items()},
                "start": {"text": T["post_pv_start"], "a11y": T["post_pv_start_a11y"], "enabled": not busy}, "cancel": {"text": T["post_pv_cancel"], "a11y": T["post_pv_cancel_a11y"], "enabled": not busy},
                "working": T["post_res_running"] if busy else ""}

    def view(self, diag=""):
        """화면 뷰모델 — 머리·상태·안내·목록 또는 글 상세. 한 번 그리는 데 필요한 값이 모두 있다(Qt 화면은 이 값을 그리기만 한다)."""
        data, state = self.data, self.state
        sample = bool(data is not None and data.sample)
        banner = None
        if data is not None and state not in ("loading", "error"):
            if data.offline:
                banner = ("cloud_off", T["post_offline"])
            elif state == "partial":
                banner = ("alert", T["post_partial"].format(n=sum(1 for row in data.rows if row.error)))
        return {
            "title": T["post_title"], "sub": T["post_sub_open"] if _publish_open(self.platform) else T["post_sub"], "sample": sample, "sample_tag": T["sample_tag"], "sample_tip": T["post_sample_tip"], "state": state, "mode": "detail" if self.open_id is not None else "list", "busy": self.busy,
            "import": {"text": T["post_import"], "a11y": T["post_import_a11y"], "enabled": not self.busy and not self.import_open}, "reload": {"text": T["post_reload"], "a11y": T["post_reload_a11y"], "enabled": state != "loading" and not self.busy},
            "practice": {"text": T["post_practice"], "a11y": T["post_practice_a11y"], "tip": T["post_practice_tip"], "hint": T["post_practice_hint"], "enabled": self._practice_ready(state)},
            "banner": banner, "notice": {"level": self.notice[0], "text": self.notice[1]} if self.notice else None,
            "loading": {"text": T["post_loading"], "a11y": T["post_loading_a11y"]},
            "error": {"title": T["post_error_title"], "desc": T["post_error_desc"], "button": T["post_retry"], "diag": diag, "user": getattr(self.failure, "user_message", "") if self.failure else ""},
            "list": self._list_view(), "detail": self._detail_view(diag) if self.open_id is not None else None,
        }
