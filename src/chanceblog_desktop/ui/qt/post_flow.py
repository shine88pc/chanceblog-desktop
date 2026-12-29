"""글 검토 화면(글 흐름 1a, 결정 D-620 이후)의 앱 틀 쪽 동작 — `AppShell` 에 섞어 쓰는 묶음(`PostFlowMixin`). 눌림을 컨트롤러(`PostsController`)로 넘기고 작업 스레드의 결과를 받아 화면·대화상자를 다시 그린다.
읽기(목록·글·파일)는 작업 스레드에서 돌고 쓰기(가져오기·검토 시작·승인·승인 취소)는 사용자가 단추를 눌렀을 때만 시작하는 작업 하나다 — 규칙(승인 조건·확인창·낡은 결과·입력 보존·복원 중 막기)은 모두 core 에 있고 여기에는 없다.
입력 대화상자 둘(가져오기·Pages 검토 값)은 앱 틀의 `dialog` 에 얹는다. 어느 길로든(취소·Esc·성공·다른 대화상자로 바뀜) 닫히면 정리 훅이 칸의 글을 비운다. 앱을 닫을 때 가져오기 칸에 입력이 있으면 같은 대화상자 안에서 확인 줄이 먼저다.
글 고치기(POSTEDIT, D-1060)는 대화상자가 아니라 글 상세 안의 편집 모드다(`post_edit_parts.py`) — 이 파일이 `글 고치기`·`저장`·`취소`·`처음 상태로`·세 갈래 확인창(저장 / 저장 안 하고 나가기 / 계속 고치기)·Esc·Ctrl+S 의 눌림을 컨트롤러로 넘긴다.
이 파일에는 파일을 만지는 호출·네트워크·하위 프로세스·표준 출력이 없다 — 서비스는 어댑터(`ui/posts_adapter.py`)만 부른다.
"""
from __future__ import annotations

from PySide6.QtWidgets import QApplication

from ..core import posts_view as pv
from ..core.app_state import report_unexpected
from ..core.posts import PAGES
from ..core.text import T
from .post_edit_parts import apply_status
from .post_package_parts import RecordDialog
from .post_parts import DIALOG_WIDTH, ImportDialog, PagesDialog
from .workers import JobBridge

IMPORT_FILTER = "*.md *.txt"                                                          # 가져올 글 파일의 종류(Markdown·메모장 글)
WRITE_CLOSE_WAIT = 10.0                                                               # 창을 닫을 때 글 쓰기가 돌고 있으면 끝나기를 기다리는 최대 시간(초) — 쓰기는 중간에 끊을 수 없다


