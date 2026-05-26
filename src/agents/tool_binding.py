from __future__ import annotations

from pathlib import Path

from langchain_core.tools import BaseTool, tool

from src.tools import (
    InMemoryBackend,
    KGBackend,
    ToolError,
    calculator,
    code_exec,
    file_io,
    kg_retrieve,
    web_search,
)


def build_tools(
    *,
    allowed_root: str | Path,
    kg_backend: KGBackend | None = None,
    code_timeout: float = 10.0,
) -> list[BaseTool]:
    """Wrap the Day-2 tool functions as langchain ``BaseTool`` instances.

    Environment-bound arguments (``allowed_root``, ``kg_backend``) are curried
    so the LLM-visible schema only exposes task-relevant args.
    """
    backend: KGBackend = kg_backend if kg_backend is not None else InMemoryBackend([])

    @tool
    def calculator_tool(expression: str) -> str:
        """Evaluate a math expression with sympy. Supports arithmetic, sqrt, trig, symbolic algebra."""
        try:
            return calculator(expression)
        except ToolError as exc:
            return f"ERROR: {exc}"

    @tool
    def file_io_tool(action: str, path: str, content: str = "") -> str:
        """Read, write, or list files under the sandbox root.

        action must be one of: 'read', 'write', 'list'.
        path is relative to the sandbox root.
        content is required for 'write'.
        """
        try:
            return file_io(
                action,  # type: ignore[arg-type]
                path,
                content=(content or None),
                allowed_root=allowed_root,
            )
        except ToolError as exc:
            return f"ERROR: {exc}"

    @tool
    def code_exec_tool(code: str) -> str:
        """Run a Python snippet in a subprocess and return stdout, stderr, and the return code."""
        try:
            result = code_exec(code, timeout=code_timeout)
        except ToolError as exc:
            return f"ERROR: {exc}"
        return (
            f"returncode={result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )

    @tool
    def web_search_tool(query: str, max_results: int = 5) -> str:
        """Search the web with DuckDuckGo. Returns title / url / snippet for each hit."""
        try:
            hits = web_search(query, max_results=max_results)
        except ToolError as exc:
            return f"ERROR: {exc}"
        if not hits:
            return "(no results)"
        return "\n\n".join(f"{h.title}\n{h.url}\n{h.snippet}" for h in hits)

    @tool
    def kg_retrieve_tool(query: str, top_k: int = 5) -> str:
        """Retrieve top-k (head, relation, tail) triples from the knowledge graph."""
        try:
            triples = kg_retrieve(query, backend=backend, top_k=top_k)
        except ToolError as exc:
            return f"ERROR: {exc}"
        if not triples:
            return "(no triples)"
        return "\n".join(f"({t.head}, {t.relation}, {t.tail})" for t in triples)

    return [
        calculator_tool,
        file_io_tool,
        code_exec_tool,
        web_search_tool,
        kg_retrieve_tool,
    ]
