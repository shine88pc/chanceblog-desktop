"""글 상세의 'Blogger 초안' 카드(UI1C-BLOGGER, 결정 D-935에서 D-940) — 뷰모델(`BloggerController.post_card_view`)을 공통 부품으로 조립하기만 한다. 글 흐름의 검토 카드 아래에 놓이는 **별도 카드**다(글 검토의 플랫폼 칩 셋에는 넣지 않는다 — DQ-2).
슬롯 칩 둘(`영문 · 승인됨` 처럼 칩 글자에 상태) 아래에 고른 슬롯의 패널: 상태 · 요약(제목·라벨·본문 크기)과 두 점검(건강 효과 단정·키·토큰 모양 — 글자 배지) · 단추 `Blogger 용으로 검토 시작`·`승인하기`·`승인 취소`·`Blogger 에 초안으로 저장`.
`직접 공개함` 으로 넘기는 단추는 없다(서비스에 그 전이를 적는 함수가 없다). 승인·저장은 확인창(처음 포커스는 취소)을 거치고, 공개되거나 저장 여부를 모르는 실패는 한 단추 확인창 + 이 카드 안의 같은 경고 줄(`알겠어요` 를 누를 때까지 다른 쓰기 단추가 꺼진다)이다.
라벨 칸의 글은 이 칸에만 있다(컨트롤러는 누를 때 한 번 받아 정리한다 — 치던 글은 다시 그려도 사라지지 않게 화면 층이 들고 있다). 이 파일은 서비스도 어댑터도 가져오지 않고 열기 낱말·타이머도 없다.
"""
from __future__ import annotations

from PySide6.QtWidgets import QButtonGroup, QHBoxLayout

from . import components as UI
from .blog_parts import NoticeBar
from .blogger_card import action_button


def layer_badge(layer):
    """점검 한 겹의 결과 배지 — 통과 ok · 막힘 danger · 확인 필요 warning · 그 밖(안내·모르는 값) muted. 배지 종류 글자는 `UI.Badge` 의 첫 인자로만 쓴다(표의 값·기본값으로 돌아다니지 않게 — `test_ui_sentence_color` 의 소스 훑기 시험이 이 모양만 허용한다)."""
    kind, text = layer["badge"], layer["badge_text"]
    if kind == "pass":
        return UI.Badge("ok", text)
    if kind == "block":
        return UI.Badge("danger", text)
    if kind == "check":
        return UI.Badge("warning", text)
    return UI.Badge("muted", text)


def _chips(vm, shell):
    group = QButtonGroup()
    group.setExclusive(True)
    chips = []
    for item in vm["chips"]:
        chip = UI.FilterChip(item["text"], None, item["selected"], focus_key="bg:chip:" + item["key"])
        chip.setAccessibleName(item["a11y"])
        chip.clicked.connect(lambda _=False, key=item["key"]: shell.blogger_slot(key))
        group.addButton(chip)
        chips.append(chip)
    row = UI.chip_row(chips)
    row.setAccessibleName(vm["chips_a11y"])
    row._group = group                                                            # 묶음이 지워지지 않게 붙들어 둔다
    return row


def _layers(panel, inner):
    for layer in panel["layers"]:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(UI.label(layer["title"], "small"))
        badge = layer_badge(layer)
        badge.setAccessibleName(layer["a11y"])
        row.addWidget(badge)
        row.addStretch(1)
        inner.addLayout(row)
        for line in layer["lines"]:
            inner.addWidget(UI.label(line, "caption", wrap=True))


