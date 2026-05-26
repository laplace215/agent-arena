#!/usr/bin/env python3
"""Read the sweep SQLite + tasks.jsonl and emit markdown tables for
each of the three PROJECT.md §6 hypotheses.

Output is meant to be pasted directly into FINDINGS.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from src.dashboard.data import (  # noqa: E402
    failure_breakdown,
    load_runs,
    load_tasks_df,
    merge_runs_tasks,
    pareto_per_combo,
    pass_rate_by_arch_category,
)


def _md_table(df: pd.DataFrame, float_fmt: str = "{:.0%}") -> str:
    """Render a DataFrame as a GitHub-flavored markdown table."""
    def fmt(v):
        if isinstance(v, float):
            try:
                return float_fmt.format(v) if not pd.isna(v) else "—"
            except (ValueError, TypeError):
                return str(v)
        return str(v)

    cols = [str(c) for c in df.columns]
    index_label = str(df.index.name or "")
    header = "| " + index_label + " | " + " | ".join(cols) + " |"
    sep = "|" + "---|" * (len(cols) + 1)
    lines = [header, sep]
    for idx, row in df.iterrows():
        cells = [str(idx)] + [fmt(row[c]) for c in df.columns]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(ROOT / "data" / "sweep.sqlite"))
    parser.add_argument("--tasks", default=str(ROOT / "tasks" / "tasks.jsonl"))
    parser.add_argument(
        "--latest-only", action="store_true", default=True,
        help="Keep only the latest row per (task, arch, backend). "
             "Day-8 sweep writes a forensic row per failed retry; "
             "findings should use the final attempt.",
    )
    args = parser.parse_args()

    runs = load_runs(args.db)
    if runs.empty:
        print("No runs in DB.", file=sys.stderr)
        return 1
    tasks = load_tasks_df(args.tasks)
    df = merge_runs_tasks(runs, tasks)

    if args.latest_only:
        df = (
            df.sort_values("started_at")
            .drop_duplicates(["task_id", "architecture", "backend"], keep="last")
        )

    n = len(df)
    completed = int(df["completed"].sum())
    passed = int(df["success"].sum())
    print(f"## Sweep overview")
    print()
    print(f"- runs (latest per combo): **{n}**")
    print(f"- completion: **{completed}/{n} ({completed/n:.0%})**")
    print(f"- scored pass: **{passed}/{completed if completed else 1} "
          f"({passed/(completed or 1):.0%}) of completed**")
    print(f"- mean latency: **{df['latency_s'].mean():.1f}s/run**")
    print(f"- total LLM calls: **{int(df['llm_call_count'].sum())}**, "
          f"total tool calls: **{int(df['tool_call_count'].sum())}**, "
          f"tool failures: **{int(df['tool_failure_count'].sum())}**")
    print(f"- total cost (proxy price model): "
          f"**${df['total_cost_usd'].sum():.4f}**")
    print()

    # ---------- Hypothesis 1: Multi-Agent overhead -----------------------
    print("## Hypothesis 1 — Multi-Agent overhead")
    print()
    print("### Pass rate by (architecture × category)")
    print()
    pivot = pass_rate_by_arch_category(df)
    if not pivot.empty:
        pivot.index.name = "architecture"
        print(_md_table(pivot))
    print()

    print("### Pass rate by (architecture × expected_steps)")
    print()
    if "expected_steps" in df.columns:
        es_pivot = (
            df.groupby(["architecture", "expected_steps"])["success"]
            .mean()
            .unstack(fill_value=float("nan"))
        )
        es_pivot.index.name = "architecture"
        if not es_pivot.empty:
            # Order columns 1 / 2-4 / 5+ if those are present
            order = [c for c in ["1", "2-4", "5+"] if c in es_pivot.columns]
            other = [c for c in es_pivot.columns if c not in order]
            es_pivot = es_pivot[order + other]
            print(_md_table(es_pivot))
    print()

    print("### Cost & latency ratio vs single_llm (per architecture)")
    print()
    cost_table = (
        df.groupby("architecture").agg(
            mean_latency_s=("latency_s", "mean"),
            mean_cost_usd=("total_cost_usd", "mean"),
            mean_llm_calls=("llm_call_count", "mean"),
            mean_tool_calls=("tool_call_count", "mean"),
        )
    )
    if "single_llm" in cost_table.index:
        base = cost_table.loc["single_llm"]
        cost_table["lat_ratio"] = cost_table["mean_latency_s"] / base["mean_latency_s"]
        cost_table["cost_ratio"] = cost_table["mean_cost_usd"] / (base["mean_cost_usd"] or 1e-9)
        cost_table["llm_ratio"] = cost_table["mean_llm_calls"] / (base["mean_llm_calls"] or 1e-9)
    cost_table.index.name = "architecture"
    print(_md_table(cost_table.round(3), float_fmt="{:.3f}"))
    print()

    # ---------- Hypothesis 2: Mixtral tool-call reliability --------------
    print("## Hypothesis 2 — Backend tool-call reliability")
    print()
    print("### Per-backend completion + tool failures")
    print()
    be_table = df.groupby("backend").agg(
        n=("id", "count"),
        completion=("completed", "mean"),
        pass_rate=("success", "mean"),
        mean_tool_calls=("tool_call_count", "mean"),
        mean_tool_failures=("tool_failure_count", "mean"),
        tool_fail_rate=("tool_failure_count", lambda s: (s > 0).mean()),
        mean_cost=("total_cost_usd", "mean"),
    )
    be_table.index.name = "backend"
    print(_md_table(be_table.round(3), float_fmt="{:.3f}"))
    print()
    n_backends = df["backend"].nunique()
    if n_backends < 2:
        print(f"> **Note:** only {n_backends} backend in this sweep — "
              "Hypothesis 2 needs both OpenAI + Mixtral to validate.")
        print()

    # ---------- Hypothesis 3: Pareto ------------------------------------
    print("## Hypothesis 3 — Pareto frontier")
    print()
    print("### Per (architecture, backend) cell")
    print()
    pareto = pareto_per_combo(df).round(4)
    print(_md_table(pareto.set_index("architecture"), float_fmt="{:.4f}"))
    print()

    print("### Failure mode breakdown")
    print()
    fb = failure_breakdown(df)
    if not fb.empty:
        fb_indexed = fb.set_index("architecture")
        print(_md_table(fb_indexed, float_fmt="{:.0f}"))
    print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
