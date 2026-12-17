"""网页版数据服务层：复用 core 的分析/采集/数据库/图表能力。

仅面向本机 127.0.0.1 演示使用，不引入额外数据库或缓存中间件。
"""

from __future__ import annotations

import csv
import io
import os
import shutil
import tempfile
import threading
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

from config.settings import (APP_NAME, APP_VERSION, BASE_DIR, DATA_DIR,  # noqa: E402
                             DEFAULT_DB, DEFAULT_MAX_LEN, FIELD_LABELS,
                             LEVEL_ORDER, OUTPUT_DIR, SENSITIVE_WORDS, STOPWORDS)
from core import charts  # noqa: E402
from core.analyzer import (Analyzer, CONTEXT_WHITELIST, REGEX_RULES,  # noqa: E402
                           VARIANT_MAP)
from core.collector import Collector  # noqa: E402
from core.database import COLUMNS, Database  # noqa: E402
from core.exporter import export_excel  # noqa: E402
from core.preprocessor import Preprocessor  # noqa: E402

UPLOAD_DIR = DATA_DIR / "uploads"

DB_PATH = Path(os.environ.get("GLAN_DB") or DEFAULT_DB)
DB = Database(path=DB_PATH)
COLLECTOR = Collector()
ANALYZER = Analyzer(SENSITIVE_WORDS)

_DB_READY = False
_DB_LOCK = threading.Lock()

# ------------------------------------------------------------------ 数据库工具


def ensure_db() -> None:
    """首次访问时确保表结构存在（幂等）。"""
    global _DB_READY
    if _DB_READY:
        return
    with _DB_LOCK:
        if _DB_READY:
            return
        DB.init_schema()
        _DB_READY = True


