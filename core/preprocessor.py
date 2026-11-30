"""文本预处理：编码统一、HTML 清洗、噪声过滤、分词与去停用词。"""

from __future__ import annotations

import html
import re
import unicodedata
from pathlib import Path

import chardet
import jieba

jieba.setLogLevel(20)

_HTML_TAG = re.compile(r"<[^>]+>")
_SCRIPT_STYLE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)
_ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u2028\u2029\ufeff]")
_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF]+"
)
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACES = re.compile(r"[ \t\u3000\xa0]+")
_MULTI_NL = re.compile(r"\n{2,}")
_PUNCT_ONLY = re.compile(r"^[\W_]+$", re.U)


class Preprocessor:
    """把原始文本加工成可分析的干净文本，并保留每一步中间结果。"""

    def __init__(self, stopwords_path: str | Path, max_len: int = 800):
        self.stopwords_path = Path(stopwords_path)
        self.stopwords = self._load_stopwords(self.stopwords_path)
        self.max_len = max_len

    # ------------------------------------------------------------ 基础工具
    @staticmethod
    def _load_stopwords(path: Path) -> set[str]:
        if not path.exists():
            return set()
        words = set()
        with open(path, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                w = line.strip()
                if w and not w.startswith("#"):
                    words.add(w)
        return words

    @staticmethod
    def detect_decode(data: bytes) -> tuple[str, str]:
        """把字节流解码成文本，返回 (文本, 实际编码)。"""
        guess = chardet.detect(data[:200000])
        encoding = (guess.get("encoding") or "utf-8").lower()
        for enc in (encoding, "utf-8", "gb18030", "gbk"):
            try:
                return data.decode(enc), enc
            except (UnicodeDecodeError, LookupError):
                continue
        return data.decode("utf-8", errors="ignore"), "utf-8(ignore)"

    @staticmethod
    def strip_html(text: str) -> str:
        text = _SCRIPT_STYLE.sub(" ", text)
        text = _HTML_TAG.sub(" ", text)
        return html.unescape(text)

    @staticmethod
    def normalize(text: str) -> str:
        text = unicodedata.normalize("NFKC", text)
        text = _ZERO_WIDTH.sub("", text)
        text = _EMOJI.sub("", text)
        text = _CTRL.sub("", text)
        text = _SPACES.sub(" ", text)
        text = _MULTI_NL.sub("\n", text)
        return text.strip()

    def segment(self, text: str, drop_stopwords: bool = True) -> list[str]:
        tokens = jieba.lcut(text)
        out = []
        for tok in tokens:
            tok = tok.strip()
            if not tok or len(tok) < 2:
                continue
            if _PUNCT_ONLY.match(tok) or tok.isdigit():
                continue
            if drop_stopwords and tok in self.stopwords:
                continue
            out.append(tok)
        return out

    # ------------------------------------------------------------ 主流程
    def clean(self, text: str, *, strip_html: bool = True, remove_noise: bool = True,
              truncate: bool = True, segment: bool = True,
              drop_stopwords: bool = True) -> dict:
        raw = text or ""
        after_html = self.strip_html(raw) if strip_html else raw
        normalized = self.normalize(after_html) if remove_noise else after_html
        if truncate:
            limited = normalized[: self.max_len]
        else:
            limited = normalized
        tokens: list[str] = self.segment(limited, drop_stopwords) if segment else []
        steps = [
            ("原始文本", len(raw)),
            ("去 HTML 标签 / 转义符", len(after_html)),
            ("规范化 + 噪声过滤", len(normalized)),
            ("长度截断", len(limited)),
        ]
        return {
            "raw": raw,
            "after_html": after_html,
            "normalized": normalized,
            "clean": limited,
            "tokens": tokens,
            "token_count": len(tokens),
            "length_before": len(raw),
            "length_after": len(limited),
            "steps": steps,
            "truncated": len(normalized) > len(limited),
        }
