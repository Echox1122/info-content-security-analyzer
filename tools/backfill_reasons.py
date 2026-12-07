"""一次性回填：为旧版本入库的记录补写 reasons / regex_hits / explain。

用法（项目根目录）：
    python tools/backfill_reasons.py

说明：旧库通过自动迁移补齐了新列，但历史记录的三个字段为空。
本脚本重新跑规则引擎，把判定依据写回去，不改动已有的类别/分值/等级。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import DEFAULT_DB, OUTPUT_DIR, SENSITIVE_WORDS, STOPWORDS  # noqa: E402
from core.analyzer import Analyzer  # noqa: E402
from core.database import Database  # noqa: E402
from core.preprocessor import Preprocessor  # noqa: E402


def main() -> int:
    db = Database(path=DEFAULT_DB)
    db.init_schema()
    rows = db.query(limit=100000)
    pending = [r for r in rows if not r.get("reasons")]
    print(f"待回填 {len(pending)} / {len(rows)} 条", flush=True)
    if not pending:
        return 0

    pre = Preprocessor(STOPWORDS, 800)
    ana = Analyzer(SENSITIVE_WORDS)
    t0 = time.time()
    for i, rec in enumerate(pending, 1):
        source = rec.get("clean_text") or rec.get("raw_text") or ""
        result = ana.analyze(source, rec.get("title") or "")
        db.update_analysis(rec["id"], {
            "clean_text": rec.get("clean_text") or "",
            "token_count": rec.get("token_count") or 0,
            "category": rec.get("category") or result["category"],
            "risk_score": rec.get("risk_score") or result["risk_score"],
            "risk_level": rec.get("risk_level") or result["risk_level"],
            "hit_words": rec.get("hit_words") or result["hit_words"],
            "sentiment": rec.get("sentiment"),
            "reasons": "；".join(result["reasons"]),
            "regex_hits": result["regex_hits"],
            "explain": result["explain"],
            "analyzed": 1,
        })
        if i % 100 == 0 or i == len(pending):
            print(f"回填进度 {i}/{len(pending)}", flush=True)
    print(f"耗时 {time.time() - t0:.1f}s", flush=True)

    csv_path = OUTPUT_DIR / "分析结果数据.csv"
    n = db.export_csv(csv_path)
    print(f"CSV 已重新导出：{csv_path}（{n} 条）", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
