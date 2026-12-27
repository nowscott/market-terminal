"""东方财富公开行情与资讯接口适配器。

仅使用浏览器可见的公开 JSON/JSONP 接口，不依赖 akshare 等重依赖，
以便精确控制字段、超时和降级行为。所有数值统一转换为 JSON 友好类型。
"""

from __future__ import annotations

import asyncio
import html
import json
import re
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

from .http import get_json, get_text

PUSH = "https://push2.eastmoney.com"
PUSH_HIS = "https://push2his.eastmoney.com"
SEARCH = "https://search-api-web.eastmoney.com/search/jsonp"
# 东方财富网页端股票搜索联想接口沿用的公开前端参数，不是账号、Cookie 或付费 API Key。
SEARCH_TOKEN = "D43BF722C8E33BDC906FB84D85E326E8"


class ProviderError(RuntimeError):
    pass


def num(value: Any, default: float | None = None) -> float | None:
    if value is None or value == "-" or value == "":
        return default
    try:
        f = float(value)
        if f != f:  # NaN
            return default
        return f
    except (TypeError, ValueError):
        return default


def int_num(value: Any, default: int = 0) -> int:
    f = num(value)
    return int(f) if f is not None else default


def strip_html(text: Any) -> str:
    s = html.unescape(str(text or ""))
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _data(payload: Any) -> Any:
    if not isinstance(payload, dict):
        raise ProviderError("数据源返回格式异常")
    if payload.get("rc") not in (0, None) and "data" not in payload:
        raise ProviderError(f"数据源返回错误 rc={payload.get('rc')}")
    return payload.get("data")


def _parse_jsonp(text: str) -> Any:
    t = text.strip()
    if t.startswith("{"):
        return json.loads(t)
    start = t.find("(")
    end = t.rfind(")")
    if start == -1 or end == -1:
        raise ProviderError("无法解析资讯 JSONP")
    return json.loads(t[start + 1 : end])


# ---------------------------------------------------------------------------
# 行情
# ---------------------------------------------------------------------------

LIST_FIELDS = "f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f15,f16,f17,f18,f20,f21,f23,f25"


def normalize_list_item(it: dict[str, Any]) -> dict[str, Any]:
    code = str(it.get("f12") or "")
    market = it.get("f13")
    secid = f"{market}.{code}" if market is not None and code else None
    return {
        "code": code,
        "name": str(it.get("f14") or code),
        "secid": secid,
        "price": num(it.get("f2")),
        "change_pct": num(it.get("f3")),
        "change_amt": num(it.get("f4")),
        "volume": num(it.get("f5")),
        "amount": num(it.get("f6")),
        "amplitude": num(it.get("f7")),
        "turnover": num(it.get("f8")),
        "pe": num(it.get("f9")),
        "volume_ratio": num(it.get("f10")),
        "high": num(it.get("f15")),
        "low": num(it.get("f16")),
        "open": num(it.get("f17")),
        "prev_close": num(it.get("f18")),
        "market_cap": num(it.get("f20")),
        "float_cap": num(it.get("f21")),
        "pb": num(it.get("f23")),
        "ytd_pct": num(it.get("f25")),
    }


async def fetch_quotes(secids: list[str]) -> list[dict[str, Any]]:
    if not secids:
        return []
    payload = await get_json(
        f"{PUSH}/api/qt/ulist.np/get",
        params={"fltt": "2", "invt": "2", "secids": ",".join(secids), "fields": LIST_FIELDS},
        timeout=15.0,
    )
    data = _data(payload)
    if not data:
        raise ProviderError("批量行情为空")
    diff = data.get("diff") or []
    if isinstance(diff, dict):
        diff = list(diff.values())
    return [normalize_list_item(x) for x in diff]


STOCK_FIELDS = (
    "f43,f44,f45,f46,f47,f48,f49,f50,f51,f52,f57,f58,f60,f84,f85,f86,"
    "f116,f117,f162,f163,f164,f167,f168,f169,f170,f171,f173,f177,"
    "f183,f186,f187,f188,f189"
)


