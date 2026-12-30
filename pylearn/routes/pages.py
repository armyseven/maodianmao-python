"""页面路由（SSR）。首屏必须服务端渲染，不能靠 JS 拉数据。"""

from __future__ import annotations

from pylearn import config
from pylearn.curriculum import loader
from pylearn.engine import progress, updater
from pylearn.templating import render

#: 静态资源破缓存用的时间戳（服务启动时刻）
STATIC_CACHE_BUST = __import__("time").time().__int__()


def subjects_list() -> list[dict]:
    """科目清单。单独包一层：模板里要用，但不想让 pages 顶层 import 整个题库
    （题库会读 JSON 数据文件，首屏不该为它付这笔开销）。"""
    from pylearn.bank import subjects

    return subjects.subjects()



THEME_KEYS = {"dark", "light", "celadon", "indigo", "graphite"}


def _theme_from_cookie(handler) -> str:
    """从 Cookie 读当前主题（白名单校验）。

    ⚠️ 必须**在 SSR 阶段**把主题写进 <html data-theme>，不能只靠 app.js。
    原来 base.html 硬编码 `data-theme="dark"`，然后 initTheme() 在 JS 里
    读 localStorage 再改 —— 用户选了浅色主题时，每切一次标签都会先渲染成
    深色、JS 加载后才切成浅色，表现为「切换标签会变色闪一下」。
    服务端渲染正确主题 = 首帧就对，零闪烁。
    """
    if handler is None:
        return "dark"
    cookie = getattr(handler, "headers", {}).get("Cookie") or ""
    for part in cookie.split(";"):
        key, _, value = part.strip().partition("=")
        if key == "pylearn.theme" and value in THEME_KEYS:
            return value
    return "dark"


def _base(handler=None, **extra) -> dict:
    stages = loader.load_all()
    ctx = {
        "theme": _theme_from_cookie(handler),
        "stages": stages,
        "records": progress.all_progress(),
        "platform": config.detect_platform(),
        "build_id": config.build_id(),
        "python_version": config.python_version(),
        "interpreter": config.interpreter_path(),
        "app_name": config.APP_NAME,
        "author": config.AUTHOR,
        "author_email": config.AUTHOR_EMAIL,
        "author_github": config.AUTHOR_GITHUB,
        "column_name": config.COLUMN_NAME,
        "column_subtitle": config.COLUMN_SUBTITLE,
        "static_v": STATIC_CACHE_BUST,
        # 「我的 → 版本更新」首屏要显示当前版本与发布页链接，不能等 JS 拉数据
        "app_version": updater.current_version(),
        "release_url": updater.RELEASE_PAGE,
        "active": "",
        # 打开 App 时弹的到期提醒。放在 _base 里是因为每个页面都会走它 ——
        # 用户在首页、打卡页、课程页都能看到，不用"必须先打开提醒页"。
        # 只取 20 条：一次弹太多反而没人看。
        "due_reminders": _due_reminders(),
    }
    ctx.update(extra)
    return ctx


def _due_reminders() -> list[dict]:
    """当前到期的提醒。查表失败不能拖垮整个页面 —— 返回空列表降级。"""
    try:
        from pylearn.engine import reminder
        return reminder.due(limit=20)
    except Exception:
        return []


def index(handler) -> None:
    stages = loader.load_all()
    records = progress.all_progress()
    done = sum(1 for s in stages for l in s.lessons
               if records.get(l.id, {}).get("status") == "done")
    total = sum(s.lesson_count for s in stages)
    last = None
    for stage in reversed(stages):
        for lesson in reversed(stage.lessons):
            if records.get(lesson.id, {}).get("status") in {"doing", "done"}:
                last = lesson
                break
        if last:
            break
    handler.send_html(render("index.html", **_base(handler, active="courses", done=done, total=total, last_lesson=last,
        subjects_list=subjects_list())))


def lesson(handler, lesson_id: str) -> None:
    stages = loader.load_all()
    target = loader.find_lesson(lesson_id, stages)
    if target is None:
        handler.send_json({"ok": False, "error": "课时不存在"}, 404)
        return
    prev_lesson, next_lesson = loader.neighbors(lesson_id, stages)
    handler.send_html(render("lesson.html", **_base(handler, active="courses", lesson=target, prev_lesson=prev_lesson,
        next_lesson=next_lesson)))


def practice(handler) -> None:
    from pylearn.bank import subjects

    key = _subject_arg(handler)
    try:
        mod = subjects.bank_of(key)
        stats = mod.stats()
    except Exception:  # noqa: BLE001 —— 某科数据坏了不该让整页 500
        stats = None
    handler.send_html(render("practice.html", **_base(handler, active="practice", wrong=progress.list_wrong(),
        bank_total=sum(s["total"] for s in subjects.subjects()),
        bank_stats=stats,
        subjects_list=subjects.subjects(),
        current_subject=key,
        current_subject_name=subjects.get_subject(key).name)))


