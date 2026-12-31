"""路由分发：手写路由表，不引入任何 Web 框架。

FastAPI 在 Android 上装不上（pydantic-core 是 Rust 扩展，无 Android wheel），
uvicorn 会拉 uvloop/httptools（C 扩展，同样没有）。标准库是唯一可行路径。
"""

from __future__ import annotations

import gzip
import hashlib
import json
import mimetypes
import re
import threading
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections.abc import Callable
from urllib.parse import parse_qs, unquote, unquote_plus, urlparse

from pylearn import config
from pylearn.engine import progress
from pylearn.platform import paths
from pylearn.routes import (api, auth_api, calendar_routes, checkin_routes,
                             insights_routes, notes_api, pages, update_api,
                             web_routes)

ROUTES: list[tuple[str, re.Pattern, Callable[..., None]]] = [
    ("GET", re.compile(r"^/$"), pages.index),
    ("GET", re.compile(r"^/learn/(?P<lesson_id>[\w\-]+)$"), pages.lesson),
    ("GET", re.compile(r"^/practice$"), pages.practice),
    ("GET", re.compile(r"^/console$"), pages.console),
    ("GET", re.compile(r"^/me$"), pages.me),
    ("GET", re.compile(r"^/search$"), pages.search_page),
    ("GET", re.compile(r"^/notes$"), pages.notes),
    ("GET", re.compile(r"^/notes/(?P<note_id>[\w\-]+)$"), pages.note_detail),
    ("GET", re.compile(r"^/report$"), pages.report),
    ("GET", re.compile(r"^/report/export\.(?P<fmt>md|html)$"), pages.report_export),
    ("GET", re.compile(r"^/static/(?P<path>[\w./\-]+)$"), pages.static_file),
    ("GET", re.compile(r"^/favicon\.ico$"), pages.favicon),
    ("POST", re.compile(r"^/api/run$"), api.run),
    ("POST", re.compile(r"^/api/submit$"), api.submit),
    ("GET", re.compile(r"^/api/health$"), api.health),
    # ---- App 内版本更新（检测 → 下载 → 安装）----
    ("GET", re.compile(r"^/api/update/check$"), update_api.check),
    ("GET", re.compile(r"^/api/update/status$"), update_api.status),
    ("POST", re.compile(r"^/api/update/download$"), update_api.download),
    ("POST", re.compile(r"^/api/update/install$"), update_api.install),
    ("POST", re.compile(r"^/api/update/open-settings$"), update_api.open_settings),
    ("GET", re.compile(r"^/api/progress$"), api.progress_get),
    ("POST", re.compile(r"^/api/progress$"), api.progress_post),
    ("GET", re.compile(r"^/api/settings$"), api.settings_get),
    ("PUT", re.compile(r"^/api/settings$"), api.settings_put),
    ("GET", re.compile(r"^/api/search$"), api.search),
    ("GET", re.compile(r"^/api/curriculum$"), api.curriculum),
    ("GET", re.compile(r"^/api/bank/stats$"), api.bank_stats),
    ("GET", re.compile(r"^/api/bank/subjects$"), api.bank_subjects),
    ("GET", re.compile(r"^/api/bank/topics$"), api.bank_topics),
    ("GET", re.compile(r"^/api/bank/item$"), api.bank_item),
    ("GET", re.compile(r"^/api/bank/draw$"), api.bank_draw),
    ("POST", re.compile(r"^/api/bank/submit$"), api.bank_submit),
    ("GET", re.compile(r"^/drill$"), pages.drill),
    # ---- 签到 ----
    ("GET", re.compile(r"^/checkin$"), checkin_routes.page),
    ("GET", re.compile(r"^/api/checkin$"), checkin_routes.state),
    ("POST", re.compile(r"^/api/checkin/start$"), checkin_routes.start),
    ("POST", re.compile(r"^/api/checkin/end$"), checkin_routes.end),
    # ---- 笔记 ----
    ("GET", re.compile(r"^/api/notes$"), notes_api.list_notes),
    ("POST", re.compile(r"^/api/notes$"), notes_api.create_note),
    ("GET", re.compile(r"^/api/notes/get$"), notes_api.get_note),
    ("PUT", re.compile(r"^/api/notes$"), notes_api.update_note),
    ("DELETE", re.compile(r"^/api/notes$"), notes_api.delete_note),
    ("POST", re.compile(r"^/api/notes/attachment$"), notes_api.upload_attachment),
    ("GET", re.compile(r"^/api/notes/export$"), notes_api.export_note),
    # 导出落盘：前端把 base64 POST 过来，Python 直接写文件。
    # 绕开 Android WebView 的 blob 下载管线（那条路拿不到内容）。
    ("POST", re.compile(r"^/api/notes/save$"), notes_api.save_export),
    ("POST", re.compile(r"^/api/notes/import$"), notes_api.import_note),
    ("GET", re.compile(r"^/notes-assets/(?P<path>[\w./\-]+)$"), notes_api.attachment_file),
    # ---- 账号（登录/注册/强度/会话）----
    ("GET", re.compile(r"^/login$"), auth_api.login_page),
    ("GET", re.compile(r"^/api/auth/status$"), auth_api.status),
    ("GET", re.compile(r"^/api/auth/strength$"), auth_api.strength),
    ("GET", re.compile(r"^/api/auth/me$"), auth_api.me),
    ("GET", re.compile(r"^/api/auth/suggest$"), auth_api.suggest),
    ("POST", re.compile(r"^/api/auth/register$"), auth_api.register),
    ("POST", re.compile(r"^/api/auth/login$"), auth_api.login),
    ("POST", re.compile(r"^/api/auth/logout$"), auth_api.logout),
    ("POST", re.compile(r"^/api/auth/password$"), auth_api.change_password),
    # ---- 在线教程（菜鸟教程 / 鸟哥私房菜）----
    ("GET", re.compile(r"^/web$"), web_routes.index),
    ("GET", re.compile(r"^/web/(?P<site>runoob|vbird)$"), web_routes.site_index),
    # 正文页：path 可以带多层目录和 .php/.html 后缀
    ("GET", re.compile(r"^/web/(?P<site>runoob|vbird)/(?P<path>.+)$"), web_routes.page),
    # ---- 提醒 / 薄弱点 / 复习计划 ----
    ("GET", re.compile(r"^/reminder$"), insights_routes.reminder_page),
    ("POST", re.compile(r"^/reminder/add$"), insights_routes.reminder_add),
    ("POST", re.compile(r"^/reminder/done$"), insights_routes.reminder_done),
    ("POST", re.compile(r"^/reminder/dismiss$"), insights_routes.reminder_dismiss),
    ("POST", re.compile(r"^/reminder/dismiss-all$"), insights_routes.reminder_dismiss_all),
    ("POST", re.compile(r"^/reminder/del$"), insights_routes.reminder_del),
    ("GET", re.compile(r"^/insights$"), insights_routes.insights_page),
    ("POST", re.compile(r"^/insights/review$"), insights_routes.review_submit),
    ("POST", re.compile(r"^/insights/review-clear$"), insights_routes.review_clear),
    # ---- 万年历 ----
    ("GET", re.compile(r"^/calendar$"), calendar_routes.page),
    ("POST", re.compile(r"^/calendar/note/add$"), calendar_routes.note_add),
    ("POST", re.compile(r"^/calendar/note/del$"), calendar_routes.note_del),
]



