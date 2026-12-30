"""AST 静态扫描：两后端共用。

命中即拒绝并给中文提示。**这是教学沙箱，不是安全沙箱** —— 界面上必须如实说明。
Android 上更要在「关于」页写明：学员代码与 App 同进程，恶意代码理论上可以读取
App 私有数据。
"""

from __future__ import annotations

import ast

#: 直接拦截的模块
BLOCKED_MODULES = {
    "subprocess": "手机和电脑上都不允许启动子进程",
    "socket": "不允许联网",
    "ctypes": "不允许直接操作底层内存",
    "multiprocessing": "不允许创建额外进程",
    "signal": "不允许修改信号处理",
    "curses": "这个环境没有终端界面库",
    "tkinter": "这个环境没有图形界面库（课程在 App 里，不需要再开窗口）",
    "readline": "这个环境没有 readline",
    "crypt": "这个环境没有 crypt",
    "grp": "这个环境没有 grp",
    "nis": "这个环境没有 nis",
    "spwd": "这个环境没有 spwd",
    "ensurepip": "这个环境不允许安装包",
    "pydoc_data": "这个环境不需要 pydoc_data",
    "dbm": "这个环境没有 dbm",
}

#: 拦截的属性调用（模块名, 属性名）→ 中文提示
BLOCKED_CALLS = {
    ("os", "system"): "不允许执行系统命令",
    ("os", "popen"): "不允许执行系统命令",
    ("os", "fork"): "不允许创建进程",
    ("os", "execv"): "不允许执行系统命令",
    ("os", "execve"): "不允许执行系统命令",
    ("os", "spawn"): "不允许创建进程",
    ("os", "remove"): "不允许删除文件",
    ("os", "unlink"): "不允许删除文件",
    ("os", "rmdir"): "不允许删除目录",
    ("shutil", "rmtree"): "不允许删除目录",
    ("shutil", "move"): "不允许移动文件",
    ("sys", "settrace"): "不允许修改调试钩子",
    ("sys", "setprofile"): "不允许修改调试钩子",
    ("sys", "exit"): "不允许直接退出程序",
    ("builtins", "eval"): "不允许使用 eval",
    ("builtins", "exec"): "不允许在代码里再套 exec",
}

#: 允许导入的模块（Android 后端用；桌面端只拦 BLOCKED_MODULES）
ANDROID_WHITELIST = {
    "math", "random", "string", "datetime", "json", "csv", "re",
    "itertools", "functools", "collections", "heapq", "pathlib", "os",
    "sys", "io", "time", "typing", "dataclasses", "statistics",
    "fractions", "decimal", "copy", "textwrap", "unicodedata",
    "hashlib", "base64", "abc", "enum", "operator", "bisect", "array",
}


def scan(code: str, whitelist: set[str] | None = None) -> str:
    """扫描代码，返回拦截原因；空字符串表示通过。"""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        # 语法错误不在这里拦，交给真实解释器报错（错误也是教材）
        return ""

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                reason = _check_module(alias.name, whitelist)
                if reason:
                    return reason
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                continue
            reason = _check_module(module, whitelist)
            if reason:
                return reason
        elif isinstance(node, ast.Call):
            reason = _check_call(node)
            if reason:
                return reason
    return ""


def _check_module(name: str, whitelist: set[str] | None) -> str:
    root = name.split(".")[0]
    if root in BLOCKED_MODULES:
        return f"不允许导入 {root}：{BLOCKED_MODULES[root]}"
    if whitelist is not None and root not in whitelist:
        return f"这个环境只允许导入基础库，{name} 不在白名单里"
    return ""


def _check_call(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        key = (func.value.id, func.attr)
        if key in BLOCKED_CALLS:
            return f"不允许调用 {func.value.id}.{func.attr}：{BLOCKED_CALLS[key]}"
    if isinstance(func, ast.Name) and func.id in {"eval", "exec", "compile", "__import__"}:
        return f"不允许直接调用 {func.id}()"
    return ""


def limits():
    """桌面后端的 preexec_fn：限制 CPU / 内存 / 进程数 / 文件大小。

    Windows 没有 `resource` 模块（Unix 专有）——直接 return None，
    让 subprocess 用默认（preexec_fn=None 合法）。
    代价：Windows 上没有 CPU/内存硬限制，只有 subprocess 的 timeout 兜底。
    够用：学员代码是浏览器提交的、不是不可信网络输入；App 离线单机用。

    原来在 Windows 上这里 `import resource` 会抛 ImportError，
    整个 preexec_fn 失败 → 子进程起不来 → /api/run 全部返回
    "执行器异常：No module named 'resource'"，等于刷题功能不可用。
    """
    try:
        import resource
    except ImportError:
        return None

    def _apply():
        # 逐条 try：macOS 上 RLIMIT_AS 无法低于当前占用（报
        # "current limit exceeds maximum limit"），设失败不能影响后续限制，
        # 更不能让整个 preexec_fn 失败（那会让子进程直接起不来）。
        for name, value in (
            # soft(5) 必须小于 hard(8)：soft 触发时发 SIGXCPU（可被捕获、默认终止），
            # hard 才是 SIGKILL。两者相等时 Linux 会直接给 SIGKILL（-9）而不是
            # SIGXCPU（-24），后端就认不出「是跑太久被杀的」——CI 上就这么错过一次。
            ("RLIMIT_CPU", (5, 8)),
            ("RLIMIT_AS", (512 * 1024 * 1024, 512 * 1024 * 1024)),
            ("RLIMIT_FSIZE", (4 * 1024 * 1024, 4 * 1024 * 1024)),
        ):
            try:
                resource.setrlimit(getattr(resource, name), value)
            except (ValueError, OSError):
                pass

    return _apply
