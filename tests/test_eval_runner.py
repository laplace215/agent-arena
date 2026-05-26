from __future__ import annotations

import json
from pathlib import Path

from langchain_core.messages import AIMessage

from src.agents import build_tools
from src.eval import Task, load_tasks, run_matrix, run_one, score_answer
from src.trace import SQLiteStore
from tests._stub_llm import StubChatModel


def test_load_tasks_skips_blank_and_comments(tmp_path: Path) -> None:
    f = tmp_path / "tasks.jsonl"
    f.write_text(
        "# header comment\n"
        + json.dumps({"id": "T1", "question": "q1", "category": "calc"})
        + "\n\n"
        + json.dumps({"id": "T2", "question": "q2"})
        + "\n"
    )
    tasks = load_tasks(f)
    assert [t.id for t in tasks] == ["T1", "T2"]
    assert tasks[0].category == "calc"


def test_run_one_persists_run_and_steps(tmp_path: Path) -> None:
    llm = StubChatModel(responses=[AIMessage(content="hello")])
    tools = build_tools(allowed_root=tmp_path)
    store = SQLiteStore(tmp_path / "trace.sqlite")
    task = Task(id="T1", question="say hello")

    run = run_one(
        task, "single_llm", "stub",
        llm=llm, tools=tools, store=store,
    )
    assert run.success is True
    assert run.final_answer == "hello"
    assert run.architecture == "single_llm"

    persisted = store.fetch_runs()
    assert len(persisted) == 1
    assert persisted[0].id == run.id
    steps = store.fetch_steps(run.id)
    assert len(steps) == run.step_count
    assert all(s.kind in {"llm", "tool"} for s in steps)


def test_run_one_records_error_as_failure(tmp_path: Path) -> None:
    class _BoomLLM(StubChatModel):
        def _generate(self, *a, **kw):  # type: ignore[override]
            raise RuntimeError("boom")

    llm = _BoomLLM(responses=[AIMessage(content="ignored")])
    tools = build_tools(allowed_root=tmp_path)
    store = SQLiteStore(tmp_path / "trace.sqlite")
    task = Task(id="T_BAD", question="will fail")

    run = run_one(task, "single_llm", "stub", llm=llm, tools=tools, store=store)
    assert run.success is False
    assert "RuntimeError: boom" in run.error
    assert run.final_answer == ""
    assert store.fetch_runs()[0].error == run.error


def test_run_one_scorer_passes_marks_success_and_records_extra(tmp_path: Path) -> None:
    llm = StubChatModel(responses=[AIMessage(content="the answer is Paris")])
    tools = build_tools(allowed_root=tmp_path)
    store = SQLiteStore(tmp_path / "trace.sqlite")
    task = Task(id="T1", question="capital?", ground_truth="Paris", scoring="contains")

    run = run_one(
        task, "single_llm", "stub",
        llm=llm, tools=tools, store=store,
        scorer=lambda t, a: score_answer(t, a),
    )
    assert run.completed is True
    assert run.success is True
    assert run.extra["scorer"] == "contains"
    assert run.extra["score_value"] == 1.0

    persisted = store.fetch_runs()[0]
    assert persisted.completed is True
    assert persisted.success is True
    assert persisted.extra["scorer"] == "contains"


def test_run_one_scorer_fails_keeps_completed_true(tmp_path: Path) -> None:
    llm = StubChatModel(responses=[AIMessage(content="the answer is Lyon")])
    tools = build_tools(allowed_root=tmp_path)
    store = SQLiteStore(tmp_path / "trace.sqlite")
    task = Task(id="T2", question="capital?", ground_truth="Paris", scoring="contains")

    run = run_one(
        task, "single_llm", "stub",
        llm=llm, tools=tools, store=store,
        scorer=lambda t, a: score_answer(t, a),
    )
    assert run.completed is True
    assert run.success is False
    assert run.extra["score_value"] == 0.0
    assert "Paris" in run.extra["score_reason"]


def test_run_one_scorer_skipped_when_not_completed(tmp_path: Path) -> None:
    class _BoomLLM(StubChatModel):
        def _generate(self, *a, **kw):  # type: ignore[override]
            raise RuntimeError("network down")

    llm = _BoomLLM(responses=[AIMessage(content="ignored")])
    tools = build_tools(allowed_root=tmp_path)
    store = SQLiteStore(tmp_path / "trace.sqlite")
    task = Task(id="T3", question="q", ground_truth="x", scoring="contains")

    run = run_one(
        task, "single_llm", "stub",
        llm=llm, tools=tools, store=store,
        scorer=lambda t, a: score_answer(t, a),
    )
    assert run.completed is False
    assert run.success is False
    assert run.extra["scorer"] == "skipped"


def test_run_one_without_scorer_keeps_pre_day7_semantics(tmp_path: Path) -> None:
    llm = StubChatModel(responses=[AIMessage(content="anything")])
    tools = build_tools(allowed_root=tmp_path)
    task = Task(id="T4", question="q", ground_truth="x", scoring="contains")

    run = run_one(task, "single_llm", "stub", llm=llm, tools=tools)
    assert run.completed is True
    assert run.success is True  # equals completed when no scorer
    assert run.extra == {}


def test_run_matrix_covers_all_combinations(tmp_path: Path) -> None:
    tasks = [Task(id=f"T{i}", question=f"q{i}") for i in range(2)]
    architectures = ["single_llm", "react"]
    backends = ["stub_a", "stub_b"]

    def llm_factory(_backend: str) -> StubChatModel:
        return StubChatModel(responses=[AIMessage(content="ok")])

    def tool_factory(_backend: str):
        return build_tools(allowed_root=tmp_path)

    store = SQLiteStore(tmp_path / "trace.sqlite")
    runs = run_matrix(
        tasks, architectures, backends,
        llm_factory=llm_factory, tool_factory=tool_factory, store=store,
    )
    assert len(runs) == len(tasks) * len(architectures) * len(backends)
    seen = {(r.task_id, r.architecture, r.backend) for r in runs}
    assert seen == {
        (t.id, a, b) for t in tasks for a in architectures for b in backends
    }
    assert len(store.fetch_runs()) == len(runs)
