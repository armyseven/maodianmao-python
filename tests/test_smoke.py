"""P1 冒烟：服务能起、路由能通、健康检查返回真实信息。"""

from __future__ import annotations

import http.client
import json
import re


def _get(base: str, path: str) -> tuple[int, str, str]:
    url = base + path
    match = re.match(r"http://([^:]+):(\d+)(.*)", url)
    host, port, rest = match.group(1), int(match.group(2)), match.group(3)
    conn = http.client.HTTPConnection(host, port, timeout=15)
    conn.request("GET", rest)
    resp = conn.getresponse()
    body = resp.read().decode("utf-8")
    status = resp.status
    ctype = resp.getheader("Content-Type") or ""
    conn.close()
    return status, ctype, body


def _post(base: str, path: str, payload: dict) -> dict:
    match = re.match(r"http://([^:]+):(\d+)(.*)", base + path)
    conn = http.client.HTTPConnection(match.group(1), int(match.group(2)), timeout=30)
    body = json.dumps(payload)
    conn.request("POST", match.group(3), body=body,
                 headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    data = json.loads(resp.read().decode("utf-8"))
    conn.close()
    return data


def test_health(client):
    status, ctype, body = _get(client, "/api/health")
    assert status == 200
    assert "application/json" in ctype
    data = json.loads(body)
    assert data["ok"] is True
    assert data["status"] == "ok"
    assert data["platform"] == "desktop"
    assert re.fullmatch(r"3\.12\.\d+", data["python"])
    assert data["stage_count"] == 10


def test_index_page_renders(client):
    status, ctype, body = _get(client, "/")
    assert status == 200
    assert "text/html" in ctype
    assert "锚点猫-python" in body
    # 首屏必须是服务端渲染的，课程树要在 HTML 里
    assert "L1-01" in body
    assert "hello, world" in body


def test_lesson_page(client):
    status, _, body = _get(client, "/learn/L1-01")
    assert status == 200
    assert "hello, world" in body
    assert "print" in body
    assert "是什么" in body and "为什么" in body and "你来写" in body


def test_unknown_lesson_404(client):
    status, _, _ = _get(client, "/learn/NOPE-99")
    assert status == 404


def test_bottom_tabs_have_routes(client):
    for path, needle in [("/", "锚点猫-python"), ("/practice", "刷题"),
                         ("/console", "控制台"), ("/me", "我的"),
                         ("/notes", "笔记")]:
        status, _, body = _get(client, path)
        assert status == 200, f"{path} 返回 {status}"
        assert needle in body


def test_report_pages(client):
    assert _get(client, "/report")[0] == 200
    status, ctype, body = _get(client, "/report/export.md")
    assert status == 200
    assert body.startswith("# 锚点猫-python · 学习报告")
    status, ctype, _ = _get(client, "/report/export.html")
    assert status == 200 and "text/html" in ctype


def test_static_assets(client):
    for path in ["/static/app.css", "/static/app.js", "/static/icons.svg"]:
        status, ctype, body = _get(client, path)
        assert status == 200, f"{path} 返回 {status}"
        assert body, f"{path} 内容为空"


def test_static_traversal_blocked(client):
    status, _, _ = _get(client, "/static/../pylearn/config.py")
    assert status == 404


def test_run_api_executes_real_python(client):
    data = _post(client, "/api/run", {"code": "print(1 + 1)"})
    assert data["ok"] is True
    assert data["stdout"] == "2\n"
    assert data["backend"] == "desktop"


def test_run_api_reports_error(client):
    data = _post(client, "/api/run", {"code": "print(undefined_name)"})
    assert data["ok"] is False
    assert "NameError" in data["stderr"]


def test_run_api_empty_code(client):
    data = _post(client, "/api/run", {"code": "   "})
    assert data["ok"] is False


def test_search_api(client):
    data = _get(client, "/api/search?q=print")[2]
    payload = json.loads(data)
    assert payload["ok"] is True
    assert isinstance(payload["data"], list)


def test_curriculum_api(client):
    payload = json.loads(_get(client, "/api/curriculum")[2])
    assert payload["ok"] is True
    assert len(payload["data"]) == 10


def test_code_is_highlighted_not_escaped(client):
    """高亮后的 <span class="tok-..."> 必须真的成为标签，而不是被转义成文字。

    这个 bug 真实出现过：highlight() 返回 HTML 字符串，Jinja autoescape 又转义
    了一次，手机上代码块直接显示 `<span class="tok-bi">print</span>`。
    """
    status, _, body = _get(client, "/learn/L1-01")
    assert status == 200
    assert '<span class="tok-bi">print</span>' in body
    assert "&lt;span class=\"tok-bi\"&gt;" not in body
    assert "tok-str" in body
