"""用户数据目录（不写项目目录）。

桌面：`~/.local/share/pylearn/`（尊重 XDG_DATA_HOME）
Android：`$HOME/pylearn/`（Android 上 HOME 是 App 私有存储）
"""

from __future__ import annotations

import os
from pathlib import Path

from pylearn.config import detect_platform


def data_dir() -> Path:
    """返回可写的数据根目录，不存在则创建。

    平台差异：
    - Android：`$HOME/pylearn`（HOME 是 App 私有存储）
    - Windows：`%LOCALAPPDATA%\\pylearn`（Windows 惯例；旧版落在
      `~/.local/share/pylearn`，那里有数据就继续用，避免升级后进度丢失）
    - macOS / Linux：`$XDG_DATA_HOME` 或 `~/.local/share/pylearn`
    """
    if detect_platform() == "android":
        base = Path(os.environ.get("HOME", "/data/local/tmp")) / "pylearn"
    elif os.name == "nt":
        # Windows：优先 %LOCALAPPDATA%（用户级可写，且不进漫游配置）
        local = os.environ.get("LOCALAPPDATA")
        new = (Path(local) / "pylearn") if local else (Path.home() / "AppData" / "Local" / "pylearn")
        legacy = Path.home() / ".local" / "share" / "pylearn"
        # 兼容旧路径：新路径还没有、旧路径已经有数据 → 继续用旧的
        if not new.exists() and legacy.exists():
            try:
                has_data = any(legacy.iterdir())
            except OSError:
                has_data = False
            base = legacy if has_data else new
        else:
            base = new
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        root = Path(xdg) if xdg else Path.home() / ".local" / "share"
        base = root / "pylearn"
    base.mkdir(parents=True, exist_ok=True)
    return base


def db_path() -> Path:
    return data_dir() / "progress.db"


def settings_path() -> Path:
    return data_dir() / "settings.json"


def reports_dir() -> Path:
    path = data_dir() / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path
