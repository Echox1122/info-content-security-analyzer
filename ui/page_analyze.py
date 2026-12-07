"""分析与可视化界面：批量分析、结果表格、五类图表与分析依据。"""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QMessageBox, QProgressBar, QPushButton,
                               QSplitter, QTabWidget, QTextEdit, QVBoxLayout,
                               QWidget)

from config.settings import OUTPUT_DIR
from core.charts import CHARTS
from ui.page_home import page_header
from ui.widgets import ChartBox, Worker, fill_table, make_table


class AnalyzePage(QWidget):
    changed = Signal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.worker: Worker | None = None
        self._rows: list[dict] = []
        self._charts: dict[str, ChartBox] = {}
        # 图表懒加载：仅在首次激活或数据变化后重绘，避免切页卡顿
        # _drawn 记录当前数据下已绘制的图；数据变化时清空，表示全部待重画
        self._chart_keys = list(CHARTS.keys())
        self._drawn: set[str] = set()

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        root.addWidget(page_header(
            "分析与可视化",
            "规则引擎判定违规类别与风险等级，输出分值、命中词与判定依据；支持五类图表与结果导出",
        ))

        bar_card = QFrame()
        bar_card.setObjectName("Card")
        bar = QHBoxLayout(bar_card)
        bar.setContentsMargins(18, 14, 18, 14)
        bar.setSpacing(10)
        self.btn_run = QPushButton("运行分析")
        self.btn_run.setObjectName("Primary")
        self.btn_run.clicked.connect(self._run)
        bar.addWidget(self.btn_run)

        self.btn_csv = QPushButton("导出 CSV")
        self.btn_csv.clicked.connect(self._export_csv)
        bar.addWidget(self.btn_csv)

        self.btn_excel = QPushButton("导出 Excel")
        self.btn_excel.setObjectName("Primary")
        self.btn_excel.clicked.connect(self._export_excel)
        bar.addWidget(self.btn_excel)

        self.btn_img = QPushButton("导出图表")
        self.btn_img.clicked.connect(self._export_images)
        bar.addWidget(self.btn_img)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        bar.addWidget(self.progress, 1)
        self.status = QLabel("就绪")
        self.status.setObjectName("Hint")
        bar.addWidget(self.status)
        root.addWidget(bar_card)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)

        table_card = QFrame()
        table_card.setObjectName("Card")
        tl = QVBoxLayout(table_card)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(8)
        t = QLabel("分析结果（按 ID 倒序）")
        t.setObjectName("SectionTitle")
        tl.addWidget(t)
        self.table = make_table(
            ["ID", "标题", "频道", "类别", "分值", "等级"],
            [64, 230, 80, 88, 52, 56],
        )
        self.table.itemSelectionChanged.connect(self._show_reason)
        tl.addWidget(self.table, 1)
        splitter.addWidget(table_card)

        chart_card = QFrame()
        chart_card.setObjectName("Card")
        cl = QVBoxLayout(chart_card)
        cl.setContentsMargins(10, 10, 10, 10)
        cl.setSpacing(6)
        self.tabs = QTabWidget()
        for key, (name, _) in CHARTS.items():
            box = ChartBox()
            self._charts[key] = box
            self.tabs.addTab(box, name)
        # 切到某个图表标签时才绘制该图（首次/数据变化后）
        self.tabs.currentChanged.connect(self._on_tab_changed)
        cl.addWidget(self.tabs)
        splitter.addWidget(chart_card)
        splitter.setSizes([520, 520])
        root.addWidget(splitter, 1)

        reason_card = QFrame()
        reason_card.setObjectName("Card")
        rl = QVBoxLayout(reason_card)
        rl.setContentsMargins(18, 12, 18, 12)
        rl.setSpacing(6)
        rt = QLabel("判定依据（选中左侧记录查看）")
        rt.setObjectName("SectionTitle")
        rl.addWidget(rt)
        self.reason = QTextEdit()
        self.reason.setReadOnly(True)
        self.reason.setMaximumHeight(128)
        rl.addWidget(self.reason)
        root.addWidget(reason_card)

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        try:
            self._rows = self.ctx.db.query(limit=1000)
            pending = self.ctx.db.count_unanalyzed()
        except Exception:
            self._rows = []
            pending = 0
        view = [{
            "id": r.get("id"),
            "title": (r.get("title") or "")[:34],
            "channel": r.get("channel") or "-",
            "category": r.get("category") or "-",
            "risk_score": r.get("risk_score") if r.get("analyzed") else "-",
            "risk_level": r.get("risk_level") or ("未分析" if not r.get("analyzed") else "-"),
        } for r in self._rows]
        fill_table(self.table, view, [
            ("ID", "id"), ("标题", "title"), ("频道", "channel"),
            ("类别", "category"), ("分值", "risk_score"), ("等级", "risk_level"),
        ], badge_key="risk_level")
        self.btn_run.setText(f"运行分析（待处理 {pending} 条）")
        self.btn_run.setEnabled(pending > 0)
        # 数据已变：清空绘制记录（全部待重画），但只重绘当前可见的那张，
        # 其余延迟到用户切到该标签时再画，避免每次切页都渲染词云等高开销图。
        self._drawn.clear()
        self._ensure_chart(self.tabs.currentIndex())

    def _on_tab_changed(self, index: int) -> None:
        """切换图表标签时按需绘制，避免一次性渲染全部（尤其词云）。"""
        self._ensure_chart(index)

    def _ensure_chart(self, index: int) -> None:
        """确保第 index 个图表已按当前数据绘制（已绘制且数据未变则跳过）。"""
        if index < 0 or index >= len(self._chart_keys):
            return
        key = self._chart_keys[index]
        if key in self._drawn:
            return
        analyzed = [r for r in self._rows if r.get("analyzed")]
        try:
            self._charts[key].set_figure(CHARTS[key][1](analyzed))
            self._drawn.add(key)
        except Exception as exc:  # noqa: BLE001
            print(f"chart {key} failed: {exc}")

    def _draw_charts(self) -> None:
        """兼容旧调用：强制重绘全部图表（导出图片等场景）。"""
        self._drawn.clear()
        for i in range(len(self._chart_keys)):
            self._ensure_chart(i)

    def _show_reason(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if idx >= len(self._rows):
            return
        rec = self._rows[idx]
        if not rec.get("analyzed"):
            self.reason.setPlainText("该记录尚未分析，请点击“运行分析”。")
            return
        # 从库读取落库时的原始判定依据，避免词库改动后历史记录显示漂移
        reasons = rec.get("reasons") or ""
        sentiment = rec.get("sentiment")
        sentiment_text = f"{sentiment:.2f}" if sentiment is not None else "不可用"
        lines = [
            f"标题：{rec.get('title') or '-'}",
            f"来源：{rec.get('source_name') or '-'} ｜ 判定：{rec.get('category') or '-'} ｜ "
            f"风险分 {rec.get('risk_score')} ｜ 等级 {rec.get('risk_level')} ｜ "
            f"情感(正面概率) {sentiment_text}",
            "命中依据：" + (reasons or "（该记录由旧版本生成，未保存判定依据）"),
            f"正则特征：{rec.get('regex_hits') or '无'}",
        ]
        self.reason.setPlainText("\n".join(lines))

    # ------------------------------------------------------------ 批量分析
    def _run(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        self.btn_run.setEnabled(False)
        self.progress.setValue(0)
        self.status.setText("分析中…")
        self.worker = Worker(self._job)
        self.worker.progress.connect(self._on_progress)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _job(self) -> int:
        rows = self.ctx.db.fetch_unanalyzed(100000)
        total = len(rows)
        report = self.worker.progress.emit
        for i, rec in enumerate(rows, 1):
            cleaned = self.ctx.pre.clean(rec.get("raw_text") or "")
            result = self.ctx.analyzer.analyze(
                cleaned["clean"], rec.get("title") or "")
            self.ctx.db.update_analysis(rec["id"], {
                "clean_text": cleaned["clean"],
                "token_count": cleaned["token_count"],
                "category": result["category"],
                "risk_score": result["risk_score"],
                "risk_level": result["risk_level"],
                "hit_words": result["hit_words"],
                "sentiment": result["sentiment"],
                "reasons": "；".join(result["reasons"]),
                "regex_hits": result["regex_hits"],
                "explain": result["explain"],
                "analyzed": 1,
            })
            if i % 10 == 0 or i == total:
                report(int(i / total * 100) if total else 100, f"已分析 {i}/{total}")
        return total

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(pct)
        self.status.setText(msg)

    def _on_done(self, count: int) -> None:
        self.status.setText(f"分析完成 · {count} 条")
        self.progress.setValue(100)
        self.refresh()
        self.changed.emit()

    def _on_failed(self, message: str) -> None:
        self.btn_run.setEnabled(True)
        self.status.setText("分析失败")
        QMessageBox.critical(self, "分析失败", message.splitlines()[0])

    # ------------------------------------------------------------ 导出
    def _export_csv(self) -> None:
        from ui.export_range_dialog import choose_export_rows

        rows = self.ctx.db.query(limit=100000)
        selected = choose_export_rows(rows, self, "导出 CSV · 范围选择")
        if selected is None:
            return
        default = str(OUTPUT_DIR / f"分析结果_{time.strftime('%Y%m%d_%H%M%S')}.csv")
        path, _ = QFileDialog.getSaveFileName(self, "导出 CSV", default,
                                              "CSV 文件 (*.csv)")
        if not path:
            return
        n = self.ctx.db.export_csv_rows(selected, path)
        QMessageBox.information(self, "导出完成", f"已导出 {n} 条记录到：\n{path}")

    def _export_excel(self) -> None:
        """导出中文表头的 Excel 浏览版（观感优化，数据与 CSV 一致）。"""
        from core.exporter import export_excel
        from ui.export_range_dialog import choose_export_rows

        rows = self.ctx.db.query(limit=100000)
        selected = choose_export_rows(rows, self, "导出 Excel · 范围选择")
        if selected is None:
            return
        default = str(OUTPUT_DIR / f"分析结果_{time.strftime('%Y%m%d_%H%M%S')}.xlsx")
        path, sel = QFileDialog.getSaveFileName(
            self, "导出 Excel", default, "Excel 工作簿 (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        n = export_excel(selected, path)
        QMessageBox.information(
            self, "导出完成",
            f"已导出 {n} 条记录（中文表头）到：\n{path}\n\n"
            "规范 CSV 请用「导出 CSV」。")

    def _export_images(self) -> None:
        target = OUTPUT_DIR / "charts"
        target.mkdir(parents=True, exist_ok=True)
        saved = 0
        for key, box in self._charts.items():
            fig = box.figure()
            if fig is None:
                continue
            name = CHARTS[key][0]
            fig.savefig(target / f"{name}.png", dpi=200, bbox_inches="tight",
                        facecolor="white")
            saved += 1
        QMessageBox.information(self, "导出完成",
                                f"已保存 {saved} 张图表到：\n{target}")
