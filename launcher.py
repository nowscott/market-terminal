"""一键启动器：按需启动本地 FastAPI 后端，等待就绪后启动桌面窗口。

关闭桌面窗口后，由本启动器拉起的后端进程会随之退出；如果检测到已有
本应用后端在运行，则直接复用，不重复启动也不在退出时关闭它。
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LOG_DIR = DATA_DIR / "logs"


def log_tail(path: Path, lines: int = 18) -> str:
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(content[-lines:])
    except OSError:
        return ""


def our_health(api_base: str) -> dict | None:
    try:
        r = httpx.get(api_base.rstrip("/") + "/api/health", timeout=1.4)
        if r.status_code == 200:
            data = r.json()
            if data.get("ok") and data.get("app") == "行情研判终端":
                return data
    except Exception:  # noqa: BLE001
        pass
    return None


def port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.8):
            return True
    except OSError:
        return False


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    api_base = os.environ.get("MARKET_TERMINAL_API_BASE", "http://127.0.0.1:8765").rstrip("/")
    host = api_base.split("//", 1)[-1].split(":", 1)[0] or "127.0.0.1"
    try:
        port = int(api_base.rsplit(":", 1)[1].split("/", 1)[0])
    except (IndexError, ValueError):
        port = 8765

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    backend_log = LOG_DIR / "backend.out.log"
    backend_proc: subprocess.Popen | None = None
    log_file = None

    if our_health(api_base) is None:
        if port_open(host, port):
            print(f"[行情研判终端] 端口 {port} 已被其他程序占用，而它并不是本应用后端。")
            print("请关闭占用该端口的程序，或设置环境变量 MARKET_TERMINAL_API_BASE 使用其他端口。")
            return 1
        print("[行情研判终端] 正在启动本地数据服务…（首次启动会预热行情与近 30 日资讯）")
        env = dict(os.environ)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("MARKET_TERMINAL_HOST", host)
        env.setdefault("MARKET_TERMINAL_PORT", str(port))
        log_file = open(backend_log, "ab", buffering=0)
        backend_proc = subprocess.Popen(
            [sys.executable, "-m", "backend.main"],
            cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL,
            stdout=log_file, stderr=subprocess.STDOUT,
        )
        deadline = time.time() + 75.0
        ready = False
        while time.time() < deadline:
            if backend_proc.poll() is not None:
                break
            if our_health(api_base) is not None:
                ready = True
                break
            time.sleep(0.35)
        if not ready:
            print("[行情研判终端] 后端未能在预期时间内就绪。后端日志尾部：")
            print(log_tail(backend_log))
            if backend_proc.poll() is None:
                backend_proc.terminate()
            return 1
    else:
        print("[行情研判终端] 检测到已运行的本应用后端，复用现有服务。")

    code = 1
    try:
        print("[行情研判终端] 正在打开桌面窗口…")
        cmd = [sys.executable, "-m", "desktop.main", *argv]
        desktop = subprocess.Popen(cmd, cwd=str(ROOT), stdin=None)
        code = desktop.wait()
    except KeyboardInterrupt:
        print("\n[行情研判终端] 收到中断，正在退出…")
        code = 130
    finally:
        if backend_proc is not None and backend_proc.poll() is None:
            backend_proc.terminate()
            try:
                backend_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                backend_proc.kill()
        if log_file is not None:
            try:
                log_file.close()
            except OSError:
                pass
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
