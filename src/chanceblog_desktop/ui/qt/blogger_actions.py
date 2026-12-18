"""설정의 Blogger 연결 구역·글 상세의 'Blogger 초안' 카드(UI1C-BLOGGER, 결정 D-935에서 D-940)의 앱 틀 쪽 동작 — `AppShell` 에 섞어 쓰는 묶음(`BloggerActionsMixin`). 눌림을 컨트롤러(`BloggerController`)로 넘기고
작업 스레드의 결과를 받아 화면·확인창을 다시 그린다. 규칙(확인창을 먼저 봄·꺼진 판 호출 0·복원 중 막기·취소 뒤 상태 다시 읽기·24시간은 서비스 상태만)은 모두 core 에 있고 여기에는 없다.

**브라우저 열기는 화면 스레드로 넘긴다**(DQ-43, 설계 검토 W-8): 서비스 `login` 은 작업 스레드에서 열기 함수를 부른다 — 기존 열기는 모두 화면 스레드에서 도는데 이 길이 처음으로 그렇지 않다. Qt 의 브라우저 열기 호출이
작업 스레드에서 되는지는 **확인하지 못했다**(운영자 실기에서 확인 — 시험지 10-1). 그래서 작은 이음(`GuiThreadOpener`)이 시그널(대기열 연결)로 주소를 화면 스레드에 보내고 셸의 열기 함수(`guarded_open` 을 지난다)가 거기서 불린다.
작업 스레드는 0.1초 조각으로 결과를 기다리며 취소를 보고 최대 10초만 기다린다(넘으면 열지 못함으로 끝난다). 이 파일은 어댑터를 가져오지 않고 네트워크·하위 프로세스·파일 도구도 없다.
"""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal

from ..core.app_state import report_unexpected
from ..core.text import T
from .workers import JobBridge

OPEN_WAIT_SECONDS = 10.0                                                          # 작업 스레드가 화면 스레드의 열기 결과를 기다리는 최대 시간(초) — 넘으면 '열지 못함' 으로 끝난다
OPEN_TICK_SECONDS = 0.1                                                           # 기다리는 조각(초) — 조각마다 취소를 본다


class GuiThreadOpener(QObject):
    """작업 스레드의 열기 요청을 화면 스레드로 넘기는 이음 — `open()` 은 작업 스레드에서 불러도 되고(결과를 기다린다) 화면 스레드에서 부르면 곧바로 연다."""

    requested = Signal(object)

    def __init__(self, parent, open_function):
        super().__init__(parent)
        self._open = open_function
        self.requested.connect(self._run, Qt.QueuedConnection)

    def _run(self, packet):
        url, box = packet
        try:
            box["result"] = bool(self._open(url))
        except Exception:                                                         # 열기 함수의 어떤 예외도 '열지 못함' 하나로 — 예외 문장·주소는 남기지 않는다
            box["result"] = False
        finally:
            box["event"].set()

    def open(self, url, cancelled=None):
        if threading.current_thread() is threading.main_thread():                 # 이미 화면 스레드다 — 넘길 필요가 없다(기다리면 대기열이 돌지 못해 멈춘다)
            try:
                return bool(self._open(url))
            except Exception:
                return False
        box = {"event": threading.Event(), "result": False}
        self.requested.emit((url, box))
        for _ in range(max(1, round(OPEN_WAIT_SECONDS / OPEN_TICK_SECONDS))):
            if box["event"].wait(OPEN_TICK_SECONDS):
                return box["result"]
            if cancelled is not None and cancelled():
                return False
        return False


