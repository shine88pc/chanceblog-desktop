"""블로그 관리 Blogger 폼 안 '내 블로그 가져오기' 상자(INPUTS-2 B, 운영자 확인 073 ①, 결정 D-1129)의 화면 부품 — 뷰모델(`ui/core/blog_import.py` 의 `view`)을 공통 부품으로 조립하기만 한다.
상자: 제목·설명 → (로그인한 슬롯에서만) 단추 → 결과·이유 한 줄 → 블로그 칩들. 로그인 전·키 보관소 문제에는 단추가 없고 이유 한 줄뿐이다(가짜 단추를 만들지 않는다).
눌림은 신호(`started`·`picked`)로만 알린다 — 읽기·칸 채우기는 셸과 컨트롤러가 하고 저장은 하지 않는다(이 파일에는 서비스·파일·네트워크 호출이 없다).
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core import tokens as K
from . import components as UI
from .blog_parts import NoticeBar


class ImportBox(QWidget):
    started = Signal()                                                                      # 단추를 눌렀다 — 구글에 읽기 하나를 시작한다
    picked = Signal(int)                                                                    # 칩 하나를 골랐다(목록의 순서)

    def __init__(self, vm):
        super().__init__()
        self.slot, self.mode = vm["slot"], vm["mode"]
        self.button, self.note, self.chips = None, None, []
        self.setAccessibleName(vm["a11y"])
        column = QVBoxLayout(self)
        column.setContentsMargins(0, K.SPACE["1"], 0, K.SPACE["1"])
        column.setSpacing(K.SPACE["2"])
        column.addWidget(UI.label(vm["title"], "small"))
        if vm["desc"]:
            column.addWidget(UI.label(vm["desc"], "caption", wrap=True))
        spec = vm["button"]
        if spec is not None:                                                                # 로그인 전·보관소 문제에는 단추가 없다
            self.button = UI.Button("secondary", spec["text"], size="sm", accessible=spec["a11y"], focus_key="blogs:import")
            self.button.setEnabled(bool(spec["enabled"]))
            if spec["why"]:
                UI.with_tooltip(self.button, spec["why"])
            self.button.clicked.connect(lambda _=False: self.started.emit())
            row = QHBoxLayout()
            row.addWidget(self.button, 0, Qt.AlignLeft)
            row.addStretch(1)
            column.addLayout(row)
        line = vm["line"]
        if line is not None:                                                                # 결과(고른 뒤·실패)는 아이콘이 있는 줄, 나머지는 작은 안내 글
            self.note = NoticeBar(line["tone"], line["text"]) if line["tone"] in ("ok", "error") else UI.label(line["text"], "caption", wrap=True)
            column.addWidget(self.note)
        if vm["chips"]:
            for item in vm["chips"]:
                chip = UI.FilterChip(item["text"], None, item["chosen"], focus_key=f"blogs:import:chip:{item['index']}", full=item["full"] or None)
                chip.setAccessibleName(item["a11y"])
                chip.clicked.connect(lambda _=False, chip=chip, chosen=bool(item["chosen"]), index=item["index"]: self._pick(chip, chosen, index))
                self.chips.append(chip)
            row_box = UI.chip_row(self.chips)
            row_box.setAccessibleName(vm["chips_a11y"])
            column.addWidget(row_box)

    def _pick(self, chip, chosen, index):
        """눌러도 칩의 '고름' 표시는 뷰모델의 것으로 두고(눌러서 저절로 켜지거나 꺼지지 않게) 신호만 보낸다 — 셸이 칸을 채운 뒤 상자를 다시 짜면 새 표시가 그려진다."""
        chip.setChecked(chosen)
        self.picked.emit(index)


__all__ = ["ImportBox"]
