"""会话编排：持久化消息、构造上下文、调用远程 AI 或本地引擎，并输出 SSE 事件。"""

from __future__ import annotations

import asyncio
import time
from typing import Any, AsyncIterator

from ..store import Store
from . import ai as ai_mod
from .analysis import AnalysisService


def chunk_text(text: str, size: int = 14) -> list[str]:
    """按字号切片，模拟自然的流式输出；不拆开 UTF-16 代理对（中文都在 BMP）。"""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        step = size
        # 尽量在标点或换行处切
        for j in range(min(size, 4), min(size + 8, n - i) + 1):
            if text[i + j - 1] in "，。；：！？\n、":
                step = j
                break
        out.append(text[i : i + step])
        i += step
    return out


def make_title(question: str) -> str:
    t = " ".join((question or "").split())
    return (t[:22] + "…") if len(t) > 22 else (t or "新对话")


class ChatService:
    def __init__(self, store: Store, analysis: AnalysisService):
        self.store = store
        self.analysis = analysis

    async def stream_events(
        self, conversation_id: str | None, message: str, scope: dict[str, Any] | None
    ) -> AsyncIterator[dict[str, Any]]:
        msg = (message or "").strip()
        if not msg:
            yield {"type": "error", "message": "消息不能为空"}
            return
        if len(msg) > 4000:
            msg = msg[:4000]
            yield {"type": "warning", "message": "问题过长，已截取前 4000 个字符。"}

        conv: dict[str, Any] | None = None
        try:
            if conversation_id:
                conv = self.store.conversation_get(conversation_id)
                if not conv:
                    yield {"type": "error", "message": "会话不存在或已被删除"}
                    return
            history = self.store.messages_list(conv["id"]) if conv else []
            if conv is None:
                sc = self.analysis.normalize_scope(scope)
                conv = self.store.conversation_create(
                    make_title(msg), sc["kind"], sc["code"], sc["secid"], sc["name"]
                )
            conv_id = conv["id"]
            # 记录用户消息
            user_msg = self.store.message_add(conv_id, "user", msg, {})
            yield {
                "type": "start", "conversation_id": conv_id, "user_message_id": user_msg["id"],
                "title": conv["title"], "scope": {
                    "kind": conv["scope_kind"], "code": conv["scope_code"],
                    "secid": conv["scope_secid"], "name": conv["scope_name"],
                },
            }
            chat_scope = {
                "kind": conv["scope_kind"], "code": conv["scope_code"],
                "secid": conv["scope_secid"], "name": conv["scope_name"],
            }
        except Exception as exc:  # noqa: BLE001
            yield {"type": "error", "message": f"创建会话失败：{type(exc).__name__}: {exc}"}
            return

        t0 = time.perf_counter()
        try:
            grounding = await self.analysis.build_grounding(chat_scope, force=False)
            sources = self.analysis.pick_sources(grounding, limit=12)
            public_sources = self.analysis.public_sources(sources)
        except Exception as exc:  # noqa: BLE001
            err_text = f"数据准备失败：{type(exc).__name__}: {exc}"
            mid = self.store.message_add(
                conv_id, "assistant", "暂时无法获取足够的数据来回答这个问题，请稍后刷新重试。",
                {"mode": "error", "error": err_text, "sources": []},
            )
            yield {"type": "error", "message": f"无法准备分析上下文：{exc}", "conversation_id": conv_id,
                   "message_id": mid}
            return

        settings = ai_mod.load_ai_settings(self.store)
        mode, mode_warning = ai_mod.resolve_mode(settings)
        if mode_warning:
            yield {"type": "warning", "message": mode_warning}
        yield {
            "type": "meta", "conversation_id": conv_id, "mode": mode,
            "model": settings.get("model") if mode == "api" else "本地分析引擎",
            "scope": grounding["scope"], "sources": public_sources,
            "news_count": grounding["news"].get("stats", {}).get("total", 0),
            "window_days": grounding["news"].get("window", {}).get("days", 30),
        }

        content = ""
        final_mode = mode
        error_note = ""
        if mode == "api":
            try:
                system_prompt = self.analysis.build_system_prompt(grounding, sources)
                history_msgs = [
                    {"role": m["role"], "content": m["content"]}
                    for m in history[-12:]
                    if m.get("role") in ("user", "assistant") and m.get("content")
                ]
                api_messages = [{"role": "system", "content": system_prompt}] + history_msgs + [
                    {"role": "user", "content": msg}
                ]
                async for delta in ai_mod.stream_api_chat(settings, api_messages):
                    content += delta
                    yield {"type": "delta", "text": delta}
                if not content.strip():
                    raise ai_mod.AIClientError("模型返回了空内容")
            except Exception as exc:  # noqa: BLE001
                error_note = f"{type(exc).__name__}: {exc}"
                final_mode = "local_fallback"
                content = ""
                yield {"type": "warning",
                       "message": f"自定义 AI 接口调用失败，已自动切换为本地分析引擎：{exc}"}
                fallback = self.analysis.local_answer(msg, grounding, sources)
                content = fallback
                for chunk in chunk_text(fallback, 18):
                    yield {"type": "delta", "text": chunk}
                    await asyncio.sleep(0.008)
        else:
            local_answer = self.analysis.local_answer(msg, grounding, sources)
            content = local_answer
            for chunk in chunk_text(local_answer, 14):
                yield {"type": "delta", "text": chunk}
                await asyncio.sleep(0.012)

        meta = {
            "mode": final_mode,
            "model": settings.get("model") if final_mode == "api" else "本地分析引擎",
            "sources": public_sources,
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "error": error_note or None,
            "scope": grounding["scope"],
            "news_count": grounding["news"].get("stats", {}).get("total", 0),
        }
        assistant_msg = self.store.message_add(conv_id, "assistant", content, meta)
        self.store.conversation_touch(conv_id)
        yield {
            "type": "done", "conversation_id": conv_id, "message_id": assistant_msg["id"],
            "mode": final_mode, "model": meta["model"], "duration_ms": meta["duration_ms"],
            "sources": public_sources,
        }

    def conversations(self) -> list[dict[str, Any]]:
        return self.store.conversations_list()

    def conversation_detail(self, cid: str) -> dict[str, Any] | None:
        conv = self.store.conversation_get(cid)
        if not conv:
            return None
        conv["messages"] = self.store.messages_list(cid)
        return conv
