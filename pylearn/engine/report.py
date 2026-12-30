"""学习报告：导出 Markdown / 独立 HTML。

报告不依赖任何模板引擎之外的东西，HTML 走 Jinja2 渲染一份完整文档
（不引用 app.css，方便单文件分享）。
"""

from __future__ import annotations

from pathlib import Path

from pylearn.curriculum import loader
from pylearn.engine import progress
from pylearn.platform import paths

HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>锚点猫-python · 学习报告</title>
<style>
  body { font-family: -apple-system, "PingFang SC", "Noto Sans CJK SC", sans-serif;
         margin: 32px auto; max-width: 720px; padding: 0 20px; color: #1A1D22; line-height: 1.7; }
  h1 { font-size: 22px; }
  table { border-collapse: collapse; width: 100%; font-size: 14px; }
  th, td { border-bottom: 1px solid #E3E5E9; padding: 8px 10px; text-align: left; }
  th { color: #5F6672; font-weight: 600; }
  .muted { color: #5F6672; font-size: 13px; }
</style>
</head>
<body>
<h1>锚点猫-python · 学习报告</h1>
<p class="muted">生成时间：{{ generated }}　·　平台：{{ platform }}</p>
<p class="muted">作者：armyseven　·　army.seven@outlook.com</p>
<table>
<tr><th>阶段</th><th>课时</th><th>状态</th><th>得分</th></tr>
{% for row in rows %}
<tr><td>L{{ row.stage }}</td><td>{{ row.title }}</td><td>{{ row.status }}</td><td>{{ row.score }}</td></tr>
{% endfor %}
</table>
<h2>错题</h2>
{% if wrong %}
<ul>{% for w in wrong %}<li>{{ w.prompt }} —— {{ w.your_answer }}</li>{% endfor %}</ul>
{% else %}
<p class="muted">暂无错题。</p>
{% endif %}
</body>
</html>
"""


def build(stages: list | None = None) -> dict:
    stages = stages or loader.load_all()
    records = progress.all_progress()
    rows = []
    for stage in stages:
        for lesson in stage.lessons:
            rec = records.get(lesson.id, {})
            rows.append({
                "stage": stage.stage,
                "id": lesson.id,
                "title": lesson.title,
                "status": rec.get("status", "todo"),
                "score": rec.get("score", 0),
                "max_score": lesson.max_score,
            })
    return {
        "generated": progress.now(),
        "platform": __import__("pylearn.config", fromlist=["config"]).detect_platform(),
        "rows": rows,
        "wrong": progress.list_wrong(),
        "summary": progress.summary(),
    }


def to_markdown(data: dict) -> str:
    lines = [
        "# 锚点猫-python · 学习报告",
        "",
        f"- 生成时间：{data['generated']}",
        f"- 平台：{data['platform']}",
        f"- 已完成：{data['summary']['done_lessons']} 课时",
        f"- 累计得分：{data['summary']['total_score']}",
        "",
        "| 阶段 | 课时 | 状态 | 得分 |",
        "|---|---|---|---|",
    ]
    status_map = {"done": "已完成", "doing": "学习中", "todo": "未开始"}
    for row in data["rows"]:
        lines.append(
            f"| L{row['stage']} | {row['title']} | "
            f"{status_map.get(row['status'], row['status'])} | "
            f"{row['score']}/{row['max_score']} |"
        )
    lines += ["", "## 错题", ""]
    if data["wrong"]:
        for item in data["wrong"]:
            lines.append(f"- {item['prompt']} —— 你的答案：{item['your_answer']}")
    else:
        lines.append("暂无错题。")
    return "\n".join(lines) + "\n"


def to_html(data: dict) -> str:
    from jinja2 import Environment

    env = Environment(autoescape=True)
    return env.from_string(HTML_TEMPLATE).render(**data)


def export(fmt: str = "md", stages: list | None = None) -> Path:
    data = build(stages)
    target = paths.reports_dir()
    target.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        path = target / "report.html"
        path.write_text(to_html(data), encoding="utf-8")
    else:
        path = target / "report.md"
        path.write_text(to_markdown(data), encoding="utf-8")
    return path