class Server(ThreadingHTTPServer):
    """每请求一线程。队列要开大：Android WebView 一次会并发拉 4–6 个静态资源。"""

    daemon_threads = True
    request_queue_size = 128
    allow_reuse_address = True


# ---- gzip 结果缓存 ------------------------------------------------------
# app.css 170KB 每次请求都重新压缩要 ~25ms（compresslevel=6）。
# 按内容哈希做键：同一个 body 只压一次，之后直接返回缓存的字节。
# 用 sha1 而不是 id() 是因为 body 每次都是新 bytes 对象（read_bytes 会新建）。
# 容量上限 64 条，超了直接不缓存（LRU 的复杂度在这里不值得）。
_gzip_cache: dict[str, bytes] = {}


def _gzip_cached(body: bytes) -> bytes:
    key = hashlib.sha1(body).hexdigest()
    hit = _gzip_cache.get(key)
    if hit is not None:
        return hit
    packed = gzip.compress(body, compresslevel=6)
    if len(_gzip_cache) < 64:
        _gzip_cache[key] = packed
    return packed


class Handler(BaseHTTPRequestHandler):
    server_version = "FanRenXiuxianzhuan/0.1.9"
    protocol_version = "HTTP/1.1"

    # ---- 基础响应 -------------------------------------------------
    # 只有文本类才值得压缩（二进制已被压缩过，再压纯浪费 CPU）
    _COMPRESSIBLE = (
        "text/", "application/json", "application/javascript",
        "application/x-javascript", "application/xml", "image/svg+xml",
    )
    # 小于这个体积不压缩：gzip 头 + 压缩开销可能比省下的大小还大
    _COMPRESS_MIN_BYTES = 1024

    def _accepts_gzip(self) -> bool:
        return "gzip" in (self.headers.get("Accept-Encoding") or "").lower()

    def _send(self, status: int, body: bytes, content_type: str,
              extra: dict | None = None) -> None:
        extra = dict(extra or {})

        # gzip：真机（4G）上首屏三个资源 252KB → 约 60KB，省 75% 传输时间。
        # 本地回环看不出差别（几十毫秒），但手机上是实打实的秒级差异。
        if (len(body) >= self._COMPRESS_MIN_BYTES
                and content_type.startswith(self._COMPRESSIBLE)
                and self._accepts_gzip()):
            body = _gzip_cached(body)
            extra["Content-Encoding"] = "gzip"
            # Vary 必须有：否则代理/WebView 缓存会把未压缩版当通用版返回
            extra.setdefault("Vary", "Accept-Encoding")

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        # ⚠️ 默认 no-store，但**不能无条件写死**：静态资源要长期缓存
        # （否则每次切 Tab 都重传 3550 行 CSS + 1278 行 JS，表现为「很卡」）。
        # 这里先写默认值，如果调用方在 extra 里指定了 Cache-Control，
        # 就用调用方的覆盖 —— 否则会同时发两个 Cache-Control 头，
        # 浏览器以第一个（no-store）为准，调用方的缓存策略等于没写。
        self.send_header("Cache-Control",
                         extra.pop("Cache-Control", "no-store"))
        self.send_header("Connection", "close")   # Android WebView 对 keep-alive 处理不稳
        # 会话滑动续期：handler 上挂了 _renew_token 就重发 Cookie。
        # 延迟 import 避免和 routes 循环依赖；放在这里是因为所有响应都会过 _send。
        renew = getattr(self, "_renew_token", None)
        if renew and "Set-Cookie" not in extra:
            from pylearn.routes.auth_api import COOKIE, COOKIE_MAX_AGE

            extra["Set-Cookie"] = (f"{COOKIE}={renew}; Path=/;"
                                   f" Max-Age={COOKIE_MAX_AGE};"
                                   " HttpOnly; SameSite=Lax")
        for key, value in extra.items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        self.close_connection = True

    def send_json(self, payload: dict, status: int = 200,
                  extra: dict | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8",
                   dict(extra or {}))

    def send_html(self, html: str, status: int = 200,
                  extra: dict | None = None) -> None:
        self._send(status, html.encode("utf-8"), "text/html; charset=utf-8",
                   dict(extra or {}))

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def read_form(self) -> dict:
        """解析 HTML 表单提交（application/x-www-form-urlencoded）。

        为什么不用 multipart：日历页的表单只有短文本，urlencoded 足够。
        multipart 要处理 boundary、文件名、二进制，为了几个字段不值得。
        返回值是「同名多值取最后一个」的扁平 dict，够用。
        """
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        ctype = (self.headers.get("Content-Type") or "").lower()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return {}
        if "multipart/form-data" in ctype:
            # 没做 multipart 解析：日历页不传文件，用不到
            return {}
        out: dict[str, str] = {}
        for pair in text.split("&"):
            if not pair:
                continue
            k, _, v = pair.partition("=")
            if k:
                out[unquote_plus(k)] = unquote_plus(v)
        return out


    def log_message(self, format: str, *args) -> None:  # noqa: A002 —— 必须与基类同名
        """静音：日志交给 App 自己的控制台，不走 stderr。"""
        return

    # ---- 分发 -----------------------------------------------------
    def _dispatch(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        self.query = parse_qs(parsed.query)
        self.path_only = path

        if path.startswith("/static/"):
            pages.static_file(self, path[len("/static/"):])
            return

        for method, pattern, handler in ROUTES:
            if method != self.command:
                continue
            match = pattern.match(path)
            if match:
                try:
                    handler(self, **match.groupdict())
                except Exception as exc:  # 兜底：不把栈丢给用户，也不静默
                    self.send_json({"ok": False, "error": f"服务器错误：{exc}"}, 500)
                return

        self.send_json({"ok": False, "error": "页面不存在"}, 404)

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch()

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch()

    def do_PUT(self) -> None:  # noqa: N802
        self._dispatch()

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch()

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch()


def make_server(host: str = config.HOST, port: int = config.PORT) -> ThreadingHTTPServer:
    """创建服务器（不启动），方便测试里直接拿到 socket。"""
    from pylearn.engine import (auth, calendar_lunar, checkin, insights,
                                notes, reminder)

    paths.data_dir()
    progress.init()
    checkin.init()
    calendar_lunar.init()
    reminder.init()
    insights.init()
    notes.init()
    auth.init()          # users 表（登录/注册用）
    return Server((host, port), Handler)


def _warmup() -> None:
    """把「首次请求才触发」的一次性开销提前付掉。

    实测（Windows，0.3.1 代码，冷启动后第一个请求）：
      subjects()          1194ms  ← 最大头：要 import 9 个科目生成器并构建题库
      mimetypes 注册表     328ms   ← Windows 首次 guess_type 才读注册表
      jinja2 首次渲染       31ms
    加完首页首请求 1319ms → 约 60ms。

    为什么放在 serve() 而不是 __main__：
      Android 端由 Briefcase 直接调 serve()，测试脚本也直接调 serve()，
      只有这里能覆盖所有入口。

    失败不抛：预热只是提速，真出问题会在第一个请求里暴露。
    """
    import mimetypes

    mimetypes.guess_type("warmup.css")
    mimetypes.guess_type("warmup.js")

    # 最大头：科目清单要 import 每个科目对应的生成器模块并构建题库
    try:
        from pylearn.bank import subjects as _subjects
        _subjects.subjects()
    except Exception:
        pass

    # 课程树：读 10 个 stage-*.json + 题库 json
    try:
        from pylearn.curriculum import loader as _loader
        _loader.load_all()
    except Exception:
        pass

    # 模板：触发 jinja2 import + 编译首页（不渲染，避免依赖请求上下文）
    try:
        from pylearn.templating import env as _env
        _env().get_template("index.html")
    except Exception:
        pass


def serve(host: str = config.HOST, port: int = config.PORT) -> None:
    """起服务。Android 上在后台线程跑，前台交给 Toga WebView。"""
    from pylearn.platform import shell

    _warmup()
    httpd = make_server(host, port)
    url = f"http://{host}:{port}/"
    print(f"锚点猫 已启动：{url}")

    if config.detect_platform() == "android":
        shell.start_background(httpd.serve_forever)
        shell.serve_webview(url)
    else:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
