"""Excel 浏览版导出：中文表头 + 观感优化，供界面与脚本共用。

与规范 CSV（英文键名、数据真值）并列：CSV 用于作业提交与逐字段核对，
本模块生成的 xlsx 用于 Excel/WPS 展示，数据内容一致，仅优化观感。

观感优化：
  1. 中文表头（第一行）
  2. 合理列宽 —— 表头不挤、URL 完整显示
  3. 正文换行替换为 ⏎ 单行，避免撑高行
  4. 空值（命中词/正则）填 —
  5. 冻结首行 + 自动筛选 + 风险等级配色
  6. sentiment 列批注说明算法局限
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# 字段顺序与中文表头（键名 -> 中文）
HEADERS: list[tuple[str, str]] = [
    ("id", "编号"),
    ("dedup_hash", "去重指纹"),
    ("source_type", "来源类型"),
    ("source_name", "来源名称"),
    ("source_url", "来源地址"),
    ("crawl_time", "采集时间"),
    ("channel", "频道"),
    ("title", "标题"),
    ("raw_text", "原始正文"),
    ("clean_text", "清洗正文"),
    ("token_count", "有效词数"),
    ("category", "内容类别"),
    ("risk_score", "风险分"),
    ("risk_level", "风险等级"),
    ("hit_words", "命中词"),
    ("sentiment", "情感(正面概率)"),
    ("reasons", "判定依据"),
    ("regex_hits", "正则特征"),
    ("explain", "判定结论"),
    ("analyzed", "已分析"),
]

WIDTHS = {
    "id": 8, "dedup_hash": 34, "source_type": 12, "source_name": 14,
    "source_url": 46, "crawl_time": 20, "channel": 12, "title": 36,
    "raw_text": 52, "clean_text": 52, "token_count": 12, "category": 14,
    "risk_score": 11, "risk_level": 12, "hit_words": 30, "sentiment": 20,
    "reasons": 62, "regex_hits": 22, "explain": 36, "analyzed": 11,
}
MULTILINE_COLS = {"raw_text", "clean_text"}
EMPTY_COLS = {"hit_words", "regex_hits"}
LEVEL_FILL = {
    "高": "FCE4E4", "中": "FDECDD", "低": "E3F0FC", "无": "E4F5EA",
}
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)


def export_excel(rows: list[dict], path: str | Path) -> int:
    """把记录列表导出为中文表头的 Excel 浏览版，返回导出行数。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "分析结果"
    ws.append([cn for _, cn in HEADERS])

    for r in rows:
        line: list[str] = []
        for key, _ in HEADERS:
            v = r.get(key) or ""
            if key in MULTILINE_COLS:
                v = str(v).replace("\r\n", "\n").replace("\n", " ⏎ ")
            if key in EMPTY_COLS and not str(v).strip():
                v = "—"
            line.append(str(v))
        ws.append(line)

    # 表头样式 + 列宽
    for i, (key, _) in enumerate(HEADERS, 1):
        cell = ws.cell(row=1, column=i)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = WIDTHS.get(key, 16)

    # 冻结首行 + 自动筛选
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # 风险等级配色
    level_idx = next((i for i, (k, _) in enumerate(HEADERS, 1) if k == "risk_level"), None)
    if level_idx:
        for row in range(2, len(rows) + 2):
            cell = ws.cell(row=row, column=level_idx)
            color = LEVEL_FILL.get(str(cell.value))
            if color:
                cell.fill = PatternFill("solid", fgColor=color)

    # sentiment 列批注
    sent_idx = next((i for i, (k, _) in enumerate(HEADERS, 1) if k == "sentiment"), None)
    if sent_idx:
        ws.cell(row=1, column=sent_idx).comment = Comment(
            "正面概率(0-1)，由 snownlp 计算。新闻多为客观陈述，"
            "该值普遍接近 1，区分度低，属已知局限；不参与风险评分。",
            "系统说明",
        )

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    wb.save(target)
    return len(rows)
