from __future__ import annotations

from pathlib import Path

from langchain_core.messages import AIMessage

from src.agents import build_tools, run_multi_agent
from src.agents.multi_agent import parse_subtasks, parse_verdict
from tests._stub_llm import StubChatModel


def test_parse_subtasks_handles_numbered_and_bare_lines() -> None:
    text = "1. fetch the page\n2) parse the title\n- dangling line\n\n3: third"
    assert parse_subtasks(text) == [
        "fetch the page",
        "parse the title",
        "- dangling line",
        "third",
    ]


def test_parse_verdict_extracts_keyword() -> None:
    assert parse_verdict("ACCEPT looks fine") == "ACCEPT"
    assert parse_verdict("retry: needs more detail") == "RETRY"
    assert parse_verdict("we should ABORT here") == "ABORT"
    assert parse_verdict("") == "ACCEPT"
    assert parse_verdict("looks ok actually") == "ACCEPT"


def test_multi_agent_single_subtask_accepted_first_try(tmp_path: Path) -> None:
    canned = [
        AIMessage(content="1. answer the question"),       # planner
        AIMessage(content="The answer is 4."),              # worker (ReAct, no tool)
        AIMessage(content="ACCEPT correct and complete"),   # critic
        AIMessage(content="Final: 4."),                     # finalizer
    ]
    llm = StubChatModel(responses=canned)
    tools = build_tools(allowed_root=tmp_path)
    result = run_multi_agent("what is 2+2?", llm=llm, tools=tools)
    assert result.subtasks == ["answer the question"]
    assert result.subtask_results == ["The answer is 4."]
    assert result.critic_verdicts == ["ACCEPT"]
    assert result.retry_count == 0
    assert result.aborted is False
    assert result.final_answer == "Final: 4."


def test_multi_agent_retry_then_accept(tmp_path: Path) -> None:
    canned = [
        AIMessage(content="1. solve the problem"),       # planner
        AIMessage(content="first guess"),                 # worker pass 1
        AIMessage(content="RETRY: try again with care"),  # critic 1
        AIMessage(content="second, better answer"),       # worker pass 2
        AIMessage(content="ACCEPT good"),                 # critic 2
        AIMessage(content="Final assembled answer."),     # finalizer
    ]
    llm = StubChatModel(responses=canned)
    tools = build_tools(allowed_root=tmp_path)
    result = run_multi_agent("hard task", llm=llm, tools=tools)
    assert result.subtask_results == ["second, better answer"]
    assert result.critic_verdicts == ["RETRY", "ACCEPT"]
    assert result.retry_count == 1
    assert result.final_answer == "Final assembled answer."


def test_multi_agent_abort_short_circuits_to_finalizer(tmp_path: Path) -> None:
    canned = [
        AIMessage(content="1. impossible step\n2. unreached step"),
        AIMessage(content="cannot proceed"),       # worker
        AIMessage(content="ABORT: missing info"),  # critic
        AIMessage(content="Final: aborted run."),  # finalizer
    ]
    llm = StubChatModel(responses=canned)
    tools = build_tools(allowed_root=tmp_path)
    result = run_multi_agent("doomed", llm=llm, tools=tools)
    assert result.subtasks == ["impossible step", "unreached step"]
    assert result.subtask_results == ["cannot proceed"]
    assert result.critic_verdicts == ["ABORT"]
    assert result.aborted is True
    assert result.final_answer == "Final: aborted run."


def test_multi_agent_retry_budget_exhausted_advances(tmp_path: Path) -> None:
    canned = [
        AIMessage(content="1. only step"),
        AIMessage(content="attempt 1"),
        AIMessage(content="RETRY one"),
        AIMessage(content="attempt 2"),
        AIMessage(content="RETRY two"),
        AIMessage(content="attempt 3"),
        AIMessage(content="RETRY three"),  # budget exhausted -> advance anyway
        AIMessage(content="Final: gave up after retries."),
    ]
    llm = StubChatModel(responses=canned)
    tools = build_tools(allowed_root=tmp_path)
    result = run_multi_agent(
        "stubborn task", llm=llm, tools=tools, max_retries_per_subtask=2
    )
    assert result.retry_count == 2
    assert result.critic_verdicts == ["RETRY", "RETRY", "RETRY"]
    assert result.subtask_results == ["attempt 3"]
    assert result.aborted is False
    assert result.final_answer == "Final: gave up after retries."
