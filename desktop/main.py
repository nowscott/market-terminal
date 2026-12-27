"""行情研判终端桌面端入口（PySide6 + QML 原生渲染，不使用 WebView / HTML）。"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

# Qt Quick 默认使用 LCD 子像素抗锯齿，会在白色文字边缘出现蓝橙彩边。
# 在创建场景图前强制灰阶抗锯齿，保证整套界面的黑白灰是真正的无色偏。
os.environ.setdefault("QSG_DISTANCEFIELD_ANTIALIASING", "gray")

from PySide6.QtCore import QCoreApplication, QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle

from .bridge import Bridge
from .window_effects import apply_window_polish

ROOT = Path(__file__).resolve().parent.parent
QML_DIR = ROOT / "desktop" / "qml"
ASSETS_DIR = ROOT / "desktop" / "assets"


def configure_logging() -> None:
    log_dir = ROOT / "data" / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        handlers.append(logging.FileHandler(log_dir / "desktop.log", encoding="utf-8"))
    except OSError:
        pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def create_application(argv: list[str], *, api_base: str, width: int | None, height: int | None):
    """创建应用与引擎，供正式入口与离线界面冒烟脚本复用。"""
    if QCoreApplication.instance() is None:
        app = QGuiApplication(argv)
    else:
        app = QGuiApplication.instance()
    app.setApplicationName("行情研判终端")
    app.setApplicationDisplayName("行情研判终端")
    app.setOrganizationName("MarketTerminal")
    # 统一使用可定制的 Basic 风格，避免 Windows 原生控件样式忽略自定义背景与颜色
    QQuickStyle.setStyle("Basic")
    icon_path = ASSETS_DIR / "icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    engine = QQmlApplicationEngine()
    bridge = Bridge(api_base=api_base)
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.addImportPath(str(QML_DIR))
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    roots = engine.rootObjects()
    if not roots:
        raise RuntimeError("QML 根对象加载失败，请检查终端中的 QML 错误日志")
    window = roots[0]
    if not isinstance(window, QQuickWindow):
        raise RuntimeError("Main.qml 根对象不是 Window")
    if icon_path.exists():
        try:
            window.setIcon(app.windowIcon())
        except Exception:  # noqa: BLE001
            pass
    if width and height:
        window.resize(int(width), int(height))
    else:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = max(1240, min(1480, avail.width() - 24))
            h = max(780, min(940, avail.height() - 24))
            window.resize(w, h)
    # Windows：启用深色原生窗框并关闭系统小圆角裁切，让 QML 的 22 px 圆角完整显示。
    apply_window_polish(window)
    app.aboutToQuit.connect(bridge.shutdown)
    return app, engine, bridge, window


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="行情研判终端（桌面端）")
    parser.add_argument("--api-base", default=os.environ.get("MARKET_TERMINAL_API_BASE", "http://127.0.0.1:8765"))
    parser.add_argument("--width", type=int, default=None, help="窗口宽度（像素）")
    parser.add_argument("--height", type=int, default=None, help="窗口高度（像素）")
    args = parser.parse_args(argv)
    configure_logging()
    log = logging.getLogger("market_terminal.desktop")
    log.info("启动桌面端，后端地址 %s", args.api_base)
    try:
        app, engine, bridge, window = create_application(
            sys.argv[:1], api_base=args.api_base, width=args.width, height=args.height
        )
    except Exception:  # noqa: BLE001
        log.exception("桌面端初始化失败")
        return 1
    QTimer.singleShot(0, bridge.boot)
    ret = app.exec()
    log.info("桌面端已退出，返回码 %s", ret)
    return int(ret)


if __name__ == "__main__":
    raise SystemExit(main())
