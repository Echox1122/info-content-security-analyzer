"""内容安全分析：敏感词分级规则 + 正则识别 + 情感倾向 + 风险评分。

设计原则：规则可解释、离线可运行。每条记录都给出命中依据（reasons），
便于在说明书与答辩中说明“为什么判成这个等级”。
"""

from __future__ import annotations

import re
from pathlib import Path

# 风险等级阈值
LEVEL_THRESHOLDS = ((60, "高"), (30, "中"), (8, "低"))
LEVEL_DEFAULT = "无"
LEVEL_ORDER = ["高", "中", "低", "无"]

# 原始权重分的满分基准：单条记录原始分达到 30 即视为满分 100，
# 这样单类 3 个敏感词或"身份证+银行卡"组合能落到高危区间。
RAW_FULL_SCORE = 30

# 正则规则：名称 -> (模式, 单项分值, 单条记录最多计几次)
REGEX_RULES = {
    "身份证号": (re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"), 12, 1),
    "银行卡号": (re.compile(r"(?<!\d)\d{16,19}(?!\d)"), 10, 1),
    "手机号": (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), 3, 2),
    "社交账号": (re.compile(r"(?:QQ|qq|微信|vx|VX|Vx)\s*[:：]?\s*([A-Za-z0-9_-]{5,})"), 4, 1),
    "外链": (re.compile(r"https?://[^\s，。；]+"), 1, 1),
}


class Analyzer:
    """基于词库与正则的内容安全分析器。"""

    def __init__(self, lexicon_path: str | Path):
        self.lexicon_path = Path(lexicon_path)
        self.lexicon = self._load_lexicon(self.lexicon_path)

    @staticmethod
    def _load_lexicon(path: Path) -> dict[str, dict]:
        """解析词库文件，格式：`类别:权重` 起头，随后每行一个词。"""
        lexicon: dict[str, dict] = {}
        if not path.exists():
            return lexicon
        current = None
        with open(path, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if ":" in line and len(line.split(":")[0]) <= 8:
                    name, _, weight = line.partition(":")
                    try:
                        w = int(weight.strip())
                    except ValueError:
                        w = 5
                    lexicon[name.strip()] = {"weight": w, "words": []}
                    current = name.strip()
                elif current:
                    lexicon[current]["words"].append(line)
        return lexicon

    # ------------------------------------------------------------ 主流程
    def analyze(self, text: str, title: str = "") -> dict:
        content = f"{title}\n{text}" if title else (text or "")
        content = content[:4000]

        contributions: dict[str, int] = {}
        hit_words: list[str] = []
        reasons: list[str] = []

        for name, item in self.lexicon.items():
            hits = [w for w in item["words"] if w and w in content]
            if not hits:
                continue
            # 同一类别最多累计 3 个词，避免长文本单类刷分
            counted = hits[:3]
            score = item["weight"] * len(counted)
            contributions[name] = contributions.get(name, 0) + score
            hit_words.extend(counted)
            reasons.append(
                f"命中「{name}」类敏感词 {len(hits)} 个：{'、'.join(counted)}（+{score}）"
            )

        regex_score = 0
        regex_hits: list[str] = []
        for name, (pattern, weight, cap) in REGEX_RULES.items():
            found = pattern.findall(content)
            if not found:
                continue
            times = min(len(found), cap)
            add = weight * times
            regex_score += add
            regex_hits.append(f"{name}×{len(found)}")
            reasons.append(f"识别到{name} {len(found)} 处（+{add}）")

        raw = sum(contributions.values()) + regex_score
        score = int(min(100, round(raw * 100 / RAW_FULL_SCORE)))
        if raw:
            reasons.append(f"原始权重分 {raw}，按 {RAW_FULL_SCORE} 分基准映射为 {score}")

        if contributions:
            category = max(contributions, key=contributions.get)
        elif regex_score >= 10:
            category = "个人信息"
        elif regex_score > 0:
            category = "正常"
        else:
            category = "正常"

        level = LEVEL_DEFAULT
        for threshold, name in LEVEL_THRESHOLDS:
            if score >= threshold:
                level = name
                break

        if not reasons:
            reasons.append("未命中任何规则，判定为正常内容")

        return {
            "category": category,
            "risk_score": score,
            "risk_level": level,
            "hit_words": "、".join(dict.fromkeys(hit_words)),
            "regex_hits": "、".join(regex_hits),
            "reasons": reasons,
            "sentiment": self.sentiment(content),
            "explain": f"总得分 {score}，等级「{level}」；类别「{category}」",
        }

    @staticmethod
    def sentiment(text: str) -> float | None:
        """返回 0~1 的正面概率，失败时返回 None。"""
        snippet = (text or "").strip()[:300]
        if not snippet:
            return None
        try:
            from snownlp import SnowNLP

            return round(float(SnowNLP(snippet).sentiments), 4)
        except Exception:
            return None
