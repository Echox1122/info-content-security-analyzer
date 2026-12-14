"""通用记录筛选组件：类别 / 等级 / 频道 / 来源 / 关键词。

清理对话框与导出对话框共用，保证“清理什么”和“导出什么”的口径一致。
"""

from __future__ import annotations

from collections import Counter

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QFormLayout, QLabel, QLineEdit,
                               QVBoxLayout, QWidget)

LEVEL_ORDER = ["高", "中", "低", "无"]
SOURCE_LABELS = {"web": "网页采集", "file": "文件导入"}

# 快捷方案只设置字段值；若当前数据没有命中，界面会显示 0 条并禁用确认。
PRESETS: dict[str, dict[str, str]] = {
    "自定义组合": {},
    "时政类低风险": {"channel": "时政", "level": "低"},
    "时政类全部": {"channel": "时政"},
    "视频类无风险": {"channel": "视频", "level": "无"},
    "测试样本": {"channel": "测试样本"},
    "高风险记录": {"level": "高"},
}


class RecordFilterWidget(QWidget):
    """按内容类别、风险等级、频道、来源类型、关键词筛选记录。"""

    changed = Signal()

    def __init__(self, rows: list[dict], parent=None, with_preset: bool = True):
        super().__init__(parent)
        self._rows = list(rows)
        self._applying = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        tip = QLabel("筛选类型（可叠加，留空表示不限制）")
        tip.setObjectName("Hint")
        root.addWidget(tip)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)

        self.combo_preset = QComboBox()
        self.combo_category = QComboBox()
        self.combo_level = QComboBox()
        self.combo_channel = QComboBox()
        self.combo_source = QComboBox()
        self.edit_keyword = QLineEdit()
        self.edit_keyword.setPlaceholderText("可选：标题 / 正文 / 命中词关键词")

        for combo in (self.combo_preset, self.combo_category, self.combo_level,
                      self.combo_channel, self.combo_source):
            combo.setMinimumWidth(190)

        self._fill(self.combo_category, "category")
        self._fill(self.combo_level, "risk_level", order=LEVEL_ORDER)
        self._fill(self.combo_channel, "channel")
        self._fill(self.combo_source, "source_type", label_map=SOURCE_LABELS)

        if with_preset:
            for name in PRESETS:
                self.combo_preset.addItem(name)
            form.addRow("快捷方案", self.combo_preset)
        form.addRow("内容类别", self.combo_category)
        form.addRow("风险等级", self.combo_level)
        form.addRow("频道", self.combo_channel)
        form.addRow("来源类型", self.combo_source)
        form.addRow("关键词", self.edit_keyword)
        root.addLayout(form)

        if with_preset:
            self.combo_preset.currentTextChanged.connect(self._apply_preset)
        for combo in (self.combo_category, self.combo_level,
                      self.combo_channel, self.combo_source):
            combo.currentIndexChanged.connect(self._emit_changed)
        self.edit_keyword.textChanged.connect(self._emit_changed)

    # ------------------------------------------------------------ 构建选项
    def _fill(self, combo: QComboBox, field: str, order: list[str] | None = None,
              label_map: dict[str, str] | None = None) -> None:
        counts = Counter(str(r.get(field) or "") for r in self._rows)
        counts.pop("", None)
        combo.clear()
        combo.addItem("不限制", "")
        values = order if order else [value for value, _ in counts.most_common()]
        for value in values:
            if value not in counts:
                continue
            label = (label_map or {}).get(value, value)
            combo.addItem(f"{label}（{counts[value]} 条）", value)

    # ------------------------------------------------------------ 交互
    def _apply_preset(self, name: str) -> None:
        values = PRESETS.get(name, {})
        self._applying = True
        try:
            self._set_data(self.combo_category, values.get("category", ""))
            self._set_data(self.combo_level, values.get("level", ""))
            self._set_data(self.combo_channel, values.get("channel", ""))
            self._set_data(self.combo_source, values.get("source_type", ""))
            self.edit_keyword.clear()
        finally:
            self._applying = False
        self._emit_changed()

    @staticmethod
    def _set_data(combo: QComboBox, value: str) -> None:
        idx = combo.findData(value)
        combo.setCurrentIndex(idx if idx >= 0 else 0)

    def _emit_changed(self, *_args) -> None:
        if not self._applying:
            self.changed.emit()

    # ------------------------------------------------------------ 筛选
    def apply(self, rows: list[dict] | None = None) -> list[dict]:
        source = self._rows if rows is None else rows
        category = self.combo_category.currentData()
        level = self.combo_level.currentData()
        channel = self.combo_channel.currentData()
        source_type = self.combo_source.currentData()
        keyword = self.edit_keyword.text().strip()

        result = []
        for row in source:
            if category and row.get("category") != category:
                continue
            if level and row.get("risk_level") != level:
                continue
            if channel and row.get("channel") != channel:
                continue
            if source_type and row.get("source_type") != source_type:
                continue
            if keyword:
                haystack = " ".join(str(row.get(k) or "") for k in
                                    ("title", "raw_text", "clean_text", "hit_words"))
                if keyword not in haystack:
                    continue
            result.append(row)
        return result

    def summary(self) -> str:
        parts = []
        for label, combo in (
            ("类别", self.combo_category), ("等级", self.combo_level),
            ("频道", self.combo_channel), ("来源", self.combo_source),
        ):
            value = combo.currentData()
            if value:
                parts.append(f"{label}={value}")
        keyword = self.edit_keyword.text().strip()
        if keyword:
            parts.append(f"关键词={keyword}")
        return "、".join(parts) if parts else "不限制类型"
