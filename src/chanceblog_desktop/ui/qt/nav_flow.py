"""공통 이동 규칙(NAV, 결정 D-1050)의 앱 틀 쪽 동작 — `AppShell` 에 섞어 쓰는 묶음(`NavFlowMixin`). 순수 규칙(어느 메뉴의 첫 화면이 무엇인지·어떤 입력이 사라지는지·확인창 글)은 모두 `ui/core/nav_root.py` 와
`AppState` 에 있고, 여기는 그 결과를 화면에 옮기는 일만 한다:

  · `_go_root` — 같은 메뉴를 다시 눌렀다: 상태를 첫 화면으로 되돌린 뒤(`AppState.to_root`) 서랍을 치우고 본문을 맨 위에서 다시 그린다. 초안 작성은 저장한 초안 목록을 다시 읽는다(읽기만).
  · `_show_root_choices` — Seed 서랍·블로그 폼의 세 갈래 확인창(저장 / 저장 안 하고 나가기 / 계속 쓰기). `저장` 은 서랍·폼의 저장 단추와 같은 길(`seed_save`·`seed_create`·`blog_save`)을 부르고, 쓰기가 **성공으로 끝났을 때만**
    첫 화면으로 간다(`_nav_continue` — 입력이 남아 있으면 실패한 것이라 그 자리에서 이유를 본다).
  · `_escape_page` — Esc 로 글 상세는 목록으로, 블로그 종류 고르기는 닫기.
  · `nav_resume_open` — 글 검토 목록 위 `이어서 보기` 를 누르면 방금 보던 글의 상세를 연다(읽기만).
이 파일에는 화면 이동 호출(`go`·`nav`·`navigate`)·파일을 만지는 호출·네트워크·하위 프로세스가 없다 — 이동은 `go` 가 만들어 넘기는 함수로만 한다.
"""
from __future__ import annotations

from PySide6.QtCore import QTimer

from ..core import nav_root
from ..core.text import T


