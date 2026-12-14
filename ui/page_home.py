"""主界面：数据概览、流程说明与最近记录。"""

from __future__ import annotations

import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QVBoxLayout, QWidget)

from config.settings import APP_NAME, APP_VERSION, DATA_DIR, OUTPUT_DIR
from ui.clear_data_dialog import choose_clear_rows
from ui.widgets import StatCard, fill_table, make_table


def page_header(title: str, desc: str) -> QWidget:
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    t = QLabel(title)
    t.setObjectName("PageTitle")
    d = QLabel(desc)
    d.setObjectName("PageDesc")
    layout.addWidget(t)
    layout.addWidget(d)
    return box


class HomePage(QWidget):
    changed = Signal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        root.addWidget(page_header(
            "系统概览",
            f"{APP_NAME} v{APP_VERSION} · 采集 → 预处理 → 分析 → 可视化 → 存储 全链路",
        ))

        cards = QHBoxLayout()
        cards.setSpacing(14)
        self.card_total = StatCard(
            "数据集总量", "0", "#1D4ED8", self, action_text="清理数据")
        self.card_done = StatCard("已完成分析", "0", "#1E7A5A", self)
        self.card_high = StatCard("高风险记录", "0", "#C0392B", self)
        self.card_src = StatCard("覆盖频道 / 来源", "0", "#6D5BD0", self)
        self.card_total.action_button.clicked.connect(self._clear_data)
        for c in (self.card_total, self.card_done, self.card_high, self.card_src):
            cards.addWidget(c, 1)
        root.addLayout(cards)

        flow = QFrame()
        flow.setObjectName("Card")
        flow_layout = QHBoxLayout(flow)
        flow_layout.setContentsMargins(18, 16, 18, 16)
        flow_layout.setSpacing(8)
        steps = [
            ("① 数据采集", "网页 / 文件"),
            ("② 文本预处理", "清洗 / 分词"),
            ("③ 内容分析", "规则 / 评分"),
            ("④ 数据可视化", "图表 / 词云"),
            ("⑤ 数据存储", "SQLite / CSV"),
        ]
        for i, (name, sub) in enumerate(steps):
            item = QWidget()
            lay = QVBoxLayout(item)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(2)
            n = QLabel(name)
            n.setStyleSheet("font-size: 13px; font-weight: 500; color: #1F2329;")
            s = QLabel(sub)
            s.setObjectName("Hint")
            lay.addWidget(n)
            lay.addWidget(s)
            flow_layout.addWidget(item)
            if i < len(steps) - 1:
                arrow = QLabel("→")
                arrow.setStyleSheet("color: #C9CDD4; font-size: 16px;")
                arrow.setAlignment(Qt.AlignCenter)
                flow_layout.addWidget(arrow)
        flow_layout.addStretch(1)
        root.addWidget(flow)

        recent = QFrame()
        recent.setObjectName("Card")
        recent_layout = QVBoxLayout(recent)
        recent_layout.setContentsMargins(18, 16, 18, 16)
        recent_layout.setSpacing(10)
        title = QLabel("最近入库记录")
        title.setObjectName("SectionTitle")
        recent_layout.addWidget(title)
        self.table = make_table(
            ["ID", "标题", "频道", "来源类型", "采集时间", "风险等级"],
            [60, 380, 80, 90, 170, 80],
        )
        self.table.setMinimumHeight(220)
        recent_layout.addWidget(self.table)
        root.addWidget(recent, 1)

    def refresh(self) -> None:
        try:
            stats = self.ctx.db.stats()
            rows = self.ctx.db.query(limit=8)
        except Exception:
            return
        total = stats["total"]
        analyzed = stats["analyzed"]
        high = stats["levels"].get("高", 0)
        self.card_total.set_value(str(total), "条结构化记录")
        self.card_done.set_value(str(analyzed), f"待分析 {total - analyzed} 条")
        self.card_high.set_value(str(high), "风险等级=高")
        self.card_src.set_value(str(len(stats["channels"])), "频道 / 来源维度")

        view = []
        for r in rows:
            view.append({
                "id": r.get("id"),
                "title": (r.get("title") or "")[:60],
                "channel": r.get("channel") or "-",
                "source_type": {"web": "网页采集", "file": "文件导入"}.get(
                    r.get("source_type"), r.get("source_type") or "-"),
                "crawl_time": r.get("crawl_time") or "-",
                "risk_level": r.get("risk_level") or "-",
            })
        fill_table(self.table, view, [
            ("ID", "id"), ("标题", "title"), ("频道", "channel"),
            ("来源类型", "source_type"), ("采集时间", "crawl_time"),
            ("风险等级", "risk_level"),
        ], badge_key="risk_level")

    # ------------------------------------------------------------ 条件清理
    def _clear_data(self) -> None:
        try:
            rows = self.ctx.db.query(limit=100000)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "读取失败", str(exc))
            return
        selected = choose_clear_rows(rows, self, auto_backup=self.ctx.db.is_sqlite)
        if not selected:
            return

        backup_text = "（未自动备份）"
        try:
            if self.ctx.db.is_sqlite:
                backup = self.ctx.db.backup()
                backup_text = str(backup)
            deleted = self.ctx.db.delete_ids([r.get("id") for r in selected])
            # 删除后同步本地数据真值与离线副本，避免口径漂移
            self.ctx.db.export_csv(OUTPUT_DIR / "分析结果数据.csv")
            remaining = sorted(self.ctx.db.query(limit=100000),
                               key=lambda r: r.get("id") or 0)
            seed = DATA_DIR / "seed_records.jsonl"
            seed.parent.mkdir(parents=True, exist_ok=True)
            with open(seed, "w", encoding="utf-8") as fh:
                for rec in remaining:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "清理失败", str(exc))
            self.refresh()
            return

        QMessageBox.information(
            self, "清理完成",
            f"已删除 {deleted} 条记录。\n数据库备份：{backup_text}\n"
            "本地主 CSV 与离线副本已同步更新。",
        )
        self.refresh()
        self.changed.emit()