async def fetch_stock_snapshot(secid: str) -> dict[str, Any]:
    payload = await get_json(
        f"{PUSH}/api/qt/stock/get",
        params={"secid": secid, "fltt": "2", "invt": "2", "fields": STOCK_FIELDS},
        timeout=15.0,
    )
    data = _data(payload)
    if not data or not data.get("f58"):
        raise ProviderError(f"未找到股票行情：{secid}")
    return {
        "code": str(data.get("f57") or ""),
        "name": str(data.get("f58") or ""),
        "secid": secid,
        "price": num(data.get("f43")),
        "high": num(data.get("f44")),
        "low": num(data.get("f45")),
        "open": num(data.get("f46")),
        "prev_close": num(data.get("f60")),
        "volume": num(data.get("f47")),
        "amount": num(data.get("f48")),
        "volume_ratio": num(data.get("f50")),
        "limit_up": num(data.get("f51")),
        "limit_down": num(data.get("f52")),
        "change_amt": num(data.get("f169")),
        "change_pct": num(data.get("f170")),
        "amplitude": num(data.get("f171")),
        "turnover": num(data.get("f168")),
        "pe_dynamic": num(data.get("f162")),
        "pe_static": num(data.get("f163")),
        "pe_ttm": num(data.get("f164")),
        "pb": num(data.get("f167")),
        "market_cap": num(data.get("f116")),
        "float_cap": num(data.get("f117")),
        "total_shares": num(data.get("f84")),
        "float_shares": num(data.get("f85")),
        "roe": num(data.get("f173")),
        "revenue": num(data.get("f183")),
        "gross_margin": num(data.get("f186")),
        "net_margin": num(data.get("f187")),
        "debt_ratio": num(data.get("f188")),
        "list_date": str(data.get("f189") or ""),
        "quote_ts": num(data.get("f86")),
        "source": "东方财富",
    }


async def fetch_suggest(keyword: str, count: int = 10) -> list[dict[str, Any]]:
    keyword = (keyword or "").strip()
    if not keyword:
        return []
    payload = await get_json(
        "https://searchapi.eastmoney.com/api/suggest/get",
        params={
            "input": keyword,
            "type": "14",
            "token": SEARCH_TOKEN,
            "count": str(max(3, min(count, 20))),
        },
        timeout=10.0,
    )
    table = payload.get("QuotationCodeTable") or {}
    rows = table.get("Data") or []
    out: list[dict[str, Any]] = []
    for r in rows:
        if r.get("Classify") != "AStock":
            continue
        secid = r.get("QuoteID")
        code = str(r.get("UnifiedCode") or r.get("Code") or "")
        if not secid or not code:
            continue
        market = r.get("SecurityTypeName") or ("沪A" if str(secid).startswith("1.") else "深A")
        out.append(
            {
                "kind": "stock",
                "code": code,
                "name": r.get("Name") or code,
                "secid": secid,
                "market": market,
                "pinyin": r.get("PinYin") or "",
            }
        )
    return out


async def _boards_page(page: int, size: int = 100) -> tuple[list[dict[str, Any]], int]:
    payload = await get_json(
        f"{PUSH}/api/qt/clist/get",
        params={
            "pn": str(page),
            "pz": str(size),
            "po": "1",
            "np": "1",
            "fltt": "2",
            "invt": "2",
            "fid": "f3",
            "fs": "m:90+t:2+f:!50",
            "fields": "f12,f14,f2,f3,f4,f5,f6,f8,f20,f104,f105,f106,f128,f136,f140,f141",
        },
        timeout=18.0,
    )
    data = _data(payload) or {}
    diff = data.get("diff") or []
    if isinstance(diff, dict):
        diff = list(diff.values())
    total = int_num(data.get("total"), len(diff))
    out: list[dict[str, Any]] = []
    for it in diff:
        code = str(it.get("f12") or "")
        if not code:
            continue
        leader_code = str(it.get("f140") or "")
        leader_market = it.get("f141")
        out.append(
            {
                "code": code,
                "name": str(it.get("f14") or code),
                "secid": f"90.{code}",
                "kind": "industry",
                "price": num(it.get("f2")),
                "change_pct": num(it.get("f3")),
                "change_amt": num(it.get("f4")),
                "volume": num(it.get("f5")),
                "amount": num(it.get("f6")),
                "turnover": num(it.get("f8")),
                "market_cap": num(it.get("f20")),
                "up_count": int_num(it.get("f104")),
                "down_count": int_num(it.get("f105")),
                "flat_count": int_num(it.get("f106")),
                "leader": str(it.get("f128") or ""),
                "leader_code": leader_code,
                "leader_pct": num(it.get("f136")),
                "leader_secid": f"{leader_market}.{leader_code}"
                if leader_code and leader_market is not None
                else None,
            }
        )
    return out, total


