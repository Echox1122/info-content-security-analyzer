"""生成文档统计快照：把当前数据库的真实统计写进 README 与系统说明书。

用法：
    python tools/gen_stats.py            # 只打印统计与将要写入的内容
    python tools/gen_stats.py --write    # 替换两处文档中的 STATS 区块
    python tools/gen_stats.py --db path  # 指定数据库（默认 config.DEFAULT_DB）

设计意图：数据集每轮都会重新采集，文档里的"多少条、什么分布"不应手写死；
本脚本只读数据库，把统计渲染成 Markdown 片段并替换标记之间的旧内容，
其余正文（方法、口径解释）保持人工维护。

只读：全部为 SELECT；重算口径仅内存分析，不写回数据库。
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import DEFAULT_DB, LEVEL_ORDER, SENSITIVE_WORDS  # noqa: E402
from core.analyzer import Analyzer  # noqa: E402
from core.database import Database  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BEGIN = "<!-- STATS:BEGIN 由 tools/gen_stats.py 自动生成，勿手改 -->"
END = "<!-- STATS:END -->"

TARGET_TOTAL = 500          # 考核要求：单次运行产出不少于 500 条
TARGET_COLUMNS = 20         # 导出 CSV / Excel 的列数

DOCS = [ROOT / "README.md", ROOT / "docs" / "系统说明书.md"]

SOURCE_LABELS = {"web": "网页抓取", "file": "文件导入", "api": "API 采集"}


def _pct(n: int, total: int) -> str:
    return f"{n / total * 100:.1f}%" if total else "—"


def _table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(["---"] * len(header)) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _level_rows(counter: Counter) -> list[list[str]]:
    total = sum(counter.values())
    rows = [[lv, counter.get(lv, 0), _pct(counter.get(lv, 0), total)]
            for lv in LEVEL_ORDER]
    rows.append(["**合计**", f"**{total}**", "**100%**" if total else "—"])
    return rows


def _source_rows(records: list[dict]) -> list[list[str]]:
    """按来源类型汇总；同类型再按来源名细分（取前 3，其余合并）。"""
    by_type = Counter(r.get("source_type") or "未知" for r in records)
    rows: list[list[str]] = []
    for stype, n in by_type.most_common():
        names = Counter((r.get("source_name") or "—") for r in records
                        if (r.get("source_type") or "未知") == stype)
        top = "、".join(f"{name} {cnt}" for name, cnt in names.most_common(3))
        if len(names) > 3:
            top += f" 等 {len(names)} 个来源"
        rows.append([SOURCE_LABELS.get(stype, stype), n, top])
    return rows


def build_block(db_path: Path) -> str:
    """渲染统计区块（不含标记本身）。"""
    db = Database(path=db_path)
    records = db.query(limit=200000)
    total = len(records)
    if not total:
        return "\n".join([
            f"**数据快照**：当前库 `{db_path.name}` 内暂无记录（0 条）。",
            "",
            "先在「数据采集」页采集，或运行 `python tools/build_dataset.py`；"
            "之后执行 `python tools/gen_stats.py --write` 即可刷新本节。",
        ])

    analyzed = sum(1 for r in records if r.get("analyzed"))
    stored = Counter((r.get("risk_level") or "无") for r in records)
    stored_cats = Counter((r.get("category") or "正常") for r in records if r.get("analyzed"))
    channels = {r.get("channel") for r in records if r.get("channel")}

    # 口径二：用当前词库对原始文本重新判定（不写库）
    analyzer = Analyzer(SENSITIVE_WORDS)
    analyzer.sentiment = staticmethod(lambda _t: None)  # 统计不需要情感分，省时
    live = Counter()
    diff = {"up": 0, "down": 0}
    order = {lv: i for i, lv in enumerate(LEVEL_ORDER)}
    for r in records:
        level = analyzer.analyze(r.get("raw_text") or "", r.get("title") or "")["risk_level"]
        live[level] += 1
        old = r.get("risk_level") or "无"
        if old != level:
            # LEVEL_ORDER 越靠前风险越高，索引变小 = 升档
            diff["up" if order[level] < order[old] else "down"] += 1
    changed = diff["up"] + diff["down"]

    source_rows = _source_rows(records)
    lines = [
        f"**数据快照**（{datetime.now():%Y-%m-%d %H:%M} 生成，只读统计）",
        "",
        _table(["指标", "值"], [
            ["记录总数", f"{total} 条"],
            ["考核规模（≥{} 条）".format(TARGET_TOTAL),
             "达标" if total >= TARGET_TOTAL else f"未达标（还差 {TARGET_TOTAL - total} 条）"],
            ["已分析", f"{analyzed} 条（{_pct(analyzed, total)}）"],
            ["覆盖频道", f"{len(channels)} 个"],
            ["导出列数", f"{TARGET_COLUMNS} 列（CSV / Excel 同表头）"],
        ]),
        "",
        "**口径一：落库判定**（数据库与导出 CSV 的实际值，界面默认显示）",
        "",
        _table(["风险等级", "条数", "占比"], _level_rows(stored)),
        "",
        "**类别分布（落库）**：" + "、".join(
            f"{cat} {n}" for cat, n in stored_cats.most_common()),
        "",
        "**口径二：当前词库实时重算**（界面点「重新分析」得到的值）",
        "",
        _table(["风险等级", "条数", "占比"], _level_rows(live)),
        "",
        f"**口径差异**：{changed} 条（{_pct(changed, total)}）与落库值不同 —— "
        f"降档 {diff['down']} 条、升档 {diff['up']} 条。"
        "落库值是入库当时的判定快照，实时重算反映词库与规则的后续迭代；"
        "原始文本永久保留，两套口径都可复现（`python tools/analyzer_selftest.py --db`）。",
        "",
        "**来源构成**",
        "",
        _table(["来源类型", "条数", "来源明细"], source_rows),
    ]
    return "\n".join(lines)


def _apply(path: Path, block: str) -> bool:
    """把 block 替换到标记之间；文件缺标记则跳过并提示。"""
    if not path.exists():
        print(f"跳过（文件不存在）：{path}")
        return False
    text = path.read_text(encoding="utf-8")
    start, end = text.find(BEGIN), text.find(END)
    if start < 0 or end < 0 or end < start:
        print(f"跳过（未找到 STATS 标记）：{path}")
        return False
    head, tail = text[:start + len(BEGIN)], text[end:]
    path.write_text(head + "\n\n" + block + "\n\n" + tail, encoding="utf-8", newline="\n")
    print(f"已更新：{path}")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="生成文档统计快照")
    ap.add_argument("--write", action="store_true", help="写入 README 与系统说明书")
    ap.add_argument("--db", default=str(DEFAULT_DB), help="数据库路径")
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"数据库不存在：{db_path}（先运行 main.py 或 build_dataset.py）")
        return 1

    block = build_block(db_path)
    print(block)
    if args.write:
        for doc in DOCS:
            _apply(doc, block)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
