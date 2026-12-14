"""全局配置：路径、常量与默认参数。"""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

RES_DIR = BASE_DIR / "resources"
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

SENSITIVE_WORDS = RES_DIR / "sensitive_words.txt"
STOPWORDS = RES_DIR / "stopwords.txt"
SAMPLE_DIR = RES_DIR / "samples"

DEFAULT_DB = DATA_DIR / "content_security.db"
CONFIG_FILE = DATA_DIR / "db_config.json"

APP_NAME = "观澜·网络内容安全分析系统"
APP_VERSION = "1.0.0"

# 风险等级固定顺序（图表、筛选、导出共用，避免多处重复定义）
LEVEL_ORDER = ["高", "中", "低", "无"]

# 数据字段中文表头（数据库/CSV/Excel 导出共用，键为数据库字段名）
FIELD_LABELS: dict[str, str] = {
    "id": "编号",
    "dedup_hash": "去重指纹",
    "source_type": "来源类型",
    "source_name": "来源名称",
    "source_url": "来源地址",
    "crawl_time": "采集时间",
    "channel": "频道",
    "title": "标题",
    "raw_text": "原始正文",
    "clean_text": "清洗正文",
    "token_count": "有效词数",
    "category": "内容类别",
    "risk_score": "风险分",
    "risk_level": "风险等级",
    "hit_words": "命中词",
    "sentiment": "情感(正面概率)",
    "reasons": "判定依据",
    "regex_hits": "正则特征",
    "explain": "判定结论",
    "analyzed": "已分析",
}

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
