"""补数：清洗乱码后，抓取干净新闻补齐到目标条数（不清空已有数据）。

用法（项目根目录）：python tools/replenish_dataset.py --target 834

采集器已内置严格编码判断与乱码过滤，新抓记录不会再引入二次编码乱码。
仅入库 not-in 库的新记录（靠 dedup_hash 唯一约束去重）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import (DEFAULT_DB, OUTPUT_DIR, SENSITIVE_WORDS,  # noqa: E402
                             STOPWORDS, ensure_dirs)
from core.analyzer import Analyzer  # noqa: E402
from core.collector import Collector  # noqa: E402
from core.database import Database  # noqa: E402
from core.preprocessor import Preprocessor  # noqa: E402
from tools.build_dataset import enrich  # noqa: E402


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=834, help="目标总条数")
    ap.add_argument("--pages", type=int, default=12, help="最多抓取页数")
    args = ap.parse_args()

    ensure_dirs()
    db = Database(path=DEFAULT_DB)
    db.init_schema()
    before = db.count()
    log(f"当前 {before} 条，目标 {args.target} 条，需补 {max(0, args.target - before)} 条")

    if before >= args.target:
        log("已达到目标，无需补数")
        return 0

    collector = Collector(delay=0.05)
    news = collector.crawl_news(pages=args.pages, fetch_body=True,
                                progress=lambda d, t, m: None)
    log(f"抓取到 {len(news)} 条候选新闻")

    existing = {r["dedup_hash"] for r in db.query(limit=100000)}
    fresh = [r for r in news if r["dedup_hash"] not in existing]
    need = args.target - before
    fresh = fresh[:need]
    log(f"去重后待补 {len(fresh)} 条")

    pre = Preprocessor(STOPWORDS, 800)
    ana = Analyzer(SENSITIVE_WORDS)
    enrich(fresh, pre, ana)

    added = db.insert_records(fresh)
    total = db.count()
    log(f"入库新增 {added} 条，当前总计 {total} 条")

    db.export_csv(OUTPUT_DIR / "分析结果数据.csv")
    log(f"CSV 已导出（{total} 条）")

    conn = db.connect()
    all_rows = [dict(r) for r in conn.execute("SELECT * FROM records ORDER BY id")]
    conn.close()
    seed = ROOT / "data" / "seed_records.jsonl"
    with open(seed, "w", encoding="utf-8") as fh:
        for rec in all_rows:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log(f"离线副本已重建（{len(all_rows)} 条）")

    stats = db.stats()
    log(f"最终等级分布：{stats['levels']}")
    log(f"最终类别分布：{stats['categories']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
