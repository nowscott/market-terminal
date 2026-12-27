from __future__ import annotations

import asyncio
import json
import socket
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Iterator

import pytest

from backend.services.ai import (
    AIClientError,
    complete_chat,
    load_ai_settings,
    save_ai_settings,
    stream_api_chat,
    test_ai_connection as ai_test_connection,
    validate_ai_network_target,
)
from backend.services.chat import ChatService
from backend.store import Store


class MockOpenAIState:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.expected_key = "sk-test-123"
        self.chunks = ["远端", "回答：", "测试", "成功", "。" ]


def _make_handler(state: MockOpenAIState):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
            return

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
            except ValueError:
                self._send_json(400, {"error": {"message": "bad json"}})
                return
            state.requests.append({"path": self.path, "headers": dict(self.headers), "json": body})
            if self.path != "/v1/chat/completions":
                self._send_json(404, {"error": {"message": "not found: " + self.path}})
                return
            if self.headers.get("Authorization") != f"Bearer {state.expected_key}":
                self._send_json(401, {"error": {"message": "invalid api key"}})
                return
            model = body.get("model")
            if not body.get("stream"):
                self._send_json(
                    200,
                    {
                        "id": "mock-1", "object": "chat.completion", "model": model,
                        "choices": [{"index": 0, "finish_reason": "stop",
                                     "message": {"role": "assistant", "content": "OK"}}],
                    },
                )
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            for chunk in state.chunks:
                payload = {"id": "mock-1", "object": "chat.completion.chunk", "model": model,
                           "choices": [{"index": 0, "delta": {"content": chunk}, "finish_reason": None}]}
                self.wfile.write(("data: " + json.dumps(payload, ensure_ascii=False) + "\n\n").encode("utf-8"))
                self.wfile.flush()
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
            self.close_connection = True

    return Handler


@contextmanager
def mock_openai() -> Iterator[tuple[str, str, MockOpenAIState]]:
    state = MockOpenAIState()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(state))
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        yield f"http://127.0.0.1:{port}/v1", f"http://127.0.0.1:{port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def _settings(base_url: str, key: str = "sk-test-123") -> dict[str, Any]:
    return {
        "mode": "api", "base_url": base_url, "model": "mock-model",
        "api_key": key, "temperature": 0.2, "max_tokens": 256,
    }


def test_non_streaming_and_streaming_custom_api() -> None:
    with mock_openai() as (v1, no_v1, state):
        async def collect(settings: dict[str, Any]) -> tuple[str, list[str]]:
            non = await complete_chat(settings, [{"role": "user", "content": "连接测试"}], max_tokens=32)
            stream = [delta async for delta in stream_api_chat(settings, [{"role": "user", "content": "请分析"}])]
            return non, stream

        non, stream = asyncio.run(collect(_settings(v1)))
        assert non == "OK"
        assert "".join(stream) == "远端回答：测试成功。"
        req = state.requests[0]
        assert req["path"] == "/v1/chat/completions"
        assert req["headers"].get("Authorization") == "Bearer sk-test-123"
        assert req["json"]["model"] == "mock-model"
        assert req["json"]["stream"] is False
        assert state.requests[1]["json"]["stream"] is True

        # 只填主机地址时自动补齐 /v1/chat/completions
        non2, stream2 = asyncio.run(collect(_settings(no_v1)))
        assert non2 == "OK" and "".join(stream2) == "远端回答：测试成功。"
        assert state.requests[-1]["path"] == "/v1/chat/completions"


def test_custom_ai_errors_are_friendly() -> None:
    with mock_openai() as (v1, _no_v1, _state):
        with pytest.raises(AIClientError) as ei:
            asyncio.run(complete_chat(_settings(v1, key="sk-wrong"), [{"role": "user", "content": "hi"}]))
        assert "401" in str(ei.value) and "API Key" in str(ei.value)
        async def consume_bad() -> list[str]:
            return [x async for x in stream_api_chat(_settings(v1, key="sk-wrong"), [{"role": "user", "content": "hi"}])]

        with pytest.raises(AIClientError):
            asyncio.run(consume_bad())
        with pytest.raises(AIClientError) as ei2:
            asyncio.run(complete_chat(_settings(v1 + "/extra"), [{"role": "user", "content": "hi"}]))
        assert "404" in str(ei2.value)


def test_remote_plain_http_ai_endpoint_is_rejected_before_request() -> None:
    with pytest.raises(AIClientError) as ei:
        asyncio.run(
            complete_chat(
                _settings("http://api.example.com/v1"),
                [{"role": "user", "content": "hi"}],
            )
        )
    assert "HTTPS" in str(ei.value)


def test_local_private_and_reserved_ai_literal_endpoints_are_rejected(tmp_path) -> None:
    store = Store(tmp_path / "private_ai.db")
    try:
        for url in (
            "https://192.168.1.10/v1",
            "https://10.0.0.5/v1",
            "https://172.16.0.5/v1",
            "https://169.254.169.254/v1",
            "https://100.64.0.1/v1",
        ):
            with pytest.raises(ValueError):
                save_ai_settings(store, {"mode": "api", "base_url": url, "model": "demo-model"})
        allowed = save_ai_settings(
            store, {"mode": "api", "base_url": "http://127.0.0.1:11434/v1", "model": "demo-model"}
        )
        assert allowed["effective_mode"] == "api"
    finally:
        store.close()


