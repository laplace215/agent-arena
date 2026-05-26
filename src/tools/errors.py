from __future__ import annotations


class ToolError(RuntimeError):
    """Raised when a tool invocation fails in a way the agent should see."""
