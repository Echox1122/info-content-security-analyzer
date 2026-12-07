"""导出 Excel 浏览版：只优化观感，不改动主 CSV 的数据真值。

用法（项目根目录）：python tools/export_excel_view.py

主 CSV（output/分析结果数据.csv）保持原样，供作业提交与数据核对。
本脚本另生成 output/分析结果数据_浏览版.xlsx，用于答辩展示：
  1. 设置合理列宽 —— 表头不挤、URL 完整显示，消除 "####"
  2. 正文换行替换为单行标记 ⏎ —— 行高恢复正常
  3. 空值（命中词/正则）填占位符 —
  4. 冻结首行 + 自动筛选 + 等级配色
  5. sentiment 列加批注说明"新闻文体普遍接近 1，不参与评分"
"""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "output" / "分析结果数据.csv"
DST = ROOT / "output" / "分析结果数据_浏览版.xlsx"

# 列宽（按字段名）
WIDTHS = {
    "id": 7, "dedup_hash": 34, "source_type": 12, "source_name": 14,
    "source_url": 46, "crawl_time": 20, "channel": 10, "title": 34,
    "raw_text": 52, "clean_text": 52, "token_count": 12, "category": 12,
    "risk_score": 11, "risk_level": 11, "hit_words": 30, "sentiment": 20,
    "reasons": 62, "regex_hits": 22, "explain": 36, "analyzed": 11,
}
# 多行动作替换为单行标记，避免 Excel 撑高行
MULTILINE_COLS = {"raw_text", "clean_text"}
# 空值占位符
EMPTY_COLS = {"hit_words", "regex_hits"}
# 风险等级配色（浅色底，深色字）
LEVEL_FILL = {
    "高": "FCE4E4", "中": "FDECDD", "低": "E3F0FC", "无": "E4F5EA",
}
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)


def main() -> None:
    with open(SRC, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        headers = reader.fieldnames or []
        rows = list(reader)

    wb = Workbook()
    ws = wb.active
    ws.title = "分析结果"
    ws.append(headers)

    for r in rows:
        out = []
        for h in headers:
            v = r.get(h) or ""
            if h in MULTILINE_COLS:
                v = v.replace("\r\n", "\n").replace("\n", " ⏎ ")
            if h in EMPTY_COLS and not v.strip():
                v = "—"
            out.append(v)
        ws.append(out)

    # 表头样式 + 列宽
    for i, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=i)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = WIDTHS.get(h, 16)

    # 冻结首行 + 自动筛选
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # 等级配色（按 risk_level 列）
    level_idx = headers.index("risk_level") + 1 if "risk_level" in headers else None
    if level_idx:
        for row in range(2, len(rows) + 2):
            cell = ws.cell(row=row, column=level_idx)
            color = LEVEL_FILL.get(str(cell.value))
            if color:
                cell.fill = PatternFill("solid", fgColor=color)

    # sentiment 列批注（算法局限说明）
    if "sentiment" in headers:
        idx = headers.index("sentiment") + 1
        ws.cell(row=1, column=idx).comment = Comment(
            "正面概率(0-1)，由 snownlp 计算。新闻多为客观陈述，"
            "该值普遍接近 1，区分度低，属已知局限；不参与风险评分。",
            "系统说明",
        )

    wb.save(DST)
    print(f"Excel 浏览版已导出：{DST}（{len(rows)} 行 × {len(headers)} 列）")


if __name__ == "__main__":
    main()
