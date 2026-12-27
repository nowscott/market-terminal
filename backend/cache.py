"""带 SQLite 持久化的 TTL 缓存。

每个 key 独立加锁，避免并发请求重复抓取同一数据源。
外部源失败时自动回退到旧缓存，并标记 stale，绝不悄悄伪装成最新数据。
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Awaitable, Callable

from .store import Store


class CacheManager:
    def __init__(self, store: Store):
        self.store = store
        self._locks: dict[tuple[int, str], asyncio.Lock] = {}

    def _lock_for(self, key: str) -> asyncio.Lock:
        loop_id = id(asyncio.get_running_loop())
        lock_key = (loop_id, key)
        lock = self._locks.get(lock_key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[lock_key] = lock
        return lock

    async def get_or_refresh(
        self,
        key: str,
        ttl: float,
        loader: Callable[[], Awaitable[Any]],
        *,
        force: bool = False,
    ) -> dict[str, Any]:
        cached, ts = self.store.kv_get(key)
        initial_ts = ts
        now = time.time()
        age = (now - ts) if ts else None
        if cached is not None and not force and age is not None and age < ttl:
            return {"data": cached, "stale": False, "age_seconds": int(age), "fetched_at_ts": ts, "error": None}

        async with self._lock_for(key):
            cached, ts = self.store.kv_get(key)
            age = (time.time() - ts) if ts else None
            # 等待锁期间可能已有其他请求刷新成功：时间戳变化且仍未过期时直接复用
            if (
                not force and cached is not None and ts is not None and ts != initial_ts
                and age is not None and age < ttl
            ):
                return {"data": cached, "stale": False, "age_seconds": int(age), "fetched_at_ts": ts, "error": None}
            try:
                data = await loader()
            except Exception as exc:  # noqa: BLE001
                if cached is not None:
                    return {
                        "data": cached,
                        "stale": True,
                        "age_seconds": int(age) if age is not None else None,
                        "fetched_at_ts": ts,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                raise
            new_ts = self.store.kv_set(key, data)
            return {"data": data, "stale": False, "age_seconds": 0, "fetched_at_ts": new_ts, "error": None}

    def invalidate(self, prefix: str) -> None:
        self.store.kv_delete_prefix(prefix)