def _panel(vm, shell, inner):
    panel = vm["panel"]
    slot, project = panel["slot"], vm["project_id"]
    inner.addWidget(UI.label(panel["status_line"], "body"))
    if panel["info"]:
        inner.addWidget(UI.label(panel["info"], "small", wrap=True))
    if panel["summary"]:
        for line in panel["summary"]:
            inner.addWidget(UI.label(line, "small", wrap=True))
    elif panel["status"] in ("REVIEW_REQUIRED", "APPROVED"):
        inner.addWidget(UI.label(vm["summary_none"], "small", wrap=True))
    if panel["stale"]:
        inner.addWidget(UI.label(panel["stale"], "small", wrap=True))
    _layers(panel, inner)
    edit = None
    labels = panel["labels"]
    if labels["visible"]:
        inner.addWidget(UI.label(labels["label"], "small"))
        edit = UI.TextInput(labels["a11y"], labels["hint"])
        edit.setProperty("focus_key", "bg:labels")
        edit.setText(shell.blogger_label_draft.get((project, slot), labels["initial"]))
        edit.textEdited.connect(lambda text, key=(project, slot): shell.blogger_label_edited(key, text))
        inner.addWidget(edit)
        if labels["problem"]:
            problem = UI.label(labels["problem"], "small", wrap=True)
            problem.set_tone("red")
            inner.addWidget(problem)
    buttons = []
    if panel["review"]["visible"]:
        buttons.append(action_button(panel["review"], "bg:review", lambda: shell.blogger_review(edit.text() if edit is not None else ""), kind="secondary" if (panel["approve"]["visible"] or panel["save"]["visible"]) else None))
    if panel["approve"]["visible"]:
        buttons.append(action_button(panel["approve"], "bg:approve", shell.blogger_approve))
    if panel["save"]["visible"]:
        buttons.append(action_button(panel["save"], "bg:save", shell.blogger_save))
    if panel["revoke"]["visible"]:
        buttons.append(action_button(panel["revoke"], "bg:revoke", shell.blogger_revoke, kind="ghost"))
    if buttons:
        inner.addWidget(UI.chip_row(buttons))
    for key in ("approve", "save"):                                               # 꺼진 이유 한 줄 — 색만으로 알리지 않는다
        if panel[key]["visible"] and not panel[key]["enabled"] and panel[key]["why"]:
            inner.addWidget(UI.label(panel[key]["why"], "caption", wrap=True))
    if panel["save_off"]:
        inner.addWidget(UI.label(panel["save_off"], "small", wrap=True))
    if panel["working"]:
        inner.addWidget(UI.label(panel["working"], "small", wrap=True))


def blogger_post_card(shell, outer=None):
    """글 상세에 꽂는 카드 — `outer`(본문 세로 배치)를 주면 스스로 거기에 붙는다(글 상세 화면의 호출은 이 한 줄이다). 로그인 스위치가 닫혀 있으면 None(카드를 그리지 않는다). 읽기는 같은 글·판에 한 번만 시작한다(파일만 읽는다, 접속 0)."""
    detail = shell.state.posts.detail
    if detail is None:
        return None
    vm = shell.state.blogger.post_card_view(detail.project_id, detail.revision)
    if vm is None:
        return None
    if vm["wanted"]:
        shell.blogger_post_wanted(detail.project_id, detail.revision)
    frame, inner = UI.Card((24, 20, 24, 20))
    frame.setAccessibleName(vm["a11y"])
    inner.addWidget(UI.label(vm["title"], "h2"))
    inner.addWidget(UI.label(vm["head"], "sub", wrap=True))
    inner.addWidget(UI.label(vm["photo_title"], "small", wrap=True))
    for line in vm["photo_lines"]:
        inner.addWidget(UI.label(line, "small", wrap=True))
    if vm["blocking"]:
        blocking = vm["blocking"]
        inner.addWidget(NoticeBar("error", blocking["title"] + " " + blocking["body"]))
        inner.addWidget(action_button({"text": blocking["ok"], "a11y": blocking["a11y"], "enabled": True, "primary": True}, "bg:ack", shell.blogger_ack_blocking))
    if vm["notice"]:
        inner.addWidget(NoticeBar(vm["notice"]["level"], vm["notice"]["text"]))
    if vm["state"] == "loading":
        inner.addWidget(UI.Skeleton(2, vm["loading"]["a11y"]))
        inner.addWidget(UI.label(vm["loading"]["text"], "sub"))
    elif vm["state"] == "error":
        inner.addWidget(UI.label(vm["error"]["text"], "small", wrap=True))
        retry = UI.Button("secondary", vm["error"]["button"], focus_key="bg:retry")
        retry.clicked.connect(shell.blogger_reload_post)
        inner.addWidget(retry)
    else:
        inner.addWidget(_chips(vm, shell))
        _panel(vm, shell, inner)
    if outer is not None:
        outer.addWidget(frame)
    return frame


__all__ = ["blogger_post_card"]