def _clamp_int(value: Any, default: int, lo: int, hi: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = default
    return max(lo, min(hi, n))


_ROWS_CACHE: dict[str, Any] = {}
_ROWS_LOCK = threading.Lock()


def analyzed_rows() -> list[dict]:
    """读取全部已分析记录；按数据库文件 mtime/size 缓存，避免每次重查。"""
    try:
        st = DEFAULT_DB.stat()
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    with _ROWS_LOCK:
        if key is not None and _ROWS_CACHE.get("key") == key:
            return _ROWS_CACHE["rows"]
    rows = DB._select("SELECT * FROM records WHERE analyzed=1 ORDER BY id")
    with _ROWS_LOCK:
        _ROWS_CACHE["key"] = key
        _ROWS_CACHE["rows"] = rows
    return rows


def _level_dict(counter: Counter | dict) -> dict[str, int]:
    return {lv: int(counter.get(lv, 0)) for lv in LEVEL_ORDER}


# ------------------------------------------------------------------ 概览


def meta() -> dict:
    ensure_db()
    stats = DB.stats()
    total = int(stats["total"])
    analyzed = int(stats["analyzed"])
    lex = ANALYZER.lexicon
    filters = {
        "levels": LEVEL_ORDER,
        "categories": sorted((stats["categories"] or {}).keys() - {None}),
        "channels": sorted((stats["channels"] or {}).keys() - {None}),
    }
    return {
        "app_name": APP_NAME,
        "version": APP_VERSION,
        "db": DB.describe(),
        "db_file": str(DB_PATH),
        "db_exists": DB_PATH.exists(),
        "counts": {
            "total": total,
            "analyzed": analyzed,
            "pending": max(0, total - analyzed),
        },
        "lexicon_total": sum(len(v["words"]) for v in lex.values()),
        "filters": filters,
    }


def overview() -> dict:
    ensure_db()
    stats = DB.stats()
    rows = analyzed_rows()
    total = int(stats["total"])
    analyzed = int(stats["analyzed"])
    levels = _level_dict(stats["levels"])

    channel_counter = Counter((r.get("channel") or "未分类") for r in rows)
    category_counter = Counter((r.get("category") or "正常") for r in rows)
    source_counter = Counter((r.get("source_type") or "未知") for r in rows)
    day_counter = Counter((r.get("crawl_time") or "")[:10] for r in rows if r.get("crawl_time"))

    # 有效词数分布（按分词后的有效词数分桶）
    buckets = [("≤100", 0, 100), ("101–200", 101, 200), ("201–400", 201, 400),
               ("401–600", 401, 600), ("601+", 601, 10 ** 9)]
    bucket_counts = []
    for label, lo, hi in buckets:
        bucket_counts.append({
            "label": label,
            "count": sum(1 for r in rows if lo <= int(r.get("token_count") or 0) <= hi),
        })

    tokens = [int(r.get("token_count") or 0) for r in rows]
    avg_tokens = round(sum(tokens) / len(tokens), 1) if tokens else 0
    avg_risk = round(sum(int(r.get("risk_score") or 0) for r in rows) / len(rows), 2) if rows else 0
    avg_sent = [float(r["sentiment"]) for r in rows if r.get("sentiment") is not None]
    avg_sentiment = round(sum(avg_sent) / len(avg_sent), 3) if avg_sent else None

    freq = charts.word_freq(rows, top=12)
    top_words = [{"word": w, "count": c} for w, c in freq.most_common(12)]

    recent = DB._select(
        "SELECT id, title, channel, source_type, category, risk_score, risk_level, crawl_time "
        "FROM records ORDER BY id DESC LIMIT 8"
    )

    return {
        "total": total,
        "analyzed": analyzed,
        "pending": max(0, total - analyzed),
        "levels": levels,
        "categories": [{"name": k, "count": v} for k, v in category_counter.most_common()],
        "channels": [{"name": k, "count": v} for k, v in channel_counter.most_common(12)],
        "sources": [{"name": k, "count": v} for k, v in source_counter.most_common()],
        "daily": [{"date": k, "count": v} for k, v in sorted(day_counter.items())],
        "token_buckets": bucket_counts,
        "avg_tokens": avg_tokens,
        "avg_risk": avg_risk,
        "avg_sentiment": avg_sentiment,
        "top_words": top_words,
        "recent": recent,
        "lexicon_total": sum(len(v["words"]) for v in ANALYZER.lexicon.values()),
        "lexicon_categories": len(ANALYZER.lexicon),
        "channel_count": len(channel_counter),
        "snapshot": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


# ------------------------------------------------------------------ 记录查询


def _where(keyword: str = "", level: str = "", category: str = "",
           channel: str = "") -> tuple[str, list[Any]]:
    where: list[str] = []
    params: list[Any] = []
    keyword = (keyword or "").strip()
    if keyword:
        where.append("(title LIKE ? OR raw_text LIKE ? OR hit_words LIKE ?)")
        kw = f"%{keyword}%"
        params += [kw, kw, kw]
    if level:
        where.append("risk_level=?")
        params.append(level)
    if category:
        where.append("category=?")
        params.append(category)
    if channel:
        where.append("channel=?")
        params.append(channel)
    sql = (" WHERE " + " AND ".join(where)) if where else ""
    return sql, params


def query_records(keyword: str = "", level: str = "", category: str = "",
                  channel: str = "", page: int = 1, page_size: int = 20) -> dict:
    ensure_db()
    page = _clamp_int(page, 1, 1, 10 ** 6)
    page_size = _clamp_int(page_size, 20, 1, 100)
    w_sql, params = _where(keyword, level, category, channel)
    conn = DB.connect()
    try:
        total = int(conn.execute(f"SELECT COUNT(*) FROM records{w_sql}", params).fetchone()[0])
        rows = conn.execute(
            "SELECT id, title, source_name, source_type, channel, crawl_time, category, "
            "risk_score, risk_level, hit_words, regex_hits, token_count, analyzed, "
            "substr(COALESCE(raw_text,''), 1, 180) AS excerpt "
            f"FROM records{w_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
            params + [page_size, (page - 1) * page_size],
        ).fetchall()
    finally:
        conn.close()
    pages = max(1, (total + page_size - 1) // page_size)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "items": [dict(r) for r in rows],
    }


def records_options(limit: int = 5000) -> dict:
    """下拉选择用：按入库顺序返回 id 与标题。"""
    ensure_db()
    limit = _clamp_int(limit, 5000, 1, 20000)
    rows = DB._select(
        "SELECT id, title, channel, risk_level, analyzed FROM records ORDER BY id ASC LIMIT ?",
        [limit],
    )
    return {"items": rows, "total": DB.count()}


def record_detail(record_id: int) -> dict | None:
    ensure_db()
    rows = DB._select("SELECT * FROM records WHERE id=?", [int(record_id)])
    return rows[0] if rows else None


# ------------------------------------------------------------------ 文本预处理


def preprocess_record(record_id: int, *, strip_html: bool = True,
                      remove_noise: bool = True, truncate: bool = True,
                      segment: bool = True, drop_stopwords: bool = True,
                      max_len: int = DEFAULT_MAX_LEN) -> dict | None:
    rec = record_detail(record_id)
    if not rec:
        return None
    max_len = _clamp_int(max_len, DEFAULT_MAX_LEN, 100, 5000)
    pre = Preprocessor(STOPWORDS, max_len)
    cleaned = pre.clean(
        rec.get("raw_text") or "",
        strip_html=strip_html,
        remove_noise=remove_noise,
        truncate=truncate,
        segment=segment,
        drop_stopwords=drop_stopwords,
    )
    return {
        "record": {
            "id": rec.get("id"),
            "title": rec.get("title"),
            "source_name": rec.get("source_name"),
            "channel": rec.get("channel"),
            "crawl_time": rec.get("crawl_time"),
            "risk_level": rec.get("risk_level"),
            "risk_score": rec.get("risk_score"),
            "category": rec.get("category"),
            "hit_words": rec.get("hit_words"),
            "reasons": rec.get("reasons"),
            "analyzed": rec.get("analyzed"),
            "token_count": rec.get("token_count"),
            "stored_clean": rec.get("clean_text") or "",
        },
        "raw": rec.get("raw_text") or "",
        "clean": cleaned["clean"],
        "tokens": cleaned["tokens"][:160],
        "token_count": cleaned["token_count"],
        "steps": [{"label": label, "length": length} for label, length in cleaned["steps"]],
        "truncated": cleaned["truncated"],
        "length_before": cleaned["length_before"],
        "length_after": cleaned["length_after"],
        "max_len": max_len,
    }


# ------------------------------------------------------------------ 词频


def words_payload(top: int = 40) -> dict:
    ensure_db()
    rows = analyzed_rows()
    top = _clamp_int(top, 40, 10, 200)
    freq = charts.word_freq(rows, top=top)
    items = [{"word": w, "count": c} for w, c in freq.most_common(top)]
    total_tokens = sum(int(r.get("token_count") or 0) for r in rows)
    return {
        "items": items,
        "total_tokens": total_tokens,
        "doc_count": len(rows),
        "unique_top": len(freq),
        "max_count": max((i["count"] for i in items), default=0),
    }


# ------------------------------------------------------------------ 图表


_CHART_CACHE: dict[str, Any] = {}
_CHART_LOCK = threading.Lock()

CHART_LABELS = {
    "channel": "频道分布",
    "level": "风险等级",
    "words": "高频词",
    "wordcloud": "词云",
    "channel_stack": "频道风险构成",
}


def chart_png(key: str, version: str = "") -> bytes | None:
    if key not in charts.CHARTS:
        return None
    rows = analyzed_rows()
    fp = (key, len(rows), tuple((r.get("id"), r.get("risk_level"),
                                 len(r.get("clean_text") or "")) for r in rows))
    with _CHART_LOCK:
        cached = _CHART_CACHE.get(key)
        if cached and cached["fp"] == fp:
            return cached["bytes"]
    fig = charts.CHARTS[key][1](rows)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=140, bbox_inches="tight",
                facecolor="white", edgecolor="none")
    fig.clear()
    data = buf.getvalue()
    with _CHART_LOCK:
        _CHART_CACHE[key] = {"fp": fp, "bytes": data}
    return data


# ------------------------------------------------------------------ 规则词库


def lexicon_payload() -> dict:
    ana = Analyzer(SENSITIVE_WORDS)
    cats = []
    for name, item in ana.lexicon.items():
        cats.append({
            "name": name,
            "weight": item["weight"],
            "count": len(item["words"]),
            "words": item["words"],
        })
    variants = [{"src": k, "dst": v} for k, v in VARIANT_MAP.items() if k != v]
    regexes = [
        {"name": name, "weight": w, "cap": cap, "pattern": pat.pattern}
        for name, (pat, w, cap) in REGEX_RULES.items()
    ]
    return {
        "categories": cats,
        "total_words": sum(c["count"] for c in cats),
        "variants": variants,
        "regexes": regexes,
        "whitelist": [
            {"word": k, "contexts": list(v)} for k, v in CONTEXT_WHITELIST.items()
        ],
    }


# ------------------------------------------------------------------ 导出


def _export_header() -> list[str]:
    return [FIELD_LABELS.get(c, c) for c in ["id"] + COLUMNS]


def export_csv_bytes(keyword: str = "", level: str = "", category: str = "",
                     channel: str = "") -> tuple[bytes, int]:
    ensure_db()
    w_sql, params = _where(keyword, level, category, channel)
    rows = DB._select(f"SELECT * FROM records{w_sql} ORDER BY id DESC", params)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(_export_header())
    cols = ["id"] + COLUMNS
    for r in rows:
        writer.writerow([r.get(c, "") for c in cols])
    return ("\ufeff" + buf.getvalue()).encode("utf-8"), len(rows)


def export_excel_bytes(keyword: str = "", level: str = "", category: str = "",
                       channel: str = "") -> tuple[bytes, int]:
    ensure_db()
    w_sql, params = _where(keyword, level, category, channel)
    rows = DB._select(f"SELECT * FROM records{w_sql} ORDER BY id DESC", params)
    tmpdir = tempfile.mkdtemp(prefix="gl_export_")
    target = Path(tmpdir) / "export.xlsx"
    try:
        n = export_excel(rows, target)
        return target.read_bytes(), n
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def export_charts() -> dict:
    """把五张图表导出为 200 DPI PNG 到 output/charts/。"""
    ensure_db()
    rows = analyzed_rows()
    target = OUTPUT_DIR / "charts"
    target.mkdir(parents=True, exist_ok=True)
    count = 0
    for key, (name, fn) in charts.CHARTS.items():
        fig = fn(rows)
        out = target / f"{name}.png"
        fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
        fig.clear()
        count += 1
    return {"count": count, "dir": str(target),
            "message": f"已导出 {count} 张图表到 output/charts/"}


def backup_db() -> str:
    ensure_db()
    return str(DB.backup())


# ------------------------------------------------------------------ 后台任务


_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()
_MAX_LOGS = 400


def _job_new(kind: str, message: str) -> str:
    jid = uuid.uuid4().hex[:12]
    with _JOBS_LOCK:
        _JOBS[jid] = {
            "id": jid,
            "kind": kind,
            "status": "running",
            "progress": 0,
            "message": message,
            "logs": [message] if message else [],
            "result": None,
            "error": None,
            "started": time.strftime("%Y-%m-%d %H:%M:%S"),
            "finished": None,
        }
    return jid


def _job_progress(jid: str, pct: int, msg: str = "", log: bool = True) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(jid)
        if not job:
            return
        job["progress"] = max(job.get("progress", 0), min(100, int(pct)))
        if msg:
            job["message"] = msg
            if log and (not job["logs"] or job["logs"][-1] != msg):
                job["logs"].append(msg)
                if len(job["logs"]) > _MAX_LOGS:
                    del job["logs"][: len(job["logs"]) - _MAX_LOGS]


def _job_log(jid: str, msg: str) -> None:
    _job_progress(jid, _JOBS.get(jid, {}).get("progress", 0), msg, log=True)


def _job_finish(jid: str, result: dict, msg: str) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(jid)
        if not job:
            return
        job["status"] = "done"
        job["progress"] = 100
        job["result"] = result
        job["message"] = msg
        if msg and (not job["logs"] or job["logs"][-1] != msg):
            job["logs"].append(msg)
        job["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")


def _job_fail(jid: str, msg: str) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(jid)
        if not job:
            return
        job["status"] = "failed"
        job["error"] = msg
        job["message"] = msg
        job["logs"].append(msg)
        job["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")


def job_snapshot(jid: str) -> dict | None:
    with _JOBS_LOCK:
        job = _JOBS.get(jid)
        if not job:
            return None
        snap = dict(job)
        snap["logs"] = list(job["logs"])
        return snap


def _allowed_import_path(raw: str) -> Path:
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = BASE_DIR / p
    p = p.resolve()
    root = BASE_DIR.resolve()
    if root not in p.parents and p != root:
        raise ValueError("只允许导入项目目录内的文件（如 resources/samples/演示样本.csv）")
    if not p.exists() or not p.is_file():
        raise ValueError(f"文件不存在：{p}")
    if p.suffix.lower() not in (".txt", ".csv", ".json", ".jsonl", ".ndjson"):
        raise ValueError("仅支持 txt / csv / json / jsonl 文件")
    return p


# ---- 采集


def start_collect_job(params: dict) -> str:
    jid = _job_new("collect", "准备采集…")
    threading.Thread(target=_run_collect, args=(jid, params), daemon=True).start()
    return jid


def _run_collect(jid: str, params: dict) -> None:
    try:
        ensure_db()
        mode = str(params.get("mode") or "news")
        known = DB.source_urls()

        def progress(done: int, total: int, msg: str) -> None:
            pct = int(done / total * 100) if total else 0
            _job_progress(jid, min(pct, 98), msg, log=True)

        recs: list[dict] = []
        if mode == "news":
            pages = _clamp_int(params.get("pages"), 3, 1, 30)
            limit = _clamp_int(params.get("limit"), 0, 0, 3000) or None
            fetch_body = bool(params.get("fetch_body", True))
            _job_log(jid, f"开始滚动新闻采集：页数 {pages}，条数上限 {limit or '不限'}，"
                          f"{'抓取正文' if fetch_body else '仅取标题'}")
            recs = COLLECTOR.crawl_news(pages=pages, limit=limit,
                                        fetch_body=fetch_body, progress=progress,
                                        skip_urls=known)
        elif mode == "url":
            raw_urls = str(params.get("urls") or "").splitlines()
            urls = [u.strip() for u in raw_urls if u.strip().startswith(("http://", "https://"))]
            urls = list(dict.fromkeys(urls))[:20]
            if not urls:
                raise ValueError("请至少填写一个以 http/https 开头的链接")
            fresh = [u for u in urls if u not in known]
            skipped = len(urls) - len(fresh)
            cap = _clamp_int(params.get("limit"), 0, 0, 200)
            if cap:
                fresh = fresh[:cap]
            _job_log(jid, f"单个网页采集：共 {len(urls)} 个链接，已在库跳过 {skipped} 个，"
                          f"本次抓取 {len(fresh)} 篇")
            for i, u in enumerate(fresh, 1):
                rec = COLLECTOR.crawl_url(u)
                if rec:
                    recs.append(rec)
                progress(i, max(len(fresh), 1), f"已抓取 {i}/{len(fresh)} 篇")
        elif mode == "list":
            url = str(params.get("url") or "").strip()
            if not url.startswith(("http://", "https://")):
                raise ValueError("请填写以 http/https 开头的列表页地址")
            limit = _clamp_int(params.get("limit"), 10, 1, 3000)
            _job_log(jid, f"通用列表页采集：{url}（最多 {limit} 篇）")
            recs = COLLECTOR.crawl_generic_list(url, limit=limit, progress=progress,
                                                skip_urls=known)
        elif mode == "file":
            path = _allowed_import_path(str(params.get("path") or ""))
            _job_log(jid, f"本地文件导入：{path.name}")
            recs = COLLECTOR.import_file(path, progress=progress)
        else:
            raise ValueError("未知的采集方式")

        if recs:
            _job_log(jid, f"解析完成，共取得 {len(recs)} 条，开始去重入库…")
            inserted = DB.insert_records(recs)
        else:
            inserted = 0
        total_now = DB.count()
        result = {"fetched": len(recs), "inserted": inserted, "total": total_now}
        tail = (f"采集完成：获取 {len(recs)} 条，去重后新增 {inserted} 条（库内共 {total_now} 条）")
        if inserted:
            tail += "；新记录待分析，可到“分析研判”页运行分析"
        _job_finish(jid, result, tail)
    except Exception as exc:  # noqa: BLE001
        _job_fail(jid, f"采集失败：{exc}")


# ---- 分析


def start_analyze_job(all_records: bool = False) -> str:
    jid = _job_new("analyze", "准备分析…")
    threading.Thread(target=_run_analyze, args=(jid, bool(all_records)), daemon=True).start()
    return jid


def _run_analyze(jid: str, all_records: bool) -> None:
    try:
        ensure_db()
        if all_records:
            backup = DB.backup()
            _job_log(jid, f"已备份数据库：{backup.name}")
            rows = DB.query(limit=200000)
            scope = "全部记录"
        else:
            rows = DB.fetch_unanalyzed(limit=5000)
            scope = "待分析记录"
        total = len(rows)
        if not total:
            _job_finish(jid, {"processed": 0, "total": 0}, "没有待分析记录")
            return
        _job_log(jid, f"{scope}共 {total} 条，开始清洗与规则分析…")
        pre = Preprocessor(STOPWORDS, DEFAULT_MAX_LEN)
        step = max(1, total // 25)
        for i, rec in enumerate(rows, 1):
            cleaned = pre.clean(rec.get("raw_text") or "")
            res = ANALYZER.analyze(cleaned["clean"], rec.get("title") or "")
            DB.update_analysis(rec["id"], {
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
            if i % step == 0 or i == total:
                _job_progress(jid, int(i / total * 100), f"已分析 {i}/{total} 条", log=(i == total))
        stats = DB.stats()
        levels = _level_dict(stats["levels"])
        result = {"processed": total, "total": DB.count(), "levels": levels}
        _job_finish(jid, result, f"分析完成：本次处理 {total} 条，当前库内 "
                                 f"高 {levels['高']} / 中 {levels['中']} / 低 {levels['低']} / 无 {levels['无']}")
    except Exception as exc:  # noqa: BLE001
        _job_fail(jid, f"分析失败：{exc}")


# ---- 文件上传


def save_upload(filename: str, data: bytes) -> dict:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe = Path(filename or "upload.txt").name.replace("\\", "_").replace("/", "_")
    if not safe:
        safe = "upload.txt"
    stamp = time.strftime("%Y%m%d_%H%M%S")
    target = UPLOAD_DIR / f"{stamp}_{safe}"
    n = 0
    while target.exists():
        n += 1
        target = UPLOAD_DIR / f"{stamp}_{n}_{safe}"
    target.write_bytes(data)
    return {"path": str(target), "name": safe, "size": len(data)}
