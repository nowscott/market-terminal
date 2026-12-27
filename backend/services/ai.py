"""自定义 OpenAI 兼容 AI 接口的配置、连接测试与流式调用。"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import re
import socket
import time
from typing import Any, AsyncIterator
from urllib.parse import urlsplit

import httpx

from ..config import DEFAULT_AI_SETTINGS
from ..secret_store import (
    SecretProtectionError,
    is_protected_secret,
    is_secret_protection_available,
    protect_secret,
    unprotect_secret,
)
from ..store import Store

log = logging.getLogger("market_terminal.ai")


class AIClientError(RuntimeError):
    pass


def is_loopback_ai_endpoint(base_url: str) -> bool:
    try:
        host = (urlsplit(base_url).hostname or "").lower()
    except ValueError:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_ai_base_url(base_url: str) -> None:
    """远程 AI 接口必须使用 HTTPS；本机回环地址允许 HTTP。"""
    if not base_url:
        return
    try:
        parsed = urlsplit(base_url)
        _ = parsed.port
        hostname = parsed.hostname
    except ValueError:
        raise ValueError("接口地址格式无效") from None
    if parsed.scheme.lower() not in ("http", "https") or not hostname:
        raise ValueError("接口地址必须包含 http:// 或 https:// 及主机名")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("接口地址不能包含用户名或密码")
    if parsed.scheme.lower() == "http" and not is_loopback_ai_endpoint(base_url):
        raise ValueError("非本机 AI 接口必须使用 HTTPS；本机 Ollama 等可使用回环 HTTP 地址")
    try:
        literal = ipaddress.ip_address(hostname)
    except ValueError:
        literal = None
    if literal is not None and not (literal.is_loopback or literal.is_global):
        raise ValueError("AI 接口只允许公网地址或本机回环地址，不能指向局域网、内网或保留地址")


async def validate_ai_network_target(base_url: str) -> None:
    """解析主机名并限制实际目标为公网 IP 或本机回环 IP，阻止指向局域网/内网。"""
    parsed = urlsplit(str(base_url or "").strip())
    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError("AI 接口缺少主机名")
    try:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    except ValueError:
        raise ValueError("AI 接口端口无效") from None
    local_host = host == "localhost"
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        local_host = literal.is_loopback
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM)
    except OSError:
        raise ValueError("无法解析 AI 接口主机名，请检查网络或 Base URL") from None
    addresses: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for info in infos:
        address = str(info[4][0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if ip not in addresses:
            addresses.append(ip)
    if not addresses:
        raise ValueError("AI 接口主机没有可用地址")
    if local_host:
        if not all(ip.is_loopback for ip in addresses):
            raise ValueError("localhost 未解析为本机回环地址，已拒绝连接")
        return
    if any(not ip.is_global for ip in addresses):
        raise ValueError("AI 接口必须使用公网地址或本机回环地址，不能指向局域网、内网或保留地址")


async def _validate_ai_request_target(settings: dict[str, Any]) -> None:
    base_url = str(settings.get("base_url") or DEFAULT_AI_SETTINGS["base_url"])
    validate_ai_base_url(base_url)
    await validate_ai_network_target(base_url)


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "•" * len(key)
    return key[:3] + "•" * 6 + key[-4:]


def load_ai_settings(store: Store) -> dict[str, Any]:
    saved = store.setting_get("ai", {}) or {}
    merged = dict(DEFAULT_AI_SETTINGS)
    if isinstance(saved, dict):
        for k in merged:
            if k in saved and saved[k] is not None:
                merged[k] = saved[k]
    raw_key = merged.get("api_key") or ""
    if is_protected_secret(raw_key):
        try:
            merged["api_key"] = unprotect_secret(raw_key)
        except SecretProtectionError:
            log.warning("已保存的 API Key 无法解密，请在设置中重新填写")
            merged["api_key"] = ""
    return merged


def migrate_ai_key_store(store: Store) -> bool:
    """把旧版本遗留的明文 Key 原地改为 DPAPI 密文；无 Key 或已加密时不写入。"""
    saved = store.setting_get("ai", {}) or {}
    if not isinstance(saved, dict):
        return False
    raw_key = saved.get("api_key")
    if not isinstance(raw_key, str) or not raw_key or is_protected_secret(raw_key):
        return False
    if not is_secret_protection_available():
        return False
    updated = dict(saved)
    updated["api_key"] = protect_secret(raw_key)
    store.setting_set("ai", updated)
    return True


def public_ai_settings(settings: dict[str, Any]) -> dict[str, Any]:
    effective, _warning = resolve_mode(settings)
    return {
        "mode": settings.get("mode") or "auto",
        "base_url": settings.get("base_url") or "",
        "model": settings.get("model") or "",
        "temperature": float(settings.get("temperature") or 0),
        "max_tokens": int(settings.get("max_tokens") or 1400),
        "has_api_key": bool(settings.get("api_key")),
        "api_key_masked": mask_key(settings.get("api_key") or ""),
        "effective_mode": effective,
    }


def save_ai_settings(store: Store, payload: dict[str, Any]) -> dict[str, Any]:
    cur = load_ai_settings(store)
    previous_base = cur.get("base_url") or DEFAULT_AI_SETTINGS["base_url"]
    mode = payload.get("mode", cur["mode"])
    if mode not in ("auto", "api", "local"):
        raise ValueError("mode 只能为 auto / api / local")
    base_url = str(payload.get("base_url", cur.get("base_url") or "")).strip()
    model = str(payload.get("model", cur.get("model") or "")).strip()
    if mode != "local":
        if not model:
            raise ValueError("模型名称不能为空")
        if base_url and len(base_url) > 500:
            raise ValueError("接口地址过长")
        validate_ai_base_url(base_url)
    if payload.get("clear_api_key"):
        cur["api_key"] = ""
    new_key = ""
    if "api_key" in payload and payload.get("api_key"):
        new_key = str(payload["api_key"]).strip()
        if len(new_key) > 500:
            raise ValueError("API Key 过长")
    if new_key:
        cur["api_key"] = new_key
    elif not same_chat_endpoint(previous_base, base_url or cur.get("base_url") or ""):
        # 防止旧 Key 被自动带到新的服务地址；更换接口地址必须重新输入 Key。
        cur["api_key"] = ""
    try:
        temp = float(payload.get("temperature", cur.get("temperature", 0.35)))
    except (TypeError, ValueError):
        raise ValueError("temperature 必须为数字") from None
    try:
        max_tokens = int(payload.get("max_tokens", cur.get("max_tokens", 1400)))
    except (TypeError, ValueError):
        raise ValueError("max_tokens 必须为整数") from None
    cur.update(
        {
            "mode": mode,
            "base_url": base_url or cur.get("base_url") or DEFAULT_AI_SETTINGS["base_url"],
            "model": model or cur.get("model") or "",
            "temperature": max(0.0, min(1.5, temp)),
            "max_tokens": max(128, min(8000, max_tokens)),
        }
    )
    stored = dict(cur)
    if stored.get("api_key"):
        stored["api_key"] = protect_secret(str(stored["api_key"]))
    store.setting_set("ai", stored)
    return public_ai_settings(cur)


def normalize_chat_url(base_url: str) -> str:
    b = (base_url or DEFAULT_AI_SETTINGS["base_url"]).strip().rstrip("/")
    if b.endswith("/chat/completions"):
        return b
    if re.search(r"/v\d+(?:beta)?$", b, re.I) or b.endswith("/compatible-mode/v1"):
        return b + "/chat/completions"
    if "/v1" in b or "/api/v1" in b or "/openai" in b:
        return b + "/chat/completions"
    return b + "/v1/chat/completions"


def same_chat_endpoint(left: str, right: str) -> bool:
    """仅在最终 Chat Completions 地址等价时才允许沿用已保存的 Key。"""
    left_url = normalize_chat_url(left or DEFAULT_AI_SETTINGS["base_url"]).rstrip("/")
    right_url = normalize_chat_url(right or DEFAULT_AI_SETTINGS["base_url"]).rstrip("/")
    return left_url == right_url


def resolve_mode(settings: dict[str, Any]) -> tuple[str, str]:
    """返回 (mode, warning)。mode: api | local。"""
    mode = settings.get("mode") or "auto"
    has_key = bool(settings.get("api_key"))
    base = str(settings.get("base_url") or "").lower()
    local_endpoint = base.startswith("http://127.0.0.1") or base.startswith("http://localhost") or base.startswith("http://[::1]")
    if mode == "local":
        return "local", ""
    if mode == "api":
        if not has_key and not local_endpoint:
            return "local", "当前为自定义 API 模式，但尚未配置 API Key；已自动使用本地分析引擎。"
        return "api", ""
    # 自动：远程接口需要 Key；本机 Ollama 等本地端点无需 Key
    if has_key or local_endpoint:
        return "api", ""
    return "local", ""


def _headers(settings: dict[str, Any]) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.get('api_key') or ''}",
        "Content-Type": "application/json",
        "Accept": "text/event-stream, application/json",
        "User-Agent": "MarketTerminal/2.0 (OpenAI-compatible client)",
    }


def _friendly_http_error(status: int, body: str) -> str:
    detail = ""
    try:
        j = json.loads(body)
        err = j.get("error") if isinstance(j, dict) else None
        if isinstance(err, dict):
            detail = str(err.get("message") or err.get("code") or "")
        elif err:
            detail = str(err)
        elif isinstance(j, dict):
            detail = str(j.get("message") or j.get("msg") or "")
    except ValueError:
        detail = re.sub(r"\s+", " ", body)[:180]
    detail = detail[:240]
    if status == 401:
        return "API Key 无效、已过期或没有该模型权限（401）" + (f"：{detail}" if detail else "")
    if status == 403:
        return "AI 服务拒绝访问（403），请检查账户权限或余额" + (f"：{detail}" if detail else "")
    if status == 404:
        return "接口地址或模型名称不正确（404），请检查 Base URL 与模型名" + (f"：{detail}" if detail else "")
    if status == 429:
        return "AI 请求过于频繁或额度不足（429），请稍后重试" + (f"：{detail}" if detail else "")
    if status == 400:
        return "AI 服务拒绝了请求（400），请检查模型名与参数" + (f"：{detail}" if detail else "")
    if status >= 500:
        return f"AI 服务暂时不可用（{status}）" + (f"：{detail}" if detail else "")
    return f"AI 服务返回错误（{status}）" + (f"：{detail}" if detail else "")


def _payload(settings: dict[str, Any], messages: list[dict[str, str]], *, stream: bool, max_tokens: int | None) -> dict[str, Any]:
    return {
        "model": settings.get("model"),
        "messages": messages,
        "temperature": float(settings.get("temperature") or 0.35),
        "max_tokens": int(max_tokens or settings.get("max_tokens") or 1400),
        "stream": stream,
    }


def _extract_nonstream_content(obj: Any) -> str:
    try:
        choices = obj.get("choices") or []
        if not choices:
            return ""
        msg = choices[0].get("message") or {}
        content = msg.get("content")
        if isinstance(content, list):
            return "".join(
                (p.get("text") or "") if isinstance(p, dict) else str(p) for p in content
            )
        return str(content or "")
    except (AttributeError, TypeError):
        return ""


async def complete_chat(settings: dict[str, Any], messages: list[dict[str, str]], *, max_tokens: int | None = None) -> str:
    url = normalize_chat_url(settings.get("base_url") or "")
    try:
        await _validate_ai_request_target(settings)
    except ValueError as exc:
        raise AIClientError(str(exc)) from None
    timeout = httpx.Timeout(90.0, connect=12.0)
    client = httpx.AsyncClient(timeout=timeout, follow_redirects=False)
    try:
        resp = await client.post(url, headers=_headers(settings), json=_payload(settings, messages, stream=False, max_tokens=max_tokens))
        if 300 <= resp.status_code < 400:
            raise AIClientError("AI 接口返回了重定向，请直接填写最终 Base URL（出于安全考虑不自动跟随）")
        if resp.status_code >= 400:
            raise AIClientError(_friendly_http_error(resp.status_code, resp.text))
        try:
            obj = resp.json()
        except ValueError:
            raise AIClientError("AI 服务返回了非 JSON 响应，请确认接口地址兼容 OpenAI Chat Completions") from None
        if isinstance(obj, dict) and obj.get("error"):
            err = obj["error"]
            raise AIClientError(str(err.get("message") if isinstance(err, dict) else err)[:300])
        content = _extract_nonstream_content(obj)
        if not content.strip():
            raise AIClientError("模型返回了空内容，请检查模型名或服务兼容性")
        return content
    except httpx.TimeoutException:
        raise AIClientError("AI 接口响应超时（90 秒），请检查网络或稍后重试") from None
    except httpx.TransportError as exc:
        raise AIClientError(f"无法连接 AI 接口：{type(exc).__name__}，请检查 Base URL 与网络") from None
    finally:
        await client.aclose()


async def stream_api_chat(
    settings: dict[str, Any], messages: list[dict[str, str]], *, max_tokens: int | None = None
) -> AsyncIterator[str]:
    url = normalize_chat_url(settings.get("base_url") or "")
    try:
        await _validate_ai_request_target(settings)
    except ValueError as exc:
        raise AIClientError(str(exc)) from None
    timeout = httpx.Timeout(120.0, connect=12.0)
    client = httpx.AsyncClient(timeout=timeout, follow_redirects=False)
    try:
        async with client.stream(
            "POST", url, headers=_headers(settings),
            json=_payload(settings, messages, stream=True, max_tokens=max_tokens),
        ) as resp:
            if 300 <= resp.status_code < 400:
                raise AIClientError("AI 接口返回了重定向，请直接填写最终 Base URL（出于安全考虑不自动跟随）")
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", "replace")
                raise AIClientError(_friendly_http_error(resp.status_code, body))
            ctype = (resp.headers.get("content-type") or "").lower()
            if "text/event-stream" not in ctype:
                body = (await resp.aread()).decode("utf-8", "replace")
                try:
                    obj = json.loads(body)
                except ValueError:
                    raise AIClientError("AI 服务返回了无法解析的响应") from None
                if isinstance(obj, dict) and obj.get("error"):
                    err = obj["error"]
                    raise AIClientError(str(err.get("message") if isinstance(err, dict) else err)[:300])
                content = _extract_nonstream_content(obj)
                if content:
                    yield content
                return
            finished = False
            async for raw_line in resp.aiter_lines():
                line = raw_line.strip()
                if not line or line.startswith(":"):
                    continue
                if line.startswith("event:"):
                    continue
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    finished = True
                    break
                try:
                    obj = json.loads(data)
                except ValueError:
                    continue
                if not isinstance(obj, dict):
                    continue
                if obj.get("error"):
                    err = obj["error"]
                    raise AIClientError(str(err.get("message") if isinstance(err, dict) else err)[:300])
                choices = obj.get("choices") or []
                if not choices:
                    continue
                ch = choices[0]
                delta = ch.get("delta") or {}
                content = delta.get("content")
                if content is None and ch.get("message"):
                    content = (ch["message"] or {}).get("content")
                if isinstance(content, list):
                    content = "".join(
                        (part.get("text") or "") if isinstance(part, dict) else str(part) for part in content
                    )
                if content:
                    yield str(content)
            _ = finished
    except httpx.TimeoutException:
        raise AIClientError("AI 流式响应超时，请检查网络或稍后重试") from None
    except httpx.TransportError as exc:
        raise AIClientError(f"无法连接 AI 接口：{type(exc).__name__}") from None
    finally:
        await client.aclose()


def _merge_draft(store: Store, draft: dict[str, Any] | None) -> dict[str, Any]:
    saved = load_ai_settings(store)
    if not draft:
        return saved
    cur = dict(saved)
    previous_base = saved.get("base_url") or DEFAULT_AI_SETTINGS["base_url"]
    for key in ("mode", "base_url", "model", "temperature", "max_tokens"):
        if key in draft and draft[key] not in (None, ""):
            cur[key] = draft[key]
    if draft.get("clear_api_key"):
        cur["api_key"] = ""
    draft_key = str(draft.get("api_key") or "").strip()
    if draft_key:
        cur["api_key"] = draft_key
    elif not same_chat_endpoint(previous_base, cur.get("base_url") or ""):
        # 连接测试同样遵守“换地址不沿用旧 Key”，避免通过草稿地址套取已保存密钥。
        cur["api_key"] = ""
    return cur


async def test_ai_connection(store: Store, draft: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = _merge_draft(store, draft)
    mode, _ = resolve_mode(settings)
    if mode == "local":
        return {
            "ok": True, "mode": "local", "latency_ms": 0, "model": "本地分析引擎",
            "message": "本地规则分析引擎可用；无需联网密钥。配置 API Key 并切换模式后可使用自定义大模型。",
        }
    try:
        validate_ai_base_url(str(settings.get("base_url") or ""))
    except ValueError as exc:
        return {"ok": False, "mode": "api", "latency_ms": 0, "model": settings.get("model") or "",
                "message": str(exc)}
    if not settings.get("api_key"):
        return {"ok": False, "mode": "api", "latency_ms": 0, "model": settings.get("model") or "",
                "message": "请先填写 API Key 再测试连接。"}
    if not settings.get("base_url") or not settings.get("model"):
        return {"ok": False, "mode": "api", "latency_ms": 0, "model": settings.get("model") or "",
                "message": "请填写 Base URL 与模型名称。"}
    t0 = time.perf_counter()
    try:
        sample = await complete_chat(
            settings,
            [
                {"role": "system", "content": "你是连接测试助手，只回复一个词：OK。"},
                {"role": "user", "content": "连接测试"},
            ],
            max_tokens=32,
        )
        latency = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": True, "mode": "api", "latency_ms": latency, "model": settings.get("model"),
            "message": f"连接成功，模型已响应（{latency} ms）。", "sample": sample.strip()[:80],
        }
    except AIClientError as exc:
        return {"ok": False, "mode": "api", "latency_ms": int((time.perf_counter() - t0) * 1000),
                "model": settings.get("model") or "", "message": str(exc)}
