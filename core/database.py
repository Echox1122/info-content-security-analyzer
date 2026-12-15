"""数据存取层：SQLite（默认）与 MySQL（可选）的统一入口。"""

from __future__ import annotations

import csv
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Any, Iterable, Sequence

from config.settings import FIELD_LABELS

SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS records (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    dedup_hash    TEXT UNIQUE,
    source_type   TEXT NOT NULL,
    source_name   TEXT,
    source_url    TEXT,
    crawl_time    TEXT,
    channel       TEXT,
    title         TEXT,
    raw_text      TEXT,
    clean_text    TEXT,
    token_count   INTEGER DEFAULT 0,
    category      TEXT,
    risk_score    INTEGER DEFAULT 0,
    risk_level    TEXT,
    hit_words     TEXT,
    sentiment     REAL,
    reasons       TEXT,
    regex_hits    TEXT,
    explain       TEXT,
    analyzed      INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_records_level    ON records(risk_level);
CREATE INDEX IF NOT EXISTS idx_records_category ON records(category);
CREATE INDEX IF NOT EXISTS idx_records_channel  ON records(channel);
CREATE INDEX IF NOT EXISTS idx_records_time     ON records(crawl_time);
"""

SCHEMA_MYSQL = """
CREATE TABLE IF NOT EXISTS records (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    dedup_hash    VARCHAR(64) UNIQUE,
    source_type   VARCHAR(20) NOT NULL,
    source_name   VARCHAR(120),
    source_url    VARCHAR(500),
    crawl_time    VARCHAR(32),
    channel       VARCHAR(40),
    title         VARCHAR(300),
    raw_text      LONGTEXT,
    clean_text    LONGTEXT,
    token_count   INT DEFAULT 0,
    category      VARCHAR(40),
    risk_score    INT DEFAULT 0,
    risk_level    VARCHAR(10),
    hit_words     VARCHAR(500),
    sentiment     DOUBLE,
    reasons       TEXT,
    regex_hits    VARCHAR(500),
    explain       VARCHAR(300),
    analyzed      INT DEFAULT 0,
    INDEX idx_records_level (risk_level),
    INDEX idx_records_category (category)
) CHARACTER SET utf8mb4;
"""

COLUMNS = [
    "dedup_hash", "source_type", "source_name", "source_url", "crawl_time",
    "channel", "title", "raw_text", "clean_text", "token_count", "category",
    "risk_score", "risk_level", "hit_words", "sentiment", "reasons",
    "regex_hits", "explain", "analyzed",
]

# 新增字段的迁移定义：(列名, 类型)
MIGRATIONS = [
    ("reasons", "TEXT"),
    ("regex_hits", "TEXT"),
    ("explain", "TEXT"),
]

EXPORT_COLUMNS = COLUMNS


class DatabaseError(RuntimeError):
    """数据库操作失败。"""


class Database:
    """封装连接、建表、写入、查询与导出。

    SQLite 开箱即用；MySQL 需要安装 pymysql 并预先建好数据库。
    """

    def __init__(self, db_type: str = "sqlite", path: str | Path | None = None,
                 host: str = "127.0.0.1", port: int = 3306,
                 user: str = "root", password: str = "",
                 database: str = "content_security"):
        self.db_type = db_type
        self.path = Path(path) if path else None
        self.host = host
        self.port = int(port)
        self.user = user
        self.password = password
        self.database = database

    # ------------------------------------------------------------------ 连接
    @property
    def is_sqlite(self) -> bool:
        return self.db_type == "sqlite"

    def describe(self) -> str:
        if self.is_sqlite:
            return f"SQLite · {self.path}"
        return f"MySQL · {self.user}@{self.host}:{self.port}/{self.database}"

    def connect(self):
        if self.is_sqlite:
            if self.path is None:
                raise DatabaseError("未指定 SQLite 数据库文件路径")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.path), timeout=15)
            conn.row_factory = sqlite3.Row
            return conn
        try:
            import pymysql
        except ImportError as exc:
            raise DatabaseError(
                "MySQL 连接需要先安装 pymysql：pip install pymysql -i "
                "https://mirrors.aliyun.com/pypi/simple"
            ) from exc
        return pymysql.connect(
            host=self.host, port=self.port, user=self.user,
            password=self.password, database=self.database,
            charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
        )

    def test(self) -> str:
        """连通性测试，返回可显示的描述。"""
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
        finally:
            conn.close()
        return self.describe()

    def init_schema(self) -> None:
        """建表并对旧库补齐新增列（幂等，可重复调用）。"""
        conn = self.connect()
        try:
            script = SCHEMA_SQLITE if self.is_sqlite else SCHEMA_MYSQL
            if self.is_sqlite:
                conn.executescript(script)
                # 兼容旧库：CREATE TABLE IF NOT EXISTS 不会补列，需逐列检查
                existing = {r[1] for r in conn.execute("PRAGMA table_info(records)")}
                for name, coltype in MIGRATIONS:
                    if name not in existing:
                        conn.execute(f"ALTER TABLE records ADD COLUMN {name} {coltype}")
                for stmt in [
                    "CREATE INDEX IF NOT EXISTS idx_records_level ON records(risk_level)",
                    "CREATE INDEX IF NOT EXISTS idx_records_category ON records(category)",
                    "CREATE INDEX IF NOT EXISTS idx_records_channel ON records(channel)",
                    "CREATE INDEX IF NOT EXISTS idx_records_time ON records(crawl_time)",
                ]:
                    conn.execute(stmt)
                conn.commit()
            else:
                with conn.cursor() as cur:
                    for stmt in [s.strip() for s in script.split(";") if s.strip()]:
                        cur.execute(stmt)
                    cur.execute("SHOW COLUMNS FROM records")
                    existing = {row["Field"] for row in cur.fetchall()}
                    for name, coltype in MIGRATIONS:
                        if name not in existing:
                            cur.execute(f"ALTER TABLE records ADD COLUMN {name} {coltype}")
        finally:
            conn.close()

    # ------------------------------------------------------------------ 写入
    def _placeholder(self) -> str:
        return "?" if self.is_sqlite else "%s"

    def insert_records(self, records: Iterable[dict]) -> int:
        """批量写入，dedup_hash 重复的记录自动跳过。返回真正新增条数。"""
        rows = [tuple(r.get(c) for c in COLUMNS) for r in records]
        if not rows:
            return 0
        before = self.count()
        conn = self.connect()
        try:
            if self.is_sqlite:
                sql = (
                    f"INSERT OR IGNORE INTO records ({','.join(COLUMNS)}) "
                    f"VALUES ({','.join(['?'] * len(COLUMNS))})"
                )
                with conn:
                    conn.executemany(sql, rows)
            else:
                ph = ",".join(["%s"] * len(COLUMNS))
                sql = (
                    f"INSERT IGNORE INTO records ({','.join(COLUMNS)}) VALUES ({ph})"
                )
                with conn.cursor() as cur:
                    cur.executemany(sql, rows)
        finally:
            conn.close()
        return self.count() - before

    def update_analysis(self, record_id: int, payload: dict) -> None:
        fields = ["clean_text", "token_count", "category", "risk_score",
                  "risk_level", "hit_words", "sentiment", "reasons",
                  "regex_hits", "explain", "analyzed"]
        ph = self._placeholder()
        sql = (f"UPDATE records SET {', '.join(f'{f}={ph}' for f in fields)} "
               f"WHERE id={ph}")
        values = [payload.get(f) for f in fields] + [record_id]
        conn = self.connect()
        try:
            if self.is_sqlite:
                with conn:
                    conn.execute(sql, values)
            else:
                with conn.cursor() as cur:
                    cur.execute(sql, values)
        finally:
            conn.close()

    # ------------------------------------------------------------------ 查询
    def count(self) -> int:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM records")
            row = cur.fetchone()
            return int(row[0] if self.is_sqlite else list(row.values())[0])
        finally:
            conn.close()

    def count_unanalyzed(self) -> int:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM records WHERE analyzed=0")
            row = cur.fetchone()
            return int(row[0] if self.is_sqlite else list(row.values())[0])
        finally:
            conn.close()

    def fetch_unanalyzed(self, limit: int = 5000) -> list[dict]:
        return self._select(
            "SELECT * FROM records WHERE analyzed=0 ORDER BY id LIMIT " + str(int(limit))
        )

    def source_urls(self) -> set[str]:
        """库内已有来源链接集合：采集时据此跳过已入库地址（增量、省请求）。"""
        rows = self._select(
            "SELECT source_url FROM records WHERE source_url IS NOT NULL AND source_url<>''"
        )
        return {r["source_url"] for r in rows if r.get("source_url")}

    def query(self, keyword: str = "", level: str = "", category: str = "",
              limit: int = 500) -> list[dict]:
        where, params = [], []
        ph = self._placeholder()
        if keyword:
            where.append(f"(title LIKE {ph} OR raw_text LIKE {ph} OR hit_words LIKE {ph})")
            kw = f"%{keyword}%"
            params += [kw, kw, kw]
        if level:
            where.append(f"risk_level={ph}")
            params.append(level)
        if category:
            where.append(f"category={ph}")
            params.append(category)
        sql = "SELECT * FROM records"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += f" ORDER BY id DESC LIMIT {int(limit)}"
        return self._select(sql, params)

    def _select(self, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(sql, list(params))
            rows = cur.fetchall()
        finally:
            conn.close()
        return [dict(r) if not self.is_sqlite else dict(r) for r in rows]

    def stats(self) -> dict:
        """汇总：总数、已分析、等级分布、类别分布、频道分布。"""
        total = self.count()
        analyzed = total - self.count_unanalyzed()
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT risk_level, COUNT(*) FROM records "
                        "WHERE analyzed=1 GROUP BY risk_level")
            levels = {(r[0] if self.is_sqlite else r["risk_level"]):
                      (r[1] if self.is_sqlite else r["COUNT(*)"]) for r in cur.fetchall()}
            cur.execute("SELECT category, COUNT(*) FROM records "
                        "WHERE analyzed=1 GROUP BY category")
            cats = {(r[0] if self.is_sqlite else r["category"]):
                    (r[1] if self.is_sqlite else r["COUNT(*)"]) for r in cur.fetchall()}
            cur.execute("SELECT channel, COUNT(*) FROM records "
                        "WHERE channel IS NOT NULL AND channel<>'' GROUP BY channel")
            chans = {(r[0] if self.is_sqlite else r["channel"]):
                     (r[1] if self.is_sqlite else r["COUNT(*)"]) for r in cur.fetchall()}
        finally:
            conn.close()
        return {"total": total, "analyzed": analyzed, "levels": levels,
                "categories": cats, "channels": chans}

    def clear(self) -> None:
        conn = self.connect()
        try:
            if self.is_sqlite:
                with conn:
                    conn.execute("DELETE FROM records")
                    conn.execute("DELETE FROM sqlite_sequence WHERE name='records'")
            else:
                with conn.cursor() as cur:
                    cur.execute("TRUNCATE TABLE records")
        finally:
            conn.close()

    def delete_ids(self, ids: Sequence[Any]) -> int:
        """按主键批量删除，返回实际删除条数。"""
        ids = list(ids)
        if not ids:
            return 0
        marks = ",".join([self._placeholder()] * len(ids))
        sql = f"DELETE FROM records WHERE id IN ({marks})"
        conn = self.connect()
        try:
            if self.is_sqlite:
                with conn:
                    cur = conn.execute(sql, ids)
                    return cur.rowcount
            with conn.cursor() as cur:
                cur.execute(sql, ids)
                return cur.rowcount
        finally:
            conn.close()

    def backup(self) -> Path:
        """备份 SQLite 数据库文件，返回备份路径。"""
        if not self.is_sqlite or self.path is None:
            raise DatabaseError("只有 SQLite 支持自动文件备份，请先手动备份当前数据库")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        target = self.path.with_name(f"{self.path.stem}.bak_{stamp}{self.path.suffix}")
        shutil.copy2(self.path, target)
        return target

    # ------------------------------------------------------------------ 导出
    @staticmethod
    def _zh_header(cols: list[str]) -> list[str]:
        """导出表头转中文（未知字段保留原名）。"""
        return [FIELD_LABELS.get(c, c) for c in cols]

    def export_csv(self, path: str | Path) -> int:
        rows = self._select("SELECT * FROM records ORDER BY id")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            header = self._zh_header(["id"] + EXPORT_COLUMNS)
            writer.writerow(header)
            for r in rows:
                writer.writerow([r.get(h, "") for h in ["id"] + EXPORT_COLUMNS])
        return len(rows)

    def export_csv_rows(self, rows: list[dict], path: str | Path) -> int:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        header = self._zh_header(["id"] + EXPORT_COLUMNS)
        with open(target, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(header)
            for r in rows:
                writer.writerow([r.get(h, "") for h in ["id"] + EXPORT_COLUMNS])
        return len(rows)
