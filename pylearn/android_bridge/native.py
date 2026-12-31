"""Android 原生能力桥接（全部走 Chaquopy 的 dynamic_proxy，不改 Java 源码）。

为什么用 Python 而不用 Java
-------------------------
Briefcase 的 `create` 阶段会**整份覆盖** `src/main/java/org/beeware/android/`，
手改 MainActivity.java 活不过下一次构建（图标注入也是同一个道理）。
Chaquopy 的 `dynamic_proxy` 可以在 Python 里子类化 Android 类，零原生代码、
每次构建都自动生效。

解决三个在手机上完全失效的功能
-----------------------------
1. **文件选择无反应** —— `<input type="file">` 的文件选择器由
   `WebChromeClient.onShowFileChooser` 拉起。Toga 只设了 `WebViewClient`，
   没设 `WebChromeClient`，所以点击时没有任何回调，输入框永久沉默。
2. **导出无反应** —— 下载要 `WebView.setDownloadListener`。没有 listener，
   WebView 收到 `Content-Disposition: attachment` 时不知道该交给谁，直接丢弃。
3. **返回键直接退出** —— 没有判断 `canGoBack()`。Toga 注册了一个
   `OnBackPressedCallback` 但 `enabled=False`，等于没接管。

关于下载的实现选择
-----------------
没用 Android 的 `DownloadManager`：它要 `POST_NOTIFICATIONS` 权限、要把 URL
交给系统进程（127.0.0.1 在别的进程里指向的是那台手机自己，碰巧能通但很脆）。
这里改成在后台线程用 urllib 直接抓（我们自己的 HTTP 服务，同进程同端口），
写进 App 的外部私有目录 —— 不需要任何存储权限，用户也能在「文件」App 里找到。
"""

from __future__ import annotations

import os
import threading
import urllib.request
from pathlib import Path

#: 下载目录名（App 外部私有目录下，无需权限）
DOWNLOAD_DIR_NAME = "Downloads"


def _activity():
    """拿到当前 Activity。Toga 把它挂在 MainActivity.singletonThis 上。"""
    from org.beeware.android import MainActivity

    return MainActivity.singletonThis


def downloads_dir() -> Path:
    """下载落点：`<外部私有目录>/Downloads`。

    `getExternalFilesDir` 返回 `/sdcard/Android/data/<包名>/files/`，
    这个位置 **不需要 READ/WRITE_EXTERNAL_STORAGE 权限**，卸载时随之删除。
    """
    activity = _activity()
    if activity is None:
        return Path.home() / "Downloads"
    raw = activity.getExternalFilesDir("Downloads")
    path = Path(raw.getAbsolutePath()) if raw else Path(activity.getFilesDir().getAbsolutePath()) / "Downloads"
    path.mkdir(parents=True, exist_ok=True)
    return path


def update_apk_dir() -> Path:
    """APK 更新包落点：`<cache>/shared/`。

    必须和 `res/xml/file_paths.xml` 里的 `<cache-path name="shared" path="shared/"/>`
    一致 —— 系统安装器只能通过 FileProvider 的 content:// Uri 读这个文件，
    放到下载目录或私有数据目录会抛 "Failed to find configured root"。
    """
    activity = _activity()
    if activity is None:
        return Path.home() / "Downloads"
    cache = activity.getCacheDir()
    shared = Path(cache.getAbsolutePath()) / "shared"
    shared.mkdir(parents=True, exist_ok=True)
    # 上次中断留下的残包直接清掉，不留垃圾
    for old in shared.glob("*.apk.part"):
        try:
            old.unlink()
        except OSError:
            pass
    return shared


def can_install_packages() -> bool | None:
    """是否有「安装未知应用」授权。None = 非 Android 环境。

    ⚠️ 这是 Android 8+(API 26) 的**第二层**限制，和 APK 里声明
    REQUEST_INSTALL_PACKAGES 是两件事：
      · 声明权限   → 让本 App 有资格去请求这个开关（构建期）
      · 用户开开关 → 每个 App 默认关闭，必须用户手动打开一次（运行期）

    不开的话系统弹的是「Permission required / Allow from this source」，
    那个界面**没有安装按钮**，只有 Settings。实测表现就是
    「下载完了，弹一下又没了，装不上」。
    """
    try:
        from android.os import Build
        activity = _activity()
        if activity is None:
            return None
        if Build.VERSION.SDK_INT < 26:
            return True          # API 26 以下没有这个开关
        pm = activity.getPackageManager()
        return bool(pm.canRequestPackageInstalls())
    except Exception as exc:  # noqa: BLE001 —— 查不到就当已授权，让下一步去报错
        print(f"[android] 无法查询安装授权：{exc}")
        return True