def test_ai_dns_resolution_must_be_public_or_loopback(monkeypatch) -> None:
    def fake_address(ip: str):
        def resolve(host, port, family=0, type=0, proto=0, flags=0):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]
        return resolve

    monkeypatch.setattr(socket, "getaddrinfo", fake_address("10.0.0.8"))
    with pytest.raises(ValueError):
        asyncio.run(validate_ai_network_target("https://internal.example/v1"))

    monkeypatch.setattr(socket, "getaddrinfo", fake_address("127.0.0.1"))
    with pytest.raises(ValueError):
        asyncio.run(validate_ai_network_target("https://not-localhost.example/v1"))
    asyncio.run(validate_ai_network_target("https://localhost/v1"))

    monkeypatch.setattr(socket, "getaddrinfo", fake_address("93.184.216.34"))
    asyncio.run(validate_ai_network_target("https://public.example/v1"))


@contextmanager
def mock_redirect() -> Iterator[tuple[str, dict[str, int]]]:
    hits = {"target": 0}
    class TargetHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
            return
        def do_POST(self) -> None:  # noqa: N802
            hits["target"] += 1
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"choices": []}')
    target_server = ThreadingHTTPServer(("127.0.0.1", 0), TargetHandler)
    target_port = target_server.server_address[1]
    target_thread = threading.Thread(target=target_server.serve_forever, daemon=True)
    target_thread.start()
    class RedirectHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
            return
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(length)
            self.send_response(307)
            self.send_header("Location", f"http://127.0.0.1:{target_port}/v1/chat/completions")
            self.send_header("Content-Length", "0")
            self.end_headers()
    redirect_server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    redirect_port = redirect_server.server_address[1]
    redirect_thread = threading.Thread(target=redirect_server.serve_forever, daemon=True)
    redirect_thread.start()
    try:
        yield f"http://127.0.0.1:{redirect_port}/v1", hits
    finally:
        redirect_server.shutdown()
        redirect_server.server_close()
        redirect_thread.join(timeout=2.0)
        target_server.shutdown()
        target_server.server_close()
        target_thread.join(timeout=2.0)


def test_ai_redirects_are_not_followed() -> None:
    with mock_redirect() as (v1, hits):
        with pytest.raises(AIClientError) as ei:
            asyncio.run(complete_chat(_settings(v1), [{"role": "user", "content": "hi"}]))
        assert "重定向" in str(ei.value)
        async def consume() -> list[str]:
            return [x async for x in stream_api_chat(_settings(v1), [{"role": "user", "content": "hi"}])]
        with pytest.raises(AIClientError) as si:
            asyncio.run(consume())
        assert "重定向" in str(si.value)
        assert hits["target"] == 0


def test_test_connection_uses_saved_settings(tmp_path) -> None:
    store = Store(tmp_path / "ai.db")
    try:
        with mock_openai() as (v1, _no_v1, state):
            save_ai_settings(
                store,
                {"mode": "api", "base_url": v1, "model": "mock-model", "api_key": "sk-test-123"},
            )
            result = asyncio.run(ai_test_connection(store))
            assert result["ok"] is True and result["mode"] == "api"
            assert result["latency_ms"] >= 0
            assert state.requests and state.requests[-1]["headers"].get("Authorization") == "Bearer sk-test-123"
            # draft 里的 Key 可覆盖已保存 Key，且不改动数据库
            bad = asyncio.run(ai_test_connection(store, {"api_key": "sk-bad"}))
            assert bad["ok"] is False and "401" in bad["message"]
            assert load_ai_settings(store)["api_key"] == "sk-test-123"
            # 本地模式无需网络
            local = asyncio.run(ai_test_connection(store, {"mode": "local"}))
            assert local["ok"] is True and local["mode"] == "local"
    finally:
        store.close()


def test_connection_draft_url_change_cannot_reuse_saved_key(tmp_path) -> None:
    store = Store(tmp_path / "ai_draft_url.db")
    try:
        with mock_openai() as (saved_v1, _no_v1, saved_state), mock_openai() as (other_v1, _other_no_v1, other_state):
            save_ai_settings(
                store,
                {"mode": "api", "base_url": saved_v1, "model": "mock-model", "api_key": "sk-test-123"},
            )
            # 只把测试草稿的 base_url 换掉且不提供新 Key：不能把已保存 Key 发给新地址
            blocked = asyncio.run(ai_test_connection(store, {"base_url": other_v1}))
            assert blocked["ok"] is False
            assert "API Key" in blocked["message"]
            assert other_state.requests == []
            assert saved_state.requests == []
            assert load_ai_settings(store)["api_key"] == "sk-test-123"
            assert store.setting_get("ai")["base_url"] == saved_v1
            # 显式提供草稿 Key 时，才允许测试新的服务地址
            allowed = asyncio.run(
                ai_test_connection(store, {"base_url": other_v1, "api_key": "sk-test-123"})
            )
            assert allowed["ok"] is True
            assert len(other_state.requests) == 1
            assert other_state.requests[0]["headers"].get("Authorization") == "Bearer sk-test-123"
    finally:
        store.close()


