"""程序入口。

运行：
    python main.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from config.settings import (APP_NAME, CONFIG_FILE, DEFAULT_DB,  # noqa: E402
                             DEFAULT_MAX_LEN, SENSITIVE_WORDS, STOPWORDS,
                             ensure_dirs)
from core.analyzer import Analyzer  # noqa: E402
from core.collector import Collector  # noqa: E402
from core.database import Database  # noqa: E402
from core.preprocessor import Preprocessor  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402


class AppContext:
    """各页面共享的服务集合。"""

    def __init__(self) -> None:
        self.db = self._load_db()
        self.collector = Collector()
        self.pre = Preprocessor(STOPWORDS, DEFAULT_MAX_LEN)
        self.analyzer = Analyzer(SENSITIVE_WORDS)

    @staticmethod
    def _load_db() -> Database:
        if CONFIG_FILE.exists():
            try:
                cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                if cfg.get("db_type") == "mysql":
                    return Database(db_type="mysql", host=cfg.get("host"),
                                    port=cfg.get("port", 3306),
                                    user=cfg.get("user"),
                                    password=cfg.get("password", ""),
                                    database=cfg.get("database"))
                if cfg.get("path"):
                    return Database(path=cfg["path"])
            except Exception:
                pass
        return Database(path=DEFAULT_DB)


def main() -> int:
    ensure_dirs()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    apply_theme(app)

    ctx = AppContext()
    try:
        ctx.db.init_schema()
    except Exception as exc:  # noqa: BLE001
        print(f"数据库初始化失败：{exc}")

    window = MainWindow(ctx)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
