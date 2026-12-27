"""离线界面冒烟：连接真实后端，等待数据就绪后截取各页面。

用法：
  .venv\\Scripts\\python.exe tools\\ui_smoke.py --out tools\\out --pages dashboard market news ai settings
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath

from desktop.main import configure_logging, create_application


def pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def wait_until(app, predicate, timeout: float = 45.0, label: str = "condition") -> bool:
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.04)
    print(f"[warn] timeout waiting for {label}")
    return False


def rounded_capture(image: QImage, radius: float) -> QImage:
    """为文档截图补上真实顶层窗口的透明圆角（grabWindow 会抓取矩形渲染面）。"""
    if radius <= 0 or image.isNull():
        return image
    source = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    source.setDevicePixelRatio(1.0)
    result = QImage(source.size(), QImage.Format.Format_ARGB32_Premultiplied)
    result.setDevicePixelRatio(1.0)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, result.width(), result.height()), radius, radius)
    painter.setClipPath(path)
    painter.drawImage(0, 0, source)
    painter.end()
    return result


def capture(window, app, path: Path) -> bool:
    app.processEvents()
    time.sleep(0.25)
    app.processEvents()
    img = window.grabWindow()
    if img is None or img.isNull():
        print(f"[error] grabWindow returned null for {path}")
        return False
    if not bool(window.property("maximized")):
        img = rounded_capture(img, 22.0 * img.width() / max(1, window.width()))
    path.parent.mkdir(parents=True, exist_ok=True)
    ok = img.save(str(path))
    print(f"[shot] {path.name}: {img.width()}x{img.height()} saved={ok}")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-base", default="http://127.0.0.1:8765")
    parser.add_argument("--width", type=int, default=1480)
    parser.add_argument("--height", type=int, default=940)
    parser.add_argument("--out", default=str(ROOT / "tools" / "out"))
    parser.add_argument("--pages", nargs="*", default=["dashboard", "market", "news", "ai", "settings"])
    parser.add_argument("--keep-open", action="store_true")
    parser.add_argument("--ask", default="")
    args = parser.parse_args()
    configure_logging()
    app, engine, bridge, window = create_application(
        sys.argv[:1], api_base=args.api_base, width=args.width, height=args.height
    )
    window.resize(args.width, args.height)
    window.show()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    bridge.boot()
    wait_until(app, lambda: bridge.backendOnline, 20, "backend online")
    wait_until(app, lambda: bool(bridge.dashboard) and not bridge.dashboardLoading, 45, "dashboard")
    wait_until(app, lambda: bool(bridge.detail) and not bridge.detailLoading, 45, "default target")
    wait_until(app, lambda: bool(bridge.newsCenter) and not bridge.newsLoading, 45, "market news")
    wait_until(app, lambda: bool(bridge.aiContext) and not bridge.aiContextLoading, 35, "ai context")
    pump(app, 1.2)
    # Windows 会把超出工作区的首次 show() 尺寸夹紧；截图模式下在 show 后再次设置设计尺寸
    window.resize(args.width, args.height)
    pump(app, 0.8)
    print("[window]", {"width": window.width(), "height": window.height(), "dpr": window.devicePixelRatio()})

    if "dashboard" in args.pages:
        window.setProperty("currentPage", "dashboard")
        pump(app, 1.0)
        capture(window, app, out / "01-dashboard.png")
    if "market" in args.pages:
        window.setProperty("currentPage", "market")
        pump(app, 1.0)
        capture(window, app, out / "02-market.png")
    if "news" in args.pages:
        window.setProperty("currentPage", "news")
        wait_until(app, lambda: bool(bridge.newsCenter) and not bridge.newsLoading, 30, "news center")
        pump(app, 1.0)
        capture(window, app, out / "03-news.png")
    if "ai" in args.pages:
        window.setProperty("currentPage", "ai")
        wait_until(app, lambda: bool(bridge.aiContext) and not bridge.aiContextLoading, 30, "ai context stock")
        pump(app, 1.0)
        capture(window, app, out / "04-ai-empty.png")
        if args.ask:
            bridge.sendMessage(args.ask)
            wait_until(app, lambda: not bridge.chatStreaming and len(bridge.chatMessages) >= 2, 60, "local chat answer")
            pump(app, 1.0)
            capture(window, app, out / "05-ai-answer.png")
    if "settings" in args.pages:
        window.setProperty("currentPage", "settings")
        pump(app, 1.0)
        capture(window, app, out / "06-settings.png")

    print("[state]", {
        "online": bridge.backendOnline,
        "dashboard": bool(bridge.dashboard),
        "detail": bool(bridge.detail),
        "news": (bridge.newsCenter or {}).get("stats", {}).get("total"),
        "ai_scope": bridge.aiScope,
        "messages": len(bridge.chatMessages),
        "chat_mode": bridge.chatMode,
    })
    if args.keep_open:
        end = time.time() + 30
        while time.time() < end:
            app.processEvents()
            time.sleep(0.04)
    bridge.shutdown()
    window.close()
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
