"""题库：程序化生成的刷题数据。

为什么不用静态 JSON：
- 6 万道题写成 JSON 是几十 MB，塞进 APK 既胖又拖慢首屏；
- 题号稳定（`B3.slice.0123`），调权重不会让别的题整体位移；
- 每道题的 `expectedStdout` 都是**生成时真跑出来的**，不是手写常量。

三条硬约束：
1. 同一个 `id` 永远生成同一道题（RNG 用 `f"{SALT}|{stage}|{slug}|{idx}"` 做种子，
   Python 对 str 种子的哈希是 sha512，跨进程跨版本稳定）。
2. 每道题生成完必须能原样跑出 `expectedStdout`，校验脚本会全量复验。
3. 生成的代码只用 Android 后端白名单里的标准库（见 runner/sandbox.py）。
"""

from __future__ import annotations

import builtins as _builtins
import importlib
import random
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

#: 每个阶段固定题量。10 个阶段 = 64000 道。
#: ⚠️ 这是「目标值」，只用于按比例分配学习路径，不再用于声明题量。
TARGET_PER_STAGE = 6400

#: 每个题型真实可出的唯一题数（离线实测）。
#: py 的生成器靠 rng 随机采样，参数空间远小于 TARGET_PER_STAGE，
#: 实测 stage 7 只有 39 道唯一题、stage 6 只有 207 道。
REAL_CAP: dict[int, dict[str, int]] = {
    1: {
        "print_hello": 8, "print_numbers": 138, "print_multi": 147,
        "comment": 3, "print_keyword": 4, "var_value": 275,
        "var_reassign": 114, "var_swap": 9, "arith_div": 259,
        "arith_priority": 180, "arith_int_float": 20, "float_round": 180,
        "type_of": 8, "type_convert": 201, "str_concat_number": 8,
        "bool_truthy": 8, "fstring": 164, "none_check": 1,
        "str_number_format": 174,
    },
    2: {
        "slice_index": 93, "slice_range": 103, "slice_step": 14,
        "str_upper_lower": 14, "str_strip": 14, "str_split": 164,
        "str_join": 126, "str_find": 23, "str_replace": 9,
        "str_len": 22, "str_format_percent": 67, "list_append": 177,
        "list_index": 139, "list_len_sum": 139, "list_sort": 193,
        "list_remove_if": 129, "dict_get": 150, "dict_items": 181,
        "dict_keys_count": 1, "set_dedupe": 167, "set_ops": 98,
        "tuple_unpack": 66, "mutable_vs_immutable": 1, "list_vs_tuple": 1,
        "list_comprehension_basic": 7, "list_slice_copy": 1, "debug_list_mutate": 134,
        "debug_dict_keyerror": 8,
    },
    3: {
        "if_else_value": 146, "if_multi_branch": 59, "if_truthy_container": 75,
        "for_range_sum": 46, "for_enumerate": 102, "for_zip": 256,
        "for_break": 78, "while_countdown": 13, "while_infinite_guard": 1,
        "loop_continue": 191, "nested_loop_triangle": 4, "list_comp_filter": 260,
        "dict_comp": 4, "match_case": 2, "debug_off_by_one": 6,
        "debug_infinite_loop": 6, "debug_for_else": 253,
    },
    4: {
        "def_return": 319, "default_param": 6, "default_mutable_trap": 1,
        "args_kwargs": 290, "scope_global": 41, "scope_local_shadow": 1,
        "recursion_factorial": 8, "recursion_fib": 11, "lambda_basic": 202,
        "lambda_sorted_key": 282, "decorator_basic": 1, "closure_counter": 1,
        "debug_return_none": 197, "debug_param_order": 1, "star_args_unpack": 218,
    },
    5: {
        "gen_yield": 6, "gen_expression": 16, "gen_vs_list": 1,
        "counter_most_common": 205, "defaultdict_group": 220, "deque_usage": 1,
        "json_dumps": 144, "json_loads": 82, "json_vs_eval": 1,
        "file_read_lines": 1, "file_write": 1, "with_statement": 1,
        "encoding_utf8": 1, "try_except_valueerror": 1, "try_finally": 1,
        "except_tuple": 1, "custom_exception": 1, "sorted_by_abs": 165,
        "itertools_chain": 137, "debug_generator_return": 4, "debug_unclosed_file": 1,
    },
    6: {
        "class_init": 6, "self_meaning": 1, "class_method_vs_static": 1,
        "inheritance_super": 1, "polymorphism": 1, "dunder_str": 1,
        "dunder_repr": 1, "dunder_len": 176, "property_decorator": 1,
        "dataclass_fields": 1, "dataclass_default": 1, "isinstance_check": 1,
        "method_resolution": 1, "abstract_base": 1, "debug_init_typo": 1,
        "debug_self_missing": 1, "staticmethod_in_class": 11,
    },
    7: {
        "import_alias": 1, "from_import": 19, "main_guard": 1,
        "dunder_name_import": 1, "type_hint": 1, "type_hint_return": 1,
        "type_hint_optional": 1, "logging_levels": 1, "logging_config": 1,
        "unittest_assert": 1, "pytest_raises": 1, "pathlib_usage": 1,
        "pathlib_exists": 1, "virtualenv_purpose": 1, "pyproject_deps": 1,
        "req_pin": 1, "git_ignore": 1, "docstring": 1,
        "dir_and_help": 1, "debug_missing_import": 1, "debug_relative_import": 1,
    },
    8: {
        "iter_protocol": 203, "stopiteration": 1, "context_manager": 1,
        "contextlib": 1, "decorator_functools_wraps": 1, "decorator_retry": 1,
        "threading_vs_multiprocessing": 1, "gil": 1, "asyncio_await": 1,
        "asyncio_gather": 1, "lru_cache": 1, "timeit_usage": 1,
        "collections_namedtuple": 1, "heapq_topk": 175, "bisect_usage": 1,
        "re_basic": 3, "re_sub": 1, "deepcopy_vs_copy": 1,
        "dataclass_frozen": 1, "debug_mutable_default_arg": 1, "debug_thread_unsafe": 1,
    },
    9: {
        "guess_logic": 215, "guess_count": 69, "guess_input_convert": 1,
        "guess_debug": 118, "todo_add": 126, "todo_done_mark": 94,
        "todo_filter_pending": 124, "todo_debug_duplicate": 1, "contact_dict": 167,
        "contact_search": 189, "contact_fuzzy": 1, "contact_phone_validate": 1,
        "contact_sort_by_name": 115, "wordfreq_count": 3, "wordfreq_normalize": 1,
        "wordfreq_sort": 1, "wordfreq_debug_punct": 1, "csv_reader": 143,
        "csv_dictreader": 143, "csv_skip_bad": 1, "csv_write": 1,
        "csv_debug_header": 1, "weather_dict": 130, "weather_avg": 128,
        "weather_classify": 48, "weather_degrade": 1, "weather_json_parse": 105,
        "weather_debug_loop": 1,
    },
    10: {
        "walrus": 10, "walrus_if": 4, "dict_merge": 81,
        "dict_merge_conflict": 1, "match_literal": 3, "match_guard": 101,
        "match_class": 1, "match_star": 1, "except_star": 1,
        "exception_group": 1, "tomllib": 1, "fstring_nested_quote": 6,
        "fstring_debug": 1, "typing_self": 1, "generic_syntax": 1,
        "perf_improvements": 1, "str_removeprefix": 1, "zoneinfo": 1,
        "debug_walrus_scope": 1, "debug_dict_merge_inplace": 1,
    },
}

