from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool


@dataclass
class SingleLLMResult:
    final_answer: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def run_single_llm(
    task: str,
    *,
    llm: BaseChatModel,
    tools: list[BaseTool],
    callbacks: list[BaseCallbackHandler] | None = None,
) -> SingleLLMResult:
    """Arch-1 baseline: one tool-selection pass, execute, one summary pass.

    No Thought/Action/Observation loop. If the model emits no tool calls,
    its first response is treated as the final answer.
    """
    config: dict[str, Any] = {"callbacks": callbacks} if callbacks else {}
    bound = llm.bind_tools(tools)
    first = bound.invoke([HumanMessage(content=task)], config=config)
    assert isinstance(first, AIMessage)

    if not first.tool_calls:
        return SingleLLMResult(final_answer=_as_text(first.content), tool_calls=[])

    tool_map = {t.name: t for t in tools}
    observations: list[BaseMessage] = []
    for call in first.tool_calls:
        tool = tool_map[call["name"]]
        observation = tool.invoke(call["args"], config=config)
        observations.append(
            ToolMessage(content=str(observation), tool_call_id=call["id"])
        )

    # Second invoke: no bind_tools. Arch-1 baseline is "one tool round, then
    # summarize". Letting the model emit more tool_calls on this turn produces
    # empty content (it picked the tool-call path again) — which would show as
    # a "no_answer" failure rather than a clean Arch-1 baseline limitation.
    final = llm.invoke([HumanMessage(content=task), first, *observations], config=config)
    return SingleLLMResult(
        final_answer=_as_text(final.content),
        tool_calls=list(first.tool_calls),
    )


def _as_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for chunk in content:
            if isinstance(chunk, dict) and "text" in chunk:
                parts.append(chunk["text"])
            else:
                parts.append(str(chunk))
        return "".join(parts)
    return str(content)
