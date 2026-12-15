"""网络数据获取：网页抓取、列表页批量采集、本地文件批量导入。

采集结果统一带来源标注（URL / 文件名）+ 采集时间戳 + 去重指纹。
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from config.settings import CRAWL_DELAY, CRAWL_THREADS, CRAWL_TIMEOUT, CRAWL_UA

NEWS_BASE = "https://www.chinanews.com.cn"
NEWS_LIST = NEWS_BASE + "/scroll-news/news{p}.html"

_TAIL = re.compile(r"【编辑[:：].*?】|责任编辑[:：].*$|\(完\)$")

# 通用列表页的链接筛选：排除导航/登录/下载类锚文本，优先收录像文章的地址
_NAV_WORDS = re.compile(
    r"登录|注册|首页|返回|更多|下载|客户端|APP|关于我们|联系我们|版权|广告|招聘|"
    r"English|无障碍|举报|隐私|协议|微博|微信|邮箱|订阅|RSS|网站地图")
_ARTICLE_HINT = re.compile(
    r"newsDetail|/comments/|/article|/content|/news/|/detail|\.s?html?$", re.I)
_NON_ARTICLE = re.compile(r"\.(jpe?g|png|gif|bmp|svg|pdf|zip|rar|mp4|mp3|css|js|ico)$", re.I)

# 来源名称展示：限定内置站点用中文名，其余站点直接显示域名，
# 避免任意网页都被标成"中国新闻网"导致来源标注失真。
_SOURCE_LABELS = {"chinanews.com.cn": "中国新闻网", "chinanews.com": "中国新闻网"}


def source_name_for(url: str) -> str:
    """按域名给出可读来源名（未知站点回落到域名）。"""
    host = (urlparse(url).netloc or "").lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return _SOURCE_LABELS.get(host, host or "网页采集")


def make_dedup_hash(title: str, text: str) -> str:
    norm = re.sub(r"\s+", "", text or "")[:2000]
    return hashlib.md5((f"{title}|{norm}").encode("utf-8")).hexdigest()


def build_record(*, source_type: str, source_name: str, source_url: str,
                 title: str, text: str, channel: str = "") -> dict:
    return {
        "dedup_hash": make_dedup_hash(title, text),
        "source_type": source_type,
        "source_name": source_name,
        "source_url": source_url,
        "crawl_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "channel": channel,
        "title": (title or "").strip()[:300],
        "raw_text": (text or "").strip(),
        "clean_text": "",
        "token_count": 0,
        "category": None,
        "risk_score": 0,
        "risk_level": None,
        "hit_words": "",
        "sentiment": None,
        "analyzed": 0,
    }


class Collector:
    """统一采集入口。"""

    def __init__(self, timeout: int = CRAWL_TIMEOUT, delay: float = CRAWL_DELAY,
                 threads: int = CRAWL_THREADS):
        self.timeout = timeout
        self.delay = delay
        self.threads = threads
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": CRAWL_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": NEWS_BASE + "/",
        })

    # ------------------------------------------------------------ 网页抓取
    def fetch(self, url: str, retries: int = 3) -> str | None:
        for attempt in range(retries):
            try:
                resp = self.session.get(url, timeout=self.timeout)
                # apparent_encoding 对部分中文页会误判（latin-1 / cp1252），
                # 导致 "åäº¬" 这类乱码入库。改为直接用原始字节逐一尝试，
                # 按「中文字符多、latin 噪声少」打分，选最优解码，不信任猜测值。
                best_text, best_score = "", -1.0
                for enc in ("utf-8", "gb18030", "gbk"):
                    try:
                        decoded = resp.content.decode(enc)
                    except (UnicodeDecodeError, LookupError):
                        continue
                    sample = decoded[:5000]
                    cjk = sum(1 for c in sample if "\u4e00" <= c <= "\u9fff")
                    noise = sum(1 for c in sample if "\u00c0" <= c <= "\u024f"
                                or "\u1e00" <= c <= "\u1eff")
                    score = cjk - noise * 10
                    if score > best_score:
                        best_text, best_score = decoded, score
                if best_score >= 0:
                    resp.encoding = "utf-8"  # 下面直接返回 best_text
                    if resp.status_code == 200:
                        time.sleep(self.delay)
                        return best_text
                resp.encoding = resp.apparent_encoding or "utf-8"
                if resp.status_code == 200:
                    time.sleep(self.delay)
                    return resp.text
            except requests.RequestException:
                time.sleep(0.5 * (attempt + 1))
        return None

    @staticmethod
    def _latin_garbage_ratio(text: str) -> float:
        """统计 latin 扩展区字符占比，用于识别二次编码乱码。

        覆盖 U+00C0–024F 与 U+1E00–1EFF 两段：后者包含 Ṡ ẃ Ḋ ẁ 等字符，
        中国新闻网视频页的二次编码乱码常落在此段，早期只查前一段会漏检。
        """
        if not text:
            return 0.0
        sample = text[:5000]
        garbage = sum(
            1 for c in sample
            if "\u00c0" <= c <= "\u024f" or "\u1e00" <= c <= "\u1eff"
        )
        return garbage / min(len(text), 5000)

    @staticmethod
    def extract_article(html_text: str) -> tuple[str, str]:
        """返回 (标题, 正文)。"""
        soup = BeautifulSoup(html_text, "lxml")
        title = soup.title.get_text(strip=True) if soup.title else ""
        title = re.sub(r"[-—_]\s*(中国新闻网|中新网).*$", "", title).strip()

        node = (soup.select_one("div.content_desc")
                or soup.select_one("div.left_zw")
                or soup.select_one("div#cont_1_1_2")
                or soup.select_one("article"))
        if node:
            body = node.get_text("\n", strip=True)
        else:
            paras = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
            body = "\n".join(p for p in paras if len(p) >= 15)
        body = _TAIL.sub("", body).strip()
        return title, body

    def crawl_article(self, url: str) -> dict | None:
        html_text = self.fetch(url)
        if not html_text:
            return None
        title, body = self.extract_article(html_text)
        if not title and not body:
            return None
        # 视频/图集等页面只有标题与播放器、无正文，不再用标题兜底：
        # 否则会产出 raw_text == title 的空壳记录，占用条数却无可分析内容。
        if not body or body.strip() == title.strip():
            return None
        # 二次编码等无法修复的乱码直接丢弃，避免脏数据入库污染分析与展示
        if self._latin_garbage_ratio(title) > 0.05 or self._latin_garbage_ratio(body) > 0.05:
            return None
        return build_record(source_type="web", source_name=source_name_for(url),
                            source_url=url, title=title, text=body)

    def crawl_url(self, url: str) -> dict | None:
        """抓取单个网页并抽取正文。"""
        return self.crawl_article(url)

    def _parse_news_list(self, page: int) -> list[dict]:
        html_text = self.fetch(NEWS_LIST.format(p=page))
        if not html_text:
            return []
        soup = BeautifulSoup(html_text, "lxml")
        items = []
        for li in soup.select("div.content_list li"):
            a = li.select_one("div.dd_bt a")
            if not a or not a.get("href"):
                continue
            channel_node = li.select_one("div.dd_lm")
            channel = channel_node.get_text(strip=True).strip("[]【】 ") if channel_node else ""
            items.append({
                "title": a.get_text(strip=True),
                "url": urljoin(NEWS_BASE, a["href"]),
                "channel": channel,
            })
        return items

    def crawl_news(self, pages: int = 5, limit: int | None = None,
                   fetch_body: bool = True,
                   progress: Callable[[int, int, str], None] | None = None,
                   skip_urls: Iterable[str] | None = None) -> list[dict]:
        """采集中国新闻网滚动新闻，可限制总条数、是否抓正文，并跳过已入库链接。"""
        known = set(skip_urls or ())
        skipped = 0
        metas: list[dict] = []
        for p in range(1, pages + 1):
            items = self._parse_news_list(p)
            fresh = [m for m in items if m["url"] not in known]
            skipped += len(items) - len(fresh)
            metas.extend(fresh)
            if limit and len(metas) >= limit:
                break
        if limit:
            metas = metas[:limit]
        if progress:
            note = f"（跳过已入库 {skipped} 条）" if skipped else ""
            progress(0, max(len(metas), 1), f"已解析 {len(metas)} 条新闻链接{note}，开始抓取正文")

        records: list[dict] = []
        if not fetch_body:
            for i, m in enumerate(metas, 1):
                rec = build_record(source_type="web", source_name="中国新闻网",
                                   source_url=m["url"], title=m["title"],
                                   text=m["title"], channel=m["channel"])
                records.append(rec)
                if progress and i % 20 == 0:
                    progress(i, len(metas), f"已采集 {i}/{len(metas)} 条")
            if progress:
                progress(len(metas), len(metas), "采集完成")
            return records

        done = 0
        with ThreadPoolExecutor(max_workers=self.threads) as pool:
            futures = {pool.submit(self.crawl_article, m["url"]): m for m in metas}
            for fut in as_completed(futures):
                meta = futures[fut]
                done += 1
                try:
                    rec = fut.result()
                except Exception:
                    rec = None
                if rec is None:
                    # 正文抓取失败、乱码或只有标题无正文：跳过。列表页标题同源也可能乱码，
                    # 不应作为兜底数据入库。
                    continue
                rec["channel"] = rec.get("channel") or meta["channel"]
                records.append(rec)
                if progress and (done % 10 == 0 or done == len(metas)):
                    progress(done, len(metas), f"已抓取正文 {done}/{len(metas)} 条")
        return records

    # ------------------------------------------------------------ 通用列表页
    def _list_candidates(self, html_text: str, base_url: str,
                         max_items: int = 200) -> list[dict]:
        """从列表页挑出"像文章"的同站链接。

        不做站点专用选择器，靠三条通用判据：标题长度像新闻、链接带日期或
        article 特征、排除导航/登录/下载类文字。分数高的优先，最多保留
        max_items 个候选，交给正文抓取阶段再筛一次。
        """
        soup = BeautifulSoup(html_text, "lxml")
        host = urlparse(base_url).netloc
        seen: set[str] = set()
        scored: list[tuple[int, str, str]] = []
        for a in soup.find_all("a", href=True):
            title = a.get_text(" ", strip=True)
            if not (8 <= len(title) <= 60) or _NAV_WORDS.search(title):
                continue
            href = urljoin(base_url, a["href"])
            parsed = urlparse(href)
            if parsed.netloc != host or href in seen:
                continue
            if parsed.path in ("", "/") or _NON_ARTICLE.search(parsed.path):
                continue
            seen.add(href)
            score = 0
            if _ARTICLE_HINT.search(href):
                score += 3
            if re.search(r"\d{4}", parsed.path):
                score += 2
            if len(title) >= 12:
                score += 1
            scored.append((score, title, href))
        scored.sort(key=lambda x: (-x[0], -len(x[1])))
        return [{"title": t, "url": u, "channel": ""} for _, t, u in scored[:max_items]]

    def crawl_generic_list(self, url: str, limit: int = 10,
                          fetch_body: bool = True,
                          progress: Callable[[int, int, str], None] | None = None,
                          skip_urls: Iterable[str] | None = None
                          ) -> list[dict]:
        """通用列表页批量采集：解析列表页候选链接，再逐篇抓正文。

        适用于服务端渲染的新闻列表页（新华网、央视网、澎湃、中新网等）；
        微博/抖音这类需要登录或脚本渲染的页面拿不到链接，会在界面提示改用
        本地文件导入。skip_urls 为库内已有来源链接，命中则跳过不重复请求。
        """
        html_text = self.fetch(url)
        if not html_text:
            return []
        # 候选池随上限放大（上限的 3 倍，最少 300、最多 3000），
        # 这样调大"条数上限"时不会因候选池只有 200 个而被截断。
        pool = max(300, min(int(limit or 60) * 3, 3000))
        found = self._list_candidates(html_text, url, max_items=pool)
        known = set(skip_urls or ())
        fresh = [m for m in found if m["url"] not in known]
        skipped = len(found) - len(fresh)
        metas = fresh[:limit] if limit else fresh
        if progress:
            note = f"（跳过已入库 {skipped} 个）" if skipped else ""
            progress(0, max(len(metas), 1),
                     f"列表页抽到 {len(found)} 个候选{note}，本次抓取 {len(metas)} 篇正文")
        if not metas:
            return []

        records: list[dict] = []
        if not fetch_body:
            for i, m in enumerate(metas, 1):
                records.append(build_record(
                    source_type="web", source_name=source_name_for(m["url"]),
                    source_url=m["url"], title=m["title"], text=m["title"]))
                if progress and i % 20 == 0:
                    progress(i, len(metas), f"已采集 {i}/{len(metas)} 条")
            return records

        done = 0
        with ThreadPoolExecutor(max_workers=self.threads) as pool:
            futures = {pool.submit(self.crawl_article, m["url"]): m for m in metas}
            for fut in as_completed(futures):
                done += 1
                try:
                    rec = fut.result()
                except Exception:
                    rec = None
                if rec is None:
                    continue
                records.append(rec)
                if progress and (done % 5 == 0 or done == len(metas)):
                    progress(done, len(metas), f"已抓取正文 {done}/{len(metas)} 条")
        return records

    # ------------------------------------------------------------ 文件导入
    def import_file(self, path: str | Path,
                    progress: Callable[[int, int, str], None] | None = None) -> list[dict]:
        """批量导入 txt / csv / json / jsonl。"""
        p = Path(path)
        suffix = p.suffix.lower()
        if suffix == ".csv":
            rows = self._read_csv(p)
        elif suffix in (".json",):
            rows = self._read_json(p)
        elif suffix in (".jsonl", ".ndjson"):
            rows = self._read_jsonl(p)
        else:
            rows = self._read_txt(p)

        records = []
        for r in rows:
            title = (r.get("title") or "").strip()
            text = (r.get("text") or "").strip()
            if not text and not title:
                continue
            records.append(build_record(
                source_type="file",
                source_name=p.name,
                source_url=p.resolve().as_uri(),
                title=title or text[:40],
                text=text or title,
                channel=(r.get("channel") or "本地文件").strip(),
            ))
        if progress:
            progress(len(records), len(records), f"从 {p.name} 导入 {len(records)} 条")
        return records

    @staticmethod
    def _read_text_any(p: Path) -> str:
        raw = p.read_bytes()
        for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="ignore")

    def _read_csv(self, p: Path) -> list[dict]:
        text = self._read_text_any(p)
        # 用 StringIO 交给 csv 模块自己切行：正文里的引号包裹换行才能正确解析，
        # splitlines() 预切行会把多行字段从中间拆断导致字段错位
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            return []
        fields = [f.strip() for f in reader.fieldnames]
        def pick(cands: Iterable[str]) -> str | None:
            for c in cands:
                for f in fields:
                    if f.lower() == c.lower():
                        return f
            return None
        text_col = pick(["text", "content", "正文", "内容", "body", "原始正文", "清洗正文"])
        title_col = pick(["title", "标题", "name"])
        chan_col = pick(["channel", "频道", "类别", "category"])
        rows = []
        for row in reader:
            if text_col:
                body = row.get(text_col, "")
            else:
                body = max(row.values(), key=lambda v: len(v or ""))
            rows.append({
                "title": row.get(title_col, "") if title_col else "",
                "text": body,
                "channel": row.get(chan_col, "") if chan_col else "",
            })
        return rows

    def _read_json(self, p: Path) -> list[dict]:
        data = json.loads(self._read_text_any(p))
        if isinstance(data, dict):
            data = data.get("records") or data.get("data") or [data]
        out = []
        for item in data:
            if not isinstance(item, dict):
                continue
            out.append({
                "title": str(item.get("title") or item.get("标题") or ""),
                "text": str(item.get("text") or item.get("content")
                            or item.get("内容") or item.get("正文") or ""),
                "channel": str(item.get("channel") or item.get("频道") or ""),
            })
        return out

    def _read_jsonl(self, p: Path) -> list[dict]:
        out = []
        for line in self._read_text_any(p).splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            out.append({
                "title": str(item.get("title") or ""),
                "text": str(item.get("text") or item.get("content") or ""),
                "channel": str(item.get("channel") or ""),
            })
        return out

    def _read_txt(self, p: Path) -> list[dict]:
        text = self._read_text_any(p)
        chunks = [c.strip() for c in re.split(r"\n\s*\n", text) if c.strip()]
        if len(chunks) <= 1:
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if len(lines) > 3:
                chunks = lines
        return [{"title": c[:40], "text": c} for c in chunks]
