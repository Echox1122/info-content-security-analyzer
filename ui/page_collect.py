"""数据采集界面：滚动新闻批量、单网页（多链接）、通用列表页批量、本地文件导入。"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QProgressBar, QPushButton,
                               QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from ui.page_home import page_header
from ui.widgets import LogPanel, Worker

# 采集方式索引（与 QComboBox / QStackedWidget 顺序一致）
MODE_NEWS, MODE_URL, MODE_FILE, MODE_LIST = range(4)
MODE_LABELS = ["滚动新闻批量抓取（公开网页）", "单个网页抓取",
               "本地文件批量导入", "通用列表页批量（实验）"]

# 常用来源预设：一键切模式并填好地址。只收录"静态页面可取到文章链接"的站点，
# 微博热搜会跳转 Sina Visitor System（需登录），故意不放进来，避免采一堆空壳。
PRESETS = [
    ("中国新闻网 · 滚动新闻（按页批量）", {"mode": MODE_NEWS, "pages": 5}),
    ("中国新闻网 · 滚动列表（通用模式）",
     {"mode": MODE_LIST, "url": "https://www.chinanews.com.cn/scroll-news/news1.html",
      "limit": 10}),
    ("新华网 · 时政列表", {"mode": MODE_LIST, "url": "https://www.news.cn/politics/",
                     "limit": 10}),
    ("央视网 · 新闻频道", {"mode": MODE_LIST, "url": "https://news.cctv.com/", "limit": 3}),
    ("澎湃新闻 · 要闻", {"mode": MODE_LIST, "url": "https://www.thepaper.cn/", "limit": 8}),
]


class CollectPage(QWidget):
    changed = Signal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.worker: Worker | None = None
        self._attempted = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        root.addWidget(page_header(
            "数据采集",
            "统一入口：滚动新闻批量 / 单网页 / 通用列表页批量 / 本地文件（txt·csv·json）导入，"
            "自动标注来源与时间戳并去重",
        ))

        config_card = QFrame()
        config_card.setObjectName("Card")
        grid = QGridLayout(config_card)
        grid.setContentsMargins(18, 16, 18, 16)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)

        top = QWidget()
        top_lay = QHBoxLayout(top)
        top_lay.setContentsMargins(0, 0, 0, 0)
        top_lay.setSpacing(12)
        top_lay.addWidget(QLabel("采集方式"))
        self.mode = QComboBox()
        self.mode.addItems(MODE_LABELS)
        self.mode.setFixedWidth(268)
        self.mode.currentIndexChanged.connect(self._switch_mode)
        top_lay.addWidget(self.mode)
        top_lay.addSpacing(6)
        top_lay.addWidget(QLabel("常用来源"))
        self.preset = QComboBox()
        self.preset.setMinimumWidth(330)
        self.preset.addItem("自定义（不改动参数）", None)
        for name, cfg in PRESETS:
            self.preset.addItem(name, cfg)
        self.preset.setToolTip("选择后自动切换采集方式并填好地址；"
                               "微博/抖音需登录或脚本渲染，无法直采，见来源说明")
        self.preset.currentIndexChanged.connect(self._apply_preset)
        top_lay.addWidget(self.preset)
        top_lay.addStretch(1)
        grid.addWidget(top, 0, 0, 1, 3)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_news_options())
        self.stack.addWidget(self._build_url_options())
        self.stack.addWidget(self._build_file_options())
        self.stack.addWidget(self._build_generic_options())
        grid.addWidget(self.stack, 1, 0, 1, 3)

        source_card = QFrame()
        source_card.setObjectName("Card")
        source_layout = QVBoxLayout(source_card)
        source_layout.setContentsMargins(14, 10, 14, 10)
        source_layout.setSpacing(4)
        source_title = QLabel("数据来源说明")
        source_title.setObjectName("SectionTitle")
        source_layout.addWidget(source_title)
        self.source_info = QLabel()
        self.source_info.setObjectName("Hint")
        self.source_info.setWordWrap(True)
        self.source_info.setTextFormat(Qt.RichText)
        source_layout.addWidget(self.source_info)
        grid.addWidget(source_card, 2, 0, 1, 3)
        self._update_source_info()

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
        grid.addLayout(action, 3, 0, 1, 3)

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
        self.pages.setMinimumWidth(92)
        lay.addWidget(self.pages)

        lay.addWidget(QLabel("条数上限"))
        self.limit = QSpinBox()
        self.limit.setRange(0, 3000)
        self.limit.setValue(0)
        self.limit.setSpecialValueText("不限")
        self.limit.setMinimumWidth(110)
        lay.addWidget(self.limit)

        self.fetch_body = QCheckBox("抓取正文（不勾选则只取标题，速度更快）")
        self.fetch_body.setChecked(True)
        lay.addWidget(self.fetch_body)
        lay.addStretch(1)
        return box

    def _build_url_options(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(10)
        link_label = QLabel("网页链接")
        link_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        row.addWidget(link_label)
        self.url = QPlainTextEdit()
        self.url.setPlaceholderText(
            "https://www.chinanews.com.cn/…（单篇正文页）\n"
            "支持每行粘贴一个链接，一次最多 20 篇；以 # 开头的行视为注释"
        )
        self.url.setFixedHeight(62)
        self.url.textChanged.connect(self._update_source_info)
        row.addWidget(self.url, 1)
        lay.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(10)
        row2.addWidget(QLabel("条数上限"))
        self.url_limit = QSpinBox()
        self.url_limit.setRange(0, 3000)
        self.url_limit.setValue(0)
        self.url_limit.setSpecialValueText("不限")
        self.url_limit.setMinimumWidth(110)
        self.url_limit.setToolTip("本次最多采集多少个链接，0 表示不限（不超过解析到的链接总数）")
        self.url_limit.valueChanged.connect(self._update_source_info)
        row2.addWidget(self.url_limit)
        self.url_hint = QLabel("已识别 0 个链接")
        self.url_hint.setObjectName("Hint")
        row2.addWidget(self.url_hint)
        row2.addStretch(1)
        lay.addLayout(row2)
        return box

    def _build_file_options(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(QLabel("文件路径"))
        self.file_path = QLineEdit()
        self.file_path.setPlaceholderText("选择 .txt / .csv / .json / .jsonl 文件")
        self.file_path.textChanged.connect(self._update_source_info)
        lay.addWidget(self.file_path, 1)
        btn = QPushButton("浏览…")
        btn.clicked.connect(self._browse)
        lay.addWidget(btn)
        return box

    def _urls(self) -> list[str]:
        """解析链接框：每行一个，只保留 http(s)，去重并保持输入顺序。"""
        seen: set[str] = set()
        out: list[str] = []
        for line in self.url.toPlainText().splitlines():
            u = line.strip()
            if not u or u.startswith("#"):
                continue
            if not u.lower().startswith(("http://", "https://")):
                continue
            if u not in seen:
                seen.add(u)
                out.append(u)
        return out[:20]

    def _build_generic_options(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(QLabel("列表页地址"))
        self.list_url = QLineEdit()
        self.list_url.setPlaceholderText(
            "https://www.news.cn/politics/（服务端渲染的新闻列表页）")
        self.list_url.textChanged.connect(self._update_source_info)
        lay.addWidget(self.list_url, 1)
        lay.addWidget(QLabel("条数上限"))
        self.list_limit = QSpinBox()
        self.list_limit.setRange(1, 3000)
        self.list_limit.setValue(10)
        self.list_limit.setSuffix(" 篇")
        self.list_limit.setMinimumWidth(104)
        self.list_limit.setToolTip(
            "本次最多抓取多少篇正文（1–3000）。候选链接按“像文章”程度排序后截取，"
            "候选池会随上限自动扩大（上限的 3 倍，最少 300 个）")
        self.list_limit.valueChanged.connect(self._update_source_info)
        lay.addWidget(self.list_limit)
        return box

    def _apply_preset(self, index: int) -> None:
        cfg = self.preset.itemData(index)
        if not cfg:
            return
        mode = cfg.get("mode")
        if mode is not None:
            self.mode.setCurrentIndex(mode)
        if "url" in cfg:
            if mode == MODE_LIST:
                self.list_url.setText(cfg["url"])
            else:
                self.url.setPlainText(cfg["url"])
        if "pages" in cfg:
            self.pages.setValue(cfg["pages"])
        if "limit" in cfg:
            target = self.list_limit if mode == MODE_LIST else self.limit
            target.setValue(cfg["limit"])
        self.log.log(f"已应用常用来源：{self.preset.currentText()}")
        self._update_source_info()

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择数据文件", str(Path.home()),
            "数据文件 (*.txt *.csv *.json *.jsonl);;所有文件 (*.*)")
        if path:
            self.file_path.setText(path)

    def _switch_mode(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self._update_source_info()
        self.log.log(["切换到：滚动新闻批量抓取", "切换到：单个网页抓取",
                      "切换到：本地文件导入", "切换到：通用列表页批量"][index])

    def _update_source_info(self) -> None:
        """按当前采集方式显示来源 URL / 文件名、标注字段与去重依据。"""
        common = ("每条记录自动标注 source_url（来源地址）、crawl_time（时间戳），"
                  "并按 标题+正文前2000字 生成 MD5 指纹去重，重复内容不入库；"
                  "采集前自动比对库内 source_url，已在库的链接直接跳过（增量，省请求）。")
        index = self.mode.currentIndex()
        if index == MODE_NEWS:
            text = (
                "<b>来源站点：</b>中国新闻网 · 滚动新闻（公开网页）<br>"
                "<b>入口地址：</b>https://www.chinanews.com.cn/scroll-news/news1.html "
                "（按页数递增 page2、page3…）<br>"
                "<b>合法性：</b>仅抓取公开列表页与正文，6 线程并发、每次请求间隔 50ms、"
                "失败重试 3 次；不采集登录态内容、不规避访问控制，仅用于课程演示。<br>"
                f"<b>标注与去重：</b>{common}"
            )
        elif index == MODE_URL:
            urls = self._urls()
            self.url_hint.setText(f"已识别 {len(urls)} 个链接")
            first = urls[0] if urls else "（尚未填写）"
            more = f" 等 {len(urls)} 个链接" if len(urls) > 1 else ""
            cap = self.url_limit.value()
            cap_text = f"本次最多采集 {cap} 篇" if cap else "本次不限篇数（仍受 20 篇上限约束）"
            text = (
                f"<b>来源 URL：</b>{first}{more}<br>"
                f"<b>范围：</b>{cap_text}；多篇链接需逐行填写，系统按顺序逐篇抓取正文。<br>"
                "<b>合法性：</b>由使用者自行确认目标网页为公开可访问内容，"
                "遵守站点 robots 与服务条款；本系统不绕过任何登录或访问控制。<br>"
                "<b>注意：</b>仅能抽取静态 HTML 中的正文；微博/抖音等由脚本渲染的页面"
                "通常只能取到标题，建议改用新闻正文页或本地文件导入。<br>"
                f"<b>标注与去重：</b>{common}"
            )
        elif index == MODE_LIST:
            url = self.list_url.text().strip() or "（尚未填写）"
            pool = max(300, min(self.list_limit.value() * 3, 3000))
            text = (
                f"<b>列表页地址：</b>{url}<br>"
                "<b>抽取方式：</b>通用启发式——取标题 8–60 字、同站、带日期或 article 特征的链接，"
                "排除导航/登录/下载类锚文本，按“像文章”程度排序后截取前 "
                f"{self.list_limit.value()} 篇（上限 1–3000，候选池自动放宽到 {pool} 个），"
                "逐篇抓正文并二次剔除空正文、跳过库内已有链接。<br>"
                "<b>适用范围：</b>服务端渲染的新闻列表页（新华网、央视网、澎湃、中新网实测可取）；"
                "微博热搜会跳转 Sina Visitor System（需登录）、抖音/小红书靠脚本渲染，"
                "均拿不到文章链接，请把正文另存为 txt/csv 后走本地导入。<br>"
                f"<b>标注与去重：</b>{common}"
            )
        else:
            path = self.file_path.text().strip() or "（尚未选择文件）"
            text = (
                f"<b>来源文件：</b>{path}<br>"
                "<b>格式：</b>txt / csv / json / jsonl，按空行或表头切分为多条记录；"
                "编码自动识别（utf-8 / gb18030 / gbk）。<br>"
                "<b>标注与去重：</b>来源字段记录文件名与绝对路径（file://），"
                "时间戳与 MD5 指纹规则同上。"
            )
        self.source_info.setText(text)
        # QLabel 富文本自动换行时，布局给出的高度常小于实际所需，末尾一行被裁掉；
        # 这里按当前宽度显式给出最小高度（窗口缩放时在 resizeEvent 里重算）。
        self._fit_source_info()

    def _fit_source_info(self) -> None:
        width = self.source_info.width()
        if width > 0:
            self.source_info.setMinimumHeight(self.source_info.heightForWidth(width))

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        super().resizeEvent(event)
        self._fit_source_info()

    # ------------------------------------------------------------ 执行采集
    def _start(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        mode = self.mode.currentIndex()
        if mode == MODE_URL and not self._urls():
            self.status.setText("请先填写网页链接（每行一个，需以 http/https 开头）")
            return
        if mode == MODE_FILE and not self.file_path.text().strip():
            self.status.setText("请先选择文件")
            return
        if mode == MODE_LIST and not self.list_url.text().strip():
            self.status.setText("请先填写列表页地址（需以 http/https 开头）")
            return

        self._attempted = 0
        self._skipped_urls = 0
        self._hint_logged = False

        self.btn_start.setEnabled(False)
        self.progress.setValue(0)
        self.status.setText("采集中…")
        self.log.log(f"开始{self.mode.currentText()}")
        if mode == MODE_NEWS:
            source = "中国新闻网滚动新闻（公开网页）"
        elif mode == MODE_URL:
            urls = self._urls()
            cap = self.url_limit.value() or len(urls)
            source = f"网页 {urls[0]}" + (f" 等 {len(urls)} 个链接（本次最多 {cap} 篇）"
                                          if len(urls) > 1 else "")
        elif mode == MODE_LIST:
            source = (f"列表页 {self.list_url.text().strip()}"
                      f"（最多 {self.list_limit.value()} 篇）")
        else:
            source = f"本地文件 {Path(self.file_path.text().strip()).name}"
        self.log.log(f"采集来源：{source}")

        self.worker = Worker(self._job, mode)
        self.worker.progress.connect(self._on_progress)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _job(self, mode: int):
        report = self.worker.progress.emit

        def on_progress(done: int, total: int, msg: str) -> None:
            pct = int(done / total * 100) if total else 0
            # 记录"计划抓取的篇数"：汇总消息里带有已解析条数 / 本次抓取篇数，
            # 完成后与实际取到正文的条数相减，就能提示有多少空正文页被跳过。
            m = (re.search(r"已解析 (\d+) 条新闻链接", msg)
                 or re.search(r"本次抓取 (\d+) 篇正文", msg))
            if m:
                self._attempted = int(m.group(1))
            report(pct, msg)

        known = self._known_urls()
        if mode == MODE_NEWS:
            recs = self.ctx.collector.crawl_news(
                pages=self.pages.value(),
                limit=self.limit.value() or None,
                fetch_body=self.fetch_body.isChecked(),
                progress=on_progress,
                skip_urls=known,
            )
        elif mode == MODE_URL:
            urls = self._urls()
            fresh = [u for u in urls if u not in known]
            self._skipped_urls = len(urls) - len(fresh)
            cap = self.url_limit.value()
            if cap:
                fresh = fresh[:cap]
            recs = []
            total = len(fresh)
            self._attempted = total
            if self._skipped_urls:
                on_progress(0, max(total, 1),
                            f"跳过库内已有链接 {self._skipped_urls} 个，剩余 {total} 篇待抓取")
            for i, u in enumerate(fresh, 1):
                rec = self.ctx.collector.crawl_url(u)
                if rec:
                    recs.append(rec)
                on_progress(i, total, f"已抓取 {i}/{total} 篇")
        elif mode == MODE_LIST:
            recs = self.ctx.collector.crawl_generic_list(
                self.list_url.text().strip(),
                limit=self.list_limit.value(),
                progress=on_progress,
                skip_urls=known,
            )
        else:
            recs = self.ctx.collector.import_file(self.file_path.text().strip(),
                                                 progress=on_progress)

        if not recs:
            return 0, 0
        inserted = self.ctx.db.insert_records(recs)
        return len(recs), inserted

    def _known_urls(self) -> set[str]:
        """库内已有来源链接；读取失败不影响采集（退化为纯指纹去重）。"""
        try:
            return self.ctx.db.source_urls()
        except Exception:
            return set()

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(max(0, min(100, pct)))
        if msg:
            self.status.setText(msg)
            # 首条汇总消息（解析/候选/跳过数）写进日志，进度条上的短消息不刷屏
            if not self._hint_logged and ("已解析" in msg or "候选" in msg or "跳过" in msg):
                self.log.log(msg)
                self._hint_logged = True

    def _on_done(self, result) -> None:
        crawled, inserted = result
        self.progress.setValue(100)
        self.btn_start.setEnabled(True)
        self.log.log(f"采集完成：获取 {crawled} 条，去重后新增 {inserted} 条")
        if self._skipped_urls:
            self.log.log(f"增量跳过：{self._skipped_urls} 个链接已在库（按来源 URL）")
        dropped = max(0, self._attempted - crawled)
        if self.mode.currentIndex() in (MODE_NEWS, MODE_URL, MODE_LIST) and dropped:
            self.log.log(
                f"跳过 {dropped} 篇：未抽取到正文（可能是视频/图集页，或页面由脚本动态渲染），"
                "已不再用标题兜底入库。"
            )
            if not crawled:
                self.log.log(
                    "提示：本次未取到有效正文——微博、抖音等页面需登录或脚本渲染，"
                    "请改用可静态访问的新闻正文页链接，或把内容存为 txt/csv 后走本地文件导入。"
                )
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