class NavFlowMixin:
    def _init_nav(self):
        """`저장` 으로 시작한 쓰기가 끝났을 때 이어서 할 일을 쥐는 자리와, Seed·블로그 쓰기 다리의 끝 신호 연결 — 연결은 각자의 화면 슬롯(`_on_seeds_written` …)보다 **뒤에** 만들어지고 이어서 할 일은 한 차례 미루어 부르므로 화면이 먼저 새 상태를 받는다."""
        self._nav_after = None                                                              # (메뉴 열쇠, 이어서 할 일) — `저장` 을 눌러 쓰기를 시작했을 때만 있다
        for bridge in (self.seeds_write_bridge, self.blogs_write_bridge):
            bridge.loaded.connect(lambda *_: self._nav_write_ended())
            bridge.failed.connect(lambda *_: self._nav_write_ended())
            bridge.cancelled.connect(lambda *_: self._nav_write_ended())

    # ---- 같은 메뉴를 다시 눌렀다 ----
    def _go_root(self, key, force=False):
        """지금 보는 메뉴의 첫 화면으로 — 상태를 되돌리고(`AppState.to_root`: 사라지는 입력이 있는데 `force` 가 아니면 하지 않는다) 열린 서랍을 치운 뒤 본문을 맨 위에서 다시 그린다 → 갔으면 True."""
        if not self.state.to_root(key, force=force):
            return False
        self.close_drawer_silently()
        self._drawer_return = None
        if key == "drafts":                                                                 # 초안을 지웠으니 저장한 초안 목록을 다시 읽는다(읽기만 — 저장 기능이 없는 공급자는 아무것도 안 한다)
            self._start_saved_list(render=False)
        self._rendered_page = None                                                          # 같은 화면을 다시 그리지만 스크롤은 맨 위로(`render` 는 같은 화면이면 스크롤 자리를 지킨다)
        self.render()
        return True

    def _show_root_choices(self, dialog, leave_now):
        """Seed 서랍·블로그 폼의 세 갈래 확인창 — `저장`(저장이 끝나면 첫 화면으로) / `저장 안 하고 나가기`(입력을 버리고 첫 화면으로) / `계속 쓰기`(취소·Esc 와 같다, 처음 포커스). `leave_now` 는 `go` 가 만들어 넘기는 이동 함수다."""
        key = dialog["root"]
        handlers = {"save": lambda: self._nav_save_then(key, leave_now), "discard": leave_now, "stay": None}
        self.show_choice_dialog(dialog["title"], dialog["body"], [(choice["key"], choice["text"], choice["kind"], handlers[choice["key"]]) for choice in dialog["choices"]], first=dialog["first"])

    def _nav_save_then(self, key, then):
        """세 갈래 확인창의 `저장` — 서랍·폼의 저장 단추와 같은 길을 부르고 쓰기가 시작됐으면 끝나기를 기다렸다 `then`(첫 화면으로)을 부른다. 시작하지 못했으면(칸에 문제가 있다·복원 중이다 …)
        그 길이 이유를 보이고 이 자리에 그대로 남는다."""
        if key == "seed":
            drawer = self.state.seeds.drawer
            status = self.seed_create() if drawer is not None and drawer[0] == "new" else self.seed_save()
        else:
            status = self.blog_save()
        self._nav_after = (key, then) if status == "started" else None

    def _nav_write_ended(self):
        QTimer.singleShot(0, self._nav_continue)                                            # 화면 슬롯(`_show_*_written`)이 먼저 새 상태를 받게 한 차례 미룬다

    def _nav_continue(self):
        """`저장` 으로 시작한 쓰기가 끝났다 — 눈앞의 서랍·폼에 저장하지 않은 입력이 남지 않았을 때(= 저장됐을 때)만 첫 화면으로 간다. 실패했으면(입력이 그대로다) 그 자리에서 이유를 본다.
        Seed·블로그 쓰기 다리가 같은 끝 신호 함수에 걸려 있어서, 다른 다리의 신호가 먼저 와도 **내 쓰기가 아직 돌고 있으면**(쓰는 중에는 `surface_unsaved` 가 False 라 아래 가드가 막지 못한다) 이어서 할 일을 쥔 채 내 끝 신호를 기다린다(검증 Q 권-4)."""
        pending = self._nav_after
        if pending is None:
            return
        key, then = pending
        if (self.state.seeds if key == "seed" else self.state.blogs).busy:
            return
        self._nav_after = None
        if self.state.page == key and not nav_root.surface_unsaved(self.state, key):
            then()

    # ---- Esc ----
    def _escape_page(self):
        """Esc — 열린 대화·서랍이 없을 때 그 화면의 한 단계 위로: 글 검토의 글 상세는 목록으로, 블로그 관리의 종류 고르기는 닫기. 한 일이 있으면 True. 입력이 있는 대화는 각자의 확인 줄 규칙(`escape`)이 먼저다."""
        state = self.state
        if state.page == "posts" and state.posts.open_id is not None:
            self.post_close()
            return True
        if state.page == "blogs" and getattr(self, "blog_wizard_open", False):       # 블로그 추가 단계 판은 Esc 로 닫기(쓴 내용이 사라지면 확인창이 먼저다, UXREG-B)
            self.blog_wizard_leave()
            return True
        if state.page == "blogs" and state.blogs.picking and state.blogs.listed_keys():       # 카드가 하나도 없으면 종류 고르기는 닫을 곳이 없다(처음 화면이다)
            self.blog_add_close()
            return True
        return False

    # ---- 글 검토: 이어서 보기 ----
    def nav_resume_open(self, *_):
        """목록 위 `이어서 보기` — 방금 보던 글의 상세를 연다(읽기뿐 — 받아 둔 검토 결과·고른 플랫폼을 되돌린다)."""
        status, _job = self.state.resume_open(**self.post_detail_bridge.callbacks())
        if status == "started":
            self.render()
            self._restore_focus("post:back")
        elif status == "busy":
            self.notify(T["load_busy"])
        elif status == "unknown":                                                           # 그 글이 목록에서 사라졌다 — 따로 둔 것을 버렸으니 한 줄이 없는 목록으로 다시 그린다
            self.render()
