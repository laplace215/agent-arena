# Day 9 Log

Date: 2026-05-25

## Completed

### Dashboard data layer (`src/dashboard/data.py`)

Read-only access to the sweep's SQLite store + the tasks JSONL:

- `load_runs(db) -> DataFrame` — full runs table, `extra` JSON parsed
  into dicts, `scorer` / `score_reason` flattened to columns.
- `load_steps(db, run_id) -> DataFrame` — one row per LLM/tool step.
- `load_tasks_df(tasks_path) -> DataFrame` — JSONL loader skipping
  blank + `#` lines.
- `merge_runs_tasks(runs, tasks) -> DataFrame` — left-join; missing
  task metadata fills `category="unknown"` instead of dropping the row.
- Aggregates that the Comparison view consumes:
  - `pass_rate_by_arch_category(df)` — pivot for the heatmap.
  - `pareto_per_combo(df)` — one row per `(architecture, backend)` with
    mean cost, pass rate, latency, sample count.
  - `failure_breakdown(df)` — `passed` / `scored_fail` / `not_completed`
    plus a separate `tool_failed` column (overlaps with the buckets,
    intentionally not stacked).

Every function returns an empty DataFrame with the expected columns
when the input is missing — keeps the views free of null checks.

### Streamlit app (`src/dashboard/app.py`)

Replaces the Day-1 scaffold with the three views PROJECT.md §3.6 calls
for:

**Sidebar** — SQLite path + tasks path text inputs (so you can point
at any DB the sweep produced), filters for architecture / backend /
category / status. Filters apply to all three views simultaneously.

**Header KPIs** — `runs`, `completion`, `pass rate`, `total cost`
metric tiles. Reflect the current filter selection.

**Tab 1: Run Browser** — sortable dataframe of all matching runs with
the columns analysts actually want (`task_id`, `category`,
`architecture`, `backend`, `completed`, `success`, `latency_s`, LLM /
tool counts, cost, scorer, error). Expander with backend-config table
(model, base_url_set, api_key_set, prices).

**Tab 2: Trace Detail** — select one run, see:
- 4-metric header (latency, llm calls, tool calls, cost)
- question text (from joined task metadata)
- final answer (code block)
- error message (if any)
- scorer name + PASS/FAIL + reason
- step timeline as a dataframe (idx, kind, name, latency, tokens,
  cost, output preview, error)

