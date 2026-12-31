"""Android 上负责把 Toga WebView 拉起来；桌面端是空操作。

Toga 只在 Android 上作为「壳」存在 —— 真正的界面是 HTTP 服务渲染的 HTML。
之所以要 WebView 而不是直接显示原生控件，是因为课程内容是 HTML/CSS/JS，
重写一套原生界面等于把设计系统做两遍。

⚠️ Android 上有几条硬规矩（都踩过）：
1. **只能有一个窗口**：`toga.Window()` 会抛
   "Secondary windows cannot be created on Android"。必须用 `app.main_window`。
2. **startup 必须返回内容容器**：返回 None 会抛
   "Your app's startup method has not provided any content for your app's main
   window"。Toga 0.6 的契约是 startup 返回主窗口的内容，而不是手动设置 content。
3. **Toga 的 WebView 缺三个原生能力**：没有 WebChromeClient（文件选择无效）、
   没有 DownloadListener（下载无效）、OnBackPressedCallback 是 enabled=False
   （返回键直接退出）。见 `pylearn/android_bridge/native.py`。
"""

from __future__ import annotations

import threading

from pylearn import config


def serve_webview(url: str, title: str = config.APP_NAME) -> None:
    """在 Android 上打开全屏 WebView；桌面端直接返回。"""
    if config.detect_platform() != "android":
        return

    import toga  # type: ignore[import-not-found]  # 只在 Android bundle 里存在

    holder: dict = {}

    def _startup(app):
        # Android 上不能新建 Window，只能用模板创建的 main_window。
        # startup 必须把内容容器 return 出去，否则 Toga 抛 ValueError。
        app.main_window.title = title
        webview = toga.WebView(url=url)
        holder["webview"] = webview

        # WebView 的原生能力要等它真正挂到 Activity 上才能装：
        # 此时 _impl.native 已经存在（toga 的 WebView 在 __init__ 里就 create 了），
        # 但 Activity 的 dispatcher 要等 main_window 显示后可用。
        # 放到 on_gain_focus 之后的第一次空闲，用线程不阻塞 startup。
        def _attach():
            import time

            time.sleep(0.5)      # 等 Activity 完成 resume
            from pylearn import android_bridge

            android_bridge.install(webview)

        threading.Thread(target=_attach, name="pylearn-bridge", daemon=True).start()
        return webview

    # ⚠️ Toga 的签名是 App(name, app_id, ...) —— 第一个参数是**显示名**
    # （Android 的 About 菜单会把它当标题）。以前写成
    #   toga.App("com.pylearn.pylearn", title, ...)  # 旧包名
    # 结果顶部 ActionBar 右边出现 "About com.pylearn.pylearn"。
    toga.App(title, "com.maodianmao.pylearn", startup=_startup).main_loop()


def start_background(fn, name: str = "pylearn-http") -> threading.Thread:
    """把阻塞函数放到后台线程（Android 上主线程必须留给 UI）。"""
    thread = threading.Thread(target=fn, name=name, daemon=True)
    thread.start()
    return thread
