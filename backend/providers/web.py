"""网页正文抽取：只抓取公开文章页，提取正文用于更深入的 AI 分析。"""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

from .http import get_text

SELECTORS = [
    "#ContentBody",
    "#artibody",
    ".article-content",
    ".article_body",
    ".article",
    "article",
    "#content",
    ".content",
]


async def extract_article(url: str) -> dict[str, Any]:
    if not url.startswith("http"):
        raise ValueError("无效链接")
    page = await get_text(url, timeout=14.0, retries=1)
    soup = BeautifulSoup(page, "lxml")
    for tag in soup(["script", "style", "noscript", "iframe", "aside", "nav", "footer"]):
        tag.decompose()
    best_text = ""
    for sel in SELECTORS:
        nodes = soup.select(sel)
        if not nodes:
            continue
        paras: list[str] = []
        for p in nodes[0].find_all(["p", "div"], recursive=True):
            if p.name == "div" and p.find("p"):
                continue
            txt = re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
            if len(txt) >= 12 and txt not in paras:
                paras.append(txt)
        candidate = "\n".join(paras)
        if len(candidate) > len(best_text):
            best_text = candidate
        if len(best_text) > 300:
            break
    if len(best_text) < 80:
        paras: list[str] = []
        for p in soup.find_all("p"):
            txt = re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
            if len(txt) >= 20 and txt not in paras:
                paras.append(txt)
        best_text = "\n".join(paras)
    best_text = re.sub(r"\n{3,}", "\n\n", best_text).strip()
    # 去掉常见的站点尾注
    for junk in ("海量资讯、精准解读，尽在新浪财经APP", "新浪财经公众号", "扫描二维码"):
        if junk in best_text:
            best_text = best_text.split(junk)[0].strip()
    return {"text": best_text[:5000], "chars": len(best_text), "url": url}
