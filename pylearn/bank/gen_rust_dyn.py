"""Rust 可计算出答案的题库生成器（确定性枚举版）。

和 Linux/Docker 同一套机制：`build(idx)` 用 `decompose()` 把索引拆成各维度
取值，容量 = 各维度之积，0..capacity-1 一一映射到唯一题干（不靠随机采样，
所以不会撞题）。

考点按 12 章铺：基础、所有权、类型、控制流、函数/闭包、结构体/枚举、集合、
错误处理、泛型/trait、生命周期、模块、并发。
"""

from __future__ import annotations

from pylearn.bank.genbase import (
    finalize, GenFamily, choice, decompose, fill, seeded, with_explain,
)

_SUBJECT = "rust"


# ==========================================================================
# 1. 基础入门
# ==========================================================================
def _build_arith_div(idx: int) -> dict:
    """整数除法 / 取模求值。容量 = 60×12×2 = 1440。"""
    a_i, b_i, mode = decompose(idx, [60, 12, 2])
    a, b = 10 + a_i, 2 + b_i
    rng = seeded(_SUBJECT, "arith_div", idx)
    if mode == 0:
        correct = str(a // b)
        prompt = f"在 Rust 里，表达式 `{a} / {b}` 的值是？"
        wrong = [str(a // b + 1), str(a % b), str(round(a / b, 1))]
        explain = f"Rust 的整数除法向零截断（不是四舍五入）：{a} / {b} = {a // b}。"
    else:
        correct = str(a % b)
        prompt = f"在 Rust 里，表达式 `{a} % {b}` 的值是？"
        wrong = [str(a // b), str(a % b + 1), str(b - a % b)]
        explain = f"`%` 是取余：{a} % {b} = {a % b}。结果的符号跟被除数一致。"
    return with_explain(
        choice(rng, prompt, correct, wrong),
        explain,
        topic="基础入门", goal="算清整数除法和取模",
        points=["整数除法向零截断", "余数符号跟被除数", "`/` 和 `%` 都是整数运算"],
    )


def _build_shadow(idx: int) -> dict:
    """let 遮蔽 vs mut 可变。容量 = 8×4 = 32，靠外壳扩。"""
    cases = [
        ("let x = 1;\nlet x = x + 1;\nprintln!(\"{}\", x);", "2",
         "遮蔽（shadowing）生成新绑定，可以改变类型和值。"),
        ("let mut x = 1;\nx += 1;\nprintln!(\"{}\", x);", "2",
         "`mut` 让绑定可重新赋值，不会产生新绑定。"),
        ("let x = 5;\nlet x = \"five\";\nprintln!(\"{}\", x);", "five",
         "遮蔽允许改类型（x 从整数变成字符串）。"),
        ("let mut s = String::from(\"hi\");\ns.push('!');\nprintln!(\"{}\", s);", "hi!",
         "`mut` + 方法调用可以原地改 String。"),
        ("let v = vec![1, 2];\nlet v = v.len();\nprintln!(\"{}\", v);", "2",
         "遮蔽可以换个类型（Vec → usize）。"),
        ("let x = 3;\n{\n    let x = 4;\n}\nprintln!(\"{}\", x);", "3",
         "内层作用域的遮蔽不影响外层。"),
        ("let x = 1;\nx = 2;\nprintln!(\"{}\", x);", "编译错误",
         "没写 `mut` 的绑定不能再赋值，编译器报 cannot assign twice。"),
        ("let mut x = 1;\nlet x = x + 1;\nx = 5;\nprintln!(\"{}\", x);", "编译错误",
         "新的 `let x` 没带 `mut`，再赋值就报错。"),
    ]
    # 外壳：换变量名/数值（不影响答案类型，只影响题干措辞）
    shells = ["x", "count", "total", "n", "value", "num"]
    sh_i, case_i = decompose(idx, [len(shells), len(cases)])
    code, correct, explain = cases[case_i]
    name = shells[sh_i]
    code = code.replace("x", name)
    wrong = [c for c in ["编译错误", "0", "1", "3", "5", "2"] if c != correct][:3]
    return with_explain(
        choice(seeded(_SUBJECT, "shadow", idx),
               f"下面代码的执行结果是？\n\n```rust\n{code}\n```", correct, wrong),
        explain,
        topic="基础入门", goal="分清遮蔽和 mut",
        points=["let 遮蔽 = 新绑定，可以换类型", "mut = 原地改值",
                "遮蔽有作用域，内层不影响外层"],
    )


def _build_print_macro(idx: int) -> dict:
    """println! 占位符。容量 = 6×6 = 36。"""
    specs = [("{:?}", "42", "42"), ("{:#?}", "42", "42"),
             ("{:>5}", "42", "   42"), ("{:05}", "42", "00042"),
             ("{:x}", "255", "ff"), ("{:b}", "5", "101")]
    shells = ["a", "n", "v", "count", "len", "size"]
    si, ci = decompose(idx, [len(shells), len(specs)])
    spec, val, correct = specs[ci]
    name = shells[si]
    prompt = f"`let {name} = {val}; println!(\"{spec}\", {name});` 打印出的结果是？"
    # ⚠️ 干扰项必须去重：{:?} 和 {:#?} 的正确答案都是 "42"，
    # 不去重会生成 ['42','00042','42'] 这种重复选项。
    wrong = list(dict.fromkeys(x[2] for x in specs if x[2] != correct))[:3]
    explain = {
        "{:?}": "Debug 打印，不加引号、无前导零。",
        "{:#?}:": "Pretty Debug 会多行缩进（这里是单值，看不出差别）。",
        "{:#?}": "Pretty Debug 格式，多行缩进。",
        "{:>5}": "`>` 右对齐，宽度 5，左边补空格。",
        "{:05}": "宽度 5，`0` 标志用零填充。",
        "{:x}": "`x` 输出十六进制小写。",
        "{:b}": "`b` 输出二进制。",
    }[spec]
    return with_explain(
        choice(seeded(_SUBJECT, "print_macro", idx), prompt, correct, wrong),
        explain,
        topic="基础入门", goal="记住 println! 的格式说明符",
        points=["{:?} 是 Debug", "{:>5} 右对齐", "{:05} 零填充", "{:x} 十六进制"],
    )


# ==========================================================================
# 2. 所有权与借用
# ==========================================================================
_MOVE_CASES = [
    ("let s = String::from(\"hi\");\nlet t = s;\nprintln!(\"{}\", s);", "编译错误",
     "String 没有实现 Copy，赋值会把所有权 move 给 t，s 不能再使用。"),
    ("let s = String::from(\"hi\");\nlet t = s.clone();\nprintln!(\"{}\", s);", "hi",
     "clone() 深拷贝一份，s 仍然有效。"),
    ("let n = 5;\nlet m = n;\nprintln!(\"{}\", n);", "5",
     "i32 实现了 Copy，赋值是复制，n 仍然可用。"),
    ("let v = vec![1, 2];\nlet w = v;\nprintln!(\"{:?}\", v);", "编译错误",
     "Vec 不实现 Copy，v 已被 move，不能再用。"),
    ("let s = String::from(\"hi\");\nfn take(x: String) {}\ntake(s);\nprintln!(\"{}\", s);", "编译错误",
     "按值传参触发 move，s 不再有效。"),
    ("let s = String::from(\"hi\");\nfn show(x: &str) {}\nshow(&s);\nprintln!(\"{}\", s);", "hi",
     "传引用不会转移所有权，s 仍然有效。"),
    ("let s = String::from(\"hi\");\nlet r = &s;\nprintln!(\"{}\", r);", "hi",
     "不可变借用 r 期间，s 仍可读（共享借用）。"),
    ("let mut s = String::from(\"hi\");\nlet a = &s;\nlet b = &mut s;\nprintln!(\"{}\", a);", "编译错误",
     "同一作用域内不能同时有不可变借用和可变借用。"),
]


def _build_move_use(idx: int) -> dict:
    """所有权转移 / 借用规则。容量 = 8 个案例 × 外壳。"""
    shells = ["", " // 注意作用域", "", ""]
    si, ci = decompose(idx, [len(shells), len(_MOVE_CASES)])
    code, correct, explain = _MOVE_CASES[ci]
    wrong = [c for c in ["编译错误", "hi", "5", "1"] if c != correct][:3]
    return with_explain(
        choice(seeded(_SUBJECT, "move_use", idx),
               f"下面代码能编译通过并输出什么？\n\n```rust\n{code}\n```",
               correct, wrong),
        explain,
        topic="所有权与借用", goal="判断 move / borrow 的合法性",
        points=["赋值会 move（非 Copy 类型）", "Copy 类型赋值是复制",
                "借用规则：多个 & 或 一个 &mut，不能同时"],
    )


_COPY_TYPES = [
    ("i32", True), ("f64", True), ("bool", True), ("char", True),
    ("&str", True), ("&String", True), ("String", False), ("Vec<i32>", False),
    ("HashMap<String, i32>", False), ("Box<i32>", False), ("(i32, char)", True),
    ("(String, i32)", False),
]


def _build_copy_semantics(idx: int) -> dict:
    """哪些类型是 Copy。容量 = 12 × 外壳。"""
    shells = ["T", "Item", "Data", "Value", "Elem", "Pair", "Node", "Cell"]
    sh, ci = decompose(idx, [len(shells), len(_COPY_TYPES)])
    ty, is_copy = _COPY_TYPES[ci]
    correct = "是" if is_copy else "否"
    wrong = ["否", "是"] if is_copy else ["是"]
    return with_explain(
        choice(seeded(_SUBJECT, "copy_sem", idx),
               f"类型 `{ty}` 是否实现了 `Copy` trait？", correct, wrong),
        f"{ty} {'是' if is_copy else '不是'} Copy。"
        + ("基本类型和不可变引用都是 Copy，赋值是复制。"
           if is_copy else "拥有堆数据的类型默认不是 Copy，需要显式 clone()。"),
        topic="所有权与借用", goal="记住哪些类型是 Copy",
        points=["整数/浮点/布尔/char 是 Copy", "&T 是 Copy，&T 的 mut 不是",
                "String / Vec 不是 Copy"],
    )


# ==========================================================================
# 3. 类型系统
# ==========================================================================
_INT_TYPES = [
    ("i8", -128, 127), ("u8", 0, 255), ("i16", -32768, 32767),
    ("u16", 0, 65535), ("i32", -2147483648, 2147483647),
    ("u32", 0, 4294967295), ("i64", -9223372036854775808, 9223372036854775807),
    ("u64", 0, 18446744073709551615),
]


def _build_num_range(idx: int) -> dict:
    """给定数值，问能存下的最小整型。容量 = 8×8 = 64。"""
    t_i, v_i = decompose(idx, [len(_INT_TYPES), 8])
    ty, lo, hi = _INT_TYPES[t_i]
    vals = [lo + 1, hi - 1, (lo + hi) // 2, lo, hi,
            max(lo, -128), min(hi, 255), (hi + 1) if t_i < 7 else hi]
    val = vals[v_i]
    if lo <= val <= hi:
        correct = ty
        prompt = f"要无损存储数值 {val}，下列哪种整型**一定**够用且最小？"
        wrong = [t for t, _, _ in _INT_TYPES if t != ty][:3]
    else:
        correct = "以上都不行"
        prompt = f"数值 {val} 能存进 `{ty}` 吗？"
        correct = "不能"
        wrong = [ty, "u64", "i64"]
    return with_explain(
        choice(seeded(_SUBJECT, "num_range", idx), prompt, correct, wrong),
        f"`{ty}` 的范围是 {lo} .. {hi}，{val} {'在' if lo <= val <= hi else '不在'}范围内。",
        topic="类型系统", goal="记住各整型的范围",
        points=["i8: -128..127", "u8: 0..255", "i32 约 ±21 亿", "u64 是 64 位无符号"],
    )


_SIZE_CASES = [
    ("i8", "1"), ("u8", "1"), ("i16", "2"), ("u16", "2"),
    ("i32", "4"), ("u32", "4"), ("i64", "8"), ("u64", "8"),
    ("f32", "4"), ("f64", "8"), ("bool", "1"), ("char", "4"),
    ("usize", "8"), ("isize", "8"),
]


def _build_size_of(idx: int) -> dict:
    """std::mem::size_of::<T>()。容量 = 14 × 3。"""
    shells = ["", "（64 位平台）", "（x86_64）"]
    sh_i, ty_i = decompose(idx, [len(shells), len(_SIZE_CASES)])
    ty, correct = _SIZE_CASES[ty_i]
    prompt = f"在 64 位平台上，`std::mem::size_of::<{ty}>()` 返回的字节数是？{shells[sh_i]}"
    wrong = [x[1] for x in _SIZE_CASES if x[1] != correct][:3]
    return with_explain(
        choice(seeded(_SUBJECT, "size_of", idx), prompt, correct, wrong),
        f"`{ty}` 占 {correct} 字节。usize/isize 跟随指针宽度（64 位 = 8 字节）。",
        topic="类型系统", goal="记住常见类型的大小",
        points=["i8/u8/bool 都是 1 字节", "i32/f32 是 4", "f64/i64 是 8",
                "char 是 4（Unicode 标量）"],
    )


def _build_str_len(idx: int) -> dict:
    """String::len() 是字节数。容量 = 6×6。"""
    words = ["hello", "你好", "café", "Rust", " rust ", "日本"]
    lens = {"hello": 5, "你好": 6, "café": 5, "Rust": 4, " rust ": 6, "日本": 6}
    chars = {w: len(w) for w in words}
    # 用变体造不同词（加后缀）不改变语义
    shells = ["", "!", "?", "."]
    si, wi = decompose(idx, [len(shells), len(words)])
    w = words[wi] + shells[si]
    n_bytes = len(w.encode("utf-8"))
    n_chars = len(w)
    ask = idx % 2 == 0
    if ask:
        prompt = f'`let s = String::from("{w}");\ns.len()` 返回的值是？'
        correct = str(n_bytes)
        wrong = [str(n_chars), str(n_bytes + 1), str(n_chars * 2)]
        explain = f"len() 返回**字节数**：\"{w}\" 的 UTF-8 编码共 {n_bytes} 字节（字符数 {n_chars}）。"
    else:
        prompt = f'`let s = String::from("{w}");\ns.chars().count()` 返回的值是？'
        correct = str(n_chars)
        wrong = [str(n_bytes), str(n_bytes + 1), str(n_chars + 1)]
        explain = f"chars().count() 返回 **Unicode 标量个数**：{w!r} 是 {n_chars} 个字符。"
    return with_explain(
        choice(seeded(_SUBJECT, "str_len", idx), prompt, correct, wrong),
        explain,
        topic="类型系统", goal="区分字节长度和字符数",
        points=["len() 是字节数", "chars().count() 是字符数", "中文通常 3 字节"],
    )


# ==========================================================================
# 4. 流程控制
# ==========================================================================
def _build_match_range(idx: int) -> dict:
    """match 范围模式。容量 = 4×4×3。"""
    bounds = [10, 20, 50, 100]
    vals = [5, 15, 35, 75]
    bi, vi, mode = decompose(idx, [len(bounds), len(vals), 3])
    lo, v = bounds[bi], vals[vi]
    arms = [("0..=9", "小"), (f"10..={lo}", "中"),
            (f"{lo+1}..={lo*2}", "大"), ("_", "超大")]
    buckets = {"小": 5, "中": 15, "大": 35, "超大": 75}
    # 依据 lo 计算 v 所属区间
    def bucket(x: int) -> str:
        if x <= 9: return "小"
        if x <= lo: return "中"
        if x <= lo * 2: return "大"
        return "超大"
    correct = bucket(v)
    wrong = [k for k in ["小", "中", "大", "超大"] if k != correct][:3]
    prompt = (f"`let x = {v};`\n```rust\nmatch x {{\n  {arms[0][0]} => \"小\",\n"
              f"  {arms[1][0]} => \"中\",\n  {arms[2][0]} => \"大\",\n  _ => \"超大\",\n}}\n```\n"
              "match 表达式的值是？")
    return with_explain(
        choice(seeded(_SUBJECT, "match_range", idx), prompt, correct, wrong),
        f"match 从上到下第一个命中的分支胜出：{v} 落在 `{correct}` 区间，且 `..=` 两端都包含。",
        topic="流程控制", goal="会读 match 的范围模式",
        points=["..= 两端闭区间", ".. 左闭右开", "match 是表达式，返回臂的值"],
    )


def _build_loop_break(idx: int) -> dict:
    """loop + break 返回值。容量 = 5×5。"""
    ns = [1, 2, 3, 4, 5]
    ms = [2, 3, 4, 5, 6]
    ni, mi = decompose(idx, [len(ns), len(ms)])
    n, m = ns[ni], ms[mi]
    total = 0
    out = []
    for i in range(1, n + 1):
        if i % m == 0:
            break
        total += i
        out.append(i)
    prompt = (f"```rust\nlet mut i = 1;\nlet mut sum = 0;\nloop {{\n"
              f"    if i > {n} {{ break; }}\n    if i % {m} == 0 {{ break; }}\n"
              f"    sum += i;\n    i += 1;\n}}\nprintln!(\"{{}}\", sum);\n```\n打印结果是？")
    wrong = [str(total + m), str(n), str(total + n), str(m)]
    return with_explain(
        choice(seeded(_SUBJECT, "loop_break", idx), prompt, str(total), wrong),
        f"循环累加 1..{n}，遇到第一个能被 {m} 整除的数（{next((x for x in range(1, n+1) if x % m == 0), '无')}）就 break，"
        f"累加结果是 {total}。",
        topic="流程控制", goal="跟踪 loop + break 的累加",
        points=["break 立刻跳出循环", "loop 是无限循环，靠 break 返回值",
                "continue 跳过本次剩余代码"],
    )


def _build_if_let(idx: int) -> dict:
    """if let / while let 模式。容量 = 4×4。"""
    vals = ["Some(3)", "Some(0)", "None", "Some(7)"]
    binds = [("Some(x)", "x * 2"), ("Some(x)", "x + 1"), ("Some(_)", "0"), ("None", "0")]
    vi, bi = decompose(idx, [len(vals), len(binds)])
    v = vals[vi]
    pat, expr = binds[bi]
    # 简化：统一成 Something
    n = int(v.split("(")[1].rstrip(")")) if v.startswith("Some(") else None
    def eval_it() -> str:
        if pat == "Some(x)" and n is not None:
            return str(n * 2) if expr == "x * 2" else str(n + 1)
        if pat == "Some(_)":
            return "0"
        return "0"
    correct = eval_it()
    prompt = (f"```rust\nlet v = {v};\nlet out = if let {pat} = v {{ {expr} }} else {{ 0 }};\n"
              f"println!(\"{{}}\", out);\n```\n打印结果是？")
    wrong = [str(n + 2) if n else "1", "0" if correct != "0" else "1", str(n or 0)]
    return with_explain(
        choice(seeded(_SUBJECT, "if_let", idx), prompt, correct, wrong),
        f"`if let {pat} = v` 只有模式匹配成功才走第一个分支，否则走 else。",
        topic="流程控制", goal="读懂 if let 的取值语义",
        points=["if let 是模式匹配的简写", "不匹配就走 else", "Some(x) 能取到内部值"],
    )


# ==========================================================================
# 5. 函数与闭包
# ==========================================================================
def _build_fn_return(idx: int) -> dict:
    """尾表达式 vs return。容量 = 6×3。"""
    a_i, b_i, mode = decompose(idx, [6, 4, 2])
    a, b = a_i + 2, b_i + 3
    if mode == 0:
        body = f"a + b"
        correct = str(a + b)
        explain = "函数最后一行不加 `;` 就是尾表达式，会作为返回值。"
    else:
        body = f"return a + b;"
        correct = str(a + b)
        explain = "`return` 带分号也能返回；但尾表达式是更 Rust 的写法。"
    prompt = (f"```rust\nfn add(a: i32, b: i32) -> i32 {{ {body} }}\n```\n"
              f"`add({a}, {b})` 的返回值是？")
    wrong = [str(a * b), str(a - b), str(a + b + 1)]
    return with_explain(
        choice(seeded(_SUBJECT, "fn_return", idx), prompt, correct, wrong),
        explain,
        topic="函数与闭包", goal="分清尾表达式和 return",
        points=["尾表达式不加分号", "加了分号会变成 () 返回类型不符", "return 可以提前返回"],
    )


def _build_closure_capture(idx: int) -> dict:
    """闭包捕获：借用 vs move。容量 = 4×3×2。"""
    kinds = [("&", "不可变借用"), ("&mut", "可变借用"), ("move", "转移所有权")]
    err_kinds = [("", "自动按引用捕获"), ("move", "move 强制转移")]
    ki, ei, mode = decompose(idx, [len(kinds), len(err_kinds), 2])
    which = ["不变", "可变", "所有权"][ki]
    prompt = (f"闭包要修改外层变量计数、并且希望在外层还能读到它，最合适的捕获方式是？\n"
              f"（`let mut count = 0;` 外层变量）")
    correct = "可变借用（&mut）"
    wrong = ["不可变借用（&）", "move 转移所有权", "复制一份"]
    return with_explain(
        choice(seeded(_SUBJECT, "closure_cap", idx), prompt, correct, wrong),
        f"闭包默认按引用捕获：只读 → `&`，要改 → `&mut`，要带走 → `move`。"
        f"这里要改还要在外层读，只能用 `&mut`。",
        topic="函数与闭包", goal="选对闭包的捕获方式",
        points=["默认按引用捕获", "修改需要 &mut", "move 会带走所有权"],
    )


def _build_iter_chain(idx: int) -> dict:
    """迭代器链 map/filter 结果。容量 = 6×4。"""
    ns = [0, 1, 2, 3, 4, 5]
    ks = [2, 3, 4, 5]
    ni, ki = decompose(idx, [len(ns), len(ks)])
    n, k = ns[ni], ks[ki]
    vals = [x for x in range(1, n + 1) if x % k != 0]
    total = sum(v * 2 for v in vals)
    prompt = (f"```rust\nlet total: i32 = (1..={n})\n"
              f"    .filter(|x| x % {k} != 0)\n    .map(|x| x * 2)\n    .sum();\n```\n"
              f"total 的值是？")
    wrong = [str(total + 1), str(total // 2 + 1), str(n * k), str(total - 2)]
    return with_explain(
        choice(seeded(_SUBJECT, "iter_chain", idx), prompt, str(total), wrong),
        f"1..={n} 先 filter 掉能被 {k} 整除的，剩下 {[x for x in range(1, n+1)]} 中 "
        f"{vals}，每个乘 2 相加 = {total}。",
        topic="函数与闭包", goal="顺着迭代器链算结果",
        points=["filter 保留返回 true 的", "map 转换每个元素", "sum 求总和"],
    )


# ==========================================================================
# 6. 结构体与枚举
# ==========================================================================
_STRUCT_CASES = [
    ("struct Point { x: i32, y: i32 }\nlet p = Point { x: 1, y: 2 };\nlet q = Point { x: 5, ..p };",
     "q.x = 5, q.y = 2", "..p 表示其余字段从 p 复制"),
    ("struct User { name: String, age: u8 }\nlet u = User { name: \"a\".into(), age: 20 };\nlet v = User { age: 30, ..u };",
     "v.name = \"a\", v.age = 30", "结构体更新语法，没写的字段从原实例复制"),
    ("struct S { a: i32 }\nlet s = S { a: 1 };\nlet t = s;",
     "s 不能再使用", "S 没实现 Copy，t 拿走了所有权"),
    ("#[derive(Clone)]\nstruct S { a: i32 }\nlet s = S { a: 1 };\nlet t = s.clone();",
     "s 和 t 都能用", "derive(Clone) 后 clone() 可复制"),
]


def _build_struct_update(idx: int) -> dict:
    """结构体更新语法。容量 = 4 × 外壳。"""
    shells = ["Point", "Pair", "Vec2", "Node", "Item", "Cell"]
    si, ci = decompose(idx, [len(shells), len(_STRUCT_CASES)])
    code, correct, explain = _STRUCT_CASES[ci]
    wrong = [c for c in ["s 不能再使用", "s 和 t 都能用", "编译错误", "q.x = 1, q.y = 2"]
             if c != correct][:3]
    return with_explain(
        choice(seeded(_SUBJECT, "struct_update", idx),
               f"下面代码的行为是？\n\n```rust\n{code}\n```", correct, wrong),
        f"{explain}。Rust 的结构体更新用 `..base` 语法，未写出的字段从 base 取。",
        topic="结构体与枚举", goal="理解结构体更新语法",
        points=["..base 复用其余字段", "没 Copy 就会 move", "derive(Clone) 才能 clone"],
    )


def _build_option_map(idx: int) -> dict:
    """Option 组合子。容量 = 5×4。"""
    vals = ["Some(2)", "Some(5)", "None", "Some(0)", "Some(9)"]
    ops = [("map(|x| x + 1)", "加 1"), ("map(|x| x * 2)", "乘 2"),
           ("and_then(|x| Some(x + 3))", "加 3"), ("unwrap_or(7)", "默认 7")]
    vi, oi = decompose(idx, [len(vals), len(ops)])
    v, (op, desc) = vals[vi], ops[oi]
    n = int(v.split("(")[1].rstrip(")")) if v.startswith("Some(") else None
    if oi == 3:
        correct = str(n) if n is not None else "7"
    elif n is None:
        correct = "None"
    else:
        correct = str({"map(|x| x + 1)": n + 1, "map(|x| x * 2)": n * 2,
                       "and_then(|x| Some(x + 3))": n + 3}[op])
    prompt = f"```rust\nlet v = {v};\nlet r = v.{op};\nprintln!(\"{{:?}}\", r);\n```\n打印结果是？"
    wrong = [x for x in [str((n or 0) + 1), str((n or 0) * 2), "None", "Some(1)"]
             if x != correct][:3]
    return with_explain(
        choice(seeded(_SUBJECT, "option_map", idx), prompt, correct, wrong),
        f"`{op}` 是 Option 的组合子：Some 时作用内部值，None 时保持 None（不 panic）。",
        topic="结构体与枚举", goal="用 Option 组合子代替 unwrap",
        points=["map 转换内部值", "and_then 链式返回 Option", "unwrap_or 给默认值"],
    )


def _build_enum_match(idx: int) -> dict:
    """枚举匹配。容量 = 4×4。"""
    enums = [("Color::Red", "红"), ("Color::Green", "绿"),
             ("Color::Blue", "蓝"), ("Color::Rgb(1,2,3)", "彩色")]
    ei = idx % len(enums)
    ev, name = enums[ei]
    prompt = (f"```rust\nenum Color {{ Red, Green, Blue, Rgb(u8, u8, u8) }}\n"
              f"let c = {ev};\nlet s = match c {{\n    Color::Red => \"红\",\n"
              f"    Color::Green => \"绿\",\n    Color::Blue => \"蓝\",\n"
              f"    Color::Rgb(r, _, _) => \"彩色\",\n}};\n```\n"
              f"s 的值是？")
    wrong = [n for _, n in enums if n != name][:3]
    return with_explain(
        choice(seeded(_SUBJECT, "enum_match", idx), prompt, name, wrong),
        f"`{ev}` 匹配到对应分支，返回 \"{name}\"。带字段变体可以用 `Rgb(r, _, _)` 绑定。",
        topic="结构体与枚举", goal="读懂带字段枚举的匹配",
        points=["枚举变体可以是带字段的结构体/元组", "match 要穷尽",
                "带字段变体可以解构"],
    )


# ==========================================================================
# 7. 集合
# ==========================================================================
def _build_vec_ops(idx: int) -> dict:
    """Vec push/pop 后的长度与元素。容量 = 6×4×3 = 72。"""
    n_i, push_i, pop_i = decompose(idx, [6, 4, 3])
    n = n_i + 1
    v = list(range(1, n + 1))
    pushed = push_i + 10
    n_pop = pop_i
    v.append(pushed)
    for _ in range(n_pop):
        if v:
            v.pop()
    prompt = (f"```rust\nlet mut v = vec!{v[:n]}\n"
              f"v.push({pushed});\n{'v.pop();\n' * n_pop}```\n"
              f"v.len() 和 v 的内容分别是？")
    correct = f"{len(v)} 个，{v}"
    wrong = [f"{len(v) + 1} 个，{v}", f"{len(v) - 1} 个，{v}",
             f"{len(v)} 个，{v + [pushed]}"]
    return with_explain(
        choice(seeded(_SUBJECT, "vec_ops", idx), prompt, correct, wrong),
        f"push 追加到末尾，pop 移除并返回末尾；{n_pop} 次 pop 后长度 {len(v)}。",
        topic="集合", goal="跟踪 Vec 的增删",
        points=["push 末尾追加", "pop 移除末尾并返回 Some", "len() 是当前元素数"],
    )


def _build_hashmap_insert(idx: int) -> dict:
    """HashMap insert 覆盖语义。容量 = 5×5。"""
    keys = ["a", "b", "k1", "name", "x"]
    vals = [(1, 2), (3, 9), (0, 5), (7, 7), (2, 8)]
    ki, vi = decompose(idx, [len(keys), len(vals)])
    k = keys[ki]
    v1, v2 = vals[vi]
    prompt = (f"```rust\nlet mut m = std::collections::HashMap::new();\n"
              f"m.insert(\"{k}\", {v1});\nm.insert(\"{k}\", {v2});\n"
              f"println!(\"{{:?}}\", m.get(\"{k}\"));\n```\n打印结果是？")
    correct = f"Some({v2})"
    wrong = [f"Some({v1})", f"None", f"Some({v1 + v2})"]
    return with_explain(
        choice(seeded(_SUBJECT, "hashmap_ins", idx), prompt, correct, wrong),
        f"insert 同一个 key 会**覆盖**旧值，所以 get 拿到的是最后的 {v2}，返回 Some({v2})。",
        topic="集合", goal="记住 HashMap insert 的覆盖语义",
        points=["insert 相同 key 覆盖旧值", "get 返回 Option<&V>", "entry().or_insert() 可以只在空时插入"],
    )


def _build_str_ops(idx: int) -> dict:
    """String 常见操作结果。容量 = 6×4。"""
    words = ["hello", "Rust", "ab", "xyz", "mn", "abcdefgh"]
    wi, mode = decompose(idx, [len(words), 4])
    w = words[wi]
    if mode == 0:
        correct, prompt = w.upper(), f'`"{w}".to_uppercase()` 的结果是？'
        wrong = [w.lower(), w.capitalize(), w + "!"]
        explain = "to_uppercase() 返回新的 String，不修改原值。"
    elif mode == 1:
        correct, prompt = w[::-1], f'通过 `chars().rev().collect::<String>()` 反转 "{w}" 得到？'
        wrong = [w, w[1:], ""]
        explain = "chars() 拆成字符迭代器，rev() 反转，collect() 收集回 String。"
    elif mode == 2:
        correct, prompt = str(len(w)), f'`"{w}".len()` 的返回值是？'
        wrong = [str(len(w) + 1), str(len(w.encode())), str(len(w) - 1)]
        explain = f"len() 是 UTF-8 **字节数**；纯 ASCII 时 {len(w)} 字节 = {len(w)} 字符。"
    else:
        correct, prompt = str(w.startswith(w[:1])), f'`"{w}".starts_with("{w[:1]}")` 返回？'
        wrong = ["false"]
        explain = "starts_with 返回 bool，判断前缀。"
    return with_explain(
        choice(seeded(_SUBJECT, "str_ops", idx), prompt, correct, wrong),
        explain, topic="集合", goal="熟悉 String 常用方法",
        points=["len 是字节数", "to_uppercase 返回新串", "chars() 处理 Unicode"],
    )


# ==========================================================================
# 8. 错误处理
# ==========================================================================
def _build_result_match(idx: int) -> dict:
    """match Result。容量 = 6×2。"""
    vals = [0, 5, 12, -3, 7, 100]
    vi, mode = decompose(idx, [len(vals), 2])
    v = vals[vi]
    if mode == 0:
        prompt = (f"```rust\nlet r: Result<i32, &str> = Ok({v});\n"
                  f"let out = match r {{ Ok(n) => n * 2, Err(_) => 0 }};\n```\nout 是？")
        correct = str(v * 2)
        wrong = [str(v), "0", f"Some({v * 2})"]
        explain = f"Ok({v}) 走第一个分支：{v} * 2 = {v * 2}。"
    else:
        prompt = (f"```rust\nlet r: Result<i32, &str> = Err(\"boom\");\n"
                  f"let out = match r {{ Ok(n) => n * 2, Err(_) => 0 }};\n```\nout 是？")
        correct = "0"
        wrong = ["boom", f"{v}", "编译错误"]
        explain = "Err 分支返回 0（`_` 忽略错误内容）。"
    return with_explain(
        choice(seeded(_SUBJECT, "result_match", idx), prompt, correct, wrong),
        explain, topic="错误处理", goal="用 match 处理 Result",
        points=["Result 有两个变体 Ok/Err", "match 必须穷尽", "可以用 if let 简化"],
    )


def _build_unwrap(idx: int) -> dict:
    """unwrap / expect / unwrap_or 的行为。容量 = 4×3。"""
    opts = ["Some(3)", "Some(0)", "None", "Some(-1)"]
    oi, mode = decompose(idx, [len(opts), 3])
    o = opts[oi]
    n = o.split("(")[1].rstrip(")") if o.startswith("Some") else None
    if mode == 0:
        prompt = f"`{o}.unwrap()` 的结果是？"
        if n is None:
            correct, wrong = "panic（运行时崩溃）", [f"{n}", "0", "None"]
            explain = "None.unwrap() 会 panic，不要在生产代码里这样写。"
        else:
            correct, wrong = str(n), ["0", "1", "panic"]
            explain = f"Some({n}).unwrap() 直接取出内部值 {n}。"
    elif mode == 1:
        prompt = f'`{o}.unwrap_or(9)` 的结果是？'
        correct = str(n) if n is not None else "9"
        wrong = ["9" if correct != "9" else "0", "Some(9)", "None"]
        explain = f"unwrap_or 在 None 时返回默认值 9，Some 时返回内部值。"
    else:
        prompt = f'`{o}.expect("boom")` 的行为是？'
        if n is None:
            correct, wrong = "panic，消息含 boom", ["返回 boom", "返回 None", "编译错误"]
            explain = "None.expect(msg) 会 panic 并带自定义消息，适合「绝不该为空」的场景。"
        else:
            correct, wrong = str(n), ["panic", "Some", "0"]
            explain = f"Some({n}).expect(...) 直接返回值，不会 panic。"
    return with_explain(
        choice(seeded(_SUBJECT, "unwrap", idx), prompt, correct, wrong),
        explain, topic="错误处理", goal="分清 unwrap / expect / unwrap_or",
        points=["unwrap 遇 None panic", "expect 带自定义消息", "unwrap_or 有默认值"],
    )


def _build_option_qmark(idx: int) -> dict:
    """? 运算符在 Option 上的行为。容量 = 4×4。"""
    vals = [None, 2, 5, 9]
    vi, k = decompose(idx, [len(vals), 4])
    v = vals[vi]
    total = (0 if v is None else v + k)
    prompt = (f"```rust\nfn f(v: Option<i32>) -> Option<i32> {{\n"
              f"    let n = v?;\n    Some(n + {k})\n}}\n```\n"
              f"`f({'None' if v is None else f'Some({v})'})` 返回？")
    correct = "None" if v is None else f"Some({total})"
    wrong = ["Some(0)", "None" if correct != "None" else "Some(0)",
             f"Some({(v or 0) + 1})"]
    return with_explain(
        choice(seeded(_SUBJECT, "option_qmark", idx), prompt, correct, wrong),
        "`?` 在 Option 上：如果值是 None 就提前返回 None；Some(x) 则把 x 取出来。",
        topic="错误处理", goal="理解 ? 在 Option 上的提前返回",
        points=["? 把 Some(x) 解包成 x", "None 时函数提前返回 None", "Result 上同理"],
    )


# ==========================================================================
# 9. 泛型与 trait
# ==========================================================================
def _build_trait_bound(idx: int) -> dict:
    """trait 对象/边界语法。容量 = 4×3。"""
    traits = ["Display", "Clone", "Debug", "Send"]
    ti, mode = decompose(idx, [len(traits), 3])
    t = traits[ti]
    if mode == 0:
        correct = f"fn show<T: {t}>(x: T) {{}}"
        prompt = f"下面哪个函数签名要求类型参数 `T` 必须实现 `{t}`？"
        wrong = [f"fn show<T>(x: T) {{}}", f"fn show(x: {t}) {{}}",
                 f"fn show<T> where T: Sized {{}}"]
        explain = f"`T: {t}` 是内联 trait 约束，等价于 `where T: {t}`。"
    elif mode == 1:
        correct = f"fn show(x: impl {t}) {{}}"
        prompt = f"用 `impl {t}` 作为参数类型，等价于下面哪种写法？"
        wrong = [f"fn show<T: {t}>(x: &T) {{}}", f"fn show(x: Box<dyn {t}>) {{}}",
                 f"fn show(x: &{t}) {{}}"]
        explain = f"`impl {t}` 是泛型参数的语法糖，等价于 `fn show<T: {t}>(x: T)`。"
    else:
        correct = "可以，只要 T: Send"
        prompt = f"把 `T` 挪到另一个线程（thread::spawn），泛型函数需要加什么约束？"
        wrong = ["不需要约束", "T: Clone", "T: Copy"]
        explain = f"跨线程转移所有权要求 `T: Send`（多数常见类型自动满足）。"
    return with_explain(
        choice(seeded(_SUBJECT, "trait_bound", idx), prompt, correct, wrong),
        explain, topic="泛型与 trait", goal="写对泛型约束",
        points=["T: Trait 是内联约束", "impl Trait 是语法糖", "跨线程需要 Send"],
    )


def _build_derive(idx: int) -> dict:
    """derive 能自动派生的 trait。容量 = 6×2。"""
    cases = [("Debug", True), ("Clone", True), ("Copy", True),
             ("PartialEq", True), ("Display", False), ("Default", True)]
    ci, mode = decompose(idx, [len(cases), 2])
    tr, auto = cases[ci]
    if mode == 0:
        prompt = f"`#[derive({tr})]` 能让编译器自动派生 `{tr}` 吗？"
        correct = "能" if auto else "不能，需要手写 impl"
        wrong = ["不能，需要手写 impl"] if auto else ["能", "只能用于枚举"]
        explain = (f"{tr} 是标准库提供的 derive 宏" if auto
                   else f"{tr} 没有 derive，需要手动实现（因为格式由你决定）")
    else:
        prompt = f"想让结构体可以直接用 `{{:?}}` 打印，应该 derive 哪个 trait？"
        correct = "Debug"
        wrong = ["Display", "Clone", "Copy"]
        explain = "`{:?}` 走 Debug 格式；`{}` 需要 Display（不能 derive）。"
    return with_explain(
        choice(seeded(_SUBJECT, "derive", idx), prompt, correct, wrong),
        explain, topic="泛型与 trait", goal="记住常见 derive",
        points=["Debug/Clone/Copy/PartialEq/Default 可 derive", "Display 不能"],
    )


def _build_generic(idx: int) -> dict:
    """泛型函数调用/类型推断。容量 = 5×4。"""
    vals = [1, 42, -7, 100, 3]
    funcs = [("identity", "x"), ("double", "x * 2"), ("shout", 'format!("{}!", x)')]
    vi, fi = decompose(idx, [len(vals), len(funcs)])
    v = vals[vi]
    name, body = funcs[fi]
    if fi == 0:
        correct = f"identity({v}) = {v}"
    elif fi == 1:
        correct = f"double({v}) = {v * 2}"
    else:
        correct = f"shout({v}) = \"{v}!\""
    prompt = (f"```rust\nfn {name}<T>(x: T) -> T where T: std::fmt::Display {{ {body} }}\n```\n"
              f"下面哪个调用能编译通过并得到正确结果？")
    wrong = [f"identity({v}) = \"{v}\"", f"double({v}) = {v}", f"shout({v}) = {v}"]
    return with_explain(
        choice(seeded(_SUBJECT, "generic", idx), prompt, correct, wrong),
        f"泛型函数在调用点单态化（monomorphization）：编译器为具体类型生成一份代码。",
        topic="泛型与 trait", goal="理解泛型单态化",
        points=["泛型在编译期展开", "T: Display 约束可用在 format!", "零成本抽象"],
    )


# ==========================================================================
# 10. 生命周期
# ==========================================================================
_LIFE_CASES = [
    ("""fn longest<'a>(x: &'a str, y: &'a str) -> &'a str {
    if x.len() > y.len() { x } else { y }
}""", "合法", "返回值的生命周期与两个入参绑定，这是标准的生命周期标注。"),
    ("""fn bad<'a>(x: &str) -> &'a str {
    x
}""", "编译错误", "输出生命周期 'a 没有出现在任何输入参数上，编译器无法推断。"),
    ("""fn f(s: &str) -> &str {
    s
}""", "合法", "只有一个输入引用时，生命周期省略规则可以自动推导。"),
    ("""fn f() -> &str {
    "literal"
}""", "合法", "字符串字面量是 &'static str，可以安全返回。"),
    ("""fn f() -> &str {
    let s = String::from("hi");
    &s
}""", "编译错误", "返回局部变量的引用，s 在函数结束时就被 drop 了（悬垂引用）。"),
]


def _build_lifetime(idx: int) -> dict:
    """生命周期标注正误。容量 = 5 × 外壳。"""
    shells = ["", " // 单引用", " // 静态串", "", " // 局部变量"]
    si, ci = decompose(idx, [len(shells), len(_LIFE_CASES)])
    code, correct, explain = _LIFE_CASES[ci]
    wrong = [c for c in ["合法", "编译错误", "运行时 panic"] if c != correct][:2] + ["运行时 panic"]
    return with_explain(
        choice(seeded(_SUBJECT, "lifetime", idx),
               "下面这个函数能否通过编译？\n\n```rust\n" + code + "\n```", correct, wrong),
        explain, topic="生命周期", goal="判断引用是否活得够久",
        points=["输出生命周期必须来自输入", "局部变量的引用不能返回",
                "字面量是 'static", "只有一个引用时可省略"],
    )


# ==========================================================================
# 11. 模块与 crate
# ==========================================================================
def _build_use_path(idx: int) -> dict:
    """use 路径。容量 = 6×3。"""
    items = [("std::collections::HashMap", "std", "collections"),
             ("std::io::Read", "std", "io"),
             ("std::fs::File", "std", "fs"),
             ("crate::utils::helper", "crate", "utils"),
             ("super::Config", "super", "父模块"),
             ("self::inner::run", "self", "当前模块")]
    ii, mode = decompose(idx, [len(items), 3])
    path, root, sub = items[ii]
    if mode == 0:
        correct, prompt = root, f"`use {path};` 里最前面的 `{root}` 指的是？"
        wrong = [sub, "external crate", "std"]
        explain = f"`{root}` 是路径起点：std 是标准库、crate 是当前 crate 根、super 是父模块、self 是当前模块。"
    elif mode == 1:
        correct, prompt = f"{root}::{sub}", f"`use {path};` 引入的路径前缀是？"
        wrong = [f"{root}", f"{sub}::", f"{root}::{sub}::"]
        explain = f"use 语句写的是从 `{root}` 到 `{sub}` 的路径，最后一段是类型/函数名。"
    else:
        correct, prompt = f"use {path};", f"要把 `{path.split('::')[-1]}` 引入当前作用域，应该写？"
        wrong = [f"pub {path};", f"mod {path.split('::')[-1]};", f"extern crate {path};"]
        explain = f"`use {path};` 就是把该路径下的条目带入当前作用域。"
    return with_explain(
        choice(seeded(_SUBJECT, "use_path", idx), prompt, correct, wrong),
        explain, topic="模块与 crate", goal="读懂 use 路径",
        points=["std 标准库", "crate 当前 crate", "super 父模块", "self 当前模块"],
    )


def _build_pub(idx: int) -> dict:
    """pub 可见性。容量 = 4×3。"""
    cases = [
        ("mod m { pub fn f() {} }\nfn main() { m::f(); }", "能编译", "pub 让 f 对父模块可见。"),
        ("mod m { fn f() {} }\nfn main() { m::f(); }", "编译错误", "没 pub 的 f 只在 m 内部可见。"),
        ("mod m { pub struct S { pub a: i32, b: i32 } }\nfn main() { let s = m::S { a: 1, b: 2 }; }",
         "编译错误", "结构体的字段也要单独 pub，b 是私有的。"),
        ("pub mod m { pub fn f() {} }", "能编译", "模块和函数都 pub 才能被外部访问。"),
    ]
    ci, mode = decompose(idx, [len(cases), 3])
    code, correct, explain = cases[ci]
    wrong = [c for c in ["能编译", "编译错误", "运行时错误"] if c != correct][:2]
    return with_explain(
        choice(seeded(_SUBJECT, "pub", idx),
               "这段代码能编译吗？\n\n```rust\n" + code + "\n```", correct, wrong),
        explain, topic="模块与 crate", goal="掌握 pub 可见性规则",
        points=["pub 让条目对父模块可见", "字段也要 pub", "默认私有"],
    )


def _build_thread_join(idx: int) -> dict:
    """thread::spawn + join。容量 = 4×3。"""
    vals = [1, 7, 42, 0]
    vi, mode = decompose(idx, [len(vals), 3])
    v = vals[vi]
    if mode == 0:
        correct, prompt = str(v), f"`thread::spawn(|| {v}).join().unwrap()` 的结果是？"
        wrong = [f"Some({v})", "()", "Ok(())"]
        explain = f"join() 返回 Result<T, Box<dyn Any>>，unwrap 后就是线程的返回值 {v}。"
    elif mode == 1:
        correct, prompt = "需要 move 闭包", f"闭包要捕获外部 String 并在线程里使用，应该怎么写？"
        wrong = ["直接捕获就行", "用 & 引用捕获", "用 static 引用"]
        explain = "线程可能比当前作用域活得久，必须 move 把所有权交给线程。"
    else:
        correct, prompt = "thread::spawn 会返回 JoinHandle", f"`thread::spawn(|| {{ 1 }})` 的返回值类型是？"
        wrong = ["() 什么也不返回", "Result<i32>", "i32"]
        explain = "spawn 返回 JoinHandle<T>，用 join() 等线程结束并取返回值。"
    return with_explain(
        choice(seeded(_SUBJECT, "thread_join", idx), prompt, correct, wrong),
        explain, topic="并发", goal="用 thread::spawn + join",
        points=["spawn 立即返回句柄", "join 等待并取返回值", "跨线程要 move"],
    )


def _build_arc_mutex(idx: int) -> dict:
    """Arc<Mutex<T>> 计数。容量 = 4×4。"""
    init, inc = decompose(idx, [4, 4])
    base, n = init, inc + 1
    prompt = (f"```rust\nlet c = Arc::new(Mutex::new({base}));\n"
              f"let c2 = Arc::clone(&c);\n{{\n    let mut g = c2.lock().unwrap();\n"
              f"    *g += {n};\n}}\nprintln!(\"{{}}\", *c.lock().unwrap());\n```\n打印结果是？")
    correct = str(base + n)
    wrong = [str(base), str(n), str(base + n + 1)]
    return with_explain(
        choice(seeded(_SUBJECT, "arc_mutex", idx), prompt, correct, wrong),
        f"`Arc::clone` 增加引用计数（共享同一份数据），`lock()` 拿到互斥锁守卫，"
        f"修改后原值变成 {base + n}。",
        topic="并发", goal="用 Arc<Mutex<T>> 共享可变状态",
        points=["Arc 共享所有权", "Mutex 提供互斥访问", "lock() 返回 Result<Guard>"],
    )


# ==========================================================================
# 注册
# ==========================================================================
FAMILIES = [
    GenFamily(1, "arith_div", "基础入门", "算清整数除法和取模",
              ["/ 向零截断", "% 余数符号跟被除数"], 2, 1, 1440, _build_arith_div, variant_dim=40),
    GenFamily(1, "shadow", "基础入门", "分清遮蔽和 mut",
              ["let 遮蔽是新绑定", "mut 原地改值"], 4, 1, 32, _build_shadow, variant_dim=40),
    GenFamily(1, "print_macro", "基础入门", "记住 println! 格式符",
              ["{:?} Debug", "{:>5} 右对齐", "{:05} 零填充"], 4, 1, 36, _build_print_macro, variant_dim=40),
    GenFamily(2, "move_use", "所有权与借用", "判断 move / borrow 合法性",
              ["赋值会 move", "Copy 是复制", "借用规则"], 5, 2, 32, _build_move_use, variant_dim=40),
    GenFamily(2, "copy_sem", "所有权与借用", "记住哪些类型是 Copy",
              ["基本类型是 Copy", "String/Vec 不是"], 4, 2, 96, _build_copy_semantics, variant_dim=40),
    GenFamily(3, "num_range", "类型系统", "记住整型范围",
              ["i8 -128..127", "u8 0..255", "i32 ±21亿"], 4, 2, 64, _build_num_range, variant_dim=40),
    GenFamily(3, "size_of", "类型系统", "记住类型大小",
              ["i32/f32 = 4", "i64/f64 = 8", "char = 4"], 3, 2, 42, _build_size_of, variant_dim=40),
    GenFamily(3, "str_len", "类型系统", "区分字节长度和字符数",
              ["len 是字节数", "chars().count 是字符"], 4, 2, 48, _build_str_len, variant_dim=40),
    GenFamily(4, "match_range", "流程控制", "会读 match 范围模式",
              ["..= 闭区间", ".. 左闭右开"], 4, 2, 48, _build_match_range, variant_dim=40),
    GenFamily(4, "loop_break", "流程控制", "跟踪 loop + break 累加",
              ["break 立刻跳出", "loop 靠 break 返回"], 3, 2, 25, _build_loop_break, variant_dim=40),
    GenFamily(4, "if_let", "流程控制", "读懂 if let",
              ["模式匹配简写", "不匹配走 else"], 3, 2, 16, _build_if_let, variant_dim=40),
    GenFamily(5, "fn_return", "函数与闭包", "尾表达式 vs return",
              ["尾表达式不加分号", "return 可提前"], 4, 2, 48, _build_fn_return, variant_dim=40),
    GenFamily(5, "closure_cap", "函数与闭包", "选对闭包捕获方式",
              ["默认按引用", "修改要 &mut", "move 带走"], 4, 2, 12, _build_closure_capture, variant_dim=40),
    GenFamily(5, "iter_chain", "函数与闭包", "顺着迭代器链算结果",
              ["filter 过滤", "map 转换", "sum 求和"], 4, 2, 24, _build_iter_chain, variant_dim=40),
    GenFamily(6, "struct_update", "结构体与枚举", "理解结构体更新语法",
              ["..base 复用字段", "非 Copy 会 move"], 4, 2, 24, _build_struct_update, variant_dim=40),
    GenFamily(6, "option_map", "结构体与枚举", "用 Option 组合子",
              ["map 转换", "and_then 链式", "unwrap_or 默认"], 4, 2, 20, _build_option_map, variant_dim=40),
    GenFamily(6, "enum_match", "结构体与枚举", "读懂带字段枚举",
              ["变体可带字段", "match 要穷尽"], 3, 2, 4, _build_enum_match, variant_dim=40),
    GenFamily(7, "vec_ops", "集合", "跟踪 Vec 增删",
              ["push 追加", "pop 移除末尾"], 4, 2, 72, _build_vec_ops, variant_dim=40),
    GenFamily(7, "hashmap_ins", "集合", "HashMap insert 覆盖",
              ["同 key 覆盖", "get 返回 Option"], 4, 2, 25, _build_hashmap_insert, variant_dim=40),
    GenFamily(7, "str_ops", "集合", "熟悉 String 方法",
              ["len 字节数", "to_uppercase 新串"], 3, 2, 24, _build_str_ops, variant_dim=40),
    GenFamily(8, "result_match", "错误处理", "用 match 处理 Result",
              ["Ok/Err 两变体", "match 穷尽"], 4, 2, 12, _build_result_match, variant_dim=40),
    GenFamily(8, "unwrap", "错误处理", "分清 unwrap/expect/unwrap_or",
              ["unwrap 遇 None panic", "expect 带消息"], 4, 2, 12, _build_unwrap, variant_dim=40),
    GenFamily(8, "option_qmark", "错误处理", "理解 ? 提前返回",
              ["? 解包 Some", "None 提前返回"], 4, 2, 16, _build_option_qmark, variant_dim=40),
    GenFamily(9, "trait_bound", "泛型与 trait", "写对泛型约束",
              ["T: Trait 内联约束", "impl Trait 语法糖"], 4, 2, 12, _build_trait_bound, variant_dim=40),
    GenFamily(9, "derive", "泛型与 trait", "记住常见 derive",
              ["Debug/Clone/Copy 可派生", "Display 不行"], 3, 2, 12, _build_derive, variant_dim=40),
    GenFamily(9, "generic", "泛型与 trait", "理解泛型单态化",
              ["编译期展开", "零成本抽象"], 3, 2, 15, _build_generic, variant_dim=40),
    GenFamily(10, "lifetime", "生命周期", "判断引用是否活得够久",
              ["输出来自输入", "局部引用不能返回"], 5, 3, 25, _build_lifetime, variant_dim=40),
    GenFamily(11, "use_path", "模块与 crate", "读懂 use 路径",
              ["std/crate/super/self"], 3, 2, 18, _build_use_path, variant_dim=40),
    GenFamily(11, "pub", "模块与 crate", "掌握 pub 可见性",
              ["默认私有", "字段也要 pub"], 3, 2, 12, _build_pub, variant_dim=40),
    GenFamily(12, "thread_join", "并发", "用 thread::spawn + join",
              ["spawn 返回句柄", "join 取返回值"], 4, 3, 12, _build_thread_join, variant_dim=40),
    GenFamily(12, "arc_mutex", "并发", "用 Arc<Mutex<T>> 共享可变状态",
              ["Arc 共享所有权", "Mutex 互斥"], 4, 3, 16, _build_arc_mutex, variant_dim=40),
]

#: 与其他科区分开（Linux 26000 / K8s 22000 都出现过）
TARGET = 26000
#: 注册时实测真实容量（手写容量必有偏差，实测不会）
finalize(FAMILIES)
