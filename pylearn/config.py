"""路径、端口与平台判定。

所有路径解析都收口在这里或 `pylearn.platform.paths`，业务代码禁止自己拼路径
（Android 上当前工作目录是只读的，见坑 8）。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "锚点猫"
#: 作者信息（显示在「我的 → 关于」和报告里）
AUTHOR = "armyseven"
AUTHOR_EMAIL = "army.seven@outlook.com"
AUTHOR_GITHUB = "https://github.com/armyseven"
#: 首页大标题。App 名是产品名（锚点猫），专栏名是内容分类（Python）。
COLUMN_NAME = "Python 修仙编程"
COLUMN_SUBTITLE = "十重境界，从第一个 print 到能独立写 200 行小项目。"

HOST = "127.0.0.1"
# ⚠️ 必须和旧 PyLearn（com.pylearn.pylearn）的 8770 错开。
# 两个 App 同时装到手机时，如果都用 8770，后启动的那个 WebView 会去连
# 对方已经占住的端口 —— 表现是「明明装了新包，界面上却是旧 App 的内容」。
# 8780 是「锚点猫」专用端口。
PORT = 8780

#: 代码执行超时（秒）
RUN_TIMEOUT = 10.0
#: 输出上限（字节），超出截断
MAX_OUTPUT_BYTES = 200 * 1024


def detect_platform() -> str:
    """返回 "android" 或 "desktop"。

    不能用 `platform.system()` —— Android 上它返回 "Linux"。
    """
    return "android" if hasattr(sys, "getandroidapilevel") else "desktop"


def is_android() -> bool:
    return detect_platform() == "android"


def project_root() -> Path:
    """项目根目录（包目录的上一级）。

    桌面：`101-learnpythonapk/`
    APK：`app/`（Briefcase 把 sources 摊到 bundle 根的 `app/` 下）
    """
    return Path(__file__).resolve().parent.parent


def curriculum_dir() -> Path:
    return project_root() / "data" / "curriculum"


def templates_dir() -> Path:
    return Path(__file__).resolve().parent / "templates"


def static_dir() -> Path:
    return Path(__file__).resolve().parent / "static"


def build_id() -> str:
    """打包时写入的构建号，没打包过就是 dev。

    为什么放在 `pylearn/build_info.py` 而不是根目录的 build_id.txt：
    Briefcase 只把 `sources` 里列出的**目录**打进 bundle，单个文件不会进去；
    把构建号写成包内模块，既进得去，导入也零成本。
    """
    try:
        from pylearn.build_info import BUILD_ID

        return BUILD_ID or "dev"
    except Exception:  # noqa: BLE001 —— 开发态没有这个模块
        return "dev"


def python_version() -> str:
    return sys.version.split()[0]


def interpreter_path() -> str:
    if is_android():
        return f"Chaquopy (Python {python_version()})"
    return os.path.realpath(sys.executable)
