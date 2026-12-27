"""统一的 HTTP 访问层：共享连接池、超时、有限重试与浏览器 UA。"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

log = logging.getLogger("market_terminal.http")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 MarketTerminal/2.0"
)

_client: httpx.AsyncClient | None = None
_client_lock = asyncio.Lock()


async def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        async with _client_lock:
            if _client is None or _client.is_closed:
                _client = httpx.AsyncClient(
                    timeout=httpx.Timeout(18.0, connect=8.0),
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "application/json,text/html,application/xhtml+xml,*/*;q=0.8",
                        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
                    },
                    limits=httpx.Limits(max_connections=24, max_keepalive_connections=12),
                    follow_redirects=True,
                )
    return _client


async def close_client() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


async def request(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 18.0,
    retries: int = 2,
) -> httpx.Response:
    client = await get_client()
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = await client.get(url, params=params, headers=headers, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                await asyncio.sleep(0.45 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < retries:
                await asyncio.sleep(0.35 * (attempt + 1))
                continue
            raise
    raise last_exc or RuntimeError("request failed")


async def get_text(url: str, **kwargs: Any) -> str:
    resp = await request(url, **kwargs)
    if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "ascii"):
        resp.encoding = "utf-8"
    return resp.text


async def get_json(url: str, **kwargs: Any) -> Any:
    resp = await request(url, **kwargs)
    return resp.json()
