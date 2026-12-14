"""主窗口：左侧导航 + 五个功能页面。"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from config.settings import APP_NAME, APP_VERSION
from ui.page_analyze import AnalyzePage
from ui.page_collect import CollectPage
from ui.page_database import DatabasePage
from ui.page_home import HomePage
from ui.page_process import ProcessPage

NAV_ITEMS = [
    ("系统概览", "总览与流程"),
    ("数据采集", "网页 / 文件"),
    ("文本预处理", "清洗 / 分词"),
    ("分析与可视化", "规则 / 图表"),
    ("数据库管理", "连接 / 查询"),
]


class MainWindow(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setObjectName("Root")
        self.resize(1280, 820)
        self.setMinimumSize(1120, 720)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(196)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 20, 14, 16)
        side.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        mark = QLabel("观")
        mark.setObjectName("BrandMark")
        mark.setFixedSize(36, 36)
        mark.setAlignment(Qt.AlignCenter)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(2)
        brand = QLabel("观澜")
        brand.setObjectName("Brand")
        brand_sub = QLabel("内容安全分析工作台")
        brand_sub.setObjectName("BrandSub")
        brand_col.addWidget(brand)
        brand_col.addWidget(brand_sub)
        brand_row.addWidget(mark)
        brand_row.addLayout(brand_col)
        side.addLayout(brand_row)
        side.addSpacing(18)

        group_label = QLabel("功能导航")
        group_label.setObjectName("NavGroup")
        side.addWidget(group_label)
        side.addSpacing(4)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: list[QPushButton] = []
        for i, (name, hint) in enumerate(NAV_ITEMS):
            btn = QPushButton(name)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumHeight(44)
            btn.setToolTip(hint)
            self.group.addButton(btn, i)
            side.addWidget(btn)
            self.buttons.append(btn)
            btn.clicked.connect(lambda _=False, idx=i: self.switch(idx))
        self.buttons[0].setChecked(True)

        side.addStretch(1)
        footer = QLabel("公开新闻页 + 测试样本\n仅用于课程教学演示")
        footer.setObjectName("SidebarFooter")
        footer.setWordWrap(True)
        side.addWidget(footer)

        root.addWidget(sidebar)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        self.home = HomePage(ctx)
        self.collect = CollectPage(ctx)
        self.process = ProcessPage(ctx)
        self.analyze = AnalyzePage(ctx)
        self.database = DatabasePage(ctx)
        for page in (self.home, self.collect, self.process, self.analyze, self.database):
            self.stack.addWidget(page)

        for page in (self.home, self.collect, self.analyze, self.database):
            page.changed.connect(self.refresh_all)

        self.switch(0)

    def switch(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if 0 <= index < len(self.buttons):
            self.buttons[index].setChecked(True)
        page = self.stack.currentWidget()
        if hasattr(page, "refresh"):
            page.refresh()

    def refresh_all(self) -> None:
        self.home.refresh()
        self.process.refresh()
        self.analyze.refresh()
        self.database.refresh()

    def sizeHint(self) -> QSize:
        return QSize(1280, 820)
