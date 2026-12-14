"""无界面导出五张图表 PNG（与界面"导出图表"按钮同一实现）。

用法（项目根目录）：python tools/export_charts.py
输出：output/charts/ 下五张 200 DPI PNG（频道分布/风险等级/高频词/词云/频道风险构成）
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import DEFAULT_DB, OUTPUT_DIR  # noqa: E402
from core.charts import CHARTS  # noqa: E402
from core.database import Database  # noqa: E402


def main() -> None:
    db = Database(path=DEFAULT_DB)
    rows = db.query(limit=100000)
    analyzed = [r for r in rows if r.get("analyzed")]
    target = OUTPUT_DIR / "charts"
    target.mkdir(parents=True, exist_ok=True)
    for key, (name, fn) in CHARTS.items():
        fig = fn(analyzed)
        out = target / f"{name}.png"
        fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
        print(f"已导出 {out}")
    print(f"共 {len(CHARTS)} 张，基于 {len(analyzed)} 条已分析记录")


if __name__ == "__main__":
    main()
