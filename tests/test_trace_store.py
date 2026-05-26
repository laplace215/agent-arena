from __future__ import annotations

from pathlib import Path

from src.trace import RunRecord, SQLiteStore, StepRecord


def _run(run_id: str = "r1", **over) -> RunRecord:
    defaults = dict(
        id=run_id, task_id="T001", architecture="react", backend="openai",
        started_at=1.0, ended_at=2.5, latency_s=1.5,
        llm_call_count=2, tool_call_count=1, tool_failure_count=0,
        total_input_tokens=10, total_output_tokens=20, total_cost_usd=0.0001,
        step_count=3, final_answer="42", success=True, error="",
    )
    defaults.update(over)
    return RunRecord(**defaults)


def _step(run_id: str, idx: int, kind: str = "llm") -> StepRecord:
    return StepRecord(
        run_id=run_id, idx=idx, kind=kind, name=f"{kind}-{idx}",
        started_at=1.0 + idx, ended_at=1.2 + idx, latency_s=0.2,
        input_tokens=5 if kind == "llm" else 0,
        output_tokens=7 if kind == "llm" else 0,
        cost_usd=0.00005 if kind == "llm" else 0.0,
        output_preview=f"out {idx}", error="",
    )


def test_round_trip_run_and_steps(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    run = _run()
    steps = [_step("r1", 0, "llm"), _step("r1", 1, "tool"), _step("r1", 2, "llm")]
    store.insert_run(run, steps)

    runs = store.fetch_runs()
    assert len(runs) == 1
    assert runs[0].task_id == "T001"
    assert runs[0].success is True
    assert runs[0].total_cost_usd == 0.0001

    fetched = store.fetch_steps("r1")
    assert [s.kind for s in fetched] == ["llm", "tool", "llm"]
    assert fetched[1].kind == "tool"


def test_steps_indexed_in_order(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    steps = [_step("r1", i) for i in (2, 0, 1)]  # inserted out of order
    store.insert_run(_run(), steps)
    fetched = store.fetch_steps("r1")
    assert [s.idx for s in fetched] == [0, 1, 2]


def test_two_runs_isolated(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    store.insert_run(_run("r1"), [_step("r1", 0)])
    store.insert_run(_run("r2", task_id="T002"), [_step("r2", 0), _step("r2", 1)])
    assert len(store.fetch_steps("r1")) == 1
    assert len(store.fetch_steps("r2")) == 2
    assert {r.task_id for r in store.fetch_runs()} == {"T001", "T002"}
