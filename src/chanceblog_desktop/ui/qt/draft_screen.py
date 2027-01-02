"""초안 작성 화면(P4e) — 뷰모델(`ui/core/drafts_view.py` 가 만든 딕셔너리)을 공통 부품(`components.py`)과 이 화면의 부품(`draft_parts.py`)으로 조립하기만 한다.
화면(C-Type §15.4): 위 머리(`← 주제 후보`) → 알림 줄 → 맥락 한 줄(후보·블로그·글 유형 + `만드는 방법 바꾸기`) → (펼치면) 만드는 방법(블로그·글 유형·선택 입력·`다시 만들기`) →
**왼쪽 약 68%**: 제목(입력 + 제목 후보 셋) · 본문 편집기(최소 높이 420~480) / **오른쪽 약 32%**: 검사 결과 · 키워드 · 태그 · 추천 카테고리 · 한 줄 요약 · 대표 이미지(상태 둘) · 확인 권장(이 글에만 해당은 펼침·모든 글 공통은 접힘) →
**아래 고정 행동 줄**(스크롤 밖): `제목 복사`·`본문 복사`·`전체 복사`(주요 단추 하나)·`네이버 글쓰기 열기`(주소만 연다). 창 논리 폭이 1280 미만이면 오른쪽 칸이 편집기 아래로 내려온다. 가로 스크롤은 없다.
화면은 읽기·고치기·복사 단추까지만 하고 **파일에 쓰는 일은 하지 않는다** — 단추를 누르면 셸(`shell.drf_*`)이 상태(`DraftsController`)를 거쳐 서비스·클립보드를 부른다(이 파일에는 쓰기·복사·네트워크 호출이 없다 — 시험이 소스를 훑는다).
글을 치는 동안에는 화면 전체를 다시 그리지 않는다(글자 수·고친 정도·제목 후보 표시만 그 자리에서 바꾼다) — 입력 중이던 커서·한글 조합이 사라지지 않는다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ..core import draft_rules as rules
from ..core import tokens as K
from ..core.text import T
from . import components as UI
from .assist_parts import AssistCard
from .bars import ActionBar
from .blog_parts import NoticeBar
from .candidate_parts import CardChip
from .draft_parts import GarbageCard, InspectCard, SavedRowCard, TextArea, TitleInput, TitlePick, lines_box, set_copy_look
from .screens import page_head


class DraftsUi:
    """한 번 그린 화면의 부품들 — 글을 치는 동안 화면을 다시 그리지 않고 이 부품들만 갱신하려고 들고 있는다."""

    def __init__(self):
        self.title = self.editor = self.count = self.edit = self.inspect = self.inspect_button = self.notice = self.body_card = None
        self.completeness = None                                                                   # 초안 완성도 한 줄 점검(제목·사진 배치·해시태그 — 결정 D-1205)
        self.style_check = self.style_check_detail = None                                          # 레퍼런스 문체 점검(경고·보완 항목 — 결정 D-1216)
        self.picks, self.copy, self.blog_chips, self.type_chips, self.fields = [], {}, {}, {}, {}
        self.ref_fields = {}                                                                       # 레퍼런스 카드의 참고 URL 칸 — `fields` 는 ‘만드는 방법’ 칸들이고 거르기 카드가 `fields` 를 위젯으로 덮어쓰므로 따로 둔다
        self.options_panel = self.options_toggle = self.pending_note = None
        self.step_bar = self.reference = None                                                         # 단일 스텝 막대와 늘 보이는 레퍼런스 카드
        self.shell = None                                                                          # 만드는 방법 칸에서 칩을 새로 만들 때 쓸 셸(`_options_panel` 에서 받는다)
        self.ref_host = self.ref_flow = self.ref_empty = self.ref_manage = self.ref_notice = None      # 고정 레퍼런스 고르기 줄(D-1191)
        self.reference_applied = None
        self.reference_status = None                                                               # 레퍼런스 반영 상태 한 줄(결정 D-1205)
        self.ref_chips, self.ref_signature = {}, None
        self.image_state = self.image_button = None
        self.photos_count = self.photos_button = self.photos_unsaved = self.photos_row_button = None        # 사진 정리(2단계) — 오른쪽 '사진' 카드와 '만드는 방법' 칸의 줄
        self.photos_preview = self.photos_preview_note = None                              # 미리보기 문서 저장(사진 포함 HTML — 네이버 임시저장 없음, D-1215)
        self.photos_trash_box = self.photos_trash_text = self.photos_restore = self.photos_restore_note = self.photos_clear = None   # 되돌릴 사본(확인 024) — 지운 초안의 사진 정보를 되살리는 안내와 두 단추
        self.photos_remake = None                                                  # 만든 뒤 사진 정보를 바꿨다 — '다시 만들기' 안내(본문은 몰래 고치지 않는다)
        self.photos_uncertain = None                                               # 사진 글감 결과가 오독 우려로 표시한 `확인 필요 K장` 배지 줄(결정 D-1200)
        self.photos_request_note = self.photos_request_status = self.photos_request_button = None      # 크루에 이미지 요청(2단계) — 사진 카드 안의 안내·상태 한 줄·단추
        self.photos_request_dismiss = None                                                                # 시간이 지난 이미지 요청 상태를 치우는 `닫기`(D-1206)
        self.photos_request_fix = self.photos_request_fix_note = None                                     # 요청 폴더를 쓸 수 없을 때 대체 폴더 안내·`이 폴더로 바꾸기`
        self.photos_request_cause = self.photos_request_retry = None                                      # 실패 원인 한 줄(단계·종류·시각)·`바로 다시 시도`(D-1218)
        self.shorts_status = self.shorts_why = self.shorts_button = None                       # 쇼츠로 보내기 — 오른쪽 카드의 상태 한 줄·꺼진 까닭·단추
        self.video_open_button = self.video_dismiss_button = None                                          # 쇼츠로 보내기 — `완성 영상 열기`·`닫기`(D-1206)
        self.accordions = {}
        self.checks_status = None
        self.back = self.apply = self.actions = self.action_bar = None
        self.side = False
        self.stops = []
        self.saved_list = self.save_status = None                                 # 머리의 `저장한 초안` 단추 · 편집기 아래의 저장 상태 줄(D-361)
        self.saved_rows = []                                                      # 저장한 초안 목록의 줄들(`SavedRowCard`)
        self.garbage = None                                                      # 글 모양 점검 카드(`draft_parts.GarbageCard`) — 항목별 무시 단추가 동적이라 Tab 순서를 다시 잇는다
        self.garbage_focus = False                                               # 검사 중 꺼 둔 `검사하기` 단추가 포커스를 쥐고 있었다 — 끝나면 돌려준다
        self.assist = None                                                       # 점검표 카드 + `AI 자동 보완` 카드(`assist_parts.AssistCard`, AI-1c) — 단추·칸이 단계마다 바뀌어 Tab 순서를 다시 잇는다


def _section(title):
    card, inner = UI.Card((16, 12, 16, 12), kind="plain")
    inner.setSpacing(K.SPACE["2"])
    inner.addWidget(UI.label(title, "h3"))
    return card, inner


def _pad(shell):
    return K.FRAME["workspace_pad"] if shell.width() >= rules.SIDE_BY_SIDE_FROM else K.FRAME["workspace_pad_narrow"]


def _head(shell, vm, ui, back=True):
    """화면 머리 — 제목·설명·(예시일 때) 예시 표시·`← 주제 후보`. 빈 화면·거절·후보 없음은 자기 안의 `주제 후보로 가기` 단추 하나뿐이라 머리의 되돌아가기를 두지 않는다(`back=False`)."""
    rights = [UI.SampleBadge(lambda: shell.show_sample_info("drafts"), vm["sample_tip"])] if vm["sample"] else []
    if back:
        ui.back = UI.Button("ghost", vm["back"]["text"], accessible=vm["back"]["a11y"], focus_key="drf-back")
        if vm["back"].get("step"):
            ui.back.clicked.connect(lambda: shell.write_step_go(vm["back"]["step"]))
        else:
            ui.back.clicked.connect(lambda: shell.drf_to_topics())
        rights.append(ui.back)
        if vm.get("saved_list"):                                                  # 저장 기능이 있으면 머리에서 저장한 초안 목록으로 갈 수 있다(고친 내용이 저장되지 않았으면 떠나기 확인창이 먼저)
            ui.saved_list = UI.Button("ghost", vm["saved_list"]["text"], accessible=vm["saved_list"]["a11y"], focus_key="drf-saved-list")
            ui.saved_list.setEnabled(vm["saved_list"]["enabled"])
            ui.saved_list.clicked.connect(lambda: shell.drf_show_saved())
            rights.append(ui.saved_list)
    return page_head(vm["title"], vm["sub"], rights)


def _copy_button(shell, ui, vm, size="sm"):
    button = UI.Button("secondary", vm["text"], "copy", size=size, accessible=vm["a11y"], focus_key="drf-copy:" + vm["key"])
    button.setEnabled(vm["enabled"])
    button.setProperty("base_text", vm["a11y"])                                  # 복사됨 모양이 끝나면 돌아갈 글
    button.clicked.connect(lambda _=False, key=vm["key"]: shell.drf_copy(key))
    if vm["copied"]:
        set_copy_look(button, vm["text"], True, vm["a11y"])
    ui.copy[vm["key"]] = button
    return button


# ---- 읽는 중·오류·거절·빈 화면 -----------------------------------------------------------------------------------------------------------------
def _saved_card(shell, saved, ui):
    """저장한 초안 목록 카드 — 읽는 중(자리 표시)·오류(다시 읽기)·비어 있음·줄들. 줄마다 `열기`·`지우기`(지우기는 확인창이 먼저). 위에 알림 한 줄(지웠다·열지 못했다)이 있을 수 있다. 목록은 읽기뿐이다."""
    count = saved["count_text"]
    card, inner = _section(f"{saved['title']} · {count}" if count else saved["title"])
    card.setAccessibleName(saved["a11y"])
    inner.addWidget(UI.label(saved["sub"], "caption", wrap=True))
    if saved["notice"]:
        inner.addWidget(NoticeBar(saved["notice"]["level"], saved["notice"]["text"]))
    state = saved["state"]
    if state == "loading":
        inner.addWidget(UI.Skeleton(2, saved["loading_a11y"]))
        inner.addWidget(UI.label(saved["loading"], "sub"))
    elif state == "error":
        inner.addWidget(UI.label(saved["error"]["text"], "body", wrap=True))
        retry = UI.Button("secondary", saved["error"]["button"], "refresh", size="sm", accessible=saved["error"]["a11y"], focus_key="drf-saved-retry")
        retry.clicked.connect(lambda: shell.drf_saved_retry())
        inner.addWidget(retry, 0, Qt.AlignLeft)
    elif not saved["rows"]:
        inner.addWidget(UI.label(saved["empty"], "sub", wrap=True))                  # 안내 문장 — 흐린 글(Muted, 대비 3.2)이 아니라 보조 글(Secondary, 5.4)로 읽힌다(AP15, D-487)
    else:
        if saved["unreadable_note"]:
            inner.addWidget(UI.label(saved["unreadable_note"], "small", wrap=True))
        for index, row in enumerate(saved["rows"]):
            line = SavedRowCard(row, index)
            line.opened.connect(shell.drf_saved_open)
            line.deleted.connect(shell.drf_saved_delete)
            ui.saved_rows.append(line)
            inner.addWidget(line)
    return card


def _state_page(shell, vm):
    ui = DraftsUi()
    page = QWidget()
    outer = QVBoxLayout(page)
    pad = _pad(shell)
    outer.setContentsMargins(pad, pad, pad, pad)
    outer.setSpacing(K.LAYOUT["gap"])
    state = vm["state"]
    outer.addLayout(_head(shell, vm, ui, back=state in ("loading", "error")))
    if vm["notice"]:
        outer.addWidget(NoticeBar(vm["notice"]["level"], vm["notice"]["text"]))
    if state == "loading":
        card, inner = UI.Card((24, 20, 24, 20))
        inner.addWidget(UI.Skeleton(3, vm["loading"]["a11y"]))
        note = UI.label(vm["loading"]["text"], "sub")
        note.setAlignment(Qt.AlignCenter)
        inner.addWidget(note)
        outer.addWidget(card)
    elif state == "error":
        diag = UI.Disclosure(T["diag_show"], T["diag_hide"], vm["error"]["diag"])
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(diag)
        box.addWidget(UI.label(T["diag_note"], "caption", wrap=True))
        outer.addWidget(UI.StateCard("alert", "red", vm["error"]["title"], vm["error"]["user"] or vm["error"]["desc"], vm["error"]["button"], shell.drf_retry, holder))
    elif state == "refused":
        extra = UI.label(vm["refused"]["candidate"], "caption", wrap=True) if vm["refused"]["candidate"] else None
        outer.addWidget(UI.StateCard("shield", "orange", vm["refused"]["title"], vm["refused"]["desc"], vm["refused"]["button"], lambda: shell.drf_to_topics(), extra))
    elif state == "notfound":
        outer.addWidget(UI.StateCard("inbox", "slate", vm["notfound"]["title"], vm["notfound"]["desc"], vm["notfound"]["button"], lambda: shell.drf_to_topics()))
    else:
        outer.addWidget(UI.StateCard("draft", "blue", vm["empty"]["title"], "", vm["empty"]["button"], lambda: shell.drf_to_topics()))
        if vm["empty"].get("saved"):
            outer.addWidget(_saved_card(shell, vm["empty"]["saved"], ui))
    outer.addStretch(1)
    page.drf_ui = ui
    return page


# ---- 왼쪽: 제목·본문 ---------------------------------------------------------------------------------------------------------------------------
def _title_card(shell, box, ui):
    card, inner = _section(box["label"])
    ui.title = TitleInput(box["a11y"])
    ui.title.setProperty("focus_key", "drf-title")
    ui.title.setText(box["value"])
    ui.title.textEdited.connect(shell.drf_title_edited)
    inner.addWidget(ui.title)
    inner.addWidget(UI.label(box["picks_title"], "small"))
    for vm in box["picks"]:
        pick = TitlePick(vm)
        pick.picked.connect(shell.drf_pick)
        ui.picks.append(pick)
        inner.addWidget(pick)
    if not box["editable"]:                                                      # 새 초안을 만드는 동안 — 친 글이 새 초안에 덮이지 않게 읽기 전용(독립 검증 V5)
        ui.title.setReadOnly(True)
        ui.title.setAccessibleDescription(box["locked_text"])
        for pick in ui.picks:
            pick.setEnabled(False)
    return card


def _body_card(shell, editor, ui):
    card, inner = _section(editor["label"])
    ui.editor = TextArea(editor["a11y"], min_height=editor["min_height"], focus_key="drf-body")
    ui.editor.set_value(editor["value"])
    ui.editor.edited.connect(shell.drf_body_edited)
    if not editor["editable"]:                                                   # 새 초안을 만드는 동안 읽기 전용 — 글을 칠 수 없으니 새 초안에 덮여 사라지는 글도 없다(독립 검증 V5)
        ui.editor.setReadOnly(True)
        ui.editor.setAccessibleDescription(editor["locked_text"])
    inner.addWidget(ui.editor, 1)
    row = QHBoxLayout()
    row.setSpacing(K.SPACE["3"])
    ui.count = UI.label(editor["count_text"], "caption")
    ui.edit = UI.label(editor["edit_text"], "caption")
    row.addWidget(ui.count, 1)
    row.addWidget(ui.edit)
    inner.addLayout(row)
    if "save_text" in editor:                                                    # 저장 상태 — 글로 말한다(`● 저장 안 됨`·`✓ 저장됨 · 시각`·`● 저장한 뒤 고쳤어요`) 색만으로 전하지 않는다
        ui.save_status = UI.label(editor["save_text"], "caption")
        ui.save_status.set_tone(editor["save_tone"])
        ui.save_status.setAccessibleName(editor["save_a11y"])
        inner.addWidget(ui.save_status)
    return card


# ---- 맥락·만드는 방법 ------------------------------------------------------------------------------------------------------------------------
def _context_card(shell, normal, ui):
    context, options = normal["context"], normal["options"]
    frame, inner = UI.Card((16, 10, 16, 10), kind="plain")
    frame.setAccessibleName(context["a11y"])
    row = QHBoxLayout()
    row.setSpacing(K.SPACE["3"])
    texts = QVBoxLayout()
    texts.setSpacing(0)
    if context["candidate"]:
        texts.addWidget(UI.label(context["candidate"], "body", wrap=True))
    texts.addWidget(UI.label(context["made"], "small", wrap=True))
    row.addLayout(texts, 1)
    ui.options_toggle = UI.Button("ghost", options["toggle"], "chevron_up" if options["open"] else "chevron_down", size="sm", focus_key="drf-options-toggle")
    ui.options_toggle.clicked.connect(shell.drf_toggle_options)
    row.addWidget(ui.options_toggle, 0, Qt.AlignVCenter)
    inner.addLayout(row)
    return frame


def _completeness_card(vm, ui):
    """초안 완성도 한 줄 점검(결정 D-1205) — 복사 전에 제목·사진 배치(자리표시자·첨부 수)·해시태그가 다 있는지 한 줄로 보여 준다.
    문제가 없으면 완료 한 줄(초록), 빠진 것이 있으면 무엇이 빠졌는지 적은 한 줄(주황). 글자로 알리고 색만으로 알리지 않는다."""
    frame, inner = UI.Card((K.SPACE["4"], K.SPACE["2"], K.SPACE["4"], K.SPACE["2"]), kind="plain")
    frame.setProperty("write_part", "completeness")
    frame.setAccessibleName(vm["a11y"])
    ui.completeness = UI.label(vm["text"], "body", wrap=True)
    ui.completeness.setAccessibleName(vm["a11y"])
    inner.addWidget(ui.completeness)
    _apply_completeness(ui, vm)                                                    # 부모에 붙인 뒤에 보임을 정한다 — 부모 없는 라벨에 setVisible(True) 를 부르면 최상위 창이 된다
    return frame


def _apply_completeness(ui, vm):
    if ui is None or ui.completeness is None or not vm:
        return
    ui.completeness.set_text(vm["text"])
    ui.completeness.set_tone(vm["tone"])
    ui.completeness.setAccessibleName(vm["a11y"])


def _style_check_card(vm, ui):
    """레퍼런스 문체 점검(결정 D-1216) — 초안 완성도 아래에 경고와 보완 항목 1~3줄을 보여 준다. 저장·미리보기를 막지 않는다."""
    frame, inner = UI.Card((K.SPACE["4"], K.SPACE["2"], K.SPACE["4"], K.SPACE["2"]), kind="plain")
    frame.setProperty("write_part", "style-check")
    frame.setAccessibleName(vm["a11y"])
    inner.addWidget(UI.label(T["drf_style_title"], "h3"))
    ui.style_check = UI.label(vm["text"], "body", wrap=True)
    ui.style_check.setAccessibleName(vm["a11y"])
    inner.addWidget(ui.style_check)
    ui.style_check_detail = UI.label(vm["detail"], "small", wrap=True)
    inner.addWidget(ui.style_check_detail)
    _apply_style_check(ui, vm)
    return frame


def _apply_style_check(ui, vm):
    if ui is None or ui.style_check is None or not vm:
        return
    ui.style_check.set_text(vm["text"])
    ui.style_check.set_tone(vm["tone"])
    ui.style_check.setAccessibleName(vm["a11y"])
    if ui.style_check_detail is not None:
        ui.style_check_detail.set_text(vm.get("detail", ""))


def _choice_row(title, items, ui_map, handler, focus_prefix):
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(K.SPACE["3"])
    label = UI.label(title, "small")
    label.setMinimumWidth(K.SIZE["control"] + K.SPACE["8"])
    row.addWidget(label, 0, Qt.AlignTop)
    chips = []
    for item in items:
        chip = UI.FilterChip(item["label"], None, item["active"], focus_key=f"{focus_prefix}:{item['key']}", full=item.get("tip") or None)
        chip.setAccessibleName(item["a11y"])
        chip.clicked.connect(lambda _=False, key=item["key"]: handler(key))
        ui_map[item["key"]] = chip
        chips.append(chip)
    row.addWidget(UI.chip_row(chips), 1)
    return box


def _apply_ref_links(ui, refs):
    """고정 레퍼런스 칩과 안내를 뷰모델에 맞춘다 — 저장한 링크가 바뀌었을 때만(번호·별칭이 달라졌을 때) 칩을 새로 만든다."""
    if ui.ref_host is None:
        return
    signature = tuple((item["id"], item["label"]) for item in refs["chips"])
    rebuilt = ui.ref_signature != signature
    if rebuilt:
        while ui.ref_flow.count():
            taken = ui.ref_flow.takeAt(0)
            widget = taken.widget() if taken is not None else None
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        ui.ref_chips = {}
        for item in refs["chips"]:
            chip = UI.FilterChip(item["label"], None, item["active"], focus_key="drf-ref:" + item["id"])
            chip.setAccessibleName(item["a11y"])
            if item.get("tip"):
                UI.with_tooltip(chip, item["tip"])
            chip.clicked.connect(lambda _=False, link_id=item["id"]: ui.shell.drf_ref_toggle(link_id) if ui.shell is not None else None)
            ui.ref_flow.addWidget(chip)
            ui.ref_chips[item["id"]] = chip
        ui.ref_signature = signature
    for item in refs["chips"]:
        chip = ui.ref_chips.get(item["id"])
        if chip is not None:
            chip.setChecked(bool(item["active"]))
    ui.ref_empty.setText(refs["empty"])
    ui.ref_empty.setVisible(bool(refs["empty"]))
    ui.ref_manage.setEnabled(refs["manage"]["enabled"])
    ui.ref_notice.setText(refs["notice"])
    ui.ref_notice.setVisible(bool(refs["notice"]))
    return rebuilt


def _options_panel(shell, options, ui):
    frame, inner = UI.Card((16, 12, 16, 12), kind="plain")
    frame.setAccessibleName(options["title"])
    inner.setSpacing(K.SPACE["3"])
    inner.addWidget(UI.label(options["title"], "h3"))
    inner.addWidget(UI.label(options["note"], "caption", wrap=True))
    inner.addWidget(_choice_row(options["blog_title"], options["blogs"], ui.blog_chips, shell.drf_blog, "drf-blog"))
    inner.addWidget(_choice_row(options["type_title"], options["types"], ui.type_chips, shell.drf_post_type, "drf-type"))
    for field in options["fields"]:
        inner.addWidget(UI.label(field["label"], "small"))
        if field["single"]:
            edit = UI.TextInput(field["a11y"])
            edit.setProperty("focus_key", "drf-field:" + field["name"])
            edit.setText(field["value"])
            edit.textEdited.connect(lambda text, name=field["name"]: shell.drf_option_edited(name, text))
        else:
            edit = TextArea(field["a11y"], min_height=K.SIZE["control"] * 2, focus_key="drf-field:" + field["name"])
            edit.setMaximumHeight(K.SIZE["control"] * 2 + K.SPACE["4"])
            edit.set_value(field["value"])
            edit.edited.connect(lambda text, name=field["name"]: shell.drf_option_edited(name, text))
        edit.setToolTip(UI.plain_tooltip(field["hint"]))
        ui.fields[field["name"]] = edit
        inner.addWidget(edit)
        inner.addWidget(UI.label(field["hint"], "caption", wrap=True))
    photos = options["photos"]
    inner.addWidget(UI.label(photos["row_title"], "small"))
    inner.addWidget(UI.label(photos["row_desc"], "caption", wrap=True))
    ui.photos_row_button = UI.Button("secondary", photos["button"], size="sm", accessible=photos["button_a11y"], focus_key="drf-photos-row")
    ui.photos_row_button.clicked.connect(shell.photos_open)
    inner.addWidget(ui.photos_row_button, 0, Qt.AlignLeft)
    ui.pending_note = UI.label(options["pending_text"], "small", wrap=True)
    ui.pending_note.set_tone("orange")
    ui.pending_note.setVisible(bool(options["pending"]))
    inner.addWidget(ui.pending_note)
    ui.apply = UI.Button("secondary", options["apply"]["text"], "refresh", accessible=options["apply"]["text"], focus_key="drf-remake")
    ui.apply.setEnabled(options["apply"]["enabled"])
    UI.with_tooltip(ui.apply, options["apply"]["tip"])
    ui.apply.setAccessibleDescription(options["apply"]["tip"])
    ui.apply.clicked.connect(shell.drf_remake)
    inner.addWidget(ui.apply, 0, Qt.AlignLeft)
    frame.setVisible(bool(options["open"]))
    ui.options_panel = frame
    return frame


# ---- 오른쪽 칸 --------------------------------------------------------------------------------------------------------------------------------
def _inspect_card(shell, vm, ui):
    card, inner = _section(vm["title"])
    button = UI.Button("secondary", vm["button"], "check_circle", size="sm", accessible=vm["button_a11y"], focus_key="drf-inspect")
    button.clicked.connect(shell.drf_inspect)
    inner.addWidget(button, 0, Qt.AlignLeft)
    inner.addWidget(UI.label(vm["hint"], "caption", wrap=True))
    status = UI.label(vm["status"], "body", wrap=True)
    inner.addWidget(status)
    box = lines_box()
    inner.addWidget(box)
    ui.inspect = InspectCard(status, box)
    ui.inspect.set_state(vm)
    ui.inspect_button = button
    return card


def _garbage_card(shell, vm, ui):
    """글 모양 점검 카드(N-2) — 검사 결과 카드 바로 아래의 새 카드. 머리에 `복사를 막지 않아요` 한 줄, 안내·상태 줄·`본문이 변경됨`·종류별 항목과 `무시` 단추. 색은 안내(파랑)와 흐림(회색)뿐이고 복사·확인창과 이어진 것이 없다."""
    card, inner = _section(vm["title"])
    inner.addWidget(UI.label(vm["note"], "caption"))
    inner.addWidget(UI.label(vm["hint"], "caption", wrap=True))
    status = UI.label(vm["status"], "body", wrap=True)
    inner.addWidget(status)
    stale = UI.label(vm["stale_text"], "small", wrap=True)
    inner.addWidget(stale)
    rows = lines_box()
    rows.layout().setSpacing(K.SPACE["2"])
    inner.addWidget(rows)
    ignore_all = UI.Button("ghost", vm["ignore_all"]["text"], size="sm", accessible=vm["ignore_all"]["a11y"], focus_key="drf-garbage:all")
    restore = UI.Button("ghost", vm["restore"]["text"] or "-", size="sm", accessible=vm["restore"]["a11y"] or "-", focus_key="drf-garbage:restore")
    inner.addWidget(ignore_all, 0, Qt.AlignLeft)
    inner.addWidget(restore, 0, Qt.AlignLeft)
    ui.garbage = GarbageCard(status, stale, rows, ignore_all, restore, shell.drf_garbage_ignore, shell.drf_garbage_ignore_all, shell.drf_garbage_restore)
    ui.garbage.set_state(vm)
    return card


def _chips_card(shell, ui, title, parts, copy_vm):
    card, inner = _section(title)
    for label, items in parts:
        if label:
            inner.addWidget(UI.label(label, "small"))
        inner.addWidget(UI.chip_row([CardChip(item) for item in items]) if items else UI.label("—", "muted"))
    inner.addWidget(_copy_button(shell, ui, copy_vm), 0, Qt.AlignLeft)
    return card


def _text_card(title, text, missing=False, copy=None):
    card, inner = _section(title)
    inner.addWidget(UI.label(text, "sub" if missing else "body", wrap=True))        # 값이 없을 때의 안내 문장(`정하지 못했어요 — …`)은 보조 글(AP15, D-487)
    if copy is not None:
        inner.addWidget(copy, 0, Qt.AlignLeft)
    return card


def _image_card(shell, vm, ui):
    card, inner = _section(vm["title"])
    ui.image_state = UI.label(vm["state_text"], "h3")
    inner.addWidget(ui.image_state)
    inner.addWidget(UI.label(vm["desc"], "caption", wrap=True))
    ui.image_button = UI.Button("secondary", vm["button"], size="sm", accessible=vm["button_a11y"], focus_key="drf-image")
    ui.image_button.clicked.connect(shell.drf_toggle_image)
    inner.addWidget(ui.image_button, 0, Qt.AlignLeft)
    return card


def _photos_card(shell, vm, ui):
    """사진 카드 — 넣은 사진 수와 확인 수, `사진 정리 열기`(사진을 하나도 안 넣었으면 `사진 넣기`). 사진 정리는 별도 창이다. 사진을 넣지 않아도 초안 만들기는 그대로다."""
    card, inner = _section(vm["title"])
    ui.photos_count = UI.label(vm["count"], "h3", wrap=True)
    ui.photos_count.setAccessibleName(vm["a11y"])
    inner.addWidget(ui.photos_count)
    inner.addWidget(UI.label(vm["hint"], "caption", wrap=True))
    ui.photos_unsaved = UI.label(vm["unsaved"], "caption", wrap=True)
    ui.photos_unsaved.set_tone("orange")
    ui.photos_unsaved.setVisible(bool(vm["unsaved"]))
    inner.addWidget(ui.photos_unsaved)
    ui.photos_remake = UI.label(vm["remake"], "caption", wrap=True)
    ui.photos_remake.set_tone("orange")
    ui.photos_remake.setVisible(bool(vm["remake"]))
    inner.addWidget(ui.photos_remake)
    ui.photos_uncertain = UI.label(vm.get("uncertain", ""), "body", wrap=True)          # `확인 필요 K장 · 캡션과 대체 글을 확인해 주세요` — 눈에 띄는 배지 줄(오른쪽 '사진' 카드)
    ui.photos_uncertain.set_tone("orange")
    ui.photos_uncertain.setAccessibleName(vm.get("uncertain_a11y", ""))
    ui.photos_uncertain.setVisible(bool(vm.get("uncertain")))
    inner.addWidget(ui.photos_uncertain)
    ui.photos_button = UI.Button("secondary", vm["button"], size="sm", accessible=vm["button_a11y"], focus_key="drf-photos")
    ui.photos_button.clicked.connect(shell.photos_open)
    inner.addWidget(ui.photos_button, 0, Qt.AlignLeft)
    preview = vm.get("preview") or {"text": "", "a11y": "", "note": "", "enabled": False}      # 미리보기 문서 저장(사진 포함 HTML — 네이버 임시저장 없음, D-1215)
    ui.photos_preview = UI.Button("secondary", preview.get("text", ""), size="sm", accessible=preview.get("a11y", ""), focus_key="drf-photos-preview")
    ui.photos_preview.setEnabled(bool(preview.get("enabled")))
    ui.photos_preview.clicked.connect(shell.drf_preview_doc)
    inner.addWidget(ui.photos_preview, 0, Qt.AlignLeft)
    ui.photos_preview_note = UI.label(preview.get("note", ""), "caption", wrap=True)
    inner.addWidget(ui.photos_preview_note)
    inner.addWidget(_photos_trash(shell, vm["trash"], ui))
    request = vm["request"]
    inner.addWidget(UI.label(request["note"], "caption", wrap=True))
    ui.photos_request_status = UI.label(request["text"], "small", wrap=True)
    ui.photos_request_status.setAccessibleName(request["a11y"])
    ui.photos_request_status.setVisible(bool(request["text"]))
    inner.addWidget(ui.photos_request_status)
    ui.photos_request_cause = UI.label(request.get("cause", ""), "caption", wrap=True)
    ui.photos_request_cause.set_tone("orange")
    ui.photos_request_cause.setVisible(bool(request.get("cause")))
    inner.addWidget(ui.photos_request_cause)
    ui.photos_request_button = UI.Button("secondary", request["button"], size="sm", accessible=request["button_a11y"], focus_key="drf-photos-request")
    ui.photos_request_button.clicked.connect(shell.drf_image_request_open)
    inner.addWidget(ui.photos_request_button, 0, Qt.AlignLeft)
    retry = request.get("retry") or {}
    ui.photos_request_retry = UI.Button("secondary", retry.get("text", ""), size="sm", accessible=retry.get("a11y", ""), focus_key="drf-photos-request-retry")
    ui.photos_request_retry.setVisible(bool(retry.get("visible")))
    ui.photos_request_retry.setEnabled(bool(retry.get("enabled")))
    ui.photos_request_retry.clicked.connect(shell.drf_image_request_retry)
    inner.addWidget(ui.photos_request_retry, 0, Qt.AlignLeft)
    dismiss = request.get("dismiss") or {}
    ui.photos_request_dismiss = UI.Button("ghost", dismiss.get("text", ""), size="sm", accessible=dismiss.get("a11y", ""), focus_key="drf-photos-request-dismiss")
    ui.photos_request_dismiss.clicked.connect(shell.drf_image_request_dismiss)
    inner.addWidget(ui.photos_request_dismiss, 0, Qt.AlignLeft)
    fix = request.get("fix") or {}
    ui.photos_request_fix_note = UI.label(request.get("fix_note", ""), "caption", wrap=True)
    ui.photos_request_fix_note.set_tone("orange")
    ui.photos_request_fix_note.setVisible(bool(request.get("fix_note")))
    inner.addWidget(ui.photos_request_fix_note)
    ui.photos_request_fix = UI.Button("secondary", fix.get("text", ""), size="sm", accessible=fix.get("a11y", ""), focus_key="drf-photos-request-fix")
    ui.photos_request_fix.setVisible(bool(fix.get("visible")))
    ui.photos_request_fix.setEnabled(bool(fix.get("enabled")))
    ui.photos_request_fix.clicked.connect(shell.drf_image_request_switch)
    inner.addWidget(ui.photos_request_fix, 0, Qt.AlignLeft)
    _apply_request(ui, request)
    return card


def _apply_request(ui, request):
    """사진 카드 안의 크루 이미지 요청 상태 한 줄·단추를 뷰모델에 맞춘다(글자로 상태를 늘 알리고 색만으로 알리지 않는다)."""
    status, button = ui.photos_request_status, ui.photos_request_button
    if status is None or button is None:
        return
    status.set_text(request["text"])
    status.setAccessibleName(request["a11y"])
    status.set_tone(request["tone"])
    status.setVisible(bool(request["text"]))
    button.setText(request["button"])
    button.setAccessibleName(request["button_a11y"])
    button.setEnabled(request["enabled"])
    if getattr(ui, "photos_request_cause", None) is not None:
        cause = request.get("cause", "")
        ui.photos_request_cause.set_text(cause)
        ui.photos_request_cause.setAccessibleName(request.get("cause_a11y", ""))
        ui.photos_request_cause.setVisible(bool(cause))
    retry = request.get("retry") or {}
    if getattr(ui, "photos_request_retry", None) is not None:
        ui.photos_request_retry.setText(retry.get("text", ""))
        ui.photos_request_retry.setAccessibleName(retry.get("a11y", ""))
        ui.photos_request_retry.setEnabled(bool(retry.get("enabled")))
        ui.photos_request_retry.setVisible(bool(retry.get("visible")))
    dismiss = request.get("dismiss") or {}
    if getattr(ui, "photos_request_dismiss", None) is not None:
        ui.photos_request_dismiss.setText(dismiss.get("text", ""))
        ui.photos_request_dismiss.setAccessibleName(dismiss.get("a11y", ""))
        ui.photos_request_dismiss.setVisible(bool(dismiss.get("visible")))
    fix = request.get("fix") or {}
    if getattr(ui, "photos_request_fix", None) is not None:
        ui.photos_request_fix.setText(fix.get("text", ""))
        ui.photos_request_fix.setAccessibleName(fix.get("a11y", ""))
        ui.photos_request_fix.setEnabled(bool(fix.get("enabled")))
        ui.photos_request_fix.setVisible(bool(fix.get("visible")))
    if getattr(ui, "photos_request_fix_note", None) is not None:
        note = request.get("fix_note", "")
        ui.photos_request_fix_note.set_text(note)
        ui.photos_request_fix_note.setAccessibleName(note)
        ui.photos_request_fix_note.setVisible(bool(note))
    if hasattr(ui, "photos_request_note") and ui.photos_request_note is not None:
        ui.photos_request_note.set_text(request["note"])


def _photos_trash(shell, trash, ui):
    """지운 초안의 사진 정보를 되돌릴 사본으로 남겨 뒀을 때의 안내와 두 단추 — `사진 정보 되돌리기`(사진이 있으면 꺼짐)·`사진 정보 사본 비우기`(확인창을 거친다). 사본이 없으면 통째로 숨긴다(운영자 확인 024)."""
    ui.photos_trash_box = QWidget()
    column = QVBoxLayout(ui.photos_trash_box)
    column.setContentsMargins(0, K.SPACE["2"], 0, 0)
    column.setSpacing(K.SPACE["2"])
    ui.photos_trash_text = UI.label("", "caption", wrap=True)
    column.addWidget(ui.photos_trash_text)
    ui.photos_restore = UI.Button("secondary", T["pho_restore_btn"], size="sm", accessible=T["pho_restore_btn_a11y"], focus_key="drf-photos-restore")        # 숨어 있어도 Tab 정거장 목록에 있으므로 이름이 늘 있다
    ui.photos_restore.clicked.connect(shell.photos_restore)
    column.addWidget(ui.photos_restore, 0, Qt.AlignLeft)
    ui.photos_restore_note = UI.label("", "caption", wrap=True)
    ui.photos_restore_note.set_tone("orange")
    column.addWidget(ui.photos_restore_note)
    ui.photos_clear = UI.Button("secondary", T["pho_trash_clear_btn"], size="sm", accessible=T["pho_trash_clear_btn_a11y"], focus_key="drf-photos-clear")
    ui.photos_clear.clicked.connect(shell.photos_trash_clear)
    column.addWidget(ui.photos_clear, 0, Qt.AlignLeft)
    _apply_trash(ui, trash)
    return ui.photos_trash_box


def _apply_trash(ui, trash):
    """되돌릴 사본 줄의 글·꺼짐·보임을 뷰모델에 맞춘다. 단추가 **꺼지거나 사라지기 전에** 포커스가 거기 있었다면 같은 카드의 `사진 정리 열기` 로 먼저 옮긴다(포커스를 잃지 않게). 누른 직후 작업이 도는 동안 두 단추가 꺼지는데,
    꺼진 뒤에 옮기면 Qt 가 이미 포커스를 다음 정거장(오른쪽 칸의 엉뚱한 단추)으로 던져 끝나도 돌아오지 않는다(검증 Q PQ-2 — 작업이 단추를 끄기 전에 끝나 버리는 가짜 공급자의 우연에 기댄 옛 시험은 못 봤다)."""
    box = ui.photos_trash_box
    if box is None:
        return
    focused = ui.photos_restore if ui.photos_restore.hasFocus() else ui.photos_clear if ui.photos_clear.hasFocus() else None
    off = trash is None or (focused is ui.photos_restore and not trash["restore_enabled"]) or (focused is ui.photos_clear and not trash["clear_enabled"])          # 포커스가 있는 단추가 사라지거나(사본이 없다) 꺼진다(작업이 도는 동안은 둘 다 꺼진다) — 다른 단추만 꺼질 때는 제자리
    if focused is not None and off and ui.photos_button is not None:
        ui.photos_button.setFocus(Qt.OtherFocusReason)
    box.setVisible(trash is not None)
    if trash is None:
        return
    ui.photos_trash_text.set_text(trash["text"])
    ui.photos_restore.setText(trash["restore"])
    ui.photos_restore.setAccessibleName(trash["restore_a11y"])
    ui.photos_restore.setEnabled(trash["restore_enabled"])
    ui.photos_restore_note.set_text(trash["restore_note"])
    ui.photos_restore_note.setVisible(bool(trash["restore_note"]))
    ui.photos_clear.setText(trash["clear"])
    ui.photos_clear.setAccessibleName(trash["clear_a11y"])
    ui.photos_clear.setEnabled(trash["clear_enabled"])


def _apply_shorts(ui, vm):
    """`쇼츠로 보내기` 카드의 상태 한 줄·꺼진 까닭·단추를 뷰모델에 맞춘다(글자로 상태를 알리고 색만으로 알리지 않는다)."""
    status, button, why = ui.shorts_status, ui.shorts_button, ui.shorts_why
    if status is None or button is None:
        return
    status.set_text(vm["text"])
    status.setAccessibleName(vm["a11y"])
    status.set_tone(vm["tone"])
    status.setVisible(bool(vm["text"]))
    if why is not None:
        why.set_text(vm["why"])
        why.setVisible(bool(vm["why"]))
    button.setText(vm["button"])
    button.setAccessibleName(vm["button_a11y"])
    button.setEnabled(vm["enabled"])
    opened, dismiss = vm.get("open") or {}, vm.get("dismiss") or {}
    if getattr(ui, "video_open_button", None) is not None:
        ui.video_open_button.setText(opened.get("text", ""))
        ui.video_open_button.setAccessibleName(opened.get("a11y", ""))
        ui.video_open_button.setVisible(bool(opened.get("visible")))
        ui.video_open_button.setEnabled(bool(opened.get("enabled")))
    if getattr(ui, "video_dismiss_button", None) is not None:
        ui.video_dismiss_button.setText(dismiss.get("text", ""))
        ui.video_dismiss_button.setAccessibleName(dismiss.get("a11y", ""))
        ui.video_dismiss_button.setVisible(bool(dismiss.get("visible")))


def _shorts_card(shell, vm, ui):
    """오른쪽 `쇼츠로 보내기` 카드 — 안내·상태 한 줄·꺼진 까닭·단추. 누르면 셸의 `drf_shorts_open` 이 확인 창을 연다."""
    card, inner = _section(vm["title"])
    inner.addWidget(UI.label(vm["note"], "caption", wrap=True))
    ui.shorts_status = UI.label(vm["text"], "small", wrap=True)
    ui.shorts_status.setAccessibleName(vm["a11y"])
    ui.shorts_status.setVisible(bool(vm["text"]))
    inner.addWidget(ui.shorts_status)
    ui.shorts_why = UI.label(vm["why"], "caption", wrap=True)
    ui.shorts_why.setVisible(bool(vm["why"]))
    inner.addWidget(ui.shorts_why)
    row = QHBoxLayout()
    row.setSpacing(K.SPACE["2"])
    ui.shorts_button = UI.Button("secondary", vm["button"], size="sm", accessible=vm["button_a11y"], focus_key="drf-shorts")
    ui.shorts_button.clicked.connect(shell.drf_shorts_open)
    row.addWidget(ui.shorts_button)
    opened = vm.get("open") or {}
    ui.video_open_button = UI.Button("secondary", opened.get("text", ""), size="sm", accessible=opened.get("a11y", ""), focus_key="drf-shorts-open")
    ui.video_open_button.clicked.connect(shell.drf_shorts_open_file)
    row.addWidget(ui.video_open_button)
    dismiss = vm.get("dismiss") or {}
    ui.video_dismiss_button = UI.Button("ghost", dismiss.get("text", ""), size="sm", accessible=dismiss.get("a11y", ""), focus_key="drf-shorts-dismiss")
    ui.video_dismiss_button.clicked.connect(shell.drf_shorts_dismiss)
    row.addWidget(ui.video_dismiss_button)
    row.addStretch(1)
    inner.addLayout(row)
    _apply_shorts(ui, vm)
    return card


def _checks_card(shell, vm, ui):
    card, inner = _section(vm["title"])
    ui.checks_status = UI.label(vm["status"], "small", wrap=True)                    # 출처와 확인 필요 상태 한 줄(완료 조건 ⑭)
    inner.addWidget(ui.checks_status)
    for group in (vm["specific"], vm["common"]):
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(K.SPACE["2"], 0, 0, K.SPACE["2"])
        layout.setSpacing(K.SPACE["2"])
        for line in (group["lines"] or ([group["empty"]] if group.get("empty") else [])):
            layout.addWidget(UI.label("· " + line if group["lines"] else line, "small" if group["lines"] else "sub", wrap=True))        # 확인 권장이 없다는 결과 문장은 보조 글(AP15, D-487)
        accordion = UI.Accordion(group["key"], group["title"], [{"tone": group["tone"], "text": group["chip"]}], body, group["open"], vm["open_text"], vm["closed_text"], group["chip"], focus_key="drf-checks:" + group["key"])
        accordion.toggled.connect(shell.drf_checks_toggled)
        ui.accordions[group["key"]] = accordion
        inner.addWidget(accordion)
    return card


def _right(shell, side, ui):
    column = QVBoxLayout()
    column.setSpacing(K.LAYOUT["gap"])
    column.addWidget(_inspect_card(shell, side["inspect"], ui))
    column.addWidget(_garbage_card(shell, side["garbage"], ui))                  # 글 모양 점검 — 검사 결과 카드 바로 아래, 따로 선 새 카드(경고만)
    keywords = side["keywords"]
    column.addWidget(_chips_card(shell, ui, keywords["title"], ((keywords["core_title"], keywords["core"]), (keywords["sub_title"], keywords["sub"])), keywords["copy"]))
    column.addWidget(_chips_card(shell, ui, side["tags"]["title"], ((None, side["tags"]["items"]),), side["tags"]["copy"]))
    column.addWidget(_text_card(side["category"]["title"], side["category"]["text"], side["category"]["missing"]))
    column.addWidget(_text_card(side["summary"]["title"], side["summary"]["text"], False, _copy_button(shell, ui, side["summary"]["copy"])))
    column.addWidget(_image_card(shell, side["image"], ui))
    column.addWidget(_photos_card(shell, side["photos"], ui))
    column.addWidget(_shorts_card(shell, side["shorts"], ui))
    column.addWidget(_checks_card(shell, side["checks"], ui))
    column.addStretch(1)
    return column


# ---- 아래 고정 행동 줄 --------------------------------------------------------------------------------------------------------------------------
def _action_bar(shell, vm, ui):
    """공통 부품 `bars.ActionBar`(UI-C0 — 주요 1·보조 ≤3·폭이 모자라면 `더보기 ⋮` 로 접힘)를 쓴다. 단추를 누르면 `triggered(열쇠)` 가 셸의 `drf_action` 으로 간다."""
    specs = [{"key": item["key"], "text": item["text"], "kind": {"primary": "primary", "secondary": "secondary", "ghost": "tertiary", "tertiary": "tertiary", "danger": "danger"}.get(item["kind"], "secondary")} for item in vm["buttons"]]
    bar = ActionBar(specs, accessible=vm["a11y"])
    bar.triggered.connect(shell.drf_action)
    ui.actions = {}
    for item, button in zip(vm["buttons"], bar.buttons, strict=True):
        bar.set_enabled(item["key"], item["enabled"], item["tip"])
        if item["key"] in ("save", "bridge"):
            button.setAccessibleName(item["a11y"])                               # 읽는 이름이 보이는 글자와 다른 단추 — `저장`(`초안 저장하기(Ctrl+S)`)·`검토로 보내기`(`초안을 검토 단계로 보내기`)
        if item["key"] not in ("open", "save", "bridge"):                         # 복사 단추 묶음(복사했어요 표시를 쓰는 것)만 — `검토로 보내기`는 복사가 아니라 단계 이동이다
            button.setProperty("base_text", item["a11y"])
            ui.copy[item["key"]] = button
            if item["copied"]:
                set_copy_look(button, item["text"], True, item["a11y"])
        ui.actions[item["key"]] = button
    ui.action_bar = bar
    return bar


# ---- 화면 ---------------------------------------------------------------------------------------------------------------------------------------
def _normal_page(shell, vm):
    normal = vm["normal"]
    ui = DraftsUi()
    ui.side = rules.side_by_side(shell.width())
    root = QWidget()
    root_layout = QVBoxLayout(root)
    root_layout.setContentsMargins(0, 0, 0, 0)
    root_layout.setSpacing(0)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setFocusPolicy(Qt.NoFocus)                                           # Tab 정거장이 아니다 — 포커스가 간 칸이 보이도록 스크롤은 Qt 가 해 준다
    scroll.setAccessibleName(T["body_area"])
    content = QWidget()
    outer = QVBoxLayout(content)
    pad = _pad(shell)
    outer.setContentsMargins(pad, pad, pad, pad)
    outer.setSpacing(K.LAYOUT["gap"])
    ui.shell = shell
    if vm.get("steps"):                                                               # 단일 스텝 글쓰기 ② — 늘 보이는 단계 막대
        from .write_screen import StepBar, reference_card
        ui.step_bar = StepBar(vm, shell.write_step_go)
        outer.addWidget(ui.step_bar)
    else:
        from .write_screen import reference_card
    outer.addLayout(_head(shell, vm, ui))
    if vm["notice"]:
        ui.notice = NoticeBar(vm["notice"]["level"], vm["notice"]["text"])
        outer.addWidget(ui.notice)
    outer.addWidget(_context_card(shell, normal, ui))
    ui.reference = reference_card(shell, normal["reference"], ui)                     # 늘 보이는 `레퍼런스 (선택)` 카드 — 접힌 ‘만드는 방법’ 밖
    outer.addWidget(ui.reference)
    outer.addWidget(_completeness_card(normal["completeness"], ui))               # 초안 완성도 한 줄 점검(제목·사진 배치·해시태그 — 결정 D-1205)
    if normal.get("style_check"):
        outer.addWidget(_style_check_card(normal["style_check"], ui))              # 레퍼런스 문체 점검(경고·보완 항목 — 결정 D-1216)
    outer.addWidget(_options_panel(shell, normal["options"], ui))
    left = QVBoxLayout()
    left.setSpacing(K.LAYOUT["gap"])
    left.addWidget(_title_card(shell, normal["title_box"], ui))
    ui.body_card = _body_card(shell, normal["editor"], ui)
    left.addWidget(ui.body_card, 1)
    assist_view = shell.assist_vm()
    ui.assist = AssistCard(shell, assist_view, shell.assist_paste_text(), shell.assist_labels())      # 본문 카드 바로 아래(AI-1c) — 값은 보드가 준다, 눌림은 셸의 `assist_*` 로 간다
    if AssistCard.folds_body(assist_view):
        ui.body_card.setVisible(False)                                                               # 결과 단계에서 화면이 다시 그려져도 본문 카드는 접힌 채다 — 아직 부모가 없으니 숨김만 한다(setVisible(True) 는 부모 없는 카드를 최상위 창으로 띄운다)
    left.addWidget(ui.assist.root)
    right = _right(shell, normal["side"], ui)
    if ui.side:
        columns = QHBoxLayout()
        columns.setSpacing(K.LAYOUT["gap"])
        columns.addLayout(left, 68)
        columns.addLayout(right, 32)
        outer.addLayout(columns)
    else:
        outer.addLayout(left)
        outer.addLayout(right)
    outer.addStretch(1)
    scroll.setWidget(content)
    root_layout.addWidget(scroll, 1)
    root_layout.addWidget(_action_bar(shell, normal["actions"], ui))
    ui.stops = _stops(ui)
    for first, second in zip(ui.stops, ui.stops[1:]):
        QWidget.setTabOrder(first, second)
    root.drf_ui = ui
    return root


def _stops(ui):
    """Tab 정거장의 읽는 순서 — 뒤로 → 만드는 방법 → (펼쳤다면 그 안 — 사진 넣기 줄 포함) → 제목 → 제목 후보 → 본문 → 본문 아래 점검표·AI 자동 보완 카드 → 오른쪽 칸(`검사하기` 다음에 글 모양 점검의 `무시` 단추들이 이어지고 이미지·사진 카드의 단추가 뒤따른다) → 아래 행동 줄."""
    chain = [*(getattr(getattr(ui, "step_bar", None), "chips", None) or {}).values()]
    chain += [ui.back, ui.saved_list, ui.options_toggle]
    chain += [ui.ref_chips.get(key) for key in ui.ref_chips] + [ui.ref_manage, *ui.ref_fields.values()]
    chain += [ui.blog_chips.get(key) for key in ("naver_a", "naver_b")] + list(ui.type_chips.values()) + list(ui.fields.values()) + [ui.photos_row_button, ui.apply]
    chain += [ui.title, *ui.picks, ui.editor, *(ui.assist.stops() if ui.assist is not None else []), ui.inspect_button, *(ui.garbage.stops() if ui.garbage is not None else []), ui.copy.get("keywords"), ui.copy.get("tags"), ui.copy.get("summary"), ui.image_button, ui.photos_button, ui.photos_preview, ui.photos_request_button, ui.photos_request_dismiss, ui.photos_request_fix, ui.shorts_button, ui.video_open_button, ui.video_dismiss_button, ui.photos_restore, ui.photos_clear]
    chain += [ui.accordions[key].toggle for key in ("specific", "common")]
    chain += [ui.actions[key] for key in ("bridge", "save", "all", "title", "body", "open") if key in ui.actions]
    return [widget for widget in chain if widget is not None]


def drafts_screen(shell, vm):
    """글쓰기(단일 스텝) — 같은 화면 안에서 단계가 바뀐다: ① 주제·레퍼런스(`write_screen.topics_page`) · ② 초안 작성(이 파일의 기존 화면) · ③ 검토·수정 · ④ 발행(`write_screen.review_page`).
    단계 정보가 없는 옛 뷰모델은 예전처럼 ② 초안 작성 화면으로 그린다. 열 수 있는 모든 상태에서 되돌아가기가 있다."""
    step = vm.get("step", 2)
    if step == 1:
        from .write_screen import topics_page
        return topics_page(shell, vm)
    if step in (3, 4):
        from .write_screen import review_page
        return review_page(shell, vm)
    if vm["state"] == "normal" and vm["normal"] is not None:
        return _normal_page(shell, vm)
    return _state_page(shell, vm)


# ---- 그 자리에서 고치기(화면 전체를 다시 그리지 않는다) ------------------------------------------------------------------------------------------
def _ui(page):
    return getattr(page, "drf_ui", None)


def refresh_editor_status(page, status):
    """글을 칠 때 — 글자 수와 고친 정도 줄만 바꾼다(초안 완성도 한 줄이 바뀌면 그 줄도 그 자리에서)."""
    ui = _ui(page)
    if ui is not None and ui.count is not None:
        ui.count.set_text(status["count_text"])
        ui.edit.set_text(status["edit_text"])
        if ui.save_status is not None and "save_text" in status:
            ui.save_status.set_text(status["save_text"])
            ui.save_status.set_tone(status["save_tone"])
            ui.save_status.setAccessibleName(status["save_a11y"])
    _apply_completeness(ui, status.get("completeness"))
    _apply_style_check(ui, status.get("style_check"))


def refresh_completeness(page, vm):
    """초안 완성도 한 줄만 그 자리에서 맞춘다(사진 정보를 넣고 지울 때 — 화면 전체를 다시 그리지 않는다)."""
    _apply_completeness(_ui(page), vm)


def refresh_save(page, vm):
    """저장을 시작했거나 끝났을 때 — 저장 상태 줄과 `저장` 단추(켜짐·꺼짐·설명)만 그 자리에서 바꾼다(편집기를 다시 그리지 않는다 — 커서·한글 조합이 사라지지 않게)."""
    ui = _ui(page)
    if ui is None or vm is None:
        return
    if ui.save_status is not None:
        ui.save_status.set_text(vm["text"])
        ui.save_status.set_tone(vm["tone"])
        ui.save_status.setAccessibleName(vm["a11y"])
    if ui.action_bar is not None:
        ui.action_bar.set_enabled("save", vm["button"]["enabled"], vm["button"]["tip"])


def refresh_picks(page, picks):
    """제목을 고치거나 후보를 골랐을 때 — 제목 후보 줄의 선택 표시만 바꾼다."""
    ui = _ui(page)
    if ui is not None:
        for row, vm in zip(ui.picks, picks):
            row.set_selected(vm["selected"])


def show_title(page, text):
    """제목 후보를 골랐을 때 제목 칸의 글을 바꾼다(`textEdited` 가 나가지 않는다 — 코드로 넣은 글이라)."""
    ui = _ui(page)
    if ui is not None and ui.title is not None and ui.title.text() != text:
        ui.title.setText(text)


def refresh_inspection(page, vm):
    ui = _ui(page)
    if ui is not None and ui.inspect is not None:
        ui.inspect.set_state(vm)


def refresh_garbage(page, vm):
    """글 모양 점검 카드를 그 자리에서 바꾼다 — 상태 줄·`본문이 변경됨`·항목·`무시` 단추와, 검사 중에는 공용 `검사하기` 단추의 글(`검사 중…`)과 꺼짐. 항목이 그대로면 아무것도 다시 만들지 않는다(글을 칠 때마다 불린다).
    단추가 새로 만들어졌으면 Tab 순서를 다시 잇는다. 꺼 둔 단추가 포커스를 쥐고 있었다면 검사가 끝났을 때 돌려준다(키보드 사용자가 자리를 잃지 않게)."""
    ui = _ui(page)
    if ui is None or ui.garbage is None:
        return
    button = ui.inspect_button
    if not vm["button"]["enabled"] and button.hasFocus():
        ui.garbage_focus = True
    button.setText(vm["button"]["text"])
    button.setAccessibleName(vm["button"]["a11y"])
    button.setEnabled(vm["button"]["enabled"])
    if vm["button"]["enabled"] and ui.garbage_focus:
        ui.garbage_focus = False
        button.setFocus(Qt.OtherFocusReason)
    if ui.garbage.set_state(vm):
        ui.stops = _stops(ui)
        for first, second in zip(ui.stops, ui.stops[1:]):
            QWidget.setTabOrder(first, second)


def garbage_button_index(page, key):
    """항목 열쇠의 `무시` 단추가 몇 번째인가(없으면 -1) — 누른 단추가 사라진 뒤 포커스를 이웃에게 주려고 쓴다."""
    ui = _ui(page)
    return ui.garbage.keys.index(key) if ui is not None and ui.garbage is not None and key in ui.garbage.keys else -1


def focus_garbage(page, index):
    """무시한 뒤 포커스를 이웃 `무시` 단추로(없으면 `검사하기` 로) 옮긴다 — 눌렀던 단추는 사라졌다."""
    ui = _ui(page)
    if ui is None or ui.garbage is None:
        return
    buttons = ui.garbage.buttons
    target = buttons[min(max(index, 0), len(buttons) - 1)] if buttons else ui.inspect_button
    target.setFocus(Qt.OtherFocusReason)


def refresh_assist(page, view):
    """점검표·`AI 자동 보완` 카드를 그 자리에서 바꾼다(AI-1c) — 카드가 다시 만들어지는 곳은 없고, 단추·칸이 단계마다 달라져 Tab 정거장이 바뀌었으면 순서를 다시 잇는다. 글 칸의 커서·한글 조합은 건드리지 않는다."""
    ui = _ui(page)
    if ui is None or ui.assist is None:
        return
    if ui.assist.apply(view):
        ui.stops = _stops(ui)
        for first, second in zip(ui.stops, ui.stops[1:]):
            QWidget.setTabOrder(first, second)
    if ui.body_card is not None:
        ui.body_card.setVisible(not AssistCard.folds_body(view))                                        # 결과 단계에서는 본문 카드가 접힌다(`원래 글 펼치기` 로 다시 편다)


def show_text(page, title, body):
    """AI 반영·되돌리기가 컨트롤러의 글을 바꿨을 때 제목 칸·본문 칸에 같은 글을 넣는다(`edited`·`textEdited` 신호는 나가지 않는다 — 코드로 넣은 글이라). 같은 글이면 건드리지 않는다(커서·실행 취소 내역이 그대로)."""
    ui = _ui(page)
    if ui is None:
        return
    if ui.title is not None and ui.title.text() != title:
        ui.title.setText(title)
    if ui.editor is not None and ui.editor.toPlainText() != body:
        ui.editor.set_value(body)


def refresh_options(page, options):
    """만드는 방법 칸과 늘 보이는 레퍼런스 카드 — 펼침·접힘·고른 블로그/글 유형 표시·반영하지 않은 글 안내·고정 레퍼런스 칩·참고 URL 칸을 그 자리에서 바꾼다."""
    ui = _ui(page)
    if ui is None:
        return
    if ui.options_panel is not None and "open" in options:
        ui.options_panel.setVisible(bool(options["open"]))
        ui.options_toggle.setText(options["toggle"])
        ui.options_toggle.setAccessibleName(options["toggle"])
        for item in options["blogs"]:
            chip = ui.blog_chips.get(item["key"])
            if chip is not None:
                chip.setChecked(item["active"])
        for item in options["types"]:
            chip = ui.type_chips.get(item["key"])
            if chip is not None:
                chip.setChecked(item["active"])
        ui.pending_note.setVisible(bool(options["pending"]))
        ui.apply.setEnabled(options["apply"]["enabled"])
        for field in options["fields"]:                                                  # 고르기 칩으로 참고 URL 칸이 바뀐 것을 그 자리에서 보인다(글이 다를 때만 넣는다 — {""} 치는 중의 커서·조합은 건드리지 않는다)
            widget = ui.fields.get(field["name"])
            if widget is None:
                continue
            current = widget.value() if hasattr(widget, "value") else widget.text()
            if current != field["value"]:
                widget.set_value(field["value"]) if hasattr(widget, "set_value") else widget.setText(field["value"])
    refs = options.get("reference") or ({"ref_links": options["ref_links"]} if "ref_links" in options else None)
    if refs is not None:
        rebuilt = _apply_ref_links(ui, refs["ref_links"])
        field = refs.get("field")
        if field is not None and "urls" in ui.ref_fields:
            widget = ui.ref_fields["urls"]
            current = widget.value() if hasattr(widget, "value") else widget.text()
            if current != field["value"]:
                widget.set_value(field["value"]) if hasattr(widget, "set_value") else widget.setText(field["value"])
        if getattr(ui, "reference_applied", None) is not None:
            ui.reference_applied.set_text(refs.get("applied", ""))
            ui.reference_applied.setVisible(bool(refs.get("applied")))
        from . import write_screen
        write_screen.apply_reference_status(ui, refs.get("status"))
        if rebuilt and ui.options_panel is not None:
            ui.stops = _stops(ui)
            for first, second in zip(ui.stops, ui.stops[1:]):
                QWidget.setTabOrder(first, second)


def refresh_reference_only(page, options):
    """레퍼런스 카드만 바꿀 때(① 단계)를 찾는 한 곳 — 초안 화면이면 `refresh_options`, ① 이면 `write_screen.refresh_reference`."""
    if _ui(page) is not None:
        refresh_options(page, options)
    else:
        from .write_screen import refresh_reference
        refresh_reference(page, options)


def refresh_image(page, vm):
    ui = _ui(page)
    if ui is not None and ui.image_state is not None:
        ui.image_state.set_text(vm["state_text"])
        ui.image_button.setText(vm["button"])
        ui.image_button.setAccessibleName(vm["button_a11y"])


def refresh_photos(page, card):
    """사진 카드와 '만드는 방법' 칸의 줄 — 사진 수·확인 수·단추 글을 그 자리에서 바꾼다(창에서 사진을 넣고 지울 때마다 부른다)."""
    ui = _ui(page)
    if ui is None or ui.photos_count is None:
        return
    ui.photos_count.set_text(card["count"])
    ui.photos_count.setAccessibleName(card["a11y"])
    ui.photos_unsaved.set_text(card["unsaved"])
    ui.photos_unsaved.setVisible(bool(card["unsaved"]))
    ui.photos_remake.set_text(card["remake"])
    ui.photos_remake.setVisible(bool(card["remake"]))
    uncertain = card.get("uncertain", "")
    if ui.photos_uncertain is not None:
        ui.photos_uncertain.set_text(uncertain)
        ui.photos_uncertain.setAccessibleName(card.get("uncertain_a11y", "") if uncertain else "")
        ui.photos_uncertain.setVisible(bool(uncertain))
    for button in (ui.photos_button, ui.photos_row_button):
        if button is not None:
            button.setText(card["button"])
            button.setAccessibleName(card["button_a11y"])
    preview = card.get("preview") or {}
    if ui.photos_preview is not None:
        ui.photos_preview.setText(preview.get("text", ""))
        ui.photos_preview.setAccessibleName(preview.get("a11y", ""))
        ui.photos_preview.setEnabled(bool(preview.get("enabled")))
    if ui.photos_preview_note is not None:
        ui.photos_preview_note.set_text(preview.get("note", ""))
    _apply_trash(ui, card["trash"])
    _apply_request(ui, card["request"])


def refresh_shorts(page, card):
    """`쇼츠로 보내기` 카드의 상태 한 줄·꺼진 까닭·단추 글을 그 자리에서 바꾼다(화면 전체를 다시 그리지 않는다)."""
    ui = _ui(page)
    if ui is not None:
        _apply_shorts(ui, card)


def show_copy(page, key, copied_text, copied):
    """복사 단추의 `✓ … 복사됨` 모양을 켜고 끈다(끄면 원래 글로 돌아간다) — 아래 줄이든 오른쪽 칸이든 그 열쇠의 단추를 바꾼다."""
    ui = _ui(page)
    button = ui.copy.get(key) if ui is not None else None
    if button is not None:
        base = button.property("base_text") or button.text()
        set_copy_look(button, copied_text if copied else base, copied, base)


# ---- 크루에 이미지 요청 확인 창 -----------------------------------------------------------------------------------------------------------------
IMAGE_REQUEST_DIALOG_WIDTH = 560                                                   # 확인 창 너비(창 논리 폭의 94% 를 넘지 않는다 — `Dialog.place`)


class ImageRequestForm(QWidget):
    """크루 이미지 요청 확인 창의 안쪽 — 그림 스타일 칩 셋(기본 깔끔한 미니멀 일러스트)·소제목용 그림 고르기(최대 2장 → 모두 1~3장)·요청할 장수·`요청 보내기`/`그만두기`.
    모든 규칙은 `ui/core/image_request_view.py` 가 정하고 여기서는 뷰모델만 그린다 — 누르면 셸(`shell.drf_image_request_*`)이 컨트롤러를 거친다. 파일·네트워크 호출이 없다."""

    def __init__(self, shell, vm):
        super().__init__()
        from .key_parts import DialogScroll
        self.shell = shell
        self.style_chips, self.heading_checks = {}, []
        self.setAccessibleName(vm["title"])
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(K.SPACE["3"])
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, K.SPACE["2"], 0)
        column.setSpacing(K.SPACE["3"])
        self.title = UI.label(vm["title"], "h2", wrap=True)
        self.intro = UI.label(vm["intro"], "body", wrap=True)
        column.addWidget(self.title)
        column.addWidget(self.intro)
        column.addWidget(UI.label(vm["style_title"], "h3"))
        chips = []
        for item in vm["styles"]:
            chip = UI.FilterChip(item["label"], None, item["active"], focus_key="drf-imgreq:style:" + item["id"])
            chip.clicked.connect(lambda _=False, chosen=item["id"]: self.shell.drf_image_request_preset(chosen))
            self.style_chips[item["id"]] = chip
            chips.append(chip)
        column.addWidget(UI.chip_row(chips))
        self.style_desc = UI.label(vm["style_desc"], "caption", wrap=True)
        column.addWidget(self.style_desc)
        column.addWidget(UI.label(vm["format_note"], "caption", wrap=True))
        column.addWidget(UI.label(vm["negative_note"], "caption", wrap=True))
        column.addWidget(UI.label(vm["headings"]["title"], "h3"))
        column.addWidget(UI.label(vm["headings"]["note"], "caption", wrap=True))
        self.heading_host = QWidget()
        self.heading_layout = QVBoxLayout(self.heading_host)
        self.heading_layout.setContentsMargins(0, 0, 0, 0)
        self.heading_layout.setSpacing(K.SPACE["1"])
        for item in vm["headings"]["items"]:
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(K.SPACE["2"])
            check = UI.CheckBox(item["a11y"])
            check.setProperty("focus_key", f"drf-imgreq:heading:{item['index']}")
            check.clicked.connect(lambda _=False, index=item["index"]: self.shell.drf_image_request_heading(index))
            text = UI.label(item["text"], "body", wrap=True)
            line.addWidget(check)
            line.addWidget(text, 1)
            self.heading_checks.append((check, item["index"]))
            self.heading_layout.addWidget(row)
        self.heading_host.setVisible(bool(vm["headings"]["items"]))
        column.addWidget(self.heading_host)
        self.heading_full = UI.label(vm["headings"]["full"], "caption", wrap=True)
        self.heading_full.set_tone("orange")
        self.heading_full.setVisible(bool(vm["headings"]["full"]))
        column.addWidget(self.heading_full)
        column.addStretch(1)
        self.scroll = DialogScroll(body)
        outer.addWidget(self.scroll, 1)
        self.count_label = UI.label(vm["count_text"], "h3", wrap=True)          # 요청할 장수는 스크롤 밖에 둔다 — 소제목이 많아도 늘 보이게
        outer.addWidget(self.count_label)
        row = QHBoxLayout()
        row.setSpacing(K.SPACE["2"])
        row.addStretch(1)
        self.cancel_button = UI.Button("secondary", vm["cancel"], focus_key="drf-imgreq:cancel")
        self.cancel_button.clicked.connect(lambda _=False: self.shell.drf_image_request_cancel_dialog())
        self.send_button = UI.Button("primary", vm["ok"], focus_key="drf-imgreq:send")
        self.send_button.clicked.connect(lambda _=False: self.shell.drf_image_request_send())
        row.addWidget(self.cancel_button)
        row.addWidget(self.send_button)
        outer.addLayout(row)
        self.refresh()

    def refresh(self):
        """뷰모델을 다시 읽어 칩 눌림·고른 소제목·요청할 장수·안내를 그 자리에서 맞춘다."""
        vm = self.shell.state.drafts.image_request_dialog_vm()
        if vm is None:
            return
        for item in vm["styles"]:
            chip = self.style_chips.get(item["id"])
            if chip is not None:
                chip.setChecked(item["active"])
                chip.setAccessibleName(item["a11y"])
        items = {item["index"]: item for item in vm["headings"]["items"]}
        for check, index in self.heading_checks:
            item = items.get(index)
            if item is not None:
                check.setChecked(item["selected"])
                check.setEnabled(item["enabled"])
        self.style_desc.set_text(vm["style_desc"])
        self.heading_full.set_text(vm["headings"]["full"])
        self.heading_full.setVisible(bool(vm["headings"]["full"]))
        self.count_label.set_text(vm["count_text"])
        self.send_button.setText(vm["ok"])
        self.send_button.setAccessibleName(vm["ok"])

    def focus_start(self):
        first = next(iter(self.style_chips.values()), None)
        (first or self.send_button).setFocus(Qt.OtherFocusReason)

    def discard(self):
        self.style_chips, self.heading_checks = {}, []
