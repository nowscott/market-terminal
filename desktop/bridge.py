"""QML 与本地 FastAPI 后端之间的桥接层。

所有网络请求在 QThreadPool 的 worker 线程执行；结果通过排队信号回到主线程，
再以属性变更通知 QML。这样界面始终流畅，流式对话也不会卡住渲染。
"""

from __future__ import annotations

import copy
import json
import logging
import os
import time
import uuid
from datetime import datetime
from typing import Any, Callable

import httpx
from PySide6.QtCore import (
    Property, QObject, QRunnable, Qt, QThreadPool, QUrl, Signal, Slot,
)
from PySide6.QtGui import QDesktopServices

from backend.security import API_TOKEN_ENV, API_TOKEN_HEADER

log = logging.getLogger("market_terminal.desktop")


class ApiError(RuntimeError):
    pass


def _friendly(exc: Exception) -> str:
    if isinstance(exc, ApiError):
        return str(exc)
    if isinstance(exc, httpx.ConnectError):
        return "无法连接本地后端服务，请通过 run.bat / run.ps1 启动完整应用，或确认 8765 端口未被占用。"
    if isinstance(exc, httpx.TimeoutException):
        return "请求超时，数据源响应较慢，请稍后重试。"
    if isinstance(exc, httpx.HTTPError):
        return f"网络请求失败：{type(exc).__name__}"
    return f"{type(exc).__name__}: {exc}"


class ApiClient:
    def __init__(self, base_url: str, token: str | None = None):
        self.base_url = base_url.rstrip("/")
        raw_token = os.environ.get(API_TOKEN_ENV, "") if token is None else token
        self._token = str(raw_token or "").strip()

    def _url(self, path: str) -> str:
        return self.base_url + path

    def _headers(self) -> dict[str, str]:
        return {API_TOKEN_HEADER: self._token} if self._token else {}

    @staticmethod
    def _error_from_response(resp: httpx.Response) -> ApiError:
        msg = ""
        try:
            obj = resp.json()
            detail = obj.get("detail") if isinstance(obj, dict) else None
            if isinstance(detail, list):
                msg = "；".join(str(x.get("msg") or x) if isinstance(x, dict) else str(x) for x in detail)
            elif detail:
                msg = str(detail)
            elif isinstance(obj, dict):
                msg = str(obj.get("message") or obj.get("error") or "")
        except ValueError:
            msg = resp.text.strip()[:300]
        if not msg:
            msg = f"HTTP {resp.status_code}"
        return ApiError(msg[:500])

    def request(
        self, method: str, path: str, *, params: dict[str, Any] | None = None,
        json_body: Any | None = None, timeout: float = 60.0,
    ) -> Any:
        try:
            with httpx.Client(timeout=httpx.Timeout(timeout, connect=8.0)) as client:
                resp = client.request(
                    method, self._url(path), params=params, json=json_body, headers=self._headers()
                )
                if resp.status_code >= 400:
                    raise self._error_from_response(resp)
                return resp.json()
        except ApiError:
            raise
        except httpx.TimeoutException:
            raise ApiError("请求超时，数据源响应较慢，请稍后重试。") from None
        except httpx.TransportError as exc:
            raise ApiError(f"无法连接本地后端服务（{type(exc).__name__}）。请使用 run.bat 启动完整应用。") from None

    def stream_chat(self, payload: dict[str, Any], on_event: Callable[[dict[str, Any]], None]) -> None:
        timeout = httpx.Timeout(connect=10.0, read=200.0, write=30.0, pool=10.0)
        try:
            with httpx.Client(timeout=timeout) as client:
                with client.stream(
                    "POST", self._url("/api/chat/stream"), json=payload, headers=self._headers()
                ) as resp:
                    if resp.status_code >= 400:
                        resp.read()
                        raise self._error_from_response(resp)
                    data_lines: list[str] = []

                    def dispatch() -> bool:
                        if not data_lines:
                            return False
                        raw = "\n".join(data_lines)
                        data_lines.clear()
                        try:
                            ev = json.loads(raw)
                        except ValueError:
                            return False
                        if isinstance(ev, dict):
                            on_event(ev)
                            return ev.get("type") == "error"
                        return False

                    stop = False
                    for line in resp.iter_lines():
                        if line == "":
                            if dispatch():
                                stop = True
                                break
                            continue
                        if line.startswith("data:"):
                            data_lines.append(line[5:].lstrip())
                    if not stop:
                        dispatch()
        except ApiError:
            raise
        except httpx.TimeoutException:
            raise ApiError("对话响应超时，请稍后重试。") from None
        except httpx.TransportError as exc:
            raise ApiError(f"对话连接中断（{type(exc).__name__}）") from None


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _infer_secid(code: str) -> str:
    c = str(code or "")
    if c.startswith(("6", "9", "5")):
        return f"1.{c}"
    return f"0.{c}"


