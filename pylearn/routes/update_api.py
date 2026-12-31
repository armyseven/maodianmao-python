"""版本更新 API：检查 / 下载 / 进度 / 安装。

全部走 `engine.updater`，路由层只负责参数读取与 JSON 响应，不做网络 IO。
"""

from __future__ import annotations

from pylearn.engine import updater


def check(handler) -> None:
    force = (handler.query.get("force") or [""])[0] in ("1", "true", "yes")
    handler.send_json(updater.check(force=force))


def download(handler) -> None:
    body = handler.read_json()
    url = str(body.get("url") or "").strip()
    handler.send_json(updater.start_download(url or None))


def status(handler) -> None:
    handler.send_json(updater.status())


def install(handler) -> None:
    body = handler.read_json()
    path = str(body.get("path") or "").strip()
    handler.send_json(updater.install(path or None))


def open_settings(handler) -> None:
    """打开「安装未知应用」设置页。

    0.0.1.2 新增：Android 8+ 这个开关默认关闭，不打开的话系统只弹一个
    只有 Settings 按钮的提示框，用户以为「点了安装没反应」。
    """
    handler.send_json(updater.open_install_settings())