def drill(handler) -> None:
    """题库刷题页。首屏服务端渲染（题目由 bank 现场生成，不依赖 JS 拉取）。

    `seed` 决定这一页出哪 5 道题。不传就用时间戳，所以每次点「再来五道」都是新的。
    `random=1` 时忽略章节，从本科目全库抽题（随机刷题模式）。
    """
    import time

    from pylearn.bank import subjects

    key = _subject_arg(handler)
    try:
        stage = int((handler.query.get("stage") or ["1"])[0])
    except ValueError:
        stage = 1
    topic = (handler.query.get("topic") or [""])[0] or None
    seed = (handler.query.get("seed") or [""])[0] or str(int(time.time()))
    try:
        n = max(1, min(20, int((handler.query.get("n") or ["5"])[0])))
    except ValueError:
        n = 5
    random_mode = (handler.query.get("random") or [""])[0] == "1"

    mod = subjects.bank_of(key)
    stages = mod.stats()["stages"]
    stage = max(stages[0]["stage"], min(stages[-1]["stage"], stage))

    # qid 直达：从搜索页/错题本点进来时只想要那一道题
    qid = (handler.query.get("qid") or [""])[0].strip()
    if qid:
        try:
            qkey, qinner = subjects.split_qid(qid)
            item = subjects.bank_of(qkey).get(qinner)
            # 顺带把科目和章节切到题所在的位置，侧栏高亮才对
            key = qkey
            mod = subjects.bank_of(key)
            stage = item["stage"]
            stages = mod.stats()["stages"]
            items = [item]
            handler.send_html(render("drill.html", **_base(handler, active="practice", drill_items=items, drill_stage=stage,
                drill_topic=None, drill_topics=mod.topics(stage),
                drill_size=mod.stage_size(stage), bank_total=mod.total(),
                drill_stats=mod.stats(), seed_value=seed,
                drill_subject=key,
                drill_subject_name=subjects.get_subject(key).name,
                drill_n=1, drill_random=False,
                subjects_list=subjects.subjects(),
                drill_stage_title=(mod.stage_title(stage)
                                   if hasattr(mod, "stage_title") else ""))))
            return
        except Exception:  # noqa: BLE001 —— qid 不合法就退回普通抽题
            pass

    try:
        if random_mode:
            # 随机模式：在所有章节里各抽一部分，拼成 n 道
            picked: list[dict] = []
            for st in stages:
                if len(picked) >= n:
                    break
                try:
                    picked.extend(mod.sample(st["stage"], 1, seed=f"{seed}-{st['stage']}"))
                except Exception:  # noqa: BLE001 —— 空章节跳过
                    continue
            items = picked[:n]
        else:
            items = mod.sample(stage, n, topic=topic, seed=seed)
    except Exception:  # noqa: BLE001
        items = []

    handler.send_html(render("drill.html", **_base(handler, active="practice", drill_items=items, drill_stage=stage,
        drill_topic=topic, drill_topics=mod.topics(stage),
        drill_size=mod.stage_size(stage), bank_total=mod.total(),
        drill_stats=mod.stats(), seed_value=seed,
        drill_subject=key, drill_subject_name=subjects.get_subject(key).name,
        drill_n=n, drill_random=random_mode,
        subjects_list=subjects.subjects(),
        drill_stage_title=mod.stage_title(stage) if hasattr(mod, "stage_title") else "")))


def _subject_arg(handler) -> str:
    from pylearn.bank import subjects

    raw = (handler.query.get("subject") or [""])[0]
    return raw if raw in subjects.SUBJECTS else subjects.DEFAULT_SUBJECT



def console(handler) -> None:
    handler.send_html(render("console.html", **_base(handler, active="console")))


def search_page(handler) -> None:
    """搜索页。SSR 首屏 —— 搜索结果直接渲染进 HTML，不依赖 JS 拉取。"""
    from pylearn.bank import search as bank_search

    q = (handler.query.get("q") or [""])[0].strip()
    subject = (handler.query.get("subject") or [""])[0] or None
    if subject and subject not in subjects.SUBJECTS:
        subject = None

    hits: list[dict] = []
    total = 0
    if q:
        try:
            result = bank_search.search(q, subject=subject)
            hits = result["hits"]
            total = result["total"]
        except Exception:  # noqa: BLE001
            hits, total = [], 0

    handler.send_html(render("search.html", **_base(handler, active="search", search_query=q, search_hits=hits, search_total=total,
        search_subject=subject or "", subjects_list=subjects_list())))