class FakeAnalysis:
    @staticmethod
    def normalize_scope(scope: dict[str, Any] | None) -> dict[str, Any]:
        if isinstance(scope, dict) and scope.get("kind") in ("stock", "industry") and scope.get("code"):
            return {"kind": scope["kind"], "code": scope["code"], "secid": scope.get("secid"),
                    "name": scope.get("name") or scope["code"]}
        return {"kind": "market", "code": "market", "secid": None, "name": "全市场"}

    async def build_grounding(self, scope, force=False):
        sc = self.normalize_scope(scope)
        return {"scope": sc, "detail": None, "dashboard": None,
                "news": {"stats": {"total": 2}, "window": {"days": 30}, "articles": []}}

    def pick_sources(self, grounding, limit=12):
        return []

    def public_sources(self, sources):
        return []

    def build_system_prompt(self, grounding, sources):
        return "SYSTEM-PROMPT-FOR-TEST"

    def local_answer(self, question, grounding, sources):
        return "本地回退回答：远端接口失败时仍可分析。"


async def _collect_chat(chat: ChatService, conversation_id, message, scope=None):
    events = []
    async for ev in chat.stream_events(conversation_id, message, scope):
        events.append(ev)
    return events


def test_chat_service_remote_stream_and_multi_turn(tmp_path) -> None:
    store = Store(tmp_path / "chat_remote.db")
    try:
        with mock_openai() as (v1, _no_v1, state):
            save_ai_settings(store, {"mode": "api", "base_url": v1, "model": "mock-model",
                                     "api_key": "sk-test-123", "max_tokens": 512})
            chat = ChatService(store, FakeAnalysis())
            events = asyncio.run(_collect_chat(chat, None, "请分析这只标的", {"kind": "stock", "code": "600519", "name": "贵州茅台"}))
            types = [e["type"] for e in events]
            assert types[0] == "start" and "meta" in types and types[-1] == "done"
            assert any(e["type"] == "delta" for e in events)
            assert "".join(e.get("text", "") for e in events if e["type"] == "delta") == "远端回答：测试成功。"
            meta_ev = next(e for e in events if e["type"] == "meta")
            assert meta_ev["mode"] == "api" and meta_ev["scope"]["code"] == "600519"
            done = events[-1]
            assert done["mode"] == "api" and done["conversation_id"]
            cid = done["conversation_id"]
            body = state.requests[-1]["json"]
            assert body["model"] == "mock-model"
            assert body["messages"][0] == {"role": "system", "content": "SYSTEM-PROMPT-FOR-TEST"}
            assert body["messages"][-1] == {"role": "user", "content": "请分析这只标的"}
            msgs = store.messages_list(cid)
            assert [m["role"] for m in msgs] == ["user", "assistant"]
            assert msgs[1]["content"] == "远端回答：测试成功。"
            assert msgs[1]["meta"]["mode"] == "api"
            conv = store.conversation_get(cid)
            assert conv["title"] == "请分析这只标的" and conv["scope_code"] == "600519"

            # 多轮：第二轮必须带上一轮对话历史，且沿用会话 scope
            events2 = asyncio.run(_collect_chat(chat, cid, "那风险呢？", {"kind": "market"}))
            assert events2[-1]["type"] == "done" and events2[-1]["mode"] == "api"
            body2 = state.requests[-1]["json"]
            assert [m["role"] for m in body2["messages"]] == ["system", "user", "assistant", "user"]
            assert body2["messages"][-1]["content"] == "那风险呢？"
            assert len(store.messages_list(cid)) == 4
            assert len(chat.conversations()) == 1
    finally:
        store.close()


def test_chat_service_falls_back_to_local_on_api_failure(tmp_path) -> None:
    store = Store(tmp_path / "chat_fallback.db")
    try:
        save_ai_settings(
            store,
            {"mode": "api", "base_url": "http://127.0.0.1:9/v1", "model": "mock-model",
             "api_key": "sk-test-123", "max_tokens": 512},
        )
        chat = ChatService(store, FakeAnalysis())
        events = asyncio.run(_collect_chat(chat, None, "总结风险"))
        types = [e["type"] for e in events]
        assert "warning" in types and types[-1] == "done"
        assert any("切换为本地分析引擎" in e.get("message", "") for e in events if e["type"] == "warning")
        assert "".join(e.get("text", "") for e in events if e["type"] == "delta") == "本地回退回答：远端接口失败时仍可分析。"
        done = events[-1]
        assert done["mode"] == "local_fallback"
        msgs = store.messages_list(done["conversation_id"])
        assert msgs[-1]["role"] == "assistant"
        assert msgs[-1]["meta"]["mode"] == "local_fallback"
        assert msgs[-1]["meta"]["error"]
    finally:
        store.close()