**Tab 3: Cross-Run Comparison** (the project's headline chart):
- **Heatmap**: pass rate by `architecture × category`, RdYlGn scale,
  `text_auto=".0%"`, fixed 0-100% color range so cells are comparable
  across sweeps.
- **Pareto scatter**: x = mean cost, y = pass rate, color =
  architecture, symbol = backend, point size = sample count.
- **Failure mode stacked bar**: per architecture, `passed` (green) /
  `scored_fail` (orange) / `not_completed` (red). Raw breakdown table
  in an expander, including `tool_failed` count separately.

Re-uses `@st.cache_data(show_spinner=False)` keyed on db path + tasks
path + db mtime, so the dashboard auto-invalidates when a new sweep
writes the SQLite file.

### Tests (`tests/test_dashboard_data.py`, 8 cases)

| Test | Covers |
|---|---|
| `test_load_runs_empty_db_returns_empty_frame`     | missing DB → empty frame, columns intact |
| `test_load_runs_parses_extra_json`                | `extra` dict + bool casts |
| `test_load_steps_returns_ordered_rows`            | step ordering by `idx` |
| `test_merge_runs_tasks_fills_unknown_for_missing` | left-join semantics |
| `test_pass_rate_by_arch_category_pivot`           | heatmap numbers |
| `test_pareto_per_combo_aggregates`                | Pareto row aggregation |
| `test_failure_breakdown_buckets`                  | bucket logic + tool_failed column |
| `test_empty_inputs_dont_crash`                    | every aggregate survives empty input |

## Design decisions

- **Dashboard is read-only.** PROJECT.md §3.6 view 1 mentions "trigger
  run" buttons; not implemented. Running a sweep takes ~10h wall time
  and blocks the Streamlit thread cleanly — a button that locks the
  UI for hours is worse than `scripts/run_sweep.py`. The Run Browser's
  expander documents the CLI hand-off.
- **Live trace as post-hoc trace.** "Live" implies streaming during
  execution. The sweep writes to SQLite after each run completes (Day
  5), so there's nothing to stream — and the Trace Detail tab is one
  cache invalidation away from showing the latest. Cheaper and
  honestly more useful for analysis than a websocket pipe.
- **Filters in the sidebar, not per tab.** All three tabs share the
  same conceptual question ("show me these runs, sliced this way").
  Per-tab filters would duplicate state and produce inconsistent KPIs
  between tabs. Single source of truth wins.
- **Status filter has 3 named buckets, not arbitrary boolean
  combinations.** "passed" / "scored_fail" / "not_completed" are what
  the Day-7 schema split delivers, and they match how a reader would
  ask the question ("just show me the ones that crashed"). A generic
  `success=True/False` toggle would require explaining the
  completed-vs-success distinction every time.
- **`tool_failed` is reported separately from the failure stack.** A
  run can be `scored_fail` AND have tool failures (the tool errored
  but the agent recovered enough to produce a wrong answer); putting
  it in the stack would double-count. Keeping it adjacent in the
  expander preserves the signal without distorting the chart.
- **Plotly, not Altair or matplotlib.** Plotly was already in
  `requirements.txt` from Day 1, has native Streamlit integration,
  and Pareto / heatmap / stacked bar are all one-call shapes. No
  reason to introduce a second chart library.
- **Cache key includes db mtime.** Without it, the dashboard would
  show stale data after a sweep without an explicit "rerun" button.
  Including mtime gives auto-refresh when the file changes; manual
  forced refresh remains available via Streamlit's `Cmd-R`.

## Verification

```bash
.venv/bin/python -m pytest -q
```

Result: **96 passed in 2.23s** (88 prior + 8 new).

### End-to-end app run

Used `streamlit.testing.v1.AppTest` to execute the script outside a
real browser — it catches any runtime exception, missing imports,
selector errors, etc. that don't show up in unit tests:

```python
from streamlit.testing.v1 import AppTest
at = AppTest.from_file('src/dashboard/app.py', default_timeout=30).run()
# at.exception == []
# at.tabs == ['Run Browser', 'Trace Detail', 'Cross-Run Comparison']
# at.metric == [('runs','150'), ('completion','100%'), ('pass rate','4%'), ...]
```

Output: **0 exceptions, 0 deprecation warnings, 3 tabs rendered, all
8 metric tiles populated** against the real `data/sweep.sqlite`
(150-run stub sweep from Day 8).

Verified live server: `streamlit run src/dashboard/app.py --server.port
8765 --server.headless true` came up clean, `/_stcore/health` returned
`ok`, no errors in the streamlit log over the test session.

### What the dashboard shows on stub data

Stub answer is `"stub answer: 42"`, so heatmap is uniformly low (10%
on `code_data` from CD006's `"2"` ⊂ `"42"` coincidence, 10% on
`trap_ambiguity` from TA008's always-PASS stub judge, 0% elsewhere).

| | code_data | info_retrieval | multi_hop | tool_combo | trap |
|---|---|---|---|---|---|
| multi_agent | 10% | 0% | 0% | 0% | 10% |
| react       | 10% | 0% | 0% | 0% | 10% |
| single_llm  | 10% | 0% | 0% | 0% | 10% |

Identical rows are the expected stub-LLM signature — the structure is
right; real LLMs are what put a Pareto curve into the scatter and
genuine spread into the heatmap.

## Still Not Verified

- **Visual layout in a real browser.** AppTest exercises the Python
  side (state, components rendered, no exceptions) but not the actual
  CSS/JS rendering. For the Day-10 README screenshots, the user (or
  a session with a browser) will need to load the dashboard manually.
- **Interactive behavior** — clicking the run selectbox, opening
  expanders, hovering Plotly charts. AppTest can simulate clicks but
  I didn't drive each one; the failure mode is well-bounded (the
  scripts are pure functions of widget state).
- **Plot legibility with 300 real runs.** Pareto with 6 cells is
  trivial; heatmap with one architecture-row collapsing to empty is
  the edge case (e.g., one backend dies entirely on `multi_hop`).
  Fixed `zmin=0/zmax=1` and `fillna(NaN)` already account for the
  obvious case, but visual review on real data is worth a pass.

## Compounding from prior days

- Day 5's `extra` JSON column + Day-7 scorer write made the Run
  Browser's `scorer` + `error` columns free.
- Day 6's `tasks.jsonl` schema is the source of `category` (every
  visualization slices by it).
- Day 7's `completed` / `success` split is the *entire* basis of the
  failure-mode chart. Without it the dashboard could only show
  "answered" vs "didn't" — no useful distinction between an agent
  that crashed and one that returned the wrong answer.
- Day 8's sweep wrote the SQLite the dashboard now reads. Zero
  integration code between them — they meet at the schema.

## Next Step

Day 10: README polish + `setup.sh` smoke + 3-minute demo recording.
The Day-1 README already covers `pip install -r requirements.txt`
and the launch command; Day-10 work is mostly adding the
sweep / dashboard sections, a screenshot block, and the FINDINGS.md
template that gets filled when the real sweep runs.