def notes(handler) -> None:
    """笔记列表页。"""
    from pylearn.engine import notes as notes_mod

    handler.send_html(render("notes.html", **_base(handler, active="notes", notes=notes_mod.list_all(), tags=notes_mod.all_tags())))


def note_detail(handler, note_id: str) -> None:
    """单条笔记的编辑页。"""
    from pylearn.engine import notes as notes_mod

    note = notes_mod.get(note_id)
    if note is None:
        handler.send_json({"ok": False, "error": "笔记不存在"}, 404)
        return
    note["attachments"] = notes_mod.list_attachments(note_id)

    # preview 必须是 Markup —— md_to_html 返回的是**已经转义好的 HTML**，
    # 但 Jinja 的 autoescape 不知道这一点，会再转义一次，
    # 结果预览区显示的是 `<h1>标题</h1>` 源码而不是渲染后的标题。
    # 这个 bug 从 0.1.3 就有（0.1.6 加双栏标题栏时才被发现）。
    from markupsafe import Markup

    handler.send_html(render("note_edit.html", **_base(handler, active="notes", note=note, tags=notes_mod.all_tags(),
        preview=Markup(notes_mod.md_to_html(note["body"])))))



def me(handler) -> None:
    stages = loader.load_all()
    records = progress.all_progress()
    done = sum(1 for s in stages for l in s.lessons
               if records.get(l.id, {}).get("status") == "done")
    total = sum(s.lesson_count for s in stages)
    handler.send_html(render("me.html", **_base(handler, active="me", done=done, total=total, settings=progress.load_settings())))


def report(handler) -> None:
    from pylearn.engine import report as report_mod

    handler.send_html(render("report.html", **_base(handler, active="me", data=report_mod.build())))


def report_export(handler, fmt: str) -> None:
    from pylearn.engine import report as report_mod

    data = report_mod.build()
    if fmt == "html":
        handler._send(200, report_mod.to_html(data).encode("utf-8"),
                      "text/html; charset=utf-8",
                      {"Content-Disposition": 'attachment; filename="pylearn-report.html"'})
    else:
        handler._send(200, report_mod.to_markdown(data).encode("utf-8"),
                      "text/markdown; charset=utf-8",
                      {"Content-Disposition": 'attachment; filename="pylearn-report.md"'})


def static_file(handler, rel: str) -> None:
    import mimetypes

    base = config.static_dir().resolve()
    target = (base / rel).resolve()
    if not str(target).startswith(str(base)) or not target.is_file():
        handler.send_json({"ok": False, "error": "文件不存在"}, 404)
        return
    ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype in {"application/javascript", "image/svg+xml"}:
        ctype += "; charset=utf-8"
    # ⚠️ 静态资源必须长期缓存，否则每次切 Tab（整页跳转）都要重传
    # 3550 行 app.css + 1278 行 motion.js + 1188 行 app.js，
    # 实测表现就是「切换标签很卡」。
    #
    # 用 immutable + max-age=1 年：URL 里带 `?v=<STATIC_CACHE_BUST>`
    # （base.html 已拼），文件内容一变 v 就变、自动失效。
    # 没带 v 的请求（直接访问 /static/app.css）退化为 5 分钟，
    # 保证改样式后不至于一小时看不到效果。
    immutable = "v" in handler.query if hasattr(handler, "query") else False
    cache = ("public, max-age=31536000, immutable" if immutable
             else "public, max-age=300")
    body = _read_static_cached(target)
    handler._send(200, body, ctype, {"Cache-Control": cache})


# 静态文件的原始字节缓存：按 (路径, mtime_ns, size) 做键。
# 为什么缓存：app.css 现在 170KB，每个请求都 read_bytes() + gzip.compress()
# 一遍，实测 33ms（不缓存时）。缓存后 1~2ms。
# ⚠️ 键里带 mtime，改文件立刻失效 —— 开发时改 CSS 不用重启服务（虽然 build_id
# 变不变是另一回事）。
_static_cache: dict[str, tuple[int, int, bytes]] = {}


def _read_static_cached(target) -> bytes:
    try:
        st = target.stat()
    except OSError:
        return target.read_bytes()
    key = str(target)
    hit = _static_cache.get(key)
    if hit and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
        return hit[2]
    data = target.read_bytes()
    _static_cache[key] = (st.st_mtime_ns, st.st_size, data)
    return data


def favicon(handler) -> None:
    """返回 App 图标（浏览器标签页用）。"""
    src = config.project_root() / "icon.ico"
    if not src.is_file():
        handler._send(204, b"", "image/x-icon")
        return
    handler._send(200, src.read_bytes(), "image/x-icon",
                  {"Cache-Control": "public, max-age=86400"})