async def fetch_all_boards() -> list[dict[str, Any]]:
    first, total = await _boards_page(1, 100)
    if total <= len(first):
        return first
    pages = (total + 99) // 100
    tasks = [_boards_page(p, 100) for p in range(2, pages + 1)]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    by_code: dict[str, dict[str, Any]] = {x["code"]: x for x in first}
    for res in results:
        if isinstance(res, Exception):
            continue
        for item in res[0]:
            by_code.setdefault(item["code"], item)
    return list(by_code.values())


async def fetch_board_components(board_code: str, size: int = 100) -> tuple[list[dict[str, Any]], int]:
    board_code = board_code if str(board_code).startswith("BK") else f"BK{board_code}"
    payload = await get_json(
        f"{PUSH}/api/qt/clist/get",
        params={
            "pn": "1",
            "pz": str(size),
            "po": "1",
            "np": "1",
            "fltt": "2",
            "invt": "2",
            "fid": "f3",
            "fs": f"b:{board_code}+f:!50",
            "fields": LIST_FIELDS + ",f62,f184",
        },
        timeout=18.0,
    )
    data = _data(payload) or {}
    diff = data.get("diff") or []
    if isinstance(diff, dict):
        diff = list(diff.values())
    items = []
    for it in diff:
        q = normalize_list_item(it)
        q["net_inflow"] = num(it.get("f62"))
        q["main_inflow_pct"] = num(it.get("f184"))
        items.append(q)
    return items, int_num(data.get("total"), len(items))


async def fetch_kline(secid: str, limit: int = 300) -> list[dict[str, Any]]:
    payload = await get_json(
        f"{PUSH_HIS}/api/qt/stock/kline/get",
        params={
            "secid": secid,
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            "klt": "101",
            "fqt": "1",
            "lmt": str(limit),
            "end": "20500101",
        },
        timeout=18.0,
    )
    data = _data(payload)
    if not data or not data.get("klines"):
        raise ProviderError(f"K 线数据为空：{secid}")
    items: list[dict[str, Any]] = []
    for line in data["klines"]:
        parts = str(line).split(",")
        if len(parts) < 8:
            continue
        items.append(
            {
                "date": parts[0],
                "open": num(parts[1]),
                "close": num(parts[2]),
                "high": num(parts[3]),
                "low": num(parts[4]),
                "volume": num(parts[5]),
                "amount": num(parts[6]),
                "amplitude": num(parts[7]),
                "change_pct": num(parts[8]) if len(parts) > 8 else None,
                "change_amt": num(parts[9]) if len(parts) > 9 else None,
                "turnover": num(parts[10]) if len(parts) > 10 else None,
            }
        )
    return items


# ---------------------------------------------------------------------------
# 资讯搜索、公告、研报
# ---------------------------------------------------------------------------


