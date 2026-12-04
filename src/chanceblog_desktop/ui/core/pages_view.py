"""'GitHub 에 글 올리기'(Pages) 화면의 상태·동작·뷰모델 — 순수 파이썬(화면 도구를 모른다). Qt 화면은 `connection_view`·`area_view`·`band_view` 가 만든 딕셔너리를 그리기만 한다(UI1C-PAGES B1, 결정 D-920–D-929).

규칙(시험이 지킨다):
  · **읽기와 쓰기를 가른다**: 연결 정보를 읽고(`start_load` — 파일만 읽는다) 올릴 내용을 읽는(`start_plan` — 아무것도 쓰지 않는다) 것은 읽기이고, 폴더 연결·연결 끊기·올리기 권한 확인·올리기·병합했는지 확인·병합하지 않기로 했어요·공개 주소 확인·
    이 PC 의 기록만 되돌리기는 **사용자가 단추를 눌렀을 때만** 시작한다. 시작 때·주기·화면을 열 때 서비스를 부르지 않는다(이 파일에는 타이머가 없다).
  · **열린 스위치가 없으면 부르지 않는다**: 모든 시작 함수는 `open_state` 의 값을 먼저 본다 — 닫혀 있으면 공급자를 부르지 않고 `("off", None)` 이다(단추를 만들지도 않는다 — 서비스 관문은 둘째 방어).
  · **확인 없이 올라가는 길이 없다**: `publish_dialog`·`abandon_dialog`·`disconnect_dialog`·`legacy_dialog` 가 확인창의 글을 내면서 **보였다는 표식**(글 번호·판·가지 이름 글자)을 남긴다 — 표식이 없거나 다른 글의 것이면 시작하지 않고
    `("unconfirmed", None)` 이다. 표식은 한 번 쓰면 사라진다. 어댑터(`confirmed is True`)와 서비스(`require_confirmation`)가 둘째·셋째 겹이다.
  · **쓰기는 한 번에 하나**: 글 흐름과 **같은 작업 열쇠 `posts-write`** 를 쓴다 — 올리는 동안 같은 글의 승인 취소·두 번째 올리기가 시작되지 못한다. 복원이 도는 동안은 시작하지 않는다(`save_gate.py`).
  · **계획·결과는 구조 값으로만**: 확인창은 계획의 구조 필드와 고정 문장으로 만들고 서비스가 쓴 문장은 내지 않는다. 비교 링크·공개 주소는 글자로만 보이고 복사 단추만 있다 — 이 파일에는 링크를 여는 코드가 없다.
  · **취소로 끝난 일은 문장을 추측하지 않는다**: 공개 주소 확인의 `중단` 뒤에는 고정 문장만 말하고 글 상태를 반드시 다시 읽어 그린다(`apply_write_cancelled` → `reload`).
  · **낡은 읽기 결과는 받지 않는다**: 쓰기가 끝날 때마다 세대 번호(`epoch`)가 오른다.
글 제목·폴더·가지 이름·주소는 모두 가린 뒤에 줄여 보인다(`post_rules.shown`).
"""
from __future__ import annotations

from dataclasses import replace

from ...content import status as st
from . import pages_rules as pr
from . import post_rules as rules
from .open_state import read_open_state
from .pages import AbandonRequest, ConnectRequest, DeployRequest, DisconnectRequest, LegacyCancelRequest, MergeCheckRequest, PlanRequest, PublishRequest
from .posts_view import WRITE_KEY
from .save_gate import blocked_while_restoring
from .text import T

LOAD_KEY = "pages-load"                                      # 연결 정보를 읽는 작업의 이름(다른 화면의 읽기와 따로 돈다)
PLAN_KEY = "pages-plan"                                      # 올릴 내용(계획)을 읽는 작업의 이름
CONNECTION_VIEW_STATES = ("loading", "none", "connected", "invalid", "error")
WORKING_TEXT = {"connect": "pg_conn_loading", "access": "pg_access_working", "disconnect": "pg_conn_loading", "publish": "pg_pub_working", "merge_check": "pg_merge_working", "abandon": "flow_working_abandon",
                "legacy": "flow_working_legacy"}      # 쓰는 일 → 진행 줄 글(공개 확인은 진행 글을 따로 받는다) — 정리하는 일은 '병합했는지 읽는 중' 이 아니라 자기 글을 쓴다(FLOW)
CONN_KINDS = ("connect", "access", "disconnect")             # 연결 구역의 일(알림이 설정 카드에 보인다) — 나머지는 글 상세 구역의 일이다
PROBLEM_TEXT = {"repo": "pg_conn_bad_repo", "not_main": "pg_conn_bad_not_main", "settings": "pg_conn_bad_settings", "shape": "pg_conn_bad_shape", "config": "pg_conn_bad_config"}


def _stamped(item, epoch):
    """읽은 값에 세대 번호를 붙인다(값 객체는 바꿀 수 없어 새로 만든다) — 세대 번호 칸이 없는 값은 그대로 둔다."""
    return replace(item, epoch=epoch) if hasattr(item, "epoch") else item


