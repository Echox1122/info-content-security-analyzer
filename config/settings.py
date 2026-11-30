"""全局配置：路径、常量与默认参数。"""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

RES_DIR = BASE_DIR / "resources"
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
DOCS_DIR = BASE_DIR / "docs"

SENSITIVE_WORDS = RES_DIR / "sensitive_words.txt"
STOPWORDS = RES_DIR / "stopwords.txt"
SAMPLE_DIR = RES_DIR / "samples"

DEFAULT_DB = DATA_DIR / "content_security.db"
CONFIG_FILE = DATA_DIR / "db_config.json"

APP_NAME = "网络信息内容安全分析系统"
APP_VERSION = "1.0.0"

# 预处理默认参数
DEFAULT_MAX_LEN = 800

# 采集
CRAWL_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
CRAWL_TIMEOUT = 10
CRAWL_DELAY = 0.05
CRAWL_THREADS = 6


def ensure_dirs() -> None:
    for d in (DATA_DIR, OUTPUT_DIR, RES_DIR):
        d.mkdir(parents=True, exist_ok=True)
