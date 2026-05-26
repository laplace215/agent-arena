from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.dashboard.data import (  # noqa: E402
    failure_breakdown,
    latest_per_combo,
    load_runs,
    load_steps,
    load_tasks_df,
    merge_runs_tasks,
    pareto_per_combo,
    pass_rate_by_arch_category,
)
from src.llm.config import BACKEND_CONFIGS  # noqa: E402


st.set_page_config(page_title="Agent Arena", layout="wide")


# ---------- sidebar -------------------------------------------------------

DEFAULT_DB = ROOT / "data" / "sweep.sqlite"
DEFAULT_TASKS = ROOT / "tasks" / "tasks.jsonl"

st.sidebar.title("Agent Arena")
st.sidebar.caption("3 architectures × 2 backends × 50 tasks.")

db_path = Path(st.sidebar.text_input(
    "SQLite store", value=str(DEFAULT_DB),
))
tasks_path = Path(st.sidebar.text_input(
    "Tasks JSONL", value=str(DEFAULT_TASKS),
))

if not db_path.exists():
    st.sidebar.warning(f"No SQLite at {db_path}.  Run `scripts/run_sweep.py`.")


@st.cache_data(show_spinner=False)
def _load(db: str, tasks: str, mtime: float) -> pd.DataFrame:
    # Drop forensic retry rows before merging — KPIs and charts should
    # report the final attempt per (task, arch, backend), not the
    # raw row count which includes failed retries.
    runs = latest_per_combo(load_runs(db))
    task_df = load_tasks_df(tasks)
    return merge_runs_tasks(runs, task_df)


mtime = db_path.stat().st_mtime if db_path.exists() else 0.0
df = _load(str(db_path), str(tasks_path), mtime)

# Sidebar filters
st.sidebar.markdown("---")
st.sidebar.subheader("Filters")
if df.empty:
    st.sidebar.caption("(no data loaded — filters disabled)")
    arch_filter = backend_filter = category_filter = status_filter = []
else:
    arch_filter = st.sidebar.multiselect(
        "Architecture", sorted(df["architecture"].unique()),
        default=sorted(df["architecture"].unique()),
    )
    backend_filter = st.sidebar.multiselect(
        "Backend", sorted(df["backend"].unique()),
        default=sorted(df["backend"].unique()),
    )
    category_filter = st.sidebar.multiselect(
        "Category", sorted(df["category"].unique()),
        default=sorted(df["category"].unique()),
    )
    status_filter = st.sidebar.multiselect(
        "Status",
        ["passed", "scored_fail", "not_completed"],
        default=["passed", "scored_fail", "not_completed"],
    )


