"""글 검토 화면(글 흐름 1a, 결정 D-620 이후)의 Qt 부품 — 글 줄·미리보기 카드·검토 카드(플랫폼 칩·단추·결과 세 층)와 창 안 대화상자 둘(가져오기·Pages 검토 값).
부품은 뷰모델(`ui/core/posts_view.py` 의 `PostsController.view`·`import_view`·`pages_view` 가 만든 딕셔너리)을 공통 부품(`components.py`)으로 조립하기만 한다 — 규칙(승인 조건·확인창·낡은 결과·입력 보존)은 모두 core 에 있다.
**글은 모두 일반 글(평문)로 그린다**: 미리보기·사유·제목은 `UI.label`(글 전체를 `html.escape` 한 줄바꿈 글)과 평문 입력 칸뿐이고 서식 글 위젯(`QTextBrowser` 등)·`setHtml` 은 이 앱에 없다 — 글 속의 `<script>` 는 글자 그대로 보인다.
색·글꼴·크기·간격은 토큰(`K`·스타일시트)에서만 온다. 이 파일에는 파일을 만지는 호출·네트워크·하위 프로세스·표준 출력이 없다.
대화상자의 입력 칸 글은 **칸에만** 있고(컨트롤러는 '입력이 있나' 만 안다) 어느 길로든 대화가 닫히면 칸을 비우고 되돌리기 기록까지 지운다(`discard`). 눌리는 모든 것은 Tab·Enter·Space 로 쓸 수 있고 접근 이름을 가지며 누르는 칸은 36px 이상이다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.text import T
from . import board
from . import components as UI
from .blog_parts import ChipGroup, NoticeBar, fold_box
from .key_parts import DialogScroll
from .style_dialog import PasteBox, _empty_layout

DIALOG_WIDTH = 760                                                                # 입력 칸과 설명이 들어갈 만큼 넓은 대화상자(창 논리 폭의 94% 를 넘지 않는다 — `Dialog.place`)
INDENT_STEP = 2                                                                   # 목록 글의 앞 공백 몇 칸이 한 단계 들여쓰기인가


class PostRow(UI.Pressable):
    """글 줄 — 제목·`판 N · 고친 때`·플랫폼별 상태 글. 전체가 누르는 칸이다(마우스·Tab·Enter·Space). 읽을 수 없는 글은 눌리지 않는 안내 줄이다."""
    def __init__(self, row, on_open):
        super().__init__(row["a11y"])
        self.setObjectName("row")
        self.post_id = row["id"]
        self.setProperty("focus_key", row["focus_key"])
        self.setMinimumHeight(K.SIZE["list_row_h"])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(K.SPACE["3"], K.SPACE["2"], K.SPACE["3"], K.SPACE["2"])
        layout.setSpacing(K.SPACE["1"])
        self.title_label = UI.label(row["title"], "h3", wrap=True)
        layout.addWidget(self.title_label)
        if row["meta"]:
            layout.addWidget(UI.label(row["meta"], "caption", wrap=True))
        for line in row["status_lines"]:
            layout.addWidget(UI.label(line, "small", wrap=True))
        self.next_label = None
        if row.get("next_line"):                                                  # 상태 줄 옆의 '다음 할 일: …' 한 구절(FLOW — 표 `flow_rules.ROWS` 에서)
            self.next_label = UI.label(row["next_line"], "small", wrap=True)
            self.next_label.setProperty("post_part", "next")
            layout.addWidget(self.next_label)
        if row["open"] is None:
            self.setFocusPolicy(Qt.NoFocus)                                       # 읽을 수 없는 글은 열지 않는다 — 눌림도 포커스도 없다
            self.setCursor(Qt.ArrowCursor)
        else:
            self.setAccessibleDescription(row["open"]["a11y"])
            self.activated.connect(lambda: on_open(row["id"]))


def post_list_card(vm_list, on_open, on_more):
    """글 목록 카드 — 머리(이름 + 글 수)와 글 줄들, 맨 아래에 `더 보기`(글이 더 있을 때만)."""
    frame, inner = board.section_card(T["post_title"], vm_list["count"], accessible=vm_list["a11y"])
    for row in vm_list["rows"]:
        frame.rows_layout.addWidget(PostRow(row, on_open))
    if vm_list["more"] is not None:
        more = UI.Button("ghost", vm_list["more"]["text"], size="sm", accessible=vm_list["more"]["a11y"], focus_key="post:more")
        more.clicked.connect(lambda _=False: on_more())
        inner.addWidget(more, 0, Qt.AlignLeft)
        frame.more_button = more
    board.finish_section(frame, inner)
    return frame


def _block(block):
    """미리보기 블록 하나 → 위젯(일반 글). 소제목은 작은 제목 글, 목록은 줄마다 한 줄(앞 공백만큼 들여쓰기), 인용은 흐린 카드 안의 글."""
    kind, text = block["kind"], block["text"]
    if kind == "heading":
        widget = UI.label(text, "h3", wrap=True)
    elif kind == "list":
        widget = QWidget()
        column = QVBoxLayout(widget)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(K.SPACE["1"])
        for line in text.split("\n"):
            level = (len(line) - len(line.lstrip(" "))) // INDENT_STEP
            item = UI.label(line.strip(), "body", wrap=True)
            item.setContentsMargins(K.SPACE["4"] * level, 0, 0, 0)
            column.addWidget(item)
    elif kind == "quote":
        widget, inner = UI.Card((K.SPACE["3"], K.SPACE["2"], K.SPACE["3"], K.SPACE["2"]), kind="plain")
        inner.addWidget(UI.label(text, "sub", wrap=True))
    else:
        widget = UI.label(text, "body", wrap=True)
    widget.setProperty("block", kind)
    return widget


def preview_card(vm):
    """미리보기 카드 — 제목·'글자만 그려 보여 줘요' 안내·정보 한 줄·블록들·앞부분만 보인다는 안내."""
    frame, inner = UI.Card((K.SPACE["6"], K.SPACE["5"], K.SPACE["6"], K.SPACE["5"]))
    inner.setSpacing(K.SPACE["3"])
    frame.setAccessibleName(vm["a11y"])
    frame.setProperty("post_part", "preview")
    inner.addWidget(UI.label(vm["title"], "h2"))
    inner.addWidget(UI.label(vm["note"], "small", wrap=True))
    if vm["info"]:
        inner.addWidget(UI.label(vm["info"], "caption", wrap=True))
    host = QWidget()
    column = QVBoxLayout(host)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(K.SPACE["3"])
    for block in vm["blocks"]:
        column.addWidget(_block(block))
    if vm["empty"]:
        column.addWidget(UI.label(vm["empty"], "sub", wrap=True))
    inner.addWidget(host)
    frame.blocks_host = host
    if vm["cut"]:
        inner.addWidget(UI.label(vm["cut"], "caption", wrap=True))
    return frame


def result_section(section, shell=None):
    """검토 결과 한 층 — 이름 + 글자 배지(통과·막힘·확인 필요·참고) + 사유 줄 + 접어 둔 자세히(서비스가 쓴 원래 사유와 코드). 글을 고쳐야 풀리는 막힘이고 이 글을 고칠 수 있으면 사유 줄 아래에 `이 글 고치기` 가 있다(글 고치기, D-1060)."""
    frame, inner = UI.Card((K.SPACE["4"], K.SPACE["3"], K.SPACE["4"], K.SPACE["3"]), kind="plain")
    inner.setSpacing(K.SPACE["2"])
    frame.setAccessibleName(section["a11y"])
    frame.setProperty("post_part", "section:" + section["key"])
    head = QHBoxLayout()
    head.setSpacing(K.SPACE["2"])
    head.addWidget(UI.label(section["title"], "h3"), 1)
    badge = UI.Badge(section["badge"]["tone"], section["badge"]["text"])
    head.addWidget(badge, 0, Qt.AlignVCenter)
    inner.addLayout(head)
    frame.badge = badge
    for line in section["lines"]:
        inner.addWidget(UI.label(line, "body", wrap=True))
    fix = section.get("fix")
    if fix is not None and shell is not None:
        button = UI.Button("secondary", fix["text"], accessible=fix["a11y"], focus_key="post:fix:" + section["key"])
        button.setEnabled(bool(fix["enabled"]))
        button.clicked.connect(lambda _=False, where=fix["focus"]: shell.post_edit_open(where))
        inner.addWidget(button, 0, Qt.AlignLeft)
        frame.fix_button = button
    if section["details"]:
        inner.addWidget(UI.Disclosure(T["post_detail_show"], T["post_detail_hide"], "\n".join(section["details"]), left=True))
        inner.addWidget(UI.label(T["post_detail_note"], "caption", wrap=True))
    return frame


def review_card(shell, vm):
    """검토 카드 — 플랫폼 칩 셋 → 고른 플랫폼의 상태 줄 → 단추(주요 단추는 하나) → 검토 결과(세 층). 눌림은 셸(`shell.post_*`)로 넘긴다."""
    frame, inner = UI.Card((K.SPACE["6"], K.SPACE["5"], K.SPACE["6"], K.SPACE["5"]))
    inner.setSpacing(K.SPACE["3"])
    frame.setProperty("post_part", "review")
    inner.addWidget(UI.label(vm["title"], "h2"))
    inner.addWidget(UI.label(vm["sub"], "small", wrap=True))
    chips = []
    frame.chips = {}
    for item in vm["chips"]:
        chip = UI.FilterChip(item["text"], None, item["selected"], focus_key="post:platform:" + item["key"])
        chip.setAccessibleName(item["a11y"])
        chip.clicked.connect(lambda _=False, key=item["key"]: shell.post_platform(key))
        frame.chips[item["key"]] = chip
        chips.append(chip)
    strip = UI.chip_row(chips)
    strip.setAccessibleName(vm["pick_a11y"])
    inner.addWidget(strip)
    frame.buttons, frame.package = {}, None
    if vm.get("editing"):                                                                # 글을 고치는 동안 — 칩(분량 줄의 기준 플랫폼을 고른다)과 안내만 있고 검토·승인 단추와 결과는 없다(저장하거나 취소한 뒤에)
        inner.addWidget(UI.label(vm["editing"]["note"], "small", wrap=True))
        return frame
    panel = vm["panel"]
    inner.addWidget(UI.label(panel["status_line"], "body"))
    if panel["profile_missing"]:
        inner.addWidget(NoticeBar("warning", panel["profile_missing"]))
    if panel["after"]:
        inner.addWidget(UI.label(panel["after"], "small", wrap=True))
    bar = QHBoxLayout()
    bar.setSpacing(K.SPACE["2"])
    for name, handler, focus in (("review", lambda: shell.post_review(panel["platform"]), "post:review"), ("approve", shell.post_approve, "post:approve"), ("approve_similarity", shell.post_approve_similarity, "post:approve-similarity"),
                                 ("revoke", shell.post_revoke, "post:revoke")):
        action = panel[name]
        if not action["visible"]:
            continue
        button = UI.Button("primary" if action.get("primary") else "secondary", action["text"], accessible=action["a11y"], focus_key=focus)
        button.setEnabled(bool(action["enabled"]))
        button.clicked.connect(lambda _=False, call=handler: call())
        if name == "approve" and action["why"]:
            button.setAccessibleDescription(action["why"])
            UI.with_tooltip(button, action["why"])
        frame.buttons[name] = button
        bar.addWidget(button)
    bar.addStretch(1)
    inner.addLayout(bar)
    for text in (panel["review"]["note"] if panel["review"]["visible"] else "", panel["approve"]["why"] if panel["approve"]["visible"] else "", panel["approve_similarity"]["note"]):
        if text:
            inner.addWidget(UI.label(text, "caption", wrap=True))
    if panel["package"] is not None:
        from .post_package_parts import package_card                                  # 늦게 가져온다 — 그 파일이 이 파일의 대화상자 틀을 가져온다(서로 가져오지 않게)
        frame.package = package_card(shell, panel["package"])
        inner.addWidget(frame.package)
    result = panel["result"]
    if result is not None:
        inner.addWidget(_result(result, shell))
    return frame


def _result(result, shell=None):
    box = QWidget()
    box.setAccessibleName(result["a11y"])
    column = QVBoxLayout(box)
    column.setContentsMargins(0, K.SPACE["2"], 0, 0)
    column.setSpacing(K.SPACE["3"])
    column.addWidget(UI.label(result["title"], "h3"))
    column.addWidget(UI.label(result["text"], "small" if result["state"] == "ready" else "sub", wrap=True))
    for section in result["sections"]:
        column.addWidget(result_section(section, shell))
    box.setProperty("result_state", result["state"])
    return box


# ---- 창 안 대화상자 ------------------------------------------------------------------------------------------------------------------------
class ChoiceStrip(QWidget):
    """둘 중 하나 고르기 — 글자가 있는 칩 둘(색만으로 고른 것을 알리지 않는다: 고른 칩은 눌린 모양이고 접근 이름이 같다). 누르면 `picked(열쇠)`."""

    def __init__(self, options, selected, on_pick, focus_prefix, accessible):
        super().__init__()
        self.setAccessibleName(accessible)
        flow = QHBoxLayout(self)
        flow.setContentsMargins(0, 0, 0, 0)
        flow.setSpacing(K.SPACE["2"])
        self.chips = {}
        for option in options:
            chip = UI.FilterChip(option["text"], None, option["key"] == selected, focus_key=f"{focus_prefix}:{option['key']}")
            chip.clicked.connect(lambda _=False, key=option["key"]: on_pick(key))
            self.chips[option["key"]] = chip
            flow.addWidget(chip)
        flow.addStretch(1)

    def select(self, key):
        for name, chip in self.chips.items():
            chip.setChecked(name == key)


class _Dialog(QWidget):
    """두 대화상자가 함께 쓰는 틀 — 몸(제목·안내·칸들 — 낮은 창에서는 스크롤)과 스크롤 밖 아래의 상태 줄·단추 줄. 모습은 컨트롤러가 정하고 여기서는 그린다."""

    def __init__(self, shell, title):
        super().__init__()
        self.shell = shell
        self.setAccessibleName(title)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(K.SPACE["3"])
        self.body = QWidget()
        self.column = QVBoxLayout(self.body)
        self.column.setContentsMargins(0, 0, K.SPACE["2"], 0)
        self.column.setSpacing(K.SPACE["3"])
        self.scroll = DialogScroll(self.body)
        self.scroll.setFocusPolicy(Qt.StrongFocus)                                # 키보드로 스크롤할 수 있게(방향키) — 이름이 있는 Tab 정거장
        self.scroll.setAccessibleName(title)
        self.outer.addWidget(self.scroll, 1)

    def status_label(self, tone):
        label = UI.label("", "small", wrap=True)
        label.set_tone(tone)
        label.setVisible(False)
        return label

    @staticmethod
    def show_text(label, text):
        label.set_text(text)
        label.setVisible(bool(text))

    def refit(self):
        """모습이 바뀌어 키가 달라지면 열려 있는 대화상자의 키를 다시 맞춘다."""
        host = self.parentWidget()
        dialog = getattr(self.shell, "dialog", None)
        if host is None or host is not dialog or not dialog.is_open:
            return
        for widget in (self.body, self.scroll, self):
            widget.updateGeometry()
        dialog.layout_.activate()
        dialog.place()

    def refit_later(self):
        try:
            self.refit()
        except RuntimeError:                                                      # 그 사이 대화상자가 닫혀 부품이 지워졌다
            pass


class ImportDialog(_Dialog):
    """`글 가져오기` — 종류(Markdown·HTML)·제목·본문(붙여 넣기)·파일에서 읽기·거절 이유·닫기 확인 줄. 칸의 글은 이 부품에만 있다."""

    def __init__(self, shell, controller):
        vm = controller.import_view(0, 0)
        super().__init__(shell, vm["title"])
        self.controller = controller
        self.column.addWidget(UI.label(vm["title"], "h2", wrap=True))
        self.column.addWidget(UI.label(vm["intro"], "body", wrap=True))
        self.column.addWidget(UI.label(vm["kind_label"], "small"))
        self.kinds = ChoiceStrip(vm["kinds"], vm["kind"], shell.post_import_kind, "post:kind", vm["kind_a11y"])
        self.column.addWidget(self.kinds)
        self.kind_note = UI.label("", "caption", wrap=True)
        self.column.addWidget(self.kind_note)
        self.column.addWidget(UI.label(vm["title_label"], "small"))
        self.title_input = UI.TextInput(T["post_im_title_a11y"])
        self.title_input.setProperty("focus_key", "post:title")
        self.title_input.textChanged.connect(lambda _text="": self._edited())
        self.column.addWidget(self.title_input)
        self.column.addWidget(UI.label(vm["title_hint"], "caption", wrap=True))
        self.column.addWidget(UI.label(vm["body_label"], "small"))
        self.body_input = PasteBox(T["post_im_body_a11y"])
        self.body_input.setProperty("focus_key", "post:body")
        self.body_input.textChanged.connect(self._edited)
        self.column.addWidget(self.body_input)
        self.column.addWidget(UI.label(vm["body_hint"], "caption", wrap=True))
        self.count = UI.label("", "caption")
        self.count.setAlignment(Qt.AlignRight)
        self.column.addWidget(self.count)
        self.column.addStretch(1)
        self.state_line = self.status_label("slate")
        self.same_note = self.status_label("orange")                                  # 같은 제목의 글이 이미 있으면 알리는 한 줄(막지는 않는다 — 글 고치기, D-1060)
        self.message = self.status_label("red")
        self.note = self.status_label("blue")
        self.confirm_host = QWidget()
        self.confirm_layout = QVBoxLayout(self.confirm_host)
        self.confirm_layout.setContentsMargins(0, 0, 0, 0)
        self.confirm_layout.setSpacing(K.SPACE["2"])
        self.confirm_buttons = []
        self.same_buttons = []                                                        # 같은 글이 이미 있다는 확인 줄의 단추 둘(`그 글 열기`·`그래도 새 글로 가져오기` — BRIDGE, D-1070)
        status = QWidget()
        box = QVBoxLayout(status)
        box.setContentsMargins(0, 0, K.SPACE["2"], 0)
        box.setSpacing(K.SPACE["2"])
        for widget in (self.state_line, self.same_note, self.confirm_host, self.message, self.note):
            box.addWidget(widget)
        self.outer.addWidget(status)
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["2"])
        self.pick_button = UI.Button("secondary", vm["pick"]["text"], "upload", accessible=vm["pick"]["a11y"], focus_key="post:pick")
        self.pick_button.clicked.connect(lambda _=False: shell.post_import_pick())
        self.cancel_button = UI.Button("secondary", vm["cancel"]["text"], accessible=vm["cancel"]["a11y"], focus_key="post:import-cancel")
        self.cancel_button.clicked.connect(lambda _=False: shell.post_import_cancel())
        self.start_button = UI.Button("primary", vm["start"]["text"], accessible=vm["start"]["a11y"], focus_key="post:import-start")
        self.start_button.clicked.connect(lambda _=False: shell.post_import_start())
        row.addWidget(self.pick_button)
        row.addStretch(1)
        row.addWidget(self.cancel_button)
        row.addWidget(self.start_button)
        self.outer.addLayout(row)
        self.refresh()

    # ---- 칸 ----
    def title_text(self):
        return self.title_input.text()

    def body_text(self):
        """본문 칸의 글 — 가져오기를 누르는 순간 한 번 읽어 값으로 넘긴다(이 부품이 따로 쥐지 않는다)."""
        return self.body_input.toPlainText()

    def body_has_text(self):
        """본문 칸에 글이 이미 있나(파일을 읽으면 그 글이 바뀐다 — 안내 줄이 되돌리는 법을 알린다)."""
        return bool(self.body_input.toPlainText().strip())

    def fill(self, title, body):
        """파일에서 읽은 글을 칸에 채운다(제목 칸이 비어 있을 때만 제목 제안을 넣는다) — 채우는 동안은 '바뀜' 신호를 끈다.
        본문은 **한 번의 편집으로 바꾼다**(전체 선택 뒤 끼워 넣기): 이미 쓴 글이 있었으면 Ctrl+Z 한 번으로 되돌릴 수 있다(되돌리기 기록을 지우지 않는다)."""
        for box in (self.title_input, self.body_input):
            box.blockSignals(True)
        if not self.title_input.text().strip() and title:
            self.title_input.setText(title)
        self.body_input.selectAll()
        self.body_input.insertPlainText(body)
        for box in (self.title_input, self.body_input):
            box.blockSignals(False)
        self._edited()

    def _edited(self):
        """글을 치면 글자 수·단추만 바꾼다(화면 전체·대화상자를 다시 그리지 않는다 — 한글 조합이 끊기지 않게)."""
        if self.controller is None:
            return
        self.controller.import_edited(bool(self.title_input.text().strip() or self.body_input.toPlainText().strip()))
        self._apply(self.controller.import_view(len(self.title_input.text().strip()), len(self.body_input.toPlainText().strip()), self.title_input.text()))

    # ---- 그리기 ----
    def _apply(self, vm):
        self.count.set_text(vm["count"])
        self.count.setAccessibleName(vm["count_a11y"])
        self.kinds.select(vm["kind"])
        self.show_text(self.kind_note, vm["kind_note"])
        self.pick_button.setVisible(vm["pick"]["visible"])
        self.pick_button.setEnabled(vm["pick"]["enabled"])
        self.start_button.setEnabled(vm["start"]["enabled"])
        self.cancel_button.setEnabled(vm["cancel"]["enabled"])
        busy = bool(vm["working"])
        for box in (self.title_input, self.body_input):
            box.setReadOnly(busy)
        self.show_text(self.state_line, vm["working"] or vm["state"])
        self.show_text(self.same_note, vm["same_title"])
        self.show_text(self.message, vm["message"])
        self.show_text(self.note, vm["note"])
        _empty_layout(self.confirm_layout)
        self.confirm_buttons = []
        discard = vm["discard"]
        if discard["open"]:
            question = UI.label(discard["question"], "body", wrap=True)
            question.set_tone("red")
            question.setAccessibleName(discard["question"])
            self.confirm_layout.addWidget(question)
            line = QHBoxLayout()
            line.setSpacing(K.SPACE["2"])
            for info, handler, key, kind in ((discard["yes"], self.shell.post_import_discard_yes, "post:discard-yes", "secondary"), (discard["no"], self.shell.post_import_discard_no, "post:discard-no", "ghost")):
                button = UI.Button(kind, info["text"], accessible=info["a11y"], focus_key=key)
                button.clicked.connect(lambda _=False, call=handler: call())
                line.addWidget(button)
                self.confirm_buttons.append(button)
            line.addStretch(1)
            self.confirm_layout.addLayout(line)
        self.same_buttons = []
        same = vm["same"]
        if same is not None:                                                          # 초안 화면에서 보낸 글과 같은 글이 이미 있다 — 안내는 글 고치기의 같은 제목 안내 그대로, 단추만 둘(막지 않는다)
            note = UI.label(same["note"], "body", wrap=True)
            note.set_tone("orange")
            note.setAccessibleName(same["note"])
            self.confirm_layout.addWidget(note)
            line = QHBoxLayout()
            line.setSpacing(K.SPACE["2"])
            for info, handler, key, kind in ((same["open"], self.shell.post_import_open_same, "post:same-open", "secondary"), (same["again"], self.shell.post_import_again, "post:same-again", "ghost")):
                button = UI.Button(kind, info["text"], accessible=info["a11y"], focus_key=key)
                button.setEnabled(bool(info["enabled"]))
                button.clicked.connect(lambda _=False, call=handler: call())
                line.addWidget(button)
                self.same_buttons.append(button)
            line.addStretch(1)
            self.confirm_layout.addLayout(line)

    def refresh(self):
        """컨트롤러의 뷰모델에 맞게 단추·안내·확인 줄을 바꾼다 — 칸의 글은 건드리지 않는다."""
        if self.controller is None:
            return None
        vm = self.controller.import_view(len(self.title_input.text().strip()), len(self.body_input.toPlainText().strip()), self.title_input.text())
        self._apply(vm)
        self._tab_order()
        self.refit()
        QTimer.singleShot(0, self.refit_later)
        return vm

    def _tab_order(self):
        chain = [self.scroll, *self.kinds.chips.values(), self.title_input, self.body_input, *self.confirm_buttons, *self.same_buttons, self.pick_button, self.cancel_button, self.start_button]
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

    def focus_start(self):
        self.title_input.setFocus(Qt.OtherFocusReason)

    def focus_confirm(self):
        """닫기 확인 줄이 떴을 때 — 안전한 쪽(`계속 쓰기`)에 포커스를 둔다."""
        target = self.confirm_buttons[-1] if self.confirm_buttons else self.cancel_button
        QTimer.singleShot(0, lambda widget=target: self._focus_later(widget))
        target.setFocus(Qt.OtherFocusReason)

    def focus_same(self):
        """같은 글이 이미 있다는 확인 줄이 떴을 때 — 새 글을 만들지 않는 쪽(`그 글 열기`)에 포커스를 둔다."""
        target = self.same_buttons[0] if self.same_buttons else self.cancel_button
        QTimer.singleShot(0, lambda widget=target: self._focus_later(widget))
        target.setFocus(Qt.OtherFocusReason)

    @staticmethod
    def _focus_later(widget):
        try:
            if widget.isEnabled() and widget.isVisible():
                widget.setFocus(Qt.OtherFocusReason)
        except RuntimeError:                                                      # 그 사이 대화상자가 닫혀 부품이 지워졌다
            pass

    def discard(self):
        """대화상자가 닫히거나 바뀔 때(어느 길로든) — 제목·본문 칸을 비운다(되돌리기 기록까지). 여러 번 불러도 같다."""
        try:
            self.title_input.blockSignals(True)
            self.body_input.blockSignals(True)
            UI.wipe_input(self.title_input)
            self.body_input.wipe()
            _empty_layout(self.confirm_layout)
        except RuntimeError:                                                      # 이미 지워진 부품
            pass
        self.confirm_buttons = []
        self.same_buttons = []
        self.controller = None
        return True


class PagesDialog(_Dialog):
    """`GitHub Pages 검토 값` — 분야·언어·대표 이미지 주소·태그·한 줄 설명. 분야 칸 아래에는 블로그 관리에 적어 둔
    분류 칩이 붙어(UXREG-D1-5, D-1167) 누르면 칸에 그 이름이 들어가고, 칩에 없는 분야는 칸에 직접 적는다 —
    칸 글과 같은 칩만 눌린 모양이라 직접 고치면 칩 표시도 따라 풀린다. 대표 이미지 칸 아래에는 본문에 있는
    https 이미지 주소 칩이 붙어(UXREG-D1-6, D-1168) 누르면 그 주소가 칸에 들어가고, 없는 주소는 직접 적는다
    (이미지를 내려받지 않는다). 한 줄 설명은 비우면 본문 앞부분으로 만들어지므로 `고급` 접힘 안에 두고(처음에는 접혀 있고, 이미 값이 있거나 문제 문장이 있으면 펼쳐서 보인다 — 접혀 있어도 칸은 만들어져 값이 사라지지 않는다).
    칸 옆에 문제 문장이 보이고 값은 거절돼도 그대로 남는다. 값은 이 앱을 닫으면 사라진다(파일에 쓰지 않는다)."""

    def __init__(self, shell, controller, raw):
        vm = controller.pages_view()
        super().__init__(shell, vm["title"])
        self.controller = controller
        self.column.addWidget(UI.label(vm["title"], "h2", wrap=True))
        self.column.addWidget(UI.label(vm["intro"], "body", wrap=True))
        self.inputs, self.problem_labels = {}, {}
        self.category_chips, self.category_chip_group = {}, None
        self.image_chips, self.image_chip_group = {}, None
        first = vm["fields"][:1]
        for field in first:
            self._field(field, raw, chips=vm.get("category_chips") or [])
        self.column.addWidget(UI.label(vm["lang"]["label"], "small"))
        self.lang_strip = ChoiceStrip(vm["lang"]["options"], raw.get("lang") or "ko", self._pick_lang, "post:lang", vm["lang"]["a11y"])
        self.lang = raw.get("lang") or "ko"
        self.column.addWidget(self.lang_strip)
        self.problem_labels["lang"] = self._problem()
        self.column.addWidget(self.problem_labels["lang"])
        for field in vm["fields"][1:-1]:
            self._field(field, raw, chips=vm.get("image_chips") or [] if field["name"] == "image_url" else ())
        description = vm["fields"][-1]                                                # 한 줄 설명(T21) — `고급` 접힘(블로그 추가 단계의 번호 칸과 같은 패턴)
        part = QVBoxLayout()
        part.setSpacing(K.SPACE["2"])
        opened = bool((raw.get("description") or "").strip()) or bool(vm["problems"].get("description"))
        self.desc_fold = fold_box(part, opened=opened, show=T["post_pv_advanced_show"], hide=T["post_pv_advanced_hide"],
                                  a11y=T["post_pv_advanced_a11y"], a11y_open=T["post_pv_advanced_a11y_open"],
                                  focus_key="post:fold:description", on_flip=self._flip_description, spacing=K.SPACE["2"])
        self.desc_toggle = self.desc_fold.fold_button
        self._field(description, raw, self.desc_fold)
        self.column.addLayout(part)
        self.column.addStretch(1)
        self.working = self.status_label("slate")
        self.message = self.status_label("red")
        status = QWidget()
        box = QVBoxLayout(status)
        box.setContentsMargins(0, 0, K.SPACE["2"], 0)
        box.setSpacing(K.SPACE["2"])
        box.addWidget(self.working)
        box.addWidget(self.message)
        self.outer.addWidget(status)
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["2"])
        row.addStretch(1)
        self.cancel_button = UI.Button("secondary", vm["cancel"]["text"], accessible=vm["cancel"]["a11y"], focus_key="post:pages-cancel")
        self.cancel_button.clicked.connect(lambda _=False: shell.post_pages_cancel())
        self.start_button = UI.Button("primary", vm["start"]["text"], accessible=vm["start"]["a11y"], focus_key="post:pages-start")
        self.start_button.clicked.connect(lambda _=False: shell.post_pages_start())
        row.addWidget(self.cancel_button)
        row.addWidget(self.start_button)
        self.outer.addLayout(row)
        self.refresh()

    def _problem(self):
        label = UI.label("", "small", wrap=True)
        label.set_tone("red")
        label.setVisible(False)
        return label

    def _field(self, field, raw, layout=None, chips=()):
        layout = self.column if layout is None else layout
        layout.addWidget(UI.label(field["label"], "small"))
        box = UI.TextInput(field["a11y"])
        box.setProperty("focus_key", "post:pv:" + field["name"])
        box.setText(raw.get(field["name"]) or "")
        self.inputs[field["name"]] = box
        layout.addWidget(box)
        if chips:                                                                     # 고르기 칩(분야 UXREG-D1-5·대표 이미지 UXREG-D1-6) — 누르면 칸에 값이 들어가고, 칸을 직접 고치면 눌린 표시가 따라간다
            store = self.category_chips if field["name"] == "category" else self.image_chips
            for chip in chips:
                value = chip.get("value") or chip["text"]
                button = UI.FilterChip(chip["text"], None, value == box.text().strip(),
                                       focus_key="post:pv:" + field["name"] + "-chip:" + chip["text"])
                button.setAccessibleName(chip["a11y"])
                button.clicked.connect(lambda _=False, name=field["name"], picked=value: self._pick_chip(name, picked))
                store[value] = button
            layout.addWidget(UI.chip_row(list(store.values())))
            group = ChipGroup(list(store.values()), self)                             # 묶음 전체가 Tab 정거장 하나, 안에서는 화살표 키
            if field["name"] == "category":
                self.category_chip_group = group
            else:
                self.image_chip_group = group
            box.textChanged.connect(lambda _text, name=field["name"]: self._sync_chips(name))
        layout.addWidget(UI.label(field["hint"], "caption", wrap=True))
        self.problem_labels[field["name"]] = self._problem()
        layout.addWidget(self.problem_labels[field["name"]])

    def _pick_chip(self, field, value):
        self.inputs[field].setText(value)                                             # 칸 글이 정본이다 — 칩은 그 글을 대신 넣어 줄 뿐이다
        self._sync_chips(field)

    def _sync_chips(self, field):
        current = self.inputs[field].text().strip()
        store, group = ((self.category_chips, self.category_chip_group) if field == "category"
                        else (self.image_chips, self.image_chip_group))
        for value, button in store.items():
            button.setChecked(value == current)
        if group is not None:
            group.refresh()

    def _flip_description(self, _opened):
        self.refit()                                                                  # 펼침·접힘으로 키가 달라지면 대화상자 키를 다시 맞춘다
        QTimer.singleShot(0, self.refit_later)

    def _pick_lang(self, key):
        self.lang = key
        self.lang_strip.select(key)

    def values(self):
        """칸에 적힌 값(칸 글) — `검토 시작` 을 누르는 순간 한 번 읽어 컨트롤러에 넘긴다."""
        return {name: box.text() for name, box in self.inputs.items()} | {"lang": self.lang}

    def refresh(self):
        if self.controller is None:
            return None
        vm = self.controller.pages_view()
        if vm["problems"].get("description") and not self.desc_fold.fold_is_open():
            self.desc_fold.fold_set_open(True)                                        # 설명 칸에 문제 문장이 생기면 접힘을 펼쳐서 보인다
        for name, label in self.problem_labels.items():
            self.show_text(label, vm["problems"].get(name, ""))
        self.show_text(self.working, vm["working"])
        self.show_text(self.message, vm["message"])
        self.start_button.setEnabled(vm["start"]["enabled"])
        self.cancel_button.setEnabled(vm["cancel"]["enabled"])
        for box in self.inputs.values():
            box.setReadOnly(bool(vm["working"]))
        for button in (*self.category_chips.values(), *self.image_chips.values()):
            button.setEnabled(not vm["working"])                                      # 검토가 도는 동안에는 분야·대표 이미지도 바꾸지 않는다(칸이 읽기 전용인 것과 같다)
        for group in (self.category_chip_group, self.image_chip_group):
            if group is not None:
                group.refresh()
        chain = [self.scroll, self.inputs["category"], *self.category_chips.values(), *self.lang_strip.chips.values(), self.inputs["image_url"], *self.image_chips.values(), self.inputs["tags"], self.desc_toggle, self.inputs["description"], self.cancel_button, self.start_button]      # 화면에 보이는 순서대로(접혀 있으면 설명 칸은 Tab 정거장이 아니다)
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)
        self.refit()
        QTimer.singleShot(0, self.refit_later)
        return vm

    def focus_start(self):
        self.inputs["category"].setFocus(Qt.OtherFocusReason)

    def focus_problem(self):
        """문제 문장이 있는 첫 칸으로 포커스를 옮긴다(설명 칸이면 접힘부터 펼친다)."""
        if self.problem_labels["description"].text() and not self.desc_fold.fold_is_open():
            self.desc_fold.fold_set_open(True)
        for name in ("category", "lang", "image_url", "tags", "description"):
            if self.problem_labels[name].isVisible():
                target = self.lang_strip.chips[self.lang] if name == "lang" else self.inputs[name]
                target.setFocus(Qt.OtherFocusReason)
                return name
        return None

    def discard(self):
        try:
            for box in self.inputs.values():
                box.blockSignals(True)
                UI.wipe_input(box)
        except RuntimeError:
            pass
        self.controller = None
        return True
