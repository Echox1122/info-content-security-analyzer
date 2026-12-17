"""观澜·网络内容安全分析系统 —— 本机网页版入口（127.0.0.1）。

用法：
    python web_main.py                    # 默认 http://127.0.0.1:8000，自动打开浏览器
    python web_main.py --port 8080        # 指定端口
    python web_main.py --no-browser       # 不自动打开浏览器
"""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import APP_NAME, APP_VERSION, ensure_dirs  # noqa: E402
from webapp.app import create_app  # noqa: E402


def _pick_port(host: str, start: int, attempts: int = 20) -> int:
    """从 start 开始找一个可用端口（被占用时自动 +1）。"""
    for port in range(start, start + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    return start


def main() -> int:
    ap = argparse.ArgumentParser(description=f"{APP_NAME} 网页版（本机 127.0.0.1）")
    ap.add_argument("--host", default="127.0.0.1", help="监听地址，默认仅本机可访问")
    ap.add_argument("--port", type=int, default=8000, help="监听端口，默认 8000")
    ap.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    args = ap.parse_args()

    ensure_dirs()
    port = _pick_port(args.host, args.port)
    url = f"http://{args.host}:{port}"

    print("=" * 56)
    print(f"  {APP_NAME}  v{APP_VERSION} · 网页版")
    print(f"  访问地址：{url}")
    print("  按 Ctrl+C 停止服务（仅本机可访问，不对外网开放）")
    print("=" * 56)

    app = create_app()
    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    try:
        app.run(host=args.host, port=port, debug=False, threaded=True, use_reloader=False)
    except KeyboardInterrupt:
        print("\n已停止服务。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
