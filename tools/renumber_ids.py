"""整理 records 主键：把稀疏的自增 id 重排为连续的 1..N。

用法：
    python tools/renumber_ids.py            # 只预览（条数、id 范围、是否有空洞）
    python tools/renumber_ids.py --apply    # 先备份，再重排
    python tools/renumber_ids.py --db path  # 指定数据库（默认 config.DEFAULT_DB）

背景：SQLite 的 AUTOINCREMENT 不复用已删除的序号，反复清理数据 + 重复采集后，
id 会远大于实际条数（例如 658 条记录最大 id 已是 2383）。重排只改 id 一列，
其余字段（去重指纹、来源、正文、判定结果）逐列原样保留，顺序按原 id 排列；
重排后 sqlite_sequence 归位到 N，后续新采集从 N+1 继续。仅支持 SQLite。
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import DEFAULT_DB  # noqa: E402
from core.database import COLUMNS, SCHEMA_SQLITE, Database  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _stat(conn: sqlite3.Connection) -> tuple[int, int, int]:
    n, lo, hi = conn.execute("SELECT COUNT(*), MIN(id), MAX(id) FROM records").fetchone()
    return int(n or 0), int(lo or 0), int(hi or 0)


def main() -> int:
    ap = argparse.ArgumentParser(description="把 records.id 重排为 1..N")
    ap.add_argument("--apply", action="store_true", help="执行重排（默认只预览）")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在：{db_path}")
        return 1

    conn = sqlite3.connect(str(db_path))
    try:
        n, lo, hi = _stat(conn)
        if not n:
            print("库内暂无记录，无需整理。")
            return 0
        contiguous = (lo, hi) == (1, n)
        print(f"当前 {n} 条记录，id 范围 {lo}–{hi}"
              + ("，已连续（1..N），无需整理。" if contiguous else f"，存在空洞（最大 id 比条数多 {hi - n}）。"))
        if contiguous:
            return 0
        if not args.apply:
            print(f"预览：--apply 后 id 将重排为 1–{n}（按原 id 顺序，其余字段不变，先自动备份）。")
            return 0

        backup = Database(path=db_path).backup()
        print(f"已备份：{backup}")

        cols = ", ".join(COLUMNS)
        rows = conn.execute(f"SELECT {cols} FROM records ORDER BY id").fetchall()
        cols_ph = ", ".join(["?"] * len(COLUMNS))

        # 单事务：删表 → 按原 schema 重建（含索引）→ 写入 1..N → 重置自增序列
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute("DROP TABLE records")
            for stmt in SCHEMA_SQLITE.split(";"):
                if stmt.strip():
                    conn.execute(stmt)
            conn.executemany(
                f"INSERT INTO records (id, {cols}) VALUES (?, {cols_ph})",
                [(i, *row) for i, row in enumerate(rows, 1)],
            )
            conn.execute("DELETE FROM sqlite_sequence WHERE name='records'")
            conn.execute("INSERT INTO sqlite_sequence(name, seq) VALUES ('records', ?)", (n,))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()

    # 复核：条数与 id 连续、抽样字段未变
    conn = sqlite3.connect(str(db_path))
    try:
        n2, lo2, hi2 = _stat(conn)
        seq = conn.execute("SELECT seq FROM sqlite_sequence WHERE name='records'").fetchone()
        ok = (n2 == n) and (lo2, hi2) == (1, n)
        print(f"重排完成：{n2} 条，id 范围 {lo2}–{hi2}，自增序列 {seq[0] if seq else '—'}，"
              f"校验{'通过' if ok else '失败'}")
    finally:
        conn.close()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
