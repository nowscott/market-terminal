"""腾讯行情备用适配器（实时快照与前复权日 K）。

东方财富 push2 行情集群偶发拒连时自动接管；数据字段与东财适配器保持同一结构。
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from ..config import TZ
from .http import get_json, request
from .eastmoney import ProviderError, num


def secid_to_symbol(secid: str) -> str | None:
    try:
        market, code = str(secid).split(".", 1)
    except ValueError:
        return None
    if market == "1":
        return "sh" + code
    if market == "0":
        return "sz" + code
    return None


def _to_secid(symbol: str, code: str) -> str:
    return ("1." if symbol.startswith("sh") else "0.") + code


def _parse_ts(raw: str) -> float | None:
    if not raw or len(raw) < 14:
        return None
    try:
        return datetime.strptime(raw[:14], "%Y%m%d%H%M%S").replace(tzinfo=TZ).timestamp()
    except ValueError:
        return None


async def _raw_quotes(symbols: list[str]) -> dict[str, list[str]]:
    if not symbols:
        return {}
    resp = await request(f"https://qt.gtimg.cn/q={','.join(symbols)}", timeout=12.0)
    text = resp.content.decode("gbk", "replace")
    out: dict[str, list[str]] = {}
    for m in re.finditer(r'v_([a-z0-9]+)="([^"]*)"', text):
        out[m.group(1)] = m.group(2).split("~")
    return out


def _normalize_quote(secid: str, p: list[str]) -> dict[str, Any]:
    if len(p) < 50:
        raise ProviderError("腾讯行情字段不完整")
    g = lambda i: num(p[i]) if i < len(p) else None  # noqa: E731
    amount = g(57)
    if amount is None or amount == 0:
        a37 = g(37)
        amount = a37 * 1e4 if a37 is not None else None
    else:
        amount = amount * 1e4
    float_cap = g(44)
    total_cap = g(45)
    return {
        "code": str(p[2] or ""),
        "name": str(p[1] or p[2] or ""),
        "secid": secid,
        "price": g(3),
        "change_pct": g(32),
        "change_amt": g(31),
        "volume": g(36) if g(36) is not None else g(6),
        "amount": amount,
        "amplitude": g(43),
        "turnover": g(38),
        "pe": g(39),
        "volume_ratio": g(49),
        "high": g(33),
        "low": g(34),
        "open": g(5),
        "prev_close": g(4),
        "market_cap": total_cap * 1e8 if total_cap is not None else None,
        "float_cap": float_cap * 1e8 if float_cap is not None else None,
        "pb": g(46),
        "ytd_pct": None,
        "quote_ts": _parse_ts(str(p[30]) if len(p) > 30 else ""),
        "source": "腾讯行情（备用源）",
    }


async def fetch_quotes(secids: list[str]) -> list[dict[str, Any]]:
    by_symbol: dict[str, str] = {}
    ordered: list[tuple[str, str]] = []
    for secid in secids:
        sym = secid_to_symbol(secid)
        if sym:
            by_symbol[sym] = secid
            ordered.append((sym, secid))
    if not ordered:
        raise ProviderError("没有腾讯行情支持的证券代码")
    raw = await _raw_quotes([s for s, _ in ordered])
    out: list[dict[str, Any]] = []
    for sym, secid in ordered:
        p = raw.get(sym)
        if not p or len(p) < 10:
            continue
        try:
            q = _normalize_quote(secid, p)
            out.append(q)
        except ProviderError:
            continue
    if not out:
        raise ProviderError("腾讯行情未返回有效数据")
    return out


async def fetch_stock_snapshot(secid: str) -> dict[str, Any]:
    sym = secid_to_symbol(secid)
    if not sym:
        raise ProviderError(f"腾讯行情不支持：{secid}")
    raw = await _raw_quotes([sym])
    p = raw.get(sym)
    if not p:
        raise ProviderError(f"腾讯行情未返回：{secid}")
    q = _normalize_quote(secid, p)
    if q.get("price") is None:
        raise ProviderError("腾讯行情最新价为空")
    g = lambda i: num(p[i]) if i < len(p) else None  # noqa: E731
    return {
        **q,
        "limit_up": g(47),
        "limit_down": g(48),
        "pe_dynamic": g(52),
        "pe_static": g(53),
        "pe_ttm": g(39),
        "roe": None,
        "revenue": None,
        "gross_margin": None,
        "net_margin": None,
        "debt_ratio": None,
        "list_date": "",
        "total_shares": None,
        "float_shares": None,
    }


async def fetch_kline(secid: str, limit: int = 300) -> list[dict[str, Any]]:
    sym = secid_to_symbol(secid)
    if not sym:
        raise ProviderError(f"腾讯 K 线不支持：{secid}")
    hosts = [
        "https://ifzq.gtimg.cn/appstock/app/fqkline/get",
        "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get",
    ]
    rows: list[Any] | None = None
    last_exc: Exception | None = None
    for host in hosts:
        try:
            payload = await get_json(
                host,
                params={"param": f"{sym},day,,,{int(limit)},qfq"},
                timeout=16.0,
            )
            data = ((payload or {}).get("data") or {}).get(sym) or {}
            candidate = data.get("qfqday") or data.get("day") or data.get("hfqday") or []
            if candidate:
                rows = candidate
                break
            last_exc = ProviderError(f"腾讯 K 线为空：{secid} @ {host}")
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            continue
    if not rows:
        raise ProviderError(f"腾讯 K 线获取失败：{last_exc}")
    items: list[dict[str, Any]] = []
    prev_close: float | None = None
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) < 6:
            continue
        date = str(row[0])[:10]
        o, c, h, low, vol = num(row[1]), num(row[2]), num(row[3]), num(row[4]), num(row[5])
        if None in (o, c, h, low):
            continue
        change_pct = round((c / prev_close - 1) * 100, 2) if prev_close else None
        amplitude = round((h - low) / prev_close * 100, 2) if prev_close else None
        items.append(
            {
                "date": date, "open": o, "close": c, "high": h, "low": low,
                "volume": vol, "amount": None, "amplitude": amplitude,
                "change_pct": change_pct, "change_amt": round(c - prev_close, 3) if prev_close else None,
                "turnover": None,
            }
        )
        prev_close = c
    if not items:
        raise ProviderError(f"腾讯 K 线解析为空：{secid}")
    return items
