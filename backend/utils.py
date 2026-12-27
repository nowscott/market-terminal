"""展示与文本构建用的轻量格式化工具。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .config import TZ


def fmt_num(v: Any, digits: int = 2, placeholder: str = "—") -> str:
    try:
        f = float(v)
        return f"{f:,.{digits}f}"
    except (TypeError, ValueError):
        return placeholder


def fmt_pct(v: Any, digits: int = 2, signed: bool = True) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    sign = "+" if signed and f > 0 else ""
    return f"{sign}{f:.{digits}f}%"


def fmt_amount(v: Any) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    a = abs(f)
    if a >= 1e12:
        return f"{f / 1e12:.2f} 万亿"
    if a >= 1e8:
        return f"{f / 1e8:.2f} 亿"
    if a >= 1e4:
        return f"{f / 1e4:.1f} 万"
    return f"{f:.0f}"


def fmt_big(v: Any, digits: int = 1) -> str:
    """用于市值、成交额等以「亿」为单位的数字。"""
    try:
        return f"{float(v) / 1e8:,.{digits}f} 亿"
    except (TypeError, ValueError):
        return "—"


def short_time(iso: Any) -> str:
    if not iso:
        return ""
    s = str(iso)
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        return dt.astimezone(TZ).strftime("%m-%d %H:%M")
    except ValueError:
        return s[:16]


def clean_ticker_name(name: str) -> str:
    """去掉东财行业名称中的层级后缀，例如 银行Ⅱ → 银行。"""
    n = (name or "").strip()
    while n and n[-1] in "ⅠⅡⅢⅣ":
        n = n[:-1]
    return n or (name or "").strip()
