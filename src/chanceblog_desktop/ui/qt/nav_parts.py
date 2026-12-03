"""공통 이동 규칙(NAV, 결정 D-1050)의 작은 화면 부품 — 글 검토 목록 위의 `이어서 보기` 한 줄. 다른 메뉴에 갔다 글 검토로 돌아오면 지난 글 상세를 저절로 되살리지 않고 목록부터 보이는데,
방금 보던 글이 있으면 목록 머리 바로 아래에 이 한 줄만 둔다. 마우스·Enter·Space 로 누르면 셸(`nav_resume_open`)이 그 글의 상세를 연다. 그리기만 하고 이동·쓰기 호출은 없다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout

from ..core import tokens as K
from . import components as UI
from . import theme

HEAD_ITEMS = 1                                                                      # 글 검토 목록 맨 위에서 이 한 줄보다 앞에 오는 것의 수 — 머리(제목·설명·단추) 하나


class ResumeRow(UI.Pressable):
    """`이어서 보기: 글 제목` 한 줄 — 누르는 칸(Enter·Space 도 된다)이고 제목이 길면 …로 줄인다(전체는 말풍선). 접근 이름은 `방금 보던 글 … 을 이어서 보기`."""

    def __init__(self, vm):
        super().__init__(vm["a11y"])
        self.setObjectName("row")                                                    # 홈 추천 줄과 같은 줄 모양(가리키면 바탕이 바뀌고 포커스를 받으면 2px 테두리)
        self.setProperty("bordered", True)
        self.setProperty("focus_key", vm["focus_key"])
        self.setMinimumHeight(K.SIZE["hit"])
        layout = QHBoxLayout(self)
        layout.setContentsMargins(K.SPACE["4"], K.SPACE["2"], K.SPACE["4"], K.SPACE["2"])
        layout.setSpacing(K.SPACE["3"])
        self.text = UI.ElidedLabel(vm["text"], "body")
        layout.addWidget(self.text, 1)
        layout.addWidget(theme.IconWidget("chevron_right", theme.colors()["text_secondary"], K.ICON["button"]), 0, Qt.AlignVCenter)


def add_resume_row(shell, page):
    """글 검토 화면(`page`)의 머리 바로 아래에 `이어서 보기` 한 줄을 끼운다 → 그 화면. 목록 모양이고 방금 보던 글이 목록에 있을 때만 끼우고(`AppState.resume_view` 가 정한다) 아니면 화면을 그대로 돌려준다.
    줄은 `page.posts_ui.resume` 에도 달아 둔다(시험과 포커스 복원이 찾는다)."""
    vm = shell.state.resume_view()
    ui = getattr(page, "posts_ui", None)
    if vm is None or ui is None:
        return page
    row = ResumeRow(vm)
    row.activated.connect(shell.nav_resume_open)
    page.layout().insertWidget(HEAD_ITEMS, row)
    ui.resume = row
    return page
