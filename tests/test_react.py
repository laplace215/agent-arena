from __future__ import annotations

from pathlib import Path

from langchain_core.messages import AIMessage

from src.agents import build_tools, run_react
from tests._stub_llm import StubChatModel


def test_react_finishes_after_one_tool_call(tmp_path: Path) -> None:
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
    result = run_react("what is 2+2?", llm=llm, tools=tools, max_steps=5)
    assert "4" in result.final_answer
    assert result.step_count >= 2


def test_react_returns_immediate_answer_when_no_tool_call(tmp_path: Path) -> None:
    llm = StubChatModel(responses=[AIMessage(content="Direct answer.")])
    tools = build_tools(allowed_root=tmp_path)
    result = run_react("trivial", llm=llm, tools=tools, max_steps=5)
    assert result.final_answer == "Direct answer."
