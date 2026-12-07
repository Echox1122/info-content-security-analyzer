"""一次性清洗：修复采集时编码误判产生的乱码记录。

用法（项目根目录）：
    python tools/fix_garbled.py

原理：常见的 "åäº¬" 是 UTF-8 字节被按 latin-1 解码的结果，
可用 encode('latin-1').decode('utf-8') 逆向还原。修复失败的记录标记待人工删除。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import DEFAULT_DB, OUTPUT_DIR  # noqa: E402
from core.database import Database  # noqa: E402


def looks_garbled(s: str) -> bool:
    return bool(re.search(r"[\u00c0-\u024f]{3,}", s or ""))


def repair(s: str) -> str | None:
    """逆向还原 UTF-8-as-latin1 乱码，失败返回 None。"""
    if not looks_garbled(s):
        return s
    try:
        fixed = s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return None
    # 还原后应包含中文且不再有大量 latin 扩展字符
    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", fixed))
    still_garbage = looks_garbled(fixed)
    return fixed if has_cjk and not still_garbage else None


def main() -> int:
    db = Database(path=DEFAULT_DB)
    rows = db.query(limit=100000)
    bad = [r for r in rows if looks_garbled(r.get("title") or "")
           or looks_garbled(r.get("raw_text") or "")]
    print(f"发现乱码记录 {len(bad)} 条", flush=True)

    fixed_count = 0
    failed_ids = []
    for r in bad:
        title = repair(r.get("title") or "")
        raw = repair(r.get("raw_text") or "")
        if title is None or raw is None:
            failed_ids.append(r["id"])
            continue
        db.update_analysis(r["id"], {
            "clean_text": "", "token_count": 0,
            "category": r.get("category") or "正常",
            "risk_score": r.get("risk_score") or 0,
            "risk_level": r.get("risk_level") or "无",
            "hit_words": r.get("hit_words") or "",
            "sentiment": r.get("sentiment"),
            "reasons": r.get("reasons") or "",
            "regex_hits": r.get("regex_hits") or "",
            "explain": r.get("explain") or "",
            "analyzed": r.get("analyzed") or 0,
        })
        # 直接改原始文本字段（不走 update_analysis）
        import sqlite3

        conn = sqlite3.connect(str(DEFAULT_DB))
        with conn:
            conn.execute("UPDATE records SET title=?, raw_text=? WHERE id=?",
                         (title, raw, r["id"]))
        conn.close()
        fixed_count += 1

    print(f"修复成功 {fixed_count} 条，无法自动修复 {len(failed_ids)} 条", flush=True)
    if failed_ids:
        print("无法修复的 ID：", failed_ids[:20], flush=True)

    csv_path = OUTPUT_DIR / "分析结果数据.csv"
    n = db.export_csv(csv_path)
    print(f"CSV 已重新导出：{csv_path}（{n} 条）", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
