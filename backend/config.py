"""应用配置与全局常量。

所有运行时数据默认写入项目根目录下的 data/ 目录，可用环境变量
MARKET_TERMINAL_DATA_DIR 覆盖。API Key 仅保存在本机 SQLite 中，不会发给桌面端。
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

APP_NAME = "行情研判终端"
APP_NAME_EN = "MARKET TERMINAL"
APP_TAGLINE = "智能行情研判终端"
APP_VERSION = "2.0.0"

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MARKET_TERMINAL_DATA_DIR", str(ROOT_DIR / "data"))).expanduser().resolve()
DB_PATH = DATA_DIR / "market_terminal.db"
QML_DIR = ROOT_DIR / "desktop" / "qml"
LOG_DIR = DATA_DIR / "logs"

BACKEND_HOST = os.environ.get("MARKET_TERMINAL_HOST", "127.0.0.1")
BACKEND_PORT = int(os.environ.get("MARKET_TERMINAL_PORT", "8765"))
API_BASE = f"http://{BACKEND_HOST}:{BACKEND_PORT}"

TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")

INDICES = [
    {"secid": "1.000001", "code": "000001", "name": "上证指数", "short": "SH"},
    {"secid": "0.399001", "code": "399001", "name": "深证成指", "short": "SZ"},
    {"secid": "0.399006", "code": "399006", "name": "创业板指", "short": "CYB"},
    {"secid": "1.000300", "code": "000300", "name": "沪深300", "short": "HS300"},
]

DEFAULT_WATCHLIST = [
    {"code": "600519", "name": "贵州茅台", "secid": "1.600519"},
    {"code": "300750", "name": "宁德时代", "secid": "0.300750"},
    {"code": "688981", "name": "中芯国际", "secid": "1.688981"},
    {"code": "601318", "name": "中国平安", "secid": "1.601318"},
    {"code": "002594", "name": "比亚迪", "secid": "0.002594"},
    {"code": "000858", "name": "五粮液", "secid": "0.000858"},
]

DEFAULT_AI_SETTINGS = {
    "mode": "auto",  # auto: 有 key 用远程 API，否则本地分析引擎；api：强制远程；local：仅本地
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-chat",
    "temperature": 0.35,
    "max_tokens": 1400,
    "api_key": "",
}

DEFAULT_GENERAL_SETTINGS = {
    "auto_refresh_minutes": 30,
    "news_days": 30,
    "max_articles": 220,
}

NEWS_WINDOW_DAYS = 30

AI_PRESETS = [
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "note": "深度求索 · 中文投研表现稳定",
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "note": "OpenAI 及兼容代理",
    },
    {
        "id": "siliconflow",
        "name": "硅基流动",
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "deepseek-ai/DeepSeek-V3.2",
        "note": "SiliconFlow 托管模型",
    },
    {
        "id": "moonshot",
        "name": "Moonshot",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "kimi-k2-0711-preview",
        "note": "Kimi / 月之暗面",
    },
    {
        "id": "qwen",
        "name": "阿里云百炼",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "note": "通义千问 OpenAI 兼容模式",
    },
    {
        "id": "ollama",
        "name": "本地 Ollama",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
        "note": "完全离线的本地模型（需已拉取模型）",
    },
]


def now_bj() -> datetime:
    return datetime.now(TZ)


def iso_now() -> str:
    return now_bj().isoformat(timespec="seconds")


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