def _norm_scope(scope: Any) -> dict[str, Any]:
    if isinstance(scope, dict):
        kind = scope.get("kind") or "market"
        code = str(scope.get("code") or "")
        if kind in ("stock", "industry") and code:
            secid = scope.get("secid") or (_infer_secid(code) if kind == "stock" else None)
            return {
                "kind": kind, "code": code,
                "secid": secid,
                "name": str(scope.get("name") or code),
            }
    return {"kind": "market", "code": "market", "secid": None, "name": "全市场"}


class _Task(QRunnable):
    def __init__(self, bridge: "Bridge", task_id: int, fn: Callable[[], Any]):
        super().__init__()
        self.setAutoDelete(True)
        self._bridge = bridge
        self._task_id = task_id
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn()
        except Exception as exc:  # noqa: BLE001
            try:
                self._bridge.taskFailed.emit(self._task_id, _friendly(exc))
            except RuntimeError:
                pass
        else:
            try:
                self._bridge.taskDone.emit(self._task_id, result)
            except RuntimeError:
                pass


class Bridge(QObject):
    # ---- generic task plumbing ----
    taskDone = Signal(int, object)
    taskFailed = Signal(int, str)
    chatEvent = Signal(int, object)
    toastRequested = Signal(str)

    # ---- property change notifications ----
    dashboardChanged = Signal()
    dashboardLoadingChanged = Signal()
    dashboardErrorChanged = Signal()
    detailChanged = Signal()
    detailLoadingChanged = Signal()
    detailErrorChanged = Signal()
    currentTargetChanged = Signal()
    searchResultsChanged = Signal()
    searchLoadingChanged = Signal()
    newsCenterChanged = Signal()
    newsLoadingChanged = Signal()
    newsErrorChanged = Signal()
    newsScopeChanged = Signal()
    conversationsChanged = Signal()
    activeConversationIdChanged = Signal()
    chatMessagesChanged = Signal()
    chatStreamingChanged = Signal()
    chatDraftChanged = Signal()
    chatStatusChanged = Signal()
    chatModeChanged = Signal()
    chatModelChanged = Signal()
    chatWarningChanged = Signal()
    aiScopeChanged = Signal()
    aiContextChanged = Signal()
    aiContextLoadingChanged = Signal()
    settingsChanged = Signal()
    settingsSavingChanged = Signal()
    aiTestingChanged = Signal()
    aiTestResultChanged = Signal()
    backendOnlineChanged = Signal()
    bootingChanged = Signal()
    bootErrorChanged = Signal()
    refreshingChanged = Signal()

    def __init__(self, api_base: str = "http://127.0.0.1:8765", parent: QObject | None = None):
        super().__init__(parent)
        self.api = ApiClient(api_base)
        self._pool = QThreadPool.globalInstance()
        self._tasks: dict[int, dict[str, Any]] = {}
        self._next_tid = 1
        self._alive = True

        self._dashboard: dict[str, Any] = {}
        self._dashboard_loading = False
        self._dashboard_error = ""
        self._detail: dict[str, Any] = {}
        self._detail_loading = False
        self._detail_error = ""
        self._current_target: dict[str, Any] = {}
        self._search_results: dict[str, Any] = {"query": "", "stocks": [], "industries": []}
        self._search_loading = False
        self._search_token = 0
        self._news_center: dict[str, Any] = {}
        self._news_loading = False
        self._news_error = ""
        self._news_scope = "market"
        self._news_token = 0
        self._conversations: list[dict[str, Any]] = []
        self._active_conversation_id = ""
        self._chat_messages: list[dict[str, Any]] = []
        self._chat_streaming = False
        self._chat_draft = ""
        self._chat_status = ""
        self._chat_mode = ""
        self._chat_model = ""
        self._chat_warning = ""
        self._chat_tid = -1
        self._ai_scope: dict[str, Any] = _norm_scope(None)
        self._ai_context: dict[str, Any] = {}
        self._ai_context_loading = False
        self._ai_context_token = 0
        self._settings: dict[str, Any] = {}
        self._settings_saving = False
        self._ai_testing = False
        self._ai_test_result: dict[str, Any] = {}
        self._meta: dict[str, Any] = {}
        self._backend_online = False
        self._booting = False
        self._boot_error = ""
        self._refreshing = False

        self.taskDone.connect(self._on_task_done, Qt.ConnectionType.QueuedConnection)
        self.taskFailed.connect(self._on_task_failed, Qt.ConnectionType.QueuedConnection)
        self.chatEvent.connect(self._on_chat_event, Qt.ConnectionType.QueuedConnection)

    # ================================================================== properties
    @Property("QVariant", notify=dashboardChanged)
    def dashboard(self): return self._dashboard

    @Property("QVariant", notify=dashboardLoadingChanged)
    def dashboardLoading(self): return self._dashboard_loading

    @Property("QVariant", notify=dashboardErrorChanged)
    def dashboardError(self): return self._dashboard_error

    @Property("QVariant", notify=detailChanged)
    def detail(self): return self._detail

    @Property("QVariant", notify=detailLoadingChanged)
    def detailLoading(self): return self._detail_loading

    @Property("QVariant", notify=detailErrorChanged)
    def detailError(self): return self._detail_error

    @Property("QVariant", notify=currentTargetChanged)
    def currentTarget(self): return self._current_target

    @Property("QVariant", notify=searchResultsChanged)
    def searchResults(self): return self._search_results

    @Property("QVariant", notify=searchLoadingChanged)
    def searchLoading(self): return self._search_loading

    @Property("QVariant", notify=newsCenterChanged)
    def newsCenter(self): return self._news_center

    @Property("QVariant", notify=newsLoadingChanged)
    def newsLoading(self): return self._news_loading

    @Property("QVariant", notify=newsErrorChanged)
    def newsError(self): return self._news_error

    @Property("QVariant", notify=newsScopeChanged)
    def newsScope(self): return self._news_scope

    @Property("QVariant", notify=conversationsChanged)
    def conversations(self): return self._conversations

    @Property("QVariant", notify=activeConversationIdChanged)
    def activeConversationId(self): return self._active_conversation_id

    @Property("QVariant", notify=chatMessagesChanged)
    def chatMessages(self): return self._chat_messages

    @Property("QVariant", notify=chatStreamingChanged)
    def chatStreaming(self): return self._chat_streaming

    @Property("QVariant", notify=chatDraftChanged)
    def chatDraft(self): return self._chat_draft

    @Property("QVariant", notify=chatStatusChanged)
    def chatStatus(self): return self._chat_status

    @Property("QVariant", notify=chatModeChanged)
    def chatMode(self): return self._chat_mode

    @Property("QVariant", notify=chatModelChanged)
    def chatModel(self): return self._chat_model

    @Property("QVariant", notify=chatWarningChanged)
    def chatWarning(self): return self._chat_warning

    @Property("QVariant", notify=aiScopeChanged)
    def aiScope(self): return self._ai_scope

    @Property("QVariant", notify=aiContextChanged)
    def aiContext(self): return self._ai_context

    @Property("QVariant", notify=aiContextLoadingChanged)
    def aiContextLoading(self): return self._ai_context_loading

    @Property("QVariant", notify=settingsChanged)
    def settings(self): return self._settings

    @Property("QVariant", notify=settingsSavingChanged)
    def settingsSaving(self): return self._settings_saving

    @Property("QVariant", notify=aiTestingChanged)
    def aiTesting(self): return self._ai_testing

    @Property("QVariant", notify=aiTestResultChanged)
    def aiTestResult(self): return self._ai_test_result

    @Property("QVariant", notify=backendOnlineChanged)
    def backendOnline(self): return self._backend_online

    @Property("QVariant", notify=bootingChanged)
    def booting(self): return self._booting

    @Property("QVariant", notify=bootErrorChanged)
    def bootError(self): return self._boot_error

    @Property("QVariant", notify=refreshingChanged)
    def refreshing(self): return self._refreshing

    # ================================================================== task plumbing
    def _submit(self, fn: Callable[[], Any], on_ok: Callable[[Any], None] | None = None,
                on_err: Callable[[str], None] | None = None, kind: str = "task",
                chat_job: bool = False) -> int:
        tid = self._next_tid
        self._next_tid += 1
        self._tasks[tid] = {"ok": on_ok, "err": on_err, "kind": kind}

        def runner() -> Any:
            return fn(tid) if chat_job else fn()

        self._pool.start(_Task(self, tid, runner))
        return tid

    @Slot(int, object)
    def _on_task_done(self, tid: int, result: Any) -> None:
        meta = self._tasks.pop(tid, None)
        if not meta:
            return
        try:
            if meta.get("ok"):
                meta["ok"](result)
        except Exception as exc:  # noqa: BLE001
            log.exception("task callback failed")
            self.toastRequested.emit(f"界面更新失败：{type(exc).__name__}: {exc}")
        if meta.get("kind") == "chat":
            self._chat_task_finished(tid)

    @Slot(int, str)
    def _on_task_failed(self, tid: int, message: str) -> None:
        meta = self._tasks.pop(tid, None)
        if not meta:
            return
        try:
            if meta.get("err"):
                meta["err"](message)
            else:
                self.toastRequested.emit(message)
        except Exception as exc:  # noqa: BLE001
            log.exception("task error callback failed")
            self.toastRequested.emit(f"操作失败：{type(exc).__name__}: {exc}")
        if meta.get("kind") == "chat":
            self._chat_task_finished(tid)

    # ================================================================== boot
    @Slot()
    def boot(self) -> None:
        if self._booting:
            return
        self._booting = True
        self._boot_error = ""
        self.bootingChanged.emit()
        self.bootErrorChanged.emit()

        def job() -> dict[str, Any]:
            health = self.api.request("GET", "/api/health", timeout=8)
            meta = self.api.request("GET", "/api/meta", timeout=15)
            settings = self.api.request("GET", "/api/settings", timeout=15)
            convs = self.api.request("GET", "/api/conversations", timeout=15)
            return {"health": health, "meta": meta, "settings": settings, "convs": convs}

        def ok(res: dict[str, Any]) -> None:
            self._booting = False
            self._backend_online = True
            self._meta = res.get("meta") or {}
            self._settings = res.get("settings") or {}
            self._conversations = (res.get("convs") or {}).get("items") or []
            self.bootingChanged.emit()
            self.backendOnlineChanged.emit()
            self.settingsChanged.emit()
            self.conversationsChanged.emit()
            self.reloadDashboard(False)
            self.openTarget("stock", "600519", "1.600519", "贵州茅台")
            self.loadNewsCenter("market", False)

        def err(msg: str) -> None:
            self._booting = False
            self._backend_online = False
            self._boot_error = msg
            self.bootingChanged.emit()
            self.backendOnlineChanged.emit()
            self.bootErrorChanged.emit()

        self._submit(job, ok, err)

    # ================================================================== dashboard / detail
    @Slot(bool)
    def reloadDashboard(self, force: bool = False) -> None:
        if self._dashboard_loading:
            return
        self._dashboard_loading = True
        self._dashboard_error = ""
        self.dashboardLoadingChanged.emit()
        self.dashboardErrorChanged.emit()

        def ok(d: Any) -> None:
            self._dashboard = d if isinstance(d, dict) else {}
            self._dashboard_loading = False
            self.dashboardLoadingChanged.emit()
            self.dashboardChanged.emit()

        def err(msg: str) -> None:
            self._dashboard_loading = False
            self._dashboard_error = msg
            self.dashboardLoadingChanged.emit()
            self.dashboardErrorChanged.emit()
            self.toastRequested.emit(f"行情总览加载失败：{msg}")

        self._submit(
            lambda: self.api.request("GET", "/api/dashboard", params={"force": force}, timeout=75),
            ok, err,
        )

    @Slot(str, str, str, str)
    def openTarget(self, kind: str, code: str, secid: str, name: str) -> None:
        kind = "industry" if kind == "industry" else "stock"
        code = (code or "").strip()
        secid = (secid or "").strip()
        name = (name or "").strip()
        if not code and not name:
            return
        if kind == "stock" and not secid:
            secid = _infer_secid(code)
        provisional = {"kind": kind, "code": code, "secid": secid or None, "name": name or code}
        self._current_target = provisional
        self._detail = {}
        self._detail_loading = True
        self._detail_error = ""
        self.currentTargetChanged.emit()
        self.detailChanged.emit()
        self.detailLoadingChanged.emit()
        self.detailErrorChanged.emit()
        params: dict[str, Any] = {"kind": kind, "code": code, "name": name}
        if secid:
            params["secid"] = secid

        def ok(d: Any) -> None:
            if not isinstance(d, dict):
                raise ApiError("后端返回了无法识别的标的详情")
            self._detail = d
            self._current_target = d.get("target") or provisional
            self._detail_loading = False
            self._detail_error = ""
            self.detailChanged.emit()
            self.currentTargetChanged.emit()
            self.detailLoadingChanged.emit()
            # 没有正在进行的会话时，让 AI 研判范围跟随当前标的
            if not self._active_conversation_id and not self._chat_streaming:
                self._set_ai_scope(copy.deepcopy(self._current_target), emit=True)
                self._load_ai_context(self._ai_scope)

        def err(msg: str) -> None:
            self._detail_loading = False
            self._detail_error = msg
            self._detail = {}
            self.detailLoadingChanged.emit()
            self.detailErrorChanged.emit()
            self.detailChanged.emit()
            self.toastRequested.emit(f"标的加载失败：{msg}")

        self._submit(
            lambda: self.api.request("GET", "/api/target", params=params, timeout=75),
            ok, err,
        )

    @Slot()
    def retryCurrentTarget(self) -> None:
        t = self._current_target or {}
        if t.get("kind") in ("stock", "industry"):
            self.openTarget(t.get("kind", "stock"), t.get("code", ""), t.get("secid") or "", t.get("name") or "")

    @Slot()
    def toggleFavorite(self) -> None:
        d = self._detail
        t = d.get("target") if isinstance(d, dict) else None
        if not t or t.get("kind") != "stock":
            self.toastRequested.emit("仅个股支持加入自选")
            return
        adding = not bool(d.get("is_favorite"))
        code = t.get("code", "")

        def job() -> dict[str, Any]:
            if adding:
                return self.api.request(
                    "POST", "/api/watchlist",
                    json_body={"code": code, "name": t.get("name", ""), "secid": t.get("secid", "")}, timeout=20,
                )
            return self.api.request("DELETE", f"/api/watchlist/{code}", timeout=20)

        def ok(res: Any) -> None:
            if self._detail and self._detail.get("target", {}).get("code") == code:
                new_detail = dict(self._detail)
                new_detail["is_favorite"] = bool(res.get("favorite"))
                self._detail = new_detail
                self.detailChanged.emit()
            self.toastRequested.emit("已加入自选" if adding else "已从自选移除")
            self.reloadDashboard(False)

        self._submit(job, ok, lambda msg: self.toastRequested.emit(msg))

    @Slot(bool)
    def refreshAll(self, _unused: bool = False) -> None:
        if self._refreshing:
            return
        self._refreshing = True
        self.refreshingChanged.emit()
        target = self._current_target if self._current_target else None

        def ok(res: Any) -> None:
            self._refreshing = False
            self.refreshingChanged.emit()
            if isinstance(res, dict):
                if res.get("dashboard"):
                    self._dashboard = res["dashboard"]
                    self._dashboard_error = ""
                    self.dashboardChanged.emit()
                    self.dashboardErrorChanged.emit()
                if res.get("target"):
                    self._detail = res["target"]
                    self._current_target = res["target"].get("target") or self._current_target
                    self._detail_error = ""
                    self.detailChanged.emit()
                    self.currentTargetChanged.emit()
                    self.detailErrorChanged.emit()
                errs = res.get("errors") or []
                if errs:
                    self.toastRequested.emit("部分数据刷新失败：" + str(errs[0])[:110])
                else:
                    self.toastRequested.emit("行情与情报已刷新")
            # 后端刚刚刷新了缓存，这里读取最新缓存即可
            self.loadNewsCenter(self._news_scope, False)
            self._load_ai_context(self._ai_scope)

        def err(msg: str) -> None:
            self._refreshing = False
            self.refreshingChanged.emit()
            self.toastRequested.emit(f"刷新失败：{msg}")

        self._submit(
            lambda: self.api.request("POST", "/api/refresh", json_body={"target": target}, timeout=150),
            ok, err,
        )

    # ================================================================== search
    @Slot(str)
    def search(self, text: str) -> None:
        q = (text or "").strip()
        self._search_token += 1
        token = self._search_token
        if not q:
            self._search_loading = False
            self._search_results = {"query": "", "stocks": [], "industries": []}
            self.searchLoadingChanged.emit()
            self.searchResultsChanged.emit()
            return
        self._search_loading = True
        self.searchLoadingChanged.emit()

        def ok(res: Any) -> None:
            if token != self._search_token:
                return
            self._search_loading = False
            self._search_results = res if isinstance(res, dict) else {"query": q, "stocks": [], "industries": []}
            if not isinstance(res, dict):
                self._search_results["error"] = "搜索响应格式异常"
            self.searchLoadingChanged.emit()
            self.searchResultsChanged.emit()

        def err(msg: str) -> None:
            if token != self._search_token:
                return
            self._search_loading = False
            self._search_results = {"query": q, "stocks": [], "industries": [], "error": msg}
            self.searchLoadingChanged.emit()
            self.searchResultsChanged.emit()

        self._submit(lambda: self.api.request("GET", "/api/search", params={"q": q}, timeout=25), ok, err)

    # ================================================================== news center
    @Slot(str, bool)
    def loadNewsCenter(self, scope_name: str = "market", force: bool = False) -> None:
        scope_name = "target" if scope_name == "target" else "market"
        target = self._current_target if self._current_target else (self._detail.get("target") or {})
        params: dict[str, Any] = {"force": force}
        if scope_name == "target" and target.get("kind") in ("stock", "industry") and target.get("code"):
            kind = target["kind"]
            params.update({"kind": kind, "code": target.get("code"), "name": target.get("name") or ""})
            if target.get("secid"):
                params["secid"] = target["secid"]
        else:
            scope_name = "market"
            params.update({"kind": "market"})
        self._news_scope = scope_name
        self._news_token += 1
        token = self._news_token
        self._news_loading = True
        self._news_error = ""
        self.newsScopeChanged.emit()
        self.newsLoadingChanged.emit()
        self.newsErrorChanged.emit()

        def ok(res: Any) -> None:
            if token != self._news_token:
                return
            self._news_center = res if isinstance(res, dict) else {}
            self._news_loading = False
            self._news_error = ""
            self.newsLoadingChanged.emit()
            self.newsCenterChanged.emit()

        def err(msg: str) -> None:
            if token != self._news_token:
                return
            self._news_loading = False
            self._news_error = msg
            self.newsLoadingChanged.emit()
            self.newsErrorChanged.emit()
            self.toastRequested.emit(f"情报加载失败：{msg}")

        self._submit(
            lambda: self.api.request("GET", "/api/news", params=params, timeout=100),
            ok, err,
        )

    @Slot(str)
    def loadNewsScope(self, scope_name: str) -> None:
        self.loadNewsCenter(scope_name, False)

    # ================================================================== AI context / scope
    def _set_ai_scope(self, scope: Any, emit: bool = True) -> None:
        self._ai_scope = _norm_scope(scope)
        if emit:
            self.aiScopeChanged.emit()

    def _scope_from_current_target(self) -> dict[str, Any]:
        t = self._current_target or {}
        if t.get("kind") in ("stock", "industry") and t.get("code"):
            return _norm_scope(t)
        return _norm_scope(None)

    def _load_ai_context(self, scope: dict[str, Any]) -> None:
        self._ai_context_token += 1
        token = self._ai_context_token
        self._ai_context_loading = True
        self.aiContextLoadingChanged.emit()
        params: dict[str, Any] = {"kind": scope["kind"]}
        if scope["kind"] != "market":
            params.update({"code": scope.get("code") or "", "name": scope.get("name") or ""})
            if scope.get("secid"):
                params["secid"] = scope["secid"]

        def ok(res: Any) -> None:
            if token != self._ai_context_token:
                return
            self._ai_context = res if isinstance(res, dict) else {}
            self._ai_context_loading = False
            self.aiContextLoadingChanged.emit()
            self.aiContextChanged.emit()

        def err(msg: str) -> None:
            if token != self._ai_context_token:
                return
            self._ai_context = {"scope": scope, "available": False, "error": msg}
            self._ai_context_loading = False
            self.aiContextLoadingChanged.emit()
            self.aiContextChanged.emit()

        self._submit(lambda: self.api.request("GET", "/api/context", params=params, timeout=90), ok, err)

    @Slot()
    def enterAi(self) -> None:
        if self._chat_streaming:
            return
        if self._active_conversation_id or self._chat_messages or self._chat_streaming:
            if not self._ai_context or self._ai_context.get("scope") != self._ai_scope:
                self._load_ai_context(self._ai_scope)
            return
        self._start_new_chat(None)

    @Slot()
    def reloadAiContext(self) -> None:
        self._load_ai_context(self._ai_scope)

    @Slot()
    def startNewChat(self) -> None:
        self._start_new_chat(None)

    @Slot("QVariant")
    def startNewChatWithScope(self, scope: Any) -> None:
        self._start_new_chat(scope)

    def _start_new_chat(self, scope: Any) -> None:
        if self._chat_streaming:
            self.toastRequested.emit("当前回复尚未完成，请稍候")
            return
        if isinstance(scope, dict) and scope:
            s = _norm_scope(scope)
        else:
            s = self._scope_from_current_target()
        self._active_conversation_id = ""
        self._chat_messages = []
        self._chat_draft = ""
        self._chat_status = ""
        self._chat_mode = ""
        self._chat_model = ""
        self._chat_warning = ""
        self.activeConversationIdChanged.emit()
        self.chatMessagesChanged.emit()
        self.chatDraftChanged.emit()
        self.chatStatusChanged.emit()
        self.chatModeChanged.emit()
        self.chatModelChanged.emit()
        self.chatWarningChanged.emit()
        self._set_ai_scope(s)
        self._load_ai_context(s)

    # ================================================================== conversations
    @Slot()
    def loadConversations(self) -> None:
        def ok(res: Any) -> None:
            self._conversations = (res or {}).get("items") or []
            self.conversationsChanged.emit()

        self._submit(lambda: self.api.request("GET", "/api/conversations", timeout=20), ok, None)

    @Slot(str)
    def loadConversation(self, cid: str) -> None:
        if self._chat_streaming:
            self.toastRequested.emit("正在生成回复，暂时不能切换会话")
            return
        if not cid:
            return

        def ok(conv: Any) -> None:
            if not isinstance(conv, dict):
                return
            self._active_conversation_id = conv.get("id") or cid
            msgs = conv.get("messages") or []
            self._chat_messages = msgs
            self._chat_draft = ""
            self._chat_status = ""
            self._chat_warning = ""
            mode, model = "", ""
            for m in reversed(msgs):
                meta = m.get("meta") or {}
                if m.get("role") == "assistant" and meta.get("mode"):
                    mode = meta.get("mode") or ""
                    model = meta.get("model") or ""
                    break
            self._chat_mode = mode
            self._chat_model = model
            scope = _norm_scope({
                "kind": conv.get("scope_kind"), "code": conv.get("scope_code"),
                "secid": conv.get("scope_secid"), "name": conv.get("scope_name"),
            })
            self._set_ai_scope(scope)
            self._load_ai_context(scope)
            self.activeConversationIdChanged.emit()
            self.chatMessagesChanged.emit()
            self.chatDraftChanged.emit()
            self.chatStatusChanged.emit()
            self.chatModeChanged.emit()
            self.chatModelChanged.emit()
            self.chatWarningChanged.emit()

        self._submit(
            lambda: self.api.request("GET", f"/api/conversations/{cid}", timeout=25),
            ok, lambda msg: self.toastRequested.emit(f"会话读取失败：{msg}"),
        )

    @Slot(str)
    def deleteConversation(self, cid: str) -> None:
        if self._chat_streaming:
            self.toastRequested.emit("正在生成回复，暂时不能删除会话")
            return
        was_active = cid == self._active_conversation_id

        def ok(_: Any) -> None:
            self._conversations = [c for c in self._conversations if c.get("id") != cid]
            self.conversationsChanged.emit()
            self.toastRequested.emit("会话已删除")
            if was_active:
                self._start_new_chat(None)
            self.loadConversations()

        self._submit(
            lambda: self.api.request("DELETE", f"/api/conversations/{cid}", timeout=20),
            ok, lambda msg: self.toastRequested.emit(f"删除失败：{msg}"),
        )

    # ================================================================== chat
    @Slot(str)
    def sendMessage(self, text: str) -> None:
        content = (text or "").strip()
        if not content or self._chat_streaming:
            return
        if not self._backend_online:
            self.toastRequested.emit("后端服务尚未连接")
            return
        self._chat_warning = ""
        self._chat_draft = ""
        self._chat_status = "正在准备数据上下文…"
        self._chat_streaming = True
        self._chat_messages = list(self._chat_messages) + [{
            "id": "local-" + uuid.uuid4().hex[:10], "role": "user", "content": content,
            "meta": {}, "created_at": _now_iso(),
        }]
        payload = {
            "message": content,
            "conversation_id": self._active_conversation_id or None,
            "scope": self._ai_scope,
        }
        self.chatMessagesChanged.emit()
        self.chatStreamingChanged.emit()
        self.chatDraftChanged.emit()
        self.chatStatusChanged.emit()
        self.chatWarningChanged.emit()

        def job(tid: int) -> Any:
            self.api.stream_chat(payload, lambda ev: self.chatEvent.emit(tid, ev))
            return None

        def err(msg: str) -> None:
            self._abort_chat(msg)

        tid = self._submit(job, None, err, kind="chat", chat_job=True)
        self._chat_tid = tid

    def _abort_chat(self, msg: str) -> None:
        if not self._chat_streaming and not self._chat_draft:
            return
        self._chat_streaming = False
        self._chat_status = ""
        self._chat_draft = ""
        self._chat_messages = list(self._chat_messages) + [{
            "id": "local-error-" + uuid.uuid4().hex[:8], "role": "assistant",
            "content": f"**回复中断**\n\n{msg}\n\n请检查网络或后端状态后重新发送；你可以在右上角刷新数据。",
            "meta": {"mode": "error", "sources": []}, "created_at": _now_iso(),
        }]
        self.chatStreamingChanged.emit()
        self.chatStatusChanged.emit()
        self.chatDraftChanged.emit()
        self.chatMessagesChanged.emit()
        self.toastRequested.emit(f"对话失败：{msg}")
        self.loadConversations()

    def _chat_task_finished(self, tid: int) -> None:
        # 正常情况后端已发送 done/error 事件；此处兜底处理流提前结束的情况
        if tid != self._chat_tid:
            return
        if self._chat_streaming:
            if self._chat_draft.strip():
                self._finish_assistant(self._chat_draft, {"mode": self._chat_mode or "unknown", "sources": []})
            else:
                self._abort_chat("连接提前结束，未收到完整回复。")

    def _finish_assistant(self, content: str, meta: dict[str, Any]) -> None:
        self._chat_streaming = False
        self._chat_status = ""
        self._chat_messages = list(self._chat_messages) + [{
            "id": "local-assistant-" + uuid.uuid4().hex[:10], "role": "assistant",
            "content": content,
            "meta": meta, "created_at": _now_iso(),
        }]
        self._chat_draft = ""
        self.chatStreamingChanged.emit()
        self.chatStatusChanged.emit()
        self.chatDraftChanged.emit()
        self.chatMessagesChanged.emit()
        self.loadConversations()

    @Slot(int, object)
    def _on_chat_event(self, tid: int, ev: Any) -> None:
        if tid != self._chat_tid or not isinstance(ev, dict):
            return
        etype = ev.get("type")
        if etype == "start":
            cid = ev.get("conversation_id") or ""
            if cid and cid != self._active_conversation_id:
                self._active_conversation_id = cid
                self.activeConversationIdChanged.emit()
            uid = ev.get("user_message_id")
            if uid and self._chat_messages:
                msgs = list(self._chat_messages)
                last = dict(msgs[-1])
                if last.get("role") == "user" and str(last.get("id", "")).startswith("local-"):
                    last["id"] = uid
                    msgs[-1] = last
                    self._chat_messages = msgs
                    self.chatMessagesChanged.emit()
            self._chat_status = "正在整理行情、指标与情报…"
            self.chatStatusChanged.emit()
        elif etype == "meta":
            self._chat_mode = ev.get("mode") or ""
            self._chat_model = ev.get("model") or ""
            self._chat_status = "正在生成分析…"
            self.chatModeChanged.emit()
            self.chatModelChanged.emit()
            self.chatStatusChanged.emit()
        elif etype == "delta":
            self._chat_draft += str(ev.get("text") or "")
            self.chatDraftChanged.emit()
        elif etype == "warning":
            self._chat_warning = str(ev.get("message") or "")
            self.chatWarningChanged.emit()
        elif etype == "done":
            self._chat_mode = ev.get("mode") or self._chat_mode
            self._chat_model = ev.get("model") or self._chat_model
            self.chatModeChanged.emit()
            self.chatModelChanged.emit()
            self._finish_assistant(
                self._chat_draft,
                {
                    "mode": self._chat_mode, "model": self._chat_model,
                    "sources": ev.get("sources") or [], "duration_ms": ev.get("duration_ms"),
                    "message_id": ev.get("message_id"),
                },
            )
        elif etype == "error":
            msg = str(ev.get("message") or "对话服务异常")
            cid = ev.get("conversation_id")
            if cid and cid != self._active_conversation_id:
                self._active_conversation_id = cid
                self.activeConversationIdChanged.emit()
            self._chat_streaming = False
            self._chat_status = ""
            self._chat_draft = ""
            self._chat_messages = list(self._chat_messages) + [{
                "id": ev.get("message_id") or ("local-error-" + uuid.uuid4().hex[:8]),
                "role": "assistant",
                "content": f"**暂时无法回答**\n\n{msg}\n\n请稍后重试，或刷新右上角的数据缓存。",
                "meta": {"mode": "error", "sources": []}, "created_at": _now_iso(),
            }]
            self.chatStreamingChanged.emit()
            self.chatStatusChanged.emit()
            self.chatDraftChanged.emit()
            self.chatMessagesChanged.emit()
            self.toastRequested.emit(f"对话失败：{msg}")
            self.loadConversations()

    # ================================================================== settings
    @Slot("QVariant")
    def saveAiSettings(self, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        if self._settings_saving:
            return
        self._settings_saving = True
        self.settingsSavingChanged.emit()

        def ok(res: Any) -> None:
            self._settings_saving = False
            self.settingsSavingChanged.emit()
            if isinstance(res, dict) and res.get("ai"):
                s = dict(self._settings)
                s["ai"] = res["ai"]
                self._settings = s
                self.settingsChanged.emit()
            if isinstance(res, dict) and res.get("key_cleared"):
                self.toastRequested.emit("接口地址已变更，原 API Key 已清除，请重新填写")
            else:
                self.toastRequested.emit("AI 接口配置已保存")

        def err(msg: str) -> None:
            self._settings_saving = False
            self.settingsSavingChanged.emit()
            self.toastRequested.emit(f"保存失败：{msg}")

        self._submit(
            lambda: self.api.request("PUT", "/api/settings/ai", json_body=payload, timeout=30),
            ok, err,
        )

    @Slot("QVariant")
    def testAiSettings(self, payload: Any) -> None:
        if self._ai_testing:
            return
        self._ai_testing = True
        self._ai_test_result = {}
        self.aiTestingChanged.emit()
        self.aiTestResultChanged.emit()

        def ok(res: Any) -> None:
            self._ai_testing = False
            self._ai_test_result = res if isinstance(res, dict) else {"ok": False, "message": "响应格式异常"}
            self.aiTestingChanged.emit()
            self.aiTestResultChanged.emit()

        def err(msg: str) -> None:
            self._ai_testing = False
            self._ai_test_result = {"ok": False, "message": msg}
            self.aiTestingChanged.emit()
            self.aiTestResultChanged.emit()

        self._submit(
            lambda: self.api.request("POST", "/api/settings/ai/test", json_body=payload or {}, timeout=95),
            ok, err,
        )

    @Slot()
    def clearAiKey(self) -> None:
        if self._settings_saving:
            return
        self._settings_saving = True
        self.settingsSavingChanged.emit()

        def ok(res: Any) -> None:
            self._settings_saving = False
            self.settingsSavingChanged.emit()
            if isinstance(res, dict) and res.get("ai"):
                s = dict(self._settings)
                s["ai"] = res["ai"]
                self._settings = s
                self.settingsChanged.emit()
            self._ai_test_result = {}
            self.aiTestResultChanged.emit()
            self.toastRequested.emit("已清除保存的 API Key")

        def err(msg: str) -> None:
            self._settings_saving = False
            self.settingsSavingChanged.emit()
            self.toastRequested.emit(f"清除失败：{msg}")

        self._submit(
            lambda: self.api.request("PUT", "/api/settings/ai", json_body={"clear_api_key": True}, timeout=20),
            ok, err,
        )

    @Slot("QVariant")
    def saveGeneralSettings(self, payload: Any) -> None:
        if not isinstance(payload, dict) or self._settings_saving:
            return
        self._settings_saving = True
        self.settingsSavingChanged.emit()

        def ok(res: Any) -> None:
            self._settings_saving = False
            self.settingsSavingChanged.emit()
            if isinstance(res, dict) and res.get("general"):
                s = dict(self._settings)
                s["general"] = res["general"]
                self._settings = s
                self.settingsChanged.emit()
            self.toastRequested.emit("数据刷新偏好已保存")

        def err(msg: str) -> None:
            self._settings_saving = False
            self.settingsSavingChanged.emit()
            self.toastRequested.emit(f"保存失败：{msg}")

        self._submit(
            lambda: self.api.request("PUT", "/api/settings/general", json_body=payload, timeout=20),
            ok, err,
        )

    # ================================================================== misc
    @Slot(str)
    def openExternal(self, url: str) -> None:
        u = str(url or "").strip()
        if u.startswith("http://") or u.startswith("https://"):
            QDesktopServices.openUrl(QUrl(u))
        else:
            self.toastRequested.emit("该来源没有可打开的链接")

    @Slot()
    def shutdown(self) -> None:
        self._alive = False
        self._pool.waitForDone(1500)
