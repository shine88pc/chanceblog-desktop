"""`사진으로 글감 만들기` 확인 창의 안쪽(① 주제·레퍼런스) — 사진 고르기(1~8장·순서 ↑↓·빼기)·제목·선택 메모·말투 참고(최대 2편)·안내 문구·단추.

모든 규칙은 `ui/core/photo_draft_view.py` 가 정하고 여기서는 뷰모델만 그린다 — 누르면 셸(`shell.drf_photo_draft_*`)이 컨트롤러를 거친다. 파일·네트워크 호출이 없고
사진 경로는 받지 않는다(목록 줄에는 파일 이름만 보인다). 뷰모델·화면 글에 요청 번호·폴더 경로는 나오지 않는다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from . import components as UI
from .draft_parts import TextArea, TitleInput

PHOTO_DRAFT_DIALOG_WIDTH = 600                                                # 확인 창 너비(창 논리 폭의 94% 를 넘지 않는다 — `Dialog.place`)
MAX_ROW_BUTTONS = 16                                                          # 사진 줄 단추를 한 번에 만들 수 있는 최대 수(8장 × 3단추 + 여유)


class PhotoDraftForm(QWidget):
    """사진으로 글감 만들기 확인 창 — 사진 1~8장·순서·제목·선택 메모·말투 참고 ≤2편·안내 문구·`요청 보내기`/`그만두기`."""

    def __init__(self, shell, vm):
        super().__init__()
        from .key_parts import DialogScroll
        self.shell = shell
        self.photo_rows = []                                                      # [(행 위젯, index, 단추 셋)]
        self.ref_checks = {}                                                      # ref_id → 체크 상자
        self.setAccessibleName(vm["title"])
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(K.SPACE["3"])
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, K.SPACE["2"], 0)
        column.setSpacing(K.SPACE["3"])
        column.addWidget(UI.label(vm["title"], "h2", wrap=True))
        column.addWidget(UI.label(vm["intro"], "body", wrap=True))
        for line in vm["rules"]:
            column.addWidget(UI.label(line, "caption", wrap=True))

        column.addWidget(UI.label(vm["photos"]["title"], "h3"))
        column.addWidget(UI.label(vm["photos"]["note"], "caption", wrap=True))
        self.count_label = UI.label(vm["photos"]["count"], "small", wrap=True)
        column.addWidget(self.count_label)
        self.pick_button = UI.Button("secondary", vm["photos"]["pick"]["text"], size="sm", accessible=vm["photos"]["pick"]["a11y"], focus_key="drf-pdr:pick")
        self.pick_button.clicked.connect(lambda _=False: self.shell.drf_photo_draft_pick())
        column.addWidget(self.pick_button, 0, Qt.AlignLeft)
        self.photo_host = QWidget()
        self.photo_layout = QVBoxLayout(self.photo_host)
        self.photo_layout.setContentsMargins(0, 0, 0, 0)
        self.photo_layout.setSpacing(K.SPACE["1"])
        column.addWidget(self.photo_host)
        self.photo_empty = UI.label(vm["photos"]["empty"], "sub", wrap=True)
        column.addWidget(self.photo_empty)
        self.photo_full = UI.label(vm["photos"]["full"], "caption", wrap=True)
        self.photo_full.set_tone("orange")
        column.addWidget(self.photo_full)
        self.rejected_label = UI.label("", "caption", wrap=True)
        self.rejected_label.set_tone("orange")
        self.rejected_label.setWordWrap(True)
        column.addWidget(self.rejected_label)

        column.addWidget(UI.label(vm["title_field"]["label"], "h3"))
        self.title_input = TitleInput(vm["title_field"]["a11y"])
        self.title_input.setPlaceholderText(vm["title_field"]["placeholder"])
        self.title_input.setMaxLength(vm["title_field"]["limit"])
        self.title_input.setProperty("focus_key", "drf-pdr:title")
        self.title_input.textEdited.connect(lambda text: self.shell.drf_photo_draft_title(text))
        column.addWidget(self.title_input)
        self.title_count = UI.label(vm["title_field"]["count"], "small")
        column.addWidget(self.title_count)

        column.addWidget(UI.label(vm["memo_field"]["label"], "h3"))
        self.memo_input = TextArea(vm["memo_field"]["a11y"], min_height=K.SIZE["control"] * 2, focus_key="drf-pdr:memo")
        self.memo_input.setMaximumHeight(K.SIZE["control"] * 2 + K.SPACE["4"])
        self.memo_input.edited.connect(lambda text: self.shell.drf_photo_draft_memo(text))
        column.addWidget(self.memo_input)
        column.addWidget(UI.label(vm["memo_field"]["hint"], "caption", wrap=True))
        self.memo_count = UI.label(vm["memo_field"]["count"], "small")
        column.addWidget(self.memo_count)

        column.addWidget(UI.label(vm["refs"]["title"], "h3"))
        column.addWidget(UI.label(vm["refs"]["note"], "caption", wrap=True))
        self.refs_host = QWidget()
        self.refs_layout = QVBoxLayout(self.refs_host)
        self.refs_layout.setContentsMargins(0, 0, 0, 0)
        self.refs_layout.setSpacing(K.SPACE["1"])
        for item in vm["refs"]["items"]:
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(K.SPACE["2"])
            check = UI.CheckBox(item["a11y"])
            check.setProperty("focus_key", "drf-pdr:ref:" + item["ref_id"])
            check.clicked.connect(lambda _=False, ref_id=item["ref_id"]: self.shell.drf_photo_draft_ref(ref_id))
            self.ref_checks[item["ref_id"]] = check
            line.addWidget(check)
            line.addWidget(UI.label(item["title"], "body", wrap=True), 1)
            self.refs_layout.addWidget(row)
        self.refs_host.setVisible(bool(vm["refs"]["items"]))
        column.addWidget(self.refs_host)
        self.refs_empty = UI.label(vm["refs"]["empty"], "sub", wrap=True)
        column.addWidget(self.refs_empty)
        column.addWidget(UI.label(vm["refs"]["fixed_note"], "caption", wrap=True))
        self.refs_full = UI.label(vm["refs"]["full"], "caption", wrap=True)
        self.refs_full.set_tone("orange")
        column.addWidget(self.refs_full)
        column.addStretch(1)
        self.scroll = DialogScroll(body)
        outer.addWidget(self.scroll, 1)
        self.why_label = UI.label(vm["why"], "caption", wrap=True)
        outer.addWidget(self.why_label)
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["2"])
        row.addStretch(1)
        self.cancel_button = UI.Button("secondary", vm["cancel"], focus_key="drf-pdr:cancel")
        self.cancel_button.clicked.connect(lambda _=False: self.shell.drf_photo_draft_cancel_dialog())
        self.send_button = UI.Button("primary", vm["ok"], focus_key="drf-pdr:send")
        self.send_button.clicked.connect(lambda _=False: self.shell.drf_photo_draft_send())
        row.addWidget(self.cancel_button)
        row.addWidget(self.send_button)
        outer.addLayout(row)
        self.refresh()

    def _rebuild_photos(self, vm):
        """고른 사진 줄(파일 이름·↑·↓·빼기)을 뷰모델에 맞게 다시 만든다 — 사진 수가 바뀔 때만 부른다."""
        while self.photo_layout.count():
            item = self.photo_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self.photo_rows = []
        for item in vm["photos"]["items"]:
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(K.SPACE["2"])
            name = UI.label(item["name"], "body", wrap=True)
            name.setAccessibleName(item["a11y"])
            up = UI.Button("ghost", item["up"]["text"], size="sm", accessible=item["up"]["a11y"], focus_key=f"drf-pdr:up:{item['index']}")
            down = UI.Button("ghost", item["down"]["text"], size="sm", accessible=item["down"]["a11y"], focus_key=f"drf-pdr:down:{item['index']}")
            remove = UI.Button("danger_ghost", item["remove"]["text"], size="sm", accessible=item["remove"]["a11y"], focus_key=f"drf-pdr:remove:{item['index']}")
            index = item["index"]
            up.clicked.connect(lambda _=False, at=index: self.shell.drf_photo_draft_move(at, -1))
            down.clicked.connect(lambda _=False, at=index: self.shell.drf_photo_draft_move(at, 1))
            remove.clicked.connect(lambda _=False, at=index: self.shell.drf_photo_draft_remove(at))
            up.setEnabled(bool(item["up"]["enabled"]))                              # 첫 사진은 위로 못 옮긴다(꺼짐)
            down.setEnabled(bool(item["down"]["enabled"]))                          # 마지막 사진은 아래로 못 옮긴다(꺼짐)
            line.addWidget(name, 1)
            line.addWidget(up)
            line.addWidget(down)
            line.addWidget(remove)
            self.photo_layout.addWidget(row)
            self.photo_rows.append(row)

    def refresh(self):
        """뷰모델을 다시 읽어 사진 줄·체크 표시·칸의 글·개수를 그 자리에서 맞춘다."""
        vm = self.shell.state.drafts.photo_draft_dialog_vm()
        if vm is None:
            return
        self._rebuild_photos(vm)
        self.count_label.set_text(vm["photos"]["count"])
        self.photo_empty.set_text(vm["photos"]["empty"])
        self.photo_empty.setVisible(bool(vm["photos"]["empty"]))
        self.photo_full.set_text(vm["photos"]["full"])
        self.photo_full.setVisible(bool(vm["photos"]["full"]))
        self.pick_button.setEnabled(vm["photos"]["pick"]["enabled"])
        rejected = vm["photos"]["rejected"]
        lines = list(rejected["rows"])
        if rejected["more"]:
            lines.append(f"외 {rejected['more']}장")
        self.rejected_label.setText("\n".join(lines))
        self.rejected_label.setVisible(bool(lines))
        if self.title_input.text() != vm["title_field"]["value"]:
            self.title_input.setText(vm["title_field"]["value"])
        if self.memo_input.value() != vm["memo_field"]["value"]:
            self.memo_input.set_value(vm["memo_field"]["value"])
        self.title_count.set_text(vm["title_field"]["count"])
        self.memo_count.set_text(vm["memo_field"]["count"])
        for item in vm["refs"]["items"]:
            check = self.ref_checks.get(item["ref_id"])
            if check is not None:
                check.setChecked(item["selected"])
                check.setEnabled(item["enabled"])
        self.refs_empty.set_text(vm["refs"]["empty"])
        self.refs_empty.setVisible(bool(vm["refs"]["empty"]))
        self.refs_full.set_text(vm["refs"]["full"])
        self.refs_full.setVisible(bool(vm["refs"]["full"]))
        self.refresh_controls(vm)

    def refresh_controls(self, vm=None):
        """글을 칠 때처럼 사진 줄은 그대로 두고 개수·안내·단추 켜짐만 맞춘다."""
        vm = vm or self.shell.state.drafts.photo_draft_dialog_vm()
        if vm is None:
            return
        self.title_count.set_text(vm["title_field"]["count"])
        self.memo_count.set_text(vm["memo_field"]["count"])
        self.why_label.set_text(vm["why"])
        self.why_label.setVisible(bool(vm["why"]))
        self.send_button.setEnabled(bool(vm["ok_enabled"]))

    def focus_start(self):
        first = self.pick_button if self.pick_button.isEnabled() else self.title_input
        first.setFocus(Qt.OtherFocusReason)

    def sync_memo(self, text):
        """메모 칸을 다듬은 값(두 줄·300자 안)으로 맞춘다 — 넘어 잘린 때만 바뀐다."""
        if self.memo_input.value() != text:
            self.memo_input.set_value(text)

    def discard(self):
        self.photo_rows, self.ref_checks = [], {}
