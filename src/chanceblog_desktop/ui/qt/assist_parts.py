"""AI 글쓰기 길 카드(AI-1c, 초안 화면) — 점검표 카드와 `AI 자동 보완` 카드를 보드(`ui/core/assist_view.py` 의 `AssistBoard.view()`)가 준 값(사전)으로만 그린다.
서비스·콘텐츠·어댑터·클립보드를 모르고, 눌림·입력은 모두 셸의 `assist_*` 처리 함수(`assist_actions.AssistActionsMixin`)로 보낸다 — 요청서·AI 는 `보완하기`·`추가 보완`·`복사`·`답 읽기` 단추를 눌렀을 때만 시작한다(체크·방식·프롬프트·펼침은 아니다).

두 카드가 한 덩어리로 본문 카드 바로 아래에 놓인다(`draft_screen._normal_page`):
  1) **글 점검표 카드** — 항상 보이는 접힌 한 줄(제목·요약·`다시 점검`·`펼쳐 보기`), 펼치면 지표 줄(번호 순). 글을 치면 '낡음' 한 줄만 켜지고 다시 재지 않는다.
  2) **AI 자동 보완 카드** — 체크박스(처음 해제) · 켜면 같은 줄 오른쪽에 `보완 방식`(`QComboBox`) · 프롬프트 칸·글자 수·안내·`보완하기` · 단계별 칸(일하는 중·복사 길·실패·결과).
     프롬프트 칸·붙여 넣기 칸은 **처음 필요할 때 만든다**(체크를 켜기 전·복사 단계 전에는 화면에 글 받는 부품이 늘지 않는다 — 입력 칸 표 `docs/UI_INPUTS.md` 가 말한 그대로).

AI 가 준 글(요청서·답 원문)은 모두 `components.Label`(글자 그대로, 서식 읽기 없음)로만 그린다 — 링크·서식으로 읽는 부품과 새 `QLabel` 하위 클래스는 없다. 색·글꼴은 토큰(스타일시트)에서만 오고 여기서 직접 적지 않는다.
카드는 한 번 만든 뒤 `apply(view)` 로 그 자리에서 바꾼다(글을 치는 동안 화면 전체를 다시 그리지 않는다 — 커서·한글 조합이 사라지지 않게). 모양이 바뀌어 Tab 정거장이 달라졌으면 `apply` 가 True 를 돌려준다.
결과 단계에서는 제안 줄(`반영` 상자·제목 후보 라디오 줄)·요약·좌우 비교(`Label` 열 둘)·`이대로 사용`·`추가 보완`·`되돌리기` 가 보이고, 좌우 비교가 원래 글을 보여 주므로 본문 카드는 접힌다(`folds_body` — 화면이 그 값으로 접는다, `원래 글 펼치기` 로 다시 펼친다).
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QBrush, QColor, QTextCursor
from PySide6.QtWidgets import QApplication, QComboBox, QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.text import T
from . import components as UI
from . import theme
from .blog_parts import NoticeBar
from .draft_parts import TextArea, lines_box

NOTICE_LEVELS = {"ok": "ok", "info": "info", "warn": "warning", "warning": "warning", "error": "error"}      # 보드·복사 단계의 한 줄 톤 → 알림 줄 수준
TONES = {"ok": "green", "info": "blue", "warn": "orange", "error": "red"}                                      # 한 줄 글의 톤(`components.Label.set_tone`)
VERDICT_TONES = {"pass": "green", "review": "orange", "block": "red"}                                          # 제안 하나의 관문 결과 낱말(통과·확인 권장·막힘)의 톤 — 낱말이 늘 함께 있어 색만으로 알리지 않는다
ROW_TONES = {"added": "green", "new": "green", "before": "orange"}                                             # 좌우 비교에서 줄 머리 꼬리표의 톤
ASK_ROWS_HEIGHT = K.SIZE["input_h"] * 2                                                                         # 프롬프트 칸의 최소 높이(두 줄 남짓)
PASTE_ROWS_HEIGHT = K.SIZE["input_h"] * 3                                                                       # 붙여 넣기 칸의 최소 높이


def _clear(layout):
    """배치 안의 것을 모두 치운다 — 위젯은 한 번만 꺼내 부모를 떼고 지운다(꺼낸 항목에서 다시 꺼내면 None)."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            _clear(item.layout())


def _set_button(button, text):
    """단추의 글과 읽는 이름을 함께 바꾼다(`&` 는 단축키가 아니라 글자로)."""
    button.setText(UI.ampersand_safe_text(text))
    button.setAccessibleName(text)


def _fill_actions(layout, actions, handler, prefix, kind="secondary"):
    """메시지 단추들(`[{key, text}]`)을 한 줄에 놓는다 → 만든 단추 목록. 단추 이름은 공급자가 준 그대로다."""
    _clear(layout)
    buttons = []
    for item in actions:
        button = UI.Button(kind, item["text"], size="sm", accessible=item["text"], focus_key=f"{prefix}:{item['key']}")
        button.clicked.connect(lambda _=False, key=item["key"]: handler(key))
        layout.addWidget(button)
        buttons.append(button)
    layout.addStretch(1)
    return buttons