class PostFlowMixin:
    # ---- 만들기 ----
    def _init_posts(self):
        """글 검토의 작업 다리 넷 — 목록 읽기·글 읽기·파일 읽기·쓰기가 따로 돈다(홈·설정·다른 화면의 읽기와도 따로다)."""
        self.post_import_form = None                                                  # 열려 있는 '글 가져오기' 대화의 안쪽 부품(없으면 None)
        self.post_pages_form = None                                                   # 열려 있는 'Pages 검토 값' 대화의 안쪽 부품(없으면 None)
        self.post_record_form = None                                                  # 열려 있는 '발행 주소 기록' 대화의 안쪽 부품(없으면 None — 글 흐름 1b)
        self._post_edit_after = None                                                  # 글 고치기 저장이 끝난 뒤 이어서 할 일(확인창에서 `저장` 을 골랐을 때 — 나가기·목록으로·앱 닫기)
        for name, loaded, failed, cancelled in (("posts_bridge", self._on_posts_loaded, self._on_posts_failed, self._on_posts_cancelled),
                                                ("post_detail_bridge", self._on_post_detail_loaded, self._on_post_detail_failed, self._on_post_detail_cancelled),
                                                ("post_source_bridge", self._on_post_source_loaded, self._on_post_source_failed, self._on_post_source_cancelled),
                                                ("post_file_bridge", self._on_post_file_loaded, self._on_post_file_failed, self._on_post_file_cancelled),
                                                ("posts_write_bridge", self._on_posts_written, self._on_posts_write_failed, self._on_posts_write_cancelled)):
            bridge = JobBridge(self)
            bridge.loaded.connect(loaded)
            bridge.failed.connect(failed)
            bridge.cancelled.connect(cancelled)
            setattr(self, name, bridge)

    # ---- 화면 ----
    def _render_posts(self):
        if self.state.page == "posts" or (self.state.page == "drafts" and self.state.write_step >= 3):     # 글쓰기 ③·④ 단계도 글 검토의 상세 부품을 같은 화면에 그린다
            self.render()
            if self.dialog.is_open and (self.post_import_form is not None or self.post_pages_form is not None or self.post_record_form is not None):
                self._trap_focus(True, self.dialog)                                   # 다시 그리면서 새로 생긴 위젯으로 Tab 이 대화상자 밖으로 새지 않게 다시 가둔다

    def _posts_opened(self):
        """글 검토 화면을 열 때마다 목록(과 열어 둔 글)을 읽는다(읽기만 — 파일도 폴더도 만들지 않는다). 쓰는 중이면 읽지 않는다."""
        self._flow_open_wanted = None                                                 # 지난 `글 열기` 가 기다리던 글은 화면을 새로 열면 놓는다(발행 기록의 `글 열기` 는 이 함수가 끝난 **뒤에** 다시 쥔다 — FLOW U-16)
        if self.state.posts.edit_mode and not self.state.posts.pending_edit():
            self.state.posts.edit_reset()                                             # 다른 화면에 갔다 왔다 — 고치던 칸은 이미 없다(떠날 때 고친 곳이 있으면 확인창이 먼저였다)
        self.state.posts.start_load(**self.posts_bridge.callbacks())
        if self.state.posts.open_id is not None:
            self.state.posts.reload_detail(**self.post_detail_bridge.callbacks())

    def reload_posts(self, *_):
        job = self.state.posts.start_load(**self.posts_bridge.callbacks())
        if job is None:
            self.notify(T["load_busy"])
            return False
        self.render()
        return True

    def post_open(self, project_id, *, known=False):
        """글 줄을 눌러 상세를 연다(읽기뿐 — 글을 읽는 동안 '읽는 중' 이 보인다). `known` — 번호를 서비스가 방금 알려 준 글(`그 글 열기`)이라 화면의 목록에 없어도 읽는다. 열 수 없으면 말없이 넘어가지 않고 한 줄로 알린다."""
        status, _job = self.state.posts.start_open(project_id, known=known, **self.post_detail_bridge.callbacks())
        if status == "started":
            self.render()
            self._restore_focus("post:back")
        elif status == "busy":
            self.notify(T["load_busy"])
        else:
            self.notify(T["post_detail_error_title"])                                  # 목록에 없거나 읽을 수 없는 글(`unknown`) — 말없이 아무것도 안 여는 길이 없다(BRIDGE 고침 R1)

    def post_close(self):
        posts = self.state.posts
        if posts.edit_mode:                                                           # 글을 고치는 중이다 — 고친 곳이 있으면 세 갈래 확인창이 먼저고, 없으면 편집 모드를 그만두고 목록으로 간다
            result = posts.request_cancel_edit()
            if result == "ask":
                self._post_edit_ask("leave", ("list", None))
                return
            if result == "busy":
                self.notify(T["post_busy"])
                return
        closed = posts.close_post()
        self.render()
        if closed:
            self._restore_focus("post:row:" + closed)

    def post_reload_detail(self, *_):
        job = self.state.posts.reload_detail(**self.post_detail_bridge.callbacks())
        if job is not None:
            self.render()

    def post_platform(self, key):
        if self.state.posts.select_platform(key):
            if self.state.posts.edit_mode == "editing" and self._post_edit_card() is not None:
                self._post_edit_chips()                                               # 칩 표시와 분량 줄만 그 자리에서 바꾼다 — 화면을 다시 그리면 칸의 커서·되돌리기 기록이 사라진다
                return
            self.render()
            self._restore_focus("post:platform:" + key)

    def post_more(self):
        self.state.posts.show_more()
        self.render()
        self._restore_focus("post:more")

    # ---- 대화상자 도우미 ----
    def _post_present(self, form, title, discard):
        """대화상자에 안쪽 부품을 얹고 연다 — 열려 있던 확인창이 있으면 바뀌고(정리 훅이 불린다), 어느 길로든 닫히면 `discard` 가 칸을 비운다."""
        previous_focus = None if self.dialog.is_open else QApplication.focusWidget()
        self.dialog.clear()
        self.dialog.cleanups.append(discard)
        self.dialog.setAccessibleName(title)
        self.dialog.layout_.addWidget(form)
        form.show()
        if previous_focus is not None:
            self._dialog_return = previous_focus
        self.dialog.present(DIALOG_WIDTH)
        self._trap_focus(True, self.dialog)

    def _post_import_live(self):
        form = self.post_import_form
        return form if form is not None and self.state.posts.import_open and self.dialog.is_open else None

    def _post_pages_live(self):
        form = self.post_pages_form
        return form if form is not None and self.state.posts.pages_open and self.dialog.is_open else None

    def _post_record_live(self):
        form = self.post_record_form
        return form if form is not None and self.state.posts.record_open and self.dialog.is_open else None

    # ---- 가져오기 대화 ----
    def post_import(self):
        """`글 가져오기` — 대화상자를 연다(다른 대화상자가 열려 있거나 쓰는 중이면 열지 않는다). 입력 칸은 비어 있고 아무것도 읽거나 쓰지 않는다."""
        if self.dialog.is_open:
            return None
        if not self.state.posts.open_import():
            self.notify(T["post_busy"])
            return None
        form = ImportDialog(self, self.state.posts)
        self.post_import_form = form
        self._post_present(form, T["post_im_title"], self._post_import_discard)
        form.refresh()
        form.focus_start()
        return form

    def _post_open_bridge(self, title, body):
        """초안 화면에서 온 글로 글 가져오기 대화를 연다(BRIDGE, D-1070) — 제목·본문이 미리 채워져 있고 안내 한 줄('초안 화면에서 보낸 글이에요 …')이 보인다. 열 수 없으면(다른 대화가 열려 있거나 그 사이 쓰기가 시작됐다) 안내만 한다.
        `go('posts', arrive=…)` 가 화면을 옮겨 그린 뒤에 부른다."""
        posts = self.state.posts
        if self.dialog.is_open or not posts.open_bridge():
            self.notify(T["post_busy"])
            return None
        form = ImportDialog(self, posts)
        self.post_import_form = form
        self._post_present(form, T["post_im_title"], self._post_import_discard)
        form.fill(title, body)
        form.refresh()
        form.focus_start()
        return form

    def post_practice(self):
        """`연습용 글 만들기`(BRIDGE, D-1070) — 글 검토 목록의 보조 단추. 대화 없이 고정 연습 글 하나를 **실제 가져오기 서비스**로 만들고 끝나면 그 글의 상세를 보인다. 쓰기 열쇠가 하나라 연타해도 글은 하나다(둘째 누름은 `busy` 안내)."""
        if self.dialog.is_open:
            return None
        status, _job = self.state.posts.start_practice(**self.posts_write_bridge.callbacks())
        self._post_start_notice(status)
        return status

    def post_import_open_same(self):
        """확인 줄의 `그 글 열기` — 이미 있는 같은 글의 상세를 연다(새 글은 만들지 않는다). 가져오기 대화는 닫힌다. 그 글이 화면의 목록에 없어도(목록이 낡았거나 읽지 못했다) 서비스가 알려 준 번호로 연다 —
        열지 못하면 까닭을 알린다(말없이 창만 닫지 않는다)."""
        if self._post_import_live() is None:
            return None
        project_id = self.state.posts.open_same_post()
        if project_id is None:
            return None
        self.close_dialog()                                                           # 정리 훅이 칸을 비운다
        self.post_open(project_id, known=True)                                        # 서비스가 알려 준 번호다 — 화면의 목록에 있는지는 보지 않는다(낡았거나 읽지 못한 목록 때문에 말없이 창만 닫지 않는다)
        return project_id

    def post_import_again(self):
        """확인 줄의 `그래도 새 글로 가져오기` — 같은 글 검사를 건너뛰고 이번에는 가져온다(막지 않는다 — 일부러 하나 더 만들 수 있다)."""
        if self._post_import_live() is None or not self.state.posts.again_import():
            return None
        return self.post_import_start()

    def _post_import_discard(self):
        """대화상자가 닫히거나 바뀔 때 — 제목·본문 칸을 비우고(되돌리기 기록까지) 컨트롤러의 대화 상태를 닫는다. 여러 번 불러도 같다."""
        form, self.post_import_form = self.post_import_form, None
        if form is not None:
            form.discard()
        self.state.posts.close_import()                                               # 앱 닫기를 기다리던 표시도 함께 내려간다

    def post_import_kind(self, key):
        form = self._post_import_live()
        if form is not None and self.state.posts.set_import_kind(key):
            form.refresh()

    def post_import_pick(self):
        """`파일에서 읽기` — 파일 고르기(위치만) → 작업 스레드에서 안전하게 읽기(읽기뿐) → 본문 칸에 채우기. 고르지 않으면 아무 일도 없다."""
        form = self._post_import_live()
        if form is None:
            return None
        path = self._file_picker(self, T["post_im_pick_title"], f"{T['post_im_pick_filter']} ({IMPORT_FILTER})")
        if not path:
            return None
        status, _job = self.state.posts.start_read_file(path, **self.post_file_bridge.callbacks())
        if status == "started":
            form.refresh()
        else:
            self.notify(T["post_busy"])
        return status

    def post_import_start(self):
        """`가져오기` — 칸의 글을 이때 한 번 읽어 컨트롤러에 넘기고 작업 스레드에서 서비스가 검사·저장한다. 실패하면 대화는 열려 있고 칸의 글은 그대로다."""
        form = self._post_import_live()
        if form is None:
            return None
        status, _detail = self.state.posts.start_import(form.title_text(), form.body_text(), **self.posts_write_bridge.callbacks())
        if status == "restoring":
            self._notify_restoring()
        elif status == "busy":
            self.notify(T["post_busy"])
        form.refresh()
        return status

    def post_import_cancel(self):
        """`취소` — 입력이 있으면 닫기 전에 버릴지 먼저 묻는다(같은 대화 안의 확인 줄 — 확인 줄이 떠 있을 때 또 눌러도 닫지 않는다). 없으면 닫는다."""
        form = self._post_import_live()
        if form is None:
            return None
        result = self.state.posts.request_close_import()
        if result == "closed":
            self.close_dialog()
        elif result == "ask":
            form.refresh()
            form.focus_confirm()
        return result

    def post_import_escape(self):
        """Esc — 확인 줄이 떠 있으면 계속 쓰고, 아니면 `취소` 와 같다."""
        form = self._post_import_live()
        if form is None:
            return None
        if self.state.posts.import_ask:
            return self.post_import_discard_no()
        return self.post_import_cancel()

    def post_import_discard_yes(self):
        """`그래도 닫기` — 입력을 버리고 닫는다(앱 닫기를 기다리던 중이면 이어서 앱도 닫는다)."""
        if self._post_import_live() is None:
            return None
        quitting = self.state.posts.import_quit                                       # 정리 훅이 표시를 내리기 전에 읽어 둔다(앱 닫기(X)가 시작한 확인 줄일 때만 참)
        self.state.posts.close_import()
        self.close_dialog()
        if quitting:
            self.close()
        return "closed"

    def post_import_discard_no(self):
        """`계속 쓰기` — 닫기를 그만두고 입력을 이어 간다(앱 닫기를 기다리던 것도 거둔다)."""
        form = self._post_import_live()
        if form is not None:
            self.state.posts.keep_import()
            form.refresh()
            form.focus_start()

    def posts_guard_quit(self):
        """창 닫기(X·Alt+F4)가 왔다 — 가져오기 칸에 입력이 있으면 닫지 않고 같은 대화 안에서 버릴지 먼저 묻는다 → 막았으면 True. 입력이 없으면 False(그대로 닫는다).
        가져오는 중이면 닫지 않고 한 줄로 알린다(쓰기는 끝난 뒤에 다시 닫는다)."""
        posts = self.state.posts
        if posts.edit_dirty:                                                          # 고치던 글이 저장되지 않았다 — 창 닫기도 세 갈래 확인창이 먼저다(POSTEDIT, D-1060)
            if posts.pending_edit():
                self.notify(T["post_busy"])
                return True
            self._post_edit_ask("close", ("close", None))
            return True
        if not posts.has_unsaved():
            return False
        form = self._post_import_live()
        if form is None:                                                              # 대화 부품이 없는데 입력이 있다고 알리는 길 — 일반 확인창으로 묻는다
            dialog = posts.close_dialog()
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=lambda: (posts.close_import(), self.close()), safe_focus=True)
            return True
        if posts.request_quit() == "busy":
            self.notify(T["post_busy"])
            return True
        form.refresh()
        form.focus_confirm()
        return True

    # ---- 글 고치기(POSTEDIT, D-1060) — 글 상세 안의 편집 모드. 원고는 작업 스레드가 글 그대로 읽고, 칸의 글은 컨트롤러가 받아 둔다 ----
    def _post_edit_card(self):
        """지금 그려진 편집 카드 부품(없으면 None) — 글 검토 화면이고 고치는 중일 때만이다."""
        page = self.screen_widget
        ui = getattr(page, "posts_ui", None) if self.state.page == "posts" else None
        frame = getattr(ui, "editor", None)
        return getattr(frame, "edit_card", None) if frame is not None and getattr(frame.edit_card, "title_input", None) is not None else None

    def _post_edit_chips(self):
        """고치는 동안 칩을 눌렀다 — 칩의 눌림 표시와 분량 줄(고른 플랫폼 기준)만 바꾼다."""
        ui = getattr(self.screen_widget, "posts_ui", None)
        review = getattr(ui, "review", None)
        for key, chip in getattr(review, "chips", {}).items():
            chip.setChecked(key == self.state.posts.platform)
        apply_status(self._post_edit_card(), self.state.posts.edit_view())
        self.flow_bar_refresh()                                                   # 위 진행 안내 고정 줄의 채널·단계도 고른 플랫폼을 따른다(화면을 다시 그리지 않고 줄만 바꾼다)

    def post_edit_open(self, where="body_start"):
        """`글 고치기`·`이 글 고치기` — 고칠 글의 원고(제목·본문)를 작업 스레드에서 글 그대로 읽고, 다 읽으면 미리보기 자리에 편집 카드가 들어온다(`where`: 처음 포커스 — 분량이 모자라 열었으면 본문 끝)."""
        status, _job = self.state.posts.start_edit(where, **self.post_source_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "locked":
            self.notify(T["post_fail_edit_locked"])
        elif status == "busy":
            self.notify(T["post_busy"])
        return status

    def post_copy_new(self):
        """`복제해서 새 글로 가져오기` — 원고를 읽어 제목·본문이 채워진 글 가져오기 대화를 연다(같은 제목의 글이 있으면 대화 안에 한 줄 알린다 — 막지는 않는다)."""
        if self.dialog.is_open:
            return None
        status, _job = self.state.posts.start_edit("body_start", True, **self.post_source_bridge.callbacks())
        if status == "started":
            self.render()
        elif status == "busy":
            self.notify(T["post_busy"])
        return status

    def post_edit_changed(self, title, body):
        """칸의 글이 바뀌었다 — 컨트롤러가 글을 받아 두고, 분량 줄·고친 정도·단추의 켜짐만 그 자리에서 바꾼다(화면을 다시 그리지 않는다)."""
        posts = self.state.posts
        if posts.edit_text_changed(title, body):
            apply_status(self._post_edit_card(), posts.edit_view())

    def post_edit_reset(self):
        """`처음 상태로` — 칸을 읽은 그대로의 글로 되돌린다(제목 칸·본문 칸 각각에서 Ctrl+Z 한 번으로 그 칸의 방금 고친 글로 다시 돌아갈 수 있다 — 두 칸 모두 한 번의 편집으로 바꾼다)."""
        posts = self.state.posts
        original = posts.edit_reset_text()
        card = self._post_edit_card()
        if original is None or card is None:
            return None
        card.replace_text(*original)
        apply_status(card, posts.edit_view())
        card.focus_for("body_start")
        return original

    def post_edit_cancel(self):
        """`취소` — 고친 곳이 없으면 편집 모드만 그만두고, 있으면 세 갈래 확인창(저장 / 저장 안 하고 나가기 / 계속 고치기)이 먼저다."""
        result = self.state.posts.request_cancel_edit()
        if result == "closed":
            self.render()
            self._restore_focus("post:edit-open")
        elif result == "ask":
            self._post_edit_ask("cancel", ("cancel", None))
        elif result == "busy":
            self.notify(T["post_busy"])
        return result

    def post_edit_escape(self):
        """Esc — 글을 고치는 중이고 확인창·대화가 떠 있지 않으면 `취소` 와 같다(고친 곳이 있으면 세 갈래 확인창) → 처리했으면 True. 확인창이 떠 있으면 그 창의 Esc 가 먼저다(`계속 고치기`)."""
        if self.dialog.is_open or self.state.page != "posts" or not self.state.posts.edit_mode:
            return False
        self.post_edit_cancel()
        return True

    def post_edit_shortcut(self):
        """Ctrl+S — 글을 고치는 중이면 저장한다 → 처리했으면 True(확인창이 떠 있으면 아무 일도 하지 않는다)."""
        if self.state.page != "posts" or self.state.posts.edit_mode != "editing":
            return False
        if not self.dialog.is_open:
            self.post_edit_save()
        return True

    def post_edit_save(self, after=None, by_choice=False):
        """`저장`(Ctrl+S) — 칸의 글을 이때 한 번 읽어 컨트롤러에 넘긴다. **저장하면 '글 만듦' 으로 돌아가는 플랫폼이 있으면 확인창이 먼저**다(`by_choice` — 세 갈래 확인창의 `저장` 은 그 글에 같은 말이 이미 있어 다시 묻지 않는다).
        `after` 는 저장이 끝난 뒤 이어서 할 일이다. 저장하지 못하면 고친 글은 칸에 그대로 있고 이유가 편집 카드 안에 보인다. **저장이 끝나지 않았으면 안내만 한다**(`PostsController.edit_save_unfinished` — 일감이 도는 중이거나 일감은 끝났지만 결과를 아직 못 받은 틈):
        저장 확인창을 또 띄우지도, 도는 저장의 `after` 를 덮지도, 둘째 저장을 시작하지도 않는다. 이 막은 `저장`·Ctrl+S·세 갈래 확인창의 `저장` 만 닫는다 — 메뉴·Esc·창 닫기가 보는 `pending_edit()` 는 그 틈에 거짓이다(10-9 의 한계)."""
        posts = self.state.posts
        if posts.edit_mode != "editing":
            return None
        if posts.edit_save_unfinished():                                              # 저장이 이미 도는 중이거나 일감은 끝났지만 결과를 아직 못 받은 틈이다(S2-1·S3-1) — 같은 저장 확인창을 또 띄우면 저장이 끝난 뒤에도 그 낡은 창이 남아 `저장` 이 엉뚱한 말을 하고, 틈에서 둘째 저장이 시작되면 첫 저장의 이어서 할 일이 지워진다. 안내만 하고 아무것도 시작하지 않는다
            self.notify(T["post_busy"])
            return "busy"
        if self.dialog.is_open and not by_choice:                                     # 다른 확인창이 떠 있다 — 접근성 동작으로 가려진 `저장` 이 눌려도 그 창이 먼저다(저장 확인을 건너뛰고 저장하지 않는다)
            return "dialog-open"
        card = self._post_edit_card()
        if card is None:
            return self._post_edit_no_card(after)
        title, body = card.title_text(), card.body_text()
        if self.state.save_blocked():
            self._notify_restoring()
            return "restoring"
        posts.edit_text_changed(title, body)
        if not posts.edit_dirty:
            self.notify(T["post_edit_why_clean"])
            return "unchanged"
        dialog = posts.edit_save_dialog()
        if dialog is not None and not by_choice:
            self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=lambda: self._post_edit_start_save(after), safe_focus=True, on_cancel=posts.discard_edit_confirm)
            return "asked"
        return self._post_edit_start_save(after)

    def _post_edit_no_card(self, after):
        """고치던 글을 칸에서 읽을 수 없다(화면에 편집 카드가 없다 — 글 읽기가 실패해 오류 카드가 보이는 중이다) — **저장하지 못하는 `저장` 은 이유를 한 줄로 말한다**. 고친 글은 컨트롤러에 그대로 있고 글을 다시 읽으면
        칸이 돌아온다. 이어서 하려던 일(`after` — 나가기·닫기)은 하지 않았다고 같은 알림이 말한다(말없이 버리지 않는다)."""
        self.state.posts.discard_edit_leave()
        self.notify(T["post_edit_no_card"].format(retry=T["post_retry"]) + (T["post_edit_no_card_after"] if after is not None else ""))
        return "no-card"

    def _post_edit_start_save(self, after):
        posts = self.state.posts
        if posts.edit_mode != "editing":                                              # 확인창이 떠 있는 사이 고치기가 끝났다(저장됨·버림·글이 없어짐) — 낡은 확인창의 `저장` 은 말없이 끝난다. '카드가 없다' 는 문장(R-3)은 고치는 중인데 카드만 화면에 없을 때의 말이다
            return None
        card = self._post_edit_card()
        if card is None:
            return self._post_edit_no_card(after)
        self._post_edit_after = after
        status, _job = posts.start_edit_save(card.title_text(), card.body_text(), **self.posts_write_bridge.callbacks())
        if status == "started":
            self.render()
        else:
            self._post_edit_after = None
            if status == "restoring":
                self._notify_restoring()
            elif status == "busy":
                self.notify(T["post_busy"])
            elif status == "invalid":
                apply_status(card, posts.edit_view())
            elif status == "unchanged":
                self.notify(T["post_edit_why_clean"])
        return status

    def _post_edit_ask(self, kind, after):
        """고친 곳이 저장되지 않았다 — 세 갈래 확인창(처음 포커스는 `저장`, Esc 는 `계속 고치기`)."""
        dialog = self.state.posts.edit_leave_dialog(kind)
        if dialog is not None:
            self._post_edit_leave_choices(dialog, after)

    def _post_edit_leave_choices(self, dialog, after):
        """세 갈래 확인창 — `저장`(저장한 뒤 `after` 를 이어 한다) / `저장 안 하고 나가기`(고친 글을 버리고 `after` 를 이어 한다) / `계속 고치기`(그대로 둔다). 메뉴로 떠나려 할 때(`go`)·앱을 닫을 때·`취소`·`목록으로` 가 함께 쓴다."""
        posts = self.state.posts
        handlers = {"save": lambda: self.post_edit_save(after=after, by_choice=True), "discard": lambda: self._post_edit_discard_then(after), "stay": None}
        self.show_choice_dialog(dialog["title"], dialog["body"], [(choice["key"], choice["text"], choice["kind"], handlers[choice["key"]]) for choice in dialog["choices"]], first=dialog["first"], on_cancel=posts.discard_edit_leave)

    def _post_edit_discard_then(self, after):
        self.state.posts.edit_discard()
        if after[0] == "cancel":
            self.render()
            self._restore_focus("post:edit-open")
        else:
            self._post_edit_continue(after)

    def _post_edit_continue(self, after):
        """고친 곳을 저장했거나 버린 뒤 하려던 일 — 화면 옮기기·목록으로·앱 닫기."""
        kind, payload = after
        if kind == "leave" and payload is not None:
            payload()                                                                 # `go` 가 만들어 둔 이동 함수(`go(key, force=True)`)
        elif kind == "list":
            self.post_close()
        elif kind == "close":
            self.close()

    # ---- 원고를 읽은 결과 받기 ----
    def _on_post_source_loaded(self, source):
        self._guarded(self._show_post_source_loaded, source, recover=self._recover_posts)

    def _on_post_source_failed(self, failure):
        self._guarded(self._show_post_source_failed, failure, recover=self._recover_posts)

    def _on_post_source_cancelled(self):
        self._guarded(self._show_post_source_failed, None, recover=self._recover_posts)

    def _show_post_source_loaded(self, source):
        kind, found = self.state.posts.apply_source(source)
        if kind == "edit":
            self._render_posts()
            card = self._post_edit_card()
            if card is not None:
                if self.state.posts.edit_adopt_readback(card.title_text(), card.body_text()):       # 칸이 글을 조금 바꿔 돌려주면(줄 구분 글자·공백 글자·맨 앞 보이지 않는 글자) 칸의 글이 '고친 곳' 의 기준이다 — 안 쳤는데 고친 곳이 있다고 하지 않는다
                    apply_status(card, self.state.posts.edit_view())
                card.focus_for(self.state.posts.edit_focus)
        elif kind == "copy":
            self._post_open_copy(found)

    def _show_post_source_failed(self, failure):
        result = self.state.posts.apply_source_failed(failure)
        if result == "gone":
            self.state.posts.start_load(**self.posts_bridge.callbacks())              # 글이 사라졌다 — 목록을 다시 읽는다
        if result != "ignored":
            self._render_posts()

    def _post_open_copy(self, source):
        """읽은 원고로 글 가져오기 대화를 연다 — 제목·본문이 미리 채워져 있고 같은 제목의 글이 있으면 대화 안에 한 줄 알린다. 열 수 없으면(다른 대화·쓰는 중) 안내만 한다."""
        posts = self.state.posts
        self._render_posts()
        if self.dialog.is_open or not posts.open_copy():
            self.notify(T["post_busy"])
            return None
        form = ImportDialog(self, posts)
        self.post_import_form = form
        self._post_present(form, T["post_im_title"], self._post_import_discard)
        form.fill(source.title, source.body)
        form.refresh()
        form.focus_start()
        return form

    # ---- 읽은 파일·쓰기 결과 받기 ----
    def _on_post_file_loaded(self, outcome):
        self._guarded(self._show_post_file_loaded, outcome, recover=self._recover_posts_write)

    def _on_post_file_failed(self, failure):
        self._guarded(self._show_post_file_failed, failure, recover=self._recover_posts_write)

    def _on_post_file_cancelled(self):
        self._guarded(self._show_post_file_failed, None, recover=self._recover_posts_write)

    def _show_post_file_loaded(self, outcome):
        form = self._post_import_live()
        replaced = form is not None and form.body_has_text()                          # 이미 친 본문이 있으면 파일의 글로 바뀐다 — 안내 줄이 되돌리는 법을 알린다(Ctrl+Z)
        file = self.state.posts.apply_file(outcome, replaced=replaced)
        if form is not None:
            form.fill(file.name, file.text)                                           # 글은 칸에 채우고 컨트롤러는 쥐지 않는다(`file.name` 은 어댑터가 이미 확장자를 뗀 제목 제안이다)
            form.refresh()
            form.focus_start()

    def _show_post_file_failed(self, failure):
        if failure is not None:
            self.state.posts.apply_file_failed(failure)
        form = self._post_import_live()
        if form is not None:
            form.refresh()

    def post_go_blogs(self):
        """`블로그 관리로 가기` — 네이버 블로그가 아직 등록되지 않았을 때 진행 줄이 부른다. 블로그 관리 화면으로만 간다(새 화면·쓰기 없음, 결정 D-1162)."""
        self.go("blogs")

    # ---- 검토 시작 ----
    def post_review(self, platform):
        """`검토 시작`·`다시 검토` — Pages 는 검토 값 대화를 먼저 열고(분야·언어·대표 이미지 주소), 네이버는 바로 시작한다. 시작하면 서비스가 글을 그 플랫폼용으로 만들어 '검토 중' 으로 보내고 검사 결과를 돌려준다."""
        posts = self.state.posts
        if platform == PAGES:
            if self.dialog.is_open:
                return None
            raw = posts.open_pages()
            if raw is None:
                self.notify(T["post_approve_why_restoring"] if self.state.save_blocked() else T["post_busy"])
                return None
            form = PagesDialog(self, posts, raw)
            self.post_pages_form = form
            self._post_present(form, T["post_pv_title"], self._post_pages_discard)
            form.refresh()
            form.focus_start()
            return form
        status, _job = posts.start_review(platform, None, **self.posts_write_bridge.callbacks())
        self._post_start_notice(status)
        return status

    def _post_start_notice(self, status):
        """쓰기를 시작하려다 못 시작했을 때의 한 줄 안내, 시작했으면 '하는 중' 모습으로 다시 그린다."""
        if status == "started":
            self.render()
        elif status == "restoring":
            self._notify_restoring()
        elif status == "profile":
            self.notify(T["post_fail_profile"])
        elif status in ("state", "refused", "unconfirmed"):
            self.notify(T["post_fail_state"])
        elif status == "busy":
            self.notify(T["post_busy"])
        elif status == "editing":
            self.notify(T["post_edit_busy"])

    def _post_pages_discard(self):
        """Pages 값 대화가 닫히거나 바뀔 때(어느 길로든) — 칸의 값을 한 번 읽어 컨트롤러에 맡기고(이 앱을 연 동안만 기억한다 — 키 모양이 든 값은 기억하지 않는다) 칸을 비운다. 여러 번 불러도 같다."""
        form, self.post_pages_form = self.post_pages_form, None
        raw = None
        if form is not None:
            try:
                raw = form.values()
            except RuntimeError:                                                      # 이미 지워진 부품 — 기억할 값이 없다
                raw = None
            form.discard()
        self.state.posts.close_pages(raw)

    def post_pages_start(self):
        """Pages 값 대화의 `검토 시작` — 칸의 값을 이때 한 번 읽어 검사하고(문제가 있으면 서비스를 부르지 않고 칸 옆에 문장) 작업 스레드에서 검토를 시작한다."""
        form = self._post_pages_live()
        if form is None:
            return None
        status, _detail = self.state.posts.start_review(PAGES, form.values(), **self.posts_write_bridge.callbacks())
        form.refresh()
        if status == "invalid":
            form.focus_problem()
        elif status == "started":
            self.render()
        else:
            self._post_start_notice(status)
        return status

    def post_pages_cancel(self):
        if self._post_pages_live() is not None and not self.state.posts.busy:
            self.close_dialog()

    # ---- 승인·승인 취소 ----
    def post_approve(self):
        """`승인하기` — 승인할 수 있을 때만 **확인창**을 먼저 띄운다(처음 포커스는 취소). '승인' 을 눌러야 시작하고 취소·Esc 로 닫으면 '확인창을 보였다' 표시도 거둔다."""
        posts = self.state.posts
        if self.state.save_blocked():
            self._notify_restoring()
            return None
        dialog = posts.approve_dialog()
        if dialog is None:
            _ok, why = posts.approval()
            self.notify(T[why] if why else T["post_busy"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.post_approve_confirmed, safe_focus=True, on_cancel=posts.discard_approve)
        return dialog

    def post_approve_confirmed(self):
        status, detail = self.state.posts.start_approve(**self.posts_write_bridge.callbacks())
        if status == "refused":
            self.notify(T[detail] if detail else T["post_fail_state"])
            self.render()
        else:
            self._post_start_notice(status)
        return status

    def post_revoke(self):
        """`승인 취소` — 검토 중으로 되돌린다(되돌릴 수 있는 일이라 확인창은 없다)."""
        status, _job = self.state.posts.start_revoke(**self.posts_write_bridge.callbacks())
        self._post_start_notice(status)
        return status

    def post_approve_similarity(self):
        """`그래도 승인하기` — 두 블로그 글이 많이 비슷한 것을 알고도 승인한다(글 흐름 1b, D-646). 막힘이 유사도 하나뿐일 때만 **센 확인창**이 먼저 뜨고(처음 포커스는 취소), `그래도 승인` 을 눌러야 시작한다.
        취소·Esc 로 닫으면 '확인창을 보였다' 표시도 거둔다."""
        posts = self.state.posts
        if self.state.save_blocked():
            self._notify_restoring()
            return None
        dialog = posts.similarity_dialog()
        if dialog is None:
            _ok, why = posts.similarity_approval()
            self.notify(T[why] if why else T["post_busy"])
            return None
        self.show_dialog(dialog["title"], dialog["body"], ok=dialog["ok"], cancel=dialog["cancel"], on_ok=self.post_approve_similarity_confirmed, safe_focus=True, on_cancel=posts.discard_approve)
        return dialog

    def post_approve_similarity_confirmed(self):
        status, detail = self.state.posts.start_approve(similarity=True, **self.posts_write_bridge.callbacks())
        if status == "refused":
            self.notify(T[detail] if detail else T["post_fail_state"])
            self.render()
        else:
            self._post_start_notice(status)
        return status

    # ---- 복사용 패키지(글 흐름 1b) — 복사 단추는 클립보드뿐이고 상태를 바꾸지 않는다 ----
    def post_copy(self, kind):
        """복사 단추(`title`·`body`·`tags`·`all`)와 `주소 복사`(`url`) — 컨트롤러가 정한 글을 **셸의 기존 복사 길**(`copy` — 클립보드에 쓰고 다시 읽어 본다)로 보낸다. 네이버에 접속하지 않고 **상태를 바꾸지 않는다**
        (`복사했어요` 를 눌러야 복사함이 된다). 키·토큰 모양이 든 글은 복사하지 않고 이유를 알린다 → 복사했으면 True."""
        text, why = self.state.posts.copy_payload(kind)
        if text is None:
            self.notify(T[why], "error")
            return False
        if not self.copy(text):
            self.notify(T["post_pkg_copy_failed"], "error")
            return False
        self.notify(T["post_published_copied"] if kind == "url" else T[pv.COPY_TEXT[kind][2]])
        return True

    def post_copied(self):
        """`복사했어요` — 복사 준비됨 → 복사함(사람이 눌러야만 바뀐다)."""
        status, _job = self.state.posts.start_copied(True, **self.posts_write_bridge.callbacks())
        self._post_start_notice(status)
        return status

    def post_uncopied(self):
        """`복사 표시 취소` — 복사함 → 복사 준비됨."""
        status, _job = self.state.posts.start_copied(False, **self.posts_write_bridge.callbacks())
        self._post_start_notice(status)
        return status

    # ---- 발행 주소 기록 대화(글 흐름 1b) ----
    def post_record(self):
        """`발행 주소 기록` — 창 안 대화상자를 연다(복사함에서만, 다른 대화상자가 열려 있거나 쓰는 중이면 열지 않는다). 주소 칸은 비어 있고 아무것도 읽거나 쓰지 않는다."""
        if self.dialog.is_open:
            return None
        if not self.state.posts.open_record():
            self.notify(T["post_approve_why_restoring"] if self.state.save_blocked() else T["post_busy"])
            return None
        form = RecordDialog(self, self.state.posts)
        self.post_record_form = form
        self._post_present(form, T["post_rec_title"], self._post_record_discard)
        form.refresh()
        form.focus_start()
        return form

    def _post_record_discard(self):
        """대화상자가 닫히거나 바뀔 때(어느 길로든) — 주소 칸을 비우고 컨트롤러의 대화 상태를 닫는다. 여러 번 불러도 같다."""
        form, self.post_record_form = self.post_record_form, None
        if form is not None:
            form.discard()
        self.state.posts.close_record()

    def post_record_start(self):
        """`기록` — 칸의 주소를 이때 한 번 읽어 컨트롤러가 검사한다(걸리면 서비스를 부르지 않고 칸 옆에 이유). 통과하면 작업 스레드에서 어댑터가 서비스를 부르기 전에 같은 규칙으로 다시 거르고(화면을 건너뛰는 호출도 막는다) 서비스가 자기 기준으로 한 번 더 거른 뒤 기록한다. 실패하면 대화는 열려 있고 칸의 글은 그대로다."""
        form = self._post_record_live()
        if form is None:
            return None
        status, _detail = self.state.posts.start_record(form.value(), **self.posts_write_bridge.callbacks())
        form.refresh()
        if status == "invalid":
            form.focus_problem()
        elif status == "started":
            self.render()
        else:
            self._post_start_notice(status)
        return status

    def post_record_cancel(self):
        if self._post_record_live() is not None and not self.state.posts.busy:
            self.close_dialog()

    # ---- 읽기 결과 받기 ----
    def _on_posts_loaded(self, data):
        self._guarded(self._show_posts_loaded, data, recover=self._recover_posts)

    def _on_posts_failed(self, failure):
        self._guarded(self._show_posts_failed, failure, recover=self._recover_posts)

    def _on_posts_cancelled(self):
        self._guarded(self._show_posts_cancelled, recover=self._recover_posts)

    def _show_posts_loaded(self, data):
        if not self.state.posts.apply_loaded(data):                                   # 읽는 동안 쓰기가 끝났다 — 쓰기 전 목록이라 버리고 다시 읽는다
            self.state.posts.start_load(**self.posts_bridge.callbacks())
        self._render_posts()
        self._flow_after_posts_loaded()                                               # 발행 기록의 `글 열기` 가 목록이 읽히기를 기다렸다면 이어서 연다(FLOW U-16)

    def _show_posts_failed(self, failure):
        self.state.posts.apply_load_failed(failure, self.clock.now())
        self._render_posts()

    def _show_posts_cancelled(self):
        self.state.posts.apply_cancelled()
        self._render_posts()

    def _on_post_detail_loaded(self, detail):
        self._guarded(self._show_post_detail_loaded, detail, recover=self._recover_posts)

    def _on_post_detail_failed(self, failure):
        self._guarded(self._show_post_detail_failed, failure, recover=self._recover_posts)

    def _on_post_detail_cancelled(self):
        self._guarded(self._render_posts, recover=self._recover_posts)

    def _show_post_detail_loaded(self, detail):
        posts = self.state.posts
        if posts.apply_detail(detail):
            self._render_posts()
        elif detail is not None and detail.project_id == posts.open_id and posts.is_stale(detail):
            posts.reload_detail(keep_notice=True, **self.post_detail_bridge.callbacks())   # 읽는 동안 쓰기가 끝났다 — 쓰기 전 모습이라 버리고 다시 읽는다(방금 쓰기 결과를 알린 안내는 남긴다)

    def _show_post_detail_failed(self, failure):
        posts = self.state.posts
        result = posts.apply_detail_failed(failure, self.clock.now())
        if result == "ignored":
            return
        if result == "gone":
            posts.start_load(**self.posts_bridge.callbacks())                          # 글이 사라졌다 — 목록을 다시 읽는다
        elif result == "stale":
            posts.reload_detail(keep_notice=True, **self.post_detail_bridge.callbacks())   # 읽는 동안 쓰기가 끝났다 — 다시 읽는다
            return
        self._render_posts()

    def _recover_posts(self, error):
        """글 검토 슬롯에서 예외가 났다 — 받아 둔 값을 버리고 쉬운 문장의 오류 상태로(예외 이름만 진단 정보에). 오류 화면마저 못 그리면 안내만 한다."""
        report_unexpected(type(error), error)
        self.state.posts.apply_unexpected(error, self.clock.now())
        try:
            self._render_posts()
        except Exception:
            self.notify(T["job_failed"])

    # ---- 쓰기 결과 받기 ----
    def _on_posts_written(self, outcome):
        self._guarded(self._show_posts_written, outcome, recover=self._recover_posts_write)

    def _on_posts_write_failed(self, failure):
        self._guarded(self._show_posts_write_failed, failure, recover=self._recover_posts_write)

    def _on_posts_write_cancelled(self):
        self._guarded(self._show_posts_write_failed, None, recover=self._recover_posts_write)

    def _show_posts_written(self, outcome):
        todo = self.state.posts.apply_write_ok(outcome)
        write_flow = self.state.page == "drafts" and self.state.write_step >= 2       # 단일 스텝 글쓰기 ③·④ — 같은 화면 안에서 글 검토 결과를 받는다
        if outcome.kind == "same":                                                    # 같은 글이 이미 있다 — 새 글은 만들지 않았다. 대화는 그대로 두고 확인 줄(`그 글 열기`·`그래도 새 글로 가져오기`)만 보인다(BRIDGE, D-1070)
            if write_flow and self.post_import_form is None:                         # 단일 스텝 — 대화 없이 이미 있는 같은 글을 열어 ③ 단계로 간다
                project_id = self.state.posts.open_same_post()
                if project_id is not None:
                    self.state.write_step = 3
                    self.state.posts.start_open(project_id, known=True, **self.post_detail_bridge.callbacks())
                    self.render()
                    return
            self._render_posts()
            form = self._post_import_live()
            if form is not None:
                form.refresh()
                form.focus_same()
            return
        self._post_close_finished_forms()                                             # 가져왔다·검토를 시작했다 — 대화를 닫고(정리 훅이 칸을 비운다) 그 글의 상세를 보인다
        if todo.get("reload_list"):
            self.state.posts.start_load(**self.posts_bridge.callbacks())
        if write_flow and outcome.kind in ("imported", "reviewed", "approved", "revoked", "copied", "uncopied", "recorded", "edited"):
            if outcome.kind == "imported":
                blog = self.state.drafts.result.blog if self.state.drafts.result is not None else ""
                if blog in ("naver_a", "naver_b"):                                # 방금 만든 초안의 네이버 블로그로 검토한다 — 기본값(꺼진 GitHub Pages) 대신 쓸 수 있는 길로
                    notice = self.state.posts.notice
                    self.state.posts.select_platform(blog)
                    self.state.posts.notice = notice
                self.state.write_step = 3
            else:
                self.state.write_sync_after_posts(outcome.kind)
            self.render()
            self._restore_focus({"imported": "post:review", "reviewed": "post:approve", "approved": "post:copied", "revoked": "post:review", "copied": "post:record", "uncopied": "post:copied", "recorded": "post:copy:url", "edited": "post:review"}.get(outcome.kind, ""))
            return
        self._render_posts()
        self._restore_focus({"imported": "post:back", "reviewed": "post:approve", "approved": "post:revoke", "revoked": "post:review", "copied": "post:record", "uncopied": "post:copied", "recorded": "post:copy:url", "edited": "post:review"}.get(outcome.kind, ""))
        if outcome.kind == "edited":
            after, self._post_edit_after = self._post_edit_after, None                # 확인창에서 `저장` 을 골랐다면 저장이 끝난 뒤 이어서 나간다·닫는다
            if after is not None:
                self._post_edit_continue(after)

    def _show_posts_write_failed(self, failure):
        self._post_edit_after = None                                                  # 저장하지 못했다 — 나가려던 일은 그만두고 고친 글은 칸에 그대로 둔다
        todo = self.state.posts.apply_write_failed(failure)
        for form in (self._post_import_live(), self._post_pages_live(), self._post_record_live()):
            if form is not None:
                form.refresh()                                                        # 이유는 대화 안에 보이고 칸의 글은 그대로다
        self._post_close_finished_forms()
        if todo.get("reload"):                                                        # 글이 바뀌었거나 사라졌거나 상태가 달라졌다 — 최신 모습을 다시 읽는다(읽기만)
            self.state.posts.start_load(**self.posts_bridge.callbacks())
            self.state.posts.reload_detail(keep_notice=True, **self.post_detail_bridge.callbacks())   # 왜 다시 읽는지 알리는 안내('글이 바뀌었어요 …')는 남긴다
        self._render_posts()

    def _post_close_finished_forms(self):
        """컨트롤러가 대화를 이미 닫은(가져오기 성공·검토 시작 성공·낡음) 뒤에도 대화 부품이 남아 있으면 닫는다 — 정리 훅이 칸을 비운다. 대화상자가 이미 다른 것으로 바뀌었으면 훅만 부른다."""
        finished = (self.post_import_form is not None and not self.state.posts.import_open) or (self.post_pages_form is not None and not self.state.posts.pages_open) or (self.post_record_form is not None and not self.state.posts.record_open)
        if not finished:
            return
        if self.dialog.is_open:
            self.close_dialog()
            return
        if self.post_import_form is not None and not self.state.posts.import_open:
            self._post_import_discard()
        if self.post_pages_form is not None and not self.state.posts.pages_open:
            self._post_pages_discard()
        if self.post_record_form is not None and not self.state.posts.record_open:
            self._post_record_discard()

    def _recover_posts_write(self, error):
        report_unexpected(type(error), "")
        self.state.posts.apply_write_unexpected(error)
        try:
            self._post_close_finished_forms()                                         # 컨트롤러가 이미 닫은 대화의 부품이 남아 있으면 닫는다(안 그러면 Esc·단추가 모두 무동작인 대화가 남는다)
            self._render_posts()
        except Exception:
            self.notify(T["job_failed"])

    def _posts_close_wait(self):
        """창을 닫을 때 글 쓰기가 돌고 있으면 끝나기를 기다린다(한 트랜잭션이라 중간에 끊지 않는다)."""
        if self.state.posts.busy:
            job = self.state.runner.job(pv.WRITE_KEY)
            if job is not None:
                job.join(WRITE_CLOSE_WAIT)
