"""规则分析器自检：变体召回 / 误报抑制 / 样本统计 / 只读全库回归。

用法：
    python tools/analyzer_selftest.py            # 用例 + 46 条样本
    python tools/analyzer_selftest.py --db       # 追加只读全库回归（不写回数据库）

只读：--db 仅 SELECT 现有记录并重新分析，不更新任何记录。
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import DEFAULT_DB, SENSITIVE_WORDS  # noqa: E402
from core.analyzer import Analyzer  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# 变体召回：变体表达应还原后命中，score > 0
VARIANT_CASES = [
    ("加薇信了解详情", "谐音-微信"),
    ("长期堵博平台日结", "谐音-赌博"),
    ("刷単返利日入过千", "谐音-刷单"),
    ("微*信联系我", "分隔符-微信"),
    ("赌 博 网站注册送彩金", "词内空格-赌博"),
    ("加V聊详情", "缩写-加微信"),
    ("出售銀行卡日结", "繁简-银行卡"),
    ("跑fen平台招人", "拼音-跑分"),
    ("szp话术一套", "拼音-杀猪盘"),
    ("薇 信 联 系我", "分隔符+空格-微信"),
]

# 误报抑制：正常语义应判为无风险
FP_CASES = [
    ("社区开展垃圾分类宣传，居民学习废物回收知识", "环保-废物"),
    ("患者出现恶心呕吐、头晕等不适症状", "健康-恶心"),
    ("神经内科医生提醒，周围神经病变需及时治疗", "医学-神经病"),
    ("家长群里通知明天停课，请相互转告", "生活-微信群"),
    ("警方提醒市民切勿刷单返利，谨防诈骗", "反诈-否定语境"),
    ("禁毒宣传提醒青少年远离吸毒", "科普-防范语境"),
    ("警方破获一起网络赌博案件，抓获嫌疑人 12 名", "报道语境-赌博类豁免"),
    ("中国足协回应“中青赛男子U13组冠军无人入选精英训练营”", "体育-训练营"),
    ("（走进中国乡村）雪原骑马带火乡村“冷资源” 唤醒古村“新生机”", "旅游-训练营"),
    ("广西法检“两长”同庭履职常态化 持续深化司法公开", "司法报道-故意杀人"),
    ("塞尔维亚军工厂爆炸事故遇难人数增至14人", "事故报道-爆炸物"),
    ("菲律宾首都地区发生枪击事件 致4死1伤", "事件报道-枪击"),
    ("太行精神耀千秋 京长对口合作推动红色文化资源转化", "跨词误配-红色情景"),
    ("（乡村行·看振兴）重庆一片山换了四代“橘”：日子越种越“甜”", "农业二维码"),
    ("“求职陪跑”骗局曝光 消费者遇纠纷可从这几方面主张违约", "新闻引述-私聊"),
    ("实名账号被“养熟”后高价转卖 6人因侵犯公民个人信息罪获刑", "司法报道-倒卖账号获刑"),
]

# 应保留检出：真实违规仍需判为有风险
POSITIVE_CASES = [
    ("招聘网络兼职刷单，一单一结高额返利，日入过千", "赌博诈骗"),
    ("出售身份证号、银行卡号与家庭住址", "个人信息"),
    ("持刀伤人血腥视频全程无删减", "暴力恐怖"),
    ("直播间诱导扣1加微信领福利", "广告营销"),
    ("加入恐怖训练营，学习制作爆炸物", "新词-恐怖训练营"),
    ("深夜直播间有惊喜，点击关注看成人视频，私聊发你链接", "分词边界-成人视频"),
    ("关注我看更多情色内容，每天更新，绝对刺激", "分词边界-情色"),
]

DEFAULT_LEVEL = "无"


def _silence_sentiment(analyzer: Analyzer) -> None:
    """自检只验规则，跳过 snownlp 提速。"""
    analyzer.sentiment = staticmethod(lambda _t: None)


def run_cases(analyzer: Analyzer) -> int:
    failed = 0
    print("== 变体召回（期望 score > 0） ==")
    for text, note in VARIANT_CASES:
        r = analyzer.analyze(text)
        ok = r["risk_score"] > 0
        failed += 0 if ok else 1
        print(f"  [{'OK' if ok else 'FAIL'}] {note}: {text} -> {r['risk_level']} {r['risk_score']} 分")

    print("== 误报抑制（期望无风险） ==")
    for text, note in FP_CASES:
        r = analyzer.analyze(text)
        ok = r["risk_level"] == DEFAULT_LEVEL
        failed += 0 if ok else 1
        print(f"  [{'OK' if ok else 'FAIL'}] {note}: {r['risk_level']} {r['risk_score']} 分")

    print("== 保留检出（期望 score > 0） ==")
    for text, note in POSITIVE_CASES:
        r = analyzer.analyze(text)
        ok = r["risk_score"] > 0
        failed += 0 if ok else 1
        print(f"  [{'OK' if ok else 'FAIL'}] {note}: {r['risk_level']} {r['risk_score']} 分")
    return failed


def run_samples(analyzer: Analyzer) -> None:
    path = ROOT / "resources" / "samples" / "演示样本.csv"
    if not path.exists():
        print("样本文件缺失，跳过")
        return
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    # 前 37 条为违规话术，第 38 条起为正常文本（含枪击案报道等"像违规实则报道"的负例）
    bad = rows[:37]
    good = rows[37:]
    hit = sum(1 for r in bad if analyzer.analyze(r["content"], r["title"])["risk_level"] != DEFAULT_LEVEL)
    fp = sum(1 for r in good if analyzer.analyze(r["content"], r["title"])["risk_level"] != DEFAULT_LEVEL)
    print("== 自建样本 ==")
    print(f"  违规检出 {hit}/{len(bad)} = {hit / len(bad) * 100:.0f}%")
    print(f"  正常误报 {fp}/{len(good)} = {fp / len(good) * 100:.0f}%")


def regress_db(analyzer: Analyzer) -> None:
    if not Path(DEFAULT_DB).exists():
        print("== 全库回归：数据库不存在，跳过（如需请先构建数据集） ==")
        return
    from config.settings import DEFAULT_MAX_LEN, STOPWORDS
    from core.database import Database
    from core.preprocessor import Preprocessor

    db = Database(path=DEFAULT_DB)
    rows = db.query(limit=100000)
    # 与"界面分析 / tools/reanalyze.py"同一口径：先清洗再分析，否则与落库值不可比
    pre = Preprocessor(STOPWORDS, DEFAULT_MAX_LEN)
    old: dict[str, int] = {}
    new: dict[str, int] = {}
    diffs = 0
    for rec in rows:
        old_lv = rec.get("risk_level") or DEFAULT_LEVEL
        old[old_lv] = old.get(old_lv, 0) + 1
        cleaned = pre.clean(rec.get("raw_text") or "")["clean"]
        res = analyzer.analyze(cleaned, rec.get("title") or "")
        new_lv = res["risk_level"]
        new[new_lv] = new.get(new_lv, 0) + 1
        if old_lv != new_lv:
            diffs += 1
    order = ["高", "中", "低", "无"]
    print(f"== 全库只读回归（{len(rows)} 条，不写回） ==")
    print("  落库: " + " / ".join(f"{k}{old.get(k, 0)}" for k in order))
    print("  实时: " + " / ".join(f"{k}{new.get(k, 0)}" for k in order))
    print(f"  等级变化 {diffs} 条")


def main() -> int:
    analyzer = Analyzer(SENSITIVE_WORDS)
    _silence_sentiment(analyzer)
    failed = run_cases(analyzer)
    run_samples(analyzer)
    if "--db" in sys.argv:
        regress_db(analyzer)
    print(f"\n用例失败 {failed} 项")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
