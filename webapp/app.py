"""观澜·网络内容安全分析系统 —— 本机网页版（Flask，127.0.0.1）。

启动：
    python web_main.py
"""

from __future__ import annotations

import io
import time
from functools import wraps

from flask import (Flask, Response, jsonify, render_template, request,
                   send_file)

from webapp import services

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def _api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            data = fn(*args, **kwargs)
            if isinstance(data, (Response, tuple)):
                return data
            return jsonify(data)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            return jsonify({"error": f"服务器内部错误：{exc}"}), 500
    return wrapper


def create_app() -> Flask:
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    app.json.ensure_ascii = False

    try:
        services.ensure_db()
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] 数据库初始化失败：{exc}")

    # ------------------------------------------------------------ 页面
    @app.get("/")
    def index():
        return render_template("index.html")

    # ------------------------------------------------------------ 基础
    @app.get("/api/meta")
    @_api
    def api_meta():
        return services.meta()

    @app.get("/api/overview")
    @_api
    def api_overview():
        return services.overview()

    # ------------------------------------------------------------ 记录
    @app.get("/api/records")
    @_api
    def api_records():
        return services.query_records(
            keyword=request.args.get("keyword", ""),
            level=request.args.get("level", ""),
            category=request.args.get("category", ""),
            channel=request.args.get("channel", ""),
            page=request.args.get("page", 1),
            page_size=request.args.get("page_size", 20),
        )

    @app.get("/api/options/records")
    @_api
    def api_options():
        return services.records_options(limit=request.args.get("limit", 5000))

    @app.get("/api/records/<int:record_id>")
    @_api
    def api_record(record_id: int):
        rec = services.record_detail(record_id)
        if not rec:
            return jsonify({"error": "记录不存在"}), 404
        return rec

    @app.get("/api/process/<int:record_id>")
    @_api
    def api_process(record_id: int):
        def flag(name: str, default: bool = True) -> bool:
            raw = request.args.get(name)
            if raw is None:
                return default
            return raw not in ("0", "false", "False", "off", "")

        data = services.preprocess_record(
            record_id,
            strip_html=flag("strip_html"),
            remove_noise=flag("remove_noise"),
            truncate=flag("truncate"),
            segment=flag("segment"),
            drop_stopwords=flag("drop_stopwords"),
            max_len=request.args.get("max_len", 800),
        )
        if not data:
            return jsonify({"error": "记录不存在"}), 404
        return data

    # ------------------------------------------------------------ 分析任务
    @app.post("/api/analyze/run")
    @_api
    def api_analyze_run():
        payload = request.get_json(silent=True) or {}
        jid = services.start_analyze_job(all_records=bool(payload.get("all")))
        return {"job": jid}

    @app.get("/api/jobs/<jid>")
    @_api
    def api_job(jid: str):
        snap = services.job_snapshot(jid)
        if not snap:
            return jsonify({"error": "任务不存在"}), 404
        return snap

    # ------------------------------------------------------------ 采集任务
    @app.post("/api/collect/start")
    @_api
    def api_collect_start():
        payload = request.get_json(silent=True) or {}
        jid = services.start_collect_job(payload)
        return {"job": jid}

    @app.post("/api/upload")
    @_api
    def api_upload():
        file = request.files.get("file")
        if not file or not file.filename:
            raise ValueError("未选择文件")
        suffix = file.filename.rsplit(".", 1)[-1].lower()
        if suffix not in ("txt", "csv", "json", "jsonl", "ndjson"):
            raise ValueError("仅支持 txt / csv / json / jsonl 文件")
        data = file.read()
        if not data:
            raise ValueError("文件内容为空")
        if len(data) > MAX_UPLOAD_BYTES:
            raise ValueError("文件超过 20MB 限制")
        return services.save_upload(file.filename, data)

    # ------------------------------------------------------------ 图表 / 词频 / 词库
    @app.get("/api/charts/<key>")
    @_api
    def api_chart(key: str):
        data = services.chart_png(key)
        if data is None:
            return jsonify({"error": "未知图表"}), 404
        resp = Response(data, mimetype="image/png")
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.post("/api/charts/export")
    @_api
    def api_charts_export():
        return services.export_charts()

    @app.get("/api/words")
    @_api
    def api_words():
        return services.words_payload(top=request.args.get("top", 40))

    @app.get("/api/lexicon")
    @_api
    def api_lexicon():
        return services.lexicon_payload()

    # ------------------------------------------------------------ 导出 / 备份
    def _filters() -> dict:
        return {
            "keyword": request.args.get("keyword", ""),
            "level": request.args.get("level", ""),
            "category": request.args.get("category", ""),
            "channel": request.args.get("channel", ""),
        }

    @app.get("/api/export/csv")
    @_api
    def api_export_csv():
        data, n = services.export_csv_bytes(**_filters())
        stamp = time.strftime("%Y%m%d_%H%M")
        return send_file(
            io.BytesIO(data),
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"分析结果数据_{n}条_{stamp}.csv",
        )

    @app.get("/api/export/excel")
    @_api
    def api_export_excel():
        data, n = services.export_excel_bytes(**_filters())
        stamp = time.strftime("%Y%m%d_%H%M")
        return send_file(
            io.BytesIO(data),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"分析结果数据_{n}条_{stamp}.xlsx",
        )

    @app.post("/api/db/backup")
    @_api
    def api_backup():
        path = services.backup_db()
        return {"path": path, "message": "数据库已备份"}

    @app.errorhandler(413)
    def too_large(_exc):
        return jsonify({"error": "上传文件超过 20MB 限制"}), 413

    return app