def _failure_text(failure):
    from .app_state import clean_failure
    return clean_failure(failure).user_message


class PagesController:
    save_gate = None                                         # 복원이 도는 중이면 참을 돌려주는 함수 — `AppState` 가 이어 준다(복원 중에는 쓰기를 시작하지 않는다)
    write_started = None                                     # 글에 대한 쓰기(연결 동작이 아닌 것)를 시작할 때 부르는 함수 — `AppState` 의 진행 안내가 세 곳의 지난 알림을 거두게 이어 준다(FLOW, D-1080)
    notice_guard = None                                      # 구역 알림을 그리기 전에 부르는 함수 `(알림, Pages 상태) → 알림 또는 None` — 지금 상태에서 참이 아닌 문장을 거른다(FLOW)
    posts_changed = None                                     # 쓰기가 끝날 때 부르는 함수 — `AppState` 가 글 흐름 컨트롤러의 세대 번호를 올리게 이어 준다(쓰기 전에 시작한 글 읽기는 낡은 것이라 버린다)

    def __init__(self, provider, runner):
        self.provider, self.runner = provider, runner
        self.read_open = read_open_state                     # 열림 값을 읽는 함수(시험이 바꿔 끼운다) — 부를 때마다 읽는다
        # 연결
        self.connection = None
        self.conn_state = "unread"                           # unread · ready · error — 읽기 상태(처음 읽기 전에는 '읽는 중' 모습)
        self.conn_failure = None
        self.conn_notice = None                              # (수준, 글) — 마지막 연결 동작의 결과
        self.epoch = 0                                       # 이 컨트롤러 자신의 읽기 세대 번호 — 쓰기가 끝날 때마다 오른다(그 전에 시작한 Pages 읽기의 결과는 낡은 것이라 받지 않는다). 글 검토의 `posts.epoch`(이어서 보기가 견준다 — D-1054)와는 따로이고 그쪽은 `posts_changed` 가 올린다
        self.load_count = 0
        # 계획·결과(글 번호가 같을 때만 보인다)
        self.plan = None
        self.plan_for = None                                 # (글 번호, 쓰임) — 쓰임은 `publish`(올리기 확인창) 또는 `details`(자세히 보기)
        self.plan_state = "none"                             # none · loading · ready · error
        self.result = None                                   # 올린 직후 결과 카드 {"id", "branch", "link", "url"}
        self.notice = None                                   # (수준, 글, 글 번호) — 마지막 글 동작의 결과
        self.pending = None                                  # 돌고 있는 쓰기: {"kind", "id" …}
        self.progress_text = ""                              # 공개 주소 확인의 진행 줄 글
        self.stopping = False                                # `중단` 을 눌렀다
        # 확인창을 보였다는 표식
        self.publish_asked = None                            # (글 번호, 판, 가지 이름)
        self.abandon_asked = None                            # (글 번호, 판)
        self.legacy_asked = None                             # (글 번호, 판)
        self.disconnect_asked = False

    # ---- 열림·복원·쓰는 중 ----
    def opened(self):
        value = self.read_open()
        return {"pages_push": bool(value.pages_push), "pages_site": bool(value.pages_site)}

    @property
    def busy(self):
        return self.runner.running(WRITE_KEY)

    @property
    def reading(self):
        return self.runner.running(LOAD_KEY)

    @property
    def planning(self):
        return self.runner.running(PLAN_KEY)

    @property
    def cancellable_running(self):
        """지금 도는 일이 취소할 수 있는 일(공개 주소 확인)인가 — 앱을 닫을 때 취소 신호를 보낼지 가르는 값이다(나머지 쓰기에는 신호를 보내지 않는다: 끝난 일이 '취소' 로 바뀌지 않게)."""
        return bool(self.busy and self.pending is not None and self.pending.get("kind") == "deploy")

    def restoring(self):
        return self.save_gate is not None and bool(self.save_gate())

    def connected(self):
        return self.connection is not None and self.connection.connected

    def reading_now(self):
        """연결 정보를 읽는 중인가 — 구역의 단추 규칙과 진행 안내 줄이 같은 값을 본다(처음 읽기 전의 '읽는 중' 모습 포함)."""
        return self.conn_state == "unread" or (self.connection is None and self.reading)

    # ---- 읽기 ----
    def start_load(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """연결 정보를 작업 스레드에서 읽는다(파일만 읽는다) — 열린 스위치가 없거나 쓰는 중이거나 이미 읽는 중이면 None(공급자를 부르지 않는다)."""
        if not self.opened()["pages_push"] or self.busy:
            return None
        epoch = self.epoch
        job = self.runner.start(LOAD_KEY, lambda progress, cancelled: _stamped(self.provider.load_connection(progress, cancelled), epoch), on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return None
        self.load_count += 1
        if self.connection is None or self.conn_state == "error":
            self.conn_state = "unread"
        return job

    def is_stale(self, item):
        stamp = getattr(item, "epoch", None)
        return stamp is not None and stamp != self.epoch

    def apply_loaded(self, connection):
        """읽은 연결 정보를 받는다 → 받았으면 True. 읽는 동안 쓰기가 끝났으면(쓰기 전 모습이라) 버리고 False — 셸이 다시 읽는다."""
        if self.is_stale(connection):
            return False
        self.connection, self.conn_failure, self.conn_state = connection, None, "ready"
        return True

    def apply_load_failed(self, failure):
        from .app_state import clean_failure
        self.conn_failure, self.conn_state = clean_failure(failure), "error"

    def apply_load_cancelled(self):
        if self.connection is None:
            self.conn_state = "unread"

    def start_plan(self, detail, purpose, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """올릴 내용(계획)을 읽는다(`purpose` — `publish`: 승인됨 글의 올리기 확인창 · `details`: 병합 기다리는 글의 자세히 보기) → `(상태, 작업)`: `("off", None)` · `("state", None)` · `("busy", None)` · `("started", 작업)`.
        읽기뿐이다(아무것도 쓰지 않는다 — 켜진 판에서는 이 PC 의 git 읽기가 돈다)."""
        if not self.opened()["pages_push"]:
            return "off", None
        status = pr.status_of(detail)
        if detail is None or purpose not in ("publish", "details") or status != (st.APPROVED if purpose == "publish" else st.MERGE_PENDING) or not self.connected():
            return "state", None
        if self.planning or self.busy:
            return "busy", None
        request, epoch = PlanRequest(detail.project_id), self.epoch
        job = self.runner.start(PLAN_KEY, lambda progress, cancelled: _stamped(self.provider.plan_publish(request, progress, cancelled), epoch), on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return "busy", None
        self.plan_for, self.plan, self.plan_state = (detail.project_id, purpose), None, "loading"
        self.publish_asked = None
        return "started", job

    def apply_plan(self, plan):
        """읽은 계획을 받는다 → 받았으면 True. 읽는 동안 다른 글로 옮겼거나 쓰기가 끝났으면 버린다."""
        if plan is None or self.plan_for is None or plan.project_id != self.plan_for[0] or self.is_stale(plan):
            return False
        self.plan, self.plan_state = plan, "ready"
        return True

    def apply_plan_failed(self, failure):
        """계획을 읽다 실패했다 → 글 상세 구역의 알림으로 보인다(확인창은 없다). 글이 바뀌었으면 다시 읽어야 한다(`{"reload": 참}`)."""
        self.plan, self.plan_state = None, "error"
        kind = getattr(failure, "kind", "internal")
        self.notice = ("error", _failure_text(failure), (self.plan_for or ("", ""))[0])
        return {"reload": kind in ("state", "fix_post")}

    def apply_plan_cancelled(self):
        self.plan_state = "none" if self.plan is None else "ready"

    # ---- 쓰기 ----
    def _start(self, kind, payload, work, callbacks):
        job = self.runner.start(WRITE_KEY, work, **callbacks)
        if job is None:
            return "busy", None
        self.pending = {"kind": kind, **payload}
        if kind in CONN_KINDS:
            self.conn_notice = None
        else:
            self.notice = None
            if self.write_started is not None:
                self.write_started()
        self.stopping = False
        return "started", job

    def _refuse_off(self, need="pages_push"):
        return not self.opened()[need]

    @blocked_while_restoring
    def start_connect(self, folder, **callbacks):
        """폴더 고르기 창이 돌려준 위치로 연결한다 → `("off", None)` · `("busy", None)` · `("invalid", None)` 위치가 글이 아니거나 비었다 · `("started", 작업)`. 위치는 요청에만 담기고 이 컨트롤러가 기억하지 않는다."""
        if self._refuse_off():
            return "off", None
        if self.busy:
            return "busy", None
        if not isinstance(folder, str) or not folder.strip():
            return "invalid", None
        request = ConnectRequest(folder)
        return self._start("connect", {}, lambda progress, cancelled: self.provider.connect(request, progress, cancelled), callbacks)

    def disconnect_dialog(self):
        """`연결 끊기` 확인창의 글(끊을 수 있을 때만, 아니면 None) — 이 창을 **보였다는 표식**을 남긴다. 표식이 없으면 `start_disconnect` 는 시작하지 않는다."""
        if self._refuse_off() or self.busy or self.restoring() or self.connection is None or self.connection.state not in ("connected", "invalid"):
            return None
        self.disconnect_asked = True
        return {"title": T["pg_disc_title"], "body": T["pg_disc_body"], "ok": T["pg_disc_ok"], "cancel": T["pg_disc_cancel"]}

    def discard_disconnect(self):
        self.disconnect_asked = False

    @blocked_while_restoring
    def start_disconnect(self, **callbacks):
        """확인창에서 `끊기` 를 눌렀다 → `("off", None)` · `("unconfirmed", None)` 확인창을 보이지 않았다 · `("started", 작업)`."""
        if self._refuse_off():
            return "off", None
        if not self.disconnect_asked:
            return "unconfirmed", None
        self.disconnect_asked = False
        request = DisconnectRequest(True)
        return self._start("disconnect", {}, lambda progress, cancelled: self.provider.disconnect(request, progress, cancelled), callbacks)

    @blocked_while_restoring
    def start_check_access(self, **callbacks):
        """`올리기 권한 확인` — 연결됨일 때만. 한 줄 설명이 먼저 보이고(확인창은 없다 — 읽기성 점검) 실제로는 아무것도 올리지 않는다 → `("off", None)` · `("state", None)` · `("busy", None)` · `("started", 작업)`."""
        if self._refuse_off():
            return "off", None
        if not self.connected():
            return "state", None
        return self._start("access", {}, lambda progress, cancelled: self.provider.check_access(progress, cancelled), callbacks)

    def publish_dialog(self, detail, rows):
        """올리기 확인창의 글 — 계획을 읽은 승인됨 글에만 있고(아니면 None), 이 창을 **보였다는 표식**(글 번호·판·가지 이름 글자)을 남긴다. 이 표식이 없으면 `start_publish` 는 시작하지 않는다."""
        plan, status = self.plan, pr.status_of(detail)
        if (self._refuse_off() or detail is None or status != st.APPROVED or plan is None or self.plan_for != (detail.project_id, "publish") or plan.project_id != detail.project_id or plan.stage != "branch"
                or not plan.branch or self.busy or self.restoring() or not self.connected()):
            return None
        pending_now = pr.pending_count(rows)
        if pending_now >= pr.MERGE_LIMIT:
            return None
        self.publish_asked = (detail.project_id, detail.revision, plan.branch)
        lines, notes = pr.confirm_lines(plan, detail, pending_now), pr.confirm_notes()
        warn = T["post_try_warn_pages"] if rules.is_try_title(plan.title) or rules.is_try_title(detail.title) else ""      # 앱 안 연습용 글(`[시험]` 제목 — BRIDGE, D-1070)이면 맨 위에 경고 한 줄만 더한다. 보통 글의 확인창은 그대로다
        body = "\n".join(lines) + "\n\n" + "\n".join(notes)
        return {"title": T["pg_pub_title"], "lines": lines, "notes": notes, "warn": warn, "body": warn + "\n\n" + body if warn else body, "ok": T["pg_pub_ok"], "cancel": T["pg_pub_cancel"]}

    def discard_publish(self):
        self.publish_asked = None

    @blocked_while_restoring
    def start_publish(self, detail, **callbacks):
        """확인창에서 `올리기` 를 눌렀다 → `("off", None)` · `("unconfirmed", None)` 확인창을 보이지 않았거나 다른 글의 것이다 · `("state", None)` · `("started", 작업)`.
        요청의 `confirmed` 는 이 표식을 확인한 뒤에만 참이다(어댑터가 글자 그대로 `True` 일 때만 서비스를 부른다)."""
        if self._refuse_off():
            return "off", None
        plan = self.plan
        asked = (detail.project_id, detail.revision, plan.branch) if (detail is not None and plan is not None) else None
        if asked is None or self.publish_asked != asked:
            return "unconfirmed", None
        self.publish_asked = None                            # 표식은 한 번 쓰면 사라진다 — 두 번째 누름은 새 확인창이다
        if pr.status_of(detail) != st.APPROVED or not self.connected():
            return "state", None
        request = PublishRequest(detail.project_id, True)
        return self._start("publish", {"id": detail.project_id}, lambda progress, cancelled: self.provider.publish(request, progress, cancelled), callbacks)

    @blocked_while_restoring
    def start_merge_check(self, detail, **callbacks):
        """`병합했는지 확인` — 누를 때만 도는 읽기(GitHub 에서 합쳤는지 읽는다) → `("off", None)` · `("state", None)` · `("busy", None)` · `("started", 작업)`."""
        if self._refuse_off():
            return "off", None
        if detail is None or pr.status_of(detail) != st.MERGE_PENDING or not self.connected():
            return "state", None
        request = MergeCheckRequest(detail.project_id)
        return self._start("merge_check", {"id": detail.project_id}, lambda progress, cancelled: self.provider.merge_check(request, progress, cancelled), callbacks)

    def abandon_dialog(self, detail):
        """`병합하지 않기로 했어요` 확인창의 글(병합 기다리는 글에만, 아니면 None) — 이 창을 보였다는 표식(글 번호·판)을 남긴다."""
        if self._refuse_off() or detail is None or pr.status_of(detail) != st.MERGE_PENDING or self.busy or self.restoring():
            return None
        self.abandon_asked = (detail.project_id, detail.revision)
        return {"title": T["pg_aban_title"], "body": T["pg_aban_body"], "ok": T["pg_aban_ok"], "cancel": T["pg_aban_cancel"]}

    def discard_abandon(self):
        self.abandon_asked = None

    @blocked_while_restoring
    def start_abandon(self, detail, **callbacks):
        if self._refuse_off():
            return "off", None
        asked = (detail.project_id, detail.revision) if detail is not None else None
        if asked is None or self.abandon_asked != asked:
            return "unconfirmed", None
        self.abandon_asked = None
        if pr.status_of(detail) != st.MERGE_PENDING:
            return "state", None
        request = AbandonRequest(detail.project_id, True)
        return self._start("abandon", {"id": detail.project_id}, lambda progress, cancelled: self.provider.abandon(request, progress, cancelled), callbacks)

    @blocked_while_restoring
    def start_deploy(self, detail, **callbacks):
        """`공개 주소 확인` — 올림 상태에서만, 사이트 확인이 열려 있을 때만(읽기 접속이라 확인창은 없다). 최대 12분이라 `중단`(`cancel_deploy`)이 있다 → `("off", None)` · `("state", None)` · `("busy", None)` · `("started", 작업)`."""
        if self._refuse_off("pages_site"):
            return "off", None
        if detail is None or pr.status_of(detail) != st.PUSHED or not self.connected():
            return "state", None
        request = DeployRequest(detail.project_id)
        status, job = self._start("deploy", {"id": detail.project_id}, lambda progress, cancelled: self.provider.check_deploy(request, progress, cancelled), callbacks)
        if status == "started":
            self.progress_text = T["pg_deploy_start"]
        return status, job

    def cancel_deploy(self):
        """`중단` — 취소 신호만 보낸다(공개 주소 확인 하나에만). 하던 요청 한 건은 끝까지 가고 다음 대기 조각에서 멈춘다 → 신호를 보냈으면 True."""
        if not self.cancellable_running:
            return False
        self.stopping = True
        self.runner.cancel(WRITE_KEY)
        return True

    def legacy_dialog(self, detail):
        """`이 PC 의 기록만 되돌리기` 확인창의 글('이 PC 에 기록함' 글에만, 아니면 None) — 이 창을 보였다는 표식을 남긴다."""
        if self._refuse_off() or detail is None or pr.status_of(detail) != st.COMMITTED or self.busy or self.restoring():
            return None
        self.legacy_asked = (detail.project_id, detail.revision)
        return {"title": T["pg_legacy_title"], "body": T["pg_legacy_body"], "ok": T["pg_legacy_ok"], "cancel": T["pg_legacy_cancel"]}

    def discard_legacy(self):
        self.legacy_asked = None

    @blocked_while_restoring
    def start_legacy(self, detail, **callbacks):
        if self._refuse_off():
            return "off", None
        asked = (detail.project_id, detail.revision) if detail is not None else None
        if asked is None or self.legacy_asked != asked:
            return "unconfirmed", None
        self.legacy_asked = None
        if pr.status_of(detail) != st.COMMITTED:
            return "state", None
        request = LegacyCancelRequest(detail.project_id, True)
        return self._start("legacy", {"id": detail.project_id}, lambda progress, cancelled: self.provider.cancel_legacy(request, progress, cancelled), callbacks)

    # ---- 쓰기 결과 ----
    def apply_progress(self, fraction, text):
        """공개 주소 확인이 기다릴 때마다 오는 진행 글 — 중단을 눌렀으면 더 바꾸지 않는다(고정 문장이 보인다)."""
        if self.pending is not None and self.pending.get("kind") == "deploy" and not self.stopping and isinstance(text, str) and text:
            self.progress_text = rules.shown(text, 200)

    def _finish(self):
        work, self.pending = self.pending or {"kind": ""}, None
        self.epoch += 1                                      # 이제 이 쓰기 전에 시작한 읽기는 낡은 것이다
        self.stopping = False
        self.progress_text = ""
        if self.posts_changed is not None:
            self.posts_changed()
        return work

    def apply_write_ok(self, outcome):
        """쓰기가 끝났다 → 셸이 할 일(`{"reload_list": 참, "reload_detail": 참, "reload_connection": 참}`) — 글 상태는 **다시 읽어서** 그린다(결과 값에서 지어내지 않는다)."""
        work = self._finish()
        kind, todo, project = outcome.kind, {"reload_list": True, "reload_detail": True}, work.get("id", "")
        if kind in ("connected", "disconnected"):
            todo["reload_connection"] = True
            if kind == "connected" and outcome.connection is not None:
                self.connection, self.conn_state = outcome.connection, "ready"
            elif kind == "disconnected":
                self.connection, self.conn_state = None, "ready"
            if kind == "connected":
                text = T["pg_done_connected"]
            elif outcome.status != "cleared":
                text = T["pg_done_disconnected_none"]                  # 연결해 둔 폴더가 없어 바꾼 것이 없다
            else:
                text = T["pg_done_disconnected_env"] if outcome.by_environment else T["pg_done_disconnected"]
            self.conn_notice = ("ok", text)
        elif kind == "access_ok":
            self.conn_notice = ("ok", T["pg_access_ok"])
        elif kind == "published":
            plan = outcome.plan
            self.result = {"id": project, "branch": plan.branch if plan is not None else "", "link": plan.link if plan is not None else "", "url": plan.expected_url if plan is not None else ""}
            self.plan, self.plan_for, self.plan_state = plan, (project, "details"), "ready"
        elif kind == "merged":
            self.notice = ("ok", T["pg_merge_done"], project)
        elif kind == "not_merged":
            self.notice = ("warning", T["pg_merge_not_yet"], project)
        elif kind == "already_published":
            self.notice = ("ok", T["pg_merge_published"], project)
        elif kind == "deployed":
            self.notice = ("ok", T["pg_deploy_done"], project)
        elif kind == "deploy_waiting":
            self.notice = ("warning", T["pg_deploy_waiting"], project)
        elif kind == "abandoned":
            self.notice = ("ok", T["pg_done_abandoned"], project)
        elif kind == "legacy_cancelled":
            self.notice = ("ok", T["pg_done_legacy"], project)
        return todo

    def apply_write_failed(self, failure):
        """쓰기가 실패했다 — 문장은 종류별로 정해진 쉬운 말뿐이다. 글 상태가 달라졌을 수 있는 종류(`state`·`fix_post`)나 아무것도 확정할 수 없는 일(`operator`)은 `{"reload": 참}` 으로 최신 상태를 다시 읽게 한다."""
        work = self._finish()
        kind = getattr(failure, "kind", "internal")
        text = _failure_text(failure) if failure is not None else T["pg_fail_other"]
        if work["kind"] in CONN_KINDS:
            self.conn_notice = ("error", text)
            return {"reload_connection": work["kind"] != "access"}
        self.notice = ("info" if kind in ("info", "off") else "error", text, work.get("id", ""))
        return {"reload": True} if kind in ("state", "fix_post", "operator", "wait", "info") else {}

    def apply_write_cancelled(self):
        """쓰기가 취소로 끝났다(공개 주소 확인의 `중단`) — **글의 상태를 다시 읽어 그린다**(신호가 늦게 닿아 서비스가 이미 `공개됨` 을 적었어도 취소 문장만 믿지 않는다). 문장은 고정 문장뿐이다."""
        work = self._finish()
        if work["kind"] in CONN_KINDS:
            self.conn_notice = ("info", T["pg_deploy_stopped"])
        else:
            self.notice = ("info", T["pg_deploy_stopped"], work.get("id", ""))
        return {"reload": True}

    def apply_write_unexpected(self, error):
        work = self._finish()
        if work["kind"] in CONN_KINDS:
            self.conn_notice = ("error", T["pg_fail_other"])
        else:
            self.notice = ("error", T["pg_fail_other"], work.get("id", ""))

    def apply_unexpected(self, error):
        """화면 스레드의 슬롯에서 예상하지 못한 예외가 났다 — 받아 둔 값을 버린다."""
        self.connection, self.pending, self.plan, self.plan_state, self.result = None, None, None, "none", None
        self.epoch += 1
        self.conn_state = "unread"
        self.conn_notice = ("error", T["pg_fail_other"])

    # ---- 복사 ----
    def copy_payload(self, kind, detail):
        """주소 복사 단추(`link` 비교 주소 · `url` 공개 주소)를 눌렀을 때 클립보드에 쓸 글 → (글, 이유 열쇠). 키·토큰 모양이 든 글은 내지 않는다. **상태를 바꾸지 않는다.**"""
        project = detail.project_id if detail is not None else ""
        if kind == "link":
            value = self.plan.link if (self.plan is not None and self.plan.project_id == project) else self.result["link"] if (self.result is not None and self.result["id"] == project) else ""
        elif kind == "url":
            state = detail.platform("github_pages") if detail is not None else None
            value = state.published_url if state is not None and state.status == st.PUBLISHED else ""
        else:
            value = ""
        return pr.copy_text(value)

    # ---- 뷰모델 ----
    @staticmethod
    def _why(key, pending_now):
        return T[key].format(n=pending_now) if key else ""

    def _button(self, name, text_key, a11y_key, table, pending_now=0, primary=False):
        row = table[name]
        return {"name": name, "text": T[text_key], "a11y": T[a11y_key], "enabled": bool(row["enabled"]), "primary": primary, "why": self._why(row["why"], pending_now), "focus_key": "pages:" + name.replace("_", "-")}

    @staticmethod
    def _settings_button():
        return {"name": "settings", "text": T["pg_go_settings"], "a11y": T["pg_go_settings_a11y"], "enabled": True, "primary": False, "why": "", "focus_key": "pages:settings"}

    def connection_view(self):
        """설정의 'GitHub 저장소' 카드의 연결 구역 — 올리기 스위치가 열려 있을 때만 있고(닫힌 판은 None: 카드는 지금과 같다) 상태는 읽는 중·연결 안 됨·연결됨·폴더를 확인해 주세요·읽지 못함이다."""
        if not self.opened()["pages_push"]:
            return None
        free = not self.busy and not self.restoring()
        conn, working = self.connection, T[WORKING_TEXT[self.pending["kind"]]] if (self.pending is not None and self.pending["kind"] in CONN_KINDS) else ""
        if self.conn_state == "error":
            state, lines, buttons = "error", [T["pg_conn_unreadable"]], [{"name": "retry", "text": T["pg_retry"], "a11y": T["pg_retry_a11y"], "enabled": not self.reading, "primary": True, "focus_key": "pages:retry"}]
        elif self.conn_state == "unread" or (conn is None and self.reading):
            state, lines, buttons = "loading", [T["pg_conn_loading"]], []
        elif conn is None or conn.state == "none":
            state, lines = "none", [T["pg_conn_none"]]
            buttons = [{"name": "connect", "text": T["pg_btn_connect"], "a11y": T["pg_btn_connect_a11y"], "enabled": free, "primary": True, "focus_key": "pages:connect"}]
        elif conn.state == "connected":
            state = "connected"
            lines = [T["pg_conn_ok"], T["pg_conn_folder"].format(folder=rules.shown(conn.folder, 120)), T["pg_conn_note_main"], T["pg_conn_note_login"]] + ([T["pg_conn_note_env"]] if conn.by_environment else [])
            buttons = [{"name": "access", "text": T["pg_btn_access"], "a11y": T["pg_btn_access_a11y"], "enabled": free, "primary": True, "focus_key": "pages:access"},
                       {"name": "change", "text": T["pg_btn_change"], "a11y": T["pg_btn_change_a11y"], "enabled": free, "primary": False, "focus_key": "pages:change"},
                       {"name": "disconnect", "text": T["pg_btn_disconnect"], "a11y": T["pg_btn_disconnect_a11y"], "enabled": free, "primary": False, "focus_key": "pages:disconnect"}]
        elif conn.state == "invalid":
            state = "invalid"
            problem = conn.problem if conn.problem in PROBLEM_TEXT else "repo"
            body = T[PROBLEM_TEXT[problem]]
            if problem == "not_main":
                body = body.format(branch=rules.shown(conn.branch, 40))
            elif problem == "config":                                                # 위험한 설정 줄의 고정 이름들만(값은 서비스도 담지 않는다) — 화면 글이 지나가는 한 지점(`rules.shown`)을 한 번 더 지난다
                body = body.format(names=rules.shown(conn.names, 160) or T["pg_config_unnamed"])
            lines = [T["pg_conn_bad_title"], body]
            buttons = [{"name": "change", "text": T["pg_btn_change"], "a11y": T["pg_btn_change_a11y"], "enabled": free, "primary": True, "focus_key": "pages:change"},
                       {"name": "disconnect", "text": T["pg_btn_disconnect"], "a11y": T["pg_btn_disconnect_a11y"], "enabled": free, "primary": False, "focus_key": "pages:disconnect"}]
        else:
            state, lines, buttons = "error", [T["pg_conn_unreadable"]], [{"name": "retry", "text": T["pg_retry"], "a11y": T["pg_retry_a11y"], "enabled": not self.reading, "primary": True, "focus_key": "pages:retry"}]
        return {"title": T["pg_conn_title"], "state": state, "lines": lines, "buttons": buttons, "working": working, "a11y": T["pg_conn_title"],
                "access_note": T["pg_access_intro"] if state == "connected" else "", "notice": {"level": self.conn_notice[0], "text": self.conn_notice[1]} if self.conn_notice else None}

    def _notice_for(self, detail):
        if self.notice is not None and detail is not None and self.notice[2] == detail.project_id:
            return {"level": self.notice[0], "text": self.notice[1]}
        return None

    def area_view(self, detail, rows):
        """글 상세의 Pages 구역(검토 카드 아래) — 상태에 맞는 단추·고정 안내·결과 카드. 구역이 없는 상태(검토 중 등)는 None. 닫힌 판은 단추 없이 '꺼져 있어요' 한 줄뿐이다(서비스를 부르지 않는다)."""
        status = pr.status_of(detail)
        if detail is None or status not in pr.AREA_STATUSES:
            return None
        opened = self.opened()
        base = {"title": T["pg_area_title"], "a11y": T["pg_area_a11y"], "status": status, "lines": [], "notes": [], "buttons": [], "working": "", "notice": None, "result": None, "details": None, "published": None, "deploy": None}
        if not opened["pages_push"] and not (status == st.PUSHED and opened["pages_site"]):
            if status == st.PUBLISHED:
                return None
            base["lines"] = [T["pg_deploy_off"] if status == st.PUSHED else T["pg_area_off"]]
            return base
        pending_now = pr.pending_count(rows)
        busy, restoring = self.busy, self.restoring()
        mine = self.pending is not None and self.pending.get("id") == detail.project_id
        deploying = bool(self.cancellable_running and mine)
        reading = self.reading_now()
        table = pr.button_rules(status, opened=opened, connected=self.connected(), reading=reading, busy=busy, restoring=restoring, pending_now=pending_now, deploying=deploying, planning=self.planning)
        base["notice"] = self._notice_for(detail)
        if self.notice_guard is not None:
            base["notice"] = self.notice_guard(base["notice"], status)              # 지금 상태에서 참이 아닌 문장은 내지 않는다(FLOW, 상태 × 문장 표)
        if mine and self.pending["kind"] in WORKING_TEXT and self.pending["kind"] not in CONN_KINDS:
            base["working"] = T[WORKING_TEXT[self.pending["kind"]]]
        elif self.planning and self.plan_for is not None and self.plan_for[0] == detail.project_id:
            base["working"] = T["pg_plan_working"] if self.plan_for[1] == "publish" else T["pg_details_working"]
        buttons = base["buttons"]
        if status == st.APPROVED:
            base["lines"] = [T["pg_area_approved"]] + ([T["pg_limit_note"].format(n=pending_now)] if pending_now >= pr.MERGE_LIMIT else [])
            base["notes"] = [T["pg_restore_note"]]
            buttons.append(self._button("publish", "pg_btn_publish", "pg_btn_publish_a11y", table, pending_now, primary=True))
        elif status == st.MERGE_PENDING:
            base["lines"] = [T["pg_merge_status"]]
            base["notes"] = [T["pg_merge_check_note"]]
            buttons += [self._button("merge_check", "pg_btn_merge_check", "pg_btn_merge_check_a11y", table, primary=True), self._button("details", "pg_btn_details", "pg_btn_details_a11y", table),
                        self._button("abandon", "pg_btn_abandon", "pg_btn_abandon_a11y", table)]
            plan = self.plan
            if plan is not None and self.plan_for == (detail.project_id, "details") and plan.project_id == detail.project_id:
                stamp = pr.branch_stamp(plan.branch)
                base["details"] = {"lines": [T["pg_result_branch"].format(branch=rules.shown(plan.branch, 80))] + ([T["pg_details_stamp"].format(stamp=stamp)] if stamp else []) + [T["pg_result_link"].format(link=rules.shown(plan.link, 300))],
                                   "copy": {"kind": "link", "text": T["pg_btn_copy_link"], "a11y": T["pg_btn_copy_link_a11y"], "enabled": bool(plan.link), "focus_key": "pages:copy-link"}}
            if self.result is not None and self.result["id"] == detail.project_id:
                base["result"] = {"title": T["pg_result_title"], "text": T["pg_result_text"], "steps": [T["pg_result_step1"], T["pg_result_step2"], T["pg_result_step3"], T["pg_result_step4"]],
                                  "lines": [T["pg_result_branch"].format(branch=rules.shown(self.result["branch"], 80)), T["pg_result_link"].format(link=rules.shown(self.result["link"], 300))],
                                  "copy": {"kind": "link", "text": T["pg_btn_copy_link"], "a11y": T["pg_btn_copy_link_a11y"], "enabled": bool(self.result["link"]), "focus_key": "pages:copy-link"}}
        elif status == st.PUSHED:
            base["lines"] = [T["pg_deploy_note"]] if opened["pages_site"] else [T["pg_deploy_off"]]
            buttons.append(self._button("deploy", "pg_btn_deploy", "pg_btn_deploy_a11y", table, primary=True))
            if deploying:
                base["deploy"] = {"text": T["pg_deploy_stopped"] if self.stopping else self.progress_text or T["pg_deploy_start"],
                                  "stop": {"name": "stop", "text": T["pg_btn_stop"], "a11y": T["pg_btn_stop_a11y"], "enabled": not self.stopping, "focus_key": "pages:stop"}}
                base["working"] = ""
        elif status == st.PUBLISHED:
            state = detail.platform("github_pages")
            url = state.published_url if state is not None else ""
            base["lines"] = [T["pg_published_line"].format(url=rules.shown(url, 300))] if url else []
            base["published"] = {"copy": {"kind": "url", "text": T["pg_btn_copy_link"], "a11y": T["pg_btn_copy_link_a11y"], "enabled": bool(url), "focus_key": "pages:copy-url"}} if url else None
        elif status == st.COMMITTED:
            base["lines"] = [T["pg_legacy_note"]]
            buttons.append(self._button("legacy", "pg_btn_legacy", "pg_btn_legacy_a11y", table, primary=True))
        base["buttons"] = [button for button in buttons if button["name"] == "settings" or table[button["name"]]["visible"]]
        if status in (st.APPROVED, st.MERGE_PENDING, st.PUSHED) and not self.connected() and not reading and any(item["name"] in ("publish", "merge_check", "deploy") for item in base["buttons"]):
            base["buttons"].append(self._settings_button())
        return base

    def band_view(self, rows):
        """글 목록 위 '병합 기다리는 글' 띠 — 병합 기다리는 글이 하나 이상일 때만. 이미 읽은 목록 행의 제목·상태·개수만 센다(가지 이름·올린 시각·링크는 싣지 않는다). 닫힌 판은 한 줄 안내뿐이다."""
        found = pr.pending_rows(rows)
        if not found:
            return None
        if not self.opened()["pages_push"]:
            return {"title": T["pg_band_off"], "a11y": T["pg_band_a11y"], "rows": [], "full": ""}
        shown = []
        for row in found[:pr.BAND_ROWS]:
            title = rules.shown(row.title, 60) or T["post_untitled"]
            shown.append({"id": row.project_id, "text": T["pg_band_row"].format(title=title, status=rules.status_text(st.MERGE_PENDING)), "open": {"text": T["pg_band_open"], "a11y": T["pg_band_open_a11y"].format(title=title), "focus_key": "pages:band-open:" + row.project_id}})
        return {"title": T["pg_band_title"].format(n=len(found)), "a11y": T["pg_band_a11y"], "rows": shown, "full": T["pg_band_full"] if len(found) >= pr.MERGE_LIMIT else ""}


__all__ = ["LOAD_KEY", "PLAN_KEY", "PagesController", "WRITE_KEY"]
