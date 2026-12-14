"""通用界面组件：后台线程、统计卡片、表格、日志与图表容器。"""

from __future__ import annotations

import time

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QPlainTextEdit, QPushButton,
                               QSizePolicy, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

LEVEL_COLORS = {
    "高": ("#FDECEC", "#9B2C2C"),
    "中": ("#FFF4E5", "#8A4B08"),
    "低": ("#E8F1FF", "#1D4ED8"),
    "无": ("#E8F6EF", "#166534"),
}


class Worker(QThread):
    """把耗时函数放到子线程执行，避免界面卡死。"""

    done = Signal(object)
    failed = Signal(str)
    progress = Signal(int, str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs

    def run(self) -> None:  # noqa: D401
        try:
            self.done.emit(self.fn(*self.args, **self.kwargs))
        except Exception as exc:  # noqa: BLE001
            import traceback

            self.failed.emit(f"{exc}\n\n{traceback.format_exc()}")


class StatCard(QFrame):
    def __init__(self, title: str, value: str = "0", color: str = "#185FA5",
                 parent=None, action_text: str | None = None):
        super().__init__(parent)
        self.setObjectName("StatCard")
        self.setMinimumHeight(88)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("StatTitle")
        header.addWidget(self.title_label)
        header.addStretch(1)
        self.action_button: QPushButton | None = None
        if action_text:
            self.action_button = QPushButton(action_text)
            self.action_button.setObjectName("MiniButton")
            self.action_button.setCursor(Qt.PointingHandCursor)
            header.addWidget(self.action_button)
        layout.addLayout(header)

        self.value_label = QLabel(value)
        self.value_label.setObjectName("StatValue")
        self.value_label.setStyleSheet(
            f"font-size: 28px; font-weight: 500; color: {color};"
        )
        self.sub_label = QLabel("")
        self.sub_label.setObjectName("Hint")
        layout.addWidget(self.value_label)
        layout.addWidget(self.sub_label)
        layout.addStretch(1)

    def set_value(self, value: str, sub: str = "") -> None:
        self.value_label.setText(str(value))
        self.sub_label.setText(sub)


class LogPanel(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(2000)
        self.setStyleSheet(
            "font-family: Consolas, 'Microsoft YaHei'; font-size: 12px;"
        )

    def log(self, message: str) -> None:
        self.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {message}")


class ChartBox(QWidget):
    """承载一个 matplotlib Figure，刷新时整体替换画布。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 8, 8, 8)
        self._canvas: FigureCanvasQTAgg | None = None

    def set_figure(self, fig: Figure) -> None:
        if self._canvas is not None:
            self._layout.removeWidget(self._canvas)
            self._canvas.setParent(None)
            self._canvas.deleteLater()
            self._canvas = None
        canvas = FigureCanvasQTAgg(fig)
        canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._layout.addWidget(canvas)
        canvas.draw()
        self._canvas = canvas

    def figure(self) -> Figure | None:
        return self._canvas.figure if self._canvas else None


def make_table(headers: list[str], widths: list[int] | None = None,
               stretch_col: int = 1) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setShowGrid(False)
    table.setAlternatingRowColors(True)
    table.setWordWrap(False)
    table.horizontalHeader().setHighlightSections(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    table.horizontalHeader().setStretchLastSection(False)
    table.verticalHeader().setDefaultSectionSize(36)
    if widths:
        for i, w in enumerate(widths):
            table.setColumnWidth(i, w)
    if 0 <= stretch_col < len(headers):
        table.horizontalHeader().setSectionResizeMode(stretch_col, QHeaderView.Stretch)
    return table


def fill_table(table: QTableWidget, rows: list[dict], columns: list[tuple[str, str]],
               badge_key: str | None = None) -> None:
    """columns: [(表头, 字段名), ...]"""
    table.setRowCount(0)
    table.setColumnCount(len(columns))
    table.setHorizontalHeaderLabels([h for h, _ in columns])
    for row in rows:
        r = table.rowCount()
        table.insertRow(r)
        for c, (_, key) in enumerate(columns):
            value = row.get(key, "")
            if value is None:
                value = ""
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            if badge_key and key == badge_key:
                bg, fg = LEVEL_COLORS.get(str(value), ("#F1F4F8", "#334155"))
                item.setBackground(QColor(bg))
                item.setForeground(QColor(fg))
                item.setTextAlignment(Qt.AlignCenter)
            table.setItem(r, c, item)


def hline() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    line.setStyleSheet("color: #DDE5F0; background: #DDE5F0; max-height: 1px;")
    return line
