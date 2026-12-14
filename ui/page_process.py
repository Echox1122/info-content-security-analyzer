"""文本预处理界面：清洗前后对照、参数配置、分词结果展示。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout,
                               QLabel, QPushButton, QSpinBox, QSplitter,
                               QTextEdit, QVBoxLayout, QWidget)

from config.settings import DEFAULT_MAX_LEN
from ui.page_home import page_header

# 下拉最多列出多少条（防止超大库一次填充卡顿）；实际总数在 sel_hint 中单独提示
LIST_LIMIT = 800


class ProcessPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._records: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        root.addWidget(page_header(
            "文本预处理",
            "清洗 → 规范化 → 截断 → 分词 → 去停用词，处理前后中间结果可逐条对照",
        ))

        select_card = QFrame()
        select_card.setObjectName("Card")
        sel = QHBoxLayout(select_card)
        sel.setContentsMargins(18, 14, 18, 14)
        sel.setSpacing(10)
        sel.addWidget(QLabel("选择记录"))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(420)
        self.combo.currentIndexChanged.connect(self._render)
        sel.addWidget(self.combo, 1)
        # 总条数与编号范围的对照，避免"下拉编号只有 1..N"被误读成数据总量
        self.sel_hint = QLabel("—")
        self.sel_hint.setObjectName("Hint")
        sel.addWidget(self.sel_hint)
        btn = QPushButton("重新处理")
        btn.clicked.connect(self._render)
        sel.addWidget(btn)
        root.addWidget(select_card)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)

        left_card = QFrame()
        left_card.setObjectName("Card")
        left = QVBoxLayout(left_card)
        left.setContentsMargins(16, 14, 16, 14)
        left.setSpacing(8)
        self.raw_title = QLabel("原始文本")
        self.raw_title.setObjectName("SectionTitle")
        self.raw_info = QLabel("—")
        self.raw_info.setObjectName("Hint")
        self.raw_edit = QTextEdit()
        self.raw_edit.setReadOnly(True)
        left.addWidget(self.raw_title)
        left.addWidget(self.raw_info)
        left.addWidget(self.raw_edit, 1)
        splitter.addWidget(left_card)

        right_card = QFrame()
        right_card.setObjectName("Card")
        right = QVBoxLayout(right_card)
        right.setContentsMargins(16, 14, 16, 14)
        right.setSpacing(8)
        self.clean_title = QLabel("清洗后文本")
        self.clean_title.setObjectName("SectionTitle")
        self.clean_info = QLabel("—")
        self.clean_info.setObjectName("Hint")
        self.clean_edit = QTextEdit()
        self.clean_edit.setReadOnly(True)
        right.addWidget(self.clean_title)
        right.addWidget(self.clean_info)
        right.addWidget(self.clean_edit, 1)
        splitter.addWidget(right_card)
        splitter.setSizes([500, 500])
        root.addWidget(splitter, 3)

        param_card = QFrame()
        param_card.setObjectName("Card")
        param = QVBoxLayout(param_card)
        param.setContentsMargins(18, 14, 18, 14)
        param.setSpacing(10)

        opts = QHBoxLayout()
        opts.setSpacing(16)
        self.cb_html = QCheckBox("去 HTML 标签")
        self.cb_html.setChecked(True)
        self.cb_noise = QCheckBox("噪声过滤 + 规范化")
        self.cb_noise.setChecked(True)
        self.cb_truncate = QCheckBox("长度截断")
        self.cb_truncate.setChecked(True)
        self.cb_seg = QCheckBox("中文分词")
        self.cb_seg.setChecked(True)
        self.cb_stop = QCheckBox("去停用词")
        self.cb_stop.setChecked(True)
        for cb in (self.cb_html, self.cb_noise, self.cb_truncate, self.cb_seg, self.cb_stop):
            cb.stateChanged.connect(self._render)
            opts.addWidget(cb)
        opts.addWidget(QLabel("最大长度"))
        self.max_len = QSpinBox()
        self.max_len.setRange(100, 5000)
        self.max_len.setSingleStep(100)
        self.max_len.setValue(DEFAULT_MAX_LEN)
        self.max_len.valueChanged.connect(self._render)
        opts.addWidget(self.max_len)
        opts.addStretch(1)
        param.addLayout(opts)

        self.steps_label = QLabel("处理链路：—")
        self.steps_label.setObjectName("Hint")
        param.addWidget(self.steps_label)

        tok_title = QLabel("分词结果（前 120 个词）")
        tok_title.setObjectName("SectionTitle")
        param.addWidget(tok_title)
        self.tokens_edit = QTextEdit()
        self.tokens_edit.setReadOnly(True)
        self.tokens_edit.setMaximumHeight(92)
        param.addWidget(self.tokens_edit)
        root.addWidget(param_card, 2)

    # ------------------------------------------------------------ 数据
    def refresh(self) -> None:
        current = self.combo.currentData()
        try:
            self._records = self.ctx.db.query(limit=LIST_LIMIT)
        except Exception:
            self._records = []
        try:
            total = self.ctx.db.count()
        except Exception:
            total = len(self._records)
        self.combo.blockSignals(True)
        self.combo.clear()
        # 编号按列表顺序从 1 开始（1、2、3…），与数据库自增 id 解耦：
        # 自增 id 因清理/去重会跳号（如 1721、1720），直接显示容易误以为漏记录。
        # 真实 id 仍放在 itemData 与悬停提示中，保证可逐条溯源。
        for i, r in enumerate(self._records, start=1):
            title = (r.get("title") or r.get("raw_text") or "")[:38]
            self.combo.addItem(f"{i}  {title}", r["id"])
            self.combo.setItemData(i - 1, f"数据库 ID：{r['id']}", Qt.ToolTipRole)
        self.combo.blockSignals(False)
        shown = len(self._records)
        self.sel_hint.setText(
            f"共 {total} 条 ｜ 编号 1–{shown}" if shown else f"共 {total} 条"
        )
        self.sel_hint.setToolTip(
            f"数据库共 {total} 条记录，下拉按发布时间倒序列出编号 1–{shown}"
            + ("（超出上限仅列最近若干条）" if total > shown else "")
        )
        self.combo.blockSignals(False)
        if current is not None:
            idx = self.combo.findData(current)
            if idx >= 0:
                self.combo.setCurrentIndex(idx)
        self._render()

    def _current_record(self) -> dict | None:
        rid = self.combo.currentData()
        for r in self._records:
            if r.get("id") == rid:
                return r
        return None

    def _render(self) -> None:
        rec = self._current_record()
        if not rec:
            self.raw_edit.setPlainText("")
            self.clean_edit.setPlainText("")
            return

        title = rec.get("title") or ""
        raw_text = rec.get("raw_text") or ""
        self.raw_edit.setPlainText(f"{title}\n\n{raw_text}".strip())
        self.raw_info.setText(
            f"来源：{rec.get('source_name') or '-'} ｜ 频道：{rec.get('channel') or '-'} "
            f"｜ 采集时间：{rec.get('crawl_time') or '-'} ｜ 原文 {len(raw_text)} 字"
        )

        self.ctx.pre.max_len = self.max_len.value()
        result = self.ctx.pre.clean(
            raw_text,
            strip_html=self.cb_html.isChecked(),
            remove_noise=self.cb_noise.isChecked(),
            truncate=self.cb_truncate.isChecked(),
            segment=self.cb_seg.isChecked(),
            drop_stopwords=self.cb_stop.isChecked(),
        )
        self.clean_edit.setPlainText(result["clean"])
        flag = "，已截断" if result["truncated"] else ""
        self.clean_info.setText(
            f"清洗后 {result['length_after']} 字 ｜ 有效词 {result['token_count']} 个{flag}"
        )
        chain = " → ".join(f"{name} {n}字" for name, n in result["steps"])
        self.steps_label.setText("处理链路：" + chain)
        self.tokens_edit.setPlainText(" / ".join(result["tokens"][:120]))