#: 真实总量（各章真实容量之和），供首页/科目卡显示。
REAL_TOTAL = sum(sum(v.values()) for v in REAL_CAP.values())
SALT = "pylearn.bank.v1"

_STAGE_MODULES = tuple(f"gen_stage{n:02d}" for n in range(1, 11))


class BankError(RuntimeError):
    """题库数据不合法。"""


@dataclass(frozen=True)
class Family:
    """一个出题模板族。

    `weight` 只决定该族在所属阶段里的题量占比，不决定绝对数量 ——
    绝对数量由 `_counts()` 按 `TARGET_PER_STAGE` 均摊得出，所以调权重不会
    改变阶段总题量。
    """

    stage: int
    slug: str
    topic: str
    weight: int
    level: int
    build: Callable[[random.Random], dict]


# --------------------------------------------------------------------------
# 执行取真值
# --------------------------------------------------------------------------
class _Stdin:
    """把 stdin 文本按行喂给 input()。"""

    def __init__(self, text: str) -> None:
        self._lines = iter(text.splitlines())

    def __call__(self, prompt: str = "") -> str:
        try:
            return next(self._lines)
        except StopIteration:
            raise EOFError("EOF when reading a line") from None


def run_code(code: str, stdin: str = "") -> str:
    """在进程内执行生成的代码，返回 stdout。

    不用 `redirect_stdout`：那是改全局 `sys.stdout`，而服务器是每请求一线程，
    两个请求同时生成题目会互相串台。这里把 `print` 直接注入命名空间，天然线程安全。

    同理 `open()` 也被替换掉：生成的代码偶尔要演示文件读写，直接写会落到当前
    工作目录（桌面端污染项目目录，Android 上可能无权限）。这里把相对路径重定向到
    本次调用的临时目录，用完即删。不能用 os.chdir —— 那是进程级状态，多线程会互踩。
    """
    import tempfile

    lines: list[str] = []

    def _print(*args, sep=" ", end="\n", **_kw):
        lines.append(sep.join(str(a) for a in args) + end)

    tmp = tempfile.TemporaryDirectory(prefix="pylearn-bank-")
    base = tmp.name
    real_open = open

    def _open(file, mode="r", *args, **kwargs):
        path = str(file)
        if not path.startswith("/") and not path[1:2] == ":":
            path = __import__("os").path.join(base, path)
        return real_open(path, mode, *args, **kwargs)

    builtins = dict(_builtins.__dict__)
    builtins["open"] = _open

    ns = {"__builtins__": builtins, "__name__": "__main__",
          "print": _print, "input": _Stdin(stdin)}
    # 生成代码里的 logging.basicConfig 演示题会改进程级 root logger，等于把
    # App 自己的日志配置覆盖掉。执行前后快照还原，保证生成题目无副作用。
    import logging as _logging

    root = _logging.getLogger()
    saved_level, saved_handlers = root.level, list(root.handlers)
    try:
        exec(compile(code, "<bank>", "exec"), ns)  # noqa: S102 —— 代码由本模块自己构造
    finally:
        root.setLevel(saved_level)
        root.handlers = saved_handlers
        tmp.cleanup()
    return "".join(lines)


