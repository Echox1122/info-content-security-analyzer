"""一次性数据清洗：彻底清除二次编码乱码（2026-12-07）。

背景：采集器早期用 requests.apparent_encoding 猜码，部分中国新闻网视频页
被按 cp1252 解码成 "ã\x80\x80çḊ..." 形式的二次编码乱码。上一轮清洗只处理了
当时发现的记录，复核后仍有 51 条残留（标题+正文均乱码；另有若干含乘号 ×
的正常记录是误报，不在处理范围）。

处理策略：
  1. 严格判据定位真乱码：latin 扩展区字符（含 U+00C0-024F、U+1E00-1EFF）
     绝对数量 >= 20，避免把含 "×" 的正常新闻误判为乱码。
  2. 可还原者（UTF-8-as-latin-1，encode('latin-1').decode('utf-8') 成功且含中文）
     → 还原标题与正文，重跑预处理与分析，回写全部派生字段。
  3. 不可还原者（多层编码损坏）→ 直接删除该记录。
  4. 重新导出 CSV 与离线副本。

用法（项目根目录）：python tools/clean_garbled_final.py
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import (DEFAULT_DB, OUTPUT_DIR, SENSITIVE_WORDS,  # noqa: E402
                             STOPWORDS, ensure_dirs)
from core.analyzer import Analyzer  # noqa: E402
from core.database import Database  # noqa: E402
from core.preprocessor import Preprocessor  # noqa: E402

LATIN_RE = re.compile(r"[\u00c0-\u024f\u1e00-\u1eff]")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def latin_count(s: str) -> int:
    return len(LATIN_RE.findall(s or ""))


def is_garbled(s: str) -> bool:
    """严格判据：latin 扩展字符绝对数量 >= 20 视为乱码。"""
    return latin_count(s) >= 20


def restore(s: str) -> str | None:
    """逆向还原 UTF-8-as-latin-1 乱码，失败返回 None。"""
    if not is_garbled(s):
        return s
    try:
        fixed = s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return None
    if not CJK_RE.search(fixed) or is_garbled(fixed):
        return None
    return fixed


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main() -> int:
    ensure_dirs()
    conn = sqlite3.connect(str(DEFAULT_DB))
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM records")]
    bad = [r for r in rows if is_garbled(r.get("title") or "")
           or is_garbled(r.get("raw_text") or "")]
    log(f"严格判据检出乱码 {len(bad)} 条")

    pre = Preprocessor(STOPWORDS, 800)
    ana = Analyzer(SENSITIVE_WORDS)

    restored_ids, delete_ids = [], []
    for r in bad:
        title = restore(r.get("title") or "")
        raw = restore(r.get("raw_text") or "")
        if title is None or raw is None:
            delete_ids.append(r["id"])
            continue
        cleaned = pre.clean(raw)
        result = ana.analyze(cleaned["clean"], title)
        conn.execute(
            "UPDATE records SET title=?, raw_text=?, clean_text=?, token_count=?, "
            "category=?, risk_score=?, risk_level=?, hit_words=?, sentiment=?, "
            "reasons=?, regex_hits=?, explain=?, analyzed=1 WHERE id=?",
            (title, raw, cleaned["clean"], cleaned["token_count"],
             result["category"], result["risk_score"], result["risk_level"],
             result["hit_words"], result["sentiment"], "；".join(result["reasons"]),
             result["regex_hits"], result["explain"], r["id"]),
        )
        restored_ids.append(r["id"])

    with conn:
        pass
    conn.commit()
    log(f"还原并重分析 {len(restored_ids)} 条，删除 {len(delete_ids)} 条")

    if delete_ids:
        placeholders = ",".join("?" for _ in delete_ids)
        conn.execute(f"DELETE FROM records WHERE id IN ({placeholders})", delete_ids)
        conn.commit()
        log(f"已删除不可还原记录 {len(delete_ids)} 条：{delete_ids}")

    # 校验：库内不应再有乱码
    remain = [r["id"] for r in conn.execute("SELECT id,title,raw_text FROM records")
              if is_garbled(r["title"] or "") or is_garbled(r["raw_text"] or "")]
    total = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
    log(f"清洗后校验：剩余乱码 {len(remain)} 条，总数 {total} 条")
    conn.close()

    if remain:
        log(f"警告：仍有乱码记录 {remain}")
        return 1

    # 重新导出 CSV
    db = Database(path=DEFAULT_DB)
    n = db.export_csv(OUTPUT_DIR / "分析结果数据.csv")
    log(f"CSV 已重新导出：{n} 条")

    # 重建离线副本
    conn = sqlite3.connect(str(DEFAULT_DB))
    conn.row_factory = sqlite3.Row
    all_rows = [dict(r) for r in conn.execute("SELECT * FROM records ORDER BY id")]
    conn.close()
    seed = ROOT / "data" / "seed_records.jsonl"
    with open(seed, "w", encoding="utf-8") as fh:
        for rec in all_rows:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log(f"离线副本已重建：{seed}（{len(all_rows)} 条）")

    stats = db.stats()
    log(f"最终等级分布：{stats['levels']}")
    log(f"最终类别分布：{stats['categories']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
