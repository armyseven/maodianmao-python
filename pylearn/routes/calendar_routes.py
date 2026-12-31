"""万年历路由：日历视图 + 节日 + 用户纪念日。

URL
---
GET  /calendar                      当月日历
GET  /calendar?year=2026&month=9    指定年月
POST /calendar/note/add             新增纪念日（表单提交，重定向回日历）
POST /calendar/note/del             删除纪念日（表单提交，重定向回日历）

接口返回「重定向」而不是 JSON：日历页是 SSR 表单页，用 POST + 303
更符合现有架构（No JS 也能用），Android WebView 兼容性也最好。
"""
from __future__ import annotations

from datetime import date

from pylearn.engine import calendar_lunar as cal
from pylearn.routes import pages
from pylearn.templating import render

#: 万年历范围。lunar-python 的农历数据覆盖 1900–2100，两端各留 1 年余量。
YEAR_MIN = 1901
YEAR_MAX = 2100

#: 纪念日类型 → 中文名（模板里直接显示）
KINDS = {
    "birthday": "生日",
    "anniversary": "纪念日",
    "festival": "节日",
    "note": "记事",
    "other": "其他",
}


def _int(v, default: int) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _clamp_year(y: int) -> int:
    return max(YEAR_MIN, min(YEAR_MAX, y))


def _clamp_month(m: int) -> int:
    return max(1, min(12, m))


def _back(handler, year: int, month: int) -> None:
    """303 回指到日历页（POST-REDIRECT-GET，避免刷新重复提交）。"""
    handler.send_response(303)
    handler.send_header("Location", f"/calendar?year={year}&month={month}")
    handler.send_header("Content-Length", "0")
    handler.end_headers()


def page(handler) -> None:
    today = date.today()
    year = _clamp_year(_int((handler.query.get("year") or [""])[0], today.year))
    month = _clamp_month(_int((handler.query.get("month") or [""])[0], today.month))

    cells = cal.calendar_month(year, month)
    fests = cal.month_festivals(year, month)
    upcoming = cal.upcoming_notes(today, 90)

    if month == 1:
        prev_y, prev_m = year - 1, 12
    else:
        prev_y, prev_m = year, month - 1
    if month == 12:
        next_y, next_m = year + 1, 1
    else:
        next_y, next_m = year, month + 1

    # 年份快捷跳转：**倒序连续 5 年**（2026 / 2025 / 2024 / 2023 / 2022），
    # 当前年放最前面高亮。用户视角：先看今年，再往前翻。
    # 以前是「±10 年」且把当前年单独提到第一位，渲染成 2026/2006/2016/2036/2046，
    # 跳着看没有规律，已废弃。
    quick_years = [y for y in range(year, year - 5, -1) if YEAR_MIN <= y <= YEAR_MAX]

    # 当天详情（默认今天，点日期时前端切）
    sel_raw = (handler.query.get("date") or [""])[0]
    sel = sel_raw or today.isoformat()
    try:
        sel_date = date.fromisoformat(sel)
    except ValueError:
        sel_date = today
    sel_info = cal.day_info(sel_date)
    sel_notes = cal.notes_on(sel_date.isoformat())

    ctx = {
        "active": "calendar",
        "cells": cells,
        "year": year,
        "month": month,
        "month_name": f"{year} 年 {month} 月",
        "festivals": fests,
        "upcoming": upcoming,
        "prev_year": prev_y, "prev_month": prev_m,
        "next_year": next_y, "next_month": next_m,
        "quick_years": quick_years,
        "today_str": today.isoformat(),
        "year_min": YEAR_MIN, "year_max": YEAR_MAX,
        "kinds": KINDS,
        "sel_date": sel_date,
        "sel_info": sel_info,
        "sel_notes": sel_notes,
        # 距春节
        "spring_in": cal.chunjie_offset(sel_date),
    }
    handler.send_html(render("calendar.html", **pages._base(handler, **ctx)))


def note_add(handler) -> None:
    """新增纪念日 → 303 回原月份。"""
    form = handler.read_form()
    title = (form.get("title") or "").strip()
    day = (form.get("date") or "").strip()
    kind = (form.get("kind") or "note").strip()
    note = (form.get("note") or "").strip()
    repeat = 1 if (form.get("repeat_year") in ("1", "on", "true", "yes")) else 0

    year = _clamp_year(_int(day[:4], date.today().year) if len(day) >= 4 else date.today().year)
    month = _clamp_month(_int(day[5:7], date.today().month) if len(day) >= 7 else date.today().month)

    if title:
        try:
            date.fromisoformat(day)
        except ValueError:
            pass
        else:
            if kind not in KINDS:
                kind = "note"
            cal.add_note(day, title, kind, repeat, note)

    _back(handler, year, month)


def note_del(handler) -> None:
    """删除纪念日 → 303 回原月份。"""
    form = handler.read_form()
    raw = str(form.get("id") or "")
    year = _clamp_year(_int(form.get("year"), date.today().year))
    month = _clamp_month(_int(form.get("month"), date.today().month))
    if raw.isdigit():
        cal.del_note(int(raw))
    _back(handler, year, month)
