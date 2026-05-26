from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage

from src.agents import build_tools
from src.eval import (
    Task,
    is_retryable_error,
    run_sweep,
    score_answer,
    summarize,
)
from src.eval.sweep import existing_complete_keys
from src.trace import SQLiteStore
from tests._stub_llm import StubChatModel


def _task(tid: str, gt: str = "x") -> Task:
    return Task(id=tid, question="q", ground_truth=gt, scoring="contains")


def _llm() -> StubChatModel:
    return StubChatModel(responses=[AIMessage(content="ok")])


def test_is_retryable_error_keywords() -> None:
    assert is_retryable_error("RateLimitError: too fast")
    assert is_retryable_error("HTTP 429 Too Many Requests")
    assert is_retryable_error("read timeout after 30s")
    assert is_retryable_error("Connection reset")
    assert not is_retryable_error("ValueError: bad input")
    assert not is_retryable_error("")


def test_run_sweep_runs_full_matrix(tmp_path: Path) -> None:
    tasks = [_task("T1"), _task("T2")]
    archs = ["single_llm", "react"]
    backends = ["b1", "b2"]
    store = SQLiteStore(tmp_path / "trace.sqlite")

    result = run_sweep(
        tasks, archs, backends,
        llm_factory=lambda _b: _llm(),
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store,
    )
    assert result.total == 8
    assert result.attempted == 8
    assert result.skipped == 0
    assert result.completed == 8
    assert len(store.fetch_runs()) == 8


def test_run_sweep_resume_skips_completed(tmp_path: Path) -> None:
    tasks = [_task("T1"), _task("T2")]
    archs = ["single_llm"]
    backends = ["stub"]
    store = SQLiteStore(tmp_path / "trace.sqlite")

    # First pass: 2 runs, both completed.
    first = run_sweep(
        tasks, archs, backends,
        llm_factory=lambda _b: _llm(),
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store,
    )
    assert first.attempted == 2
    assert first.skipped == 0

    # Second pass with resume=True: all skipped.
    second = run_sweep(
        tasks, archs, backends,
        llm_factory=lambda _b: _llm(),
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store,
    )
    assert second.attempted == 0
    assert second.skipped == 2

    # Third pass with resume=False: re-runs all.
    third = run_sweep(
        tasks, archs, backends,
        llm_factory=lambda _b: _llm(),
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store,
        resume=False,
    )
    assert third.attempted == 2
    assert third.skipped == 0


def test_run_sweep_retries_then_succeeds(tmp_path: Path) -> None:
    """Two simulated rate-limit failures, then success on attempt 3."""
    state = {"n": 0}

    class _FlakyLLM(StubChatModel):
        def _generate(self, *a: Any, **kw: Any):  # type: ignore[override]
            state["n"] += 1
            if state["n"] <= 2:
                raise RuntimeError("RateLimitError: slow down")
            from langchain_core.outputs import ChatGeneration, ChatResult
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])

    flaky = _FlakyLLM(responses=[AIMessage(content="x")])
    store = SQLiteStore(tmp_path / "trace.sqlite")
    sleeps: list[float] = []
    result = run_sweep(
        [_task("T1")], ["single_llm"], ["stub"],
        llm_factory=lambda _b: flaky,
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store,
        max_retries=3,
        sleep_fn=sleeps.append,
    )
    assert result.attempted == 1
    assert result.completed == 1
    # Backoff invoked twice (between attempts 1→2 and 2→3).
    assert len(sleeps) == 2


def test_run_sweep_hard_error_not_retried(tmp_path: Path) -> None:
    class _BoomLLM(StubChatModel):
        def _generate(self, *a: Any, **kw: Any):  # type: ignore[override]
            raise ValueError("malformed prompt")  # non-retryable

    store = SQLiteStore(tmp_path / "trace.sqlite")
    sleeps: list[float] = []
    result = run_sweep(
        [_task("T1")], ["single_llm"], ["stub"],
        llm_factory=lambda _b: _BoomLLM(responses=[AIMessage(content="x")]),
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store,
        max_retries=3,
        sleep_fn=sleeps.append,
    )
    assert result.attempted == 1
    assert result.completed == 0
    assert sleeps == []  # no backoff on hard errors
    assert "ValueError" in result.errors_by_kind


def test_run_sweep_progress_callback_fires(tmp_path: Path) -> None:
    events: list[tuple] = []

    def cb(status, task, arch, backend, run):
        events.append((status, task.id, arch, backend))

    store = SQLiteStore(tmp_path / "trace.sqlite")
    run_sweep(
        [_task("T1", gt="ok"), _task("T2", gt="nope")],
        ["single_llm"], ["stub"],
        llm_factory=lambda _b: _llm(),  # always says "ok"
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store,
        scorer=lambda t, a: score_answer(t, a),
        on_progress=cb,
    )
    statuses = [e[0] for e in events]
    assert statuses.count("pass") == 1   # T1 ground_truth "ok" matches
    assert statuses.count("fail") == 1   # T2 ground_truth "nope" does not


def test_existing_complete_keys_filters_to_completed(tmp_path: Path) -> None:
    """Failed runs (completed=False) should not block re-attempts."""
    store = SQLiteStore(tmp_path / "trace.sqlite")

    class _BoomLLM(StubChatModel):
        def _generate(self, *a: Any, **kw: Any):  # type: ignore[override]
            raise ValueError("boom")

    # First sweep: 1 task fails hard
    run_sweep(
        [_task("T1")], ["single_llm"], ["stub"],
        llm_factory=lambda _b: _BoomLLM(responses=[AIMessage(content="x")]),
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store, max_retries=0,
    )
    assert store.fetch_runs()[0].completed is False
    assert existing_complete_keys(store) == set()

    # Second sweep with normal LLM: should attempt (not skip) the failed combo.
    result = run_sweep(
        [_task("T1")], ["single_llm"], ["stub"],
        llm_factory=lambda _b: _llm(),
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store,
    )
    assert result.skipped == 0
    assert result.completed == 1


def test_summarize_renders_breakdown(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    result = run_sweep(
        [_task("T1", gt="ok")], ["single_llm", "react"], ["b1", "b2"],
        llm_factory=lambda _b: _llm(),
        tool_factory=lambda _b: build_tools(allowed_root=tmp_path),
        store=store,
        scorer=lambda t, a: score_answer(t, a),
    )
    text = summarize(result)
    assert "completed:" in text
    assert "by architecture:" in text
    assert "single_llm" in text
    assert "by backend:" in text
    assert "b1" in text and "b2" in text
