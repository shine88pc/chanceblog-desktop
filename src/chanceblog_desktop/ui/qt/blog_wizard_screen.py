"""블로그 추가 단계 화면(UXREG-B) — 뷰모델(`ui/core/blog_wizard.view_of`)만 그리는 Qt 부품이다.

위에서 아래로 쌓이는 단계 카드: 끝난 단계는 한 줄 요약 + `다시 하기`, 지금 단계는 펼쳐서 머리글·알림·일하는 중·입력 칸·목록 칩·확인 상자·끝 상자·행동 단추를 보이고, 예정 단계는 제목만 보인다.
번호 칸은 `고급` 접힘 안에 있다(처음에는 접혀 있고 오류가 있으면 펼쳐서 보인다). 행동 단추의 모양은 뷰모델의 `style`(primary·secondary·chip·link→ghost)을 따르고, 꺼진 단추는 이유(`why`)를 툴팁·접근 설명과 단추 아래 한 줄로 보인다.

칸을 고치는 동안 화면을 통째로 다시 그리지 않는다(`update`): 구조(단계·칸·칩·단추 구성)가 같으면 오류 글·단추 켜짐·알림만 그 자리에서 바꾸고, 구조가 바뀌어 다시 짜야 할 때도 치던 글·커서·포커스를 같은 칸으로 되돌린다(기존 `update_blogs_live` 패턴).
눌림은 콜백으로만 알린다 — `on_press(행동 사전)` · `on_edit(칸 이름, 글)` · `on_redo(단계)` · `on_pick(목록 순서)` · `on_fallback()` · `on_leave()`. 파일·서비스·접속 호출은 이 파일에 없다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.text import T
from . import components as UI
from .blog_parts import FormScroll, NoticeBar, fold_box

STYLE_KIND = {"primary": "primary", "secondary": "secondary", "link": "ghost", "ghost": "ghost"}
NOTICE_TONES = ("ok", "info", "warning", "error")


def _action_key(action):
    value = action.get("value")
    return "blogwiz:act:" + str(action.get("id")) + (":" + str(value) if value not in (None, "") else "")


class BlogWizardPanel(QWidget):
    """단계 카드 묶음 하나. `view` 는 `view_of` 뷰모델, 콜백은 셸(`blog_wizard_actions`)이 준다."""

    def __init__(self, view, *, on_press=None, on_edit=None, on_redo=None, on_pick=None, on_fallback=None, on_leave=None):
        super().__init__()
        self._on_press = on_press or (lambda action: None)
        self._on_edit = on_edit or (lambda name, text: None)
        self._on_redo = on_redo or (lambda step: None)
        self._on_pick = on_pick or (lambda index: None)
        self._on_fallback = on_fallback
        self._on_leave = on_leave
        self.view = None
        self.fields = {}                                                     # 칸 이름 → 입력 부품
        self.field_errors = {}                                               # 칸 이름 → 오류 글 부품
        self.buttons = []                                                    # 행동 단추들(뷰모델 순서)
        self.action_buttons = {}                                             # focus_key → 단추
        self.choice_buttons = {}                                             # 목록 순서 → 칩
        self.redo_buttons = {}                                               # 단계 → 다시 하기 단추
        self.step_rows = {}                                                  # 단계 → 카드/줄 부품
        self.headline = self.notice_bar = self.working_label = None
        self.confirm_box = self.done_box = None
        self._why_label = None
        self._notice_holder = None
        self._dirty_fields = {}                                              # 사용자가 친 칸의 글 — 다시 짜도 사라지지 않게
        self._advanced_open = False
        self.setAccessibleName(T["blogwiz_title"])
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self._holder = QWidget()
        self._column = QVBoxLayout(self._holder)
        self._column.setContentsMargins(K.SPACE["5"], K.SPACE["4"], K.SPACE["5"], K.SPACE["5"])
        self._column.setSpacing(K.SPACE["3"])
        self.scroll = FormScroll(self._holder)
        self.scroll.setAccessibleName(T["blogwiz_steps_a11y"])
        outer.addWidget(self.scroll, 1)
        self.update(view)

    # ---- 구조 서명 — 같으면 그 자리에서만 바꾼다 ----
    @staticmethod
    def _signature(view):
        fields = view.get("fields") or {}
        return (view.get("current"), view.get("kind"),
                tuple((step["id"], step["state"], bool(step.get("can_redo"))) for step in view.get("steps") or ()),
                tuple(name for name in ("address", "name", "number") if (fields.get(name) or {}).get("visible")),
                tuple(choice["index"] for choice in view.get("choices") or ()),
                tuple((action["id"], str(action.get("value")), action.get("style")) for action in view.get("actions") or ()),
                bool(view.get("confirm")), bool(view.get("done")), bool(view.get("working")))

    def update(self, view):
        """새 뷰모델을 그린다 — 구조가 같으면 그 자리에서, 다르면 치던 글·커서·포커스를 지키며 다시 짠다.
        칸 값은 뷰모델이 정본이다: 목록 재선택·다시 하기처럼 상태가 칸을 갈아 끼우면 화면 글도 그 값으로 맞춘다(보이는 것과 저장될 것이 어긋나지 않게).
        제출 전 주소 글만은 상태 기계로 가지 않으므로 같은 주소 단계 안에서는 친 글을 지킨다."""
        previous = self.view
        visible = {name for name, spec in (view.get("fields") or {}).items() if spec.get("visible")}
        self._dirty_fields = {name: text for name, text in self._dirty_fields.items() if name in visible}
        if previous is not None and self._signature(view) == self._signature(previous):
            self.view = view
            self._update_live(view)
            return
        focus_key, cursor, selection = self._capture_focus()
        typed = {}
        if previous is not None and previous.get("current") == view.get("current") == "address" and "address" in self._dirty_fields:
            typed["address"] = self._dirty_fields["address"]
        else:
            self._dirty_fields.pop("address", None)
        self.view = view
        self._rebuild(view, typed)
        self._restore_focus(focus_key, cursor, selection)

    def unsaved_address(self):
        """제출하지 않은 주소 칸 글 — 뷰모델의 주소와 다르게 친 글이 있으면 그 글, 없으면 빈 글. 셸의 나가기 확인이 센다."""
        box = self.fields.get("address")
        if box is None or "address" not in self._dirty_fields:
            return ""
        spec = ((self.view or {}).get("fields") or {}).get("address") or {}
        text = box.text()
        return text if text.strip() and text != spec.get("text", "") else ""

    def _capture_focus(self):
        widget = QApplication.focusWidget()
        while widget is not None and not widget.property("focus_key"):
            widget = widget.parentWidget()
        if widget is None or not self.isAncestorOf(widget):
            return None, None, None
        cursor = widget.cursorPosition() if hasattr(widget, "cursorPosition") else None
        selection = (widget.selectionStart(), widget.selectionEnd()) if hasattr(widget, "selectionStart") and widget.hasSelectedText() else None
        return widget.property("focus_key"), cursor, selection

    def _restore_focus(self, focus_key, cursor, selection):
        if not focus_key:
            return
        for widget in self.findChildren(QWidget):
            if widget.property("focus_key") == focus_key and widget.isVisibleTo(self) and widget.isEnabled() and widget.focusPolicy() != Qt.NoFocus:
                widget.setFocus(Qt.OtherFocusReason)
                if cursor is not None and hasattr(widget, "setCursorPosition"):
                    widget.setCursorPosition(min(cursor, len(widget.text())))
                if selection is not None and hasattr(widget, "setSelection"):
                    widget.setSelection(selection[0], selection[1] - selection[0])
                return

    # ---- 그 자리 갱신(칸 편집 중) ----
    def _update_live(self, view):
        if self.headline is not None:
            self.headline.set_text(view.get("headline") or "")
        self._set_notice(view.get("notice"))
        if self.working_label is not None:
            self.working_label.set_text(view.get("working_text") or "")
        fields = view.get("fields") or {}
        for name, box in self.fields.items():
            spec = fields.get(name) or {}
            if name != "address" and box.text() != spec.get("text", ""):
                cursor = box.cursorPosition() if box.hasFocus() else None
                box.blockSignals(True)
                box.setText(spec.get("text", ""))
                box.blockSignals(False)
                if cursor is not None:
                    box.setCursorPosition(min(cursor, len(box.text())))
                self._dirty_fields.pop(name, None)                           # 상태가 칸을 갈아 끼웠다(목록 재선택 등) — 옛 친 글은 거둔다
            elif name == "address" and name not in self._dirty_fields and box.text() != spec.get("text", "") and not box.hasFocus():
                box.blockSignals(True)
                box.setText(spec.get("text", ""))
                box.blockSignals(False)
            if "editable" in spec:
                box.setEnabled(bool(spec["editable"]))
            error = self.field_errors.get(name)
            if error is not None:
                error.set_text(spec.get("error") or "")
                error.setVisible(bool(spec.get("error")))
        for button, action in zip(self.buttons, view.get("actions") or ()):
            self._apply_action_state(button, action)
        self._set_why(view)
        for choice in view.get("choices") or ():
            chip = self.choice_buttons.get(choice["index"])
            if chip is not None:
                chip.setChecked(bool(choice.get("chosen")))

    @staticmethod
    def _apply_action_state(button, action):
        button.setEnabled(bool(action.get("enabled", True)))
        why = action.get("why") or ""
        button.setAccessibleDescription(why)
        UI.with_tooltip(button, why)

    def _set_why(self, view):
        if self._why_label is None:
            return
        whys = [action["why"] for action in view.get("actions") or () if not action.get("enabled", True) and action.get("why")]
        self._why_label.set_text(whys[0] if whys else "")
        self._why_label.setVisible(bool(whys))

    def _set_notice(self, notice):
        if self._notice_holder is None:
            return
        layout = self._notice_holder.layout()
        old = self.notice_bar
        self.notice_bar = NoticeBar(notice["tone"] if notice["tone"] in NOTICE_TONES else "info", notice["text"]) if notice else None
        if self.notice_bar is not None:
            layout.addWidget(self.notice_bar)
            self.notice_bar.show()
        if old is not None:
            layout.removeWidget(old)
            old.hide()
            old.setParent(None)
            old.deleteLater()
        self._notice_holder.setVisible(self.notice_bar is not None)

    # ---- 다시 짜기 ----
    def _rebuild(self, view, typed):
        while self._column.count():
            item = self._column.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self.fields, self.field_errors, self.buttons = {}, {}, []
        self.action_buttons, self.choice_buttons, self.redo_buttons, self.step_rows = {}, {}, {}, {}
        self.headline = self.notice_bar = self.working_label = None
        self.confirm_box = self.done_box = None
        self._why_label = self._notice_holder = None
        self._column.addWidget(UI.label(T["blogwiz_title"], "h2", wrap=True))
        steps = view.get("steps") or []
        total = len(steps)
        for step in steps:
            self._column.addWidget(self._step_card(view, step, total, typed))
        self._column.addStretch(1)
        self._column.addLayout(self._footer(view))

    def _step_card(self, view, step, total, typed):
        frame, column = UI.Card((K.SPACE["4"], K.SPACE["3"], K.SPACE["4"], K.SPACE["3"]))
        column.setSpacing(K.SPACE["2"])
        self.step_rows[step["id"]] = frame
        frame.setAccessibleName(T["blogwiz_step_number"].format(total=total, n=step["number"]) + " " + step["title"])
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(K.SPACE["2"])
        if step["state"] == "done":
            badge = UI.Badge("ok", str(step["number"]))
        elif step["state"] == "current":
            badge = UI.Badge("info", str(step["number"]))
        else:
            badge = UI.Badge("muted", str(step["number"]))
        head.addWidget(badge, 0, Qt.AlignTop)
        if step["state"] in ("done", "skipped"):
            head.addWidget(UI.label(step.get("summary") or step["title"], "body", wrap=True), 1)
            if step.get("can_redo"):
                redo = UI.Button("ghost", T["blogwiz_act_redo"], size="sm",
                                 accessible=step["title"] + " " + T["blogwiz_act_redo"], focus_key="blogwiz:redo:" + step["id"])
                redo.clicked.connect(lambda _=False, name=step["id"]: self._on_redo(name))
                self.redo_buttons[step["id"]] = redo
                head.addWidget(redo, 0, Qt.AlignTop)
        elif step["state"] == "current":
            head.addWidget(UI.label(step["title"], "h3", wrap=True), 1)
        else:
            head.addWidget(UI.label(step["title"], "sub", wrap=True), 1)      # 아직 할 단계 제목은 보조 글 색(sub) — 흐린 글(muted)은 빈 값에만 쓴다(문장 색 규칙)
        column.addLayout(head)
        if step["state"] == "current":
            self._current_body(view, column, typed)
        return frame

    def _current_body(self, view, column, typed):
        self.headline = UI.label(view.get("headline") or "", "body", wrap=True)
        column.addWidget(self.headline)
        self._notice_holder = QWidget()
        holder_layout = QVBoxLayout(self._notice_holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.setSpacing(0)
        column.addWidget(self._notice_holder)
        self._set_notice(view.get("notice"))
        if view.get("working"):
            self.working_label = UI.label(view.get("working_text") or "", "sub", wrap=True)
            self.working_label.setAccessibleName(view.get("working_text") or "")
            column.addWidget(self.working_label)
        fields = view.get("fields") or {}
        for name in ("address", "name"):
            spec = fields.get(name) or {}
            if spec.get("visible"):
                column.addWidget(self._field(name, spec, typed))
        if view.get("choices"):
            column.addWidget(UI.label(view.get("choices_title") or "", "small"))
            chips = []
            for choice in view["choices"]:
                chip = UI.FilterChip(choice["text"], None, bool(choice.get("chosen")),
                                    focus_key="blogwiz:choice:" + str(choice["index"]), full=choice.get("full") or None)
                chip.setAccessibleName(choice.get("a11y") or choice["text"])
                chip.clicked.connect(lambda _=False, chip=chip, chosen=bool(choice.get("chosen")), index=choice["index"]: self._pick(chip, chosen, index))
                self.choice_buttons[choice["index"]] = chip
                chips.append(chip)
            row = UI.chip_row(chips)
            row.setAccessibleName(view.get("choices_title") or "")
            column.addWidget(row)
        number = fields.get("number") or {}
        if number.get("visible"):
            part = QVBoxLayout()
            part.setSpacing(K.SPACE["2"])
            opened = self._advanced_open or bool(number.get("error"))
            inner = fold_box(part, opened=opened, show=T["blogwiz_advanced_show"], hide=T["blogwiz_advanced_hide"],
                             a11y=T["blogwiz_advanced_a11y"], a11y_open=T["blogwiz_advanced_a11y_open"],
                             focus_key="blogwiz:fold:number", on_flip=self._flip_advanced, spacing=K.SPACE["2"])
            inner.addWidget(self._field("number", number, typed))
            column.addLayout(part)
        if view.get("confirm"):
            self.confirm_box = self._confirm(view["confirm"])
            column.addWidget(self.confirm_box)
        if view.get("done"):
            self.done_box = self._done(view["done"])
            column.addWidget(self.done_box)
        if view.get("actions"):
            column.addLayout(self._actions(view))
        self._why_label = UI.label("", "caption", wrap=True)
        self._why_label.set_tone("orange")
        column.addWidget(self._why_label)
        self._set_why(view)

    def _flip_advanced(self, opened):
        self._advanced_open = bool(opened)

    def _pick(self, chip, chosen, index):
        chip.setChecked(chosen)                                              # 고름 표시는 뷰모델의 것으로 — 눌러서 저절로 켜지거나 꺼지지 않는다
        self._on_pick(index)

    def _field(self, name, spec, typed):
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(K.SPACE["1"])
        column.addWidget(UI.label(spec.get("label") or "", "small"))
        edit = UI.TextInput(spec.get("label") or "", spec.get("placeholder") or "")
        edit.setProperty("focus_key", "blogwiz:field:" + name)
        text = typed.get(name, spec.get("text", ""))
        edit.blockSignals(True)
        edit.setText(text)
        edit.blockSignals(False)
        if "editable" in spec:
            edit.setEnabled(bool(spec["editable"]))
        edit.textChanged.connect(lambda value, field=name: self._edited(field, value))
        edit.returnPressed.connect(lambda field=name: self._submit(field))
        self.fields[name] = edit
        column.addWidget(edit)
        if spec.get("help"):
            column.addWidget(UI.label(spec["help"], "caption", wrap=True))
        error = UI.label(spec.get("error") or "", "caption", wrap=True)
        error.set_tone("red")
        error.setVisible(bool(spec.get("error")))
        self.field_errors[name] = error
        column.addWidget(error)
        return box

    def _edited(self, name, text):
        self._dirty_fields[name] = text
        if name in ("name", "number"):
            self._on_edit(name, text)

    def _submit(self, name):
        """Enter 제출 — 주소 칸은 주소 확인, 이름·번호 칸은 등록하기(켜져 있을 때만)."""
        wanted = "submit_address" if name == "address" else "register"
        for action in (self.view or {}).get("actions") or ():
            if action["id"] == wanted and action.get("enabled", True):
                self._press(action)
                return

    def _press(self, action):
        if action.get("needs") == "text":
            box = self.fields.get("address")
            self._dirty_fields.pop("address", None)
            self._on_press({**action, "text_value": box.text() if box is not None else ""})
        else:
            self._on_press(action)

    def _actions(self, view):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(K.SPACE["2"])
        chips = []
        for action in view["actions"]:
            if action.get("style") == "chip":
                chip = UI.FilterChip(action["text"], None, False, focus_key=_action_key(action))
                chip.setAccessibleName(action.get("a11y") or action["text"])
                self._apply_action_state(chip, action)
                chip.clicked.connect(lambda _=False, chip=chip, item=action: (chip.setChecked(False), self._press(item)))
                button = chip
                chips.append(chip)
            else:
                button = UI.Button(STYLE_KIND.get(action.get("style"), "secondary"), action["text"],
                                   accessible=action.get("a11y") or action["text"], focus_key=_action_key(action))
                self._apply_action_state(button, action)
                button.clicked.connect(lambda _=False, item=action: self._press(item))
            self.buttons.append(button)
            self.action_buttons[_action_key(action)] = button
            if not chips or button is not chips[-1]:
                row.addWidget(button, 0, Qt.AlignLeft)
        if chips:
            row.insertWidget(0, UI.chip_row(chips), 1)
        row.addStretch(1)
        return row

    def _confirm(self, confirm):
        frame, column = UI.Card((K.SPACE["4"], K.SPACE["3"], K.SPACE["4"], K.SPACE["3"]))
        column.setSpacing(K.SPACE["1"])
        column.addWidget(UI.label(confirm.get("title") or "", "h3", wrap=True))
        if confirm.get("name"):
            column.addWidget(UI.label(confirm["name"], "body_lg", wrap=True))
        if confirm.get("url"):
            column.addWidget(UI.label(confirm["url"], "caption", wrap=True))
        column.addWidget(UI.label(confirm.get("text") or "", "caption", wrap=True))
        frame.setAccessibleName(confirm.get("title") or "")
        return frame

    def _done(self, done):
        frame, column = UI.Card((K.SPACE["4"], K.SPACE["3"], K.SPACE["4"], K.SPACE["3"]))
        column.setSpacing(K.SPACE["1"])
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.addWidget(UI.label(done.get("title") or "", "h3", wrap=True), 1)
        if done.get("checked"):
            head.addWidget(UI.Badge("ok", T["blogwiz_done_checked"]), 0, Qt.AlignTop)
        column.addLayout(head)
        column.addWidget(UI.label(done.get("text") or "", "body", wrap=True))
        frame.setAccessibleName(done.get("title") or "")
        return frame

    def _footer(self, view):
        """기존 방식(fallback)과 나가기 — 단계 뷰모델 밖의 셸 이동이다(기존 폼·종류 고르기는 그대로 남는다)."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(K.SPACE["2"])
        if self._on_fallback is not None and view.get("current") != "done":
            fallback = UI.Button("ghost", T["blogwiz_act_fallback"], size="sm", focus_key="blogwiz:fallback")
            fallback.clicked.connect(lambda _=False: self._on_fallback())
            self.fallback_button = fallback
            row.addWidget(fallback, 0, Qt.AlignLeft)
        else:
            self.fallback_button = None
        row.addStretch(1)
        if self._on_leave is not None:                                       # 완료 단계에서도 블로그 관리로 나갈 수 있다(UI_STATES 와 같다)
            leave = UI.Button("ghost", T["blogwiz_act_leave"], size="sm", focus_key="blogwiz:leave")
            leave.clicked.connect(lambda _=False: self._on_leave())
            self.leave_button = leave
            row.addWidget(leave, 0, Qt.AlignRight)
        else:
            self.leave_button = None
        return row


__all__ = ["BlogWizardPanel"]
