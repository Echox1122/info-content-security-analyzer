"""按条件清理数据对话框：与导出对话框共用同一套筛选组件。"""

from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QLabel,
                               QMessageBox, QVBoxLayout)

from ui.record_filter import RecordFilterWidget


class ClearDataDialog(QDialog):
    """选择清理条件，二次确认后返回待删除记录。"""

    def __init__(self, rows: list[dict], parent=None, auto_backup: bool = True):
        super().__init__(parent)
        self.setWindowTitle("清理数据集")
        self.setMinimumWidth(560)
        self._all_rows = list(rows)
        self._auto_backup = auto_backup

        root = QVBoxLayout(self)
        root.setSpacing(10)

        tip = QLabel(f"当前共 {len(self._all_rows)} 条记录，请选择需要清理的类型：")
        tip.setObjectName("Hint")
        root.addWidget(tip)

        self.filter_box = RecordFilterWidget(self._all_rows, self)
        self.filter_box.changed.connect(self._update_count)
        root.addWidget(self.filter_box)

        self.count_label = QLabel()
        self.count_label.setObjectName("Warning")
        root.addWidget(self.count_label)

        warning = QLabel(
            "此操作会从数据库永久删除符合条件的记录。"
            + ("删除前会自动备份 SQLite 数据库文件。"
               if auto_backup else "当前数据库不会自动备份，请先自行备份。")
        )
        warning.setObjectName("Warning")
        warning.setWordWrap(True)
        root.addWidget(warning)

        self.confirm = QCheckBox("我已核对筛选条件，确认删除这些记录")
        root.addWidget(self.confirm)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = self.buttons.button(QDialogButtonBox.Ok)
        self.ok.setText("确认删除")
        self.ok.setObjectName("Danger")
        self.buttons.button(QDialogButtonBox.Cancel).setText("取消")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        root.addWidget(self.buttons)

        self.confirm.stateChanged.connect(self._update_count)
        self._update_count()

    def selected_rows(self) -> list[dict]:
        return self.filter_box.apply(self._all_rows)

    def _update_count(self) -> None:
        selected = self.selected_rows()
        self.count_label.setText(
            f"符合条件的记录：{len(selected)} 条（筛选：{self.filter_box.summary()}）"
        )
        self.ok.setEnabled(bool(selected) and self.confirm.isChecked())

    def accept(self) -> None:
        selected = self.selected_rows()
        if not selected:
            QMessageBox.information(self, "没有可清理记录", "请调整筛选类型后再试。")
            return
        if not self.confirm.isChecked():
            QMessageBox.warning(self, "请确认", "请先勾选确认框。")
            return
        detail = (f"将永久删除 {len(selected)} 条记录。\n"
                  f"筛选条件：{self.filter_box.summary()}\n")
        if self._auto_backup:
            detail += "删除前会自动备份 SQLite 数据库。\n"
        else:
            detail += "当前数据库不会自动备份，请确认已自行备份！\n"
        answer = QMessageBox.warning(
            self, "最终确认", detail + "\n确定继续吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        super().accept()


def choose_clear_rows(rows: list[dict], parent=None,
                      auto_backup: bool = True) -> list[dict] | None:
    """弹出条件清理对话框；确认返回待删除记录，取消返回 None。"""
    if not rows:
        return None
    dlg = ClearDataDialog(rows, parent, auto_backup)
    if dlg.exec() == QDialog.Accepted:
        return dlg.selected_rows()
    return None
