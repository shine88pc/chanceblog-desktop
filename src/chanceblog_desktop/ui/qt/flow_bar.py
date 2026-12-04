"""글 상세 위의 진행 안내 고정 줄(FLOW 갈래, 결정 D-1080 이후) — 뷰모델(`ui/core/flow_view.py` 의 `FlowGuide.bar_view` 가 만든 딕셔너리)을 공통 부품(`components.py`)으로 그리기만 한다.
줄은 **본문 스크롤 밖**에 있다(`shell.flow_host` — 스크롤 영역 바로 위) — 긴 글을 스크롤해도 `목록으로`·지금 단계·다음 할 일·단추 하나가 늘 보인다. 글 상세가 아닌 화면에서는 만들지 않는다(`flow_actions.FlowBarMixin.sync_flow_bar`).

모습 두 가지:
  · `full` — 윗줄(`목록으로` · 글 제목(넘치면 …) · 채널), 단계 줄(✓ 끝남 · ● 지금 · ○ 아직 — 색만이 아니라 글자 모양과 읽기용 이름으로도 갈린다), 다음 할 일 줄(한 문장 + 이미 있는 단추 하나).
  · `minimal` — 글을 읽는 중이거나 못 읽었을 때: `목록으로` 하나뿐이다(단계·단추를 지어내지 않는다).
단추는 새 일을 하지 않는다 — 누르면 `on_action(action)` 으로 그 값(`action`)을 넘기고 셸이 표(`flow_rules.ACTIONS`)가 가리킨 **이미 있는 단추의 일**을 그대로 한다. 꺼진 단추(다른 일 하는 중·고치는 중)는 꺼진 채 이유를 툴팁·읽기용 설명으로 말한다.
글은 모두 일반 글이다(`UI.label`·`UI.Badge`·`UI.ElidedLabel`). 색·글꼴·크기는 토큰·스타일시트(`QFrame#flowbar`)에서만 온다. 이 파일에는 파일·네트워크·서비스 호출이 없다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from . import components as UI

BAR_SPACING = K.SPACE["2"]                                                          # 줄 사이 간격(8) — 고정 줄은 낮아야 본문이 가려지지 않는다


def _stage_badge(item):
    """단계 하나 → 배지(끝남 ok · 지금 info · 아직 muted). 글자 앞의 모양(✓ ● ○)과 읽기용 이름이 색과 따로 상태를 말한다."""
    text = f"{item['mark']} {item['text']}"
    if item["state"] == "done":
        badge = UI.Badge("ok", text)
    elif item["state"] == "now":
        badge = UI.Badge("info", text)
    else:
        badge = UI.Badge("muted", text)
    badge.setAccessibleName(item["a11y"])
    badge.setProperty("flow_stage", item["key"])
    badge.setProperty("flow_state", item["state"])
    return badge


class FlowBar(QFrame):
    """고정 줄 한 장. 부품은 시험과 포커스 복원이 찾도록 속성으로 들고 있는다(`back_button`·`title_label`·`channel_badge`·`stage_badges`·`next_label`·`sentence_label`·`action_button`)."""

    def __init__(self, vm, on_back, on_action):
        super().__init__()
        self.setObjectName("flowbar")
        self.setAccessibleName(vm["a11y"])
        self.vm = vm
        self.back_button = UI.Button("ghost", vm["back"]["text"], accessible=vm["back"]["a11y"], focus_key="post:back")
        self.back_button.clicked.connect(lambda _=False: on_back())
        self.title_label = self.channel_badge = self.stage_row = self.next_label = self.sentence_label = self.action_button = None
        self.stage_badges = []
        row = QHBoxLayout(self)
        margin = K.LAYOUT["page_margin"]
        row.setContentsMargins(margin, K.SPACE["2"], margin, K.SPACE["2"])
        row.setSpacing(0)
        inner = QWidget()                                                           # 넓은 창에서는 본문과 같은 폭으로 제한하고 가운데에 둔다
        inner.setMaximumWidth(K.LAYOUT["content_max"])
        column = QVBoxLayout(inner)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(BAR_SPACING)
        row.addStretch(1)
        row.addWidget(inner, 1000)
        row.addStretch(1)
        head = QHBoxLayout()
        head.setSpacing(K.SPACE["3"])
        head.addWidget(self.back_button, 0, Qt.AlignVCenter)
        column.addLayout(head)
        if vm["mode"] != "full":
            head.addStretch(1)
            return
        self.title_label = UI.ElidedLabel(vm["title"], "h3")                      # 한 줄로 보이고 넘치면 …(전체는 말풍선) — 긴 제목이 줄을 밀어내지 않는다
        head.addWidget(self.title_label, 1, Qt.AlignVCenter)
        self.channel_badge = UI.Badge("muted", vm["channel"])
        head.addWidget(self.channel_badge, 0, Qt.AlignVCenter)
        self.stage_badges = [_stage_badge(item) for item in vm["stages"]]
        self.stage_row = UI.chip_row(self.stage_badges)                              # 폭이 모자라면 다음 줄로 내려간다(가로로 넘치지 않는다)
        self.stage_row.setAccessibleName(vm["stages_a11y"])
        column.addWidget(self.stage_row)
        nextline = QHBoxLayout()
        nextline.setSpacing(K.SPACE["3"])
        self.next_label = UI.label(vm["next_label"], "caption")
        nextline.addWidget(self.next_label, 0, Qt.AlignTop)
        self.sentence_label = UI.label(vm["next"], "body", wrap=True)
        if vm["tone"] == "warn":                                                      # 막히거나 되돌아간 상태 — 색은 문장을 더 돋보이게 할 뿐이고 뜻은 문장이 말한다
            self.sentence_label.set_tone("orange")
        elif vm["tone"] == "ok":
            self.sentence_label.set_tone("green")
        nextline.addWidget(self.sentence_label, 1, Qt.AlignVCenter)
        action = vm["action"]
        if action is not None:
            self.action_button = UI.Button("primary" if action["enabled"] else "secondary", action["text"], accessible=action["a11y"], focus_key=action["focus_key"])
            self.action_button.setEnabled(bool(action["enabled"]))
            if action["why"]:                                                         # 꺼진 이유 — 색만으로 알리지 않는다(툴팁은 키보드 포커스에도 보인다)
                self.action_button.setAccessibleDescription(action["why"])
                UI.with_tooltip(self.action_button, action["why"])
            self.action_button.clicked.connect(lambda _=False: on_action(action))
            nextline.addWidget(self.action_button, 0, Qt.AlignVCenter)
        column.addLayout(nextline)

    def stops(self):
        """Tab 정거장 — 줄 안에서 키보드로 닿는 단추들(`목록으로` → 다음 할 일 단추)."""
        return [button for button in (self.back_button, self.action_button) if button is not None]


__all__ = ["FlowBar"]