# --------------------------------------------------------------------------
# 题目构造助手
# --------------------------------------------------------------------------
def pick_options(rng: random.Random, correct: str,
                 distractors: list[str]) -> tuple[list[str], int]:
    """把正确项和干扰项打乱，返回 (选项, 正确下标)。"""
    opts = [correct] + [d for d in distractors if d != correct]
    rng.shuffle(opts)
    return opts, opts.index(correct)


def cf(prompt: str, skeleton: str, answer: str, hints=(), explain: str = "",
       stdin: str = "") -> dict:
    """代码补全题。`expectedStdout` 由真跑得到。"""
    code = skeleton.replace("___", str(answer), 1)
    stdout = run_code(code, stdin)
    if not stdout.strip():
        # 空输出会让 grader 跳过输出比对（if exercise.expected_stdout:），
        # 等于这题只检查「不报错」。出题人几乎从不是这个意思。
        raise BankError(f"题目「{prompt[:30]}…」的答案不产生任何输出，无法判分")
    return {
        "type": "code_fill",
        "prompt": prompt,
        "skeleton": skeleton,
        "answer": str(answer),
        "expectedStdout": stdout,
        "stdin": stdin,
        "hints": list(hints),
        "explain": explain,
    }


def ch(prompt: str, correct: str, distractors: list[str], rng: random.Random,
       explain: str = "", hints=()) -> dict:
    opts, idx = pick_options(rng, correct, distractors)
    return {
        "type": "choice",
        "prompt": prompt,
        "options": opts,
        "answer": str(idx),
        "explain": explain,
        "hints": list(hints),
    }


def fb(prompt: str, answer: str, hints=(), explain: str = "") -> dict:
    return {"type": "fill_blank", "prompt": prompt, "answer": str(answer),
            "hints": list(hints), "explain": explain}


