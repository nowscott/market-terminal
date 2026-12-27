"""新浪财经滚动新闻适配器（公开 feed 接口）。"""

from __future__ import annotations

import re
from typing import Any

import json

from .http import get_json, request

ROLL_URL = "https://feed.mix.sina.com.cn/api/roll/get"


def _clean(text: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(text or ""))).strip()


async def fetch_roll(pages: int = 4, lid: str = "2516", num: int = 50) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for page in range(1, pages + 1):
        payload = await get_json(
            ROLL_URL,
            params={"pageid": "153", "lid": lid, "num": str(num), "page": str(page)},
            timeout=16.0,
        )
        rows = ((payload.get("result") or {}).get("data")) or []
        if not rows:
            break
        for r in rows:
            url = str(r.get("url") or "")
            if not url or url in seen:
                continue
            seen.add(url)
            out.append(
                {
                    "title": _clean(r.get("title")),
                    "summary": _clean(r.get("intro") or r.get("summary") or r.get("wapsummary")),
                    "url": url,
                    "media": _clean(r.get("media_name")) or "新浪财经",
                    "ctime": int(r.get("ctime") or r.get("intime") or 0),
                }
            )
    return out


def _decode_gbk(resp: Any) -> str:
    return resp.content.decode("gbk", "replace")


def _fnum(value: Any, default: float | None = None) -> float | None:
    try:
        if value in ("", None, "-"):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


async def fetch_industry_boards() -> list[dict[str, Any]]:
    """新浪行业板块（约百余个），作为东方财富板块接口不可用时的备用。"""
    url = "https://vip.stock.finance.sina.com.cn/q/view/newSinaHy.php"
    resp = await request(url, headers={"Referer": "https://finance.sina.com.cn/"}, timeout=16.0)
    text = _decode_gbk(resp)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise RuntimeError("新浪行业板块格式异常")
    obj = json.loads(text[start : end + 1])
    boards: list[dict[str, Any]] = []
    for raw_code, val in obj.items():
        parts = str(val).split(",")
        if len(parts) < 13:
            continue
        name = parts[1].strip()
        raw = str(raw_code).strip()
        leader_sym = parts[8].strip()
        leader_code = raw_code_to_digits(leader_sym)
        leader_market = 1 if leader_sym.startswith("sh") else 0
        boards.append(
            {
                "code": f"sinahy_{raw}",
                "raw_code": raw,
                "name": name,
                "secid": None,
                "kind": "industry",
                "provider": "sina",
                "price": round(_fnum(parts[3]) or 0.0, 2),
                "change_pct": round(_fnum(parts[5]) or 0.0, 2),
                "change_amt": round(_fnum(parts[4]) or 0.0, 2),
                "volume": _fnum(parts[6]),
                "amount": _fnum(parts[7]),
                "turnover": None,
                "market_cap": None,
                "up_count": None,
                "down_count": None,
                "flat_count": None,
                "constituent_count": int(_fnum(parts[2], 0) or 0),
                "leader": parts[12].strip() if len(parts) > 12 else "",
                "leader_code": leader_code,
                "leader_pct": round(_fnum(parts[9]) or 0.0, 2),
                "leader_price": round(_fnum(parts[10]) or 0.0, 2),
                "leader_change": round(_fnum(parts[11]) or 0.0, 2),
                "leader_secid": f"{leader_market}.{leader_code}" if leader_code else None,
            }
        )
    if not boards:
        raise RuntimeError("新浪行业板块为空")
    return boards


def raw_code_to_digits(symbol: str) -> str:
    m = re.search(r"(\d{6})$", str(symbol or ""))
    return m.group(1) if m else ""


async def fetch_industry_components(node: str, num: int = 100) -> list[dict[str, Any]]:
    """新浪行业成分股（按涨跌幅降序），node 例如 new_blhy。"""
    if not node:
        return []
    resp = await request(
        "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData",
        params={
            "page": "1", "num": str(num), "sort": "changepercent", "asc": "0",
            "node": node, "symbol": "", "_s_r_a": "page",
        },
        headers={"Referer": "https://finance.sina.com.cn/"},
        timeout=16.0,
    )
    try:
        rows = resp.json()
    except ValueError:
        rows = json.loads(resp.content.decode("gbk", "replace"))
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for r in rows:
        symbol = str(r.get("symbol") or "")
        code = str(r.get("code") or raw_code_to_digits(symbol))
        if not code:
            continue
        mkt = 1 if symbol.startswith("sh") else 0
        mktcap = _fnum(r.get("mktcap"))
        nmc = _fnum(r.get("nmc"))
        out.append(
            {
                "kind": "stock",
                "code": code,
                "name": str(r.get("name") or code),
                "secid": f"{mkt}.{code}",
                "price": _fnum(r.get("trade")),
                "change_pct": _fnum(r.get("changepercent")),
                "change_amt": _fnum(r.get("pricechange")),
                "volume": _fnum(r.get("volume")),
                "amount": _fnum(r.get("amount")),
                "turnover": _fnum(r.get("turnoverratio")),
                "pe": _fnum(r.get("per")),
                "pb": _fnum(r.get("pb")),
                "high": _fnum(r.get("high")),
                "low": _fnum(r.get("low")),
                "open": _fnum(r.get("open")),
                "prev_close": _fnum(r.get("settlement")),
                "market_cap": mktcap * 1e4 if mktcap is not None else None,
                "float_cap": nmc * 1e4 if nmc is not None else None,
                "net_inflow": None,
                "main_inflow_pct": None,
                "source": "新浪行情（备用源）",
            }
        )
    return out