def open_install_settings() -> bool:
    """跳到本 App 的「安装未知应用」设置页，让用户自己开开关。

    用 ACTION_MANAGE_UNKNOWN_APP_SOURCES + `package:<包名>`，
    这样打开的是**本 App 的那一页**，而不是列表页（少一次点击）。
    """
    from android.content import Intent
    from android.net import Uri
    from android.provider import Settings
    from java import dynamic_proxy
    from java.lang import Runnable

    activity = _activity()
    if activity is None:
        return False
    try:
        pkg = str(activity.getPackageName())
        intent = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse(f"package:{pkg}"))
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

        class _SettingsRunnable(dynamic_proxy(Runnable)):
            def run(self):
                try:
                    activity.startActivity(intent)
                except Exception as exc:  # noqa: BLE001
                    toast(f"无法打开设置：{exc}")

        activity.runOnUiThread(_SettingsRunnable())
        return True
    except Exception as exc:  # noqa: BLE001
        toast(f"无法打开设置：{exc}")
        return False


def install_apk(apk_path: str) -> bool:
    """调起系统安装器安装已下载的 APK。

    Android 7+ 不能再用 `file://` Uri（FileUriExposedException），必须走
    FileProvider；API 26+ 还会要求用户给本 App 开「安装未知应用」的开关，
    声明 REQUEST_INSTALL_PACKAGES 后由系统安装界面引导，代码侧无法代劳。

    `startActivity` 放主线程：Chaquopy 的 Python 线程不是 UI 线程，
    和 install() 里处理 WebView 时踩过的坑是同一个。
    """
    from android.content import Intent
    from androidx.core.content import FileProvider
    from java import dynamic_proxy
    from java.io import File
    from java.lang import Runnable

    activity = _activity()
    if activity is None:
        return False
    apk = File(apk_path)
    if not apk.exists():
        toast("安装包不存在，请重新下载")
        return False
    try:
        # ⚠️ FileProvider 的 authority 必须跟 applicationId 一致，不能写死：
        # 换包名（如 com.pylearn.pylearn → com.maodianmao.pylearn）后就坏了，
        # 表现为「导出 APK 后点安装没反应」。所以从 activity 动态取包名。
        pkg = str(activity.getPackageName())
        uri = FileProvider.getUriForFile(
            activity, f"{pkg}.fileprovider", apk)
        intent = Intent(Intent.ACTION_VIEW)
        intent.setDataAndType(uri, "application/vnd.android.package-archive")
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

        class _InstallRunnable(dynamic_proxy(Runnable)):
            def run(self):
                try:
                    activity.startActivity(intent)
                except Exception as exc:  # noqa: BLE001
                    toast(f"无法打开安装器：{exc}")

        activity.runOnUiThread(_InstallRunnable())
        return True
    except Exception as exc:  # noqa: BLE001
        toast(f"无法打开安装器：{exc}")
        return False


def toast(message: str) -> None:
    """弹一个 Android 原生 Toast。失败就静默 —— 提示不是关键路径。"""
    try:
        from android.widget import Toast
        from java import dynamic_proxy
        from java.lang import Runnable

        activity = _activity()
        if activity is None:
            return
        text = str(message)

        # ⚠️ 不能给 Handler.post 传 Python lambda —— Chaquopy 报
        #    "Cannot convert function object to java.lang.Runnable"。
        #    必须包一个 dynamic_proxy(Runnable)。
        class _ToastRunnable(dynamic_proxy(Runnable)):
            def run(self):
                try:
                    Toast.makeText(activity, text, Toast.LENGTH_LONG).show()
                except Exception as exc:  # noqa: BLE001
                    print(f"[android] Toast.show 失败：{exc}")

        activity.runOnUiThread(_ToastRunnable())
    except Exception as exc:  # noqa: BLE001
        print(f"[android] toast 失败：{exc}")


