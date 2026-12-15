"""按当前词库与规则重新判定库内全部记录（词库改进后用来刷新落库口径）。

用法：
    python tools/reanalyze.py            # 只预览：落库 vs 重算分布对比，不写库
    python tools/reanalyze.py --apply    # 先自动备份，再把重算结果写回全部记录
    python tools/reanalyze.py --db path  # 指定数据库（默认 config.DEFAULT_DB）

与界面“运行分析”的差别：界面只处理 analyzed=0 的新记录；本脚本对已有记录
也重跑预处理（清洗+分词）与规则分析，使"落库口径"与"实时口径"重新一致。
仅修改分析派生字段（clean_text/token_count/category/risk_score/risk_level/
hit_words/sentiment/reasons/regex_hits/explain/analyzed），不动原文与来源字段。
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import (DEFAULT_DB, DEFAULT_MAX_LEN, LEVEL_ORDER,  # noqa: E402
                             SENSITIVE_WORDS, STOPWORDS)
from core.analyzer import Analyzer  # noqa: E402
from core.database import Database  # noqa: E402
from core.preprocessor import Preprocessor  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _dist(counter: Counter) -> str:
    return " / ".join(f"{lv}{counter.get(lv, 0)}" for lv in LEVEL_ORDER)


def main() -> int:
    ap = argparse.ArgumentParser(description="按当前词库重新判定全部记录")
    ap.add_argument("--apply", action="store_true", help="写回数据库（默认只预览）")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在：{db_path}")
        return 1

    db = Database(path=db_path)
    rows = db.query(limit=200000)
    if not rows:
        print("库内暂无记录。")
        return 0

    pre = Preprocessor(STOPWORDS, DEFAULT_MAX_LEN)
    analyzer = Analyzer(SENSITIVE_WORDS)

    stored = Counter((r.get("risk_level") or "无") for r in rows)
    live: Counter = Counter()
    changed = 0
    results: list[tuple[dict, dict, dict]] = []
    for rec in rows:
        cleaned = pre.clean(rec.get("raw_text") or "")
        res = analyzer.analyze(cleaned["clean"], rec.get("title") or "")
        live[res["risk_level"]] += 1
        if (rec.get("risk_level") or "无") != res["risk_level"]:
            changed += 1
        results.append((rec, cleaned, res))

    print(f"共 {len(rows)} 条｜落库口径：{_dist(stored)}｜重算口径：{_dist(live)}｜等级变化 {changed} 条")
    if not args.apply:
        print("预览模式：加 --apply 写回（写前自动备份）。")
        return 0

    print("已备份：", db.backup())
    for i, (rec, cleaned, res) in enumerate(results, 1):
        db.update_analysis(rec["id"], {
            "clean_text": cleaned["clean"],
            "token_count": cleaned["token_count"],
            "category": res["category"],
            "risk_score": res["risk_score"],
            "risk_level": res["risk_level"],
            "hit_words": res["hit_words"],
            "sentiment": res["sentiment"],
            "reasons": "；".join(res["reasons"]),
            "regex_hits": res["regex_hits"],
            "explain": res["explain"],
            "analyzed": 1,
        })
        if i % 100 == 0 or i == len(results):
            print(f"已写回 {i}/{len(results)}")
    print("重分析完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
