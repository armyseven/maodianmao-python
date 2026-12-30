"""多科目题库 + 笔记的测试。

这三块是 0.1.2 的主要新增，每条都对应一个真实会出错的地方：
- 科目路由：题号前缀解析错会把 docker 的题丢给 Python 题库；
- 判分路径：概念题塞进 grader 会「全部判对」（grader 对空 stdout 跳过比对）；
- 笔记导出导入：必须能回环，否则用户导出一次就再也导不回来。
"""

from __future__ import annotations

import base64
import http.client
import json
import re
import threading

import pytest

from pylearn.bank import subjects
from pylearn.bank.concept import grade_concept


# ---------------------------------------------------------------- 工具
def _server():
    from pylearn.server import make_server

    httpd = make_server("127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def _req(port, method, path, payload=None, raw=False):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    body = json.dumps(payload) if payload is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    conn.request(method, path, body=body, headers=headers)
    resp = conn.getresponse()
    data = resp.read()
    status = resp.status
    ctype = resp.getheader("Content-Type") or ""
    conn.close()
    if raw:
        return status, ctype, data
    try:
        return status, ctype, json.loads(data.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return status, ctype, data.decode("utf-8", "replace")


@pytest.fixture()
def srv(data_dir):
    httpd, port = _server()
    yield port
    httpd.shutdown()
    httpd.server_close()


# ---------------------------------------------------------------- 科目
def test_subjects_registered():
    keys = {s["key"] for s in subjects.subjects()}
    assert {"py", "linux", "docker", "k8s", "driving"} <= keys


def test_every_subject_has_data():
    """每门科目都得真能出题 —— 注册了但数据文件缺失是最容易漏的。"""
    for s in subjects.subjects():
        mod = subjects.bank_of(s["key"])
        assert mod.total() > 0, f"{s['key']} 题量为 0"
        first = mod.stats()["stages"][0]["stage"]
        item = mod.sample(first, 1)[0]
        assert item["prompt"], f"{s['key']} 抽到的题为空"


def test_qid_prefix_roundtrip():
    assert subjects.split_qid("B1.print_hello.0000") == ("py", "B1.print_hello.0000")
    assert subjects.split_qid("docker:1.image_vs_container.0") == (
        "docker", "1.image_vs_container.0")
    assert subjects.join_qid("py", "B1.x.0") == "B1.x.0"
    assert subjects.join_qid("docker", "1.x.0") == "docker:1.x.0"


def test_unknown_subject_rejected():
    from pylearn.bank.core import BankError

    with pytest.raises(BankError):
        subjects.split_qid("nosuch:1.x.0")


# ---------------------------------------------------------------- 概念题判分
def test_concept_grading_not_all_correct():
    """这是最关键的一条：概念题不能全部判对。

    grader 对 expected_stdout 为空的题是跳过比对的，概念题没有 stdout，
    一旦走错路径就会「怎么答都对」。
    """
    mod = subjects.bank_of("docker")
    item = mod.get("1.image_vs_container.0")
    correct = item["answer"]
    wrong = str((int(correct) + 1) % len(item["options"]))

    assert grade_concept(item, correct)["ok"] is True
    assert grade_concept(item, wrong)["ok"] is False
    # 越界下标也不能算对
    assert grade_concept(item, "99")["ok"] is False
    # 非数字输入要给出明确提示而不是崩
    r = grade_concept(item, "abc")
    assert r["ok"] is False


def test_py_subject_still_uses_grader():
    """Python 题仍必须走代码判分（比对 stdout），不能被概念判分抢走。"""
    from pylearn.bank import core as pybank
    from pylearn.engine import grader

    item = pybank.get("B1.print_hello.0000")
    ex = pybank.to_exercise(item)
    assert grader.grade(ex, item["answer"])["ok"] is True
    assert grader.grade(ex, '"错误答案"')["ok"] is False


# ---------------------------------------------------------------- 多科目接口
def test_bank_subjects_api(srv):
    status, _, data = _req(srv, "GET", "/api/bank/subjects")
    assert status == 200
    keys = {s["key"] for s in data["data"]}
    assert {"py", "linux", "docker", "k8s", "driving"} <= keys


def test_bank_topics_per_subject(srv):
    status, _, data = _req(srv, "GET", "/api/bank/topics?subject=docker&stage=1")
    assert status == 200
    assert data["data"]["subject"] == "docker"
    assert data["data"]["topics"], "docker 第 1 章没有主题"
    assert all(t["goal"] and t["points"] for t in data["data"]["topics"])


def test_bank_draw_and_submit_docker(srv):
    """抽题 → 提交正确答案 → 必须判对。这条串起整条链路。"""
    _, _, data = _req(srv, "GET", "/api/bank/draw?subject=docker&stage=1&n=3")
    items = data["data"]
    assert len(items) == 3

    for it in items:
        status, _, r = _req(srv, "POST", "/api/bank/submit",
                            {"id": f"docker:{it['id']}", "answer": it["answer"]})
        assert status == 200, f"{it['id']} 提交返回 {status}: {r}"
        assert r["ok"] is True, f"{it['id']} 正确答案被拒：{r}"


def _wrong_answer(it: dict) -> str:
    """构造一个确定错误的答案。

    题型不固定：选择题要避开正确选项下标，填空题要给出一个不同的字符串。
    早期版本写死 `int(it["answer"]) + 1) % len(it["options"])`，
    遇到填空题就 KeyError —— 多科目后各章题型比例差别很大
    （K8s 第 1 章几乎全是填空），测试不能假定全是选择题。
    """
    if it["type"] == "choice" and it.get("options"):
        return str((int(it["answer"]) + 1) % len(it["options"]))
    return "___wrong___"


def test_bank_submit_wrong_answer_rejected(srv):
    _, _, data = _req(srv, "GET", "/api/bank/draw?subject=k8s&stage=1&n=1")
    it = data["data"][0]
    _, _, r = _req(srv, "POST", "/api/bank/submit",
                   {"id": f"k8s:{it['id']}", "answer": _wrong_answer(it)})
    assert r["ok"] is False


def test_drill_page_other_subject(srv):
    status, _, body = _req(srv, "GET", "/drill?subject=driving&stage=1&seed=1")
    assert status == 200
    assert "驾照刷题" in body


def test_practice_page_lists_all_subjects(srv):
    status, _, body = _req(srv, "GET", "/practice")
    assert status == 200
    for name in ("Python", "Linux", "Docker", "K8s", "驾照"):
        assert name in body, f"练习页缺少科目 {name}"


# ---------------------------------------------------------------- 笔记
def test_note_crud(srv):
    _, _, created = _req(srv, "POST", "/api/notes",
                         {"title": "测试笔记", "tags": "a,b"})
    nid = created["id"]
    assert nid

    _, _, got = _req(srv, "GET", f"/api/notes/get?id={nid}")
    assert got["data"]["title"] == "测试笔记"
    assert got["data"]["tag_list"] == ["a", "b"]

    _, _, upd = _req(srv, "PUT", "/api/notes",
                     {"id": nid, "title": "改过的标题", "body": "# 正文"})
    assert upd["data"]["title"] == "改过的标题"

    _, _, lst = _req(srv, "GET", "/api/notes")
    assert any(n["id"] == nid for n in lst["data"])

    _, _, _ = _req(srv, "DELETE", "/api/notes", {"id": nid})
    _, _, gone = _req(srv, "GET", f"/api/notes/get?id={nid}")
    assert gone["ok"] is False


def test_note_markdown_render():
    from pylearn.engine.notes import md_to_html

    html = md_to_html("# 标题\n\n**粗体** 和 `码`\n\n- a\n- b\n\n```\ncode\n```")
    assert "<h1>标题</h1>" in html
    assert "<strong>粗体</strong>" in html
    assert "<code>码</code>" in html
    assert "<ul>" in html and "<li>a</li>" in html
    assert "<pre><code" in html


def test_note_export_import_roundtrip(srv):
    """导出 zip 再导入，内容必须一致 —— 否则用户导出一次就回不来了。"""
    body = "# 我的笔记\n\n一些**内容**。\n\n- 甲\n- 乙\n"
    _, _, created = _req(srv, "POST", "/api/notes",
                         {"title": "回环测试", "body": body, "tags": "x"})
    nid = created["id"]

    status, ctype, raw = _req(srv, "GET", f"/api/notes/export?id={nid}&format=zip",
                              raw=True)
    assert status == 200
    assert "zip" in ctype

    b64 = base64.b64encode(raw).decode()
    _, _, imp = _req(srv, "POST", "/api/notes/import",
                     {"format": "zip", "content_base64": b64,
                      "filename": "回环测试.zip"})
    assert imp["ok"] is True, imp
    assert imp["data"]["title"] == "回环测试"
    assert imp["data"]["body"].strip() == body.strip()


def test_note_export_formats(srv):
    _, _, created = _req(srv, "POST", "/api/notes",
                         {"title": "格式测试", "body": "# 标题\n\n正文"})
    nid = created["id"]

    for fmt, needle in [("md", "title:"), ("html", "<h1>"), ("pdf", b"%PDF")]:
        status, _, raw = _req(srv, "GET", f"/api/notes/export?id={nid}&format={fmt}",
                              raw=True)
        assert status == 200, f"{fmt} 导出返回 {status}"
        if isinstance(needle, bytes):
            assert raw.startswith(needle), f"{fmt} 文件头不对"
        else:
            assert needle in raw.decode("utf-8", "replace"), f"{fmt} 内容不含 {needle}"


def test_note_attachment_upload(srv):
    _, _, created = _req(srv, "POST", "/api/notes", {"title": "带图笔记"})
    nid = created["id"]

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    _, _, up = _req(srv, "POST", "/api/notes/attachment",
                    {"id": nid, "name": "dot.png",
                     "data_base64": base64.b64encode(png).decode()})
    assert up["ok"] is True, up
    assert up["path"].endswith("dot.png")

    # 附件能被取回来
    status, _, raw = _req(srv, "GET", f"/notes-assets/{up['path']}", raw=True)
    assert status == 200
    assert raw == png

    # 不支持的类型要被拒
    _, _, bad = _req(srv, "POST", "/api/notes/attachment",
                     {"id": nid, "name": "evil.exe",
                      "data_base64": base64.b64encode(b"MZ").decode()})
    assert bad["ok"] is False


def test_note_attachment_path_traversal_blocked(srv):
    """附件路径不能逃出 assets 目录。"""
    from pylearn.engine.notes import resolve_attachment

    assert resolve_attachment("../../../../etc/passwd") is None
    assert resolve_attachment("notes/assets/../../etc/passwd") is None


def test_notes_page_renders(srv):
    status, _, body = _req(srv, "GET", "/notes", raw=True)
    assert status == 200
    assert "笔记" in body.decode("utf-8")


def test_note_pages_require_auth_none(srv):
    """不存在的笔记要 404，不能 500。"""
    status, _, _ = _req(srv, "GET", "/notes/doesnotexist", raw=True)
    assert status == 404


def test_note_detail_preview_is_rendered_not_escaped(srv):
    """编辑页的预览必须是渲染后的 HTML，不是转义后的源码。

    真实 bug：`md_to_html()` 返回的是已转义好的 HTML，但 Jinja 的 autoescape
    不知道，又转义了一次 —— 预览区显示 `<h1>标题</h1>` 而不是渲染后的标题。
    修法是在 pages.py 里用 Markup 包一层。
    """
    # 建一条笔记。_req 默认把响应解析成 dict，直接取 id
    status, _, data = _req(srv, "POST", "/api/notes",
                           payload={"title": "预览测试", "body": "# 一级标题\n\n正文"})
    assert status == 200, data
    nid = data["id"]

    status, _, page = _req(srv, "GET", f"/notes/{nid}", raw=True)
    assert status == 200
    text = page.decode("utf-8")
    assert "<h1>一级标题</h1>" in text, "预览区没有渲染 Markdown"
    assert "&lt;h1&gt;" not in text, "预览被转义成了源码"


# ---------------------------------------------------------------- UI
def test_index_shows_all_subjects(srv):
    status, _, body = _req(srv, "GET", "/", raw=True)
    text = body.decode("utf-8")
    assert status == 200
    assert "锚点猫-python" in text
    for name in ("Python", "Linux", "Docker", "K8s", "驾照"):
        assert name in text


def test_tabbar_has_notes(srv):
    _, _, body = _req(srv, "GET", "/", raw=True)
    text = body.decode("utf-8")
    assert 'href="/notes"' in text


def test_glass_css_present(srv):
    """液态玻璃变量必须在 CSS 里 —— 少一个变量整个按钮会没背景。"""
    _, _, css = _req(srv, "GET", "/static/app.css", raw=True)
    text = css.decode("utf-8")
    for var in ("--glass-bg", "--glass-blur", "--glass-shadow"):
        assert var in text
    assert "backdrop-filter" in text


def test_favicon_served(srv):
    status, ctype, raw = _req(srv, "GET", "/favicon.ico", raw=True)
    assert status == 200
    assert "icon" in ctype
    assert raw[:4] == b"\x00\x00\x01\x00"  # ICO 魔数
