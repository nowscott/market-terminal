"""行情、行业、自选与市场温度服务。"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import time
from datetime import datetime, time as dtime
from typing import Any

from ..cache import CacheManager
from ..config import INDICES, iso_now, now_bj
from ..providers import eastmoney as em
from ..providers import sina as sina_provider
from ..providers import tencent
from ..store import Store
from .indicators import add_moving_averages, compute_indicators
from ..utils import fmt_pct

log = logging.getLogger("market_terminal.market")


def infer_secid(code: str) -> str:
    c = str(code or "").strip()
    if c.startswith(("6", "9", "5")):
        return f"1.{c}"
    return f"0.{c}"


def market_status(now: datetime | None = None) -> str:
    now = now or now_bj()
    if now.weekday() >= 5:
        return "休市"
    t = now.time()
    if dtime(9, 15) <= t < dtime(9, 30):
        return "集合竞价"
    if dtime(9, 30) <= t <= dtime(11, 30) or dtime(13, 0) <= t <= dtime(15, 0):
        return "交易中"
    if dtime(11, 30) < t < dtime(13, 0):
        return "午间休市"
    return "已收盘" if t > dtime(15, 0) else "未开盘"


class MarketService:
    def __init__(self, store: Store, cache: CacheManager):
        self.store = store
        self.cache = cache
        self._push_down_until = 0.0
        self._push_last_error = ""

    async def _with_push_fallback(self, primary: Any, fallback: Any, label: str) -> Any:
        """东财 push2 集群故障时切换到腾讯/新浪备用源，并短暂“熔断”避免反复等待。"""
        if time.monotonic() >= self._push_down_until:
            try:
                return await primary()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                self._push_down_until = time.monotonic() + 180.0
                self._push_last_error = f"{type(exc).__name__}: {exc}"[:200]
                log.warning("东方财富 %s 接口不可用，切换备用源（180 秒内不再尝试）：%s", label, self._push_last_error)
        return await fallback()

    # ---------- raw primitives ----------
    async def get_quotes(self, secids: list[str], *, force: bool = False, ttl: float = 45) -> dict[str, Any]:
        uniq = sorted(set(secids))
        key = "quotes:" + hashlib.md5(",".join(uniq).encode()).hexdigest()[:16]

        async def loader() -> list[dict[str, Any]]:
            return await self._with_push_fallback(
                lambda: em.fetch_quotes(uniq), lambda: tencent.fetch_quotes(uniq), "批量行情"
            )

        res = await self.cache.get_or_refresh(key, ttl, loader, force=force)
        data = res["data"]
        mapping = {x.get("secid"): x for x in data if isinstance(x, dict)}
        return {"data": mapping, "meta": res}

    async def get_kline(self, secid: str, limit: int = 300, *, force: bool = False) -> dict[str, Any]:
        key = f"kline:{secid}:{limit}"

        async def loader() -> list[dict[str, Any]]:
            return await self._with_push_fallback(
                lambda: em.fetch_kline(secid, limit), lambda: tencent.fetch_kline(secid, limit), "K线"
            )

        res = await self.cache.get_or_refresh(key, 600, loader, force=force)
        return {"items": add_moving_averages(res["data"]), "meta": res, "raw_count": len(res["data"])}

    async def get_indices(self, *, force: bool = False) -> dict[str, Any]:
        async def loader() -> list[dict[str, Any]]:
            secids = [x["secid"] for x in INDICES]
            quotes_res, *klines = await asyncio.gather(
                self.get_quotes(secids, force=True),
                *[self.get_kline(x["secid"], 70, force=True) for x in INDICES],
            )
            out: list[dict[str, Any]] = []
            for meta, kr in zip(INDICES, klines):
                q = quotes_res["data"].get(meta["secid"], {})
                items = kr["items"]
                out.append(
                    {
                        "kind": "index",
                        "secid": meta["secid"],
                        "code": meta["code"],
                        "name": meta["name"],
                        "short": meta["short"],
                        "price": q.get("price"),
                        "change_pct": q.get("change_pct"),
                        "change_amt": q.get("change_amt"),
                        "amount": q.get("amount"),
                        "turnover": q.get("turnover"),
                        "open": q.get("open"),
                        "high": q.get("high"),
                        "low": q.get("low"),
                        "prev_close": q.get("prev_close"),
                        "sparkline": [x["close"] for x in items[-30:] if x.get("close") is not None],
                        "last_date": items[-1]["date"] if items else None,
                    }
                )
            if not out or all(x.get("price") is None for x in out):
                raise em.ProviderError("指数行情暂不可用")
            return out

        res = await self.cache.get_or_refresh("market:indices", 45, loader, force=force)
        return {"data": res["data"], "meta": res}

    async def get_boards(self, *, force: bool = False) -> dict[str, Any]:
        async def loader() -> list[dict[str, Any]]:
            async def fallback() -> list[dict[str, Any]]:
                boards = await sina_provider.fetch_industry_boards()
                if not boards:
                    raise em.ProviderError("备用行业板块数据为空")
                return boards

            return await self._with_push_fallback(em.fetch_all_boards, fallback, "行业板块")

        res = await self.cache.get_or_refresh("market:boards", 120, loader, force=force)
        return {"data": res["data"], "meta": res}

    async def get_components(self, board_code: str, *, size: int = 100, force: bool = False) -> dict[str, Any]:
        key = f"market:components:{board_code}:{size}"

        async def loader() -> dict[str, Any]:
            if board_code.startswith("sinahy_"):
                raw_node = board_code[len("sinahy_") :]
                items = await sina_provider.fetch_industry_components(raw_node, num=size)
                if not items:
                    raise em.ProviderError("新浪行业成分股为空或接口不可用")
                return {"items": items, "total": len(items), "provider": "sina"}
            items, total = await em.fetch_board_components(board_code, size)
            return {"items": items, "total": total}

        res = await self.cache.get_or_refresh(key, 300, loader, force=force)
        return {"data": res["data"], "meta": res}

    async def get_industry_kline(self, board: dict[str, Any], *, force: bool = False) -> dict[str, Any]:
        """行业日 K。备用新浪行业没有官方指数，取权重居前的成分股等权合成趋势代理。"""
        if board.get("provider") != "sina":
            view = await self.get_kline_view(board["secid"], 300, force=force)
            view["synthetic"] = False
            view["synthetic_note"] = ""
            return view
        raw_node = board.get("raw_code") or board["code"].replace("sinahy_", "")
        key = f"market:sina_industry_kline:{raw_node}"

        async def loader() -> dict[str, Any]:
            comp = await self.get_components(board["code"], size=100, force=False)
            comps = sorted(comp["data"]["items"], key=lambda x: x.get("market_cap") or 0, reverse=True)[:8]
            chosen = [c for c in comps if c.get("secid")]
            if not chosen:
                raise em.ProviderError("行业成分股不足，无法合成行业走势")
            results = await asyncio.gather(
                *[self.get_kline(c["secid"], 300, force=force) for c in chosen], return_exceptions=True
            )
            series: list[tuple[dict[str, Any], dict[str, dict[str, Any]], list[str]]] = []
            for c, res in zip(chosen, results):
                if isinstance(res, Exception):
                    continue
                rows = [x for x in res["items"] if x.get("close")]
                if len(rows) < 20:
                    continue
                series.append((c, {x["date"]: x for x in rows}, [x["date"] for x in rows]))
            if not series:
                raise em.ProviderError("成分股日线均不可用，无法合成行业走势")
            common = set(series[0][2])
            for _, _, dates in series[1:]:
                common &= set(dates)
            dates = sorted(common)[-300:]
            if len(dates) < 10:
                # 日期交集太少时，用第一只可用成分股作为趋势代理
                c, by_date, all_dates = series[0]
                dates = sorted(all_dates)[-300:]
                series = [(c, by_date, all_dates)]
            n = len(series)
            base_close: dict[str, float] = {}
            for c, by_date, _ in series:
                row = by_date.get(dates[0])
                if row and row.get("close"):
                    base_close[c["code"]] = float(row["close"])
            items: list[dict[str, Any]] = []
            prev_close = None
            for d in dates:
                os_, cs, hs, ls = [], [], [], []
                vol = 0.0
                for c, by_date, _ in series:
                    row = by_date.get(d)
                    base = base_close.get(c["code"])
                    if not row or not base:
                        continue
                    os_.append(float(row["open"]) / base * 1000)
                    cs.append(float(row["close"]) / base * 1000)
                    hs.append(float(row["high"]) / base * 1000)
                    ls.append(float(row["low"]) / base * 1000)
                    vol += float(row.get("volume") or 0)
                if not cs:
                    continue
                # 各股先按自身基期归一化，再等权平均开高低收，保证合成 OHLC 的形态连续、影线合理
                o, cl, h, lo = sum(os_) / len(os_), sum(cs) / len(cs), sum(hs) / len(hs), sum(ls) / len(ls)
                h = max(h, o, cl)
                lo = min(lo, o, cl)
                items.append(
                    {
                        "date": d, "open": round(o, 2), "close": round(cl, 2), "high": round(h, 2), "low": round(lo, 2),
                        "volume": vol, "amount": None,
                        "change_pct": round((cl / prev_close - 1) * 100, 2) if prev_close else None,
                        "change_amt": round(cl - prev_close, 2) if prev_close else None,
                        "amplitude": round((h - lo) / prev_close * 100, 2) if prev_close else None,
                        "turnover": None,
                    }
                )
                prev_close = cl
            if not items:
                raise em.ProviderError("合成行业走势为空")
            if n == 1:
                note = f"备用数据源无官方行业指数，暂以权重居前的 {series[0][0].get('name')} 日线作为板块趋势代理，非官方指数。"
            else:
                note = f"备用数据源无官方行业指数，按权重居前的 {n} 只成分股等权合成（基期 1000），仅作趋势代理，非官方指数。"
            return {"items": items, "note": note, "constituents_used": n}

        res = await self.cache.get_or_refresh(key, 600, loader, force=force)
        data = res["data"]
        enriched = add_moving_averages(data["items"])
        return {
            "items": enriched, "indicators": compute_indicators(enriched),
            "meta": {"stale": bool(res.get("stale")), "error": res.get("error"), "source": "成分股等权合成"},
            "synthetic": True, "synthetic_note": data.get("note", ""),
            "constituents_used": data.get("constituents_used", 0),
        }

    async def lookup_board(self, code_or_name: str) -> dict[str, Any] | None:
        boards = (await self.get_boards())["data"]
        key = str(code_or_name or "").strip().lower()
        for b in boards:
            if b["code"].lower() == key or b["name"].lower() == key:
                return b
        for b in boards:
            if key and key in b["name"].lower():
                return b
        # 未直接命中时，用搜索（含备用分类的主题映射）再找一次
        if key:
            try:
                res = await self.search(key)
                if res.get("industries"):
                    code = res["industries"][0]["code"]
                    return next((b for b in boards if b["code"] == code), None)
            except Exception:  # noqa: BLE001
                return None
        return None

    # ---------- derived ----------
    def build_market_stats(self, indices: list[dict[str, Any]], boards: list[dict[str, Any]]) -> dict[str, Any]:
        up_boards = sum(1 for b in boards if (b.get("change_pct") or 0) > 0)
        down_boards = sum(1 for b in boards if (b.get("change_pct") or 0) < 0)
        flat_boards = len(boards) - up_boards - down_boards
        pcts = [float(b["change_pct"]) for b in boards if b.get("change_pct") is not None]
        avg_pct = sum(pcts) / len(pcts) if pcts else 0.0
        up_ratio = up_boards / len(boards) if boards else 0.5
        score = 50 + 28 * (2 * up_ratio - 1) + 7 * math.tanh(avg_pct / 1.2)
        # 指数表现作为温和修正
        idx_pcts = [float(x["change_pct"]) for x in indices if x.get("change_pct") is not None]
        if idx_pcts:
            score += 4 * (sum(idx_pcts) / len(idx_pcts))
        score = int(round(max(8, min(92, score))))
        if score >= 62:
            label = "偏暖"
        elif score <= 38:
            label = "偏冷"
        else:
            label = "中性"
        by_pct = sorted([b for b in boards if b.get("change_pct") is not None], key=lambda x: x.get("change_pct") or 0, reverse=True)
        top_board = by_pct[0] if by_pct else None
        weak_board = by_pct[-1] if by_pct else None
        return {
            "temperature": score,
            "label": label,
            "up_boards": up_boards,
            "down_boards": down_boards,
            "flat_boards": flat_boards,
            "total_boards": len(boards),
            "avg_change_pct": round(avg_pct, 2),
            "up_ratio": round(up_ratio, 3),
            "hot_industries": [b["name"] for b in sorted(boards, key=lambda x: x.get("change_pct") or -999, reverse=True)[:3]],
            "top_industry": {
                "name": top_board.get("name"), "code": top_board.get("code"), "change_pct": top_board.get("change_pct"),
                "leader": top_board.get("leader"), "leader_pct": top_board.get("leader_pct"),
            } if top_board else None,
            "weak_industry": {
                "name": weak_board.get("name"), "code": weak_board.get("code"), "change_pct": weak_board.get("change_pct"),
            } if weak_board else None,
        }

    def select_sectors(self, boards: list[dict[str, Any]], count: int = 13) -> list[dict[str, Any]]:
        valid = [b for b in boards if b.get("change_pct") is not None]
        by_pct = sorted(valid, key=lambda x: x.get("change_pct") or 0, reverse=True)
        by_amount = sorted(valid, key=lambda x: x.get("amount") or 0, reverse=True)
        chosen: list[dict[str, Any]] = []
        seen: set[str] = set()

        def add(b: dict[str, Any]) -> None:
            if b["code"] not in seen and len(chosen) < count:
                seen.add(b["code"])
                chosen.append(b)

        for b in by_pct[:6]:
            add(b)
        for b in reversed(by_pct[-3:]):
            add(b)
        for b in by_amount:
            add(b)
        for b in by_pct:
            add(b)
        return [
            {
                "code": b["code"],
                "name": b["name"],
                "secid": b["secid"],
                "kind": "industry",
                "change_pct": b.get("change_pct"),
                "amount": b.get("amount"),
                "turnover": b.get("turnover"),
                "leader": b.get("leader"),
                "leader_code": b.get("leader_code"),
                "leader_secid": b.get("leader_secid"),
                "leader_pct": b.get("leader_pct"),
                "up_count": b.get("up_count"),
                "down_count": b.get("down_count"),
            }
            for b in chosen
        ]

    def market_commentary(self, stats: dict[str, Any], indices: list[dict[str, Any]]) -> str:
        valid = [x for x in indices if x.get("change_pct") is not None]
        up_idx = sorted([x for x in valid if (x.get("change_pct") or 0) > 0], key=lambda x: x["change_pct"], reverse=True)
        down_idx = sorted([x for x in valid if (x.get("change_pct") or 0) < 0], key=lambda x: x["change_pct"])
        hot = stats.get("hot_industries") or []
        if stats["label"] == "偏暖":
            tone = "行业涨多跌少，风险偏好有所回升"
        elif stats["label"] == "偏冷":
            tone = "行业普遍承压，资金情绪偏谨慎"
        else:
            tone = "行业涨跌互现，市场处于结构性分化"
        if stats["up_boards"] == 0 and stats["down_boards"] > 0:
            tone = "行业板块全线收跌，短线情绪明显降温"
        if up_idx and down_idx:
            lead = f"主要指数表现分化（{up_idx[0]['name']}收涨 {fmt_pct(up_idx[0].get('change_pct'))}）"
        elif down_idx and not up_idx:
            worst = down_idx[0]
            lead = (
                f"主要指数全部收跌，{worst['name']}以 {fmt_pct(worst.get('change_pct'))} 领跌"
                if len(down_idx) > 1 else f"{worst['name']}收跌 {fmt_pct(worst.get('change_pct'))}"
            )
        elif up_idx:
            best = up_idx[0]
            lead = f"主要指数全部收涨，{best['name']}以 {fmt_pct(best.get('change_pct'))} 领涨"
        else:
            lead = "主要指数暂无有效报价"
        hot_txt = f"；{hot[0]}板块相对活跃" if hot else ""
        return f"{lead}，{tone}{hot_txt}。"

    async def get_overview(self, *, force: bool = False) -> dict[str, Any]:
        idx_res, board_res = await asyncio.gather(
            self.get_indices(force=force), self.get_boards(force=force), return_exceptions=True
        )
        errors: list[str] = []
        indices: list[dict[str, Any]] = []
        boards: list[dict[str, Any]] = []
        stale = False
        if isinstance(idx_res, Exception):
            errors.append(f"指数行情：{idx_res}")
        else:
            indices = idx_res["data"]
            stale = stale or bool(idx_res["meta"].get("stale"))
            if idx_res["meta"].get("error"):
                errors.append(f"指数行情：{idx_res['meta']['error']}")
        if isinstance(board_res, Exception):
            errors.append(f"行业板块：{board_res}")
        else:
            boards = board_res["data"]
            stale = stale or bool(board_res["meta"].get("stale"))
            if board_res["meta"].get("error"):
                errors.append(f"行业板块：{board_res['meta']['error']}")
        stats = self.build_market_stats(indices, boards)
        sectors = self.select_sectors(boards, 13)
        stats["summary"] = self.market_commentary(stats, indices)
        last_date = None
        for x in indices:
            if x.get("last_date"):
                last_date = max(last_date or "", x["last_date"])
        stats["status"] = market_status()
        stats["last_trade_date"] = last_date
        return {
            "indices": indices,
            "sectors": sectors,
            "market": stats,
            "meta": {
                "updated_at": iso_now(),
                "stale": stale,
                "errors": errors,
                "mode": "cached" if stale else "live",
            },
        }

    async def get_watchlist(self, *, force: bool = False) -> dict[str, Any]:
        raw = self.store.watchlist_items()
        if not raw:
            return {"items": [], "errors": [], "stale": False}
        secids = [x["secid"] for x in raw]
        errors: list[str] = []
        stale = False
        quotes: dict[str, Any] = {}
        try:
            qres = await self.get_quotes(secids, force=force, ttl=40)
            quotes = qres["data"]
            stale = stale or bool(qres["meta"].get("stale"))
            if qres["meta"].get("error"):
                errors.append(str(qres["meta"]["error"]))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"自选行情：{exc}")
        kline_results = await asyncio.gather(
            *[self.get_kline(s, 30, force=force) for s in secids], return_exceptions=True
        )
        out: list[dict[str, Any]] = []
        for item, kr in zip(raw, kline_results):
            q = quotes.get(item["secid"], {})
            spark: list[float] = []
            if not isinstance(kr, Exception):
                spark = [x["close"] for x in kr["items"][-16:] if x.get("close") is not None]
            out.append(
                {
                    "kind": "stock",
                    "code": item["code"],
                    "name": q.get("name") or item["name"],
                    "secid": item["secid"],
                    "price": q.get("price"),
                    "change_pct": q.get("change_pct"),
                    "change_amt": q.get("change_amt"),
                    "amount": q.get("amount"),
                    "turnover": q.get("turnover"),
                    "sparkline": spark,
                }
            )
        return {"items": out, "errors": errors, "stale": stale}

    async def get_quote_detail(self, secid: str, *, force: bool = False) -> tuple[dict[str, Any], bool, str | None]:
        key = f"snapshot:{secid}"

        async def loader() -> dict[str, Any]:
            return await self._with_push_fallback(
                lambda: em.fetch_stock_snapshot(secid), lambda: tencent.fetch_stock_snapshot(secid), "个股快照"
            )

        res = await self.cache.get_or_refresh(key, 40, loader, force=force)
        return res["data"], bool(res.get("stale")), res.get("error")

    async def get_kline_view(self, secid: str, limit: int = 300, *, force: bool = False) -> dict[str, Any]:
        kr = await self.get_kline(secid, limit, force=force)
        indicators = compute_indicators(kr["items"])
        return {
            "items": kr["items"],
            "indicators": indicators,
            "meta": {
                "stale": bool(kr["meta"].get("stale")),
                "error": kr["meta"].get("error"),
            },
        }

    async def search(self, query: str) -> dict[str, Any]:
        """同时搜索 A 股与行业板块，返回带最新行情的候选列表。"""
        q = (query or "").strip()
        if not q:
            return {"query": q, "stocks": [], "industries": []}
        errors: list[str] = []
        suggest_res, boards_res = await asyncio.gather(
            em.fetch_suggest(q, count=12), self.get_boards(), return_exceptions=True
        )
        stocks: list[dict[str, Any]] = []
        industries: list[dict[str, Any]] = []
        if isinstance(suggest_res, Exception):
            errors.append(f"股票联想：{suggest_res}")
        else:
            stocks = list(suggest_res)
            for s in stocks:
                s["kind"] = "stock"
            # 仅保留与查询相关的联想结果，最多 8 个
            if stocks:
                try:
                    qres = await self.get_quotes([x["secid"] for x in stocks[:8]])
                    for s in stocks[:8]:
                        qt = qres["data"].get(s["secid"], {})
                        s["price"] = qt.get("price")
                        s["change_pct"] = qt.get("change_pct")
                        s["pe"] = qt.get("pe")
                    stocks = stocks[:8]
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"候选行情：{exc}")
                    stocks = stocks[:8]
                    for s in stocks:
                        s.setdefault("price", None)
                        s.setdefault("change_pct", None)
        if isinstance(boards_res, Exception):
            errors.append(f"行业列表：{boards_res}")
        else:
            ql = q.lower()
            matched = [
                b for b in boards_res["data"]
                if ql in b["name"].lower() or ql == b["code"].lower()
            ]
            if ql:
                # 精确匹配优先，其次按成交额
                matched.sort(key=lambda b: (b["name"].lower() != ql, -(b.get("amount") or 0)))
            if not matched and ql:
                # 备用行业分类较宽泛：将常见主题映射到相关板块
                hints = {
                    "半导体": ["电子信息", "电子器件"], "芯片": ["电子信息", "电子器件"],
                    "集成电路": ["电子信息", "电子器件"], "消费电子": ["电子器件", "电子信息"],
                    "电子": ["电子器件", "电子信息"], "软件": ["电子信息"], "人工智能": ["电子信息"],
                    "白酒": ["酿酒行业"], "消费": ["食品行业", "酿酒行业", "商业百货"],
                    "新能源": ["电器行业", "发电设备"], "电池": ["电器行业"], "锂电池": ["电器行业"],
                    "光伏": ["发电设备", "电器行业"], "储能": ["发电设备", "电器行业"],
                    "风电": ["发电设备"], "汽车": ["汽车制造"], "新能源车": ["汽车制造", "电器行业"],
                    "银行": ["金融行业"], "券商": ["金融行业"], "保险": ["金融行业"],
                    "医药": ["生物制药", "医疗器械"], "创新药": ["生物制药"],
                    "军工": ["飞机制造", "船舶制造"], "航空": ["飞机制造"],
                    "有色金属": ["有色金属"], "有色": ["有色金属"], "稀土": ["有色金属"],
                    "黄金": ["有色金属"], "煤炭": ["煤炭行业"], "化工": ["化工行业"],
                    "食品饮料": ["食品行业", "酿酒行业"], "家电": ["家电行业"],
                    "房地产": ["房地产"], "地产": ["房地产"], "电力": ["电力行业", "发电设备"],
                    "建筑": ["建筑建材"], "基建": ["建筑建材"], "传媒": ["传媒娱乐"],
                    "游戏": ["传媒娱乐"], "农业": ["农林牧渔"], "养殖": ["农林牧渔"],
                    "石油": ["石油行业"], "钢铁": ["钢铁行业"], "机械": ["机械行业"],
                    "机器人": ["机械行业", "电子器件"], "通信": ["电子信息", "电子器件"],
                }
                names = hints.get(ql, [])
                matched = [b for b in boards_res["data"] if b["name"] in names]
                matched.sort(key=lambda b: (names.index(b["name"]) if b["name"] in names else 99, -(b.get("amount") or 0)))
            for b in matched[:6]:
                industries.append(
                    {
                        "kind": "industry",
                        "code": b["code"],
                        "name": b["name"],
                        "secid": b["secid"],
                        "price": b.get("price"),
                        "change_pct": b.get("change_pct"),
                        "leader": b.get("leader"),
                        "leader_pct": b.get("leader_pct"),
                    }
                )
        return {"query": q, "stocks": stocks, "industries": industries, "errors": errors}
