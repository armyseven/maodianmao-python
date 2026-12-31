"""App 内版本更新：检测 GitHub Release → 下载 APK → 交给系统安装器。

设计约束（和本项目其它模块一样）：
- 纯标准库。Android 上没有 requests / httpx 的 wheel，Chaquopy 只能跑标准库。
- 只有用户点「检查更新 / 下载」才联网，离线自学不受影响；失败要给用户
  明确原因和发布页链接，不静默、不阻塞 UI。
- 只允许 GitHub Release 资产域名，避免把「下载更新」变成任意 URL 探测器。
- 下载在后台线程跑，进度写模块级状态；前端轮询 /api/update/status。
  这样 30MB 的 APK 不会把 HTTP 请求线程占住，也不会被 WebView 超时掐断。
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from pylearn import config
from pylearn.platform import paths

REPO = "armyseven/maodianmao-python"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASE_PAGE = f"https://github.com/{REPO}/releases"
USER_AGENT = "Maodianmao-Updater/1.0 (+https://github.com/armyseven/maodianmao-python)"
TIMEOUT = 8
CACHE_TTL = 300            # 5 分钟内重复点击不再打 GitHub
CHUNK = 64 * 1024
MAX_NOTES = 1200

# browser_download_url 是 github.com，实际内容会 302 到 GitHub 的 CDN。
# 只校验「用户给进来的 URL」和「最终重定向后的 URL」都落在这些域名里。
APK_HOSTS = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}


class UpdateError(Exception):
    """可展示给用户的更新错误。"""


# ---- 状态机 ------------------------------------------------------------
_lock = threading.Lock()
_state: dict = {
    "phase": "idle",        # idle | downloading | ready | error
    "bytes": 0,
    "total": 0,
    "path": "",
    "error": "",
    "version": "",
}
_cache: dict = {"ts": 0.0, "payload": None}


def _set(**kw) -> None:
    with _lock:
        _state.update(kw)


def status() -> dict:
    """给前端轮询的状态快照（含百分比）。"""
    with _lock:
        snap = dict(_state)
    total = snap.get("total") or 0
    snap["progress"] = int(snap["bytes"] * 100 / total) if total else 0
    snap["ok"] = True
    return snap


# ---- 版本 --------------------------------------------------------------
def version_tuple(text: str) -> tuple[int, ...]:
    """`v0.1.12` / `0.1.12-2026...` → (0, 1, 12)；非法返回 (0, 0, 0)。"""
    head = str(text).strip().lstrip("vV").split("-", 1)[0]
    parts = head.split(".")
    if not parts or not all(p.isdigit() for p in parts):
        return (0, 0, 0)
    nums = tuple(int(p) for p in parts[:4])
    return nums + (0,) * (3 - len(nums)) if len(nums) < 3 else nums


def is_newer(latest: str, current: str) -> bool:
    return version_tuple(latest) > version_tuple(current)


def current_version() -> str:
    """当前语义版本。build_info 里的 BUILD_ID 形如 0.1.12-20261228211008。"""
    try:
        from pylearn.build_info import VERSION  # 由 build_apk.sh 写入
        if VERSION:
            return str(VERSION)
    except Exception:  # noqa: BLE001 —— 开发态可能没有这个字段
        pass
    return config.build_id().split("-", 1)[0].lstrip("vV") or "0.0.0"


# ---- 网络 --------------------------------------------------------------
def _request(url: str, accept: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": accept,
        "Accept-Language": "zh-CN,zh;q=0.9",
    })


def fetch_json(url: str = API_LATEST) -> dict:
    """取 GitHub Release 元数据。可整体 monkeypatch 以便离线测试。"""
    try:
        with urllib.request.urlopen(_request(url, "application/vnd.github+json"),
                                    timeout=TIMEOUT) as resp:
            data = json.loads(resp.read(2 * 1024 * 1024).decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise UpdateError(f"连不上更新服务器：{exc}") from exc
    except (ValueError, json.JSONDecodeError) as exc:
        raise UpdateError("更新服务器返回了无法解析的数据") from exc
    if not isinstance(data, dict):
        raise UpdateError("更新服务器返回了无法解析的数据")
    return data


def _check_host(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        raise UpdateError("更新地址必须是 https")
    if host not in APK_HOSTS and not host.endswith(".githubusercontent.com"):
        raise UpdateError(f"更新地址不在白名单：{host}")
    return host


def validate_apk_url(url: str) -> str:
    """下载前校验：https + GitHub 域名 + .apk 路径，挡住任意 URL 传入。"""
    _check_host(url)
    if ".apk" not in urllib.parse.urlparse(url).path.lower():
        raise UpdateError("更新地址不是 APK 文件")
    return url


def _pick_asset(assets: list) -> dict | None:
    """优先 arm64-v8a debug 包（本项目只出 arm64-v8a），否则取第一个 .apk。"""
    apks = [a for a in assets if isinstance(a, dict)
            and str(a.get("name", "")).lower().endswith(".apk")]
    if not apks:
        return None
    for a in apks:
        if "arm64" in str(a.get("name", "")).lower():
            return a
    return apks[0]


def check(force: bool = False) -> dict:
    """检查最新版本。返回统一 `{ok: bool, ...}` 结构，异常不外抛。"""
    now = time.time()
    with _lock:
        cached = _cache["payload"]
        fresh = bool(cached) and (now - _cache["ts"] < CACHE_TTL)
    if fresh and not force:
        return dict(cached)

    current = current_version()
    try:
        data = fetch_json()
        latest = str(data.get("tag_name") or "").strip()
        if not latest:
            raise UpdateError("发布信息里没有版本号")
        asset = _pick_asset(data.get("assets") or [])
        payload = {
            "ok": True,
            "current": current,
            "build_id": config.build_id(),
            "latest": latest,
            "has_update": is_newer(latest, current),
            "published_at": str(data.get("published_at") or ""),
            "notes": str(data.get("body") or "")[:MAX_NOTES].strip(),
            "release_url": str(data.get("html_url") or RELEASE_PAGE),
            "apk_url": str(asset.get("browser_download_url") or "") if asset else "",
            "apk_name": str(asset.get("name") or "") if asset else "",
            "apk_size": int(asset.get("size") or 0) if asset else 0,
            "platform": config.detect_platform(),
            "can_install": config.is_android(),
        }
    except UpdateError as exc:
        payload = {
            "ok": False,
            "error": str(exc),
            "current": current,
            "build_id": config.build_id(),
            "release_url": RELEASE_PAGE,
            "platform": config.detect_platform(),
            "can_install": config.is_android(),
        }
    except Exception as exc:  # noqa: BLE001 —— 网络路径不该把 500 抛给前端
        payload = {
            "ok": False,
            "error": f"检查更新失败：{exc}",
            "current": current,
            "build_id": config.build_id(),
            "release_url": RELEASE_PAGE,
            "platform": config.detect_platform(),
            "can_install": config.is_android(),
        }

    with _lock:
        _cache["ts"] = now
        _cache["payload"] = dict(payload)
    if payload.get("ok"):
        _set(version=str(payload["latest"]))
    return dict(payload)


# ---- 下载 --------------------------------------------------------------
def _apk_dir() -> Path:
    """APK 落点。

    Android 必须放在 `cache/shared/` —— FileProvider 的 file_paths.xml 只声明了
    `<cache-path name="shared" path="shared/"/>`，装 APK 时系统安装器要通过
    content:// Uri 读这个文件，放别处会抛 IllegalArgumentException。
    """
    if config.is_android():
        from pylearn.android_bridge.native import update_apk_dir
        return update_apk_dir()
    d = paths.data_dir() / "updates"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _filename(url: str, version: str) -> str:
    name = Path(urllib.parse.urlparse(url).path).name
    if not name.lower().endswith(".apk"):
        name = f"PyLearn-{version or 'update'}-arm64-v8a-debug.apk"
    # 文件名只留安全字符，避免资产名里的空格/斜杠写进路径
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


def _stream(url: str, target: Path, total: int) -> None:
    """流式下载到 .part，完成后原子改名。"""
    req = _request(url, "application/vnd.android.package-archive")
    with urllib.request.urlopen(req, timeout=30) as resp:
        # 302 后的真实地址也要在白名单里（GitHub 会跳到 CDN）
        _check_host(resp.geturl())
        # 响应自己的 Content-Length 最准；Release 里的 size 只做兜底预测。
        # 302 到 CDN 后长度可能变（分块/压缩），所以完成时还要按实际字节校正。
        resp_len = int(resp.headers.get("Content-Length") or 0)
        _set(total=resp_len or total, bytes=0)
        part = target.with_suffix(".apk.part")
        with part.open("wb") as fh:
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                fh.write(chunk)
                with _lock:
                    _state["bytes"] += len(chunk)
        if part.stat().st_size == 0:
            part.unlink(missing_ok=True)
            raise UpdateError("下载内容为空")
        with _lock:
            _state["total"] = _state["bytes"]   # 进度条收尾必然是 100%
        part.replace(target)


def start_download(url: str | None = None) -> dict:
    """启动后台下载；立即返回，进度由 status() 查询。"""
    with _lock:
        if _state["phase"] == "downloading":
            return {"ok": False, "error": "正在下载，请稍候", "phase": "downloading"}
        latest = _cache["payload"] or {}
        version = _state["version"] or str(latest.get("latest") or "")
    target_url = url or str(latest.get("apk_url") or "")
    if not target_url:
        return {"ok": False, "error": "这个版本没有可下载的 APK"}
    try:
        validate_apk_url(target_url)
    except UpdateError as exc:
        return {"ok": False, "error": str(exc)}

    total = int(latest.get("apk_size") or 0)
    _set(phase="downloading", bytes=0, total=total, path="", error="", version=version)

    def worker() -> None:
        try:
            target = _apk_dir() / _filename(target_url, version)
            _stream(target_url, target, total)
            _set(phase="ready", path=str(target), error="")
        except Exception as exc:  # noqa: BLE001 —— 后台线程只能写进状态
            _set(phase="error", error=f"下载失败：{exc}")

    threading.Thread(target=worker, name="pylearn-update", daemon=True).start()
    return {"ok": True, "phase": "downloading", "version": version}


# ---- 安装 --------------------------------------------------------------
def install(path: str | None = None) -> dict:
    """调起系统安装器。桌面版只能给发布页链接。"""
    if not config.is_android():
        return {"ok": False, "error": "桌面版请到发布页手动下载安装",
                "release_url": RELEASE_PAGE}
    with _lock:
        target = path or _state["path"]
        phase = _state["phase"]
    if phase != "ready" or not target or not Path(target).is_file():
        return {"ok": False, "error": "安装包还没下载好"}
    try:
        from pylearn.android_bridge import native as _native
        # 「安装未知应用」开关默认关闭。不先查就往下走，系统只会弹一个
        # 只有 Settings 按钮的提示框，用户以为「点了安装没反应」。
        granted = _native.can_install_packages()
        if granted is False:
            return {
                "ok": False,
                "need_permission": True,
                "error": "需要先允许「安装未知应用」，点下面的按钮去设置页打开",
            }
        ok = _native.install_apk(target)
        return {"ok": bool(ok), "error": "" if ok else "无法调起安装器，请到发布页手动下载"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"无法调起安装器：{exc}"}


def open_install_settings() -> dict:
    """打开「安装未知应用」设置页（给前端「去设置」按钮用）。"""
    if not config.is_android():
        return {"ok": False, "error": "桌面版不需要这个设置"}
    try:
        from pylearn.android_bridge.native import open_install_settings as _open
        ok = _open()
        return {"ok": bool(ok), "error": "" if ok else "无法打开设置页"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"无法打开设置页：{exc}"}


def reset() -> None:
    """测试用：清状态与缓存。"""
    with _lock:
        _state.update({"phase": "idle", "bytes": 0, "total": 0,
                       "path": "", "error": "", "version": ""})
        _cache.update({"ts": 0.0, "payload": None})
