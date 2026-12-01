"""'GitHub 에 글 올리기'(Pages) 화면(UI1C-PAGES B1, 결정 D-920)의 앱 틀 쪽 동작 — `AppShell` 에 섞어 쓰는 묶음(`PagesActionsMixin`). 눌림을 컨트롤러(`PagesController`)로 넘기고 작업 스레드의 결과를 받아 화면·확인창을 다시 그린다.
읽기(연결 정보·올릴 내용)는 작업 스레드에서 돌고 쓰기(폴더 연결·연결 끊기·올리기 권한 확인·올리기·병합 확인 …)는 사용자가 단추를 눌렀을 때만 시작하는 작업 하나다 — 규칙(확인창 표식·열림·복원 중 막기·낡은 결과)은 모두 core 에 있고 여기에는 없다.
폴더는 윈도 폴더 고르기 창(`shell._folder_picker` — 시험은 가짜 선택기를 넣는다)으로 **위치만** 고르고 요청에만 담아 넘긴다(저장·기록하지 않는다).
이 파일은 링크를 다루지도(복사는 셸의 기존 복사 길뿐이다) 열기를 부르지도 않고, 서비스·어댑터를 가져오지도 않으며(공급자는 `AppState` 가 쥐고 있다) 파일을 만지는 호출·네트워크·하위 프로세스·표준 출력이 없다.
"""
from __future__ import annotations

from ..core.app_state import report_unexpected
from ..core.text import T
from .workers import JobBridge


