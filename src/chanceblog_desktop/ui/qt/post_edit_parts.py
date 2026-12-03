"""글 고치기(POSTEDIT, 결정 D-1060 이후)의 편집 카드 — 글 상세 안에서 미리보기 카드 **자리**에 들어간다(대화상자가 아니다). 뷰모델(`ui/core/posts_view.py` 의 `PostsController.edit_view` 가 만든 딕셔너리)을 공통 부품(`components.py`)과
글 칸(`draft_parts.py` 의 `TextArea`·`TitleInput`)으로 조립하기만 한다 — 어느 상태에서 고칠 수 있는지·분량 줄의 값·확인창은 모두 core 에 있다. 이 파일에는 파일을 만지는 호출·네트워크·하위 프로세스·서비스 가져오기가 없다.

**글은 칸에 있다가 컨트롤러가 받아 둔다**: 글을 칠 때마다 `shell.post_edit_changed(제목, 본문)` 이 컨트롤러에 글을 넘기고(화면을 다시 그려도 칸에 다시 채우려고), 글자 수·고친 정도 줄만 이 카드에서 그 자리에서 바꾼다(`apply_status` — 화면 전체를 다시 그리지 않으니
커서·한글 조합·되돌리기 기록이 사라지지 않는다). 칸은 평문뿐이고 Tab 은 글자가 아니라 다음 칸으로 간다. 눌리는 모든 것은 Tab·Enter·Space 로 쓸 수 있고 접근 이름을 가진다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QWidget

from ..core import tokens as K
from . import components as UI
from .draft_parts import TextArea, TitleInput

BODY_MIN_HEIGHT = 320                                                           # 본문 편집기의 최소 높이(화면 전체가 스크롤되므로 초안 화면(440)보다 낮게 — 분량 줄·단추가 편집기 바로 아래에 이어진다)
TONES = {"green": "green", "orange": "orange", "red": "red", "slate": "slate"}   # 분량 줄의 색 — 색만으로 말하지 않는다(문장이 늘 함께 있다)


class EditCard:
    """한 번 그린 편집 카드의 부품들 — 글을 치는 동안 그 자리에서 바꾸려고 들고 있는다."""

    def __init__(self, frame):
        self.frame = frame
        self.title_input = self.body_input = None
        self.amount = self.amount_note = self.state = self.message = self.saving = None
        self.save_button = self.cancel_button = self.reset_button = None

    # ---- 칸의 글 ----
    def title_text(self):
        return self.title_input.text() if self.title_input is not None else ""

    def body_text(self):
        return self.body_input.toPlainText() if self.body_input is not None else ""

    def replace_text(self, title, body):
        """`처음 상태로` — 칸의 글을 바꾼다. 제목 칸·본문 칸 모두 **한 번의 편집으로** 바꿔(전체 선택 뒤 끼워 넣기) 칸마다 Ctrl+Z 한 번으로 그 칸의 방금 고친 글로 돌아갈 수 있다
        (`QLineEdit.setText` 는 되돌리기 기록을 지운다 — 그래서 제목도 `insert` 로 바꾼다). 이미 같은 글이면 그 칸은 건드리지 않는다(되돌려도 달라지는 것이 없는 되돌리기 한 걸음이 쌓이지 않게)."""
        if self.title_input is None:
            return
        if self.title_input.text() != title:
            self.title_input.blockSignals(True)                                  # `insert` 는 `textEdited` 를 보낸다 — 컨트롤러는 이미 처음 글을 쥐고 있어서 (처음 제목, 고친 본문) 을 되돌려 받지 않게 막는다
            try:
                self.title_input.selectAll()
                self.title_input.insert(title)
            finally:
                self.title_input.blockSignals(False)
        if self.body_input.toPlainText() != body:
            self.body_input.selectAll()
            self.body_input.insertPlainText(body)

    def focus_for(self, where):
        """처음 포커스 — 제목 칸이거나 본문 칸의 앞·끝(분량이 모자라 열었으면 글을 이어 쓰도록 끝)이다."""
        if self.title_input is None:
            return
        if where == "title":
            self.title_input.setFocus(Qt.OtherFocusReason)
            return
        self.body_input.moveCursor(QTextCursor.End if where == "body_end" else QTextCursor.Start)
        self.body_input.setFocus(Qt.OtherFocusReason)
        self.body_input.ensureCursorVisible()

    def wipe(self):
        """카드가 지워질 때 — 칸의 글과 되돌리기 기록을 지운다(키가 들어 있던 글이 되돌리기 기록에 남지 않게). 여러 번 불러도 같다."""
        try:
            if self.title_input is not None:
                self.title_input.blockSignals(True)
                UI.wipe_input(self.title_input)
            if self.body_input is not None:
                self.body_input.blockSignals(True)
                self.body_input.set_value("")
                self.body_input.document().clearUndoRedoStacks()
        except RuntimeError:                                                     # 이미 지워진 부품
            pass


def _status_label():
    label = UI.label("", "small", wrap=True)                                    # 역할은 글자 리터럴로 쓴다(변수로 넘기면 문장 색 시험이 못 본다)
    label.setVisible(False)
    return label


def _caption_label():
    label = UI.label("", "caption", wrap=True)
    label.setVisible(False)
    return label


def _show(label, text, tone=None):
    label.set_text(text)
    if tone:
        label.set_tone(TONES.get(tone, "slate"))
    label.setVisible(bool(text))


def apply_status(card, vm):
    """글을 칠 때·저장이 끝났을 때 — 분량 줄·고친 정도·이유·단추의 켜짐을 그 자리에서 바꾼다(칸은 건드리지 않는다)."""
    if card is None or card.amount is None:
        return
    amount = vm["amount"]
    _show(card.amount, amount["text"], amount["tone"])
    card.amount.setAccessibleName(amount["a11y"])
    _show(card.amount_note, amount["note"])
    _show(card.state, vm["state_text"])
    _show(card.message, vm["message"], "red")
    _show(card.saving, vm["saving"], "slate")
    card.save_button.setEnabled(bool(vm["save"]["enabled"]))
    card.save_button.setAccessibleDescription(vm["save"]["why"])
    if vm["save"]["why"]:
        UI.with_tooltip(card.save_button, vm["save"]["why"])
    else:
        card.save_button.setToolTip("")
    card.reset_button.setEnabled(bool(vm["reset"]["enabled"]))
    card.cancel_button.setEnabled(bool(vm["cancel"]["enabled"]))
    for box in (card.title_input, card.body_input):
        box.setReadOnly(bool(vm["readonly"]))


def edit_card(shell, vm):
    """편집 카드 — 읽는 중이면 자리 표시와 `취소`, 고치는 중이면 제목 칸·본문 칸·분량 줄·고친 정도·단추 셋(`처음 상태로`·`취소`·`저장`). 주요 단추는 `저장` 하나다."""
    frame, inner = UI.Card((K.SPACE["6"], K.SPACE["5"], K.SPACE["6"], K.SPACE["5"]))
    inner.setSpacing(K.SPACE["3"])
    frame.setAccessibleName(vm["a11y"])
    frame.setProperty("post_part", "edit")
    card = EditCard(frame)
    frame.edit_card = card
    inner.addWidget(UI.label(vm["title"], "h2"))
    if vm["mode"] == "reading":
        inner.addWidget(UI.Skeleton(3, vm["loading"]["a11y"]))
        inner.addWidget(UI.label(vm["loading"]["text"], "sub"))
        card.cancel_button = UI.Button("secondary", vm["cancel"]["text"], accessible=vm["cancel"]["a11y"], focus_key="post:edit-cancel")
        card.cancel_button.clicked.connect(lambda _=False: shell.post_edit_cancel())
        row = QHBoxLayout()
        row.addWidget(card.cancel_button)
        row.addStretch(1)
        inner.addLayout(row)
        return frame
    inner.addWidget(UI.label(vm["intro"], "small", wrap=True))
    inner.addWidget(UI.label(vm["title_label"], "small"))
    card.title_input = TitleInput(vm["title_a11y"])
    card.title_input.setProperty("focus_key", "post:edit-title")
    card.title_input.setMaxLength(int(vm["title_max"]))
    card.title_input.setText(vm["title_value"])
    inner.addWidget(card.title_input)
    inner.addWidget(UI.label(vm["title_hint"], "caption", wrap=True))
    inner.addWidget(UI.label(vm["body_label"], "small"))
    card.body_input = TextArea(vm["body_a11y"], min_height=BODY_MIN_HEIGHT, focus_key="post:edit-body")
    card.body_input.set_value(vm["body_value"])
    inner.addWidget(card.body_input)
    inner.addWidget(UI.label(vm["body_hint"], "caption", wrap=True))
    card.amount = UI.label("", "h3", wrap=True)
    card.amount_note = _caption_label()
    card.state = _status_label()
    card.message = _status_label()
    card.saving = _status_label()
    for widget in (card.amount, card.amount_note, card.state, card.message, card.saving):
        inner.addWidget(widget)
    row = QHBoxLayout()
    row.setSpacing(K.SPACE["2"])
    card.reset_button = UI.Button("ghost", vm["reset"]["text"], accessible=vm["reset"]["a11y"], focus_key="post:edit-reset")
    card.reset_button.clicked.connect(lambda _=False: shell.post_edit_reset())
    card.cancel_button = UI.Button("secondary", vm["cancel"]["text"], accessible=vm["cancel"]["a11y"], focus_key="post:edit-cancel")
    card.cancel_button.clicked.connect(lambda _=False: shell.post_edit_cancel())
    card.save_button = UI.Button("primary", vm["save"]["text"], accessible=vm["save"]["a11y"], focus_key="post:edit-save")
    card.save_button.clicked.connect(lambda _=False: shell.post_edit_save())
    row.addWidget(card.reset_button)
    row.addStretch(1)
    row.addWidget(card.cancel_button)
    row.addWidget(card.save_button)
    inner.addLayout(row)
    apply_status(card, vm)
    card.title_input.textEdited.connect(lambda _text="": shell.post_edit_changed(card.title_text(), card.body_text()))
    card.body_input.edited.connect(lambda _text="": shell.post_edit_changed(card.title_text(), card.body_text()))
    for first, second in zip((card.title_input, card.body_input, card.reset_button, card.cancel_button), (card.body_input, card.reset_button, card.cancel_button, card.save_button)):
        QWidget.setTabOrder(first, second)
    return frame


__all__ = ["BODY_MIN_HEIGHT", "EditCard", "apply_status", "edit_card"]
