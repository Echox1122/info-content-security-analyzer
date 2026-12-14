"""导出对话框：先按类型筛选，再选择范围（全部 / 前 N 条 / ID 范围）。

分析页与数据库页共用。传入的 rows 顺序即“前 N 条”的顺序
（分析页按 ID 倒序，因此前 N 条即最新 N 条）。
"""

from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
                               QRadioButton, QSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from ui.record_filter import RecordFilterWidget

ALL = "all"
FIRST_N = "first_n"
ID_RANGE = "id_range"


class ExportRangeDialog(QDialog):
    """筛选 + 范围选择；selected_rows() 返回最终导出的记录。"""

    def __init__(self, rows: list[dict], parent=None,
                 window_title: str = "导出范围"):
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setMinimumWidth(560)
        self._all_rows = list(rows)
        self._base_rows = list(rows)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        tip = QLabel(f"当前共 {len(self._all_rows)} 条记录，可先按类型筛选，再选择导出范围：")
        tip.setObjectName("Hint")
        root.addWidget(tip)

        self.filter_box = RecordFilterWidget(self._all_rows, self)
        self.filter_box.changed.connect(self._on_filter_changed)
        root.addWidget(self.filter_box)

        self.rb_all = QRadioButton()
        self.rb_first = QRadioButton("前 N 条（按筛选后列表顺序）")
        self.rb_range = QRadioButton("按 ID 范围（包含起止 ID）")
        self.rb_all.setChecked(True)
        for radio in (self.rb_all, self.rb_first, self.rb_range):
            root.addWidget(radio)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_all_page())
        self.stack.addWidget(self._build_first_page())
        self.stack.addWidget(self._build_range_page())
        root.addWidget(self.stack)

        self.preview = QLabel()
        self.preview.setObjectName("Hint")
        root.addWidget(self.preview)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText("导出")
        self.buttons.button(QDialogButtonBox.Cancel).setText("取消")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        root.addWidget(self.buttons)

        self.rb_all.toggled.connect(lambda checked: checked and self._switch(ALL))
        self.rb_first.toggled.connect(lambda checked: checked and self._switch(FIRST_N))
        self.rb_range.toggled.connect(lambda checked: checked and self._switch(ID_RANGE))
        self.spin_n.valueChanged.connect(self._update_preview)
        self.spin_start.valueChanged.connect(self._ensure_order)
        self.spin_end.valueChanged.connect(self._ensure_order)

        self._sync_controls()
        self._update_preview()

    # ------------------------------------------------------------ 选项页
    def _build_all_page(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(24, 0, 0, 0)
        self.all_text = QLabel()
        self.all_text.setObjectName("Hint")
        lay.addWidget(self.all_text)
        return box

    def _build_first_page(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(24, 0, 0, 0)
        lay.addWidget(QLabel("导出条数 N："))
        self.spin_n = QSpinBox()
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
        lay.setContentsMargins(24, 0, 0, 0)
        lay.addWidget(QLabel("起始 ID："))
        self.spin_start = QSpinBox()
        lay.addWidget(self.spin_start)
        lay.addSpacing(16)
        lay.addWidget(QLabel("结束 ID："))
        self.spin_end = QSpinBox()
        lay.addWidget(self.spin_end)
        hint = QLabel("起止 ID 均包含在内。")
        hint.setObjectName("Hint")
        lay.addWidget(hint)
        lay.addStretch(1)
        return box

    # ------------------------------------------------------------ 刷新控件
    def _on_filter_changed(self) -> None:
        self._base_rows = self.filter_box.apply(self._all_rows)
        self._sync_controls()
        self._update_preview()

    def _sync_controls(self) -> None:
        """类型筛选改变后，同步范围控件的上限和可选 ID。"""
        n = len(self._base_rows)
        self.rb_all.setText(f"全部记录（{n} 条）")
        self.all_text.setText(f"将导出筛选后的全部 {n} 条记录。")

        self.spin_n.blockSignals(True)
        self.spin_n.setRange(0 if n == 0 else 1, max(1, n))
        if n:
            self.spin_n.setValue(min(max(1, self.spin_n.value()), n))
        else:
            self.spin_n.setValue(0)
        self.spin_n.blockSignals(False)

        ids = [int(r.get("id")) for r in self._base_rows
               if str(r.get("id", "")).isdigit()]
        lo, hi = (min(ids), max(ids)) if ids else (0, 0)
        for spin in (self.spin_start, self.spin_end):
            spin.blockSignals(True)
        self.spin_start.setRange(lo, hi)
        self.spin_end.setRange(lo, hi)
        self.spin_start.setValue(lo)
        self.spin_end.setValue(hi)
        for spin in (self.spin_start, self.spin_end):
            spin.blockSignals(False)

        self.buttons.button(QDialogButtonBox.Ok).setEnabled(n > 0)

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
        if not self._base_rows:
            self.preview.setText("没有符合当前筛选条件的记录，请调整筛选类型。")
            return
        total = len(self._base_rows)
        selected = len(self.selected_rows())
        self.preview.setText(f"筛选后 {total} 条 · 将导出 {selected} 条。")

    def mode(self) -> str:
        if self.rb_all.isChecked():
            return ALL
        if self.rb_first.isChecked():
            return FIRST_N
        return ID_RANGE

    def selected_rows(self) -> list[dict]:
        mode = self.mode()
        if mode == ALL:
            return list(self._base_rows)
        if mode == FIRST_N:
            return self._base_rows[:self.spin_n.value()]
        lo, hi = self.spin_start.value(), self.spin_end.value()
        return [r for r in self._base_rows
                if str(r.get("id", "")).isdigit() and lo <= int(r.get("id")) <= hi]


def choose_export_rows(rows: list[dict], parent=None,
                       window_title: str = "导出范围") -> list[dict] | None:
    """弹出筛选 + 范围选择；确认返回最终记录，取消返回 None。"""
    if not rows:
        return None
    dlg = ExportRangeDialog(rows, parent, window_title)
    if dlg.exec() == QDialog.Accepted:
        return dlg.selected_rows()
    return None
