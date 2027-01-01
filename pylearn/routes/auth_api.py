"""账号相关接口。

所有接口都返回 `{"ok": true, ...}` 或 `{"ok": false, "error": "..."}`，
和项目里其他 API 保持一致。

安全约定：
- 密码只做哈希后入库，任何接口、任何日志都不输出密码
- 登录失败统一说「用户名或密码不正确」，不区分是用户不存在还是密码错
- 会话用 HMAC token（存在 Cookie），不引 JWT 依赖
"""

from __future__ import annotations

import json
from http.cookies import SimpleCookie

from pylearn.engine import auth

COOKIE = "pylearn_session"
#: Cookie 有效期（秒）。和 auth.SESSION_TTL_MINUTES 保持一致 ——
#: 空闲 5 分钟就要求重新登录。
COOKIE_MAX_AGE = auth.SESSION_TTL_MINUTES * 60


def _body(handler) -> dict:
    """读 JSON body，坏 JSON 不当成异常抛给上层。"""
    try:
        return handler.read_json() or {}
    except Exception:  # noqa: BLE001
        return {}


def _cookies(handler) -> SimpleCookie:
    jar = SimpleCookie()
    raw = (getattr(handler, "headers", {}) or {}).get("Cookie") or ""
    if raw:
        try:
            jar.load(raw)
        except Exception:  # noqa: BLE001
            pass
    return jar


def current_user(handler) -> dict | None:
    """从 Cookie 解出当前用户。任何异常都当未登录。

    顺便做**滑动续期**：token 快过期时（剩余 < 2 分钟）生成新的，
    挂到 handler._renew_token 上，server 会在这次响应里重发 Cookie。
    这样连续使用时不会被踢，但只要空闲超过 5 分钟就必须重新登录。
    """
    jar = _cookies(handler)
    morsel = jar.get(COOKIE)
    if not morsel:
        return None
    uid = auth.verify_token(morsel.value)
    if not uid:
        return None
    if auth.should_renew(morsel.value):
        try:
            handler._renew_token = auth.issue_token(uid)
        except Exception:  # noqa: BLE001 —— 续期失败不影响本次请求
            pass
    return auth.user_by_id(uid)


def _cookie_header(token: str, *, max_age: int | None = None) -> dict:
    """构造 Set-Cookie 头（交给 send_json 的 extra 参数下发）。

    HttpOnly：JS 读不到，XSS 偷不走。
    SameSite=Lax：只监听 127.0.0.1，防 CSRF 够用。
    刻意不加 Secure：本机是 http://127.0.0.1，加 Secure 浏览器会直接丢 Cookie。
    """
    age = COOKIE_MAX_AGE if max_age is None else max_age
    return {"Set-Cookie": f"{COOKIE}={token}; Path=/; Max-Age={age};"
                          " HttpOnly; SameSite=Lax"}


def _set_cookie(handler, token: str) -> dict:
    return _cookie_header(token)


def _clear_cookie(handler) -> dict:
    return _cookie_header("", max_age=0)


# ==========================================================================
# 接口
# ==========================================================================
def status(handler) -> None:
    """GET /api/auth/status —— 当前登录状态（导航栏要用）。"""
    user = current_user(handler)
    handler.send_json({"ok": True, "data": {
        "logged_in": bool(user),
        "user": user,
        "min_length": auth.MIN_LENGTH,
    }})


def strength(handler) -> None:
    """GET /api/auth/strength?password=xxx&username=yyy —— 实时强度反馈。

    ⚠️ 密码走 query string 会进访问日志。但这个服务只监听 127.0.0.1，
    日志也只在本机；真正的登录仍然走 POST body。
    """
    q = getattr(handler, "query", {}) or {}

    def one(key: str) -> str:
        v = q.get(key) or [""]
        return v[0] if isinstance(v, list) else str(v)

    handler.send_json({"ok": True, "data": auth.password_strength(one("password"),
                                                                one("username"))})


def register(handler) -> None:
    """POST /api/auth/register  {username, password, display_name}"""
    body = _body(handler)
    try:
        user = auth.create_user(
            username=str(body.get("username", "")),
            password=str(body.get("password", "")),
            display_name=str(body.get("display_name", "")),
        )
    except auth.AuthError as exc:
        handler.send_json({"ok": False, "error": str(exc)}, 400)
        return

    # 注册完直接登录
    handler.send_json({"ok": True, "data": user},
                      extra=_set_cookie(handler, auth.issue_token(user["id"])))


def login(handler) -> None:
    """POST /api/auth/login  {username, password}"""
    body = _body(handler)
    try:
        user = auth.authenticate(str(body.get("username", "")),
                                 str(body.get("password", "")))
    except auth.AuthError as exc:
        handler.send_json({"ok": False, "error": str(exc)}, 401)
        return

    handler.send_json({"ok": True, "data": user},
                      extra=_set_cookie(handler, auth.issue_token(user["id"])))


def logout(handler) -> None:
    """POST /api/auth/logout"""
    handler.send_json({"ok": True}, extra=_clear_cookie(handler))


def me(handler) -> None:
    """GET /api/auth/me

    ⚠️ 结构必须和 /api/auth/status 一致：user 放在 `data.user` 里。
    原来这里直接 `{"data": user}`，两个接口层级不同，前端读一次踩一次坑
    （第一版账号区块读 data.display_name 永远拿不到，就是因为这个）。
    """
    user = current_user(handler)
    if not user:
        handler.send_json({"ok": False, "error": "未登录"}, 401)
        return
    handler.send_json({"ok": True, "data": {"logged_in": True, "user": user}})


def change_password(handler) -> None:
    """POST /api/auth/password  {old, new}"""
    user = current_user(handler)
    if not user:
        handler.send_json({"ok": False, "error": "未登录"}, 401)
        return
    body = _body(handler)
    try:
        auth.change_password(user["id"], str(body.get("old", "")),
                             str(body.get("new", "")))
    except auth.AuthError as exc:
        handler.send_json({"ok": False, "error": str(exc)}, 400)
        return
    # 改完密码重新签发会话
    handler.send_json({"ok": True},
                      extra=_set_cookie(handler, auth.issue_token(user["id"])))


def suggest(handler) -> None:
    """GET /api/auth/suggest —— 给一个满足强度的随机密码（注册页用）。"""
    handler.send_json({"ok": True, "data": {
        "password": auth.generate_password(16),
        "check": auth.password_strength(auth.generate_password(16))["level"],
    }})


# ==========================================================================
# 页面
# ==========================================================================
def login_page(handler) -> None:
    """GET /login —— 登录/注册页。

    `?welcome=1` 表示「首次启动引导」：页面会多一句问候 + 「先逛逛」按钮。
    从「我的」点进来的老用户不带这个参数，不显示跳过出口。
    """
    from pylearn.routes.pages import _base, render, subjects_list

    qs = (getattr(handler, "path", "") or "").split("?", 1)
    welcome = len(qs) > 1 and "welcome=1" in qs[1]

    handler.send_html(render("login.html", **_base(
        handler,
        active="login",
        logged_in=bool(current_user(handler)),
        min_length=auth.MIN_LENGTH,
        max_failed=auth.MAX_FAILED,
        welcome=welcome,
        subjects_list=subjects_list(),
    )))


def require_login(handler) -> bool:
    """给其他页面用：未登录就发 401（页面则跳转）。"""
    if current_user(handler):
        return True
    handler.send_json({"ok": False, "error": "请先登录"}, 401)
    return False
