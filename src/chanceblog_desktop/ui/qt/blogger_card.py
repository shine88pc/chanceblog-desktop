"""설정의 Blogger 카드 안 'Blogger 연결 구역'(UI1C-BLOGGER, 결정 D-935에서 D-940) — 뷰모델(`BloggerController.connection_view`)을 공통 부품(`components.py`)으로 조립하기만 한다.
슬롯(영문·한글)마다 한 줄: 이름 · 상태 배지(글자) · 짝 안내(한글 = 블로그 관리의 첫째 Blogger 카드) · 단추 `로그인`·`연결 확인`·`연결 끊기`. 로그인 스위치가 닫힌 판은 단추 없이 '꺼져 있어요' 한 줄뿐이다.
**비밀을 받지 않는다**: 클라이언트 ID·시크릿은 같은 카드 위쪽의 기존 키 등록 대화상자가 받고 이 구역에는 값·끝 글자·길이가 어디에도 없다. 모든 글은 글자 위젯으로만 그린다(서식 글 위젯 없음).
읽기는 이 구역을 그릴 때 한 번 시작하고(`shell.blogger_state_wanted` — 파일만 읽는다, 접속 0) 쓰기는 단추를 눌렀을 때만 시작한다. 이 파일은 서비스도 어댑터도 가져오지 않고 열기 낱말·타이머도 없다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.text import T
from . import components as UI
from .blog_parts import NoticeBar

def state_badge(slot):
    """연결 상태 배지 — 연결됨 ok · 확인 필요 warning · 그 밖(로그인 필요·연결 안 됨·모르는 상태) muted. 배지 종류 글자는 `UI.Badge` 의 첫 인자로만 쓴다(`muted` 가 변수·표의 값으로 돌아다니지 않게 — `test_ui_sentence_color` 의 소스 훑기 시험이 이 모양만 허용한다)."""
    state, text = slot["state"], slot["state_text"]
    if state == "connected":
        return UI.Badge("ok", text)
    if state == "needs_check":
        return UI.Badge("warning", text)
    return UI.Badge("muted", text)


def action_button(item, focus_key, handler, kind=None):
    """뷰모델의 단추 하나 — 꺼진 단추는 이유를 툴팁과 접근 설명에 둔다(색만으로 알리지 않는다)."""
    button = UI.Button(kind or ("primary" if item.get("primary") else "secondary"), item["text"], accessible=item["a11y"], focus_key=focus_key)
    button.setEnabled(bool(item["enabled"]))
    if not item["enabled"] and item.get("why"):
        UI.with_tooltip(button, item["why"])
        button.setAccessibleDescription(item["why"])
    button.clicked.connect(lambda _=False: handler())
    return button


def _slot_box(slot, shell, emphasize=True):
    frame, inner = UI.Card((14, 12, 14, 12), kind="plain")
    inner.setSpacing(6)
    frame.setAccessibleName(slot["a11y"])
    head = QHBoxLayout()
    head.setSpacing(8)
    head.addWidget(UI.label(slot["name"], "h3"))
    head.addWidget(state_badge(slot))
    head.addStretch(1)
    inner.addLayout(head)
    inner.addWidget(UI.label(slot["pair"], "caption", wrap=True))
    for key in ("note", "blog_missing", "store"):
        if slot[key]:
            inner.addWidget(UI.label(slot[key], "small", wrap=True))
    key = slot["slot"]
    soft = None if emphasize else "secondary"                                      # 설정 화면에 이미 주 단추가 있으면(새 연결 키 등록) 이 구역의 주요 단추도 보조로 그린다(Track A P2-2)
    buttons = [action_button(slot["login"], "bg:login:" + key, lambda: shell.blogger_login(key), kind=soft), action_button(slot["check"], "bg:check:" + key, lambda: shell.blogger_check(key), kind=soft),
               action_button(slot["disconnect"], "bg:disc:" + key, lambda: shell.blogger_disconnect(key), kind="ghost")]
    inner.addWidget(UI.chip_row(buttons))
    if slot["wait"]["visible"]:
        row = QHBoxLayout()
        row.setSpacing(8)
        wait = UI.label(slot["wait"]["text"], "body", wrap=True)
        wait.setAccessibleName(slot["wait"]["text"])
        shell.blogger_wait_label = wait                                           # 경과가 올 때마다 이 글자만 바꾼다
        row.addWidget(wait, 1)
        row.addWidget(action_button(slot["wait"]["cancel"], "bg:wait:" + key, shell.blogger_login_cancel, kind="secondary"))
        inner.addLayout(row)
    if slot["working"]:
        inner.addWidget(UI.label(slot["working"], "small", wrap=True))
    if slot["retry"]["visible"]:
        inner.addWidget(UI.chip_row([action_button(slot["retry"]["again"], "bg:retry:" + key, lambda: shell.blogger_disconnect(key)), action_button(slot["retry"]["local"], "bg:local:" + key, lambda: shell.blogger_disconnect_local(key), kind="secondary")]))
    return frame


def _switch_row(vm, shell, emphasize=True):
    """앱 토글(D-1176) 한 줄 — 지금 상태 글과 켜기·끄기 단추 하나. 확인창은 셸이 띄운다."""
    switch = vm["switch"]
    row = QHBoxLayout()
    row.setSpacing(8)
    row.addWidget(UI.label(switch["state_text"], "small", wrap=True), 1)
    row.addWidget(action_button(switch["button"], "bg:switch", shell.blogger_switch, kind=None if emphasize else "secondary"))
    return row


def blogger_section(vm, shell, emphasize=True):
    """연결 구역 위젯 — `vm` 은 `BloggerController.connection_view()` 의 값(`visible` 이 참일 때만 부른다). 맨 위 토글 줄은 꺼져 있어도 늘 있다. `emphasize` 가 거짓이면 이 구역의 주요 단추도 보조로 그린다(Track A P2-2)."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(K.SPACE["2"])
    box.setAccessibleName(vm["a11y"])
    column.addWidget(UI.label(vm["title"], "small"))
    column.addLayout(_switch_row(vm, shell, emphasize))
    if vm.get("notice"):
        column.addWidget(NoticeBar(vm["notice"]["level"], vm["notice"]["text"]))
    if vm["state"] == "off":
        return box
    shell.blogger_wait_label = None
    shell.blogger_state_wanted()                                                   # 한 번만 — 파일만 읽는다(접속 0)
    column.addWidget(UI.label(vm["desc"], "caption", wrap=True))
    if vm["state"] == "loading":
        column.addWidget(UI.Skeleton(2, vm["loading"]["a11y"]))
        note = UI.label(vm["loading"]["text"], "sub")
        note.setAlignment(Qt.AlignCenter)
        column.addWidget(note)
    elif vm["state"] == "error":
        column.addWidget(UI.label(vm["error"]["text"], "small", wrap=True))
    else:
        for slot in vm["slots"]:
            column.addWidget(_slot_box(slot, shell, emphasize))
        column.addWidget(UI.label(vm["pair_note"], "caption", wrap=True))
        column.addWidget(UI.label(vm["disc_note"], "caption", wrap=True))
    reload = vm["reload"]
    button = UI.Button("ghost", reload["text"], "refresh", size="sm", accessible=reload["a11y"], focus_key="bg:reload")
    button.setEnabled(bool(reload["enabled"]))
    button.clicked.connect(shell.blogger_reload_state)
    column.addWidget(button, 0, Qt.AlignLeft)
    return box


__all__ = ["action_button", "blogger_section"]
