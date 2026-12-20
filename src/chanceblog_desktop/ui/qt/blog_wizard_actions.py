"""블로그 추가 단계(UXREG-B)의 앱 틀 쪽 동작 — `AppShell` 에 섞어 쓰는 묶음(`BlogWizardActionsMixin`).

단계 규칙은 전부 상태 기계(`ui/core/blog_wizard.py`)와 컨트롤러(`blog_wizard_ctl.BlogWizard`)에 있고 여기에는 없다. 이 묶음은:
  · `블로그 추가` 카드가 단계 판을 열고, 메뉴에 다시 들어오면 첫 단계부터(`restart`) 시작한다.
  · 행동의 `needs` 를 채운다 — `api_card` 는 같은 API 카드 입력 창을 단계 안에서 여는 일(`api_card_make_from_wizard`), `open_url` 은 기존 브라우저 열기 이음(`blogger_opener`, 화면 스레드로 넘기고 `guarded_open` 을 지난다), `text` 는 주소 칸의 글이다. 키 단계는 카드 고르기만 한다(확인 079 ①).
  · 작업 스레드의 결과 알림을 Qt 신호로 화면 스레드에 받아 판을 그 자리에서 갱신하거나(칸 편집 중 커서 유지) 다시 그린다. `exit`(write·blogs)가 오면 그 화면으로 옮긴다.
  · 저장 안 한 입력이 사라지는 이동(다른 메뉴·카드 고르기·기존 방식·앱 닫기)은 확인창을 먼저 보이고, 저장 중이면 옮기지 않는다 — 기존 닫기 확인 차례와 겹치지 않게 이어 붙인다.
기존 종류 고르기·블로그 폼은 fallback 으로 그대로 있고 단계 판의 `기존 방식으로 추가하기` 로 닿는다. 이 파일은 어댑터를 가져오지 않고 네트워크·파일 도구도 없다.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from ..core.blog_wizard_ctl import BlogWizard
from ..core.text import T

WRITE_PRESSES = ("make_key_card", "login", "submit_address", "register", "confirm_blog", "retry", "other_account")


class _WizardBridge(QObject):
    """작업 스레드의 바뀜 알림을 화면 스레드로 넘기는 이음 — 컨트롤러의 `notify` 가 이 신호를 쏜다."""

    changed = Signal()


class BlogWizardActionsMixin:
    # ---- 만들기 ----
    def _init_blog_wizard(self):
        self.blog_wizard_open = False                                        # 단계 판이 오른쪽에 열려 있나
        self._wizard_close_confirmed = False
        self._wizard_fallback = False                                        # 사용자가 기존 방식을 골랐다 — 이번 블로그 관리 방문에서는 자동으로 단계 판을 열지 않는다
        self._wizard_bridge = _WizardBridge(self)
        self._wizard_bridge.changed.connect(self._on_wizard_changed)
        self.blog_wizard = BlogWizard(self.state.blog_wizard_provider, self.state.runner, notify=self._wizard_bridge.changed.emit)

    def blog_wizard_view(self):
        return self.blog_wizard.view()

    # ---- 열기·닫기 ----
    def blog_wizard_open_flow(self):
        """`블로그 추가` 카드 — 단계 판을 첫 단계부터 연다. 이미 열려 있으면 처음부터 다시 시작한다(쓴 내용이 사라지면 확인창이 먼저다)."""
        def open_it():
            self.blog_wizard_open = True
            self._wizard_fallback = False
            self.blog_wizard.send("restart")
            self._render_blogs()
            self._restore_focus("slot:add")
        self._wizard_guard(open_it)

    def blog_wizard_leave(self):
        """단계 판의 나가기 — 판을 닫고 블로그 카드로 돌아간다(쓴 내용이 사라지면 확인창이 먼저다)."""
        def leave():
            self.blog_wizard_open = False
            self._wizard_fallback = True                                     # 일부러 나갔으므로 이번 방문에서는 자동으로 다시 열지 않는다
            self.blog_wizard.send("restart")
            self._render_blogs()
            self._restore_focus("slot:add")
        self._wizard_guard(leave)

    def blog_wizard_fallback(self):
        """기존 방식 — 단계 판을 닫고 기존 종류 고르기를 연다(기존 폼·종류 고르기는 fallback 으로 남는다)."""
        def fallback():
            self.blog_wizard_open = False
            self._wizard_fallback = True
            self.blog_wizard.send("restart")
            self.blog_add_open()
            if not self.state.blogs.picker_shown():
                self._render_blogs()
        self._wizard_guard(fallback)

    def blog_wizard_go_settings(self):
        """키 입력이 닫혀 막혔을 때 알림의 `설정으로 가기` — 설정으로 간다(이동 전용, D1-3). 쓴 내용이 있으면 `go` 의 떠나기 확인이 먼저다."""
        self.go("settings")

    def blog_wizard_maybe_auto_open(self):
        """블로그 관리에 들어왔고 등록한 블로그가 없으면 단계 판을 연다 — 기존 방식·나가기를 고른 이번 방문에서는 열지 않는다."""
        if self.blog_wizard_open or self._wizard_fallback or self.state.page != "blogs":
            return False
        blogs = self.state.blogs
        data = getattr(blogs, "data", None)
        if data is None or getattr(blogs, "state", "") != "normal":
            return False
        if any(slot.registered for slot in data.slots):
            return False
        self.blog_wizard_open = True
        self.blog_wizard.send("restart")
        return True

    def blog_wizard_menu_left(self):
        """블로그 관리를 떠났다 — 다음에 다시 들어오면 첫 단계부터다(떠나기 확인은 이동 전에 끝났다)."""
        self._wizard_fallback = False
        if self.blog_wizard_open:
            self.blog_wizard.send("restart")

    def blog_wizard_menu_entered(self):
        """블로그 관리에 들어왔다 — 열려 있던 단계 판은 첫 단계부터, 등록한 블로그가 없으면 단계 판을 연다."""
        if self.blog_wizard_open:
            self.blog_wizard.send("restart")
        else:
            self.blog_wizard_maybe_auto_open()

    # ---- 사라지는 입력 확인 ----
    def _wizard_leave_check(self):
        """나가기 확인 값 — 상태 기계의 값 그대로다(제출 전 주소 글도 `edit_address` 로 상태에 있어 `leave_check` 가 센다 — 결정 D-1161)."""
        return self.blog_wizard.leave_check() if self.blog_wizard_open else ""

    def _wizard_guard(self, then):
        """단계 판의 쓴 내용이 사라지는 일을 하기 전 — 저장 중이면 막고, 쓴 내용이 있으면 확인창을 먼저 보인다."""
        check = self._wizard_leave_check()
        if check == "saving":
            self.notify(T["blogwiz_leave_saving"])
            return False
        if check == "dirty":
            self.show_dialog(T["blogwiz_title"], T["blogwiz_leave_dirty"], ok=T["blogwiz_leave_ok"], cancel=T["blogwiz_leave_stay"],
                             on_ok=then, safe_focus=True)
            return False
        then()
        return True

    def blog_wizard_close_check(self):
        """앱 닫기 차례에서 묻는 값 — `saving`(기다린다)·`dirty`(확인창)·`""`(그냥 닫아도 된다)."""
        return self._wizard_leave_check()

    def blog_wizard_close_dialog(self, then):
        self.show_dialog(T["blogwiz_title"], T["blogwiz_leave_dirty"], ok=T["blogwiz_close_ok"], cancel=T["blogwiz_leave_stay"],
                         on_ok=then, safe_focus=True)

    def blog_wizard_shutdown(self):
        self.blog_wizard.close()

    # ---- 눌림·편집 ----
    def blog_wizard_press(self, action):
        name = action.get("id")
        if name in WRITE_PRESSES and self.state.save_blocked():              # 복원이 도는 동안은 저장·연결 길을 시작하지 않는다(F030)
            self._notify_restoring()
            return
        needs = action.get("needs") or ""
        if needs == "api_card":
            self.blog_wizard.send(name)                                      # 단계에 '카드 입력 창을 열었다' 고만 알린다(값은 지나가지 않는다)
            self.api_card_make_from_wizard(self.blog_wizard.state.slot)
        elif needs == "open_url":
            self.blog_wizard.send(name, lambda url: self.blogger_opener.open(url))
        elif needs == "text":
            self.blog_wizard.send(name, action.get("text_value") or "")
        else:
            self.blog_wizard.send(name, action.get("value"))
        self._wizard_refresh()

    def blog_wizard_edit(self, field, text):
        self.blog_wizard.send({"address": "edit_address", "name": "edit_name"}.get(field, "edit_number"), text)
        self._wizard_refresh()

    def blog_wizard_redo(self, step):
        self.blog_wizard.send("redo", step)
        self._wizard_refresh()

    def blog_wizard_pick(self, index):
        self.blog_wizard.send("pick_blog", index)
        self._wizard_refresh()

    # ---- 결과 받기(화면 스레드) ----
    def _on_wizard_changed(self):
        self._guarded(self._wizard_changed, recover=lambda error: self.notify(T["job_failed"]))

    def _wizard_changed(self):
        view = self.blog_wizard.view()
        if view.get("exit"):
            self._wizard_exit(view["exit"])
            return
        self._wizard_refresh(view)

    def _wizard_refresh(self, view=None):
        if not self.blog_wizard_open or self.state.page != "blogs":
            return
        view = view if view is not None else self.blog_wizard.view()
        if view.get("exit"):
            self._wizard_exit(view["exit"])
            return
        ui = getattr(self.screen_widget, "blogs_ui", None)
        panel = getattr(ui, "wizard_panel", None) if ui is not None else None
        if panel is not None:
            panel.update(view)                                               # 칸 편집 중이면 그 자리에서만 바꾼다(글·커서 유지)
            self._forget_cached_fingerprint("blogs")                         # 제자리에서 바꾼 위젯 — 캐시 지문을 지워 돌아왔을 때 옛 단계가 남지 않게 한다(Track D 후속, M2)
        else:
            self.render()

    def _wizard_exit(self, where):
        self.blog_wizard_open = False
        self._wizard_fallback = True
        self.state.blogs.start_load(**self.blogs_bridge.callbacks())          # 등록한 블로그가 카드에 바로 보이게 다시 읽는다(읽기만)
        if where == "write":
            self.go("drafts")
        else:
            self._render_blogs()
            self._restore_focus("slot:add")


__all__ = ["BlogWizardActionsMixin"]