def dbg(prompt: str, broken: str, fixed: str, hints=(), explain: str = "",
        stdin: str = "") -> dict:
    return {
        "type": "debug",
        "prompt": prompt,
        "skeleton": broken,
        "answer_code": fixed,
        "answer": "",
        "expectedStdout": run_code(fixed, stdin),
        "stdin": stdin,
        "hints": list(hints),
        "explain": explain,
    }


# --------------------------------------------------------------------------
# 注册表
# --------------------------------------------------------------------------
@lru_cache(maxsize=1)
def families() -> tuple[Family, ...]:
    out: list[Family] = []
    for name in _STAGE_MODULES:
        mod = importlib.import_module(f"pylearn.bank.{name}")
        out.extend(mod.FAMILIES)

    seen: set[tuple[int, str]] = set()
    for fam in out:
        if fam.stage < 1 or fam.stage > 10:
            raise BankError(f"族 {fam.slug} 的 stage 越界：{fam.stage}")
        key = (fam.stage, fam.slug)
        if key in seen:
            raise BankError(f"同阶段内 slug 重复：{fam.stage}.{fam.slug}")
        seen.add(key)
        if fam.weight < 1:
            raise BankError(f"族 {fam.slug} 的 weight 必须 >= 1")
    return tuple(out)


def _raw_counts(stage: int) -> dict[str, int]:
    """该阶段每个题型的**真实**出题量。

    ⚠️ 原来按 TARGET_PER_STAGE=6400 按权重均摊，是虚标：
    py 的生成器靠 rng 随机采样，每个题型的参数空间远小于 6400。
    实测 stage 7 只有 39 道唯一题、stage 6 只有 207 道。
    按真实容量出题后不会重复撞题，界面上的题量也是真的。
    """
    fams = [f for f in families() if f.stage == stage]
    if not fams:
        return {}
    real = REAL_CAP.get(stage)
    if real:
        return {f.slug: real[f.slug] for f in fams if f.slug in real}
    weight_sum = sum(f.weight for f in fams)
    counts = {f.slug: max(1, round(TARGET_PER_STAGE * f.weight / weight_sum)) for f in fams}

    # 把差额（四舍五入的余量）补给权重最大的族，保证阶段题量正好 TARGET_PER_STAGE
    diff = TARGET_PER_STAGE - sum(counts.values())
    order = sorted(fams, key=lambda f: f.weight, reverse=True)
    i = 0
    while diff != 0 and i < len(order):
        slug = order[i].slug
        if diff > 0:
            counts[slug] += diff
            diff = 0
        elif counts[slug] + diff >= 1:
            counts[slug] += diff
            diff = 0
        else:
            diff += counts[slug] - 1
            counts[slug] = 1
        i += 1
    if diff != 0:
        raise BankError(f"阶段 {stage} 题量无法配平，还差 {diff}")
    return counts


@lru_cache(maxsize=None)
def counts(stage: int) -> dict[str, int]:
    return dict(_raw_counts(stage))


@lru_cache(maxsize=None)
def layout(stage: int) -> tuple[tuple[str, int], ...]:
    """该阶段可用的 (slug, 题量) 列表，按族声明顺序。"""
    order = [f.slug for f in families() if f.stage == stage]
    c = counts(stage)
    return tuple((slug, c[slug]) for slug in order)


@lru_cache(maxsize=None)
def _ids(stage: int) -> tuple[str, ...]:
    return tuple(
        f"B{stage}.{slug}.{i:04d}"
        for slug, n in layout(stage)
        for i in range(n)
    )


def stage_size(stage: int) -> int:
    return sum(n for _, n in layout(stage))


def total() -> int:
    return sum(stage_size(s) for s in range(1, 11))


def topics(stage: int) -> list[dict]:
    """题目页左侧要用的主题清单（含题量、学习目的、知识点）。

    `goal`/`points` 来自 `meta.py`，缺元数据会在那里抛 BankError —— 这里不吞。
    """
    from pylearn.bank.meta import meta_for

    detail = {f.slug: f.topic for f in families() if f.stage == stage}
    out: list[dict] = []
    for slug, n in layout(stage):
        goal, points = meta_for(slug)
        out.append({"slug": slug, "topic": detail[slug], "count": n,
                    "goal": goal, "points": list(points)})
    return out


@lru_cache(maxsize=None)
def _family_map() -> dict[tuple[int, str], Family]:
    return {(f.stage, f.slug): f for f in families()}


