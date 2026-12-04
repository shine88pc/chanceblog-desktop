"""글 상세 위 진행 안내 고정 줄(`flow_bar.py`)의 앱 틀 쪽 동작 — `AppShell` 에 섞어 쓰는 묶음(`FlowBarMixin`). 순수 규칙(단계·다음 할 일 문장·단추의 글자·켜짐·이유·부를 이름)은 모두 core(`flow_rules.py`·`flow_view.py`)에 있고 여기는 그 값을 화면에 옮기는 일만 한다.

  · `sync_flow_bar` — 글 상세일 때만 고정 줄을 새로 만들어 `flow_host`(스크롤 영역 바로 위 자리)에 놓고, 그 밖의 화면·글 목록에서는 줄을 **치우고 자리를 숨긴다**(남는 부품·빈 자리 없음). 본문보다 **먼저** 만든다 —
    Tab 순서가 `목록으로` → 다음 할 일 단추 → 본문이 되도록(글 검토 화면 함수 `post_screen.posts_screen` 의 첫 줄이 부른다 — 화면 만드는 함수 `screens._posts_builder` 는 NAV 가 못박은 모양 그대로다).
  · `flow_action` — 고정 줄 단추를 눌렀다. 표(`flow_rules.ACTIONS`)가 가리킨 **이미 있는 단추의 일**을 그대로 한다: `call` 은 셸의 같은 메서드를 같은 값으로 부르고(허용 목록 `CALL_TARGETS` 밖의 이름은 부르지 않는다 — 확인창을 건너뛰는 `*_confirmed`·쓰기를 시작하는 `start_*` 는 목록에 없다),
    `goto` 는 아래의 해당 단추(Blogger 카드 안)로 스크롤해 데려가 포커스만 준다(눌러 주는 것이 아니다 — 그 단추의 확인창·입력은 그대로 사용자의 몫). 꺼진 단추는 아무것도 하지 않는다.
  · `flow_bar_refresh` — 글을 고치는 중 칩을 눌렀을 때처럼 화면을 다시 그리지 않고 줄만 바꿔야 할 때.
  · 막다른 길 정리 둘 — `history_open_post`(발행 기록 줄의 `글 열기` → 글 검토에서 그 글의 상세, NAV 의 `이어서 보기` 와 같은 길)·`home_make_draft`(홈 추천 상세의 `이 주제로 초안 만들기` →
    주제 후보 화면의 `이 주제로 만들기` 와 같은 길: 후보 고르기 → 초안 화면 → 초안 만들기). 둘 다 **이미 있는 셸 함수만 부른다**(`history_go_posts`·`nav_resume_open`·`cand_make_draft`) —
    화면 이동을 직접 부르지 않고 새 쓰기 길도 없다(읽기뿐). 읽기가 끝나기를 기다릴 때는 기다리는 글 번호 하나만 쥐고(`_flow_open_wanted`·`_flow_make_wait`) 읽기가 끝나는 곳의 끝에서 이어 간다.
이 파일에는 서비스·파일·네트워크·하위 프로세스·타이머가 없다 — 쓰는 일은 부른 메서드(기존 단추의 길)가 한다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from ..core import flow_rules as fr
from ..core.text import T
from .flow_bar import FlowBar

FOCUS_MARGIN = 48                                                                   # 단추로 스크롤할 때 위아래에 남기는 여백(px) — 고정 줄 아래에 바로 붙지 않게


class FlowBarMixin:
    def _init_flow_bar(self, host, layout):
        """고정 줄의 자리 — 셸이 만든 `flow_host`(본문 스크롤 위)와 그 배치. 처음에는 숨겨 둔다(글 상세를 열 때만 보인다). 기다리는 글 번호 둘도 여기서 비워 둔다."""
        self.flow_bar = None
        self.flow_host = host
        self.flow_host_layout = layout
        self._flow_open_wanted = None                                               # 발행 기록의 `글 열기` 가 글 목록이 읽히기를 기다리는 글 번호(`_posts_opened` 가 비운다)
        self._flow_make_wait = None                                                 # 홈 서랍의 `이 주제로 초안 만들기` 가 후보 목록이 읽히기를 기다리는 후보 번호
        host.setVisible(False)

    def sync_flow_bar(self, flow):
        """고정 줄을 지금 화면 값(`flow` — 글 상세의 `bar_view`, 아니면 None)에 맞춘다 → 만든 줄(없으면 None). 줄은 다시 그릴 때마다 새로 만든다(값이 바뀌면 줄도 바뀐다) — 옛 줄은 부모에서 떼고 지워 `findChildren` 에 남지 않는다."""
        old, self.flow_bar = self.flow_bar, None
        if old is not None:
            old.hide()
            old.setParent(None)
            old.deleteLater()
        if flow is None:
            self.flow_host.setVisible(False)
            return None
        bar = FlowBar(flow, self.post_close, self.flow_action)
        self.flow_host_layout.addWidget(bar)
        bar.show()                                                                  # 이미 보이는 자리에 배치로 넣은 위젯은 Qt 가 큐에 담은 호출로 나중에 보여 준다 — 같은 그리기 끝의 포커스 복원(`_restore_focus`)이 새 줄의 단추를 찾을 때 보이게 바로 보인다(부모에 붙은 뒤라 따로 창이 뜨지 않는다)
        self.flow_bar = bar
        self.flow_host.setVisible(True)
        return bar

    def flow_bar_refresh(self):
        """화면은 그대로 두고 고정 줄만 다시 만든다(글을 고치는 중 칩을 눌러 고른 채널이 바뀌었을 때) — 본문의 `목록으로` 참조도 새 줄의 것으로 바꾼다."""
        if self.state.page != "posts" or self.flow_bar is None:
            return None
        bar = self.sync_flow_bar(self.state.posts_view()["flow"])
        ui = getattr(self.screen_widget, "posts_ui", None)
        if ui is not None and bar is not None:
            ui.back_button = bar.back_button
        return bar

    def flow_action(self, action):
        """고정 줄 단추 — 표가 가리킨 이미 있는 단추의 일을 그대로 한다 → 부른 메서드가 돌려준 값(`goto` 는 데려갔으면 True). 꺼진 단추·표 밖의 이름은 아무것도 하지 않고 None."""
        if not action or not action.get("enabled"):
            return None
        if action.get("mode") == "goto":
            return self._flow_goto(action["target"]) if action["target"] in fr.GOTO_KEYS else None
        if action.get("mode") != "call" or action["target"] not in fr.CALL_TARGETS:
            return None
        return getattr(self, action["target"])(*action.get("args", ()))

    def _flow_goto(self, key):
        """본문 안에서 포커스 열쇠가 `key` 인 켜진 단추를 찾아 스크롤해 보이고 포커스를 준다 → 찾았으면 True."""
        page = self.scroll.widget()
        if page is None:
            return False
        for widget in page.findChildren(QWidget):
            if widget.property("focus_key") == key and widget.isVisibleTo(self) and widget.isEnabled():
                self.scroll.ensureWidgetVisible(widget, 0, FOCUS_MARGIN)
                widget.setFocus(Qt.OtherFocusReason)
                return True
        return False

    # ---- 발행 기록 줄 → 그 글의 상세(U-16) ----
    def history_open_post(self, key):
        """발행 기록 줄의 `글 열기` — 글 검토에서 그 글의 상세를 **`이어서 보기` 와 같은 길**로 연다(읽기뿐): 따로 둔 글(`AppState.history_open`)을 놓고 이미 있는 글 검토 이동(`history_go_posts`)으로 옮긴 뒤
        글 목록이 읽히면(`_flow_after_posts_loaded`) `nav_resume_open` 이 그 글을 연다. 줄이 없거나 옮기지 못했으면 아무것도 열지 않는다 → 열기를 시작했나."""
        state = self.state
        project_id = state.history_open(key)
        if project_id is None:
            return False
        self.history_go_posts()
        if state.page != "posts":                                                   # 옮기지 못했다 — 따로 둔 글은 거둔다(떠날 때 따로 두는 것과 같은 값이라 다음 `이어서 보기` 가 낡은 글을 가리키지 않게)
            state.resume = None
            return False
        if state.posts.loading or state.posts.data is None:
            self._flow_open_wanted = project_id                                     # 옮기면서 목록 읽기가 시작됐다(또는 아직 목록이 없다) — 읽히는 대로 이어서 연다
        else:
            self._flow_open_resume(project_id)                                      # 읽기를 시작하지 못했고(쓰는 중) 받아 둔 목록이 있다 — 그 목록으로 바로 연다
        return True

    def _flow_open_resume(self, project_id):
        """`이어서 보기` 와 같은 길로 그 글을 연다 — 목록에 없는 글이면(지워졌다) 규칙이 따로 둔 것을 버리고, 그때는 왜 안 열렸는지 한 줄로 알린다. 이미 읽는 중이면 `nav_resume_open` 이 알린다."""
        self.nav_resume_open()
        if self.state.posts.open_id != project_id and self.state.resume is None:
            self.notify(T["flow_hist_open_gone"])

    def _flow_after_posts_loaded(self):
        """글 목록 읽기가 끝난 곳의 끝(`_show_posts_loaded`) — 발행 기록의 `글 열기` 가 기다리는 글이 있으면 이어서 연다. 새로 읽는 중이면(받은 목록이 쓰기 전 모습이라 버렸다) 새 목록을 기다린다."""
        wanted = self._flow_open_wanted
        if wanted is None or self.state.posts.loading:
            return
        self._flow_open_wanted = None
        resume = self.state.resume
        if self.state.page == "posts" and self.state.posts.open_id is None and resume is not None and resume.project_id == wanted:
            self._flow_open_resume(wanted)

    # ---- 홈 추천 상세 → 초안 만들기(U-10) ----
    def home_make_draft(self, topic_id):
        """홈 추천 상세(서랍)의 `이 주제로 초안 만들기` — 주제 후보 화면의 `이 주제로 만들기` 와 **같은 길**이다: 후보를 고르고(`candidates.select`) 이미 있는 `cand_make_draft` 가 초안 화면을 열고 초안을 만든다(읽기뿐 — 후보 상태·보관함은 바뀌지 않는다).
        못 켜는 까닭(안전 판정으로 중지된 후보·만드는 중·목록에 없는 주제)은 서랍의 `make` 가 말하고 `cand_make_draft` 가 한 번 더 지킨다. 후보를 아직 읽지 않았으면 먼저 읽고(읽기만) 읽히는 대로 이어서 한다.
        서랍을 연 채 화면을 옮기게 되므로 돌아갈 자리(`_drawer_return`)를 먼저 비운다 — 지워질 홈 줄을 붙잡고 있다가 읽는 잠복 결함 길을 닫는다(`docs/UI_DESIGN_SPEC.md` 13절 (b)) → 초안 화면으로 갔나."""
        state = self.state
        view = state.drawer_view()
        if view is None or view["id"] != topic_id:
            return False
        make = view["make"]
        if not make["enabled"]:
            self.notify(make["why"])
            self.render()                                                           # 서랍의 단추가 지금 값(꺼짐과 까닭)으로 다시 그려지게
            return False
        candidates = state.candidates
        if not candidates.select(topic_id):
            self._flow_make_wait = topic_id                                         # 아직 읽지 않았거나 읽는 중이다 — 읽히는 대로 이어서 한다(`_flow_after_cand_loaded`)
            if candidates.start_load(**self.cand_bridge.callbacks()) is None and not candidates.loading:
                self._flow_make_wait = None                                         # 읽기를 시작하지 못했다(만드는 중) — 기다리지 않고 알린다
                self.notify(T["load_busy"])
            return False
        self._drawer_return = None
        self.cand_make_draft()
        return state.page == "drafts"

    def _flow_after_cand_loaded(self):
        """후보 목록 읽기가 끝난 곳의 끝(`_show_cand_loaded`) — 홈 서랍이 기다리던 주제가 있고 그 서랍이 아직 열려 있으면 이어서 한다(떠났거나 다른 주제를 열었으면 하지 않는다)."""
        wanted, self._flow_make_wait = self._flow_make_wait, None
        if wanted is not None and self.state.page == "home" and self.state.drawer_id == wanted:
            self.home_make_draft(wanted)

    def _flow_after_cand_failed(self, failed):
        """후보 목록 읽기가 실패했거나 취소됐다 — 기다리던 주제는 놓는다. 실패했으면 홈에서는 오류 카드가 안 보이므로 한 줄로 알린다."""
        wanted, self._flow_make_wait = self._flow_make_wait, None
        if wanted is not None and failed and self.state.page == "home":
            self.notify(T["flow_drawer_load_failed"])


__all__ = ["FlowBarMixin"]
