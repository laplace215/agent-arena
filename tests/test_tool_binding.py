from __future__ import annotations

from pathlib import Path

from src.agents import build_tools
from src.tools import InMemoryBackend, Triple


def test_build_tools_exposes_five_named_tools(tmp_path: Path) -> None:
    tools = build_tools(allowed_root=tmp_path)
    names = sorted(t.name for t in tools)
    assert names == sorted([
        "calculator_tool",
        "file_io_tool",
        "code_exec_tool",
        "web_search_tool",
        "kg_retrieve_tool",
    ])


def test_calculator_tool_returns_string(tmp_path: Path) -> None:
    tools = {t.name: t for t in build_tools(allowed_root=tmp_path)}
    assert tools["calculator_tool"].invoke({"expression": "2+2"}) == "4"


def test_calculator_tool_wraps_errors_as_text(tmp_path: Path) -> None:
    tools = {t.name: t for t in build_tools(allowed_root=tmp_path)}
    out = tools["calculator_tool"].invoke({"expression": "2 +/ 3"})
    assert out.startswith("ERROR:")


def test_file_io_tool_curry(tmp_path: Path) -> None:
    tools = {t.name: t for t in build_tools(allowed_root=tmp_path)}
    tools["file_io_tool"].invoke({"action": "write", "path": "x.txt", "content": "hi"})
    assert tools["file_io_tool"].invoke({"action": "read", "path": "x.txt"}) == "hi"


def test_kg_retrieve_tool_uses_injected_backend(tmp_path: Path) -> None:
    backend = InMemoryBackend([Triple("Trane", "headquartered_in", "Davidson")])
    tools = {t.name: t for t in build_tools(allowed_root=tmp_path, kg_backend=backend)}
    out = tools["kg_retrieve_tool"].invoke({"query": "Trane headquartered"})
    assert "Trane" in out and "Davidson" in out
