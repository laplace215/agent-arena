from __future__ import annotations

from pathlib import Path

from langchain_core.messages import AIMessage

from src.agents import build_tools, run_single_llm
from tests._stub_llm import StubChatModel


def test_single_llm_executes_one_tool_then_summarizes(tmp_path: Path) -> None:
    canned = [
        AIMessage(
            content="",
            tool_calls=[{
                "name": "calculator_tool",
                "args": {"expression": "2+2"},
                "id": "tc1",
                "type": "tool_call",
            }],
        ),
        AIMessage(content="The answer is 4."),
    ]
    llm = StubChatModel(responses=canned)
    tools = build_tools(allowed_root=tmp_path)
    result = run_single_llm("what is 2+2?", llm=llm, tools=tools)
    assert result.final_answer == "The answer is 4."
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0]["name"] == "calculator_tool"


def test_single_llm_returns_first_response_when_no_tool_call(tmp_path: Path) -> None:
    llm = StubChatModel(responses=[AIMessage(content="No tools needed: 42.")])
    tools = build_tools(allowed_root=tmp_path)
    result = run_single_llm("trivial", llm=llm, tools=tools)
    assert result.final_answer == "No tools needed: 42."
    assert result.tool_calls == []
