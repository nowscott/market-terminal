"""本地 API 请求边界：可信 Host、同源 Origin 与每次启动的随机令牌。"""

from __future__ import annotations

import hmac
import os
from typing import Any
from urllib.parse import urlsplit

from starlette.datastructures import Headers, parse_host_header
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

API_TOKEN_ENV = "MARKET_TERMINAL_API_TOKEN"
API_TOKEN_HEADER = "x-market-terminal-token"
ALLOWED_HOSTS_ENV = "MARKET_TERMINAL_ALLOWED_HOSTS"
MIN_API_TOKEN_LENGTH = 32

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "[::1]"}


def validate_api_token(token: str) -> str:
    value = str(token or "").strip()
    if len(value) < MIN_API_TOKEN_LENGTH:
        raise ValueError(f"本地 API 令牌缺失或长度不足 {MIN_API_TOKEN_LENGTH} 个字符")
    return value


def get_api_token() -> str:
    """从环境变量读取本地 API 令牌；缺失时让后端启动失败，而不是放开接口。"""
    try:
        return validate_api_token(os.environ.get(API_TOKEN_ENV, ""))
    except ValueError as exc:
        raise RuntimeError(
            f"{exc}。请通过 run.bat / run.ps1 / launcher.py 启动，"
            f"或在后端和桌面端设置相同的 {API_TOKEN_ENV}。"
        ) from None


def _normalize_allowed_host(value: str) -> str | None:
    value = (value or "").strip().lower()
    if not value or "*" in value:
        return None
    if ":" in value and not value.startswith("["):
        value = f"[{value}]"
    parsed = parse_host_header(value)
    return parsed.host.lower() if parsed is not None else None


def api_allowed_hosts() -> list[str]:
    """仅信任回环地址、实际指定的监听主机及显式配置的额外主机。"""
    hosts = set(_LOOPBACK_HOSTS)
    bind_host = (os.environ.get("MARKET_TERMINAL_HOST") or "127.0.0.1").strip().lower()
    if bind_host and bind_host not in {"0.0.0.0", "::", "[::]"}:
        normalized = _normalize_allowed_host(bind_host)
        if normalized:
            hosts.add(normalized)
    for item in os.environ.get(ALLOWED_HOSTS_ENV, "").split(","):
        normalized = _normalize_allowed_host(item)
        if normalized:
            hosts.add(normalized)
    return sorted(hosts)


def _origin_matches_host(origin: str, host_header: str | None, scheme: str) -> bool:
    """校验浏览器 Origin 是否与当前请求的 Host 完全同源；非浏览器请求没有 Origin。"""
    try:
        parsed = urlsplit(origin)
        parsed_host = parse_host_header(host_header)
        origin_port = parsed.port
        origin_host = (parsed.hostname or "").lower()
    except ValueError:
        return False
    if parsed_host is None or parsed.scheme.lower() != scheme:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        return False
    expected_host = parsed_host.host.lower()
    if expected_host.startswith("[") and expected_host.endswith("]"):
        expected_host = expected_host[1:-1]
    if origin_host != expected_host:
        return False
    default_port = 443 if scheme == "https" else 80
    expected_port = int(parsed_host.port) if parsed_host.port else default_port
    if origin_port is None:
        origin_port = default_port
    return origin_port == expected_port


class LocalApiGuardMiddleware:
    """拒绝跨源 Origin，并为 /api/* 强制校验随机令牌。"""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin and not _origin_matches_host(
            origin, headers.get("host"), str(scope.get("scheme") or "http").lower()
        ):
            await JSONResponse(
                status_code=403, content={"detail": "拒绝跨源访问本地 API"}
            )(scope, receive, send)
            return
        path = str(scope.get("path") or "")
        if path == "/api" or path.startswith("/api/"):
            try:
                expected = get_api_token()
            except RuntimeError:
                await JSONResponse(
                    status_code=503, content={"detail": "本地 API 令牌未正确配置"}
                )(scope, receive, send)
                return
            supplied = headers.get(API_TOKEN_HEADER, "")
            if not supplied or not hmac.compare_digest(
                supplied.encode("utf-8"), expected.encode("utf-8")
            ):
                await JSONResponse(
                    status_code=401,
                    content={"detail": "本地 API 认证失败，请通过 run.bat / run.ps1 启动应用"},
                    headers={"Cache-Control": "no-store"},
                )(scope, receive, send)
                return
        await self.app(scope, receive, send)


def install_local_security(app: Any) -> None:
    """安装可信 Host 与本地 API 守卫；TrustedHost 放在最外层。"""
    app.add_middleware(LocalApiGuardMiddleware)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=api_allowed_hosts(),
        www_redirect=False,
    )
