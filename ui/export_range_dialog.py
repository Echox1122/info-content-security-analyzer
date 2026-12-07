"""导出范围选择对话框：全部 / 前 N 条 / ID 范围（含起止）。

分析页与数据库页共用。传入的 rows 顺序即"前 N 条"的顺序
（分析页按 ID 倒序，因此前 N 条即最新 N 条）。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
                               QRadioButton, QSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

ALL = "all"
FIRST_N = "first_n"
ID_RANGE = "id_range"


class ExportRangeDialog(QDialog):
    """选择导出范围，selected_rows() 返回筛选后的记录。"""

    def __init__(self, rows: list[dict], parent=None, window_title: str = "导出范围"):
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setMinimumWidth(420)
        self._rows = list(rows)

        ids = [int(r.get("id")) for r in self._rows if str(r.get("id", "")).isdigit()]
        self._min_id = min(ids) if ids else 1
        self._max_id = max(ids) if ids else 1

        root = QVBoxLayout(self)
        root.setSpacing(12)
        tip = QLabel(f"当前共 {len(self._rows)} 条记录，请选择需要导出的范围：")
        tip.setObjectName("Hint")
        root.addWidget(tip)

        self.rb_all = QRadioButton(f"全部记录（{len(self._rows)} 条）")
        self.rb_first = QRadioButton("前 N 条（按当前列表顺序）")
        self.rb_range = QRadioButton("按 ID 范围（包含起止 ID）")
        self.rb_all.setChecked(True)
        root.addWidget(self.rb_all)
        root.addWidget(self.rb_first)
        root.addWidget(self.rb_range)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_all_page())
        self.stack.addWidget(self._build_first_page())
        self.stack.addWidget(self._build_range_page())
        root.addWidget(self.stack)

        self.preview = QLabel()
        self.preview.setObjectName("Hint")
        root.addWidget(self.preview)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self.rb_all.toggled.connect(lambda checked: checked and self._switch(ALL))
        self.rb_first.toggled.connect(lambda checked: checked and self._switch(FIRST_N))
        self.rb_range.toggled.connect(lambda checked: checked and self._switch(ID_RANGE))
        self.spin_n.valueChanged.connect(self._update_preview)
        self.spin_start.valueChanged.connect(self._ensure_order)
        self.spin_end.valueChanged.connect(self._ensure_order)
        self._update_preview()

    # ------------------------------------------------------------ 选项页
    def _build_all_page(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        text = QLabel(f"将导出全部 {len(self._rows)} 条记录。")
        text.setObjectName("Hint")
        lay.addWidget(text)
        return box

    def _build_first_page(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.addWidget(QLabel("导出条数 N："))
        self.spin_n = QSpinBox()
        self.spin_n.setRange(1, max(1, len(self._rows)))
        self.spin_n.setValue(min(100, len(self._rows)))
        self.spin_n.setSuffix(" 条")
        lay.addWidget(self.spin_n)
        lay.addStretch(1)
        hint = QLabel("分析页列表按 ID 倒序，前 N 条即最新 N 条。")
        hint.setObjectName("Hint")
        lay.addWidget(hint)
        return box

    def _build_range_page(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.addWidget(QLabel("起始 ID："))
        self.spin_start = QSpinBox()
        self.spin_start.setRange(self._min_id, self._max_id)
        self.spin_start.setValue(self._min_id)
        lay.addWidget(self.spin_start)
        lay.addSpacing(16)
        lay.addWidget(QLabel("结束 ID："))
        self.spin_end = QSpinBox()
        self.spin_end.setRange(self._min_id, self._max_id)
        self.spin_end.setValue(self._max_id)
        lay.addWidget(self.spin_end)
        layout_hint = QLabel("起止 ID 均包含在内。")
        layout_hint.setObjectName("Hint")
        lay.addWidget(layout_hint)
        lay.addStretch(1)
        return box

    # ------------------------------------------------------------ 逻辑
    def _switch(self, mode: str) -> None:
        self._mode = mode
        self.stack.setCurrentIndex({ALL: 0, FIRST_N: 1, ID_RANGE: 2}[mode])
        self._update_preview()

    def _ensure_order(self) -> None:
        """保证 start <= end：调整另一个输入框，不让用户输错。"""
        if self.spin_start.value() > self.spin_end.value():
            sender = self.sender()
            if sender is self.spin_start:
                self.spin_end.setValue(self.spin_start.value())
            else:
                self.spin_start.setValue(self.spin_end.value())

    def _update_preview(self) -> None:
        n = len(self.selected_rows())
        self.preview.setText(f"将导出 {n} 条记录。")

    def mode(self) -> str:
        if self.rb_all.isChecked():
            return ALL
        if self.rb_first.isChecked():
            return FIRST_N
        return ID_RANGE

    def selected_rows(self) -> list[dict]:
        mode = self.mode()
        if mode == ALL:
            return list(self._rows)
        if mode == FIRST_N:
            return self._rows[:self.spin_n.value()]
        lo, hi = self.spin_start.value(), self.spin_end.value()
        return [r for r in self._rows
                if str(r.get("id", "")).isdigit() and lo <= int(r.get("id")) <= hi]


def choose_export_rows(rows: list[dict], parent=None,
                       window_title: str = "导出范围") -> list[dict] | None:
    """弹出范围选择；确认返回筛选后记录，取消返回 None。"""
    if not rows:
        return None
    dlg = ExportRangeDialog(rows, parent, window_title)
    if dlg.exec() == QDialog.Accepted:
        return dlg.selected_rows()
    return None
