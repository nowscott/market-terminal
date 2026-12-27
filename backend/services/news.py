"""近 30 日多源资讯抓取、去重、情绪与主题分析。

来源：
- 东方财富站内文章搜索（覆盖证券时报、上海证券报、界面新闻等众多媒体）
- 新浪财经滚动新闻
- 上市公司公告（东方财富公告库）
- 券商研报（东方财富研报库）
- 对高重要度文章进一步抓取正文，供 AI 对话引用
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
import time
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit, urlunsplit

from ..cache import CacheManager
from ..config import NEWS_WINDOW_DAYS, TZ, iso_now, now_bj
from ..providers import eastmoney as em
from ..providers import sina
from ..providers import web
from ..store import Store
from ..utils import clean_ticker_name
from .market import MarketService

# ---------------------------------------------------------------------------
# 中文财经词典情绪（轻量、可解释；非投资级 NLP）
# ---------------------------------------------------------------------------

POSITIVE_PHRASES: dict[str, float] = {
    "创历史新高": 2.2, "超预期": 2.0, "扭亏为盈": 2.0, "大幅增长": 1.8, "涨价": 1.5,
    "提价": 1.5, "涨停": 1.5, "大涨": 1.5, "利好": 1.4, "回购": 1.4, "预增": 1.4,
    "突破": 1.2, "创新高": 1.6, "复苏": 1.2, "回暖": 1.2, "增长": 1.0, "盈利": 0.8,
    "改善": 1.0, "强劲": 1.1, "反弹": 0.9, "上涨": 0.9, "增持": 1.3, "分红": 1.1,
    "中标": 1.3, "签约": 1.0, "合作": 0.8, "获批": 1.2, "订单": 0.9, "景气": 1.1,
    "领先": 0.8, "扩张": 0.8, "提升": 0.8, "扩产": 0.8, "买入": 1.2, "推荐": 0.8,
    "增持评级": 1.2, "首次覆盖": 0.8, "发展": 0.3, "优化": 0.5, "稳健": 0.6,
}

NEGATIVE_PHRASES: dict[str, float] = {
    "大幅下滑": 2.0, "不及预期": 2.0, "低于预期": 2.0, "亏损扩大": 2.0, "退市风险": 2.2,
    "立案调查": 2.2, "被立案": 2.2, "违规": 1.4, "处罚": 1.4, "罚款": 1.2, "预亏": 1.8,
    "下修": 1.6, "爆雷": 2.0, "违约": 2.0, "冻结": 1.4, "调查": 1.1, "警示": 1.2,
    "利空": 1.4, "大跌": 1.5, "跌停": 1.5, "下跌": 0.9, "承压": 1.1, "疲软": 1.2,
    "萎缩": 1.3, "裁员": 1.2, "关停": 1.2, "停牌": 0.7, "问询": 1.1, "减持": 1.3,
    "亏损": 1.3, "下滑": 1.2, "风险": 0.8, "担忧": 0.9, "谨慎": 0.7, "降价": 1.0,
    "诉讼": 0.8, "利空消息": 1.5, "监管": 0.4, "警示函": 1.5, "监管函": 1.1,
    "质押": 0.6, "商誉减值": 1.8, "减值": 1.0, "压力": 0.7, "探底": 0.7,
}

HOT_WORDS = {
    "业绩", "分红", "回购", "增持", "减持", "政策", "监管", "处罚", "立案", "订单",
    "中标", "涨价", "降价", "超预期", "不及预期", "重组", "并购", "关税", "出口",
    "降息", "加息", "退市", "限售", "解禁", "股东大会", "战略合作", "控制权",
}

TOPIC_LEXICON = [
    "白酒", "消费", "渠道", "提价", "分红", "回购", "增持", "减持", "业绩", "超预期",
    "不及预期", "涨价", "降价", "关税", "出口", "内需", "政策", "监管", "处罚", "调查",
    "立案", "重组", "并购", "订单", "中标", "签约", "合作", "研发", "创新", "扩产",
    "产能", "库存", "动销", "批价", "春节", "旺季", "人工智能", "算力", "芯片",
    "半导体", "光刻机", "国产替代", "新能源", "锂电池", "储能", "光伏", "风电",
    "汽车", "销量", "出海", "机器人", "自动驾驶", "低空经济", "商业航天", "卫星",
    "稀土", "黄金", "银行", "保险", "券商", "房地产", "基建", "医药", "创新药",
    "医保", "集采", "军工", "电力", "煤炭", "有色", "钢铁", "化工", "农业", "猪价",
    "食品饮料", "旅游", "免税", "教育", "游戏", "传媒", "互联网", "华为", "苹果",
    "英伟达", "台积电", "美联储", "降息", "加息", "汇率", "人民币", "国债", "利率",
    "流动性", "IPO", "再融资", "退市", "北向资金", "融资融券", "市值管理", "央企",
    "国企改革", "十五五", "经济工作会议", "新质生产力", "反内卷", "以旧换新",
    "促消费", "AI", "大模型", "智能驾驶", "固态电池", "脑机接口", "可控核聚变",
    "数据中心", "液冷", "PCB", "铜价", "铝价", "油价", "金价", "航运", "港口",
]

MEME_STOP_TITLE_PREFIX = "【"

STOCK_ALIASES: dict[str, list[str]] = {
    "贵州茅台": ["茅台"],
    "中国平安": ["平安集团"],
    "宁德时代": ["CATL"],
    "比亚迪": ["比亚迪汽车"],
    "中芯国际": ["中芯"],
    "五粮液": ["五粮液集团"],
}

# 备用新浪行业分类较宽泛；为常见主题添加检索同义词，避免“半导体”“白酒”等搜索落空
INDUSTRY_ALIASES: dict[str, list[str]] = {
    "酿酒行业": ["白酒"],
    "电子器件": ["半导体", "芯片", "电子"],
    "电子信息": ["软件", "半导体", "人工智能"],
    "金融行业": ["银行", "券商", "保险"],
    "电器行业": ["电池", "光伏", "储能", "家电"],
    "发电设备": ["光伏", "风电", "储能", "电力设备"],
    "汽车制造": ["汽车", "新能源车", "零部件"],
    "生物制药": ["医药", "创新药", "生物医药"],
    "医疗器械": ["医疗器械", "医疗"],
    "化工行业": ["化工", "化纤", "新材料"],
    "有色金属": ["有色", "黄金", "稀土", "铜"],
    "煤炭行业": ["煤炭", "焦煤"],
    "农林牧渔": ["农业", "养殖", "种业"],
    "食品行业": ["食品", "乳业", "饮料"],
    "商业百货": ["消费", "零售"],
    "传媒娱乐": ["传媒", "游戏", "影视"],
    "环保行业": ["环保", "碳中和"],
    "建筑建材": ["基建", "建筑", "建材", "水泥"],
    "交通运输": ["物流", "航运", "港口", "快递"],
    "公路桥梁": ["高速公路", "公路"],
    "房地产": ["房地产", "地产"],
    "钢铁行业": ["钢铁", "特钢"],
    "石油行业": ["石油", "油气", "原油"],
    "电力行业": ["电力", "电网", "电价"],
    "机械行业": ["机械", "工程机械", "机器人", "设备"],
    "飞机制造": ["航空", "大飞机", "军工"],
    "船舶制造": ["船舶", "造船", "航运"],
    "纺织行业": ["纺织", "服装"],
    "家电行业": ["家电", "空调", "白电"],
}

PROVINCE_PREFIXES = (
    "贵州", "云南", "山西", "四川", "安徽", "江苏", "浙江", "广东", "山东", "河南",
    "河北", "湖北", "湖南", "江西", "福建", "辽宁", "吉林", "黑龙江", "陕西", "甘肃",
    "宁夏", "新疆", "青海", "海南", "广西", "内蒙古", "上海", "北京", "天津", "重庆",
    "西藏", "深圳",
)

CORPORATE_FOCUS_WORDS = (
    "回购", "增持", "减持", "中标", "签约", "股东", "董事会", "监事会", "授信",
    "贷款", "借款", "质押", "解禁", "定增", "配股", "可转债", "子公司", "实控人",
    "董事长", "总经理", "监事", "会计师事务所", "股权激励", "员工持股",
)


def stock_alias_terms(name: str) -> list[str]:
    terms: list[str] = []

    def add(term: str) -> None:
        t = (term or "").strip()
        if t and t not in terms:
            terms.append(t)

    add(name)
    for t in STOCK_ALIASES.get(name, []):
        add(t)
    if len(name) >= 4 and name.startswith(PROVINCE_PREFIXES):
        add(name[2:])
    return terms


def industry_alias_terms(name: str) -> tuple[str, str, list[str]]:
    clean = clean_ticker_name(name)
    core = clean[:-2] if clean.endswith("行业") else clean
    terms: list[str] = []
    for t in [clean, core] + INDUSTRY_ALIASES.get(name, []) + INDUSTRY_ALIASES.get(clean, []):
        t = (t or "").strip()
        if t and t not in terms:
            terms.append(t)
    return clean, core, terms


def strip_title(title: str) -> str:
    t = re.sub(r"\s+", " ", em.strip_html(title)).strip()
    return t[:300]


def normalize_key(text: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", (text or "").lower())[:60]


def normalize_url(url: str) -> str:
    try:
        p = urlsplit(url)
        return urlunsplit((p.scheme, p.netloc, p.path, "", ""))
    except ValueError:
        return url


def parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), TZ)
        except (ValueError, OSError, OverflowError):
            return None
    s = str(value).strip()
    if not s:
        return None
    s = s.replace("T", " ")
    s = s[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=TZ)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(str(value))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=TZ)
        return dt.astimezone(TZ)
    except ValueError:
        return None


def sentiment_analyze(title: str, body: str = "") -> tuple[str, float, dict[str, Any]]:
    title = title or ""
    body = body or ""
    pos = 0.0
    neg = 0.0
    hits_pos: list[str] = []
    hits_neg: list[str] = []
    for word, weight in POSITIVE_PHRASES.items():
        c = title.count(word) * 2 + body.count(word)
        if c:
            pos += weight * c
            hits_pos.append(word)
    for word, weight in NEGATIVE_PHRASES.items():
        c = title.count(word) * 2 + body.count(word)
        if c:
            neg += weight * c
            hits_neg.append(word)
    raw = (pos - neg) / (pos + neg + 2.2)
    score = round(max(-0.95, min(0.95, raw)), 3)
    if score >= 0.12:
        label = "positive"
    elif score <= -0.12:
        label = "negative"
    else:
        label = "neutral"
    return label, score, {"positive_hits": hits_pos[:5], "negative_hits": hits_neg[:5]}


def extract_keywords(title: str, body: str = "", limit: int = 6) -> list[str]:
    text = f"{title} {body}"
    counts: dict[str, int] = {}
    for word in TOPIC_LEXICON:
        c = title.count(word) * 3 + body.count(word)
        if c:
            counts[word] = c
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    return [w for w, _ in ranked[:limit]]


class NewsService:
    def __init__(self, store: Store, cache: CacheManager, market: MarketService):
        self.store = store
        self.cache = cache
        self.market = market

    # ------------------------------------------------------------------ public
    async def get_news(
        self,
        kind: str = "market",
        code: str | None = None,
        secid: str | None = None,
        name: str | None = None,
        days: int | None = None,
        *,
        force: bool = False,
        limit: int | None = None,
    ) -> dict[str, Any]:
        general = self.store.setting_get("general", {})
        days = max(7, min(60, int(days or general.get("news_days") or NEWS_WINDOW_DAYS)))
        limit = int(limit or general.get("max_articles") or 220)
        kind = kind if kind in ("stock", "industry", "market") else "market"
        code = str(code or "").strip() or ("market" if kind == "market" else None)
        if kind == "market":
            code = "market"
            name = "全市场"
            secid = None
        key = f"news:{kind}:{code}:{days}:{limit}"
        ttl = 600 if kind == "market" else 1800

        async def loader() -> dict[str, Any]:
            return await self._load_bundle(kind, code, secid, name, days, limit)

        res = await self.cache.get_or_refresh(key, ttl, loader, force=force)
        bundle = dict(res["data"])
        bundle["meta"] = {
            "stale": bool(res.get("stale")),
            "age_seconds": res.get("age_seconds"),
            "fetched_at": bundle.get("fetched_at"),
            "error": res.get("error"),
            "mode": "cached" if res.get("stale") else "live",
        }
        return bundle

    # ------------------------------------------------------------------ loader
    async def _load_bundle(
        self,
        kind: str,
        code: str | None,
        secid: str | None,
        name: str | None,
        days: int,
        limit: int,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        now = now_bj()
        start_dt = now - timedelta(days=days)
        statuses: list[dict[str, Any]] = []
        raw_articles: list[dict[str, Any]] = []
        relevance_words: set[str] = set()
        alias_words: set[str] = set()
        name = (name or "").strip()
        code = (code or "").strip()
        clean = ""
        if kind == "market":
            clean = "全市场"
            relevance_words = set()
        else:
            clean = clean_ticker_name(name) if kind == "industry" else name
            terms = industry_alias_terms(name)[2] if kind == "industry" else stock_alias_terms(name)
            relevance_words = {x.lower() for x in terms + [code] if x}
            if kind == "industry":
                # 宽泛行业分类的同义词（如 金融行业→银行/券商/保险）只在标题确实讨论该行业时计入，
                # 避免“某公司获银行贷款”这类标题中出现银行二字的公司公告挤占行业情报。
                alias_words = {x.lower() for x in terms[2:] if len(x) >= 2}
            else:
                alias_words = {x.lower() for x in terms[1:] if len(x) >= 2}

        # ---- 组装各来源查询 ----
        # 重要：东方财富搜索 sort=time 只覆盖最近几天；默认相关度排序在近30日上的时间覆盖更完整。
        # 因此以 default 排序为主，另补 time 排序确保最新资讯不遗漏。
        query_pages: dict[tuple[str, str], int] = {}

        def add_query(keyword: str, pages: int, sort: str = "default") -> None:
            kw = (keyword or "").strip()
            if not kw:
                return
            key = (kw, sort)
            query_pages[key] = max(query_pages.get(key, 0), int(pages))

        components: list[dict[str, Any]] = []
        if kind == "stock":
            if clean:
                add_query(clean, 4, "default")
                add_query(clean, 1, "time")
                add_query(code, 1, "default")
                for alias in stock_alias_terms(name)[1:2]:
                    add_query(alias, 1, "default")
        elif kind == "industry":
            clean, core, terms = industry_alias_terms(name)
            add_query(clean, 2, "default")
            add_query(f"{core}板块", 2, "default")
            add_query(f"{core}行业", 1, "default")
            add_query(f"{core}股", 1, "default")
            for alias in terms[2:4]:
                add_query(f"{alias}板块", 1, "default")
            try:
                comp = await self.market.get_components(code or "", size=100)
                components = comp["data"]["items"]
                leaders = sorted(components, key=lambda x: x.get("market_cap") or 0, reverse=True)[:2]
                for leader in leaders:
                    if leader.get("name"):
                        add_query(leader["name"], 1, "default")
                        relevance_words.add(leader["name"].lower())
            except Exception as exc:  # noqa: BLE001
                statuses.append(
                    {"id": "components", "name": "行业成分股", "ok": False, "count": 0,
                     "latency_ms": 0, "error": str(exc)}
                )
        else:
            add_query("A股市场", 2, "default")
            add_query("A股", 1, "time")
            add_query("A股", 1, "default")
            add_query("资本市场", 1, "default")
            add_query("宏观经济", 1, "default")
        flat_queries = [
            (kw, pg, srt)
            for (kw, srt), pages in query_pages.items()
            for pg in range(1, pages + 1)
        ]

        async def timed_source(
            source_id: str, source_name: str, fn: Callable[[], Awaitable[Any]], counter: Callable[[Any], int] | None = None
        ) -> Any:
            t = time.perf_counter()
            try:
                result = await fn()
                cnt = counter(result) if counter else (len(result) if hasattr(result, "__len__") else 0)
                statuses.append(
                    {"id": source_id, "name": source_name, "ok": True, "count": int(cnt),
                     "latency_ms": int((time.perf_counter() - t) * 1000), "error": ""}
                )
                return result
            except Exception as exc:  # noqa: BLE001
                statuses.append(
                    {"id": source_id, "name": source_name, "ok": False, "count": 0,
                     "latency_ms": int((time.perf_counter() - t) * 1000), "error": f"{type(exc).__name__}: {exc}"[:240]}
                )
                return []

        async def fetch_em_query(kw: str, page: int, sort: str) -> dict[str, Any]:
            res = await em.search_articles(kw, page=page, size=50, sort=sort)
            for it in res["items"]:
                it["_query"] = kw
            return res

        em_tasks = [
            timed_source(
                f"em_search_{i}", "东方财富·资讯搜索",
                (lambda kw=kw, pg=pg, srt=srt: fetch_em_query(kw, pg, srt)),
                counter=lambda r: len(r.get("items") or []) if isinstance(r, dict) else 0,
            )
            for i, (kw, pg, srt) in enumerate(flat_queries)
        ]

        async def fetch_ann() -> list[dict[str, Any]]:
            return await em.fetch_announcements(code, page_size=60) if kind == "stock" else []

        async def fetch_rep() -> list[dict[str, Any]]:
            if kind != "stock":
                return []
            begin = (now - timedelta(days=90)).strftime("%Y-%m-%d")
            end = now.strftime("%Y-%m-%d")
            return await em.fetch_research(code, begin, end, page_size=50)

        ann_task = timed_source("announcements", "上市公司公告", fetch_ann)
        rep_task = timed_source("research", "券商研报", fetch_rep)
        sina_task = timed_source("sina", "新浪财经·滚动新闻", lambda: sina.fetch_roll(pages=4))

        results = await asyncio.gather(*em_tasks, ann_task, rep_task, sina_task)
        n_em = len(em_tasks)
        em_results = results[:n_em]
        anns, reps, sina_items = results[n_em], results[n_em + 1], results[n_em + 2]

        # ---- 合并东方财富搜索 ----
        for res in em_results:
            if not isinstance(res, dict):
                continue
            kw = (res.get("keyword") or "").lower()
            for it in res.get("items") or []:
                dt = parse_dt(it.get("date"))
                if not dt or dt < start_dt or dt > now + timedelta(minutes=10):
                    continue
                body = em.strip_html(it.get("content"))
                title = strip_title(it.get("title"))
                if not title:
                    continue
                raw_articles.append(
                    {
                        "title": title,
                        "summary": body[:260],
                        "content": body,
                        "published_at": dt.isoformat(timespec="seconds"),
                        "source": it.get("media") or "东方财富",
                        "channel": "东方财富·资讯搜索",
                        "kind": "news",
                        "url": it.get("url") or "",
                        "_query": kw,
                        "_provider": "eastmoney",
                    }
                )

        # ---- 新浪滚动 ----
        for it in sina_items:
            dt = parse_dt(it.get("ctime"))
            if not dt or dt < start_dt or dt > now + timedelta(minutes=10):
                continue
            title = strip_title(it.get("title"))
            if not title:
                continue
            raw_articles.append(
                {
                    "title": title,
                    "summary": (it.get("summary") or "")[:260],
                    "content": it.get("summary") or "",
                    "published_at": dt.isoformat(timespec="seconds"),
                    "source": it.get("media") or "新浪财经",
                    "channel": "新浪财经·滚动新闻",
                    "kind": "news",
                    "url": it.get("url") or "",
                    "_query": "sina",
                    "_provider": "sina",
                }
            )

        # ---- 公告 ----
        for it in anns:
            dt = parse_dt(it.get("date"))
            if not dt or dt < start_dt or dt > now + timedelta(minutes=10):
                continue
            raw_articles.append(
                {
                    "title": strip_title(it.get("title")),
                    "summary": it.get("summary") or "上市公司公告",
                    "content": it.get("summary") or "",
                    "published_at": dt.isoformat(timespec="seconds"),
                    "source": "上市公司公告",
                    "channel": "公司公告",
                    "kind": "announcement",
                    "url": it.get("url") or "",
                    "_query": code,
                    "_provider": "eastmoney_ann",
                    "_rating": "",
                }
            )

        # ---- 研报 ----
        for it in reps:
            dt = parse_dt(it.get("date"))
            if not dt or dt < start_dt or dt > now + timedelta(minutes=10):
                continue
            raw_articles.append(
                {
                    "title": strip_title(it.get("title")),
                    "summary": it.get("summary") or "券商研究报告",
                    "content": it.get("summary") or "",
                    "published_at": dt.isoformat(timespec="seconds"),
                    "source": it.get("org") or "研究机构",
                    "channel": "券商研报",
                    "kind": "research",
                    "url": it.get("url") or "",
                    "_query": code,
                    "_provider": "eastmoney_research",
                    "_rating": it.get("rating") or "",
                }
            )

        # ---- 过滤与去重 ----
        filtered: list[dict[str, Any]] = []
        for a in raw_articles:
            title_l = a["title"].lower()
            body_l = (a.get("content") or "").lower()
            if a["kind"] == "news":
                if kind == "market":
                    # 排除与证券市场关联很弱的泛娱乐内容（保守策略：仅依赖新浪财经频道的原始分类）
                    pass
                else:
                    # 对个股/行业严格以标题相关性为准，避免“正文顺带提及”的泛财经快讯挤占榜单
                    title_hit_ok = any(w in title_l for w in relevance_words if len(w) >= 2)
                    if not title_hit_ok:
                        continue
                    if kind == "industry":
                        primary_hit = any(
                            w in title_l for w in (relevance_words - alias_words) if len(w) >= 2
                        )
                        alias_hit = any(w in title_l for w in alias_words if len(w) >= 2)
                        if alias_hit and not primary_hit and any(w in title_l for w in CORPORATE_FOCUS_WORDS):
                            continue
            if len(a["title"]) < 5:
                continue
            filtered.append(a)

        deduped: list[dict[str, Any]] = []
        title_index: dict[str, int] = {}
        url_index: dict[str, int] = {}
        for a in filtered:
            tkey = normalize_key(a["title"])
            ukey = normalize_url(a.get("url") or "")
            idx = url_index.get(ukey) if ukey else None
            if idx is None and tkey:
                idx = title_index.get(tkey)
            if idx is not None:
                existing = deduped[idx]
                if len(a.get("content") or "") > len(existing.get("content") or ""):
                    existing["content"] = a["content"]
                    existing["summary"] = a.get("summary") or existing.get("summary")
                if a["channel"] not in existing.setdefault("channels", [existing["channel"]]):
                    existing["channels"].append(a["channel"])
                if a["source"] and a["source"] not in existing.get("publishers", [existing["source"]]):
                    existing.setdefault("publishers", [existing["source"]]).append(a["source"])
                # 评级/研报类型优先保留
                if existing["kind"] == "news" and a["kind"] != "news":
                    existing["kind"] = a["kind"]
                    existing["channel"] = a["channel"]
            else:
                if tkey and len(tkey) >= 5:
                    title_index[tkey] = len(deduped)
                if ukey:
                    url_index[ukey] = len(deduped)
                deduped.append(a)

        # ---- 情绪、关键词、重要度 ----
        for a in deduped:
            dt = parse_dt(a.get("published_at"))
            a["published_at"] = dt.isoformat(timespec="seconds") if dt else a.get("published_at")
            a["ts"] = int(dt.timestamp()) if dt else 0
            label, score, hits = sentiment_analyze(a["title"], a.get("content") or "")
            a["sentiment"] = label
            a["sentiment_score"] = score
            a["sentiment_hits"] = hits
            a["keywords"] = extract_keywords(a["title"], a.get("content") or "")
            a.pop("_provider", None)
            a.pop("_query", None)
            a["id"] = "n_" + hashlib.md5((a.get("url") or a["title"]).encode("utf-8", "ignore")).hexdigest()[:12]
            title_l = a["title"].lower()
            body_l = (a.get("content") or "").lower()
            rel = 1.0
            title_hit = False
            if kind != "market":
                rel = 0.45
                title_hit = any(w in title_l for w in relevance_words if len(w) >= 2)
                if title_hit:
                    rel += 0.35
                if any(w in body_l for w in relevance_words if len(w) >= 2):
                    rel += 0.15
                if a["kind"] in ("announcement", "research"):
                    rel = 1.0
            a["relevance"] = round(min(1.0, rel), 2)
            base = 38.0 + 22.0 * abs(score)
            if a["kind"] == "announcement":
                base += 13
            elif a["kind"] == "research":
                base += 9
                if a.get("_rating"):
                    base += 4
            if any(w in a["title"] for w in HOT_WORDS):
                base += 7
            if dt:
                age_h = max(0.0, (now - dt).total_seconds() / 3600.0)
                if age_h <= 24:
                    base += 9
                elif age_h <= 72:
                    base += 5
                elif age_h <= 168:
                    base += 2
            if kind != "market":
                base += 8 * rel
                if title_hit:
                    primary_hit_score = any(
                        w in title_l for w in (relevance_words - alias_words) if len(w) >= 2
                    )
                    base += 12 if primary_hit_score else 5
            a["importance"] = round(max(0.0, min(100.0, base)), 1)
            a["deep"] = False
            if "channels" not in a:
                a["channels"] = [a["channel"]]
            if "publishers" not in a:
                a["publishers"] = [a["source"]]
            a["excerpt"] = (a.get("content") or a.get("summary") or "")[:300]
            a["rating"] = a.pop("_rating", "")

        # 最新的在前，再按重要度稳定排序
        deduped.sort(key=lambda x: (x["ts"], x["importance"]), reverse=True)
        deduped.sort(key=lambda x: (x["importance"], x["ts"]), reverse=True)

        # ---- 正文深读：只抓最重要的若干篇 ----
        deep_n = 6 if kind == "market" else 8
        candidates = [
            a for a in deduped
            if a["kind"] == "news" and a.get("url", "").startswith("http") and a.get("channel") != "新浪财经·滚动新闻"
        ][:deep_n]
        if candidates:
            td = time.perf_counter()
            sem = asyncio.Semaphore(4)

            async def enrich(a: dict[str, Any]) -> bool:
                async with sem:
                    try:
                        w = await asyncio.wait_for(web.extract_article(a["url"]), timeout=13.0)
                    except Exception:  # noqa: BLE001
                        return False
                    text = (w.get("text") or "").strip()
                    if len(text) < 80:
                        return False
                    a["content"] = text[:4500]
                    a["deep"] = True
                    a["excerpt"] = text[:300]
                    # 正文可能改变关键词/情绪，重新计算
                    label, score, hits = sentiment_analyze(a["title"], a.get("content") or "")
                    a["sentiment"], a["sentiment_score"], a["sentiment_hits"] = label, score, hits
                    a["keywords"] = extract_keywords(a["title"], a.get("content") or "")
                    return True

            outcomes = await asyncio.gather(*[enrich(a) for a in candidates])
            statuses.append(
                {"id": "deep_read", "name": "网页正文深读", "ok": any(outcomes), "count": sum(1 for x in outcomes if x),
                 "latency_ms": int((time.perf_counter() - td) * 1000),
                 "error": "" if any(outcomes) else "正文抓取失败或内容过短"}
            )

        deduped.sort(key=lambda x: (x["importance"], x["ts"]), reverse=True)
        deduped = deduped[: max(10, limit)]

        # ---- 来源状态合并 ----
        merged_status: dict[str, dict[str, Any]] = {}
        for st in statuses:
            if st["id"].startswith("em_search_"):
                key = "eastmoney_news"
                if key not in merged_status:
                    merged_status[key] = {
                        "id": key, "name": "东方财富·资讯搜索", "ok": True, "count": 0, "latency_ms": 0, "error": "",
                    }
                m = merged_status[key]
                m["count"] += st["count"]
                m["latency_ms"] = max(m["latency_ms"], st["latency_ms"])
                if not st["ok"]:
                    m["ok"] = False
                    if not m["error"]:
                        m["error"] = st["error"]
            else:
                merged_status[st["id"]] = st
        status_list = list(merged_status.values())
        if kind != "stock":
            status_list = [s for s in status_list if s["id"] not in ("announcements", "research")]

        ok_core = [s for s in status_list if s["ok"] and s["id"] in ("eastmoney_news", "sina", "announcements", "research")]
        if not deduped and not ok_core:
            raise em.ProviderError("所有资讯来源均暂时不可用")

        stats = self._build_stats(deduped, days)
        return {
            "target": {
                "kind": kind,
                "code": code or "market",
                "name": name if kind != "market" else "全市场",
                "secid": secid,
            },
            "window": {"days": days, "start": start_dt.isoformat(timespec="seconds"), "end": now.isoformat(timespec="seconds")},
            "articles": deduped,
            "stats": stats,
            "source_status": status_list,
            "fetched_at": iso_now(),
            "build_ms": int((time.perf_counter() - t0) * 1000),
        }

    # ------------------------------------------------------------------ stats
    def _build_stats(self, articles: list[dict[str, Any]], days: int) -> dict[str, Any]:
        now = now_bj()
        pos = sum(1 for a in articles if a.get("sentiment") == "positive")
        neg = sum(1 for a in articles if a.get("sentiment") == "negative")
        neu = sum(1 for a in articles if a.get("sentiment") == "neutral")
        total = len(articles)
        avg = round(sum(a.get("sentiment_score", 0.0) for a in articles) / total, 3) if total else 0.0
        pct = lambda n: round(n / total * 100, 1) if total else 0.0

        start_date = (now - timedelta(days=days)).date()
        daily_map: dict[str, dict[str, Any]] = {}
        for i in range(days + 1):
            d = (start_date + timedelta(days=i)).isoformat()
            daily_map[d] = {"date": d, "count": 0, "positive": 0, "neutral": 0, "negative": 0, "score_sum": 0.0}
        for a in articles:
            dt = parse_dt(a.get("published_at"))
            if not dt:
                continue
            key = dt.date().isoformat()
            if key not in daily_map:
                continue
            row = daily_map[key]
            row["count"] += 1
            row[a.get("sentiment", "neutral")] = row.get(a.get("sentiment", "neutral"), 0) + 1
            row["score_sum"] += float(a.get("sentiment_score", 0.0))
        daily = []
        for d in sorted(daily_map):
            row = daily_map[d]
            daily.append(
                {
                    "date": d[5:],
                    "date_iso": d,
                    "count": row["count"],
                    "positive": row["positive"],
                    "neutral": row["neutral"],
                    "negative": row["negative"],
                    "score": round(row["score_sum"] / row["count"], 3) if row["count"] else 0.0,
                }
            )

        keyword_counts: dict[str, int] = {}
        keyword_scores: dict[str, list[float]] = {}
        for a in articles:
            for w in a.get("keywords") or []:
                keyword_counts[w] = keyword_counts.get(w, 0) + 1
                keyword_scores.setdefault(w, []).append(float(a.get("sentiment_score", 0.0)))
        keywords = [
            {
                "word": w,
                "count": c,
                "sentiment": round(sum(keyword_scores[w]) / len(keyword_scores[w]), 2),
            }
            for w, c in sorted(keyword_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:14]
        ]

        # 来源分布：渠道维度；并统计独立媒体/机构数量
        channel_counts: dict[str, int] = {}
        for a in articles:
            channel_counts[a.get("channel") or "其他"] = channel_counts.get(a.get("channel") or "其他", 0) + 1
        channels = [{"name": k, "count": v} for k, v in sorted(channel_counts.items(), key=lambda kv: -kv[1])]
        publishers: set[str] = set()
        for a in articles:
            for p in a.get("publishers") or []:
                if p and p not in ("东方财富", "新浪财经", "上市公司公告", "券商研报"):
                    publishers.add(p)
        kind_counts: dict[str, int] = {}
        for a in articles:
            kind_counts[a.get("kind") or "news"] = kind_counts.get(a.get("kind") or "news", 0) + 1
        return {
            "total": total,
            "positive": pos,
            "neutral": neu,
            "negative": neg,
            "positive_pct": pct(pos),
            "neutral_pct": pct(neu),
            "negative_pct": pct(neg),
            "avg_sentiment": avg,
            "daily": daily,
            "keywords": keywords,
            "channels": channels,
            "media_count": len(publishers),
            "kind_counts": kind_counts,
            "deep_read": sum(1 for a in articles if a.get("deep")),
            "important": sum(1 for a in articles if (a.get("importance") or 0) >= 70),
            "max_daily": max((row["count"] for row in daily), default=0),
        }
