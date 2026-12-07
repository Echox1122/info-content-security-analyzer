"""数据可视化：柱状图、饼图、高频词、词云、热力图。

统一返回 matplotlib 的 Figure，界面可嵌入 Qt，也可直接另存为图片。
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import matplotlib
from matplotlib import font_manager, rcParams
from matplotlib.figure import Figure

LEVEL_ORDER = ["高", "中", "低", "无"]
PALETTE = ["#378ADD", "#1D9E75", "#EF9F27", "#D4537E", "#7F77DD",
           "#639922", "#E24B4A", "#888780"]

_FONT_READY = False
_STOPWORDS: set[str] | None = None


def _find_cjk_font() -> str | None:
    candidates = ["msyh.ttc", "msyhbd.ttc", "simhei.ttf", "simsun.ttc",
                  "NotoSansCJK-Regular.ttc"]
    roots = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts"),
             Path("/System/Library/Fonts")]
    for root in roots:
        for name in candidates:
            p = root / name
            if p.exists():
                return str(p)
    return None


def ensure_font() -> None:
    global _FONT_READY
    if _FONT_READY:
        return
    path = _find_cjk_font()
    if path:
        font_manager.fontManager.addfont(path)
        name = font_manager.FontProperties(fname=path).get_name()
        rcParams["font.sans-serif"] = [name] + list(rcParams["font.sans-serif"])
    rcParams["axes.unicode_minus"] = False
    _FONT_READY = True


def _empty(fig: Figure, msg: str = "暂无数据") -> Figure:
    fig.clear()
    ax = fig.add_subplot(111)
    ax.axis("off")
    ax.text(0.5, 0.5, msg, ha="center", va="center", fontsize=13, color="#888780")
    return fig


def _new(w: float = 5.2, h: float = 3.6) -> Figure:
    ensure_font()
    fig = Figure(figsize=(w, h), dpi=100, facecolor="#ffffff")
    fig.subplots_adjust(left=0.16, right=0.96, top=0.88, bottom=0.22)
    return fig


def fig_channel_bar(rows: list[dict]) -> Figure:
    fig = _new()
    counter = Counter((r.get("channel") or "未分类") for r in rows)
    if not counter:
        return _empty(fig)
    items = counter.most_common(10)
    labels = [k for k, _ in items][::-1]
    values = [v for _, v in items][::-1]
    ax = fig.add_subplot(111)
    bars = ax.barh(labels, values, color="#378ADD", height=0.6)
    for b, v in zip(bars, values):
        ax.text(v, b.get_y() + b.get_height() / 2, f" {v}", va="center", fontsize=9,
                color="#185FA5")
    ax.set_title("内容频道分布", fontsize=12)
    ax.set_xlabel("记录数", fontsize=9)
    ax.tick_params(labelsize=9)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    return fig


def fig_level_pie(rows: list[dict]) -> Figure:
    fig = _new()
    counter = Counter((r.get("risk_level") or "无") for r in rows)
    data = [(lv, counter.get(lv, 0)) for lv in LEVEL_ORDER if counter.get(lv, 0)]
    if not data:
        return _empty(fig)
    ax = fig.add_subplot(111)
    colors = {"高": "#E24B4A", "中": "#EF9F27", "低": "#378ADD", "无": "#1D9E75"}
    ax.pie([v for _, v in data], labels=[f"{k}风险\n{v}条" for k, v in data],
           colors=[colors[k] for k, _ in data], autopct="%1.1f%%",
           startangle=90, textprops={"fontsize": 9},
           wedgeprops={"linewidth": 1, "edgecolor": "#ffffff"})
    ax.set_title("风险等级分布", fontsize=12)
    return fig


def _stopwords() -> set[str]:
    global _STOPWORDS
    if _STOPWORDS is None:
        from config.settings import STOPWORDS

        words: set[str] = set()
        try:
            with open(STOPWORDS, encoding="utf-8", errors="ignore") as fh:
                words = {ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")}
        except OSError:
            words = set()
        _STOPWORDS = words
    return _STOPWORDS


# 分词是全链路最贵的一步（834 条约 2s），高频词与词云共用同一份词频，
# 并按数据指纹缓存，避免每次切页/重绘都重复分词。
_WORDFREQ_CACHE: dict[tuple, Counter] = {}


def _rows_fingerprint(rows: list[dict]) -> tuple:
    """轻量指纹：记录数 + 每条 id 与文本长度，数据不变即可复用词频。"""
    return (len(rows), tuple((r.get("id"), len(r.get("clean_text") or "")) for r in rows))


def word_freq(rows: list[dict], top: int = 60) -> Counter:
    import jieba

    fp = _rows_fingerprint(rows)
    cached = _WORDFREQ_CACHE.get(fp)
    if cached is None:
        stop = _stopwords()
        counter: Counter = Counter()
        for r in rows:
            text = r.get("clean_text") or ""
            if not text:
                continue
            for w in jieba.lcut(text):
                if len(w) < 2 or w.isdigit() or w in stop:
                    continue
                counter[w] += 1
        cached = counter
        # 只保留最近一份，避免旧数据长期占用内存
        _WORDFREQ_CACHE.clear()
        _WORDFREQ_CACHE[fp] = cached
    return Counter(dict(cached.most_common(top)))


def fig_top_words(rows: list[dict], top: int = 12) -> Figure:
    fig = _new()
    counter = word_freq(rows, top=top * 2)
    if not counter:
        return _empty(fig)
    items = counter.most_common(top)
    labels = [k for k, _ in items][::-1]
    values = [v for _, v in items][::-1]
    ax = fig.add_subplot(111)
    bars = ax.barh(labels, values, color="#1D9E75", height=0.6)
    for b, v in zip(bars, values):
        ax.text(v, b.get_y() + b.get_height() / 2, f" {v}", va="center", fontsize=9,
                color="#0F6E56")
    ax.set_title(f"高频词 Top {len(items)}", fontsize=12)
    ax.tick_params(labelsize=10)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    return fig


def fig_wordcloud(rows: list[dict]) -> Figure:
    fig = _new(6.2, 3.8)
    freq = word_freq(rows, top=200)
    if not freq:
        return _empty(fig)
    try:
        from wordcloud import WordCloud
    except ImportError:
        return _empty(fig, "未安装 wordcloud")
    font = _find_cjk_font()
    wc = WordCloud(font_path=font, width=900, height=520, background_color="white",
                   colormap="viridis", max_words=120, margin=2)
    wc.generate_from_frequencies(freq)
    ax = fig.add_subplot(111)
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    ax.set_title("高频词云", fontsize=12)
    return fig


def fig_heatmap(rows: list[dict]) -> Figure:
    fig = _new(6.0, 3.8)
    channels = Counter((r.get("channel") or "未分类") for r in rows).most_common(8)
    if not channels:
        return _empty(fig)
    chans = [c for c, _ in channels]
    matrix = [[0] * len(LEVEL_ORDER) for _ in chans]
    index = {c: i for i, c in enumerate(chans)}
    for r in rows:
        ch = r.get("channel") or "未分类"
        lv = r.get("risk_level") or "无"
        if ch in index and lv in LEVEL_ORDER:
            matrix[index[ch]][LEVEL_ORDER.index(lv)] += 1

    ax = fig.add_subplot(111)
    im = ax.imshow(matrix, cmap="YlOrRd", aspect="auto")
    ax.set_xticks(range(len(LEVEL_ORDER)))
    ax.set_xticklabels([f"{lv}风险" for lv in LEVEL_ORDER], fontsize=9)
    ax.set_yticks(range(len(chans)))
    ax.set_yticklabels(chans, fontsize=9)
    for i in range(len(chans)):
        for j in range(len(LEVEL_ORDER)):
            v = matrix[i][j]
            ax.text(j, i, str(v), ha="center", va="center", fontsize=9,
                    color="#ffffff" if v > max(max(row) for row in matrix) * 0.6 else "#2C2C2A")
    ax.set_title("频道 × 风险等级 分布", fontsize=12)
    fig.colorbar(im, ax=ax, fraction=0.035, pad=0.03)
    return fig


CHARTS = {
    "channel": ("频道分布", fig_channel_bar),
    "level": ("风险等级", fig_level_pie),
    "words": ("高频词", fig_top_words),
    "wordcloud": ("词云", fig_wordcloud),
    "heatmap": ("热力图", fig_heatmap),
}
