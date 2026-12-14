"""内容安全分析：敏感词分级规则 + 正则识别 + 情感倾向 + 风险评分。

设计原则：规则可解释、离线可运行。每条记录都给出命中依据（reasons），
便于在说明书与答辩中说明“为什么判成这个等级”。

2026-12-14 针对“规则法天花板”做三条改进（均保持零依赖、可逐条解释）：
  1) 变体归一化：谐音 / 繁简形近 / 词内分隔符插入 / 拼音缩写；
  2) 误报抑制：易误伤短词的上下文白名单 + 否定/防范语境豁免；
  3) 报道语境分级：招揽交易类豁免，暴力描述类仍计分，避免整条一刀切。
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

# 风险等级阈值
LEVEL_THRESHOLDS = ((60, "高"), (30, "中"), (8, "低"))
LEVEL_DEFAULT = "无"
LEVEL_ORDER = ["高", "中", "低", "无"]

# 原始权重分的满分基准：单条记录原始分达到 30 即视为满分 100，
# 这样单类 3 个敏感词或"身份证+银行卡"组合能落到高危区间。
RAW_FULL_SCORE = 30

# 报道/执法语境标记：出现这些词时，招揽交易类违规词多为客观报道而非宣扬，不计分。
REPORT_CONTEXT = re.compile(
    r"警方|公安|抓获|破获|查处|打击|侦破|宣判|判刑|检察院|法院|依法|嫌疑人|"
    r"专项行动|专项整治|案件"
)

# 报道语境下可豁免的类别：这些类别的命中多为“报道案例/复述原文”，
# 不等于当事人宣扬。暴力恐怖类不在此列——报道暴恐细节本身仍属风险内容。
CONTEXT_EXEMPT_CATEGORIES = {
    "赌博诈骗", "广告营销", "非法交易", "个人信息", "色情低俗", "辱骂攻击",
}

# 报道语境下，暴力恐怖类中的“指称/组织名”多为客观提及（如“伊斯兰国成员被判刑”），
# 豁免；“行为描述/传播细节”（砍杀、血腥、自制炸弹等）仍计分。
REPORT_EXEMPT_WORDS = {
    "恐怖分子", "极端组织", "恐怖袭击", "涉恐", "暴恐", "极端主义", "恐怖视频",
}

# 证件号类正则的“动作语境门”：新闻正常提及号码不算风险，
# 只有伴随填写/提供/出售/收集等动作时才计分，降低纯提及误报。
ACTION_WORDS = re.compile(
    r"填写|提供|上传|发送|提交|录入|登记|出售|收购|买卖|收集|泄露|索要|验证|绑定|解冻|补录"
)
ACTION_GATED = {"身份证号", "银行卡号"}

# 繁→简映射（仅覆盖违规高频字，避免整篇转换引入额外依赖或改写原文）。
TRAD_MAP = {
    "賭": "赌", "騙": "骗", "詐": "诈", "證": "证", "錢": "钱", "銀": "银",
    "殺": "杀", "槍": "枪", "賣": "卖", "買": "买", "黃": "黄", "穢": "秽",
    "賬": "账", "號": "号", "網": "网", "絡": "络", "虛": "虚", "發": "发",
}

# 高频谐音 / 形近 / 缩写归一化表。可继续扩充，不影响词库结构。
VARIANT_MAP = {
    # 微信
    "薇信": "微信", "维信": "微信", "威信": "微信", "卫信": "微信",
    "v信": "微信", "V信": "微信", "wx": "微信", "WX": "微信", "VX": "微信",
    "加v": "加微信", "加V": "加微信",
    # 赌博
    "堵博": "赌博", "睹博": "赌博", "赌搏": "赌博", "堵搏": "赌博",
    # 诈骗
    "炸骗": "诈骗", "诈片": "诈骗",
    # 刷单
    "刷単": "刷单", "刷蛋": "刷单", "耍单": "刷单",
    # 证件 / 卡
    "身分证": "身份证", "身份正": "身份证", "银行咔": "银行卡",
    # 其他
    "免废": "免费", "裸撩": "裸聊", "招嘌": "招嫖",
    # 拼音缩写
    "szp": "杀猪盘", "SZP": "杀猪盘", "跑fen": "跑分", "PAOFEN": "跑分",
}

# 易误伤短词的正常语义白名单：命中词若落在这些上下文中，视为正常表述，不计分。
# 只放真正有歧义的短词，不放“卖淫/吸毒/枪击”这类报道语境应由 REPORT_CONTEXT 处理。
CONTEXT_WHITELIST: dict[str, tuple[str, ...]] = {
    "恶心": ("呕吐", "头晕", "反胃", "想吐", "症状", "不适", "副作用", "胃肠",
             "感到恶心", "有点恶心", "恶心感", "腹胀", "反酸", "食欲", "上腹",
             "消化道", "胃部", "胃", "确诊", "早期信号", "专家", "疾病", "健康"),
    "废物": ("垃圾", "回收", "固体", "分类", "处理", "利用", "排放", "废气",
             "废水", "危废", "废弃物"),
    "神经病": ("神经", "病变", "科室", "患者", "医院", "治疗", "症状", "周围神经"),
    "吓唬": ("不要", "别", "防止", "谨防", "小心", "教育", "孩子"),
}

# 否定 / 防范语境：命中词紧邻这些表述时，属于劝阻、辟谣、科普，不计分。
NEGATION = re.compile(
    r"不[要会用必能准]|没有|未[经曾]|否认|并非|不是|别[再去]|勿|严禁|禁止|"
    r"防范|警惕|谨防|远离|提防|杜绝|切勿|切忌"
)

# 上下文窗口：否定词跨度小（前后 8 字），健康/环保等语义跨度更大（前后 24 字）
WINDOW = 8
CTX_WINDOW = 24


def normalize_variants(text: str) -> str:
    """兼容旧接口：返回归一化后的文本。"""
    return normalize_variants_ex(text)[0]


def normalize_variants_ex(text: str) -> tuple[str, list[str]]:
    """全角转半角 + 繁简 + 谐音替换 + 去词内分隔符，返回 (文本, 应用记录)。"""
    applied: list[str] = []
    text = unicodedata.normalize("NFKC", text or "")
    for src, dst in TRAD_MAP.items():
        if src in text:
            text = text.replace(src, dst)
    for src, dst in VARIANT_MAP.items():
        if src != dst and src in text:
            text = text.replace(src, dst)
            applied.append(f"{src}→{dst}")
    # 去掉汉字之间的分隔符与空格，破解"微*信""赌 博""刷|单"这类拆字规避
    cleaned = re.sub(
        r"(?<=[\u4e00-\u9fff])[\s*\-_·.·|/\\~]+(?=[\u4e00-\u9fff])", "", text)
    if cleaned != text:
        applied.append("去除词内分隔符")
        text = cleaned
    return text, applied


def _exempt_hit(word: str, neg_window: str, ctx_window: str) -> bool:
    """该次命中是否应豁免：否定/防范语境，或落在正常语义白名单中。"""
    if NEGATION.search(neg_window):
        return True
    context = CONTEXT_WHITELIST.get(word)
    if context and any(key in ctx_window for key in context):
        return True
    return False


def _effective_words(words: list[str], content: str) -> list[str]:
    """返回真正计分的命中词：只要存在一次未被豁免的出现，该词即计分。"""
    effective: list[str] = []
    for word in words:
        if not word:
            continue
        positions = [m.start() for m in re.finditer(re.escape(word), content)]
        if not positions:
            continue
        for pos in positions:
            neg_window = content[max(0, pos - WINDOW): pos + len(word) + WINDOW]
            ctx_window = content[max(0, pos - CTX_WINDOW): pos + len(word) + CTX_WINDOW]
            if not _exempt_hit(word, neg_window, ctx_window):
                effective.append(word)
                break
    return effective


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
        raw_content = f"{title}\n{text}" if title else (text or "")
        content, applied = normalize_variants_ex(raw_content[:4000])

        contributions: dict[str, int] = {}
        hit_words: list[str] = []
        reasons: list[str] = []
        if applied:
            unique = list(dict.fromkeys(applied))
            reasons.append(f"变体归一化 {len(unique)} 处：{'、'.join(unique)}")

        is_report = bool(REPORT_CONTEXT.search(content))
        if is_report:
            reasons.append(
                "检测到执法/报道语境：招揽交易类词按客观报道豁免，暴力描述类仍计分")

        for name, item in self.lexicon.items():
            if is_report and name in CONTEXT_EXEMPT_CATEGORIES:
                reported = [w for w in item["words"] if w and w in content]
                if reported:
                    reasons.append(
                        f"命中「{name}」类词 {'、'.join(reported[:3])}，"
                        "但处于执法/报道语境，按客观报道豁免")
                continue
            hits = _effective_words(item["words"], content)
            if is_report and name == "暴力恐怖":
                exempted = [w for w in hits if w in REPORT_EXEMPT_WORDS]
                if exempted:
                    reasons.append(
                        f"「暴力恐怖」类 {'、'.join(exempted[:3])} 属报道中的指称/组织名，豁免")
                hits = [w for w in hits if w not in REPORT_EXEMPT_WORDS]
            raw_hits = [w for w in item["words"] if w and w in content]
            dropped = [w for w in raw_hits if w not in hits]
            if dropped:
                reasons.append(
                    f"「{name}」类 {'、'.join(dropped[:3])} 因否定/科普/报道语境或白名单豁免，不计分")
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
            matches = list(pattern.finditer(content))
            if not matches:
                continue
            if is_report:
                reasons.append(f"识别到{name}，但处于报道语境（引用号码属正常），豁免")
                continue
            if name in ACTION_GATED:
                matches = [
                    m for m in matches
                    if ACTION_WORDS.search(
                        content[max(0, m.start() - 20): m.end() + 20])
                ]
                if not matches:
                    reasons.append(f"识别到{name}但无获取/交易动作语境，按正常提及豁免")
                    continue
            times = min(len(matches), cap)
            add = weight * times
            regex_score += add
            regex_hits.append(f"{name}×{len(matches)}")
            reasons.append(f"识别到{name} {len(matches)} 处（+{add}）")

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