def parse_id(qid: str) -> tuple[int, str, int]:
    try:
        head, slug, num = qid.split(".")
        stage = int(head.lstrip("Bb"))
        idx = int(num)
    except (ValueError, AttributeError):
        raise BankError(f"题号不合法：{qid}") from None
    return stage, slug, idx


@lru_cache(maxsize=4096)
def get(qid: str) -> dict:
    """按题号取题。同一个题号永远返回同一道题。"""
    stage, slug, idx = parse_id(qid)
    fam = _family_map().get((stage, slug))
    if fam is None:
        raise BankError(f"题库里没有 {stage}.{slug}")
    if idx < 0 or idx >= counts(stage).get(slug, 0):
        raise BankError(f"题号越界：{qid}")

    rng = random.Random(f"{SALT}|{stage}|{slug}|{idx:04d}")
    payload = fam.build(rng)
    if not isinstance(payload, dict) or "type" not in payload:
        raise BankError(f"{qid} 生成失败")

    payload.update({"id": qid, "stage": stage, "topic": fam.topic,
                    "slug": slug, "level": fam.level})
    # 每道题都带上主题的学习目的和知识点，前端不必再按主题去查一次。
    # 放在 update 之后：meta 缺失会抛 BankError，让「漏写元数据」在出题时就暴露。
    from pylearn.bank.meta import meta_for

    goal, points = meta_for(slug)
    payload["goal"] = goal
    payload["points"] = list(points)
    payload.setdefault("hints", [])
    payload.setdefault("explain", "")
    payload.setdefault("stdin", "")
    return payload


def sample(stage: int, n: int, topic: str | None = None,
           seed: int | str | None = None) -> list[dict]:
    """随机抽 n 道题。topic 给定时只从该主题抽。

    ⚠️ 用 `rng.sample`（无放回）而不是 `rng.choice` 循环：
    后者每抽一次都独立随机，抽 n 道必然出现同题号重复
    （生日悖论：n=容量 时约 63% 会撞）。现在保证题号不重复，
    剩余的少量内容相似度来自「不同 idx 映射到同一内容」，
    那是生成器的参数空间问题，不是抽样问题。
    """
    rng = random.Random(seed if seed is not None else f"draw|{stage}|{topic}")
    if topic:
        n_slots = counts(stage).get(topic, 0)
        if not n_slots:
            raise BankError(f"阶段 {stage} 没有主题 {topic}")
        k = min(n, n_slots)
        picks = [f"B{stage}.{topic}.{i:04d}" for i in rng.sample(range(n_slots), k)]
    else:
        pool = _ids(stage)
        k = min(n, len(pool))
        picks = rng.sample(pool, k)
    return [get(qid) for qid in picks]


def stats() -> dict:
    return {
        "total": total(),
        "stages": [{"stage": s, "size": stage_size(s),
                    "topics": len(topics(s))} for s in range(1, 11)],
    }


def to_exercise(item: dict):
    """把生成的题转成 grader 认识的形式。

    放在这里而不是 routes 里：grader 依赖 `Exercise` 数据类，题库是唯一
    需要「现场造 Exercise」的地方，转换规则跟着数据源走才不会两边不同步。
    """
    from pylearn.curriculum.models import Exercise

    kind = item["type"]
    if kind == "choice":
        return Exercise(
            type=kind,
            prompt=item["prompt"],
            answer=str(item["answer"]),
            options=list(item.get("options") or []),
            score=item.get("score", 5),
            hints=list(item.get("hints") or []),
            explain=item.get("explain", ""),
        )
    if kind == "fill_blank":
        return Exercise(
            type=kind,
            prompt=item["prompt"],
            answer=str(item["answer"]),
            score=item.get("score", 5),
            hints=list(item.get("hints") or []),
            explain=item.get("explain", ""),
        )
    return Exercise(
        type=kind,
        prompt=item["prompt"],
        answer=str(item.get("answer", "")),
        skeleton=item.get("skeleton", ""),
        answer_code=item.get("answer_code", ""),
        expected_stdout=item.get("expectedStdout", ""),
        stdin=item.get("stdin", ""),
        assertions=list(item.get("assertions") or []),
        hints=list(item.get("hints") or []),
        explain=item.get("explain", ""),
        score=item.get("score", 10),
    )
