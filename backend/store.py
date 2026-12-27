"""SQLite 持久层：缓存、设置、自选与会话。

采用 WAL 模式与进程内锁。数据量很小，直接使用标准库 sqlite3，
避免引入额外的异步 ORM；所有写操作均为事务。
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .config import DEFAULT_WATCHLIST, iso_now


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False, timeout=15)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=NORMAL")
            self._create_schema()
            self._seed_watchlist()

    # ---------- schema ----------
    def _create_schema(self) -> None:
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS kv_cache (
                key TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS watchlist (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                secid TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                added_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                scope_kind TEXT NOT NULL DEFAULT 'market',
                scope_code TEXT,
                scope_secid TEXT,
                scope_name TEXT NOT NULL DEFAULT '市场总览',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                meta TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_conversations_updated ON conversations(updated_at);
            """
        )
        self._db.commit()

    def _seed_watchlist(self) -> None:
        count = self._db.execute("SELECT COUNT(*) AS n FROM watchlist").fetchone()["n"]
        if count == 0:
            now = iso_now()
            for i, item in enumerate(DEFAULT_WATCHLIST):
                self._db.execute(
                    "INSERT OR IGNORE INTO watchlist(code,name,secid,sort_order,added_at) VALUES(?,?,?,?,?)",
                    (item["code"], item["name"], item["secid"], i, now),
                )
            self._db.commit()

    # ---------- kv cache ----------
    def kv_get(self, key: str) -> tuple[Any | None, float | None]:
        with self._lock:
            row = self._db.execute("SELECT payload, updated_at FROM kv_cache WHERE key=?", (key,)).fetchone()
        if not row:
            return None, None
        try:
            return json.loads(row["payload"]), float(row["updated_at"])
        except (ValueError, TypeError):
            return None, float(row["updated_at"])

    def kv_set(self, key: str, payload: Any) -> float:
        ts = time.time()
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            self._db.execute(
                "INSERT INTO kv_cache(key,payload,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                (key, text, ts),
            )
            self._db.commit()
        return ts

    def kv_delete_prefix(self, prefix: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM kv_cache WHERE key LIKE ?", (prefix + "%",))
            self._db.commit()

    # ---------- settings ----------
    def setting_get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except ValueError:
            return default

    def setting_set(self, key: str, value: Any) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO settings(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value, ensure_ascii=False)),
            )
            self._db.commit()

    # ---------- watchlist ----------
    def watchlist_items(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT code,name,secid,sort_order,added_at FROM watchlist ORDER BY sort_order, added_at"
            ).fetchall()
        return [dict(r) for r in rows]

    def watchlist_has(self, code: str) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM watchlist WHERE code=?", (code,)).fetchone() is not None

    def watchlist_add(self, code: str, name: str, secid: str) -> dict[str, Any]:
        with self._lock:
            if not self.watchlist_has(code):
                row = self._db.execute("SELECT COALESCE(MAX(sort_order), -1) AS m FROM watchlist").fetchone()
                self._db.execute(
                    "INSERT INTO watchlist(code,name,secid,sort_order,added_at) VALUES(?,?,?,?,?)",
                    (code, name, secid, int(row["m"]) + 1, iso_now()),
                )
                self._db.commit()
            row = self._db.execute("SELECT code,name,secid,sort_order,added_at FROM watchlist WHERE code=?", (code,)).fetchone()
        return dict(row)

    def watchlist_remove(self, code: str) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM watchlist WHERE code=?", (code,))
            self._db.commit()
            return cur.rowcount > 0

    # ---------- conversations ----------
    def conversation_create(
        self,
        title: str,
        scope_kind: str = "market",
        scope_code: str | None = None,
        scope_secid: str | None = None,
        scope_name: str = "市场总览",
    ) -> dict[str, Any]:
        cid = uuid.uuid4().hex
        now = iso_now()
        with self._lock:
            self._db.execute(
                "INSERT INTO conversations(id,title,scope_kind,scope_code,scope_secid,scope_name,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (cid, title, scope_kind, scope_code, scope_secid, scope_name, now, now),
            )
            self._db.commit()
        return self.conversation_get(cid)  # type: ignore[return-value]

    def conversation_get(self, cid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
        return self._conv_row(row) if row else None

    def conversations_list(self, limit: int = 60) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) AS message_count "
                "FROM conversations c ORDER BY c.updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._conv_row(r) for r in rows]

    def conversation_touch(self, cid: str, *, title: str | None = None) -> None:
        with self._lock:
            if title is not None:
                self._db.execute(
                    "UPDATE conversations SET title=?, updated_at=? WHERE id=?", (title, iso_now(), cid)
                )
            else:
                self._db.execute("UPDATE conversations SET updated_at=? WHERE id=?", (iso_now(), cid))
            self._db.commit()

    def conversation_delete(self, cid: str) -> bool:
        with self._lock:
            self._db.execute("DELETE FROM messages WHERE conversation_id=?", (cid,))
            cur = self._db.execute("DELETE FROM conversations WHERE id=?", (cid,))
            self._db.commit()
            return cur.rowcount > 0

    def message_add(
        self,
        cid: str,
        role: str,
        content: str,
        meta: dict[str, Any] | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        mid = uuid.uuid4().hex
        now = created_at or iso_now()
        with self._lock:
            self._db.execute(
                "INSERT INTO messages(id,conversation_id,role,content,meta,created_at) VALUES(?,?,?,?,?,?)",
                (mid, cid, role, content, json.dumps(meta or {}, ensure_ascii=False), now),
            )
            self._db.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, cid))
            self._db.commit()
        return {"id": mid, "role": role, "content": content, "meta": meta or {}, "created_at": now}

    def messages_list(self, cid: str, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id,role,content,meta,created_at FROM messages WHERE conversation_id=? "
                "ORDER BY created_at, rowid LIMIT ?",
                (cid, limit),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            try:
                meta = json.loads(r["meta"])
            except ValueError:
                meta = {}
            out.append(
                {
                    "id": r["id"],
                    "role": r["role"],
                    "content": r["content"],
                    "meta": meta,
                    "created_at": r["created_at"],
                }
            )
        return out

    def message_update(self, mid: str, content: str, meta: dict[str, Any]) -> None:
        with self._lock:
            self._db.execute(
                "UPDATE messages SET content=?, meta=? WHERE id=?",
                (content, json.dumps(meta, ensure_ascii=False), mid),
            )
            self._db.commit()

    @staticmethod
    def _conv_row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["message_count"] = int(d.get("message_count") or 0)
        return d

    def close(self) -> None:
        with self._lock:
            self._db.close()
