from __future__ import annotations

from pathlib import Path

from src.dashboard.data import (
    failure_breakdown,
    load_runs,
    load_steps,
    load_tasks_df,
    merge_runs_tasks,
    pareto_per_combo,
    pass_rate_by_arch_category,
)
from src.trace import RunRecord, SQLiteStore, StepRecord


def _run(rid: str, *, task_id: str, arch: str, backend: str,
         completed: bool = True, success: bool = True,
         cost: float = 0.001, latency: float = 1.0,
         tool_fail: int = 0, error: str = "",
         scorer: str = "contains") -> RunRecord:
    return RunRecord(
        id=rid, task_id=task_id, architecture=arch, backend=backend,
        started_at=1.0, ended_at=1.0 + latency, latency_s=latency,
        llm_call_count=2, tool_call_count=1, tool_failure_count=tool_fail,
        total_input_tokens=10, total_output_tokens=20, total_cost_usd=cost,
        step_count=3, final_answer="ans",
        completed=completed, success=success, error=error,
        extra={"scorer": scorer, "score_value": 1.0 if success else 0.0,
               "score_reason": "ok" if success else "no"},
    )


def _step(rid: str, idx: int, kind: str = "llm") -> StepRecord:
    return StepRecord(
        run_id=rid, idx=idx, kind=kind, name=f"{kind}-{idx}",
        started_at=1.0, ended_at=1.2, latency_s=0.2,
        input_tokens=5 if kind == "llm" else 0,
        output_tokens=7 if kind == "llm" else 0,
        cost_usd=0.001 if kind == "llm" else 0.0,
        output_preview="out", error="",
    )


def _seed(store: SQLiteStore) -> None:
    store.insert_run(
        _run("r1", task_id="IR001", arch="single_llm", backend="openai", success=True),
        [_step("r1", 0)],
    )
    store.insert_run(
        _run("r2", task_id="IR001", arch="react", backend="openai", success=False),
        [_step("r2", 0)],
    )
    store.insert_run(
        _run("r3", task_id="CD001", arch="single_llm", backend="openai",
             completed=False, success=False, error="RuntimeError: boom"),
        [_step("r3", 0)],
    )
    store.insert_run(
        _run("r4", task_id="CD001", arch="react", backend="openai",
             tool_fail=2, success=False),
        [_step("r4", 0)],
    )


def test_load_runs_empty_db_returns_empty_frame(tmp_path: Path) -> None:
    df = load_runs(tmp_path / "nonexistent.sqlite")
    assert df.empty
    assert "task_id" in df.columns


def test_load_runs_parses_extra_json(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    _seed(store)

    df = load_runs(tmp_path / "trace.sqlite")
    assert len(df) == 4
    # extra parsed into dicts
    assert df.iloc[0]["extra"] == {"scorer": "contains", "score_value": 1.0,
                                    "score_reason": "ok"}
    assert df.iloc[0]["scorer"] == "contains"
    # bool dtypes
    assert df["completed"].dtype == bool
    assert df["success"].dtype == bool


def test_load_steps_returns_ordered_rows(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    store.insert_run(
        _run("r1", task_id="T1", arch="single_llm", backend="b"),
        [_step("r1", 0, "llm"), _step("r1", 1, "tool"), _step("r1", 2, "llm")],
    )
    steps = load_steps(tmp_path / "trace.sqlite", "r1")
    assert list(steps["kind"]) == ["llm", "tool", "llm"]


def test_merge_runs_tasks_fills_unknown_for_missing(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    _seed(store)
    runs = load_runs(tmp_path / "trace.sqlite")

    # Tasks file has only IR001
    tasks_path = tmp_path / "tasks.jsonl"
    tasks_path.write_text(
        '{"id":"IR001","category":"information_retrieval","question":"q","ground_truth":"x","scoring":"contains"}\n'
    )
    tasks = load_tasks_df(tasks_path)
    merged = merge_runs_tasks(runs, tasks)

    by_task = merged.groupby("task_id")["category"].first().to_dict()
    assert by_task["IR001"] == "information_retrieval"
    assert by_task["CD001"] == "unknown"


def test_pass_rate_by_arch_category_pivot(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    _seed(store)
    runs = load_runs(tmp_path / "trace.sqlite")

    tasks_path = tmp_path / "tasks.jsonl"
    tasks_path.write_text(
        '{"id":"IR001","category":"information_retrieval","scoring":"contains","question":"q","ground_truth":"x"}\n'
        '{"id":"CD001","category":"code_data","scoring":"contains","question":"q","ground_truth":"x"}\n'
    )
    merged = merge_runs_tasks(runs, load_tasks_df(tasks_path))
    pivot = pass_rate_by_arch_category(merged)
    # single_llm/IR001 passed → 1.0; single_llm/CD001 not completed → 0.0
    assert pivot.loc["single_llm", "information_retrieval"] == 1.0
    assert pivot.loc["single_llm", "code_data"] == 0.0
    # react: both fail → 0
    assert pivot.loc["react", "information_retrieval"] == 0.0
    assert pivot.loc["react", "code_data"] == 0.0


def test_pareto_per_combo_aggregates(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    _seed(store)
    runs = load_runs(tmp_path / "trace.sqlite")
    merged = merge_runs_tasks(runs, load_tasks_df(tmp_path / "missing.jsonl"))

    table = pareto_per_combo(merged)
    assert set(table["architecture"]) == {"single_llm", "react"}
    single = table[table["architecture"] == "single_llm"].iloc[0]
    assert single["n"] == 2
    assert single["pass_rate"] == 0.5  # 1 of 2 succeeded


def test_failure_breakdown_buckets(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "trace.sqlite")
    _seed(store)
    df = merge_runs_tasks(load_runs(tmp_path / "trace.sqlite"),
                          load_tasks_df(tmp_path / "missing.jsonl"))

    fb = failure_breakdown(df).set_index("architecture")
    # single_llm: r1 passed, r3 not_completed
    assert fb.loc["single_llm", "passed"] == 1
    assert fb.loc["single_llm", "not_completed"] == 1
    assert fb.loc["single_llm", "scored_fail"] == 0
    # react: r2 scored_fail (completed=True, success=False, tool_fail=0)
    #        r4 scored_fail + tool_failed
    assert fb.loc["react", "scored_fail"] == 2
    assert fb.loc["react", "tool_failed"] == 1  # only r4 had tool failures


def test_empty_inputs_dont_crash() -> None:
    import pandas as pd
    empty = pd.DataFrame(columns=["id", "task_id", "architecture", "backend",
                                   "success", "completed", "total_cost_usd",
                                   "latency_s", "tool_failure_count"])
    assert pass_rate_by_arch_category(empty).empty
    assert pareto_per_combo(empty).empty
    assert failure_breakdown(empty).empty
