"""App 内版本更新：版本比较、白名单、检查/下载/安装路由、前端控件与文字裁切修复。

GitHub 请求一律 monkeypatch，测试不联网。
"""

from __future__ import annotations

import http.client
import json
import re
import time
from pathlib import Path

import pytest

from pylearn.engine import updater

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "pylearn/static/app.css").read_text(encoding="utf-8")
APP_JS = (ROOT / "pylearn/static/app.js").read_text(encoding="utf-8")
ME = (ROOT / "pylearn/templates/me.html").read_text(encoding="utf-8")
INDEX = (ROOT / "pylearn/templates/index.html").read_text(encoding="utf-8")
SERVER = (ROOT / "pylearn/server.py").read_text(encoding="utf-8")
NATIVE = (ROOT / "pylearn/android_bridge/native.py").read_text(encoding="utf-8")
BUILD_SH = (ROOT / "build_apk.sh").read_text(encoding="utf-8")

APK_URL = ("https://github.com/armyseven/fanren-python/releases/download/"
           "v0.9.0/PyLearn-0.9.0-arm64-v8a-debug.apk")


def _release(tag="v0.9.0", with_apk=True) -> dict:
    assets = ([{"name": "PyLearn-0.9.0-arm64-v8a-debug.apk",
                "browser_download_url": APK_URL, "size": 31599974}] if with_apk else [])
    return {
        "tag_name": tag,
        "published_at": "2026-12-28T12:00:00Z",
        "body": "修复文字裁切；新增升级按钮",
        "html_url": f"https://github.com/armyseven/fanren-python/releases/tag/{tag}",
        "assets": assets,
    }


@pytest.fixture(autouse=True)
def _clean():
    updater.reset()
    yield
    updater.reset()


# ---- 纯函数 --------------------------------------------------------------
def test_version_compare():
    assert updater.version_tuple("v0.1.12") == (0, 1, 12)
    assert updater.version_tuple("0.1.12-20261228211008") == (0, 1, 12)
    assert updater.version_tuple("bogus") == (0, 0, 0)
    assert updater.is_newer("v0.1.13", "0.1.12")
    assert not updater.is_newer("v0.1.12", "0.1.12")
    assert not updater.is_newer("v0.1.11", "0.1.12")


def test_apk_url_whitelist():
    assert updater.validate_apk_url(APK_URL) == APK_URL
    for bad in ("http://github.com/a.apk", "https://127.0.0.1:8770/a.apk",
                "https://evil.example.com/a.apk", "https://github.com/readme"):
        with pytest.raises(updater.UpdateError):
            updater.validate_apk_url(bad)


def test_pick_asset_prefers_arm64():
    assets = [
        {"name": "notes.txt", "browser_download_url": "https://github.com/x/notes.txt"},
        {"name": "PyLearn-0.9.0-x86-debug.apk", "browser_download_url": "https://github.com/x/x.apk"},
        {"name": "PyLearn-0.9.0-arm64-v8a-debug.apk", "browser_download_url": APK_URL},
    ]
    assert updater._pick_asset(assets)["name"].endswith("arm64-v8a-debug.apk")
    assert updater._pick_asset([]) is None


# ---- 检查更新 ------------------------------------------------------------
def test_check_reports_new_version(monkeypatch):
    monkeypatch.setattr(updater, "fetch_json", lambda url=None: _release())
    info = updater.check()
    assert info["ok"] and info["has_update"]
    assert info["latest"] == "v0.9.0"
    assert info["apk_url"] == APK_URL
    assert info["release_url"].endswith("/tag/v0.9.0")
    assert "修复文字裁切" in info["notes"]
    assert info["current"] == updater.current_version()


def test_check_no_update_and_cache(monkeypatch):
    calls = []
    old_tag = "v0.0.0.0"

    # 保护：这个基准必须真的比当前版本旧。
    # 版本号以后要是改成 1.0.0 / 0.3.2 之类，这里会立刻报出来，
    # 而不是悄悄变成「永远有更新」的假通过。
    assert updater.version_tuple(old_tag) < updater.version_tuple(updater.current_version())

    def fake(url=None):
        calls.append(url)
        return _release(tag=old_tag)

    monkeypatch.setattr(updater, "fetch_json", fake)
    first = updater.check()
    assert first["ok"] and not first["has_update"], first
    updater.check()                     # 命中 5 分钟缓存
    assert len(calls) == 1
    updater.check(force=True)           # 强制刷新
    assert len(calls) == 2


def test_check_handles_offline_and_no_apk(monkeypatch):
    def offline(url=None):
        raise updater.UpdateError("连不上更新服务器：timed out")

    monkeypatch.setattr(updater, "fetch_json", offline)
    info = updater.check()
    assert not info["ok"] and "连不上" in info["error"]
    assert info["release_url"] == updater.RELEASE_PAGE

    monkeypatch.setattr(updater, "fetch_json", lambda url=None: _release(with_apk=False))
    info = updater.check(force=True)
    assert info["ok"] and info["apk_url"] == ""
    assert updater.start_download()["ok"] is False


# ---- 下载状态机 ----------------------------------------------------------
class _Resp:
    """urllib.urlopen 的最小替身：支持 with / read(n) / geturl() / headers。"""

    def __init__(self, chunks: list[bytes], final: str = APK_URL):
        self._chunks = iter(chunks)
        self._final = final
        self.headers = {"Content-Length": str(sum(len(c) for c in chunks))}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, _n=-1):
        return next(self._chunks, b"")

    def geturl(self):
        return self._final