class PagesActionsMixin:
    # ---- 만들기 ----
    def _init_pages(self):
        """Pages 의 작업 다리 셋 — 연결 읽기·계획 읽기·쓰기가 따로 돈다(글 검토·설정의 다른 읽기와도 따로다). 쓰기 다리는 진행(공개 확인의 기다림)도 받는다."""
        for name, loaded, failed, cancelled in (("pages_bridge", self._on_pages_loaded, self._on_pages_load_failed, self._on_pages_load_cancelled),
                                                ("pages_plan_bridge", self._on_pages_planned, self._on_pages_plan_failed, self._on_pages_plan_cancelled),
                                                ("pages_write_bridge", self._on_pages_written, self._on_pages_write_failed, self._on_pages_write_cancelled)):
            bridge = JobBridge(self)
            bridge.loaded.connect(loaded)
            bridge.failed.connect(failed)
            bridge.cancelled.connect(cancelled)
            setattr(self, name, bridge)
        self.pages_write_bridge.progress.connect(self._on_pages_progress)

    def _render_pages(self):
        """Pages 에 닿는 화면(설정·글 검토)을 보는 중일 때만 다시 그린다 — 다른 화면이면 값만 받아 둔다."""
        if self.state.page in ("settings", "posts"):
            self.render()

    def _pages_opened(self):
        """설정·글 검토 화면을 열 때마다 연결 정보를 읽는다(파일만 읽는다 — 하위 프로세스·접속이 없다). 올리기 스위치가 닫힌 판은 읽지 않는다(컨트롤러가 거른다)."""
        self.state.pages.start_load(**self.pages_bridge.callbacks())

    def pages_retry(self, *_):
        """`다시 시도` — 연결 정보를 다시 읽는다."""
        if self.state.pages.start_load(**self.pages_bridge.callbacks()) is not None:
            self.render()

    def _pages_start_notice(self, status):
        """쓰기를 시작하려다 못 시작했을 때의 한 줄 안내, 시작했으면 '하는 중' 모습으로 다시 그린다."""
        if status == "started":
            self.render()
        elif status == "restoring":
            self._notify_restoring()
        elif status == "busy":
            self.notify(T["post_busy"])
        elif status == "off":
            self.notify(T["pg_fail_off"])
        elif status in ("state", "refused"):
            self.notify(T["pg_fail_state"])
        elif status == "unconfirmed":
            self.notify(T["pg_fail_unconfirmed"], "error")

    # ---- 연결 구역(설정의 'GitHub 저장소' 카드) ----
    def pages_connect_pick(self):
        """`폴더 연결`·`다른 폴더로 바꾸기` — 윈도 폴더 고르기 창(위치만 고른다) → 컨트롤러에 요청으로만 넘긴다. 고르지 않으면 아무 일도 없다 → 시작 상태."""
        if self.dialog.is_open:
            return None
        path = self._folder_picker(self, T["pg_pick_title"])
        if not path:
            return None
        status, _job = self.state.pages.start_connect(path, **self.pages_write_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    def pages_access(self):
        """`올리기 권한 확인` — 한 줄 설명이 이미 카드에 보이고(읽기성 점검이라 확인창은 없다) 눌러야 시작한다. 실제로는 아무것도 올리지 않는다."""
        status, _job = self.state.pages.start_check_access(**self.pages_write_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    def pages_disconnect(self):
        """`연결 끊기` — **확인창이 먼저**(처음 포커스는 취소). `끊기` 를 눌러야 시작하고 취소·Esc 로 닫으면 '확인창을 보였다' 표식도 거둔다."""
        dialog = self.state.pages.disconnect_dialog()
        if dialog is None:
            self.notify(T["post_busy"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.pages_disconnect_confirmed, safe_focus=True, on_cancel=self.state.pages.discard_disconnect)
        return dialog

    def pages_disconnect_confirmed(self):
        status, _job = self.state.pages.start_disconnect(**self.pages_write_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    # ---- 읽기 결과 받기 ----
    def _on_pages_loaded(self, connection):
        self._guarded(self._show_pages_loaded, connection, recover=self._recover_pages)

    def _on_pages_load_failed(self, failure):
        self._guarded(self._show_pages_load_failed, failure, recover=self._recover_pages)

    def _on_pages_load_cancelled(self):
        self._guarded(self._show_pages_load_cancelled, recover=self._recover_pages)

    def _show_pages_loaded(self, connection):
        if not self.state.pages.apply_loaded(connection):                             # 읽는 동안 쓰기가 끝났다 — 쓰기 전 모습이라 버리고 다시 읽는다
            self.state.pages.start_load(**self.pages_bridge.callbacks())
        self._render_pages()

    def _show_pages_load_failed(self, failure):
        self.state.pages.apply_load_failed(failure)
        self._render_pages()

    def _show_pages_load_cancelled(self):
        self.state.pages.apply_load_cancelled()
        self._render_pages()

    def _recover_pages(self, error):
        """Pages 슬롯에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 알림으로(예외 이름만 진단 정보에). 알림마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)
        self.state.pages.apply_unexpected(error)
        try:
            self._render_pages()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 계획 읽기 결과 받기(글 상세 — B1-b) ----
    def _on_pages_planned(self, plan):
        self._guarded(self._show_pages_planned, plan, recover=self._recover_pages)

    def _on_pages_plan_failed(self, failure):
        self._guarded(self._show_pages_plan_failed, failure, recover=self._recover_pages)

    def _on_pages_plan_cancelled(self):
        self._guarded(self._show_pages_plan_cancelled, recover=self._recover_pages)

    def _show_pages_planned(self, plan):
        """올릴 내용을 읽었다 — `GitHub 에 올리기` 로 읽은 것이면 확인창을 띄운다(`자세히 보기` 로 읽은 것은 구역에 그려질 뿐이다). 다른 확인창이 열려 있으면 띄우지 않는다(표식도 남기지 않는다)."""
        accepted = self.state.pages.apply_plan(plan)
        self._render_pages()
        if accepted and self.state.pages.plan_for is not None and self.state.pages.plan_for[1] == "publish" and not self.dialog.is_open:
            self._pages_confirm_publish()

    def _show_pages_plan_failed(self, failure):
        todo = self.state.pages.apply_plan_failed(failure)
        if todo.get("reload"):
            self._pages_reload_posts()
        self._render_pages()

    def _show_pages_plan_cancelled(self):
        self.state.pages.apply_plan_cancelled()
        self._render_pages()

    # ---- 쓰기 결과 받기 ----
    def _on_pages_written(self, outcome):
        self._guarded(self._show_pages_written, outcome, recover=self._recover_pages_write)

    def _on_pages_write_failed(self, failure):
        self._guarded(self._show_pages_write_failed, failure, recover=self._recover_pages_write)

    def _on_pages_write_cancelled(self):
        self._guarded(self._show_pages_write_cancelled, recover=self._recover_pages_write)

    def _on_pages_progress(self, fraction, text):
        self._guarded(self._show_pages_progress, fraction, text, recover=self._recover_pages_write)

    def _show_pages_progress(self, fraction, text):
        self.state.pages.apply_progress(fraction, text)
        self._render_pages()

    def _pages_reload_posts(self):
        """글 목록과 열어 둔 글을 다시 읽는다(읽기만) — Pages 쓰기가 글 상태를 바꿨거나 바꿨을 수 있다. 왜 다시 읽는지 알리는 안내는 남긴다."""
        self.state.posts.start_load(**self.posts_bridge.callbacks())
        self.state.posts.reload_detail(keep_notice=True, **self.post_detail_bridge.callbacks())

    def _pages_after_write(self, todo):
        if todo.get("reload_connection"):
            self.state.pages.start_load(**self.pages_bridge.callbacks())
        if todo.get("reload_list") or todo.get("reload_detail") or todo.get("reload"):
            self._pages_reload_posts()
        self._render_pages()

    def _show_pages_written(self, outcome):
        self._pages_after_write(self.state.pages.apply_write_ok(outcome))

    def _show_pages_write_failed(self, failure):
        self._pages_after_write(self.state.pages.apply_write_failed(failure))

    def _show_pages_write_cancelled(self):
        self._pages_after_write(self.state.pages.apply_write_cancelled())

    def _recover_pages_write(self, error):
        report_unexpected(type(error), "")
        self.state.pages.apply_write_unexpected(error)
        try:
            self._render_pages()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 주소 복사 ----
    def pages_copy(self, kind):
        """`주소 복사` — 비교 화면 주소(`link`)·공개 주소(`url`)를 **셸의 기존 복사 길**(`copy` — 클립보드에 쓰고 다시 읽어 본다)로 복사한다. 앱이 이 주소를 열지 않고 **상태를 바꾸지 않는다**.
        키·토큰 모양이 든 글은 복사하지 않고 이유를 알린다 → 복사했으면 True."""
        text, why = self.state.pages.copy_payload(kind, self.state.posts.detail)
        if text is None:
            self.notify(T[why], "error")
            return False
        if not self.copy(text):
            self.notify(T["pg_copy_failed"], "error")
            return False
        self.notify(T["pg_copied"])
        return True

    # ---- 글 상세의 Pages 구역 — 올리기(계획 읽기 → 확인창 → 올리기) ----
    def _pages_rows(self):
        posts = self.state.posts
        return posts.data.rows if posts.data is not None else ()

    def pages_publish(self):
        """`GitHub 에 올리기` — 먼저 올릴 내용(계획)을 작업 스레드에서 읽는다(읽기뿐 — 아무것도 쓰지 않는다). 계획이 오면 **확인창**이 뜨고(`_pages_confirm_publish`) 거기서 `올리기` 를 눌러야 올라간다."""
        status, _job = self.state.pages.start_plan(self.state.posts.detail, "publish", **self.pages_plan_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    def _pages_confirm_publish(self):
        """올리기 확인창 — 무엇을 올리는지(제목·분야·언어·크기·글 파일·새 가지·올라가는 곳·공개 주소·병합 기다리는 글 개수·본문 앞부분)와 고정 문장 넷을 먼저 보이고, 처음 포커스는 취소다.
        취소·Esc 로 닫으면 '확인창을 보였다' 표식도 거둔다."""
        dialog = self.state.pages.publish_dialog(self.state.posts.detail, self._pages_rows())
        if dialog is None:
            self.notify(T["pg_fail_state"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.pages_publish_confirmed, safe_focus=True, on_cancel=self.state.pages.discard_publish)
        return dialog

    def pages_publish_confirmed(self):
        status, _job = self.state.pages.start_publish(self.state.posts.detail, **self.pages_write_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    def pages_details(self):
        """`자세히 보기` — 병합 기다리는 글의 가지 이름·올린 시각·비교 주소(글자)를 읽는다(읽기뿐 — 누를 때만 이 PC 의 git 을 읽는다)."""
        status, _job = self.state.pages.start_plan(self.state.posts.detail, "details", **self.pages_plan_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    def pages_go_settings(self):
        """`설정으로 가기` — 연결 구역이 있는 설정 화면으로 간다."""
        self.go("settings")

    # ---- 병합 확인·병합하지 않기·공개 주소 확인·옛 기록 되돌리기 ----
    def pages_merge_check(self):
        """`병합했는지 확인` — 누를 때만 도는 읽기(GitHub 에서 합쳤는지 읽어 본다). 시작 때·주기·화면을 열 때 하지 않는다."""
        status, _job = self.state.pages.start_merge_check(self.state.posts.detail, **self.pages_write_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    def pages_abandon(self):
        """`병합하지 않기로 했어요` — **확인창이 먼저**(처음 포커스는 취소). `정리하기` 를 눌러야 시작한다."""
        dialog = self.state.pages.abandon_dialog(self.state.posts.detail)
        if dialog is None:
            self.notify(T["pg_fail_state"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.pages_abandon_confirmed, safe_focus=True, on_cancel=self.state.pages.discard_abandon)
        return dialog

    def pages_abandon_confirmed(self):
        status, _job = self.state.pages.start_abandon(self.state.posts.detail, **self.pages_write_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    def pages_deploy(self):
        """`공개 주소 확인` — 최대 12분 걸릴 수 있고 `중단` 단추가 있다. 확인창은 없다(읽기 접속 — 한 줄 설명이 단추 위에 이미 보인다)."""
        status, _job = self.state.pages.start_deploy(self.state.posts.detail, **self.pages_write_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    def pages_stop(self):
        """`중단` — 취소 신호만 보낸다(하던 요청 한 건은 끝까지 가고 다음 대기 조각에서 멈춘다). 멈춘 뒤에는 글의 상태를 다시 읽어 그린다."""
        if self.state.pages.cancel_deploy():
            self.render()
            return True
        return False

    def pages_legacy(self):
        """`이 PC 의 기록만 되돌리기` — 옛 방식으로 이 PC 에만 기록해 둔 글. **확인창이 먼저**(처음 포커스는 취소)."""
        dialog = self.state.pages.legacy_dialog(self.state.posts.detail)
        if dialog is None:
            self.notify(T["pg_fail_state"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.pages_legacy_confirmed, safe_focus=True, on_cancel=self.state.pages.discard_legacy)
        return dialog

    def pages_legacy_confirmed(self):
        status, _job = self.state.pages.start_legacy(self.state.posts.detail, **self.pages_write_bridge.callbacks())
        self._pages_start_notice(status)
        return status

    def _pages_close_cancel(self):
        """창을 닫을 때 — 지금 도는 일이 **취소할 수 있는 일(공개 주소 확인)** 일 때만 취소 신호를 먼저 보낸다(`closeEvent` 가 글 쓰기 기다림 앞에서 부른다). 올리기·병합 확인 같은 나머지 쓰기에는 보내지 않는다 —
        끝난 일이 '취소' 로 바뀌지 않게, 그리고 끊으면 안 되는 쓰기를 끊지 않게. 신호를 보냈으면 True."""
        return bool(self.state.pages.cancel_deploy()) if self.state.pages.cancellable_running else False
