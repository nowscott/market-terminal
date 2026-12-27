"""后端入口：FastAPI 应用、REST API、SSE 对话与后台自动刷新。"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from .cache import CacheManager
from .config import (
    AI_PRESETS,
    APP_NAME,
    APP_NAME_EN,
    APP_TAGLINE,
    APP_VERSION,
    BACKEND_HOST,
    BACKEND_PORT,
    DATA_DIR,
    DB_PATH,
    DEFAULT_GENERAL_SETTINGS,
    ensure_dirs,
    iso_now,
)
from .providers.http import close_client
from .security import get_api_token, install_local_security
from .services.ai import (
    load_ai_settings,
    migrate_ai_key_store,
    public_ai_settings,
    save_ai_settings,
    same_chat_endpoint,
    test_ai_connection,
)
from .services.analysis import AnalysisService
from .services.chat import ChatService
from .services.market import MarketService
from .services.news import NewsService
from .store import Store

log = logging.getLogger("market_terminal")


@dataclass
class AppCtx:
    store: Store
    cache: CacheManager
    market: MarketService
    news: NewsService
    analysis: AnalysisService
    chat: ChatService


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=6000)
    scope: dict[str, Any] | None = None


class RefreshRequest(BaseModel):
    target: dict[str, Any] | None = None


def general_settings(store: Store) -> dict[str, Any]:
    merged = dict(DEFAULT_GENERAL_SETTINGS)
    saved = store.setting_get("general", {}) or {}
    if isinstance(saved, dict):
        merged.update({k: v for k, v in saved.items() if k in merged})
    return merged


def ctx_of(request: Request) -> AppCtx:
    return request.app.state.ctx


async def warmup_loop(ctx: AppCtx) -> None:
    """启动时预热市场总览和最常用的默认标的；之后按设置间隔自动刷新缓存。"""
    first = True
    while True:
        try:
            t0 = time.perf_counter()
            await ctx.analysis.get_dashboard()
            if first:
                items = ctx.store.watchlist_items()
                if items:
                    first_item = items[0]
                    try:
                        await ctx.analysis.get_target(
                            "stock", first_item["code"], first_item["secid"], first_item["name"]
                        )
                    except Exception as exc:  # noqa: BLE001
                        log.warning("预热默认标的失败: %s", exc)
            log.info("后台预热/刷新完成，用时 %.1fs", time.perf_counter() - t0)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("后台刷新失败: %s", exc)
        first = False
        minutes = max(5, min(240, int(general_settings(ctx.store).get("auto_refresh_minutes") or 30)))
        # 分段睡眠，便于及时响应配置变化或取消
        due = time.time() + minutes * 60
        while time.time() < due:
            await asyncio.sleep(min(15.0, max(0.2, due - time.time())))
            new_minutes = max(5, min(240, int(general_settings(ctx.store).get("auto_refresh_minutes") or 30)))
            if new_minutes != minutes:
                minutes = new_minutes
                due = time.time() + minutes * 60


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_api_token()
    ensure_dirs()
    store = Store(DB_PATH)
    try:
        migrate_ai_key_store(store)
    except Exception as exc:  # noqa: BLE001
        log.warning("API Key 加密存储迁移失败：%s", type(exc).__name__)
    cache = CacheManager(store)
    market = MarketService(store, cache)
    news = NewsService(store, cache, market)
    analysis = AnalysisService(market, news)
    chat = ChatService(store, analysis)
    app.state.ctx = AppCtx(store=store, cache=cache, market=market, news=news, analysis=analysis, chat=chat)
    warm_task = asyncio.create_task(warmup_loop(app.state.ctx), name="market-terminal-warmup")
    log.info("后端已启动 | 数据目录 %s", DATA_DIR)
    try:
        yield
    finally:
        warm_task.cancel()
        try:
            await warm_task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
        await close_client()
        store.close()


app = FastAPI(
    title=f"{APP_NAME} API",
    description="智能行情研判终端 · 本地后端 API。A 股行情、行业板块、近30日多源资讯与自定义 AI 对话。",
    version=APP_VERSION,
    lifespan=lifespan,
)
install_local_security(app)


@app.get("/")
async def root() -> dict[str, Any]:
    return {
        "app": APP_NAME, "app_en": APP_NAME_EN, "tagline": APP_TAGLINE, "version": APP_VERSION,
        "docs": "/docs", "time": iso_now(), "status": "running",
    }


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "app": APP_NAME, "version": APP_VERSION, "time": iso_now()}


@app.get("/api/meta")
async def meta(request: Request) -> dict[str, Any]:
    ctx = ctx_of(request)
    return {
        "app": APP_NAME, "app_en": APP_NAME_EN, "tagline": APP_TAGLINE, "version": APP_VERSION,
        "ai_presets": AI_PRESETS,
        "general": general_settings(ctx.store),
        "disclaimer": "本工具仅用于公开信息聚合与研究辅助，不构成任何投资建议。市场有风险，决策需独立判断。",
        "data_sources": [
            {"id": "eastmoney", "name": "东方财富", "usage": "A 股 / 行业行情、K 线、资讯搜索、公告与研报"},
            {"id": "sina", "name": "新浪财经", "usage": "财经滚动新闻"},
            {"id": "web", "name": "公开文章页", "usage": "对重点资讯进行正文深读"},
        ],
    }


@app.get("/api/settings")
async def settings_get(request: Request) -> dict[str, Any]:
    ctx = ctx_of(request)
    ai = load_ai_settings(ctx.store)
    return {
        "ai": public_ai_settings(ai),
        "general": general_settings(ctx.store),
        "meta": {
            "app": APP_NAME, "version": APP_VERSION, "tagline": APP_TAGLINE,
            "ai_presets": AI_PRESETS, "data_dir": str(DATA_DIR),
        },
    }


@app.put("/api/settings/ai")
async def settings_ai_update(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    ctx = ctx_of(request)
    before = load_ai_settings(ctx.store)
    try:
        ai = save_ai_settings(ctx.store, payload or {})
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    key_cleared = (
        bool(before.get("api_key"))
        and not ai.get("has_api_key")
        and not same_chat_endpoint(before.get("base_url") or "", ai.get("base_url") or "")
    )
    return {"ok": True, "ai": ai, "key_cleared": key_cleared}


@app.post("/api/settings/ai/test")
async def settings_ai_test(request: Request, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    ctx = ctx_of(request)
    return await test_ai_connection(ctx.store, payload or {})


@app.put("/api/settings/general")
async def settings_general_update(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    ctx = ctx_of(request)
    cur = general_settings(ctx.store)
    if "auto_refresh_minutes" in payload:
        try:
            cur["auto_refresh_minutes"] = max(5, min(240, int(payload["auto_refresh_minutes"])))
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="刷新间隔必须为整数分钟")
    # 需求核心：默认且推荐抓取最近 30 天；允许 7-60 天的研究窗口
    if "news_days" in payload:
        try:
            cur["news_days"] = max(7, min(60, int(payload["news_days"])))
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="资讯窗口必须为整数天")
    ctx.store.setting_set("general", cur)
    return {"ok": True, "general": cur}


# ---------------------------------------------------------------------------
# 行情 / 行业 / 自选 / 搜索
# ---------------------------------------------------------------------------


@app.get("/api/dashboard")
async def dashboard(request: Request, force: bool = False) -> dict[str, Any]:
    ctx = ctx_of(request)
    return await ctx.analysis.get_dashboard(force=force)


@app.get("/api/search")
async def search(request: Request, q: str = Query("", max_length=40)) -> dict[str, Any]:
    ctx = ctx_of(request)
    return await ctx.market.search(q)


@app.get("/api/watchlist")
async def watchlist_get(request: Request, force: bool = False) -> dict[str, Any]:
    ctx = ctx_of(request)
    return await ctx.market.get_watchlist(force=force)


@app.post("/api/watchlist")
async def watchlist_add(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    ctx = ctx_of(request)
    code = str(payload.get("code") or "").strip()
    name = str(payload.get("name") or "").strip()
    secid = str(payload.get("secid") or "").strip()
    if not re.match(r"^\d{6}$", code):
        raise HTTPException(status_code=422, detail="股票代码应为 6 位数字")
    if not name or len(name) > 40:
        raise HTTPException(status_code=422, detail="股票名称无效")
    if not re.match(r"^\d\.\d{6}$", secid):
        raise HTTPException(status_code=422, detail="证券标识 secid 无效")
    item = ctx.store.watchlist_add(code, name, secid)
    return {"ok": True, "favorite": True, "item": item}


@app.delete("/api/watchlist/{code}")
async def watchlist_remove(request: Request, code: str) -> dict[str, Any]:
    ctx = ctx_of(request)
    removed = ctx.store.watchlist_remove(code)
    return {"ok": True, "removed": removed, "favorite": False}


@app.get("/api/target")
async def target_get(
    request: Request,
    kind: str = Query("stock"),
    code: str | None = Query(None),
    secid: str | None = Query(None),
    name: str | None = Query(None),
    force: bool = False,
) -> dict[str, Any]:
    ctx = ctx_of(request)
    if kind not in ("stock", "industry"):
        raise HTTPException(status_code=422, detail="kind 仅支持 stock 或 industry")
    try:
        return await ctx.analysis.get_target(kind, code, secid, name, force=force)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"目标数据暂不可用：{type(exc).__name__}: {exc}")


@app.get("/api/news")
async def news_get(
    request: Request,
    kind: str = Query("market"),
    code: str | None = Query(None),
    secid: str | None = Query(None),
    name: str | None = Query(None),
    days: int | None = Query(None),
    limit: int | None = Query(None),
    force: bool = False,
) -> dict[str, Any]:
    ctx = ctx_of(request)
    if kind not in ("stock", "industry", "market"):
        raise HTTPException(status_code=422, detail="kind 仅支持 stock / industry / market")
    if kind != "market":
        if not code:
            raise HTTPException(status_code=422, detail="缺少目标代码")
        if not name:
            raise HTTPException(status_code=422, detail="缺少目标名称")
        if kind == "stock" and not secid:
            secid = ctx.analysis.normalize_scope({"kind": kind, "code": code})["secid"]
    try:
        return await ctx.news.get_news(kind, code, secid, name, days, force=force, limit=limit)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"资讯抓取失败：{type(exc).__name__}: {exc}")


@app.get("/api/context")
async def context_get(
    request: Request,
    kind: str = Query("market"),
    code: str | None = Query(None),
    secid: str | None = Query(None),
    name: str | None = Query(None),
) -> dict[str, Any]:
    ctx = ctx_of(request)
    if kind not in ("stock", "industry", "market"):
        raise HTTPException(status_code=422, detail="kind 无效")
    try:
        return await ctx.analysis.get_context_summary({"kind": kind, "code": code, "secid": secid, "name": name})
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"上下文准备失败：{exc}")


@app.post("/api/refresh")
async def refresh(request: Request, payload: RefreshRequest | None = None) -> dict[str, Any]:
    ctx = ctx_of(request)
    payload = payload or RefreshRequest()
    results: dict[str, Any] = {"ok": True, "errors": [], "updated_at": iso_now()}
    tasks: dict[str, asyncio.Task[Any]] = {
        "dashboard": asyncio.create_task(ctx.analysis.get_dashboard(force=True)),
    }
    target_scope = payload.target if payload.target else None
    if target_scope and target_scope.get("kind") in ("stock", "industry"):
        tasks["target"] = asyncio.create_task(
            ctx.analysis.get_target(
                target_scope["kind"], target_scope.get("code"), target_scope.get("secid"), target_scope.get("name"), force=True
            )
        )
    for name, task in tasks.items():
        try:
            results[name] = await task
        except Exception as exc:  # noqa: BLE001
            results["errors"].append(f"{name}: {exc}")
            if name == "dashboard":
                raise HTTPException(status_code=502, detail=f"刷新失败：{exc}")
    return results


# ---------------------------------------------------------------------------
# 会话 / AI 对话
# ---------------------------------------------------------------------------


@app.get("/api/conversations")
async def conversations_list(request: Request) -> dict[str, Any]:
    ctx = ctx_of(request)
    return {"items": ctx.chat.conversations()}


@app.get("/api/conversations/{cid}")
async def conversation_get(request: Request, cid: str) -> dict[str, Any]:
    ctx = ctx_of(request)
    conv = ctx.chat.conversation_detail(cid)
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    return conv


@app.delete("/api/conversations/{cid}")
async def conversation_delete(request: Request, cid: str) -> dict[str, Any]:
    ctx = ctx_of(request)
    ok = ctx.store.conversation_delete(cid)
    if not ok:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"ok": True}


@app.post("/api/chat/stream")
async def chat_stream(request: Request, payload: ChatRequest) -> StreamingResponse:
    ctx = ctx_of(request)

    async def event_gen():
        try:
            async for ev in ctx.chat.stream_events(payload.conversation_id, payload.message, payload.scope):
                yield "data: " + json.dumps(ev, ensure_ascii=False, separators=(",", ":")) + "\n\n"
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            yield "data: " + json.dumps(
                {"type": "error", "message": f"对话服务异常：{type(exc).__name__}: {exc}"},
                ensure_ascii=False, separators=(",", ":"),
            ) + "\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    log.exception("未处理异常: %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": f"服务内部错误：{type(exc).__name__}"})


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        get_api_token()
    except RuntimeError as exc:
        log.error("%s", exc)
        raise SystemExit(2) from None
    uvicorn.run("backend.main:app", host=BACKEND_HOST, port=BACKEND_PORT, log_level="info", reload=False)
