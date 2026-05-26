"""Read-only data access for the Streamlit dashboard.

Loads from the same SQLite store the sweep writes to, plus the task
JSONL for category metadata. Returns pandas DataFrames so the views
can use pivot / groupby directly.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd


RUN_COLUMNS = [
    "id", "task_id", "architecture", "backend",
    "started_at", "ended_at", "latency_s",
    "llm_call_count", "tool_call_count", "tool_failure_count",
    "total_input_tokens", "total_output_tokens", "total_cost_usd",
    "step_count", "final_answer", "completed", "success", "error", "extra",
]

STEP_COLUMNS = [
    "run_id", "idx", "kind", "name",
    "started_at", "ended_at", "latency_s",
    "input_tokens", "output_tokens", "cost_usd",
    "output_preview", "error",
]


def load_runs(db_path: str | Path) -> pd.DataFrame:
    """Return all runs as a DataFrame; ``extra`` JSON is parsed into dicts.

    Returns an empty DataFrame with the expected columns if the file
    doesn't exist or has no rows — keeps callers free of None checks.
    """
    p = Path(db_path)
    if not p.exists():
        return pd.DataFrame(columns=RUN_COLUMNS)
    with sqlite3.connect(str(p)) as conn:
        df = pd.read_sql_query(
            f"SELECT {', '.join(RUN_COLUMNS)} FROM runs ORDER BY started_at",
            conn,
        )
    if df.empty:
        return df
    df["completed"] = df["completed"].astype(bool)
    df["success"] = df["success"].astype(bool)
    df["extra"] = df["extra"].apply(lambda s: json.loads(s) if s else {})
    df["scorer"] = df["extra"].apply(lambda e: e.get("scorer", ""))
    df["score_reason"] = df["extra"].apply(lambda e: e.get("score_reason", ""))
    return df


def load_steps(db_path: str | Path, run_id: str) -> pd.DataFrame:
    p = Path(db_path)
    if not p.exists():
        return pd.DataFrame(columns=STEP_COLUMNS)
    with sqlite3.connect(str(p)) as conn:
        return pd.read_sql_query(
            f"SELECT {', '.join(STEP_COLUMNS)} FROM steps "
            f"WHERE run_id = ? ORDER BY idx",
            conn, params=(run_id,),
        )


def load_tasks_df(tasks_path: str | Path) -> pd.DataFrame:
    """Return tasks.jsonl as a DataFrame with at least ``id``, ``category``.

    Empty DataFrame if the file is missing (so dashboard can still
    render with `category='unknown'` joined in).
    """
    p = Path(tasks_path)
    if not p.exists():
        return pd.DataFrame(columns=["id", "category", "question",
                                     "ground_truth", "expected_steps",
                                     "required_tools", "scoring"])
    rows = []
    with p.open() as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            rows.append(json.loads(line))
    df = pd.DataFrame(rows)
    if "id" not in df.columns:
        return df
    return df


def latest_per_combo(runs: pd.DataFrame) -> pd.DataFrame:
    """Drop forensic retry rows: keep only the most recent row per
    (task_id, architecture, backend). Day-8 sweep writes one row per
    attempt; for analysis only the final attempt is what matters."""
    if runs.empty:
        return runs
    return (
        runs.sort_values("started_at")
        .drop_duplicates(["task_id", "architecture", "backend"], keep="last")
    )


def merge_runs_tasks(runs: pd.DataFrame, tasks: pd.DataFrame) -> pd.DataFrame:
    """Left-join runs ← tasks. Runs without a matching task get
    ``category='unknown'``."""
    if runs.empty:
        return runs
    if tasks.empty or "id" not in tasks.columns:
        runs = runs.copy()
        runs["category"] = "unknown"
        return runs
    task_cols = [c for c in ["id", "category", "expected_steps",
                             "required_tools", "scoring", "question",
                             "ground_truth"] if c in tasks.columns]
    merged = runs.merge(
        tasks[task_cols].rename(columns={"id": "task_id",
                                          "scoring": "task_scoring"}),
        on="task_id", how="left",
    )
    merged["category"] = merged["category"].fillna("unknown")
    return merged


# ------- aggregates -------------------------------------------------------

def pass_rate_by_arch_category(df: pd.DataFrame) -> pd.DataFrame:
    """Pivot: rows=architecture, cols=category, values=pass rate."""
    if df.empty:
        return pd.DataFrame()
    pivot = (
        df.groupby(["architecture", "category"])["success"]
        .mean()
        .unstack(fill_value=float("nan"))
    )
    return pivot


def pareto_per_combo(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (architecture, backend) with mean cost + pass rate +
    sample count. Used by the Pareto scatter."""
    if df.empty:
        return pd.DataFrame(columns=["architecture", "backend", "n",
                                     "mean_cost_usd", "pass_rate",
                                     "mean_latency_s"])
    grouped = df.groupby(["architecture", "backend"]).agg(
        n=("id", "count"),
        mean_cost_usd=("total_cost_usd", "mean"),
        pass_rate=("success", "mean"),
        mean_latency_s=("latency_s", "mean"),
    ).reset_index()
    return grouped


def failure_breakdown(df: pd.DataFrame) -> pd.DataFrame:
    """Per architecture: stacked failure-mode counts.

    Three buckets:
      - ``not_completed``: agent raised or returned empty.
      - ``tool_failed``:   completed, but at least one tool call failed.
      - ``scored_fail``:   completed cleanly, scorer said no.
    A run can be both `tool_failed` and `scored_fail`; we bucket it
    under `scored_fail` (final outcome is what matters for findings).
    """
    if df.empty:
        return pd.DataFrame(columns=["architecture", "passed",
                                     "scored_fail", "tool_failed",
                                     "not_completed"])

    def bucket(row):
        if not row["completed"]:
            return "not_completed"
        if not row["success"]:
            return "scored_fail"
        return "passed"

    cat = df.apply(bucket, axis=1)
    tool_failed_mask = df["completed"] & (df["tool_failure_count"] > 0)
    out = (
        df.assign(outcome=cat)
        .groupby(["architecture", "outcome"])
        .size()
        .unstack(fill_value=0)
    )
    for col in ("passed", "scored_fail", "not_completed"):
        if col not in out.columns:
            out[col] = 0
    # Add tool_failed as a separate column for awareness — it overlaps
    # with the outcome buckets but is informative on its own.
    tool_failed_per_arch = (
        df.assign(tool_failed=tool_failed_mask)
        .groupby("architecture")["tool_failed"]
        .sum()
    )
    out["tool_failed"] = tool_failed_per_arch
    return out.reset_index()
