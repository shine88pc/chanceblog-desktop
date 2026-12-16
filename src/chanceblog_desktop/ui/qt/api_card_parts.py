"""설정 'API 카드' 구역의 부품(확인 요청 079 ①) — 카드 하나가 키 하나다(`ApiCard`: 별칭·제공처·칸 이름과 고정된 점·상태·등록 시각·별칭 바꾸기/지우기)와
제공처 고르기 창(`ProviderChooser`: 다섯 제공처 중 하나를 고르면 기존 키 등록 대화상자(`key_parts.KeyDialog`)가 열린다).

화면(`screens.py`)은 뷰모델(`ui/core/api_cards.py`)을 이 부품으로 조립만 한다. **키 값은 이 부품 어디에도 없다** — 칸은 이름과 고정된 점만 보이고
원문·일부 글자·길이를 보이지 않는다. 만들기·지우기·별칭 바꾸기는 기존 키 길(`shell.key_register`·`shell.key_action`)로만 간다.
색·글꼴·크기는 토큰(스타일시트)에서만 오고 인라인 스타일·직접 색을 쓰지 않는다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.text import T
from . import components as UI


class ApiCard(QFrame):
    """키 하나의 카드 — 별칭(제목)·상태 배지·제공처·칸마다 '이름: ••••••••'·등록 시각·행동 단추(별칭 바꾸기·지우기)."""

    def __init__(self, vm, shell):
        super().__init__()
        self.purpose, self.ref = vm["key"], vm["ref"]
        self.setProperty("card", "plain")
        self.setAccessibleName(vm["a11y"])
        self.setMinimumWidth(300)
        self.setMaximumWidth(440)
        column = QVBoxLayout(self)
        column.setContentsMargins(K.SPACE["3"], K.SPACE["3"], K.SPACE["3"], K.SPACE["3"])
        column.setSpacing(K.SPACE["1"])
        head = QHBoxLayout()
        head.setSpacing(K.SPACE["2"])
        self.alias = UI.ElidedLabel(vm["alias"], "body_lg")
        head.addWidget(self.alias, 1)
        head.addWidget(UI.Badge(vm["state"]["tone"], vm["state"]["text"]), 0, Qt.AlignVCenter)
        if vm["sample"]:
            head.addWidget(UI.Badge("muted", T["sample_tag"]), 0, Qt.AlignVCenter)
        column.addLayout(head)
        self.lines = [UI.label(text, "caption", wrap=True) for text in vm["lines"]]
        for line in self.lines:
            column.addWidget(line)
        self.field_lines = [UI.label(field["text"], "body", wrap=True) for field in vm["fields"]]
        for line in self.field_lines:
            column.addWidget(line)
        self.buttons = {}
        for action in vm["actions"]:
            button = UI.Button(action["kind"], action["text"], size="sm", accessible=action["a11y"],
                               focus_key=f"apicard:{self.purpose}:{self.ref}:{action['key']}")
            button.setProperty("action", action["key"])
            button.setEnabled(action["enabled"])
            if not action["enabled"] and action["reason"]:
                UI.with_tooltip(button, action["reason"])
                button.setAccessibleDescription(action["reason"])
            button.clicked.connect(lambda _=False, key=action["key"]: shell.key_action(self.purpose, self.ref, key))
            self.buttons[action["key"]] = button
        if self.buttons:
            column.addWidget(UI.chip_row(list(self.buttons.values())))
        column.addStretch(1)


def api_card_section(vm, shell):
    """'API 카드' 구역 — 제목·설명·만들기 단추·카드들(없으면 빈 안내)·기존 용도 카드 안내. 카드가 폭에 따라 다음 줄로 넘어간다."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(K.SPACE["2"])
    head = QHBoxLayout()
    head.setSpacing(K.SPACE["2"])
    title = UI.label(vm["title"] + (f" · {vm['summary']}" if vm["summary"] else ""), "h3", wrap=True)
    head.addWidget(title, 1)
    create = None
    if vm["create"] is not None:
        info = vm["create"]
        create = UI.Button("primary", info["text"], "plus", accessible=info["a11y"], focus_key="apicard:create")
        create.setEnabled(info["enabled"])
        if not info["enabled"] and info["reason"]:
            UI.with_tooltip(create, info["reason"])
            create.setAccessibleDescription(info["reason"])
        create.clicked.connect(lambda _=False: shell.api_card_create())
        head.addWidget(create, 0, Qt.AlignVCenter)
    column.addLayout(head)
    column.addWidget(UI.label(vm["desc"], "small", wrap=True))
    if vm["create"] is not None and not vm["create"]["enabled"] and vm["create"]["reason"]:
        column.addWidget(UI.label(vm["create"]["reason"], "caption", wrap=True))
    cards = [ApiCard(card, shell) for card in vm["cards"]]
    if cards:
        holder = QWidget()
        flow = UI.FlowLayout(holder, K.SPACE["2"])
        flow.setContentsMargins(0, 0, 0, 0)
        for card in cards:
            flow.addWidget(card)
        column.addWidget(holder)
    if vm["empty"]:
        column.addWidget(UI.label(vm["empty"], "body", wrap=True))
    column.addWidget(UI.label(vm["gemini_note"], "caption", wrap=True))
    column.addWidget(UI.label(vm["fallback"], "caption", wrap=True))
    box.cards, box.create = cards, create
    box.setAccessibleName(vm["a11y"])
    return box


class ProviderChooser(QWidget):
    """제공처 고르기(대화상자 안쪽) — 다섯 제공처를 세로로 보이고 못 고르는 것은 까닭과 함께 꺼 둔다. 고르면 기존 키 입력 창이 열린다."""

    def __init__(self, choices, shell):
        super().__init__()
        self.shell = shell
        self.setAccessibleName(T["apicard_choose_title"])
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(K.SPACE["2"])
        column.addWidget(UI.label(T["apicard_choose_title"], "h2", wrap=True))
        column.addWidget(UI.label(T["apicard_choose_desc"], "body", wrap=True))
        self.buttons = {}
        for choice in choices:
            button = UI.Button("secondary", choice["label"], accessible=choice["label"], focus_key=f"apicard:choose:{choice['key']}")
            button.setEnabled(choice["enabled"])
            if not choice["enabled"] and choice["reason"]:
                UI.with_tooltip(button, choice["reason"])
                button.setAccessibleDescription(choice["reason"])
            button.clicked.connect(lambda _=False, purpose=choice["key"]: shell.api_card_choose(purpose))
            self.buttons[choice["key"]] = button
            column.addWidget(button)
            note = choice["reason"] or choice["note"]
            if note:
                column.addWidget(UI.label(note, "caption", wrap=True))
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_button = UI.Button("ghost", T["apicard_choose_cancel"], accessible=T["apicard_choose_cancel"], focus_key="apicard:choose-cancel")
        self.cancel_button.clicked.connect(shell.close_dialog)
        row.addWidget(self.cancel_button)
        column.addLayout(row)

    def focus_start(self):
        target = next((button for button in self.buttons.values() if button.isEnabled()), self.cancel_button)
        target.setFocus(Qt.OtherFocusReason)