def _holder():
    """위젯 하나 + 세로 배치(여백 0) — 단계별 칸의 틀."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(K.SPACE["2"])
    return box, layout


class _FocusWatch(QObject):
    """칸이 포커스를 잃을 때 한 번 알린다(프롬프트 마지막 값 확정) — 글을 읽거나 고치지 않는다."""

    def __init__(self, box, on_out):
        super().__init__(box)
        self._on_out = on_out
        box.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.FocusOut:
            self._on_out()
        return False


class AssistCard:
    """점검표 카드 + AI 자동 보완 카드 — `root` 하나를 화면이 본문 카드 아래에 붙인다. 눌림은 `shell.assist_*` 로 가고 값은 `apply(view)` 로 들어온다."""

    def __init__(self, shell, view, paste_text="", labels=None):
        self.shell = shell
        self.labels = dict(labels or {})                                 # 공급자가 정한 단추 이름(`복사`·`되돌리기`)과 지금 `보완하기` 단추의 글 — 보이기 전에도 접근 이름이 있게 처음부터 넣는다
        self.root = QWidget()
        self.ask = self.paste = None
        self._paste_start = paste_text
        self._seen = {}                                                  # 부분마다 마지막으로 그린 모양(같으면 다시 만들지 않는다)
        self._stops_seen = None
        self._problem_where = None
        column = QVBoxLayout(self.root)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(K.LAYOUT["gap"])
        column.addWidget(self._build_checks())
        column.addWidget(self._build_assist())
        self.fail_buttons, self.copy_first_buttons, self.copy_message_buttons, self.limit_buttons, self.problem_buttons, self.result_message_buttons = [], [], [], [], [], []
        self.apply(view)

    # ---- 점검표 카드 -------------------------------------------------------------------------------------------------------------------
    def _build_checks(self):
        card, inner = UI.Card((16, 12, 16, 12), kind="plain")
        inner.setSpacing(K.SPACE["2"])
        head = QHBoxLayout()
        head.setSpacing(K.SPACE["3"])
        self.checks_title = UI.label(T["assist_card_title"], "h3")
        head.addWidget(self.checks_title, 0, Qt.AlignVCenter)
        self.checks_summary = UI.label("", "small", wrap=True)
        head.addWidget(self.checks_summary, 1, Qt.AlignVCenter)
        recheck_name = f"{T['assist_card_title']} {T['assist_recheck']}"
        self.recheck = UI.Button("ghost", T["assist_recheck"], size="sm", accessible=recheck_name, focus_key="assist-recheck")
        self.recheck.clicked.connect(lambda _=False: self.shell.assist_recheck())
        head.addWidget(self.recheck, 0, Qt.AlignVCenter)
        self.toggle = UI.Button("ghost", T["assist_card_open"], size="sm", accessible=f"{T['assist_card_title']} {T['assist_card_open']}", focus_key="assist-card-toggle")
        self.toggle.clicked.connect(lambda _=False: self.shell.assist_toggle_card())
        head.addWidget(self.toggle, 0, Qt.AlignVCenter)
        inner.addLayout(head)
        self.checks_stale = UI.label("", "caption", wrap=True)
        self.checks_stale.set_tone("orange")
        inner.addWidget(self.checks_stale)
        self.rows_box = lines_box()
        inner.addWidget(self.rows_box)
        self.checks_notes = UI.label("", "caption", wrap=True)
        inner.addWidget(self.checks_notes)
        card.setAccessibleName(T["assist_card_title"])
        return card

    def _apply_checks(self, card):
        summary = card["summary"]
        self.checks_summary.set_text(summary)
        self.checks_summary.setVisible(bool(summary))
        self.checks_stale.set_text(card["stale"])
        self.checks_stale.setVisible(bool(card["stale"]))
        self.recheck.setEnabled(not card["busy"])
        self.toggle.setText(UI.ampersand_safe_text(card["toggle"]))
        self.toggle.setAccessibleName(f"{card['title']} {card['toggle']}")
        rows = card["rows"] if card["open"] else []
        signature = tuple((row["key"], row["number"], row["state"], row["line"], row["level"], row["hint"], tuple(row["notes"])) for row in rows)
        if signature != self._seen.get("rows"):
            self._seen["rows"] = signature
            self._fill_rows(rows)
        self.rows_box.setVisible(bool(rows))
        notes = " ".join(card["notes"]) if card["open"] else ""
        self.checks_notes.set_text(notes)
        self.checks_notes.setVisible(bool(notes))

    def _fill_rows(self, rows):
        layout = self.rows_box.layout()
        _clear(layout)
        for row in rows:
            box = QWidget()
            lines = QVBoxLayout(box)
            lines.setContentsMargins(K.SPACE["2"], 0, 0, K.SPACE["2"])
            lines.setSpacing(K.SPACE["1"])
            lines.addWidget(UI.label(f"{row['number']}. {row['name']} · {row['state_label']}", "body"))
            lines.addWidget(UI.label(row["line"], "small", wrap=True))
            tags = " · ".join(part for part in (row["level_label"], row["help"]) if part)
            if tags:
                lines.addWidget(UI.label(tags, "caption", wrap=True))
            for note in row["notes"]:
                lines.addWidget(UI.label(note, "caption", wrap=True))
            if row["hint"]:
                hint = UI.label(row["hint"], "caption", wrap=True)
                hint.set_tone("orange")
                lines.addWidget(hint)
            if row["help_long"]:
                box.setAccessibleDescription(row["help_long"])
            layout.addWidget(box)

    # ---- AI 자동 보완 카드 ------------------------------------------------------------------------------------------------------------
    def _build_assist(self):
        card, inner = UI.Card((16, 12, 16, 12), kind="plain")
        inner.setSpacing(K.SPACE["2"])
        top = QHBoxLayout()
        top.setSpacing(K.SPACE["3"])
        self.check = UI.Toggle(T["assist_check_label"], T["assist_check_label"])
        self.check.setProperty("focus_key", "assist-check")
        self.check.toggled.connect(lambda flag: self.shell.assist_set_on(bool(flag)))
        top.addWidget(self.check, 0, Qt.AlignVCenter)
        top.addStretch(1)
        self.mode_row = QWidget()
        mode_layout = QHBoxLayout(self.mode_row)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(K.SPACE["2"])
        mode_layout.addWidget(UI.label(T["assist_mode_label"], "small"), 0, Qt.AlignVCenter)
        self.mode = self._make_mode()
        mode_layout.addWidget(self.mode, 0, Qt.AlignVCenter)
        top.addWidget(self.mode_row, 0, Qt.AlignVCenter)
        inner.addLayout(top)
        self.check_hint = UI.label(T["assist_check_hint"], "caption", wrap=True)
        inner.addWidget(self.check_hint)
        self.mode_info, info = _holder()
        self.mode_hint = UI.label(T["assist_mode_hint"], "caption", wrap=True)
        info.addWidget(self.mode_hint)
        self.mode_reason = UI.label("", "caption", wrap=True)
        self.mode_reason.set_tone("orange")
        info.addWidget(self.mode_reason)
        inner.addWidget(self.mode_info)
        self.tone_row = QWidget()                                       # 말투 프로필 고르기(D-1173) — 이름표는 small, 안내 caption(빈 값 안내도 muted 아님 — 문장 색 규칙)
        tone_layout = QHBoxLayout(self.tone_row)
        tone_layout.setContentsMargins(0, 0, 0, 0)
        tone_layout.setSpacing(K.SPACE["2"])
        tone_layout.addWidget(UI.label(T["assist_tone_label"], "small"), 0, Qt.AlignVCenter)
        self.tone = self._make_tone()
        tone_layout.addWidget(self.tone, 0, Qt.AlignVCenter)
        tone_layout.addStretch(1)
        inner.addWidget(self.tone_row)
        self.tone_hint = UI.label(T["assist_tone_hint"], "caption", wrap=True)
        inner.addWidget(self.tone_hint)
        self.applied_row = QWidget()                                    # `AI 반영함` 칩과 `되돌리기` — 반영한 뒤(저장 전)에만, 체크를 꺼도 남는다
        applied = QHBoxLayout(self.applied_row)
        applied.setContentsMargins(0, 0, 0, 0)
        applied.setSpacing(K.SPACE["3"])
        self.badge = UI.Badge("info", T["assist_badge"])
        applied.addWidget(self.badge, 0, Qt.AlignVCenter)
        self.undo_button = UI.Button("secondary", self.labels.get("undo", ""), size="sm", accessible=self.labels.get("undo", ""), focus_key="assist-undo")
        self.undo_button.clicked.connect(lambda _=False: self.shell.assist_act("undo"))
        applied.addWidget(self.undo_button, 0, Qt.AlignVCenter)
        self.undo_hint = UI.label("", "caption", wrap=True)
        applied.addWidget(self.undo_hint, 1, Qt.AlignVCenter)
        inner.addWidget(self.applied_row)
        self.notice_box, self.notice_layout = _holder()
        inner.addWidget(self.notice_box)
        self._build_ask(inner)
        self._build_run(inner)
        self._build_working(inner)
        self._build_copy(inner)
        self._build_failed(inner)
        self._build_result(inner)
        card.setAccessibleName(T["assist_check_label"])
        return card

    def _make_mode(self):
        box = QComboBox()
        box.setMinimumHeight(K.SIZE["input_h"])
        box.setProperty("focus_key", "assist-mode")
        box.setAccessibleName(T["assist_mode_label"])
        box.activated.connect(self._mode_picked)
        return box

    def _mode_picked(self, index):
        key = self.mode.itemData(index)
        if isinstance(key, str):
            self.shell.assist_set_mode(key)

    def _make_tone(self):
        box = QComboBox()
        box.setMinimumHeight(K.SIZE["input_h"])
        box.setProperty("focus_key", "assist-tone")
        box.setAccessibleName(T["assist_tone_label"])
        box.activated.connect(self._tone_picked)
        return box

    def _tone_picked(self, index):
        key = self.tone.itemData(index)
        if isinstance(key, str):
            self.shell.assist_set_tone_profile(key)

    def _build_ask(self, inner):
        self.ask_box, self.ask_layout = _holder()
        self.ask_layout.addWidget(UI.label(T["assist_ask_label"], "small"))
        self.ask_count = UI.label("", "caption")
        self.ask_layout.addWidget(self.ask_count)
        self.ask_hint = UI.label("", "caption", wrap=True)
        self.ask_layout.addWidget(self.ask_hint)
        self.ask_warn = UI.label("", "caption", wrap=True)
        self.ask_layout.addWidget(self.ask_warn)
        self.problem_box, self.problem_layout = _holder()
        self.problem_text = UI.label("", "small", wrap=True)
        self.problem_text.set_tone("red")
        self.problem_layout.addWidget(self.problem_text)
        self.problem_actions = QHBoxLayout()
        self.problem_actions.setSpacing(K.SPACE["2"])
        self.problem_layout.addLayout(self.problem_actions)
        self.ask_layout.addWidget(self.problem_box)
        inner.addWidget(self.ask_box)

    def _make_ask(self):
        """프롬프트 칸 — 체크를 처음 켠 뒤에야 만든다(꺼진 동안은 화면에 글 받는 부품이 없다)."""
        box = TextArea(T["assist_ask_label"], min_height=ASK_ROWS_HEIGHT, focus_key="assist-ask")
        box.edited.connect(lambda text: self.shell.assist_ask_edited(text))
        self._ask_watch = _FocusWatch(box, lambda: self.shell.assist_ask_committed())
        self.ask_layout.insertWidget(1, box)
        self.ask = box

    def _build_run(self, inner):
        self.run_box, run_layout = _holder()
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["3"])
        self.run = UI.Button("secondary", self.labels.get("run", ""), size="lg", accessible=self.labels.get("run", ""), focus_key="assist-run")      # 주요 단추는 화면에 하나(`전체 복사`) — 카드의 단추는 모두 보조다
        self.run.clicked.connect(lambda _=False: self.shell.assist_run())
        row.addWidget(self.run, 0, Qt.AlignVCenter)
        self.run_why = UI.label("", "caption", wrap=True)
        row.addWidget(self.run_why, 1, Qt.AlignVCenter)
        run_layout.addLayout(row)
        self.limit_text = UI.label("", "small", wrap=True)
        run_layout.addWidget(self.limit_text)
        self.limit_actions = QHBoxLayout()
        self.limit_actions.setSpacing(K.SPACE["2"])
        run_layout.addLayout(self.limit_actions)
        inner.addWidget(self.run_box)

    def _build_working(self, inner):
        self.working_box, layout = _holder()
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["3"])
        self.working_text = UI.label("", "body", wrap=True)
        row.addWidget(self.working_text, 1, Qt.AlignVCenter)
        self.working_cancel = UI.Button("secondary", T["assist_cancel"], size="sm", accessible=T["assist_cancel"], focus_key="assist-cancel")
        self.working_cancel.clicked.connect(lambda _=False: self.shell.assist_cancel())
        row.addWidget(self.working_cancel, 0, Qt.AlignVCenter)
        layout.addLayout(row)
        inner.addWidget(self.working_box)

    def _build_copy(self, inner):
        self.copy_box, layout = _holder()
        self.copy_layout = layout
        self.copy_first = UI.label("", "body", wrap=True)
        layout.addWidget(self.copy_first)
        self.copy_first_actions = QHBoxLayout()
        self.copy_first_actions.setSpacing(K.SPACE["2"])
        layout.addLayout(self.copy_first_actions)
        head = QHBoxLayout()
        head.setSpacing(K.SPACE["3"])
        self.preview_title = UI.label(T["assist_preview_title"], "small")
        head.addWidget(self.preview_title, 1, Qt.AlignVCenter)
        self.preview_toggle = UI.Button("ghost", T["assist_preview_open"], size="sm", accessible=f"{T['assist_preview_title']} {T['assist_preview_open']}", focus_key="assist-preview-toggle")
        self.preview_toggle.clicked.connect(lambda _=False: self.shell.assist_toggle_preview())
        head.addWidget(self.preview_toggle, 0, Qt.AlignVCenter)
        self.preview_head = QWidget()
        head_layout = QVBoxLayout(self.preview_head)
        head_layout.setContentsMargins(0, 0, 0, 0)
        head_layout.addLayout(head)
        layout.addWidget(self.preview_head)
        self.preview_body, self.preview_layout = _holder()              # 펼쳤을 때만 보이는 요청서 — 줄들과 요청서 글(글자 그대로·마우스로 고를 수 있다)
        layout.addWidget(self.preview_body)
        terms_row = QHBoxLayout()
        terms_row.setSpacing(K.SPACE["3"])
        self.terms = UI.label("", "caption", wrap=True)                 # 접힘 밖 — 펼치지 않고 `복사` 만 눌러도 보인다
        terms_row.addWidget(self.terms, 1, Qt.AlignVCenter)
        self.copy_button = UI.Button("secondary", self.labels.get("copy", ""), "copy", accessible=self.labels.get("copy", ""), focus_key="assist-copy")
        self.copy_button.clicked.connect(lambda _=False: self.shell.assist_copy())
        terms_row.addWidget(self.copy_button, 0, Qt.AlignVCenter)
        layout.addLayout(terms_row)
        self.copy_note = UI.label("", "small", wrap=True)
        layout.addWidget(self.copy_note)
        self.copy_message = UI.label("", "small", wrap=True)
        self.copy_message.set_tone("red")
        layout.addWidget(self.copy_message)
        self.copy_message_actions = QHBoxLayout()
        self.copy_message_actions.setSpacing(K.SPACE["2"])
        layout.addLayout(self.copy_message_actions)
        self.paste_label = UI.label(T["assist_paste_label"], "small")
        layout.addWidget(self.paste_label)
        buttons = QHBoxLayout()
        buttons.setSpacing(K.SPACE["3"])
        self.read_button = UI.Button("secondary", T["assist_paste_read"], accessible=T["assist_paste_read"], focus_key="assist-read")
        self.read_button.clicked.connect(lambda _=False: self.shell.assist_read())
        buttons.addWidget(self.read_button)
        self.copy_cancel = UI.Button("ghost", T["assist_cancel"], accessible=T["assist_cancel"], focus_key="assist-copy-cancel")
        self.copy_cancel.clicked.connect(lambda _=False: self.shell.assist_cancel())
        buttons.addWidget(self.copy_cancel)
        buttons.addStretch(1)
        self.paste_buttons = buttons
        layout.addLayout(buttons)
        inner.addWidget(self.copy_box)

    def _make_paste(self):
        """붙여 넣기 칸 — 복사 단계가 처음 열렸을 때 만든다(요청서를 만들기 전에는 없다)."""
        box = TextArea(T["assist_paste_label"], min_height=PASTE_ROWS_HEIGHT, focus_key="assist-paste")
        box.edited.connect(lambda text: self.shell.assist_paste_edited(text))
        if self._paste_start:
            box.set_value(self._paste_start)
        self.copy_layout.insertWidget(self.copy_layout.indexOf(self.paste_label) + 1, box)
        self.paste = box

    def _build_failed(self, inner):
        self.failed_box, layout = _holder()
        self.failed_text = UI.label("", "body", wrap=True)
        layout.addWidget(self.failed_text)
        self.failed_actions = QHBoxLayout()
        self.failed_actions.setSpacing(K.SPACE["2"])
        layout.addLayout(self.failed_actions)
        self.raw_text = UI.label("", "mono", wrap=True, mono=True)      # 못 읽은 답 원문 — 읽기 전용 날 글자(고르는 상자 없음)
        self.raw_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.raw_text)
        inner.addWidget(self.failed_box)

    def _build_result(self, inner):
        self.result_box, layout = _holder()
        self.result_layout = layout
        self._pick_boxes, self._title_rows, self._pick_stops, self._choices = {}, {}, [], {}      # 제안별 `반영` 상자·제목 후보 줄(번호 → 부품) — 모양이 같으면 다시 만들지 않고 값만 바꾼다
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["3"])
        self.original_toggle = UI.Button("ghost", T["assist_original_open"], size="sm", accessible=T["assist_original_open"], focus_key="assist-original")
        self.original_toggle.clicked.connect(lambda _=False: self.shell.assist_toggle_original())
        row.addWidget(self.original_toggle, 0, Qt.AlignVCenter)
        row.addStretch(1)
        layout.addLayout(row)
        self.result_head = UI.label("", "body", wrap=True)
        layout.addWidget(self.result_head)
        self.result_notes = UI.label("", "caption", wrap=True)
        layout.addWidget(self.result_notes)
        self.result_items = lines_box()
        layout.addWidget(self.result_items)
        self.summary_box, self.summary_layout = _holder()
        layout.addWidget(self.summary_box)
        self.title_after = UI.label("", "small", wrap=True)
        self.title_after.set_tone("green")
        layout.addWidget(self.title_after)
        self.compare_box = QWidget()
        compare = QHBoxLayout(self.compare_box)
        compare.setContentsMargins(0, 0, 0, 0)
        compare.setSpacing(K.LAYOUT["gap"])
        self.left_column, self.left_title, self.left_rows = self._build_column(compare)
        self.right_column, self.right_title, self.right_rows = self._build_column(compare)
        layout.addWidget(self.compare_box)
        self.result_message = UI.label("", "small", wrap=True)
        self.result_message.set_tone("red")
        layout.addWidget(self.result_message)
        self.result_message_actions = QHBoxLayout()
        self.result_message_actions.setSpacing(K.SPACE["2"])
        layout.addLayout(self.result_message_actions)
        buttons = QHBoxLayout()
        buttons.setSpacing(K.SPACE["3"])
        self.use_button = UI.Button("secondary", T["assist_use"], size="lg", accessible=T["assist_use"], focus_key="assist-use")      # 주요 단추는 화면에 하나(`전체 복사`) — 카드의 단추는 모두 보조다
        self.use_button.clicked.connect(lambda _=False: self.shell.assist_use())
        buttons.addWidget(self.use_button)
        self.extra_button = UI.Button("secondary", self.labels.get("extra", ""), accessible=self.labels.get("extra", ""), focus_key="assist-extra")
        self.extra_button.clicked.connect(lambda _=False: self.shell.assist_act("extra"))
        buttons.addWidget(self.extra_button)
        self.result_undo = UI.Button("secondary", self.labels.get("undo", ""), accessible=self.labels.get("undo", ""), focus_key="assist-result-undo")    # 결과 단계의 되돌리기 = 결과 버리기(글은 그대로)
        self.result_undo.clicked.connect(lambda _=False: self.shell.assist_act("undo"))
        buttons.addWidget(self.result_undo)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.use_why = UI.label("", "caption", wrap=True)
        layout.addWidget(self.use_why)
        self.extra_why = UI.label("", "caption", wrap=True)
        layout.addWidget(self.extra_why)
        inner.addWidget(self.result_box)

    def _build_column(self, row):
        """좌우 비교의 한 열 — 제목 한 줄과 줄들(`lines_box`). 줄은 모두 `Label`(글자 그대로)이다."""
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(K.SPACE["2"])
        title = UI.label("", "small")
        layout.addWidget(title)
        rows = lines_box()
        layout.addWidget(rows)
        row.addWidget(column, 1, Qt.AlignTop)
        return column, title, rows

    # ---- 값을 그리기 ------------------------------------------------------------------------------------------------------------------
    def apply(self, view):
        """보드 값(`AssistBoard.view()`)으로 카드를 그 자리에서 바꾼다 → Tab 정거장이 달라졌으면 True. 포커스가 있던 단추가 사라졌으면 다음 할 일 쪽으로 옮긴다(새 칸이 보인 **뒤에**)."""
        had = self._focus_key()
        if self.paste is not None and view.get("step") not in ("copy", "failed") and self.paste.value():
            self.paste.set_value("")                                     # 붙여 넣기 칸의 글은 이 한 번의 보완이 끝나면(또는 버려지면) 비운다 — 다음 보완에 옛 답이 남지 않게
        if self.root.parentWidget() is not None or not view["visible"]:
            self.root.setVisible(bool(view["visible"]))                  # 숨김은 부모가 없어도 안전하고, 놓인 뒤의 바꿈은 늘 여기로 온다 — 아직 어느 화면에도 놓이기 전(만드는 중)에 setVisible(True) 를 하면 부모 없는 틀이 최상위 창으로 떠서 깜빡이고 앱 창이 활성을 잃는다(놓이면 Qt 가 함께 보여 준다)
        if not view["visible"]:
            return self._stops_changed()
        self._apply_checks(view["card"])
        on, step = bool(view["on"]), view["step"]
        self.check.blockSignals(True)
        self.check.setChecked(on)
        self.check.blockSignals(False)
        self.check_hint.setVisible(True)
        self._apply_notice(view["notice"] if on else None)
        self._apply_applied(view)
        if not on:
            self.mode_row.setVisible(False)
            self.mode_info.setVisible(False)
            self.tone_row.setVisible(False)
            self.tone_hint.setVisible(False)
            for box in (self.ask_box, self.run_box, self.working_box, self.copy_box, self.failed_box, self.result_box):
                box.setVisible(False)
            self._restore_focus(had, step)
            return self._stops_changed()
        self._apply_ready(view)
        self.working_box.setVisible(step == "working")
        self.copy_box.setVisible(step == "copy")
        self.failed_box.setVisible(step == "failed")
        self.result_box.setVisible(step == "result")
        if step == "working":
            self._apply_working(view["working"])
        elif step == "copy":
            self._apply_copy(view["copy"])
        elif step == "failed":
            self._apply_failed(view["failed"])
        elif step == "result":
            self._apply_result(view["result"])
        self._restore_focus(had, step)
        return self._stops_changed()

    def _apply_notice(self, notice):
        signature = (notice["tone"], notice["text"]) if notice else None
        if signature != self._seen.get("notice"):
            self._seen["notice"] = signature
            _clear(self.notice_layout)
            if notice:
                self.notice_layout.addWidget(NoticeBar(NOTICE_LEVELS.get(notice["tone"], "info"), notice["text"]))
        self.notice_box.setVisible(bool(notice))

    def _apply_applied(self, view):
        undo, badge = view.get("undo"), view.get("badge")
        if view.get("step") == "result":
            undo = None                                                  # 결과 단계의 `되돌리기` 는 결과를 버린다 — 같은 이름의 단추가 둘이면 어느 쪽이 글을 되돌리는지 헷갈린다(칩은 남는다)
        self.applied_row.setVisible(bool(undo or badge))
        self.badge.setVisible(bool(badge))
        if badge:
            self.badge.setText(badge["text"])
            self.badge.setAccessibleName(badge["text"])
        self.undo_button.setVisible(bool(undo))
        self.undo_hint.setVisible(bool(undo))
        if undo:
            _set_button(self.undo_button, undo["text"])
            self.undo_hint.set_text(undo["hint"])

    def _fill_mode(self, mode):
        signature = tuple((item["key"], item["label"], item["enabled"]) for item in mode["items"])
        if signature != self._seen.get("mode"):
            self._seen["mode"] = signature
            self.mode.blockSignals(True)
            self.mode.clear()
            grey = QBrush(QColor(theme.colors()["text_disabled"]))
            for index, item in enumerate(mode["items"]):
                self.mode.addItem(item["label"], item["key"])
                if not item["enabled"]:
                    self.mode.setItemData(index, grey, Qt.ForegroundRole)      # 회색 항목도 고를 수는 있다(이유는 아래 줄) — 프롬프트에 글이 있으면 그 말로 보완하기 때문
            self.mode.blockSignals(False)
        index = next((position for position, item in enumerate(mode["items"]) if item["key"] == mode["selected"]), -1)
        if index != self.mode.currentIndex():
            self.mode.blockSignals(True)
            self.mode.setCurrentIndex(index)
            self.mode.blockSignals(False)
        self.mode.setAccessibleDescription(mode["reason"])

    def _fill_tone(self, tone):
        signature = tuple((item["key"], item["label"]) for item in tone["items"])
        if signature != self._seen.get("tone"):
            self._seen["tone"] = signature
            self.tone.blockSignals(True)
            self.tone.clear()
            for item in tone["items"]:
                self.tone.addItem(item["label"], item["key"])
            self.tone.blockSignals(False)
        index = next((position for position, item in enumerate(tone["items"]) if item["key"] == tone["selected"]), 0)
        if index != self.tone.currentIndex():
            self.tone.blockSignals(True)
            self.tone.setCurrentIndex(index)
            self.tone.blockSignals(False)
        self.tone.setEnabled(bool(tone["enabled"]))
        self.tone.setAccessibleDescription(tone["hint"])

    def _apply_ready(self, view):
        mode, ask, button, step = view["mode"], view["ask"], view["button"], view["step"]
        self.mode_row.setVisible(True)
        self._fill_mode(mode)
        self.mode_info.setVisible(True)
        tone = view.get("tone") or {"items": [{"key": "", "label": T["assist_tone_none"]}], "selected": "", "hint": T["assist_tone_empty"], "enabled": False}
        self.tone_row.setVisible(True)
        self._fill_tone(tone)
        self.tone_hint.set_text(tone["hint"])
        self.tone_hint.setVisible(True)
        self.mode_reason.set_text(mode["reason"])
        self.mode_reason.setVisible(bool(mode["reason"]))
        asking = step in ("ready", "applied", "failed", "copy")
        self.ask_box.setVisible(asking)
        if self.ask is None:
            self._make_ask()
        if self.ask.value() != ask["text"]:
            self.ask.set_value(ask["text"])
        self.ask_count.set_text(ask["count"])
        self.ask_count.setVisible(bool(ask["count"]))
        self.ask_count.set_tone("orange" if ask["over"] else "slate")
        self.ask_hint.set_text(ask["hint"])
        self.ask_warn.set_text(ask["warn"])
        self._apply_problem(ask["problem"])
        runnable = step in ("ready", "applied")
        self.run_box.setVisible(runnable)
        _set_button(self.run, button["text"])
        self.run.setEnabled(bool(button["enabled"]))
        self.run_why.set_text(button["why"])
        self.run_why.setVisible(bool(button["why"]))
        limit = view.get("limit_message")
        self.limit_text.setVisible(bool(limit))
        signature = (limit["text"], tuple((item["key"], item["text"]) for item in limit["actions"])) if limit else None
        if signature != self._seen.get("limit"):
            self._seen["limit"] = signature
            self.limit_buttons = _fill_actions(self.limit_actions, limit["actions"] if limit else [], self.shell.assist_act, "assist-limit-act", "ghost")
        if limit:
            self.limit_text.set_text(limit["text"])

    def _apply_problem(self, problem):
        """프롬프트 점검에 걸렸을 때 — 문장과 단추(`위치로 이동` 은 걸린 자리가 프롬프트 안일 때만). 글 값을 되풀이하지 않는다(어댑터가 종류만 말한다)."""
        where = (problem or {}).get("where")
        self._problem_where = where if isinstance(where, dict) and where.get("kind") == "user_ask" else None
        actions = [item for item in (problem or {}).get("actions", ()) if item["key"] != "place" or self._problem_where is not None]
        signature = (problem["text"], tuple((item["key"], item["text"]) for item in actions)) if problem else None
        if signature != self._seen.get("problem"):
            self._seen["problem"] = signature
            self.problem_buttons = _fill_actions(self.problem_actions, actions, self._problem_action, "assist-problem-act", "ghost")
        self.problem_box.setVisible(bool(problem))
        if problem:
            self.problem_text.set_text(problem["text"])

    def _problem_action(self, key):
        if key == "place" and self._problem_where is not None:
            self.focus_ask(select=(self._problem_where.get("start", 0), self._problem_where.get("end", 0)))
        else:
            self.shell.assist_act(key)

    def _apply_working(self, working):
        self.working_text.set_text(working["text"])
        _set_button(self.working_cancel, working["cancel"])

    def _apply_copy(self, copy):
        if self.paste is None:
            self._make_paste()
        first = copy["first_line"]
        self.copy_first.set_text(first["text"])
        self._swap("copy_first", (first["text"], tuple((item["key"], item["text"]) for item in first["actions"])), self.copy_first_actions, first["actions"], "assist-copy-first-act", "copy_first_buttons", "ghost")
        preview = copy["preview"]
        self.preview_title.set_text(copy["preview_title"])
        self.preview_head.setVisible(preview is not None)
        _set_button(self.preview_toggle, copy["preview_toggle"])
        self.preview_toggle.setAccessibleName(f"{copy['preview_title']} {copy['preview_toggle']}")
        signature = (copy["preview_open"], tuple(preview["lines"]), preview["text"]) if preview is not None and copy["preview_open"] else None
        if signature != self._seen.get("preview"):
            self._seen["preview"] = signature
            _clear(self.preview_layout)
            if signature is not None:
                for line in preview["lines"]:
                    self.preview_layout.addWidget(UI.label(line, "caption", wrap=True))
                body = UI.label(preview["text"], "mono", wrap=True, mono=True)
                body.setTextInteractionFlags(Qt.TextSelectableByMouse)
                self.preview_layout.addWidget(body)
        self.preview_body.setVisible(signature is not None)
        self.terms.set_text(copy["terms"])
        _set_button(self.copy_button, copy["copy"])
        self.copy_button.setEnabled(not copy["busy"])
        note = copy["note"]
        self.copy_note.setVisible(bool(note))
        if note:
            self.copy_note.set_text(note["text"])
            self.copy_note.set_tone(TONES.get(note["tone"], "slate"))
        message = copy["message"]
        self.copy_message.setVisible(bool(message))
        actions = message["actions"] if message else []
        self._swap("copy_message", (message["text"], tuple((item["key"], item["text"]) for item in actions)) if message else None, self.copy_message_actions, actions, "assist-copy-msg-act", "copy_message_buttons", "ghost")
        if message:
            self.copy_message.set_text(message["text"])
        self.paste_label.set_text(copy["paste_label"])
        _set_button(self.read_button, copy["read"])
        _set_button(self.copy_cancel, copy["cancel"])

    def _swap(self, name, signature, layout, actions, prefix, attribute, kind):
        """메시지 단추들을 모양이 바뀌었을 때만 다시 만든다(같으면 포커스·눌림이 그대로다)."""
        if signature != self._seen.get(name):
            self._seen[name] = signature
            setattr(self, attribute, _fill_actions(layout, actions, self.shell.assist_act, prefix, kind))

    def _apply_failed(self, failed):
        message = failed["message"]
        self.failed_text.set_text(message["text"])
        self._swap("failed", (message["text"], tuple((item["key"], item["text"]) for item in message["actions"])), self.failed_actions, message["actions"], "assist-fail-act", "fail_buttons", "secondary")
        self.raw_text.setVisible(bool(failed["raw_open"] and failed["raw"]))
        if failed["raw_open"]:
            self.raw_text.set_text(failed["raw"])

    def _apply_result(self, result):
        """결과 단계 — 읽은 제안(관문 결과·이유·미리 보기)과 `반영` 상자·제목 후보·요약·좌우 비교·`이대로 사용`·`추가 보완`·`되돌리기`(결과 버리기). 줄의 모양이 같으면 다시 만들지 않고 값만 바꾼다(고르는 중인 상자의 포커스가 그대로다)."""
        original = result["original"]
        _set_button(self.original_toggle, original["label"])
        self.result_head.set_text(result["counts_line"])
        self.result_head.setVisible(bool(result["counts_line"]))
        notes = " ".join(part for part in (*result["notes"], result["cleaned"]) if part)
        self.result_notes.set_text(notes)
        self.result_notes.setVisible(bool(notes))
        items = result["items"]
        shape = tuple((item["number"], item["tag"], item["label"], item["verdict"], item["verdict_label"], item["pick"], tuple(item["short"]), tuple(item["reasons"]), tuple(item["preview"]), tuple(item["titles"]),
                       item["selectable"], item["blocked"], item["conflict"]) for item in items)
        if shape != self._seen.get("result"):
            self._seen["result"] = shape
            self._fill_items(items)
        self._sync_picks(items)
        self._fill_summary(result["summary"])
        title_after = result["title_after"]
        self.title_after.setVisible(bool(title_after))
        if title_after:
            self.title_after.set_text(f"{T['assist_tag_new']} · {title_after}")
        self._fill_compare(result)
        message = result["message"]
        self.result_message.setVisible(bool(message))
        actions = message["actions"] if message else []
        if message:
            self.result_message.set_text(message["text"])
        self._swap("result_message", (message["text"], tuple((item["key"], item["text"]) for item in actions)) if message else None, self.result_message_actions, actions, "assist-result-act", "result_message_buttons", "ghost")
        use, extra = result["use"], result["extra"]
        _set_button(self.use_button, use["text"])
        self.use_button.setEnabled(bool(use["enabled"]))
        self.use_why.set_text(use["why"])
        self.use_why.setVisible(bool(use["why"]))
        _set_button(self.extra_button, extra["text"])
        self.extra_button.setEnabled(bool(extra["enabled"]))
        self.extra_why.set_text(extra["why"])
        self.extra_why.setVisible(bool(extra["why"]))
        _set_button(self.result_undo, result["undo"]["text"])

    def _fill_items(self, items):
        layout = self.result_items.layout()
        _clear(layout)
        self._pick_boxes, self._title_rows, self._pick_stops = {}, {}, []
        for item in items:
            layout.addWidget(self._item_widget(item))

    def _item_widget(self, item):
        """제안 하나의 줄 — `반영` 상자(제목 제안은 후보 줄)·이름·관문 결과·이유·미리 보기·막힌 이유. 글은 모두 `Label` 이다."""
        number = item["number"]
        box = QWidget()
        lines = QVBoxLayout(box)
        lines.setContentsMargins(K.SPACE["2"], 0, 0, K.SPACE["2"])
        lines.setSpacing(K.SPACE["1"])
        head = QHBoxLayout()
        head.setSpacing(K.SPACE["2"])
        if not item["titles"]:
            check = UI.CheckBox(f"{item['pick']} · {item['tag']} · {item['label']}")
            check.setProperty("focus_key", f"assist-pick:{number}")
            check.setEnabled(bool(item["selectable"]))
            check.toggled.connect(lambda flag, number=number: self.shell.assist_pick(number, bool(flag)))
            head.addWidget(check, 0, Qt.AlignVCenter)
            head.addWidget(UI.label(item["pick"], "small"), 0, Qt.AlignVCenter)
            self._pick_boxes[number] = check
            self._pick_stops.append(check)
        head.addWidget(UI.label(f"{item['tag']} · {item['label']}", "body", wrap=True), 1, Qt.AlignVCenter)
        verdict = UI.label(item["verdict_label"], "small")
        verdict.set_tone(VERDICT_TONES.get(item["verdict"], "slate"))
        head.addWidget(verdict, 0, Qt.AlignVCenter)
        lines.addLayout(head)
        if item["short"]:
            lines.addWidget(UI.label(" · ".join(item["short"]), "caption", wrap=True))
        blocked = item["blocked"] if not item["selectable"] else ""
        for reason in item["reasons"]:
            if reason and reason not in blocked:
                lines.addWidget(UI.label(reason, "caption", wrap=True))
        for line in item["preview"]:
            lines.addWidget(UI.label(line, "small", wrap=True))
        if item["titles"]:
            rows = []
            for index, text in enumerate(item["titles"]):
                row, mark = self._title_row(item, index, text)
                lines.addWidget(row)
                rows.append((row, mark))
                self._pick_stops.append(row)
            self._title_rows[number] = rows
        for warning in (blocked, item["conflict"]):
            if warning:
                line = UI.label(warning, "small", wrap=True)
                line.set_tone("orange")
                lines.addWidget(line)
        return box

    def _title_row(self, item, index, text):
        """제목 후보 한 줄 — 라디오 모양(`●`/`○`)으로 하나만 고른다. 초안의 제목 후보 줄(`draftpick`)과 같은 모양이고, 색만으로 알리지 않는다."""
        number = item["number"]
        row = UI.Pressable(f"{item['tag']} · {text}")
        row.setProperty("draftpick", "true")
        row.setProperty("focus_key", f"assist-title:{number}:{index}")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(K.SPACE["3"], K.SPACE["2"], K.SPACE["3"], K.SPACE["2"])
        layout.setSpacing(K.SPACE["3"])
        mark = UI.label("○", "body")
        layout.addWidget(mark, 0, Qt.AlignVCenter)
        layout.addWidget(UI.label(text, "body", wrap=True), 1, Qt.AlignVCenter)
        row.setMinimumHeight(K.SIZE["hit"])
        row.activated.connect(lambda number=number, index=index: self._title_pressed(number, index))
        return row, mark

    def _title_pressed(self, number, index):
        if self._choices.get(number) == index:
            self.shell.assist_pick(number, False)                       # 고른 후보를 다시 누르면 고르기를 푼다 — 라디오 모양이어도 '아무것도 안 고름' 으로 돌아갈 수 있다
        else:
            self.shell.assist_pick_title(number, index)

    def _sync_picks(self, items):
        """보드의 선택 값으로 상자·후보 줄의 표시만 맞춘다(신호 없이)."""
        for item in items:
            number = item["number"]
            on = bool(item["checked"])
            self._choices[number] = item["choice"] if on else None
            check = self._pick_boxes.get(number)
            if check is not None and check.isChecked() != on:
                check.blockSignals(True)
                check.setChecked(on)
                check.blockSignals(False)
            for index, (row, mark) in enumerate(self._title_rows.get(number, ())):
                chosen = on and item["choice"] == index
                if bool(row.property("selected")) != chosen:
                    row.setProperty("selected", chosen)
                    mark.set_text("●" if chosen else "○")                       # `set_text` — `plain_text()` 도 함께 바뀌어야 읽는 쪽(시험·접근성 점검)이 옛 글을 보지 않는다
                    row.setAccessibleDescription(T["drf_pick_selected"] if chosen else "")
                    UI.repolish(row)

    def _fill_summary(self, summary):
        """`이런 부분이 보완됐어요` — 지금 고른 제안을 합친 글을 점검표로 다시 재서 견준 문장들(점검하는 중이면 그 말만, 못 쟀으면 못 쟀다는 말만)."""
        signature = None
        if summary is not None:
            signature = (summary.get("state"), summary.get("title", ""), tuple(item["text"] for item in summary.get("lines", ())), summary.get("worse_title", ""), tuple(item["text"] for item in summary.get("worse", ())),
                         summary.get("skipped", ""))
        if signature != self._seen.get("summary"):
            self._seen["summary"] = signature
            layout = self.summary_layout
            _clear(layout)
            if summary is not None:
                state = summary.get("state")
                if state == "working":
                    layout.addWidget(UI.label(T["assist_checking"], "caption"))
                elif state != "ready":
                    layout.addWidget(UI.label(T["assist_check_failed"], "caption"))
                else:
                    layout.addWidget(UI.label(summary.get("title", ""), "body", wrap=True))
                    for item in summary.get("lines", ()):
                        layout.addWidget(UI.label("· " + item["text"], "small", wrap=True))
                    if summary.get("worse_title"):
                        worse = UI.label(summary["worse_title"], "small", wrap=True)
                        worse.set_tone("orange")
                        layout.addWidget(worse)
                    for item in summary.get("worse", ()):
                        line = UI.label("· " + item["text"], "small", wrap=True)
                        line.set_tone("orange")
                        layout.addWidget(line)
                    if summary.get("skipped"):
                        layout.addWidget(UI.label(summary["skipped"], "caption", wrap=True))
        self.summary_box.setVisible(summary is not None)

    def _fill_compare(self, result):
        """좌우 비교 — 왼쪽 `지금 글`·오른쪽 `보완한 글`. 바뀐 곳이 없으면(아직 아무것도 안 골랐다) 그리지 않는다. 같은 모양이면 다시 만들지 않는다."""
        shown = bool(result["changed"])
        left, right = result["left"], result["right"]
        signature = (result["left_title"], result["right_title"], tuple((row["kind"], row["text"], row["tag"]) for row in left), tuple((row["kind"], row["text"], row["tag"]) for row in right)) if shown else None
        if signature != self._seen.get("compare"):
            self._seen["compare"] = signature
            for column, title, rows_box, name, rows in ((self.left_column, self.left_title, self.left_rows, result["left_title"], left), (self.right_column, self.right_title, self.right_rows, result["right_title"], right)):
                title.set_text(name)
                column.setAccessibleName(name)
                layout = rows_box.layout()
                _clear(layout)
                if shown:
                    for row in rows:
                        layout.addWidget(self._row_widget(row))
        self.compare_box.setVisible(shown)

    def _row_widget(self, row):
        if row["kind"] == "folded":
            return UI.label(row["text"], "caption", wrap=True)
        box = QWidget()
        lines = QVBoxLayout(box)
        lines.setContentsMargins(K.SPACE["2"], 0, 0, K.SPACE["2"])
        lines.setSpacing(K.SPACE["1"])
        if row["tag"]:
            tag = UI.label(row["tag"], "caption")
            tag.set_tone(ROW_TONES.get(row["kind"], "slate"))
            lines.addWidget(tag)
        lines.addWidget(UI.label(row["text"], "small", wrap=True))
        return box

    def _first_pick_key(self):
        """결과 단계가 처음 열릴 때 포커스를 줄 곳 — 첫 번째 고를 수 있는 상자(바로 `이대로 사용` 에 닿아 Enter 한 번에 적용되지 않게)."""
        for widget in self._pick_stops:
            if widget.isEnabled() and self._pending_visible(widget):
                return widget.property("focus_key") or ""
        return ""

    @staticmethod
    def folds_body(view):
        """결과 단계에서는 본문 카드(원래 글)가 접힌다 — 좌우 비교가 그 글을 보여 주기 때문이다. `원래 글 펼치기` 를 누르면 다시 보인다."""
        result = view.get("result")
        return bool(view.get("visible") and view.get("on") and view.get("step") == "result" and result is not None and not result["original"]["open"])

    # ---- 포커스·Tab 순서 --------------------------------------------------------------------------------------------------------------
    def _focus_key(self):
        """지금 포커스가 이 카드 안에 있으면 그 칸의 포커스 열쇠(없으면 None)."""
        widget = QApplication.focusWidget()
        if widget is None or not self.root.isAncestorOf(widget):
            return None
        return widget.property("focus_key") or None

    def holds_focus(self):
        """지금 포커스가 이 카드 안에 있나."""
        widget = QApplication.focusWidget()
        return widget is not None and self.root.isAncestorOf(widget)

    def _pending_visible(self, widget):
        """보이고 있거나 곧 보일 칸인가 — 방금 만들어 레이아웃에 넣은 칸은 Qt 가 보이기를 한 박자 늦춰 `isVisibleTo` 가 아직 거짓이다. 일부러 숨긴 적이 없으면(그 칸과 이 카드 안의 윗칸들 모두) 곧 보일 칸으로 본다."""
        node = widget
        while node is not None and node is not self.root:
            if node.isHidden() and node.testAttribute(Qt.WA_WState_ExplicitShowHide):
                return False
            node = node.parentWidget()
        return True

    def _show_chain(self, widget):
        """포커스를 주기 전에 — 아직 보이기를 기다리는 칸과 그 윗칸들을 바깥에서부터 지금 보인다(Qt 가 한 박자 뒤에 할 일을 앞당길 뿐이다)."""
        chain = []
        node = widget
        while node is not None and node is not self.root:
            if node.isHidden():
                chain.append(node)
            node = node.parentWidget()
        for node in reversed(chain):
            node.show()

    def _find(self, key):
        for widget in self.root.findChildren(QWidget):
            if widget.property("focus_key") == key and self._pending_visible(widget) and widget.isEnabled() and widget.focusPolicy() != Qt.NoFocus:
                return widget
        return None

    def _restore_focus(self, had, step):
        """포커스가 카드 안에 있었는데 그 칸이 사라지거나 꺼지거나 다시 만들어졌으면 — 같은 열쇠의 칸으로(다시 만들어진 칸 포함), 없으면 단계가 가리키는 다음 할 일로. 같은 칸에 그대로 있으면 건드리지 않는다.
        숨기거나 지운 칸의 포커스를 Qt 가 이웃 칸으로 던져 놓았어도 같은 열쇠의 칸이 있으면 거기로 돌려놓는다(고르는 상자를 누를 때마다 줄을 다시 만들어도 키보드 사용자가 자리를 잃지 않게)."""
        if had is None:
            return
        now = QApplication.focusWidget()
        here = now is not None and self.root.isAncestorOf(now) and now.isVisibleTo(self.root) and now.isEnabled()
        if here and (now.property("focus_key") or None) == had:
            return
        target = self._find(had)
        if target is None:
            wanted = {"working": ("assist-cancel",), "copy": ("assist-copy", "assist-paste"), "failed": (self.fail_buttons[0].property("focus_key") if self.fail_buttons else "",),
                      "result": (self._first_pick_key(), "assist-use", "assist-extra", "assist-result-undo"), "ready": ("assist-run", "assist-ask", "assist-check"),
                      "applied": ("assist-run", "assist-ask", "assist-check")}.get(step, ("assist-check",))
            target = next((found for found in (self._find(key) for key in (*wanted, "assist-check") if key) if found is not None), None)
            if target is None and here:
                return
        if target is not None:
            self._show_chain(target)                                     # 방금 만든 칸은 아직 보이지 않을 수 있다(Qt 가 보이기를 한 박자 늦춘다) — 그 칸과 윗칸들을 지금 보이고 포커스를 준다
            target.setFocus(Qt.OtherFocusReason)

    def focus_ask(self, select=None, end=False):
        """프롬프트 칸으로 포커스 — `select=(시작, 끝)` 이면 그 범위를 고르고 `end` 면 끝으로(`줄여 쓰기`)."""
        if self.ask is None or not self.ask.isVisibleTo(self.root):
            return False
        self.ask.setFocus(Qt.OtherFocusReason)
        cursor = self.ask.textCursor()
        size = len(self.ask.toPlainText())
        if select is not None:
            start, stop = (max(0, min(int(number), size)) for number in select)
            cursor.setPosition(min(start, stop))
            cursor.setPosition(max(start, stop), QTextCursor.KeepAnchor)
        elif end:
            cursor.movePosition(QTextCursor.End)
        else:
            return True
        self.ask.setTextCursor(cursor)
        return True

    def focus_paste(self):
        if self.paste is None or not self.paste.isVisibleTo(self.root):
            return False
        self.paste.setFocus(Qt.OtherFocusReason)
        return True

    def ask_text(self):
        return self.ask.toPlainText() if self.ask is not None else ""

    def paste_text(self):
        return self.paste.toPlainText() if self.paste is not None else ""

    def stops(self):
        """Tab 정거장의 읽는 순서 — 점검표 카드의 단추 둘 → 체크 → 보완 방식 → 말투 프로필 → 되돌리기 → 프롬프트와 그 아래 단추들 → 보완하기 → 단계별 단추들. 숨은 칸은 Qt 가 건너뛴다(접근 이름은 모두 있다)."""
        chain = [self.recheck, self.toggle, self.check, self.mode, self.tone, self.undo_button, self.ask, *self.problem_buttons, self.run, *self.limit_buttons, self.working_cancel,
                 *self.copy_first_buttons, self.preview_toggle, self.copy_button, *self.copy_message_buttons, self.paste, self.read_button, self.copy_cancel, *self.fail_buttons,
                 self.original_toggle, *self._pick_stops, *self.result_message_buttons, self.use_button, self.extra_button, self.result_undo]
        return [widget for widget in chain if widget is not None]

    def _stops_changed(self):
        seen = tuple(id(widget) for widget in self.stops())
        changed = seen != self._stops_seen
        self._stops_seen = seen
        return changed


__all__ = ["AssistCard"]
