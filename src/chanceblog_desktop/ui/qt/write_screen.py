"""글쓰기 단일 스텝 화면의 공통 부품과 ①·③·④ 단계 화면 — 뷰모델(`ui/core/drafts_view.py`·`app_state.drafts_view`)을 그리기만 한다.

같은 화면(`drafts`) 안에서 단계만 바뀐다(다른 탭으로 옮기지 않는다):
  ① 주제·레퍼런스 — 늘 보이는 레퍼런스 카드(고정 레퍼런스 칩 + 참고 URL 칸)와 주제 후보 목록(검색·거르기 그대로).
  ② 초안 작성 — `draft_screen.py`(기존 초안 화면에 레퍼런스 카드를 얹고 주요 단추를 `검토로 보내기`로).
  ③ 검토·수정 — 글 검토의 미리보기·검토 카드·검토 결과·글 고치기를 같은 화면 안에.
  ④ 발행 — 승인된 글의 복사용 패키지·발행 주소 기록 위에 `네이버 글쓰기 열기`를 함께 둔다.
이 파일에는 파일·네트워크·서비스를 부르는 호출이 없다 — 눌림은 모두 셸의 기존 함수로 간다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.text import T
from . import components as UI
from .blog_parts import NoticeBar
from .blogger_post_card import blogger_post_card
from .candidate_parts import CandidateGrid
from .draft_parts import TextArea
from .pages_area import add_pages_area
from .post_edit_parts import edit_card
from .post_parts import preview_card, review_card
from .screens import page_head

MARGIN_KEYS = ("page_margin",)


def _pad(shell):
    from ..core import draft_rules as rules
    return K.FRAME["workspace_pad"] if shell.width() >= rules.SIDE_BY_SIDE_FROM else K.FRAME["workspace_pad_narrow"]


class StepBar(QWidget):
    """단계 막대 — 단계마다 칩 하나(✓ 끝남 · ● 지금 · ○ 아직). 누를 수 있는 단계는 눌러서 그 단계로 옮긴다(같은 화면 안)."""

    def __init__(self, vm, on_step):
        super().__init__()
        self.setAccessibleName(vm["stepbar_a11y"])
        self.chips = {}
        flow = UI.FlowLayout(self, K.SPACE["2"])
        flow.setContentsMargins(0, 0, 0, 0)
        for item in vm["steps"]:
            chip = UI.FilterChip(f"{item['mark']} {item['index']}. {item['text']}", None, item["state"] == "now", focus_key="wstep:" + str(item["index"]))
            chip.setAccessibleName(item["a11y"])
            chip.setProperty("step_state", item["state"])
            chip.setEnabled(bool(item["enabled"]))
            chip.clicked.connect(lambda _=False, number=item["index"]: on_step(number))
            self.chips[item["index"]] = chip
            flow.addWidget(chip)
        self.setMinimumHeight(K.SIZE["hit"])


class WriteUi:
    """① 단계 화면의 부품들 — 레퍼런스 카드(초안 화면과 같은 갱신 함수를 쓴다)와 주제 목록."""

    def __init__(self):
        self.shell = None
        self.ref_fields = {}                                            # 레퍼런스 카드 칸(참고 URL) — `fields` 라는 이름은 거르기 카드(`candidate_screen._filter_card`)가 거르기 드롭다운 위젯으로 덮어쓰므로 쓰지 않는다
        self.ref_host = self.ref_flow = self.ref_empty = self.ref_manage = self.ref_notice = None
        self.ref_chips, self.ref_signature = {}, None
        self.reference_applied = None
        self.reference_status = None                                    # 레퍼런스 반영 상태 한 줄(반영 중·미연결·없음 — 결정 D-1205)
        self.grid = None
        self.columns = 1
        self.result = None
        self.reset = None
        self.clear = None
        self.fields_row = None
        self.last_stop = None
        self.saved_rows = []
        self.photo_draft = None                                         # ①의 `사진으로 글감 만들기` 카드 부품(상태·단추·그만두기)


# ---- 레퍼런스 카드(①·② 공용 — 늘 보이는 자리) ---------------------------------------------------------------------------------------------------
def apply_reference_status(ui, status):
    """레퍼런스 반영 상태 한 줄(반영 중·일부만·미연결·없음)을 뷰모델에 맞춘다(글자로 상태를 알리고 색만으로 알리지 않는다 — 결정 D-1205).
    주소는 어느 값에도 담기지 않는다(개수만)."""
    label = getattr(ui, "reference_status", None)
    if label is None or not status:
        return
    label.set_text(status["text"])
    label.set_tone(status["tone"])
    label.setAccessibleName(status["a11y"])
    label.setVisible(bool(status["text"]))


def reference_card(shell, refs, ui):
    """`레퍼런스 (선택)` 카드 — 고정 레퍼런스 칩 + `참고 URL` 칸 + `고정 레퍼런스 관리`. 접힘 없이 늘 보인다."""
    from . import draft_screen as ds
    frame, inner = UI.Card((K.SPACE["4"], K.SPACE["3"], K.SPACE["4"], K.SPACE["3"]), kind="plain")
    frame.setProperty("write_part", "reference")
    frame.setAccessibleName(refs["title"])
    inner.setSpacing(K.SPACE["2"])
    inner.addWidget(UI.label(refs["title"], "h3"))
    ui.reference_status = UI.label("", "small", wrap=True)                 # 레퍼런스 반영 상태 한 줄 — 참고 URL 칸·본문 끝 ‘참고한 자료’ 반영 여부(주소 미표시)
    inner.addWidget(ui.reference_status)
    apply_reference_status(ui, refs.get("status"))                        # 부모에 붙인 뒤에 보임을 정한다 — 부모 없는 라벨에 setVisible(True) 를 부르면 최상위 창이 된다
    inner.addWidget(UI.label(refs["note"], "caption", wrap=True))
    links = refs["ref_links"]
    inner.addWidget(UI.label(links["title"], "small"))
    inner.addWidget(UI.label(links["note"], "caption", wrap=True))
    ui.ref_host = QWidget()
    ui.ref_flow = UI.FlowLayout(ui.ref_host, 8)
    ui.ref_flow.setContentsMargins(0, 0, 0, 0)
    inner.addWidget(ui.ref_host)
    ui.ref_empty = UI.label(links["empty"], "sub", wrap=True)
    inner.addWidget(ui.ref_empty)
    ui.ref_manage = UI.Button("secondary", links["manage"]["text"], size="sm", accessible=links["manage"]["a11y"], focus_key="drf-ref-manage")
    ui.ref_manage.setEnabled(links["manage"]["enabled"])
    ui.ref_manage.clicked.connect(lambda _=False: shell.drf_ref_manage())
    inner.addWidget(ui.ref_manage, 0, Qt.AlignLeft)
    ui.ref_notice = UI.label(links["notice"], "caption", wrap=True)
    ui.ref_notice.set_tone("orange")
    inner.addWidget(ui.ref_notice)
    field = refs["field"]
    if field is not None:
        inner.addWidget(UI.label(field["label"], "small"))
        edit = TextArea(field["a11y"], min_height=K.SIZE["control"] * 2, focus_key="drf-field:urls")
        edit.setMaximumHeight(K.SIZE["control"] * 2 + K.SPACE["4"])
        edit.set_value(field["value"])
        edit.edited.connect(lambda text, name="urls": shell.drf_option_edited(name, text))
        edit.setToolTip(UI.plain_tooltip(field["hint"]))
        ui.ref_fields["urls"] = edit
        inner.addWidget(edit)
        inner.addWidget(UI.label(field["hint"], "caption", wrap=True))
    ui.reference_applied = UI.label(refs.get("applied", "") or T["drf_reference_applied"], "caption", wrap=True)
    ui.reference_applied.set_tone("green")
    ui.reference_applied.setVisible(bool(refs.get("applied")))
    inner.addWidget(ui.reference_applied)
    ds._apply_ref_links(ui, links)
    frame.ref_manage = ui.ref_manage
    return frame


def refresh_reference(page, options):
    """레퍼런스 카드만 그 자리에서 맞춘다(① 단계 — 초안 화면의 `refresh_options` 와 같은 값)."""
    from . import draft_screen as ds
    ui = getattr(page, "write_ui", None)
    refs = options.get("reference") if isinstance(options, dict) else None
    if ui is None or refs is None:
        return
    rebuilt = ds._apply_ref_links(ui, refs["ref_links"])
    field = refs.get("field")
    if field is not None and "urls" in ui.ref_fields:
        widget = ui.ref_fields["urls"]
        if widget.value() != field["value"]:
            widget.set_value(field["value"])
    if ui.reference_applied is not None:
        ui.reference_applied.set_text(refs.get("applied", ""))
        ui.reference_applied.setVisible(bool(refs.get("applied")))
    apply_reference_status(ui, refs.get("status"))
    return rebuilt


# ---- ①의 `사진으로 글감 만들기` 카드 (사진 → 글감, 결정 D-1200) ----------------------------------------------------------------------------------------
def _photo_draft_card(shell, vm, ui):
    """① 화면의 `사진으로 글감 만들기` 카드 — 사진 여러 장과 제목을 이 컴퓨터 안의 폴더로 크루에 부탁한다(로컬 폴더만, 네트워크 호출 없음).
    상태 한 줄은 글자로 알리고(색만으로 알리지 않는다), 대기·진행 중에는 단추가 꺼지고 `요청 그만두기` 가 보인다."""
    frame, inner = UI.Card((K.SPACE["4"], K.SPACE["3"], K.SPACE["4"], K.SPACE["3"]), kind="plain")
    frame.setProperty("write_part", "photo_draft")
    frame.setAccessibleName(vm["a11y"])
    inner.setSpacing(K.SPACE["2"])
    inner.addWidget(UI.label(vm["title"], "h3"))
    inner.addWidget(UI.label(vm["desc"], "caption", wrap=True))
    status = UI.label(vm["text"], "small", wrap=True)
    inner.addWidget(status)
    inner.addWidget(UI.label(vm["note"], "caption", wrap=True))
    row = QHBoxLayout()
    row.setSpacing(K.SPACE["2"])
    button = UI.Button("secondary", vm["button"], size="sm", accessible=vm["button_a11y"], focus_key="drf-pdr:open")
    button.clicked.connect(lambda _=False: shell.drf_photo_draft_open())
    cancel = UI.Button("ghost", vm["cancel"]["text"], size="sm", accessible=vm["cancel"]["a11y"], focus_key="drf-pdr:cancel-request")
    cancel.clicked.connect(lambda _=False: shell.drf_photo_draft_cancel_request())
    row.addWidget(button)
    row.addWidget(cancel)
    row.addStretch(1)
    inner.addLayout(row)
    ui.photo_draft = {"frame": frame, "status": status, "button": button, "cancel": cancel}
    apply_photo_draft(vm, ui.photo_draft)
    return frame


def apply_photo_draft(vm, parts):
    """사진 글감 카드의 상태 한 줄·단추·`요청 그만두기` 보임을 뷰모델에 맞춘다."""
    if parts is None:
        return
    parts["status"].set_text(vm["text"])
    parts["status"].setAccessibleName(vm["state_a11y"] or vm["text"])
    parts["status"].set_tone(vm["tone"])
    parts["status"].setVisible(bool(vm["text"]))
    parts["button"].setText(vm["button"])
    parts["button"].setAccessibleName(vm["button_a11y"])
    parts["button"].setEnabled(bool(vm["enabled"]))
    if vm["why"]:
        UI.with_tooltip(parts["button"], vm["why"])
        parts["button"].setAccessibleDescription(vm["why"])
    parts["cancel"].setText(vm["cancel"]["text"])
    parts["cancel"].setAccessibleName(vm["cancel"]["a11y"])
    parts["cancel"].setVisible(bool(vm["cancel"]["visible"]))


def refresh_photo_draft(page, vm):
    """① 화면의 사진 글감 카드만 그 자리에서 맞춘다(화면 전체를 다시 그리지 않는다)."""
    ui = getattr(page, "write_ui", None)
    if ui is not None and getattr(ui, "photo_draft", None) is not None and isinstance(vm, dict):
        apply_photo_draft(vm, ui.photo_draft)


# ---- ① 주제·레퍼런스 -------------------------------------------------------------------------------------------------------------------------------
def _loading_card(text, a11y):
    card, inner = UI.Card((K.SPACE["6"], K.SPACE["5"], K.SPACE["6"], K.SPACE["5"]))
    inner.addWidget(UI.Skeleton(3, a11y))
    note = UI.label(text, "sub")
    note.setAlignment(Qt.AlignCenter)
    inner.addWidget(note)
    return card


def topics_page(shell, vm):
    """① 주제·레퍼런스 — 늘 보이는 레퍼런스 카드 → 주제 목록(검색·거르기·카드) → `이 주제로 초안 만들기` → (접힌) 저장한 초안."""
    from . import draft_screen as ds
    from .candidate_screen import _filter_card
    page = QWidget()
    outer = QVBoxLayout(page)
    pad = _pad(shell)
    outer.setContentsMargins(pad, pad, pad, pad)
    outer.setSpacing(K.LAYOUT["gap"])
    ui = WriteUi()
    ui.shell = shell
    page.write_ui = ui
    rights = [UI.SampleBadge(lambda: shell.show_sample_info("drafts"), vm.get("sample_tip", ""))] if vm.get("sample") else []
    outer.addWidget(StepBar(vm, shell.write_step_go))
    outer.addLayout(page_head(T["drf_wf_title"], vm.get("step_desc", "") or T["drf_wf_sub"], rights))
    if vm.get("step_hint"):
        outer.addWidget(UI.label(vm["step_hint"], "caption", wrap=True))
    if isinstance(vm.get("photo_draft"), dict):
        outer.addWidget(_photo_draft_card(shell, vm["photo_draft"], ui))
    outer.addWidget(reference_card(shell, vm["reference"], ui))
    topics = vm.get("topics") or {}
    pick = vm.get("topics_pick")
    card, inner = UI.Card((K.SPACE["4"], K.SPACE["4"], K.SPACE["4"], K.SPACE["4"]))
    inner.setSpacing(K.SPACE["3"])
    inner.addWidget(UI.label(T["drf_wf_topics_title"], "h3"))
    state = topics.get("state")
    if state == "loading":
        inner.addWidget(UI.Skeleton(2, topics["loading"]["a11y"]))
        inner.addWidget(UI.label(topics["loading"]["text"], "sub"))
    elif state == "error":
        err = topics["error"]
        inner.addWidget(UI.StateCard("alert", "red", err["title"], err.get("user") or err["desc"], err["button"], shell.reload_candidates))
    else:
        if topics.get("prep") is not None:                                                # 후보를 만들 수 없을 때의 안내(직접 주제 입력 포함 — D-1210). 주제 후보 화면과 같은 카드다
            from .candidate_screen import _prep_card
            inner.addWidget(_prep_card(shell, topics["prep"]))
        empty_vm = (topics.get("grid") or {}).get("empty")
        if empty_vm is None:                                                              # 빈 안내 카드가 이미 까닭을 말하면 머리 안내와 고르기 안내를 겹쳐 두지 않는다(결정 D-1204)
            inner.addWidget(UI.label(T["drf_wf_topics_note"], "caption", wrap=True))
        if topics.get("filters") is not None:
            inner.addWidget(_filter_card(shell, topics, ui))
        columns = 2 if shell.width() >= 1100 else 1
        ui.columns = columns
        grid = CandidateGrid(columns, K.CARD["gap"] if columns >= 3 else K.CARD["gap_narrow"])
        grid.opened.connect(shell.cand_open)
        grid.removed.connect(shell.cand_delete)
        grid.more.connect(shell.cand_more)
        grid.reset.connect(shell.cand_reset_filters)
        grid.blogs.connect(shell.cand_go_blogs)
        grid.make.connect(shell.cand_make)
        grid.set_content(topics["grid"], columns, after=ui.last_stop)
        ui.grid = grid
        inner.addWidget(grid)
        label = "" if empty_vm is not None else (T["drf_wf_topics_none_picked"] if pick is None else (pick["reason"] or ""))
        if label:
            inner.addWidget(UI.label(label, "caption", wrap=True))
        button = UI.Button("primary", T["drf_wf_topics_button"], "arrow_right", size="lg", accessible=T["drf_wf_topics_button_a11y"], focus_key="write:make-draft")
        button.setEnabled(bool(pick and pick["enabled"]))
        if pick is not None:
            UI.with_tooltip(button, pick["tip"])
            button.setAccessibleDescription(pick["reason"] or pick["tip"])
        button.clicked.connect(lambda _=False: shell.cand_make_draft())
        inner.addWidget(button, 0, Qt.AlignLeft)
        page.write_make_button = button
    outer.addWidget(card)
    if vm.get("saved_toggle") or vm.get("saved_open"):
        toggle = UI.Button("ghost", T["drf_wf_saved_title"], "chevron_up" if vm.get("saved_open") else "chevron_down", size="sm", focus_key="write:saved-toggle")
        toggle.clicked.connect(lambda _=False: shell.write_toggle_saved())
        outer.addWidget(toggle, 0, Qt.AlignLeft)
        if vm.get("saved_open") and vm.get("saved") is not None:
            outer.addWidget(ds._saved_card(shell, vm["saved"], ui))
    outer.addStretch(1)
    return page


def refilter_write(page, vm):
    """① 단계 글 검색을 칠 때 — 카드 격자만 새로 놓고 결과 글·거르기 풀기 단추를 바꾼다(검색 칸은 그대로라 커서가 안 튄다)."""
    ui = getattr(page, "write_ui", None)
    topics = vm.get("topics") or {}
    if ui is not None and ui.grid is not None and topics.get("state") == "normal" and topics.get("filters") is not None:
        ui.grid.set_content(topics["grid"], ui.columns, after=ui.last_stop)
        if ui.result is not None:
            ui.result.set_text(topics["filters"]["result"])
        if ui.reset is not None:
            ui.reset.setVisible(bool(topics["filters"]["active"]))


# ---- ③ 검토·수정 · ④ 발행 -------------------------------------------------------------------------------------------------------------------------
def _open_naver(shell):
    shell.drf_open()


def review_page(shell, vm):
    """③ 검토·수정 / ④ 발행 — 글 검토의 상세 부품을 같은 화면 안에 그린다. ④ 에서는 `네이버 글쓰기 열기`를 함께 둔다."""
    from .post_screen import PostsUi
    page = QWidget()
    outer = QVBoxLayout(page)
    pad = _pad(shell)
    outer.setContentsMargins(pad, pad, pad, pad)
    outer.setSpacing(K.LAYOUT["gap"])
    step = vm.get("step", 3)
    ui = PostsUi()
    page.posts_ui = ui
    outer.addWidget(StepBar(vm, shell.write_step_go))
    outer.addLayout(page_head(T["drf_wf_title"], vm.get("step_desc", "")))
    if vm.get("step_hint"):
        outer.addWidget(UI.label(vm["step_hint"], "caption", wrap=True))
    post_vm = vm.get("post")
    if post_vm is None or post_vm.get("mode") != "detail" or post_vm.get("detail") is None:
        hint = vm.get("empty_post") or T["drf_wf_empty_review"]
        extra = QWidget()
        box = QVBoxLayout(extra)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(UI.label(hint, "sub", wrap=True))
        row = QHBoxLayout()
        if vm.get("step") == 4:
            go = UI.Button("secondary", T["drf_wf_start_from_review"], size="sm", accessible=T["drf_wf_start_from_review_a11y"], focus_key="write:go-review")
            go.setEnabled(shell.state.write_step_available(3))
            go.clicked.connect(lambda _=False: shell.write_step_go(3))
            row.addWidget(go)
        back = UI.Button("secondary", T["drf_wf_start_from_draft"], size="sm", accessible=T["drf_wf_start_from_draft_a11y"], focus_key="write:go-draft")
        back.setEnabled(shell.state.write_step_available(2))
        back.clicked.connect(lambda _=False: shell.write_step_go(2))
        row.addWidget(back)
        row.addStretch(1)
        box.addLayout(row)
        outer.addWidget(UI.StateCard("inbox", "slate", vm.get("step_title") or T["drf_wf_step_review"], hint, None, None, extra))
        outer.addStretch(1)
        return page
    detail = post_vm["detail"]
    if post_vm.get("notice"):
        outer.addWidget(NoticeBar(post_vm["notice"]["level"], post_vm["notice"]["text"]))
    if detail["state"] == "loading":
        outer.addWidget(_loading_card(T["drf_wf_loading_post"], T["drf_wf_loading_post_a11y"]))
        outer.addStretch(1)
        return page
    if detail["state"] == "error":
        err = detail["error"]
        outer.addWidget(UI.StateCard("alert", "red", err["title"], err["desc"], err["button"], shell.post_reload_detail))
        outer.addStretch(1)
        return page
    if step == 4:
        publish = vm.get("publish") or {}
        frame, inner = UI.Card((K.SPACE["4"], K.SPACE["3"], K.SPACE["4"], K.SPACE["3"]), kind="plain")
        frame.setProperty("write_part", "publish")
        inner.setSpacing(K.SPACE["2"])
        inner.addWidget(UI.label(publish.get("title", T["drf_wf_publish_title"]), "h3"))
        inner.addWidget(UI.label(publish.get("note", ""), "small", wrap=True))
        open_vm = publish.get("open") or {"enabled": False, "text": T["drf_wf_publish_open"], "a11y": T["drf_wf_publish_open_a11y"], "tip": ""}
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["2"])
        button = UI.Button("secondary", open_vm["text"], "external", accessible=open_vm["a11y"], focus_key="write:open-naver")
        button.setEnabled(bool(open_vm["enabled"]))
        if open_vm.get("tip"):
            UI.with_tooltip(button, open_vm["tip"])
            button.setAccessibleDescription(open_vm["tip"])
        button.clicked.connect(lambda _=False: _open_naver(shell))
        row.addWidget(button)
        row.addStretch(1)
        inner.addLayout(row)
        inner.addWidget(UI.label(publish.get("hint") if publish.get("naver") else publish.get("no_draft") or publish.get("hint", ""), "caption", wrap=True))
        page.publish_button = button
        outer.addWidget(frame)
    head = QHBoxLayout()
    head.setSpacing(K.SPACE["3"])
    head.addWidget(UI.label(detail["title"], "h1", wrap=True), 1)
    edit_row = detail["edit_row"]
    if edit_row["edit"]["visible"]:
        ui.edit_button = UI.Button("secondary", edit_row["edit"]["text"], accessible=edit_row["edit"]["a11y"], focus_key="post:edit-open")
        ui.edit_button.setEnabled(bool(edit_row["edit"]["enabled"]))
        ui.edit_button.clicked.connect(lambda _=False: shell.post_edit_open())
        head.addWidget(ui.edit_button, 0, Qt.AlignTop)
    if edit_row["copy"]["visible"]:
        ui.copy_button = UI.Button("secondary", edit_row["copy"]["text"], accessible=edit_row["copy"]["a11y"], focus_key="post:copy-new")
        ui.copy_button.setEnabled(bool(edit_row["copy"]["enabled"]))
        ui.copy_button.clicked.connect(lambda _=False: shell.post_copy_new())
        head.addWidget(ui.copy_button, 0, Qt.AlignTop)
    outer.addLayout(head)
    outer.addWidget(UI.label(detail["meta"], "caption", wrap=True))
    if edit_row["note"]:
        outer.addWidget(UI.label(edit_row["note"], "small", wrap=True))
    if detail["editor"] is not None:
        ui.editor = edit_card(shell, detail["editor"])
        outer.addWidget(ui.editor)
    else:
        ui.preview = preview_card(detail["preview"])
        outer.addWidget(ui.preview)
    ui.review = review_card(shell, detail["review"])
    outer.addWidget(ui.review)
    if detail["editor"] is None:
        add_pages_area(shell, outer)
        blogger_post_card(shell, outer)
    outer.addStretch(1)
    return page
