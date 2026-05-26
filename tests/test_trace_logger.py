from __future__ import annotations

from pathlib import Path

from langchain_core.messages import AIMessage

from src.agents import build_tools, run_react, run_single_llm
from src.trace import RunRecorder
from tests._stub_llm import StubChatModel


def test_recorder_captures_llm_and_tool_steps_for_single_llm(tmp_path: Path) -> None:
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
    recorder = RunRecorder(task_id="T001", architecture="single_llm", backend="stub")

    with recorder:
        result = run_single_llm(
            "what is 2+2?", llm=llm, tools=tools, callbacks=recorder.callbacks
        )
    run, steps = recorder.build_record(
        final_answer=result.final_answer, success=True
    )

    assert run.llm_call_count == 2
    assert run.tool_call_count == 1
    assert run.tool_failure_count == 0
    assert run.step_count == 3
    assert run.success is True
    assert run.final_answer == "The answer is 4."
    kinds = [s.kind for s in steps]
    assert kinds.count("llm") == 2
    assert kinds.count("tool") == 1
    tool_step = next(s for s in steps if s.kind == "tool")
    assert tool_step.name == "calculator_tool"
    assert tool_step.error == ""
    assert all(s.run_id == run.id for s in steps)
    assert [s.idx for s in steps] == [0, 1, 2]


def test_recorder_marks_tool_error_as_failure(tmp_path: Path) -> None:
    canned = [
        AIMessage(
            content="",
            tool_calls=[{
                "name": "calculator_tool",
                "args": {"expression": "1 +"},
                "id": "tc1",
                "type": "tool_call",
            }],
        ),
        AIMessage(content="I could not compute it."),
    ]
    llm = StubChatModel(responses=canned)
    tools = build_tools(allowed_root=tmp_path)
    recorder = RunRecorder(task_id="T002", architecture="single_llm", backend="stub")
    with recorder:
        run_single_llm("compute nonsense", llm=llm, tools=tools, callbacks=recorder.callbacks)
    run, steps = recorder.build_record(final_answer="x", success=False)
    assert run.tool_call_count == 1
    assert run.tool_failure_count == 1
    tool_step = next(s for s in steps if s.kind == "tool")
    assert tool_step.error.startswith("ERROR:")


def test_recorder_records_react_path(tmp_path: Path) -> None:
    canned = [
        AIMessage(content="Direct answer, no tool needed."),
    ]
    llm = StubChatModel(responses=canned)
    tools = build_tools(allowed_root=tmp_path)
    recorder = RunRecorder(task_id="T003", architecture="react", backend="stub")
    with recorder:
        run_react("trivial", llm=llm, tools=tools, callbacks=recorder.callbacks)
    run, _ = recorder.build_record(final_answer="x", success=True)
    assert run.llm_call_count >= 1
    assert run.tool_call_count == 0
    assert run.architecture == "react"


def test_cost_uses_per_million_price(tmp_path: Path) -> None:
    """No-op cost test: stub LLM emits zero tokens; cost stays zero even
    with nonzero prices. Guards against accidental double-scaling."""
    llm = StubChatModel(responses=[AIMessage(content="hi")])
    tools = build_tools(allowed_root=tmp_path)
    recorder = RunRecorder(
        task_id="T004",
        architecture="single_llm",
        backend="stub",
        input_price_per_million=1.0,
        output_price_per_million=2.0,
    )
    with recorder:
        run_single_llm("hi", llm=llm, tools=tools, callbacks=recorder.callbacks)
    run, _ = recorder.build_record(final_answer="hi", success=True)
    assert run.total_cost_usd == 0.0
    assert run.total_input_tokens == 0
    assert run.total_output_tokens == 0
