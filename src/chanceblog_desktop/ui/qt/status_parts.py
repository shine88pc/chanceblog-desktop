"""설정 기본 탭의 `연결 상태` 한 줄 목록 부품 — `ui/core/status_view.py` 가 만든 뷰모델을 그리기만 한다.

한 줄 = 상태 점(●) · 서비스명(별칭과 제공처) · 한 단어 상태 배지 · `상세` 여닫기 단추.
`상세`를 펼치면 그 키의 가린 칸·등록 시각·별칭 바꾸기/지우기 단추·사용량이 나온다(펼침 내용은 줄 아래에 붙고 다른 줄을 밀어낸다).
키 값은 어디에도 없다 — 칸은 이름과 고정된 점(`••••••••`)만 보인다. 만들기·지우기·별칭 바꾸기는 기존 키 길(`shell.key_action`)로만 간다.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.text import T
from . import components as UI
from . import theme
from .gauges import UsageBar

DOT_SIDE = 10
DOT_TONE = {"ok": "green", "warning": "orange", "danger": "red", "muted": "slate"}          # 색 점의 계열 — 한 단어 상태 글이 늘 함께 있다


class StatusDot(QWidget):
    """상태 점 — 동그라미 하나를 상태 계열 색으로 채운다(모양만이고 뜻은 옆의 한 단어 상태가 말한다)."""

    def __init__(self, tone):
        super().__init__()
        self._tone = DOT_TONE.get(tone, "slate")
        self.setFixedSize(DOT_SIDE + 6, DOT_SIDE + 6)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAccessibleName("")

    def paintEvent(self, _event):
        c = theme.colors()
        strong = K.tone(c, self._tone)[0]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        side = DOT_SIDE
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(strong))
        painter.drawEllipse(QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side))


def _usage_block(usage, inner):
    """사용량 한 묶음 — 기간마다 막대 한 줄 또는 글 한 줄(기존 설정 화면의 사용량 모양 그대로)."""
    if not usage:
        return
    inner.addWidget(UI.label(usage["title"], "small"))
    for row_vm in usage["rows"]:
        bar = row_vm["bar"]
        if bar is not None:
            inner.addWidget(UsageBar(bar["used"], bar["limit"], bar["unit"], bar["title"], row_vm["tag"]))
            continue
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["2"])
        row.addWidget(UI.label(row_vm["text"], "caption" if row_vm["note"] else "body", wrap=True), 1)
        if row_vm["tag"]:
            row.addWidget(UI.Badge("muted", row_vm["tag"]), 0, Qt.AlignTop)
        inner.addLayout(row)


class StatusRow(QFrame):
    """연결 상태 한 줄 — 머리 한 줄(점·이름·제공처·상태 배지·상세 단추)과 접힌 상세 몸통. 줄 높이는 늘 같다(한 줄이라 높이가 균일)."""

    def __init__(self, row, shell):
        super().__init__()
        self.row, self.shell = row, shell
        self.key, self.ref = row["key"], row["ref"]
        self.setProperty("card", "plain")
        self.setAccessibleName(row["a11y"])
        column = QVBoxLayout(self)
        column.setContentsMargins(K.SPACE["3"], K.SPACE["2"], K.SPACE["3"], K.SPACE["2"])
        column.setSpacing(K.SPACE["2"])
        head = QHBoxLayout()
        head.setSpacing(K.SPACE["2"])
        self.dot = StatusDot(row["status"]["dot"])
        head.addWidget(self.dot, 0, Qt.AlignVCenter)
        self.name = UI.ElidedLabel(row["name"], "body_lg")
        head.addWidget(self.name, 1, Qt.AlignVCenter)
        self.provider = UI.label(row["provider"], "caption")
        head.addWidget(self.provider, 0, Qt.AlignVCenter)
        self.status = UI.Badge(row["status"]["tone"], row["status"]["text"])
        self.status.setProperty("status_glyph", row["status"]["tone"])
        head.addWidget(self.status, 0, Qt.AlignVCenter)
        self.toggle = UI.Button("ghost", T["apistatus_detail"], "chevron_down", size="sm", accessible=T["apistatus_detail_a11y"].format(name=row["name"], state=row["status"]["text"]),
                                focus_key=f"status:{self.key}:{self.ref}:toggle")
        self.toggle.clicked.connect(self.flip)
        head.addWidget(self.toggle, 0, Qt.AlignVCenter)
        column.addLayout(head)
        self._head_h = max(self.dot.minimumHeight(), self.toggle.sizeHint().height())
        self.detail = self._build_detail()
        self.detail.setVisible(False)
        column.addWidget(self.detail)

    def _build_detail(self):
        box = QWidget()
        inner = QVBoxLayout(box)
        inner.setContentsMargins(K.SPACE["6"], K.SPACE["2"], 0, K.SPACE["2"])
        inner.setSpacing(K.SPACE["2"])
        detail = self.row["detail"]
        for line in detail["lines"]:
            inner.addWidget(UI.label(line, "caption", wrap=True))
        for field in detail["fields"]:
            inner.addWidget(UI.label(field["text"], "body", wrap=True))
        inner.addWidget(UI.label(T["apicard_status"].format(state=detail["state"]["text"]), "caption"))
        buttons = []
        for action in detail["actions"]:
            button = UI.Button(action["kind"], action["text"], size="sm", accessible=action["a11y"], focus_key=f"status:{self.key}:{self.ref}:{action['key']}")
            button.setProperty("action", action["key"])
            button.setEnabled(action["enabled"])
            if not action["enabled"] and action["reason"]:
                UI.with_tooltip(button, action["reason"])
                button.setAccessibleDescription(action["reason"])
            button.clicked.connect(lambda _=False, key=action["key"]: self.shell.key_action(self.key, self.ref, key))
            buttons.append(button)
        if buttons:
            inner.addWidget(UI.chip_row(buttons))
        _usage_block(self.row.get("usage"), inner)
        return box

    @property
    def is_open(self):
        return self.detail.isVisible() or self.detail.property("shown") is True

    def flip(self):
        opened = not self.is_open
        self.detail.setVisible(opened)
        self.detail.setProperty("shown", opened)
        text = T["apistatus_detail_close"] if opened else T["apistatus_detail"]
        self.toggle.setText(text)
        self.toggle.setIcon(theme.icon("chevron_up" if opened else "chevron_down", theme.colors()["text_secondary"]))
        self.toggle.setAccessibleName(T["apistatus_detail_a11y"].format(name=self.row["name"], state=self.row["status"]["text"]))
        self.toggle.setProperty("expanded", opened)
        return opened


def api_status_section(vm, shell):
    """연결 상태 구역 — 머리(제목·요약·`새 연결 키 등록`) 아래에 한 줄 목록을 세로로 쌓는다. 줄은 늘 한 줄 높이이고 상세는 펼칠 때만 아래에 붙는다."""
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
        create = UI.Button("primary", info["text"], "plus", accessible=info["a11y"], focus_key="apistatus:create")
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
    rows = []
    for row in vm["rows"]:
        item = StatusRow(row, shell)
        rows.append(item)
        column.addWidget(item)
    if vm["empty"]:
        column.addWidget(UI.label(vm["empty"], "body", wrap=True))
    column.addWidget(UI.label(vm["gemini_note"], "caption", wrap=True))
    box.rows, box.create, box.title = rows, create, title
    box.setAccessibleName(vm["a11y"])
    return box