async def search_articles(keyword: str, page: int = 1, size: int = 50, sort: str = "time") -> dict[str, Any]:
    param = {
        "uid": "",
        "keyword": keyword,
        "type": ["cmsArticleWebOld"],
        "client": "web",
        "clientType": "web",
        "clientVersion": "curr",
        "param": {
            "cmsArticleWebOld": {
                "searchScope": "default",
                "sort": sort,
                "pageIndex": page,
                "pageSize": size,
                "preTag": "",
                "postTag": "",
            }
        },
    }
    payload = await get_text(
        SEARCH,
        params={"cb": "x", "param": json.dumps(param, ensure_ascii=False, separators=(",", ":"))},
        timeout=18.0,
    )
    obj = _parse_jsonp(payload)
    result = (obj.get("result") or {}).get("cmsArticleWebOld") or []
    items = []
    for r in result:
        items.append(
            {
                "date": str(r.get("date") or ""),
                "title": strip_html(r.get("title")),
                "content": strip_html(r.get("content")),
                "media": strip_html(r.get("mediaName")) or "东方财富",
                "url": str(r.get("url") or ""),
                "code": str(r.get("code") or ""),
            }
        )
    return {"items": items, "hits": obj.get("hitsTotal"), "page": page, "keyword": keyword}


async def fetch_announcements(code: str, page_size: int = 60) -> list[dict[str, Any]]:
    payload = await get_json(
        "https://np-anotice-stock.eastmoney.com/api/security/ann",
        params={
            "sr": "-1",
            "page_size": str(page_size),
            "page_index": "1",
            "ann_type": "A",
            "client_source": "web",
            "stock_list": code,
        },
        timeout=18.0,
    )
    rows = ((payload.get("data") or {}).get("list")) or []
    out: list[dict[str, Any]] = []
    for r in rows:
        art_code = str(r.get("art_code") or "")
        if not art_code:
            continue
        cols = [str(c.get("column_name") or "") for c in (r.get("columns") or []) if c.get("column_name")]
        when = str(r.get("display_time") or r.get("notice_date") or "").replace(":", " ", 2)
        # display_time: "2026-12-11 17:05:02:333" → 前 19 位
        when = str(r.get("display_time") or r.get("notice_date") or "")[:19]
        out.append(
            {
                "date": when,
                "title": strip_html(r.get("title") or r.get("title_ch")),
                "summary": "公告类别：" + " · ".join(cols) if cols else "上市公司公告",
                "url": f"https://data.eastmoney.com/notices/detail/{code}/{art_code}.html",
                "art_code": art_code,
                "columns": cols,
            }
        )
    return out


async def fetch_research(code: str, begin: str, end: str, page_size: int = 50) -> list[dict[str, Any]]:
    payload = await get_json(
        "https://reportapi.eastmoney.com/report/list",
        params={
            "industryCode": "*",
            "pageSize": str(page_size),
            "industry": "*",
            "rating": "",
            "ratingChange": "",
            "beginTime": begin,
            "endTime": end,
            "pageNo": "1",
            "fields": "",
            "qType": "0",
            "orgCode": "",
            "code": code,
            "rcode": "",
            "p": "1",
            "pageNum": "1",
            "pageNumber": "1",
        },
        timeout=18.0,
    )
    rows = payload.get("data") or []
    out: list[dict[str, Any]] = []
    for r in rows:
        info = str(r.get("infoCode") or "")
        enc = str(r.get("encodeUrl") or "")
        url = (
            f"https://data.eastmoney.com/report/zw_stock.jshtml?encodeUrl={quote(enc, safe='')}"
            if enc
            else f"https://data.eastmoney.com/report/info/{info}.html"
        )
        rating = str(r.get("emRatingName") or "")
        eps = num(r.get("predictThisYearEps"))
        pe = num(r.get("predictThisYearPe"))
        parts = []
        if rating:
            parts.append(f"评级：{rating}")
        if eps is not None:
            parts.append(f"预测今年 EPS {eps:.2f}")
        if pe is not None:
            parts.append(f"预测 PE {pe:.1f}")
        out.append(
            {
                "date": str(r.get("publishDate") or "")[:19],
                "title": strip_html(r.get("title")),
                "summary": " · ".join(parts) or "机构研究报告",
                "url": url,
                "org": str(r.get("orgSName") or "研究机构"),
                "rating": rating,
                "info_code": info,
            }
        )
    return out
