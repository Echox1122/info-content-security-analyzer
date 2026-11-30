"""数据采集界面：网页批量抓取、单个网页抓取、本地文件导入。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from ui.page_home import page_header
from ui.widgets import LogPanel, Worker


class CollectPage(QWidget):
    changed = Signal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.worker: Worker | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        root.addWidget(page_header(
            "数据采集",
            "统一入口：网页链接抓取 / 列表页批量采集 / 本地文件（txt·csv·json）导入，自动标注来源与时间戳并去重",
        ))

        config_card = QFrame()
        config_card.setObjectName("Card")
        grid = QGridLayout(config_card)
        grid.setContentsMargins(18, 16, 18, 16)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)

        grid.addWidget(QLabel("采集方式"), 0, 0)
        self.mode = QComboBox()
        self.mode.addItems(["滚动新闻批量抓取（公开网页）", "单个网页抓取", "本地文件批量导入"])
        self.mode.setFixedWidth(300)
        self.mode.currentIndexChanged.connect(self._switch_mode)
        grid.addWidget(self.mode, 0, 1)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_news_options())
        self.stack.addWidget(self._build_url_options())
        self.stack.addWidget(self._build_file_options())
        grid.addWidget(self.stack, 1, 0, 1, 3)

        self.btn_start = QPushButton("开始采集")
        self.btn_start.setObjectName("Primary")
        self.btn_start.clicked.connect(self._start)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.status = QLabel("就绪")
        self.status.setObjectName("Hint")

        action = QHBoxLayout()
        action.setSpacing(12)
        action.addWidget(self.btn_start)
        action.addWidget(self.progress, 1)
        action.addWidget(self.status)
        grid.addLayout(action, 2, 0, 1, 3)

        root.addWidget(config_card)

        log_card = QFrame()
        log_card.setObjectName("Card")
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(18, 16, 18, 16)
        log_layout.setSpacing(8)
        head = QLabel("采集日志")
        head.setObjectName("SectionTitle")
        log_layout.addWidget(head)
        self.log = LogPanel()
        self.log.setMinimumHeight(240)
        log_layout.addWidget(self.log)
        root.addWidget(log_card, 1)

    # ------------------------------------------------------------ 选项面板
    def _build_news_options(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        lay.addWidget(QLabel("抓取页数"))
        self.pages = QSpinBox()
        self.pages.setRange(1, 20)
        self.pages.setValue(3)
        self.pages.setSuffix(" 页")
        lay.addWidget(self.pages)

        lay.addWidget(QLabel("条数上限"))
        self.limit = QSpinBox()
        self.limit.setRange(0, 3000)
        self.limit.setValue(0)
        self.limit.setSpecialValueText("不限")
        lay.addWidget(self.limit)

        self.fetch_body = QCheckBox("抓取正文（不勾选则只取标题，速度更快）")
        self.fetch_body.setChecked(True)
        lay.addWidget(self.fetch_body)
        lay.addStretch(1)
        return box

    def _build_url_options(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(QLabel("网页链接"))
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://www.chinanews.com.cn/…")
        lay.addWidget(self.url, 1)
        return box

    def _build_file_options(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(QLabel("文件路径"))
        self.file_path = QLineEdit()
        self.file_path.setPlaceholderText("选择 .txt / .csv / .json / .jsonl 文件")
        lay.addWidget(self.file_path, 1)
        btn = QPushButton("浏览…")
        btn.clicked.connect(self._browse)
        lay.addWidget(btn)
        return box

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择数据文件", str(Path.home()),
            "数据文件 (*.txt *.csv *.json *.jsonl);;所有文件 (*.*)")
        if path:
            self.file_path.setText(path)

    def _switch_mode(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.log.log(["切换到：滚动新闻批量抓取", "切换到：单个网页抓取",
                      "切换到：本地文件导入"][index])

    # ------------------------------------------------------------ 执行采集
    def _start(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        mode = self.mode.currentIndex()
        if mode == 1 and not self.url.text().strip():
            self.status.setText("请先填写网页链接")
            return
        if mode == 2 and not self.file_path.text().strip():
            self.status.setText("请先选择文件")
            return

        self.btn_start.setEnabled(False)
        self.progress.setValue(0)
        self.status.setText("采集中…")
        self.log.log(f"开始{self.mode.currentText()}")

        self.worker = Worker(self._job, mode)
        self.worker.progress.connect(self._on_progress)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _job(self, mode: int):
        report = self.worker.progress.emit

        def on_progress(done: int, total: int, msg: str) -> None:
            pct = int(done / total * 100) if total else 0
            report(pct, msg)

        if mode == 0:
            recs = self.ctx.collector.crawl_news(
                pages=self.pages.value(),
                limit=self.limit.value() or None,
                fetch_body=self.fetch_body.isChecked(),
                progress=on_progress,
            )
        elif mode == 1:
            rec = self.ctx.collector.crawl_url(self.url.text().strip())
            recs = [rec] if rec else []
        else:
            recs = self.ctx.collector.import_file(self.file_path.text().strip(),
                                                 progress=on_progress)

        if not recs:
            return 0, 0
        inserted = self.ctx.db.insert_records(recs)
        return len(recs), inserted

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(max(0, min(100, pct)))
        if msg:
            self.status.setText(msg)

    def _on_done(self, result) -> None:
        crawled, inserted = result
        self.progress.setValue(100)
        self.btn_start.setEnabled(True)
        self.log.log(f"采集完成：获取 {crawled} 条，去重后新增 {inserted} 条")
        self.status.setText(f"完成 · 新增 {inserted} 条")
        if inserted:
            self.changed.emit()

    def _on_failed(self, message: str) -> None:
        self.btn_start.setEnabled(True)
        self.status.setText("采集失败")
        self.log.log("采集失败：" + message.splitlines()[0])
        self.log.log(message)

    def refresh(self) -> None:
        pass