class BloggerActionsMixin:
    # ---- 만들기 ----
    def _init_blogger(self):
        """작업 다리 셋 — 연결 상태 읽기·글의 Blogger 모습 읽기·쓰기가 따로 돈다(글 흐름·다른 화면의 읽기와도 따로다). 브라우저 열기 이음도 여기서 만든다."""
        self.blogger_wait_label = None                                                # 로그인 기다림 줄의 글자 부품 — 경과가 올 때마다 그 자리에서 글만 바꾼다(타이머 없이 다시 그리지 않는다)
        self.blogger_label_draft = {}                                                 # 라벨 칸에 치던 글 — (글 번호, 칸) → 글. 화면을 다시 그려도 치던 글이 사라지지 않게 화면 층이 들고 있다(컨트롤러는 모른다)
        for name, loaded, failed, cancelled in (("blogger_bridge", self._on_blogger_state, self._on_blogger_state_failed, self._on_blogger_state_cancelled),
                                                ("blogger_post_bridge", self._on_blogger_post, self._on_blogger_post_failed, self._on_blogger_post_cancelled),
                                                ("blogger_write_bridge", self._on_blogger_written, self._on_blogger_write_failed, self._on_blogger_write_cancelled)):
            bridge = JobBridge(self)
            bridge.loaded.connect(loaded)
            bridge.failed.connect(failed)
            bridge.cancelled.connect(cancelled)
            setattr(self, name, bridge)
        self.blogger_write_bridge.progress.connect(self._on_blogger_progress)
        self.blogger_opener = GuiThreadOpener(self, self._blogger_open_here)
        controller = self.state.blogger
        controller.open_url = lambda url: self.blogger_opener.open(url, lambda: controller.login_cancel)

    def _blogger_open_here(self, url):
        """화면 스레드에서 도는 열기 — 셸의 열기 함수(`guarded_open` 이 주소 모양을 먼저 본다 — 로그인 주소 모양이 아니면 열지 않고 거짓)."""
        return self._url_opener(url)

    # ---- 읽기 ----
    def blogger_state_wanted(self):
        """연결 구역을 그릴 때 부른다 — 로그인 스위치가 열려 있고 아직 읽지 않았으면 읽기를 시작한다(파일만 읽는다, 접속 0). 한 번뿐이고 되풀이하지 않는다."""
        if self.state.blogger.wants_state():
            self.state.blogger.start_load_state(**self.blogger_bridge.callbacks())

    def blogger_reload_state(self, *_):
        job = self.state.blogger.start_load_state(**self.blogger_bridge.callbacks())
        if job is None:
            self.notify(T["load_busy"])
            return False
        self.render()
        return True

    def blogger_post_wanted(self, project_id, revision):
        """글 상세에서 카드를 그릴 때 부른다 — 같은 글·판은 한 번만 읽는다(읽기뿐). 저장 단추의 24시간 규칙이 쓰는 연결 상태도 함께 읽는다."""
        if self.state.blogger.needs_post(project_id, revision):
            self.state.blogger.start_load_post(project_id, revision, **self.blogger_post_bridge.callbacks())
        self.blogger_state_wanted()

    def blogger_reload_post(self, *_):
        controller, detail = self.state.blogger, self.state.posts.detail
        controller.reload_post_wanted()
        if detail is not None:
            controller.start_load_post(detail.project_id, detail.revision, **self.blogger_post_bridge.callbacks())
        self.render()

    def _render_blogger(self):
        if self.state.page in ("settings", "posts"):                               # 다른 화면을 보는 중이면 값만 받아 두고 다시 그리지 않는다
            self.render()
        elif self.state.page == "blogs":                                           # 블로그 관리 — 연결 상태가 도착하면 Blogger 폼의 '내 블로그 가져오기' 상자만 맞춘다(없던 상자가 생길 때만 화면을 다시 그린다)
            self._render_blog_import()

    # ---- 읽은 것 받기 ----
    def _on_blogger_state(self, data):
        self._guarded(self._show_blogger_state, data, recover=self._recover_blogger)

    def _on_blogger_state_failed(self, failure):
        self._guarded(self._show_blogger_state_failed, failure, recover=self._recover_blogger)

    def _on_blogger_state_cancelled(self):
        self._guarded(self._show_blogger_state_cancelled, recover=self._recover_blogger)

    def _show_blogger_state(self, data):
        if not self.state.blogger.apply_loaded(data):                              # 읽는 동안 쓰기가 끝났다 — 쓰기 전 모습이라 버리고 다시 읽는다
            self.state.blogger.start_load_state(**self.blogger_bridge.callbacks())
        self._render_blogger()

    def _show_blogger_state_failed(self, failure):
        self.state.blogger.apply_load_failed(failure, self.clock.now())
        self._render_blogger()

    def _show_blogger_state_cancelled(self):
        self.state.blogger.apply_cancelled()
        self._render_blogger()

    def _on_blogger_post(self, post):
        self._guarded(self._show_blogger_post, post, recover=self._recover_blogger)

    def _on_blogger_post_failed(self, failure):
        self._guarded(self._show_blogger_post_failed, failure, recover=self._recover_blogger)

    def _on_blogger_post_cancelled(self):
        self._guarded(self._show_blogger_post_cancelled, recover=self._recover_blogger)

    def _show_blogger_post(self, post):
        controller = self.state.blogger
        if not controller.apply_post(post):
            detail = self.state.posts.detail
            if post is not None and controller.is_stale(post) and detail is not None and detail.project_id == post.project_id:
                controller.start_load_post(post.project_id, detail.revision, **self.blogger_post_bridge.callbacks())     # 읽는 동안 쓰기가 끝났다 — 쓰기 전 모습이라 버리고 다시 읽는다
        self._render_blogger()

    def _show_blogger_post_failed(self, failure):
        self.state.blogger.apply_post_failed(failure, self.clock.now())
        self._render_blogger()

    def _show_blogger_post_cancelled(self):
        self.state.blogger.apply_post_cancelled()
        self._render_blogger()

    def _recover_blogger(self, error):
        """Blogger 읽기 슬롯에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 오류 상태로(예외 이름만 진단 정보에). 오류 화면마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)
        self.state.blogger.apply_unexpected(error, self.clock.now())
        try:
            self._render_blogger()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 연결 구역의 눌림 ----
    def _blogger_start_notice(self, status):
        """쓰기를 시작하려다 못 시작했을 때의 한 줄 안내, 시작했으면 '하는 중' 모습으로 다시 그린다."""
        if status == "started":
            self.render()
        elif status == "restoring":
            self._notify_restoring()
        elif status in ("busy", "state"):
            self.notify(T["bg_notice_busy"])
        elif status == "off":
            self.notify(T["bg_notice_off"])
        elif status in ("unconfirmed", "refused"):
            self.notify(T["bg_fail_unconfirmed"])

    def blogger_switch(self, *_):
        """`Blogger 연결 켜기`·`끄기`(앱 토글 D-1176) — 확인창을 먼저 보인다(처음 포커스는 취소). 켜기 확인창은 초안까지만이고 공개·자동 발행은 켜지지 않음을 말한다."""
        controller = self.state.blogger
        dialog = controller.switch_dialog()
        if dialog is None:
            ok, why, _on = controller.switch_state()
            self.notify(T[why] if why else T["bg_notice_busy"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self._blogger_start_switch, safe_focus=True, on_cancel=controller.discard_switch)
        return dialog

    def _blogger_start_switch(self):
        status, _job = self.state.blogger.start_switch(**self.blogger_write_bridge.callbacks())
        self._blogger_start_notice(status)
        self._restore_focus("bg:switch")

    def blogger_login(self, slot):
        """`로그인` — 설명 상자를 먼저 보인다(`시작` 을 눌러야 시작하고 취소·Esc 로 닫으면 '보였다' 표식도 거둔다). 브라우저는 `시작` 뒤에 열린다."""
        controller = self.state.blogger
        dialog = controller.login_dialog(slot)
        if dialog is None:
            self.notify(T["bg_notice_busy"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=lambda: self._blogger_start_login(slot), on_cancel=controller.discard_login)
        return dialog

    def _blogger_start_login(self, slot):
        status, _job = self.state.blogger.start_login(slot, **self.blogger_write_bridge.callbacks())
        self._blogger_start_notice(status)
        self._restore_focus("bg:wait:" + slot)

    def blogger_login_cancel(self, *_):
        """로그인 기다림의 `취소` — 취소 신호만 보낸다. 끝난 뒤의 문장은 추측하지 않고 슬롯 상태를 다시 읽어 그린다."""
        if self.state.blogger.cancel_login():
            self.render()

    def blogger_check(self, slot):
        """`연결 확인` — 첫 읽기를 시작한다(이름·주소·번호를 읽을 뿐 아직 '연결됨' 을 적지 않는다). 읽기가 끝나면 '이 블로그가 맞나요?' 확인창이 뜬다."""
        status, _job = self.state.blogger.start_check(slot, **self.blogger_write_bridge.callbacks())
        self._blogger_start_notice(status)

    def _blogger_show_check(self):
        controller = self.state.blogger
        dialog = controller.check_dialog()
        if dialog is None:
            return
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self._blogger_check_confirm, safe_focus=True, on_cancel=controller.discard_check)

    def _blogger_check_confirm(self):
        status, _job = self.state.blogger.start_check_confirm(**self.blogger_write_bridge.callbacks())
        self._blogger_start_notice(status)

    def blogger_disconnect(self, slot):
        """`연결 끊기` — 확인창(처음 포커스는 취소)을 거친 뒤 구글에 취소를 먼저 요청한다."""
        controller = self.state.blogger
        dialog = controller.disconnect_dialog(slot)
        if dialog is None:
            self.notify(T["bg_notice_busy"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=lambda: self._blogger_start_disconnect(slot, False), safe_focus=True, on_cancel=controller.discard_disconnect)
        return dialog

    def blogger_disconnect_local(self, slot):
        """`이 PC 의 값만 지우기` — 구글 취소가 안 된 칸에서만, 센 확인창(처음 포커스는 취소)을 한 번 더 거친다."""
        controller = self.state.blogger
        dialog = controller.local_dialog(slot)
        if dialog is None:
            self.notify(T["bg_notice_busy"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=lambda: self._blogger_start_disconnect(slot, True), danger=True, safe_focus=True, on_cancel=controller.discard_disconnect)
        return dialog

    def _blogger_start_disconnect(self, slot, local):
        status, _job = self.state.blogger.start_disconnect(slot, local=local, **self.blogger_write_bridge.callbacks())
        self._blogger_start_notice(status)

    # ---- 글 상세 카드의 눌림 ----
    def blogger_slot(self, key):
        if self.state.blogger.select_slot(key):
            self.render()
            self._restore_focus("bg:chip:" + key)

    def blogger_label_edited(self, key, text):
        """라벨 칸을 고쳤다 — 치던 글을 화면 층이 들고 있다가 다시 그릴 때 채워 준다(컨트롤러는 글을 받지 않는다)."""
        self.blogger_label_draft[key] = text

    def blogger_review(self, labels_text):
        """`Blogger 용으로 검토 시작`·`다시 검토` — 라벨 칸의 글을 이때 한 번 읽어 컨트롤러에 넘긴다(문제가 있으면 서비스를 부르지 않고 칸 옆에 문장)."""
        status, detail = self.state.blogger.start_review(labels_text, **self.blogger_write_bridge.callbacks())
        if status == "invalid":
            self.render()
            self._restore_focus("bg:labels")
        else:
            self._blogger_start_notice(status)
        return status

    def blogger_approve(self):
        """`승인하기` — 승인할 수 있을 때만 확인창을 먼저 띄운다(처음 포커스는 취소). `승인` 을 눌러야 시작하고 취소·Esc 로 닫으면 '보였다' 표식도 거둔다."""
        controller = self.state.blogger
        dialog = controller.approve_dialog()
        if dialog is None:
            ok, why = controller.approval()
            self.notify(T[why] if why else T["bg_notice_busy"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self._blogger_start_approve, safe_focus=True, on_cancel=controller.discard_approve)
        return dialog

    def _blogger_start_approve(self):
        status, _job = self.state.blogger.start_approve(**self.blogger_write_bridge.callbacks())
        self._blogger_start_notice(status)

    def blogger_revoke(self):
        status, _job = self.state.blogger.start_revoke(**self.blogger_write_bridge.callbacks())
        self._blogger_start_notice(status)

    def blogger_save(self):
        """`Blogger 에 초안으로 저장` — 저장할 수 있을 때만 확인창을 먼저 띄운다(처음 포커스는 취소). `초안으로 저장` 을 눌러야 시작한다."""
        controller = self.state.blogger
        dialog = controller.save_dialog()
        if dialog is None:
            ok, why = controller.save_state()
            self.notify(T[why] if why else T["bg_notice_busy"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self._blogger_start_save, safe_focus=True, on_cancel=controller.discard_save)
        return dialog

    def _blogger_start_save(self):
        status, _job = self.state.blogger.start_save(**self.blogger_write_bridge.callbacks())
        self._blogger_start_notice(status)

    def blogger_ack_blocking(self, *_):
        """한 단추 확인창의 `알겠어요` — 이때부터 다른 쓰기 단추가 다시 켜진다."""
        if self.state.blogger.ack_blocking():
            self.render()

    def _blogger_show_blocking(self):
        """공개로 샐 수 있거나 저장 여부를 모르는 실패 — 알림 줄이 아니라 **한 단추 확인창**으로 막아 세운다. Esc 로 닫아도 `알겠어요` 를 누를 때까지 카드에 같은 경고와 단추가 남는다."""
        view = self.state.blogger.blocking_view()
        if view is None:
            return
        self.show_dialog(view["title"], view["body"], ok=view["ok"], cancel=None, on_ok=self.blogger_ack_blocking)

    # ---- 쓰기 결과 받기 ----
    def _on_blogger_progress(self, fraction, _text):
        """로그인 기다림의 경과 — 컨트롤러에 알리고 기다림 줄의 글자만 그 자리에서 바꾼다(타이머도 다시 그리기도 없다)."""
        controller = self.state.blogger
        controller.apply_progress(fraction)
        label = self.blogger_wait_label
        if label is not None and controller.cancellable_running and not controller.login_cancel:
            try:
                label.set_text(controller.login_wait_text())
            except RuntimeError:                                                  # 이미 지워진 부품(화면을 다시 그렸다) — 다음 그리기가 새 줄을 만든다
                self.blogger_wait_label = None

    def _on_blogger_written(self, outcome):
        self._guarded(self._show_blogger_written, outcome, recover=self._recover_blogger_write)

    def _on_blogger_write_failed(self, failure):
        self._guarded(self._show_blogger_write_failed, failure, recover=self._recover_blogger_write)

    def _on_blogger_write_cancelled(self):
        self._guarded(self._show_blogger_write_cancelled, recover=self._recover_blogger_write)

    def _show_blogger_written(self, outcome):
        self._blogger_after(self.state.blogger.apply_write_ok(outcome))

    def _show_blogger_write_failed(self, failure):
        self._blogger_after(self.state.blogger.apply_write_failed(failure))

    def _show_blogger_write_cancelled(self):
        self._blogger_after(self.state.blogger.apply_write_cancelled())

    def _blogger_after(self, actions):
        """쓰기가 끝난 뒤 셸이 할 일 — 확인창·상태 다시 읽기·글 다시 읽기, 그리고 다시 그리기."""
        controller = self.state.blogger
        if actions.get("reload_connections"):
            self.reload_connections()
        if actions.get("reload_state"):
            controller.start_load_state(**self.blogger_bridge.callbacks())
        if actions.get("reload_post"):
            self.blogger_reload_post()
        self._render_blogger()
        if actions.get("check_dialog"):
            self._blogger_show_check()
        if controller.blocking is not None:
            self._blogger_show_blocking()

    def _recover_blogger_write(self, error):
        report_unexpected(type(error), "")
        self.state.blogger.apply_write_unexpected(error)
        try:
            self._render_blogger()
        except Exception:
            self.notify(T["job_failed"])

    def _blogger_close_cancel(self):
        """앱을 닫을 때 — 지금 도는 일이 취소 신호를 받는 로그인일 때만 취소 신호를 먼저 보낸다(나머지 쓰기에는 보내지 않는다 — 끝난 일이 '취소' 로 바뀌지 않게, DQ-44). 기다리는 일은 `_posts_close_wait` 가 한다."""
        self.state.blogger.cancel_login()


__all__ = ["BloggerActionsMixin", "GuiThreadOpener", "OPEN_TICK_SECONDS", "OPEN_WAIT_SECONDS"]
