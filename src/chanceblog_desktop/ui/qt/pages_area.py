"""글 검토 화면에 꽂히는 'GitHub 에 글 올리기'(Pages) 구역 — 글 상세의 **Pages 구역**(검토 카드 아래)과 글 목록 위의 **병합 기다리는 글 띠**(UI1C-PAGES B1, 결정 D-925·D-926·D-927·D-928).
뷰모델(`ui/core/pages_view.py` 의 `PagesController.area_view`·`band_view` 가 만든 딕셔너리)을 공통 부품(`components.py`)으로 조립하기만 한다 — 어떤 단추를 켤지·무슨 문장을 보일지는 모두 core 에 있다.
글 흐름 화면(`post_screen.py`)은 이 파일의 함수를 **호출 한 줄씩**만 부른다(`post*.py` 는 금지 낱말·서비스 가져오기 규칙에 걸리므로 그리는 코드는 모두 여기 둔다 — D-928).

비교 화면 주소와 공개 주소는 **글자**(`UI.label`)로 보이고 `주소 복사` 단추만 있다 — 이 파일에는 주소를 여는 코드가 없다(링크를 다루는 파일은 열기 호출을 같이 갖지 않는다). 글은 모두 일반 글(평문)이다.
눌림은 셸(`shell.pages_*`)로 넘기고 이 파일에는 서비스·파일·네트워크 호출이 없다. 색·글꼴·크기·간격은 토큰(`K`·스타일시트)에서만 온다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from ..core.posts import PAGES
from . import components as UI
from .blog_parts import NoticeBar

CLICKS = {"publish": "pages_publish", "details": "pages_details", "merge_check": "pages_merge_check", "abandon": "pages_abandon", "deploy": "pages_deploy", "legacy": "pages_legacy", "settings": "pages_go_settings",
          "stop": "pages_stop"}                                                      # 단추 이름 → 셸의 눌림 처리 이름


def _copy_button(shell, item):
    button = UI.Button("secondary", item["text"], "copy", size="sm", accessible=item["a11y"], focus_key=item["focus_key"])
    button.setEnabled(bool(item["enabled"]))
    button.clicked.connect(lambda _=False, kind=item["kind"]: shell.pages_copy(kind))
    return button


def _result_card(shell, result):
    """올린 직후 결과 카드 — 고정 글·다음 순서 넷·가지 이름과 비교 주소(글자)·`주소 복사` 단추."""
    frame, inner = UI.Card((K.SPACE["4"], K.SPACE["3"], K.SPACE["4"], K.SPACE["3"]), kind="plain")
    inner.setSpacing(K.SPACE["2"])
    frame.setProperty("pages_part", "result")
    inner.addWidget(UI.label(result["title"], "h3"))
    inner.addWidget(UI.label(result["text"], "body", wrap=True))
    for index, step in enumerate(result["steps"], 1):
        inner.addWidget(UI.label(f"{index}. {step}", "small", wrap=True))
    for line in result["lines"]:
        inner.addWidget(UI.label(line, "caption", wrap=True))
    frame.copy_button = _copy_button(shell, result["copy"])
    inner.addWidget(frame.copy_button, 0, Qt.AlignLeft)
    return frame


def _details_block(shell, details):
    """`자세히 보기` 를 누른 뒤 — 가지 이름·올린 시각·비교 주소(글자)와 `주소 복사`."""
    box = QWidget()
    box.setProperty("pages_part", "details")
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(K.SPACE["2"])
    for line in details["lines"]:
        column.addWidget(UI.label(line, "caption", wrap=True))
    box.copy_button = _copy_button(shell, details["copy"])
    column.addWidget(box.copy_button, 0, Qt.AlignLeft)
    return box


def pages_section(shell, vm):
    """Pages 구역 한 장 — 제목·상태 글·고정 안내·단추(주요 단추는 하나)·진행 줄·알림·결과 카드. 꺼진 판은 한 줄 안내뿐이다(단추가 없다)."""
    frame, inner = UI.Card((K.SPACE["6"], K.SPACE["5"], K.SPACE["6"], K.SPACE["5"]))
    inner.setSpacing(K.SPACE["3"])
    frame.setAccessibleName(vm["a11y"])
    frame.setProperty("pages_part", "area:" + vm["status"])
    frame.buttons, frame.copies = {}, {}
    inner.addWidget(UI.label(vm["title"], "h2"))
    for index, line in enumerate(vm["lines"]):
        inner.addWidget(UI.label(line, "small" if index == 0 else "caption", wrap=True))
    if vm["working"]:
        inner.addWidget(NoticeBar("info", vm["working"]))
    if vm["deploy"] is not None:
        inner.addWidget(NoticeBar("info", vm["deploy"]["text"]))
    if vm["notice"]:
        inner.addWidget(NoticeBar(vm["notice"]["level"], vm["notice"]["text"]))
    row = QHBoxLayout()
    row.setSpacing(K.SPACE["2"])
    for item in vm["buttons"]:
        button = UI.Button("primary" if item["primary"] and item["enabled"] else "secondary", item["text"], accessible=item["a11y"], focus_key=item["focus_key"])
        button.setEnabled(bool(item["enabled"]))
        button.clicked.connect(lambda _=False, call=getattr(shell, CLICKS[item["name"]]): call())
        if item.get("why"):
            button.setAccessibleDescription(item["why"])
            UI.with_tooltip(button, item["why"])
        frame.buttons[item["name"]] = button
        row.addWidget(button)
    if vm["deploy"] is not None:
        stop = vm["deploy"]["stop"]
        button = UI.Button("secondary", stop["text"], accessible=stop["a11y"], focus_key=stop["focus_key"])
        button.setEnabled(bool(stop["enabled"]))
        button.clicked.connect(lambda _=False: shell.pages_stop())
        frame.buttons["stop"] = button
        row.addWidget(button)
    row.addStretch(1)
    if frame.buttons:
        inner.addLayout(row)
    for item in vm["buttons"]:
        if item.get("why") and not item["enabled"]:
            inner.addWidget(UI.label(item["why"], "caption", wrap=True))
            break
    for note in vm["notes"]:
        inner.addWidget(UI.label(note, "caption", wrap=True))
    if vm["details"] is not None:
        frame.details = _details_block(shell, vm["details"])
        frame.copies["link"] = frame.details.copy_button
        inner.addWidget(frame.details)
    if vm["result"] is not None:
        frame.result = _result_card(shell, vm["result"])
        frame.copies["link"] = frame.result.copy_button
        inner.addWidget(frame.result)
    if vm["published"] is not None:
        frame.copies["url"] = _copy_button(shell, vm["published"]["copy"])
        inner.addWidget(frame.copies["url"], 0, Qt.AlignLeft)
    return frame


def band_section(shell, vm):
    """병합 기다리는 글 띠 — 제목·상태·`열기` 만 있는 최대 세 줄(가지 이름·올린 시각·링크는 싣지 않는다). 닫힌 판은 한 줄 안내뿐이다."""
    frame, inner = UI.Card((K.SPACE["5"], K.SPACE["4"], K.SPACE["5"], K.SPACE["4"]), kind="plain")
    inner.setSpacing(K.SPACE["2"])
    frame.setAccessibleName(vm["a11y"])
    frame.setProperty("pages_part", "band")
    frame.opens = {}
    inner.addWidget(UI.label(vm["title"], "h3", wrap=True))
    for row in vm["rows"]:
        line = QHBoxLayout()
        line.setSpacing(K.SPACE["2"])
        line.addWidget(UI.label(row["text"], "body", wrap=True), 1)
        button = UI.Button("ghost", row["open"]["text"], size="sm", accessible=row["open"]["a11y"], focus_key=row["open"]["focus_key"])
        button.clicked.connect(lambda _=False, project_id=row["id"]: shell.post_open(project_id))
        frame.opens[row["id"]] = button
        line.addWidget(button)
        inner.addLayout(line)
    if vm["full"]:
        inner.addWidget(UI.label(vm["full"], "caption", wrap=True))
    return frame


def add_pages_area(shell, outer):
    """글 상세의 검토 카드 아래에 Pages 구역을 더한다 — Pages 칩을 골랐고 구역이 있는 상태일 때만 → 더한 위젯(없으면 None). `post_screen.py` 가 부르는 **한 줄**이다."""
    posts, pages = shell.state.posts, getattr(shell.state, "pages", None)
    if pages is None or posts.detail is None or posts.platform != PAGES:
        return None
    vm = pages.area_view(posts.detail, posts.data.rows if posts.data is not None else ())
    if vm is None:
        return None
    widget = pages_section(shell, vm)
    outer.addWidget(widget)
    return widget


def add_pages_band(shell, outer):
    """글 목록 위에 병합 기다리는 글 띠를 더한다 — 병합 기다리는 글이 있을 때만 → 더한 위젯(없으면 None). `post_screen.py` 가 부르는 **한 줄**이다."""
    posts, pages = shell.state.posts, getattr(shell.state, "pages", None)
    if pages is None or posts.data is None:
        return None
    vm = pages.band_view(posts.data.rows)
    if vm is None:
        return None
    widget = band_section(shell, vm)
    outer.addWidget(widget)
    return widget
