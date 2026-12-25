"""'고정 레퍼런스 관리' 대화상자(결정 D-1191)의 Qt 부품(`ReferenceLinksDialog`). 진입점은 초안 작성 화면 '만드는 방법' 칸의 `고정 레퍼런스 관리` 단추 하나다(`draft_screen.py`).
화면은 뷰모델(`ui/core/reference_links.py` 의 `ReferenceLinksBoard.view` 가 만든 딕셔너리)을 공통 부품(`components.py`)으로 조립하기만 한다 —
규칙(목록·고치는 중 번호·지우기 확인·거절 문장)은 모두 core 에 있다.
색·글꼴·크기·간격은 토큰(`K`)에서만 오고 여기서 인라인으로 정하지 않는다. 이 파일에는 파일을 만지는 호출·네트워크·하위 프로세스·표준 출력이 없다(보관 파일 읽기·쓰기는 어댑터가 서비스를 부른다).

별칭·주소 글은 **편집 칸 두 개에만** 있고(`alias_input`·`url_input`) 어느 길로든 대화상자가 닫히면 칸을 비운다(`discard`).
모든 눌리는 부품은 키보드(Tab·Enter·Space)로 쓸 수 있고 접근 이름을 가지며 누르는 칸은 36px 이상이다. 색만으로 상태를 알리지 않는다(거절·안내는 늘 글이 함께 있다).
**몸(안내·목록·편집 칸)은 창이 낮을 때 스크롤되고(`DialogScroll`), 상태 줄(지우기 확인·거절 문장·안내)과 단추 줄은 스크롤 밖 아래에 늘 보인다** — 확인 줄이 뜨면 처음 포커스는 안전한 쪽(`그만두기`)에 둔다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.text import T
from . import components as UI
from .key_parts import DialogScroll
from .style_dialog import _empty_layout

DIALOG_WIDTH = 720                                                                # 목록과 편집 칸이 들어갈 만큼 넓은 대화상자(창 논리 폭의 94% 를 넘지 않는다 — `Dialog.place`)


class ReferenceLinksDialog(QWidget):
    """대화상자의 안쪽 — 목록(고치기·지우기)·편집 칸(별칭·주소)·지우기 확인(스크롤 몸)과 상태 줄·단추 줄(스크롤 밖). 모습은 `ReferenceLinksBoard` 가 정하고 여기서는 그린다."""

    def __init__(self, shell, board):
        super().__init__()
        self.shell, self.board = shell, board
        self.open_buttons, self.delete_buttons, self.confirm_buttons = [], [], []
        self.setAccessibleName(T["reflink_title"])
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(K.SPACE["3"])
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, K.SPACE["2"], 0)
        column.setSpacing(K.SPACE["3"])
        self.title = UI.label(T["reflink_title"], "h2", wrap=True)
        self.intro = UI.label("", "body", wrap=True)
        self.limits = UI.label("", "small", wrap=True)
        self.limits.set_tone("blue")
        for widget in (self.title, self.intro, self.limits):
            column.addWidget(widget)
        self._build_list(column)
        self._build_editor(column)
        self.scroll = DialogScroll(body)
        self.scroll.setFocusPolicy(Qt.StrongFocus)                                    # 키보드로 스크롤할 수 있게(방향키) — 이름이 있는 Tab 정거장
        self.scroll.setAccessibleName(T["reflink_title"])
        self.scroll.setProperty("focus_key", "reflink:scroll")
        outer.addWidget(self.scroll, 1)
        self._build_status(outer)
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["2"])
        self.new_button = UI.Button("secondary", T["reflink_new"], accessible=T["reflink_new_a11y"], focus_key="reflink:new")
        self.new_button.clicked.connect(lambda _=False: self.shell.reflinks_new())
        self.close_button = UI.Button("secondary", T["reflink_close"], accessible=T["reflink_close_a11y"], focus_key="reflink:close")
        self.close_button.clicked.connect(lambda _=False: self.shell.reflinks_close())
        self.save_button = UI.Button("primary", T["reflink_save"], accessible=T["reflink_save_a11y"], focus_key="reflink:save")
        self.save_button.clicked.connect(lambda _=False: self.shell.reflinks_save())
        row.addWidget(self.new_button)
        row.addStretch(1)
        for button in (self.close_button, self.save_button):
            row.addWidget(button)
        outer.addLayout(row)
        self.refresh()

    # ---- 만들기 ----
    def _build_list(self, column):
        self.list_title = UI.label(T["reflink_list_title"], "h3", wrap=True)
        self.list_count = UI.label("", "caption")
        self.rows_host = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_host)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(K.SPACE["1"])
        self.rows_host.setAccessibleName(T["reflink_list_a11y"])
        self.list_note = UI.label("", "body", wrap=True)                             # 비어 있음·읽지 못함 안내
        for widget in (self.list_title, self.list_count, self.rows_host, self.list_note):
            column.addWidget(widget)

    def _build_editor(self, column):
        self.heading = UI.label(T["reflink_editor_new"], "h3", wrap=True)
        column.addWidget(self.heading)
        column.addWidget(UI.label(T["reflink_alias_label"], "small"))
        self.alias_input = UI.TextInput(T["reflink_alias_a11y"])
        self.alias_input.setProperty("focus_key", "reflink:alias")
        column.addWidget(self.alias_input)
        column.addWidget(UI.label(T["reflink_alias_hint"], "caption", wrap=True))
        column.addWidget(UI.label(T["reflink_url_label"], "small"))
        self.url_input = UI.TextInput(T["reflink_url_a11y"])
        self.url_input.setProperty("focus_key", "reflink:url")
        column.addWidget(self.url_input)
        column.addWidget(UI.label(T["reflink_url_hint"], "caption", wrap=True))
        column.addStretch(1)

    def _build_status(self, outer):
        """스크롤 밖 아래의 상태 줄 — 지우기 확인·거절 문장·결과 안내. 몸이 길어도 늘 보인다."""
        self.status_host = QWidget()
        status = QVBoxLayout(self.status_host)
        status.setContentsMargins(0, 0, K.SPACE["2"], 0)
        status.setSpacing(K.SPACE["2"])
        self.confirm_host = QWidget()
        self.confirm_layout = QVBoxLayout(self.confirm_host)
        self.confirm_layout.setContentsMargins(0, 0, 0, 0)
        self.confirm_layout.setSpacing(K.SPACE["2"])
        self.message = UI.label("", "small", wrap=True)
        self.message.set_tone("red")
        self.notice = UI.label("", "small", wrap=True)
        self.notice.set_tone("slate")
        for widget in (self.confirm_host, self.message, self.notice):
            status.addWidget(widget)
        for widget in (self.message, self.notice):
            widget.setVisible(False)
        outer.addWidget(self.status_host)

    def _rebuild_rows(self, rows):
        """목록 줄들 — `별칭 · 주소`(뷰모델이 가린 글) + `고치기`·`지우기` 단추. 지금 고치는 줄은 접근 이름에 '지금 고치는 중' 이 붙는다."""
        _empty_layout(self.rows_layout)
        self.open_buttons, self.delete_buttons = [], []
        for number, item in enumerate(rows):
            line = QWidget()
            layout = QHBoxLayout(line)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(K.SPACE["2"])
            label = UI.label(item["label"], "body", wrap=True)
            label.setAccessibleName(item["a11y"])
            if item["editing"]:
                label.set_tone("blue")
            layout.addWidget(label, 1)
            edit = UI.Button("ghost", item["open"]["text"], size="sm", accessible=item["open"]["a11y"], focus_key=f"reflink:open:{number}")
            edit.clicked.connect(lambda _=False, link_id=item["id"]: self.shell.reflinks_edit(link_id))
            layout.addWidget(edit)
            delete = UI.Button("ghost", item["delete"]["text"], size="sm", accessible=item["delete"]["a11y"], focus_key=f"reflink:delete:{number}")
            delete.clicked.connect(lambda _=False, link_id=item["id"]: self.shell.reflinks_delete(link_id))
            layout.addWidget(delete)
            self.rows_layout.addWidget(line)
            self.open_buttons.append(edit)
            self.delete_buttons.append(delete)

    def _rebuild_confirm(self, vm):
        """지우기 확인 줄 — `지우기`(진행) · `그만두기`(안전한 쪽, 마지막 단추). 확인 중이 아니면 비어 있다."""
        _empty_layout(self.confirm_layout)
        self.confirm_buttons = []
        if not vm["delete"]["open"]:
            return
        box = UI.label(vm["delete"]["question"], "body", wrap=True)
        box.set_tone("red")
        box.setAccessibleName(vm["delete"]["question"])
        self.confirm_layout.addWidget(box)
        line = QHBoxLayout()
        line.setSpacing(K.SPACE["2"])
        for info, handler, key, kind in ((vm["delete"]["yes"], self.shell.reflinks_delete_yes, "reflink:delete-yes", "danger"), (vm["delete"]["no"], self.shell.reflinks_delete_no, "reflink:delete-no", "ghost")):
            button = UI.Button(kind, info["text"], accessible=info["a11y"], focus_key=key)
            button.clicked.connect(lambda _=False, call=handler: call())
            line.addWidget(button)
            self.confirm_buttons.append(button)
        line.addStretch(1)
        self.confirm_layout.addLayout(line)

    # ---- 글 칸 ----
    def alias_text(self):
        return self.alias_input.text()

    def url_text(self):
        return self.url_input.text()

    def fill(self, alias, url):
        """편집 칸을 채운다(고치기·새 링크·지운 뒤) — 채우는 동안은 바뀜 신호를 끈다."""
        for box in (self.alias_input, self.url_input):
            box.blockSignals(True)
        self.alias_input.setText(alias)
        self.url_input.setText(url)
        for box in (self.alias_input, self.url_input):
            box.blockSignals(False)

    # ---- 그리기 ----
    def refresh(self):
        """컨트롤러의 뷰모델에 맞게 목록·단추·안내를 바꾼다 — 편집 칸의 글은 건드리지 않는다."""
        board = self.board
        if board is None:
            return None
        vm = board.view()
        self.intro.set_text(vm["intro"])
        self.limits.set_text(vm["limits"])
        self.list_count.set_text(vm["list"]["count"])
        self._rebuild_rows(vm["list"]["rows"])
        note = vm["list"]["failed"] or vm["list"]["empty"]
        self.list_note.set_text(note)
        self.list_note.setVisible(bool(note))
        self.heading.set_text(vm["editor"]["heading"])
        self._rebuild_confirm(vm)
        buttons = vm["buttons"]
        self.save_button.setEnabled(buttons["save"]["enabled"])
        self.new_button.setEnabled(buttons["new"]["enabled"])
        self.close_button.setEnabled(buttons["close"]["enabled"])
        self.message.set_text(vm["message"])
        self.message.setVisible(bool(vm["message"]))
        self.notice.set_text(vm["notice"])
        self.notice.setVisible(bool(vm["notice"]))
        self._tab_order()
        self._refit()
        QTimer.singleShot(0, self._refit_later)
        return vm

    def _tab_order(self):
        """Tab 순서 — 몸(스크롤) → 목록의 `고치기`·`지우기` → 별칭 → 주소 → 확인 줄 → 새 링크 → 닫기 → 저장. 안 보이거나 꺼진 부품은 Qt 가 건너뛴다."""
        chain = [self.scroll]
        for edit, delete in zip(self.open_buttons, self.delete_buttons):
            chain += [edit, delete]
        chain += [self.alias_input, self.url_input, *self.confirm_buttons, self.new_button, self.close_button, self.save_button]
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

    def _refit(self):
        host = self.parentWidget()
        dialog = getattr(self.shell, "dialog", None)
        if host is None or host is not dialog or not dialog.is_open:
            return
        for layout in (self.rows_layout, self.confirm_layout):
            layout.invalidate()
        for widget in (self.rows_host, self.confirm_host, self.status_host, self.scroll.widget(), self.scroll, self):
            widget.updateGeometry()
        dialog.layout_.activate()
        dialog.place()

    def _refit_later(self):
        try:
            self._refit()
        except RuntimeError:                                                          # 그 사이 대화상자가 닫혀 부품이 지워졌다
            pass

    # ---- 포커스 ----
    def focus_start(self):
        """열릴 때·새 링크·고치기 뒤의 첫 포커스 — 별칭 칸."""
        self.alias_input.setFocus(Qt.OtherFocusReason)

    def focus_confirm(self):
        """지우기 확인 줄이 떴을 때 — 안전한 쪽(마지막 단추: 그만두기)에 포커스를 둔다."""
        target = self.confirm_buttons[-1] if self.confirm_buttons else self.close_button
        QTimer.singleShot(0, lambda widget=target: self._focus_later(widget))
        target.setFocus(Qt.OtherFocusReason)

    @staticmethod
    def _focus_later(widget):
        try:
            if widget.isEnabled() and widget.isVisible():
                widget.setFocus(Qt.OtherFocusReason)
        except RuntimeError:                                                          # 그 사이 대화상자가 닫혀 부품이 지워졌다
            pass

    # ---- 버리기 ----
    def discard(self):
        """대화상자가 닫히거나 바뀔 때(어느 길로든) — 별칭·주소 칸과 목록을 모두 비운다. 여러 번 불러도 같다."""
        try:
            self.alias_input.blockSignals(True)
            self.url_input.blockSignals(True)
            self.alias_input.setText("")
            self.url_input.setText("")
            _empty_layout(self.rows_layout)
            _empty_layout(self.confirm_layout)
        except RuntimeError:                                                          # 이미 지워진 부품
            pass
        self.open_buttons, self.delete_buttons, self.confirm_buttons = [], [], []
        self.board = None
        return True
