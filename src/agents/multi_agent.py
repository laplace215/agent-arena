from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, TypedDict

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph

from src.agents.react import run_react


PLANNER_PROMPT = """You are a planning agent. Break the user's task into 1 to 5 ordered subtasks.
Each subtask must be self-contained and solvable in a few tool calls.
Output one subtask per line, numbered (e.g. "1. ..."). Output nothing else.

Task: {task}
"""

CRITIC_PROMPT = """You review a worker's answer to a subtask and decide what to do next.
Reply with exactly one line starting with one of: ACCEPT, RETRY, ABORT
ACCEPT = answer is good enough to continue.
RETRY  = answer is wrong or incomplete but a re-run could fix it.
ABORT  = the subtask cannot be completed; stop here.
Follow the verdict with a short reason.

Subtask: {subtask}
Worker answer: {answer}
"""

FINALIZER_PROMPT = """Combine the per-subtask answers into a single final answer to the original task.

Task: {task}

{subtask_block}

Final answer:"""


@dataclass
class MultiAgentResult:
    final_answer: str
    subtasks: list[str] = field(default_factory=list)
    subtask_results: list[str] = field(default_factory=list)
    critic_verdicts: list[str] = field(default_factory=list)
    retry_count: int = 0
    aborted: bool = False


class _State(TypedDict, total=False):
    task: str
    subtasks: list[str]
    current_idx: int
    subtask_results: list[str]
    critic_verdicts: list[str]
    retry_count: int
    retries_for_current: int
    final_answer: str
    aborted: bool


_NUMBER_PREFIX = re.compile(r"^\s*\d+[.)\-:]?\s+(.*)$")
_VERDICTS = ("ACCEPT", "RETRY", "ABORT")


def parse_subtasks(text: str) -> list[str]:
    """Pull ordered subtasks out of the planner's free-form output."""
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _NUMBER_PREFIX.match(line)
        out.append(m.group(1).strip() if m else line)
    return out


def parse_verdict(text: str) -> str:
    """Return one of ACCEPT / RETRY / ABORT; default to ACCEPT if ambiguous."""
    stripped = text.strip()
    if not stripped:
        return "ACCEPT"
    head = stripped.split()[0].rstrip(":,.").upper()
    if head in _VERDICTS:
        return head
    upper = stripped.upper()
    for verdict in _VERDICTS:
        if verdict in upper:
            return verdict
    return "ACCEPT"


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


def run_multi_agent(
    task: str,
    *,
    llm: BaseChatModel,
    tools: list[BaseTool],
    max_retries_per_subtask: int = 2,
    worker_max_steps: int = 10,
    callbacks: list[BaseCallbackHandler] | None = None,
) -> MultiAgentResult:
    """Arch-3: Planner / Worker / Critic loop via a LangGraph ``StateGraph``.

    Same ``llm`` plays all three roles — the architecture, not the model,
    is what differs from Arch-1 / Arch-2. The worker delegates to
    :func:`run_react` so each subtask gets a real ReAct loop.
    """

    invoke_config: dict[str, Any] = {"callbacks": callbacks} if callbacks else {}

    def planner_node(state: _State) -> _State:
        msg = llm.invoke(
            [HumanMessage(content=PLANNER_PROMPT.format(task=state["task"]))],
            config=invoke_config,
        )
        subtasks = parse_subtasks(_as_text(msg.content))
        if not subtasks:
            subtasks = [state["task"]]
        return {
            "subtasks": subtasks,
            "current_idx": 0,
            "subtask_results": [],
            "critic_verdicts": [],
            "retry_count": 0,
            "retries_for_current": 0,
            "aborted": False,
        }

    def worker_node(state: _State) -> _State:
        idx = state["current_idx"]
        subtask = state["subtasks"][idx]
        react = run_react(
            subtask,
            llm=llm,
            tools=tools,
            max_steps=worker_max_steps,
            callbacks=callbacks,
        )
        results = list(state.get("subtask_results", []))
        if len(results) > idx:
            results[idx] = react.final_answer
        else:
            results.append(react.final_answer)
        return {"subtask_results": results}

    def critic_node(state: _State) -> _State:
        idx = state["current_idx"]
        subtask = state["subtasks"][idx]
        answer = state["subtask_results"][idx]
        msg = llm.invoke(
            [HumanMessage(content=CRITIC_PROMPT.format(subtask=subtask, answer=answer))],
            config=invoke_config,
        )
        verdict = parse_verdict(_as_text(msg.content))

        verdicts = list(state.get("critic_verdicts", []))
        verdicts.append(verdict)
        retries = state.get("retries_for_current", 0)
        retry_count = state.get("retry_count", 0)

        update: _State = {"critic_verdicts": verdicts}
        if verdict == "RETRY" and retries < max_retries_per_subtask:
            update["retries_for_current"] = retries + 1
            update["retry_count"] = retry_count + 1
        elif verdict == "ABORT":
            update["aborted"] = True
        else:
            update["current_idx"] = idx + 1
            update["retries_for_current"] = 0
        return update

    def finalizer_node(state: _State) -> _State:
        results = state.get("subtask_results", [])
        subtasks = state.get("subtasks", [])
        blocks = [
            f"Subtask {i + 1}: {s}\nAnswer: {r}"
            for i, (s, r) in enumerate(zip(subtasks, results))
        ]
        prompt = FINALIZER_PROMPT.format(
            task=state["task"], subtask_block="\n\n".join(blocks)
        )
        msg = llm.invoke([HumanMessage(content=prompt)], config=invoke_config)
        return {"final_answer": _as_text(msg.content)}

    def route_after_critic(state: _State) -> str:
        if state.get("aborted"):
            return "finalizer"
        if state["current_idx"] >= len(state["subtasks"]):
            return "finalizer"
        return "worker"

    graph = StateGraph(_State)
    graph.add_node("planner", planner_node)
    graph.add_node("worker", worker_node)
    graph.add_node("critic", critic_node)
    graph.add_node("finalizer", finalizer_node)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "worker")
    graph.add_edge("worker", "critic")
    graph.add_conditional_edges(
        "critic",
        route_after_critic,
        {"worker": "worker", "finalizer": "finalizer"},
    )
    graph.add_edge("finalizer", END)
    compiled = graph.compile()

    run_config: dict[str, Any] = {"recursion_limit": 100}
    if callbacks:
        run_config["callbacks"] = callbacks
    final_state = compiled.invoke({"task": task}, config=run_config)

    return MultiAgentResult(
        final_answer=final_state.get("final_answer", ""),
        subtasks=final_state.get("subtasks", []),
        subtask_results=final_state.get("subtask_results", []),
        critic_verdicts=final_state.get("critic_verdicts", []),
        retry_count=final_state.get("retry_count", 0),
        aborted=bool(final_state.get("aborted", False)),
    )
