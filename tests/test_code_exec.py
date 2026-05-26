from __future__ import annotations

import pytest

from src.tools import ToolError, code_exec


def test_basic_stdout() -> None:
    result = code_exec("print('hello')")
    assert result.returncode == 0
    assert result.stdout.strip() == "hello"
    assert result.stderr == ""


def test_runtime_error_captured() -> None:
    result = code_exec("raise ValueError('boom')")
    assert result.returncode != 0
    assert "ValueError" in result.stderr
    assert "boom" in result.stderr


def test_compute() -> None:
    result = code_exec("print(sum(range(10)))")
    assert result.stdout.strip() == "45"


def test_timeout() -> None:
    with pytest.raises(ToolError, match="timeout"):
        code_exec("import time; time.sleep(5)", timeout=0.5)
