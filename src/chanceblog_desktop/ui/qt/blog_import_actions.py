"""블로그 관리 Blogger 폼 '내 블로그 가져오기'(INPUTS-2 B, 결정 D-1129)의 앱 틀 쪽 동작 — `AppShell` 에 섞어 쓰는 묶음(`BlogImportActionsMixin`). 눌림을 컨트롤러(`BlogImportController`)로 넘기고
작업 스레드의 결과를 받아 **상자만 그 자리에서** 다시 짠다(폼에 치던 글·한글 조합이 사라지지 않게 — 상자를 그 자리에서 바꿀 수 없을 때만 화면을 다시 그린다).
규칙(가짜 단추 없음·누를 때만 읽기 하나·복원 중 막기·칸 채우기 규칙)은 모두 core 에 있고 여기에는 없다. 이 파일은 어댑터·네트워크·파일 도구를 가져오지 않고 저장도 하지 않는다 — 고르면 칸만 채워지고 저장은 사용자가 '저장' 을 눌러야 한다.
"""
from __future__ import annotations

from ..core.app_state import report_unexpected
from ..core.text import T
from .workers import JobBridge


class BlogImportActionsMixin:
    def _init_blog_import(self):
        """작업 다리 하나 — 목록 읽기는 연결 상태 읽기·블로그 읽기·쓰기와 따로 돈다."""
        bridge = JobBridge(self)
        bridge.loaded.connect(self._on_blog_import_done)
        bridge.failed.connect(self._on_blog_import_failed)
        bridge.cancelled.connect(self._on_blog_import_cancelled)
        self.blog_import_bridge = bridge

    # ---- 눌림 ----
    def blog_import_start(self):
        """`내 블로그 가져오기` — 열려 있는 Blogger 폼의 슬롯으로 읽기 하나를 시작한다(구글에 한 번 묻는다). 시작하지 못하면 이유를 한 줄로만 알린다."""
        slot = self.state.blogs.selected
        status, _job = self.state.blog_import.start(slot, self.state.blogger, **self.blog_import_bridge.callbacks())
        if status == "started":
            self._render_blog_import()
        elif status == "restoring":
            self._notify_restoring()
        elif status == "busy":
            self.notify(T["bg_notice_busy"])
        else:                                                                           # 꺼졌거나 로그인 전 — 단추가 있으면 안 되는 자리라 화면을 다시 맞춘다
            self.render()

    def blog_import_pick(self, index):
        """칩 하나를 골랐다 — 번호 칸(과 비어 있거나 제안인 이름 칸)만 채운다. 저장하지 않는다(파일에 닿지 않는다)."""
        slot = self.state.blogs.selected
        done = self.state.blog_import.pick(slot, index, self.state.blogs, self.state.blogger)
        self._live_blogs()                                                              # 채운 칸·저장 전 표시·단추를 그 자리에서
        self._render_blog_import()                                                      # 고른 칩 표시와 한 줄
        if done:
            self._restore_focus(f"blogs:import:chip:{index}")

    # ---- 화면 ----
    def _render_blog_import(self):
        """상자를 그 자리에서 다시 짠다 — 블로그 관리 화면을 보는 중일 때만. 그 자리에서 못 바꾸면(상자가 새로 생기거나 사라진다) 화면을 다시 그린다."""
        if self.state.page != "blogs" or self.screen_widget is None:                     # 다른 화면을 보는 중이면 값만 받아 두고 그리지 않는다
            return
        from .blog_screen import update_blogs_import
        key = self._focus_key()                                                         # 상자 안에 있던 포커스(단추·칩)는 상자를 바꾸면 사라진다 — 같은 열쇠의 새 부품으로 돌려준다
        if not update_blogs_import(self, self.screen_widget, self.state.blogs_view()):
            self.render()
            return
        if key and key.startswith("blogs:import"):
            self._restore_focus(key)
        self._relayout_timer.start(0)                                                   # 새 부품이 보이고 글꼴이 입혀진 다음 배치를 한 번 더 맞춘다(줄 수가 바뀌는 글·칩 줄)

    # ---- 읽은 것 받기 ----
    def _on_blog_import_done(self, result):
        self._guarded(self._show_blog_import_done, result, recover=self._recover_blog_import)

    def _on_blog_import_failed(self, failure):
        self._guarded(self._show_blog_import_failed, failure, recover=self._recover_blog_import)

    def _on_blog_import_cancelled(self):
        self._guarded(self._show_blog_import_cancelled, recover=self._recover_blog_import)

    def _show_blog_import_done(self, result):
        self.state.blog_import.apply_done(result)
        self._render_blog_import()

    def _show_blog_import_failed(self, failure):
        self.state.blog_import.apply_failed(failure)
        self._render_blog_import()

    def _show_blog_import_cancelled(self):
        self.state.blog_import.apply_cancelled()
        self._render_blog_import()

    def _recover_blog_import(self, error):
        """목록 읽기 슬롯에서 예외가 났다 — 쉬운 문장 한 줄만 남기고(예외 이름만 표준 오류에) 화면은 그대로 둔다."""
        report_unexpected(type(error), error)
        self.state.blog_import.apply_unexpected(error)
        try:
            self._render_blog_import()
        except Exception:
            self.notify(T["job_failed"])
