"""数据库连接与存取界面：连接配置、建表、统计、查询与导出。"""

from __future__ import annotations

import json
import time

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSizePolicy, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from config.settings import CONFIG_FILE, DEFAULT_DB, OUTPUT_DIR
from core.database import Database
from ui.page_home import page_header
from ui.widgets import fill_table, make_table


class DatabasePage(QWidget):
    changed = Signal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        root.addWidget(page_header(
            "数据库管理",
            "连接配置与登录信息可修改；支持建表、写入、条件查询与结果导出（默认 SQLite，可选 MySQL）",
        ))

        cfg_card = QFrame()
        cfg_card.setObjectName("Card")
        grid = QGridLayout(cfg_card)
        grid.setContentsMargins(18, 16, 18, 16)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("数据库类型"), 0, 0)
        self.db_type = QComboBox()
        self.db_type.addItems(["SQLite", "MySQL"])
        self.db_type.currentIndexChanged.connect(self._switch_type)
        grid.addWidget(self.db_type, 0, 1)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_sqlite_form())
        self.stack.addWidget(self._build_mysql_form())
        grid.addWidget(self.stack, 1, 0, 1, 6)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        b_test = QPushButton("测试连接")
        b_test.clicked.connect(self._test)
        b_init = QPushButton("初始化表结构")
        b_init.clicked.connect(self._init)
        b_apply = QPushButton("应用配置")
        b_apply.setObjectName("Primary")
        b_apply.clicked.connect(self._apply)
        btns.addWidget(b_test)
        btns.addWidget(b_init)
        btns.addWidget(b_apply)
        self.conn_status = QLabel("未测试")
        self.conn_status.setObjectName("Hint")
        btns.addWidget(self.conn_status)
        btns.addStretch(1)
        grid.addLayout(btns, 2, 0, 1, 6)

        root.addWidget(cfg_card)

        stat_card = QFrame()
        stat_card.setObjectName("Card")
        sl = QHBoxLayout(stat_card)
        sl.setContentsMargins(18, 14, 18, 14)
        sl.setSpacing(28)
        self.stat_labels: dict[str, QLabel] = {}
        for key, title in [("total", "总记录"), ("analyzed", "已分析"),
                           ("pending", "待分析"), ("levels", "等级分布"),
                           ("categories", "违规类别数")]:
            box = QVBoxLayout()
            box.setSpacing(2)
            t = QLabel(title)
            t.setObjectName("StatTitle")
            v = QLabel("—")
            v.setObjectName("StatValueSmall")
            box.addWidget(t)
            box.addWidget(v)
            self.stat_labels[key] = v
            sl.addLayout(box)
        sl.addStretch(1)
        root.addWidget(stat_card)

        query_card = QFrame()
        query_card.setObjectName("Card")
        ql = QVBoxLayout(query_card)
        ql.setContentsMargins(18, 14, 18, 14)
        ql.setSpacing(10)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.keyword = QLineEdit()
        self.keyword.setPlaceholderText("关键词（标题 / 正文 / 命中词）")
        self.keyword.returnPressed.connect(self._query)
        row.addWidget(self.keyword, 2)
        self.level = QComboBox()
        self.level.addItems(["全部等级", "高", "中", "低", "无"])
        row.addWidget(self.level)
        self.category = QComboBox()
        self.category.addItem("全部类别")
        row.addWidget(self.category)
        b_query = QPushButton("查询")
        b_query.setObjectName("Primary")
        b_query.clicked.connect(self._query)
        row.addWidget(b_query)
        b_export_xlsx = QPushButton("导出 Excel")
        b_export_xlsx.clicked.connect(lambda: self._export(True))
        row.addWidget(b_export_xlsx)
        b_export = QPushButton("导出 CSV")
        b_export.clicked.connect(lambda: self._export(False))
        row.addWidget(b_export)
        ql.addLayout(row)

        self.table = make_table(
            ["ID", "标题", "频道", "类别", "分值", "等级", "命中词"],
            [60, 270, 78, 88, 52, 54, 210],
        )
        ql.addWidget(self.table, 1)
        self.result_hint = QLabel("共 0 条")
        self.result_hint.setObjectName("Hint")
        ql.addWidget(self.result_hint)
        root.addWidget(query_card, 1)

        self._loaded = False

    # ------------------------------------------------------------ 表单
    def _build_sqlite_form(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(QLabel("数据库文件"))
        self.sqlite_path = QLineEdit(str(DEFAULT_DB))
        lay.addWidget(self.sqlite_path, 1)
        btn = QPushButton("浏览…")
        btn.clicked.connect(self._browse_db)
        lay.addWidget(btn)
        tip = QLabel("SQLite 免账号登录，文件路径即为连接串")
        tip.setObjectName("Hint")
        # 固定为自身宽度，避免被左侧长路径输入框挤压导致末尾文字被裁切
        tip.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        lay.addWidget(tip)
        return box

    def _build_mysql_form(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(QLabel("主机"))
        self.mysql_host = QLineEdit("127.0.0.1")
        self.mysql_host.setMaximumWidth(140)
        lay.addWidget(self.mysql_host)
        lay.addWidget(QLabel("端口"))
        self.mysql_port = QSpinBox()
        self.mysql_port.setRange(1, 65535)
        self.mysql_port.setValue(3306)
        lay.addWidget(self.mysql_port)
        lay.addWidget(QLabel("用户"))
        self.mysql_user = QLineEdit("root")
        self.mysql_user.setMaximumWidth(110)
        lay.addWidget(self.mysql_user)
        lay.addWidget(QLabel("密码"))
        self.mysql_pwd = QLineEdit()
        self.mysql_pwd.setEchoMode(QLineEdit.Password)
        self.mysql_pwd.setMaximumWidth(130)
        lay.addWidget(self.mysql_pwd)
        lay.addWidget(QLabel("数据库"))
        self.mysql_db = QLineEdit("content_security")
        self.mysql_db.setMaximumWidth(150)
        lay.addWidget(self.mysql_db)
        lay.addStretch(1)
        return box

    def _browse_db(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 SQLite 数据库", str(DEFAULT_DB.parent), "SQLite (*.db *.sqlite *.sqlite3)")
        if path:
            self.sqlite_path.setText(path)

    def _switch_type(self, index: int) -> None:
        self.stack.setCurrentIndex(index)

    # ------------------------------------------------------------ 连接
    def _build_db(self) -> Database:
        if self.db_type.currentIndex() == 0:
            return Database(db_type="sqlite", path=self.sqlite_path.text().strip())
        return Database(db_type="mysql", host=self.mysql_host.text().strip(),
                        port=self.mysql_port.value(),
                        user=self.mysql_user.text().strip(),
                        password=self.mysql_pwd.text(),
                        database=self.mysql_db.text().strip())

    def _test(self) -> None:
        db = self._build_db()
        try:
            desc = db.test()
            self.conn_status.setText(f"连接成功：{desc}")
        except Exception as exc:  # noqa: BLE001
            self.conn_status.setText("连接失败")
            QMessageBox.warning(self, "连接失败", str(exc))

    def _init(self) -> None:
        try:
            db = self._build_db()
            db.init_schema()
            self.conn_status.setText("表结构已就绪")
            QMessageBox.information(self, "完成", "records 表与索引已创建。")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "初始化失败", str(exc))

    def _apply(self) -> None:
        db = self._build_db()
        try:
            db.test()
            db.init_schema()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "应用失败", str(exc))
            return
        self.ctx.db = db
        cfg = {
            "db_type": "sqlite" if self.db_type.currentIndex() == 0 else "mysql",
            "path": self.sqlite_path.text().strip(),
            "host": self.mysql_host.text().strip(),
            "port": self.mysql_port.value(),
            "user": self.mysql_user.text().strip(),
            "database": self.mysql_db.text().strip(),
        }
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2),
                               encoding="utf-8")
        self.conn_status.setText("配置已应用")
        self.refresh()
        self.changed.emit()

    # ------------------------------------------------------------ 查询
    def refresh(self) -> None:
        try:
            stats = self.ctx.db.stats()
        except Exception:
            return
        self.stat_labels["total"].setText(str(stats["total"]))
        self.stat_labels["analyzed"].setText(str(stats["analyzed"]))
        self.stat_labels["pending"].setText(str(stats["total"] - stats["analyzed"]))
        levels = " / ".join(f"{k}{stats['levels'].get(k, 0)}"
                            for k in ("高", "中", "低", "无") if stats["levels"].get(k))
        self.stat_labels["levels"].setText(levels or "—")
        self.stat_labels["categories"].setText(str(len(stats["categories"])))

        cats = sorted(stats["categories"].keys())
        current = self.category.currentText()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem("全部类别")
        self.category.addItems(cats)
        idx = self.category.findText(current)
        if idx >= 0:
            self.category.setCurrentIndex(idx)
        self.category.blockSignals(False)
        if not self._loaded:
            self._query()
            self._loaded = True

    def _query(self) -> None:
        level = "" if self.level.currentIndex() == 0 else self.level.currentText()
        category = "" if self.category.currentIndex() == 0 else self.category.currentText()
        try:
            rows = self.ctx.db.query(keyword=self.keyword.text().strip(),
                                     level=level, category=category, limit=1000)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "查询失败", str(exc))
            return
        view = [{
            "id": r.get("id"),
            "title": (r.get("title") or "")[:40],
            "channel": r.get("channel") or "-",
            "category": r.get("category") or "-",
            "risk_score": r.get("risk_score"),
            "risk_level": r.get("risk_level") or "-",
            "hit_words": (r.get("hit_words") or "")[:40],
        } for r in rows]
        fill_table(self.table, view, [
            ("ID", "id"), ("标题", "title"), ("频道", "channel"),
            ("类别", "category"), ("分值", "risk_score"), ("等级", "risk_level"),
            ("命中词", "hit_words"),
        ], badge_key="risk_level")
        self.result_hint.setText(f"共 {len(rows)} 条（最多显示 1000 条）")
        self._rows = rows

    def _export(self, as_excel: bool) -> None:
        from ui.export_range_dialog import choose_export_rows

        rows = getattr(self, "_rows", [])
        if not rows:
            QMessageBox.information(self, "提示", "当前查询结果为空。")
            return
        selected = choose_export_rows(rows, self, "导出查询结果 · 范围选择")
        if selected is None:
            return
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if as_excel:
            from core.exporter import export_excel

            default = str(OUTPUT_DIR / f"查询结果_{stamp}.xlsx")
            path, _ = QFileDialog.getSaveFileName(
                self, "导出 Excel", default, "Excel 工作簿 (*.xlsx)")
            if not path:
                return
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            n = export_excel(selected, path)
            QMessageBox.information(self, "导出完成", f"已导出 {n} 条（中文表头）到：\n{path}")
        else:
            default = str(OUTPUT_DIR / f"查询结果_{stamp}.csv")
            path, _ = QFileDialog.getSaveFileName(self, "导出 CSV", default, "CSV 文件 (*.csv)")
            if not path:
                return
            n = self.ctx.db.export_csv_rows(selected, path)
            QMessageBox.information(self, "导出完成", f"已导出 {n} 条到：\n{path}")