def test_download_writes_apk_and_reports_progress(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "fetch_json", lambda url=None: _release())
    monkeypatch.setattr(updater, "_apk_dir", lambda: tmp_path)
    chunks = [b"APK" * 100, b"DATA" * 100, b""]
    monkeypatch.setattr(updater.urllib.request, "urlopen",
                        lambda req, timeout=None: _Resp(chunks))
    updater.check()
    assert updater.start_download()["ok"]
    for _ in range(100):
        if updater.status()["phase"] != "downloading":
            break
        time.sleep(0.02)
    st = updater.status()
    assert st["phase"] == "ready", st
    assert st["progress"] == 100
    assert Path(st["path"]).name == "PyLearn-0.9.0-arm64-v8a-debug.apk"
    assert Path(st["path"]).read_bytes() == b"APK" * 100 + b"DATA" * 100
    assert not list(tmp_path.glob("*.part"))


def test_download_rejects_foreign_url_and_reports_error(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "fetch_json", lambda url=None: _release())
    updater.check()
    r = updater.start_download("https://evil.example.com/x.apk")
    assert not r["ok"] and "白名单" in r["error"]
    assert updater.status()["phase"] == "idle"

    monkeypatch.setattr(updater, "_apk_dir", lambda: tmp_path)
    monkeypatch.setattr(updater.urllib.request, "urlopen",
                        lambda req, timeout=None: (_ for _ in ()).throw(OSError("boom")))
    assert updater.start_download()["ok"]
    for _ in range(100):
        if updater.status()["phase"] != "downloading":
            break
        time.sleep(0.02)
    assert updater.status()["phase"] == "error"
    assert "下载失败" in updater.status()["error"]


def test_install_on_desktop_points_to_release(monkeypatch):
    monkeypatch.setattr(updater.config, "is_android", lambda: False)
    r = updater.install()
    assert not r["ok"] and r["release_url"] == updater.RELEASE_PAGE


# ---- 路由 ---------------------------------------------------------------
def _req(base: str, method: str, path: str, payload: dict | None = None) -> dict:
    m = re.match(r"http://([^:]+):(\d+)", base)
    conn = http.client.HTTPConnection(m.group(1), int(m.group(2)), timeout=15)
    body = json.dumps(payload) if payload is not None else None
    conn.request(method, path, body=body,
                 headers={"Content-Type": "application/json"} if body else {})
    resp = conn.getresponse()
    data = json.loads(resp.read().decode("utf-8"))
    status = resp.status
    conn.close()
    assert status == 200
    return data


def test_update_api_routes(client, monkeypatch):
    monkeypatch.setattr(updater, "fetch_json", lambda url=None: _release())
    info = _req(client, "GET", "/api/update/check?force=1")
    assert info["ok"] and info["has_update"] and info["latest"] == "v0.9.0"
    assert _req(client, "GET", "/api/update/status")["phase"] == "idle"
    bad = _req(client, "POST", "/api/update/download", {"url": "http://127.0.0.1/x.apk"})
    assert not bad["ok"]
    assert not _req(client, "POST", "/api/update/install")["ok"]


# ---- 前端 / 打包 ---------------------------------------------------------
def test_upgrade_button_and_panel_exist():
    assert 'id="update-block"' in ME
    for ident in ("update-check", "update-download", "update-release",
                  "update-progress", "update-notes", "update-badge"):
        assert f'id="{ident}"' in ME
    assert "检查更新" in ME and "下载并安装" in ME
    assert "app_version" in ME and "release_url" in ME
    assert 'href="/me#update-block"' in INDEX          # 首页也有入口
    assert "检测更新 / 升级安装" in INDEX
    assert "function initUpdate()" in APP_JS and "initUpdate();" in APP_JS
    assert "/api/update/check?force=1" in APP_JS
    assert "/api/update/download" in APP_JS
    assert "/api/update/install" in APP_JS
    assert "/api/update/status" in APP_JS
    assert ".update-card {" in CSS and ".update-progress {" in CSS
    assert ".update-link {" in CSS
    # .btn 的 display 会盖掉 UA 的 [hidden]，必须全局兜住
    assert "[hidden] { display: none !important; }" in CSS


def test_api_routes_registered():
    for path in ("/api/update/check", "/api/update/status",
                 "/api/update/download", "/api/update/install"):
        assert path in SERVER
    assert "update_api" in SERVER


def test_android_installer_bridge_and_permission():
    assert "def install_apk(" in NATIVE
    assert "def update_apk_dir(" in NATIVE
    # FileProvider 的 authority 改成动态取包名了（换包名/多 App 共存时硬编码会失效），
    # 所以这里验的是「动态获取 + 拼接 .fileprovider」而不是某个固定字符串。
    assert "getPackageName" in NATIVE
    assert ".fileprovider" in NATIVE
    assert "application/vnd.android.package-archive" in NATIVE
    assert "FLAG_GRANT_READ_URI_PERMISSION" in NATIVE
    assert "runOnUiThread" in NATIVE
    assert "REQUEST_INSTALL_PACKAGES" in BUILD_SH
    assert 'VERSION = "${VER}"' in BUILD_SH


def test_text_clipping_fix():
    """顶栏不再吸附覆盖内容，body 不当滚动容器，加载时禁止恢复滚动位置。"""
    assert ".topbar {\n  position: relative;" in CSS
    assert "html { overflow-x: hidden; scroll-padding-top: var(--topbar-h); }" in CSS
    assert "body { overflow-x: clip; }" in CSS
    assert "history.scrollRestoration = 'manual'" in APP_JS
    assert "function initScrollTop()" in APP_JS and "initScrollTop();" in APP_JS
