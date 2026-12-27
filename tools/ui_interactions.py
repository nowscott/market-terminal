"""交互级 UI 冒烟：搜索、行业详情、标的资讯范围、设置测试与紧凑窗口。

运行前请先确保后端已经通过 launcher / backend.main 运行。
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QObject

from desktop.main import configure_logging, create_application
from tools.ui_smoke import capture, pump, wait_until


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-base", default="http://127.0.0.1:8765")
    parser.add_argument("--out", default=str(ROOT / "tools" / "out"))
    args = parser.parse_args()
    configure_logging()
    app, engine, bridge, window = create_application(
        sys.argv[:1], api_base=args.api_base, width=1480, height=940
    )
    window.show()
    window.resize(1480, 940)
    pump(app, 0.3)
    window.resize(1480, 940)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    bridge.boot()
    assert wait_until(app, lambda: bridge.backendOnline, 25, "backend online"), "backend offline"
    assert wait_until(app, lambda: bool(bridge.dashboard) and not bridge.dashboardLoading, 50, "dashboard")
    assert wait_until(app, lambda: bool(bridge.detail) and not bridge.detailLoading, 50, "default target")
    assert wait_until(app, lambda: bool(bridge.newsCenter) and not bridge.newsLoading, 50, "market news")
    assert wait_until(app, lambda: bool(bridge.aiContext) and not bridge.aiContextLoading, 40, "ai context")
    pump(app, 1.0)

    # 1) 全局搜索
    window.setProperty("currentPage", "dashboard")
    search_input = window.findChild(QObject, "globalSearchInput")
    print("[check] searchInput found:", search_input is not None)
    if search_input is not None:
        search_input.setProperty("text", "银行")
    window.setProperty("searchOpen", True)
    bridge.search("银行")
    ok = wait_until(app, lambda: not bridge.searchLoading and bool(bridge.searchResults.get("query")), 25, "search result")
    print("[check] search:", ok, [(s["name"], s["code"]) for s in bridge.searchResults.get("stocks", [])[:3]],
          [(s["name"], s["code"]) for s in bridge.searchResults.get("industries", [])[:3]])
    pump(app, 0.8)
    capture(window, app, out / "07-search.png")
    window.setProperty("searchOpen", False)
    if search_input is not None:
        search_input.setProperty("text", "")

    # 2) 行业详情（当前备用源下的行业，验证合成口径提示与成分股）
    sectors = list(bridge.dashboard.get("sectors") or [])
    if sectors:
        sec = sectors[0]
        bridge.openTarget("industry", sec["code"], sec.get("secid") or "", sec["name"])
        window.setProperty("currentPage", "market")
        ok = wait_until(app, lambda: bool(bridge.detail.get("target")) and bridge.detail.get("target", {}).get("kind") == "industry"
                        and not bridge.detailLoading, 60, "industry detail")
        print("[check] industry:", ok, bridge.detail.get("target"), "synthetic=", bridge.detail.get("kline", {}).get("synthetic"),
              "components=", len(bridge.detail.get("components") or []), "news=", bridge.detail.get("news_stats", {}).get("total"))
        # 改变窗口高度以查看完整滚动内容（仅用于视觉回归）
        pump(app, 0.4)
        window.resize(1480, 1260)
        pump(app, 0.8)
        print("[window] tall:", window.width(), window.height())
        capture(window, app, out / "08-industry-full.png")
        window.resize(1480, 940)
        pump(app, 0.6)
    else:
        print("[warn] no sectors in dashboard")

    # 3) 目标范围情报中心
    bridge.loadNewsScope("target")
    window.setProperty("currentPage", "news")
    ok = wait_until(app, lambda: not bridge.newsLoading and bool(bridge.newsCenter.get("target")) and bridge.newsCenter.get("target", {}).get("kind") == "industry", 70, "industry news")
    print("[check] industry news:", ok, (bridge.newsCenter.get("target") or {}).get("name"), bridge.newsCenter.get("stats", {}).get("total"))
    pump(app, 0.8)
    capture(window, app, out / "09-news-target.png")

    # 4) 设置页：本地测试连接结果
    window.setProperty("currentPage", "settings")
    bridge.testAiSettings({"mode": "local"})
    ok = wait_until(app, lambda: not bridge.aiTesting and bool(bridge.aiTestResult.get("message")), 20, "local ai test")
    print("[check] local AI test:", ok, bridge.aiTestResult)
    pump(app, 0.8)
    capture(window, app, out / "10-settings-test.png")

    # 5) 紧凑窗口回归（实际 1536x864 / 125% 缩放的默认窗口大小）
    bridge.openTarget("stock", "600519", "1.600519", "贵州茅台")
    window.setProperty("currentPage", "dashboard")
    wait_until(app, lambda: bool(bridge.detail.get("target")) and bridge.detail.get("target", {}).get("kind") == "stock" and not bridge.detailLoading, 60, "back to stock")
    wait_until(app, lambda: bool(bridge.aiContext) and not bridge.aiContextLoading, 30, "context stock")
    pump(app, 0.6)
    window.resize(1240, 780)
    pump(app, 1.0)
    print("[window] compact:", window.width(), window.height(), window.devicePixelRatio())
    capture(window, app, out / "11-compact-dashboard.png")

    print("[done] interactions UI smoke finished")
    bridge.shutdown()
    window.close()
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
