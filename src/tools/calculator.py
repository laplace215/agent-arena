from __future__ import annotations

from sympy import sympify
from sympy.core.sympify import SympifyError

from .errors import ToolError


def calculator(expression: str) -> str:
    """Evaluate a math expression with sympy and return the result as a string."""
    if not expression.strip():
        raise ToolError("calculator: empty expression")
    try:
        result = sympify(expression, evaluate=True)
    except (SympifyError, SyntaxError, TypeError, ValueError) as exc:
        raise ToolError(f"calculator: cannot parse expression: {expression!r}") from exc
    return str(result)
