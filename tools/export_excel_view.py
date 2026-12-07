"""导出 Excel 浏览版（中文表头）：从主 CSV 生成，不改数据真值。

用法（项目根目录）：python tools/export_excel_view.py

主 CSV（output/分析结果数据.csv）是数据真值，供作业提交与核对。
本脚本另生成 output/分析结果数据_浏览版.xlsx，中文表头 + 观感优化，供展示。
导出逻辑在 core/exporter.py，界面"导出 Excel"按钮复用同一实现。
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import OUTPUT_DIR  # noqa: E402
from core.exporter import export_excel  # noqa: E402

SRC = OUTPUT_DIR / "分析结果数据.csv"
DST = OUTPUT_DIR / "分析结果数据_浏览版.xlsx"


def main() -> None:
    with open(SRC, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    n = export_excel(rows, DST)
    print(f"Excel 浏览版已导出：{DST}（{n} 行，中文表头）")


if __name__ == "__main__":
    main()
