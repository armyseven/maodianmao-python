"""执行器测试：桌面后端、Android 后端（桌面 pytest 直接覆盖）、沙箱、超时。"""

from __future__ import annotations

import sys

import pytest

from pylearn.runner import sandbox
from pylearn.runner.android import run_android
from pylearn.runner.backend import for_platform
from pylearn.runner.desktop import DesktopBackend


class TestDesktopBackend:
    def test_captures_stdout(self):
        result = DesktopBackend().run("print('ok')")
        assert result.ok
        assert result.stdout == "ok\n"
        assert result.exit_code == 0

    def test_traceback_filename_is_student_code(self):
        result = DesktopBackend().run("raise ValueError('boom')")
        assert result.exit_code == 1
        assert 'File "<学员代码>"' in result.stderr
        assert "ValueError: boom" in result.stderr

    def test_stdin_is_injected(self):
        result = DesktopBackend().run("print(input() * 2)", stdin_text="21\n")
        assert result.stdout == "2121\n"

    def test_timeout(self):
        result = DesktopBackend().run("while True: pass", timeout_s=2.0)
        assert result.timed_out
        assert result.exit_code == -1

    @pytest.mark.skipif(sys.platform == "win32",
                        reason="Windows 没有 resource 模块（无 RLIMIT_CPU），"
                               "只能靠 subprocess timeout 兜底，exit_code 是 -1 不是 -24")
    def test_infinite_loop_killed_by_cpu_limit(self):
        """RLIMIT_CPU 会在 subprocess timeout 之前触发，同样算超时。"""
        result = DesktopBackend().run("while True: pass")
        assert result.timed_out
        assert result.exit_code == -24

    def test_exit_code_from_system_exit(self):
        result = DesktopBackend().run("raise SystemExit(3)")
        assert result.exit_code == 3

    def test_output_is_utf8(self):
        result = DesktopBackend().run("print('中文')")
        assert result.stdout == "中文\n"


class TestAndroidBackend:
    """Android 后端在桌面 pytest 里被完整覆盖（超时/异常/截断/白名单）。"""

    def test_basic_run(self):
        result = run_android("print('hello')")
        assert result.ok
        assert result.stdout == "hello\n"
        assert result.backend == "android"

    def test_traceback_filename_matches_desktop(self):
        android = run_android("raise ValueError('boom')")
        desktop = DesktopBackend().run("raise ValueError('boom')")
        # 两边文件名必须一致，否则"逐字节一致"永远过不了
        assert 'File "<学员代码>"' in android.stderr
        assert 'File "<学员代码>"' in desktop.stderr

    def test_stdin_injected(self):
        result = run_android("print(input() + '!')", stdin_text="hi\n")
        assert result.stdout == "hi!\n"

    def test_instruction_budget_timeout(self):
        result = run_android("while True: pass", timeout_s=5.0, max_ops=50_000)
        assert result.timed_out
        assert "超时" in result.stderr

    def test_exception_reported(self):
        result = run_android("print(1 / 0)")
        assert result.exit_code == 1
        assert "ZeroDivisionError" in result.stderr

    def test_module_whitelist_blocks_numpy(self):
        result = run_android("import numpy")
        assert result.blocked
        assert "numpy" in result.blocked

    def test_module_whitelist_allows_math(self):
        result = run_android("import math\nprint(math.sqrt(9))")
        assert result.ok
        assert result.stdout == "3.0\n"

    def test_sandbox_blocks_subprocess(self):
        result = run_android("import subprocess")
        assert result.blocked
        assert "subprocess" in result.blocked

    def test_output_truncated(self, monkeypatch):
        from pylearn import config

        monkeypatch.setattr(config, "MAX_OUTPUT_BYTES", 32)
        result = run_android("print('x' * 200)")
        assert result.truncated
        assert "截断" in result.stdout


class TestSandbox:
    def test_blocks_os_system(self):
        assert sandbox.scan("import os\nos.system('ls')")

    def test_blocks_socket(self):
        assert sandbox.scan("import socket")

    def test_allows_plain_code(self):
        assert sandbox.scan("for i in range(3):\n    print(i)") == ""

    def test_syntax_error_not_blocked(self):
        # 语法错误交给解释器报，沙箱不抢活
        assert sandbox.scan("def f(:\n") == ""

    def test_blocks_eval(self):
        assert sandbox.scan("eval('1+1')")

    def test_blocks_sys_settrace(self):
        assert sandbox.scan("import sys\nsys.settrace(None)")


class TestBackendSelection:
    def test_for_platform_explicit(self):
        assert for_platform("android").name == "android"
        assert for_platform("desktop").name == "desktop"

    def test_detect_platform(self):
        from pylearn.config import detect_platform

        assert detect_platform() in {"desktop", "android"}


class TestParity:
    """桌面与 Android 对同一段代码产出完全相同的 stdout。"""

    CASES = [
        "print('hello')",
        "print(1 + 1)",
        "for i in range(3):\n    print(i)",
        "print('中文', 1, True)",
        "print([x * x for x in range(4)])",
    ]

    @pytest.mark.parametrize("code", CASES)
    def test_stdout_parity(self, code):
        assert run_android(code).stdout == DesktopBackend().run(code).stdout
