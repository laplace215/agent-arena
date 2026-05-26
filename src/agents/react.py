from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool


@dataclass
class ReActResult:
    final_answer: str
    step_count: int


def run_react(
    task: str,
    *,
    llm: BaseChatModel,
    tools: list[BaseTool],
    max_steps: int = 10,
    callbacks: list[BaseCallbackHandler] | None = None,
) -> ReActResult:
    """Arch-2: ReAct loop via ``langgraph.prebuilt.create_react_agent``.

    ``step_count`` counts every message added by the agent (AI and Tool
    messages), so a "thought → tool → final" trace reports 2 steps.
    """
    from langgraph.prebuilt import create_react_agent

    agent = create_react_agent(llm, tools)
    config: dict[str, Any] = {"recursion_limit": max_steps * 2 + 5}
    if callbacks:
        config["callbacks"] = callbacks
    result = agent.invoke({"messages": [HumanMessage(content=task)]}, config=config)
    messages = result["messages"]
    final = messages[-1]
    answer = final.content if isinstance(final.content, str) else str(final.content)
    return ReActResult(final_answer=answer, step_count=len(messages) - 1)
