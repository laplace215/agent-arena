from __future__ import annotations

import pytest

from src.tools import ToolError, calculator


def test_simple_arithmetic() -> None:
    assert calculator("2 + 2") == "4"


def test_sqrt() -> None:
    assert calculator("sqrt(16)") == "4"


def test_symbolic_keeps_variables() -> None:
    result = calculator("x**2 + 2*x + 1")
    assert "x" in result and "2" in result


def test_empty_expression_rejected() -> None:
    with pytest.raises(ToolError, match="empty"):
        calculator("   ")


def test_garbage_rejected() -> None:
    with pytest.raises(ToolError, match="cannot parse"):
        calculator("2 +/ 3")
