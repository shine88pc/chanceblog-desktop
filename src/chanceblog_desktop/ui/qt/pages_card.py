"""설정의 'GitHub 저장소' 카드 안의 **연결 구역**(UI1C-PAGES B1, 결정 D-920) — 뷰모델(`ui/core/pages_view.py` 의 `PagesController.connection_view` 가 만든 딕셔너리)을 공통 부품(`components.py`)으로 조립하기만 한다.
올리기 스위치가 닫힌 판에서는 뷰모델이 None 이라 아무것도 그려지지 않는다(카드는 지금과 같다 — '이 버전은 글을 GitHub 에 올리지 않아요'). 눌림은 셸(`shell.pages_*`)로 넘기고 이 파일에는 서비스·파일·네트워크 호출이 없다.
글은 모두 일반 글(평문)로 그리고 폴더 위치는 컨트롤러가 가린 뒤 줄여 준 글이다. 색·글꼴·크기·간격은 토큰(`K`·스타일시트)에서만 온다.
"""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.text import T
from . import components as UI
from .blog_parts import NoticeBar

CLICKS = {"connect": "pages_connect_pick", "change": "pages_connect_pick", "access": "pages_access", "disconnect": "pages_disconnect", "retry": "pages_retry"}      # 단추 이름 → 셸의 눌림 처리 이름


def connection_section(shell, vm, emphasize=True):
    """연결 구역 한 장 — 제목·상태 글·(연결됨이면) 안내 두 줄과 단추·진행 줄·알림. 단추는 `vm["buttons"]` 순서대로(주요 단추는 하나).
    `emphasize` 가 거짓이면(설정 화면에 이미 주 단추 `새 연결 키 등록` 이 있을 때) 그 주요 단추도 보조로 그린다 — 한 화면에 주요 단추는 하나다(Track A P2-2)."""
    box = QWidget()
    box.setAccessibleName(T["pg_conn_loading_a11y"] if vm["state"] == "loading" else vm["a11y"])
    box.setProperty("pages_part", "connection:" + vm["state"])
    column = QVBoxLayout(box)
    column.setContentsMargins(0, K.SPACE["2"], 0, 0)
    column.setSpacing(K.SPACE["2"])
    column.addWidget(UI.label(vm["title"], "h3"))
    for index, line in enumerate(vm["lines"]):
        column.addWidget(UI.label(line, "body" if index == 0 else "small", wrap=True))
    if vm["access_note"]:
        column.addWidget(UI.label(vm["access_note"], "caption", wrap=True))
    if vm["working"]:
        column.addWidget(NoticeBar("info", vm["working"]))
    elif vm["notice"]:
        column.addWidget(NoticeBar(vm["notice"]["level"], vm["notice"]["text"]))
    row = QHBoxLayout()
    row.setSpacing(K.SPACE["2"])
    box.buttons = {}
    for item in vm["buttons"]:
        button = UI.Button("primary" if item["primary"] and emphasize else "secondary", item["text"], accessible=item["a11y"], focus_key=item["focus_key"])
        button.setEnabled(bool(item["enabled"]))
        handler = getattr(shell, CLICKS[item["name"]])
        button.clicked.connect(lambda _=False, call=handler: call())
        box.buttons[item["name"]] = button
        row.addWidget(button)
    row.addStretch(1)
    column.addLayout(row)
    return box


def add_pages_connection(inner, shell, emphasize=True):
    """'GitHub 저장소' 카드(`purpose_card`)에 연결 구역을 더한다 → 더한 위젯(닫힌 판·짝 컨트롤러가 없는 틀은 None — 아무것도 더하지 않는다)."""
    pages = getattr(getattr(shell, "state", None), "pages", None)
    vm = pages.connection_view() if pages is not None else None
    if vm is None:
        return None
    widget = connection_section(shell, vm, emphasize=emphasize)
    inner.addSpacing(4)
    inner.addWidget(widget)
    return widget
