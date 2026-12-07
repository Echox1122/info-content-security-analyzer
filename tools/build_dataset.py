"""构建演示数据集：抓取真实新闻 + 导入测试样本，全量预处理与分析后入库。

用法（在项目根目录执行）：
    python tools/build_dataset.py --pages 5
    python tools/build_dataset.py --reset --pages 5
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import (DEFAULT_DB, OUTPUT_DIR, SAMPLE_DIR,  # noqa: E402
                             SENSITIVE_WORDS, STOPWORDS, ensure_dirs)
from core.analyzer import Analyzer  # noqa: E402
from core.collector import Collector  # noqa: E402
from core.database import Database  # noqa: E402
from core.preprocessor import Preprocessor  # noqa: E402


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def enrich(records: list[dict], pre: Preprocessor, ana: Analyzer) -> list[dict]:
    total = len(records)
    for i, rec in enumerate(records, 1):
        cleaned = pre.clean(rec.get("raw_text") or "")
        result = ana.analyze(cleaned["clean"], rec.get("title") or "")
        rec.update({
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
        if i % 50 == 0 or i == total:
            log(f"分析进度 {i}/{total}")
    return records


def main() -> int:
    ap = argparse.ArgumentParser(description="构建内容安全分析演示数据集")
    ap.add_argument("--pages", type=int, default=5, help="抓取的滚动新闻页数，每页约 110 条")
    ap.add_argument("--limit", type=int, default=0, help="限制新闻条数，0 表示不限制")
    ap.add_argument("--no-body", action="store_true", help="只抓标题，不抓正文（更快）")
    ap.add_argument("--reset", action="store_true", help="清空已有数据后重建")
    args = ap.parse_args()

    ensure_dirs()
    db = Database(path=DEFAULT_DB)
    db.init_schema()
    if args.reset:
        db.clear()
        log("已清空旧数据")

    collector = Collector()
    limit = args.limit or None
    log(f"开始抓取中国新闻网滚动新闻，共 {args.pages} 页")
    news = collector.crawl_news(
        pages=args.pages, limit=limit, fetch_body=not args.no_body,
        progress=lambda d, t, m: log(m) if d in (0, t) or d % 100 == 0 else None,
    )
    log(f"新闻采集完成：{len(news)} 条")

    samples = []
    sample_file = SAMPLE_DIR / "演示样本.csv"
    if sample_file.exists():
        samples = collector.import_file(sample_file)
        log(f"测试样本导入：{len(samples)} 条")

    merged, seen = [], set()
    for rec in news + samples:
        h = rec["dedup_hash"]
        if h in seen:
            continue
        seen.add(h)
        merged.append(rec)
    log(f"去重后待处理 {len(merged)} 条")

    pre = Preprocessor(STOPWORDS, 800)
    ana = Analyzer(SENSITIVE_WORDS)
    t0 = time.time()
    enrich(merged, pre, ana)
    log(f"预处理与分析耗时 {time.time() - t0:.1f}s")

    inserted = db.insert_records(merged)
    total = db.count()
    log(f"入库新增 {inserted} 条，当前总计 {total} 条")

    csv_path = OUTPUT_DIR / "分析结果数据.csv"
    rows = db.export_csv(csv_path)
    log(f"CSV 已导出：{csv_path}（{rows} 条）")

    seed = ROOT / "data" / "seed_records.jsonl"
    with open(seed, "w", encoding="utf-8") as fh:
        for rec in merged:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log(f"离线数据副本：{seed}")

    stats = db.stats()
    log(f"等级分布：{stats['levels']}")
    log(f"类别分布：{stats['categories']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