def _filtered(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df[
        df["architecture"].isin(arch_filter)
        & df["backend"].isin(backend_filter)
        & df["category"].isin(category_filter)
    ]
    if not status_filter:
        return out.iloc[0:0]
    masks = []
    if "passed" in status_filter:
        masks.append(out["success"])
    if "scored_fail" in status_filter:
        masks.append(out["completed"] & ~out["success"])
    if "not_completed" in status_filter:
        masks.append(~out["completed"])
    keep = masks[0]
    for m in masks[1:]:
        keep = keep | m
    return out[keep]


fdf = _filtered(df)


# ---------- header KPIs ---------------------------------------------------

st.title("Agent Arena")
st.caption(
    "Compares Single-LLM / ReAct / Multi-Agent across OpenAI-compatible "
    "and local Mixtral backends on 50 tasks."
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("runs", len(fdf))
if not fdf.empty:
    completion = fdf["completed"].mean()
    c2.metric("completion", f"{completion:.0%}")
    completed_only = fdf[fdf["completed"]]
    pass_rate = completed_only["success"].mean() if len(completed_only) else 0.0
    c3.metric("pass rate", f"{pass_rate:.0%}", help="pass / completed")
    c4.metric("total cost", f"${fdf['total_cost_usd'].sum():.4f}")
else:
    for col in (c2, c3, c4):
        col.metric("—", "n/a")


# ---------- tabs ----------------------------------------------------------

tab_browser, tab_trace, tab_compare = st.tabs(
    ["Run Browser", "Trace Detail", "Cross-Run Comparison"]
)


# ===== View 1: Run Browser ================================================

with tab_browser:
    st.subheader("Runs matching filters")
    if fdf.empty:
        st.info("No runs match the current filters.")
    else:
        display_cols = [
            "task_id", "category", "architecture", "backend",
            "completed", "success", "latency_s",
            "llm_call_count", "tool_call_count", "tool_failure_count",
            "total_cost_usd", "scorer", "error",
        ]
        present_cols = [c for c in display_cols if c in fdf.columns]
        st.dataframe(
            fdf[present_cols].sort_values(["task_id", "architecture", "backend"]),
            width="stretch", hide_index=True, height=520,
        )

    with st.expander("Backend configuration", expanded=False):
        rows = [{
            "backend": name, "model": cfg.model,
            "base_url_set": bool(os.getenv(cfg.base_url_env)),
            "api_key_set": bool(os.getenv(cfg.api_key_env)),
            "in_price_per_M": cfg.input_price_per_million,
            "out_price_per_M": cfg.output_price_per_million,
        } for name, cfg in BACKEND_CONFIGS.items()]
        st.dataframe(rows, width="stretch", hide_index=True)
        st.caption(
            "Run new sweeps via `scripts/run_sweep.py` — the dashboard is "
            "read-only by design (long-running sweeps + Streamlit threading "
            "don't mix cleanly)."
        )


# ===== View 2: Trace Detail ===============================================

with tab_trace:
    st.subheader("Per-run step timeline")
    if fdf.empty:
        st.info("No runs available.")
    else:
        labels = (
            fdf["task_id"] + " / " + fdf["architecture"]
            + " / " + fdf["backend"]
            + fdf["success"].map({True: "  ✓", False: ""})
            + fdf.apply(lambda r: "  ✗" if r["completed"] and not r["success"] else "", axis=1)
            + fdf["completed"].map({False: "  !", True: ""})
        )
        label_to_id = dict(zip(labels.tolist(), fdf["id"].tolist()))
        choice = st.selectbox("Run", options=list(label_to_id.keys()))
        run_id = label_to_id[choice]
        row = fdf[fdf["id"] == run_id].iloc[0]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("latency", f"{row['latency_s']:.2f}s")
        m2.metric("llm calls", int(row["llm_call_count"]))
        m3.metric("tool calls", int(row["tool_call_count"]))
        m4.metric("cost", f"${row['total_cost_usd']:.5f}")

        st.markdown("**Question**")
        st.write(row.get("question") or "(no question metadata)")
        st.markdown("**Final answer**")
        st.code(row["final_answer"] or "(empty)", language=None)

        if row["error"]:
            st.error(f"Run error: {row['error']}")

        if row["scorer"]:
            st.markdown(f"**Scorer**: `{row['scorer']}` — "
                        f"{'PASS' if row['success'] else 'FAIL'}")
            if row["score_reason"]:
                st.caption(row["score_reason"])

        st.markdown("**Steps**")
        steps = load_steps(str(db_path), run_id)
        if steps.empty:
            st.caption("(no steps recorded — older row from before trace logger landed?)")
        else:
            st.dataframe(
                steps[["idx", "kind", "name", "latency_s",
                       "input_tokens", "output_tokens", "cost_usd",
                       "output_preview", "error"]],
                width="stretch", hide_index=True,
            )


# ===== View 3: Cross-Run Comparison =======================================

with tab_compare:
    if fdf.empty:
        st.info("No runs to compare. Adjust filters or run the sweep first.")
    else:
        st.subheader("Heatmap: pass rate by architecture × category")
        pivot = pass_rate_by_arch_category(fdf)
        if pivot.empty:
            st.caption("Pivot empty — need both architecture and category data.")
        else:
            fig = px.imshow(
                pivot,
                text_auto=".0%",
                color_continuous_scale="RdYlGn",
                aspect="auto",
                origin="upper",
                labels=dict(x="category", y="architecture", color="pass rate"),
                zmin=0.0, zmax=1.0,
            )
            fig.update_layout(height=320, margin=dict(l=20, r=20, t=20, b=20))
            st.plotly_chart(fig, width="stretch")

        st.subheader("Pareto: cost vs pass rate (each point = arch × backend)")
        pareto = pareto_per_combo(fdf)
        if pareto.empty:
            st.caption("Need at least one (arch, backend) cell to plot.")
        else:
            fig = px.scatter(
                pareto, x="mean_cost_usd", y="pass_rate",
                color="architecture", symbol="backend",
                size="n", size_max=40,
                hover_data=["n", "mean_latency_s"],
                labels=dict(mean_cost_usd="mean cost per run ($)",
                            pass_rate="pass rate"),
            )
            fig.update_layout(height=420, yaxis_tickformat=".0%")
            st.plotly_chart(fig, width="stretch")

        st.subheader("Failure mode breakdown by architecture")
        fb = failure_breakdown(fdf)
        if fb.empty:
            st.caption("No failures to break down.")
        else:
            melted = fb.melt(
                id_vars=["architecture"],
                value_vars=["passed", "scored_fail", "not_completed"],
                var_name="outcome", value_name="count",
            )
            fig = px.bar(
                melted, x="architecture", y="count", color="outcome",
                color_discrete_map={
                    "passed": "#2ca02c",
                    "scored_fail": "#ff7f0e",
                    "not_completed": "#d62728",
                },
                barmode="stack",
            )
            fig.update_layout(height=360)
            st.plotly_chart(fig, width="stretch")
            st.caption(
                "`tool_failed` (separate column in the underlying table) "
                "overlaps with `scored_fail` and `not_completed`; not shown "
                "in the stack to avoid double-counting."
            )
            with st.expander("Raw breakdown table", expanded=False):
                st.dataframe(fb, width="stretch", hide_index=True)