def _save_download(url: str, filename: str) -> None:
    """后台抓 URL 并存到下载目录。"""
    def worker() -> None:
        try:
            target = downloads_dir() / filename
            # 同名文件加序号，不覆盖用户已导出的东西
            stem, suffix = target.stem, target.suffix
            n = 1
            while target.exists():
                target = downloads_dir() / f"{stem}-{n}{suffix}"
                n += 1

            data = _fetch(url)
            target.write_bytes(data)
            toast(f"已保存：{target.name}\n{target.parent}")
        except Exception as exc:  # noqa: BLE001
            toast(f"保存失败：{exc}")

    threading.Thread(target=worker, name="pylearn-download", daemon=True).start()


def _fetch(url: str) -> bytes:
    """抓 URL 内容。支持三种协议。

    - `http(s)://` —— 正常 urllib 请求（我们自己的 HTTP 服务）
    - `data:`      —— base64 内联数据，直接解码
    - `blob:`      —— ⚠️ urllib **抓不了**。WebView 里 `URL.createObjectURL()`
      产生的 blob URL 只存在于渲染进程的内存里，原生层拿不到内容。
      实测日志：`下载 blob:http://127.0.0.1:8770/c1e12a1f... → ...pdf`
      但文件是空的。

      对 blob 的处理：从 URL 里解析出原始地址（`blob:http://host/uuid` 的
      `http://host/uuid` 部分）—— 但那只是 UUID，不是真路径。
      所以真正的修法在**前端**：导出时不要用 Blob URL，直接导航到导出 URL
      （见 app.js 的注释）。这里对 blob 只给一个明确报错，不再静默产出空文件。
    """
    if url.startswith("data:"):
        # data:application/pdf;base64,JVBERi0x...
        import base64
        header, _, payload = url.partition(",")
        if ";base64" in header:
            return base64.b64decode(payload)
        from urllib.parse import unquote_to_bytes

        return unquote_to_bytes(payload)

    if url.startswith("blob:"):
        raise ValueError(
            "WebView 的 blob URL 无法在原生层读取（内容在渲染进程内存里）。"
            "导出请直接导航到服务端 URL，不要先 fetch 成 Blob"
        )

    req = urllib.request.Request(url, headers={"User-Agent": "PyLearn/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def install(webview) -> bool:
    """给 WebView 装上文件选择、下载、返回键三件能力。

    幂等：同一个 WebView 只装一次。失败返回 False，不抛异常 ——
    顶多退回「功能不可用」，不该让整个 App 起不来。
    """
    if _activity() is None:
        return False          # 不是 Android 环境（桌面端）

    activity = _activity()

    # ⚠️ **所有 WebView 方法都必须在主线程调用**。
    #    直接调会抛
    #    "A WebView method was called on thread 'Thread-3'. All WebView methods
    #     must be called on the same thread."
    #    原因是 `install()` 在 `shell.py` 的后台线程里执行（等 Activity resume）。
    #    这里用 Handler(mainLooper).post 把安装动作丢回主线程。
    try:
        # 用 `activity.runOnUiThread`，**不用** `Handler(Looper.getMainLooper()).post`。
        #
        # 实测：Chaquopy 的 Python 线程模型让 `Handler.post` 里的回调仍然在
        # 原 Python 线程上执行（Thread-3），WebView 的 checkThread 照样拦。
        # `runOnUiThread` 是 Activity 提供的方法，会把 Runnable 真正切到主线程的
        # Looper 上执行，不受 Chaquopy 线程包装影响。
        from java import dynamic_proxy
        from java.lang import Runnable

        class _InstallRunnable(dynamic_proxy(Runnable)):
            def run(self):
                try:
                    _do_install(activity, webview)
                except Exception as exc:  # noqa: BLE001
                    print(f"[android] 原生桥接安装失败（非致命）：{exc}")

        activity.runOnUiThread(_InstallRunnable())
        return True
    except Exception as exc:  # noqa: BLE001
        # 拿不到 Looper（非 Android 环境）：直接原地装，失败就算了
        print(f"[android] 无法切主线程，尝试原地安装：{exc}")
        try:
            return _do_install(activity, webview)
        except Exception as exc2:  # noqa: BLE001
            print(f"[android] 原生桥接安装失败（非致命）：{exc2}")
            return False


def _do_install(activity, webview) -> bool:
    """真正执行安装。必须在主线程调用。"""
    try:
        # 拿到真正的 android.webkit.WebView。
        #
        # 传进来的是 Toga 的 WebView **接口对象**（toga.WebView），
        # 它的 `.native` 属性是 Toga 后端实现（toga_android.widgets.webview.WebView），
        # 真正的 Android WebView 在 `.native.native`。
        #
        # 层级：toga.WebView（接口）→ ._impl / .native（Toga 后端）→ .native（A_WebView）
        # 少剥一层就会报 "'WebView' object has no attribute 'setWebChromeClient'"
        # —— 因为 Toga 后端的 Python 类没有那个方法（它在 .native 上）。
        native = _unwrap_webview(webview)
        _install_file_chooser(native, activity)
        _install_download(native)
        _install_back(activity, native)
        print("[android] WebView 原生桥接已安装（文件选择 / 下载 / 返回键）")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[android] 原生桥接安装失败（非致命）：{exc}")
        return False


# --------------------------------------------------------------------------
# 1. 文件选择
# --------------------------------------------------------------------------
def _install_file_chooser(native, activity) -> None:
    """装上 WebChromeClient（文件选择器）。

    实现见 `chrome.py` —— 那里是 static_proxy，因为 WebChromeClient 是抽象类，
    `dynamic_proxy` 继承不了（会报 "is not a Java interface"）。
    """
    from pylearn.android_bridge.chrome import FileChooserClient

    native.setWebChromeClient(FileChooserClient())


# --------------------------------------------------------------------------
# 2. 下载
# --------------------------------------------------------------------------
def _install_download(native) -> None:
    """装上 DownloadListener（笔记导出）。实现见 `download.py`。"""
    from pylearn.android_bridge.download import SavingDownloadListener

    native.setDownloadListener(SavingDownloadListener())


def _filename_from(url: str, disposition: str | None, mimetype: str | None) -> str:
    """从 URL / Content-Disposition / MIME 推断文件名。"""
    import re
    from urllib.parse import unquote, urlparse

    if disposition:
        # filename*=UTF-8''xxx 优先（RFC 5987），其次 filename="xxx"
        m = re.search(r"filename\*\s*=\s*UTF-8''([^;]+)", disposition, re.I)
        if m:
            return unquote(m.group(1)).strip('"')
        m = re.search(r'filename\s*=\s*"?([^";]+)"?', disposition, re.I)
        if m:
            return m.group(1).strip()

    path = urlparse(url).path
    base = Path(unquote(path)).name
    if base and "." in base:
        return base

    ext = {
        "application/pdf": ".pdf",
        "text/markdown": ".md",
        "text/html": ".html",
        "application/zip": ".zip",
        "text/plain": ".txt",
    }.get((mimetype or "").split(";")[0].strip(), "")
    return (base or "download") + ext


# --------------------------------------------------------------------------
# 3. 返回键
# --------------------------------------------------------------------------
def _install_back(activity, webview) -> None:
    """双击返回退出：第一次返回上一页，到栈底再按一次才退出。

    用 AndroidX 的 OnBackPressedDispatcher 注册，**不要重写 onBackPressed** ——
    那要改 MainActivity，而 Briefcase 每次 create 都会覆盖它。

    Toga 自己也注册过一个 callback 但 enabled=False；我们再注册一个 enabled=True
    的，AndroidX 按「后注册优先」派发，所以会走我们的逻辑。
    """
    from androidx.activity import OnBackPressedDispatcherKt
    from java import dynamic_proxy
    from kotlin import Unit
    from kotlin.jvm.functions import Function1

    from pylearn.android_bridge import BackHandler

    handler = BackHandler()

    class BackCallback(dynamic_proxy(Function1)):
        def __init__(self):
            super().__init__()

        def invoke(self, callback):
            try:
                # 判定「能不能后退」用 **URL 而不是 canGoBack()**。
                #
                # 实测 canGoBack() 常驻 True —— WebView 加载首页后只要发生过任何
                # 导航（含 SPA 内的 hash 变化、iframe、预加载）历史栈就有内容，
                # 结果返回键永远只是 goBack()，永远退不出 App。
                #
                # 改成判断当前 URL 是否还在「应用首页」：在首页就说明用户已经在
                # 最外层，按返回键应该走退出流程。
                url = webview.getUrl() or ""
                at_root = _is_app_root(url)

                if not at_root and webview.canGoBack():
                    webview.goBack()
                    handler.reset()
                    return Unit.INSTANCE

                if handler.should_exit(can_go_back=False):
                    print("[android] 返回键：退出")
                    # finish() 只是「请求结束」，Activity 还要走完 onPause/onStop/
                    # onDestroy 才真正从栈里消失。移动端这个延迟通常几十毫秒，
                    # 但刚才测试时看到 3 秒后 App 还在前台 —— 原因是 finish()
                    # 之后 WebView 又抢回了焦点。这里补一个 moveTaskToBack 兜底：
                    # 它不销毁 Activity（下次启动快），但会立刻把 App 退到后台，
                    # 用户看到的效果就是「退出了」。
                    activity.finish()
                    try:
                        activity.moveTaskToBack(True)
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    toast("再按一次返回键退出")
            except Exception as exc:  # noqa: BLE001
                print(f"[android] 返回键处理失败：{exc}")
            return Unit.INSTANCE

    try:
        OnBackPressedDispatcherKt.addCallback(
            activity.getOnBackPressedDispatcher(),
            activity,
            True,          # enabled —— 关键，Toga 那个是 False
            BackCallback(),
        )
        print("[android] 返回键已接管（第一次返回上一页，第二次退出）")
    except Exception as exc:  # noqa: BLE001
        print(f"[android] 返回键接管失败：{exc}")


#: 这些路径算「应用首页」—— 到这儿再按返回键就该退出。
#: 注意 `/` 是首页，但 `/practice`、`/notes` 这些不是（它们还能回首页）。
ROOT_PATHS = ("/", "/index.html", "")


def _is_app_root(url: str) -> bool:
    """判断 URL 是不是应用首页（没有更外层可回）。"""
    if not url:
        return True
    try:
        from urllib.parse import urlparse

        path = urlparse(url).path or "/"
    except Exception:  # noqa: BLE001
        return False
    return path in ROOT_PATHS


def _unwrap_webview(webview):
    """从 Toga 的 WebView 一路剥到 android.webkit.WebView。

    兼容三种传入：
    - `toga.WebView` 接口对象 → `.native`（后端）→ `.native`（Android 视图）
    - Toga 后端对象         → `.native`
    - 已经是 Android WebView → 原样返回
    """
    # 实测层级（0.1.6 在真机上打印确认）：
    #   level0  toga.widgets.webview.WebView              ← 传进来的
    #   level1  toga_android.widgets.webview.WebView      ← ._impl
    #   level2  android.webkit.WebView                    ← ._impl.native  ★ 目标
    #
    # 只跟 `.native` 会停在 level1（Toga 后端对象没有 setWebChromeClient）。
    # 必须同时跟 `._impl` 和 `.native`。
    obj = webview
    seen = set()
    # 广度优先，最多 6 层 —— 足够覆盖任何包装组合，又不会无限循环
    queue = [webview]
    while queue:
        obj = queue.pop(0)
        if id(obj) in seen:
            continue
        seen.add(id(obj))
        if hasattr(obj, "setWebChromeClient") and hasattr(obj, "setDownloadListener"):
            return obj
        for attr in ("_impl", "native"):
            nxt = getattr(obj, attr, None)
            if nxt is not None and nxt is not obj and id(nxt) not in seen:
                queue.append(nxt)
    return obj


def toga_app():
    """拿到 Toga App 实例（start_activity 挂在上面）。

    名字不叫 `_app` 是因为 `chrome.py` 要 import 它，下划线开头容易被
    当成「模块私有」而误改。
    """
    import toga

    return toga.App.app._impl


# （诊断函数已移除：0.1.6 开发期用它定位过 WebView 包装层级问题，
#  结论已写进 `_unwrap_webview` 的注释里。）
