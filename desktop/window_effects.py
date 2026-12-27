"""Windows 顶层窗口的原生外观增强。

QML 负责 22 px 的透明圆角内容面板；DWM 的原生圆角只有约 8 px，会在更圆的
QML 面板上再次裁切，所以这里明确关闭 DWM 圆角，让 22 px 的连续弧线完整显示，
同时保留 Windows 11 的暗色窗框。所有调用都是尽力而为：其他系统或旧版本
Windows 上保持纯 QML 的圆角效果，不影响应用运行。
"""

from __future__ import annotations

import ctypes
import sys
from typing import Any

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DONOTROUND = 1


def _set_attribute(dwmapi: Any, hwnd: Any, attribute: int, value: int) -> bool:
    data = ctypes.c_uint(value)
    result = dwmapi.DwmSetWindowAttribute(
        hwnd,
        ctypes.c_uint(attribute),
        ctypes.byref(data),
        ctypes.sizeof(data),
    )
    return int(result) == 0


def apply_window_polish(window: Any) -> bool:
    """启用深色窗框并关闭系统的小半径裁切；不支持时静默返回 False。"""
    if sys.platform != "win32":
        return False
    try:
        from ctypes import wintypes

        hwnd_value = int(window.winId())
        if not hwnd_value:
            return False
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        dwmapi.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        hwnd = wintypes.HWND(hwnd_value)
        dark = _set_attribute(dwmapi, hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, 1)
        not_rounded = _set_attribute(dwmapi, hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND)
        return bool(dark or not_rounded)
    except Exception:  # noqa: BLE001
        return False


__all__ = ["apply_window_polish"]
