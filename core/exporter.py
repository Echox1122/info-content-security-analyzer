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

from config.settings import FIELD_LABELS

# 导出字段顺序（中文表头取自 settings.FIELD_LABELS，与 CSV 导出共用一份映射）
EXPORT_ORDER: list[str] = [
    "id", "dedup_hash", "source_type", "source_name", "source_url",
    "crawl_time", "channel", "title", "raw_text", "clean_text",
    "token_count", "category", "risk_score", "risk_level", "hit_words",
    "sentiment", "reasons", "regex_hits", "explain", "analyzed",
]
HEADERS: list[tuple[str, str]] = [(k, FIELD_LABELS.get(k, k)) for k in EXPORT_ORDER]
# 反向映射：中文表头 -> 字段名。兼容两类输入：数据库 rows（英文键）
# 与导出 CSV 再读入的 rows（中文键，DictReader 以表头为键）。
_BY_CN = {cn: key for key, cn in HEADERS}


def _pick(r: dict, key: str, cn: str):
    """优先英文键取值，取不到再按中文表头取值。"""
    if key in r:
        return r[key]
    return r.get(cn)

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
        for key, cn in HEADERS:
            v = _pick(r, key, cn) or ""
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
